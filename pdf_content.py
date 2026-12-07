"""Edit native PDF page objects; widget positions are in displayed page points."""
import ctypes
import io
import math
from dataclasses import dataclass

import pypdfium2 as pdf
import pypdfium2.raw as raw
from pypdf import PdfReader, PdfWriter
from PySide6.QtCore import QBuffer, QIODevice, QMarginsF, QPointF, QRectF, QSizeF
from PySide6.QtGui import QColor, QFont, QPageLayout, QPageSize, QPainter, QPdfWriter


def pdf_bytes(writer):
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def blank_pdf(width=595.28, height=841.89):
    writer = PdfWriter()
    writer.add_blank_page(width, height)
    return pdf_bytes(writer)


class PageSpace:
    def __init__(self, page):
        self.left, self.bottom, self.right, self.top = page.get_bbox()
        self.rotation = page.get_rotation()
        self.width, self.height = page.get_size()

    def point(self, x, y):
        l,b,r,t = self.left,self.bottom,self.right,self.top
        return {0:(x-l,t-y),90:(y-b,x-l),180:(r-x,y-b),270:(t-y,r-x)}[self.rotation]

    def vector(self, dx, dy):
        return {0:(dx,-dy),90:(dy,dx),180:(-dx,dy),270:(-dy,-dx)}[self.rotation]

    def placement(self):
        l,b,r,t = self.left,self.bottom,self.right,self.top
        return {0:(1,0,0,1,l,b),90:(0,1,-1,0,r,b),
                180:(-1,0,0,-1,r,t),270:(0,-1,1,0,l,t)}[self.rotation]


@dataclass
class Item:
    index: int
    kind: int
    rect: QRectF
    text: str = ""
    family: str = ""
    size: float = 14
    angle: float = 0
    origin: tuple = (0,0)
    color: str = "#000000"
    bold: bool = False
    last: int = -1

    def continues(self,other):
        if (self.kind!=raw.FPDF_PAGEOBJ_TEXT or other.kind!=self.kind or self.family!=other.family
                or abs(self.angle-other.angle)>.1 or abs(self.size-other.size)>.1
                or self.color!=other.color or self.bold!=other.bold):
            return False
        angle=math.radians(self.angle)
        dx,dy=other.origin[0]-self.origin[0],other.origin[1]-self.origin[1]
        across=abs(dy*math.cos(angle)-dx*math.sin(angle))
        advance=dx*math.cos(angle)+dy*math.sin(angle)
        extent=abs(self.rect.width()*math.cos(angle))+abs(self.rect.height()*math.sin(angle))
        return across < self.size*.15 and 0 <= advance <= extent+self.size*.45


def page_items(data, index):
    items = []
    with pdf.PdfDocument(data) as doc:
        page = doc[index]
        space = PageSpace(page)
        textpage = page.get_textpage()
        previous = None
        for n,obj in enumerate(page.get_objects(max_depth=1)):
            try:
                l,b,r,t = obj.get_bounds()
            except pdf.PdfiumError:
                # Some non-painting objects have no selectable bounds.
                previous = None
                continue
            rect = QRectF(QPointF(*space.point(l,b)),QPointF(*space.point(r,t))).normalized()
            item = Item(n,obj.type,rect)
            if obj.type == raw.FPDF_PAGEOBJ_TEXT:
                obj.textpage = textpage
                try:
                    item.text = obj.extract()
                except pdf.PdfiumError:
                    item.text = ''
                font = obj.get_font()
                item.family = font.get_family_name()
                item.bold = font.get_weight() >= 600
                a,b,c,d,x,y = obj.get_matrix().get()
                item.origin = space.point(x,y)
                vx,vy = space.point(x+a,y+b)
                item.angle = math.degrees(math.atan2(vy-item.origin[1],vx-item.origin[0]))
                item.size = max(1,obj.get_font_size()*math.hypot(c,d))
                rgba = [ctypes.c_uint() for _ in range(4)]
                if raw.FPDFPageObj_GetFillColor(obj,*rgba):
                    item.color = QColor(*(v.value for v in rgba)).name(QColor.HexArgb)
            # PDF producers often emit one paint operation per glyph. Edit each aligned run together.
            if previous and previous.continues(item):
                items[-1].text += item.text
                items[-1].last = n
                items[-1].rect = items[-1].rect.united(rect)
            else:
                items.append(item)
            previous = Item(n,item.kind,rect,item.text,item.family,item.size,item.angle,item.origin,item.color,item.bold)
    return space, items


def mutate(data, operation):
    # Each successful edit yields an independent undo snapshot; exceptions leave the caller's copy intact.
    with pdf.PdfDocument(data) as doc:
        operation(doc)
        output = io.BytesIO()
        doc.save(output)
        return output.getvalue()


def modify_object(data, index, object_id, offset=None, size=None):
    def apply(doc):
        page = doc[index]
        objects = list(page.get_objects(max_depth=1))
        if isinstance(object_id,Item):
            targets=objects[object_id.index:max(object_id.index,object_id.last)+1]
        else:
            targets=[objects[object_id]]
        transform = None
        if size:
            # Scale in displayed page axes around the top-left handle, including rotated/cropped pages.
            rect = object_id.rect
            space = PageSpace(page)
            x,y = rect.left(),rect.top()
            origin = space.point(0,0)
            ax,ay = space.vector(x-origin[0],y-origin[1])
            sx,sy = size.width()/rect.width(),size.height()/rect.height()
            if space.rotation in (90,270):
                sx,sy=sy,sx
            transform = pdf.PdfMatrix(sx,0,0,sy,ax*(1-sx),ay*(1-sy))
        elif offset is not None:
            dx,dy = PageSpace(page).vector(*offset)
            transform = pdf.PdfMatrix().translate(dx,dy)
        for obj in targets:
            if transform is None:
                page.remove_obj(obj)
                obj.close()
            else:
                obj.set_matrix(obj.get_matrix().multiply(transform))
        page.gen_content()
        page.close()
    return mutate(data,apply)


def painted_page(width, height, paint):
    # Qt embeds the glyphs used by the replacement, including characters missing from the original font subset.
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    writer = QPdfWriter(buffer)
    writer.setResolution(720)
    writer.setPageSize(QPageSize(QSizeF(width,height),QPageSize.Point,"",QPageSize.ExactMatch))
    writer.setPageMargins(QMarginsF(),QPageLayout.Point)
    painter = QPainter(writer)
    try:
        painter.setRenderHint(QPainter.LosslessImageRendering)
        painter.scale(10,10)
        paint(painter)
    finally:
        painter.end()
    del writer
    return bytes(buffer.data())


def add_content(data, index, paint, remove=None):
    if remove is not None:
        data = modify_object(data,index,remove)
    with pdf.PdfDocument(data) as doc:
        space = PageSpace(doc[index])
    overlay = PdfReader(io.BytesIO(painted_page(space.width,space.height,paint))).pages[0]
    writer = PdfWriter(clone_from=io.BytesIO(data))
    # Merge real text/image operations into the page stream so other PDF editors can select them.
    writer.pages[index].merge_transformed_page(overlay,space.placement())
    return pdf_bytes(writer)


def put_text(data, index, text, origin, size=14, original=None):
    def paint(p):
        font = QFont(original.family if original and original.family else "Microsoft YaHei")
        font.setPixelSize(max(1,round(size)))
        if original:
            font.setBold(original.bold)
            p.setPen(QColor(original.color))
        p.setFont(font)
        p.translate(*origin)
        if original:
            p.rotate(original.angle)
        for row,line in enumerate(text.splitlines()):
            p.drawText(QPointF(0,row*size*1.3),line)
    return add_content(data,index,paint,original)


def put_image(data,index,image,rect,original=None):
    if image.isNull() or rect.isEmpty():
        raise ValueError("图片或放置范围无效。")
    return add_content(data,index,lambda p:p.drawImage(rect,image),original)


def raster_page(data,index,image,size=None):
    return raster_pages(data,((index,image,size),))


def raster_pages(data,changes):
    from pypdf.generic import DictionaryObject, NameObject
    reader = None
    replacements = {}
    with pdf.PdfDocument(data) as doc:
        for index,image,size in changes:
            if reader is None:
                reader = PdfReader(io.BytesIO(data))
            # Detach only this page before cloning. /Contents can be a direct array,
            # and other pages may reference the very same array, streams or resources.
            target = reader.pages[index].indirect_reference.get_object()
            target.pop("/Contents",None)
            target.pop("/Annots",None)
            target[NameObject("/Resources")] = DictionaryObject()
            page = doc[index]
            try:
                space = PageSpace(page)
                width,height = size or (space.width,space.height)
                layer = painted_page(width,height,lambda p:p.drawImage(QRectF(0,0,width,height),image))
                replacements[index] = (layer,space,size)
            finally:
                page.close()
    if reader is None:
        return data
    writer = PdfWriter(clone_from=reader)
    for index,replacement in replacements.items():
        replace_page_image(writer.pages[index],*replacement)
    return pdf_bytes(writer)


def replace_page_image(target,layer,space,size):
    from pypdf.generic import RectangleObject
    matrix = space.placement()
    if size:
        width,height = size
        target.rotation = 0
        target.mediabox = RectangleObject((0,0,width,height))
        for key in ("/CropBox","/TrimBox","/BleedBox","/ArtBox","/UserUnit"):
            target.pop(key,None)
        matrix = (1,0,0,1,0,0)
    target.merge_transformed_page(PdfReader(io.BytesIO(layer)).pages[0],matrix)


def page_command(data,index,command,other=None):
    def apply(doc):
        if command == "blank":
            w,h = doc.get_page_size(index)
            doc.new_page(w,h,index+1).close()
        elif command == "insert":
            with pdf.PdfDocument(other) as imported:
                doc.import_pages(imported,index=index+1)
        elif command == "delete" and len(doc)>1:
            doc.del_page(index)
        elif command == "rotate":
            page = doc[index]
            page.set_rotation((page.get_rotation()+90)%360)
            page.close()
        elif command in ("left","right"):
            dst = index + (-1 if command=="left" else 1)
            if not 0<=dst<len(doc) or not raw.FPDF_MovePages(doc,(ctypes.c_int*1)(index),1,dst):
                raise ValueError("无法移动当前页。")
        else:
            raise ValueError("文档至少需要保留一页。")
    return mutate(data,apply)

