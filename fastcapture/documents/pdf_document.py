"""Load PDF pages, render previews and save edited document contents."""
import io
import math
import os
import re
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

from PySide6.QtCore import QBuffer, QIODevice, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtPdf import QPdfDocument, QPdfDocumentRenderOptions
from pypdf import PdfReader
EDIT_DPI = 144
PAGE_EDIT_DPI = 300


@contextmanager
def output_file(path):
    # Publish only after the complete document has been written and the handle closed.
    with NamedTemporaryFile(dir=Path(path).parent, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        with temporary.open("wb") as stream:
            yield stream
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def page_range(value, count):
    pages = {}
    for token in value.replace("，", ",").split(","):
        match = re.fullmatch(r"\s*(\d+)\s*(?:-\s*(\d+)\s*)?", token)
        if not match:
            raise ValueError("页码示例：1-3,5")
        first = int(match[1])
        last = int(match[2] or first)
        if not 1 <= first <= last <= count:
            raise ValueError(f"页码应在 1 至 {count} 之间，并按升序填写区间。")
        pages.update(dict.fromkeys(range(first - 1, last)))
    return list(pages)


class PdfSource:
    def __init__(self, path):
        self.data = path if isinstance(path,bytes) else Path(path).read_bytes()
        self.reader = PdfReader(io.BytesIO(self.data))
        if self.reader.is_encrypted:
            raise ValueError("请先提供已解密的 PDF 副本。")
        self.buffer = QBuffer()
        self.buffer.setData(self.data)
        self.buffer.open(QIODevice.ReadOnly)
        self.qt = QPdfDocument(None)
        self.qt.load(self.buffer)
        self.count = self.qt.pageCount()
        if not self.count or self.count != len(self.reader.pages):
            raise ValueError("无法读取完整的 PDF 页目录。")

    def render(self, page, dpi=EDIT_DPI):
        size = self.qt.pagePointSize(page)
        width, height = (math.ceil(v * dpi / 72) for v in (size.width(), size.height()))
        if min(width, height) <= 0 or width * height > 40_000_000:
            raise ValueError("页面尺寸超过渲染范围，请降低分辨率。")
        options = QPdfDocumentRenderOptions()
        options.setRenderFlags(options.RenderFlag.Annotations)
        image = self.qt.render(page, QSize(width, height), options)
        if image.isNull():
            raise ValueError(f"第 {page + 1} 页渲染失败。")
        return opaque(image)

    def editing_image(self,page):
        # Bound unusually large drawing sheets before allocating their editable bitmap.
        size = self.qt.pagePointSize(page)
        dpi = min(PAGE_EDIT_DPI, 72 * math.sqrt(24_000_000 / (size.width()*size.height())))
        return self.render(page,dpi)

    def text(self, page):
        # Layout mode retains multi-column spacing used by the editable table preview.
        try:
            value = self.reader.pages[page].extract_text(extraction_mode="layout", layout_mode_space_vertically=False)
        except (ValueError, KeyError, IndexError, NotImplementedError):
            value = ""
        return value if value.strip() else self.qt.getAllText(page).text()

    def has_images(self, index):
        page = self.reader.pages[index]
        try:
            return bool(page.images.keys())
        except ImportError:
            # Inline image decoding may request Pillow; the Qt renderer already supplies its pixels.
            return True

    def save(self, path, changes):
        with output_file(path) as stream:
            stream.write(self.content_data(changes))

    def content_data(self, changes):
        # Native document edits already live in data; bake only subsequent bitmap operations.
        from fastcapture.documents.pdf_content import raster_pages
        return raster_pages(self.data,((index,image,None) for index,image in changes))


def opaque(image):
    white = QImage(image.size(), QImage.Format_RGB32)
    white.fill(Qt.white)
    with QPainter(white) as painter:
        painter.drawImage(0, 0, image)
    return white


def difference(original, edited):
    if edited.size() != original.size():
        raise ValueError("PDF 标注必须保持原页大小。")
    edited = opaque(edited)
    delta = original.copy()
    with QPainter(delta) as painter:
        painter.setCompositionMode(QPainter.CompositionMode_Difference)
        painter.drawImage(0, 0, edited)
    mask = delta.createMaskFromColor(QColor(Qt.black).rgb(), Qt.MaskOutColor)
    edited.setAlphaChannel(mask.convertToFormat(QImage.Format_Grayscale8))
    return edited
