"""Dark structural colors and wallpaper accents from icon/DESIGN_STYLE_REFERENCE.md."""
from functools import lru_cache
import os
from fastcapture.paths import RESOURCE_ROOT
from pathlib import Path
import winreg

from PySide6.QtCore import QSize, Qt, QSettings
from PySide6.QtGui import QColor, QFont, QImageReader, QPalette

BG0, BG1, BG2, BG3 = "#14161b", "#1b1e25", "#232733", "#2b3040"
TEXT, MUTED, BORDER = "#e8eaf0", "#9aa1b2", "#333a4a"
FALLBACK = ("#5b9bd5", "#6fa8dc", "#3a6bc9", "#2e4a7a")


def image_accents(image):
    if image.isNull():
        return FALLBACK
    sample = image.scaled(72, 40, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    weights, hues = [0.0]*24, [0.0]*24
    for y in range(sample.height()):
        for x in range(sample.width()):
            hue, saturation, value, alpha = sample.pixelColor(x, y).getHsvF()
            if hue < 0 or saturation < .18 or value < .18 or alpha < .5:
                continue
            group = min(23, int(hue*24))
            weight = saturation*value
            weights[group] += weight
            hues[group] += weight*hue
    best = max(range(24), key=weights.__getitem__)
    if not weights[best]:
        return FALLBACK
    hue = hues[best]/weights[best]
    return tuple(QColor.fromHsvF(hue, s, v).name() for s,v in
                 ((.50,.90),(.42,.97),(.55,.55),(.50,.34)))


@lru_cache(maxsize=1)
def accents():
    candidates = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop") as key:
            candidates.append(Path(os.path.expandvars(winreg.QueryValueEx(key, "WallPaper")[0])))
    except OSError:
        pass
    candidates.append(Path(os.environ.get("APPDATA",""))/"Microsoft/Windows/Themes/TranscodedWallpaper")
    for path in candidates:
        if path.is_file():
            reader = QImageReader(str(path))
            reader.setDecideFormatFromContent(True)
            reader.setScaledSize(QSize(72,40))
            image = reader.read()
            if not image.isNull():
                return image_accents(image)
    return FALLBACK


def interface_font():
    font = QFont("Microsoft YaHei UI")
    font.setFamilies(["Microsoft YaHei UI", "Segoe UI", "Microsoft YaHei"])
    font.setPixelSize(13)
    return font


def palette(mode="dark"):
    # Two primary surfaces per mode: page/canvas and the surrounding controls.
    page,panel,hover,text,muted,border=(("#e8eaed","#d8dbe0","#c9ced5","#20242c","#586271","#9fa8b4")
        if mode=="light" else (BG0,BG1,BG3,TEXT,MUTED,BORDER))
    accent, light, dim, row = accents()
    if mode=="light":
        hue=QColor(accent).hsvHue()
        accent=QColor.fromHsv(hue,170,106).name()
        light=QColor.fromHsv(hue,150,126).name()
        row=QColor.fromHsv(hue,61,233).name()
    p = QPalette()
    for role, color in {
        "Window":page, "WindowText":text, "Base":page, "AlternateBase":panel, "Text":text,
        "Button":panel, "ButtonText":text, "Highlight":row, "HighlightedText":text,
        "Light":hover, "Midlight":page, "Mid":border, "Dark":page, "Shadow":"#000000",
        "ToolTipBase":hover, "ToolTipText":text, "Link":accent, "LinkVisited":light,
        "Accent":accent, "PlaceholderText":muted, "BrightText":"#ffffff"
    }.items():
        p.setColor(getattr(QPalette.ColorRole,role), QColor(color))
    for role in (QPalette.Text,QPalette.ButtonText,QPalette.WindowText):
        p.setColor(QPalette.Disabled,role,QColor(muted))
    return p


def apply_theme(app,mode=None):
    settings=QSettings()
    if mode is None:
        mode=settings.value("ui/theme","dark")
    else:
        settings.setValue("ui/theme",mode)
    mode="light" if mode=="light" else "dark"
    previous=app.palette()
    app.setProperty("fcThemeMode",mode)
    app.setPalette(palette(mode))
    app.setStyleSheet(STYLES + CONTROL_GEOMETRY + (LIGHT_ARROWS if mode=="light" else DARK_CONTROLS))
    if previous!=app.palette():
        from fastcapture.ui.icons import refresh_icons
        refresh_icons(app)
    return mode


STYLES = """
QMainWindow,QDialog {background:palette(window);}
QWidget#fcTitle,QWidget#fcPanel {background:palette(button);border:1px solid black;}
QWidget#fcTitle {border:0;border-bottom:1px solid palette(mid);}
QWidget#fcTitle QToolButton {border:0;border-left:1px solid palette(mid);padding:0;}
QLabel#fcFileTitle {padding:0 8px;color:palette(window-text);}
QToolBar,QMenuBar,QStatusBar {background:palette(button);border:0;spacing:0;padding:0;}
QPushButton,QToolButton {background:palette(button);color:palette(button-text);border:1px solid black;border-radius:0;padding:3px 6px;}
QToolButton {padding:2px;border:1px solid palette(mid);}
QWidget#fcTitle QToolButton#fcLogoMenu {padding:0;border:0;}
QToolBar {border:1px solid palette(mid);}
QWidget#fcPropertyBody,QScrollArea#fcPropertyScroll {background:palette(button);border:0;}
QWidget#fcProperties {background:palette(button);border:0;border-top:1px solid palette(mid);}
QLabel#fcToolName {color:palette(link);font-weight:600;}
QPushButton:hover,QToolButton:hover,QMenuBar::item:selected {background:palette(light);}
QPushButton:checked,QToolButton:checked,QPushButton:pressed,QToolButton:pressed,QMenuBar::item:pressed {background:palette(highlight);color:palette(highlighted-text);}
QPushButton:focus,QToolButton:focus {border-color:palette(link);}
QPushButton:disabled,QToolButton:disabled,QMenu::item:disabled {color:palette(placeholder-text);}
QToolButton#fcClose:hover {background:#c0392b;}
QToolButton::menu-indicator,QMenu::indicator {image:none;width:0;height:0;}
QMenu {padding:1px;background:palette(base);color:palette(text);border:1px solid black;}
QLabel#fcMenuTitle {padding-left:6px;background:palette(button);color:palette(button-text);border-bottom:1px solid palette(mid);}
/* The menu owns the outline; each cell owns only its top and interior left seam. */
QMenu#fcFixedRegionMenu {padding:0;}
QWidget#fcRegionGrid QLabel {background:palette(button);color:palette(button-text);border:0;}
QWidget#fcRegionGrid QLabel[topEdge="true"] {border-top:1px solid palette(mid);}
QWidget#fcRegionGrid QPushButton,QWidget#fcRegionGrid QSpinBox {
    margin:0;padding:2px;border:0;border-top:1px solid palette(mid);background-clip:border;}
QWidget#fcRegionGrid *[leftEdge="true"] {border-left:1px solid palette(mid);}
QWidget#fcRegionGrid QPushButton:focus,QWidget#fcRegionGrid QSpinBox:focus {border-top-color:palette(link);}
QMenu::item {padding:5px 10px;border-bottom:1px solid palette(window);}
QMenu::item:selected {background:palette(light);color:palette(text);}
QMenu::item:checked {background:palette(highlight);color:palette(highlighted-text);}
QMenu::separator {height:1px;background:black;}
QLineEdit,QTextEdit,QPlainTextEdit,QSpinBox,QDoubleSpinBox,QComboBox,QAbstractItemView {background:palette(base);color:palette(text);border:1px solid palette(mid);}
QLineEdit:focus,QTextEdit:focus,QPlainTextEdit:focus,QSpinBox:focus,QDoubleSpinBox:focus,QComboBox:focus {border-color:palette(link);}
QTabBar::tab {background:palette(button);color:palette(text);padding:4px 8px;border:0;border-right:1px solid black;border-bottom:1px solid black;}
QTabBar::tab:selected {background:palette(highlight);}
QHeaderView::section {background:palette(base);color:palette(text);padding:4px;border:0;border-right:1px solid black;border-bottom:1px solid black;}
QToolTip {background:palette(light);color:palette(text);border:1px solid palette(mid);padding:3px;}
QSplitter::handle,QProgressBar::chunk {background:palette(highlight);}
QStatusBar {border-top:1px solid palette(mid);}

/* The rail owns the outside edge. Touching cells own only their shared trailing divider. */
QWidget#fcEditorGrid,QStackedWidget#fcEditorOptions {background:palette(button);border:0;}
QStackedWidget#fcEditorOptions {border-bottom:1px solid palette(mid);}
QWidget#fcEditorGrid QToolButton,QWidget#fcLayerActions QPushButton,QWidget#fcLayerAmounts QSpinBox {
    padding:0;margin:0;border:0;background-clip:border;border-radius:0;border-right:1px solid palette(mid);}
QWidget#fcEditorGrid QToolButton,QWidget#fcLayerAmounts QSpinBox {border-bottom:1px solid palette(mid);}
QWidget#fcLayerAmounts QSpinBox,QWidget#fcLayerActions QPushButton {border-top:1px solid palette(mid);}
QWidget#fcEditorGrid QToolButton[fcLastColumn="true"],QWidget#fcLayerAmounts QSpinBox[fcLastColumn="true"],
QWidget#fcLayerActions QPushButton[fcLastColumn="true"] {border-right:0;}
QListWidget#fcCompactLayers {border:0;outline:0;show-decoration-selected:1;}
QListWidget#fcCompactLayers::item {padding:0;margin:0;border:0;}
QListWidget#fcCompactLayers::item:selected {background:palette(highlight);color:palette(highlighted-text);}
QStackedWidget#fcEditorOptions QPushButton,QStackedWidget#fcEditorOptions QSpinBox,
QStackedWidget#fcEditorOptions QComboBox {border:1px solid palette(mid);background-clip:border;border-radius:0;}
QStackedWidget#fcEditorOptions QSpinBox:focus,QStackedWidget#fcEditorOptions QComboBox:focus,
QStackedWidget#fcEditorOptions QPushButton:focus {border-color:palette(link);}
QStackedWidget#fcEditorOptions QToolButton[fcChoiceFirst] {margin:0;background-clip:border;border:1px solid palette(mid);border-left:0;}
QStackedWidget#fcEditorOptions QToolButton[fcChoiceFirst="true"] {border-left:1px solid palette(mid);}
QWidget#fcEditorGrid QToolButton:checked,QWidget#fcEditorGrid QToolButton:pressed,
QStackedWidget#fcEditorOptions QToolButton:checked {background:palette(highlight);color:palette(highlighted-text);}
QWidget#fcLayerActions QPushButton {color:palette(link);}
QWidget#fcLayerActions QPushButton:disabled {color:palette(placeholder-text);}
QWidget#fcLayerAmounts QSpinBox:focus {background:palette(highlight);}
QWidget#fcLayerAmounts QLineEdit {padding:0;border:0;background:transparent;}

QStackedWidget#fcEditorOptions QPushButton#fcParameterAction {border-left:1px solid palette(mid);padding:0 6px;}
QStackedWidget#fcEditorOptions QPushButton#fcParameterAction:hover {background:palette(light);}
QStackedWidget#fcEditorOptions QPushButton#fcParameterAction:pressed {background:palette(highlight);}

/* File chooser chrome shares one boundary per row and per adjacent control. */
QFileDialog QLabel#lookInLabel,QFileDialog QLabel#fileNameLabel,QFileDialog QLabel#fileTypeLabel {
    background:palette(button);padding:0 8px;border:0;border-bottom:1px solid palette(mid);}
QFileDialog > QToolButton {padding:0;margin:0;border:0;
    border-left:1px solid palette(mid);border-bottom:1px solid palette(mid);}
QFileDialog QComboBox#lookInCombo,QFileDialog QComboBox#fileTypeCombo,QFileDialog QLineEdit#fileNameEdit {
    padding:0 5px;border:0;border-left:1px solid palette(mid);border-bottom:1px solid palette(mid);}
QFileDialog QLineEdit#fileNameEdit:focus,QFileDialog QComboBox#fileTypeCombo:focus,QFileDialog QComboBox#lookInCombo:focus {
    border-bottom-color:palette(link);}
QFileDialog QDialogButtonBox {background:palette(button);}
QFileDialog QDialogButtonBox QPushButton {padding:0 4px;border:0;border-left:1px solid palette(mid);
    border-right:1px solid palette(mid);border-bottom:1px solid palette(mid);}
QFileDialog QDialogButtonBox QPushButton:default:enabled {background:palette(highlight);color:palette(highlighted-text);}
QFileDialog QDialogButtonBox QPushButton:hover:enabled {background:palette(light);}
QFileDialog QDialogButtonBox QPushButton:pressed:enabled {background:palette(highlight);}
QFileDialog QListView#sidebar,QFileDialog QListView#listView,QFileDialog QTreeView#treeView {
    border:0;border-bottom:1px solid palette(mid);selection-background-color:palette(highlight);selection-color:palette(highlighted-text);}
QFileDialog QSplitter#splitter::handle {background:palette(mid);}

"""

# Fusion lightens native slider handles and spin arrows to white even with a gray Button role.
CONTROL_GEOMETRY = """
QSlider::groove:horizontal {height:4px;background:palette(light);border:1px solid palette(mid);}
QSlider::groove:vertical {width:4px;background:palette(light);border:1px solid palette(mid);}
QSlider::handle:horizontal {width:10px;margin:-4px 0;background:palette(button);border:1px solid palette(link);border-radius:2px;}
QSlider::handle:vertical {height:10px;margin:0 -4px;background:palette(button);border:1px solid palette(link);border-radius:2px;}
QSlider::sub-page:horizontal,QSlider::add-page:vertical {background:palette(highlight);}
QSlider::handle:hover,QSlider::handle:pressed {background:palette(highlight);}
QAbstractSpinBox {padding-right:14px;}
QAbstractSpinBox::up-button,QAbstractSpinBox::down-button {subcontrol-origin:border;width:13px;background:palette(button);border:1px solid palette(mid);}
QAbstractSpinBox::up-button {subcontrol-position:top right;}
QAbstractSpinBox::down-button {subcontrol-position:bottom right;}
QComboBox::drop-down {width:14px;background:palette(button);border-left:1px solid palette(mid);}
"""

LIGHT_ARROWS = """
QAbstractSpinBox::up-arrow {image:url(:/qt-project.org/styles/commonstyle/images/arrow-up-16.png);width:7px;height:7px;}
QComboBox::down-arrow {image:url(:/qt-project.org/styles/commonstyle/images/arrow-down-16.png);width:8px;height:8px;}
QAbstractSpinBox::down-arrow {image:url(:/qt-project.org/styles/commonstyle/images/arrow-down-16.png);width:7px;height:7px;}
"""

# Dark indicators use explicit glyphs because the native black arrows and inactive box disappear on dark panels.
_control_art=(RESOURCE_ROOT/"icon"/"controls").as_posix()
DARK_CONTROLS = """
QAbstractSpinBox,QComboBox,QLineEdit {border-color:palette(placeholder-text);}
QAbstractSpinBox:focus,QComboBox:focus,QLineEdit:focus {border-color:palette(link);}
QAbstractSpinBox::up-arrow {image:url("@art/up.svg");width:9px;height:7px;}
QComboBox::down-arrow,QAbstractSpinBox::down-arrow {image:url("@art/down.svg");width:9px;height:7px;}
QSlider::groove {border-color:palette(placeholder-text);}
QSlider::handle:horizontal,QSlider::handle:vertical {background:palette(placeholder-text);border-color:palette(window-text);}
QSlider::handle:hover,QSlider::handle:pressed {background:palette(link);border-color:palette(window-text);}
QSlider::sub-page:horizontal,QSlider::add-page:vertical {background:palette(link);}
QCheckBox::indicator,QRadioButton::indicator {width:13px;height:13px;background:palette(button);border:1px solid palette(placeholder-text);}
QRadioButton::indicator {border-radius:7px;}
QCheckBox::indicator:checked {image:url("@art/check.svg");background:palette(highlight);border-color:palette(link);}
QRadioButton::indicator:checked {image:url("@art/dot.svg");border-color:palette(link);}
QCheckBox::indicator:hover,QRadioButton::indicator:hover {border-color:palette(window-text);}
QCheckBox::indicator:disabled,QRadioButton::indicator:disabled {border-color:palette(mid);}
""".replace("@art",_control_art)

# Local scope keeps reparented annotation fields styled on the first frame.
PARAMETER_STYLE="""
/* The title and tab rows own the horizontal lines. Each parameter owns its trailing edge. */
QWidget#fcParameterBar,QWidget#fcParameterTabs {background:palette(button);border:0;}
QWidget#fcParameterCell {background:palette(button);border:0;}
QWidget#fcParameterDivider {background:palette(mid);border:0;}
QWidget#fcParameterCell QLabel {background:palette(button);padding:0;border:0;border-right:1px solid palette(mid);}
QWidget#fcParameterBar QPushButton,
QWidget#fcParameterBar QToolButton,
QWidget#fcParameterBar QComboBox {
    background:palette(button);background-clip:border;border:0;border-radius:0;margin:0;padding:0 3px;}
QWidget#fcParameterTabs QToolButton,
QWidget#fcParameterBar QToolButton[fcChoiceFirst],
QWidget#fcParameterBar QComboBox#fcParameterSelector {
    padding:0;border:0;border-right:1px solid palette(mid);}
QWidget#fcParameterBar QToolButton[fcChoiceLast="true"] {border-right:0;}
/* The caption already paints the shared edge with its numeric field. */
QWidget#fcParameterBar QSpinBox {background:palette(base);border:0;}
QWidget#fcParameterBar QToolButton:hover,
QWidget#fcParameterBar QPushButton:hover {background:palette(light);}
QWidget#fcParameterBar QToolButton:checked,
QWidget#fcParameterBar QPushButton:checked,
QWidget#fcParameterBar QToolButton:pressed,
QWidget#fcParameterBar QPushButton:pressed {background:palette(highlight);color:palette(highlighted-text);}
QWidget#fcParameterBar QSpinBox:focus {background:palette(highlight);}
"""
