"""Exchange ordinary PNG images and editable FastCapture objects on the OS clipboard."""
import json
from uuid import uuid4
from PySide6.QtCore import Qt,QMimeData,QPoint,QRect
from PySide6.QtGui import QImage,QPainter
from PySide6.QtWidgets import QApplication
from pathlib import Path
from fastcapture.documents.document import checked_mark,draw_mark,mark_bounds,png

OBJECT = "application/x-fastcapture-object-v1"
ORIGIN = "application/x-fastcapture-origin-v1"
COPY_ID = "application/x-fastcapture-copy-id"

def write_pixels(image,origin=QPoint(),mark=None):
    mime=QMimeData()
    mime.setImageData(image)
    # PNG preserves alpha in Windows apps which only read opaque CF_BITMAP otherwise.
    mime.setData("image/png",png(image))
    mime.setData(ORIGIN,f"{origin.x()},{origin.y()}".encode("ascii"))
    if mark is not None:
        mime.setData(OBJECT,json.dumps(mark,ensure_ascii=False).encode("utf-8"))
    token=uuid4().bytes
    mime.setData(COPY_ID,token)
    clipboard=QApplication.clipboard()
    clipboard.setMimeData(mime)
    # Some platforms expose an adapter; a fresh token also distinguishes a rejected repeat cut.
    published=clipboard.mimeData()
    return published is mime or (published is not None and bytes(published.data(COPY_ID))==token)

def write_object(mark,underlay):
    pad=max(4,mark["width"]*5)
    bounds=mark_bounds(mark)
    if mark["kind"]=="bitmap":
        # Preserve the bitmap's precise dimensions when copying it into another application.
        box=bounds.toAlignedRect().intersected(underlay.rect())
    else:
        box=bounds.adjusted(-pad,-pad,pad,pad).toAlignedRect().intersected(underlay.rect())
    if box.isEmpty():
        return False
    from fastcapture.documents.document import EFFECTS
    if mark["kind"] in EFFECTS:
        from fastcapture.documents.document import flatten
        stamp=flatten(underlay,[mark]).copy(box)
    else:
        stamp=QImage(box.size(),QImage.Format.Format_ARGB32_Premultiplied)
        stamp.fill(Qt.GlobalColor.transparent)
        with QPainter(stamp) as p:
            p.translate(-box.topLeft())
            draw_mark(p,mark)
    return write_pixels(stamp,box.topLeft(),mark)

def paste_mark(target=None,in_place=False,visible=None):
    from fastcapture.editor.drawing import bitmap_mark
    clip=QApplication.clipboard()
    mime=clip.mimeData()
    if mime is None:
        return None
    origin=None
    if mime.hasFormat(ORIGIN):
        try:
            x,y=map(int,bytes(mime.data(ORIGIN)).split(b","))
            origin=QPoint(x,y)
        except (ValueError,OverflowError):
            pass
    if mime.hasFormat(OBJECT):
        try:
            data=bytes(mime.data(OBJECT))
            mark=checked_mark(json.loads(data)) if len(data)<=256*1024*1024 else None
        except (ValueError,KeyError,TypeError,OverflowError):
            mark=None
        if mark:
            box=mark_bounds(mark).topLeft().toPoint()
            dest=box if in_place else (target if target is not None else box+QPoint(8,8))
            if not in_place and target is None and visible and not visible.contains(dest):
                dest=visible.center()-mark_bounds(mark).toAlignedRect().center()+box
            delta=dest-box
            return dict(mark,points=[[x+delta.x(),y+delta.y()] for x,y in mark["points"]])
    image=QImage.fromData(mime.data("image/png"),"PNG") if mime.hasFormat("image/png") else QImage()
    if image.isNull():
        image=clip.image()
    if image.isNull() and mime.hasUrls():
        # Explorer copies a file URL instead of putting bitmap data on the clipboard.
        from fastcapture.documents.document import READ,load_file,flatten
        for url in mime.urls():
            path=Path(url.toLocalFile())
            if url.isLocalFile() and path.suffix.lower() in READ:
                try:
                    image=flatten(*load_file(path))
                    break
                except (ValueError,OSError):
                    continue
    if image.isNull():
        return None
    dest=origin if in_place and origin is not None else target
    if dest is None and visible is not None:
        dest=visible.center()-image.rect().center()
    dest=dest if dest is not None else QPoint()
    return bitmap_mark(image,dest.x(),dest.y())
