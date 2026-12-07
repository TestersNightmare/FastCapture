"""Raster effects and geometry in full-resolution image coordinates."""
import ctypes
from functools import lru_cache
import math
from fastcapture.paths import RESOURCE_ROOT
from pathlib import Path
import random
import subprocess
import sys
from PySide6.QtCore import Qt, QPoint, QPointF, QRect, QRectF
from PySide6.QtGui import (QColor,QFont,QFontMetrics,QImage,QLinearGradient,QPainter,
                           QPainterPath,QTransform)
from fastcapture.recording.media_tools import encoder
from fastcapture.editor.selection import ARGB, rectangle

RGBA = QImage.Format.Format_RGBA8888
SMOOTH = Qt.TransformationMode.SmoothTransformation
POSITIONS = ["左上","上方居中","右上","左侧居中","居中","右侧居中","左下","下方居中","右下"]

def surface(w,h,color="transparent"):
    if min(w,h)<1 or w*h>64_000_000:
        raise ValueError("目标尺寸必须为正数，且不能超过 6400 万像素")
    image = QImage(w,h,ARGB)
    if image.isNull():
        raise MemoryError("创建画布失败")
    image.fill(QColor(color))
    return image

def anchor(outer,inner,pos):
    i = POSITIONS.index(pos)
    return QPoint(round((outer.width()-inner.width())*(i%3)/2),
                  round((outer.height()-inner.height())*(i//3)/2))

def canvas(image,w,h,color,pos):
    out = surface(w,h,color)
    with QPainter(out) as p:
        p.drawImage(anchor(out.size(),image.size(),pos),image)
    return out

def expand(image,left,top,right,bottom,color):
    out = surface(image.width()+left+right,image.height()+top+bottom,color)
    with QPainter(out) as p:
        p.drawImage(left,top,image)
    return out

def strip(image,horizontal,insert,offset,length,color):
    size = image.height() if horizontal else image.width()
    offset = max(0,min(size,offset))
    if not insert:
        length = min(length,size-offset)
    delta = length if insert else -length
    out = surface(image.width()+(0 if horizontal else delta),image.height()+(delta if horizontal else 0),color)
    with QPainter(out) as p:
        # Inserting a colored strip must preserve alpha on both untouched sides.
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        first = QRect(0,0,image.width() if horizontal else offset,offset if horizontal else image.height())
        p.drawImage(first,image,first)
        rest = image.rect()
        start = offset if insert else offset+length
        if horizontal:
            rest.setTop(start)
        else:
            rest.setLeft(start)
        p.drawImage(rest.translated(0 if horizontal else delta,delta if horizontal else 0),image,rest)
    return out

def rotation_size(image,angle,autocrop):
    rad = math.radians(angle)
    sine,cosine = abs(math.sin(rad)),abs(math.cos(rad))
    w,h = image.width(),image.height()
    width,height = math.ceil(round(w*cosine+h*sine,8)),math.ceil(round(w*sine+h*cosine,8))
    if autocrop:
        # Largest centered rectangle of the original aspect ratio inside the rotated image.
        scale = min(w/(w*cosine+h*sine),h/(w*sine+h*cosine))
        width,height = max(1,int(w*scale+1e-8)),max(1,int(h*scale+1e-8))
    return width,height

def rotate(image,angle,color,autocrop):
    # The inline preview uses the same output bounds, including the centered crop.
    width,height = rotation_size(image,angle,autocrop)
    w,h = image.width(),image.height()
    out = surface(width,height,color)
    with QPainter(out) as p:
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.translate(width/2,height/2)
        p.rotate(angle)
        p.drawImage(QPointF(-w/2,-h/2),image)
    return out

@lru_cache(maxsize=1)
def kernels():
    root = Path(sys._MEIPASS) if hasattr(sys,"_MEIPASS") else RESOURCE_ROOT/"build"
    lib = ctypes.CDLL(str(root/"pixels"/"image_pixels.dll"))
    ptr,num = ctypes.c_void_p,ctypes.c_int
    for name,args in {"adjust":[ptr,num,ctypes.POINTER(num)],"oil":[ptr,ptr,num,num,num],
                      "reduce_colors":[ptr,num,num],"count_colors":[ptr,num]}.items():
        fn = getattr(lib,name)
        fn.argtypes = args
        fn.restype = num if name=="count_colors" else None
    return lib

def address(image):
    return ctypes.addressof(ctypes.c_ubyte.from_buffer(image.bits()))

def native(image,kind,values):
    out = image.convertToFormat(RGBA)
    n = out.width()*out.height()
    if kind=="oil":
        source = out.copy()
        kernels().oil(address(source),address(out),out.width(),out.height(),values["radius"])
    elif kind=="count":
        return kernels().count_colors(address(out),n)
    elif kind=="reduce":
        if kernels().count_colors(address(out),n)>values["limit"]:
            kernels().reduce_colors(address(out),n,values["limit"])
    else:
        keys = ("brightness","contrast","gamma","red","green","blue","hue","saturation","shadows","highlights")
        params = (ctypes.c_int*10)(*(values.get(key,100 if key=="gamma" else 0) for key in keys))
        kernels().adjust(address(out),n,params)
    return out

def filtered(image,expression):
    # The encoder already ships with FastCapture. RGBA input/output bypasses file codecs.
    src = image.convertToFormat(RGBA)
    size = f"{src.width()}x{src.height()}"
    exe = encoder()
    if not exe:
        raise OSError("此效果需要 FFmpeg")
    result = subprocess.run([exe,"-v","error","-f","rawvideo","-pixel_format","rgba","-video_size",size,
                             "-i","pipe:0","-vf",expression,"-frames:v","1","-f","rawvideo","-pix_fmt","rgba","pipe:1"],
                             input=bytes(src.constBits()),capture_output=True,timeout=120,creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode or len(result.stdout)!=src.sizeInBytes():
        raise ValueError(result.stderr.decode("utf-8","replace")[-500:] or "未能生成滤镜图像")
    out = QImage(result.stdout,src.width(),src.height(),src.bytesPerLine(),RGBA).copy()
    out.bits()[3::4] = bytes(src.constBits()[3::4])
    return out

def blur(image,intensity,pixel=False):
    if pixel:
        tile = image.scaled(max(1,image.width()//intensity),max(1,image.height()//intensity),
                            Qt.AspectRatioMode.IgnoreAspectRatio,SMOOTH)
        return tile.scaled(image.size())
    return filtered(image,f"gblur=sigma={max(.1,intensity/2)}:steps=3")

def effect(image,kind,v):
    if kind in ("colors","light","oil","reduce","count"):
        return native(image,kind,v)
    if kind=="negative":
        out = image.convertToFormat(RGBA)
        out.invertPixels()
        return out
    filters = {"gray":"colorchannelmixer=.299:.587:.114:0:.299:.587:.114:0:.299:.587:.114",
               "sepia":"colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131",
               "sketch":"format=gbrp,edgedetect=low=0.03:high=0.15:mode=wires,negate"}
    if kind in filters:
        return filtered(image,filters[kind])
    if kind=="sharpen":
        r = 2*v["radius"]+1
        return filtered(image,f"unsharp={r}:{r}:{v['amount']/100}")
    if kind=="blur":
        return blur(image,v["intensity"],v["mode"]=="马赛克")
    raise ValueError(kind)

def transparent_color(image,color,tolerance):
    # Qt builds the exact mask in native code when tolerance is zero.
    rgb = image.convertToFormat(QImage.Format.Format_RGB32)
    if tolerance:
        px = rgb.bits().cast("I")
        r,g,b = color.red(),color.green(),color.blue()
        for i,value in enumerate(px):
            if max(abs((value>>16&255)-r),abs((value>>8&255)-g),abs((value&255)-b))<=tolerance:
                px[i]=color.rgb()
    mask = rgb.createMaskFromColor(color.rgb(),Qt.MaskMode.MaskOutColor)
    out = image.convertToFormat(ARGB)
    alpha = mask.convertToFormat(QImage.Format.Format_Grayscale8)
    out.setAlphaChannel(alpha)
    return out

def spotlight(image,path,v):
    outside = native(image,"light",{"brightness":-v["darkness"],"saturation":-100 if v["gray"] else 0})
    if v["blur"]:
        outside = blur(outside,v["blur"])
    if not v["feather"]:
        # Replace the lit region so transparent source pixels retain their exact alpha.
        from fastcapture.editor.selection import replace
        return replace(outside,path,image)
    mask = surface(image.width(),image.height(),"black")
    with QPainter(mask) as p:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillPath(path,Qt.GlobalColor.white)
    mask = blur(mask,v["feather"])
    layer = image.convertToFormat(ARGB)
    weights=mask.convertToFormat(QImage.Format.Format_Grayscale8)
    layer.setAlphaChannel(weights)
    mask.setAlphaChannel(weights)
    with QPainter(outside) as p:
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
        p.drawImage(0,0,mask)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        p.drawImage(0,0,layer)
    return outside

def reflection(image,v):
    h = max(1,round(image.height()*v["size"]/100))
    w,gap = image.width(),v["gap"]
    out = surface(w,image.height()+gap+h,v["background"])
    mirror = image.flipped(Qt.Orientation.Vertical).copy(0,0,w,h).convertToFormat(ARGB)
    gradient = QLinearGradient(0,0,0,h)
    gradient.setColorAt(0,QColor(0,0,0,round(255*v["opacity"]/100)))
    gradient.setColorAt(1,Qt.GlobalColor.transparent)
    with QPainter(mirror) as p:
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        p.fillRect(mirror.rect(),gradient)
    with QPainter(out) as p:
        p.drawImage(0,0,image)
        p.drawImage(0,image.height()+gap,mirror)
    return out

def edge(image,v,watermark=None):
    border,tear,fade = v["border"],v["tear"],v["fade"]
    shape = expand(image,border,border,border,border,v["border_color"])
    w,h = shape.width(),shape.height()
    sides = [v[k] for k in ("top","right","bottom","left")]
    if tear or fade:
        corners = [(0,0),(w,0),(w,h),(0,h)]
        rng = random.Random(11)
        path = QPainterPath(QPointF(0,0))
        for i,(x,y) in enumerate(corners):
            xx,yy = corners[(i+1)%4]
            length = abs(xx-x)+abs(yy-y)
            for d in range(max(2,tear),length,max(2,tear)) if tear and sides[i] else ():
                inset = rng.uniform(0,min(tear,min(w,h)/3))
                path.lineTo(x+(xx-x)*d/length-(yy-y)*inset/length,y+(yy-y)*d/length+(xx-x)*inset/length)
            path.lineTo(xx,yy)
        path.closeSubpath()
        mask = surface(w,h)
        with QPainter(mask) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.fillPath(path,Qt.GlobalColor.white)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
            for i,(x,y) in enumerate(corners):
                if not fade or not sides[i]:
                    continue
                dx,dy = [(0,1),(-1,0),(0,-1),(1,0)][i]
                grad = QLinearGradient(x,y,x+dx*fade,y+dy*fade)
                grad.setColorAt(0,Qt.GlobalColor.transparent)
                grad.setColorAt(1,Qt.GlobalColor.white)
                p.fillRect(mask.rect(),grad)
        with QPainter(shape) as p:
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
            p.drawImage(0,0,mask)
    if watermark is not None:
        mark = watermark.scaledToWidth(max(1,round(w*v["size"]/100)),SMOOTH)
        with QPainter(shape) as p:
            p.setOpacity(v["opacity"]/100)
            p.drawImage(anchor(shape.size(),mark.size(),v["position"]),mark)
    depth,soft = v["depth"],v["soft"]
    pad = 2*soft if depth else 0
    out = surface(w+depth+pad*2,h+depth+pad*2,v["background"])
    if depth:
        shadow = surface(out.width(),out.height())
        with QPainter(shadow) as p:
            p.drawImage(pad+depth,pad+depth,shape)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
            p.fillRect(shadow.rect(),QColor(0,0,0,round(v["darkness"]*2.55)))
        if soft:
            # Blur alpha as well as color for a soft, transparent shadow.
            gray = shadow.convertToFormat(QImage.Format.Format_Alpha8)
            gray.reinterpretAsFormat(QImage.Format.Format_Grayscale8)
            alpha = blur(gray,soft*2).convertToFormat(QImage.Format.Format_Grayscale8)
            shadow.fill(Qt.GlobalColor.black)
            shadow.setAlphaChannel(alpha)
        with QPainter(out) as p:
            p.drawImage(0,0,shadow)
    with QPainter(out) as p:
        p.drawImage(pad,pad,shape)
    return out

def label_image(image,text,v,stamp=False):
    font = QFont(v["font"])
    font.setPixelSize(v["size"])
    font.setBold(v["bold"])
    metrics = QFontMetrics(font)
    margin = v["margin"]
    if stamp:
        out = image.convertToFormat(ARGB)
        rect = metrics.boundingRect(text).adjusted(-margin,-margin,margin,margin)
        rect.moveTopLeft(anchor(image.size(),rect.size(),v["position"]))
        with QPainter(out) as p:
            p.setFont(font)
            if v["shadow"]:
                p.setPen(Qt.GlobalColor.black)
                p.drawText(rect.translated(1,1),Qt.AlignmentFlag.AlignCenter,text)
            p.setPen(QColor(v["color"]))
            p.drawText(rect,Qt.AlignmentFlag.AlignCenter,text)
        return out
    align = {"左对齐":Qt.AlignmentFlag.AlignLeft,"居中":Qt.AlignmentFlag.AlignHCenter,"右对齐":Qt.AlignmentFlag.AlignRight}[v["align"]]
    flags = int(align|Qt.AlignmentFlag.AlignVCenter)|int(Qt.TextFlag.TextWordWrap)
    w = image.width()
    measure = metrics.boundingRect(QRect(0,0,max(1,w-2*margin),100000),flags,text)
    h = measure.height()+2*margin+v["border"]
    top = v["position"]=="上方"
    out = expand(image,0,h if top else 0,0,0 if top else h,v["background"])
    rect = QRect(0,0 if top else image.height(),w,h)
    with QPainter(out) as p:
        p.setFont(font)
        p.setPen(QColor(v["color"]))
        p.drawText(rect.adjusted(margin,margin,-margin,-margin),flags,text)
        if v["border"]:
            p.fillRect(0,h-v["border"] if top else image.height(),w,v["border"],QColor(v["border_color"]))
    return out
