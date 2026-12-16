"""Create a GIF only when decoded WebP pixels and timing can be preserved."""
from hashlib import sha256
from pathlib import Path
from struct import iter_unpack
from tempfile import NamedTemporaryFile


def convert_gif(source, destination):
    """Convert animated WebP to GIF using a palette and binary transparency."""
    from PIL import Image

    destination = Path(destination)
    temporary = None
    try:
        with Image.open(source) as image:
            count = getattr(image, "n_frames", 1)
            if image.format != "WEBP" or count < 2:
                return False
            if max(image.size) > 65535:
                raise ValueError("GIF dimensions exceed 65535 pixels")
            loop = image.info.get("loop", 1)
            frames, durations = [], []
            transparent = False
            elapsed = rounded = 0
            for index in range(count):
                image.seek(index)
                frame = image.convert("RGBA")
                alpha = frame.getchannel("A")
                mask = alpha.point(lambda value: 255 if value < 128 else 0)
                transparent |= mask.getbbox() is not None
                indexed = frame.convert("RGB").quantize(
                    colors=255, method=Image.Quantize.MEDIANCUT,
                    dither=Image.Dither.NONE)
                palette = indexed.getpalette() or []
                indexed.putpalette((palette + [0] * 768)[:768])
                indexed.paste(255, mask=mask)
                frames.append(indexed)
                # GIF stores durations in centiseconds.
                elapsed += max(10, int(image.info.get("duration", 100)))
                end = max(rounded + 1, round(elapsed / 10))
                durations.append(min(655350, (end - rounded) * 10))
                rounded = end
            options = dict(save_all=True, append_images=frames[1:], duration=durations,
                           disposal=2, optimize=False, include_color_table=True)
            if transparent:
                options.update(transparency=255, background=255)
            if count > 1 and loop != 1:
                options["loop"] = 0 if loop == 0 else loop - 1
            destination.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=destination.parent, suffix=".gif", delete=False) as out:
                temporary = Path(out.name)
            frames[0].save(temporary, format="GIF", **options)
        temporary.replace(destination)
        temporary = None
        return True
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def normalized(frame):
    # Fully transparent RGB values have no visible effect in either format.
    alpha = frame.getchannel("A")
    frame.paste((0, 0, 0, 0), mask=alpha.point(lambda a: 255 if a == 0 else 0))
    return frame


def fingerprint(frame):
    return sha256(normalized(frame).tobytes()).digest()


def merge_runs(frames):
    runs = []
    for digest, duration in frames:
        if runs and runs[-1][0] == digest:
            runs[-1] = (digest, runs[-1][1] + duration)
        else:
            runs.append((digest, duration))
    return runs


def exact_gif(source, destination):
    """Return (created, reason). Keep the source unchanged on every failure."""
    try:
        from PIL import Image
    except ImportError:
        return False, "codec"
    destination = Path(destination)
    temporary = None
    try:
        with Image.open(source) as im:
            if im.format != "WEBP" or getattr(im, "n_frames", 1) < 2:
                return False, None
            if im.info.get("icc_profile") or im.getexif().get(274, 1) != 1:
                return False, "metadata"
            if max(im.size) > 65535:
                return False, "dimensions"
            loop = im.info.get("loop", 1)
            has_transparency = False
            max_opaque = 0
            timeline = []
            for i in range(im.n_frames):
                im.seek(i)
                frame = normalized(im.convert("RGBA"))
                duration = im.info.get("duration", 0)
                if not isinstance(duration, int) or duration <= 0 or duration % 10 or duration > 655350:
                    return False, "timing"
                alpha = frame.getchannel("A")
                if any(alpha.histogram()[1:255]):
                    return False, "alpha"
                has_transparency |= alpha.getextrema()[0] == 0
                colors = frame.getcolors(257)
                if colors is None:
                    return False, "colors"
                max_opaque = max(max_opaque, sum(color[3] != 0 for _, color in colors))
                if max_opaque > 256 or (has_transparency and max_opaque > 255):
                    return False, "colors"
                timeline.append((fingerprint(frame), duration))

            frames = []
            for i in range(im.n_frames):
                im.seek(i)
                frame = normalized(im.convert("RGBA"))
                colors = [color for _, color in frame.getcolors(257) if color[3]]
                palette = ([(0, 0, 0, 0)] if has_transparency else []) + colors
                indices = {color: index for index, color in enumerate(palette)}
                indexed = Image.frombytes("P", frame.size,
                    bytes(indices[pixel] for pixel in iter_unpack("4B", frame.tobytes())))
                rgb = [channel for color in palette for channel in color[:3]]
                indexed.putpalette(rgb + [0] * (768 - len(rgb)))
                frames.append(indexed)
            options = dict(save_all=True, append_images=frames[1:], optimize=False,
                           duration=[duration for _, duration in timeline],
                           disposal=2 if has_transparency else 1, include_color_table=True)
            if has_transparency:
                options.update(transparency=0, background=0)
            # WebP counts total plays. The GIF extension counts additional repeats.
            if loop != 1:
                options["loop"] = 0 if loop == 0 else loop - 1
            with NamedTemporaryFile(dir=destination.parent, suffix=".gif", delete=False) as out:
                temporary = Path(out.name)
            frames[0].save(temporary, format="GIF", **options)

        decoded = []
        with Image.open(temporary) as gif:
            expected_loop = None if loop == 1 else (0 if loop == 0 else loop - 1)
            if gif.info.get("loop") != expected_loop:
                return False, "verification"
            for i in range(gif.n_frames):
                gif.seek(i)
                frame = gif.convert("RGBA")
                decoded.append((fingerprint(frame), gif.info.get("duration", 0)))
        if merge_runs(decoded) != merge_runs(timeline):
            return False, "verification"
        temporary.replace(destination)
        temporary = None
        return True, None
    except (OSError, ValueError, OverflowError, TypeError, AttributeError, EOFError):
        return False, "codec"
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)
