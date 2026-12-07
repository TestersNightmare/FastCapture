"""Typed bindings for the PhotoCraft source kernels running on Qt image buffers."""
import ctypes as C
from functools import lru_cache
from fastcapture.paths import RESOURCE_ROOT
from pathlib import Path
import re
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage,QPainterPath

@lru_cache(maxsize=1)
def library():
    root=RESOURCE_ROOT
    path=next((p for p in (root/"pixels/craft_tools.dll",root/"build/pixels/craft_tools.dll") if p.is_file()),None)
    if path is None:raise FileNotFoundError("缺少图像工具组件 craft_tools.dll")
    dll=C.CDLL(str(path))
    p=C.c_void_p
    dll.craft_select.argtypes=[p,C.c_int,C.c_int,p,C.c_size_t,C.c_int,C.c_double,C.c_double,p]
    dll.craft_trace.argtypes=[p,C.c_int,C.c_int,p,C.c_size_t,C.c_double,C.c_float,C.c_int,C.POINTER(C.c_size_t)]
    dll.craft_trace.restype=C.POINTER(C.c_double)
    dll.craft_free_trace.argtypes=[p,C.c_size_t]
    dll.craft_free_trace.restype=None
    dll.craft_retouch.argtypes=[p,C.c_size_t,C.c_size_t,C.c_int,C.c_float,C.c_float,C.c_int,C.c_bool]
    dll.craft_retouch.restype=None
    dll.craft_smudge.argtypes=[p,C.c_size_t,C.c_size_t,p,C.c_size_t,C.c_float,C.c_float,p]
    dll.craft_smudge.restype=None
    dll.craft_gradient.argtypes=[p,C.c_size_t,C.c_size_t,p,C.c_size_t,p]
    dll.craft_gradient.restype=None
    dll.craft_feather.argtypes=[p,C.c_size_t,C.c_size_t,C.c_float]
    dll.craft_feather.restype=None
    dll.craft_pattern_tile.argtypes=[C.c_size_t,p,C.c_size_t,C.POINTER(C.c_uint32),C.POINTER(C.c_uint32)]
    dll.craft_pattern_tile.restype=C.c_bool
    return dll

def buffer(image):
    return (C.c_ubyte*image.sizeInBytes()).from_buffer(image.bits())

def points_buffer(points):
    return (C.c_double*(2*len(points)))(*(v for p in points for v in (p.x(),p.y())))

@lru_cache(maxsize=7)
def pattern_tile(index):
    # Query the tile geometry before asking Rust to fill the Qt-owned RGBA buffer.
    fn=library().craft_pattern_tile
    w,h=C.c_uint32(),C.c_uint32()
    if not fn(index,None,0,C.byref(w),C.byref(h)):raise ValueError("无效的图案")
    image=QImage(w.value,h.value,QImage.Format_RGBA8888)
    if not fn(index,buffer(image),image.sizeInBytes(),C.byref(w),C.byref(h)):raise ValueError("读取图案失败")
    return image

def mask_outline(data,w,h):
    path=QPainterPath()
    active={}
    runs=re.compile(b"[^\x00]+")
    for y in range(h+1):
        spans={(m.start()-y*w,m.end()-y*w) for m in runs.finditer(data,y*w,(y+1)*w)} if y<h else set()
        for left,right in active.keys()-spans:
            start=active.pop((left,right))
            path.addRect(QRectF(left,start,right-left,y-start))
        for span in spans:active.setdefault(span,y)
    return path.simplified()

def selection(image,points,which,size,tolerance):
    pixels=image.convertToFormat(QImage.Format_RGBA8888)
    w,h=pixels.width(),pixels.height()
    data=bytearray(w*h)
    library().craft_select(buffer(pixels),w,h,points_buffer(points),len(points),which,size,tolerance,(C.c_ubyte*len(data)).from_buffer(data))
    return mask_outline(data.translate(bytes([0]*128+[1]*128)),w,h)

def magnetic(image,points,width,contrast,frequency,closed=True):
    # The viewport keeps one RGBA snapshot for an open border, including large documents.
    pixels=image if image.format()==QImage.Format_RGBA8888 else image.convertToFormat(QImage.Format_RGBA8888)
    n=C.c_size_t()
    dll=library()
    result=dll.craft_trace(buffer(pixels),pixels.width(),pixels.height(),points_buffer(points),len(points),width,contrast/100,frequency,C.byref(n))
    if not result:return QPainterPath()
    try:
        path=QPainterPath()
        for i in range(n.value):
            if i:path.lineTo(result[2*i],result[2*i+1])
            else:path.moveTo(result[0],result[1])
        if closed:path.closeSubpath()
        return path
    finally:dll.craft_free_trace(result,n.value)

def retouch(image,tool,amount,width,tone,protect):
    pixels=image.convertToFormat(QImage.Format_RGBA8888)
    library().craft_retouch(buffer(pixels),pixels.width(),pixels.height(),tool,amount/100,width,tone,protect)
    return pixels

def feather(path,size,radius,smooth):
    from PySide6.QtGui import QPainter
    mask=QImage(size,QImage.Format_Grayscale8)
    mask.fill(0)
    with QPainter(mask) as p:
        p.setRenderHint(QPainter.Antialiasing,smooth)
        p.fillPath(path,Qt.white)
    # Grayscale scanlines are padded to four bytes. The Rust coverage plane is tightly packed.
    w,h=mask.width(),mask.height()
    stride=mask.bytesPerLine()
    rows=mask.constBits()
    raw=bytearray().join(rows[y*stride:y*stride+w] for y in range(h))
    if radius:library().craft_feather((C.c_ubyte*len(raw)).from_buffer(raw),w,h,radius)
    return QImage(raw,w,h,w,QImage.Format_Alpha8).copy()

def gradient(size,start,end,kind,first,last):
    image=QImage(size,QImage.Format_RGBA8888)
    colors=(C.c_ubyte*8)(*first.getRgb(),*last.getRgb())
    library().craft_gradient(buffer(image),size.width(),size.height(),points_buffer([start,end]),kind,colors)
    return image

def smudge(image,points,width,strength,finger=None):
    pixels=image.convertToFormat(QImage.Format_RGBA8888)
    rgba=(C.c_float*4)(*finger.getRgbF()) if finger is not None else None
    library().craft_smudge(buffer(pixels),pixels.width(),pixels.height(),points_buffer(points),len(points),width,strength/100,rgba)
    return pixels
