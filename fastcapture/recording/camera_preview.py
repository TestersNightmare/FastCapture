"""Display the recorder's camera frames without opening a second device handle."""
from fastcapture.ui.i18n import tr
import sys
from ctypes import wintypes

from PySide6.QtCore import Qt,QRect,QRectF,QSize
from PySide6.QtGui import QColor,QGuiApplication,QImage,QPainter
from PySide6.QtWidgets import QWidget
import fastcapture.integrations.windows as windows
from fastcapture.recording.recording_border import paint_recording_band


FRAME_WIDTH,FRAME_HEIGHT=320,240
FRAME_BYTES=FRAME_WIDTH*FRAME_HEIGHT*3
GRIP_WIDTH=7
MIN_PREVIEW=QSize(96,72)


class CameraPreview(QWidget):
    def __init__(self,recorder):
        flags=Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.NoDropShadowWindowHint
        super().__init__(None,flags)
        self.recorder=recorder
        self.drag_start=None
        self.drag_edges=Qt.Edges()
        self.setMouseTracking(True)
        self.setCursor(Qt.OpenHandCursor)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowTitle("摄像头预览 · "+recorder.active_camera().currentText())
        self.setAccessibleName(tr(self.windowTitle()))
        self.image=QImage()
        self.caption="正在连接摄像头…"
        self.buffer=bytearray()
        monitors=windows.monitors()
        box=recorder.capture_box
        screens=QGuiApplication.screens()
        # A standalone camera has no desktop capture rectangle; keep its preview on the recorder's screen.
        screen=recorder.screen() if recorder.camera_only() else max(
            screens,key=lambda s:self.area(windows.screen_bounds(s,monitors).intersected(box)))
        self.setScreen(screen)
        available=screen.availableGeometry()
        size=QSize(FRAME_WIDTH,FRAME_HEIGHT).boundedTo(available.size())
        physical=windows.screen_bounds(screen,monitors)
        scale=screen.devicePixelRatio()
        capture=QRect(screen.geometry().topLeft()+(box.topLeft()-physical.topLeft())/scale,box.size()/scale)
        corners=[QRect(x,y,size.width(),size.height())
                 for y in (available.bottom()-size.height()+1,available.top())
                 for x in (available.right()-size.width()+1,available.left())]
        rect=min(corners,key=lambda r:(self.area(r.intersected(capture)),
                                       self.area(r.intersected(recorder.frameGeometry()))))
        self.setGeometry(rect)
        handle=wintypes.HWND(int(self.winId()))
        self.excluded=sys.getwindowsversion().build>=19041 and windows.user.SetWindowDisplayAffinity(handle,0x11)
        self.cover_inset=not self.excluded and rect.intersects(capture) and not (recorder.graphics_size and recorder.capture_hwnd)
        self.show()
        if self.cover_inset:
            # Where exclusion is unavailable, keep the preview under the opaque encoded camera inset.
            w,h,margin=recorder.camera_inset()
            # Large output percentages must not turn the floating monitor into a fullscreen window.
            w=min(w,round(size.width()*scale))
            h=min(h,round(size.height()*scale))
            inset=QRect(box.right()+1-w-margin,box.bottom()+1-h-margin,w,h)
            windows.user.SetWindowPos(handle,wintypes.HWND(-1),inset.x(),inset.y(),w,h,0x0010)

    @staticmethod
    def area(rect):
        return rect.width()*rect.height() if not rect.isEmpty() else 0

    def edges_at(self,point):
        edges=Qt.Edges()
        if point.x()<GRIP_WIDTH: edges|=Qt.LeftEdge
        elif point.x()>=self.width()-GRIP_WIDTH: edges|=Qt.RightEdge
        if point.y()<GRIP_WIDTH: edges|=Qt.TopEdge
        elif point.y()>=self.height()-GRIP_WIDTH: edges|=Qt.BottomEdge
        return edges

    def update_grip_cursor(self,edges):
        if edges in (Qt.LeftEdge|Qt.TopEdge,Qt.RightEdge|Qt.BottomEdge): cursor=Qt.SizeFDiagCursor
        elif edges in (Qt.RightEdge|Qt.TopEdge,Qt.LeftEdge|Qt.BottomEdge): cursor=Qt.SizeBDiagCursor
        elif edges in (Qt.LeftEdge,Qt.RightEdge): cursor=Qt.SizeHorCursor
        elif edges in (Qt.TopEdge,Qt.BottomEdge): cursor=Qt.SizeVerCursor
        else: cursor=Qt.ClosedHandCursor if self.drag_start is not None else Qt.OpenHandCursor
        self.setCursor(cursor)

    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton:
            # Anchor a gesture to its original global rectangle so moving an edge cannot cause jitter.
            self.drag_start=event.globalPosition().toPoint()
            self.drag_geometry=self.geometry()
            self.drag_edges=self.edges_at(event.position().toPoint())
            self.update_grip_cursor(self.drag_edges)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self,event):
        if self.drag_start is None or not event.buttons() & Qt.LeftButton:
            self.update_grip_cursor(self.edges_at(event.position().toPoint()))
            return super().mouseMoveEvent(event)
        point=event.globalPosition().toPoint()
        screen=self.screen() if self.drag_edges else QGuiApplication.screenAt(point)
        if screen is None: return
        work=screen.availableGeometry()
        delta=point-self.drag_start
        rect=QRect(self.drag_geometry)
        if self.drag_edges:
            minimum=MIN_PREVIEW.boundedTo(rect.size())
            if self.drag_edges & Qt.LeftEdge:
                rect.setLeft(max(work.left(),min(rect.left()+delta.x(),rect.right()-minimum.width()+1)))
            elif self.drag_edges & Qt.RightEdge:
                rect.setRight(min(work.right(),max(rect.right()+delta.x(),rect.left()+minimum.width()-1)))
            if self.drag_edges & Qt.TopEdge:
                rect.setTop(max(work.top(),min(rect.top()+delta.y(),rect.bottom()-minimum.height()+1)))
            elif self.drag_edges & Qt.BottomEdge:
                rect.setBottom(min(work.bottom(),max(rect.bottom()+delta.y(),rect.top()+minimum.height()-1)))
        else:
            rect.setSize(rect.size().boundedTo(work.size()))
            rect.moveLeft(max(work.left(),min(rect.left()+delta.x(),work.right()-rect.width()+1)))
            rect.moveTop(max(work.top(),min(rect.top()+delta.y(),work.bottom()-rect.height()+1)))
        rec=self.recorder
        if not (self.excluded or rec.camera_only() or (rec.graphics_size and rec.capture_hwnd)):
            # Older desktop capture backends would record a second copy of the preview inside the region.
            origin=windows.screen_bounds(screen,windows.monitors()).topLeft()
            scale=screen.devicePixelRatio()
            target=QRect(origin+(rect.topLeft()-screen.geometry().topLeft())*scale,rect.size()*scale)
            overlap=target.intersected(rec.capture_box)
            if not overlap.isEmpty():
                w,h,margin=rec.camera_inset()
                inset=QRect(rec.capture_box.right()+1-w-margin,rec.capture_box.bottom()+1-h-margin,w,h)
                if not (self.cover_inset or rec.camera_percent.value()==100) or not inset.contains(overlap):
                    return
        self.setGeometry(rect)
        event.accept()

    def mouseReleaseEvent(self,event):
        if event.button()==Qt.LeftButton:
            self.drag_start=None
            self.update_grip_cursor(self.edges_at(event.position().toPoint()))
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def receive(self,data):
        # QProcess may split one frame or deliver several. Display only the newest complete frame.
        self.buffer.extend(data)
        end=len(self.buffer)//FRAME_BYTES*FRAME_BYTES
        if end:
            pixels=bytes(self.buffer[end-FRAME_BYTES:end])
            del self.buffer[:end]
            self.image=QImage(pixels,FRAME_WIDTH,FRAME_HEIGHT,FRAME_WIDTH*3,QImage.Format_RGB888).copy()
            self.caption=""
            self.update()

    def paintEvent(self,event):
        painter=QPainter(self)
        painter.fillRect(self.rect(),Qt.black)
        if not self.image.isNull():
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            target=QRect(self.rect().topLeft(),self.image.size().scaled(self.size(),Qt.KeepAspectRatio))
            target.moveCenter(self.rect().center())
            painter.drawImage(target,self.image)
        if self.caption:
            painter.fillRect(self.rect(),QColor(0,0,0,135))
            painter.setPen(Qt.white)
            painter.drawText(self.rect(),Qt.AlignCenter,self.caption)
        if self.recorder.camera_only() and self.recorder.border.timer.isActive():
            # Paint after the video and pause overlay, keeping the indicator out of encoded camera frames.
            w,h=self.width(),self.height()
            pixel=1/self.devicePixelRatioF()
            for band,horizontal in ((QRectF(0,0,w,pixel),True),(QRectF(0,h-pixel,w,pixel),True),
                                    (QRectF(0,0,pixel,h),False),(QRectF(w-pixel,0,pixel,h),False)):
                paint_recording_band(painter,band,horizontal,self.recorder.border.phase)
