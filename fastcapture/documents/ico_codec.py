"""Encode square, transparent Windows icon frames for application artwork and user exports."""
import struct

from PySide6.QtCore import QBuffer, QIODevice, QPoint, QSaveFile, Qt
from PySide6.QtGui import QImage, QPainter


def write_icon(image, output, sizes):
    sizes = tuple(sizes)
    if image.isNull() or not sizes or any(type(side) is not int or not 1 <= side <= 256 for side in sizes):
        raise ValueError("ICO requires an image and frame sizes between 1 and 256.")
    frames = []
    entries = []
    offset = 6 + 16 * len(sizes)
    for side in sizes:
        canvas = QImage(side, side, QImage.Format_ARGB32)
        canvas.fill(Qt.transparent)
        scaled = image.scaled(side, side, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        # Export physical pixels even when Qt loaded a high-DPI image.
        scaled.setDevicePixelRatio(1)
        with QPainter(canvas) as painter:
            painter.drawImage(QPoint((side-scaled.width())//2, (side-scaled.height())//2), scaled)
        buffer = QBuffer()
        buffer.open(QIODevice.WriteOnly)
        if not canvas.save(buffer, "PNG"):
            raise OSError(f"Cannot encode {side} × {side} ICO frame")
        data = bytes(buffer.data())
        entries.append(struct.pack("<BBBBHHII", side % 256, side % 256, 0, 0, 1, 32, len(data), offset))
        frames.append(data)
        offset += len(data)
    payload = struct.pack("<HHH", 0, 1, len(sizes)) + b"".join(entries + frames)
    file = QSaveFile(str(output))
    if not file.open(QIODevice.WriteOnly) or file.write(payload) != len(payload) or not file.commit():
        raise OSError(file.errorString())
