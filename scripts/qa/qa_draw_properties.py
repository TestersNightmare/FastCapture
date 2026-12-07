"""Exercise the reference property families on the designated left-hand secondary display."""
from pathlib import Path
from unittest.mock import patch
from tempfile import TemporaryDirectory
import os,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from PySide6.QtCore import Qt,QRectF,QPointF,QSettings
from PySide6.QtGui import QColor,QImage,QPainter
from PySide6.QtWidgets import QApplication,QCheckBox,QComboBox
from PySide6.QtTest import QTest
from fastcapture.editor.drawing import DrawDialog
from fastcapture.documents.document import flatten,load_file,save_file,checked_mark
from fastcapture.editor.draw_commands import align,object_command
from fastcapture.editor.draw_styles import FIELDS,defaults
from fastcapture.editor.selection import rectangle
from fastcapture.editor.canvas import object_outline

app=QApplication([])
primary=app.primaryScreen()
left=[s for s in app.screens() if s!=primary and s.geometry().right()<primary.geometry().left()]
assert len(left)==1
screen=left[0];area=screen.availableGeometry()
for signal in (app.screenRemoved,app.screenAdded,app.primaryScreenChanged,screen.geometryChanged):
    signal.connect(lambda *_:os._exit(3))
def fail(typ,value,tb):
    sys.__excepthook__(typ,value,tb)
    os._exit(7)
sys.excepthook=fail
with TemporaryDirectory() as folder:
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat,QSettings.UserScope,folder)
    app.setOrganizationName("FastCaptureQA");app.setApplicationName("DrawingParameters")
    base=QImage(320,200,QImage.Format_ARGB32_Premultiplied);base.fill(Qt.white)
    with QPainter(base) as p:
        for x in range(0,320,9):p.fillRect(x,0,3,200,QColor("#587cba"))
    dlg=DrawDialog(base,[])
    dlg.setScreen(screen);dlg.move(area.x()+90,area.y()+65)
    assert area.contains(dlg.frameGeometry())
    dlg.show();app.processEvents()
    count=0
    for tool in dlg.buttons:
        if tool=="stamp":
            path=Path(folder)/"stamp.png";assert base.save(str(path))
            with patch("fastcapture.editor.drawing.QFileDialog.getOpenFileName",return_value=(str(path),"")):dlg.choose(tool)
        else:dlg.choose(tool)
        dlg.shadow.setChecked(True);app.processEvents()
        assert area.contains(dlg.frameGeometry()),tool
        kind=dlg.canvas.tool
        for key,title,kinds,spec,default in FIELDS:
            if kind not in kinds: continue
            group,w=dlg.extra_strip.controls[key]
            if group.isHidden():continue
            if spec=="color":
                with patch("fastcapture.editor.draw_styles.QColorDialog.getColor",return_value=QColor("#34215a")):w.click()
                assert dlg.extra[key]=="#34215a"
            elif spec is bool:w.setChecked(not w.isChecked())
            elif isinstance(spec[0],int):w.setValue(spec[1] if spec[1]<=255 else 40)
            else:w.setCurrentIndex(1 if w.currentIndex()!=1 else 0)
            count+=1
        if kind in ("move","browse","crop","expand","bucket","stamp","pointer","emoji"):continue
        m=dlg.canvas.new_mark([35,35],"AB\n中文")
        m["points"]=[[35,35],[90,52],[100,124],[178,111]]
        checked_mark(m);out=flatten(base,[m])
        assert out!=base,(tool,m)
        assert not object_outline(m).isEmpty(),tool
        project=Path(folder)/(tool+".fcimg")
        save_file(project,base,[m])
        img,marks=load_file(project)
        assert marks==[m] and flatten(img,marks)==out,tool
    dlg.choose("lens")
    lens=dlg.canvas.new_mark([20,20]);lens["points"]=[[20,20],[126,100]]
    assert flatten(base,[dict(lens,lens_percent="150%")])!=flatten(base,[dict(lens,lens_percent="250%")])
    dlg.choose("crop")
    dlg.extra_strip.controls["select_shape"][1].setCurrentText("椭圆")
    c=dlg.canvas;c.fit()
    QTest.mousePress(c.viewport(),Qt.LeftButton,pos=c.mapFromScene(QPointF(45,45)))
    QTest.mouseMove(c.viewport(),c.mapFromScene(QPointF(145,125)))
    QTest.mouseRelease(c.viewport(),Qt.LeftButton,pos=c.mapFromScene(QPointF(145,125)))
    assert not c.mask.isEmpty() and not c.mask.contains(QPointF(47,47))
    # Exercise the real canvas preview and both exits without opening any auxiliary test window.
    from fastcapture.editor.edit_dialogs import Parameters
    before=dlg.base.copy()
    with patch.object(Parameters,"exec",return_value=0):
        dlg.region_action("聚光灯")
    assert dlg.base==before
    mask=c.mask
    with patch.object(Parameters,"exec",return_value=1):
        dlg.region_action("聚光灯")
    assert dlg.base.pixelColor(5,5)!=before.pixelColor(5,5) and dlg.base.pixelColor(75,75)==before.pixelColor(75,75)
    dlg.base=before
    dlg.set_marks([])
    c.set_mask(mask)
    dlg.region_action("填色")
    assert flatten(base,dlg.marks).pixelColor(47,47)==base.pixelColor(47,47)
    dlg.choose("move")
    objects=[dict(kind="rect",points=[[10,10],[20,25]],width=2,color="#ff0000"),
             dict(kind="ellipse",points=[[50,30],[83,65]],width=2,color="#00ff00")]
    dlg.set_marks(objects,0);c.multi={0,1}
    align(dlg,"左对齐")
    assert dlg.marks[1]["points"][0][0]==10
    object_command(dlg,"置顶");assert dlg.marks[-1]["kind"]=="rect"
    dlg.choose("expand")
    for k,v in (("expand_mode","宽高与锚点"),("anchor","右下")):dlg.extra_strip.controls[k][1].setCurrentText(v)
    dlg.extra_strip.controls["edge_first"][1].setChecked(False)
    dlg.extra_strip.controls["expand_w"][1].setValue(22);dlg.extra_strip.controls["expand_h"][1].setValue(16)
    dlg.expand_canvas();assert dlg.base.size().toTuple()==(342,216)
    dlg.reject()
    print("PASS left secondary, reference property controls",count,"with rendering, round trip, selection, layer order, alignment and anchor")

