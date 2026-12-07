"""Shared client-drawn captions, borders and native hit targets for FastCapture."""
from fastcapture.ui.i18n import tr
import ctypes
from ctypes import wintypes
from PySide6.QtCore import Qt, QObject, QAbstractNativeEventFilter, QEvent, QPoint, QPointF, QRectF, QSize
from PySide6.QtGui import QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QApplication, QAbstractScrollArea, QDialog, QFileDialog, QListView, QHBoxLayout, QLabel, QMainWindow,
                               QMenu, QMessageBox, QSizePolicy, QToolButton, QWidget)

from fastcapture.ui.icons import icon,save_question_pixmap
import fastcapture.integrations.windows as windows

BROWSER_TITLE_HEIGHT = 29
# Each caption cell owns its left separator. Its painted face is square after deducting that pixel.
GRIP = 18


class TitleLogo(QLabel):
    def __init__(self,parent,size=None):
        super().__init__(parent)
        self.setFixedSize(size if size is not None else QSize(BROWSER_TITLE_HEIGHT-1,BROWSER_TITLE_HEIGHT-1))
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self,event):
        # Render directly at device resolution. The cosmetic pen keeps a single pixel of ink at every DPI.
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            # All captions use the same square artwork and content height.
            # Leave room for both halves of the cosmetic outline on the compact tile.
            side=min(self.width(),self.height(),(self.height()-1/self.devicePixelRatioF())*256/249)
            painter.translate((self.width()-side)/2,(self.height()-side)/2)
            pen=QPen(self.palette().link().color(),1,Qt.SolidLine,Qt.FlatCap,Qt.RoundJoin)
            pen.setCosmetic(True)
            painter.setPen(pen)
            # Trace icon/logo.png on a 256-unit reference square. One uniform transform preserves
            # the outer tile, photo, mountain, sun and four selection anchors as a single composition.
            painter.scale(side/256,side/256)
            painter.drawRoundedRect(QRectF(3.5,3.5,249,249),42,42)
            painter.drawRoundedRect(QRectF(42,53,171,149),10,10)
            ridge=QPainterPath(QPointF(51,155))
            ridge.lineTo(89,112)
            ridge.quadTo(92,108,96,112)
            ridge.lineTo(119,138)
            ridge.quadTo(122,142,126,138)
            ridge.lineTo(139,124)
            ridge.quadTo(142,121,145,124)
            ridge.lineTo(198,173)
            ridge.quadTo(200,175,200,178)
            ridge.lineTo(200,191)
            ridge.quadTo(200,194,197,194)
            ridge.lineTo(54,194)
            ridge.quadTo(51,194,51,191)
            ridge.closeSubpath()
            painter.drawPath(ridge)
            sun=QRectF(121,74,33,32)
            painter.drawEllipse(sun)
            # In the original the lower-left anchor overlaps the sun. Interrupt only its ink,
            # keeping both centers fixed and the sun's outline legible at title-bar size.
            clip=QPainterPath()
            clip.addRect(QRectF(0,0,256,256))
            clip.addEllipse(sun.adjusted(-2,-2,2,2))
            painter.setClipPath(clip,Qt.IntersectClip)
            for x in (147,230):
                for y in (32.5,101):
                    painter.drawRoundedRect(QRectF(x-7,y-7,14,14),2,2)
            for start,end in ((158,163),(170,175),(182,187),(194,199),(206,211),(218,220)):
                for y in (32.5,101):
                    painter.drawLine(QPointF(start,y),QPointF(end,y))
            for start in (44,56,68,80):
                for x in (147,230):
                    painter.drawLine(QPointF(x,start),QPointF(x,start+6))


class DialogTitle(QWidget):
    def __init__(self, window, flags):
        super().__init__(window)
        self.setObjectName("fcTitle")
        self.setAttribute(Qt.WA_StyledBackground)
        row = QHBoxLayout(self)
        row.setContentsMargins(0,0,0,1)
        row.setSpacing(0)
        compact=bool(window.property("fcWorkbench"))
        self.logo = TitleLogo(self)
        row.addWidget(self.logo)
        self.title = QLabel(window.windowTitle(),self)
        self.title.setObjectName("fcFileTitle")
        self.title.setTextFormat(Qt.PlainText)
        self.title.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        window.windowTitleChanged.connect(self.title.setText)
        row.addWidget(self.title,1)
        if compact:
            window.theme_button=self.button("切换明暗模式","sun" if QApplication.instance().property("fcThemeMode")=="dark" else "moon",window.toggle_theme)
        self.maximize = None
        if flags & Qt.WindowMinimizeButtonHint:
            self.button("最小化","minimize",window.showMinimized)
        if flags & Qt.WindowMaximizeButtonHint:
            self.maximize = self.button("最大化","maximize",self.toggle_size)
        if flags & Qt.WindowCloseButtonHint:
            self.button("关闭","close",window.close).setObjectName("fcClose")

    def button(self, name, glyph, slot):
        b = QToolButton(self)
        b.setAccessibleName(tr(name))
        b.setToolTip(tr(name))
        b.setIcon(icon(glyph))
        b.setIconSize(QSize(17,17))
        b.setFixedSize(BROWSER_TITLE_HEIGHT,BROWSER_TITLE_HEIGHT-1)
        b.clicked.connect(slot)
        self.layout().addWidget(b)
        return b

    def toggle_size(self):
        w = self.window()
        w.showNormal() if w.isMaximized() else w.showMaximized()

    def update_state(self):
        if self.maximize:
            restore = self.window().isMaximized()
            self.maximize.setIcon(icon("restore" if restore else "maximize"))
            label = "还原" if restore else "最大化"
            self.maximize.setToolTip(tr(label))
            self.maximize.setAccessibleName(tr(label))


class FrameDrag(QObject):
    """Client-area gestures use global deltas so the moving widget cannot shift the anchor."""
    def __init__(self,handle,*,edges=None):
        super().__init__(handle)
        self.edges=edges
        self.anchor=None
        handle.installEventFilter(self)

    def eventFilter(self,source,event):
        kind=event.type()
        if kind in (QEvent.Hide,QEvent.UngrabMouse):
            self.anchor=None
            return False
        if kind not in (QEvent.MouseButtonPress,QEvent.MouseButtonRelease,QEvent.MouseMove,QEvent.MouseButtonDblClick):
            return False
        w=source.window()
        if kind==QEvent.MouseButtonPress and event.button()==Qt.LeftButton:
            if w.isFullScreen(): return False
            self.anchor=event.globalPosition().toPoint()
            self.original=w.geometry()
            source.grabMouse()
            return True
        if kind==QEvent.MouseMove and self.anchor is not None:
            if not event.buttons() & Qt.LeftButton:
                self.finish(source)
                return False
            pos=event.globalPosition().toPoint()
            delta=pos-self.anchor
            if self.edges:
                # Anchor the opposite edge even when the layout minimum clamps the proposed size.
                left,right,top,bottom=(key in self.edges for key in ("l","r","t","b"))
                frame=self.original
                size=QSize(frame.width()+delta.x()*(right-left),frame.height()+delta.y()*(bottom-top))
                size=size.expandedTo(w.minimumSize()).boundedTo(w.maximumSize())
                w.setGeometry(frame.x()+(frame.width()-size.width() if left else 0),
                              frame.y()+(frame.height()-size.height() if top else 0),size.width(),size.height())
            else:
                if w.isMaximized():
                    if delta.manhattanLength()<5: return True
                    ratio=(self.anchor.x()-self.original.x())/max(1,self.original.width())
                    offset_y=self.anchor.y()-self.original.y()
                    w.showNormal()
                    self.original=w.geometry()
                    self.original.moveTopLeft(self.anchor-QPoint(round(w.width()*ratio),offset_y))
                w.move(self.original.topLeft()+delta)
            return True
        if kind==QEvent.MouseButtonRelease and event.button()==Qt.LeftButton and self.anchor is not None:
            self.finish(source)
            return True
        if kind==QEvent.MouseButtonDblClick and event.button()==Qt.LeftButton and not self.edges:
            if w.windowFlags() & Qt.WindowMaximizeButtonHint:
                self.finish(source)
                w.showNormal() if w.isMaximized() else w.showMaximized()
                return True
        return False

    def finish(self,source):
        self.anchor=None
        if QWidget.mouseGrabber() is source: source.releaseMouse()


class ResizeGrip(QWidget):
    def __init__(self,host):
        super().__init__(host)
        self.setObjectName("fcResizeHandle")
        self.setFixedSize(GRIP,GRIP)
        self.setCursor(Qt.SizeFDiagCursor)
        self.setAccessibleName(tr("拖动调整窗口大小"))
        self.setToolTip(tr("拖动调整窗口大小"))
        self.drag=FrameDrag(self,edges="rb")

    def paintEvent(self,event):
        with QPainter(self) as p:
            color=self.palette().link().color()
            for row in range(4):
                for col in range(4-row):
                    p.fillRect(self.width()-3-col*3,self.height()-3-row*3,2,2,color)


class Outline(QWidget):
    def __init__(self, host):
        super().__init__(host)
        self.setObjectName('fcOutline')
        self.grip_candidate = False
        self.grip_visible = False
        self.grip=ResizeGrip(host)
        self.grip.hide()
        self.edges={}
        if isinstance(host,QMainWindow) or host.property("fcResizeGrip"):
            for side,cursor in (("l",Qt.SizeHorCursor),("r",Qt.SizeHorCursor),("t",Qt.SizeVerCursor),
                                ("b",Qt.SizeVerCursor),("lt",Qt.SizeFDiagCursor),("rb",Qt.SizeFDiagCursor),
                                ("rt",Qt.SizeBDiagCursor),("lb",Qt.SizeBDiagCursor)):
                edge=QWidget(host)
                edge.setObjectName("fcResize_"+side)
                edge.setCursor(cursor)
                edge.drag=FrameDrag(edge,edges=side)
                edge.hide()
                self.edges[side]=edge
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.NoFocus)

    def check_content(self):
        # Large previews, document views, lists and multiline forms benefit from diagonal resizing.
        w = self.parentWidget()
        self.grip_candidate = (isinstance(w,QMainWindow) or bool(w.property("fcResizeGrip"))
            or any(view.window()==w and view.isVisibleTo(w) for view in w.findChildren(QAbstractScrollArea)))

    def paintEvent(self,event):
        with QPainter(self) as p:
            p.setPen(Qt.black)
            p.drawRect(self.rect().adjusted(0,0,-1,-1))


class FrameEvents(QObject):
    def eventFilter(self,w,event):
        kind = event.type()
        if kind not in (QEvent.Polish,QEvent.Show,QEvent.Resize,QEvent.WindowStateChange,QEvent.ParentChange):
            return False
        if isinstance(w,QMenu):
            if (kind in (QEvent.Polish,QEvent.Show) and w.title() and not w.property("fcHideMenuTitle")
                    and not getattr(w,"_fc_menu_title",None)):
                # QMenu mirrors its stylesheet vertical padding at both ends. Reserve the title only above the actions.
                label=QLabel(w)
                label.setObjectName("fcMenuTitle")
                label.setTextFormat(Qt.PlainText)
                label.setCursor(Qt.SizeAllCursor)
                label.drag=FrameDrag(label)
                w._fc_menu_title=label
                margins=w.contentsMargins()
                margins.setTop(margins.top()+BROWSER_TITLE_HEIGHT+1)
                w.setContentsMargins(margins)
            label=getattr(w,"_fc_menu_title",None)
            if label is not None and kind in (QEvent.Show,QEvent.Resize,QEvent.Polish):
                label.setText(tr(w.title().replace("&","")))
                label.setGeometry(1,1,max(1,w.width()-2),BROWSER_TITLE_HEIGHT)
                label.show()
                label.raise_()
            return False
        if isinstance(w,QListView) and kind==QEvent.Resize and w.objectName()=="sidebar":
            dialog=w.window()
            if isinstance(dialog,QFileDialog) and dialog.property("fcGripInFooter"):
                # Keep the top and bottom input columns on the movable places divider.
                dialog.layout().setColumnMinimumWidth(0,w.width()+1)
        if not isinstance(w,(QDialog,QMainWindow)):
            return False
        if w.property("fcFrame") and not hasattr(w,"_fc_outline"):
            # Qt can expose a temporary Python wrapper while building a standard dialog.
            outline=w.findChild(Outline,"fcOutline",Qt.FindDirectChildrenOnly)
            if outline is not None:
                w._fc_outline=outline
                w._fc_title,w._fc_margins,w._fc_own_title=outline.frame_data
        if kind == QEvent.Polish and w.isWindow():
            self.decorate(w)
        if kind == QEvent.Show and w.isWindow() and getattr(w,"_fc_outline",None) is not None:
            # Qt creates the overwrite confirmation internally for every save-as dialog.
            if isinstance(w,QMessageBox) and isinstance(w.parentWidget(),QFileDialog):
                if w.parentWidget().acceptMode()==QFileDialog.AcceptSave and w.standardButtons()==(QMessageBox.Yes|QMessageBox.No):
                    w.setIconPixmap(save_question_pixmap(w))
            if isinstance(w,QFileDialog):
                # Static Qt choosers can rebuild their controls between polish and the first show.
                from fastcapture.ui.file_dialog import style_file_dialog
                style_file_dialog(w)
            # Windows 11 may round even a frameless HWND. The application paints the outer pixel.
            w._fc_outline.check_content()
            hwnd=wintypes.HWND(int(w.winId()))
            for attribute,value in ((33,1),(34,0xfffffffe)):
                data=wintypes.DWORD(value)
                windows.dwm.DwmSetWindowAttribute(hwnd,attribute,ctypes.byref(data),ctypes.sizeof(data))
        if kind in (QEvent.Show,QEvent.Resize,QEvent.WindowStateChange,QEvent.ParentChange) and getattr(w,"_fc_outline",None) is not None:
            # Editors can be constructed as windows before they become workspace pages.
            if not w.isWindow():
                if w._fc_own_title:
                    w._fc_title.hide()
                w._fc_outline.hide()
                w._fc_outline.grip.hide()
                for edge in w._fc_outline.edges.values(): edge.hide()
                w.setContentsMargins(w._fc_margins)
            else:
                self.arrange(w)
                if kind==QEvent.Show and isinstance(w,QFileDialog) and not (w.isMaximized() or w.isFullScreen()):
                    # A restored Qt chooser may be taller than the work area after a monitor/DPI change.
                    area=w.screen().availableGeometry()
                    if not area.contains(w.frameGeometry()):
                        w.resize(w.size().boundedTo(area.size()))
                        w.move(max(area.left(),min(w.x(),area.right()-w.width()+1)),
                               max(area.top(),min(w.y(),area.bottom()-w.height()+1)))
        return False

    def decorate(self,w):
        if getattr(w,"_fc_outline",None) is not None or w.windowFlags() & Qt.FramelessWindowHint:
            return
        flags = w.windowFlags()
        w.setWindowFlag(Qt.FramelessWindowHint,True)
        w._fc_margins = w.contentsMargins()
        w._fc_own_title = not hasattr(w,"caption")
        w._fc_title = DialogTitle(w,flags) if w._fc_own_title else w.caption
        for handle in (w._fc_title,w._fc_title.title):
            handle._fc_drag=FrameDrag(handle)
        w._fc_outline = Outline(w)
        w._fc_outline.check_content()
        if isinstance(w,QDialog): w.setSizeGripEnabled(False)
        w._fc_outline.frame_data = (w._fc_title,w._fc_margins,w._fc_own_title)
        w.setProperty("fcFrame",True)
        self.arrange(w)

    def arrange(self,w):
        full = w.isFullScreen()
        edges=w._fc_outline.edges
        interactive=bool(edges) and not (full or w.isMaximized())
        # The five-pixel mouse targets overlay the single visual frame on all four sides.
        inset = 0 if full else 1
        title_height = BROWSER_TITLE_HEIGHT if w._fc_own_title and not full else 0
        m = w._fc_margins
        grip = (w._fc_outline.grip_candidate and not (full or w.isMaximized()) and
                w.minimumWidth()<w.maximumWidth() and w.minimumHeight()<w.maximumHeight())
        if w._fc_outline.grip_visible != grip:
            w._fc_outline.grip_visible = grip
            w._fc_outline.update()
        # The browser status row and editor save row already reserve horizontal room for the grip.
        footer = GRIP if grip and w._fc_own_title and not w.property("fcGripInFooter") else 0
        w.setContentsMargins(m.left()+inset,m.top()+title_height+inset,
                             m.right()+inset,m.bottom()+inset+footer)
        cap = w._fc_title
        if w._fc_own_title:
            cap.setGeometry(inset,inset,max(0,w.width()-2*inset),title_height)
            cap.raise_()
        cap.setVisible(not full)
        w._fc_outline.setGeometry(w.rect())
        w._fc_outline.setVisible(not full)
        w._fc_outline.raise_()
        if edges:
            width,height=w.width(),w.height()
            n=5
            corner=10
            boxes={"l":(0,corner,n,height-2*corner),"r":(width-n,corner,n,height-2*corner),
                   "t":(corner,0,width-2*corner,n),"b":(corner,height-n,width-2*corner,n),
                   "lt":(0,0,corner,corner),"rt":(width-corner,0,corner,corner),
                   "lb":(0,height-corner,corner,corner),"rb":(width-corner,height-corner,corner,corner)}
            for side,edge in edges.items():
                edge.setGeometry(*boxes[side])
                edge.setVisible(interactive)
                if interactive: edge.raise_()
        handle=w._fc_outline.grip
        handle.move(w.width()-GRIP-1,w.height()-GRIP-1)
        handle.setVisible(grip)
        if grip: handle.raise_()
        if isinstance(cap,DialogTitle):
            state=w.windowState()
            if getattr(cap,"_last_state",None)!=state:
                cap._last_state=state
                cap.update_state()


class HitTargets(QAbstractNativeEventFilter):
    def nativeEventFilter(self,kind,message):
        msg = wintypes.MSG.from_address(int(message))
        if msg.message != 0x84 or not msg.hWnd:  # WM_NCHITTEST
            return False,0
        w = QWidget.find(int(msg.hWnd))
        if not w or not w.isWindow() or w.isFullScreen() or not hasattr(w,"_fc_title"):
            return False,0
        bounds = windows.client_bounds(msg.hWnd)
        scale = w.devicePixelRatioF()
        point = QPoint(int((ctypes.c_short(msg.lParam & 65535).value-bounds.x())//scale),
                       int((ctypes.c_short((msg.lParam>>16) & 65535).value-bounds.y())//scale))
        if not w.rect().contains(point):
            return False,0
        if not w.isMaximized():
            if any(edge.isVisible() and edge.geometry().contains(point) for edge in w._fc_outline.edges.values()):
                return True,1  # Let the actual edge widget receive the entire gesture.
            if w._fc_outline.grip_visible and w._fc_outline.grip.geometry().contains(point):
                return True,1  # Deliver mouse gestures to the visible client control.
            free_x = w.minimumWidth()<w.maximumWidth()
            free_y = w.minimumHeight()<w.maximumHeight()
            left,right = free_x and point.x()<5, free_x and point.x()>=w.width()-5
            top,bottom = free_y and point.y()<5, free_y and point.y()>=w.height()-5
            if top: return True,13 if left else 14 if right else 12
            if bottom: return True,16 if left else 17 if right else 15
            if left or right: return True,10 if left else 11
        cap = w._fc_title
        if cap.geometry().contains(point):
            child = cap.childAt(cap.mapFrom(w,point))
            if child is cap.logo: return True,1 if isinstance(child,QToolButton) else 3  # HTSYSMENU
            if child is None or child is cap.title: return True,1  # The caption handles movement and double-clicks.
        return False,0


def install(app):
    if hasattr(app,"_fc_frames"):
        return
    from fastcapture.ui.file_dialog import install_file_translations
    from fastcapture.ui.i18n import install as install_language
    install_file_translations(app,install_language(app))
    app._fc_frames = FrameEvents(app)
    app._fc_targets = HitTargets()
    app.installEventFilter(app._fc_frames)
    app.installNativeEventFilter(app._fc_targets)
    # Release the Windows callback while Qt still owns a live event dispatcher.
    def stop():
        app.removeNativeEventFilter(app._fc_targets)
        app.removeEventFilter(app._fc_frames)
    app.aboutToQuit.connect(stop)
