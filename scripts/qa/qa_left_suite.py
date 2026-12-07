"""Run the existing functional tests on the verified left secondary display."""
import os,sys,unittest,faulthandler
faulthandler.dump_traceback_later(12)
from pathlib import Path
from unittest.mock import patch
from contextlib import ExitStack
from tempfile import TemporaryDirectory
root=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(root),str(root/"tests")]
from PySide6.QtCore import Qt,QPoint,QSize,QRect,QEvent,QObject,QTimer,QSettings
from PySide6.QtWidgets import QApplication,QWidget,QMenu,QDialog,QSystemTrayIcon,QToolTip
from PySide6.QtGui import QScreen,QDesktopServices,QCursor
from PySide6.QtTest import QTest
QApplication.setAttribute(Qt.AA_DontUseNativeDialogs)
app=QApplication([])
app.setQuitOnLastWindowClosed(False)
def left():
    s,=[s for s in app.screens() if s!=app.primaryScreen() and s.geometry().right()<app.primaryScreen().geometry().left()]
    return s
area=left().availableGeometry()
def abort(*_): os._exit(23)
for sig in (app.screenRemoved,app.screenAdded,app.primaryScreenChanged):
    sig.connect(abort)
for s in app.screens():
    s.geometryChanged.connect(abort)
    s.availableGeometryChanged.connect(abort)
def position(w):
    w.setScreen(left())
    if w.width()>area.width() or w.height()>area.height(): w.resize(w.size().boundedTo(area.size()))
    if not area.contains(w.frameGeometry()): w.move(area.center()-w.rect().center())
    if not area.contains(w.frameGeometry()): abort()
class Guard(QObject):
    def eventFilter(self,w,e):
        if isinstance(w,QWidget) and w.isWindow() and e.type()==QEvent.Show: position(w)
        return False
guard=Guard(app)
app.installEventFilter(guard)
from fastcapture.app.application import Controller,Panel
from fastcapture.ui.window_chrome import install
from fastcapture.ui.ui_theme import apply_theme,interface_font
from fastcapture.ui.option_widgets import MenuArtwork
from fastcapture.viewer.workspaces import EditorHost
import fastcapture.capture.capture as capture,fastcapture.app.application as main
app.setStyle("Fusion");app.setFont(interface_font())
tmp=TemporaryDirectory()
QSettings.setDefaultFormat(QSettings.IniFormat)
QSettings.setPath(QSettings.IniFormat,QSettings.UserScope,tmp.name)
app.setOrganizationName("FastCaptureTest");app.setApplicationName("FullUI")
apply_theme(app,"light")
install(app)
art=MenuArtwork(app);app.installEventFilter(art)
def blocked(*args): raise AssertionError("Unexpected external operation")
def named_tests(s):
    for t in s:
        if isinstance(t,unittest.TestSuite): yield from named_tests(t)
        else: yield t
suite=unittest.defaultTestLoader.discover(str(root/"tests"))
names=set(sys.argv[1:])
if names: suite=unittest.TestSuite(t for t in named_tests(suite) if t.id() in names)
def check_pos(fn):
    def call(w,*args,**kwargs):
        if w.isWindow():position(w)
        return fn(w,*args,**kwargs)
    return call
def menu_pos(fn):
    def call(m,pos=None,*args):
        point=pos if isinstance(pos,QPoint) and area.contains(QRect(pos,m.sizeHint())) else area.center()-m.rect().center()
        m.setScreen(left())
        return fn(m,point,*args)
    return call
from fastcapture.capture.panel_dock import DockablePanel
original_init=DockablePanel.init_placement
def panel_init(p):
    QSettings().setValue("panel/screen",left().name())
    original_init(p)
    position(p)
from PySide6.QtCore import QMimeData
# Keep suite clipboard operations local, including project-specific MIME formats.
class Clipboard:
    def __init__(self): self.data=QMimeData()
    def setMimeData(self,data): self.data=data
    def mimeData(self):return self.data
    def setImage(self,image): self.data=QMimeData();self.data.setImageData(image)
    def image(self):return self.data.imageData()
    def clear(self):self.data=QMimeData()
    def setText(self,value): self.clear();self.data.setText(value)
    def text(self): return self.data.text()
cb=Clipboard()
def check_mouse(fn):
    def mouse(w,*args,**kw):
        position(w.window()) if not w.window().isVisible() else None
        point=kw.get("pos",next((x for x in args if isinstance(x,QPoint)),w.rect().center()))
        if not area.contains(w.mapToGlobal(point)):abort()
        return fn(w,*args,**kw)
    return mouse
with ExitStack() as stack:
    for cls,key in [(QWidget,"show"),(QDialog,"exec")]:
        stack.enter_context(patch.object(cls,key,check_pos(getattr(cls,key))))
    for key in ["mousePress","mouseMove","mouseRelease","mouseClick","mouseDClick","keyClick"]:
        stack.enter_context(patch.object(QTest,key,check_mouse(getattr(QTest,key))))
    for key in ["popup","exec"]:
        stack.enter_context(patch.object(QMenu,key,menu_pos(getattr(QMenu,key))))
    stack.enter_context(patch.object(DockablePanel,"init_placement",panel_init))
    stack.enter_context(patch.object(QSystemTrayIcon,"show"))
    # Block capture at its entry point; routing tests supply their own left-screen tile.
    stack.enter_context(patch.object(main,"desktop",blocked))
    stack.enter_context(patch.object(capture,"desktop",blocked))
    stack.enter_context(patch.object(QScreen,"grabWindow",blocked))
    stack.enter_context(patch.object(QApplication,"clipboard",return_value=cb))
    stack.enter_context(patch.object(QDesktopServices,"openUrl",blocked))
    stack.enter_context(patch.object(QToolTip,"showText"))
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    # Keep the display and capture guards in force while Qt drains deferred callbacks.
    for window in app.topLevelWidgets():window.hide()
    QTimer.singleShot(0,app.quit)
    app.exec()
sys.exit(not result.wasSuccessful())
