"""Run actual adjustment commands and inspect the full form and the painted command cells on the left display."""
from pathlib import Path
from unittest.mock import patch
base=Path(__file__).with_name("qa_custom_frame.py")
exec(compile(base.read_text(encoding="utf8").split("host.resize(1130,720)")[0],str(base),"exec"))
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QScrollArea,QButtonGroup,QDialogButtonBox,QWidget,QStyle,QStyleOptionButton
from fastcapture.ui.ui_theme import apply_theme
from fastcapture.editor.edit_dialogs import Parameters,ResizeDialog
from fastcapture.editor.selection import rectangle
apply_theme(app,"dark")
host.resize(min(1160,area.width()-80),min(620,area.height()-80))
host.move(area.center()-host.rect().center())
with patch("fastcapture.app.application.QCursor.pos",return_value=area.center()):
    ed=ctl.edit(im,path=None)
QTest.qWait(100)
inside(host)
ed.canvas.set_mask(rectangle(QRect(5,5,25,30)))
cmd=ed.commands
def bounds(w,parent):
    return QRect(w.mapTo(parent,QPoint()),w.size())
def inspect():
    dlg=app.activeModalWidget()
    inside(dlg)
    assert isinstance(dlg,(Parameters,ResizeDialog)),dlg
    assert not any(w.verticalScrollBar().isVisible() for w in dlg.findChildren(QScrollArea))
    buttons=dlg.findChild(QDialogButtonBox)
    ok=buttons.button(QDialogButtonBox.Ok)
    ob=bounds(ok,dlg)
    assert 0<=dlg.height()-ob.bottom()-1<=10,(dlg.windowTitle(),ob,dlg.size())
    if dlg._fc_outline.grip_visible:
        assert not ob.intersects(dlg._fc_outline.grip.geometry())
    fields=getattr(dlg,"controls",{})
    for key,control in fields.items():
        widgets=control.buttons() if isinstance(control,QButtonGroup) else [control]
        for w in widgets:
            r=bounds(w,dlg)
            assert w.isVisible() and dlg.rect().contains(r) and r.top()>dlg._fc_title.geometry().bottom() and r.bottom()<ob.top(),(key,r,ob)
    print(dlg.windowTitle(),len(fields),dlg.size().toTuple(),flush=True)
    if dlg.windowTitle()=="聚光灯":
        ck=fields["gray"]
        for checked in (False,True):
            ck.setChecked(checked)
            opt=QStyleOptionButton()
            ck.initStyleOption(opt)
            region=ck.style().subElementRect(QStyle.SE_CheckBoxIndicator,opt,ck)
            img=ck.grab().toImage()
            scale=img.devicePixelRatio()
            colors=[img.pixelColor(x,y) for x in range(round(region.left()*scale),round((region.right()+1)*scale))
                                     for y in range(round(region.top()*scale),round((region.bottom()+1)*scale))]
            assert max(c.lightness() for c in colors)>125
        if dlg.devicePixelRatioF()==1:
            assert dlg.grab().save("build/spotlight-dark.png")
    if dlg.windowTitle()=="边缘效果与水印" and dlg.devicePixelRatioF()==1:
        dlg.grab().save("build/watermark-dark.png")
    dlg.reject()
for fn in (lambda:cmd.selection_effect("spotlight"),lambda:cmd.selection_effect("blur"),cmd.edges,cmd.rotate,
           cmd.reflect,cmd.transparent,lambda:cmd.label(False),lambda:cmd.label(True),cmd.resize,cmd.canvas_size,
           cmd.expand,cmd.selection_size,lambda:cmd.adjust("colors"),lambda:cmd.adjust("light"),lambda:cmd.adjust("sharpen"),
           lambda:cmd.adjust("oil")):
    QTimer.singleShot(120,inspect)
    fn()
host.raise_()
host.activateWindow()
app.processEvents()
bar=ed.command_bar
buttons=[bar.widgetForAction(a) for a in bar.actions() if not a.isSeparator()]
for mode in ("dark","light"):
    apply_theme(app,mode)
    for first,second in zip(buttons,buttons[1:]):
        assert first.geometry().right()+1==second.x(),(first.text(),second.text())
    for b in buttons:
        if not b.isEnabled():
            continue
        caption=b.defaultAction().iconText()
        point=b.mapToGlobal(b.rect().center())
        assert area.contains(point)
        from PySide6.QtGui import QEnterEvent
        from PySide6.QtCore import QPointF
        # The synthetic hover targets this host, independent of unrelated desktop windows above it.
        assert host.childAt(host.mapFromGlobal(point)) is b,(caption,point)
        app.sendEvent(b,QEnterEvent(QPointF(b.rect().center()),QPointF(host.mapFromGlobal(point)),QPointF(point)))
        QTest.qWait(30)
        assert b.underMouse(),caption
        def check_fill(expected):
            im=b.grab().toImage()
            d=im.devicePixelRatio()
            points=[(1,1),(1,b.height()-3),(b.width()-3,1),(b.width()-3,b.height()-3)]
            points.extend((x,b.height()-2) for x in range(b.width()-1))
            colors=[im.pixelColor(int(x*d),int(y*d)).name() for x,y in points]
            # The leading column of the edit button is the intentional compensation border.
            want=[b.palette().mid().color().name() if b.objectName()=="fcFirstCommand" and x==0
                  else expected.name() for x,y in points]
            assert colors==want,(caption,[(pt,c,e) for pt,c,e in zip(points,colors,want) if c!=e])
        check_fill(b.palette().light().color())
        if mode=="dark" and caption=="贴图" and b.devicePixelRatioF()==1:
            bar.grab().copy(QRect(b.x()-50,0,130,bar.height())).save("build/pin-hover-dark.png")
        b.setDown(True)
        check_fill(b.palette().highlight().color())
        b.setDown(False)
        checkable,checked=b.isCheckable(),b.isChecked()
        b.setCheckable(True)
        b.setChecked(True)
        check_fill(b.palette().highlight().color())
        b.setChecked(checked)
        b.setCheckable(checkable)
        from PySide6.QtCore import QEvent
        app.sendEvent(b,QEvent(QEvent.Leave))
print("Full-cell hover, press and selection verified",flush=True)
host.hide()
QTimer.singleShot(0,app.quit)
app.exec()
