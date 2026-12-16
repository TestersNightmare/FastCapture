"""Image-coordinate selections shared by editor commands and the viewport."""
from fastcapture.ui.i18n import tr
from PySide6.QtCore import Qt, QPointF, QRectF, Signal, QEvent
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QTransform, QPen
from math import sin,cos,pi
from fastcapture.editor.canvas import Canvas,paint_selection,hit_handle,transform_handle,corner_transform,resize_transform,draw_handles,HANDLE_SIDES,handle_box
from fastcapture.capture.freehand import freehand_path

SHAPES = {"select_rect":"矩形选区", "select_round":"圆角矩形选区", "select_ellipse":"椭圆选区",
          "select_free":"自由手绘选区", "select_polygon":"多边形选区"}
ARGB = QImage.Format.Format_ARGB32_Premultiplied

POLYGONS=("自由多边形","三角形","菱形","梯形","五边形","六边形","五角星")

def preset_polygon(box,name,regular=False,anchor=None):
    if name=="菱形":
        points=[(.5,0),(1,.5),(.5,1),(0,.5)]
    elif name=="梯形" and regular:
        points=[(0,0),(1,0),(1,1),(0,1)]
    elif name=="梯形":
        points=[(.25,0),(.75,0),(1,1),(0,1)]
    else:
        count={"三角形":3,"五边形":5,"六边形":6,"五角星":10}[name]
        points=[]
        for i in range(count):
            angle=2*pi*i/count-pi/2
            radius=.382 if name=="五角星" and i%2 else 1
            points.append((radius*cos(angle),radius*sin(angle)))
    # Normalize each silhouette so its extents match the user's drag box.
    xs,ys=zip(*points)
    left,top=min(xs),min(ys)
    width,height=max(xs)-left,max(ys)-top
    if regular:
        # A uniform scale preserves real side lengths, including a triangle's non-square bounds.
        scale=min(box.width()/width,box.height()/height)
        w,h=width*scale,height*scale
        x=box.right()-w if anchor is not None and anchor.x()==box.right() else box.left()
        y=box.bottom()-h if anchor is not None and anchor.y()==box.bottom() else box.top()
        box=QRectF(x,y,w,h)
    path=QPainterPath()
    for i,(x,y) in enumerate(points):
        pt=QPointF(box.left()+(x-left)*box.width()/width,
                   box.top()+(y-top)*box.height()/height)
        if i: path.lineTo(pt)
        else: path.moveTo(pt)
    path.closeSubpath()
    return path

def rectangle(rect):
    path = QPainterPath()
    path.addRect(QRectF(rect))
    return path

def extract(image, path):
    if path.isEmpty():
        return image
    box = path.boundingRect().toAlignedRect().intersected(image.rect())
    out = QImage(box.size(), ARGB)
    out.fill(Qt.GlobalColor.transparent)
    with QPainter(out) as p:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(-box.topLeft())
        p.setClipPath(path)
        p.drawImage(0, 0, image)
    return out

def replace(image, path, patch=None):
    out = image.convertToFormat(ARGB)
    with QPainter(out) as p:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not path.isEmpty():
            p.setClipPath(path)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        if patch is None:
            p.fillRect(out.rect(), Qt.GlobalColor.transparent)
        else:
            p.drawImage(0, 0, patch)
    return out

def transform_pixels(image,path,transform,copy=False,outline_only=False):
    # Keep alpha outside an irregular selection and grow to the rectangular union in one transaction.
    dest=transform.map(path)
    frame=image.rect().united(dest.boundingRect().toAlignedRect())
    if frame.width()*frame.height()>max(64000000,image.width()*image.height()): return None
    origin=frame.topLeft()
    patch=extract(image,path) if not outline_only else None
    source=image if copy or outline_only else replace(image,path)
    from fastcapture.documents.document import crop_document
    base=crop_document(source,[],frame)[0] if frame!=image.rect() else QImage(source)
    if base.isNull(): return None
    if patch is not None:
        with QPainter(base) as painter:
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.translate(-origin)
            painter.setTransform(transform,True)
            painter.drawImage(path.boundingRect().toAlignedRect().topLeft(),patch)
    return base,dest.translated(-origin)

class SelectionCanvas(Canvas):
    cropRequested = Signal()
    pixelsMoved = Signal(object, object, bool)
    pixelsTransformed=Signal(object,object,bool)
    selectionChanged = Signal()
    selectionCompleted = Signal()
    selectionCreated = Signal()
    def __init__(self):
        self.rotation_grid=False
        self.round_percent=36
        self.round_edit=None
        self.polygon_preset=POLYGONS[0]
        self.regular_polygon=False
        self.preview_active=False
        self.mask = QPainterPath()
        self.region_layer=None
        self.multi=set()
        self.gesture = None
        self.vertices = []
        self.outline = None
        self.drag_patch=None
        self.pan_start = None
        super().__init__()
        self.setMouseTracking(True)

    def set_tool(self, tool):
        self.multi.clear()
        if tool in SHAPES:
            self.last_shape=tool
        self.trim_side=None
        self.trim_box=None
        self.gesture = self.outline = None
        self.drag_patch=None
        self.vertices = []
        super().set_tool(tool)
        if tool=="browse":
            # Inside the image a plain left drag selects; right drag still pans.
            self.setDragMode(self.DragMode.NoDrag)

    def select_all(self):
        self.set_mask(rectangle(self.sceneRect()))

    def set_mask(self, path=None,round_edit=None):
        if (path is None or path.isEmpty()) and self.region_layer is not None and self.selected>=0:
            if self.selected<len(self.marks) and self.marks[self.selected] is self.region_layer:
                self.selected=-1
        self.region_layer=None
        self.round_edit=round_edit
        self.mask = QPainterPath(path) if path else QPainterPath()
        # Boolean intersections flatten curves in Qt. Clip only when pixels actually lie outside.
        if not self.mask.isEmpty() and not self.sceneRect().contains(self.mask.boundingRect()):
            self.mask=self.mask.intersected(rectangle(self.sceneRect()))
        self.outline = None
        self.selectionChanged.emit()
        self.viewport().update()

    def rounded_path(self,box):
        radius=min(box.width(),box.height())*self.round_percent/200
        path=QPainterPath()
        path.addRoundedRect(box,radius,radius)
        return path

    def set_round_percent(self,value):
        self.round_percent=value
        if self.round_edit is not None:
            box,base=self.round_edit
            path=base.united(self.rounded_path(box))
            layer=self.region_layer
            rounded=self.round_edit
            if layer is not None and layer["kind"]=="region":
                from fastcapture.editor.drawing_layers import region_geometry
                # Adjust the existing contour in place in the layer stack, retaining its style.
                index=next(i for i,m in enumerate(self.marks) if m is layer)
                replacement=dict(layer,**region_geometry(path))
                self.edit.emit(self.marks[:index]+[replacement]+self.marks[index+1:])
                self.set_mask(path,rounded)
                self.region_layer=replacement
                self.selected=index
            else:
                self.set_mask(path,rounded)

    def set_polygon_preset(self,name):
        self.polygon_preset=name
        # A half-finished custom polygon must not carry its vertices into a new preset.
        self.set_tool("select_polygon")

    def display(self, image, marks, reset=False):
        # Selections belong to one document and coordinate system.
        self.trim_side=self.trim_box=None
        self.multi.clear()
        if not any(m is self.region_layer for m in marks):self.region_layer=None
        clear = reset or self.image is None or self.image.size() != image.size()
        super().display(image, marks, reset)
        if clear:
            self.set_mask()

    def at(self, event):
        pt = self.mapToScene(event.position().toPoint())
        if self.gesture in ("resize","move","copy","outline"): return pt
        return QPointF(max(0,min(pt.x(),self.image.width())), max(0,min(pt.y(),self.image.height())))

    def drawForeground(self, painter, rect):
        if self.preview_active:
            if self.rotation_grid:
                box=self.sceneRect()
                painter.save()
                painter.setClipRect(box)
                # A stationary rule-of-thirds grid stays legible over both light and dark images.
                for color,style in ((QColor(0,0,0,145),Qt.SolidLine),(QColor(255,255,255,225),Qt.DashLine)):
                    pen=QPen(color,1,style)
                    pen.setCosmetic(True)
                    painter.setPen(pen)
                    painter.setBrush(Qt.NoBrush)
                    painter.drawRect(box)
                    for part in (1/3,2/3):
                        x=box.left()+part*box.width()
                        y=box.top()+part*box.height()
                        painter.drawLine(QPointF(x,box.top()),QPointF(x,box.bottom()))
                        painter.drawLine(QPointF(box.left(),y),QPointF(box.right(),y))
                painter.restore()
            elif not self.mask.isEmpty() and self.sceneRect()==QRectF(self.image.rect()):
                paint_selection(painter,self.mask,backdrop=self.image.rect())
            return
        super().drawForeground(painter, rect)
        from fastcapture.editor.canvas import object_outline
        for i in self.multi-{self.selected}:
            if 0<=i<len(self.marks):
                mark=self.marks[i]
                paint_selection(painter,object_outline(mark),line_width=0 if mark['kind']=='region' else 1)
        if self.can_trim():
            self.draw_trim(painter)
        path=self.outline if self.outline is not None else self.mask
        if self.drag_patch is not None and self.gesture in ("move","copy","resize"):
            # Preview the rectangular union and the same alpha-masked patch that release will commit.
            frame=self.sceneRect().united(path.boundingRect())
            painter.fillPath(rectangle(frame).subtracted(rectangle(self.sceneRect())),Qt.white)
            origin=self.mask.boundingRect().toAlignedRect().topLeft()
            painter.save()
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.setTransform(self.drag_transform,True)
            painter.drawImage(origin,self.drag_patch)
            painter.restore()
        if not path.isEmpty():
            paint_selection(painter,path,backdrop=self.image.rect())
            if not getattr(self,"read_only",False) and not self.vertices_in_progress(): draw_handles(painter,self,path.boundingRect())

    def vertices_in_progress(self):
        return self.gesture in SHAPES or self.gesture=="polygon_preset"

    def can_trim(self):
        if getattr(self,"extend_edges",False):
            return self.image is not None and (self.tool in SHAPES or self.tool in ("browse","crop","move")) and not self.gesture and not self.draft
        return not getattr(self,"read_only",False) and self.image is not None and self.tool in ("browse","crop") and self.mask.isEmpty() and not self.gesture and not self.draft

    def trim_hit(self,pos):
        # Hit-test in viewport pixels so the handles have a useful size at every zoom level.
        if not self.can_trim(): return None
        r=self.viewportTransform().mapRect(QRectF(self.image.rect()))
        # A selection starting just inside the image must not be mistaken for a canvas resize.
        edge_width=2 if self.tool in SHAPES and r.contains(pos) else 6
        tol=min(edge_width,max(1,r.width()/4),max(1,r.height()/4))
        if not r.adjusted(-tol,-tol,tol,tol).contains(pos): return None
        x="l" if abs(pos.x()-r.left())<=tol else "r" if abs(pos.x()-r.right())<=tol else ""
        y="t" if abs(pos.y()-r.top())<=tol else "b" if abs(pos.y()-r.bottom())<=tol else ""
        return x+y or None

    def draw_trim(self,p):
        transform=self.viewportTransform()
        whole=transform.mapRect(QRectF(self.image.rect()))
        box=transform.mapRect(self.trim_box) if self.trim_box is not None else whole
        p.save()
        p.resetTransform()
        if self.trim_box is not None:
            p.fillPath(rectangle(whole).subtracted(rectangle(box)),QColor(0,0,0,100))
            # Display newly exposed canvas in the same white used when committing the resize.
            p.fillPath(rectangle(box).subtracted(rectangle(whole)),Qt.white)
        p.setPen(Qt.PenStyle.NoPen)
        # The edge remains draggable; only the eight handles and the live crop mask are visible.
        p.setBrush(self.palette().link().color())
        for x in (box.left(),box.center().x(),box.right()):
            for y in (box.top(),box.center().y(),box.bottom()):
                if x!=box.center().x() or y!=box.center().y():
                    p.drawRect(QRectF(x-2.5,y-2.5,5,5))
        if self.trim_box is not None:
            value=f"{int(self.trim_box.width())} × {int(self.trim_box.height())} px"
            badge=QRectF(8,8,p.fontMetrics().horizontalAdvance(value)+16,p.fontMetrics().height()+8)
            p.fillRect(badge,self.palette().button().color())
            p.setPen(self.palette().buttonText().color())
            p.drawText(badge,Qt.AlignmentFlag.AlignCenter,value)
        p.restore()

    def update_trim(self,event):
        delta=self.mapToScene(event.position().toPoint())-self.trim_anchor
        dx,dy=round(delta.x()),round(delta.y())
        w,h=self.image.width(),self.image.height()
        l=min(w-1,dx) if "l" in self.trim_side else 0
        r=max(1,w+dx) if "r" in self.trim_side else w
        t=min(h-1,dy) if "t" in self.trim_side else 0
        b=max(1,h+dy) if "b" in self.trim_side else h
        if not getattr(self,"extend_edges",False):
            l,t=max(0,l),max(0,t)
            r,b=min(w,r),min(h,b)
        self.trim_box=QRectF(l,t,r-l,b-t)
        self.viewport().update()

    def prepare_drag_patch(self):
        self.drag_patch=extract(self.item.pixmap().toImage(),self.mask)

    def mousePressEvent(self, event):
        if event.button()==Qt.MouseButton.RightButton:
            self.pan_start=event.position().toPoint()
            self.pan_scroll=(self.horizontalScrollBar().value(),self.verticalScrollBar().value())
            self.panned=False
            return
        left = event.button() == Qt.MouseButton.LeftButton
        mods = event.modifiers()
        scene_point=self.mapToScene(event.position().toPoint())
        hits=[]
        if left and self.tool=="move" and not getattr(self,"read_only",False):
            from fastcapture.editor.drawing_layers import hit_layers
            hits=hit_layers(self.marks,scene_point)
            if mods & Qt.ShiftModifier and hits:
                if self.selected>=0:self.multi.add(self.selected)
                hit=next((i for i in hits if i not in self.multi),hits[0])
                if hit in self.multi:self.multi.remove(hit)
                else:self.multi.add(hit)
                self.selected=hit if hit in self.multi else next(iter(self.multi),-1)
                self.viewport().update()
                event.accept()
                return
            if not hits or hits[0] not in self.multi:self.multi.clear()
            # Re-select a saved contour as a marquee so clipboard commands sample its current position.
            on_mask=(not self.mask.isEmpty() and (self.mask.contains(scene_point) or
                     transform_handle(self,self.mask.boundingRect(),event.position().toPoint()) is not None))
            # An annotation stacked above an active region can be selected where they overlap.
            if on_mask and hits and self.region_layer is not None and self.marks[hits[0]] is not self.region_layer:
                active=next((i for i,m in enumerate(self.marks) if m is self.region_layer),-1)
                if hits[0]>active and transform_handle(self,self.mask.boundingRect(),event.position().toPoint()) is None:
                    on_mask=False
            if not on_mask and not self.vertices:
                if hits and self.marks[hits[0]]["kind"]=="region" and not mods:
                    from fastcapture.documents.document import region_path
                    layer=self.marks[hits[0]]
                    self.set_mask(region_path(layer))
                    self.region_layer=layer
                    self.selected=hits[0]
                elif not self.mask.isEmpty():
                    self.set_mask()
                    self.selected=-1
        if left and not mods and not self.mask.isEmpty() and not self.vertices and not getattr(self,"read_only",False):
            handle=transform_handle(self,self.mask.boundingRect(),event.position().toPoint())
            if handle is not None:
                self.gesture="resize"
                self.mask_handle=handle
                self.anchor=scene_point
                self.update_outline(scene_point)
                event.accept()
                return
        if self.start_object_resize(event): return
        if left and not mods and (side:=self.trim_hit(event.position())):
            self.trim_side=side
            self.trim_anchor=self.mapToScene(event.position().toPoint())
            self.trim_box=QRectF(self.image.rect())
            self.setFocus()
            event.accept()
            return
        ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
        inside_selection=self.mask.contains(self.at(event)) if left and self.image is not None else False
        if not left or (self.tool not in SHAPES and self.tool not in ("browse","crop") and not (self.tool=="move" and (inside_selection or not hits))):
            return super().mousePressEvent(event)
        pt = self.at(event)
        if not self.sceneRect().contains(self.mapToScene(event.position().toPoint())):
            return super().mousePressEvent(event)
        if self.mask.contains(pt) and not mods & Qt.KeyboardModifier.ShiftModifier and not self.vertices:
            self.gesture = "copy" if ctrl and not getattr(self,"read_only",False) else "outline"
            if self.gesture=="copy":
                self.prepare_drag_patch()
        elif self.tool=="crop" and hasattr(self,"crop_shape"):
            self.gesture=self.crop_shape
        elif self.tool in SHAPES:
            constrained=bool(mods & Qt.KeyboardModifier.ShiftModifier)
            preset=self.polygon_preset!=POLYGONS[0] or (constrained and not self.vertices)
            self.gesture = "polygon_preset" if self.tool=="select_polygon" and preset else self.tool
        elif ctrl:
            self.gesture = "select_rect"
        elif not self.mask.isEmpty() and mods & Qt.KeyboardModifier.ShiftModifier:
            self.gesture = getattr(self,"last_shape","select_rect")
        else:
            self.gesture = getattr(self,"last_shape","select_rect") if self.tool=="move" else "select_rect"
            if self.gesture=="select_polygon" and self.polygon_preset!=POLYGONS[0]:
                self.gesture="polygon_preset"
        self.anchor = pt
        if self.gesture == "select_polygon" and self.vertices:
            self.vertices.append(pt)
        else:
            self.additive = self.tool!="select_polygon" and bool(mods & Qt.KeyboardModifier.ShiftModifier)
            self.vertices = [pt]
        self.update_outline(pt,mods)
        event.accept()

    def update_outline(self, pt,modifiers=Qt.NoModifier):
        self.tip=pt
        self.regular_polygon=bool(modifiers & Qt.ShiftModifier)
        if self.gesture=="resize":
            box=self.sceneRect()
            pt=QPointF(max(0,min(pt.x(),box.right())),max(0,min(pt.y(),box.bottom())))
            self.drag_transform=corner_transform(self.mask.boundingRect(),self.mask_handle,self.anchor,self.tip if self.mask_handle=="rotate" else pt)
            self.outline=self.drag_transform.map(self.mask)
        elif self.gesture in ("move","copy","outline"):
            self.move_delta=(pt-self.anchor).toPoint()
            if self.gesture=="outline": self.move_delta=self.bounded_delta(self.move_delta)
            self.drag_transform=QTransform.fromTranslate(self.move_delta.x(),self.move_delta.y())
            self.outline = self.mask.translated(self.move_delta)
        else:
            box = QRectF(self.anchor,pt).normalized()
            path = QPainterPath()
            if self.gesture == "select_ellipse":
                path.addEllipse(box)
            elif self.gesture == "select_round":
                self.round_box=box
                path=self.rounded_path(box)
            elif self.gesture=="polygon_preset":
                name=self.polygon_preset if self.polygon_preset!=POLYGONS[0] else "六边形"
                path=preset_polygon(box,name,self.regular_polygon,self.anchor)
            elif self.gesture=="select_free":
                path=freehand_path([*self.vertices,pt])
            elif self.gesture=="select_polygon":
                path.moveTo(self.vertices[0])
                for vertex in self.vertices[1:]:
                    path.lineTo(vertex)
                path.lineTo(pt)
                path.closeSubpath()
            else:
                path.addRect(box)
            self.outline = self.mask.united(path) if self.additive else path
        self.viewport().update()

    def mouseMoveEvent(self,event):
        if self.trim_side:
            self.update_trim(event)
            return
        if self.pan_start is not None:
            delta=event.position().toPoint()-self.pan_start
            if delta.manhattanLength()>3 or self.panned:
                self.panned=True
                self.horizontalScrollBar().setValue(self.pan_scroll[0]-delta.x())
                self.verticalScrollBar().setValue(self.pan_scroll[1]-delta.y())
            return
        if self.gesture:
            pt = self.at(event)
            if self.gesture == "select_free":
                self.vertices.append(pt)
            self.update_outline(pt,event.modifiers())
            return
        super().mouseMoveEvent(event)
        if not event.buttons():
            self.update_pointer(event.position(),event.modifiers())

    def viewportEvent(self,event):
        handled=super().viewportEvent(event)
        if event.type()==QEvent.Type.Enter and getattr(self,"image",None) is not None:
            self.update_pointer(event.position(),event.modifiers())
        return handled

    def update_pointer(self,pos,modifiers):
        if self.tool not in ("browse","crop","move") and self.tool not in SHAPES:
            return
        side=self.trim_hit(pos) if not modifiers else None
        cursors={"rotate":Qt.OpenHandCursor,"l":Qt.SizeHorCursor,"r":Qt.SizeHorCursor,"t":Qt.SizeVerCursor,"b":Qt.SizeVerCursor,
                 "lt":Qt.SizeFDiagCursor,"rb":Qt.SizeFDiagCursor,"rt":Qt.SizeBDiagCursor,"lb":Qt.SizeBDiagCursor}
        if not modifiers and not self.mask.isEmpty() and not getattr(self,"read_only",False):
            i=transform_handle(self,self.mask.boundingRect(),pos.toPoint())
            if i is not None: side="rotate" if i=="rotate" else HANDLE_SIDES[i]
        if self.tool=="move" and self.selected>=0 and not modifiers:
            i=transform_handle(self,handle_box(self.marks[self.selected]),pos.toPoint())
            if i is not None: side="rotate" if i=="rotate" else HANDLE_SIDES[i]
        inside=self.sceneRect().contains(self.mapToScene(pos.toPoint()))
        over_mask=self.mask.contains(self.mapToScene(pos.toPoint()))
        pointer=Qt.SizeAllCursor if over_mask else Qt.CrossCursor if inside and self.tool!="move" else Qt.ArrowCursor
        self.viewport().setCursor(cursors.get(side,pointer))
        hint="向内裁切 · 向外补白" if getattr(self,"extend_edges",False) else "向内拖动裁剪"
        self.viewport().setToolTip(tr("拖动旋转" if side=="rotate" else hint+" · 松开应用 · Esc 取消" if side else ""))

    def finish(self):
        created=self.gesture in SHAPES or self.gesture=="polygon_preset"
        edit=None
        if self.gesture=="select_round" and self.outline and not self.outline.isEmpty():
            edit=(self.round_box,QPainterPath(self.mask) if self.additive else QPainterPath())
        elif self.gesture in ("move","copy","outline") and self.round_edit:
            delta=self.outline.boundingRect().topLeft()-self.mask.boundingRect().topLeft()
            box,base=self.round_edit
            edit=(box.translated(delta),base.translated(delta))
        if self.outline!=self.mask or created:self.set_mask(self.outline,edit)
        self.vertices = []
        self.gesture = None
        self.drag_patch=None

        # Notify effects only when the whole selection gesture is complete.
        if created and not self.mask.isEmpty():self.selectionCreated.emit()
        self.selectionCompleted.emit()

    def mouseReleaseEvent(self,event):
        if self.trim_side and event.button()==Qt.MouseButton.LeftButton:
            self.update_trim(event)
            crop=self.trim_box.toRect()
            self.trim_side=self.trim_box=None
            if crop!=self.image.rect():
                self.crop.emit("crop",crop)
            self.viewport().update()
            return
        if event.button()==Qt.MouseButton.RightButton:
            self.pan_start=None
            return
        if not self.gesture or event.button()!=Qt.MouseButton.LeftButton:
            return super().mouseReleaseEvent(event)
        pt = self.at(event)
        self.update_outline(pt,event.modifiers())
        if self.gesture == "select_polygon":
            return
        if self.gesture in ("copy","outline","resize") and not self.drag_transform.isIdentity():
            gesture=self.gesture
            path=QPainterPath(self.mask)
            # Retain the editable corner radius together with the transformed selection.
            rounded=self.round_edit
            transform=self.drag_transform
            self.gesture=self.drag_patch=self.outline=None
            self.vertices=[]
            if gesture=="copy":
                self.pixelsMoved.emit(path,self.move_delta,True)
            elif self.region_layer is not None and self.region_layer["kind"]=="region":
                self.pixelsTransformed.emit(path,transform,False)
            else:
                bench=getattr(getattr(getattr(self,"panel",None),"session",None),"workbench",None)
                if bench:bench.craft.transform_selection(path,transform)
                else:self.set_mask(transform.map(path))
            if rounded and (gesture!="resize" or self.mask_handle!="rotate") and not self.mask.isEmpty():
                box,base=rounded
                dest=transform.map(path)
                delta=self.mask.boundingRect().topLeft()-dest.boundingRect().topLeft()
                if self.mask==dest.translated(delta):
                    self.round_edit=(transform.mapRect(box).translated(delta),transform.map(base).translated(delta))
            self.selectionCompleted.emit()
            self.viewport().update()
            return
        self.finish()

    def mouseDoubleClickEvent(self,event):
        if self.gesture=="select_polygon":
            self.update_outline(self.at(event))
            self.finish()
        elif self.mask.contains(self.at(event)):
            self.gesture = None
            self.cropRequested.emit()
        else:
            super().mouseDoubleClickEvent(event)

    def keyPressEvent(self,event):
        key = event.key()
        if key==Qt.Key_Shift and self.gesture=="polygon_preset":
            self.update_outline(self.tip,Qt.ShiftModifier)
        elif key==Qt.Key.Key_Escape:
            if self.trim_side:
                self.trim_side=self.trim_box=None
                self.viewport().update()
                return
            self.operationFinished.emit()
            self.set_mask()
        elif key in (Qt.Key.Key_Enter,Qt.Key.Key_Return):
            if self.gesture=="select_polygon":
                self.finish()
            elif not self.mask.isEmpty():
                self.cropRequested.emit()
        else:
            super().keyPressEvent(event)

    def keyReleaseEvent(self,event):
        if event.key()==Qt.Key_Shift and self.gesture=="polygon_preset":
            self.update_outline(self.tip)
        else:
            super().keyReleaseEvent(event)

    def bounded_delta(self,delta):
        box=self.mask.boundingRect().toAlignedRect()
        return type(delta)(max(-box.x(),min(delta.x(),self.image.width()-box.x()-box.width())),
                           max(-box.y(),min(delta.y(),self.image.height()-box.y()-box.height())))

    def nudge(self, dx, dy, resize=False):
        if self.mask.isEmpty():
            return
        t=QTransform()
        if resize:
            box=self.mask.boundingRect()
            t.translate(box.x(),box.y())
            t.scale(max(1,min(self.image.width()-box.x(),box.width()+dx))/box.width(),max(1,min(self.image.height()-box.y(),box.height()+dy))/box.height())
            t.translate(-box.x(),-box.y())
        else:
            delta=self.bounded_delta(QPointF(dx,dy))
            t.translate(delta.x(),delta.y())
        edit=None
        if self.round_edit:
            box,base=self.round_edit
            edit=(t.mapRect(box),t.map(base))
        if self.region_layer is not None and self.region_layer["kind"]=="region":
            self.pixelsTransformed.emit(self.mask,t,False)
            self.round_edit=edit
        else:
            self.set_mask(t.map(self.mask),edit)

    def wheelEvent(self,event):
        # Alt navigates open tabs, while ordinary wheel events keep the viewer's file navigation.
        delta=event.angleDelta().y()
        if event.modifiers() & Qt.KeyboardModifier.AltModifier and hasattr(self.window(),"cycle"):
            if delta:
                self.window().cycle(-1 if delta>0 else 1)
            event.accept()
        elif event.modifiers() & Qt.KeyboardModifier.ShiftModifier and delta:
            self.zoom(1.2**(max(-1200,min(1200,delta))/120))
            event.accept()
        else:
            super().wheelEvent(event)
