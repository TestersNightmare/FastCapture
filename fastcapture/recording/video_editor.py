from fastcapture.ui.i18n import tr
import os
import tempfile
from pathlib import Path
from PySide6.QtCore import Qt,QUrl,QProcess,QRect,Signal,QSettings,QSignalBlocker
from PySide6.QtGui import QColor,QPainter,QImage
from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput,QVideoSink
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QWidget,QPushButton,QLabel,QFileDialog,
                               QDoubleSpinBox,QCheckBox)

from fastcapture.recording.media_tools import encoder

class Preview(QWidget):
    clicked=Signal()

    def __init__(self,parent):
        super().__init__(parent)
        self.sink=QVideoSink(self)
        self.image=QImage()
        self.sink.videoFrameChanged.connect(self.frame)
        self.setToolTip(tr("单击播放或暂停"))

    def frame(self,frame):
        # Keep the last decoded picture when the backend emits an empty end-of-stream frame.
        if frame.isValid():
            self.image=frame.toImage()
            self.update()

    def paintEvent(self,event):
        p=QPainter(self)
        p.fillRect(self.rect(),Qt.black)
        if not self.image.isNull():
            rect=QRect(self.rect().topLeft(),self.image.size().scaled(self.size(),Qt.KeepAspectRatio))
            rect.moveCenter(self.rect().center())
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(rect,self.image)

    def mouseReleaseEvent(self,event):
        if event.button()==Qt.LeftButton:
            self.clicked.emit()

class TrimTimeline(QWidget):
    scrubbed=Signal(int)
    marked=Signal(int,int)
    margin=20

    def __init__(self,parent):
        super().__init__(parent)
        self.length=self.position=0
        self.bounds=[0,0]
        self.drag=None
        self.setFixedHeight(24)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setToolTip(tr("拖动「入」「出」预览剪辑边界，点击轨道定位"))
        self.setAccessibleName(tr("剪辑时间轴"))

    def x_at(self,ms):
        return self.margin+round((self.width()-2*self.margin)*ms/max(1,self.length))

    def paintEvent(self,event):
        p=QPainter(self)
        left,right=map(self.x_at,self.bounds)
        y=self.height()//2
        p.fillRect(self.margin,y-2,self.width()-2*self.margin,4,self.palette().mid().color())
        p.fillRect(left,y-3,right-left,6,self.palette().link().color())
        x=self.x_at(self.position)
        p.fillRect(x-1,1,2,self.height()-2,self.palette().text().color())
        for anchor,caption in ((left-self.margin,"入"),(right,"出")):
            box=QRect(anchor,2,self.margin,self.height()-4)
            p.fillRect(box,self.palette().highlight().color())
            p.setPen(self.palette().highlightedText().color())
            p.drawText(box,Qt.AlignCenter,caption)

    def mousePressEvent(self,event):
        if event.button()!=Qt.LeftButton or not self.length: return
        x=event.position().x()
        left,right=map(self.x_at,self.bounds)
        # Opposite-facing grips remain individually accessible even for a very short clip.
        self.drag=0 if left-self.margin<=x<=left else 1 if right<=x<=right+self.margin else 2
        anchor=(left,right)[self.drag] if self.drag<2 else x
        self.offset=x-anchor
        if self.drag==2: self.mouseMoveEvent(event)

    def mouseMoveEvent(self,event):
        if self.drag is None: return
        ms=round((event.position().x()-self.offset-self.margin)*self.length/max(1,self.width()-2*self.margin))
        ms=max(0,min(self.length,ms))
        if self.drag==2: self.scrubbed.emit(ms)
        else: self.marked.emit(self.drag,ms)

    def mouseReleaseEvent(self,event):
        if event.button()==Qt.LeftButton:
            self.mouseMoveEvent(event)
            self.drag=None

    def keyPressEvent(self,event):
        # Keep keyboard seeking available on the new two-handle timeline.
        positions={Qt.Key_Left:self.position-100,Qt.Key_Right:self.position+100,
                   Qt.Key_Home:0,Qt.Key_End:self.length}
        if event.key() in positions and self.length:
            self.scrubbed.emit(max(0,min(self.length,positions[event.key()])))
        else:
            super().keyPressEvent(event)

class VideoEditor(QDialog):
    def __init__(self,path):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.path = path
        self.setProperty('fcResizeGrip',True)  # The video preview grows with its window.
        self.setWindowTitle("录像剪辑 · "+path.name)
        self.resize(820,560)
        layout = QVBoxLayout(self)
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.preview = Preview(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoSink(self.preview.sink)
        self.preview.clicked.connect(self.toggle)
        layout.addWidget(self.preview,1)
        self.seek = TrimTimeline(self)
        layout.addWidget(self.seek)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.play = QPushButton("播放")
        row.addWidget(self.play)
        self.play.clicked.connect(self.toggle)
        self.seek.scrubbed.connect(self.preview_at)
        self.seek.marked.connect(self.set_mark)
        self.player.positionChanged.connect(self.position_changed)
        self.player.playbackStateChanged.connect(lambda state:self.play.setText("暂停" if state==QMediaPlayer.PlaybackState.PlayingState else "播放"))
        self.times = []
        for index,label in enumerate(("入点","出点")):
            mark = QPushButton(label)
            time = QDoubleSpinBox()
            time.setDecimals(3)
            time.setSuffix(" 秒")
            row.addWidget(mark)
            row.addWidget(time)
            mark.clicked.connect(lambda checked=False,i=index:self.set_mark(i,self.player.position()))
            time.setKeyboardTracking(False)
            time.valueChanged.connect(lambda seconds,i=index:self.set_mark(i,round(seconds*1000)))
            self.times.append(time)
        self.mute = QCheckBox("导出静音")
        row.addWidget(self.mute)
        self.export = QPushButton("导出片段")
        self.export.setEnabled(False)
        self.export.clicked.connect(self.save)
        row.addWidget(self.export)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.player.errorOccurred.connect(lambda _,msg:self.note.setText(msg))
        self.player.durationChanged.connect(self.duration)
        self.player.mediaStatusChanged.connect(self.loaded)
        self.job = QProcess(self)
        self.job.finished.connect(self.exported)
        self.job.errorOccurred.connect(self.error)
        self.temp = None
        self.player.setSource(QUrl.fromLocalFile(str(path)))

    def duration(self,ms):
        old=self.seek.length
        self.seek.length=ms
        self.seek.bounds=[min(self.seek.bounds[0],max(0,ms-1)),
                          ms if self.seek.bounds[1]==old else min(ms,self.seek.bounds[1])]
        for t,value in zip(self.times,self.seek.bounds):
            with QSignalBlocker(t):
                t.setRange(0,ms/1000)
                t.setValue(value/1000)
        self.seek.update()
        self.export.setEnabled(ms>0 and self.job.state()==QProcess.NotRunning)

    def loaded(self,status):
        if status==QMediaPlayer.LoadedMedia and self.preview.image.isNull():
            self.player.pause()

    def position_changed(self,ms):
        self.seek.position=ms
        self.seek.update()

    def set_mark(self,index,ms):
        if not self.seek.length: return
        lo,hi=self.seek.bounds
        ms=max(0,min(ms,hi-1)) if index==0 else max(lo+1,min(ms,self.seek.length))
        self.seek.bounds[index]=ms
        with QSignalBlocker(self.times[index]):
            self.times[index].setValue(ms/1000)
        self.preview_at(ms)

    def preview_at(self,ms):
        self.player.pause()
        self.player.setPosition(min(ms,max(0,self.seek.length-1)))
        self.position_changed(ms)

    def toggle(self):
        if self.player.playbackState()==QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            if self.player.position()>=self.seek.length-1:
                self.player.setPosition(self.seek.bounds[0])
            self.player.play()

    def save(self):
        start,end = [t.value() for t in self.times]
        if end<=start:
            self.note.setText("出点必须晚于入点")
            return
        # Default to the configured recording directory while keeping Save As available for each clip.
        folder=Path(QSettings().value("record/directory","") or self.path.parent)
        file,_ = QFileDialog.getSaveFileName(self,tr("保存片段"),str(folder/(self.path.stem+"-片段.mp4")),"MP4 (*.mp4);;Windows Media (*.wmv)")
        if not file:
            return
        self.target = Path(file)
        if self.target.exists():
            self.note.setText("请选择新的输出文件名")
            return
        engine = encoder()
        if not engine:
            self.note.setText("未找到 FFmpeg")
            return
        try:
            self.temp = tempfile.TemporaryDirectory(dir=self.target.parent,prefix=".FastCapture-edit-")
        except OSError as ex:
            self.note.setText(str(ex))
            return
        self.part = Path(self.temp.name)/("clip"+self.target.suffix)
        args = ["-hide_banner","-loglevel","error","-nostdin","-ss",str(start),"-i",str(self.path),"-t",str(end-start),"-map","0:v:0"]
        args += ["-an"] if self.mute.isChecked() else ["-map","0:a:0?"]
        args += ["-vf","pad=ceil(iw/2)*2:ceil(ih/2)*2,format=yuv420p"]
        args += ["-c:v","wmv2","-q:v","3","-c:a","wmav2"] if self.target.suffix.lower()==".wmv" else ["-c:v","libx264","-preset","veryfast","-crf","19","-c:a","aac"]
        self.export.setEnabled(False)
        self.note.setText(tr("正在导出片段…"))
        self.job.start(engine,args+[str(self.part)])

    def exported(self,code,status):
        try:
            if code:
                raise OSError(bytes(self.job.readAllStandardError()).decode("utf-8","replace")[-500:])
            os.rename(self.part,self.target)
            self.note.setText("已保存至 "+str(self.target))
        except OSError as ex:
            self.note.setText(str(ex))
        finally:
            self.cleanup()

    def error(self,err):
        if err==QProcess.ProcessError.FailedToStart:
            self.note.setText(self.job.errorString())
            self.cleanup()

    def cleanup(self):
        if self.temp:
            self.temp.cleanup()
            self.temp = None
        self.export.setEnabled(True)

    def closeEvent(self,e):
        if self.job.state()!=QProcess.ProcessState.NotRunning:
            self.note.setText("正在导出，完成后可以关闭")
            e.ignore()
        else:
            self.player.stop()
            e.accept()

