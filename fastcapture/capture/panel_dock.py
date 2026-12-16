"""Desktop panel placement in Qt logical coordinates, including mixed-DPI screens."""
from fastcapture.ui.i18n import tr
from time import monotonic
from PySide6.QtCore import Qt,QTimer,QPoint,QRect,QSettings,QSize,QEvent
from PySide6.QtGui import QActionGroup,QCursor,QRegion,QPainter
from PySide6.QtWidgets import QApplication,QBoxLayout,QMenu,QWidget

EDGES=("left","right","top","bottom")
CONTROL_STRIP_WIDTH=14

def edge_position(pos,size,area,edge=""):
    x=max(area.left(),min(pos.x(),area.right()-size.width()+1))
    y=max(area.top(),min(pos.y(),area.bottom()-size.height()+1))
    if edge=="left": x=area.left()
    elif edge=="right": x=area.right()-size.width()+1
    elif edge=="top": y=area.top()
    elif edge=="bottom": y=area.bottom()-size.height()+1
    return QPoint(x,y)

def nearest_edge(rect,area):
    distances=[abs(rect.left()-area.left()),abs(rect.right()-area.right()),
               abs(rect.top()-area.top()),abs(rect.bottom()-area.bottom())]
    return EDGES[distances.index(min(distances))] if min(distances)<=14 else ""

class PanelScaleGrip(QWidget):
    """Scale square buttons together, keeping the opposite corner and the docked edge anchored."""
    def __init__(self,panel):
        super().__init__(panel)
        self.panel=panel
        self.anchor=None
        self.setAccessibleName(tr("缩放截图工具条"))
        self.setToolTip(tr("拖动缩放截图工具条"))

    def paintEvent(self,event):
        # Enlarge the triangular mark as space permits without clipping the outer dots.
        side=min(self.width(),self.height())
        dot=3 if side>=13 else 2 if side>=8 else 1
        step=dot+1
        left=(self.width()-2*step-dot)//2
        top=(self.height()-2*step-dot)//2
        with QPainter(self) as p:
            for row in range(3):
                for col in range(3-row):
                    x=left+(col if self.panel.edge=="right" else 2-col)*step
                    y=top+(row if self.panel.edge=="bottom" else 2-row)*step
                    p.fillRect(x,y,dot,dot,self.palette().link())

    def mousePressEvent(self,event):
        if event.button()!=Qt.LeftButton:return
        self.panel.reveal()
        self.anchor=event.globalPosition().toPoint()
        self.original=self.panel.geometry()
        # The compact window action no longer measures a tool cell.
        self.start_size=self.panel.buttons[0].width()
        self.cross_axis=None
        self.grabMouse()

    def mouseMoveEvent(self,event):
        if self.anchor is None:return
        p=self.panel
        delta=event.globalPosition().toPoint()-self.anchor
        dx=-delta.x() if p.edge=="right" else delta.x()
        dy=-delta.y() if p.edge=="bottom" else delta.y()
        along,across=(dy,dx) if p.vertical else (dx,dy)
        if self.cross_axis is None:
            if max(abs(dx),abs(dy))<3:return
            self.cross_axis=abs(across)>abs(along)
        change=across if self.cross_axis else round(along/len(p.buttons))
        side=min(p.maximum_cell(),max(18,self.start_size+change))
        if side==p.buttons[0].width():return
        p.cell_size=side
        p.apply_direction()
        pos=self.original.topLeft()
        if p.edge=="right":pos.setX(self.original.right()-p.width()+1)
        if p.edge=="bottom":pos.setY(self.original.bottom()-p.height()+1)
        p.move(edge_position(pos,p.size(),p.last_area,p.edge))

    def mouseReleaseEvent(self,event):
        if self.anchor is not None and event.button()==Qt.LeftButton:
            self.mouseMoveEvent(event)
            self.anchor=None
            self.releaseMouse()
            self.panel.save_placement()

    def event(self,event):
        if event.type() in (QEvent.Hide,QEvent.UngrabMouse):self.anchor=None
        return super().event(event)


class DockablePanel(QWidget):
    def init_placement(self):
        cfg=QSettings()
        self.vertical=cfg.value("panel/vertical",False,bool)
        self.auto_hide=cfg.value("panel/edgeHide",False,bool)
        self.hide_after_use=cfg.value("panel/hideAfterUse",True,bool)
        self.edge=cfg.value("panel/edge","")
        self.dragging=self.collapsed=False
        self.wait_for_edge_exit=False
        self.last_inside=monotonic()
        self.watch=QTimer(self,interval=120)
        self.watch.timeout.connect(self.check_edge)
        self.indicator=QWidget(self)
        self.indicator.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.indicator.setStyleSheet("background:palette(link);")
        self.indicator.hide()
        self.cell_size=max(18,min(72,cfg.value("panel/cellSize",33,int)))
        pos=cfg.value("panel/position")
        screens=QApplication.screens()
        screen=next((s for s in screens if s.name()==cfg.value("panel/screen","")),None)
        if not screen and isinstance(pos,QPoint):
            screen=QApplication.screenAt(pos)
        screen=screen or QApplication.primaryScreen()
        area=self.last_area=screen.availableGeometry()
        self.apply_direction()
        if not isinstance(pos,QPoint):
            pos=QPoint(area.center().x()-self.width()//2,area.top()+36)
        self.dock_screen=screen.name()
        self.move(edge_position(pos,self.size(),area,self.edge))
        QApplication.instance().screenRemoved.connect(self.screens_changed)

    def screens_changed(self,*_):
        QTimer.singleShot(0,self.realign)

    def screen_for_panel(self):
        return next((s for s in QApplication.screens() if s.name()==self.dock_screen),None) or QApplication.primaryScreen()

    def realign(self):
        screen=self.screen_for_panel()
        self.dock_screen=screen.name()
        self.last_area=screen.availableGeometry()
        self.apply_direction()
        self.move(edge_position(self.pos(),self.size(),self.last_area,self.edge))
        if self.collapsed:self.collapse()

    def maximum_cell(self):
        length=self.last_area.height() if self.vertical else self.last_area.width()
        # Reserve one shared control strip and the two frame pixels.
        return max(1,min(72,(length-CONTROL_STRIP_WIDTH-2)//len(self.buttons)))

    def apply_direction(self):
        direction=QBoxLayout.Direction.TopToBottom if self.vertical else QBoxLayout.Direction.LeftToRight
        side=min(self.cell_size,self.maximum_cell())
        glyph=max(1,round(side*26/33))
        for button in self.buttons:
            button.setFixedSize(side,side)
            button.setIconSize(QSize(glyph,glyph))
        # Split the full cross-axis into thirds, absorbing pixel rounding in the middle.
        self.controls.layout().setDirection(QBoxLayout.LeftToRight if self.vertical else QBoxLayout.TopToBottom)
        third=round(side/3)
        def strip_size(length):
            return QSize(length,CONTROL_STRIP_WIDTH) if self.vertical else QSize(CONTROL_STRIP_WIDTH,length)
        self.controls.setFixedSize(strip_size(side))
        self.window_button.setFixedSize(strip_size(third))
        # Keep the window icon inside the narrower strip in either orientation.
        icon_side=min(CONTROL_STRIP_WIDTH,third)
        self.window_button.setIconSize(QSize(icon_side,icon_side))
        self.grip.setFixedSize(strip_size(side-2*third))
        self.scale_grip.setFixedSize(strip_size(third))
        box=self.layout()
        box.setDirection(direction)
        # Keep the whole strip at the free end so the resize grip can move in both directions.
        leading=self.edge==("bottom" if self.vertical else "right")
        index=0 if leading else box.count()-1
        if box.indexOf(self.controls)!=index:
            box.removeWidget(self.controls)
            box.insertWidget(index,self.controls)
        self.scale_grip.setCursor(Qt.SizeBDiagCursor if self.edge in ("right","bottom") else Qt.SizeFDiagCursor)
        self.scale_grip.update()
        box.invalidate()
        box.activate()
        self.setFixedSize(self.layout().sizeHint())

    def configure(self,vertical=None,auto_hide=None):
        self.reveal()
        if vertical is not None:
            self.vertical=vertical
        if auto_hide is not None:
            self.auto_hide=auto_hide
        if not self.edge:
            self.edge=nearest_edge(self.geometry(),self.screen_for_panel().availableGeometry())
        self.realign()
        self.save_placement()
        self.update_watch()

    def save_placement(self):
        cfg=QSettings()
        for key,value in [("position",self.pos()),("edge",self.edge),("screen",self.dock_screen),
                          ("vertical",self.vertical),("cellSize",self.cell_size),("edgeHide",self.auto_hide)]:
            cfg.setValue("panel/"+key,value)

    def finish_drag(self,point):
        screen=QApplication.screenAt(point) or self.screen_for_panel()
        self.dragging=False
        self.dock_screen=screen.name()
        self.edge=nearest_edge(self.geometry(),screen.availableGeometry())
        self.realign()
        self.last_inside=monotonic()
        self.save_placement()
        self.update_watch()

    def strip(self):
        w,h=self.width(),self.height()
        if self.edge=="left": return QRect(0,0,3,h)
        if self.edge=="right": return QRect(w-3,0,3,h)
        if self.edge=="top": return QRect(0,0,w,3)
        return QRect(0,h-3,w,3)

    def reveal(self):
        self.wait_for_edge_exit=False
        if self.collapsed:
            self.clearMask()
            self.indicator.hide()
            self.collapsed=False
            self.update()
        self.last_inside=monotonic()

    def update_watch(self):
        self.watch.setInterval(120)
        if self.isVisible() and self.edge and self.auto_hide: self.watch.start()
        else: self.watch.stop()

    def collapse(self):
        # Mask the expanded window so the wake-up strip stays on its own monitor.
        self.setMask(QRegion(self.strip()))
        self.indicator.setGeometry(self.strip())
        self.indicator.show()
        self.indicator.raise_()
        self.collapsed=True
        self.update()

    def after_use(self,was_visible):
        if not was_visible:
            return
        if not self.hide_after_use:
            self.show()
        elif self.edge and self.auto_hide:
            self.show()
            self.collapse()
            # A click already on the wake-up strip must not immediately reopen the panel.
            cursor=QCursor.pos()
            self.wait_for_edge_exit=self.strip().contains(self.mapFromGlobal(cursor)) or self.on_screen_edge(cursor,self.screen_for_panel().geometry())
        else:
            self.hide()

    def check_edge(self):
        if self.dragging or self.scale_grip.anchor is not None or not self.isVisible():
            return
        if self.screen_for_panel().availableGeometry()!=self.last_area:
            self.realign()
        if QApplication.activePopupWidget() or QApplication.activeModalWidget() or QApplication.mouseButtons():
            self.last_inside=monotonic()
            return
        cursor=QCursor.pos()
        pt=self.mapFromGlobal(cursor)
        at_edge=self.on_screen_edge(cursor,self.screen_for_panel().geometry())
        if self.collapsed:
            on_strip=self.strip().contains(pt) or at_edge
            if self.wait_for_edge_exit:
                self.wait_for_edge_exit=on_strip
            elif on_strip:
                self.reveal()
                self.raise_()
        elif self.rect().contains(pt) or at_edge:
            self.last_inside=monotonic()
        elif monotonic()-self.last_inside>=.55:
            self.collapse()

    def on_screen_edge(self,point,screen):
        # The Windows taskbar can separate the physical screen edge from the docked work area.
        if not screen.contains(point): return False
        panel=self.geometry()
        if self.edge in ("left","right"):
            border=screen.left() if self.edge=="left" else screen.right()
            return panel.top()<=point.y()<=panel.bottom() and abs(point.x()-border)<3
        border=screen.top() if self.edge=="top" else screen.bottom()
        return panel.left()<=point.x()<=panel.right() and abs(point.y()-border)<3

    def enterEvent(self,event):
        if getattr(self,"collapsed",False) and not self.wait_for_edge_exit and self.strip().contains(self.mapFromGlobal(QCursor.pos())):
            self.reveal()
        super().enterEvent(event)

    def hideEvent(self,event):
        if hasattr(self,"watch"):
            self.watch.stop()
            self.reveal()
        super().hideEvent(event)

    def showEvent(self,event):
        super().showEvent(event)
        if hasattr(self,"watch"):
            self.reveal()
            self.realign()
            self.update_watch()

    def placement_menu(self,parent):
        menu=parent.addMenu("桌面工具条")
        group=QActionGroup(menu)
        actions=[]
        for label,vertical in [("横向排列",False),("竖向排列",True)]:
            a=menu.addAction(label,lambda checked=False,v=vertical:self.configure(vertical=v))
            a.setCheckable(True)
            group.addAction(a)
            actions.append(a)
        menu.addSeparator()
        hide=menu.addAction("贴边自动隐藏")
        hide.setCheckable(True)
        hide.triggered.connect(lambda on:self.configure(auto_hide=on))
        used=menu.addAction("完成操作后收起")
        used.setCheckable(True)
        def remember_used(on):
            self.hide_after_use=on
            QSettings().setValue("panel/hideAfterUse",on)
        used.triggered.connect(remember_used)
        def refresh():
            actions[int(self.vertical)].setChecked(True)
            hide.setChecked(self.auto_hide)
            used.setChecked(self.hide_after_use)
        menu.aboutToShow.connect(refresh)
        refresh()
        return menu
