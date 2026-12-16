from PySide6.QtCore import QEvent, Qt, QPointF, QRectF, Signal
from PySide6.QtGui import QPainter, QPixmap, QColor, QPen, QPainterPath, QBitmap, QRegion, QTransform,QPolygonF,QPainterPathStroker
from PySide6.QtWidgets import QGraphicsScene, QGraphicsView, QInputDialog
from fastcapture.documents.document import draw_mark, mark_bounds, flatten, EFFECTS, bitmap_data,SYMBOLS,CALLOUTS,symbol_path,curved_text,callout_path,text_path,text_transform
from functools import lru_cache
import fastcapture.editor.draw_styles as ds

def paint_rotation_guides(painter,box):
    # The editor and browser both draw level guides over their rotated image.
    for color,width in ((QColor(0,0,0,135),3),(QColor(255,255,255,215),1)):
        painter.setPen(QPen(color,width))
        for fraction in (1/3,2/3):
            x=box.left()+box.width()*fraction
            y=box.top()+box.height()*fraction
            painter.drawLine(QPointF(x,box.top()),QPointF(x,box.bottom()))
            painter.drawLine(QPointF(box.left(),y),QPointF(box.right(),y))

@lru_cache(maxsize=4)
def bitmap_contour(encoded):
    image=bitmap_data(encoded)
    path=QPainterPath()
    if image.hasAlphaChannel():
        mask=image.createAlphaMask(Qt.ThresholdDither)
        path.addRegion(QRegion(QBitmap.fromImage(mask)))
        path=path.simplified()
    if path.isEmpty():
        path.addRect(QRectF(image.rect()))
    return path,image.size()

def object_outline(mark):
    # A hidden layer must pass pointer hits through to the next visible object.
    if not mark.get("visible",True):
        return QPainterPath()
    box=mark_bounds(mark)
    kind=mark["kind"]
    if "stretch" in mark or "matrix" in mark:
        return text_transform(mark).map(object_outline({k:v for k,v in mark.items() if k not in ("stretch","matrix")}))
    if kind=="rect" and mark.get("geometry_style") in ("三角形","菱形","六边形"):
        return ds.geometric_path(mark["geometry_style"],box)
    if kind=="region":
        from fastcapture.documents.document import region_path
        return region_path(mark)
    if kind in ("bitmap","cutmask"):
        path,size=bitmap_contour(mark.get("selection_shape",mark["png"]))
        return QTransform.fromTranslate(box.x(),box.y()).scale(box.width()/size.width(),box.height()/size.height()).map(path)
    pts=QPolygonF([QPointF(*pt) for pt in mark["points"]])
    a,b=pts[0],pts[-1]
    path=QPainterPath()
    if kind in ds.LINE and ("line_start" in mark or kind=="fancy"):
        center,caps=ds.line_shapes(mark)
        stroke=QPainterPathStroker()
        stroke.setWidth(mark["width"]+2*mark.get("outer_width",0))
        stroke.setCapStyle(Qt.RoundCap)
        path=stroke.createStroke(center)
        for cap,_ in caps: path=path.united(cap).united(stroke.createStroke(cap))
        return path
    if "bracket_shape" in mark:
        stroke=QPainterPathStroker();stroke.setWidth(mark["width"]+2*mark.get("outer_width",0))
        return stroke.createStroke(ds.bracket_path(mark,a,b))
    if kind in ("highlight","blur","mosaic") and "area_shape" in mark:return ds.area_path(mark,box)
    if kind=="number" and "badge" in mark:return ds.badge_path(mark["badge"],box)
    if kind=="polygon" and mark.get("smooth_path"):return ds.line_path(mark)
    if kind in SYMBOLS: path=symbol_path(kind,a,b,mark)
    elif kind in CALLOUTS: return callout_path(kind,box.adjusted(0,0,0,-14),box,mark.get("box_round",True))
    elif kind=="number" and mark.get("step_shape")!="方形" or kind in ("ellipse","lens"): path.addEllipse(box)
    elif kind in ("rounded","rect") and mark.get("round_rect",kind=="rounded"):
        r=mark.get("radius",min(14,box.width()/4,box.height()/4))
        path.addRoundedRect(box,min(r,box.width()/2),min(r,box.height()/2))
    elif kind=="polygon":
        path.addPolygon(pts)
        path.closeSubpath()
    elif kind=="curvetext" and not mark.get("text_bg"): return curved_text(mark)
    elif kind=="text" and not mark.get("text_bg"):
        align={"居中":Qt.AlignHCenter,"右对齐":Qt.AlignRight}.get(mark.get("alignment"),Qt.AlignLeft)
        return text_path(mark,box,align)
    elif kind in ("pen","eraser","marker","line","polyline","elbow","arrow","doublearrow","dimension","curve"):
        path.moveTo(a)
        if kind=="elbow": path.lineTo(QPointF(b.x(),a.y()) if mark.get("horizontal_first") else QPointF(a.x(),b.y()))
        if kind=="curve":
            for i in range(1,len(pts)-1): path.quadTo(pts[i],(pts[i]+pts[i+1])/2)
        else:
            for pt in list(pts)[1:-1]: path.lineTo(pt)
        path.lineTo(b)
    else: path.addRect(box)
    if kind in ("pen","eraser","marker","line","polyline","elbow","curve","arrow","doublearrow","dimension","brace","bracket","check","cross"):
        stroke=QPainterPathStroker()
        stroke.setWidth(mark["width"])
        stroke.setCapStyle(Qt.RoundCap)
        path=stroke.createStroke(path)
        if kind in ("arrow","doublearrow","dimension"):
            from math import atan2,sin,cos
            length=max(9,mark["width"]*4)*mark.get("head_scale",100)/100
            for tail,tip in ([(a,b)] if kind=="arrow" else [(a,b),(b,a)]):
                angle=atan2(tip.y()-tail.y(),tip.x()-tail.x())
                head=QPainterPath()
                head.addPolygon(QPolygonF([tip,*[tip-QPointF(cos(angle+t),sin(angle+t))*length for t in (-.46,.46)]]))
                path=path.united(head)
    return path

def handle_box(mark):
    box=mark_bounds(mark)
    if box.width()<1 or box.height()<1:
        box=box.united(object_outline(mark).boundingRect())
        if box.width()<1: box.adjust(-.5,0,.5,0)
        if box.height()<1: box.adjust(0,-.5,0,.5)
    return box

def expanded_frame(image,mark):
    outline=object_outline(mark).boundingRect()
    if mark["kind"] in {"rect","ellipse","rounded","polygon","blockarrow","star","lens"}|CALLOUTS and not mark.get("no_outline"):
        pad=mark["width"]/2
        outline=outline.adjusted(-pad,-pad,pad,pad)
    if mark.get("text_edge"):
        pad=max(1,mark.get("font_size",24)/24)
        outline=outline.adjusted(-pad,-pad,pad,pad)
    if mark.get("shadow"):
        offset=mark.get("shadow_offset",3)
        soft=mark.get("softness",0)*2
        outline=outline.united(outline.translated(mark.get("shadow_x",offset),mark.get("shadow_y",offset)).adjusted(-soft,-soft,soft,soft))
    return image.rect().united(outline.toAlignedRect())

def handles(box):
    c=box.center()
    return [box.topLeft(),QPointF(c.x(),box.top()),box.topRight(),QPointF(box.right(),c.y()),
            box.bottomRight(),QPointF(c.x(),box.bottom()),box.bottomLeft(),QPointF(box.left(),c.y())]

HANDLE_SIDES=("lt","t","rt","r","rb","b","lb","l")

def hit_handle(view,box,pos):
    distances=[(view.mapFromScene(p)-pos).manhattanLength() for p in handles(box)]
    i=min(range(8),key=distances.__getitem__)
    # Keep the middle of a tiny selection available for moving it.
    scale=view.zoom_factor()
    if distances[i]<=min(8,max(1,min(box.width(),box.height())*scale*.28)): return i

def rotation_handles(view,box):
    # Put rotation just outside each scale handle at a constant screen distance.
    from math import hypot
    for point in handles(box)[::2]:
        v=point-box.center()
        yield point+v*(12/(max(.001,hypot(v.x(),v.y()))*view.zoom_factor()))

def transform_handle(view,box,pos):
    index=hit_handle(view,box,pos)
    if index is not None:return index
    if any((view.mapFromScene(p)-pos).manhattanLength()<=6 for p in rotation_handles(view,box)):
        return "rotate"

def corner_transform(box,handle,start,end):
    if handle!="rotate":return resize_transform(box,handle,end-start)
    from math import atan2,degrees
    center=box.center()
    a,b=start-center,end-center
    angle=degrees(atan2(b.y(),b.x())-atan2(a.y(),a.x()))
    return QTransform().translate(center.x(),center.y()).rotate(angle).translate(-center.x(),-center.y())

def transform_object(mark,transform):
    # Keep original geometry editable. Compose the scene transform around its relocated anchor.
    if mark["kind"]=="region":
        return dict(mark,points=[list(transform.map(QPointF(*pt)).toTuple()) for pt in mark["points"]])
    anchor=QPointF(*mark["points"][0])
    delta=transform.map(anchor)-anchor
    matrix=text_transform(mark)*transform
    result=dict(mark,points=[[x+delta.x(),y+delta.y()] for x,y in mark["points"]],
                matrix=[matrix.m11(),matrix.m12(),matrix.m21(),matrix.m22()])
    result.pop("stretch",None)
    result.pop("selection_source",None)  # A rotated selection snapshot no longer matches its original pixels.
    return result

def resize_transform(box,handle,delta):
    side=HANDLE_SIDES[handle]
    fixed=handles(box)[(handle+4)%8]
    sx=max(1,box.width()+(-delta.x() if "l" in side else delta.x()))/box.width() if box.width() and ("l" in side or "r" in side) else 1
    sy=max(1,box.height()+(-delta.y() if "t" in side else delta.y()))/box.height() if box.height() and ("t" in side or "b" in side) else 1
    return QTransform().translate(fixed.x(),fixed.y()).scale(sx,sy).translate(-fixed.x(),-fixed.y())

def draw_handles(p,view,box,rotation=True):
    r=2.5/view.zoom_factor()
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(view.palette().link())
    for pt in handles(box): p.drawRect(QRectF(pt.x()-r,pt.y()-r,r*2,r*2))
    if rotation:
        pen=QPen(view.palette().link(),1)
        pen.setCosmetic(True)
        p.setPen(pen)
        p.setBrush(view.palette().window())
        for pt in rotation_handles(view,box):p.drawEllipse(pt,r,r)
    p.restore()

def paint_selection(painter,path,tint=False,*,backdrop=None,line_width=0):
    """Draw selection feedback on the viewport without modifying document pixels."""
    from PySide6.QtGui import QGuiApplication
    color=QGuiApplication.palette().link().color()
    color.setAlpha(128)
    if backdrop is not None:
        # Dim only the surrounding image, so an irregular selection remains visible at zero width.
        outside=QPainterPath()
        outside.addRect(QRectF(backdrop))
        painter.fillPath(outside.subtracted(path),QColor(0,0,0,36))
        if path == outside:
            # A full-image mask has no surrounding pixels to dim. Inset the guide by half a
            # device pixel so all four edges remain visible even when the image fits exactly.
            transform = painter.deviceTransform()
            sx = (transform.m11()**2 + transform.m12()**2)**0.5
            sy = (transform.m21()**2 + transform.m22()**2)**0.5
            if sx and sy:
                box = QRectF(backdrop)
                dx, dy = min(0.5/sx, box.width()/2), min(0.5/sy, box.height()/2)
                painter.save()
                painter.setRenderHint(QPainter.Antialiasing, False)
                painter.setBrush(Qt.NoBrush)
                for ink, style in ((Qt.black, Qt.SolidLine), (Qt.white, Qt.DashLine)):
                    painter.setPen(QPen(ink, 0, style, Qt.FlatCap))
                    painter.drawRect(box.adjusted(dx, dy, -dx, -dy))
                painter.restore()
    if tint:
        painter.fillPath(path,color)
    if line_width>0:
        pen=QPen(color,line_width,Qt.PenStyle.DashLine,Qt.FlatCap)
        pen.setCosmetic(True)
        painter.strokePath(path,pen)


class Canvas(QGraphicsView):
    objectSelectionChanged = Signal()
    operationFinished = Signal()
    navigate = Signal(int)
    zoomed = Signal()
    edit = Signal(object)
    crop = Signal(str,object)
    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.item = self.scene().addPixmap(QPixmap())
        self.item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self.setBackgroundBrush(self.palette().window())
        self.setTransformationAnchor(self.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(self.ViewportAnchor.AnchorViewCenter)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setFrameShape(self.Shape.NoFrame)
        self.image = None
        self.marks = []
        self.color, self.width_px = "#ef543f", 4
        self.draft = None
        self._selected = -1
        self.start = None
        self.fit_mode = True
        self.wheel_total = 0
        self.outlined_mark=None
        self.set_tool("browse")

    @property
    def selected(self):
        return self._selected

    @selected.setter
    def selected(self,index):
        if index!=self._selected:
            self._selected=index
            self.objectSelectionChanged.emit()

    def set_tool(self,tool):
        self.handle=self.resize_base=None
        self.tool = tool
        self.draft = self.start = None
        self.selected = -1
        self.setDragMode(self.DragMode.ScrollHandDrag if tool=="browse" else self.DragMode.NoDrag)
        # Idle browsing and object selection use the Windows arrow; dragging can still pan.
        self.viewport().setCursor(Qt.CursorShape.ArrowCursor if tool in ("browse","move") else Qt.CursorShape.CrossCursor)
        self.viewport().update()

    def display(self,image,marks,reset=False):
        self.image,self.marks = image,marks
        # Cache the committed composition, including pixel effects, at image resolution.
        self.item.setPixmap(QPixmap.fromImage(flatten(image,marks)))
        self.setSceneRect(QRectF(image.rect()))
        self.draft = self.start = None
        self.selected = -1
        if reset or self.fit_mode:
            self.fit()
        self.viewport().update()

    def fit(self):
        self.fit_mode = True
        self.resetTransform()
        if self.image is not None:
            w,h = self.viewport().width()-4,self.viewport().height()-4
            factor = min(1,max(.001,w/self.image.width()),max(.001,h/self.image.height()))
            self.scale(factor,factor)
            self.centerOn(self.sceneRect().center())
        self.zoomed.emit()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if getattr(self,"fit_mode",False):
            self.fit()

    def zoom_factor(self):
        # View rotation changes the X component, while the length of the axis stays constant.
        from math import hypot
        transform=self.transform()
        return hypot(transform.m11(),transform.m12())

    def zoom(self,multiplier):
        self.fit_mode = False
        before = self.zoom_factor()
        after = max(.01,min(32,before*multiplier))
        self.scale(after/before,after/before)
        self.zoomed.emit()

    def wheelEvent(self,event):
        delta = event.angleDelta().y()
        if not delta and not event.pixelDelta().isNull():
            delta = event.pixelDelta().y()*3
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.wheel_total = 0
            if delta:
                self.zoom(1.2**(max(-1200,min(1200,delta))/120))
        else:
            self.wheel_total += delta
            steps = int(self.wheel_total/120)
            self.wheel_total -= steps*120
            if steps:
                self.navigate.emit(-steps)
        event.accept()

    def selection_outline(self,mark):
        if self.outlined_mark is not mark:
            self.outlined_mark=mark
            self.cached_outline=object_outline(mark)
        return self.cached_outline

    def drawForeground(self,p,rect):
        if self.draft:
            if self.tool in ("crop","pixel"):
                region=QPainterPath()
                region.addRect(mark_bounds(self.draft))
                paint_selection(p,region,backdrop=self.image.rect())
            elif self.tool=="move" or self.draft["kind"] in EFFECTS or self.draft.get("brush_effect","无")!="无":
                marks = list(self.marks)
                if self.tool=="move":
                    marks[self.selected] = self.draft
                else:
                    marks.append(self.draft)
                p.fillRect(self.sceneRect(),self.backgroundBrush())
                frame=expanded_frame(self.image,self.draft) if self.tool=="move" else self.image.rect()
                if frame!=self.image.rect() and frame.width()*frame.height()<=max(64000000,self.image.width()*self.image.height()):
                    from fastcapture.documents.document import crop_document
                    base,shifted=crop_document(self.image,marks,frame)
                    p.drawImage(frame.topLeft(),flatten(base,shifted))
                else: p.drawImage(0,0,flatten(self.image,marks))
            else:
                draw_mark(p,self.draft)
        if self.tool=="move" and 0<=self.selected<len(self.marks):
            current=self.draft or self.marks[self.selected]
            paint_selection(p,self.selection_outline(current),line_width=0 if current['kind']=='region' else 1)
            draw_handles(p,self,handle_box(current))
            if current.get("three_point_arc"):
                p.save()
                p.setBrush(self.palette().highlight())
                p.setPen(Qt.NoPen)
                for xy in current["points"]:
                    pt=text_transform(current).map(QPointF(*xy))
                    p.drawEllipse(pt,3/self.zoom_factor(),3/self.zoom_factor())
                p.restore()

    def position(self,event):
        p = self.mapToScene(event.position().toPoint())
        if self.tool=="move" and self.start is not None: return list(p.toTuple())
        return [max(0,min(self.image.width()-1,p.x())),max(0,min(self.image.height()-1,p.y()))]

    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type()==QEvent.PaletteChange:
            self.setBackgroundBrush(self.palette().window())

    def new_mark(self,point,text=""):
        # The drawing workspace extends the same object with its current style.
        return dict(kind=self.tool,points=[point,point],color=self.color,width=self.width_px,text=text)

    def start_object_resize(self,event):
        if self.tool!="move" or self.selected<0 or event.button()!=Qt.LeftButton: return False
        current=self.marks[self.selected]
        index=transform_handle(self,handle_box(current),event.position().toPoint())
        if current.get("three_point_arc") and index not in (0,2,4,6,"rotate"):
            local=text_transform(current)
            for i,pt in enumerate(current["points"]):
                if (self.mapFromScene(local.map(QPointF(*pt)))-event.position().toPoint()).manhattanLength()<=6:
                    index=("node",i)
                    break
        if index is None: return False
        self.handle=index
        self.resize_base=current
        self.start=list(self.mapToScene(event.position().toPoint()).toTuple())
        return True

    def mousePressEvent(self,e):
        if self.tool=="browse" or e.button()!=Qt.MouseButton.LeftButton:
            return super().mousePressEvent(e)
        point = self.position(e)
        if not self.sceneRect().contains(self.mapToScene(e.position().toPoint())):
            return
        self.start = point
        if self.tool == "move":
            self.selected = next((i for i in reversed(range(len(self.marks))) if object_outline(self.marks[i]).intersects(QRectF(point[0]-2,point[1]-2,4,4))),-1)
            self.viewport().update()
            return
        text = ""
        # Curved text uses the same placement gesture and editable text payload.
        if self.tool in ("text","callout","ovalcallout","curvetext"):
            text,ok = QInputDialog.getMultiLineText(self,"文字标注","文字")
            if not ok or not text:
                self.start = None
                self.operationFinished.emit()
                return
        elif self.tool == "number":
            text = str(1+max((int(m["text"]) for m in self.marks if m["kind"]=="number" and m["text"].isascii() and m["text"].isdigit() and len(m["text"])<9),default=0))
        self.draft = self.new_mark(point,text)
        if self.tool in ("text","number","callout","ovalcallout","curvetext"):
            self.edit.emit(self.marks+[self.draft])
        self.viewport().update()

    def mouseMoveEvent(self,e):
        if self.start is None:
            return super().mouseMoveEvent(e)
        point = self.position(e)
        if self.handle is not None:
            orig=self.resize_base
            delta=QPointF(*point)-QPointF(*self.start)
            box=handle_box(orig)
            if delta.isNull():
                self.draft=None
                self.viewport().update()
                return
            if not isinstance(self.handle,tuple) and (self.handle=="rotate" or "matrix" in orig):
                self.draft=transform_object(orig,corner_transform(box,self.handle,QPointF(*self.start),QPointF(*point)))
                self.viewport().update()
                return
            if isinstance(self.handle,tuple):
                # Map node drags back into the arc's original coordinate system.
                local=text_transform(orig)
                points=[list(pt) for pt in orig["points"]]
                i=self.handle[1]
                points[i]=list(local.inverted()[0].map(QPointF(*point)).toTuple())
                if i==0:
                    # The transform pivots on the first node. Keep the other nodes fixed in scene space.
                    shift=QPointF(*point)-local.map(QPointF(*orig["points"][0]))
                    points=[[x+shift.x()-(points[0][0]-orig["points"][0][0]),y+shift.y()-(points[0][1]-orig["points"][0][1])] for x,y in points]
                self.draft=dict(orig,points=points)
                self.viewport().update()
                return
            t=resize_transform(box,self.handle,delta)
            coords=[list(t.map(QPointF(*pt)).toTuple()) for pt in orig["points"]]
            self.draft=dict(orig,points=coords)
            if orig["kind"] in CALLOUTS|{"text","curvetext","number","blockarrow"} or "stretch" in orig or mark_bounds(orig).isEmpty():
                # Text and thick arrows derive their breadth from style, not their endpoints.
                # Store the affine scale around the new anchor without scaling the source geometry twice.
                dx,dy=coords[0][0]-orig["points"][0][0],coords[0][1]-orig["points"][0][1]
                self.draft["points"]=[[x+dx,y+dy] for x,y in orig["points"]]
                sx,sy=orig.get("stretch",(1,1))
                self.draft["stretch"]=[min(100000,sx*t.m11()),min(100000,sy*t.m22())]
        elif self.tool=="move" and self.selected>=0:
            orig = self.marks[self.selected]
            self.draft = dict(orig,points=[[x+point[0]-self.start[0],y+point[1]-self.start[1]] for x,y in orig["points"]])
        elif self.draft:
            if self.tool in ("pen","eraser","marker"):
                self.draft["points"].append(point)
            else:
                self.draft["points"][-1] = point
        self.viewport().update()

    def mouseReleaseEvent(self,e):
        if self.start is None or e.button()!=Qt.MouseButton.LeftButton:
            super().mouseReleaseEvent(e)
            if self.tool=="browse":
                self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
            return
        self.mouseMoveEvent(e)
        mark = self.draft
        self.start = self.draft = None
        self.handle=self.resize_base=None
        if mark and self.tool in ("crop","pixel"):
            box = mark_bounds(mark).toAlignedRect().intersected(self.image.rect())
            if box.width()>1 and box.height()>1:
                self.crop.emit(self.tool,box)
        elif mark and self.tool=="move" and mark!=self.marks[self.selected]:
            idx = self.selected
            self.edit.emit(self.marks[:idx]+[mark]+self.marks[idx+1:])
            self.selected = idx
        elif mark and self.tool!="move":
            self.edit.emit(self.marks+[mark])
        self.viewport().update()

    def keyPressEvent(self,event):
        if event.key()==Qt.Key.Key_Delete and self.selected >= 0:
            i = self.selected
            self.edit.emit(self.marks[:i]+self.marks[i+1:])
        elif event.key()==Qt.Key.Key_Escape:
            self.set_tool("browse")
        else:
            super().keyPressEvent(event)

