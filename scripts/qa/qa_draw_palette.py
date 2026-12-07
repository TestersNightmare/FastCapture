import os,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"tests"))
from unittest.mock import patch
from PySide6.QtCore import Qt,QPoint,QRect,QPointF,QSettings
from PySide6.QtWidgets import QApplication,QMenu
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from fastcapture.editor.drawing import DrawDialog,PALETTE
from fastcapture.viewer.workspaces import EditorHost
from fastcapture.app.application import STYLES
from fastcapture.editor.image_effects import surface
app=QApplication([])
primary=app.primaryScreen()
left=[s for s in app.screens() if s!=primary and s.geometry().right()<primary.geometry().left()]
assert len(left)==1
screen=left[0]; area=screen.availableGeometry()
assert area.width()>=1250 and area.height()>=865
for sig in (app.screenRemoved,app.screenAdded,app.primaryScreenChanged,screen.geometryChanged):sig.connect(lambda *_:os._exit(3))
app.setStyle("Fusion"); app.setStyleSheet(STYLES)
def position(widget):
    widget.setScreen(screen)
    widget.move(area.x()+40,area.y()+38)
    assert area.contains(widget.frameGeometry()),widget.frameGeometry()
def wrap(func):
    def inner(w,*args):
        position(w)
        return func(w,*args)
    return inner
with patch.object(DrawDialog,"show",wrap(DrawDialog.show)),patch.object(DrawDialog,"exec",wrap(DrawDialog.exec)),patch.object(EditorHost,"show",wrap(EditorHost.show)),tempfile.TemporaryDirectory() as tmp:
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat,QSettings.UserScope,tmp)
    app.setOrganizationName("FastCaptureQA")
    app.setApplicationName("DrawPalette")
    base=surface(400,240,"white")
    d=DrawDialog(base,[])
    d.show()
    QTest.qWait(90)
    assert len(PALETTE)==20 and len(set(d.buttons.values()))==20
    for key in PALETTE:
        if key!='stamp':d.buttons[key].click()
    d.choose("solid_rect")
    c=d.canvas
    def drag(a,b):
        view=c.viewport()
        start,end=[c.mapFromScene(QPointF(*v)) for v in (a,b)]
        QTest.mousePress(view,Qt.LeftButton,pos=start)
        QTest.mouseMove(view,end)
        QTest.mouseRelease(view,Qt.LeftButton,pos=end)
    drag((40,50),(240,170))
    d.choose("solid_rect")
    assert d.grab().save("build/draw-palette.png")
    d.choose("crop")
    drag((20,20),(280,200))
    assert not d.canvas_selection.isEmpty()
    original=base.size()
    d.region_action("裁剪");assert d.base.width()<400
    d.history(False);assert d.base.size()==original
    d.choose("expand");d.expand_canvas();assert d.base.width()==432
    d.history(False);assert d.base.size()==original
    for k in ("elbow","emoji","pointer"):
        d.choose(k)
        drag((21,30),(87,107))
        assert d.marks[-1]["kind"]==("elbow" if k=="elbow" else "bitmap")
    d.choose("text")
    drag((40,60),(40,60))
    d.content.setPlainText("Inline text")
    QTest.keyClick(d.content,Qt.Key_Return,Qt.ControlModifier);assert d.marks[-1]["text"]=="Inline text"
    # Exercise actual viewport handles on the left display, including an out-of-canvas move.
    from fastcapture.editor.canvas import object_outline,handles
    from fastcapture.editor.selection import SelectionCanvas
    from fastcapture.documents.document import flatten,save_file,load_file
    d.choose("move")
    ellipse=dict(kind="ellipse",points=[[80,60],[200,160]],width=2,color="#123456",fill="#398abc")
    d.set_marks([ellipse],0)
    c.fit()
    app.processEvents()
    center=c.mapFromScene(QPointF(140,110))
    assert c.viewport().grab().toImage().pixelColor(center).name()=="#398abc"
    path=object_outline(ellipse)
    assert path.contains(QPointF(140,110)) and not path.contains(QPointF(83,63))
    assert d.dock.strip.width()==66 and d.buttons["move"].width()*2==66
    assert len(d.canvas.handles(ellipse))==8
    for i,pt in enumerate(handles(path.boundingRect())):
        d.set_marks([ellipse],0)
        delta=[(-10,-8),(0,-8),(10,-8),(10,0),(10,8),(0,8),(-10,8),(-10,0)][i]
        drag(pt.toTuple(),(pt.x()+delta[0],pt.y()+delta[1]))
        assert d.marks[0]["kind"]=="ellipse" and d.marks[0]["points"]!=ellipse["points"],i
    d.set_marks([ellipse],0)
    drag((140,110),(-15,10))
    assert d.base.width()==476 and d.base.height()==281,d.base.size()
    assert d.base.pixelColor(0,0).name()=="#ffffff"
    assert len(d.marks)==1 and d.marks[0]["kind"]=="ellipse"
    d.history(False)
    assert d.base.size()==base.size() and d.marks==[ellipse]
    d.choose("move")
    drag((400,120),(428,120))
    assert d.base.width()==428
    d.history(False)
    d.choose("crop")
    drag((40,40),(120,100))
    assert d.canvas_selection.width()==80,d.canvas_selection
    drag((120,70),(140,70))
    assert d.canvas_selection.width()==100,d.canvas_selection
    drag((90,70),(35,20))
    assert d.base.width()==415 and d.base.height()==250,d.base.size()
    from PySide6.QtGui import QPainterPath
    from PySide6.QtCore import QRectF
    mask=QPainterPath()
    mask.addEllipse(QRectF(30,40,80,60))
    c.set_mask(mask)
    drag((110,70),(130,70))
    assert c.mask.boundingRect().size().toTuple()==(100,60)
    assert not c.mask.contains(QPointF(31,41)) and c.mask.contains(QPointF(80,70))
    w,h=d.base.width(),d.base.height()
    drag((80,70),(-10,-20))
    assert d.base.width()==w+60 and d.base.height()==h+50
    assert c.mask.boundingRect().topLeft()==QPointF(0,0)
    assert not c.mask.contains(QPointF(1,1))
    d.choose("text")
    QTest.mouseClick(c.viewport(),Qt.LeftButton,pos=c.mapFromScene(QPointF(45,42)))
    d.content.setPlainText("Ab")
    d.text_value("text_bg","#ff00ff00")
    d.text_value("text_edge","#ff0000ff")
    d.canvas.color="#ff0000"
    d.apply_text()
    textmark=d.marks[-1]
    out=flatten(d.base,d.marks)
    box=object_outline(textmark).boundingRect().toAlignedRect()
    colors={out.pixelColor(x,y).name() for x in range(box.left(),box.right()) for y in range(box.top(),box.bottom())}
    assert {"#00ff00","#0000ff","#ff0000"}<=colors
    project=Path(tmp)/"colors.fcimg"
    save_file(project,d.base,d.marks)
    assert load_file(project)[1]==d.marks
    before=len(d.undo)
    with patch.object(c,"display",wraps=c.display) as redraw:
        d.opacity.setSliderDown(True)
        for value in range(98,20,-1): d.opacity.setValue(value)
        QTest.qWait(45)
        assert c.opacity_preview==21 and redraw.call_count==0
        d.opacity.setSliderDown(False)
        assert redraw.call_count==1 and len(d.undo)==before+1 and d.marks[-1]["opacity"]==21
    print("PASS eight handles, silhouette, original color, canvas union, precise two-column width, three text colors and single opacity commit")
    d.reject()
    print("PASS tool palette, selection, crop, expansion, undo, symbols and inline text",flush=True)
    from test_layout_controls import LayoutControls
    import test_workflows
    suite=unittest.TestSuite()
    for cls in [LayoutControls,*[c for c in vars(test_workflows).values() if isinstance(c,type) and issubclass(c,unittest.TestCase)]]:
        for n in unittest.defaultTestLoader.getTestCaseNames(cls):
            if n.startswith(("test_draw","test_new_symbols")):suite.addTest(cls(n))
    assert unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful()
