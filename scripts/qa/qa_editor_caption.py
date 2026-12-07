import os,sys,ctypes,unittest
from ctypes import wintypes as W
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from PySide6.QtCore import Qt,QSettings,QPoint
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from fastcapture.viewer.workspaces import EditorHost
from fastcapture.app.application import Controller,STYLES
from fastcapture.ui.icons import icon
import fastcapture.integrations.windows as windows,fastcapture.editor.image_effects as image_effects
app=QApplication([])
p=app.primaryScreen()
left=[s for s in app.screens() if s!=p and s.geometry().right()<p.geometry().left()]
assert len(left)==1
s=left[0]
for sig in (app.screenRemoved,app.screenAdded,app.primaryScreenChanged,s.geometryChanged):
    sig.connect(lambda *_:os._exit(3))
area=s.availableGeometry()
assert area.width()>=1200 and area.height()>=865
app.setStyle("Fusion")
from fastcapture.ui.option_widgets import MenuArtwork
art=MenuArtwork(app)
app.installEventFilter(art)
app.setStyleSheet(STYLES)
app.setWindowIcon(icon("brand"))
original=EditorHost.show
def show_left(h):
    if not h.isVisible():
        h.setScreen(s)
        h.move(area.x()+120,area.y()+55)
        assert area.contains(h.frameGeometry())
    original(h)
    assert area.contains(h.frameGeometry())
with TemporaryDirectory() as folder,patch.object(EditorHost,"show",show_left):
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat,QSettings.UserScope,folder)
    app.setOrganizationName("FastCaptureQA")
    app.setApplicationName("Caption")
    app.setQuitOnLastWindowClosed(False)
    ctl=Controller(True)
    im=image_effects.surface(13,19,"blue")
    im.setPixelColor(0,0,QColor("red"))
    ed=ctl.edit(im)
    h=ctl.host
    QTest.qWait(180)
    hwnd=int(h.winId()); bounds=windows.bounds(hwnd); client=windows.client_bounds(hwnd)
    native=windows.screen_bounds(s,windows.monitors())
    assert native.contains(bounds)
    print("client/frame/menu/title",client,bounds,ed.menus.geometry(),h.caption.title.geometry(),flush=True)
    offset=bounds.topLeft()-native.topLeft()
    assert h.caption.grab().save("build/editor-title-menu.png")
    send=windows.api("SendMessageW",W.LPARAM,W.HWND,W.UINT,W.WPARAM,W.LPARAM)
    def hit(point):
        q=client.topLeft()+point*s.devicePixelRatio()
        return send(hwnd,0x84,0,(q.x()&65535)|((q.y()&65535)<<16))
    from PySide6.QtWidgets import QStyle
    def check_menu_sizes():
        actions=ed.menus.actions()
        assert len(actions)==10
        assert all(not a.icon().isNull() and ed.menus.actionGeometry(a).size()==h.caption.maximize.size() for a in actions)
        assert ed.menus.style().pixelMetric(QStyle.PM_SmallIconSize,None,ed.menus)==h.caption.maximize.iconSize().width()
        # Compare the painted square border, including antialiasing, for every icon on the row.
        def ink(image):
            points=[(x,y) for x in range(image.width()) for y in range(image.height())
                    if max(image.pixelColor(x,y).getRgb()[:3])<210]
            return (max(x for x,y in points)-min(x for x,y in points)+1,
                    max(y for x,y in points)-min(y for x,y in points)+1)
        reference=ink(h.caption.maximize.grab().toImage())
        for a in actions:
            glyph=ink(ed.menus.grab(ed.menus.actionGeometry(a)).toImage())
            assert glyph==reference,(a.text(),glyph,reference)
        print("PASS ten title menu buttons:",h.caption.maximize.size(),h.caption.maximize.iconSize(),flush=True)
    check_menu_sizes()
    menu=ed.sections["编辑"]
    point=ed.menus.actionGeometry(menu.menuAction()).center()
    assert hit(ed.menus.mapTo(h,point))==1
    assert hit(h.caption.title.mapTo(h,h.caption.title.rect().center()))==2
    assert hit(QPoint(300,1))==12
    QTest.mouseClick(ed.menus,Qt.LeftButton,pos=point)
    assert menu.isVisible() and area.contains(menu.frameGeometry()),(menu.isVisible(),menu.frameGeometry())
    turn=next(a for a in menu.actions() if a.text()=="旋转 180°")
    QTest.mouseClick(menu,Qt.LeftButton,pos=menu.actionGeometry(turn).center())
    assert ed.image.pixelColor(12,18)==QColor("red")
    ed.history(False)
    assert ed.image.pixelColor(0,0)==QColor("red")
    QTest.mouseClick(h.caption.maximize,Qt.LeftButton)
    QTest.qWait(150)
    check_menu_sizes()
    assert h.isMaximized() and h.screen()==s
    assert native.contains(windows.client_bounds(hwnd)),(native,windows.client_bounds(hwnd))
    QTest.mouseClick(h.caption.maximize,Qt.LeftButton)
    QTest.qWait(100)
    assert not h.isMaximized() and native.contains(windows.bounds(hwnd))
    another=ctl.edit(im)
    assert h.headers.currentWidget()==another.header
    h.tabs[0].setCurrentWidget(ed)
    assert h.headers.currentWidget()==ed.header
    for d in ctl.editors: d.saved=d.revision
    h.close()
    assert not h.isVisible()
    print("PASS native hit-test, menu click, rotation/undo, maximize/restore, tab switching and close")
