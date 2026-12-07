"""Exercise the save confirmations and rendered glyph on the verified secondary screen."""
from pathlib import Path
base=Path(__file__).with_name("qa_file_dialog_grid.py")
exec(compile(base.read_text(encoding="utf8").split("root=Path(temp.name)")[0],str(base),"exec"))
from fastcapture.recording.recorder import Recorder
from PySide6.QtWidgets import QLabel

ed=ctl.edit(im)
ed.revision=ed.saved+1

def answer(button,name=None):
    box=app.activeModalWidget()
    assert isinstance(box,QMessageBox),box
    inside(box)
    label=next(w for w in box.findChildren(QLabel) if w.isVisible() and not w.pixmap().isNull())
    image=label.pixmap().toImage()
    accent=box.palette().link().color()
    ink=[image.pixelColor(x,y) for y in range(image.height()) for x in range(image.width())]
    opaque=[p for p in ink if p.alpha()==255]
    assert opaque and all(p==accent for p in opaque),(box.windowTitle(),accent.name())
    assert sum(p.alpha()==0 for p in ink)>len(ink)*0.65
    if name: assert box.grab().save("build/save-question-"+name+".png")
    QTest.mouseClick(box.button(button),Qt.LeftButton)

for mode in ("light","dark"):
    apply_theme(app,mode)
    QTimer.singleShot(100,lambda m=mode:answer(QMessageBox.Cancel,m))
    assert not ed.confirm_leave()
    QTimer.singleShot(100,lambda:answer(QMessageBox.No))
    assert not Recorder.confirm_recording_change(host,"放弃录像","删除这次未保存的录像？")

existing=Path(temp.name)/"already.png"
assert im.save(str(existing))
def try_overwrite():
    chooser=app.activeModalWidget()
    inside(chooser)
    QTimer.singleShot(100,lambda:answer(QMessageBox.No))
    chooser.accept()
    chooser.reject()
QTimer.singleShot(150,try_overwrite)
assert not QFileDialog.getSaveFileName(host,"保存图片",str(existing),"PNG (*.png)")[0]
print("Save changes, recording confirmation and file overwrite verified.",flush=True)
ed.saved=ed.revision
host.hide()
QTimer.singleShot(0,app.quit)
app.exec()
