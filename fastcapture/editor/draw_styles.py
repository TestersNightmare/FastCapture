"""Drawing-page properties and geometry shared by preview, project export and hit testing."""
from fastcapture.ui.i18n import ChoiceCombo, tr
from math import hypot
from fastcapture.ui.icons import color_swatch
from PySide6.QtCore import Qt,QPointF,QRectF,QSizeF
from PySide6.QtGui import QColor,QBrush,QPen,QPainterPath,QPainterPathStroker,QPolygonF,QTransform,QLinearGradient,QFont
from PySide6.QtWidgets import (QWidget,QGridLayout,QHBoxLayout,QLabel,QCheckBox,QPushButton,
    QComboBox,QColorDialog,QScrollArea,QFrame,QSizePolicy)

LINE={"line","arrow","doublearrow","elbow","pen","polyline","curve","dimension","fancy"}
BORDER=LINE|{"region","rect","rounded","ellipse","brace","bracket"}
SHADOW=LINE|{"crop","region","text","curvetext","callout","ovalcallout","number","rect","rounded","ellipse","polygon",
    "blockarrow","star","highlight","marker","stamp","bitmap","pointer","emoji","lens","brace","bracket","check","cross"}
BADGE_FONT_SIZES={"小":5,"中":8,"大":12}
SHAPES=("矩形","圆角矩形","椭圆")
FX=("无","平滑模糊","马赛克")
ENDS=("无","箭头","空心箭头","开放箭头","圆点","空心圆","方块","菱形","竖线")
DASH=("实线","虚线","点线","点划线","双点划线")
DASH_PENS=(Qt.SolidLine,Qt.DashLine,Qt.DotLine,Qt.DashDotLine,Qt.DashDotDotLine)
POINTERS=("箭头","手形","文本","十字","左击","右击","忙碌","上下","左右","左上右下","右上左下","四向","信息","疑问","错误","确定","取消","提示","笑脸")
EMOJIS=tuple("🙂😊😮😢😄😂😍😎😉🤔😴😅😆😇🥰😘😋😜🤩🥳😏😐🙄😬😱😡🤯🥺😔😭😤😵🤫🤗🫡👍👎👌👏🙏💪✌👋👉👈👆👇💡🔥⭐✅❌❗❓💯🎉🚀🌞🌈")+("❤️",)
# Tool families come from the reference Drawing property pages. Limits are in image pixels.
FIELDS=[
 ("expand_mode","扩展方式",{"expand"},("四边","宽高与锚点"),"四边"),
 ("anchor","原图位置",{"expand"},("左上","上","右上","左","居中","右","左下","下","右下"),"居中"),
 ("expand_w","增加宽度",{"expand"},(0,100000),32),("expand_h","增加高度",{"expand"},(0,100000),32),
 ("edge_first","先应用边缘效果",{"expand"},bool,False),
 ("edge_border","边框宽度",{"expand"},(0,1024),1),("edge_color","边框颜色",{"expand"},"color","#202020"),
 ("edge_depth","阴影偏移",{"expand"},(0,200),5),("edge_soft","阴影柔化",{"expand"},(0,100),3),
 ("edge_dark","阴影不透明度",{"expand"},(0,100),50),("edge_tear","撕边深度",{"expand"},(0,150),0),
 ("edge_fade","渐隐宽度",{"expand"},(0,500),0),
 *[(f"edge_{side}",name,{"expand"},bool,True) for side,name in (("top","上边"),("right","右边"),("bottom","下边"),("left","左边"))],
 ("line_start","起点",LINE,ENDS,"无"),("line_end","终点",LINE,ENDS,"无"),
 ("head_length","箭头长度 %",{"blockarrow"},(5,90),36),
 ("head_width","箭头宽度 %",{"blockarrow"},(10,300),100),
 ("shaft_width","箭杆占宽 %",{"blockarrow"},(5,95),42),
 ("end_size","端点大小",LINE,(1,10),5),
 ("dash_style","线型",BORDER,DASH,"实线"),
 ("outer_width","外描边",BORDER,(0,10),0),("outer_color","轮廓色",BORDER,"color","#ffffff"),
 ("smooth_path","平滑",{"pen","polyline"},bool,False),
 ("closed_path","闭合",{"polyline","curve"},bool,False),
 ("start_dot","起点圆点",{"fancy"},bool,False),("fade_in","渐变",{"fancy"},bool,False),
 ("round_join","圆角连接",{"fancy"},bool,False),
 ("bracket_shape","括号形状",{"brace","bracket"},("{","}","[","]","(",")","〈","〉"),"{"),
 ("area_shape","区域形状",{"blur","mosaic","highlight"},SHAPES,"矩形"),
 ("strength","强度",{"blur","mosaic","crop"},("25%","50%","75%","100%"),"50%"),
 ("region_mode","选区模糊",{"crop"},("平滑模糊","马赛克"),"平滑模糊"),
 ("select_shape","选区形状",{"crop"},("矩形","椭圆","圆角矩形","自由手绘","多边形"),"矩形"),
 ("brush_effect","画笔效果",{"eraser","marker","highlight","polygon"},FX,"无"),
 ("marker_tip","笔尖",{"marker"},("圆头","平头"),"圆头"),
 ("highlight_border","边框",{"highlight"},bool,False),("indent","内凹",{"highlight"},bool,False),
 ("polygon_highlight","高亮",{"polygon"},bool,False),
 ("erase_mode","擦除方式",{"eraser"},("透明","指定颜色"),"透明"),
 ("lens_percent","放大倍率",{"lens"},("150%","200%","250%"),"200%"),
 ("lens_shine","镜面高光",{"lens"},bool,False),
 ("border_color","边框色",{"number","callout","ovalcallout"},"color","#555555"),
 ("step_fill","底色",{"number"},"color","#ffffff"),("step_ink","数字色",{"number"},"color","#d93630"),
 ("badge","编号外形",{"number"},("圆形","方形","圆角方形","菱形","无底框"),"圆形"),
 ("badge_size","编号大小",{"number"},("小","中","大"),"中"),
 ("line_space","行距",{"callout","ovalcallout","text"},(0,60),0),
 ("text_top","顶端对齐",{"callout","ovalcallout"},bool,False),
 ("round_rect","圆角矩形",{"rect","rounded"},bool,False),
 ("box_round","圆角边框",{"callout"},bool,True),("box_bg","文本框底色",{"callout"},bool,True),
 ("text_edge_width","文字描边宽度",{"text","curvetext"},(0,10),1),
 ("symbol","表情",{"emoji"},EMOJIS,"🙂"),("symbol_size","表情大小",{"emoji"},("小","中","大"),"中"),
 ("cursor","指针图形",{"pointer"},POINTERS,"箭头"),
 ("click","按键",{"pointer"},("无","左键","右键"),"无"),("cursor_hl","高亮指针",{"pointer"},bool,False),
 ("shadow_x","水平偏移",SHADOW,(-30,30),2),("shadow_y","垂直偏移",SHADOW,(-30,30),2),
 ("softness","阴影模糊",SHADOW,(0,30),3),("darkness","阴影深度 %",SHADOW,(0,100),80),
]
DEFAULTS={key:default for key,title,kinds,values,default in FIELDS}
def defaults(kind):
    values={key:default for key,title,kinds,items,default in FIELDS if kind in kinds}
    if kind in ("arrow","doublearrow","dimension","fancy"): values["line_end"]="箭头"
    if kind in ("doublearrow","dimension"): values["line_start"]="箭头"
    if kind=="number":values["border_color"]="#d93630"
    if kind=="rounded":values["round_rect"]=True
    if kind=="bracket": values["bracket_shape"]="["
    return values

def validate(mark):
    for key,title,_,spec,_ in FIELDS:
        if key not in mark: continue
        v=mark[key]
        if spec is bool: ok=type(v) is bool
        elif spec=="color": ok=isinstance(v,str) and QColor(v).isValid()
        elif isinstance(spec[0],int): ok=type(v) is int and spec[0]<=v<=spec[1]
        elif key=="symbol": ok=isinstance(v,str) and 0<len(v)<=32
        else: ok=v in spec
        if not ok: raise ValueError("绘图属性无效 · "+title)

class PropertyStrip(QScrollArea):
    def __init__(self,panel):
        super().__init__()
        self.panel=panel
        self.setFrameShape(QFrame.NoFrame)
        self.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        self.setWidgetResizable(True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.body=QWidget()
        self.body.setObjectName('fcPropertyBody')
        self.grid=QGridLayout(self.body)
        self.grid.setContentsMargins(0,0,0,0)
        self.grid.setSpacing(6)
        self.grid.setColumnStretch(4,1)
        self.grid.setAlignment(Qt.AlignLeft|Qt.AlignTop)
        self.setWidget(self.body)
        self.controls={}
        self.shown=None
        from fastcapture.editor.drawing import PropertySlider
        for key,title,kinds,spec,default in FIELDS:
            box=QWidget(self.body)
            box.setSizePolicy(QSizePolicy.Maximum,QSizePolicy.Fixed)
            row=QHBoxLayout(box)
            row.setContentsMargins(0,0,0,0)
            row.setSpacing(4)
            row.setAlignment(Qt.AlignLeft|Qt.AlignVCenter)
            if spec is bool:
                from fastcapture.ui.option_widgets import parameter_toggle
                art={"text_top":"align_left","box_round":"rounded","box_bg":"bucket","round_rect":"rounded",
                    "smooth_path":"curve","closed_path":"polygon","start_dot":"number_plain","round_join":"rounded",
                    "fade_in":"gradient","polygon_highlight":"highlight","highlight_border":"rect","indent":"elbow",
                    "lens_shine":"sun","cursor_hl":"spotlight","edge_first":"edgefx"}
                w=parameter_toggle(title,art.get(key,"rect"),bool(panel.session))
                w.toggled.connect(lambda value,k=key:self.changed(k,value))
            elif spec=="color":
                w=QPushButton(title)
                w.clicked.connect(lambda checked=False,k=key:self.color(k))
            else:
                row.addWidget(QLabel(title))
                if isinstance(spec[0],int):
                    w=PropertySlider(title,*spec,default,"")
                    if panel.session:
                        w.slider.hide()
                        w.field.setFixedWidth(w.field.fontMetrics().horizontalAdvance(str(max(abs(spec[0]),spec[1])))+25+(6 if spec[0]<0 else 0))
                    w.slider.adjustmentStarted.connect(panel.begin_slider)
                    w.slider.adjustmentFinished.connect(panel.end_slider)
                    w.valueChanged.connect(lambda value,k=key:self.changed(k,value))
                elif panel.session and key!="symbol":
                    from fastcapture.ui.option_widgets import parameter_choices
                    w=parameter_choices(title,key,spec)
                    w.currentIndexChanged.connect(lambda _,k=key,control=w:self.changed(k,control.currentText()))
                elif len(spec)<=3:
                    # Use equal, directly selectable buttons for the short choices on the reference footer.
                    from fastcapture.ui.option_widgets import Choices
                    w=Choices(always_buttons=True)
                    images={"矩形":"rect","圆角矩形":"rounded","椭圆":"ellipse","平滑模糊":"blur","马赛克":"mosaic",
                            "无":"cross","圆头":"ellipse","平头":"rect","透明":"eraser","指定颜色":"bucket"}
                    for value in spec:w.addItem(value,glyph_name=images.get(value,"lens" if key=="lens_percent" else "settings"))
                    w.currentIndexChanged.connect(lambda _,k=key,control=w:self.changed(k,control.currentText()))
                else:
                    w=ChoiceCombo()
                    w.addItems(spec)
                    if key=="symbol":
                        w.setEditable(True)
                        w.lineEdit().setMaxLength(32)
                        w.lineEdit().editingFinished.connect(lambda:self.changed("symbol",self.controls["symbol"][1].currentText()))
                    w.currentTextChanged.connect(lambda value,k=key:self.changed(k,value))
            w.setAccessibleName(tr(title))
            row.addWidget(w)
            self.controls[key]=box,w
            box.hide()

    def changed(self,key,value):
        if self.panel.loading or not value and key=="symbol": return
        self.panel.extra[key]=value
        changes={key:value}
        if key=="badge_size":
            from PySide6.QtCore import QSignalBlocker
            # A preset sets the actual text size and the badge in a single undoable edit.
            with QSignalBlocker(self.panel.font_size):self.panel.font_size.setValue(BADGE_FONT_SIZES[value])
            changes.update(font_size=BADGE_FONT_SIZES[value],badge_fit_text=True)
        self.panel.restyle(**changes)
        if key=="select_shape": self.panel.canvas.vertices=[]
        if key in ("expand_mode","edge_first","round_rect"):
            self.panel.refresh()
        elif self.panel.current_kind()=="expand":
            self.panel.update_expand_size()

    def color(self,key):
        w=self.controls[key][1]
        col=QColorDialog.getColor(QColor(self.panel.extra.get(key,DEFAULTS[key])),self,w.accessibleName())
        if col.isValid():
            self.changed(key,col.name())
            w.setIcon(color_swatch(col.name()))

    def sync(self,kind,values,shadow):
        from PySide6.QtCore import QSignalBlocker
        shown=[]
        for key,title,kinds,spec,default in FIELDS:
            box,w=self.controls[key]
            # The radius field is the only corner control, also when inspecting a saved rectangle.
            active=key!="round_rect" and kind in kinds and (key not in ("shadow_x","shadow_y","softness","darkness") or shadow)
            if key.startswith("edge_") and key!="edge_first":active=active and values.get("edge_first",False)
            if key in ("anchor","expand_w","expand_h"):active=active and values.get("expand_mode")=="宽高与锚点"
            box.setVisible(active)
            if not active: continue
            shown.append(key)
            value=values.get(key,default)
            with QSignalBlocker(w):
                if spec is bool: w.setChecked(value)
                elif spec=="color": w.setIcon(color_swatch(value))
                elif isinstance(spec[0],int): w.setValue(value)
                else: w.setCurrentText(value)
        if getattr(self.panel,"parameter_bar",None) is not None:
            # The compact workbench owns these same fields and their positions.
            self.shown=tuple(shown)
            return
        if tuple(shown)!=self.shown:
            self.shown=tuple(shown)
            for box,w in self.controls.values(): self.grid.removeWidget(box)
            # Shared line and shadow controls keep the same order and column across tool families.
            shared=("dash_style","outer_width","outer_color")
            shadows=("shadow_x","shadow_y","softness","darkness")
            common=[k for k in shared if k in shown]
            details=[k for k in shown if k not in shared and k not in shadows]
            if self.panel.session:
                for col,k in enumerate(common+details+[k for k in shadows if k in shown]):
                    self.grid.addWidget(self.controls[k][0],0,col)
                self.body.setVisible(bool(shown))
                return
            for k in common:
                self.grid.addWidget(self.controls[k][0],0,shared.index(k))
            for i,k in enumerate(details):
                self.grid.addWidget(self.controls[k][0],int(bool(common))+i//4,i%4)
            rows=int(bool(common))+(len(details)+3)//4
            for i,k in enumerate(shadows):
                if k in shown: self.grid.addWidget(self.controls[k][0],rows,i)
            rows+=int(any(k in shown for k in shadows))
            self.setFixedHeight(rows*(max(26,self.fontMetrics().height()+10)+3)+16)
        if not self.panel.session:
            self.setVisible(bool(shown))

def geometric_path(shape,box):
    vertices={"三角形":((.5,0),(1,1),(0,1)), "菱形":((.5,0),(1,.5),(.5,1),(0,.5)),
              "六边形":((.25,0),(.75,0),(1,.5),(.75,1),(.25,1),(0,.5))}
    path=QPainterPath()
    path.addPolygon(QPolygonF([QPointF(box.left()+x*box.width(),box.top()+y*box.height()) for x,y in vertices[shape]]))
    path.closeSubpath()
    return path


def area_path(m,box):
    path=QPainterPath()
    shape=m.get("area_shape","矩形")
    if shape=="椭圆": path.addEllipse(box)
    elif shape=="圆角矩形": path.addRoundedRect(box,min(12,box.width()/4),min(12,box.height()/4))
    else: path.addRect(box)
    return path

def line_path(m):
    pts=[QPointF(*xy) for xy in m["points"]]
    path=QPainterPath(pts[0])
    if m["kind"]=="curve" and m.get("three_point_arc") and len(pts)>=3:
        # Affinely map the two endpoints and crown of a unit semicircle to the three clicks.
        a,crown,b=pts[:3]
        center=(a+b)/2
        u,v=(b-a)/2,crown-center
        arc=QPainterPath()
        unit=QRectF(-1,-1,2,2)
        arc.arcMoveTo(unit,180)
        arc.arcTo(unit,180,180)
        return QTransform(u.x(),u.y(),v.x(),v.y(),center.x(),center.y()).map(arc)
    if m["kind"]=="elbow":
        a,b=pts[0],pts[-1]
        path.lineTo(QPointF(b.x(),a.y()) if m.get("horizontal_first") else QPointF(a.x(),b.y()))
    if m.get("smooth_path") or m["kind"]=="curve":
        for i in range(1,len(pts)-1):path.quadTo(pts[i],(pts[i]+pts[i+1])/2)
    else:
        for pt in pts[1:-1]:path.lineTo(pt)
    path.lineTo(pts[-1])
    if m.get("closed_path") or m["kind"]=="polygon": path.closeSubpath()
    return path

def cap(tip,tail,size,style):
    path=QPainterPath()
    v=tip-tail
    length=hypot(v.x(),v.y())
    if length<.001 or style=="无": return path
    v/=length
    n=QPointF(-v.y(),v.x())
    if style in ("圆点","空心圆"): path.addEllipse(tip,size*.37,size*.37)
    elif style=="方块": path.addRect(QRectF(tip-QPointF(size/3,size/3),QSizeF(size*2/3,size*2/3)))
    elif style=="竖线":
        path.moveTo(tip+n*size*.45);path.lineTo(tip-n*size*.45)
    elif style=="菱形":
        path.addPolygon(QPolygonF([tip,tip-v*size*.5+n*size*.35,tip-v*size,tip-v*size*.5-n*size*.35]));path.closeSubpath()
    else:
        path.moveTo(tip-v*size+n*size*.47);path.lineTo(tip);path.lineTo(tip-v*size-n*size*.47)
        if style!="开放箭头":
            # The inset fourth vertex gives both filled and outlined tips a dart silhouette.
            path.lineTo(tip-v*size*.64)
            path.closeSubpath()
    return path

def line_shapes(m):
    path=line_path(m)
    pts=[QPointF(*xy) for xy in m["points"]]
    size=max(9,m["width"]*4)*m.get("head_scale",100)/100*m.get("end_size",5)/5
    pieces=[]
    for tip,rest,key in ((pts[0],pts[1:],"line_start"),(pts[-1],reversed(pts[:-1]),"line_end")):
        tail=next((p for p in rest if p!=tip),tip)
        style=m.get(key,"无")
        pieces.append((cap(tip,tail,size,style),style))
    if m.get("start_dot"):
        dot=QPainterPath();dot.addEllipse(pts[0],size*.25,size*.25);pieces.append((dot,"圆点"))
    return path,pieces

ARROW_ENDS={"箭头","空心箭头","开放箭头"}

def shaft_envelope(tip,tail,width):
    # Stop the wide shaft from protruding through the head near its acute vertex.
    v=tail-tip
    length=hypot(v.x(),v.y())
    path=QPainterPath()
    if length:
        reach=length+width*2
        v*=reach/length
        wing=QPointF(-v.y(),v.x())*.47
        path.addPolygon(QPolygonF([tip,tip+v+wing,tip+v-wing]))
        path.closeSubpath()
    return path

def draw_line(p,m):
    path,caps=line_shapes(m)
    color=QColor(m["color"])
    brush=QBrush(color)
    if m.get("fade_in") and path.length()>0:
        gradient=QLinearGradient(path.pointAtPercent(0),path.pointAtPercent(1))
        transparent=QColor(color);transparent.setAlpha(0)
        gradient.setColorAt(0,transparent);gradient.setColorAt(1,color)
        brush=QBrush(gradient)
    style=DASH_PENS[DASH.index(m.get("dash_style","虚线" if m.get("dashed") else "实线"))]
    for border in ([True,False] if m.get("outer_width") else [False]):
        ink=QBrush(QColor(m.get("outer_color","#ffffff"))) if border else brush
        width=m["width"]+(2*m.get("outer_width",0) if border else 0)
        pen=QPen(ink,width,style,Qt.RoundCap,Qt.RoundJoin if m.get("round_join",True) else Qt.MiterJoin)
        p.setPen(pen);p.setBrush(Qt.NoBrush)
        # Clip the shaft at hollow caps so their transparent centres stay genuinely open.
        hollow=[shape for shape,name in caps if name=="空心箭头"]
        p.save()
        if m["kind"] in ("arrow","doublearrow"):
            a,b=QPointF(*m["points"][0]),QPointF(*m["points"][-1])
            for tip,tail,key in ((a,b,"line_start"),(b,a,"line_end")):
                if m.get(key) in ARROW_ENDS:
                    p.setClipPath(shaft_envelope(tip,tail,width),Qt.IntersectClip)
        if hollow:
            clip=QPainterPath()
            clip.addRect(path.boundingRect().adjusted(-width,-width,width,width))
            for head in hollow:clip=clip.subtracted(head)
            p.setClipPath(clip,Qt.IntersectClip)
        p.drawPath(path)
        p.restore()
        pen.setStyle(Qt.SolidLine)
        pen.setWidthF(max(1,width*.5) if not border else width)
        for shape,style_name in caps:
            pointed=style_name in ARROW_ENDS
            rounded=m.get("round_join",True) and not pointed
            pen.setJoinStyle(Qt.RoundJoin if rounded else Qt.MiterJoin)
            pen.setCapStyle(Qt.RoundCap if rounded else Qt.FlatCap)
            pen.setMiterLimit(8)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush if style_name in ("空心箭头","开放箭头","竖线","空心圆") else ink)
            p.drawPath(shape)

def badge_path(shape,box):
    p=QPainterPath()
    if shape=="菱形":
        x,y=box.center().x(),box.center().y()
        p.addPolygon(QPolygonF([QPointF(x,box.top()),QPointF(box.right(),y),QPointF(x,box.bottom()),QPointF(box.left(),y)]));p.closeSubpath()
    elif shape=="圆角方形": p.addRoundedRect(box,box.width()/5,box.height()/5)
    elif shape=="圆形": p.addEllipse(box)
    else: p.addRect(box)
    return p

def bracket_path(m,a,b):
    shape=m["bracket_shape"]
    from PySide6.QtGui import QTransform
    horizontal=m.get("bracket_horizontal",False)
    if horizontal:a,b=QPointF(a.y(),a.x()),QPointF(b.y(),b.x())
    left,right=(b.x(),a.x()) if shape in ("}","]",")","〉") else (a.x(),b.x())
    top,bot=a.y(),b.y(); mid=(top+bot)/2
    p=QPainterPath(QPointF(right,top))
    if shape in ("{","}"):
        p.cubicTo(left,top,right,mid,left,mid);p.cubicTo(right,mid,left,bot,right,bot)
    elif shape in ("(",")"): p.cubicTo(left,top,left,bot,right,bot)
    elif shape in ("〈","〉"):p.lineTo(left,mid);p.lineTo(right,bot)
    else:p.lineTo(left,top);p.lineTo(left,bot);p.lineTo(right,bot)
    return QTransform(0,1,1,0,0,0).map(p) if horizontal else p

def brush_mask(m,box):
    kind=m["kind"]
    if kind in ("marker","eraser"):
        stroke=QPainterPathStroker()
        stroke.setWidth(m["width"])
        stroke.setCapStyle(Qt.SquareCap if m.get("marker_tip")=="平头" else Qt.RoundCap)
        stroke.setJoinStyle(Qt.RoundJoin)
        return stroke.createStroke(line_path(m))
    if kind=="polygon":return line_path(m)
    return area_path(m,box)
