import os, sys, ctypes
from pathlib import Path
from tempfile import TemporaryDirectory
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from PySide6.QtCore import Qt,QSettings,QPoint,QRect,QSize
from PySide6.QtGui import QImage,QColor
from PySide6.QtWidgets import (QApplication,QFileDialog,QColorDialog,QInputDialog,QMessageBox,QDialog,
                               QVBoxLayout,QLabel,QLineEdit,QToolButton,QPushButton)
from PySide6.QtTest import QTest
QApplication.setAttribute(Qt.AA_DontUseNativeDialogs)
app=QApplication([])
app.setQuitOnLastWindowClosed(False)
from fastcapture.ui.ui_theme import STYLES,palette,image_accents,FALLBACK
from fastcapture.ui.window_chrome import install
from fastcapture.app.application import Controller
from fastcapture.viewer.viewer import EditingWindow
from fastcapture.viewer.workspaces import EditorHost
from fastcapture.ui.icons import icon
import fastcapture.integrations.windows as windows
def die(kind,err,trace):
    sys.__excepthook__(kind,err,trace)
    os._exit(6)
sys.excepthook=die
def left():
    s,=[s for s in app.screens() if s!=app.primaryScreen() and s.geometry().right()<app.primaryScreen().geometry().left()]
    return s
area=left().availableGeometry()
for s in app.screens():
    s.geometryChanged.connect(lambda *_:os._exit(3))
    s.availableGeometryChanged.connect(lambda *_:os._exit(3))
for sig in (app.screenRemoved,app.screenAdded,app.primaryScreenChanged):
    sig.connect(lambda *_:os._exit(3))
def place(w):
    w.setScreen(left())
    w.ensurePolished()
    w.adjustSize()
    w.resize(w.size().boundedTo(area.size()-QSize(80,80)))
    w.move(area.center()-w.rect().center())
    assert area.contains(w.frameGeometry()),(w,w.frameGeometry())
def inside(w):
    assert area.contains(w.frameGeometry()) and w.screen()==left(),(w,w.frameGeometry())
def hit(w,pos):
    g=w.mapToGlobal(pos)
    assert area.contains(g)
    # WM_NCHITTEST uses the actual native client origin on a scaled display.
    bounds=windows.client_bounds(int(w.winId()))
    x=bounds.x()+round(pos.x()*w.devicePixelRatioF())
    y=bounds.y()+round(pos.y()*w.devicePixelRatioF())
    return ctypes.windll.user32.SendMessageW(ctypes.c_void_p(w.winId()),0x84,0,((y&65535)<<16)|(x&65535))
app.setStyle("Fusion")
from fastcapture.ui.ui_theme import interface_font
app.setFont(interface_font())
app.setPalette(palette())
app.setStyleSheet(STYLES)
app.setWindowIcon(icon("brand"))
install(app)
from fastcapture.ui.option_widgets import MenuArtwork
art=MenuArtwork(app)
app.installEventFilter(art)
im=QImage(200,100,QImage.Format_RGB32)
im.fill(QColor("red"))
assert image_accents(im)!=FALLBACK
im.fill(QColor("gray"))
assert image_accents(im)==FALLBACK
temp=TemporaryDirectory()
QSettings.setDefaultFormat(QSettings.IniFormat)
QSettings.setPath(QSettings.IniFormat,QSettings.UserScope,temp.name)
app.setOrganizationName("FrameTests")
app.setApplicationName("FastCaptureFrame")
ctl=Controller(True)
host=EditorHost(ctl)
ctl.host=host
place(host)
host.resize(1130,720)
host.move(area.center()-host.rect().center())
assert area.contains(host.frameGeometry())
im=QImage("icon/logo.png")
ed=ctl.edit(im,path=None)
QTest.qWait(150)
inside(host)
assert host.y()==area.top()
host.move(area.center()-host.rect().center())
assert host.windowFlags()&Qt.FramelessWindowHint
assert host.caption.height()==29 and host.caption.logo.size()==host.caption.maximize.size()
assert hit(host,QPoint(1,200))==1,hit(host,QPoint(1,200))
assert hit(host,host.caption.title.mapTo(host,host.caption.title.rect().center()))==1
assert hit(host,host.caption.maximize.mapTo(host,host.caption.maximize.rect().center()))==1
assert host.caption.logo.menu() is ed.logo_menu
assert {"在文件夹中显示","关闭标签页"} <= {a.text() for a in ed.logo_menu.actions()}
assert host.caption.settings_button.menu() is ctl.menu
assert host.caption.title.text()=="FastCapture"
gear=host.caption.settings_button
minimize=next(b for b in host.caption.findChildren(QToolButton) if b.accessibleName()=="最小化")
assert gear.size()==minimize.size()==host.caption.maximize.size()
assert gear.geometry().topRight()+QPoint(1,0)==minimize.geometry().topLeft()
assert not ed.menus.actions()
assert host._fc_outline.grip_visible
assert hit(host,QPoint(host.width()-9,host.height()-9))==1
grip_image=host._fc_outline.grip.grab().toImage()
assert grip_image.pixelColor(grip_image.width()-3,grip_image.height()-3).name()==host.palette().link().color().name()
from PySide6.QtCore import QRectF,QEvent,QPointF
from PySide6.QtGui import QMouseEvent
def drag(handle,delta,resize=False):
    target=handle.window()
    before=target.geometry()
    pos=handle.mapToGlobal(handle.rect().center())
    assert area.contains(pos) and area.contains(pos+delta)
    assert target.childAt(target.mapFromGlobal(pos)) is handle,(target,handle,target.childAt(target.mapFromGlobal(pos)))
    for kind,point,button,buttons in (
        (QEvent.MouseButtonPress,pos,Qt.LeftButton,Qt.LeftButton),
        (QEvent.MouseMove,pos+delta,Qt.NoButton,Qt.LeftButton),
        (QEvent.MouseButtonRelease,pos+delta,Qt.LeftButton,Qt.NoButton)):
        local=handle.mapFromGlobal(point)
        app.sendEvent(handle,QMouseEvent(kind,QPointF(local),QPointF(point),button,buttons,Qt.NoModifier))
    expected=QRect(before)
    if resize: expected.setSize(before.size()+QSize(delta.x(),delta.y()))
    else: expected.translate(delta)
    assert target.geometry()==expected,(target.geometry(),expected)
    assert QWidget.mouseGrabber() is not handle
    inside(target)
from PySide6.QtWidgets import QWidget
drag(host._fc_outline.grip,QPoint(32,18),True)
drag(host._fc_outline.grip,QPoint(-32,-18),True)
drag(host.caption.title,QPoint(9,-8))
from fastcapture.ui.ui_theme import apply_theme
for mode in ["light","dark"]:
    previous=host.grab().toImage().pixelColor(4,host.height()-6)
    ctl.theme_menu.actions()[1 if mode=="light" else 0].trigger()
    app.processEvents()
    assert QSettings().value("ui/theme")==mode and apply_theme(app)==mode
    assert ed.canvas.backgroundBrush().color()==app.palette().window().color()
    assert previous!=host.grab().toImage().pixelColor(4,host.height()-6)
    host.grab().save("build/preview-mode-"+mode+".png")
pop=ctl.theme_menu
pop.popup(area.center())
QTest.qWait(60)
assert pop.actionGeometry(pop.actions()[0]).top()>pop._fc_menu_title.geometry().bottom(),(pop.actionGeometry(pop.actions()[0]),pop._fc_menu_title.geometry())
drag(pop._fc_menu_title,QPoint(21,15))
action=pop.actions()[1]
QTest.mouseClick(pop,Qt.LeftButton,pos=pop.actionGeometry(action).center())
assert QSettings().value("ui/theme")=="light" and not pop.isVisible()
ctl.theme_menu.actions()[0].trigger()

from PySide6.QtGui import QPainter,QPainterPath
from fastcapture.editor.canvas import paint_selection
region=QPainterPath()
region.addRect(QRectF(4,4,12,12))
probe=QImage(24,24,QImage.Format_ARGB32)
probe.fill(Qt.white)
original=probe.copy()
with QPainter(probe) as painter:
    paint_selection(painter,region)
assert probe==original
with QPainter(probe) as painter:
    paint_selection(painter,region,backdrop=probe.rect())
assert probe.pixelColor(4,4)==QColor(Qt.white) and probe.pixelColor(16,4)==probe.pixelColor(0,0)
host.grab().save("build/preview-fastcapture-frame.png")
# The target HWND is already centered on the verified secondary monitor.
normal=host.geometry()
QTest.mouseClick(host.caption.maximize,Qt.LeftButton)
QTest.qWait(80)
assert not host._fc_outline.grip_visible
assert host.isMaximized() and left().geometry().contains(host.frameGeometry()),host.frameGeometry()
QTest.mouseClick(host.caption.maximize,Qt.LeftButton)
QTest.qWait(80)
assert not host.isMaximized() and host.geometry()==normal,(host.geometry(),normal)

print("Browser",host.size(),host.caption.size(),flush=True)
editing=EditingWindow(app=ctl,image=im,screen=left())
from fastcapture.ui.print_dialog import PrintDialog
from PySide6.QtPrintSupport import QPrinter
printer=QPrinter()
printing=PrintDialog(printer,host,3)
from fastcapture.app.shortcuts import ShortcutDialog
from fastcapture.integrations.smart_edit import ImageEditDialog
from fastcapture.editor.edit_dialogs import Parameters,ResizeDialog,CloneDialog
from fastcapture.integrations.gemini_settings import GeminiSettings
from fastcapture.integrations.ocr import OcrDialog
from fastcapture.capture.screen_tools import Pin
ocr=OcrDialog(im,host)
ocr.scheduled=True
from fastcapture.recording.recorder import Recorder
from fastcapture.recording.video_editor import VideoEditor
from fastcapture.integrations.upload import Upload
from PySide6.QtCore import QProcess
from PySide6.QtMultimedia import QMediaPlayer
from unittest.mock import patch
with patch.object(QProcess,"start"),patch.object(QMediaPlayer,"setSource"):
    recorder=Recorder(host)
    video=VideoEditor(Path(temp.name)/"test.mp4")
dialogs=[editing,printing,recorder,video,Upload(im,"test.png",host),ShortcutDialog(ctl,host),GeminiSettings(host),Parameters(host,"参数",[]),
         ResizeDialog(im.size(),host),CloneDialog(im,host),ImageEditDialog(im,host),ocr,QFileDialog(host),QColorDialog(host),QInputDialog(host),QMessageBox(QMessageBox.Information,"测试","内容",QMessageBox.Ok,host)]
for d in dialogs:
    place(d)
    d.show()
    QTest.qWait(90)
    inside(d)
    assert d.windowFlags()&Qt.FramelessWindowHint and d._fc_title.isVisible(),d
    assert d.contentsMargins().top()>=37,(d,d.contentsMargins())
    if d.layout():
        for i in range(d.layout().count()):
            item=d.layout().itemAt(i)
            if item.widget() and item.widget().isVisible():
                assert item.geometry().top()>=d._fc_title.geometry().bottom(),(d,item.geometry(),d._fc_title.geometry())
    assert hit(d,d._fc_title.title.mapTo(d,d._fc_title.title.rect().center()))==1
    print(type(d).__name__, d.size().toTuple(),d._fc_title.geometry().getRect(),flush=True)
    drag(d._fc_title.title,QPoint(-8,8))
    if d._fc_outline.grip_visible:
        drag(d._fc_outline.grip,QPoint(15,17),True)
        assert hit(d,QPoint(d.width()-9,d.height()-9))==1
    print("  Corner grip:",d._fc_outline.grip_visible,flush=True)
    if d is editing:
        assert d._fc_outline.grip_visible
        assert ctl.theme_menu.menuAction() in d.editor.palette_extras["显示比例"]
        d.ink.choose("crop")
        assert d.ink.stroke_width.value()==0,d.ink.stroke_width.value()
        assert all(not bar.isVisible() for page in (d.editor,d.ink) for bar in page.findChildren(QLabel) if bar.objectName()=="fcFileTitle")
    close=d._fc_title.findChild(QToolButton,"fcClose")
    assert close is not None and close.isVisible()
    assert hit(d,close.mapTo(d,close.rect().center()))==1
    if d is printing:
        d.first.setValue(2)
        d.last.setValue(3)
        d.accept()
        assert d.result()==QDialog.Accepted and (printer.fromPage(),printer.toPage())==(2,3)
    if d is printing:
        from fastcapture.editor.editor import paint_pages
        pdf=Path(temp.name)/"pages.pdf"
        d.devices.setCurrentIndex(d.devices.findData(""))
        with patch.object(QFileDialog,"getSaveFileName",return_value=(str(pdf),"PDF")):
            d.accept()
        paint_pages(printer,[im,im])
        assert pdf.read_bytes().startswith(b"%PDF")
    if type(d) is QInputDialog:
        QTest.mouseClick(close,Qt.LeftButton)
        assert not d.isVisible()
    d.hide()
print("Wallpaper fallback, browser and dialog frame geometry, hit tests and embedded content verified.",flush=True)
host.hide()
from PySide6.QtCore import QTimer
QTimer.singleShot(0,app.quit)
app.exec()
print("Exited application event loop",flush=True)
