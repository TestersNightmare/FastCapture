"""Build a pixel selection from every enclosed part of a hand-drawn contour."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QBitmap,QImage,QPainter,QPainterPath,QPolygonF,QRegion

def freehand_path(points):
    path=QPainterPath()
    if len(points)<3:
        return path
    polygon=QPolygonF(points)
    bounds=polygon.boundingRect().toAlignedRect().adjusted(-2,-2,3,3)
    # Only the background reachable from the padded exterior is removed. This includes
    # overlaps traced in opposite directions, which both ordinary polygon fill rules can cancel.
    outline=QImage(bounds.size(),QImage.Format.Format_RGB32)
    outline.fill(Qt.GlobalColor.white)
    with QPainter(outline) as painter:
        painter.translate(-bounds.topLeft())
        painter.setPen(Qt.GlobalColor.black)
        painter.drawPolygon(polygon)
    region=QRegion(QBitmap.fromImage(outline.createHeuristicMask())).translated(bounds.topLeft())
    path.addRegion(region)
    return path.simplified()
