"""Exercise the pin's real event handlers and shared submenu lifetime on the left monitor."""
from pathlib import Path
base=Path(__file__).with_name("qa_custom_frame.py")
setup=base.read_text(encoding="utf8").split("drag(host._fc_outline.grip,QPoint(32,18),True)")[0]
exec(compile(setup,str(base),"exec"))
from fastcapture.capture.screen_tools import Pin
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QMenu
from PySide6.QtCore import QTimer

pin=Pin(im,screen=left())
inside(pin)
pin.show()
app.processEvents()
inside(pin)

def hover(point):
    screen_point=pin.mapToGlobal(point)
    assert area.contains(screen_point)
    app.sendEvent(pin,QMouseEvent(QEvent.MouseMove,QPointF(point),QPointF(screen_point),Qt.NoButton,Qt.NoButton,Qt.NoModifier))

def wheel(direction):
    pos=pin.image_rect().center()
    app.sendEvent(pin,QWheelEvent(QPointF(pos),QPointF(pin.mapToGlobal(pos)),QPoint(),QPoint(0,direction),
                                  Qt.NoButton,Qt.NoModifier,Qt.NoScrollPhase,False))
    inside(pin)
hover(QPoint(1,1))
assert pin.close_button.isHidden()
hover(pin.image_rect().center())
assert pin.close_button.isVisible()
before=pin.size()
wheel(120)
assert pin.width()>before.width()
wheel(-120)
assert abs(pin.width()-before.width())<=1
hover(pin.image_rect().center())
QTest.mouseClick(pin.close_button,Qt.LeftButton)
assert not pin.isVisible()
print("Pin hover, shadow exclusion, wheel zoom, and close passed.")

windows_list=[EditingWindow(app=ctl,image=im,screen=left()) for _ in range(2)]
shared=ctl.theme_menu.menuAction()
for dialog in windows_list:
    place(dialog)
    dialog.show()
    app.processEvents()
    inside(dialog)
    entry=next(menu for menu in dialog.ink.dock.findChildren(QMenu) if menu.title()=="显示比例" and shared in menu.actions())
    entry.popup(area.center())
    QTest.qWait(40)
    inside(entry)
    assert entry.actionGeometry(entry.actions()[0]).top()>entry._fc_menu_title.geometry().bottom()
    drag(entry._fc_menu_title,QPoint(10,8))
    entry.close()
    dialog.close()
    app.sendPostedEvents(None,QEvent.DeferredDelete)
    assert ctl.theme_menu.menuAction() is shared and shared not in ctl.menu.actions()
    assert host.caption.settings_button.menu() is ctl.menu
print("Two standalone editors retained their appearance menu independently of browser settings.")
ctl.theme_menu.popup(area.center())
QTest.qWait(40)
QTest.mouseClick(ctl.theme_menu,Qt.LeftButton,pos=ctl.theme_menu.actionGeometry(ctl.theme_menu.actions()[1]).center())
assert QSettings().value("ui/theme")=="light"
host.hide()
QTimer.singleShot(0,app.quit)
app.exec()
