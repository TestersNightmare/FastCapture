"""FFmpeg runs in its own process. Publish only finalized recordings."""
from fastcapture.ui.i18n import tr
import os
import re
import shutil
import sys
import subprocess
import tempfile
from datetime import datetime
from fastcapture.paths import RESOURCE_ROOT
from pathlib import Path
from time import monotonic
from uuid import uuid4

from PySide6.QtCore import Qt, QProcess, QStandardPaths, QTimer,QSettings,QRect
from PySide6.QtGui import QGuiApplication,QCursor
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QPushButton,
                               QFileDialog,QLabel,QCheckBox,QGroupBox,QRadioButton,QButtonGroup,QGridLayout,QSizePolicy,QMessageBox,
                               QWidget,QSlider)
from ctypes import wintypes
from fastcapture.ui.option_widgets import Choices,symbol
from fastcapture.ui.icons import save_question_pixmap
import fastcapture.integrations.windows as windows
from fastcapture.recording.media_tools import encoder
from fastcapture.recording.recording_border import RecordingBorder
from fastcapture.recording.camera_preview import CameraPreview,FRAME_WIDTH,FRAME_HEIGHT

# Long edge, frame rate and palette size; small captures keep their native dimensions.
GIF_PRESETS={"小体积":(640,8,64),"均衡":(960,12,128),"高清":(1440,20,256)}

def gif_filter(preset,source_rate):
    edge,rate,colors=GIF_PRESETS[preset]
    filters=(f"fps={min(rate,int(source_rate))}:round=up,"
             f"scale=w='min(iw,{edge})':h='min(ih,{edge})':force_original_aspect_ratio=decrease:flags=lanczos")
    return filters,colors

class Recorder(QDialog):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.state = "idle"
        self.engine = encoder()
        self.process = QProcess(self)
        # Keep binary preview pixels on stdout and FFmpeg diagnostics/progress on stderr.
        self.preview=None
        self.process.readyReadStandardOutput.connect(self.read_preview)
        self.process.readyReadStandardError.connect(self.read_progress)
        self.process.finished.connect(self.process_finished)
        self.process.errorOccurred.connect(self.process_error)
        self.loopback=QProcess(self)
        self.loopback.finished.connect(self.audio_finished)
        self.audio_fault=""
        self.devices = QProcess(self)
        self.devices.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.devices.finished.connect(self.got_devices)
        media=Path(sys._MEIPASS)/"media" if getattr(sys,"frozen",False) else RESOURCE_ROOT/"build"/"media"
        self.camera_engine=media/"webcam_capture.exe"
        self.camera_devices=QProcess(self)
        self.camera_devices.finished.connect(self.got_native_devices)
        self.camera_host=None
        self.camera_size=None
        self.graphics=QProcess(self)
        self.graphics.finished.connect(self.graphics_finished)
        self.preselected=None
        self.selection=None
        self.last_saved=None
        self.capture_warning=""
        self.border=RecordingBorder(self)
        self.camera_start=QTimer(self,singleShot=True,interval=15000)
        self.camera_start.timeout.connect(self.camera_timeout)
        self.setWindowTitle(tr("屏幕录像机"))
        outer=QVBoxLayout(self)
        outer.setContentsMargins(8,6,8,8)
        outer.setSpacing(5)
        # Leave horizontal space flexible; each row shares it among its visible controls.
        outer.setAlignment(Qt.AlignTop)
        self.screen_group=QGroupBox("录制来源")
        outer.addWidget(self.screen_group)
        scope=QGridLayout(self.screen_group)
        scope.setHorizontalSpacing(10)
        scope.setVerticalSpacing(3)
        scope.setColumnStretch(0,1)
        scope.setColumnStretch(1,1)
        self.scope=QButtonGroup(self)
        for mode,title,image in [("window","窗口或对象","window"),("camera","摄像头","camera"),
                                 ("region","矩形区域","region"),("work","整个屏幕（不含任务栏）","screen"),
                                 ("ratio","固定比例","fixed"),("screen","整个屏幕","fit"),
                                 ("repeat","重复上次区域","redo")]:
            button=QRadioButton(title)
            button.setIcon(symbol(image))
            button.setProperty("mode",mode)
            self.scope.addButton(button)
            index=len(self.scope.buttons())-1
            button.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
            scope.addWidget(button,index//2,index%2)
            if mode=="camera": button.setToolTip(tr("仅录制所选摄像头的画面"))
            button.setChecked(mode=="window")
        scope_width=max(b.sizeHint().width() for b in self.scope.buttons())
        for col in range(2): scope.setColumnMinimumWidth(col,scope_width)
        self.scope.buttonClicked.connect(lambda *_:setattr(self,"preselected",None))
        self.ratios=Choices("fixed",always_buttons=True)
        for w,h in ((4,3),(3,4),(16,9),(9,16)):
            self.ratios.addItem(f"{w}:{h}",(w,h),f"ratio{w}{h}")
        self.ratios.setCurrentText(QSettings().value("record/ratio","4:3"))
        self.ratios.currentIndexChanged.connect(lambda *_:QSettings().setValue("record/ratio",self.ratios.currentText()))
        scope.addWidget(self.ratios,4,0,1,2)
        self.ratios.hide()
        # A dedicated device picker keeps camera-only recording independent of the screen overlay preference.
        self.camera_source=Choices("camera",label_width=100)
        self.camera_source.hide()
        self.camera_source.currentIndexChanged.connect(self.source_device_changed)
        self.camera_source_row=QWidget()
        source_row=QHBoxLayout(self.camera_source_row)
        source_row.setContentsMargins(0,0,0,0)
        source_row.addWidget(QLabel(tr("摄像头设备")))
        source_row.addWidget(self.camera_source,1)
        self.camera_status=QLabel(tr("正在查找摄像头…"))
        source_row.addWidget(self.camera_status,1)
        self.camera_source_row.hide()
        scope.addWidget(self.camera_source_row,4,0,1,2)
        self.av_group=QGroupBox("音频和摄像头")
        outer.addWidget(self.av_group)
        av=QHBoxLayout(self.av_group)
        av.setSpacing(5)
        self.inputs=Choices("microphone",label_width=84)
        self.inputs.addItem("关闭","","microphone")
        self.camera=Choices("camera",label_width=84)
        self.camera.addItem("关闭","","camera")
        self.system_audio=QCheckBox("系统声音")
        self.system_audio.setToolTip(tr("录制系统播放的声音"))
        self.system_audio.setIcon(symbol("speaker"))
        self.system_audio.setChecked(QSettings().value("record/systemAudio",False,bool))
        self.system_audio.toggled.connect(lambda on:QSettings().setValue("record/systemAudio",on))
        self.mic_switch=QCheckBox("麦克风")
        self.cam_switch=QCheckBox("叠加摄像头")
        for switch,devices,image in ((self.mic_switch,self.inputs,"microphone"),(self.cam_switch,self.camera,"camera")):
            switch.setIcon(symbol(image))
            switch.clicked.connect(lambda on,b=devices:b.setCurrentIndex(max(1,b.property("lastDevice") or 1) if on else 0))
            devices.currentIndexChanged.connect(lambda i,b=devices,s=switch:self.device_changed(b,s,i))
        for switch in (self.mic_switch,self.system_audio,self.cam_switch):
            switch.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
            av.addWidget(switch,1)
        self.formats=Choices("video",always_buttons=True)
        for suffix,image in (("mp4","video"),("mkv","video"),("gif","gif"),("wmv","video")):
            self.formats.addItem(suffix.upper(),suffix,image)
        self.formats.setCurrentText(str(QSettings().value("record/format","mp4")).upper())
        formats_group=QGroupBox("格式")
        formats_row=QVBoxLayout(formats_group)
        formats_row.addWidget(self.formats)
        outer.addWidget(formats_group)
        self.options=QGroupBox("录制选项")
        opts=QGridLayout(self.options)
        for col in range(3): opts.setColumnStretch(col,1)
        self.pointer=QPushButton(symbol("move"),"显示鼠标指针")
        self.save_folder=QPushButton(symbol("open"),"保存目录")
        self.pointer.setCheckable(True)
        for btn in (self.pointer,self.save_folder):
            btn.setAutoDefault(False)
            btn.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
            btn.setStyleSheet("QPushButton:checked{background:palette(highlight);color:palette(highlighted-text);border:1px solid palette(link);border-radius:0;padding:3px;}")
        self.pointer.setChecked(QSettings().value("record/pointer",True,bool))
        self.pointer.toggled.connect(lambda on:QSettings().setValue("record/pointer",on))
        self.save_folder.clicked.connect(self.choose_recording_folder)
        self.save_folder.setToolTip(tr("设置停止录像时保存窗口默认打开的目录"))
        opts.setHorizontalSpacing(6)
        opts.setVerticalSpacing(4)
        self.fps=Choices("video")
        self.fps.addItems(["15","24","30","60"])
        self.fps.setCurrentText(QSettings().value("record/fps","15"))
        self.fps.currentIndexChanged.connect(lambda *_:QSettings().setValue("record/fps",self.fps.currentText()))
        frame_row=QHBoxLayout()
        frame_row.addWidget(QLabel(tr("帧率")))
        frame_row.addWidget(self.fps,1)
        opts.addLayout(frame_row,0,0)
        opts.addWidget(self.pointer,0,1)
        opts.addWidget(self.save_folder,0,2)
        self.device_row=QHBoxLayout()
        opts.addLayout(self.device_row,1,0,1,3)
        for text,choices in (("麦克风",self.inputs),("摄像头",self.camera)):
            group=QWidget()
            column=QVBoxLayout(group)
            column.setContentsMargins(0,0,0,0)
            column.setSpacing(2)
            column.addWidget(QLabel(tr(text)))
            column.addWidget(choices)
            self.device_row.addWidget(group,1)
            if choices is self.camera: self.overlay_devices=group
        self.camera_size_row=QWidget()
        size_row=QHBoxLayout(self.camera_size_row)
        size_row.setContentsMargins(0,0,0,0)
        size_label=QLabel(tr("成片中摄像头大小"))
        self.camera_percent=QSlider(Qt.Horizontal)
        self.camera_percent.setRange(10,100)
        self.camera_percent.setPageStep(10)
        self.camera_percent.setValue(QSettings().value("record/cameraPercent",100,int))
        self.camera_percent.setAccessibleName(tr(size_label.text()))
        size_label.setBuddy(self.camera_percent)
        self.size_value=QLabel()
        size_row.addWidget(size_label)
        size_row.addWidget(self.camera_percent,1)
        size_row.addWidget(self.size_value)
        self.camera_size_row.setToolTip(tr("按录制区域的宽、高等比容纳摄像头画面。100% 居中显示，比例不同的部分留黑边。"))
        self.show_camera_percent(self.camera_percent.value())
        self.camera_percent.valueChanged.connect(self.show_camera_percent)
        self.camera_percent.valueChanged.connect(lambda value:QSettings().setValue("record/cameraPercent",value))
        opts.addWidget(self.camera_size_row,2,0,1,3)
        self.camera_size_row.hide()
        self.displays=Choices("screen")
        for scr in QGuiApplication.screens():
            self.displays.addItem(scr.name(),scr.name(),"screen")
        current=QGuiApplication.screenAt(QCursor.pos()) or self.screen()
        self.displays.setCurrentText(current.name())
        scope.addWidget(self.displays,4,0,1,2)
        self.displays.hide()
        self.scope.buttonToggled.connect(self.scope_changed)
        self.gif_quality=Choices("gif")
        for name,(edge,rate,colors) in GIF_PRESETS.items():
            self.gif_quality.addItem(name)
            self.gif_quality.group.buttons()[-1].setToolTip(tr(f"最长边 {edge} px · 最高 {rate} 帧/秒 · {colors} 色"))
        self.gif_quality.setCurrentText(QSettings().value("record/gifQuality","均衡"))
        self.gif_quality.currentIndexChanged.connect(lambda *_:QSettings().setValue("record/gifQuality",self.gif_quality.currentText()))
        self.gif_label=QLabel(tr("GIF 画质"))
        opts.addWidget(self.gif_label,3,0,1,3)
        opts.addWidget(self.gif_quality,4,0,1,3)
        outer.addWidget(self.options)
        self.options.hide()
        self.formats.currentIndexChanged.connect(self.format_changed)
        self.note=QLabel()
        self.note.setTextFormat(Qt.PlainText)
        self.note.setWordWrap(True)
        self.note.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.note.hide()
        outer.addWidget(self.note)
        row=QHBoxLayout()
        outer.addLayout(row)
        self.duration=QLabel("00:00:00")
        self.duration.setAccessibleName(tr("已录制时长"))
        self.duration.setToolTip(tr("已录制时长"))
        row.addWidget(self.duration)
        self.start=QPushButton(symbol("record"),"录制")
        self.pause=QPushButton(symbol("pause"),"暂停")
        self.stop=QPushButton(symbol("stop"),"停止并保存")
        self.edit=QPushButton(symbol("draw"),"编辑")
        self.settings=QPushButton(symbol("settings"),"选项")
        for button in (self.start,self.edit,self.settings,self.pause,self.stop):
            button.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        self.settings.setCheckable(True)
        self.settings.toggled.connect(self.toggle_options)
        row.addWidget(self.settings,1)
        for button,callback in [(self.edit,self.edit_recording),(self.start,self.record),
                                (self.pause,self.toggle_pause),(self.stop,self.stop_recording)]:
            button.clicked.connect(callback)
            row.addWidget(button,1)
        self.start.setDefault(True)
        self.configure("idle")
        self.adjustSize()
        if self.engine:
            self.devices.start(self.engine,["-hide_banner","-list_devices","true","-f","dshow","-i","dummy"])
            if self.camera_engine.is_file():
                self.camera_devices.start(str(self.camera_engine),["--list"])
        else:
            self.message("未找到 FFmpeg。请恢复程序的 media 目录或安装 FFmpeg。")
            self.start.setEnabled(False)

    def toggle_options(self,visible):
        self.options.setVisible(visible)
        self.fit_height()

    def scope_changed(self,button,on):
        if on:
            mode=button.property("mode")
            self.ratios.setVisible(mode=="ratio")
            self.displays.setVisible(mode in ("work","screen"))
            camera_only=mode=="camera"
            self.camera_source_row.setVisible(camera_only)
            self.cam_switch.setVisible(not camera_only)
            self.av_group.setTitle("音频" if camera_only else "音频和摄像头")
            self.overlay_devices.setVisible(not camera_only)
            self.camera_size_row.setVisible(not camera_only and bool(self.camera.currentData()))
            self.pointer.setEnabled(not camera_only)
            self.configure(self.state)
            self.fit_height()

    def camera_only(self):
        return self.scope.checkedButton().property("mode")=="camera"

    def active_camera(self):
        return self.camera_source if self.camera_only() else self.camera

    def source_device_changed(self,index):
        if index>=0:
            QSettings().setValue("record/sourceCameraDevice",self.camera_source.currentData())

    def fit_height(self):
        # Release the old expanded layout minimum before asking Windows to shrink the frame.
        self.layout().invalidate()
        self.layout().activate()
        self.resize(self.width(),self.layout().totalHeightForWidth(self.width()) if self.layout().hasHeightForWidth() else self.sizeHint().height())

    def got_devices(self,*_):
        log = bytes(self.devices.readAllStandardOutput()).decode("utf-8","replace")
        # DirectShow's alternative identifier disambiguates cameras with identical display names.
        pattern=r'"([^"\r\n]+)" \((audio|video|none)\)[^\n]*\n(?:[^\n]*?Alternative name "([^"\r\n]+)")?'
        for name,kind,device_id in re.findall(pattern,log):
            if kind=="none" and not re.search(r"camera|webcam|摄像头",name,re.I): continue
            choices=self.inputs if kind=="audio" else self.camera
            if choices.findData(device_id or name)<0:
                choices.addItem(name,device_id or name)
        self.refresh_devices()

    def got_native_devices(self,*_):
        # Merge both COM registry views by moniker, including filters visible only to x86 clients.
        for line in bytes(self.camera_devices.readAllStandardOutput()).decode("utf-8","replace").splitlines():
            device_id,sep,name=line.partition("\t")
            if sep and name and self.camera.findData(device_id)<0:
                self.camera.addItem(name,device_id)
        self.refresh_devices()

    def refresh_devices(self):
        settings=QSettings()
        # Enumeration may arrive in two batches. Keep the preferred device until both registries are read.
        preferred=settings.value("record/sourceCameraDevice",settings.value("record/cameraDevice",""))
        self.camera_source.blockSignals(True)
        try:
            for i in range(1,self.camera.count()):
                device=self.camera.combo.itemData(i)
                if self.camera_source.findData(device)<0:
                    self.camera_source.addItem(self.camera.itemText(i),device)
            found=self.camera_source.findData(preferred)
            if found>=0 and self.state=="idle": self.camera_source.setCurrentIndex(found)
        finally:
            self.camera_source.blockSignals(False)
        available=self.camera_source.count()>0
        self.camera_source.setVisible(available)
        self.camera_status.setVisible(not available)
        if self.devices.state()==QProcess.NotRunning and self.camera_devices.state()==QProcess.NotRunning:
            self.camera_status.setText(tr("未找到摄像头"))
        previous=self.camera.findData(settings.value("record/cameraDevice",""))
        if previous>0 and self.state=="idle" and not self.camera.currentIndex():
            self.camera.setProperty("lastDevice",previous)
            if settings.value("record/cameraEnabled",False,bool):
                self.camera.setCurrentIndex(previous)
        for switch,devices in ((self.mic_switch,self.inputs),(self.cam_switch,self.camera)):
            switch.setToolTip(tr("未找到可用的"+switch.text() if devices.count()==1 else
                              devices.currentText() if devices.currentIndex()>0 else switch.text()))
        # Device buttons share the row; a long list collapses into one combo.
        for i,devices in enumerate((self.inputs,self.camera)):
            self.device_row.setStretch(i,devices.count() if devices.count()<=3 else 1)
        self.configure(self.state)

    def device_changed(self,devices,switch,index):
        # A compact toggle reuses the device chosen in the expanded options.
        if index>0:
            devices.setProperty("lastDevice",index)
        if devices is self.camera:
            # Restore only the same camera, even when Windows changes enumeration order.
            settings=QSettings()
            settings.setValue("record/cameraEnabled",index>0)
            if index>0: settings.setValue("record/cameraDevice",devices.currentData())
            self.camera_size_row.setVisible(index>0 and not self.camera_only())
            if self.options.isVisible(): self.fit_height()
        switch.setChecked(index>0)
        switch.setToolTip(tr(devices.currentText() if index>0 else switch.text()))

    def message(self,text):
        self.note.setText(text)
        self.note.setVisible(bool(text))

    def set_region(self,box):
        self.preselected=QRect(box)
        next(b for b in self.scope.buttons() if b.property("mode")=="region").setChecked(True)
        self.message(f"选区 {box.width()} × {box.height()} px")

    def format_changed(self,*_):
        suffix=self.formats.currentData()
        QSettings().setValue("record/format",suffix)
        self.configure(self.state)
        if self.state=="idle":
            self.message("")
        self.fit_height()

    def configure(self,state):
        self.state=state
        if self.preview is not None:
            if state in ("pausing","paused"):
                self.preview.caption="已暂停"
                self.preview.update()
            elif state not in ("opening_camera","recording"):
                self.preview.hide()
                self.preview.deleteLater()
                self.preview=None
        # Reopening the camera on resume keeps the existing region and its control strip visible.
        reconnecting=state=="opening_camera" and self.border.timer.isActive()
        self.border.set_recording(state in ("recording","pausing","paused") or reconnecting)
        if state not in ("opening_camera","recording","pausing","stopping"):
            self.camera_start.stop()
        idle=state=="idle"
        for widget in (self.screen_group,self.av_group,self.options,self.formats,self.start,self.edit,self.settings):
            widget.setEnabled(idle)
        sound=idle and self.formats.currentData()!="gif"
        self.inputs.setEnabled(sound)
        self.system_audio.setEnabled(sound)
        self.mic_switch.setEnabled(sound and self.inputs.count()>1)
        self.cam_switch.setEnabled(idle and self.camera.count()>1)
        self.start.setEnabled(idle and bool(self.engine) and (not self.camera_only() or bool(self.camera_source.currentData())))
        for widget in (self.gif_label,self.gif_quality):
            widget.setVisible(self.formats.currentData()=="gif")
        self.start.setVisible(idle)
        self.duration.setVisible(state in ("recording","pausing","paused","stopping","opening_camera","joining","palette","unsaved"))
        self.edit.setVisible(idle)
        self.settings.setVisible(idle)
        self.pause.setVisible(not idle)
        self.stop.setVisible(not idle)
        self.pause.setEnabled(state in ("recording","paused","unsaved"))
        self.pause.setText("放弃录像" if state=="unsaved" else "继续" if state=="paused" else "暂停")
        self.pause.setIcon(symbol("close" if state=="unsaved" else "play" if state=="paused" else "pause"))
        self.stop.setEnabled(state in ("opening_camera","recording","paused","unsaved"))
        self.stop.setText("取消连接" if state=="opening_camera" else "另存为…" if state=="unsaved" else "停止并保存")
        self.stop.setIcon(symbol("save" if state=="unsaved" else "stop"))

    def directory(self):
        # Read on use so the main Settings menu also updates an already-open recorder.
        return Path(QSettings().value("record/directory",QStandardPaths.writableLocation(QStandardPaths.MoviesLocation)))

    def choose_recording_folder(self):
        folder=QFileDialog.getExistingDirectory(self,tr("录像默认保存目录"),str(self.directory()))
        if folder:
            QSettings().setValue("record/directory",folder)

    def edit_recording(self):
        from fastcapture.recording.video_editor import VideoEditor
        path=self.last_saved
        if not path or not path.exists():
            name,_=QFileDialog.getOpenFileName(self,tr("编辑录像"),str(self.directory()),"录像 (*.mp4 *.mkv *.gif *.wmv *.avi *.mov)")
            if not name: return
            path=Path(name)
        self.editor=VideoEditor(path)
        self.editor.show()

    def record(self):
        if not self.engine or self.state!="idle": return
        self.target=self.directory()/(datetime.now().strftime("录屏-%Y%m%d-%H%M%S-%f")+"."+self.formats.currentData())
        mode=self.scope.checkedButton().property("mode")
        if mode=="camera":
            if self.camera_source.currentData(): self.begin_capture(QRect())
        elif self.preselected:
            self.begin_capture(self.preselected)
        elif mode=="repeat":
            self.begin_capture(QSettings().value("record/lastArea",QRect()))
        elif mode in ("screen","work"):
            screen=next((s for s in QGuiApplication.screens() if s.name()==self.displays.currentData()),None)
            if not screen:
                self.message("所选显示器已断开。")
                return
            box=windows.screen_bounds(screen,windows.monitors())
            if mode=="work":
                work=screen.availableGeometry()
                box=QRect(box.topLeft()+(work.topLeft()-screen.geometry().topLeft())*screen.devicePixelRatio(),work.size()*screen.devicePixelRatio())
            self.begin_capture(box)
        else:
            self.configure("selecting")
            self.hide()
            QTimer.singleShot(150,lambda:self.pick(mode))

    def pick(self,mode):
        from fastcapture.capture.capture import Selection,desktop
        try:
            self.selection=Selection(mode,desktop(),tuple(self.ratios.currentData()))
            self.selection.finished.connect(self.picked)
        except (ValueError,RuntimeError) as ex:
            self.configure("idle")
            self.show()
            self.message(str(ex))

    def picked(self,result):
        picker,self.selection=self.selection,None
        self.configure("idle")
        self.show()
        if result:
            self.begin_capture(result[1],picker.root if picker.mode=="window" else None)

    def begin_capture(self,box,hwnd=None):
        # Keep geometry and source identity stable across pause/resume, including object crops.
        if not self.camera_only() and (not box or not any(box.intersects(m) for m in windows.monitors().values())):
            self.message("没有可用的录制区域，请重新选择。")
            return
        self.capture_box=QRect(box)
        self.graphics_size=None
        self.capture_hwnd=hwnd
        self.window_crop=box.translated(-windows.bounds(hwnd).topLeft()) if hwnd else None
        if not self.camera_only(): QSettings().setValue("record/lastArea",box)
        try:
            # Prefer the configured volume for large recordings. The final path is chosen after Stop.
            try:
                self.work=Path(tempfile.mkdtemp(prefix=".FastCapture-",dir=self.target.parent))
            except OSError:
                self.work=Path(tempfile.mkdtemp(prefix=".FastCapture-"))
        except OSError as e:
            self.message(str(e))
            return
        self.parts = []
        self.completed_us=0
        self.duration.setText("00:00:00")
        self.desktop_only=False
        self.camera_input=self.active_camera().currentData()
        self.use_native_camera=bool(self.camera_input and self.camera_input.startswith("@device_") and self.camera_engine.is_file())
        self.camera_diagnostic=""
        # Keep the controls out of the captured region. The taskbar or recorder command restores them.
        if self.isVisible() and windows.bounds(int(self.winId())).intersects(box):
            self.showMinimized()
        self.segment()

    def show_camera_percent(self,value):
        self.size_value.setText("100%（全画幅）" if value==100 else f"{value}%")

    def camera_inset(self):
        # Size the encoded camera against the recording canvas, independently of the desktop preview.
        w,h=self.capture_box.width(),self.capture_box.height()
        percent=self.camera_percent.value()
        if percent==100:
            return w+w%2,h+h%2,0
        cw=max(2,2*(w*percent//200))
        ch=max(2,2*(h*percent//200))
        return cw,ch,max(0,min(12,w//24,h//24,w-cw,h-ch))

    def arguments(self):
        rate,mouse=self.fps.currentText(),str(int(self.pointer.isChecked()))
        args=["-hide_banner","-loglevel","warning","-stats_period","0.5","-progress","pipe:2","-n"]
        if self.graphics_size:
            width,height=self.graphics_size
            args+=["-thread_queue_size","4","-f","rawvideo","-pixel_format","bgra","-video_size",f"{width}x{height}",
                   "-framerate",rate,"-i",self.video_pipe]
        elif self.dxgi_source:
            args+=["-f","lavfi","-i",self.dxgi_source]
        elif not self.camera_only():
            box=self.capture_box
            args+=["-thread_queue_size","8","-f","gdigrab","-draw_mouse",mouse,"-framerate",rate,
                   "-offset_x",str(box.x()),"-offset_y",str(box.y()),"-video_size",f"{box.width()}x{box.height()}","-i","desktop"]
        audio=self.inputs.currentData() if self.target.suffix.lower()!=".gif" else ""
        cam=self.camera_input
        if self.camera_size:
            cw,ch=self.camera_size
            args+=["-thread_queue_size","4","-probesize","32","-analyzeduration","0","-f","rawvideo",
                   "-pixel_format","bgr24","-video_size",f"{cw}x{ch}","-framerate",rate,"-i",self.camera_pipe]
        elif cam:
            args += ["-thread_queue_size","16","-rtbufsize","64M","-use_video_device_timestamps","0",
                     "-f","dshow","-i","video="+cam]
        if audio:
            args += ["-thread_queue_size","128","-f","dshow","-i","audio="+audio]
        system=self.sound_enabled()
        if system:
            pcm,hz,channels=self.audio_format
            args+=["-thread_queue_size","256","-probesize","32","-analyzeduration","0","-f",pcm,
                   "-ar",hz,"-ac",channels,"-i",self.audio_pipe]
        align = "pad=ceil(iw/2)*2:ceil(ih/2)*2,format=yuv420p"
        filters=[]
        if cam:
            # Split the decoded device stream once; previewing must never contend for the webcam.
            standalone=self.camera_only()
            filters.append(f"[{0 if standalone else 1}:v]setpts=PTS-STARTPTS,split[inset][live]")
            filters.append(f"[live]fps=12,scale={FRAME_WIDTH}:{FRAME_HEIGHT}:force_original_aspect_ratio=decrease,"
                           f"pad={FRAME_WIDTH}:{FRAME_HEIGHT}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=rgb24[preview]")
            if standalone:
                camera="[inset]"+align
            else:
                cw,ch,margin=self.camera_inset()
                camera=(f"[inset]scale={cw}:{ch}:force_original_aspect_ratio=decrease:"
                        "force_divisible_by=2,setsar=1,format=yuv420p")
                full_camera=self.camera_percent.value()==100
                if self.preview.cover_inset or full_camera:
                    camera+=f",pad={cw}:{ch}:(ow-iw)/2:(oh-ih)/2"
            camera+=",blackdetect=d=2"
            for event in ("start","end"):
                camera+=f",metadata=print:key=lavfi.black_{event}:file='pipe\\:2':direct=1"
            if standalone:
                filters.append(camera+"[out]")
            else:
                position="0:0:eof_action=repeat" if full_camera else f"W-w-{margin}:H-h-{margin}:eof_action=pass"
                filters.append(camera+"[cam];[0:v]setpts=PTS-STARTPTS,pad=ceil(iw/2)*2:ceil(ih/2)*2[screen];"
                               f"[screen][cam]overlay={position},format=yuv420p[out]")
            args+=["-map","[out]"]
        else:
            args += ["-map","0:v","-vf",align]
        first_audio=2 if cam and not self.camera_only() else 1
        if audio and system:
            filters.append(f"[{first_audio}:a][{first_audio+1}:a]amix=inputs=2:duration=longest[mix]")
            args+=["-map","[mix]"]
        elif audio or system:
            args+=["-map",f"{first_audio}:a"]
        else:
            args+=["-an"]
        if filters:
            args+=["-filter_complex",";".join(filters)]
        if system:
            args+=["-ar","48000","-ac","2"]
        if self.target.suffix.lower()!=".wmv":
            args += ["-c:v","libx264","-preset","veryfast","-crf","19","-c:a","aac"]
        else:
            args += ["-c:v","wmv2","-q:v","3","-c:a","wmav2"]
        args+=["-r",rate,str(self.part)]
        if cam:
            args+=["-map","[preview]","-an","-c:v","rawvideo","-threads:v","1","-pix_fmt","rgb24",
                   "-f","rawvideo","-flush_packets","1","pipe:1"]
        return args

    def sound_enabled(self):
        return self.system_audio.isChecked() and self.target.suffix.lower()!=".gif"

    def start_graphics(self):
        self.graphics_size=None
        self.dxgi_source=None
        self.capture_warning=""
        box=self.capture_box
        if self.capture_hwnd:
            current=windows.bounds(self.capture_hwnd)
            if current.isEmpty(): raise ValueError("目标窗口已关闭。")
            crop=self.window_crop
            self.capture_box=crop.translated(current.topLeft())
            kind,handle="window",self.capture_hwnd
        else:
            monitor=next((m for m in windows.monitors().values() if m.contains(box)),None)
            if not monitor:
                self.capture_warning="跨屏区域使用兼容桌面采集"
                return
            handle=windows.monitor_at(wintypes.POINT(box.center().x(),box.center().y()),0)
            kind,crop="monitor",box.translated(-monitor.topLeft())
        if self.desktop_only:
            self.capture_warning="使用兼容桌面采集，请保持录制区域可见"
            return
        self.video_pipe=r"\\.\pipe\FastCaptureVideo-"+uuid4().hex
        cmd=[self.video_pipe,kind,str(handle),str(crop.x()),str(crop.y()),str(crop.width()),str(crop.height()),
             self.fps.currentText(),str(int(self.pointer.isChecked()))]
        base=Path(sys._MEIPASS)/"media" if getattr(sys,"frozen",False) else RESOURCE_ROOT/"build"/"media"
        self.graphics.start(str(base/"graphics_capture.exe"),cmd)
        if self.graphics.waitForStarted(2000):
            self.graphics.waitForReadyRead(4300)
        reply=bytes(self.graphics.readAllStandardOutput()).split()
        if len(reply)==3 and reply[0]==b"READY":
            self.graphics_size=tuple(map(int,reply[1:]))
            return
        self.graphics_error=bytes(self.graphics.readAllStandardError()).decode("ascii","replace").strip()
        self.stop_graphics()
        monitor=next((m for m in windows.monitors().values() if m.contains(self.capture_box)),None)
        if monitor:
            # Older Windows versions can still read the composited desktop through DXGI.
            point=self.capture_box.center()
            hmon=windows.monitor_at(wintypes.POINT(point.x(),point.y()),0)
            try:
                probe=subprocess.run([str(base/"graphics_capture.exe"),"--outputs"],capture_output=True,
                                     creationflags=subprocess.CREATE_NO_WINDOW,timeout=2)
                outputs=dict(line.split() for line in probe.stdout.decode("ascii").splitlines())
                index=outputs.get(str(hmon))
                if index is not None:
                    rect=self.capture_box.translated(-monitor.topLeft())
                    self.dxgi_source=(f"ddagrab=output_idx={int(index)}:offset_x={rect.x()}:offset_y={rect.y()}:"
                                      f"video_size={rect.width()}x{rect.height()}:framerate={self.fps.currentText()}:"
                                      f"draw_mouse={int(self.pointer.isChecked())},hwdownload,format=bgra")
                    self.capture_warning="使用 DXGI 录制可见区域"
                    return
            except (OSError,ValueError,subprocess.TimeoutExpired):
                pass
        self.capture_warning="图形采集不可用，使用可见桌面区域兼容录制"

    def stop_graphics(self):
        if self.graphics.state()!=QProcess.NotRunning:
            self.graphics.kill()
            self.graphics.waitForFinished(1500)

    def graphics_finished(self,code,status):
        if self.state=="recording" and code and self.process.state()==QProcess.Running:
            self.audio_fault="录制目标已关闭或图形采集已中断。"
            self.process.write(b"q\n")

    def segment(self,desktop_fallback=False):
        self.log=""
        self.pending_desktop_fallback=desktop_fallback
        self.camera_size=None
        if not self.use_native_camera:
            self.start_segment(desktop_fallback)
            return
        # Wait asynchronously for a real sample before opening the encoder's pipe input.
        self.configure("opening_camera")
        self.show_camera_preview()
        self.message("正在连接摄像头「"+self.active_camera().currentText()+"」…")
        self.camera_pipe=r"\\.\pipe\FastCaptureCamera-"+uuid4().hex
        host=QProcess(self)
        self.camera_host=host
        host.readyReadStandardOutput.connect(lambda:self.camera_ready(host))
        host.finished.connect(lambda code,_:self.camera_ended(host,code))
        host.errorOccurred.connect(lambda error:self.camera_ended(host,1) if error==QProcess.FailedToStart else None)
        self.camera_start.start(9500)
        host.start(str(self.camera_engine),[self.camera_input,self.camera_pipe,self.fps.currentText()])

    def camera_ready(self,host):
        if host is not self.camera_host or self.state!="opening_camera" or not host.canReadLine(): return
        reply=bytes(host.readLine()).split()
        if len(reply)!=3 or reply[0]!=b"READY" or not all(s.isdigit() for s in reply[1:]):
            self.camera_ended(host,1)
            return
        self.camera_size=tuple(map(int,reply[1:]))
        self.camera_start.stop()
        self.start_segment(self.pending_desktop_fallback)

    def camera_ended(self,host,code,reason=""):
        if host is not self.camera_host: return
        if self.state=="opening_camera":
            self.camera_diagnostic=reason or bytes(host.readAllStandardError()).decode("utf-8","replace").strip() or host.errorString()
            self.stop_camera_host()
            self.use_native_camera=False
            self.start_segment(self.pending_desktop_fallback)
        elif code and self.state=="recording" and self.process.state()==QProcess.Running:
            self.audio_fault="摄像头中断了视频帧传输。"
            self.process.write(b"q\n")

    def stop_camera_host(self):
        host,self.camera_host=self.camera_host,None
        if host is not None:
            if host.state()!=QProcess.NotRunning:
                host.kill()
                host.waitForFinished(1500)
            host.deleteLater()
        self.camera_size=None

    def start_segment(self,desktop_fallback):
        suffix=".mkv" if self.target.suffix.lower()==".gif" else self.target.suffix.lower()
        self.part=self.work/f"{len(self.parts):04d}-{uuid4().hex[:8]}{suffix}"
        self.log = ""
        self.audio_fault=""
        self.camera_black_since=None
        self.progress_tail=""
        self.segment_us=0
        try:
            if self.camera_only():
                # A camera is the only video input; never start a desktop backend or select a monitor.
                self.dxgi_source=None
                self.capture_warning=""
            elif desktop_fallback:
                self.dxgi_source=None
                self.desktop_only=True
                self.capture_warning="使用兼容桌面采集，请保持录制区域可见"
            else:
                self.start_graphics()
        except (OSError,ValueError) as ex:
            self.fail(str(ex))
            return
        if self.sound_enabled():
            # Each recording segment opens the current default output and has its own audio clock.
            base=Path(sys._MEIPASS)/"media" if getattr(sys,"frozen",False) else RESOURCE_ROOT/"build"/"media"
            self.audio_pipe=r"\\.\pipe\FastCapture-"+uuid4().hex
            self.loopback.start(str(base/"loopback.exe"),[self.audio_pipe])
            if self.loopback.waitForStarted(2500):
                self.loopback.waitForReadyRead(3000)
            reply=bytes(self.loopback.readAllStandardOutput()).decode("ascii","replace").strip().split()
            if len(reply)!=4 or reply[0]!="READY":
                detail=bytes(self.loopback.readAllStandardError()).decode("ascii","replace").strip()
                self.stop_audio()
                self.fail("无法打开 Windows 默认播放设备，请检查扬声器或耳机。 "+detail)
                return
            self.audio_format=reply[1:]
        self.configure("recording")
        self.message(self.capture_warning or "录制中…")
        if self.camera_input:
            self.show_camera_preview()
        self.process.start(self.engine,self.arguments())
        if self.camera_input:
            self.camera_start.start(15000)

    def show_camera_preview(self):
        # Keep one visible window through device opening, graph fallback and pause/resume.
        if self.preview is None:
            self.preview=CameraPreview(self)
        self.preview.buffer.clear()
        self.preview.caption="正在连接摄像头…"
        self.preview.update()
        self.preview.show()

    def camera_timeout(self):
        if self.state=="opening_camera" and self.camera_host:
            self.camera_ended(self.camera_host,1,"等待摄像头首帧超时")
        elif self.state in ("recording","stopping","pausing") and self.process.state()!=QProcess.NotRunning:
            self.audio_fault="启用摄像头后未收到可编码的视频帧。请检查摄像头访问权限、占用情况，或关闭摄像头后重试。"
            self.process.kill()

    def stop_audio(self):
        if self.loopback.state()!=QProcess.ProcessState.NotRunning:
            self.loopback.kill()
            self.loopback.waitForFinished(1500)

    def audio_finished(self,code,status):
        if code and self.state in ("recording","pausing","stopping") and self.process.state()==QProcess.ProcessState.Running:
            self.audio_fault="系统声音录制中断。 "+bytes(self.loopback.readAllStandardError()).decode("ascii","replace").strip()
            # Let FFmpeg finalize the partial MP4 so the segment can be recovered after device loss.
            self.process.write(b"q\n")

    def read_preview(self):
        data=bytes(self.process.readAllStandardOutput())
        if self.preview is not None and self.state=="recording":
            self.preview.receive(data)

    def read_progress(self):
        data = bytes(self.process.readAllStandardError()).decode("utf-8","replace")
        self.log = (self.log+data)[-12000:]
        if self.state in ("recording","pausing","stopping"):
            lines=(self.progress_tail+data).split("\n")
            self.progress_tail=lines.pop()[-1024:]
            for line in lines:
                if line.startswith("lavfi.black_start="): self.camera_black_since=monotonic()
                elif line.startswith("lavfi.black_end="): self.camera_black_since=None
                elif line.startswith("out_time_us="):
                    value=line.partition("=")[2].strip()
                    if value.isdecimal():
                        self.segment_us=max(self.segment_us,int(value))
                        if self.camera_input and self.segment_us: self.camera_start.stop()
            # FFmpeg restarts its clock for each resumed segment. Add only accepted media time.
            seconds=(self.completed_us+self.segment_us)//1_000_000
            hours,rest=divmod(seconds,3600)
            minutes,seconds=divmod(rest,60)
            self.duration.setText(f"{hours:02}:{minutes:02}:{seconds:02}")
            if self.border.controls: self.border.controls.duration.setText(self.duration.text())
        if self.state=="recording" and self.segment_us:
            camera_dark=self.camera_black_since is not None and monotonic()-self.camera_black_since>=2
            self.message("摄像头持续输出黑帧，请检查镜头遮挡或隐私开关。" if camera_dark else self.capture_warning)

    def confirm_recording_change(self,title,text):
        # Overwrite and discard share the save glyph and keep No as the default answer.
        prompt=QMessageBox(QMessageBox.NoIcon,title,text,QMessageBox.Yes|QMessageBox.No,self)
        prompt.setOption(QMessageBox.DontUseNativeDialog,True)
        prompt.setIconPixmap(save_question_pixmap(prompt))
        prompt.setDefaultButton(QMessageBox.No)
        prompt.setEscapeButton(QMessageBox.No)
        answer=prompt.exec()
        prompt.deleteLater()
        return answer==QMessageBox.Yes

    def toggle_pause(self):
        if self.state=="unsaved":
            if self.confirm_recording_change("放弃录像","删除这次未保存的录像？"):
                shutil.rmtree(self.work,ignore_errors=True)
                self.configure("idle")
                self.message("已放弃本次录像")
        elif self.state=="paused":
            self.segment()
        elif self.state=="recording":
            self.configure("pausing")
            self.process.write(b"q\n")

    def stop_recording(self):
        if self.state=="opening_camera":
            self.stop_camera_host()
            self.camera_start.stop()
            if self.parts: self.finalize()
            else:
                shutil.rmtree(self.work,ignore_errors=True)
                self.configure("idle")
                self.message("已取消摄像头连接")
                if self.isMinimized(): self.showNormal()
        elif self.state=="unsaved":
            self.save_as()
        elif self.state=="paused":
            self.finalize()
        elif self.state=="recording":
            self.configure("stopping")
            self.process.write(b"q\n")

    def process_finished(self,code,status):
        self.stop_camera_host()
        self.stop_graphics()
        self.stop_audio()
        self.read_progress()
        self.read_preview()
        if self.audio_fault or code or status!=QProcess.ExitStatus.NormalExit:
            # Restricted desktops can enumerate DXGI outputs but reject Desktop Duplication.
            # Retry only a pre-frame open failure, so a paused or completed segment is never duplicated.
            if (self.state=="recording" and self.dxgi_source and "ddagrab" in self.log and
                    "Error opening input" in self.log and "out_time=" not in self.log):
                self.segment(desktop_fallback=True)
                return
            errors = [l for l in self.log.splitlines() if l.strip() and "=" not in l[:20]]
            detail="\n".join(errors[-3:])
            if self.camera_input and re.search(r'Error opening input file video=|Could not run graph.*',self.log):
                devices=self.active_camera()
                name=devices.currentText()
                unique=sum(devices.itemText(i)==name for i in range(devices.count()))==1
                if self.state=="recording" and unique and self.camera_input!=name and "out_time=" not in self.log:
                    # Some DirectShow filters bind by their display name but reject the device moniker.
                    self.camera_input=name
                    self.segment()
                    return
                detail=f"FastCapture 未能打开摄像头「{name}」。\n"+detail
                if self.camera_diagnostic:
                    diagnostic=self.camera_diagnostic.splitlines()[-1]
                    if "0x80070005" in diagnostic: diagnostic+="（Windows 拒绝访问）"
                    detail+="\n32 位 DirectShow："+diagnostic
            self.fail(self.audio_fault or detail or "FFmpeg 提前终止")
            return
        if self.state=="palette":
            self.encode_final()
        elif self.state=="joining":
            self.publish(self.work/("final"+self.target.suffix))
        elif self.part.is_file() and self.part.stat().st_size>512:
            self.parts.append(self.part)
            self.completed_us+=self.segment_us
            if self.state=="pausing":
                self.configure("paused")
                self.message("已暂停")
            else:
                self.finalize()
        else:
            self.fail("没有收到足够的视频帧")

    def finalize(self):
        if len(self.parts)==1 and self.target.suffix.lower()!=".gif":
            self.publish(self.parts[0])
            return
        try:
            manifest = self.work/"segments.txt"
            manifest.write_text("".join(f"file '{p.name}'\n" for p in self.parts),encoding="ascii")
            self.message("正在保存…")
            self.log = ""
            # Relative concat URLs also work when a Windows parent folder contains a URL fragment character.
            self.process.setWorkingDirectory(str(self.work))
            self.concat_args=["-hide_banner","-loglevel","error","-n","-f","concat","-safe","1","-i",manifest.name]
            if self.target.suffix.lower()==".gif":
                # Scan once for a stable palette without buffering the whole recording in RAM.
                self.gif_scale,colors=gif_filter(self.gif_quality.currentText(),self.fps.currentText())
                self.configure("palette")
                self.process.start(self.engine,[*self.concat_args,"-vf",f"{self.gif_scale},palettegen=max_colors={colors}",
                                                "-frames:v","1","-update","1","palette.png"])
            else:
                self.encode_final()
        except OSError as ex:
            self.fail(str(ex))

    def encode_final(self):
        output=["-c","copy"]
        if self.target.suffix.lower()==".gif":
            # A stable ordered dither keeps static pixels identical for transparent frame deltas.
            output=["-i","palette.png","-an","-filter_complex",
                    f"[0:v]{self.gif_scale}[v];[v][1:v]paletteuse=dither=bayer:diff_mode=rectangle",
                    "-gifflags","+offsetting+transdiff","-loop","0"]
        self.configure("joining")
        self.process.start(self.engine,[*self.concat_args,*output,"final"+self.target.suffix])

    def publish(self,path):
        self.process.setWorkingDirectory("")
        self.pending=path
        # All formats share the same confirmation, including recordings stopped while paused.
        self.configure("unsaved")
        self.showNormal()
        self.save_as()

    def save_as(self):
        # The completed recording survives cancellation and write failures, including on another drive.
        suffix=self.target.suffix.lower()
        name,_=QFileDialog.getSaveFileName(self,tr("保存录屏"),str(self.target),f"{suffix[1:].upper()} (*{suffix})",
                                           options=QFileDialog.DontConfirmOverwrite)
        if not name:
            self.message("录像尚未保存，可点击「另存为」继续。")
            return
        dest=Path(name)
        if dest.suffix.lower()!=suffix:
            dest=Path(name+suffix)
        overwrite=dest.is_file()
        if overwrite and not self.confirm_recording_change("替换文件",f"替换已有文件 {dest.name}？"):
            return
        self.save_pending(dest,overwrite)

    def save_pending(self,dest,overwrite=False):
        move=os.replace if overwrite else os.rename
        try:
            # The staging folder is removed after publication; a final recording must survive that cleanup.
            if dest.resolve().is_relative_to(self.work.resolve()):
                raise OSError("请选择录像临时文件夹以外的位置。")
            try:
                move(self.pending,dest)
            except OSError as ex:
                if getattr(ex,"winerror",None)!=17:  # ERROR_NOT_SAME_DEVICE
                    raise
                # Stage beside the destination so even cross-volume publication is atomic.
                with tempfile.NamedTemporaryFile(dir=dest.parent,delete=False) as fp:
                    stage=Path(fp.name)
                try:
                    shutil.copyfile(self.pending,stage)
                    move(stage,dest)
                finally:
                    stage.unlink(missing_ok=True)
        except OSError as ex:
            self.configure("unsaved")
            self.showNormal()
            self.message(f"保存失败，可点击「另存为」重试。{ex}")
            return
        shutil.rmtree(self.work,ignore_errors=True)
        self.configure("idle")
        self.last_saved=dest
        self.message("已保存至 "+str(dest))

    def process_error(self,error):
        if error==QProcess.ProcessError.FailedToStart:
            self.stop_audio()
            self.fail(self.process.errorString())

    def fail(self,message):
        self.stop_camera_host()
        self.stop_graphics()
        self.process.setWorkingDirectory("")
        self.configure("idle")
        kept = [p for p in self.work.glob("*") if p.is_file() and p.stat().st_size>512]
        if kept:
            message += "\n可恢复的片段位于 "+str(self.work)
        else:
            shutil.rmtree(self.work,ignore_errors=True)
        self.message(message)
        if self.isMinimized():
            self.showNormal()

    def closeEvent(self,event):
        if self.state!="idle":
            self.stop_recording()
            event.ignore()
        else:
            super().closeEvent(event)

    def reject(self):
        if self.state=="idle":
            super().reject()
        else:
            self.stop_recording()

