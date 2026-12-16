"""Original square line icons. Paths share a 32-unit grid and a theme accent."""
from fastcapture.paths import RESOURCE_ROOT
from pathlib import Path
from functools import lru_cache
from PySide6.QtCore import Qt, QByteArray
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QGuiApplication
from PySide6.QtSvg import QSvgRenderer


PATHS = {
    # Compact tool faces share their silhouettes with menu entries and on-canvas cursors.
    # Status-bar choices use the same thin outlines as the tool that owns them.
    "edge_top":"M5 12V6h22v6 M8 9h16",
    "edge_bottom":"M5 20v6h22v-6 M8 23h16",
    "edge_left":"M12 5H6v22h6 M9 8v16",
    "edge_right":"M20 5h6v22h-6 M23 8v16",
    "select_replace":"M5 6h21v20H5z",
    "select_add":"M4 5h15v15H4z M20 17h9 M24.5 12.5v9",
    "select_subtract":"M4 5h15v15H4z M20 17h9",
    "select_intersect":"M3 4h17v17H3z M12 12h17v17H12z M13 17l4-4 M15 20l5-5",
    "align_left":"M4 6h23 M4 12h13 M4 18h23 M4 24h13",
    "align_center":"M4 6h24 M9 12h14 M4 18h24 M9 24h14",
    "align_right":"M4 6h23 M14 12h13 M4 18h23 M14 24h13",
    "align_justify":"M4 6h23 M4 12h23 M4 18h23 M4 24h23",
    "move_axes":"M16 3v26 M12 8l4-5 4 5 M12 24l4 5 4-5 M3 16h26 M8 12l-5 4 5 4 M24 12l5 4-5 4",
    "swap_colors":"M4 11h23l-6-6 M28 21H5l6 6",
    "view_rotate":"M7 15a10 10 0 1 1 6 11 M4 10l3 6 6-3 M16 11v7h5",
    "rotate_ccw":"M25 15A10 10 0 0 0 7 9l-2 3 M5 5v7h7 M8 20l8-5 6 8-8 5z",
    "half_turn":"M5 18a11 11 0 1 1 22 0 M22 14l5 5 3-6 M8 24h17",
    "angle":"M4 25h24 M5 25L23 5 M14 25a9 9 0 0 0-3-7",
    "flip_h":"M16 3v26 M4 23l8-14v14z M28 23L20 9v14z",
    "flip_v":"M3 16h26 M8 4l15 8H8z M8 28l15-8H8z",
    "grayscale":"M4 7h24v18H4z M9 8v16 M12 8v16 M15 8v16 M20 8v16",
    "negative":"M16 4a12 12 0 1 0 0 24a12 12 0 1 0 0-24z M16 4v24 M18 7v18 M21 9v14 M24 12v8",
    "spectrum":"M4 26h24 M7 25v-9h4v9 M14 25V6h4v19 M21 25V11h4v14",
    "sepia":"M6 6h20v19H6z M8 21l6-7 5 5 3-3 M3 28h21",
    "ellipse_dash":"M4 16q0-4 3-6 M10 7q4-3 8-2 M21 6q5 2 6 6 M28 16q0 4-3 7 M22 25q-4 3-9 2 M9 25q-4-2-5-6",
    "row_dash":"M3 13h6m3 0h6m3 0h7 M3 18h6m3 0h6m3 0h7",
    "column_dash":"M13 3v6m0 3v6m0 3v7 M18 3v6m0 3v6m0 3v7",
    "magnet":"M6 7v11a10 10 0 0 0 20 0V7h-6v11a4 4 0 0 1-8 0V7z M6 12h6 M20 12h6",
    "quick":"M5 15V8h6 M15 8h7v5 M5 20v5h6 M12 25l5-2L28 9l-4-3-11 14z",
    "gradient":"M4 7h24v18H4z M7 8v16 M9 8v16 M12 8v16 M16 8v16 M21 8v16",
    "smudge":"M8 24q-4-3-3-7l1-3 4 5 8-13q3-4 5 0l-6 11 5-4q5-2 3 3l-6 9q-5 5-11-1z",
    "burn":"M17 3q3 8 8 12 5 12-8 14Q2 28 7 16l4-5q0 7 3 6 3-4 3-14z",
    "sponge":"M6 9q9-7 20 0l2 12q-7 9-23 2z M10 13h2 M18 11h2 M14 19h3 M22 18h2",
    "dart":"M4 27L20 11 M26 5l-4 15-3-8-8-3z","fancy_tip":"M3 27Q16 27 20 12l-5 1L27 4l-1 14-4-4Q17 30 3 27z",
    "triangle":"M16 4L29 27H3z","diamond":"M16 3l13 13-13 13L3 16z","hexagon":"M9 5h14l7 11-7 11H9L2 16z",
    "square_callout":"M4 5h24v16H16l-8 7 2-7H4z",
    "number_square":"M4 4h24v24H4z M13 13l4-3v13 M13 23h8",
    "number_round":"M9 4h14q5 0 5 5v14q0 5-5 5H9q-5 0-5-5V9q0-5 5-5z M12 13l5-3v13",
    "number_diamond":"M16 2l14 14-14 14L2 16z M12 13l5-3v13","number_plain":"M9 12l8-7v22 M9 27h16",
    "dot_arrow":"M6 23a2 2 0 1 0 1 0 M7 23l8-11 10 2 M21 10l5 4-6 3",
    "square_diamond":"M4 21h5v5H4z M9 21l6-12 8 5 M23 11l4 4-4 4-4-4z",
    # Caption glyphs indicate the theme that clicking will activate.
    "sun":"M16 9a7 7 0 1 0 0 14 7 7 0 1 0 0-14 M16 2v4 M16 26v4 M2 16h4 M26 16h4 M6 6l3 3 M23 23l3 3 M26 6l-3 3 M9 23l-3 3",
    "moon":"M15 3C22 3 29 10 28 18C27 29 13 32 4 23C15 21 21 13 15 3Z",
    "mask":"M6 6h20v20H6z M6 12h20 M6 19h20 M12 6v20 M19 6v20 M6 26L26 6",
    "reflect":"M8 13l7-8 8 8z M5 16h22 M8 19h15l-8 8z",
    "sharpen":"M5 24L16 6l11 18z M16 6v18 M17 14l5 9 M17 18l3 5",
    "image_only":"M9 5H5v5 M23 5h4v5 M27 22v5h-5 M10 27H5v-5 M8 22l6-8 5 6 3-4 3 5 M21 10a2 2 0 1 0 4 0 2 2 0 1 0-4 0",
    "elbow":"M6 5v20h21",
    "emoji":"M16 4a12 12 0 1 1 0 24 12 12 0 1 1 0-24z M11 12v1 M21 12v1 M10 19q6 8 12 0",
    "pointer":"M5 4l3 22 5-7 5 9 4-2-5-9 8-1z M23 5v6 M20 8h6",
    "expand":"M4 4h24v24H4z M4 14h14v14 M20 12l5-5 M20 7h5v5",
    "actual":"M4 12l4-3v14 M5 23h6 M15 13v1 M15 19v1 M20 12l4-3v14 M21 23h6",
    "clock":"M5 16a11 11 0 1 0 22 0 11 11 0 1 0-22 0 M16 9v8l6 3",
    "microphone":"M12 8a4 4 0 0 1 8 0v8a4 4 0 0 1-8 0z M8 15a8 8 0 0 0 16 0 M16 23v5 M11 28h10",
    "speaker":"M5 13h5l7-6v18l-7-6H5z M20 12q5 4 0 8 M23 8q9 8 0 16",
    "camera":"M6 10h5l2-4h7l2 4h4v15H6z M12 17a4 4 0 1 0 8 0 4 4 0 1 0-8 0",
    "record":"M7 16a9 9 0 1 0 18 0 9 9 0 1 0-18 0",
    "pause":"M9 7h4v18H9z M19 7h4v18h-4z",
    "play":"M10 6l15 10-15 10z",
    "stop":"M7 7h18v18H7z",
    "gif":"M5 10h19v16H5z M9 6h19v16 M12 14l6 4-6 4z",
    "marquee":"M5 11V6h5 M14 6h4 M22 6h5v5 M27 15v3 M27 21v5h-5 M18 26h-4 M10 26H5v-5 M5 17v-3",
    "zoom_in":"M4 13a9 9 0 1 0 18 0 9 9 0 1 0-18 0 M20 20l7 7 M8 13h10 M13 8v10",
    "zoom_out":"M4 13a9 9 0 1 0 18 0 9 9 0 1 0-18 0 M20 20l7 7 M8 13h10",
    "caption":"M5 6h22v20H5z M5 19h22 M10 22h12","edgefx":"M6 6h18v18l-5-2-4 3-5-3-4 2z M26 10v17H10",
    "rotate":"M6 14a10 10 0 0 1 17-6l3 3 M26 5v6h-6 M8 18l8-6 7 9-8 6z",
    "resize":"M5 12V6h7 M20 6h7v6 M27 20v6h-7 M12 26H5v-6 M11 21l10-10 M15 11h6v6",
    "spotlight":"M5 7h22v18H5z M10 16a6 6 0 1 0 12 0 6 6 0 1 0-12 0",
    "external":"M17 7H6v19h19V15 M15 16L26 5 M19 5h7v7",
    "cut":"M5 22a4 4 0 1 0 8 0 4 4 0 1 0-8 0 M19 22a4 4 0 1 0 8 0 4 4 0 1 0-8 0 M11 19L24 5 M21 19L8 5",
    "paste":"M11 7H6v20h20V7h-5 M12 5h8v5h-8z M11 15h10 M11 20h8",
    "mail":"M4 8h24v17H4z M5 9l11 9L27 9","pdf":"M7 4h13l5 5v19H7z M20 4v6h5 M11 22q5-4 6-11-1 7 5 10-6-3-11 1",
    "combine":"M5 6h17v9H5z M10 18h17v9H10z M5 19v4h3",
    "office":"M8 4h13l5 5v19H8z M20 5v5h6 M11 14l2 9 3-6 3 6 3-9",
    "shadow":"M5 6h17v16H5z M25 10h2v17H10v-2",
    "curve":"M5 24Q12 2 16 15T27 7",
    "curvetext":"M4 18Q15 3 28 15 M10 16l2 8 M8 17l5-2 M18 13l4 7 M18 13l5 1 M20 17l4 1",
    "dimension":"M6 8v17 M26 8v17 M7 16h18 M12 12l-5 4 5 4 M20 12l5 4-5 4",
    "screen": "M5 7h22v15H5z M16 22v4 M11 26h10",
    "window": "M5 8h22v17H5z M5 13h22 M8 10.5h2",
    "object": "M5 8h22v17H5z M5 13h22 M11 17h10v5H11z",
    "region": "M5 13V6h7 M20 6h7v7 M27 20v7h-7 M12 27H5v-7 M10 16h12 M16 10v12",
    "fixed": "M5 9h22v15H5z M9 9v4 M13 9v3 M17 9v4 M21 9v3",
    # Each recorder preset uses the actual proportions within the same square icon.
    "ratio43":"M4 7h24v18H4z", "ratio34":"M7 4h18v24H7z",
    "ratio169":"M4 9.25h24v13.5H4z", "ratio916":"M9.25 4h13.5v24H9.25z",
    "free": "M8 22Q2 16 10 10Q13 2 18 9Q30 6 25 17Q29 24 20 25Q13 29 8 22z",
    "scroll": "M5 6h14l4 4v3 M5 6v20h11 M9 11h7 M9 16h5 M9 21h4 M22 14v12 M16.5 20.5l5.5 6 5.5-6",
    "video": "M5 9h15v15H5z M20 14l7-4v13l-7-4",
    "open": "M4 12V8h9l3 4h12l-4 13H5z M5 14h20",
    "save": "M6 5h17l4 4v18H6z M11 5v8h11V5 M11 26v-8h11v8",
    "copy": "M7 20H5V5h15v3 M10 10h16v17H10z",
    "ocr": "M5 12V6h6 M21 6h6v6 M27 20v6h-6 M11 26H5v-6 M11 12h10 M16 12v9",
    "translate":"M4 9h15 M11 5v4 M15 10q-2 8-9 12 M8 13l7 7 M17 26l5-14 6 14 M19 21h7",
    "draw": "M6 26l2-7L21 6l5 5-13 13z M18 9l5 5 M8 19l5 5",
    "move":"M8 5l16 12-8 1-3 8z",
    "eraser":"M5 20L18 6l9 8-12 13h-4z M10 15l9 8",
    "line":"M6 25L26 7", "arrow":"M6 25L25 7 M13 11l12-4-4 12",
    "doublearrow":"M6 25L25 7 M13 11l12-4-4 12 M10 13L6 25l12-4",
    "blockarrow":"M4 22l11-11-4-4 17-4-4 17-4-4L9 27z",
    "star":"M16 4l3.6 8.1 8.7 1-6.5 6 1.8 8.5-7.6-4.4-7.6 4.4 1.8-8.5-6.5-6 8.7-1z",
    "bracket":"M22 5H11v22h11","brace":"M22 4c-10 0-3 11-13 12 10 1 3 12 13 12",
    "check":"M5 17l7 8L27 7","cross":"M7 7l18 18 M25 7L7 25",
    "polyline":"M5 23l6-15 8 12 8-13", "polygon":"M5 18l7-12 14 4-2 15-12 2z",
    "rect":"M5 8h22v17H5z", "rounded":"M10 8h12q5 0 5 5v7q0 5-5 5H10q-5 0-5-5v-7q0-5 5-5z",
    "ellipse":"M5 16a11 8 0 1 0 22 0 11 8 0 1 0-22 0z",
    "highlight":"M5 10h22v13H5z M8 17h16", "marker":"M6 23l6-8 5 4-7 7H6z M12 15l8-10 7 6-10 9",
    "text":"M6 9V6h20v3 M16 6v20 M11 26h10",
    "callout":"M5 6h22v15H15l-7 6v-6H5z M10 12h12",
    "ovalcallout":"M27 14c0 6-6 9-13 8l-7 5 2-7C-1 13 7 5 16 5c6 0 11 3 11 9z M11 14h10",
    "number":"M5 16a11 11 0 1 0 22 0 11 11 0 1 0-22 0z M12 13l4-3v12 M13 22h7",
    "bucket":"M5 18L15 7l10 11-11 9z M9 8l8 8 M24 20q-5 6 0 7 4-1 0-7z",
    "stamp":"M8 19l5-4-1-5q0-6 4-6t4 6l-1 5 5 4v3H8z M6 26h20",
    "blur":"M16 4q-9 10-9 16a9 8 0 0 0 18 0q0-6-9-16z M12 20q0 3 4 3",
    "mosaic":"M5 5h22v22H5z M5 13h22 M5 20h22 M12 5v22 M20 5v22",
    "lens":"M5 13a8 8 0 1 0 16 0 8 8 0 1 0-16 0z M19 19l8 8 M9 13h8 M13 9v8",
    "crop": "M9 4v19h19 M4 9h19v19",
    "lasso":"M13 23c-7 0-10-3-8-9 2-7 18-12 22-5 3 6-5 12-14 14-4 1-8-1-6-5 4-5 12 2 8 7l-5 4",
    "wand":"M5 27 21 11l3 3L8 30z M8 7v6 M5 10h6 M23 3v5 M21 5h5 M26 20v5 M23 22h6",
    "hand":"M9 16v-5q1-3 3 0v6-10q2-3 3 0v10-12q2-3 3 0v12-10q2-3 3 0v11-7q3-3 3 1v9q-1 8-8 8-6 0-9-6l-4-6q0-4 3-2z",
    "dodge":"M15 22 6 30l-3-3 9-9 M26 7a8 8 0 1 1-15 5 8 8 0 0 1 15-5z",
    "tools": "M6 9h20 M6 16h20 M6 23h20 M12 6v6 M21 13v6 M13 20v6",
    "pin": "M18 3l11 11-3 3-2-2-6 6v4L7 14h4l6-6-2-2z M12.5 19.5 4 28",
    "menu": "M7 10h18 M7 16h18 M7 22h18",
    "settings":"M12.7 8.1 14.1 7.7 14.2 4.4 17.8 4.4 17.9 7.7 19.3 8.1 20.5 8.8 22.9 6.5 25.5 9.1 23.2 11.5 23.9 12.7 24.3 14.1 27.6 14.2 27.6 17.8 24.3 17.9 23.9 19.3 23.2 20.5 25.5 22.9 22.9 25.5 20.5 23.2 19.3 23.9 17.9 24.3 17.8 27.6 14.2 27.6 14.1 24.3 12.7 23.9 11.5 23.2 9.1 25.5 6.5 22.9 8.8 20.5 8.1 19.3 7.7 17.9 4.4 17.8 4.4 14.2 7.7 14.1 8.1 12.7 8.8 11.5 6.5 9.1 9.1 6.5 11.5 8.8z M12 16a4 4 0 1 0 8 0 4 4 0 1 0-8 0z",
    "window_controls":"M5 6h22v19H5z M5 11h22 M8 20h5 M18 15l6 6 M24 15l-6 6",
    "minimize":"M6 7h20v17H6z M10 19h12",
    "maximize":"M6 6h20v20H6z M6 11h20",
    "restore":"M11 9V5h15v16h-4 M6 10h15v16H6z M6 14h15",
    "info":"M16 4.5a11.5 11.5 0 1 1 0 23a11.5 11.5 0 1 1 0-23z M16 10v1 M13.5 15h2.5v7 M13.5 22h5",
    "close":"M6 6h20v20H6z M11 11l10 10 M21 11L11 21",
    # Use the narrow control strip's full icon area without changing other title bars.
    "panel_close":"M3 6L6 3L16 13L26 3L29 6L19 16L29 26L26 29L16 19L6 29L3 26L13 16Z",
    "panel_minimize":"M3 16H29V20H3Z",
    "file_nav_back":"M19 6l-10 10 10 10",
    "file_nav_forward":"M13 6l10 10-10 10",
    "file_nav_parent":"M16 26V6 M7 15l9-9 9 9",
    "file_nav_folder":"M4 11V7h9l3 4h12v14H4z M16 14v8 M12 18h8",
    "file_nav_list":"M5 8h3 M12 8h15 M5 16h3 M12 16h15 M5 24h3 M12 24h15",
    "file_nav_details":"M4 6h24v20H4z M4 12h24 M4 19h24 M13 12v14",
    "prev": "M21 7l-9 9 9 9", "next": "M11 7l9 9-9 9",
    "fit": "M5 12V6h7 M20 6h7v6 M27 20v6h-7 M12 26H5v-6 M11 12h10v8H11z",
    "undo": "M13 5L4 14l9 7v-5c7-1 11 2 14 9 0-11-4-16-14-15z",
    "redo": "M19 5l9 9-9 7v-5c-7-1-11 2-14 9 0-11 4-16 14-15z",
    "smart":"M8 14a8 8 0 0 1 16 0z M11 7L8 3 M21 7l3-4 M12 11h1 M19 11h1 M8 16h16v8H8z M5 16v6 M27 16v6 M12 25v4 M20 25v4",
    "print": "M10 11V5h13v6 M9 22H5V12h22v10h-4 M10 18h13v9H10z",
    "pick": "M7 25l2-6L21 7l5 5-12 12z M17 10l6 6",
}

# Cache regular Qt pixmaps. Qt also draws toolbar icons outside Python event handlers.
_artwork_names = {}

@lru_cache(maxsize=128)
def color_swatch(value):
    # Paint the chosen color beside the caption so white and transparent colors keep a visible button edge.
    pm=QPixmap(16,16)
    pm.fill(Qt.transparent)
    with QPainter(pm) as painter:
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QColor("#858b94"))
        painter.setBrush(QColor(value))
        painter.drawEllipse(2,2,11,11)
        if QColor(value).alpha()==0: painter.drawLine(4,11,11,4)
    return QIcon(pm)


def save_question_pixmap(dialog):
    # Render on transparency at the dialog's display scale and use the same accent as the caption.
    ratio=dialog.devicePixelRatioF()
    side=round(48*ratio)
    pixmap=QPixmap(side,side)
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.transparent)
    color=dialog.palette().link().color()
    with QPainter(pixmap) as painter:
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(color,4.2,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
        curve=QPainterPath()
        curve.moveTo(13,14)
        curve.cubicTo(14,1,36,1,36,14)
        curve.cubicTo(36,23,24,23,24,31)
        painter.drawPath(curve)
        painter.setPen(Qt.NoPen)
        painter.setBrush(color)
        painter.drawEllipse(21,37,6,6)
    return pixmap


# Native tool ids follow PhotoCraft's tool_commands.rs. Custom annotation geometries keep their own silhouettes.
EDITOR_ART={
    "move":"move","move_axes":"move","marquee":"square-dashed","ellipse_dash":"ellipse-dashed",
    "row_dash":"marquee-row","column_dash":"marquee-column","lasso":"lasso","polygon":"pentagon",
    "magnet":"lasso-magnetic","wand":"wand-sparkles","quick":"quick-selection","object":"square-dashed-mouse-pointer",
    "crop":"crop","eraser":"eraser","draw":"pencil","stamp":"stamp",
    "mosaic":"grid-3x3","bucket":"paint-bucket","gradient":"gradient-tool","blur":"droplet",
    "sharpen":"triangle","smudge":"pointer","dodge":"lollipop","burn":"flame",
    "sponge":"cloud","hand":"hand","view_rotate":"compass","text":"type",
    "curvetext":"text-warp","callout":"message-square","rect":"rectangle-horizontal","ellipse":"circle",
    "diamond":"diamond","star":"star","zoom_in":"zoom-in","zoom_out":"zoom-out",
    "rotate":"rotate-cw","rotate_ccw":"rotate-ccw","sun":"sun","pick":"pipette",
    "undo":"undo-2","redo":"redo-2","swap_colors":"arrow-left-right","copy":"copy",
    "curve":"spline","select_replace":"path-op-new-layer","select_add":"path-op-combine","select_subtract":"path-op-subtract",
    "select_intersect":"path-op-intersect","align_left":"align-left","align_right":"align-right","align_center":"align-center",
    "align_justify":"align-justify","edge_top":"align-edge-top","edge_bottom":"align-edge-bottom","edge_left":"align-edge-left",
    "edge_right":"align-edge-right","triangle":"triangle","fit":"maximize-2",
}
def editor_icon(name):
    return icon("editor/"+name)

@lru_cache(maxsize=256)
def editor_art(name,accent):
    source=EDITOR_ART.get(name)
    if source:
        svg=(RESOURCE_ROOT/"icon/controls/photocraft"/(source+".svg")).read_bytes()
        svg=svg.replace(b"currentColor",accent.encode()).replace(b'="#000"',b'="'+accent.encode()+b'"')
        # Match the 32-unit command glyph weight on PhotoCraft's 24-unit grid.
        if b'viewBox="0 0 24 24"' in svg:
            svg=svg.replace(b'stroke-width="2"',b'stroke-width="1.35"')
    else:
        solid=name.startswith("solid_")
        path=PATHS[name.removeprefix("solid_")]
        fill=accent if solid else "none"
        # Match the acute ends of the corresponding canvas tools at toolbar and cursor sizes.
        sharp=name in ("arrow","doublearrow","dart","solid_dart","blockarrow")
        cap,join=("butt","miter") if sharp else ("round","round")
        svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><path d="{path}" fill="{fill}" stroke="{accent}" stroke-width="1.8" stroke-linecap="{cap}" stroke-linejoin="{join}"/></svg>'.encode()
    renderer=QSvgRenderer(QByteArray(svg))
    result=QIcon()
    for size in (16,24,32,48,64,96):
        pix=QPixmap(size,size)
        pix.fill(Qt.transparent)
        with QPainter(pix) as painter:renderer.render(painter)
        result.addPixmap(pix)
    return result


@lru_cache(maxsize=128)
def parameter_symbol(label,accent):
    from PySide6.QtGui import QFont
    # Fit the ink itself; platform font bearings can visibly offset triangles and dashed samples.
    font=QFont(QGuiApplication.font())
    font.setPixelSize(32)
    shape=QPainterPath()
    shape.addText(0,0,font,label)
    bounds=shape.boundingRect()
    result=QIcon()
    for size in (32,64,96):
        pix=QPixmap(size,size)
        pix.fill(Qt.transparent)
        with QPainter(pix) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            scale=size*0.76/max(1,bounds.width(),bounds.height())
            painter.translate(size/2,size/2)
            painter.scale(scale,scale)
            painter.translate(-bounds.center())
            painter.fillPath(shape,QColor(accent))
        result.addPixmap(pix)
    return result


def icon(name):
    if name=="brand":
        # The window, tray and executable use the same supplied application artwork.
        return QIcon(str(RESOURCE_ROOT/"icon"/"logo.png"))
    palette=QGuiApplication.palette()
    accent=palette.link().color().name()
    if name.startswith("editor/"):artwork=editor_art(name[7:],accent)
    elif name.startswith("symbol/"):artwork=parameter_symbol(name[7:],accent)
    elif name.startswith("palette/"):artwork=palette_count_art(int(name[8:]),accent)
    else:artwork=glyph_icon(name,accent,palette.placeholderText().color().name())
    _artwork_names[artwork.cacheKey()]=name
    return artwork


@lru_cache(maxsize=256)
def glyph_icon(name,accent,muted_color):
    # Menus, capture buttons and browser commands use the same stroke ink as editor tools.
    solid=name.startswith("solid_")
    if solid:name=name.removeprefix("solid_")
    path=PATHS[name]
    if name=="scroll":
        artwork=(f'<path d="M5 4.5h14l5 5V26H5z M19 5v5h5 M8 10h7 M8 14h7 M8 18h5" fill="none" stroke="{accent}" stroke-width="1.8"/>'
                 f'<path d="M18.5 13h5v7h4.5l-7 8-7-8h4.5z" fill="{accent}"/>')
    else:
        fill=accent if solid else "none"
        artwork=f'<path d="{path}" fill="{fill}" stroke="{accent}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
    <!-- The button supplies the outer boundary and interaction background. -->
    {artwork}
    </svg>'''
    renderer = QSvgRenderer(QByteArray(svg.encode()))
    result = QIcon()
    for size in (16, 20, 24, 28, 32, 48, 64, 128, 256):
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pm)
        renderer.render(painter)
        painter.end()
        result.addPixmap(pm)
        if name.startswith("file_nav_"):
            # Keep disabled navigation recognizable on dark surfaces without Qt's embossed black glyph.
            muted=pm.copy()
            with QPainter(muted) as painter:
                painter.setCompositionMode(QPainter.CompositionMode_SourceIn)
                painter.fillRect(muted.rect(),QColor(muted_color))
            result.addPixmap(muted,QIcon.Disabled)
    return result


def palette_size_icon(count):
    return icon(f"palette/{count}")

@lru_cache(maxsize=64)
def palette_count_art(count,accent):
    # The palette levels remain distinguishable even at the 16-pixel menu size.
    pm=QPixmap(32,32)
    pm.fill(Qt.transparent)
    with QPainter(pm) as p:
        p.setPen(QColor(accent))
        font=p.font()
        font.setPixelSize(15 if count>=100 else 18)
        p.setFont(font)
        p.drawText(pm.rect(),Qt.AlignCenter,str(count))
        p.drawLine(4,27,27,27)
    return QIcon(pm)


def refresh_icons(app):
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QAbstractButton,QComboBox
    from fastcapture.ui.option_widgets import symbol
    symbol.cache_clear()
    def refresh(item):
        name=_artwork_names.get(item.icon().cacheKey())
        if name: item.setIcon(icon(name))
    for window in app.topLevelWidgets():
        for action in window.findChildren(QAction):
            refresh(action)
    for widget in app.allWidgets():
        if isinstance(widget,QAbstractButton):
            refresh(widget)
        elif isinstance(widget,QComboBox):
            for i in range(widget.count()):
                name=_artwork_names.get(widget.itemIcon(i).cacheKey())
                if name: widget.setItemIcon(i,icon(name))
