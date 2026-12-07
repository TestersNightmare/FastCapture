"""Animated recording boundary in physical desktop coordinates."""
from fastcapture.ui.i18n import tr
import sys
from ctypes import wintypes
from PySide6.QtCore import QObject,QRect,QRectF,Qt,QTimer
from PySide6.QtGui import QColor,QGuiApplication,QPainter
from PySide6.QtWidgets import QWidget,QHBoxLayout,QToolButton,QLabel
from fastcapture.ui.icons import icon
from fastcapture.ui.ui_theme import accents
import fastcapture.integrations.windows as windows


def paint_recording_band(painter,rect,horizontal,phase):
    # Two opaque theme colors keep the one-pixel dashes legible on light, dark and teal content.
    painter.fillRect(rect,QColor(accents()[1]))
    length=rect.width() if horizontal else rect.height()
    for pos in range(phase-16,int(length)+1,16):
        band=(QRectF(rect.x()+pos,rect.y(),8,rect.height()) if horizontal else
              QRectF(rect.x(),rect.y()+pos,rect.width(),8))
        painter.fillRect(band.intersected(QRectF(rect)),QColor(accents()[3]))


class Edge(QWidget):
    def __init__(self,screen):
        super().__init__(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|
                         Qt.WindowDoesNotAcceptFocus|Qt.WindowTransparentForInput|Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setScreen(screen)
        self.setGeometry(screen.geometry().x(),screen.geometry().y(),1,1)
        self.handle=wintypes.HWND(int(self.winId()))
        self.excluded=(sys.getwindowsversion().build>=19041 and
                       windows.user.SetWindowDisplayAffinity(self.handle,0x11))
        self.phase=0
        self.physical=QRect()

    def place(self,rect,phase):
        if rect!=self.physical or not self.isVisible():
            # Qt reapplies its startup geometry on first show. Position the visible HWND afterwards.
            if not self.isVisible():
                self.show()
            windows.user.SetWindowPos(self.handle,wintypes.HWND(-1),rect.x(),rect.y(),
                                      rect.width(),rect.height(),0x0010)
            self.physical=rect
        self.phase=phase
        self.update()

    def paintEvent(self,event):
        with QPainter(self) as painter:
            paint_recording_band(painter,self.rect(),self.physical.width()>self.physical.height(),self.phase)


class RecordingControls(QWidget):
    def __init__(self,recorder,screen):
        super().__init__(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setScreen(screen)
        self.move(screen.availableGeometry().topLeft())
        row=QHBoxLayout(self)
        row.setContentsMargins(4,2,4,2)
        row.setSpacing(2)
        for name,glyph,callback in (("停止","stop",recorder.stop_recording),("暂停","pause",recorder.toggle_pause),
                                     ("继续","play",recorder.toggle_pause)):
            button=QToolButton()
            button.setIcon(icon(glyph))
            button.setText(name)
            button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            button.clicked.connect(callback)
            row.addWidget(button)
        self.buttons=[row.itemAt(i).widget() for i in range(row.count())]
        self.duration=QLabel(recorder.duration.text())
        self.duration.setAccessibleName(tr("已录制时长"))
        self.duration.setToolTip(tr("已录制时长"))
        row.insertWidget(0,self.duration)
        self.adjustSize()
        self.handle=wintypes.HWND(int(self.winId()))
        self.excluded=sys.getwindowsversion().build>=19041 and windows.user.SetWindowDisplayAffinity(self.handle,0x11)

    def place(self,box,area,state):
        for b,enabled in zip(self.buttons,(state in ("recording","paused"),state=="recording",state=="paused")):
            b.setEnabled(enabled)
        scale=self.devicePixelRatioF()
        w,h=round(self.width()*scale),round(self.height()*scale)
        x=max(area.left(),min(box.center().x()-w//2,area.right()-w+1))
        y=max(area.top(),min(box.center().y()-h//2,area.bottom()-h+1))
        # Prefer below the region; keep the controls out of the encoded image on older Windows.
        options=[QRect(x,box.bottom()+3,w,h),QRect(x,box.top()-h-2,w,h),
                 QRect(box.right()+3,y,w,h),QRect(box.left()-w-2,y,w,h)]
        target=next((r for r in options if area.contains(r)),None)
        if target is None:
            # When the region fills the display, the controls must still be reachable.
            target=QRect(x,max(area.top(),min(box.bottom()-h-2,area.bottom()-h+1)),w,h)
        windows.user.SetWindowPos(self.handle,wintypes.HWND(-1),target.x(),target.y(),w,h,0x0010)
        if not self.isVisible(): self.show()


class RecordingBorder(QObject):
    def __init__(self,recorder):
        super().__init__(recorder)
        self.recorder=recorder
        self.edges={}
        self.controls=None
        self.phase=0
        self.timer=QTimer(self,interval=150)
        self.timer.timeout.connect(self.refresh)

    def set_recording(self,on):
        if on:
            self.refresh()
            self.timer.start()
        else:
            self.timer.stop()
            for edge in self.edges.values():
                edge.hide()
                edge.deleteLater()
            self.edges.clear()
            if self.controls:
                self.controls.hide()
                self.controls.deleteLater()
                self.controls=None

    def refresh(self):
        rec=self.recorder
        if rec.camera_only():
            # The camera source has no desktop rectangle. Paint its indicator on the moving preview.
            if rec.preview:
                rec.preview.update()
            if rec.state=="recording": self.phase=(self.phase+4)%16
            return
        box=rec.capture_box
        window_only=bool(rec.capture_hwnd and rec.graphics_size)
        if window_only:
            frame=windows.bounds(rec.capture_hwnd)
            box=rec.window_crop.translated(frame.topLeft()) if not frame.isEmpty() else QRect()
        used=set()
        monitors=windows.monitors()
        screens=QGuiApplication.screens()
        best_screen=None
        best_area=0
        for screen in screens:
            area=windows.screen_bounds(screen,monitors)
            overlap=area.intersected(box)
            if overlap.isEmpty(): continue
            pixels=overlap.width()*overlap.height()
            if pixels>best_area:
                best_screen,best_area=screen,pixels
            thickness=1
            outer=box.adjusted(-thickness,-thickness,thickness,thickness)
            strips=(QRect(outer.x(),outer.y(),outer.width(),thickness),
                    QRect(outer.x(),box.bottom()+1,outer.width(),thickness),
                    QRect(outer.x(),box.y(),thickness,box.height()),
                    QRect(box.right()+1,box.y(),thickness,box.height()))
            for side,strip in enumerate(strips):
                rect=strip.intersected(area)
                inside=rect.isEmpty()
                if inside:
                    # At a display edge there is no outer pixel; use the innermost boundary pixel.
                    dx,dy=((0,thickness),(0,-thickness),(thickness,0),(-thickness,0))[side]
                    rect=strip.translated(dx,dy).intersected(area).intersected(box)
                    if rect.isEmpty(): continue
                key=screen,side
                used.add(key)
                if key not in self.edges: self.edges[key]=Edge(screen)
                edge=self.edges[key]
                edge.place(rect,self.phase)
        for key in set(self.edges)-used:
            edge=self.edges.pop(key)
            edge.hide()
            edge.deleteLater()
        if best_screen:
            # Keep screen identity independent of short-lived native QWidget screen wrappers.
            if self.controls is None:
                self.controls=RecordingControls(rec,best_screen)
                self.control_screen=best_screen.name()
            elif self.control_screen!=best_screen.name():
                self.controls.setScreen(best_screen)
                self.control_screen=best_screen.name()
            physical=windows.screen_bounds(best_screen,monitors)
            work=best_screen.availableGeometry()
            scale=best_screen.devicePixelRatio()
            work_area=QRect(physical.topLeft()+(work.topLeft()-best_screen.geometry().topLeft())*scale,work.size()*scale)
            self.controls.place(box,work_area,rec.state)
        elif self.controls:
            self.controls.hide()
        if rec.state=="recording": self.phase=(self.phase+4)%16
