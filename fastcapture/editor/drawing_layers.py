"""Editable pixel selections and stacking operations shared by both editor pages."""
import base64
from hashlib import sha256
from PySide6.QtCore import Qt,QRectF
from PySide6.QtGui import QImage,QPainter


def pixel_digest(image):
    rgba=image.convertToFormat(QImage.Format_ARGB32_Premultiplied)
    return sha256(rgba.constBits()).hexdigest()


def region_geometry(path):
    # Store the path commands along with their control points to preserve curves and holes.
    elements=[path.elementAt(i) for i in range(path.elementCount())]
    return dict(points=[[e.x,e.y] for e in elements],path_types="".join("MLCD"[e.type.value] for e in elements),
                winding=path.fillRule()==Qt.WindingFill)

def selection_layer(marks,path):
    if path.isEmpty():return None
    return dict(kind="region",**region_geometry(path),color="#ef543f",width=1,no_outline=True,
                region_number=1+max((m.get("region_number",0) for m in marks),default=0))

def selection_pixels(image,marks,path):
    from fastcapture.documents.document import flatten,png
    from fastcapture.editor.drawing import bitmap_mark
    box=path.boundingRect().toAlignedRect().intersected(image.rect())
    if box.isEmpty():return None
    source=flatten(image,marks).copy(box)
    local=path.translated(-box.x(),-box.y())
    mask=QImage(box.size(),QImage.Format_ARGB32_Premultiplied)
    mask.fill(Qt.transparent)
    with QPainter(mask) as painter:
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillPath(local,Qt.white)
    # Keep geometry even when the selected pixels are fully transparent.
    piece=source.convertToFormat(QImage.Format_ARGB32_Premultiplied)
    with QPainter(piece) as painter:
        painter.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        painter.drawImage(0,0,mask)
    mark=bitmap_mark(piece,box.x(),box.y())
    mark["selection_shape"]=base64.b64encode(png(mask)).decode("ascii")
    mark["region_number"]=1+max((m.get("region_number",0) for m in marks),default=0)
    # Opaque screenshots composite identically without hashing the region on every repaint.
    if source.hasAlphaChannel():
        rgba=source.convertToFormat(QImage.Format_RGBA8888)
        alpha=rgba.constBits()[3::4].tobytes()
        if alpha.count(255)!=len(alpha):mark["selection_source"]=pixel_digest(source)
    return mark


def apply_region_pixels(canvas,marks,patch,box):
    from fastcapture.editor.drawing import bitmap_mark
    from fastcapture.documents.document import bitmap_data,png
    updated=bitmap_mark(patch,box.x(),box.y())
    layers=list(marks)
    for i,mark in enumerate(layers):
        if mark is canvas.region_layer and mark["kind"]=="bitmap":
            # Filling or blurring the active region edits that layer, even after stretching it.
            layer=dict(mark,png=updated["png"],points=updated["points"])
            layer.pop("selection_source",None)
            mask=bitmap_data(mark["selection_shape"])
            if mask.size()!=patch.size():
                scaled=mask.scaled(patch.size(),Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
                layer["selection_shape"]=base64.b64encode(png(scaled)).decode("ascii")
            layers[i]=layer
            return layers,layer
    return layers+[updated],canvas.region_layer


def transform_layer(canvas,image,marks,path,transform,copy):
    from fastcapture.documents.document import crop_document
    index=next((i for i,m in enumerate(marks) if m is canvas.region_layer),None)
    mark=selection_pixels(image,marks,path) if copy else (marks[index] if index is not None else None)
    if mark is None:return None
    dest=transform.map(path)
    frame=image.rect().united(dest.boundingRect().toAlignedRect())
    if frame.width()*frame.height()>max(64000000,image.width()*image.height()):return None
    from PySide6.QtCore import QPointF
    moved=dict(mark,points=[list(transform.map(QPointF(*point)).toTuple()) for point in mark["points"]])
    layers=list(marks)
    if copy or index is None:
        if copy:moved["region_number"]=1+max((m.get("region_number",0) for m in marks),default=0)
        index=len(layers)
        layers.append(moved)
    else:layers[index]=moved
    if frame!=image.rect():image,layers=crop_document(image,layers,frame)
    return image,layers,index,dest.translated(-frame.x(),-frame.y())


def hit_layers(marks,point):
    from fastcapture.editor.canvas import object_outline
    hit=QRectF(point.x()-2,point.y()-2,4,4)
    return [i for i in reversed(range(len(marks))) if object_outline(marks[i]).intersects(hit)]


def layer_menu(menu,marks,hits,selected,choose,commit):
    """Addresses use stack indices so even two identical, coincident layers stay distinct."""
    from fastcapture.editor.drawing import TOOL_NAMES
    from fastcapture.ui.icons import icon
    def label(i):
        m=marks[i]
        if "region_number" in m:name="选区 "+str(m.get("region_number",i+1))
        else:
            name=TOOL_NAMES.get(m.get("source_tool",m.get("preset",m["kind"])),"图片")
            detail=m.get("text","").splitlines() or [m.get("fill") or m.get("color","")]
            name+=" "+detail[0][:16]
        return f"第 {i+1} 层 · {name}"
    ids=sorted(set(selected),reverse=True)
    if len(hits)>1:
        pick=menu.addMenu(icon("move"),"选择重叠图层")
        for i in hits:pick.addAction(label(i),lambda checked=False,i=i:choose(i,{i}))
        pick.addAction("选中此处所有图层",lambda:choose(hits[0],set(hits)))
    targets=ids or hits[:1]
    if not targets:return
    stack=menu.addMenu(icon("combine"),"图层顺序")
    def reorder(i,destination):
        order=list(range(len(marks)))
        order.pop(i)
        order.insert(destination,i)
        commit([marks[j] for j in order],order.index(i),{order.index(j) for j in targets})
    for i in targets:
        sub=stack.addMenu(label(i)) if len(targets)>1 else stack
        choices=[("上移一层",min(i+1,len(marks)-1)),("下移一层",max(0,i-1)),("置于顶层",len(marks)-1),("置于底层",0)]
        if len(targets)==2:
            other=next(j for j in targets if j!=i)
            choices.extend([("放到另一选中层前面",other if i<other else other+1),("放到另一选中层后面",other-1 if i<other else other)])
        for title,to in choices:
            action=sub.addAction(title,lambda checked=False,i=i,to=to:reorder(i,to))
            action.setEnabled(to!=i)
