from fastcapture.ui.i18n import DisplayMenu, tr
from PySide6.QtCore import Qt,QPoint,QRect,QTimer,QSize,QEvent
from PySide6.QtGui import QColor,QCursor,QPainter,QPen,QImage,QPixmap,QRegion
from PySide6.QtWidgets import QWidget,QDialog,QMenu,QApplication,QToolButton
import fastcapture.integrations.windows as windows

FLAGS = Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool

class Pin(QDialog):
    # Also serves as the modal, image-sized surface for compact browsing.
    margin=9
    def __init__(self,image,bounds=None,screen=None):
        super().__init__(None,FLAGS)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_Hover)
        self.image = image
        # Browser pins open on their source monitor, including when invoked by keyboard.
        screen = screen or QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        displays=windows.monitors()
        if bounds:
            screen=max(QApplication.screens(),key=lambda s:self.overlap_area(bounds,windows.screen_bounds(s,displays)))
        self.setScreen(screen)
        available=screen.availableGeometry()
        frame=windows.screen_bounds(screen,displays)
        scale=screen.geometry().width()/frame.width()
        size=image.size()*scale
        padding=QSize(self.margin*2,self.margin*2)
        limit=available.size()-padding
        if size.width()>limit.width() or size.height()>limit.height():
            size.scale(limit,Qt.KeepAspectRatio)
        self.setMinimumSize(36,36)
        self.resize(size+padding)
        # Place the pinned pixels over the captured region, including on negative-coordinate monitors.
        pos=(screen.geometry().topLeft()+(bounds.topLeft()-frame.topLeft())*scale-QPoint(self.margin,self.margin)
             if bounds else available.center()-self.rect().center())
        self.move(max(available.left(),min(pos.x(),available.right()+1-self.width())),
                  max(available.top(),min(pos.y(),available.bottom()+1-self.height())))
        self.close_button=QToolButton(self)
        self.close_button.setText("×")
        self.close_button.setAccessibleName(tr("关闭贴图"))
        self.close_button.setToolTip(tr("关闭贴图"))
        self.close_button.setStyleSheet("QToolButton{background:palette(highlight);color:palette(highlighted-text);border:0;border-radius:0;font-weight:bold;}")
        self.close_button.clicked.connect(self.close)
        self.close_button.setFixedSize(23,23)
        self.close_button.setMouseTracking(True)
        self.close_button.installEventFilter(self)
        self.close_button.hide()
        self.anchor = None

    @staticmethod
    def overlap_area(a,b):
        box=a.intersected(b)
        return box.width()*box.height()

    def content(self):
        m=self.margin
        return self.rect().adjusted(m,m,-m,-m)

    def image_rect(self):
        box=self.content()
        size=self.image.size().scaled(box.size(),Qt.KeepAspectRatio)
        target=QRect(QPoint(),size.expandedTo(QSize(1,1)))
        target.moveCenter(box.center())
        return target

    def sync_close_button(self,point):
        # Use the painted image bounds so the shadow and letterbox areas do not activate the button.
        box=self.image_rect()
        self.close_button.move(max(0,box.right()+1-self.close_button.width()),box.top())
        self.close_button.setVisible(box.contains(point))

    def event(self,event):
        result=super().event(event)
        if hasattr(self,"close_button"):
            kind=event.type()
            if kind in (QEvent.HoverMove,QEvent.HoverEnter):
                self.sync_close_button(event.position().toPoint())
            elif kind in (QEvent.Show,QEvent.Resize,QEvent.Move):
                self.sync_close_button(self.mapFromGlobal(QCursor.pos()))
            elif kind==QEvent.Leave:
                self.close_button.hide()
        return result

    def eventFilter(self,widget,event):
        # A narrow pin's close button can extend into the margin and receive moves there.
        if widget is self.close_button and event.type()==QEvent.MouseMove:
            self.sync_close_button(widget.mapTo(self,event.position().toPoint()))
        return super().eventFilter(widget,event)

    def paintEvent(self,e):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            box=self.content()
            p.setClipRegion(QRegion(self.rect()).subtracted(QRegion(box)))
            for spread in range(7,0,-1):
                p.fillRect(box.adjusted(-spread,2-spread,spread,2+spread),QColor(0,0,0,3+(7-spread)*2))
            p.setClipping(False)
            p.drawImage(self.image_rect(),self.image)

    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton:
            self.anchor = e.globalPosition().toPoint()-self.pos()

    def mouseMoveEvent(self,e):
        self.sync_close_button(e.position().toPoint())
        if self.anchor is not None and e.buttons() & Qt.MouseButton.LeftButton:
            self.move(e.globalPosition().toPoint()-self.anchor)

    def mouseReleaseEvent(self,e):
        self.anchor=None

    def zoom_pin(self,factor):
        # Scale from source geometry, keeping the close control on the current monitor.
        area=self.screen().availableGeometry()
        padding=QSize(2*self.margin,2*self.margin)
        limit=area.size()-padding
        size=self.image.size().scaled(self.content().size(),Qt.KeepAspectRatio)
        edge=max(1,round(max(size.width(),size.height())*factor))
        size=self.image.size().scaled(QSize(edge,edge),Qt.KeepAspectRatio).boundedTo(limit)
        size=self.image.size().scaled(size.expandedTo(QSize(1,1)),Qt.KeepAspectRatio)
        self.resize(size+padding)
        self.move(max(area.left(),min(self.x(),area.right()+1-self.width())),
                  max(area.top(),min(self.y(),area.bottom()+1-self.height())))

    def wheelEvent(self,e):
        delta=e.angleDelta().y() or e.pixelDelta().y()*3
        if delta:self.zoom_pin(1.15**(max(-1200,min(1200,delta))/120))
        e.accept()

    def mouseDoubleClickEvent(self,e):
        self.close()

    def keyPressEvent(self,e):
        if e.key()==Qt.Key.Key_Escape:
            self.close()

    def contextMenuEvent(self,e):
        menu = DisplayMenu(self)
        menu.addAction("放大",lambda:self.zoom_pin(1.25))
        menu.addAction("缩小",lambda:self.zoom_pin(.8))
        menu.addAction("复制图片",lambda:QApplication.clipboard().setImage(self.image))
        menu.addAction(self.close_button.accessibleName(),self.close)
        menu.exec(e.globalPos())

class Measure(QWidget):
    def __init__(self,mode,screen,bounds,image,*,hint_anchor=None):
        super().__init__(None,FLAGS)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.mode,self.bounds,self.image = mode,bounds,image
        self.hint_anchor=hint_anchor
        self.setScreen(screen)
        self.setGeometry(screen.geometry())
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.start = None

    def paintEvent(self,e):
        pos = self.mapFromGlobal(QCursor.pos())
        sx = self.bounds.width()/self.width()
        sy = self.bounds.height()/self.height()
        with QPainter(self) as p:
            p.drawImage(self.rect(),self.image)
            if self.mode=="focus":
                dark = QColor(0,0,0,160)
                from PySide6.QtGui import QRegion
                circle = QRect(pos.x()-88,pos.y()-88,176,176)
                p.setClipRegion(QRegion(self.rect()).subtracted(QRegion(circle,QRegion.RegionType.Ellipse)))
                p.fillRect(self.rect(),dark)
                p.setClipping(False)
            elif self.mode=="magnifier":
                part = QRect(round(pos.x()*sx)-24,round(pos.y()*sy)-24,48,48)
                target = QRect(min(max(0,pos.x()+20),self.width()-192),min(max(0,pos.y()+16),self.height()-192),192,192)
                p.drawImage(target,self.image,part)
                p.setPen(self.palette().link().color())
                p.drawRect(target)
            else:
                p.setPen(QPen(self.palette().link().color(),1))
                p.drawLine(0,pos.y(),self.width(),pos.y())
                p.drawLine(pos.x(),0,pos.x(),self.height())
            label = f"X {round(pos.x()*sx)+self.bounds.x()}   Y {round(pos.y()*sy)+self.bounds.y()}    ·    Esc 关闭"
            if self.mode=="ruler":
                if self.start is None:
                    label = "点击起点，再移动鼠标测量像素距离    ·    Esc 关闭"
                else:
                    dx,dy = (pos.x()-self.start.x())*sx,(pos.y()-self.start.y())*sy
                    p.setPen(QPen(QColor("#ee653c"),2))
                    p.drawLine(self.start,pos)
                    label = f"水平 {dx:.0f} px   垂直 {dy:.0f} px   距离 {(dx**2+dy**2)**.5:.1f} px    ·    Esc 关闭"
            box = p.fontMetrics().boundingRect(label).adjusted(-10,-6,10,6)
            from fastcapture.capture.capture import position_tool_hint
            if not position_tool_hint(self,box,self.hint_anchor):
                return
            p.fillRect(box,self.palette().button().color())
            p.setPen(self.palette().buttonText().color())
            p.drawText(box,Qt.AlignmentFlag.AlignCenter,label)

    def mouseMoveEvent(self,e):
        self.update()

    def mousePressEvent(self,e):
        if e.button()==Qt.MouseButton.RightButton:
            self.close()
        else:
            self.start = e.position().toPoint()
            self.update()

    def keyPressEvent(self,e):
        if e.key()==Qt.Key.Key_Escape:
            self.close()

