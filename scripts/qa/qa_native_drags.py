from pathlib import Path
base=Path(__file__).with_name("qa_custom_frame.py")
setup=base.read_text(encoding="utf8").split("drag(host._fc_outline.grip,QPoint(32,18),True)")[0]
exec(compile(setup,str(base),"exec"))
from ctypes import wintypes as W
import fastcapture.integrations.windows as windows
def native_drag(window,widget,delta,resize=False,side=None):
    handle=int(window.winId())
    pos=widget.mapToGlobal(widget.rect().center())
    if side=='rb': pos=window.mapToGlobal(window.rect().bottomRight())
    start=window.geometry()
    assert window.childAt(window.mapFromGlobal(pos)) is widget
    assert area.contains(pos+delta) and area.contains(start.adjusted(0,0,delta.x(),delta.y()))
    for msg,point,bits in ((0x200,pos,0),(0x201,pos,1),(0x200,pos+delta,1),(0x202,pos+delta,0)):
        assert area.contains(point)
        local=window.mapFromGlobal(point)*window.devicePixelRatioF()
        lp=(local.x()&65535)|((local.y()&65535)<<16)
        ctypes.windll.user32.SendMessageW(W.HWND(handle),msg,bits,lp)
        app.processEvents()
    expected=QRect(start)
    if side:
        expected.adjust(delta.x() if 'l' in side else 0,delta.y() if 't' in side else 0,
                        delta.x() if 'r' in side else 0,delta.y() if 'b' in side else 0)
    elif resize:expected.setSize(start.size()+QSize(delta.x(),delta.y()))
    else:expected.translate(delta)
    assert window.geometry()==expected,(widget.objectName(),window.geometry(),expected)
    inside(window)
    print("Win32 mouse drag",widget.objectName(),start.getRect(),"->",window.geometry().getRect(),flush=True)
native_drag(host,host._fc_outline.grip,QPoint(30,19),True)
native_drag(host,host.caption.title,QPoint(-12,17))
editing=EditingWindow(app=ctl,image=im,screen=left())
place(editing)
editing.resize(1000,700)
editing.move(area.center()-editing.rect().center())
editing.show()
app.processEvents()
native_drag(editing,editing._fc_outline.grip,QPoint(-8,-8),True)
native_drag(editing,editing._fc_title.title,QPoint(12,-17))
for window in (host,editing):
    window.resize(1080,720)
    window.move(area.center()-window.rect().center())
    app.processEvents()
    for side,edge in window._fc_outline.edges.items():
        delta=QPoint(-9 if "l" in side else 9 if "r" in side else 0,
                     -7 if "t" in side else 7 if "b" in side else 0)
        native_drag(window,edge,delta,side=side)
        native_drag(window,edge,-delta,side=side)
m=ctl.theme_menu
m.popup(area.center())
QTest.qWait(50)
native_drag(m,m._fc_menu_title,QPoint(-15,13))
m.hide();editing.hide();host.hide()
from PySide6.QtCore import QTimer
QTimer.singleShot(0,app.quit)
app.exec()
