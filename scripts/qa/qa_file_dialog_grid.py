"""Test the real Qt open/save/directory dialogs and their grid on the verified left screen."""
from pathlib import Path
from unittest.mock import patch
base=Path(__file__).with_name("qa_custom_frame.py")
exec(compile(base.read_text(encoding="utf8").split("host.resize(1130,720)")[0],str(base),"exec"))
from PySide6.QtWidgets import QWidget,QDialogButtonBox,QComboBox,QSplitter,QTreeView,QListView,QAbstractItemView
from PySide6.QtCore import QTimer,QUrl
from fastcapture.ui.ui_theme import apply_theme
# Constrain first show as well as input, even when Qt restores geometry from another scale.
from PySide6.QtCore import QObject,QEvent
class LeftOnly(QObject):
    def eventFilter(self,w,event):
        if isinstance(w,QWidget) and w.isWindow() and event.type()==QEvent.Show:
            w.setScreen(left())
            if not area.contains(w.frameGeometry()):
                w.resize(w.size().boundedTo(area.size()-QSize(12,12)))
                w.move(area.center()-w.rect().center())
            inside(w)
        return False
guard=LeftOnly(app)
app.installEventFilter(guard)
host.resize(min(920,area.width()-60),min(570,area.height()-60))
host.move(area.center()-host.rect().center())
inside(host)
host.show()
root=Path(temp.name)/"示例图片"
root.mkdir()
(root/"作品").mkdir()
for name in ("日落.png","城市.png","海边.png"):
    assert im.save(str(root/name))
(root/"其他.txt").write_text("test")
filters="图片 (*.png);;所有文件 (*)"
def inspect(d,mode):
    inside(d)
    app.processEvents()
    from types import SimpleNamespace
    def get(name):return d.findChild(QWidget,name)
    ui=SimpleNamespace(sidebar=get("sidebar"),splitter=get("splitter"),name=get("fileNameEdit"),types=get("fileTypeCombo"),
        location=get("lookInCombo"),box=get("buttonBox"),navigation=[get(n) for n in ("backButton","forwardButton","toParentButton","newFolderButton","listModeButton","detailModeButton")])
    def rect(w):return QRect(w.mapTo(d,QPoint()),w.size())
    side=rect(ui.sidebar)
    file_list=rect(d.findChild(QTreeView,"treeView") if d.viewMode()==QFileDialog.Detail else d.findChild(QListView,"listView"))
    f,r,loc=rect(ui.name),rect(ui.types),rect(ui.location)
    allow=ui.box.button(QDialogButtonBox.Save if mode=="save" else QDialogButtonBox.Open)
    cancel=ui.box.button(QDialogButtonBox.Cancel)
    print(mode,"source",loc.getRect(),"sidebar",side.getRect(),"list",file_list.getRect(),"name",f.getRect(),"type",r.getRect(),"accept",rect(allow).getRect(),"cancel",rect(cancel).getRect(),allow.text(),cancel.text(),flush=True)
    for label,y in (("lookInLabel",loc.y()),("fileNameLabel",f.y()),("fileTypeLabel",r.y())):
        wr=rect(d.findChild(QLabel,label))
        assert wr.y()==y and wr.height()==f.height() and wr.right()+1==f.left()
    assert f.left()==r.left()==loc.left()==file_list.left()
    assert all(rect(b).top()==loc.top() and rect(b).height()==loc.height() and b.width()==b.height() for b in ui.navigation if b.isVisible())
    assert rect(allow).top()==f.top() and rect(allow).height()==f.height()
    assert rect(cancel).top()==r.top() and rect(cancel).height()==r.height()
    assert rect(allow).left()==rect(cancel).left()==f.right()+1
    assert not rect(cancel).intersects(d._fc_outline.grip.geometry())
    assert rect(cancel).bottom()==d.height()-2
    assert rect(ui.navigation[-1]).right()==d.width()-2
    if d.devicePixelRatioF()==1:
        img=d.grab().toImage()
        for b in ui.navigation[1:]:
            if not b.isVisible():continue
            pt=rect(b).topLeft()+QPoint(0,2)
            assert img.pixelColor(pt)==b.palette().mid().color()
            assert img.pixelColor(pt-QPoint(1,0))!=b.palette().mid().color(),("double separator",b.objectName())
    assert not ui.sidebar.horizontalScrollBar().isVisible()
    assert ("保存" if mode=="save" else "选择" if mode=="directory" else "打开") in allow.text(),allow.text()
    assert cancel.text()=="取消"
    assert all(b.toolTip() in ("后退","前进","上一级目录","新建文件夹","列表视图","详细视图") for b in ui.navigation)
    return ui
def run(mode,theme):
    apply_theme(app,theme)
    fired=[]
    def interact():
        d=app.activeModalWidget()
        inside(d)
        d.resize(min(640,area.width()-100),min(420,area.height()-90))
        d.move(area.center()-d.rect().center())
        app.processEvents()
        ui=inspect(d,mode)
        d.resize(460,320)
        app.processEvents()
        inspect(d,mode)
        d.resize(640,420)
        app.processEvents()
        ui.splitter.setSizes([145,460])
        app.processEvents()
        inspect(d,mode)
        if mode=="open":
            QTest.mouseClick(ui.navigation[-1],Qt.LeftButton)
            assert d.viewMode()==QFileDialog.Detail
            QTest.mouseClick(ui.navigation[-2],Qt.LeftButton)
            assert d.viewMode()==QFileDialog.List
            d.setDirectory(str(root/"作品"))
            QTest.mouseClick(ui.navigation[0],Qt.LeftButton)
            assert Path(d.directory().absolutePath())==root
            QTest.mouseClick(ui.navigation[1],Qt.LeftButton)
            assert Path(d.directory().absolutePath())==root/"作品"
            QTest.mouseClick(ui.navigation[2],Qt.LeftButton)
            assert Path(d.directory().absolutePath())==root
            d.selectNameFilter("所有文件 (*)")
            d.selectNameFilter("图片 (*.png)")
            assert d.selectedNameFilter()=="图片 (*.png)"
            view=d.findChild(QListView,"listView")
            model=view.model()
            idx=model.index(str(root/"海边.png"))
            assert idx.isValid() and view.visualRect(idx).isValid()
            QTest.mouseClick(view.viewport(),Qt.LeftButton,pos=view.visualRect(idx).center())
            assert ui.name.text()=="海边.png",ui.name.text()
        elif mode=="multi":
            ui.name.setText('"日落.png" "城市.png"')
        elif mode=="save":
            ui.name.setText("导出.png")
        elif mode=="directory":
            d.setDirectory(str(root/"作品"))
        app.processEvents()
        if mode in ("open","save") and d.devicePixelRatioF()==1:
            assert d.grab().save(f"build/files-{mode}-{theme}.png")
        fired.append(True)
        assert ui.box.button(QDialogButtonBox.Save if mode=="save" else QDialogButtonBox.Open).isEnabled(),(mode,ui.name.text())
        d.accept()
        if d.isVisible():d.reject()
    QTimer.singleShot(220,interact)
    if mode=="open":
        path,flt=QFileDialog.getOpenFileName(host,"打开图片",str(root),filters)
        assert Path(path)==root/"海边.png" and flt=="图片 (*.png)",(path,flt)
    elif mode=="multi":
        files,flt=QFileDialog.getOpenFileNames(host,"选择图片",str(root),filters)
        assert {Path(p).name for p in files}=={"日落.png","城市.png"}
    elif mode=="save":
        path,flt=QFileDialog.getSaveFileName(host,"保存图片",str(root/"预览.png"),filters)
        assert Path(path)==root/"导出.png" and flt=="图片 (*.png)",(path,flt)
    else:
        path=QFileDialog.getExistingDirectory(host,"默认保存目录",str(root))
        assert Path(path)==root/"作品",path
    assert fired
for theme in ("dark","light"):
    for mode in ("open","multi","save","directory"):
        run(mode,theme)
# Exercise create-folder inside the disposable directory, and cancel without a selection.
apply_theme(app,"dark")
def new_folder():
    d=app.activeModalWidget()
    inside(d)
    before=set(root.iterdir())
    def name_folder():
        prompt=app.activeModalWidget()
        if isinstance(prompt,QInputDialog):
            inside(prompt)
            prompt.setTextValue("新建目录测试")
            prompt.accept()
    QTimer.singleShot(80,name_folder)
    QTest.mouseClick(d.findChild(QToolButton,"newFolderButton"),Qt.LeftButton)
    QTest.qWait(60)
    assert any(p.is_dir() for p in set(root.iterdir())-before)
    d.reject()
QTimer.singleShot(200,new_folder)
assert QFileDialog.getExistingDirectory(host,"默认保存目录",str(root))==""
if host.devicePixelRatioF()==1:
    def screenshot():
        d=app.activeModalWidget()
        inside(d)
        d.resize(640,380)
        d.move(area.center()-d.rect().center())
        view=d.findChild(QListView,"listView")
        QTest.mouseClick(d.findChild(QToolButton,"listModeButton"),Qt.LeftButton)
        QTest.qWait(80)
        index=view.model().index(str(Path("icon/logo.png").resolve()))
        QTest.mouseClick(view.viewport(),Qt.LeftButton,pos=view.visualRect(index).center())
        inside(d)
        assert d.grab().save("build/files-open-dark.png")
        d.reject()
    QTimer.singleShot(240,screenshot)
    assert not QFileDialog.getOpenFileNames(host,"打开图片",str(Path("icon").resolve()),filters)[0]
host.hide()
print("Verified file functions and alignment at scale",host.devicePixelRatioF(),flush=True)
QTimer.singleShot(0,app.quit)
app.exec()
