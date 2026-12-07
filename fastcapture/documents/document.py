import base64
import json
import math
from datetime import datetime
import fastcapture.editor.draw_styles as ds
import re
from functools import lru_cache
from pathlib import Path
from fastcapture.recording.media_tools import convert_picture

from PySide6.QtCore import Qt, QPointF, QRectF, QBuffer, QIODevice, QSaveFile
from PySide6.QtGui import (QImage, QImageReader, QImageWriter, QPainter, QColor,
                           QTransform,QPen, QFont, QPolygonF, QFontMetricsF, QPainterPath)

READ = {".bmp",".gif",".jpg",".jpeg",".jfif",".png",".ico",".tga",".tif",".tiff",".webp",".svg",".pbm",".pgm",".ppm",".pcx"}
PROJECT = ".fcimg"
FORMATS = {"PNG":"png","JPEG":"jpg","WebP":"webp","BMP":"bmp","TIFF":"tiff","GIF":"gif","PCX":"pcx","TGA":"tga","可编辑工程":"fcimg"}
KINDS = {"pen","line","arrow","rect","ellipse","highlight","text","number"}
KINDS.update({"doublearrow","polyline","polygon","rounded","marker","callout","bitmap","eraser","blur","mosaic","lens"})
KINDS.update({"region","curvetext","curve","dimension","cutmask","elbow"})
EFFECTS = {"eraser","blur","mosaic","lens","cutmask"}
SYMBOLS = {"blockarrow","star","bracket","brace","check","cross"}
KINDS.update(SYMBOLS|{"fancy"})
CALLOUTS={"callout","ovalcallout"}
KINDS.update(CALLOUTS)

def symbol_path(kind,a,b,style=None):
    # The same geometry drives rendering and selection, including arrows dragged in any direction.
    path=QPainterPath()
    dx,dy=b.x()-a.x(),b.y()-a.y()
    def point(x,y):
        return QPointF(a.x()+x*dx,a.y()+y*dy)
    if kind=="blockarrow":
        length=math.hypot(dx,dy)
        if not length:
            return path
        style=style or {}
        normal=QPointF(-dy/length,dx/length)*min(36,length*.19)*(style.get("head_width",100)/100)
        shaft=normal*(style.get("shaft_width",42)/100)
        neck=a+(b-a)*(1-style.get("head_length",36)/100)
        path.addPolygon(QPolygonF([a-shaft,neck-shaft,neck-normal,b,
                                   neck+normal,neck+shaft,a+shaft]))
        path.closeSubpath()
    elif kind=="star":
        vertices=[]
        for i in range(10):
            angle=math.pi*i/5-math.pi/2
            radius=.5 if i%2==0 else .2
            vertices.append(point(.5+radius*math.cos(angle),.5+radius*math.sin(angle)))
        path.addPolygon(QPolygonF(vertices))
        path.closeSubpath()
    elif kind=="brace":
        path.moveTo(point(1,0))
        path.cubicTo(point(.18,0),point(.8,.46),point(0,.5))
        path.cubicTo(point(.8,.54),point(.18,1),point(1,1))
    elif kind=="bracket":
        path.moveTo(point(1,0))
        for x,y in [(0,0),(0,1),(1,1)]:
            path.lineTo(point(x,y))
    elif kind=="check":
        path.moveTo(point(0,.55))
        path.lineTo(point(.32,1))
        path.lineTo(point(1,0))
    elif kind=="cross":
        path.moveTo(a)
        path.lineTo(b)
        path.moveTo(point(0,1))
        path.lineTo(point(1,0))
    return path

@lru_cache(maxsize=8)
def bitmap_data(encoded):
    image = QImage.fromData(base64.b64decode(encoded,validate=True),"PNG")
    if image.isNull():
        raise ValueError("图章图片无效")
    return image

def natural(path):
    return tuple(int(s) if i%2 else s.casefold() for i,s in enumerate(re.split(r"(\d+)",path.name)))

def siblings(path):
    try:
        files = sorted((p for p in path.parent.iterdir() if p.is_file() and p.suffix.lower() in READ), key=natural)
    except OSError:
        return [path]
    return files if path in files else [path]

def png(image):
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buf,"PNG"):
        raise ValueError("PNG 编码失败")
    return bytes(buf.data())

def checked_mark(m):
    if not isinstance(m,dict) or m.get("kind") not in KINDS:
        raise ValueError("工程中的标注类型无效")
    pts = m["points"]
    if not isinstance(pts,list) or not 1 <= len(pts) <= 500000:
        raise ValueError("标注坐标无效")
    for pair in pts:
        if len(pair)!=2 or not all(isinstance(x,(int,float)) and math.isfinite(x) and abs(x)<=1e7 for x in pair):
            raise ValueError("标注坐标越界")
    if not isinstance(m.get("width"),int) or not 1 <= m["width"] <= 200 or not QColor(m["color"]).isValid():
        raise ValueError("标注样式无效")
    if not isinstance(m.get("text",""),str):
        raise ValueError("标注文字无效")
    if not isinstance(m.get("visible",True),bool):
        raise ValueError("图层可见性无效")
    if not isinstance(m.get("line_label",""),str):
        raise ValueError("线条文字无效")
    offset=m.get("line_label_offset",[0,0])
    if not isinstance(offset,(tuple,list)) or len(offset)!=2 or not all(isinstance(v,(int,float)) and math.isfinite(v) and abs(v)<=1e7 for v in offset):
        raise ValueError("线条文字位置无效")
    # Optional drawing properties keep older .fcimg annotations readable.
    for key,low,high in (("opacity",0,100),("fill_opacity",0,100),("font_size",5,500),("bend",-170,170),("magnification",1,10),("head_scale",1,300),("radius",0,200),("shadow_offset",1,24),("step_index",0,99999)):
        if key in m and (type(m[key]) is not int or not low<=m[key]<=high):
            raise ValueError("绘图属性越界")
    if m.get("fill") and not QColor(m["fill"]).isValid():
        raise ValueError("填充颜色无效")
    for key in ("text_bg","text_edge"):
        if m.get(key) and not QColor(m[key]).isValid(): raise ValueError("文字颜色无效")
    if "stretch" in m and (len(m["stretch"])!=2 or not all(isinstance(v,(int,float)) and 0<v<=100000 for v in m["stretch"])):
        raise ValueError("缩放比例无效")
    if "matrix" in m and (not isinstance(m["matrix"],list) or len(m["matrix"])!=4 or not all(isinstance(v,(int,float)) and math.isfinite(v) and abs(v)<=100000 for v in m["matrix"])):
        raise ValueError("图层变换无效")
    if "font" in m and not isinstance(m["font"],str):
        raise ValueError("字体名称无效")
    if "region_number" in m and (type(m["region_number"]) is not int or m["region_number"]<1):
        raise ValueError("选区图层编号无效")
    if m["kind"] in ("bitmap","cutmask"):
        bitmap_data(m["png"])
        if "replacement_mask" in m and bitmap_data(m["replacement_mask"]).size()!=bitmap_data(m["png"]).size():
            raise ValueError("合并图层蒙版尺寸无效")
        if "selection_shape" in m and bitmap_data(m["selection_shape"]).size()!=bitmap_data(m["png"]).size():
            raise ValueError("选区图层蒙版尺寸无效")
    if m["kind"]=="region":
        import re
        verbs=m.get("path_types")
        if not isinstance(verbs,str) or len(verbs)!=len(pts) or not re.fullmatch(r"M(?:[ML]|CDD)*",verbs):
            raise ValueError("选区轮廓无效")
    if "three_point_arc" in m and (type(m["three_point_arc"]) is not bool or m["kind"]!="curve" or len(pts)!=3):
        raise ValueError("三点圆弧坐标无效")
    ds.validate(m)
    return m

def load_file(path):
    if path.suffix.lower() == PROJECT:
        if path.stat().st_size > 256*1024*1024:
            raise ValueError("工程超过 256 MiB")
        data = json.loads(path.read_bytes())
        if data.get("version") != 1 or not isinstance(data["marks"],list):
            raise ValueError("未知工程版本")
        image = QImage.fromData(base64.b64decode(data["png"],validate=True),"PNG")
        marks = [checked_mark(m) for m in data["marks"]]
    elif path.suffix.lower() in (".pcx",".tga"):
        if path.stat().st_size>128*1024*1024:
            raise ValueError("图片超过 128 MiB")
        codec = "pcx" if path.suffix.lower()==".pcx" else "targa"
        image = QImage.fromData(convert_picture(path,codec,"png"),"PNG")
        marks = []
    else:
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        image = reader.read()
        marks = []
        if image.isNull():
            raise ValueError(reader.errorString())
    if image.isNull():
        raise ValueError("图片数据无效")
    return image, marks

def font_for(m):
    # Store typography per object so pasted text keeps its editable appearance.
    font = QFont(m.get("font","Microsoft YaHei UI"))
    font.setBold(bool(m.get("bold")))
    font.setItalic(bool(m.get("italic")))
    font.setUnderline(bool(m.get("underline")))
    font.setPixelSize(m.get("font_size",max(16,m["width"]*6)))
    return font

def curved_text(m):
    font=font_for(m)
    metrics=QFontMetricsF(font)
    text=m.get("text","").replace("\n"," ")
    advance=max(1,metrics.horizontalAdvance(text))
    angle=math.radians(m.get("bend",55))
    out=QPainterPath()
    x,y=m["points"][0]
    baseline=y+metrics.ascent()
    if abs(angle)<.001:
        out.addText(QPointF(x,baseline),font,text)
        return out
    from PySide6.QtGui import QTextLayout,QTransform
    # Use shaped glyph runs, including ligatures and RTL text, when bending the baseline.
    layout=QTextLayout(text,font)
    layout.beginLayout()
    line=layout.createLine()
    if line.isValid():
        line.setLineWidth(advance+1)
    layout.endLayout()
    radius=advance/angle
    for run in layout.glyphRuns():
        raw=run.rawFont()
        for idx,pt in zip(run.glyphIndexes(),run.positions()):
            t=(pt.x()/advance-.5)*angle
            trans=QTransform().translate(x+advance/2+radius*math.sin(t),baseline+radius*(1-math.cos(t))+pt.y()-metrics.ascent())
            out.addPath(trans.rotate(math.degrees(t)).map(raw.pathForGlyph(idx)))
    return out

def callout_path(kind,body,box,rounded=True):
    x = min(body.left()+25,body.center().x())
    path = QPainterPath()
    tail = QPainterPath()
    if kind=="ovalcallout":
        path.addEllipse(body)
        cx,cy=body.center().x(),body.center().y()
        tail.addPolygon(QPolygonF([QPointF(cx-body.width()*.27,cy+body.height()*.34),
                                   QPointF(cx-body.width()*.32,box.bottom()),QPointF(cx,cy+body.height()*.42)]))
    else:
        if rounded: path.addRoundedRect(body,7,7)
        else: path.addRect(body)
        tail.addPolygon(QPolygonF([QPointF(x-6,body.bottom()-1),QPointF(x-8,box.bottom()),QPointF(x+8,body.bottom()-1)]))
    return path.united(tail)

def text_transform(m):
    x,y=m["points"][0]
    if "matrix" in m:
        linear=QTransform(*m["matrix"],0,0)
        return QTransform.fromTranslate(-x,-y)*linear*QTransform.fromTranslate(x,y)
    return QTransform().translate(x,y).scale(*m.get("stretch",(1,1))).translate(-x,-y)

def mark_bounds(m):
    box=natural_bounds(m)
    return text_transform(m).mapRect(box) if "stretch" in m or "matrix" in m else box

def text_path(m,box,align):
    font=font_for(m)
    metrics=QFontMetricsF(font)
    path=QPainterPath()
    lines=m.get("text","").split("\n")
    y=box.top()+metrics.ascent()
    if align & Qt.AlignVCenter: y+=(box.height()-(metrics.lineSpacing()*len(lines)+m.get("line_space",0)*(len(lines)-1)))/2
    for line in lines:
        width=metrics.horizontalAdvance(line)
        x=box.right()-width if align & Qt.AlignRight else box.center().x()-width/2 if align & Qt.AlignHCenter else box.left()
        path.addText(QPointF(x,y),font,line)
        y+=metrics.lineSpacing()+m.get("line_space",0)
    return path

def paint_text(p,m,box,align,color):
    if m.get("text_bg"): p.fillRect(box,QColor(m["text_bg"]))
    p.setFont(font_for(m))
    if m.get("text_edge") and m.get("text_edge_width",1):
        p.strokePath(text_path(m,box,align),QPen(QColor(m["text_edge"]),2*m.get("text_edge_width",max(1,font_for(m).pixelSize()/24)),Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    p.setPen(color)
    if m.get("line_space") or align & Qt.AlignJustify:
        lines=m.get("text","").split("\n")
        metrics=QFontMetricsF(p.font())
        pitch=metrics.lineSpacing()+m.get("line_space",0)
        y=box.top() if not align & Qt.AlignVCenter else box.center().y()-(pitch*(len(lines)-1)+metrics.height())/2
        for i,line in enumerate(lines):
            flags=align & ~Qt.AlignVCenter | Qt.AlignTop
            if flags & Qt.AlignJustify and i<len(lines)-1: flags=int(flags)|int(Qt.TextJustificationForced)
            p.drawText(QRectF(box.x(),y,box.width(),metrics.height()+3),flags,line)
            y+=pitch
    else: p.drawText(box,align,m.get("text",""))

def region_path(mark):
    # Keep curve controls and holes editable without sampling any underlying pixels.
    path=QPainterPath()
    path.setFillRule(Qt.WindingFill if mark.get("winding") else Qt.OddEvenFill)
    points=mark["points"]
    verbs=mark["path_types"]
    i=0
    while i<len(points):
        if verbs[i]=="M": path.moveTo(*points[i])
        elif verbs[i]=="L": path.lineTo(*points[i])
        else:
            path.cubicTo(*points[i],*points[i+1],*points[i+2])
            i+=2
        i+=1
    return path

def natural_bounds(m):
    if m["kind"]=="region": return region_path(m).boundingRect()
    pts = QPolygonF([QPointF(*p) for p in m["points"]])
    box = pts.boundingRect()
    if m["kind"]=="curve" and m.get("three_point_arc"):return ds.line_path(m).boundingRect()
    if m["kind"]=="blockarrow":
        return symbol_path("blockarrow",pts[0],pts[-1],m).boundingRect()
    if m["kind"]=="curvetext":
        return curved_text(m).boundingRect()
    if m["kind"]=="text" or m["kind"] in CALLOUTS:
        metrics = QFontMetricsF(font_for(m))
        lines = m["text"].splitlines() or [""]
        box = QRectF(pts[0].x(),pts[0].y(),max(metrics.horizontalAdvance(t) for t in lines)+4,metrics.lineSpacing()*len(lines)+m.get("line_space",0)*(len(lines)-1)+4)
        if m["kind"]=="callout":
            box.adjust(0,0,16,28)
        elif m["kind"]=="ovalcallout":
            # An ellipse needs a wider body so even the corners of multiline text fit.
            box.setWidth((box.width()+10)*math.sqrt(2))
            box.setHeight((box.height()+8)*math.sqrt(2)+14)
    if m["kind"]=="number" and m.get("badge_fit_text"):
        font=font_for(m)
        # Size the enclosing badge to the actual type, including room for multi-digit counters.
        metrics=QFontMetricsF(font)
        diameter=max(font.pixelSize(),metrics.horizontalAdvance(m["text"]))+m["width"]+2
        return QRectF(pts[0].x()-diameter/2,pts[0].y()-diameter/2,diameter,diameter)
    if m["kind"] == "number":
        r = max(12,m["width"]*4)*{"小":.65,"中":1.15,"大":2.0}.get(m.get("badge_size"),1)
        box = QRectF(pts[0].x()-r,pts[0].y()-r,2*r,2*r)
    return box

def draw_mark(p,m,underlay=None,*,bubble_bounds=None):
    # Skip hidden layers for both the editor composite and exported pixels.
    if not m.get("visible",True) or m.get("opacity",100)==0:
        return
    if "stretch" in m or "matrix" in m:
        p.save()
        p.setTransform(text_transform(m),True)
        draw_mark(p,{k:v for k,v in m.items() if k not in ("stretch","matrix")},underlay,bubble_bounds=bubble_bounds)
        p.restore()
        return
    pts = QPolygonF([QPointF(*v) for v in m["points"]])
    a,b = pts[0],pts[-1]
    # Live callout editing reserves the typed text bounds while Qt paints the IME text.
    box = bubble_bounds if bubble_bounds is not None else mark_bounds(m)
    kind = m["kind"]
    color = QColor(m["color"])
    # An unchanged selection snapshot must preserve semi-transparent pixels exactly.
    if "selection_source" in m and underlay is not None and p.device() is underlay and not m.get("shadow") and m.get("opacity",100)==100:
        from fastcapture.editor.drawing_layers import pixel_digest
        if box==QRectF(box.toRect()) and box.size().toSize()==bitmap_data(m["png"]).size() and underlay.rect().contains(box.toRect()) and pixel_digest(underlay.copy(box.toRect()))==m["selection_source"]:
            return
    if m.get("shadow") and (kind not in EFFECTS or kind=="lens"):
        # Tint the object's actual silhouette so the same shadow survives clipboard and project export.
        margin=max(6,round(m["width"]*5*m.get("head_scale",100)/100))
        margin+=m.get("softness",0)*2+m.get("outer_width",0)
        area=box.adjusted(-margin,-margin,margin,margin).toAlignedRect()
        if underlay is not None:
            offset=max(abs(m.get("shadow_x",m.get("shadow_offset",3))),abs(m.get("shadow_y",m.get("shadow_offset",3))))+1
            area=area.intersected(underlay.rect().adjusted(-offset,-offset,0,0))
        if 0<area.width()*area.height()<=64_000_000:
            layer=QImage(area.size(),QImage.Format.Format_ARGB32_Premultiplied)
            layer.fill(Qt.GlobalColor.transparent)
            with QPainter(layer) as shadow:
                shadow.translate(-area.topLeft())
                # An unfilled borderless shape still casts an exterior shadow when requested.
                hollow=m.get("no_outline") and not m.get("fill") and kind in {"region","rect","rounded","ellipse","polygon","star","blockarrow"}
                silhouette=dict(m,shadow=False,fill_opacity=100)
                if hollow:silhouette["fill"]="#ffffff"
                draw_mark(shadow,silhouette,underlay,bubble_bounds=bubble_bounds)
                shadow.resetTransform()
                shadow.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
                shadow.fillRect(layer.rect(),QColor(0,0,0,round(255*m.get("darkness",38)/100)))
            offset=m.get("shadow_offset",3)
            if softness:=m.get("softness"):
                small=layer.scaled(max(1,layer.width()//(1+softness)),max(1,layer.height()//(1+softness)),Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
                layer=small.scaled(layer.size(),Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
            p.save()
            if hollow:
                from fastcapture.editor.canvas import object_outline
                silhouette=object_outline(m)
                frame=QPainterPath()
                frame.addRect(QRectF(area.translated(m.get("shadow_x",offset),m.get("shadow_y",offset))))
                p.setClipPath(frame.subtracted(silhouette),Qt.IntersectClip)
            p.drawImage(area.x()+m.get("shadow_x",offset),area.y()+m.get("shadow_y",offset),layer)
            p.restore()
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    # Fill opacity controls layer content independently from the cast shadow.
    p.setOpacity(m.get("opacity",100)*m.get("fill_opacity",100)/10000)
    style = Qt.PenStyle.DashLine if m.get("dashed") else Qt.PenStyle.SolidLine
    if "dash_style" in m: style=ds.DASH_PENS[ds.DASH.index(m["dash_style"])]
    p.setPen(QPen(color,m["width"],style,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
    p.setBrush(QColor(m["fill"]) if m.get("fill") else Qt.BrushStyle.NoBrush)
    if m.get("no_outline") and kind in ("rect","ellipse","rounded","polygon","blockarrow","star","region"):
        p.setPen(Qt.PenStyle.NoPen)
    align={"左对齐":Qt.AlignLeft,"居中":Qt.AlignHCenter,"右对齐":Qt.AlignRight,"两端对齐":Qt.AlignJustify}.get(m.get("alignment"),Qt.AlignHCenter if kind=="ovalcallout" else Qt.AlignLeft)
    # Effect brushes sample only the masked region of the current lower layers.
    effect=m.get("brush_effect","无")
    if effect!="无" and underlay is not None:
        mask=ds.brush_mask(m,box)
        area=mask.boundingRect().toAlignedRect().intersected(underlay.rect())
        if not area.isEmpty():
            patch=underlay.copy(area)
            patch=patch.scaled(max(1,area.width()//9),max(1,area.height()//9),Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
            p.save();p.setClipPath(mask,Qt.IntersectClip)
            p.setRenderHint(QPainter.SmoothPixmapTransform,effect=="平滑模糊")
            p.drawImage(QRectF(area),patch);p.restore()
        # Area highlights and filled polygons retain their independently enabled borders over an effect.
        if kind=="polygon" and not m.get("polygon_highlight"):
            p.setBrush(Qt.NoBrush)
        elif kind not in ("highlight","polygon"):
            p.restore()
            return
    if m.get("outer_width") and not m.get("no_outline") and kind in {"rect","rounded","ellipse","brace","bracket"}:
        outer=dict(m,outer_width=0,shadow=False,width=m["width"]+m["outer_width"]*2,color=m.get("outer_color","#ffffff"),fill="")
        draw_mark(p,outer)
    if kind in ds.LINE and ("line_start" in m or kind=="fancy"):
        ds.draw_line(p,m)
        if kind=="dimension":
            p.setFont(font_for(m));p.setPen(color);p.drawText((a+b)/2,f"{math.hypot(b.x()-a.x(),b.y()-a.y()):.1f} px")
    elif kind in ("eraser","marker","pen","polyline"):
        if kind=="eraser" and m.get("erase_mode")!="指定颜色":
            # DestinationOut scales erasure by the layer opacity, including on translucent pixels.
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
        if kind=="marker":
            p.setOpacity(.4*p.opacity())
            pen=p.pen();pen.setCapStyle(Qt.FlatCap if m.get("marker_tip")=="平头" else Qt.RoundCap);p.setPen(pen)
        if len(pts)>1:
            p.drawPolyline(pts)
        else:
            p.drawPoint(a)
    elif kind=="curvetext":
        path=curved_text(m)
        if m.get("text_bg"): p.fillRect(path.boundingRect(),QColor(m["text_bg"]))
        if m.get("text_edge") and m.get("text_edge_width",1): p.strokePath(path,QPen(QColor(m["text_edge"]),2*m.get("text_edge_width",max(1,font_for(m).pixelSize()/24))))
        p.fillPath(path,color)
    elif kind=="elbow":
        p.drawPolyline(QPolygonF([a,QPointF(b.x(),a.y()) if m.get("horizontal_first") else QPointF(a.x(),b.y()),b]))
    elif kind=="curve":
        curve=QPainterPath(a)
        for i in range(1,len(pts)-1):
            curve.quadTo(pts[i],(pts[i]+pts[i+1])/2)
        curve.lineTo(b)
        p.drawPath(curve)
    elif kind in ("arrow","doublearrow","line","dimension"):
        # Older arrows have no explicit end styles; taper their shafts at the same sharp tips.
        p.save()
        if kind in ("arrow","doublearrow"):
            p.setClipPath(ds.shaft_envelope(b,a,m["width"]),Qt.IntersectClip)
            if kind=="doublearrow":p.setClipPath(ds.shaft_envelope(a,b,m["width"]),Qt.IntersectClip)
        p.drawLine(a,b)
        p.restore()
        if kind in ("arrow","doublearrow"):
            pen=p.pen()
            pen.setJoinStyle(Qt.MiterJoin)
            pen.setMiterLimit(8)
            p.setPen(pen)
        tips = [(a,b)] if kind=="arrow" else [(a,b),(b,a)] if kind in ("doublearrow","dimension") else []
        for tail,tip in tips:
            angle = math.atan2(tip.y()-tail.y(),tip.x()-tail.x())
            length = max(9,m["width"]*4)*m.get("head_scale",100)/100
            head = [QPointF(tip.x()-length*math.cos(angle+t),tip.y()-length*math.sin(angle+t)) for t in (-.46,.46)]
            p.setBrush(color)
            p.drawPolygon(QPolygonF([tip,*head]))
        if kind=="dimension":
            p.setFont(font_for(m))
            p.drawText((a+b)/2,f"{math.hypot(b.x()-a.x(),b.y()-a.y()):.1f} px")
    elif kind=="rect" and m.get("geometry_style") in ("三角形","菱形","六边形"):
        p.drawPath(ds.geometric_path(m["geometry_style"],box))
    elif kind=="region":
        p.drawPath(region_path(m))
    elif kind in SYMBOLS:
        if kind=="blockarrow" and p.pen().style()!=Qt.NoPen:
            pen=p.pen()
            pen.setJoinStyle(Qt.MiterJoin)
            pen.setMiterLimit(8)
            p.setPen(pen)
        if kind not in ("blockarrow","star"):
            p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(ds.bracket_path(m,a,b) if "bracket_shape" in m else symbol_path(kind,a,b,m))
    elif kind in ("rect","rounded") and not m.get("round_rect",kind=="rounded"):
        p.drawRect(box)
    elif kind == "ellipse":
        p.drawEllipse(box)
    elif kind in ("rounded","rect"):
        radius = min(m.get("radius",14),box.width()/2,box.height()/2) if "radius" in m else min(14,box.width()/4,box.height()/4)
        p.drawRoundedRect(box,radius,radius)
    elif kind=="polygon":
        if m.get("polygon_highlight"): p.setOpacity(.4*p.opacity())
        if m.get("smooth_path"): p.drawPath(ds.line_path(m))
        else: p.drawPolygon(pts)
    elif kind in ("bitmap","cutmask"):
        # A cut mask erases pixels without baking the annotations beneath it.
        if kind=="cutmask":
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if m.get("replacement_mask"):
            # A merged eraser/effect can replace even translucent pixels. Fade both contributions equally.
            p.setCompositionMode(QPainter.CompositionMode_DestinationOut)
            p.drawImage(box,bitmap_data(m["replacement_mask"]))
            p.setCompositionMode(QPainter.CompositionMode_Plus)
        p.drawImage(box,bitmap_data(m["png"]))
    elif kind in ("blur","mosaic","lens") and underlay is not None:
        # Sample the composited lower objects so effects match the exported pixels.
        area = box.toAlignedRect().intersected(underlay.rect())
        if not area.isEmpty():
            patch = underlay.copy(area)
            if kind=="lens":
                clip = QPainterPath()
                clip.addEllipse(box)
                p.save()
                p.setClipPath(clip,Qt.ClipOperation.IntersectClip)
                center = QRectF(patch.rect())
                center.setSize(center.size()/(int(m["lens_percent"][:-1])/100 if "lens_percent" in m else m.get("magnification",2)))
                center.moveCenter(QRectF(patch.rect()).center())
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                p.drawImage(box,patch,center)
                p.restore()
                p.setBrush(Qt.BrushStyle.NoBrush)
                if not m.get("no_outline"):p.drawEllipse(box)
                if m.get("lens_shine"):
                    shine=QRectF(box.x()+box.width()*.17,box.y()+box.height()*.14,box.width()*.3,box.height()*.16)
                    p.setPen(Qt.NoPen);p.setBrush(QColor(255,255,255,150));p.drawEllipse(shine)
            else:
                p.setClipPath(ds.area_path(m,box),Qt.IntersectClip)
                block = max(2,round(m["width"]*2*int(m.get("strength","100%")[:-1])/100))
                patch = patch.scaled(max(1,area.width()//block),max(1,area.height()//block),
                                     Qt.AspectRatioMode.IgnoreAspectRatio,Qt.TransformationMode.SmoothTransformation)
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform,kind=="blur")
                p.drawImage(area,patch)
    elif kind == "highlight":
        color.setAlpha(88)
        path=ds.area_path(m,box)
        if effect=="无":p.fillPath(path,color)
        if m.get("highlight_border"): p.setPen(QPen(QColor(m["color"]),1));p.setBrush(Qt.NoBrush);p.drawPath(path)
        if m.get("indent"):
            p.setPen(QPen(QColor(0,0,0,110),2));p.setBrush(Qt.NoBrush);p.drawPath(ds.area_path(m,box.adjusted(1,1,-1,-1)))
    elif kind == "text":
        paint_text(p,m,box,align | Qt.AlignTop,color)
    elif kind in CALLOUTS:
        body = box.adjusted(0,0,0,-14)
        p.setBrush(QColor(m.get("fill") or "#fff9da") if m.get("box_bg",True) else Qt.NoBrush)
        p.setPen(Qt.NoPen if m.get("no_outline") else QPen(QColor(m.get("border_color",m["color"])),m["width"]))
        p.drawPath(callout_path(kind,body,box,m.get("box_round",True)))
        p.setFont(font_for(m))
        if kind=="ovalcallout":
            paint_text(p,m,body,align | (Qt.AlignTop if m.get("text_top") else Qt.AlignVCenter),color)
        else:
            paint_text(p,m,body.adjusted(8,6,-6,-2),align | (Qt.AlignTop if m.get("text_top",True) else Qt.AlignVCenter),color)
    elif kind == "number":
        badge=m.get("badge",m.get("step_shape","圆形"))
        if badge!="无底框":
            p.setBrush(QColor(m.get("step_fill",m["color"])))
            p.setPen(QPen(QColor(m.get("border_color",m["color"])),m["width"]))
            p.drawPath(ds.badge_path(badge,box))
        p.setPen(QColor(m.get("step_ink","#ffffff")))
        font=font_for(m)
        if "badge_size" in m and not m.get("badge_fit_text"):
            font.setPixelSize(max(5,round(min(font.pixelSize()*{"小":.65,"中":1.15,"大":2}[m["badge_size"]],box.height()*.77))))
        p.setFont(font)
        p.drawText(box,Qt.AlignmentFlag.AlignCenter,m["text"])
    if m.get("line_label"):
        p.setPen(color);p.setFont(font_for(m))
        at=(a+b)/2+QPointF(*m.get("line_label_offset",(0,0)))
        p.translate(at)
        angle=math.degrees(math.atan2(b.y()-a.y(),b.x()-a.x()))
        p.rotate((angle+90)%180-90)
        metrics=QFontMetricsF(p.font())
        p.drawText(QPointF(-metrics.horizontalAdvance(m["line_label"])/2,-m["width"]/2-2),m["line_label"])
    p.restore()

def flatten(image, marks):
    if not marks:
        return image
    out = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    with QPainter(out) as p:
        for m in marks:
            draw_mark(p,m,out)
    return out

def crop_document(image,marks,box):
    # Bake through the last clipped object to preserve its appearance and stacking order.
    # Objects above it that fit inside the crop remain editable at their translated coordinates.
    visible=box.intersected(image.rect())
    frame=QRectF(visible)
    split=0
    for i,mark in enumerate(marks if not box.contains(image.rect()) else []):
        margin=mark["width"]*.5+2+(mark.get("shadow_offset",3)+1 if mark.get("shadow") else 0)
        if mark["kind"] in ("arrow","doublearrow","dimension"):
            margin+=max(9,mark["width"]*4)*mark.get("head_scale",100)/100
        if mark["kind"]=="dimension" or not frame.contains(mark_bounds(mark).adjusted(-margin,-margin,margin,margin)):
            split=i+1
    source=flatten(image,marks[:split])
    if visible==box:
        base=source.copy(box)
    else:
        # Fill only the new canvas. Source composition preserves alpha inside the original image.
        base=QImage(box.size(),QImage.Format_ARGB32_Premultiplied)
        if not base.isNull():
            base.fill(Qt.white)
            with QPainter(base) as painter:
                painter.setCompositionMode(QPainter.CompositionMode_Source)
                painter.drawImage(QRectF(visible.translated(-box.topLeft())),source,QRectF(visible))
    retained=[dict(m,points=[[x-box.x(),y-box.y()] for x,y in m["points"]]) for m in marks[split:]]
    return base,retained

def capture_names(first=None):
    # Continue numbering from the tab's suggested name if a file appears before Save.
    stem=Path(first).stem if first else datetime.now().strftime("%Y.%m.%d_%H.%M.%S")
    stamp,_,sequence=stem.rpartition("_") if stem.count("_")==2 else (stem,"","")
    number=int(sequence or 0)
    while True:
        suffix=f"_{number:02d}" if number else ""
        yield stamp+suffix+".png"
        number+=1

def save_timestamped_png(folder,image,marks,first=None):
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    for name in capture_names(first):
        target=folder/name
        try:
            # Reserve the name before encoding so simultaneous captures cannot overwrite it.
            target.touch(exist_ok=False)
            break
        except FileExistsError:
            continue
    try:
        save_file(target,image,marks)
    except Exception:
        target.unlink(missing_ok=True)
        raise
    return target

def save_file(path,image,marks):
    device = QSaveFile(str(path))
    if not device.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(device.errorString())
    suffix = path.suffix.lower()
    if suffix == PROJECT:
        encoded = json.dumps({"version":1,"png":base64.b64encode(png(image)).decode(),"marks":marks},ensure_ascii=False).encode()
        if device.write(encoded) != len(encoded):
            raise OSError(device.errorString())
    elif suffix in (".gif",".pcx",".tga"):
        codec = "targa" if suffix==".tga" else suffix[1:]
        encoded = convert_picture(png(flatten(image,marks)),"png",codec)
        if device.write(encoded)!=len(encoded):
            raise OSError(device.errorString())
    else:
        writer = QImageWriter(device, suffix[1:].encode())
        if suffix in (".jpeg",".jpg",".webp"):
            writer.setQuality(95)
        if not writer.write(flatten(image,marks)):
            raise OSError(writer.errorString())
    if not device.commit():
        raise OSError(device.errorString())

