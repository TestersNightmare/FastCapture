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
def uncaught(kind,error,trace):
    sys.__excepthook__(kind,error,trace)
    os._exit(7)
sys.excepthook=uncaught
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
def left_screen():
    left=[screen for screen in QApplication.screens() if not screen==app.primaryScreen() and screen.availableGeometry()==area
          and screen.geometry().right()<app.primaryScreen().geometry().left()]
    assert len(left)==1
    return left[0]
original=EditorHost.show
def show_left(h):
    if not h.isVisible():
        h.setScreen(left_screen())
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
    from fastcapture.viewer.viewer import EditingWindow
    from fastcapture.editor.selection import rectangle
    from PySide6.QtCore import QRectF,QTimer
    from PySide6.QtGui import QAction
    assert [a.text() for a in ed.menus.actions()]==["设置"]
    toolbar_items=[a for a in ed.command_bar.actions() if not a.isSeparator()]
    captions=[a.iconText() for a in toolbar_items]
    assert captions[:16]==["编辑","打开","保存","矩形","裁剪","剪切","复制","粘贴","撤销","重做","放大","缩小","100%","识别","翻译","聚光灯"],captions
    assert captions[16].startswith("模糊") and captions[17:]==["旋转","大小","打印","PDF","合并","Word","贴图","简洁"],captions
    sizes={ed.command_bar.widgetForAction(a).size().toTuple() for a in toolbar_items}
    assert len(sizes)==1 and area.contains(ctl.host.frameGeometry())
    from PySide6.QtWidgets import QToolBar,QStatusBar,QMenuBar,QToolButton
    gear=ed.settings_button
    peers=[b for b in ctl.host.caption.findChildren(QToolButton) if b.parent()==ctl.host.caption]
    assert len(peers)==3 and gear.isVisible()
    assert all(type(b)==type(gear) and b.size()==gear.size() and b.iconSize()==gear.iconSize() and b.autoRaise()==gear.autoRaise() for b in peers)
    QTest.mouseClick(gear,Qt.LeftButton)
    assert ed.sections["设置"].isVisible() and area.contains(ed.sections["设置"].frameGeometry())
    ed.sections["设置"].hide()
    from fastcapture.viewer.viewer import ImageOnlyWindow
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QMouseEvent
    def inspect_pure():
        dlg=app.activeModalWidget()
        try:
            assert isinstance(dlg,ImageOnlyWindow) and not dlg.isFullScreen() and dlg.screen()==left_screen() and not ctl.host.isVisible()
            assert not any(w.isVisible() for kind in (QToolBar,QStatusBar,QMenuBar) for w in dlg.findChildren(kind))
            assert dlg.content().size()==ed.image.size() and dlg.image==ed.canvas.item.pixmap().toImage()
            QTest.keyClick(dlg,Qt.Key_Escape)
        except BaseException:
            import traceback
            traceback.print_exc()
            os._exit(4)
    QTimer.singleShot(150,inspect_pure)
    with patch.object(ctl,"capture_from_editor",side_effect=AssertionError("unexpected capture command")):
        toolbar_items[-1].trigger()
    assert ctl.host.isVisible()
    toolbar_items[-2].trigger()
    pin=ctl.aux[-1]
    assert pin.screen()==left_screen() and area.contains(pin.frameGeometry())
    pt=pin.close_button.geometry().center()
    from PySide6.QtCore import QPointF
    QApplication.sendEvent(pin,QMouseEvent(QEvent.MouseMove,QPointF(pt),QPointF(pin.mapToGlobal(pt)),Qt.NoButton,Qt.NoButton,Qt.NoModifier))
    assert pin.close_button.isVisible()
    pin.close_button.click()
    assert not pin.isVisible()
    QTest.qWait(30)
    ctl.host.resize(1096,720)
    QTest.qWait(100)
    assert ctl.host.grab().copy(0,0,1096,135).save("build/browser-toolbar-review.png")
    assert all(ed.command_bar.widgetForAction(a).isVisible() for a in toolbar_items)
    def test_session(commit,with_mask):
        errors=[]
        if with_mask: ed.canvas.set_mask(rectangle(QRectF(1,2,6,8)))
        def exercise():
            try:
                dlg=app.activeModalWidget()
                assert isinstance(dlg,EditingWindow) and area.contains(dlg.frameGeometry()),dlg.frameGeometry()
                assert (dlg.stack.currentWidget() is dlg.editor)==with_mask
                dlg.ink.adjust_button.click()
                model=dlg.editor
                editor_titles={a.text() for a in model.command_bar.actions() if not a.isSeparator()}
                assert editor_titles and not editor_titles.intersection(a.text() for a in toolbar_items)
                def find(name):
                    return next(a for a in model.findChildren(QAction) if a.text()==name and not a.menu())
                if with_mask:
                    assert model.canvas.mask==ed.canvas.mask
                    find("裁剪到选区").trigger()
                    assert model.image.width()==6 and model.image.height()==8
                else:
                    # The adjustment pane creates the same editable pixel layers as the drawing pane.
                    from PySide6.QtCore import QPointF
                    model.tool("select_ellipse")
                    c=model.canvas
                    c.fit();c.zoom(8)
                    start,end=[c.mapFromScene(QPointF(*pt)) for pt in ((3,4),(10,14))]
                    QTest.mousePress(c.viewport(),Qt.LeftButton,pos=start)
                    QTest.mouseMove(c.viewport(),end)
                    QTest.mouseRelease(c.viewport(),Qt.LeftButton,pos=end)
                    assert len(model.marks)==1 and c.region_layer is model.marks[0]
                    dlg.ink.tool_actions["move"].trigger()
                    assert dlg.ink.marks==model.marks
                    dlg.ink.adjust_button.click()
                    model.history(False)
                    c.set_mask();c.fit()
                    assert not model.marks
                    find("负片").trigger()
                    assert model.image.pixelColor(0,0)==QColor("cyan")
                dlg.ink.buttons["move"].click()
                assert dlg.ink.isVisible() and area.contains(dlg.frameGeometry())
                assert dlg.ink.base==model.image
                from PySide6.QtCore import QPointF
                ink=dlg.ink
                dock=dlg.palette_dock
                assert all(b.parentWidget() is dock.body for b in ink.buttons.values())
                assert all(not b.isHidden() for b in ink.buttons.values())
                assert all(a.text()!="标注工具" for a in model.sections["编辑"].actions())
                for edge in ("right","top","bottom","left"):
                    grip=dock.grip
                    target=dock.rect().center()
                    if edge=="right": target.setX(dock.width()-2)
                    elif edge=="left": target.setX(2)
                    elif edge=="top": target.setY(2)
                    else: target.setY(dock.height()-2)
                    QTest.mousePress(grip,Qt.LeftButton,pos=grip.rect().center())
                    end=grip.mapFromGlobal(dock.mapToGlobal(target))
                    QTest.mouseMove(grip,end)
                    QTest.mouseRelease(grip,Qt.LeftButton,pos=end)
                    QApplication.processEvents()
                    assert dock.edge==edge and area.contains(dlg.frameGeometry())
                ink.buttons["text"].click()
                assert ink.content.isHidden()
                place=ink.canvas.mapFromScene(QPointF(2,3))
                QTest.mouseClick(ink.canvas.viewport(),Qt.LeftButton,pos=place)
                assert ink.content.isVisible() and ink.content.hasFocus()
                assert (ink.content.pos()-place).manhattanLength()<=1
                ink.content.insertPlainText("首行")
                QTest.keyClick(ink.content,Qt.Key_Return)
                ink.content.insertPlainText("第二行")
                ink.font_size.slider.setValue(36)
                ink.opacity.setValue(72)
                assert ink.content.font().pixelSize()==round(36*ink.canvas.transform().m11())
                QTest.keyClick(ink.content,Qt.Key_Return,Qt.ControlModifier)
                assert ink.content.isHidden() and ink.marks[-1]["text"]=="首行\n第二行"
                assert ink.marks[-1]["font_size"]==36 and ink.marks[-1]["opacity"]==72
                ink.canvas.selected=len(ink.marks)-1
                anchor=ink.canvas.mapFromScene(QPointF(*ink.marks[-1]["points"][0]))
                QTest.mouseDClick(ink.canvas.viewport(),Qt.LeftButton,pos=anchor)
                assert ink.content.isVisible()
                ink.content.setPlainText("取消此次修改")
                ink.font_size.slider.setValue(64)
                QTest.keyClick(ink.content,Qt.Key_Escape)
                assert ink.marks[-1]["text"]=="首行\n第二行"
                assert ink.marks[-1]["font_size"]==36
                QTest.mouseDClick(ink.canvas.viewport(),Qt.LeftButton,pos=anchor)
                ink.content.setPlainText("第二次输入")
                ink.font_size.slider.setValue(48)
                ink.apply_text()
                assert len(ink.marks)==1 and ink.marks[-1]["text"]=="第二次输入" and ink.marks[-1]["font_size"]==48
                ink.history(False)
                assert ink.marks[-1]["text"]=="首行\n第二行"
                ink.history(False)
                assert not ink.marks
                if commit:
                    from PySide6.QtCore import QPointF
                    dlg.ink.buttons["rect"].click()
                    canvas=dlg.ink.canvas
                    canvas.fit()
                    a,b=[canvas.mapFromScene(QPointF(x,y)) for x,y in ((1,1),(5,6))]
                    QTest.mousePress(canvas.viewport(),Qt.LeftButton,pos=a)
                    QTest.mouseMove(canvas.viewport(),b)
                    QTest.mouseRelease(canvas.viewport(),Qt.LeftButton,pos=b)
                    assert len(dlg.ink.marks)==1
                    QTest.keyClick(canvas,Qt.Key_Z,Qt.ControlModifier)
                    assert not dlg.ink.marks
                    QTest.keyClick(canvas,Qt.Key_Y,Qt.ControlModifier)
                    assert len(dlg.ink.marks)==1
                    dlg.ink.adjust_button.click()
                    assert len(model.marks)==1
                    dlg.ink.buttons["move"].click()
                    dlg.ink.ok.click()
                else: dlg.reject()
            except BaseException as ex:
                import traceback
                traceback.print_exc()
                errors.append(ex)
                app.activeModalWidget().reject()
        QTimer.singleShot(90,exercise)
        ed.draw_action.trigger()
        if errors: raise errors[0]
    test_session(False,False)
    assert ed.image==im and ed.revision==0
    test_session(True,True)
    assert ed.image.width()==6 and ed.image.height()==8
    assert ed.revision==1 and len(ed.undo_stack)==1 and len(ed.marks)==1
    print("PASS left secondary display: browser, modal Edit, stage color, cancel, transfer selection, crop, annotation and confirm",flush=True)
    actions={a.iconText():a for a in toolbar_items}
    ed.canvas.set_mask(rectangle(QRectF(0,0,3,4)))
    actions["裁剪"].trigger()
    assert ed.image.size().toTuple()==(3,4)
    actions["撤销"].trigger()
    assert ed.image.size().toTuple()==(6,8)
    actions["重做"].trigger()
    assert ed.image.size().toTuple()==(3,4)
    # Test file navigation and zoom through the actual wheel entry point of the image-only window.
    from PySide6.QtGui import QWheelEvent
    for name,color in (("a","red"),("b","green")):
        assert image_effects.surface(80,60,color).save(str(Path(folder)/(name+".png")))
    doc=ctl.open_path(Path(folder)/"a.png")
    # Drag actual viewport handles on both axes, including simultaneous crop and extension.
    from PySide6.QtCore import QPointF
    def edge_drag(start,end,cancel=False):
        c=doc.canvas
        viewport=c.viewport()
        start=c.mapFromScene(QPointF(*start))
        end=c.mapFromScene(QPointF(*end))
        assert viewport.rect().contains(start) and viewport.rect().contains(end)
        QTest.mousePress(viewport,Qt.LeftButton,pos=start)
        assert c.trim_side
        QTest.mouseMove(viewport,end)
        if cancel: QTest.keyClick(viewport,Qt.Key_Escape)
        QTest.mouseRelease(viewport,Qt.LeftButton,pos=end)
    QApplication.processEvents()
    doc.canvas.fit()
    edge_drag((0,0),(-12,-8))
    assert doc.image.size().toTuple()==(92,68)
    assert doc.image.pixelColor(11,8)==QColor("white") and doc.image.pixelColor(12,8)==QColor("red")
    doc.history(False)
    edge_drag((80,60),(74,66))
    assert doc.image.size().toTuple()==(74,66) and doc.image.pixelColor(73,59)==QColor("red") and doc.image.pixelColor(73,60)==QColor("white")
    doc.history(False)
    edge_drag((0,30),(10,30),cancel=True)
    assert doc.image.size().toTuple()==(80,60) and doc.saved==doc.revision
    def browse_files():
        dlg=app.activeModalWidget()
        assert isinstance(dlg,ImageOnlyWindow)
        vp=dlg
        pt=QPointF(vp.rect().center())
        def wheel(delta,mods):
            QApplication.sendEvent(vp,QWheelEvent(pt,QPointF(vp.mapToGlobal(pt.toPoint())),QPoint(),QPoint(0,delta),Qt.NoButton,mods,Qt.ScrollUpdate,False))
        wheel(-120,Qt.NoModifier)
        assert doc.path.name=="b.png" and dlg.image.pixelColor(2,2)==QColor("green")
        width=dlg.width()
        wheel(120,Qt.ControlModifier)
        assert dlg.width()>width and area.contains(dlg.frameGeometry())
        QTest.mouseDClick(vp,Qt.LeftButton,pos=pt.toPoint())
    assert QTest.qWaitForWindowActive(ctl.host)
    doc.canvas.setFocus()
    QApplication.processEvents()
    QTimer.singleShot(120,browse_files)
    QTest.keyClick(doc.canvas,Qt.Key_F11)
    assert doc.path.name=="b.png" and doc.command_bar.isVisible()
    doc.close()
    ed.saved=ed.revision
    ed.close()
    print("PASS all 25 toolbar buttons visible, compact layout, pin close, crop and history, image-only F11, Esc, double click, wheel and Ctrl+wheel")

