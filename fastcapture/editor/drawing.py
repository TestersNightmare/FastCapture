"""Transactional drawing workspace shared by captures, files and blank canvases."""
from fastcapture.ui.i18n import DisplayMenu, tr
import base64
import json
from collections import deque
from PySide6.QtCore import Qt, QPointF, QRectF, QSize, QRect, QSignalBlocker,QSettings,QEvent,Signal,QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPainterPath, QFont, QAction,QPixmap,QTransform,QTextCursor
from PySide6.QtWidgets import (QApplication,QDialog,QVBoxLayout,QHBoxLayout,QGridLayout,QWidget,
    QLabel,QToolButton,QPushButton,QSpinBox,QCheckBox,QButtonGroup,QColorDialog,QFileDialog,
    QScrollArea,QMessageBox,QSlider,QFontComboBox,QPlainTextEdit,QBoxLayout,QFrame,QTextEdit,QLineEdit,QMenu)
from fastcapture.editor.canvas import handle_box,handles,draw_handles,expanded_frame,paint_rotation_guides
from fastcapture.editor.selection import SelectionCanvas
from fastcapture.documents.document import CALLOUTS,mark_bounds,flatten,png,load_file,crop_document,font_for
from fastcapture.ui.icons import icon,color_swatch
from fastcapture.editor.edit_clipboard import write_object,paste_mark
from pathlib import Path
from fastcapture.editor.draw_styles import PropertyStrip,defaults,SHADOW,POINTERS,EMOJIS,BADGE_FONT_SIZES

TOOLS = [
    ("move","选择"),("pen","画笔"),("eraser","橡皮"),
    ("line","直线"),("arrow","箭头"),("doublearrow","双箭头"),
    ("polyline","折线"),("polygon","多边形"),("rect","矩形"),
    ("rounded","圆角矩形"),("ellipse","椭圆"),("highlight","荧光框"),
    ("marker","荧光笔"),("text","文字"),("callout","气泡"),
    ("number","序号"),("bucket","油漆桶"),("stamp","图片图章"),
    ("blur","模糊"),("mosaic","马赛克"),("lens","放大镜"),
    ("curve","曲线"),("curvetext","曲线文字"),("dimension","尺寸线"),
    ("fancy","花式线"),("blockarrow","粗箭头"),("star","五角星"),("bracket","方括号"),("brace","花括号"),
    ("check","对勾"),("cross","叉号"),("ovalcallout","椭圆气泡")
]
SHAPE_TOOLS={"rect","rounded","ellipse","polygon","blockarrow","star"}
LINE_SYMBOLS={"bracket","brace","check","cross"}
TEXT_TOOLS=CALLOUTS|{"text","curvetext","number","dimension"}
SOLID_TOOLS={"solid_rect":"rect","solid_ellipse":"ellipse","solid_rounded":"rounded","solid_polygon":"polygon","solid_star":"star"}
TOOL_NAMES=dict(TOOLS)
TOOL_NAMES.update({key:"实心"+TOOL_NAMES[base] for key,base in SOLID_TOOLS.items()})
TOOL_NAMES.update({"crop":"选择画布","elbow":"直角线","emoji":"表情","pointer":"插入鼠标指针","expand":"扩展画布"})
# One dock button per family. Each variant retains its own properties and shortcut.
TOOL_GROUPS=(("move",),("crop",),("pen","marker","highlight"),("eraser",),
    ("line","elbow","polyline","curve","dimension"),("arrow","doublearrow","fancy"),("text","curvetext","callout","ovalcallout"),("number",),
    ("rect","ellipse","polygon","star"),("solid_rect","solid_ellipse","solid_polygon","solid_star","blockarrow"),
    ("bucket",),("blur","mosaic"),("brace","bracket"),
    ("stamp","emoji","pointer","check","cross"),("lens",),("expand",))
STYLE_GROUPS={"text":"文字与气泡","pen":"画笔与荧光","stamp":"插入图像与符号","rect":"轮廓图形","solid_rect":"填充图形","line":"线条","arrow":"箭头"}
PALETTE=tuple(keys[0] for keys in TOOL_GROUPS)
DRAW_KEYS=dict(zip(("move","crop","callout","ovalcallout","text","number","line","fancy","pen","eraser","polyline","solid_polygon","rect","solid_rect","ellipse","solid_ellipse","marker","highlight","expand"),
                   ("F1","F2","F3","Ctrl+F3","F4","F5","F6","Ctrl+F6","F7","Ctrl+F7","F8","Ctrl+F8","F9","Ctrl+F9","F10","Ctrl+F10","F11","F12","Alt+K")))
GLYPHS={"fancy":"arrow","browse":"move","pen":"draw","crop":"marquee","elbow":"elbow","emoji":"emoji","pointer":"pointer","expand":"expand"}
FREEHAND = {"pen","eraser","marker"}

def bitmap_mark(image,x,y,width=None,height=None):
    return {"kind":"bitmap","points":[[x,y],[x+(width or image.width()),y+(height or image.height())]],
            "width":1,"color":"#000000","png":base64.b64encode(png(image)).decode("ascii")}

def bucket_mark(image,point,color,tolerance=0,transparent=False):
    """Store a bounded transparent stamp so a flood fill remains an editable object."""
    source = image.convertToFormat(QImage.Format.Format_ARGB32)
    w,h = source.width(),source.height()
    pixels = source.bits().cast("I")
    x0,y0 = map(int,point)
    target = pixels[y0*w+x0]
    if not tolerance and (target==color.rgba() if not transparent else target>>24==0):
        return None
    # A separate visited map is required when a tolerance also matches the replacement color.
    visited=bytearray(w*h)
    def matches(index):
        if visited[index]: return False
        pixel=pixels[index]
        if not tolerance: return pixel==target
        return all(abs(((pixel>>shift)&255)-((target>>shift)&255))<=tolerance for shift in (0,8,16,24))
    mask = QImage(source.size(),QImage.Format.Format_ARGB32_Premultiplied)
    mask.fill(Qt.GlobalColor.transparent)
    todo = [(x0,y0)]
    xmin,xmax,ymin,ymax = x0,x0,y0,y0
    with QPainter(mask) as p:
        while todo:
            x,y = todo.pop()
            row = y*w
            if not matches(row+x):
                continue
            left = right = x
            while left>0 and matches(row+left-1):
                left-=1
            while right+1<w and matches(row+right+1):
                right+=1
            visited[row+left:row+right+1]=bytes([1])*(right-left+1)
            p.fillRect(left,y,right-left+1,1,Qt.white if transparent else color)
            xmin,xmax,ymin,ymax = min(xmin,left),max(xmax,right),min(ymin,y),max(ymax,y)
            for adj in (y-1,y+1):
                if 0<=adj<h:
                    within=False
                    for i in range(left,right+1):
                        found=matches(adj*w+i)
                        if found and not within:
                            todo.append((i,adj))
                        within=found
    result=bitmap_mark(mask.copy(xmin,ymin,xmax-xmin+1,ymax-ymin+1),xmin,ymin)
    if transparent: result["kind"]="cutmask"
    return result

class PaletteGrip(QWidget):
    def paintEvent(self,event):
        # Paint the shared grip directly so its shape is independent of installed symbol fonts.
        from fastcapture.ui.tool_buttons import paint_toolbar_grip
        with QPainter(self) as painter:
            painter.fillRect(self.rect(),self.palette().button())
            paint_toolbar_grip(painter,self.rect(),self.palette(),self.width()<self.height())

    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton:
            self.origin=event.globalPosition().toPoint()
            self.setCursor(Qt.ClosedHandCursor)
            event.accept()

    def target_edge(self,event):
        dock=self.parentWidget().parentWidget()
        point=event.globalPosition().toPoint()
        frame=dock.window()
        pos=frame.mapFromGlobal(point)
        if (point-self.origin).manhattanLength()<QApplication.startDragDistance() or not frame.rect().adjusted(-16,-16,16,16).contains(pos):
            return None
        distances={"left":abs(pos.x()),"right":abs(frame.width()-pos.x()),
                   "top":abs(pos.y()),"bottom":abs(frame.height()-pos.y())}
        return min(distances,key=distances.get)

    def mouseMoveEvent(self,event):
        if event.buttons() & Qt.LeftButton and hasattr(self,"origin"):
            dock=self.parentWidget().parentWidget()
            dock.preview_edge(self.target_edge(event))

    def mouseReleaseEvent(self,event):
        if event.button()==Qt.LeftButton and hasattr(self,"origin"):
            self.setCursor(Qt.OpenHandCursor)
            dock=self.parentWidget().parentWidget()
            edge=self.target_edge(event)
            dock.preview_edge(None)
            if edge: dock.place(edge)
            del self.origin
            event.accept()


class PaletteScroll(QScrollArea):
    def wheelEvent(self,event):
        # Scroll along the strip without reserving a scrollbar gutter beside either button column.
        bar=self.verticalScrollBar()
        if not bar.maximum(): bar=self.horizontalScrollBar()
        if not bar.maximum(): return super().wheelEvent(event)
        pixels=event.pixelDelta()
        delta=(pixels.y() or pixels.x()) if not pixels.isNull() else (event.angleDelta().y() or event.angleDelta().x())*33/120
        bar.setValue(bar.value()-round(delta))
        event.accept()


class PaletteDock(QWidget):
    """Keep one palette attached to the active canvas, including during a drag."""
    def __init__(self,center):
        super().__init__()
        self.layout_row=QBoxLayout(QBoxLayout.LeftToRight,self)
        self.layout_row.setContentsMargins(0,0,0,0)
        self.layout_row.setSpacing(0)
        self.strip=QWidget(self)
        self.strip.setStyleSheet("QWidget#drawStrip {background:palette(button);}")
        self.strip.setObjectName("drawStrip")
        self.strip_row=QBoxLayout(QBoxLayout.TopToBottom,self.strip)
        self.strip_row.setContentsMargins(0,0,0,0)
        self.strip_row.setSpacing(0)
        self.grip=PaletteGrip(self.strip)
        self.grip.setToolTip(tr("拖动到编辑器边缘停靠"))
        self.grip.setAccessibleName(tr("拖动绘制标注工具条"))
        self.grip.setCursor(Qt.OpenHandCursor)
        self.scroll=PaletteScroll()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.body=QWidget()
        # The unused cells are part of the tool strip, including when it spans the whole window.
        self.body.setObjectName("fcDrawingTools")
        self.body.setStyleSheet("QWidget#fcDrawingTools {background:palette(button);}")
        self.grid=QGridLayout(self.body)
        self.grid.setContentsMargins(0,0,0,0)
        self.grid.setSpacing(0)
        self.scroll.setWidget(self.body)
        self.strip_row.addWidget(self.grip)
        self.strip_row.addWidget(self.scroll,1)
        self.layout_row.addWidget(self.strip)
        # Draw one continuous boundary between dock and canvas, including beyond the last tool.
        self.separator=QFrame(self)
        self.separator.setStyleSheet('background:palette(mid);')
        self.layout_row.addWidget(self.separator)
        self.layout_row.addWidget(center,1)
        self.indicator=QFrame(self)
        self.indicator.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.indicator.setStyleSheet("background:palette(link);")
        self.indicator.hide()
        self.entries=[]
        self.arranged=None
        self.settings=QSettings()
        # The two-column workbench starts at the left, then remembers its own docking preference.
        self.place(self.settings.value("draw/workbenchEdge","left"))

    def button(self,title,artwork):
        # One square grid governs both drawing tools and image adjustments on all four edges.
        button=QToolButton(self.body)
        button.setText(title)
        button.setAccessibleName(tr(title))
        button.setToolTip(tr(title))
        button.setToolButtonStyle(Qt.ToolButtonIconOnly)
        button.setIcon(artwork)
        button.setIconSize(QSize(27,27))
        button.setFixedSize(33,33)
        button.setAutoRaise(True)
        self.entries.append(button)
        button.show()
        return button

    def menu(self,button,title=None):
        from fastcapture.ui.tool_buttons import MenuCorner
        menu=DisplayMenu(title or button.text(),button)
        menu.setStyleSheet("QMenu::item {padding:5px 24px 5px 26px;} QMenu::indicator {width:0;}")
        button.setMenu(menu)
        button.setPopupMode(QToolButton.DelayedPopup)
        button.setStyleSheet("QToolButton::menu-indicator {image:none;width:0;}")
        MenuCorner(button)
        return menu

    def commands(self,title,actions):
        current=actions[0]
        button=self.button(current.text(),current.icon())
        if len(actions)==1:
            button.setDefaultAction(current)
            return button
        menu=self.menu(button,title)
        rows={}
        def sync():
            nonlocal current
            if not current.isEnabled():
                current=next((a for a in rows if a.isEnabled()),current)
            for action,row in rows.items():
                shortcut=action.shortcut().toString()
                row.setText(action.text()+("\t"+shortcut if shortcut else ""))
                row.setEnabled(action.isEnabled())
                row.setChecked(action is current)
            button.setEnabled(any(a.isEnabled() for a in actions))
            button.setIcon(current.icon())
            button.setText(current.text())
            button.setAccessibleName(tr(title+" · "+current.text()))
            button.setToolTip(tr(title+" · "+current.text()+"（右上角展开）"))
        def use(action):
            nonlocal current
            current=action
            sync()
            action.trigger()
        for action in actions:
            if action.menu():
                # Reuse the submenu action so another editor cannot take ownership of its menu.
                menu.addAction(action)
                continue
            row=menu.addAction(action.icon(),action.text())
            row.setCheckable(True)
            row.triggered.connect(lambda checked=False,a=action:use(a))
            rows[action]=row
            action.changed.connect(sync)
        button.clicked.connect(lambda:current.trigger())
        sync()
        return button

    def place(self,edge):
        directions={"left":QBoxLayout.LeftToRight,"right":QBoxLayout.RightToLeft,
                    "top":QBoxLayout.TopToBottom,"bottom":QBoxLayout.BottomToTop}
        self.edge=edge if edge in directions else "left"
        vertical=self.edge in ("left","right")
        self.layout_row.setDirection(directions[self.edge])
        self.separator.setMinimumSize(1 if vertical else 0,0 if vertical else 1)
        self.separator.setMaximumSize(1 if vertical else 16777215,16777215 if vertical else 1)
        self.strip_row.setDirection(QBoxLayout.TopToBottom if vertical else QBoxLayout.LeftToRight)
        self.grip.setFixedSize(66 if vertical else 16,16 if vertical else 66)
        self.strip.setMinimumSize(66 if vertical else 0,0 if vertical else 66)
        self.strip.setMaximumSize(66 if vertical else 16777215,16777215 if vertical else 66)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.grid.setAlignment(Qt.AlignLeft|Qt.AlignTop)
        if hasattr(self,"layers"):
            self.layers.orient(vertical)
        self.reflow()
        self.settings.setValue("draw/workbenchEdge",self.edge)

    def preview_edge(self,edge):
        if not edge:
            self.indicator.hide()
            return
        w,h=self.width(),self.height()
        areas={"left":(0,0,3,h),"right":(w-3,0,3,h),"top":(0,0,w,3),"bottom":(0,h-3,w,3)}
        self.indicator.setGeometry(*areas[edge])
        self.indicator.show()
        self.indicator.raise_()

    def reflow(self):
        visible=tuple(b for b in self.entries if not b.isHidden())
        if self.arranged==(self.edge,visible): return
        self.arranged=self.edge,visible
        # Give unused space below the last tool row to the layer stack.
        vertical=self.edge in ("left","right")
        self.scroll.setMaximumHeight(33*((len(visible)+1)//2) if vertical and visible else 16777215)
        for b in self.entries:
            self.grid.removeWidget(b)
        for i,b in enumerate(visible):
            major,minor=divmod(i,2)
            row,col=(major,minor) if self.edge in ("left","right") else (minor,major)
            self.grid.addWidget(b,row,col)


class PropertyTrack(QSlider):
    adjustmentStarted=Signal()
    adjustmentFinished=Signal()

    def __init__(self):
        super().__init__(Qt.Horizontal)
        self.pointer_down=False
        self.sliderPressed.connect(lambda:self.adjustmentStarted.emit() if not self.pointer_down else None)
        self.sliderReleased.connect(lambda:self.adjustmentFinished.emit() if not self.pointer_down else None)

    def mousePressEvent(self,event):
        # Some Windows styles change the value before sliderPressed, even on a handle click.
        if event.button()==Qt.LeftButton:
            self.pointer_down=True
            self.adjustmentStarted.emit()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self,event):
        super().mouseReleaseEvent(event)
        if event.button()==Qt.LeftButton and self.pointer_down:
            self.pointer_down=False
            self.adjustmentFinished.emit()


class PropertySlider(QWidget):
    valueChanged=Signal(int)

    def __init__(self,label,low,high,value,suffix):
        super().__init__()
        row=QHBoxLayout(self)
        row.setContentsMargins(0,0,0,0)
        row.setSpacing(4)
        row.setAlignment(Qt.AlignLeft|Qt.AlignVCenter)
        self.slider=PropertyTrack()
        self.slider.setAccessibleName(tr(label))
        self.slider.setRange(low,high)
        self.slider.setValue(value)
        self.slider.setFixedWidth(64)
        row.addWidget(self.slider)
        self.field=QSpinBox()
        self.field.setAccessibleName(tr(label))
        self.field.setRange(low,high)
        self.field.setSuffix(suffix)
        self.field.setValue(value)
        self.field.setKeyboardTracking(False)
        self.field.setFixedWidth(self.field.sizeHint().width())
        row.addWidget(self.field)
        self.field.valueChanged.connect(self.slider.setValue)
        self.slider.valueChanged.connect(self.update_value)

    def update_value(self,value):
        with QSignalBlocker(self.field):self.field.setValue(value)
        self.valueChanged.emit(value)

    def value(self): return self.slider.value()
    def setValue(self,value): self.slider.setValue(value)
    def setMinimum(self,value): self.setRange(value,self.slider.maximum())
    def setRange(self,low,high):
        with QSignalBlocker(self.field): self.field.setRange(low,high)
        self.slider.setRange(low,high)


class InlineText(QPlainTextEdit):
    def __init__(self,panel):
        super().__init__(panel.canvas.viewport())
        self.panel=panel
        self.setAccessibleName(tr("标注文字"))
        self.setFrameShape(QFrame.NoFrame)
        self.setStyleSheet("QPlainTextEdit {background:transparent; border:0; padding:0;}")
        self.viewport().setAutoFillBackground(False)
        self.document().setDocumentMargin(0)
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.hide()

    def event(self,event):
        if event.type()==QEvent.ShortcutOverride:
            # Let the input method and the text buffer own typing, clipboard and undo.
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Escape:
            self.panel.end_text(False)
        elif event.key() in (Qt.Key_Return,Qt.Key_Enter) and event.modifiers() & Qt.ControlModifier:
            self.panel.apply_text()
        else:
            super().keyPressEvent(event)


class DrawCanvas(SelectionCanvas):
    def __init__(self,panel):
        super().__init__()
        self.panel=panel
        self.extend_edges=True
        self.opacity_preview=None
        self.opacity_above=None
        self.multi=set()
        self.vertices=[]
        self.setMouseTracking(True)

    def set_tool(self,tool):
        self.vertices=[]
        self.handle=None
        super().set_tool(tool)

    def new_mark(self,point,text=""):
        mark=super().new_mark(point,text)
        d=self.panel
        mark.update(opacity=d.opacity.value(),dashed=d.dash.isChecked(),font_size=d.font_size.value())
        # Snapshot the active text style into the object for project and clipboard round trips.
        mark.update(d.text_style)
        mark.update(d.extra)
        if self.tool in ("polygon","rect","ellipse","rounded"):
            mark["preset"]=d.preset
        if self.tool in SHAPE_TOOLS|CALLOUTS|{"lens"}:
            mark["no_outline"]=d.stroke_width.value()==0
        if d.shadow.isChecked() and self.tool in SHADOW:
            mark["shadow"]=True
        if self.tool in ("arrow","doublearrow","dimension"):
            mark["head_scale"]=d.detail.value()
        elif self.tool=="lens":
            mark["magnification"]=d.detail.value()
        elif self.tool=="number":
            mark["step_index"]=d.detail.value()
            mark["step_format"]=d.step_format
            mark["text"]=d.step_text(d.detail.value())
            # Advance only after a committed placement; building a preview must be side-effect free.
        if self.tool in ("rect","rounded"): mark["radius"]=d.radius.value()
        if self.tool=="number":mark.update(step_shape=d.step_shape,badge_fit_text=True)
        if self.tool=="elbow": mark["horizontal_first"]=d.elbow_direction.isChecked()
        if self.tool in CALLOUTS|{"text"}: mark["alignment"]=d.text_alignment
        if mark.get("shadow"): mark["shadow_offset"]=d.shadow_offset.value()
        if d.filled.isChecked():
            mark["fill"]=d.fill_color
        return mark

    def update_pointer(self,pos,modifiers):
        bench=getattr(getattr(self.panel,"session",None),"workbench",None)
        if bench and bench.craft.tool:
            bench.craft.cursor(modifiers)
            return
        super().update_pointer(pos,modifiers)
        if bench and self.tool=="move":
            point=self.mapToScene(pos.toPoint())
            shape=self.viewport().cursor().shape()
            inside=self.mask.contains(point) or (0<=self.selected<len(self.marks) and handle_box(self.marks[self.selected]).contains(point))
            if shape in (Qt.ArrowCursor,Qt.SizeAllCursor):
                self.viewport().setCursor(Qt.ArrowCursor if inside else bench.tool_cursor("move"))

    def can_trim(self):
        return self.image is not None and self.tool in ("browse","move","crop") and not self.gesture and not self.draft and self.start is None

    def handles(self,mark):
        return handles(handle_box(mark))

    def drawForeground(self,p,rect):
        if self.panel.text_point is not None:
            # Paint the pending bubble behind the transparent native text/IME editor.
            preview=self.panel.bubble_preview()
            if preview:
                from fastcapture.documents.document import draw_mark,natural_bounds
                draw_mark(p,dict(preview,text=""),bubble_bounds=natural_bounds(preview))
            return
        if self.opacity_preview is not None:
            from fastcapture.documents.document import draw_mark
            preview=dict(self.marks[self.selected],opacity=self.opacity_preview)
            draw_mark(p,preview)
            if self.opacity_above is not None: p.drawImage(0,0,self.opacity_above)
            from fastcapture.editor.canvas import paint_selection
            mark=self.marks[self.selected]
            paint_selection(p,self.selection_outline(mark),line_width=0 if mark['kind']=='region' else 1)
        else:
            super().drawForeground(p,rect)
        bench=getattr(self.panel.session,"workbench",None)
        if bench and bench.craft.tool=="RotateView" and bench.craft.option("grid"):
            # Anchor the guides to the viewport so they stay level while the image rotates.
            p.save()
            p.setClipRect(self.sceneRect(),Qt.IntersectClip)
            box=self.viewportTransform().mapRect(self.sceneRect()).intersected(QRectF(self.viewport().rect()))
            p.resetTransform()
            paint_rotation_guides(p,box)
            p.restore()
        if self.tool=="polygon" and self.vertices:
            # Keep the starting vertex visible for click-to-close, even for an unfilled contour.
            p.save()
            pen=QPen(self.palette().link().color(),1)
            pen.setCosmetic(True)
            p.setPen(pen)
            p.setBrush(self.palette().window())
            radius=3/self.zoom_factor()
            p.drawEllipse(QPointF(*self.vertices[0]),radius,radius)
            p.restore()
        if bench and bench.craft.large_tip and bench.craft.hover_point is not None:
            p.save()
            p.setBrush(Qt.NoBrush)
            for color,width in ((Qt.black,3),(Qt.white,1)):
                pen=QPen(color,width)
                pen.setCosmetic(True)
                p.setPen(pen)
                p.drawEllipse(bench.craft.hover_point,bench.craft.large_tip,bench.craft.large_tip)
            p.restore()
        if bench and bench.craft.tool=="Crop" and bench.craft.crop_box:
            p.save()
            p.setTransform(bench.craft.crop_pose,True)
            draw_handles(p,self,QRectF(*bench.craft.crop_box).normalized())
            p.restore()
        if self.opacity_preview is not None and self.tool=="move" and 0<=self.selected<len(self.marks):
            draw_handles(p,self,handle_box(self.draft or self.marks[self.selected]))


    def contextMenuEvent(self,event):
        if self.vertices or getattr(self,"panned",False):return
        from fastcapture.editor.draw_commands import menu_for
        menu_for(self.panel,event.pos())

    def finish_path(self):
        points=self.vertices
        if self.tool=="polygon":
            # Closing always adds the last-to-first segment. Never store the origin twice.
            if len(points)>1 and points[-1]==points[0]:points=points[:-1]
            if len(set(map(tuple,points)))<3:points=[]
        self.vertices=[]
        self.draft=None
        if len(points)>=(3 if self.tool in ("curve","polygon") else 2):
            mark=self.new_mark(points[0])
            mark["points"]=points
            if self.tool=="curve":mark["three_point_arc"]=True
            if self.tool=="polygon":mark["smooth_path"]=False
            self.edit.emit(self.marks+[mark])
        self.viewport().update()

    def mousePressEvent(self,e):
        if self.tool=="crop":
            self.crop_shape={"矩形":"select_rect","圆角矩形":"select_round","椭圆":"select_ellipse","自由手绘":"select_free","多边形":"select_polygon"}.get(self.panel.extra.get("select_shape"),"select_rect")
        if self.panel.text_point is not None and e.button()==Qt.LeftButton:
            # Commit first, then hand the selected text layer to the toolbar's Move tool.
            plain_text=self.tool in ("text","curvetext") and bool(self.panel.content.toPlainText())
            self.panel.apply_text()
            bench=getattr(self.panel.session,"workbench",None)
            if plain_text and bench:
                layer=self.selected
                bench.reset_to_move()
                self.selected=layer
                self.panel.sync_selection()
            return
        pos=self.position(e)
        if e.button()==Qt.MouseButton.RightButton and self.vertices and self.tool in ("polyline","polygon","curve"):
            self.finish_path()
            return
        if self.tool=="crop":self.last_shape=self.crop_shape
        if self.tool in ("crop","browse") or (self.tool=="move" and self.trim_hit(e.position())):
            return super().mousePressEvent(e)
        if e.button()!=Qt.MouseButton.LeftButton or not self.sceneRect().contains(self.mapToScene(e.position().toPoint())):
            return super().mousePressEvent(e)
        if self.tool in ("polygon","polyline","curve"):
            if self.tool=="polygon" and len(self.vertices)>=3:
                # Measure in viewport pixels so closing the last edge feels the same at every zoom.
                origin=self.mapFromScene(QPointF(*self.vertices[0]))
                delta=e.position()-QPointF(origin)
                if QPointF.dotProduct(delta,delta)<=36:
                    self.finish_path()
                    return
            if not self.vertices or self.vertices[-1]!=pos:
                self.vertices.append(pos)
            if self.tool=="curve" and len(self.vertices)==3:
                self.finish_path()
                return
            self.draft=self.new_mark(pos)
            if self.tool=="curve":self.draft["three_point_arc"]=True
            self.draft["points"]=self.vertices+[pos]
            self.viewport().update()
            return
        if self.tool in CALLOUTS|{"text","curvetext"}:
            self.panel.begin_text(pos)
            return
        if self.tool=="number":
            # A stamp is committed on press, so its release must not create a duplicate.
            self.edit.emit(self.marks+[self.new_mark(pos)])
            return
        if self.tool=="expand": return
        if self.tool=="bucket":
            mark=bucket_mark(flatten(self.image,self.marks),pos,QColor(self.color),self.panel.tolerance.value(),self.panel.transparent_fill.isChecked())
            if mark:
                mark["opacity"]=self.panel.opacity.value()
                self.edit.emit(self.marks+[mark])
            return
        if self.tool in ("stamp","emoji","pointer"):
            stamp=self.panel.stamp if self.tool=="stamp" else self.panel.symbol_image()
            if stamp is not None:
                mark=bitmap_mark(stamp,*pos)
                mark.update(self.panel.extra,source_tool=self.tool,opacity=self.panel.opacity.value(),shadow=self.panel.shadow.isChecked())
                self.edit.emit(self.marks+[mark])
            return
        super().mousePressEvent(e)
        if self.tool=="move":
            self.panel.sync_selection()

    def position(self,event):
        point=super().position(event)
        if self.start and event.modifiers() & Qt.ControlModifier and self.tool in FREEHAND|{"line","fancy","brace","bracket","arrow","doublearrow"}:
            # The original constrains pencil strokes, erasing and line tools to the dominant axis.
            axis=1 if abs(point[0]-self.start[0])>=abs(point[1]-self.start[1]) else 0
            if self.tool in ("brace","bracket") and self.draft:
                self.draft["bracket_horizontal"]=bool(axis)
                length=abs(point[1-axis]-self.start[1-axis])
                point[axis]=self.start[axis]+max(1,round(length*.16))
            else:point[axis]=self.start[axis]
        return point

    def mouseMoveEvent(self,e):
        point=self.position(e)
        if self.trim_side or self.gesture: return super().mouseMoveEvent(e)
        if self.vertices:
            self.draft["points"]=self.vertices+[point]
            self.viewport().update()
        else:
            super().mouseMoveEvent(e)

    def mouseReleaseEvent(self,e):
        if self.tool in ("polygon","polyline","curve","bucket","stamp","emoji","pointer","expand"):
            return
        super().mouseReleaseEvent(e)
        self.handle=None
        self.resize_base=None
        if self.tool=="move":
            self.panel.sync_selection()

    def mouseDoubleClickEvent(self,e):
        if self.tool in ("polygon","polyline","curve"):
            pos=self.position(e)
            if not self.vertices or pos!=self.vertices[-1]:
                self.vertices.append(pos)
            self.finish_path()
        elif self.tool=="move" and self.selected>=0 and self.marks[self.selected]["kind"] in ("text","callout","ovalcallout","number","curvetext"):
            m=self.marks[self.selected]
            self.start=self.draft=None
            if m["kind"]=="number":
                self.panel.detail.field.setFocus()
                self.panel.detail.field.selectAll()
                return
            self.panel.begin_text(m["points"][0],self.selected)
            self.panel.content.selectAll()
        else:
            super().mouseDoubleClickEvent(e)

    def keyPressEvent(self,e):
        if e.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter) and self.vertices and self.tool in ("polyline","polygon","curve"):
            self.finish_path()
        elif e.key() in (Qt.Key_Left,Qt.Key_Right,Qt.Key_Up,Qt.Key_Down) and not self.mask.isEmpty():
            dx,dy={Qt.Key_Left:(-1,0),Qt.Key_Right:(1,0),Qt.Key_Up:(0,-1),Qt.Key_Down:(0,1)}[e.key()]
            self.nudge(dx,dy,bool(e.modifiers() & Qt.ShiftModifier))
        elif e.key()==Qt.Key.Key_Escape:
            self.set_mask()
            if getattr(self.panel.session,"workbench",None):
                self.vertices=[]
                self.start=self.draft=None
                self.viewport().update()
            else:self.panel.choose("move")
        else:
            super().keyPressEvent(e)


class DrawDialog(QDialog):
    def __init__(self,image,marks,parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("绘图 · FastCapture"))
        self.setWindowIcon(icon("brand"))
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint)
        self.resize(1050,710)
        self.base=image
        self.marks=list(marks)
        self.undo=deque(maxlen=60)
        self.redo=[]
        self.fill_color="#ffe574"
        self.text_style={"font":"Microsoft YaHei UI","bold":False,"italic":False,"underline":False,"bend":55}
        self.stamp=None
        self.canvas_selection=QRect()
        self.symbol_choice={"emoji":"🙂","pointer":"箭头"}
        self.canvas=DrawCanvas(self)
        self.canvas.crop.connect(self.resize_frame)
        self.canvas.selectionChanged.connect(self.sync_mask)
        self.canvas.selectionCreated.connect(self.add_region_layer)
        self.canvas.pixelsMoved.connect(lambda path,delta,copy:self.transform_mask(path,QTransform.fromTranslate(delta.x(),delta.y()),copy))
        self.canvas.pixelsTransformed.connect(self.transform_mask)
        self.canvas.edit.connect(self.commit_gesture)
        self.canvas.operationFinished.connect(lambda:self.choose("move"))
        self.buttons={}
        # Share one dock between image adjustments and the drawing canvas.
        self.registry=getattr(getattr(parent,"app",None),"shortcuts",None)
        if self.registry is None:
            from fastcapture.app.shortcuts import Shortcuts
            self.registry=Shortcuts()
        self.settings=QSettings()
        self.preset=None
        self.loading=True
        self.prop_labels={}
        outer=QVBoxLayout(self)
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(0)
        self.session=getattr(parent,"session",None)
        if self.session:
            self.dock=self.session.palette_dock
            outer.addWidget(self.canvas,1)
        else:
            self.dock=PaletteDock(self.canvas)
            outer.addWidget(self.dock,1)
        group=QButtonGroup(self)
        group.setExclusive(True)
        from fastcapture.app.shortcuts import DRAW
        self.tool_actions={}
        for keys in TOOL_GROUPS:
            first=keys[0]
            key=self.settings.value("draw/toolGroup/"+first,first)
            if key not in keys:key=first
            b=self.dock.button(TOOL_NAMES[key],icon(GLYPHS.get(key,key)))
            b.setProperty("family",first)
            b.setProperty("tool",key)
            b.setCheckable(True)
            group.addButton(b)
            b.clicked.connect(lambda checked=False,button=b:button.primary_action.trigger())
            menu=self.dock.menu(b) if len(keys)>1 else None
            for variant in keys:
                title=TOOL_NAMES[variant]
                act=QAction(icon(GLYPHS.get(variant,variant)),title,self)
                act.setShortcutContext(Qt.WidgetWithChildrenShortcut)
                act.triggered.connect(lambda checked=False,k=variant:self.choose(k))
                self.addAction(act)
                self.registry.bind(act,DRAW,title,DRAW_KEYS.get(variant,""))
                self.tool_actions[variant]=act
                self.buttons[variant]=b
                if menu is not None:
                    act.setCheckable(True)
                    act.setChecked(variant==key)
                    menu.addAction(act)
            b.primary_action=self.tool_actions[key]
            if menu is not None:
                b.setToolTip(tr(STYLE_GROUPS.get(first,TOOL_NAMES[key])+" · 点右上角切换工具"))
        if self.session:
            # Offer clone and caption beside their drawing counterparts, keeping each native action and dialog.
            for family,entries in self.session.editor.drawing_commands.items():
                button=self.buttons[family]
                for action in entries:
                    row=button.menu().addAction(action.icon(),action.text())
                    row.setCheckable(True)
                    def use_editor_command(checked=False,b=button,entry=row,cmd=action):
                        b.primary_action=cmd
                        b.setText(cmd.text())
                        b.setAccessibleName(tr(cmd.text()))
                        b.setToolTip(tr(cmd.text()+" · 点右上角切换工具"))
                        b.setIcon(cmd.icon())
                        for item in b.menu().actions():item.setChecked(item is entry)
                        cmd.trigger()
                    row.triggered.connect(use_editor_command)
        self.actions={}
        self.command_buttons=[]
        def command(title,key,glyph,callback):
            action=QAction(icon(glyph),title,self)
            action.setShortcutContext(Qt.WidgetWithChildrenShortcut)
            self.addAction(action)
            self.registry.bind(action,DRAW,title,key)
            if title=="保存绘图" and self.session and self.session.capture:
                action.setText("保存并关闭")
                action.triggered.connect(self.session.accept)
            else:
                def invoke():
                    if self.session and self.session.stack.currentWidget() is self.session.editor:
                        target=self.session.editor.page_commands.get(title)
                        if target is not None:
                            target.trigger()
                            return
                    self.run_command(callback)
                    bench=getattr(self.session,"workbench",None)
                    if bench and title in ("撤销","重做","放大","缩小","实际大小","适应窗口"):
                        bench.reset_to_move()
                action.triggered.connect(invoke)
            self.actions[title]=action
        for title,key,glyph,fn in [
            ("全选","Ctrl+A","region",self.canvas.select_all),
            ("复制整图","","copy",lambda:self.draw_output("复制整图")),
            ("保存绘图","Ctrl+S","save",lambda:self.draw_output("保存图像")),
            ("线条颜色…","","bucket",lambda:self.focus_property(True)),
            ("线宽…","","line",lambda:self.focus_property(False)),
            ("删除","Delete","cross",lambda:self.object_action("delete")),
            ("撤销","Ctrl+Z","undo",lambda:self.history(False)),("重做","Ctrl+Y","redo",lambda:self.history(True)),
            ("放大","+","zoom_in",lambda:self.canvas.zoom(1.25)),("实际大小","1","actual",lambda:self.canvas.zoom(1/self.canvas.zoom_factor())),
            ("缩小","-","zoom_out",lambda:self.canvas.zoom(.8)),("打印","Ctrl+P","print",self.print_drawing)]:
            command(title,key,glyph,fn)
        bottom=QHBoxLayout()
        footer=self.footer=QFrame()
        footer.setObjectName("fcProperties")
        footer.setLayout(bottom)
        if not self.session: outer.addWidget(footer)
        from fastcapture.ui.window_chrome import GRIP
        bottom.setContentsMargins(8,5,GRIP+2,5)
        bottom.setSpacing(10)
        left=QVBoxLayout()
        left.setSpacing(4)
        bottom.addLayout(left,1)
        title_row=QHBoxLayout()
        left.addLayout(title_row)
        self.tool_name=QLabel()
        self.tool_name.setObjectName("fcToolName")
        title_row.addWidget(self.tool_name)
        self.hint=QLabel()
        title_row.addWidget(self.hint,1)
        from fastcapture.ui.tool_buttons import PRIMARY_STYLE
        # Keep object actions one click away when a selection can use them.
        for title,key,glyph,fn in [
            ("剪切","Ctrl+X","cut",lambda:self.copy_selection(True)),("复制","Ctrl+C","copy",self.copy_selection),
            ("粘贴","Ctrl+V","paste",self.paste),("原位粘贴","Ctrl+Shift+V","paste",lambda:self.paste(True)),
            ("创建副本","Ctrl+D","copy",lambda:self.object_action("copy")),("上移一层","","next",lambda:self.object_action("up")),
            ("下移一层","","prev",lambda:self.object_action("down")),("适应窗口","","fit",self.canvas.fit)]:
            command(title,key,glyph,fn)
        for group_name,names in (
                ("剪贴板",("复制","剪切","粘贴","原位粘贴","创建副本","复制整图")),
                ("输出",("保存绘图","打印")),("历史记录",("撤销","重做")),
                ("显示比例",("放大","缩小","实际大小","适应窗口")),
                ("删除",("删除",))):
            items=[self.actions[name] for name in names]
            if self.session:items.extend(self.session.editor.palette_extras.get(group_name,()))
            button=self.dock.commands(group_name,items)
            self.command_buttons.append(button)
        self.variants=QHBoxLayout()
        # Keep the title and commit buttons still when a narrow editor scrolls its parameters.
        self.property_view=QScrollArea()
        self.property_view.setFrameShape(QFrame.NoFrame)
        self.property_view.setWidgetResizable(True)
        self.property_view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.property_view.setMinimumWidth(0)
        from PySide6.QtWidgets import QSizePolicy
        self.property_view.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        left.addWidget(self.property_view)
        body=QWidget()
        body.setObjectName('fcPropertyBody')
        self.property_view.setObjectName('fcPropertyScroll')
        left=QHBoxLayout(body) if self.session else QVBoxLayout(body)
        left.setContentsMargins(0,0,0,0)
        left.setSpacing(4)
        self.property_view.setWidget(body)
        left.addLayout(self.variants)
        self.symbol_buttons={}
        self.variants.addStretch()
        # Clipboard and Delete already dispatch by selection. Keep only region-specific operations here.
        region_actions=[]
        for name,title,glyph in (("裁剪","裁剪到选区","crop"),("填色","选区填色","bucket"),
                                 ("模糊","选区模糊","blur"),("聚光灯","选区聚光灯","spotlight")):
            action=QAction(icon(glyph),title,self)
            action.triggered.connect(lambda checked=False,n=name:self.run_command(lambda:self.region_action(n)))
            region_actions.append(action)
        self.region_actions=region_actions
        if self.session:
            region_actions=region_actions+self.session.editor.palette_extras["选区操作"]
        self.region_button=self.dock.commands("选区操作",region_actions)
        self.expansion=QWidget()
        expansion=QHBoxLayout(self.expansion)
        expansion.setContentsMargins(0,0,0,0)
        self.margins=[self.spin(expansion,label,0,4096,16," px") for label in ("左","上","右","下")]
        apply=QPushButton("扩展")
        apply.clicked.connect(self.expand_canvas)
        expansion.addWidget(apply)
        self.canvas_size_label=QLabel()
        expansion.addWidget(self.canvas_size_label)
        for v in self.margins:v.valueChanged.connect(lambda _:self.update_expand_size())
        left.addWidget(self.expansion)
        self.text_point=None
        self.text_index=-1
        self.text_changes={}
        self.content=InlineText(self)
        self.content.textChanged.connect(self.position_input)
        self.canvas.zoomed.connect(self.position_input)
        self.canvas.horizontalScrollBar().valueChanged.connect(self.position_input)
        self.canvas.verticalScrollBar().valueChanged.connect(self.position_input)
        self.type_controls=QWidget()
        type_row=QHBoxLayout(self.type_controls)
        type_row.setContentsMargins(0,0,0,0)
        self.font_choice=QFontComboBox()
        self.font_choice.setMaximumWidth(165)
        type_row.addWidget(self.font_choice)
        self.font_choice.currentFontChanged.connect(lambda font:self.text_value("font",font.family()))
        from fastcapture.ui.option_widgets import size_parameter_button
        from fastcapture.ui.icons import editor_icon
        self.font_flags={}
        for key,title in (("bold","粗体"),("italic","斜体"),("underline","下划线")):
            b=QPushButton({"bold":"B","italic":"I","underline":"U"}[key] if self.session else title)
            if self.session:
                size_parameter_button(b)
                b.setAccessibleName(tr(title))
                b.setToolTip(tr(title))
                font=b.font()
                font.setBold(key=="bold")
                font.setItalic(key=="italic")
                font.setUnderline(key=="underline")
                b.setFont(font)
            b.setCheckable(True)
            b.toggled.connect(lambda on,k=key:self.text_value(k,on))
            type_row.addWidget(b)
            self.font_flags[key]=b
        self.bend=self.spin(type_row,"弧度",-170,170,55,"°")
        self.bend.valueChanged.connect(lambda v:self.text_value("bend",v))
        type_row.addStretch()
        left.addWidget(self.type_controls)
        self.text_alignment="左对齐"
        self.align_buttons={}
        for value in ("左对齐","居中","右对齐","两端对齐"):
            b=QPushButton(value)
            if self.session:
                b.setText("")
                b.setIcon(editor_icon({"左对齐":"align_left","居中":"align_center","右对齐":"align_right","两端对齐":"align_justify"}[value]))
                b.setAccessibleName(tr(value))
                b.setToolTip(tr(value))
                size_parameter_button(b)
            b.setCheckable(True)
            b.clicked.connect(lambda checked=False,v=value:self.align_text(v))
            type_row.insertWidget(type_row.count()-1,b)
            self.align_buttons[value]=b
        self.step_format="1"
        self.format_buttons={}
        for value in ("1","A","a"):
            b=QPushButton(value)
            b.setCheckable(True)
            b.clicked.connect(lambda checked=False,v=value:self.change_step_format(v))
            self.variants.insertWidget(self.variants.count()-1,b)
            self.format_buttons[value]=b
        self.letter=QLineEdit()
        self.letter.setAccessibleName(tr("起始字母"))
        self.letter.setToolTip(tr("起始字母"))
        self.letter.setMaxLength(4)
        self.letter.setFixedWidth(55)
        self.variants.insertWidget(self.variants.count()-1,self.letter)
        self.letter.editingFinished.connect(self.set_start_letter)
        self.step_shape="圆形"
        self.step_buttons={}
        for value,glyph in (("圆形","ellipse"),("方形","rect")):
            b=QToolButton()
            b.setToolTip(tr(value))
            b.setIcon(icon(glyph))
            b.setCheckable(True)
            b.clicked.connect(lambda checked=False,v=value:self.change_step_shape(v))
            self.variants.insertWidget(self.variants.count()-1,b)
            self.step_buttons[value]=b
        props=QHBoxLayout()
        left.addLayout(props)
        self.stroke_button=QPushButton("线色")
        self.stroke_button.clicked.connect(lambda:self.pick_color(False))
        props.addWidget(self.stroke_button)
        self.text_colors={}
        for key,title in (("text_edge","描边色"),("text_bg","背景色")):
            button=QPushButton(title)
            button.clicked.connect(lambda checked=False,k=key:self.pick_text_color(k))
            props.addWidget(button)
            self.text_colors[key]=button
        from fastcapture.ui.option_widgets import parameter_toggle
        self.filled=parameter_toggle("填充","bucket",bool(self.session))
        self.filled.toggled.connect(lambda on:self.restyle(fill=self.fill_color if on else ""))
        props.addWidget(self.filled)
        self.fill_button=QPushButton("填色")
        self.fill_button.clicked.connect(lambda:self.pick_color(True))
        props.addWidget(self.fill_button)
        self.stroke_width=self.spin(props,"边框",0,200,4," px")
        self.radius=self.spin(props,"圆角",0,200,14," px")
        self.radius.valueChanged.connect(lambda v:self.restyle(radius=v))
        self.tolerance=self.spin(props,"容差",0,255,0,"")
        self.tolerance.valueChanged.connect(lambda _:self.save_style())
        self.reset_tolerance=QPushButton("重置容差")
        self.reset_tolerance.clicked.connect(lambda:self.tolerance.setValue(0))
        props.addWidget(self.reset_tolerance)
        self.transparent_fill=parameter_toggle("透明填充","mask",bool(self.session))
        self.transparent_fill.toggled.connect(lambda _:self.save_style())
        props.addWidget(self.transparent_fill)
        self.font_size=self.spin(props,"字号",5,500,24," px")
        self.detail=self.spin(props,"参数",1,99999,2,"")
        self.elbow_direction=parameter_toggle("先水平","elbow",bool(self.session))
        self.elbow_direction.toggled.connect(lambda on:self.restyle(horizontal_first=on))
        props.addWidget(self.elbow_direction)
        self.dash=parameter_toggle("虚线","line",bool(self.session))
        props.addWidget(self.dash)
        self.scheme_button=QPushButton("配色")
        self.scheme_button.clicked.connect(self.show_schemes)
        props.addWidget(self.scheme_button)
        self.opacity_label=QLabel(tr("不透明度"))
        props.addWidget(self.opacity_label)
        self.opacity_field=PropertySlider("不透明度",0,100,100,"%")
        self.opacity=self.opacity_field.slider
        if self.session:
            self.opacity.hide()
            self.opacity_field.field.setFixedWidth(self.fontMetrics().horizontalAdvance("100%")+36)
        props.addWidget(self.opacity_field)
        self.shadow=parameter_toggle("阴影","reflect",bool(self.session))
        props.addWidget(self.shadow)
        self.shadow_offset=self.spin(props,"偏移",1,24,3," px")
        self.shadow_offset.valueChanged.connect(lambda v:self.restyle(shadow_offset=v))
        self.reset_shadow=QPushButton("重置阴影")
        self.reset_shadow.clicked.connect(self.restore_shadow)
        props.addWidget(self.reset_shadow)
        if self.session:
            # Shared controls keep their order in one scrollable row below the title.
            self.property_grid=props
            left.removeItem(props)
            left.insertLayout(0,props)
            # Keep stroke, fill, text and shadow parameters together at stable positions.
            groups=(self.stroke_button,self.prop_labels[self.stroke_width],self.stroke_width,
                    self.filled,self.fill_button,self.prop_labels[self.radius],self.radius,
                    self.text_colors["text_edge"],self.text_colors["text_bg"],
                    self.prop_labels[self.font_size],self.font_size,self.opacity_label,self.opacity_field,
                    self.shadow,self.prop_labels[self.shadow_offset],self.shadow_offset,self.reset_shadow)
            for pos,widget in enumerate(groups):
                props.removeWidget(widget)
                props.insertWidget(pos,widget)
            props.setSpacing(3)
        else:
            # Align shared parameters by purpose. Explicit column widths keep a hidden fill or
            # shadow option from moving the width and opacity sliders when the tool changes.
            while props.count(): props.takeAt(0)
            left.removeItem(props)
            grid=QGridLayout()
            grid.setContentsMargins(0,0,0,0)
            grid.setHorizontalSpacing(0)
            grid.setVerticalSpacing(3)
            left.insertLayout(0,grid)
            grid.setColumnStretch(8,1)
            grid.addWidget(self.stroke_button,0,0)
            grid.addWidget(self.filled,0,1)
            grid.addWidget(self.fill_button,0,2)
            grid.addWidget(self.scheme_button,1,0)
            grid.addWidget(self.text_colors["text_edge"],1,1)
            grid.addWidget(self.text_colors["text_bg"],1,2)
            grid.addWidget(self.opacity_label,0,5)
            grid.addWidget(self.opacity_field,0,6)
            grid.addWidget(self.shadow,0,7)
            grid.addWidget(self.reset_shadow,1,7)
            for control,row,col in ((self.stroke_width,0,3),(self.radius,1,3),(self.tolerance,0,3),
                                    (self.font_size,1,3),(self.detail,1,5),(self.shadow_offset,2,5)):
                grid.addWidget(self.prop_labels[control],row,col)
                grid.addWidget(control,row,col+1)
            grid.addWidget(self.transparent_fill,1,1,1,2)
            grid.addWidget(self.reset_tolerance,1,3,1,2)
            grid.addWidget(self.elbow_direction,1,1)
            grid.addWidget(self.dash,1,2)
            widths=[70,68,64,52,140,80,148,78]
            for i in range(grid.count()):
                row,col,rs,cs=grid.getItemPosition(i)
                widget=grid.itemAt(i).widget()
                widget.ensurePolished()
                if cs==1: widths[col]=max(widths[col],widget.sizeHint().width())
                grid.setAlignment(widget,Qt.AlignLeft|Qt.AlignVCenter)
            for col,width in enumerate(widths):
                grid.setColumnMinimumWidth(col,width+8)
            self.property_grid=grid
        self.extra={}
        self.extra_strip=PropertyStrip(self)
        if self.session:
            # Put the same bound controls into the options row; a single horizontal scroll serves them all.
            left.addWidget(self.extra_strip.takeWidget())
            self.extra_strip.setParent(self)
            self.extra_strip.hide()
        else:
            left.addWidget(self.extra_strip)
        self.stroke_width.valueChanged.connect(self.set_width)
        self.font_size.valueChanged.connect(lambda v:self.restyle(font_size=v))
        self.slider_history=None
        self.style_timer=QTimer(self,singleShot=True,interval=16)
        self.style_timer.timeout.connect(self.render_appearance)
        self.opacity_timer=QTimer(self,singleShot=True,interval=32)
        self.opacity_timer.timeout.connect(self.preview_opacity)
        self.opacity_original=None
        self.opacity.adjustmentStarted.connect(self.start_opacity)
        self.opacity.adjustmentFinished.connect(self.finish_opacity)
        self.opacity_field.valueChanged.connect(self.change_opacity)
        self.dash.toggled.connect(lambda v:self.restyle(dashed=v))
        self.shadow.toggled.connect(self.change_shadow)
        self.detail.valueChanged.connect(self.change_detail)
        confirm=QHBoxLayout() if self.session else QVBoxLayout()
        bottom.addLayout(confirm)
        self.ok=QPushButton("保存并关闭" if self.session and self.session.capture else "确定")
        self.ok.clicked.connect(self.accept)
        self.ok.setStyleSheet(PRIMARY_STYLE)
        cancel=QPushButton("取消")
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        # Align the action column with the caption grid, reserving the existing resize grip at its right.
        gutter=bottom.contentsMargins().right()
        natural_width=max(cancel.sizeHint().width(),self.ok.sizeHint().width())+gutter
        footer_cell=41  # Footer actions retain their existing width independently of dialog captions.
        cells=max(2,(natural_width+footer_cell-1)//footer_cell)
        for button in (cancel,self.ok):
            button.setMinimumWidth(cells*footer_cell-gutter)
            confirm.addWidget(button)
        self.loading=False
        from fastcapture.editor.editor_layers import LayerPanel
        self.layers=self.dock.layers=LayerPanel(self)
        self.layers.orient(self.dock.edge in ("left","right"))
        self.dock.strip_row.addWidget(self.layers,1)
        self.dock.strip_row.setStretch(1,3)
        self.canvas.objectSelectionChanged.connect(self.refresh)
        self.canvas.display(image,self.marks,True)
        self.choose("move")
        self.refresh()

    def spin(self,row,label,low,high,value,suffix):
        caption=QLabel(label)
        row.addWidget(caption)
        spin=PropertySlider(label,low,high,value,suffix)
        if self.session:
            spin.slider.hide()
            spin.field.setFixedWidth(spin.field.fontMetrics().horizontalAdvance(str(max(abs(low),high))+suffix)+34+(6 if low<0 else 0))
        spin.slider.adjustmentStarted.connect(self.begin_slider)
        spin.slider.adjustmentFinished.connect(self.end_slider)
        row.addWidget(spin)
        self.prop_labels[spin]=caption
        return spin

    def current_kind(self):
        i=self.canvas.selected
        if self.canvas.tool=="move" and 0<=i<len(self.marks):
            return self.marks[i].get("source_tool",self.marks[i]["kind"])
        return self.canvas.tool

    def context_properties(self):
        kind=self.current_kind()
        shape=kind in SHAPE_TOOLS|{"region","crop"}
        text=kind in TEXT_TOOLS
        selected=self.canvas.selected>=0
        active=kind not in ("move","crop","expand","browse")
        for value,b in self.symbol_buttons.items():
            b.setVisible((kind=="pointer" and value in ("箭头","左击","右击")) or (kind=="emoji" and value not in ("箭头","左击","右击")))
            b.setChecked(value==self.symbol_choice.get(kind))
        self.region_button.setVisible(bool(self.session) or kind in ("crop","region") or not self.canvas_selection.isEmpty())
        for action in self.region_actions:action.setEnabled(not self.canvas_selection.isEmpty())
        self.expansion.setVisible(kind=="expand")
        self.update_expand_size()
        self.dock.reflow()
        self.type_controls.setVisible(text)
        lettering=kind in CALLOUTS|{"text","curvetext"}
        self.stroke_button.setText("边框色" if shape else "文字色" if lettering else {"eraser":"擦除色","crop":"选区填色","bucket":"填充色","expand":"画布底色","lens":"镜框色"}.get(kind,"线色"))
        for button in self.text_colors.values(): button.setVisible(lettering)
        self.elbow_direction.setVisible(kind=="elbow")
        for value,b in self.align_buttons.items():
            b.setVisible(kind in CALLOUTS|{"text"})
            b.setChecked(value==self.text_alignment)
        for value,b in self.format_buttons.items():
            b.setVisible(kind=="number")
            b.setChecked(value==self.step_format)
        letters=kind=="number" and self.step_format in ("A","a")
        self.letter.setVisible(letters)
        if letters and not self.letter.hasFocus():self.letter.setText(self.step_text(max(1,self.detail.value())))
        for value,b in self.step_buttons.items():
            b.hide()
            b.setChecked(value==self.step_shape)
        for control,visible in ((self.radius,kind in ("rect","rounded") and self.extra.get("geometry_style","默认")=="默认"),(self.tolerance,kind=="bucket")):
            control.setVisible(visible)
            self.prop_labels[control].setVisible(visible)
        self.scheme_button.setVisible(kind not in ("move","browse","crop","expand","blur","mosaic","stamp","bitmap","emoji","pointer"))
        self.transparent_fill.setVisible(kind=="bucket")
        self.bend.setVisible(kind=="curvetext")
        self.prop_labels[self.bend].setVisible(kind=="curvetext")
        is_line=kind=="elbow" or kind in LINE_SYMBOLS|{"pen","line","curve","arrow","doublearrow","polyline","dimension","marker"}
        if self.canvas.tool=="move" and selected:
            i=self.canvas.selected
            layer="选区" if "region_number" in self.marks[i] else TOOL_NAMES.get(kind,"图片")
            self.tool_name.setText(tr("第 {n}/{total} 层 · {layer}").format(n=i+1,total=len(self.marks),layer=tr(layer)))
        else:self.tool_name.setText(tr(TOOL_NAMES.get(self.preset,"选择")))
        for widget,visible in [(self.stroke_button,shape or text or is_line or kind in ("bucket","highlight","lens","expand","crop","eraser","fancy")),
                (self.filled,shape or kind in CALLOUTS),(self.fill_button,shape or kind in CALLOUTS),
                (self.stroke_width,shape or is_line or kind=="fancy" or kind in CALLOUTS|{"eraser","blur","mosaic","lens","number"}),
                (self.dash,False),(self.font_size,text),
                (self.detail,kind in ("arrow","doublearrow","dimension","number")),
                (self.shadow,kind in SHADOW or kind=="crop"),
                (self.opacity_label,active),(self.opacity_field,active)]:
            widget.setVisible(visible)
            if widget in self.prop_labels:
                self.prop_labels[widget].setVisible(visible)
        shadow_settings=not self.shadow.isHidden() and self.shadow.isChecked()
        self.reset_shadow.setVisible(shadow_settings)
        self.reset_tolerance.setVisible(kind=="bucket")
        self.extra_strip.sync(kind,self.extra,shadow_settings)
        self.shadow_offset.hide()
        self.prop_labels[self.shadow_offset].hide()
        self.prop_labels[self.stroke_width].setText("边框" if shape or kind=="number" else "强度" if kind in ("blur","mosaic") else "线宽")
        with QSignalBlocker(self.stroke_width):
            self.stroke_width.setMinimum(0 if shape or kind in CALLOUTS or kind=="lens" else 1)
        if kind in ("arrow","doublearrow","dimension","number","lens"):
            label,maximum={"number":("编号",99999),"lens":("放大倍数",10)}.get(kind,("箭头比例 %",300))
            self.prop_labels[self.detail].setText(label)
            self.detail.slider.setAccessibleName(tr(label))
            self.detail.field.setAccessibleName(tr(label))
            with QSignalBlocker(self.detail):
                self.detail.setRange(0 if kind=="number" and self.step_format=="1" else 1,maximum)
        if hasattr(self,"parameter_bar"):
            self.update_parameter_groups()
            return
        body=self.property_view.widget()
        body.layout().activate()
        # Do not resize/rebuild controls during value-only slider updates.
        show=bool(self.session) or kind not in ("move","browse")
        self.property_view.setVisible(show)
        if show:
            height=max(30,body.minimumSizeHint().height()+2) if self.session else body.minimumSizeHint().height()+self.property_view.horizontalScrollBar().sizeHint().height()
            if self.property_view.height()!=height: self.property_view.setFixedHeight(height)

    def update_parameter_groups(self):
        # Use the renderer's effective properties; a preset and its equivalent switch share one entry.
        from fastcapture.editor.parameter_bar import update_annotation_parameters
        update_annotation_parameters(self)

    @staticmethod
    def detail_value(mark):
        if mark["kind"]=="number":
            if "step_index" in mark: return mark["step_index"]
            return int(mark["text"]) if mark.get("text","").isdigit() and len(mark["text"])<6 else 1
        return mark.get("magnification",2) if mark["kind"]=="lens" else mark.get("head_scale",100)

    def change_detail(self,value):
        kind=self.current_kind()
        if kind=="number":
            if self.step_format!="1":self.letter.setText(self.step_text(max(1,value)))
            self.restyle(text=self.step_text(value),step_index=value)
        elif kind=="lens": self.restyle(magnification=value)
        else: self.restyle(head_scale=value)

    def start_opacity(self):
        self.begin_slider()
        i=self.canvas.selected
        if self.text_point is None and self.canvas.tool=="move" and 0<=i<len(self.marks):
            self.opacity_original=self.canvas.item.pixmap()
            # Cache the lower and upper layers so scrubbing repaints only the changing vector object.
            from fastcapture.documents.document import EFFECTS
            if all(m["kind"] not in EFFECTS and "selection_source" not in m and m.get("brush_effect","无")=="无" for m in self.marks[i:]):
                upper=self.marks[i+1:]
                if upper:
                    clear=QImage(self.base.size(),QImage.Format_ARGB32_Premultiplied)
                    clear.fill(Qt.transparent)
                    self.canvas.opacity_above=flatten(clear,upper)
                self.canvas.opacity_preview=self.opacity.value()
                self.canvas.item.setPixmap(QPixmap.fromImage(flatten(self.base,self.marks[:i])))

    def preview_opacity(self):
        i=self.canvas.selected
        if self.opacity_original is None or i<0: return
        if self.canvas.opacity_preview is not None:
            self.canvas.opacity_preview=self.opacity.value()
            self.canvas.viewport().update()
        else:
            preview=list(self.marks)
            preview[i]=dict(preview[i],opacity=self.opacity.value())
            self.canvas.item.setPixmap(QPixmap.fromImage(flatten(self.base,preview)))

    def finish_opacity(self):
        self.opacity_timer.stop()
        if self.opacity_original is not None: self.canvas.item.setPixmap(self.opacity_original)
        self.opacity_original=None
        self.canvas.opacity_preview=None
        self.canvas.opacity_above=None
        self.end_slider()
        self.restyle(opacity=self.opacity.value())
        self.canvas.viewport().update()

    def change_opacity(self,value):
        if self.opacity.isSliderDown() or self.opacity.pointer_down:
            if self.text_point is not None:
                self.position_input()
            elif self.canvas.opacity_preview is not None:
                self.canvas.opacity_preview=value
                self.canvas.viewport().update()
            elif self.opacity_original is not None and not self.opacity_timer.isActive():
                self.opacity_timer.start()
        else: self.restyle(opacity=value)

    def save_style(self):
        if not self.preset or self.preset=="move" or self.loading or self.slider_history is not None: return
        style=dict(color=self.canvas.color,fill=self.fill_color,filled=self.filled.isChecked(),width=self.stroke_width.value(),
                   font_size=self.font_size.value(),opacity=self.opacity.value(),shadow=self.shadow.isChecked(),
                   alignment=self.text_alignment,horizontal_first=self.elbow_direction.isChecked(),shadow_offset=self.shadow_offset.value(),
                   radius=self.radius.value(),tolerance=self.tolerance.value(),transparent=self.transparent_fill.isChecked(),step_shape=self.step_shape,step_format=self.step_format,
                   dashed=self.dash.isChecked(),detail=self.detail.value(),text=self.text_style,extra=self.extra)
        if self.preset=="number":style["badge_fit_text"]=True
        self.settings.setValue("draw/styles/"+self.preset,json.dumps(style))

    def load_style(self,preset):
        # Appearance belongs to the tool preset; selecting an existing object only inspects that object.
        self.loading=True
        try:
            try:
                v=json.loads(self.settings.value("draw/styles/"+preset,"{}"))
            except (ValueError,TypeError):
                v={}
            solid=preset in SOLID_TOOLS or preset=="blockarrow"
            self.extra={**defaults(SOLID_TOOLS.get(preset,preset)),**v.get("extra",{})}
            if SOLID_TOOLS.get(preset,preset)=="polygon":self.extra.pop("smooth_path",None)
            if "extra" not in v:
                if v.get("dashed"): self.extra["dash_style"]="虚线"
                if "shadow_offset" in v:self.extra.update(shadow_x=v["shadow_offset"],shadow_y=v["shadow_offset"],softness=0,darkness=38)
                if preset=="lens" and "detail" in v:
                    old=str(v["detail"]*100)+"%"
                    if old in ("150%","200%","250%"):self.extra["lens_percent"]=old
            self.context_properties()
            self.canvas.color=v.get("color","#ffffff" if preset=="expand" else "#ef543f")
            self.fill_color=v.get("fill","#ffe574")
            width=v.get("width",0 if solid or preset in SHAPE_TOOLS|{"crop"} else 4)
            if preset=="polygon" and not v.get("filled",False):
                # A hollow polygon with a zero-width border would disappear as soon as it closed.
                width=max(1,width)
            if preset=="number" and not v.get("badge_fit_text") and width==4:width=1
            self.stroke_width.setValue(width)
            self.canvas.width_px=max(1,self.stroke_width.value())
            self.radius.setValue(v.get("radius",14) if self.extra.get("round_rect") else 0)
            self.tolerance.setValue(v.get("tolerance",0))
            self.transparent_fill.setChecked(v.get("transparent",False))
            self.step_shape=v.get("step_shape","圆形")
            self.step_format=v.get("step_format","1")
            self.text_alignment=v.get("alignment","居中" if preset=="ovalcallout" else "左对齐")
            self.elbow_direction.setChecked(v.get("horizontal_first",False))
            self.shadow_offset.setValue(v.get("shadow_offset",3))
            size=v.get("font_size",24)
            if preset=="number" and not v.get("badge_fit_text"):
                size=BADGE_FONT_SIZES.get(self.extra.get("badge_size"),8)
            self.font_size.setValue(size)
            self.opacity.setValue(v.get("opacity",100))
            self.filled.setChecked(v.get("filled",solid))
            self.dash.setChecked(v.get("dashed",False))
            self.shadow.setChecked(v.get("shadow",False))
            self.text_style={"font":"Microsoft YaHei UI","bold":False,"italic":False,"underline":False,"bend":55,**v.get("text",{})}
            default=2 if preset=="lens" else 100
            if preset=="number":
                self.detail.setValue(1+max((self.detail_value(m) for m in self.marks if m["kind"]=="number"),default=0))
            else:
                self.detail.setValue(v.get("detail",default))
        finally:
            self.loading=False

    def choose(self,kind):
        # Keyboard shortcuts and palette clicks use the same viewport tool owner.
        bench=getattr(self.session,"workbench",None)
        if bench and bench.craft.tool:bench.end_tool()
        if self.session and getattr(self.session,"ink",None) is self:
            if self.session.stack.currentWidget() is not self:
                self.session.switch(1)
        if self.text_point is not None:
            self.apply_text()
        if kind=="stamp":
            path,_=QFileDialog.getOpenFileName(self,"选择图片图章","","图片 (*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tif *.tiff)")
            if not path:
                self.buttons[self.preset].setChecked(True)
                return
            try:
                self.stamp=flatten(*load_file(Path(path)))
            except Exception as ex:
                QMessageBox.warning(self,"读取图章失败",str(ex))
                self.buttons[self.preset].setChecked(True)
                return
        preset=kind
        kind=SOLID_TOOLS.get(preset,preset)
        self.canvas.multi.clear()
        self.preset=preset
        self.canvas.set_tool(kind)
        if bench:
            self.canvas.viewport().setCursor(bench.tool_cursor(GLYPHS.get(preset,preset)))
        button=self.buttons[preset]
        button.primary_action=self.tool_actions[preset]
        button.setChecked(True)
        button.setProperty("tool",preset)
        button.setText(TOOL_NAMES[preset])
        button.setAccessibleName(tr(TOOL_NAMES[preset]))
        button.setToolTip(tr(STYLE_GROUPS.get(button.property("family"),TOOL_NAMES[preset])+(" · 点右上角切换工具" if button.menu() else "")))
        button.setIcon(self.tool_actions[preset].icon())
        if button.menu():
            for action in button.menu().actions():action.setChecked(action==self.tool_actions[preset])
            self.settings.setValue("draw/toolGroup/"+button.property("family"),preset)
        # Clicking the pointer after drawing a marquee keeps the active contour draggable.
        if kind!="move":
            self.canvas.set_mask()
        elif self.canvas.region_layer is not None:
            self.canvas.selected=next((i for i,m in enumerate(self.marks) if m is self.canvas.region_layer),-1)
        self.load_style(preset)
        if bench and kind!="move" and bench.picker.pending_color:
            # The first annotation after desktop sampling inherits the chosen foreground.
            self.canvas.color=bench.picker.pending_color
            bench.picker.pending_color=None
            self.save_style()
        self.sync_font()
        self.canvas.setFocus()
        self.hint.setText(tr({"crop":"框选后可拖动轮廓或手柄；Ctrl＋拖动复制像素。","expand":"设置四边增加的像素数，点击扩展。","emoji":"选择表情后点击画布放置。","pointer":"选择指针样式后点击画布放置。","move":"拖动选区框或对象，右键拖动画布；Ctrl＋拖动复制选区。",
            "polygon":"依次单击顶点，点击起点、双击末点或按 Enter 闭合多边形。",
            "polyline":"逐点单击，双击或按 Enter 完成折线。",
            "curve":"依次单击起点、弧顶、终点。拖动控制点调整弧线。","curvetext":"单击放置曲线文字，在画布上方调整弯曲角度。",
            "bucket":"点击连通的同色区域填充。","stamp":"点击画布放置图章。","eraser":"按住并拖动，擦除区域将变为透明。",
            "number":"点击放置连续编号。","text":"单击画布定位，然后输入文字。","callout":"点击放置文字气泡。","ovalcallout":"点击放置椭圆文字气泡。",
            "brace":"从一角拖到对角，左右反向拖动可翻转花括号。","bracket":"从一角拖到对角，左右反向拖动可翻转方括号。"
        }.get(kind,"按住并拖动绘制。Ctrl＋滚轮缩放。")))
        self.sync_selection()

    def focus_property(self,color):
        if (self.stroke_button if color else self.stroke_width).isHidden():
            self.choose("pen")
        if color: self.pick_color(False)
        elif hasattr(self,"parameter_bar"):
            # The keyboard command must reveal the same field even if another group was open.
            cell=self.stroke_width.parentWidget()
            for index,(_,_,cells,_) in enumerate(self.parameter_bar.pages):
                if cell in cells:
                    self.parameter_bar.select_page(index)
                    break
            self.stroke_width.field.setFocus()
            self.stroke_width.field.selectAll()
        else: self.stroke_width.slider.setFocus()

    def run_command(self,callback):
        if self.session: self.session.switch(1)
        self.finish_pending()
        callback()

    def begin_slider(self):
        self.slider_history=self.marks

    def end_slider(self):
        self.slider_history=None
        if self.style_timer.isActive():
            self.style_timer.stop()
            self.render_appearance()
        self.save_style()

    def render_appearance(self):
        # A style edit changes pixels inside the existing scene. Keep selection, zoom and the footer intact.
        self.canvas.item.setPixmap(QPixmap.fromImage(flatten(self.base,self.marks)))
        self.canvas.viewport().update()

    def begin_text(self,point,index=-1):
        self.text_point=point
        self.text_index=index
        self.text_changes={}
        if index>=0:
            # Hide only the original object while its replacement text is being edited.
            others=self.marks[:index]+self.marks[index+1:]
            self.canvas.item.setPixmap(QPixmap.fromImage(flatten(self.base,others)))
        self.content.setPlainText(self.marks[index]["text"] if index>=0 else "")
        self.position_input()
        self.content.show()
        self.content.raise_()
        self.content.setFocus()
        self.placement_hint=self.hint.text()
        self.hint.setText(tr("Enter 换行 · Ctrl+Enter 或点击画布完成 · Esc 取消"))

    def bubble_preview(self):
        if self.text_point is None:return None
        if self.text_index>=0:
            mark=dict(self.marks[self.text_index],**self.text_changes)
        else:
            mark=self.canvas.new_mark(self.text_point)
        if mark["kind"] not in CALLOUTS:return None
        mark["text"]=self.content.toPlainText() or "　　"
        return mark

    def position_input(self,*_):
        if self.text_point is None: return
        from PySide6.QtGui import QFontMetrics,QPalette
        view=self.canvas
        entry=self.content
        font=font_for(dict(self.text_style,width=1,font_size=self.font_size.value()))
        font.setPixelSize(max(1,round(font.pixelSize()*view.zoom_factor())))
        if entry.font()!=font: entry.setFont(font)
        align={"居中":Qt.AlignHCenter,"右对齐":Qt.AlignRight}.get(self.text_alignment,Qt.AlignLeft)
        option=entry.document().defaultTextOption()
        if option.alignment()!=align:
            option.setAlignment(align)
            entry.document().setDefaultTextOption(option)
        color=QColor(view.color)
        color.setAlphaF(self.opacity.value()/100)
        palette=entry.palette()
        palette.setColor(QPalette.Text,color)
        entry.setPalette(palette)
        # Extra selections style the live input without editing its undo buffer or interrupting IME.
        fmt=QTextEdit.ExtraSelection()
        fmt.cursor=entry.textCursor()
        fmt.cursor.select(QTextCursor.Document)
        if bg:=self.text_style.get("text_bg"): fmt.format.setBackground(QColor(bg))
        if edge:=self.text_style.get("text_edge"):
            fmt.format.setTextOutline(QPen(QColor(edge),max(1,font.pixelSize()/14)))
        entry.setExtraSelections([fmt] if bg or edge else [])
        pos=view.mapFromScene(QPointF(*self.text_point))
        preview=self.bubble_preview()
        if preview:
            body=mark_bounds(preview).adjusted(0,0,0,-14)
            inset=QPointF(8,6) if preview["kind"]=="callout" else QPointF(body.width()*.15,body.height()*.15)
            pos=view.mapFromScene(body.topLeft()+inset)
            view.viewport().update()
        metrics=QFontMetrics(font)
        lines=entry.toPlainText().split("\n")
        width=max(64,max(map(metrics.horizontalAdvance,lines))+12)
        height=max(metrics.height(),metrics.lineSpacing()*len(lines))+6
        entry.setGeometry(pos.x(),pos.y(),max(8,min(width,view.viewport().width()-pos.x())),
                          max(8,min(height,view.viewport().height()-pos.y())))

    def end_text(self,commit):
        point,index=self.text_point,self.text_index
        if point is None: return
        value=self.content.toPlainText()
        self.text_point=None
        self.text_index=-1
        bench=getattr(self.session,"workbench",None)
        if bench:bench.sync_text_draft()
        self.content.hide()
        self.hint.setText(self.placement_hint)
        if index>=0:
            self.canvas.item.setPixmap(QPixmap.fromImage(flatten(self.base,self.marks)))
            if commit:
                marks=list(self.marks)
                marks[index]=dict(marks[index],**self.text_changes)
                marks[index]["text"]=value
                if value: self.change(marks,index)
                else:
                    marks.pop(index)
                    self.change(marks)
            self.sync_selection()
        elif commit and value:
            mark=self.canvas.new_mark(point,value)
            if self.session and mark["kind"] in ("text","curvetext"):
                # Text remains independently editable even with an empty raster layer selected.
                self.session.workbench.blank=None
                self.change(self.marks+[mark],len(self.marks))
            else:self.commit_gesture(self.marks+[mark])
        self.canvas.viewport().update()
        self.canvas.setFocus()

    def apply_text(self):
        self.end_text(True)

    def text_value(self,key,value):
        if not self.loading:
            self.text_style[key]=value
            self.restyle(**{key:value})

    def sync_font(self):
        with QSignalBlocker(self.font_choice):
            self.font_choice.setCurrentFont(QFont(self.text_style["font"]))
        for key,b in self.font_flags.items():
            with QSignalBlocker(b): b.setChecked(self.text_style[key])
        with QSignalBlocker(self.bend): self.bend.setValue(self.text_style["bend"])

    def align_text(self,value):
        self.text_alignment=value
        self.restyle(alignment=value)
        self.refresh()

    def change_shadow(self,on):
        self.restyle(shadow=on,shadow_offset=self.shadow_offset.value())
        self.context_properties()

    def step_text(self,index):
        if self.step_format=="1": return str(index)
        letters=""
        while index:
            index,letter=divmod(index-1,26)
            letters=chr(ord(self.step_format)+letter)+letters
        return letters

    def set_start_letter(self):
        if self.current_kind()!="number" or self.step_format=="1":return
        value=0
        for ch in self.letter.text().upper():
            if not "A"<=ch<="Z":break
            value=value*26+ord(ch)-ord("A")+1
        else:
            if value:self.detail.setValue(min(99999,value))
        self.letter.setText(self.step_text(max(1,self.detail.value())))

    def change_step_format(self,value):
        self.step_format=value
        self.restyle(step_format=value,text=self.step_text(self.detail.value()),step_index=self.detail.value())
        self.refresh()

    def change_step_shape(self,value):
        self.step_shape=value
        self.restyle(step_shape=value)
        self.refresh()

    def choose_symbol(self,value):
        self.symbol_choice[self.canvas.tool]=value
        self.refresh()

    def symbol_image(self,kind=None):
        kind=kind or self.canvas.tool
        size={"小":32,"中":48,"大":72}.get(self.extra.get("symbol_size"),48)
        image=QImage(size,size,QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        with QPainter(image) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.scale(size/48,size/48)
            value=self.extra.get("symbol","🙂") if kind=="emoji" else self.extra.get("cursor","箭头")
            if kind=="emoji":
                f=QFont("Segoe UI Emoji")
                f.setPixelSize(36)
                p.setFont(f)
                p.drawText(QRect(0,0,48,48),Qt.AlignCenter,value)
            else:
                click=self.extra.get("click","无")
                if self.extra.get("cursor_hl") or click!="无" or value in ("左击","右击"):
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor("#ffc23b" if value=="左击" or click=="左键" else "#52a9ee"))
                    p.drawEllipse(0,0,28,28)
                if value not in ("箭头","左击","右击"):
                    glyphs=("↖","☞","Ⅰ","✚","↖","↖","⌛","↕","↔","⤡","⤢","✥","ℹ","?","⛔","✓","✕","💡","☺")
                    f=QFont("Segoe UI Symbol");f.setPixelSize(34);p.setFont(f);p.setPen(QColor("#273e39"))
                    p.drawText(QRect(0,0,48,48),Qt.AlignCenter,glyphs[POINTERS.index(value)])
                    return image
                path=QPainterPath(QPointF(8,8))
                for x,y in ((10,38),(17,30),(23,42),(29,39),(23,28),(34,27)):
                    path.lineTo(x,y)
                path.closeSubpath()
                p.setPen(QPen(Qt.black,2))
                p.setBrush(Qt.white)
                p.drawPath(path)
        return image

    def sync_mask(self):
        self.canvas_selection=self.canvas.mask.boundingRect().toAlignedRect()
        if hasattr(self,"ok"): self.refresh()

    def add_region_layer(self):
        from fastcapture.editor.drawing_layers import selection_layer
        layer=selection_layer(self.marks,self.canvas.mask)
        if layer is not None:
            if self.canvas.tool=="crop":
                layer.update(color=self.canvas.color,width=max(1,self.stroke_width.value()),
                             no_outline=self.stroke_width.value()==0,shadow=self.shadow.isChecked(),
                             fill=self.fill_color if self.filled.isChecked() else "")
                layer.update({k:v for k,v in self.extra.items() if k in defaults("region")})
            self.change(self.marks+[layer],len(self.marks))
            self.canvas.region_layer=layer
            self.choose("move")

    def transform_mask(self,path,t,copy):
        from fastcapture.editor.drawing_layers import transform_layer
        result=transform_layer(self.canvas,self.base,self.marks,path,t,copy)
        if result:
            image,marks,index,mask=result
            self.change(marks,index,base=image)
            if copy:
                self.canvas.set_mask()
                self.choose("move")
                self.canvas.selected=index
            else:
                self.canvas.set_mask(mask)
                self.canvas.region_layer=marks[index]
            self.sync_selection()
        else: self.hint.setText("画布过大，请减小范围。")

    def resize_frame(self,_,box):
        if box.width()*box.height()>max(64000000,self.base.width()*self.base.height()):
            self.hint.setText("画布过大，请减小范围。")
            return
        image,marks=crop_document(self.base,self.marks,box)
        if not image.isNull(): self.change(marks,base=image)

    def region_action(self,title):
        from fastcapture.editor.edit_clipboard import write_pixels
        from fastcapture.editor.selection import rectangle
        from fastcapture.editor.image_effects import spotlight
        box=self.canvas_selection
        if title=="粘贴选区":
            self.paste()
            return
        if box.isEmpty(): return
        # A contour already has its own editable fill. Repainting it must keep one layer.
        region=self.canvas.region_layer
        if title=="填色" and region is not None and region["kind"]=="region":
            i=next((i for i,m in enumerate(self.marks) if m is region),-1)
            if i>=0:
                layers=list(self.marks)
                layers[i]=dict(region,fill=self.canvas.color)
                self.change(layers,i,appearance=True)
                self.sync_selection()
                return
        if title=="裁剪":
            base,marks=crop_document(self.base,self.marks,box)
            self.change(marks,base=base)
            self.canvas_selection=QRect()
        elif title=="聚光灯":
            from fastcapture.editor.edit_dialogs import Parameters,number
            from fastcapture.editor.editor_commands import EditorCommands,flag
            fields=[number("darkness","背景变暗 %",45,0,100),flag("gray","灰度背景",False),
                    number("blur","背景模糊",0,0,100),number("feather","边缘羽化",0,0,100)]
            bench=getattr(self.session,"workbench",None)
            dlg=self.session.editor.commands.effect_parameters(title,fields) if bench else Parameters(self,title,fields)
            dlg.restore_preset(title)
            mask=QPainterPath(self.canvas.mask)
            values=EditorCommands.preview_surface(dlg,lambda image,v:spotlight(image,mask,v),
                self.canvas,flatten(self.base,self.marks),self,lambda image:self.change([],base=image))
            if values is not None:Parameters.save_preset(title,values)
        else:
            from fastcapture.editor.selection import extract
            from fastcapture.editor.image_effects import blur
            mask=self.canvas.mask
            source=flatten(self.base,self.marks)
            piece=extract(source,mask)
            if title in ("复制选区","剪切选区"):
                if not write_pixels(piece,box.topLeft()) or title=="复制选区": return
            patch=QImage(box.size(),QImage.Format_ARGB32_Premultiplied)
            patch.fill(Qt.transparent)
            with QPainter(patch) as p:
                p.setRenderHint(QPainter.Antialiasing)
                p.translate(-box.topLeft());p.setClipPath(mask)
                if title=="模糊":
                    strength=int(self.extra.get("strength","50%")[:-1])//4
                    p.drawImage(box.topLeft(),blur(source.copy(box),max(1,strength),self.extra.get("region_mode")=="马赛克"))
                else: p.fillPath(mask,QColor(self.canvas.color) if title=="填色" else Qt.white)
            if title in ("填色","模糊"):
                from fastcapture.editor.drawing_layers import apply_region_pixels
                layers,active=apply_region_pixels(self.canvas,self.marks,patch,box)
                self.change(layers)
                self.canvas.region_layer=active
            else:
                mark=bitmap_mark(patch,box.x(),box.y())
                mark["kind"]="cutmask"
                self.change(self.marks+[mark])
        self.refresh()

    def expansion_margins(self):
        if self.extra.get("expand_mode")!="宽高与锚点":return tuple(v.value() for v in self.margins)
        w,h=self.extra["expand_w"],self.extra["expand_h"]
        anchor=self.extra["anchor"]
        left=0 if "左" in anchor else w if "右" in anchor else w//2
        top=0 if "上" in anchor else h if "下" in anchor else h//2
        return left,top,w-left,h-top

    def update_expand_size(self):
        if self.current_kind()!="expand":return
        l,t,r,b=self.expansion_margins()
        extra=2*self.extra.get("edge_border",1)+self.extra.get("edge_depth",5)+(4*self.extra.get("edge_soft",3) if self.extra.get("edge_depth",5) else 0) if self.extra.get("edge_first") else 0
        self.canvas_size_label.setText(f"{self.base.width()+l+r+extra} × {self.base.height()+t+b+extra} px")
        for v in self.margins:
            v.setVisible(self.extra.get("expand_mode")!="宽高与锚点")
            self.prop_labels[v].setVisible(not v.isHidden())

    def expand_canvas(self):
        l,t,r,b=self.expansion_margins()
        edge=self.extra.get("edge_first")
        if not any((l,t,r,b,edge)): return
        source=self.base
        marks=self.marks
        extra=2*self.extra["edge_border"]+self.extra["edge_depth"]+(4*self.extra["edge_soft"] if self.extra["edge_depth"] else 0) if edge else 0
        if (source.width()+l+r+extra)*(source.height()+t+b+extra)>64000000:
            self.hint.setText("画布过大，请减小扩展值。")
            return
        if edge:
            import fastcapture.editor.image_effects as fx
            opt={k:self.extra["edge_"+k] for k in ("border","depth","soft","tear","fade","top","right","bottom","left")}
            opt.update(background=self.canvas.color,border_color=self.extra["edge_color"],darkness=self.extra["edge_dark"])
            try:
                source=fx.edge(flatten(source,marks),opt)
            except (OSError,ValueError,RuntimeError) as ex:
                self.hint.setText("无法应用画布边缘效果："+str(ex))
                return
            marks=[]
        base=QImage(source.width()+l+r,source.height()+t+b,QImage.Format_ARGB32_Premultiplied)
        base.fill(QColor(self.canvas.color))
        with QPainter(base) as p:p.drawImage(l,t,source)
        marks=[dict(m,points=[[x+l,y+t] for x,y in m["points"]]) for m in marks]
        self.change(marks,base=base)

    def draw_output(self,kind):
        from fastcapture.editor.draw_commands import output
        output(self,kind)

    def print_drawing(self):
        from PySide6.QtPrintSupport import QPrinter
        from fastcapture.ui.print_dialog import PrintDialog
        from fastcapture.editor.editor import paint_pages
        printer=QPrinter(QPrinter.HighResolution)
        if PrintDialog(printer,self).exec():
            try: paint_pages(printer,[flatten(self.base,self.marks)])
            except OSError as ex: QMessageBox.warning(self,tr("打印失败"),str(ex))

    def set_width(self,value):
        self.canvas.width_px=max(1,value)
        self.restyle(width=max(1,value),no_outline=value==0)

    def restore_shadow(self):
        # Restore the complete shadow in one undo step, including offsets on both axes.
        values=dict(shadow_x=2,shadow_y=2,softness=3,darkness=80)
        self.extra.update(values)
        self.restyle(**values)
        self.refresh()

    def pick_text_color(self,key):
        initial=QColor(self.text_style.get(key) or "transparent")
        color=QColorDialog.getColor(initial,self,self.text_colors[key].text(),QColorDialog.ShowAlphaChannel)
        if color.isValid():
            self.text_value(key,color.name(QColor.HexArgb) if color.alpha() else "")
            self.refresh()

    def show_schemes(self):
        from fastcapture.editor.draw_commands import color_schemes
        color_schemes(self)

    def pick_color(self,fill):
        value=QColorDialog.getColor(QColor(self.fill_color if fill else self.canvas.color),self,"选择颜色",QColorDialog.DontUseNativeDialog)
        if not value.isValid():
            return
        if fill:
            self.fill_color=value.name()
            with QSignalBlocker(self.filled):
                self.filled.setChecked(True)
            self.restyle(fill=self.fill_color)
        else:
            self.canvas.color=value.name()
            self.restyle(color=value.name())
        self.refresh()

    def commit_gesture(self,marks):
        if self.canvas.tool=="move":
            index=self.canvas.selected
            candidate=marks[index] if 0<=index<len(marks) and len(marks)==len(self.marks) else None
            if candidate and candidate!=self.marks[index]:
                frame=expanded_frame(self.base,candidate)
                if frame!=self.base.rect():
                    if frame.width()*frame.height()>max(64000000,self.base.width()*self.base.height()):
                        self.hint.setText("画布过大，请减小范围。")
                        return
                    base,shifted=crop_document(self.base,marks,frame)
                    if not base.isNull(): self.change(shifted,index,base)
                    return
            self.change(marks,index)
        else:
            # Finish a single drawing gesture with the pointer and the new object selected.
            bench=getattr(self.session,"workbench",None)
            target=len(marks)-1
            if bench and bench.blank is not None and len(marks)==len(self.marks)+1:
                idx=next((i for i,m in enumerate(self.marks) if m is bench.blank),None)
                if idx is not None:
                    target=idx
                    drawn=marks[-1]
                    marks=list(self.marks)
                    marks[idx]=dict(drawn,opacity=bench.blank.get("opacity",drawn.get("opacity",100)),
                                    fill_opacity=bench.blank.get("fill_opacity",100))
                bench.blank=None
            if not bench:
                if self.preset=="number":self.detail.setValue(min(99999,marks[target]["step_index"]+1))
                self.choose("move")
            self.change(marks,target)
            if bench:
                if self.canvas.tool in ("rect","rounded","ellipse","polygon","star","curve"):
                    # Hand the finished geometry to the same Move handles used for existing layers.
                    bench.reset_to_move()
                    self.canvas.selected=target
                    self.sync_selection()
                    self.canvas.viewport().update()
                    return
                # Keep creation parameters independent of the last object, including its serial.
                if self.preset=="number":
                    with QSignalBlocker(self.detail):self.detail.setValue(marks[target]["step_index"]+1)
                    self.save_style()
                self.refresh()
            else:self.sync_selection()

    def change(self,marks,selected=-1,base=None,appearance=False):
        if base is None and marks==self.marks:
            # Exact duplicates can trade stack positions while their serialized values still match.
            before=tuple(map(id,self.marks))
            after=tuple(map(id,marks))
            if before==after or set(before)!=set(after):
                return
        # A continuous slider drag is one undoable adjustment.
        if self.slider_history is None or self.marks is self.slider_history:
            self.undo.append(self.history_state())
        if base is not None: self.base=base
        self.redo.clear()
        if appearance:
            if self.canvas.region_layer is self.marks[selected]:
                self.canvas.region_layer=marks[selected]
            self.marks=self.canvas.marks=marks
            if self.slider_history is None:
                self.render_appearance()
            elif not self.style_timer.isActive():
                self.style_timer.start()
            self.update_actions()
        else:
            self.set_marks(marks,selected)
        self.publish_capture()

    def publish_capture(self):
        bench=getattr(self.session,"workbench",None)
        if bench and (link:=bench.documents[bench.tab_index].get("link")):
            link.publish(self.base,self.marks)
            link.viewer.status()

    def set_marks(self,marks,selected=-1):
        self.style_timer.stop()
        self.canvas.multi.clear()
        self.marks=marks
        self.canvas.display(self.base,marks)
        if selected<0 and self.canvas.region_layer is not None:
            selected=next((i for i,m in enumerate(marks) if m is self.canvas.region_layer),-1)
        self.canvas.selected=selected
        self.refresh()

    def history_state(self):
        # Pair pixels with the exact selection, including feathered native coverage.
        bench=getattr(self.session,"workbench",None)
        craft=bench.craft if bench else None
        return (self.base,self.marks,QPainterPath(self.canvas.mask),
                craft.soft_mask if craft and craft.soft_outline==self.canvas.mask else None)

    def history(self,redo):
        source,dest=(self.redo,self.undo) if redo else (self.undo,self.redo)
        if source:
            dest.append(self.history_state())
            self.base,marks,mask,coverage=source.pop()
            bench=getattr(self.session,"workbench",None)
            if bench:
                bench.craft.cancel_selection()
                bench.craft.soft_mask=coverage
                bench.craft.soft_outline=QPainterPath(mask)
            self.canvas.vertices=[]
            self.canvas.set_mask()
            self.set_marks(marks)
            self.canvas.set_mask(mask)
            self.publish_capture()

    def update_actions(self):
        if self.session and hasattr(self.session,"workbench"):
            self.session.workbench.sync()
        if hasattr(self,"layers"):
            self.layers.sync()
        self.actions["撤销"].setEnabled(bool(self.undo))
        self.actions["重做"].setEnabled(bool(self.redo))
        for name in ("剪切","创建副本","上移一层","下移一层","删除"):
            self.actions[name].setEnabled(self.canvas.selected>=0 or (name in ("剪切","删除") and not self.canvas_selection.isEmpty()))
        # Shared menus reflect the visible canvas before dispatching to the adjustment page.
        if self.session and getattr(self.session,"ink",None) is self and self.session.stack.currentWidget() is self:
            editor=self.session.editor
            for action,stack in zip(editor.history_buttons,(self.undo,self.redo)):
                action.setEnabled(bool(stack))
            active=not self.canvas_selection.isEmpty()
            editor.commands.clip_actions[0].setEnabled(active or self.canvas.selected>=0)
            for action in editor.commands.dependent:action.setEnabled(active)
    def refresh(self):
        self.context_properties()
        self.update_actions()
        colors=[(self.stroke_button,self.canvas.color),(self.fill_button,self.fill_color)]
        colors.extend((b,self.text_style.get(key) or "transparent") for key,b in self.text_colors.items())
        for button,color in colors:
            button.setIcon(color_swatch(color))

    def sync_selection(self):
        i=self.canvas.selected
        if i>=0:
            m=self.marks[i]
            self.loading=True
            self.extra=defaults(m.get("source_tool",m["kind"]))
            for key in self.extra:
                if key in m: self.extra[key]=m[key]
            if m["kind"]=="number" and "badge" not in m:
                self.extra["badge"]=m.get("step_shape","圆形")
            if "dash_style" in self.extra and m.get("dashed") and "dash_style" not in m: self.extra["dash_style"]="虚线"
            self.context_properties()
            self.text_style.update({k:m.get(k,default) for k,default in (("font","Microsoft YaHei UI"),("bold",False),("italic",False),("underline",False),("bend",55),("text_edge",""),("text_bg",""))})
            self.sync_font()
            self.step_shape=m.get("step_shape","圆形")
            self.step_format=m.get("step_format","1")
            self.text_alignment=m.get("alignment","居中" if m["kind"]=="ovalcallout" else "左对齐")
            self.elbow_direction.setChecked(m.get("horizontal_first",False))
            self.shadow_offset.setValue(m.get("shadow_offset",3))
            self.radius.setValue(m.get("radius",14) if m.get("round_rect",m["kind"]=="rounded") else 0)
            self.canvas.color=m["color"]
            self.canvas.width_px=m["width"]
            self.fill_color=m.get("fill") or self.fill_color
            for widget,value in ((self.stroke_width,0 if m.get("no_outline") else m["width"]),(self.opacity_field,m.get("opacity",100)),
                                 (self.font_size,m.get("font_size",max(16,m["width"]*6)))):
                with QSignalBlocker(widget):
                    widget.setValue(value)
            for widget,val in ((self.filled,bool(m.get("fill"))),(self.dash,m.get("dashed",False)),(self.shadow,m.get("shadow",False))):
                with QSignalBlocker(widget):
                    widget.setChecked(val)
            if m["kind"] in ("arrow","doublearrow","dimension","lens","number"):
                v=self.detail_value(m)
                with QSignalBlocker(self.detail):
                    self.detail.setValue(v)
            self.loading=False
        self.refresh()

    def restyle(self,**values):
        if self.loading: return
        if "radius" in values:
            # The radius alone now controls square and rounded corners on both rectangle tools.
            self.extra["round_rect"]=values["round_rect"]=values["radius"]>0
        self.save_style()
        if self.text_point is not None:
            self.text_changes.update(values)
            self.position_input()
            return
        i=self.canvas.selected
        # A block arrow keeps its drawing tool active while its head and shaft can still be adjusted.
        last_arrow=(self.canvas.tool=="blockarrow" and i>=0 and self.marks[i]["kind"]=="blockarrow")
        if i>=0 and (self.canvas.tool=="move" or last_arrow):
            marks=self.marks.copy()
            marks[i]=dict(marks[i],**values)
            kind=marks[i].get("source_tool")
            if kind in ("emoji","pointer") and values.keys() & {"symbol","symbol_size","cursor","click","cursor_hl"}:
                art=self.symbol_image(kind)
                points=marks[i]["points"]
                if "symbol_size" in values:
                    x,y=points[0];points=[points[0],[x+art.width(),y+art.height()]]
                marks[i].update(png=base64.b64encode(png(art)).decode("ascii"),points=points)
            self.change(marks,i,appearance=True)

    def copy_selection(self,cut=False):
        if not self.canvas_selection.isEmpty():
            self.region_action("剪切选区" if cut else "复制选区")
            return
        i=self.canvas.selected
        if 0<=i<len(self.marks):
            if not write_object(self.marks[i],flatten(self.base,self.marks[:i])):
                self.hint.setText(tr("无法写入剪贴板，请重试。"))
            elif cut:
                self.object_action("delete")
        elif not cut:
            from fastcapture.editor.edit_clipboard import write_pixels
            write_pixels(flatten(self.base,self.marks))

    def paste(self,in_place=False):
        # Paste an editable object when available, otherwise create a movable bitmap.
        target=self.canvas_selection.topLeft() if not self.canvas_selection.isEmpty() else None
        mark=paste_mark(target,in_place)
        if mark is not None:
            self.canvas.set_mask()
            self.choose("move")
            self.change(self.marks+[mark],len(self.marks))

    def object_action(self,op):
        if op=="delete" and not self.canvas_selection.isEmpty():
            self.region_action("清除")
            return
        i=self.canvas.selected
        if i<0:
            return
        marks=self.marks.copy()
        m=marks.pop(i)
        if op=="copy":
            marks.insert(i,m)
            i+=1
            marks.insert(i,dict(m,points=[[x+8,y+8] for x,y in m["points"]]))
        elif op=="delete":
            i=-1
        else:
            i=max(0,min(len(marks),i+(1 if op=="up" else -1)))
            marks.insert(i,m)
        self.change(marks,i)

    def finish_pending(self):
        # Switching edit tools commits the current text/path to the staged document.
        if self.text_point is not None:
            self.apply_text()
        if self.canvas.vertices and self.canvas.tool in ("polyline","polygon","curve"):
            self.canvas.finish_path()

    def keyPressEvent(self,event):
        # Footer controls may hold focus while an inline annotation is still pending.
        if self.text_point is not None and event.key()==Qt.Key_Escape:
            self.end_text(False)
        elif self.text_point is not None and event.key() in (Qt.Key_Return,Qt.Key_Enter) and event.modifiers() & Qt.ControlModifier:
            self.apply_text()
        else:
            super().keyPressEvent(event)

    def accept(self):
        if self.session and self.session.capture:
            self.session.accept()
            return
        self.finish_pending()
        super().accept()

