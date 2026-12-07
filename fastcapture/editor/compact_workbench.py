"""FastCapture annotation workbench and source-built PhotoCraft tools."""
from fastcapture.ui.i18n import DisplayMenu, tr
from pathlib import Path
from copy import deepcopy
from fastcapture.ui.option_widgets import IconChoices, NumericWidth, PARAMETER_CELL
from fastcapture.ui.window_chrome import BROWSER_TITLE_HEIGHT
from PySide6.QtCore import Qt, QSize, QSignalBlocker, QObject, QEvent
from PySide6.QtGui import QColor,QPainterPath,QImage,QPixmap,QIcon,QPainter
from PySide6.QtWidgets import (QColorDialog,QComboBox,QFrame,QGridLayout,QHBoxLayout,
    QLabel,QListWidget,QListWidgetItem,QMenu,QMessageBox,QPushButton,QScrollArea,QSpinBox,
    QSizePolicy,QStackedWidget,QToolButton,QVBoxLayout,QWidget,QFileDialog,QTabBar,QAbstractItemView,QStyle,QStyleOptionViewItem,QApplication)
from fastcapture.editor.drawing import TOOL_NAMES,bitmap_mark
from fastcapture.documents.document import flatten
from fastcapture.editor.editor_layout import DocumentTabBar,DOCUMENT_TAB_STYLE
from fastcapture.editor.editor_layers import VisibilityDelegate
from fastcapture.ui.icons import editor_icon as icon
from fastcapture.editor.craft_canvas import CraftTools,transparent

# Store the ported flyout order here so opening the editor needs no external source files.
NATIVE_NAMES = dict(Move="移动",RectMarquee="矩形选框",EllipseMarquee="椭圆选框",SingleRowMarquee="单行选框",SingleColumnMarquee="单列选框",
    Lasso="套索",PolygonLasso="多边形套索",MagneticLasso="磁性套索",MagicWand="魔棒",ObjectSelection="对象选择",QuickSelection="快速选择",
    Crop="裁剪",Eraser="橡皮",BackgroundEraser="背景橡皮",MagicEraser="魔术橡皮",Pencil="铅笔",Brush="画笔",ColorReplacement="颜色替换",
    MixerBrush="混合画笔",CloneStamp="仿制图章",PatternStamp="图案图章",PaintBucket="油漆桶",Gradient="渐变",Blur="模糊",Sharpen="锐化",
    Smudge="涂抹",Dodge="减淡",Burn="加深",Sponge="海绵",Hand="抓手",RotateView="旋转视图")
# Single-entry slots are direct actions. Add another slot or flyout without changing the input dispatcher.
SLOTS = (
    ("move",("move",)),("marquee",("RectMarquee","EllipseMarquee","SingleRowMarquee","SingleColumnMarquee")),
    ("lasso",("Lasso","PolygonLasso","MagneticLasso")),("wand",("MagicWand","ObjectSelection","QuickSelection")),
    ("crop",("Crop",)),("eraser",("Eraser",)),("draw",("Pencil",)),("stamp",("CloneStamp","PatternStamp")),
    ("bucket",("PaintBucket","Gradient")),("blur",("Blur","Sharpen","Smudge")),("dodge",("Dodge","Burn","Sponge")),("hand",("Hand",)),
    ("text",("text","curvetext")),("arrow",("arrow","doublearrow","blockarrow")),("polyline",("polyline","line","elbow","curve","dimension")),
    ("callout",("callout","ovalcallout")),("rect",("rect","ellipse","polygon","star")),
    ("solid_rect",("solid_rect","solid_ellipse","solid_polygon","solid_star")),
    ("number",("number",)),("zoom_in",("zoom","zoom_out","fit","actual")),("rotate",("adjust",)),
    ("sun",("colors",)),("edgefx",("effects",)),("pick",("picker",)),("undo",("undo",)),("redo",("redo",)),("save",("save",)))
LABELS={**TOOL_NAMES,**NATIVE_NAMES,"zoom":"缩放","adjust":"图像调整","undo":"撤销","redo":"重做","save":"保存"}
LABELS.update(zoom="放大",zoom_out="缩小",fit="适应窗口",actual="实际大小",adjust="旋转",
              colors="颜色与光照",effects="图像特效",picker="屏幕取色器")
ART={tools[0]:art for art,tools in SLOTS}
ART.update(EllipseMarquee="ellipse_dash",SingleRowMarquee="row_dash",SingleColumnMarquee="column_dash",
    PolygonLasso="polygon",MagneticLasso="magnet",ObjectSelection="object",QuickSelection="quick",
    PatternStamp="mosaic",Gradient="gradient",Sharpen="sharpen",Smudge="smudge",Burn="burn",Sponge="sponge",
    RotateView="view_rotate",fancy="fancy_tip")
COMMAND_ART={"顺时针旋转":"rotate","逆时针旋转":"rotate_ccw","旋转 180°":"half_turn","任意角度旋转…":"angle",
    "水平翻转":"flip_h","垂直翻转":"flip_v","调整颜色…":"bucket","调整光照…":"sun","背景色转透明…":"mask",
    "统计颜色…":"spectrum","灰度":"grayscale","负片":"negative","怀旧棕褐色":"sepia","油画…":"draw","素描":"line"}
ZOOMS=("zoom","zoom_out","fit","actual")
PRESETS={
    "arrow":(("实心箭头","arrow",{"line_end":"箭头"}),("空心箭头","arrow",{"line_end":"空心箭头"}),("开放箭头","arrow",{"line_end":"开放箭头"}),("双向箭头","doublearrow",{"line_start":"箭头","line_end":"箭头"}),("粗箭头","blockarrow",{})),
    "polyline":(("普通折线","polyline",{"line_start":"无","line_end":"无"}),("直角折线","elbow",{}),("三点半圆弧","curve",{}),("直线","line",{}),("尺寸线","dimension",{})),
    "callout":(("圆角气泡","callout",{"box_round":True}),("方形气泡","callout",{"box_round":False}),("椭圆气泡","ovalcallout",{})),
}
for group in ("rect","solid_rect"):
    PRESETS[group]=tuple((LABELS[t],t,{"geometry_style":"默认"})
                         for _,tools in SLOTS if tools[0]==group for t in tools)
    PRESETS[group]+=tuple((name,group,{"geometry_style":name,"round_rect":False}) for name in ("三角形","菱形","六边形"))


def merge_layers(base,lower,pair):
    from fastcapture.documents.document import EFFECTS
    if not any(m["kind"] in EFFECTS or m.get("replacement_mask") or m.get("brush_effect","无")!="无" for m in pair):
        return bitmap_mark(flatten(transparent(base.size()),pair),0,0)
    # Sampling and erasing tools depend on the layers underneath. Store only the changed pixels.
    before=flatten(base,lower).convertToFormat(QImage.Format_ARGB32_Premultiplied)
    after=flatten(before,pair)
    mask=transparent(base.size())
    first=before.constBits().cast("I")
    changed=after.bits().cast("I")
    coverage=mask.bits().cast("I")
    for i,old in enumerate(first):
        if changed[i]==old:changed[i]=0
        else:coverage[i]=0xffffffff
    mark=bitmap_mark(after,0,0)
    mark["replacement_mask"]=bitmap_mark(mask,0,0)["png"]
    return mark


def layout(widget, cls):
    box=cls(widget)
    box.setContentsMargins(0,0,0,0)
    box.setSpacing(0)
    return box


class CompactLayerDelegate(VisibilityDelegate):
    # Leave the standard eye hit target at the left, then draw the number and the preview on its right.
    def initStyleOption(self,opt,index):
        super().initStyleOption(opt,index)
        opt.icon=QIcon()
        opt.features &= ~opt.ViewItemFeature.HasDecoration

    def paint(self,painter,opt,index):
        super().paint(painter,opt,index)
        preview=index.data(Qt.DecorationRole)
        if isinstance(preview,QIcon):
            style=QStyleOptionViewItem(opt)
            self.initStyleOption(style,index)
            text=opt.widget.style().subElementRect(QStyle.SE_ItemViewItemText,style,opt.widget)
            box=opt.rect.adjusted(0,1,0,-1)
            box.setLeft(text.left()+style.fontMetrics.horizontalAdvance(style.text)+5)
            box.setWidth(20)
            preview.paint(painter,box,Qt.AlignCenter)


class ToolOptionsRow(QWidget):
    """Pin variant buttons before every parameter page, including live effect previews."""
    def __init__(self,choices,pages):
        super().__init__()
        self.setObjectName("fcToolOptionsRow")
        self.setFixedHeight(BROWSER_TITLE_HEIGHT)
        self.choices=choices
        row=layout(self,QHBoxLayout)
        self.strip=QWidget()
        self.strip.setObjectName("fcVariantStrip")
        self.strip.setStyleSheet("QWidget#fcVariantStrip {background:palette(button);border-bottom:1px solid palette(mid);}"
            "QWidget#fcVariantStrip QToolButton {background:palette(button);padding:0;border:0;border-right:1px solid palette(mid);}"
            "QWidget#fcVariantStrip QToolButton:hover {background:palette(light);}"
            "QWidget#fcVariantStrip QToolButton:checked,QWidget#fcVariantStrip QToolButton:pressed {background:palette(highlight);}")
        strip=layout(self.strip,QHBoxLayout)
        strip.setContentsMargins(0,0,0,1)
        self.view=QScrollArea()
        self.view.setFrameShape(QFrame.NoFrame)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setWidget(choices)
        self.view.setFocusPolicy(Qt.NoFocus)
        self.arrows=[]
        for step,label in ((-1,"上一组工具"),(1,"下一组工具")):
            button=QToolButton()
            button.setText("‹" if step<0 else "›")
            button.setToolTip(tr(label))
            button.setAccessibleName(tr(label))
            button.setFixedSize(PARAMETER_CELL,PARAMETER_CELL)
            button.clicked.connect(lambda checked=False,n=step:self.scroll(n))
            strip.addWidget(button)
            self.arrows.append(button)
        strip.insertWidget(1,self.view)
        row.addWidget(self.strip)
        row.addWidget(pages,1)
        self.view.horizontalScrollBar().valueChanged.connect(self.update_arrows)
        self.view.horizontalScrollBar().rangeChanged.connect(self.update_arrows)
        self.fit_strip()

    def update_arrows(self,*_):
        bar=self.view.horizontalScrollBar()
        self.arrows[0].setEnabled(bar.value()>0)
        self.arrows[1].setEnabled(bar.value()<bar.maximum())

    def scroll(self,step):
        bar=self.view.horizontalScrollBar()
        bar.setValue(bar.value()+step*self.view.width())

    def fit_strip(self):
        n=len(self.choices.labels)
        cell=PARAMETER_CELL
        slots=max(3,self.width()//(2*cell))
        arrows=n>slots
        self.strip.setVisible(bool(n))
        self.choices.setFixedSize(n*cell,cell)
        for button in self.arrows:button.setVisible(arrows)
        self.view.setFixedSize((slots-2 if arrows else n)*cell,cell)
        self.strip.setFixedWidth(min(slots,n)*cell)
        self.update_arrows()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.fit_strip()


class WorkbenchButton(QToolButton):
    def mouseDoubleClickEvent(self,event):
        # In toolbar.rs these are icon double-clicks; the Rotate View canvas remains a drag surface.
        tool=self.property("tool")
        if event.button()==Qt.LeftButton and not event.modifiers() and tool in ("Hand","RotateView"):
            canvas=self.window().workbench.ink.canvas
            if tool=="Hand":canvas.fit()
            else:canvas.rotate(-self.window().workbench.craft.angle())
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class ScreenPicker(QObject):
    """Grab input while sampling just the displayed pixel, including outside the editor."""
    def __init__(self,bench):
        super().__init__(bench.win)
        self.b=bench
        self.view=bench.ink.canvas.viewport()
        self.active=False
        self.pending_color=None

    def start(self):
        if self.active:return
        self.active=True
        self.previous_hint=self.b.ink.hint.text()
        self.b.ink.hint.setText(tr("单击屏幕像素设为前景色，Esc 取消"))
        QApplication.instance().installEventFilter(self)
        self.view.grabMouse(self.b.tool_cursor("pick"))
        self.view.grabKeyboard()

    @staticmethod
    def sample(point):
        screen=QApplication.screenAt(point)
        if screen is None:return QColor()
        local=point-screen.geometry().topLeft()
        pixel=screen.grabWindow(0,local.x(),local.y(),1,1).toImage()
        return QColor() if pixel.isNull() else pixel.pixelColor(0,0)

    def stop(self):
        if not self.active:return
        self.active=False
        QApplication.instance().removeEventFilter(self)
        self.view.releaseMouse()
        self.view.releaseKeyboard()
        self.b.ink.hint.setText(self.previous_hint)

    def eventFilter(self,obj,event):
        if not self.active:return False
        typ=event.type()
        if (obj is self.b.win and typ in (QEvent.Hide,QEvent.Close,QEvent.WindowDeactivate)):
            self.stop()
        elif typ==QEvent.KeyPress and event.key()==Qt.Key_Escape:
            self.stop()
            return True
        elif typ in (QEvent.MouseButtonPress,QEvent.MouseButtonDblClick,QEvent.MouseMove):return True
        elif typ==QEvent.MouseButtonRelease:
            color=self.sample(event.globalPosition().toPoint()) if event.button()==Qt.LeftButton else QColor()
            self.stop()
            if color.isValid():
                self.pending_color=color.name()
                self.b.ink.canvas.color=self.pending_color
                self.b.sync()
            return True
        return False


class RailGrip(QWidget):
    def paintEvent(self,event):
        from fastcapture.ui.tool_buttons import paint_toolbar_grip
        with QPainter(self) as p:
            # The grip owns the seam with the first row, across all three tool columns.
            paint_toolbar_grip(p,self.rect().adjusted(0,0,0,-1),self.palette(),False)
            p.fillRect(0,self.height()-1,self.width(),1,self.palette().mid())

    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton:
            self.window().windowHandle().startSystemMove()
            event.accept()


class CaptureLink:
    """One captured document can have two views; the workbench owns its undo timeline."""
    def __init__(self,bench,doc,viewer):
        self.bench,self.doc,self.viewer=bench,doc,viewer
        doc["link"]=viewer.capture_link=self
        self.busy=False

    def detach(self):
        # Leave the surviving browser tab with the document's actual undo and redo branches.
        v,doc=self.viewer,self.doc
        self.doc.pop("link",None)
        self.viewer.capture_link=None
        for attr,steps in (("undo_stack",doc["undo"]),("redo_stack",doc["redo"])):
            entries=[]
            for image,marks,mask,_ in steps:
                v.serial+=1
                entries.append((image,marks,v.serial,mask))
            setattr(v,attr,entries)
        v.status()

    def active(self):
        b=self.bench
        return b.documents[b.tab_index] is self.doc

    def publish(self,base,marks):
        viewer=self.viewer
        if self.busy or (viewer.image.cacheKey()==base.cacheKey() and viewer.marks==marks):return
        self.busy=True
        try:
            viewer.change(base,marks)
            if self.doc["saved"]==(base.cacheKey(),marks):
                viewer.saved=viewer.revision
                viewer.status()
        finally:self.busy=False

    def from_browser(self):
        if self.busy:return
        b,doc,v=self.bench,self.doc,self.viewer
        if self.active():
            # Also update the adjustment page if it currently owns the canvas.
            if b.win.stack.currentWidget() is b.win.editor:
                b.win.editor.change(v.image,v.marks)
            else:b.ink.change(v.marks,base=v.image)
        else:
            doc["undo"].append((doc["base"],doc["marks"],doc["mask"],doc.get("coverage")))
            doc["redo"].clear()
            doc.update(base=v.image,marks=v.marks,selected=-1)
        v.status()

    def saved(self,path):
        from fastcapture.documents.document import siblings
        b,doc,v=self.bench,self.doc,self.viewer
        doc.update(path=path,title=path.name,saved=(v.image.cacheKey(),v.marks))
        index=next(i for i,item in enumerate(b.documents) if item is doc)
        b.tabs.setTabText(index,path.name)
        if self.active():
            b.win.editor.path=path
            b.win.setWindowTitle(tr("编辑 · {name}").format(name=path.name))
        v.path,v.saved,v.size_key=path,v.revision,None
        v.files=siblings(path)
        v.app.host.remember(v)
        v.status()

    def history(self,redo):
        b,doc=self.bench,self.doc
        if self.active():
            b.win.switch(1)
            b.ink.history(redo)
        else:
            source,dest=(doc["redo"],doc["undo"]) if redo else (doc["undo"],doc["redo"])
            if source:
                dest.append((doc["base"],doc["marks"],doc["mask"],doc.get("coverage")))
                base,marks,mask,coverage=source.pop()
                doc.update(base=base,marks=marks,mask=mask,outline=mask,coverage=coverage,selected=-1)
                self.publish(base,marks)
        self.viewer.status()


class Workbench:
    def __init__(self,win,outer):
        self.win,self.ink=win,win.ink
        self.rows_key=None
        self.text_draft=False
        self.group="move"
        self.hidden_focus=None
        self.blank=None
        self.base_focused=False
        # Preserve the existing transactional editor and shortcuts inside the new surface.
        dock=win.palette_dock
        dock.strip.hide()
        dock.separator.hide()
        outer.removeWidget(dock)
        self.inline_effect=None
        self.pending_activation=None
        root=self.root=QWidget()
        row=layout(root,QHBoxLayout)
        outer.insertWidget(0,root,1)
        self.rail=QFrame()
        # 96 content pixels divide into three square tools and two equal amount fields.
        cell=32
        self.rail.setFixedWidth(3*cell+1)
        self.rail.setStyleSheet("QFrame#fcCompactRail {background:palette(button);border-right:1px solid palette(mid);}")
        self.rail.setObjectName("fcCompactRail")
        row.addWidget(self.rail)
        page=QWidget()
        row.addWidget(page,1)
        col=layout(page,QVBoxLayout)
        opts=QWidget()
        optrow=layout(opts,QHBoxLayout)
        self.preset=IconChoices("子工具")
        self.preset.activated.connect(self.activate_variant)
        from fastcapture.editor.parameter_bar import annotation_parameters
        self.parameters=annotation_parameters(self.ink,self.preset)
        optrow.addWidget(self.ink.property_view,1)
        self.annotation_options=opts
        self.craft=CraftTools(self)
        options=QStackedWidget()
        options.setObjectName("fcEditorOptions")
        options.addWidget(opts)
        self.craft_options=self.craft.panel
        options.addWidget(self.craft_options)
        self.options=options
        options.setFixedHeight(BROWSER_TITLE_HEIGHT)
        # Both tool families share the row above the document tabs, aligned with the canvas.
        self.option_row=ToolOptionsRow(self.preset,options)
        col.addWidget(self.option_row)
        self.numeric_widths=[NumericWidth(spin) for spin in options.findChildren(QSpinBox)]
        strip=QFrame()
        strip.setStyleSheet(DOCUMENT_TAB_STYLE)
        tabrow=layout(strip,QHBoxLayout)
        self.tabs=DocumentTabBar()
        height=self.tabs.row_height()
        strip.setFixedHeight(height)
        self.tabs.setExpanding(False)
        self.tabs.setDrawBase(False)
        self.tabs.setElideMode(Qt.ElideMiddle)
        tabrow.addWidget(self.tabs,1)
        plus=QToolButton()
        plus.setText("+")
        plus.setObjectName("fcTabAdd")
        plus.setFixedSize(height,height)
        plus.setToolTip(tr("打开图片到新标签"))
        plus.clicked.connect(self.open_tab)
        tabrow.addWidget(plus)
        self.documents=[]
        self.tab_index=0
        self.add_tab(win.windowTitle().removeprefix("编辑 · "),self.ink.base,self.ink.marks,win.editor.path)
        self.documents[0]["suggested_name"]=win.editor.suggested_name
        if win.capture:self.documents[0]["saved"]=None
        self.tabs.currentChanged.connect(self.activate_tab)
        col.addWidget(strip)
        col.addWidget(dock,1)
        self.picker=ScreenPicker(self)
        self.status=QLabel()
        self.status.setAlignment(Qt.AlignRight|Qt.AlignVCenter)
        footer=self.ink.footer.layout()
        footer.insertWidget(1,self.status)
        self.shell=layout(self.rail,QVBoxLayout)
        self.shell.setContentsMargins(0,0,1,0)  # Leave the rail’s shared right divider exposed.
        grip=RailGrip()
        grip.setFixedHeight(14)
        grip.setCursor(Qt.SizeAllCursor)
        grip.setToolTip(tr("拖动窗口"))
        self.shell.addWidget(grip)
        tools=QWidget()
        tools.setObjectName("fcEditorGrid")
        grid=layout(tools,QGridLayout)
        self.buttons={}
        self.presets={}
        self.commands={}
        self.families={}
        self.pending_variant=None
        self.command_options=QWidget()
        options.addWidget(self.command_options)
        for n,(art,variants) in enumerate(SLOTS):
            b=WorkbenchButton()
            b.setProperty("fcLastColumn",n%3==2)
            b.setFixedSize(cell,cell)
            b.setIconSize(QSize(24,24))
            b.setIcon(icon(art))
            self.configure(b,variants[0],variants[0])
            family=variants[0]
            if family in ("adjust","colors","effects"):
                self.families[family]=self.command_variants(family)
            elif family in PRESETS:
                self.families[family]=[(tool,title) for title,tool,_ in PRESETS[family]]
            elif len(variants)>1:
                self.families[family]=[(tool,LABELS[tool]) for tool in variants]
            b.clicked.connect(lambda checked=False,btn=b:self.click_face(btn))
            grid.addWidget(b,n//3,n%3)
            self.buttons[variants[0]]=b
        badge=self.ink.extra_strip.controls["badge"][1]
        # The rail face mirrors the one badge picker used for both drawing and editing.
        badge.currentIndexChanged.connect(lambda index:self.buttons["number"].setIcon(badge.group.button(index).icon()))
        scroll=QScrollArea()
        scroll.setWidget(tools)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setMaximumHeight(cell*((len(SLOTS)+2)//3))
        # Give the grid first claim up to its natural height, then the populated layer rows.
        # A surplus spacer must never clip the Save row while the rail still has free space.
        self.shell.addWidget(scroll,10000)
        self.make_layers()
        self.ink.content.textChanged.connect(self.sync_text_draft)
        self.ink.canvas.viewport().setCursor(self.tool_cursor("move"))
        self.sync()

    def add_tab(self,title,base,marks,path):
        self.documents.append(dict(title=title,base=base,marks=marks,path=path,saved=(base.cacheKey(),marks),
                                   undo=[],redo=[],mask=QPainterPath(),selected=-1))
        with QSignalBlocker(self.tabs):
            i=self.tabs.addTab(title)
            close=QToolButton()
            close.setIcon(icon("close"))
            close.setObjectName("fcTabClose")
            close.setIconSize(QSize(17,17))
            close.setFixedSize(20,20)
            close.setToolTip(tr("关闭标签"))
            close.clicked.connect(lambda checked=False,b=close:self.close_tab(next(j for j in range(self.tabs.count()) if self.tabs.tabButton(j,QTabBar.RightSide) is b)))
            self.tabs.setTabButton(i,QTabBar.RightSide,close)
        return i

    def add_capture(self,image,viewer=None,*,name=None):
        # A fresh screenshot has no disk version, even before the first drawing operation.
        name=name or self.win.editor.app.capture_name()
        index=self.add_tab(name,image,[],None)
        doc=self.documents[index]
        doc["saved"]=None
        doc["suggested_name"]=name
        if viewer is not None and viewer in self.win.editor.app.editors:
            doc["marks"]=viewer.marks
            doc["base"]=viewer.image
            CaptureLink(self,doc,viewer)
        self.focus_document(doc)
        return index

    def focus_document(self,doc):
        # Allocate and link each tab immediately. Finish an outstanding preview on its original canvas.
        if self.inline_effect:self.pending_activation=doc
        else:
            index=next((i for i,item in enumerate(self.documents) if item is doc),None)
            if index is not None:self.tabs.setCurrentIndex(index)

    def open_tab(self):
        from fastcapture.documents.document import load_file,READ,PROJECT
        patterns=" ".join("*"+ext for ext in sorted(READ|{PROJECT}))
        name,_=QFileDialog.getOpenFileName(self.win,tr("打开图片"),"","图片 ("+patterns+")")
        if not name:return
        path=Path(name)
        try:base,marks=load_file(path)
        except (OSError,ValueError) as exc:
            QMessageBox.warning(self.win,tr("打开图片"),str(exc))
            return
        self.tabs.setCurrentIndex(self.add_tab(path.name,base,marks,path))

    def store_tab(self):
        d=self.ink
        self.win.switch(1)
        d.finish_pending()
        self.documents[self.tab_index].update(base=d.base,marks=d.marks,undo=d.undo,redo=d.redo,
            revision=self.win.editor.revision,selected=d.canvas.selected,mask=QPainterPath(d.canvas.mask),coverage=self.craft.soft_mask,outline=self.craft.soft_outline)

    def activate_tab(self,i):
        if i<0 or i==self.tab_index:return True
        self.end_tool()
        self.craft.anchor=None
        self.craft.pencil_end=None
        self.store_tab()
        self.load_tab(i)
        return True

    def load_tab(self,i):
        # Page-based PDF sessions reuse this state restore when changing the page inside one tab.
        d=self.ink
        page=self.win.editor
        doc=self.documents[i]
        self.tab_index=i
        page.revision=doc.get("revision",0)
        self.rows_key=None
        self.blank=self.hidden_focus=None
        self.base_focused=False
        d.base=page.image=doc["base"]
        page.marks=doc["marks"]
        page.path=doc["path"]
        page.suggested_name=doc.get("suggested_name")
        page.undo_stack.clear()
        page.redo_stack.clear()
        page.canvas.display(page.image,page.marks)
        page.canvas.set_mask(doc["mask"])
        d.undo,d.redo=doc["undo"],doc["redo"]
        d.canvas.set_mask()
        d.set_marks(doc["marks"],doc["selected"])
        d.canvas.set_mask(doc["mask"])
        self.craft.soft_mask=doc.get("coverage")
        self.craft.soft_outline=doc.get("outline",QPainterPath())
        self.win.setWindowTitle(tr("编辑 · {name}").format(name=doc["title"]))
        self.sync()
        return True

    def save_tab(self):
        self.win.sync_ink()
        if not self.win.editor.save():return False
        self.store_tab()
        doc=self.documents[self.tab_index]
        doc.update(path=self.win.editor.path,saved=(doc["base"].cacheKey(),doc["marks"]))
        if link:=doc.get("link"):link.saved(self.win.editor.path)
        return True

    def close_tab(self,i,force=False):
        if i==0 and (not self.win.capture or len(self.documents)==1):
            self.win.reject()
            return
        self.store_tab()
        doc=self.documents[i]
        if not force and doc["saved"]!=(doc["base"].cacheKey(),doc["marks"]):
            answer=QMessageBox.question(self.win,tr("保存图片"),tr("保存对 {name} 的更改？").format(name=doc["title"]),
                                        QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel,QMessageBox.Save)
            if answer==QMessageBox.Cancel:return False
            if answer==QMessageBox.Save:
                self.tabs.setCurrentIndex(i)
                if not self.save_tab():return False
        # The first tab of a standalone capture window can be saved or closed independently.
        if i==self.tab_index:self.tabs.setCurrentIndex(1 if i==0 else 0)
        with QSignalBlocker(self.tabs):self.tabs.removeTab(i)
        if link:=doc.get("link"):link.detach()
        self.documents.pop(i)
        if self.tab_index>i:self.tab_index-=1
        return True

    def close_other_tabs(self):
        return all(self.close_tab(i) for i in range(len(self.documents)-1,0,-1))

    def command_variants(self,family):
        # Use the original editor actions, including every color-depth variant in nested menus.
        title={"adjust":"大小与旋转","colors":"颜色与光照","effects":"图像特效"}[family]
        entries=[("RotateView","旋转视图")] if family=="adjust" else []
        def add(action):
            label=action.text()
            if action.menu():
                for child in action.menu().actions():add(child)
                return
            if action.isSeparator() or label=="屏幕取色器":return
            if family=="adjust" and ("大小" in label or "任意角度" in label):return
            key=family+"/"+label
            self.commands[key]=action
            art=icon(COMMAND_ART[label]) if label in COMMAND_ART else action.icon()
            if label.endswith(" 色"):
                from fastcapture.ui.icons import palette_size_icon
                art=palette_size_icon(int(label.split()[0]))
            elif art.isNull():art=icon(ART[family])
            action.setIcon(art)
            entries.append((key,label))
        for action in dict(self.win.editor.adjustment_groups)[title]:add(action)
        return entries

    def configure(self,btn,tool,family):
        btn.setProperty("tool",tool)
        btn.setProperty("family",family)
        title=LABELS.get(tool,tool.split("/")[-1])
        btn.setToolTip(tr(title))
        btn.setAccessibleName(tr(title))
        art=self.commands.get(tool)
        btn.setIcon(art.icon() if art is not None else icon(ART.get(tool,tool)))
        btn.setCheckable(tool in NATIVE_NAMES or tool in TOOL_NAMES and tool not in ("save","undo","redo"))

    def make_layers(self):
        colors=QWidget()
        colors.setFixedHeight(36)
        self.wells=[]
        for fill,x,y in ((True,28,12),(False,4,2)):
            well=QToolButton(colors)
            well.setGeometry(x,y,29,23)
            well.setToolTip(tr("填充颜色" if fill else "前景颜色"))
            well.clicked.connect(lambda checked=False,f=fill:self.color(f))
            self.wells.append(well)
        swap=QToolButton(colors)
        swap.setGeometry(66,4,30,28)
        swap.setIcon(icon("swap_colors"))
        swap.setToolTip(tr("交换前景色和填充色"))
        swap.clicked.connect(self.swap)
        self.shell.addWidget(colors)
        amounts=QWidget()
        amounts.setObjectName("fcLayerAmounts")
        grid=layout(amounts,QGridLayout)
        self.values={}
        for col,(key,title) in enumerate((("fill","填充"),("opacity","不透明度"))):
            spin=QSpinBox()
            spin.setRange(0,100)
            spin.setSuffix("%")
            spin.setButtonSymbols(QSpinBox.NoButtons)
            spin.setAlignment(Qt.AlignCenter)
            spin.setKeyboardTracking(False)
            spin.setAccessibleName(tr("图层"+title))
            spin.valueChanged.connect(lambda v,k=key:self.amount(k,v))
            self.values[key]=spin
            font=spin.font()
            font.setPixelSize(11)
            spin.setFont(font)
            spin.setToolTip(tr("图层"+title))
            # Let the row size the field frame while retaining wheel and click-to-select input.
            self.numeric_widths.append(NumericWidth(spin,fit_width=False))
            spin.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
            spin.setMinimumWidth(0)
            spin.setProperty("fcLastColumn",col==1)
            spin.setFixedHeight(24)
            grid.setColumnStretch(col,1)
            grid.addWidget(spin,0,col)
        # A shrinking list takes only its populated rows; spare rail height belongs above opacity.
        self.shell.addStretch(1)
        self.shell.addWidget(amounts)
        self.rows=QListWidget()
        self.rows.setObjectName("fcCompactLayers")
        self.rows.setAccessibleName(tr("图层"))
        self.rows.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.rows.setAlternatingRowColors(True)
        self.rows.setMinimumHeight(0)
        self.rows.setFrameShape(QFrame.NoFrame)
        self.rows.setIconSize(QSize(20,18))
        self.rows.setItemDelegate(CompactLayerDelegate(self.rows))
        self.rows.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.rows.setContextMenuPolicy(Qt.CustomContextMenu)
        self.rows.customContextMenuRequested.connect(self.menu)
        self.rows.currentRowChanged.connect(self.select)
        self.rows.itemChanged.connect(self.visibility)
        self.shell.addWidget(self.rows,100)
        foot=QWidget()
        foot.setObjectName("fcLayerActions")
        bar=layout(foot,QHBoxLayout)
        for glyph,label,action in (("＋","新增图层","new"),("","复制图层","duplicate"),("−","删除图层","delete")):
            b=QPushButton(glyph)
            b.setProperty("fcLastColumn",action=="delete")
            if action=="duplicate":b.setIcon(icon("copy"))
            b.setMinimumWidth(0)
            b.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
            b.setFixedHeight(24)
            b.setAccessibleName(tr(label))
            b.setToolTip(tr(label))
            b.clicked.connect(lambda checked=False,a=action:self.layer_action(a))
            bar.addWidget(b)
        self.shell.addWidget(foot)

    def activate_variant(self,index):
        family=self.preset.property("family")
        entries=self.families.get(family,())
        if not 0<=index<len(entries):return
        if self.inline_effect:
            # Roll back the current preview before the next action takes its source image.
            self.pending_variant=(family,index)
            self.inline_effect.reject()
            return
        tool=entries[index][0]
        if tool in self.commands and not self.commands[tool].isEnabled():return
        self.group=family
        if family in PRESETS:
            self.end_tool()
            self.apply_preset(index)
        else:self.dispatch(tool,family,self.buttons[family])

    def clear_pending_region(self):
        commands=self.win.editor.commands
        if commands.pending_effect:
            commands.pending_effect=None
            self.win.editor.statusBar().clearMessage()

    def click_face(self,button):
        family=button.property("family")
        if self.group!=family:self.clear_pending_region()
        if family=="adjust":
            # The first rotation variant changes the view and leaves document pixels intact.
            self.dispatch("RotateView",family,button)
            return
        if family in ("zoom","colors","effects"):
            # Opening a command group must not rotate, zoom or alter the document on its own.
            if self.group!=family:
                self.reset_to_move()
                self.group=family
                self.options.setCurrentWidget(self.command_options)
                self.sync()
            return
        index=self.presets.get(family)
        if index is not None:
            self.end_tool()
            self.group=family
            self.apply_preset(index)
        else:self.dispatch(button.property("tool"),family,button)

    def reset_to_move(self):
        self.win.switch(1)
        self.end_tool()
        self.group="move"
        self.ink.choose("move")
        self.sync()

    def end_tool(self):
        self.craft.deactivate()
        self.options.setCurrentWidget(self.annotation_options)

    def dispatch(self,tool,family,button):
        self.presets.pop(family,None)
        self.clear_pending_region()
        if tool in NATIVE_NAMES:
            if self.win.stack.currentWidget() is not self.ink:self.win.switch(1)
            self.craft.choose(tool,LABELS[tool])
            self.group=family
            self.configure(button,tool,family)
            self.options.setCurrentWidget(self.craft_options)
            self.sync()
            return
        d=self.ink
        if family=="picker":
            foreground=d.canvas.color
            self.reset_to_move()
            d.canvas.color=foreground
            self.sync()
            self.picker.start()
            return
        if tool in self.commands or tool in ZOOMS or tool in ("undo","redo","save"):
            self.win.switch(1)
            d.finish_pending()
            self.end_tool()
            if tool in self.commands:
                self.group=family
                self.sync()
                self.configure(button,tool,family)
                self.commands[tool].trigger()
                if self.win.editor.commands.pending_effect:return
            elif tool in ZOOMS:
                self.configure(button,tool,family)
                d.actions[LABELS[tool]].trigger()
                # The QAction restores the Move cursor; keep sibling zoom commands accessible.
            elif tool=="save":
                self.group="move"
                d.choose("move")
                self.win.accept()
                return
            else:d.history(tool=="redo")
            self.reset_to_move()
            if family in self.families:
                self.group=family
                self.options.setCurrentWidget(self.command_options)
                self.sync()
        else:
            self.end_tool()
            self.group=family
            self.configure(button,tool,family)
            d.choose(tool)
            entries=PRESETS.get(family,())
            index=next((i for i,(_,variant,_) in enumerate(entries) if tool==variant),None)
            if index is not None:self.apply_preset(index)
        self.sync()

    def apply_preset(self,index):
        entries=PRESETS.get(self.group,())
        if not 0<=index<len(entries):return
        self.presets[self.group]=index
        _,tool,props=entries[index]
        self.ink.choose(tool)
        self.ink.extra.update(props)
        self.ink.restyle(**props)
        self.ink.refresh()
        self.configure(self.buttons[self.group],tool,self.group)
        art=self.preset_art(self.group,index)
        self.buttons[self.group].setIcon(icon(art))
        self.ink.canvas.viewport().setCursor(self.tool_cursor(art))
        with QSignalBlocker(self.preset):self.preset.setCurrentIndex(index)

    def tool_cursor(self,art):
        # Pointer tracking can request the same cursor on every mouse move.
        theme=self.rail.palette().cacheKey()
        if getattr(self,"cursor_theme",None)!=theme:
            self.cursor_theme=theme
            self.cursors={}
        if art in self.cursors:return self.cursors[art]
        from PySide6.QtGui import QCursor,QPen,QPolygon
        from PySide6.QtCore import QPoint
        # Put the drawing hotspot at the small cross, separate from the identifying glyph.
        pix=QPixmap(32,32)
        pix.fill(Qt.transparent)
        with QPainter(pix) as paint:
            for color,width in ((Qt.white,3),(Qt.black,1)):
                paint.setPen(QPen(color,width))
                if art in ("move","bucket"):
                    paint.setBrush(Qt.black)
                    paint.drawPolygon(QPolygon([QPoint(2,2),QPoint(3,17),QPoint(7,12),QPoint(13,11)]))
                else:
                    paint.drawLine(0,5,10,5)
                    paint.drawLine(5,0,5,10)
            paint.drawPixmap(10,10,icon("move_axes" if art=="move" else art).pixmap(21,21))
        hotspot=2 if art in ("move","bucket") else 5
        self.cursors[art]=QCursor(pix,hotspot,hotspot)
        return self.cursors[art]

    @staticmethod
    def preset_art(group,index):
        variants={"arrow":("solid_dart","dart","arrow","doublearrow","blockarrow"),
            "callout":("callout","square_callout","ovalcallout"),
            "polyline":("polyline","elbow","curve","line","dimension")}
        if group in variants:return variants[group][index]
        _,tool,props=PRESETS[group][index]
        shape={"三角形":"triangle","菱形":"diamond","六边形":"hexagon"}.get(props.get("geometry_style"))
        return ("solid_" if group=="solid_rect" else "")+shape if shape else tool


    def color(self,fill):
        if self.craft.tool:
            # A brush colour change must not restyle the selected annotation raster source.
            current=self.ink.fill_color if fill else self.ink.canvas.color
            color=QColorDialog.getColor(QColor(current),self.win,tr("选择颜色"),QColorDialog.DontUseNativeDialog)
            if not color.isValid():return
            if fill:self.ink.fill_color=color.name()
            else:self.ink.canvas.color=color.name()
        else:self.ink.pick_color(fill)
        self.sync()

    def swap(self):
        d=self.ink
        d.canvas.color,d.fill_color=d.fill_color,d.canvas.color
        if not self.craft.tool:d.restyle(color=d.canvas.color,fill=d.fill_color)
        self.sync()

    def thumbnail(self,item,source,mark=None):
        key=id(mark) if mark is not None else source.cacheKey()
        if item.data(Qt.UserRole)==key:return
        item.setData(Qt.UserRole,key)
        if mark is None:
            image=source.scaled(20,18,Qt.KeepAspectRatio,Qt.SmoothTransformation)
        else:
            from fastcapture.documents.document import mark_bounds,draw_mark
            image=transparent(QSize(20,18))
            box=mark_bounds(mark).adjusted(-2,-2,2,2)
            scale=min(20/max(1,box.width()),18/max(1,box.height()))
            with QPainter(image) as painter:
                painter.translate((20-box.width()*scale)/2,(18-box.height()*scale)/2)
                painter.scale(scale,scale)
                painter.translate(-box.left(),-box.top())
                draw_mark(painter,dict(mark,visible=True,shadow=False),source)
        item.setIcon(QIcon(QPixmap.fromImage(image)))

    def sync_text_draft(self):
        d=self.ink
        draft=d.text_point is not None and d.text_index<0 and d.preset in ("text","curvetext") and not d.content.document().isEmpty()
        if self.text_draft!=draft:
            self.text_draft=draft
            self.sync()

    def sync(self):
        if not hasattr(self,"rows"):return
        d=self.ink
        for well,c in zip(self.wells,(d.fill_color,d.canvas.color)):
            if well.property("color")!=c:
                well.setProperty("color",c)
                well.setStyleSheet(f"background:{c};background-clip:border;border:1px solid palette(mid);")
        if self.craft.tool:d.tool_name.setText(tr(LABELS[self.craft.tool]))
        self.status.setText(f"{d.base.width()} × {d.base.height()} px  ·  {d.canvas.zoom_factor():.0%}")
        entries=self.families.get(self.group,())
        family_changed=self.preset.property("family")!=self.group
        if family_changed:
            self.preset.setProperty("family",self.group)
            self.preset.setAccessibleName(tr("子工具 · "+LABELS.get(self.group,self.group)))
            with QSignalBlocker(self.preset):
                self.preset.clear()
                for key,label in entries:
                    action=self.commands.get(key)
                    if action:art=action.icon()
                    elif self.group in PRESETS:art=icon(self.preset_art(self.group,len(self.preset.labels)))
                    else:art=icon(ART.get(key,key))
                    self.preset.addItem(art,label)
            self.preset.setVisible(bool(entries))
            self.option_row.fit_strip()
            self.ink.update_parameter_groups()
        if entries:
            active=self.buttons[self.group].property("tool")
            index=self.presets.get(self.group,next((i for i,(key,_) in enumerate(entries) if key==active),-1))
            with QSignalBlocker(self.preset):
                if index>=0:self.preset.setCurrentIndex(index)
                else:
                    self.preset.group.setExclusive(False)
                    for b in self.preset.group.buttons():b.setChecked(False)
                    self.preset.group.setExclusive(True)
            for i,(key,_) in enumerate(entries):
                if key in self.commands:self.preset.group.button(i).setEnabled(self.commands[key].isEnabled())
            if family_changed and index>=0:
                self.option_row.view.ensureWidgetVisible(self.preset.group.button(index),0,0)
        for family,b in self.buttons.items():
            if b.isCheckable():b.setChecked(b.property("tool")== (self.craft.tool or d.preset))
        if d.current_kind()=="number":
            badge=d.extra_strip.controls["badge"][1].group.checkedButton()
            if badge:self.buttons["number"].setIcon(badge.icon())
        self.buttons["undo"].setEnabled(bool(d.undo))
        self.buttons["redo"].setEnabled(bool(d.redo))
        page=self.win.stack.currentWidget()
        marks=page.marks if page is self.win.editor else d.marks
        records=[] if any(m.get("canvas_background_layer") for m in marks) else [(-1,"底图",True,100,100)]
        records.extend((i,m.get("layer_name") or TOOL_NAMES.get(m.get("preset",m["kind"]),"图片"),m.get("visible",True),
                        m.get("opacity",100),m.get("fill_opacity",100)) for i,m in enumerate(marks))
        active=d.canvas.selected if page is d else None
        active=active if active is not None and active>=0 else next((i for i,m in enumerate(d.marks) if m is self.hidden_focus),None)
        if active is None and self.base_focused:active=-1
        if self.text_draft and page is d:
            # The inline text buffer owns edits until commit; Escape removes its preview row.
            records.append((-2,"正在输入文字",True,100,100))
        self.records=list(reversed(records))
        key=[r[:3] for r in self.records]
        with QSignalBlocker(self.rows):
            if key!=self.rows_key:
                self.rows_key=key
                while self.rows.count()>len(key):self.rows.takeItem(self.rows.count()-1)
                for n,(idx,name,visible) in enumerate(key):
                    item=self.rows.item(n) if n<self.rows.count() else QListWidgetItem(self.rows)
                    item.setText(f"{len(key)-n:02d}")
                    item.setToolTip(tr(name))
                    item.setSizeHint(QSize(64,24))
                    item.setFlags(Qt.NoItemFlags if idx==-2 else Qt.ItemIsEnabled|Qt.ItemIsSelectable|Qt.ItemIsUserCheckable)
                    item.setCheckState(Qt.Checked if visible else Qt.Unchecked)
            # Keep short stacks directly above add/delete; long stacks scroll inside the remaining rail.
            if self.rows.count():
                self.rows.setMaximumHeight(self.rows.count()*24+2*self.rows.frameWidth())
            for n,(idx,name,*_) in enumerate(self.records):
                item=self.rows.item(n)
                if idx==-2:
                    item.setData(Qt.UserRole,None)
                    item.setIcon(icon("text"))
                    continue
                self.thumbnail(item,page.image if page is self.win.editor else d.base,marks[idx] if idx>=0 else None)
            row=next((n for n,r in enumerate(self.records) if r[0]==active),-1)
            # Reasserting the current row on every paint would collapse a native Shift range.
            if self.rows.currentRow()!=row:self.rows.setCurrentRow(row)
        for k,index in (("fill",4),("opacity",3)):
            spin=self.values[k]
            spin.setEnabled(row>=0)
            with QSignalBlocker(spin):spin.setValue(self.records[row][index] if row>=0 else 100)

    def selected(self):
        row=self.rows.currentRow()
        return self.records[row][0] if 0<=row<len(self.records) else None

    def select(self,row):
        if not 0<=row<len(self.records):return
        i=self.records[row][0]
        if self.win.stack.currentWidget() is self.win.editor:self.win.switch(1)
        self.hidden_focus=self.ink.marks[i] if i>=0 and not self.ink.marks[i].get("visible",True) else None
        self.blank=self.ink.marks[i] if i>=0 and self.ink.marks[i].get("blank_layer") else None
        self.base_focused=i==-1
        if i==-1:
            self.ink.canvas.selected=-1
            self.hidden_focus=None
            self.sync()
        elif i>=0:
            self.ink.layers.select(len(self.ink.marks)-1-i)
            self.hidden_focus=self.ink.layers.hidden_focus
            self.sync()

    def adjust_background(self,**props):
        d=self.ink
        bg=dict(bitmap_mark(d.base,0,0),canvas_background_layer=True,layer_name="底图",**props)
        self.base_focused=False
        self.hidden_focus=bg if not bg.get("visible",True) else None
        d.change([bg]+d.marks,0 if bg.get("visible",True) else -1,base=transparent(d.base.size()))

    def visibility(self,item):
        row=self.rows.row(item)
        i=self.records[row][0]
        on=item.checkState()==Qt.Checked
        if i==-1:self.adjust_background(visible=on)
        elif i>=0:
            d=self.ink
            marks=list(d.marks)
            marks[i]=dict(marks[i],visible=on)
            d.canvas.set_mask()
            self.hidden_focus=None if on else marks[i]
            d.change(marks,i if on else -1)

    def amount(self,key,value):
        i=self.selected()
        if i is None:return
        if i==-1:
            self.adjust_background(**{("fill_opacity" if key=="fill" else key):value})
            return
        d=self.ink
        marks=list(d.marks)
        marks[i]=dict(marks[i],**{("fill_opacity" if key=="fill" else key):value})
        if not marks[i].get("visible",True):self.hidden_focus=marks[i]
        if d.marks[i] is self.blank:self.blank=marks[i]
        d.change(marks,i,appearance=True)

    def layer_action(self,op):
        i=self.selected()
        d=self.ink
        marks=list(d.marks)
        if op in ("duplicate","delete"):
            chosen=sorted(self.records[self.rows.row(item)][0] for item in self.rows.selectedItems())
            if not chosen:return
            base=None
            if op=="duplicate":
                copies=[]
                names={record[0]:record[1] for record in self.records}
                for index in chosen:
                    mark=deepcopy(marks[index]) if index>=0 else bitmap_mark(d.base,0,0)
                    mark.pop("canvas_background_layer",None)
                    mark["layer_name"]=names[index]+" 副本"
                    copies.append(mark)
                first=chosen[-1]+1
                marks[first:first]=copies
                i=first+len(copies)-1
            else:
                # Rows run top-to-bottom in the reverse of compositing order.
                first=chosen[0]
                had_base=not any(m.get("canvas_background_layer") for m in marks)
                if first==-1:base=transparent(d.base.size())
                marks=[m for n,m in enumerate(marks) if n not in chosen]
                if first>0:i=first-1
                elif first==0 and had_base:i=-1
                else:i=0 if marks else -1
            self.base_focused=i==-1
            self.hidden_focus=marks[i] if i>=0 and not marks[i].get("visible",True) else None
            self.blank=marks[i] if i>=0 and marks[i].get("blank_layer") else None
            d.canvas.set_mask()
            self.rows.clearSelection()
            d.change(marks,i if self.hidden_focus is None else -1,base=base)
            self.sync()
            row=next((n for n,r in enumerate(self.records) if r[0]==i),-1)
            if row>=0:
                with QSignalBlocker(self.rows):
                    self.rows.setCurrentRow(row)
                    if op=="duplicate":
                        for n in range(row,row+len(copies)):self.rows.item(n).setSelected(True)
            return
        if op=="new":
            i=len(marks) if i is None else i+1
            mark=bitmap_mark(transparent(QSize(1,1)),0,0)
            mark.update(blank_layer=True,layer_name="空白图层")
            marks.insert(i,mark)
        elif i==-1 and op=="up" and marks:
            self.adjust_background()
            self.layer_action("up")
            return
        elif i is None or i<0:return
        elif op=="merge":
            if i==0:
                d.change(marks[1:],base=flatten(d.base,marks[:1]))
                return
            i-=1
            merged=merge_layers(d.base,marks[:i],marks[i:i+2])
            marks[i:i+2]=[dict(merged,layer_name="合并图层")]
        else:
            target=i+(1 if op=="up" else -1)
            if not 0<=target<len(marks):return
            marks.insert(target,marks.pop(i))
            i=target
        d.canvas.set_mask()
        d.change(marks,i)
        if op=="new":self.blank=marks[i]

    def menu(self,pos):
        item=self.rows.itemAt(pos)
        if item and not item.isSelected():self.rows.setCurrentItem(item)
        m=DisplayMenu("图层",self.rows)
        for op,label in (("new","新增图层"),("duplicate","复制图层"),("merge","向下合并"),("delete","删除图层"),("up","上移一层"),("down","下移一层")):
            a=m.addAction(label)
            selected=self.selected()
            a.setEnabled(op=="new" or (selected is not None and (selected!=-1 or op in ("delete","up","duplicate"))))
            a.triggered.connect(lambda checked=False,s=op:self.layer_action(s))
        m.exec(self.rows.viewport().mapToGlobal(pos))
        m.deleteLater()
