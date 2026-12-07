"""FastCapture's one-row tool options and viewport gestures for the in-process PhotoCraft tools."""
from fastcapture.ui.i18n import tr
from concurrent.futures import ThreadPoolExecutor
from math import atan2, degrees
from PySide6.QtCore import QObject,QEvent,Qt,QPointF,QRectF,Signal
from PySide6.QtGui import QCursor,QPixmap,QColor,QPen,QPainter,QPainterPath,QPainterPathStroker,QBrush,QImage,QTransform
from PySide6.QtWidgets import (QMessageBox,QWidget,QHBoxLayout,QLabel,QSpinBox,QComboBox,QCheckBox,QGraphicsPathItem)
from fastcapture.ui.option_widgets import parameter_choices,parameter_toggle
import fastcapture.editor.craft_pixels as craft_pixels
from fastcapture.documents.document import flatten,crop_document,mark_bounds
from fastcapture.editor.drawing import bitmap_mark

MARQUEES=("RectMarquee","EllipseMarquee","SingleRowMarquee","SingleColumnMarquee")

def rotation_delta(center,start,end):
    # Keep browser and workbench rotation gestures on the same viewport-centered pivot.
    a,b=start-center,end-center
    return degrees(atan2(b.y(),b.x())-atan2(a.y(),a.x()))
LASSOS=("Lasso","PolygonLasso","MagneticLasso")
SMART=("MagicWand","QuickSelection","ObjectSelection")
EFFECTS=("Blur","Sharpen","Dodge","Burn","Sponge")
SELECTION=MARQUEES+LASSOS+SMART
BRUSH=("Pencil","Eraser","CloneStamp","PatternStamp","Smudge")+EFFECTS

def transparent(size):
    image=QImage(size,QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    return image

def line(points):
    path=QPainterPath(points[0])
    for point in points[1:]:path.lineTo(point)
    return path

def footprint(points,width):
    if len(points)==1 or all(p==points[0] for p in points):
        path=QPainterPath()
        path.addEllipse(points[0],width/2,width/2)
        return path
    stroker=QPainterPathStroker()
    stroker.setWidth(width)
    stroker.setCapStyle(Qt.RoundCap)
    stroker.setJoinStyle(Qt.RoundJoin)
    return stroker.createStroke(line(points))

class CraftTools(QObject):
    selection_ready=Signal(int,object,object)
    def __init__(self,bench):
        super().__init__(bench.win)
        self.b=bench
        self.d=bench.ink
        self.canvas=self.d.canvas
        self.canvas.viewport().setMouseTracking(True)  # Native hover feedback also runs between strokes.
        self.canvas.viewport().installEventFilter(self)
        self.canvas.installEventFilter(self)
        from fastcapture.editor.parameter_bar import ParameterBar
        self.panel=ParameterBar()
        # The active tool is already identified on the rail and in the footer.
        detection={"snap","contrast","frequency","tolerance"}
        treatment={"pattern","gradient","range","sponge","finger","protect"}
        self.fields={}
        for key,label,options in (
            ("pattern","图案",("棋盘格","斜线","圆点","网格","砖纹","编织","纸纹")),
            ("gradient","渐变",("线性","径向","角度","对称","菱形")),
            ("mode","选区",("替换","添加","减去","交集")),("width","直径",(1,500,20," px")),
            ("snap","检测宽度",(1,256,10," px")),("contrast","对比度",(1,100,10,"%")),
            ("frequency","频率",(1,100,57,"")),("feather","羽化",(0,100,0," px")),
            ("radius","圆角",(0,9999,0," px")),("tolerance","容差",(0,255,32,"")),("strength","强度",(1,100,50,"%")),
            ("range","范围",("阴影","中间调","高光")),("sponge","效果",("降低饱和度","提高饱和度")),
            ("finger","手指绘画",None),("protect","保护色调",None),("smooth","抗锯齿",None),("grid","九宫格参考线",None)):
            group=QWidget()
            row=QHBoxLayout(group)
            row.setContentsMargins(0,0,0,0)
            row.setSpacing(3)
            if options is None:
                field=parameter_toggle(label,{"finger":"smudge","protect":"mask","smooth":"curve","grid":"mosaic"}[key])
                field.setChecked(key!="finger")
                if key=="grid":field.toggled.connect(self.canvas.viewport().update)
            else:
                if isinstance(options[0],int):
                    row.addWidget(QLabel(label))
                    field=QSpinBox()
                    field.setRange(options[0],options[1])
                    field.setValue(options[2])
                    field.setSuffix(options[3])
                else:
                    field=parameter_choices(label,key,options)
                    if key=="range":field.setCurrentIndex(1)
            field.setAccessibleName(tr(label))
            row.addWidget(field)
            section="检测" if key in detection else "效果" if key in treatment else "常用"
            self.panel.add_field(section,group)
            self.fields[key]=(group,field)
        # Route gesture guidance to the shared footer so it never describes the previous annotation.
        self.hint=self.d.hint
        self.tool=None
        self.pool=None
        self.future=None
        self.generation=0
        self.selection_ready.connect(self.finish_selection,Qt.QueuedConnection)
        self.points=[]
        self.vertices=[]
        self.anchor=None
        self.pencil_end=None
        self.soft_mask=None
        self.soft_outline=QPainterPath()
        self.overlay=None
        self.crop_box=None
        self.drag_mask=None
        self.cursor_key=None
        self.space_held=False
        self.large_tip=None
        self.hover_point=None
        self.press_mods=Qt.NoModifier
        self.sampling=False
        self.fields["width"][1].valueChanged.connect(lambda:self.cursor(Qt.NoModifier))
        self.canvas.zoomed.connect(lambda:self.cursor(Qt.NoModifier))
        self.panel.hide()

    def outline_drag_at(self,point,mods):
        # Same hit test for hover and press, matching the upstream InsideSelectionDrag.
        return (point is not None and not mods and not self.vertices and self.option("mode")==0
                and self.tool in MARQUEES+LASSOS+("MagicWand","ObjectSelection")
                and self.canvas.mask.contains(point))

    def cursor(self,mods):
        if not self.tool:return
        # Mirror PhotoCraft canvas/cursor_policy.rs: brush footprint, Alt target and click-tool pointer.
        from fastcapture.editor.compact_workbench import ART
        tool=self.tool
        alt=bool(mods & Qt.AltModifier) and not mods & Qt.ControlModifier
        size=max(1,round(self.option("width")*self.canvas.zoom_factor()))
        import ctypes
        precise=bool(ctypes.windll.user32.GetKeyState(0x14)&1)
        minus=alt and not mods&Qt.ShiftModifier and not self.canvas.mask.isEmpty()
        move_outline=self.drag_mask is not None or (not self.points and self.outline_drag_at(self.hover_point,mods))
        key=(tool,move_outline,alt,minus,precise,self.space_held,size,bool(self.points),self.canvas.mask.isEmpty(),self.canvas.palette().cacheKey())
        if key==self.cursor_key:return
        self.cursor_key=key
        if self.large_tip is not None:
            self.large_tip=None
            self.canvas.viewport().update()
        if tool=="Hand" or self.space_held:result=Qt.ClosedHandCursor if self.points else Qt.OpenHandCursor
        elif move_outline:result=Qt.SizeAllCursor
        elif precise and tool not in ("Hand","RotateView"):result=Qt.CrossCursor
        elif tool in ("Pencil","Gradient","PaintBucket") and alt:result=self.b.tool_cursor("pick")
        elif (tool in BRUSH or tool=="QuickSelection") and size>120:
            # Windows scales large hardware cursors. Paint oversized brush tips in document coordinates.
            self.large_tip=self.option("width")/2
            result=Qt.BlankCursor
            self.canvas.viewport().update()
        elif tool in BRUSH or tool=="QuickSelection":
            diameter=max(3,size)
            if tool=="CloneStamp" and alt:diameter=max(12,diameter)
            pad=3
            pix=QPixmap(diameter+2*pad+1,diameter+2*pad+1)
            pix.fill(Qt.transparent)
            with QPainter(pix) as paint:
                paint.setRenderHint(QPainter.Antialiasing)
                center=pix.width()//2
                for col,weight in ((Qt.black,3),(Qt.white,1)):
                    paint.setPen(QPen(col,weight))
                    box=QRectF(pad,pad,diameter,diameter)
                    if tool=="Pencil" and self.option("width")<=3:paint.drawRect(box)
                    else:paint.drawEllipse(box)
                    if alt and (tool=="CloneStamp" or tool=="QuickSelection" and minus):
                        paint.drawLine(center-3,center,center+3,center)
                        if tool=="CloneStamp":paint.drawLine(center,center-3,center,center+3)
            result=QCursor(pix,center,center)
        elif tool=="ObjectSelection":
            pix=QPixmap(26,24)
            pix.fill(Qt.transparent)
            with QPainter(pix) as paint:
                for color,width in ((Qt.white,3),(Qt.black,1)):
                    paint.setPen(QPen(color,width))
                    paint.drawLine(1,9,17,9)
                    paint.drawLine(9,1,9,17)
                    paint.setPen(QPen(color,width,Qt.DotLine))
                    paint.drawRect(13,13,9,7)
            result=QCursor(pix,9,9)
        elif tool in MARQUEES or tool=="Gradient":result=Qt.CrossCursor
        else:result=self.b.tool_cursor(ART.get(tool,tool))
        self.canvas.viewport().setCursor(result)

    def option(self,key):
        w=self.fields[key][1]
        if isinstance(w,QSpinBox):return w.value()
        if key in ("finger","protect","smooth","grid"):return w.isChecked()
        return w.currentIndex()

    def cancel(self):
        self.points=[]
        self.vertices=[]
        self.magnetic_edges=None
        self.fastened=[]
        self.fixed_path=QPainterPath()
        self.crop_box=None
        self.crop_pose=QTransform()
        self.drag_mask=None
        self.crop_drag=None
        self.mask_transform=None
        self.sampling=False
        if hasattr(self,"preview_line"):del self.preview_line
        if self.overlay:
            self.canvas.scene().removeItem(self.overlay)
            self.overlay=None

    def cancel_selection(self):
        self.generation+=1
        if self.future is not None:self.future.cancel()
        self.future=None

    def close(self):
        self.cancel_selection()
        if self.pool:
            self.pool.shutdown(wait=False,cancel_futures=True)
            self.pool=None
        self.deactivate()

    def deactivate(self):
        self.cancel_selection()
        self.cancel()
        self.tool=None
        self.large_tip=self.hover_point=None
        self.canvas.viewport().update()
        self.pan_origin=None
        self.space_held=False
        self.cursor_key=None
        self.panel.hide()
        self.canvas.viewport().unsetCursor()

    def choose(self,tool,label):
        self.cancel_selection()
        self.cancel()
        self.d.finish_pending()
        self.tool=tool
        self.panel.setAccessibleName(tr(label+"参数"))
        visible=set()
        if tool=="RectMarquee":visible.add("radius")
        if tool in SELECTION:visible.update(("feather","smooth"))
        if tool in SELECTION and tool!="QuickSelection":visible.add("mode")
        if tool in ("SingleRowMarquee","SingleColumnMarquee"):visible.discard("smooth")
        if tool=="RotateView":visible.add("grid")
        if tool=="Smudge":visible.add("finger")
        if tool in BRUSH or tool=="QuickSelection":visible.add("width")
        if tool in EFFECTS or tool=="Smudge":visible.add("strength")
        if tool in ("Burn","Dodge"):visible.update(("range","protect"))
        if tool=="Sponge":visible.update(("sponge","protect"))
        if tool=="MagneticLasso":visible.update(("snap","contrast","frequency"))
        if tool in ("MagicWand","PaintBucket"):visible.add("tolerance")
        if tool in BRUSH:visible.add("smooth")
        if tool=="Gradient":visible.add("gradient")
        if tool=="PatternStamp":visible.add("pattern")
        for k,(group,_) in self.fields.items():group.setVisible(k in visible)
        self.guidance={"CloneStamp":"Alt + 单击取样，再拖动仿制。","PatternStamp":"使用参数栏选定的图案绘制。",
            "PolygonLasso":"单击添加顶点，双击或回车闭合。","MagneticLasso":"单击开始并沿边缘移动，单击固定，双击或回车闭合。",
            "ObjectSelection":"拖框包围目标，或单击目标进行识别。","MagicWand":"单击相近颜色的连通区域。",
            "QuickSelection":"拖动画笔选取目标。","Crop":"拖动建立裁剪框，回车或双击应用，Esc 取消。","RotateView":"拖动旋转视图，双击工具按钮复位。",
            "Hand":"拖动画布。","Gradient":"从起点拖向终点绘制渐变。","PaintBucket":"单击填充连通区域。"
        }.get(tool,"拖动建立选区。" if tool in SELECTION else "在当前图层拖动画笔。")
        self.hint.setText(tr(self.guidance))
        self.panel.show()
        self.panel.refresh(tool)
        self.cursor_key=None
        self.cursor(Qt.NoModifier)
        self.canvas.setFocus()

    def outline(self,points):
        a,b=points[0],points[-1]
        box=QRectF(a,b).normalized()
        p=QPainterPath()
        if self.tool=="SingleRowMarquee":p.addRect(0,int(b.y()),self.d.base.width(),1)
        elif self.tool=="SingleColumnMarquee":p.addRect(int(b.x()),0,1,self.d.base.height())
        elif self.tool=="EllipseMarquee":p.addEllipse(box)
        elif self.tool=="RectMarquee" and self.option("radius"):
            # Preview and commit share one document-pixel radius, bounded by the shorter edge.
            radius=min(self.option("radius"),box.width()/2,box.height()/2)
            p.addRoundedRect(box,radius,radius)
        elif self.tool in ("Crop","RectMarquee","ObjectSelection"):p.addRect(box)
        elif self.tool in BRUSH or self.tool=="QuickSelection":return footprint(points,self.option("width"))
        else:return line(points)
        return p

    def preview(self,points):
        if not self.overlay:
            self.overlay=QGraphicsPathItem()
            pen=QPen(self.canvas.palette().link().color(),1,Qt.DashLine)
            pen.setCosmetic(True)
            self.overlay.setPen(pen)
            if self.tool=="Pencil":
                pen=QPen(QColor(self.d.canvas.color),self.option("width"),Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin)
                self.overlay.setPen(pen)
            self.overlay.setZValue(10000)
            self.canvas.scene().addItem(self.overlay)
        if self.tool in BRUSH+("QuickSelection","Lasso","MagneticLasso"):
            # Append just the newest segment during a drag. Build the stroke footprint once on release.
            if len(points)<=1:self.preview_line=QPainterPath(points[0])
            elif not hasattr(self,"preview_line"):self.preview_line=line(points)
            else:self.preview_line.lineTo(points[-1])
            self.overlay.setPath(self.preview_line)
        else:self.overlay.setPath(self.outline(points))

    def magnetic_border(self,point,mods,pin=False):
        # PhotoCraft displays the traced border live and commits that same path without a second trace.
        if not self.vertices:
            self.vertices=[point]
            self.magnetic_edges=self.canvas.item.pixmap().toImage().convertToFormat(QImage.Format_RGBA8888)
            self.fixed_path=QPainterPath(point)
            self.fastened=[(0,QPainterPath(point))]
        elif point!=self.vertices[-1]:
            self.vertices.append(point)
        start=self.fastened[-1][0]
        guide=self.vertices[start:]
        path=QPainterPath(self.fixed_path)
        if len(guide)>1:
            straight=bool(mods&Qt.AltModifier)
            part=line([guide[0],point]) if straight else craft_pixels.magnetic(
                self.magnetic_edges,guide,self.option("snap"),self.option("contrast"),self.option("frequency"),closed=False)
            if part.isEmpty():part=line(guide)
            path.connectPath(part)
            spacing=128/(1+self.option("frequency")/10)
            if pin or (not straight and part.length()>=spacing):
                self.fastened.append((len(self.vertices)-1,part))
                self.fixed_path=QPainterPath(path)
        if not self.overlay:self.preview(self.vertices[:1])
        self.overlay.setPath(path)

    def retract_anchor(self):
        if self.tool!="MagneticLasso":
            self.vertices.pop()
            if self.vertices:self.preview(self.vertices)
            else:self.cancel()
            return
        if len(self.fastened)<2:
            self.cancel()
            return
        self.fastened.pop()
        del self.vertices[self.fastened[-1][0]+1:]
        self.fixed_path=QPainterPath(self.vertices[0])
        for _,part in self.fastened[1:]:self.fixed_path.connectPath(part)
        self.overlay.setPath(self.fixed_path)

    def eventFilter(self,obj,event):
        if not self.tool:return False
        typ=event.type()
        if typ==QEvent.Leave and obj is self.canvas.viewport():
            self.hover_point=None
            if self.large_tip:self.canvas.viewport().update()
        if typ==QEvent.Enter and obj is self.canvas.viewport():
            # Qt's default enter event refreshes the legacy pointer; the craft tool owns this viewport.
            self.hover_point=self.canvas.viewportTransform().inverted()[0].map(event.position())
            self.cursor_key=None
            self.cursor(event.modifiers())
            return True
        if typ==QEvent.ContextMenu and self.vertices:return True
        keys={Qt.Key_Alt:Qt.AltModifier,Qt.Key_Shift:Qt.ShiftModifier,Qt.Key_Control:Qt.ControlModifier}
        if typ in (QEvent.KeyPress,QEvent.KeyRelease) and event.key() in keys:
            flag=keys[event.key()]
            mods=event.modifiers()|flag if typ==QEvent.KeyPress else event.modifiers()&~flag
            self.cursor(mods)
        if typ in (QEvent.KeyPress,QEvent.KeyRelease) and event.key()==Qt.Key_Space and not event.isAutoRepeat():
            self.space_held=typ==QEvent.KeyPress
            self.cursor(event.modifiers())
            return True
        if typ==QEvent.KeyPress:
            if self.tool=="MagneticLasso" and event.key() in (Qt.Key_BracketLeft,Qt.Key_BracketRight):
                self.fields["snap"][1].stepBy(1 if event.key()==Qt.Key_BracketRight else -1)
                return True
            nudges={Qt.Key_Left:(-1,0),Qt.Key_Right:(1,0),Qt.Key_Up:(0,-1),Qt.Key_Down:(0,1)}
            if self.tool in SELECTION and not self.vertices and event.key() in nudges and not self.canvas.mask.isEmpty():
                x,y=nudges[event.key()]
                step=10 if event.modifiers()&Qt.ShiftModifier else 1
                delta=self.canvas.bounded_delta(QPointF(x*step,y*step))
                self.translate_selection(self.canvas.mask,delta)
                return True
            if self.crop_box and event.key() in (Qt.Key_Return,Qt.Key_Enter):
                self.complete(self.crop_box,event.modifiers())
                self.cancel()
                return True
            if self.crop_box and event.key()==Qt.Key_Escape:
                self.cancel()
                return True
            if self.vertices and event.key() in (Qt.Key_Delete,Qt.Key_Backspace):
                self.retract_anchor()
                return True
            if event.key()==Qt.Key_Escape and self.future is not None:
                self.cancel_selection()
                self.hint.setText("已取消选区计算")
                return True
            if event.key()==Qt.Key_Escape and (self.points or self.vertices or self.mask_transform):
                self.cancel()
                return True
            if event.key() in (Qt.Key_Return,Qt.Key_Enter) and self.vertices:
                self.complete(self.vertices,self.press_mods)
                self.cancel()
                return True
            if event.key()==Qt.Key_Escape:
                if self.tool in SELECTION and not self.canvas.mask.isEmpty():
                    self.apply_selection(QPainterPath(),None)
                return True
            return False
        if typ not in (QEvent.MouseButtonPress,QEvent.MouseMove,QEvent.MouseButtonRelease,QEvent.MouseButtonDblClick) or obj is not self.canvas.viewport():return False
        if typ!=QEvent.MouseMove and event.button()!=Qt.LeftButton:return False
        pos=event.position().toPoint()
        # Fractional positions matter for single-pixel marquee rows and columns.
        point=self.canvas.viewportTransform().inverted()[0].map(event.position())
        self.hover_point=point
        self.cursor(event.modifiers())
        if self.large_tip:self.canvas.viewport().update()
        if self.space_held or getattr(self,"pan_origin",None) is not None:
            if typ==QEvent.MouseButtonPress:
                self.pan_origin=pos
                self.canvas.viewport().setCursor(Qt.ClosedHandCursor)
            elif getattr(self,"pan_origin",None) is not None:
                delta=pos-self.pan_origin
                self.canvas.horizontalScrollBar().setValue(self.canvas.horizontalScrollBar().value()-delta.x())
                self.canvas.verticalScrollBar().setValue(self.canvas.verticalScrollBar().value()-delta.y())
                self.pan_origin=None if typ==QEvent.MouseButtonRelease else pos
                if self.pan_origin is None:
                    self.cursor_key=None
                    self.cursor(event.modifiers())
            return True
        if self.tool in SELECTION and not self.vertices and not self.points and not self.canvas.mask.isEmpty():
            from fastcapture.editor.canvas import transform_handle,corner_transform
            handle=transform_handle(self.canvas,self.canvas.mask.boundingRect(),pos)
            # The middle handles coincide on a single row or column. Keep its center available for moving.
            bounds=self.canvas.mask.boundingRect()
            if min(bounds.width(),bounds.height())<=1 and handle not in (0,2,4,6,"rotate"):handle=None
            if self.mask_transform:
                handle,start,path=self.mask_transform
                transform=corner_transform(path.boundingRect(),handle,start,point)
                outline=transform.map(path)
                if typ==QEvent.MouseButtonRelease:
                    self.cancel()
                    self.transform_selection(path,transform)
                else:
                    self.preview([point])
                    self.overlay.setPath(outline)
                return True
            if handle is not None and not event.modifiers():
                if typ==QEvent.MouseButtonPress:
                    self.cancel_selection()
                    self.mask_transform=(handle,point,QPainterPath(self.canvas.mask))
                    return True
                if typ==QEvent.MouseMove:
                    cursor=Qt.OpenHandCursor if handle=="rotate" else (Qt.SizeFDiagCursor,Qt.SizeVerCursor,Qt.SizeBDiagCursor,Qt.SizeHorCursor)[handle%4]
                    self.canvas.viewport().setCursor(cursor)
                    self.cursor_key=None
                    return True
        if typ==QEvent.MouseButtonDblClick:
            if self.tool=="Crop" and self.crop_box:
                self.complete(self.crop_box,event.modifiers())
                self.cancel()
            elif self.tool in ("PolygonLasso","MagneticLasso") and self.vertices:
                if self.tool=="MagneticLasso":self.magnetic_border(point,event.modifiers(),pin=True)
                self.complete(self.vertices+[point],self.press_mods)
                self.cancel()
            else:
                # Qt replaces the second press with DblClick. Normal click/stroke tools still
                # receive that press (PhotoCraft paint_bucket_release_tests.rs).
                typ=QEvent.MouseButtonPress
            if typ==QEvent.MouseButtonDblClick:return True
        if typ==QEvent.MouseButtonPress:
            self.cancel_selection()
            if not self.vertices:self.press_mods=event.modifiers()
            if self.tool=="Crop" and self.crop_box:
                from fastcapture.editor.canvas import transform_handle
                frame=QRectF(*self.crop_box).normalized()
                local=self.crop_pose.inverted()[0].map(point)
                handle=transform_handle(self.canvas,frame,self.canvas.mapFromScene(local))
                if handle is not None or frame.contains(local):
                    self.crop_drag=(frame,handle,local,self.crop_pose)
                else:
                    self.crop_box=None
                    self.crop_pose=QTransform()
            if self.tool in ("Pencil","Gradient","PaintBucket") and event.modifiers()&Qt.AltModifier and not event.modifiers()&Qt.ControlModifier:
                self.sampling=True
            floating=self.tool in SELECTION and bool(event.modifiers()&Qt.ControlModifier)
            if self.outline_drag_at(point,event.modifiers()) or (floating and not self.vertices and self.canvas.mask.contains(point)):
                self.drag_mask=QPainterPath(self.canvas.mask)
            if self.tool=="MagicWand" and self.drag_mask is None:
                # WandPass samples on press. Never clamp a pasteboard click to an image pixel.
                if event.modifiers()&Qt.ControlModifier:return True
                if self.canvas.sceneRect().contains(point):self.make_selection([point],self.press_mods)
                elif self.selection_mode(event.modifiers())==0:self.apply_selection(QPainterPath(),None)
                return True
            if self.tool=="PaintBucket" and not self.canvas.sceneRect().contains(point):return True
            if self.tool=="CloneStamp" and event.modifiers()&Qt.AltModifier and not event.modifiers()&Qt.ControlModifier:
                self.anchor=point
                return True
            if self.tool=="CloneStamp" and self.anchor is None:
                QMessageBox.information(self.b.win,tr("仿制图章"),"请先按住 Alt 并单击画布，指定仿制源点。")
                return True
            if self.tool in ("PolygonLasso","MagneticLasso") and self.drag_mask is None:
                if len(self.vertices)>2 and (self.canvas.mapFromScene(self.vertices[0])-pos).manhattanLength()<5:
                    self.complete(self.vertices,self.press_mods)
                    self.cancel()
                    return True
                if self.tool=="MagneticLasso":self.magnetic_border(point,event.modifiers(),pin=True)
                else:
                    self.vertices.append(point)
                    self.preview(self.vertices)
                return True
            self.points=[point]
            self.last_pos=pos
            if self.tool=="Hand":self.canvas.viewport().setCursor(Qt.ClosedHandCursor)
            if self.sampling:self.sample(point)
            return True
        if self.sampling:
            self.sample(point)
            if typ==QEvent.MouseButtonRelease:self.cancel()
            return True
        if self.vertices and self.tool=="MagneticLasso":
            if typ==QEvent.MouseMove:self.magnetic_border(point,event.modifiers())
            return True
        if self.vertices and self.tool=="PolygonLasso":
            if typ==QEvent.MouseMove:self.preview(self.vertices+[point])
            return True
        # Keep hover ownership: the annotation pointer otherwise overwrites the native cursor.
        if not self.points:return True
        if self.tool=="Crop" and self.crop_drag is not None:
            from fastcapture.editor.canvas import corner_transform
            frame,handle,start,pose=self.crop_drag
            local=pose.inverted()[0].map(point)
            if handle=="rotate":
                box=frame
                self.crop_pose=corner_transform(frame,handle,start,local)*pose
            else:
                box=frame.translated(local-start) if handle is None else corner_transform(frame,handle,start,local).mapRect(frame)
                if pose.isIdentity():
                    if handle is None:
                        box.moveLeft(max(0,min(box.left(),self.d.base.width()-box.width())))
                        box.moveTop(max(0,min(box.top(),self.d.base.height()-box.height())))
                    box=box.intersected(self.canvas.sceneRect())
            self.crop_box=[box.topLeft(),box.bottomRight()]
            self.preview(self.crop_box)
            self.overlay.setPath(self.crop_pose.map(self.outline(self.crop_box)))
            self.canvas.viewport().update()
            if typ==QEvent.MouseButtonRelease:self.points=[];self.crop_drag=None
            return True
        if self.drag_mask is not None and point!=self.points[0]:
            delta=point-self.points[0]
            path=self.drag_mask.translated(delta)
            if typ==QEvent.MouseButtonRelease:
                if self.press_mods & Qt.ControlModifier:
                    self.float_selection(self.drag_mask,delta,bool(self.press_mods & Qt.AltModifier))
                else:self.translate_selection(self.drag_mask,delta)
                self.cancel()
                self.cursor(event.modifiers())
            else:
                self.preview([point])
                self.overlay.setPath(path)
            return True
        if self.tool=="Hand":
            delta=pos-self.last_pos
            for bar,v in ((self.canvas.horizontalScrollBar(),delta.x()),(self.canvas.verticalScrollBar(),delta.y())):
                bar.setValue(bar.value()-v)
        elif self.tool=="RotateView":
            center=self.canvas.viewport().rect().center()
            self.canvas.fit_mode=False
            self.canvas.rotate(rotation_delta(center,self.last_pos,pos))
        else:
            if point!=self.points[-1]:self.points.append(point)
            if typ==QEvent.MouseMove:
                if self.tool!="PaintBucket":self.preview(self.points)
            elif self.tool=="Crop" and len(self.points)>1:
                self.crop_box=[self.points[0],self.points[-1]]
                self.preview(self.crop_box)
                self.canvas.viewport().update()
                self.points=[]
                return True
            else:self.complete(self.points,self.press_mods)
        self.last_pos=pos
        if typ==QEvent.MouseButtonRelease:
            self.cancel()
            self.cursor(event.modifiers())
        return True

    def transform_selection(self,path,transform):
        coverage=None
        if self.soft_mask is not None and self.soft_outline==path:
            coverage=transparent(self.soft_mask.size())
            with QPainter(coverage) as painter:
                painter.setTransform(transform)
                painter.drawImage(0,0,self.soft_mask)
        self.apply_selection(transform.map(path),coverage)

    def translated_coverage(self,path,delta):
        coverage=self.soft_mask
        if coverage is None or self.soft_outline!=path:return None
        moved=transparent(coverage.size())
        with QPainter(moved) as paint:paint.drawImage(delta,coverage)
        return moved

    def translate_selection(self,path,delta):
        self.apply_selection(path.translated(delta),self.translated_coverage(path,delta))

    def float_selection(self,path,delta,copy):
        # Ctrl drags pixels of the active layer; an ordinary drag moves only the outline.
        d=self.d
        i=self.b.selected()
        old=d.marks[i] if i is not None and i>=0 else None
        if old and not old.get("visible",True):return
        source=flatten(transparent(d.base.size()),[dict(old,opacity=100,fill_opacity=100)]) if old else d.base
        mask=self.soft_mask if self.soft_outline==path else None
        if mask is None:mask=craft_pixels.feather(path,source.size(),0,True)
        floating=source.convertToFormat(QImage.Format_ARGB32_Premultiplied)
        with QPainter(floating) as painter:
            painter.setCompositionMode(QPainter.CompositionMode_DestinationIn)
            painter.drawImage(0,0,mask)
        out=source.convertToFormat(QImage.Format_ARGB32_Premultiplied)
        with QPainter(out) as painter:
            if not copy:
                painter.setCompositionMode(QPainter.CompositionMode_DestinationOut)
                painter.drawImage(0,0,mask)
            painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
            painter.drawImage(delta,floating)
        coverage=self.translated_coverage(path,delta)
        if old:
            marks=list(d.marks)
            layer=bitmap_mark(out,0,0)
            for key in ("layer_name","visible","opacity","fill_opacity","canvas_background_layer"):
                if key in old:layer[key]=old[key]
            marks[i]=layer
            d.change(marks,i)
        else:d.change(d.marks,base=out)
        self.canvas.set_mask(path.translated(delta))
        self.soft_mask=coverage
        self.soft_outline=QPainterPath(self.canvas.mask)

    def sample(self,point):
        # The displayed composite already exists; sampling needs no new flatten operation.
        pixel=point.toPoint()
        pixmap=self.canvas.item.pixmap()
        if pixmap.rect().contains(pixel):
            self.d.canvas.color=pixmap.copy(pixel.x(),pixel.y(),1,1).toImage().pixelColor(0,0).name()
            self.b.sync()

    def angle(self):
        t=self.canvas.transform()
        return degrees(atan2(t.m12(),t.m11()))

    def complete(self,points,modifiers):
        tool=self.tool
        d=self.d
        if tool in SELECTION:
            self.make_selection(points,modifiers)
            return
        if tool=="Crop":
            box=QRectF(points[0],points[-1]).normalized().toAlignedRect()
            if self.crop_pose.isIdentity():box=box.intersected(d.base.rect())
            if box.width()>1 and box.height()>1 and box.width()*box.height()<=max(64000000,d.base.width()*d.base.height()):
                if self.crop_pose.isIdentity():base,marks=crop_document(d.base,d.marks,box)
                else:
                    from fastcapture.editor.canvas import transform_object
                    # Sample in crop-local coordinates. Bake through clipped or sampling layers as for a plain crop.
                    from fastcapture.documents.document import EFFECTS as sampled
                    transform=self.crop_pose.inverted()[0]*QTransform.fromTranslate(-box.x(),-box.y())
                    base=transparent(box.size())
                    marks=[transform_object(m,transform) for m in d.marks]
                    split=0
                    for i,(source,mark) in enumerate(zip(d.marks,marks)):
                        margin=source["width"]+source.get("shadow_offset",0)+2
                        if source["kind"] in sampled or source.get("brush_effect","无")!="无" or not QRectF(base.rect()).contains(mark_bounds(mark).adjusted(-margin,-margin,margin,margin)):
                            split=i+1
                    with QPainter(base) as painter:
                        painter.setRenderHint(QPainter.SmoothPixmapTransform)
                        painter.setTransform(transform)
                        painter.drawImage(0,0,flatten(d.base,d.marks[:split]))
                    marks=marks[split:]
                d.change(marks,base=base)
                self.canvas.set_mask()
            return
        if tool=="Pencil" and modifiers&Qt.ShiftModifier and self.pencil_end is not None:
            points=[self.pencil_end,*points]
        if self.paint(points,modifiers) and tool=="Pencil":self.pencil_end=points[-1]

    def selection_mode(self,modifiers):
        # tool_feedback::selection_op gives Quick Selection its own additive stroke policy.
        if self.tool=="QuickSelection":return 2 if modifiers&Qt.AltModifier else 1
        mode=self.option("mode")
        if modifiers&Qt.AltModifier:
            if self.canvas.mask.isEmpty():return mode if mode in (2,3) else 0
            return 3 if modifiers&Qt.ShiftModifier else 2
        return 1 if modifiers&Qt.ShiftModifier else mode

    def make_selection(self,points,modifiers):
        tool=self.tool
        old=QPainterPath(self.canvas.mask)
        mode=self.selection_mode(modifiers)
        if tool in ("MagneticLasso","PolygonLasso") and len(set((p.x(),p.y()) for p in points))<3:return
        if tool=="Lasso" and len(points)<3 and mode!=0:return
        size=self.d.base.size()
        image=self.canvas.item.pixmap().toImage() if tool in SMART+("MagneticLasso",) else None
        live_border=tool=="MagneticLasso" and self.overlay is not None and bool(self.vertices)
        shape=QPainterPath(self.overlay.path()) if live_border else self.outline(points)
        opts={k:self.option(k) for k in ("width","tolerance","snap","contrast","frequency","feather","smooth")}
        if tool in ("SingleRowMarquee","SingleColumnMarquee"):opts["smooth"]=False
        if tool in MARQUEES and mode!=0 and shape.boundingRect().isEmpty():return
        # The worker owns only image/path values. Tool changes, tab changes and undo invalidate stale results.
        def compute():
            if tool in SMART:
                path=craft_pixels.selection(image,points,SMART.index(tool),opts["width"],opts["tolerance"])
            elif tool=="MagneticLasso" and not live_border:
                path=craft_pixels.magnetic(image,points,opts["snap"],opts["contrast"],opts["frequency"])
            else:
                path=shape
                path.closeSubpath()
            if mode==1:path=old.united(path)
            elif mode==2:path=old.subtracted(path)
            elif mode==3:path=old.intersected(path)
            coverage=None
            if not path.isEmpty() and (opts["feather"] or opts["smooth"]):
                coverage=craft_pixels.feather(path,size,opts["feather"],opts["smooth"])
            return path,coverage
        self.cancel_selection()
        ticket=self.generation
        self.selection_document=(self.d.base.cacheKey(),id(self.d.marks))
        if size.width()*size.height()<1_000_000:
            self.finish_selection(ticket,compute(),None)
            return
        if self.pool is None:self.pool=ThreadPoolExecutor(1,thread_name_prefix="PhotoCraft selection")
        self.hint.setText(tr("正在计算选区 · Esc 取消"))
        self.future=self.pool.submit(compute)
        def done(future):
            if future.cancelled():return
            try:result,error=future.result(),None
            except Exception as exc:result,error=None,str(exc)
            try:self.selection_ready.emit(ticket,result,error)
            except RuntimeError:pass  # The editor closed while the native kernel was finishing.
        self.future.add_done_callback(done)

    def finish_selection(self,ticket,result,error):
        if self.generation!=ticket:return
        self.future=None
        if self.selection_document!=(self.d.base.cacheKey(),id(self.d.marks)):return
        if error:
            self.hint.setText(error)
            return
        self.apply_selection(*result)
        # SelectEvent::Commit changes the selection. The selected toolbar tool stays active.
        from PySide6.QtWidgets import QApplication
        self.cursor(QApplication.keyboardModifiers())
        self.hint.setText(tr(self.guidance))

    def apply_selection(self,path,coverage):
        if path==self.canvas.mask and coverage==self.soft_mask:return
        self.d.undo.append(self.d.history_state())
        self.d.redo.clear()
        self.soft_mask=coverage
        self.canvas.set_mask(path)
        self.soft_outline=QPainterPath(self.canvas.mask)
        self.d.update_actions()

    def paint(self,points,modifiers=Qt.NoModifier):
        d=self.d
        tool=self.tool
        # PhotoCraft retouch_ui snapshots the opposite operation at press for this stroke only.
        if modifiers&Qt.AltModifier and not modifiers&Qt.ControlModifier:
            tool={"Blur":"Sharpen","Sharpen":"Blur","Dodge":"Burn","Burn":"Dodge"}.get(tool,tool)
        i=self.b.selected()
        if i is None:i=self.canvas.selected
        if i is None or i<0:i=-1
        if i>=len(d.marks):return
        old=d.marks[i] if i>=0 else None
        if old and not old.get("visible",True):return
        if tool=="CloneStamp" and self.anchor is None:
            self.hint.setText("先按 Alt 单击画布取样，再拖动仿制")
            return
        source=flatten(transparent(d.base.size()),[dict(old,visible=True,opacity=100,fill_opacity=100)]) if old else d.base
        width=self.option("width")
        if tool=="PaintBucket":area=craft_pixels.selection(source,points[:1],3,1,self.option("tolerance"))
        elif tool=="Gradient":
            area=QPainterPath()
            area.addRect(QRectF(source.rect()))
        else:area=footprint(points,width)
        coverage=self.soft_mask if (self.soft_mask is not None and self.soft_mask.size()==source.size() and self.soft_outline==self.canvas.mask) else None
        if coverage is None and not self.canvas.mask.isEmpty():area=area.intersected(self.canvas.mask)
        box=area.boundingRect().toAlignedRect().adjusted(-1,-1,1,1).intersected(source.rect())
        if box.isEmpty() or area.isEmpty():return
        out=source.convertToFormat(QImage.Format_ARGB32_Premultiplied)
        color=QColor(d.canvas.color)
        with QPainter(out) as p:
            p.setRenderHint(QPainter.Antialiasing,self.option("smooth"))
            p.setClipPath(area)
            if tool in EFFECTS:
                margin=max(3,width//2)
                region=box.adjusted(-margin,-margin,margin,margin).intersected(source.rect())
                result=craft_pixels.retouch(source.copy(region),EFFECTS.index(tool),self.option("strength"),width,
                    (2 if self.option("sponge") else 0) if tool=="Sponge" else self.option("range"),self.option("protect"))
                p.setCompositionMode(QPainter.CompositionMode_Source)
                p.drawImage(region.topLeft(),result)
            elif tool=="Eraser":
                p.setCompositionMode(QPainter.CompositionMode_Clear)
                p.fillRect(box,Qt.black)
            elif tool=="Gradient":
                origin=QPointF(box.topLeft())
                result=craft_pixels.gradient(box.size(),points[0]-origin,points[-1]-origin,self.option("gradient"),color,QColor(d.fill_color))
                p.drawImage(box.topLeft(),result)
            elif tool=="CloneStamp":
                p.drawImage(points[0]-self.anchor,source)
            elif tool=="PatternStamp":
                p.fillRect(box,QBrush(craft_pixels.pattern_tile(self.option("pattern"))))
            elif tool=="Smudge":
                margin=width//2+3
                region=box.adjusted(-margin,-margin,margin,margin).intersected(source.rect())
                origin=QPointF(region.topLeft())
                finger=self.option("finger")!=(self.option("strength")==100 and bool(modifiers&Qt.AltModifier))
                result=craft_pixels.smudge(source.copy(region),[pt-origin for pt in points],width,self.option("strength"),color if finger else None)
                p.setCompositionMode(QPainter.CompositionMode_Source)
                p.drawImage(region.topLeft(),result)
            else:p.fillRect(box,color)
        if coverage is not None:
            # Blend the edited and original premultiplied pixels by the upstream selection coverage.
            patch=out.copy(box)
            mask=coverage.copy(box)
            with QPainter(patch) as painter:
                painter.setCompositionMode(QPainter.CompositionMode_DestinationIn)
                painter.drawImage(0,0,mask)
            with QPainter(out) as painter:
                painter.setCompositionMode(QPainter.CompositionMode_Source)
                painter.drawImage(box,source,box)
                painter.setCompositionMode(QPainter.CompositionMode_DestinationOut)
                painter.drawImage(box.topLeft(),mask)
                painter.setCompositionMode(QPainter.CompositionMode_Plus)
                painter.drawImage(box.topLeft(),patch)
        if i<0:d.change(list(d.marks),base=out)
        else:
            # Raster edits affect the selected layer only. Retain its position, visibility and percentages.
            extent=box.united(mark_bounds(old).toAlignedRect().adjusted(-2,-2,2,2)).intersected(out.rect())
            # Geometric bounds omit arrowheads, thick strokes and text overhang. Keep all painted pixels.
            if old["kind"]!="bitmap" or old.get("shadow") or old.get("stretch"):extent=out.rect()
            mark=bitmap_mark(out.copy(extent),extent.x(),extent.y())
            for key in ("layer_name","opacity","fill_opacity","visible","canvas_background_layer","photocraft_master"):
                if key in old:mark[key]=old[key]
            marks=list(d.marks)
            marks[i]=mark
            self.b.blank=None
            d.change(marks,i)
        return True
