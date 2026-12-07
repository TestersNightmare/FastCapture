"""Exercise grouped palette entry points and overlapping selection layers on the left display."""
import os,sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from PySide6.QtCore import Qt,QPointF,QSettings,QTimer
from PySide6.QtGui import QColor,QImage
from PySide6.QtWidgets import QApplication,QMenu
from PySide6.QtTest import QTest
from fastcapture.editor.canvas import object_outline
from fastcapture.editor.drawing import DrawDialog,TOOL_GROUPS,TOOL_NAMES
from fastcapture.editor.draw_commands import menu_for
from fastcapture.documents.document import flatten,save_file,load_file
from fastcapture.ui.tool_buttons import MenuCorner

app=QApplication([])
primary=app.primaryScreen()
left=[s for s in app.screens() if s!=primary and s.geometry().right()<primary.geometry().left()]
assert len(left)==1
screen=left[0]
area=screen.availableGeometry()
for signal in (app.screenRemoved,app.screenAdded,app.primaryScreenChanged,screen.geometryChanged,primary.geometryChanged):
    signal.connect(lambda *_:os._exit(3))
def fail(t,v,tb):
    sys.__excepthook__(t,v,tb)
    os._exit(7)
sys.excepthook=fail
with TemporaryDirectory() as tmp:
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat,QSettings.UserScope,tmp)
    app.setOrganizationName("FastCaptureQA");app.setApplicationName("LayerMenus")
    source=QImage(280,180,QImage.Format_ARGB32_Premultiplied)
    source.fill(QColor(39,86,95,104))
    d=DrawDialog(source,[])
    d.setScreen(screen);d.move(area.x()+140,area.y()+80)
    assert area.contains(d.frameGeometry())
    d.show();app.processEvents()
    c=d.canvas
    def pos(x,y):return c.mapFromScene(QPointF(x,y))
    def drag(a,b):
        QTest.mousePress(c.viewport(),Qt.LeftButton,pos=pos(*a))
        QTest.mouseMove(c.viewport(),pos(*b))
        QTest.mouseRelease(c.viewport(),Qt.LeftButton,pos=pos(*b))
    def find(menu,text):return next(a for a in menu.actions() if a.text()==text)
    assert set(d.tool_actions)==set(TOOL_NAMES)
    for keys in TOOL_GROUPS:
        button=d.buttons[keys[0]]
        if len(keys)>1:
            assert button.findChild(MenuCorner) and [a.text() for a in button.menu().actions()]==[TOOL_NAMES[k] for k in keys]
    button=d.buttons["rect"]
    def switch_rect():
        assert button.menu().isVisible() and area.contains(button.menu().frameGeometry())
        a=d.tool_actions["rounded"]
        QTest.mouseClick(button.menu(),Qt.LeftButton,pos=button.menu().actionGeometry(a).center())
    marker=button.findChild(MenuCorner)
    import faulthandler
    faulthandler.dump_traceback_later(18,exit=True)
    QTimer.singleShot(100,switch_rect)
    QTest.mouseClick(button,Qt.LeftButton,pos=marker.geometry().center())
    assert d.preset=="rounded" and button.text()=="圆角矩形"
    d.choose("crop");c.fit()
    d.extra_strip.controls["select_shape"][1].setCurrentText("椭圆")
    drag((20,20),(125,105))
    assert len(d.marks)==1 and c.region_layer is d.marks[0]
    assert not object_outline(d.marks[0]).contains(QPointF(23,23))
    assert flatten(source,d.marks)==source,"creating a layer changed translucent pixels"
    d.canvas.color="#ff8020"
    d.region_action("填色")
    assert len(d.marks)==1 and flatten(source,d.marks).pixelColor(70,60)==QColor("#ff8020")
    d.choose("crop")
    drag((150,30),(220,100))
    assert len(d.marks)==2 and c.region_layer is d.marks[1]
    drag((185,65),(75,60))
    assert len(d.marks)==2 and c.region_layer is d.marks[1]
    d.choose("move")
    red=dict(kind="rect",points=[[35,25],[118,102]],width=1,color="#ed0000",fill="#ed0000")
    blue=dict(red,color="#0000ff",fill="#0000ff")
    d.change(d.marks+[red,blue])
    view=c.viewport();center=pos(77,65)
    QTest.mouseClick(view,Qt.LeftButton,pos=center)
    QTest.mouseClick(view,Qt.LeftButton,Qt.ShiftModifier,pos=center)
    assert c.multi=={2,3} and c.selected==2
    def order(menu,*args):
        entries=menu.actions()
        parent_action=next(a for a in entries if a.text()=="图层顺序")
        group=parent_action.menu()
        targets=group.actions()
        assert len(targets)==2
        lower=targets[1].menu()
        find(lower,"放到另一选中层前面").trigger()
    def reorder_menu():
        menu=app.activePopupWidget()
        assert isinstance(menu,QMenu) and area.contains(menu.frameGeometry())
        order(menu)
        menu.close()
    QTimer.singleShot(100,reorder_menu)
    menu_for(d,center)
    assert d.marks[3] is red and c.multi=={2,3} and c.selected==3
    assert flatten(source,d.marks).pixelColor(77,65)==QColor("#ed0000")
    d.history(False);assert d.marks[-1] is blue
    d.history(True);assert d.marks[-1] is red
    project=Path(tmp)/"layers.fcimg"
    save_file(project,source,d.marks)
    im,marks=load_file(project)
    assert im.size()==source.size() and marks==d.marks and flatten(im,marks)==flatten(source,d.marks)
    d.choose("number")
    d.change_step_format("A")
    d.letter.setText("AA");d.letter.editingFinished.emit()
    assert d.detail.value()==27 and c.new_mark([10,10])["text"]=="AA"
    d.choose("lens");d.stroke_width.setValue(0)
    m=c.new_mark([10,10]);assert m["no_outline"]
    from fastcapture.editor.draw_commands import object_command
    d.choose("brace")
    m=c.new_mark([20,20]);m["points"]=[[20,20],[38,110]]
    d.choose("move");d.set_marks([m],0)
    object_command(d,"水平拉直")
    bounds=object_outline(d.marks[0]).boundingRect()
    assert bounds.width()>bounds.height()>4
    object_command(d,"垂直拉直")
    assert d.marks[0]["points"]==m["points"]
    d.reject()
    print("PASS grouped tool corner menu, translucent ellipse layers, independent move, covered layer selection, relative order, undo/redo and saved project")
