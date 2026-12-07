"""Commands specific to the drawing canvas. Operate on the staged document and its undo history."""
from fastcapture.ui.i18n import DisplayMenu, tr
from pathlib import Path
from math import hypot
from PySide6.QtCore import Qt,QPointF,QRectF
from PySide6.QtGui import QTransform
from PySide6.QtWidgets import QMenu,QFileDialog,QMessageBox,QInputDialog,QColorDialog
from fastcapture.documents.document import flatten,mark_bounds,save_file,bitmap_data,png
from fastcapture.editor.canvas import object_outline
from fastcapture.ui.icons import icon
from fastcapture.editor.selection import extract
from fastcapture.editor.edit_clipboard import write_pixels
import base64,json

def action(menu,title,glyph,fn):
    a=menu.addAction(icon(glyph),title)
    a.triggered.connect(lambda checked=False:fn())
    return a

def translated(mark,dx,dy):
    return dict(mark,points=[[x+dx,y+dy] for x,y in mark["points"]])

def align(d,mode):
    ids=sorted(d.canvas.multi|{d.canvas.selected})
    if len(ids)<2 or ids[0]<0:return
    marks=list(d.marks)
    ref=mark_bounds(marks[d.canvas.selected])
    for i in ids:
        m=marks[i];box=mark_bounds(m)
        if mode in ("左对齐","右对齐","顶对齐","底对齐"):
            dx=ref.left()-box.left() if mode=="左对齐" else ref.right()-box.right() if mode=="右对齐" else 0
            dy=ref.top()-box.top() if mode=="顶对齐" else ref.bottom()-box.bottom() if mode=="底对齐" else 0
            marks[i]=translated(m,dx,dy)
        else:
            sx=ref.width()/box.width() if box.width() and mode in ("等宽","等尺寸") else 1
            sy=ref.height()/box.height() if box.height() and mode in ("等高","等尺寸") else 1
            if not sx or not sy:continue
            if m["kind"] in ("text","curvetext","number","callout","ovalcallout") or "stretch" in m:
                old=m.get("stretch",(1,1))
                marks[i]=dict(m,stretch=[min(100000,sx*old[0]),min(100000,sy*old[1])])
            else:
                marks[i]=dict(m,points=[[box.x()+(x-box.x())*sx,box.y()+(y-box.y())*sy] for x,y in m["points"]])
    d.change(marks,d.canvas.selected)
    d.canvas.multi=set(ids)

def object_command(d,cmd):
    i=d.canvas.selected
    if i<0:return
    marks=list(d.marks);m=marks[i];pts=m["points"]
    if cmd in ("置顶","置底"):
        marks.pop(i);i=len(marks) if cmd=="置顶" else 0
        marks.insert(i,m)
    elif cmd=="合并到底图":
        d.change(marks[i+1:],base=flatten(d.base,marks[:i+1]));return
    elif cmd=="交换起终点": marks[i]=dict(m,points=pts[::-1])
    elif cmd in ("水平拉直","垂直拉直","拉直"):
        a,b=pts[0],pts[-1]
        if m["kind"] in ("brace","bracket") and cmd!="拉直":
            horizontal=cmd=="水平拉直"
            if horizontal!=m.get("bracket_horizontal",False):
                cx,cy=(a[0]+b[0])/2,(a[1]+b[1])/2
                points=[[cx+y-cy,cy+x-cx] for x,y in pts]
            else:points=pts
            marks[i]=dict(m,points=points,bracket_horizontal=horizontal,bracket_shape=m.get("bracket_shape","[" if m["kind"]=="bracket" else "{"))
        elif cmd=="拉直":marks[i]=dict(m,points=[a,b])
        else:marks[i]=dict(m,points=[[x,a[1]] if cmd=="水平拉直" else [a[0],y] for x,y in pts])
    elif cmd in ("插入文字","编辑线条文字","文字重新对齐"):
        if cmd=="文字重新对齐":marks[i]=dict(m,line_label_offset=[0,0])
        else:
            text,ok=QInputDialog.getText(d,cmd,tr("文字"),text=m.get("line_label",""))
            if not ok:return
            marks[i]=dict(m,line_label=text)
    elif cmd=="原始大小":
        im=bitmap_data(m["png"]);x,y=pts[0]
        marks[i]=dict(m,points=[[x,y],[x+im.width(),y+im.height()]])
    elif m["kind"]=="bitmap":
        im=bitmap_data(m["png"])
        transform=QTransform()
        if cmd in ("水平翻转","垂直翻转"):transform.scale(-1 if cmd=="水平翻转" else 1,-1 if cmd=="垂直翻转" else 1)
        else:transform.rotate(-90 if cmd=="左转 90°" else 90)
        result=im.transformed(transform,Qt.SmoothTransformation)
        box=mark_bounds(m)
        if "90" in cmd:
            center=box.center();box.setSize(box.size().transposed());box.moveCenter(center)
        marks[i]=dict(m,png=base64.b64encode(png(result)).decode("ascii"),points=[list(box.topLeft().toTuple()),list(box.bottomRight().toTuple())])
        if "selection_shape" in m:
            mask=bitmap_data(m["selection_shape"]).transformed(transform,Qt.SmoothTransformation)
            marks[i]["selection_shape"]=base64.b64encode(png(mask)).decode("ascii")
            marks[i].pop("selection_source",None)
    elif cmd=="水平翻转":
        cx=mark_bounds(m).center().x();marks[i]=dict(m,points=[[2*cx-x,y] for x,y in pts])
    d.change(marks,i)
    d.sync_selection()

def strip(d,horizontal,insert):
    import fastcapture.editor.image_effects as fx
    box=d.canvas_selection
    if box.isEmpty():return
    start=box.y() if horizontal else box.x()
    n=box.height() if horizontal else box.width()
    if not insert and n>=(d.base.height() if horizontal else d.base.width()):return
    w=d.base.width()+(n if insert and not horizontal else 0)
    h=d.base.height()+(n if insert and horizontal else 0)
    if w*h>max(64000000,d.base.width()*d.base.height()):return
    d.change([],base=fx.strip(flatten(d.base,d.marks),horizontal,insert,start,n,d.canvas.color))

def output(d,kind):
    if kind=="保存图像" and d.session and d.session.capture:
        d.session.accept()
        return
    d.finish_pending()
    image=flatten(d.base,d.marks)
    if kind=="复制整图":write_pixels(image);return
    if kind=="保存图像":
        f,_=QFileDialog.getSaveFileName(d,tr("保存绘图"),"","PNG (*.png);;JPEG (*.jpg);;WebP (*.webp);;可编辑工程 (*.fcimg)")
        if f:
            try:save_file(Path(f),d.base,d.marks)
            except (OSError,ValueError) as ex:QMessageBox.warning(d,tr("保存失败"),str(ex))
        return
    if not d.canvas.mask.isEmpty():image=extract(image,d.canvas.mask)
    elif d.canvas.selected>=0:
        box=object_outline(d.marks[d.canvas.selected]).boundingRect().toAlignedRect().intersected(image.rect())
        if not box.isEmpty():image=image.copy(box)
    if kind=="贴到桌面":
        # Keep the desktop pin alive after the drawing editor closes.
        owner=d.session.editor if d.session else d.parentWidget()
        controller=getattr(owner,"app",None)
        if controller is not None and hasattr(controller,"pin"):
            controller.pin(image,screen=d.screen())
            return
        from fastcapture.capture.screen_tools import Pin
        pin=Pin(image,screen=d.screen());pin.show()
        if not hasattr(d,"pins"):d.pins=[]
        d.pins.append(pin)
    else:
        from fastcapture.integrations.ocr import OcrDialog
        OcrDialog(image,d).exec()

def menu_for(d,pos):
    c=d.canvas
    if c.vertices:return
    from fastcapture.editor.drawing_layers import hit_layers,layer_menu
    point=c.mapToScene(pos)
    hits=hit_layers(d.marks,point)
    hit=c.selected if c.selected in hits and c.selected in c.multi else next((i for i in hits if i in c.multi),next(iter(hits),-1))
    if hit>=0 and c.mask.isEmpty():
        if c.tool!="move":d.choose("move")
        if hit not in c.multi:c.multi.clear()
        c.selected=hit;d.sync_selection()
    menu=DisplayMenu(d)
    def select_layers(i,ids):
        c.set_mask()
        if c.tool!="move":d.choose("move")
        c.multi=set(ids)
        c.selected=i
        d.sync_selection()
        c.viewport().update()
    def commit(marks,i,ids):
        # Equal-looking objects still have independently addressable stack positions.
        d.change(marks,i,base=d.base)
        select_layers(i,ids)
    selected=c.multi|({c.selected} if c.selected>=0 else set())
    layer_menu(menu,d.marks,hits,selected,select_layers,commit)
    if not c.mask.isEmpty():
        for name,glyph in (("裁剪","crop"),("模糊","blur"),("聚光灯","spotlight"),("复制选区","copy"),("剪切选区","cut"),("填色","bucket"),("清除","cross"),("粘贴选区","paste")):
            action(menu,name,glyph,lambda n=name:d.region_action(n))
        sub=menu.addMenu(icon("expand"),"移除或插入条带")
        for horizontal,axis in ((True,"水平"),(False,"垂直")):
            for insert,verb in ((True,"插入"),(False,"移除")):
                action(sub,verb+axis+"条带","expand",lambda h=horizontal,i=insert:strip(d,h,i))
    elif hit>=0:
        m=d.marks[hit];kind=m["kind"]
        if kind in ("text","callout","ovalcallout","curvetext"):
            action(menu,"编辑文字","text",lambda:d.begin_text(m["points"][0],hit))
        if kind=="bitmap":
            for cmd in ("水平翻转","垂直翻转","左转 90°","右转 90°","原始大小"):action(menu,cmd,"rotate",lambda k=cmd:object_command(d,k))
        if m.get("source_tool")=="emoji":action(menu,"更换表情","emoji",lambda:d.extra_strip.controls["symbol"][1].setFocus())
        if kind in ("line","arrow","doublearrow","elbow","fancy","polyline","curve","dimension","pen","brace","bracket","blockarrow"):
            commands=["编辑线条文字" if m.get("line_label") else "插入文字","文字重新对齐","交换起终点","水平拉直","垂直拉直","拉直"]
            if m.get("line_label"):
                def place_label():
                    pts=m["points"]
                    offset=[point.x()-(pts[0][0]+pts[-1][0])/2,point.y()-(pts[0][1]+pts[-1][1])/2]
                    marks=list(d.marks)
                    marks[hit]=dict(m,line_label_offset=offset)
                    d.change(marks,hit)
                action(menu,"将文字移到此处","text",place_label)
            if kind in ("brace","bracket"):commands.append("水平翻转")
            for cmd in commands:action(menu,cmd,"line",lambda k=cmd:object_command(d,k))
        if len(c.multi|{hit})>1:
            sub=menu.addMenu(icon("move"),"对齐选中对象")
            for cmd in ("左对齐","右对齐","顶对齐","底对齐","等宽","等高","等尺寸"):
                action(sub,cmd,"move",lambda k=cmd:align(d,k))
        action(menu,"合并到底图","combine",lambda:object_command(d,"合并到底图"))
        action(menu,"复制","copy",d.copy_selection)
        action(menu,"剪切","cut",lambda:d.copy_selection(True))
        action(menu,"删除","cross",lambda:d.object_action("delete"))
    action(menu,"粘贴","paste",d.paste)
    action(menu,"合并全部标注","combine",lambda:d.change([],base=flatten(d.base,d.marks)))
    for cmd,glyph in (("截图取字","ocr"),("贴到桌面","pin"),("复制整图","copy"),("保存图像","save")):
        action(menu,cmd,glyph,lambda k=cmd:output(d,k))
    menu.exec(c.viewport().mapToGlobal(pos))


def color_schemes(d):
    """Store editable color combinations separately from the tool's current appearance."""
    from PySide6.QtGui import QPixmap,QPainter,QIcon,QColor
    kind=d.current_kind()
    key="draw/schemes/"+kind
    standard=[dict(color=c,fill=f,border_color=c,step_fill=f,step_ink=c) for c,f in (
        ("#ad2635","#ffed9e"),("#256749","#c5f1db"),("#284f87","#deedff"),("#393939","#ffffff"))]
    try: items=json.loads(d.settings.value(key,"null")) or []
    except (ValueError,TypeError):items=[]
    if not d.settings.contains(key):items=list(standard)
    current=dict(color=d.canvas.color,fill=d.fill_color)
    current.update({k:v for k,v in d.extra.items() if k in ("outer_color","border_color","step_ink","step_fill")})
    current.update({k:d.text_style.get(k,"") for k in ("text_bg","text_edge")})
    def store():d.settings.setValue(key,json.dumps(items))
    def add(index,replace=False):
        if replace:items[index]=dict(current)
        else:items.insert(index,dict(current))
        store()
    def apply(colors):
        d.canvas.color=colors["color"];d.fill_color=colors["fill"]
        d.extra.update({k:v for k,v in colors.items() if k in d.extra})
        d.text_style.update({k:v for k,v in colors.items() if k in ("text_bg","text_edge")})
        values=dict(colors)
        if not d.filled.isChecked() and kind not in ("callout","ovalcallout"):values.pop("fill",None)
        d.restyle(**values);d.refresh()
    def remove(i):items.pop(i);store()
    def reset():items[:]=standard;store()
    menu=DisplayMenu(d)
    for i,colors in enumerate(items):
        swatch=QPixmap(32,16);swatch.fill(QColor(colors["fill"]))
        with QPainter(swatch) as painter:painter.fillRect(0,0,16,16,QColor(colors["color"]))
        sub=menu.addMenu(QIcon(swatch),colors["color"]+" / "+colors["fill"])
        action(sub,"应用","bucket",lambda v=colors:apply(v))
        action(sub,"在此插入当前配色","paste",lambda n=i:add(n))
        action(sub,"用当前配色更新","draw",lambda n=i:add(n,True))
        action(sub,"删除","cross",lambda n=i:remove(n))
    action(menu,"添加当前配色","copy",lambda:add(len(items)))
    action(menu,"恢复默认配色","undo",reset)
    menu.exec(d.scheme_button.mapToGlobal(d.scheme_button.rect().bottomLeft()))
