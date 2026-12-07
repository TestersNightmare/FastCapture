"""Build Windows icon groups and thumbnail resources from the original PNGs."""
from pathlib import Path
from PySide6.QtGui import QImage

from fastcapture.integrations.format_art import FORMAT_ART
from fastcapture.documents.ico_codec import write_icon


def make_icon(source, output):
    image = QImage(str(source))
    if image.isNull():
        raise ValueError(f"Cannot decode {source}")
    # Keep the original multi-resolution build artwork and the browser export on one encoder.
    write_icon(image,output,(16,20,24,32,40,48,64,128,256))


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    stage = root / "build" / "pixels"
    stage.mkdir(exist_ok=True, parents=True)
    # Use the supplied app icon for the shell fallback while retaining each format's own artwork.
    lines = [f'100 ICON "{(root / "icon/logo-256.ico").as_posix()}"']
    for name, (resource, _) in FORMAT_ART.items():
        source = root / "icon" / f"{name}.png"
        icon = stage / f"{name}.ico"
        make_icon(source, icon)
        lines.extend([f'{resource} ICON "{icon.as_posix()}"', f'{resource} RCDATA "{source.as_posix()}"'])
    (stage / "formats.rc").write_text("\n".join(lines) + "\n", encoding="utf-16")
