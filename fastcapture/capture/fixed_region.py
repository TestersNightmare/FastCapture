"""Shared settings and the two capture modes exposed by the fixed-region button."""
from fastcapture.ui.i18n import DisplayMenu, tr
from PySide6.QtCore import QEvent,QSettings,QSignalBlocker,QRectF,QSize,Qt
from PySide6.QtGui import QPainter,QPen
from PySide6.QtWidgets import (QMenu,QWidgetAction,QGridLayout,QLabel,QSpinBox,
                               QWidget,QButtonGroup,QPushButton,QStyle,QStyleOptionButton,QSizePolicy)

RATIOS={f"{w}:{h}":(w,h) for w,h in ((4,3),(16,10),(16,9),(3,4),(10,16),(9,16),(21,9),(9,21),(1,1))}
SIZES=((640,480),(1280,720),(1920,1080),
       (480,640),(720,1280),(1080,1920),
       (512,512),(1024,1024),(1080,1080))

def saved_ratio(cfg):
    key=cfg.value("fixed/preset","4:3")
    if key in RATIOS:
        return RATIOS[key]
    # Older installations stored these presets by name without saving their numeric fields.
    if key in ("3:2","2:3"):
        return tuple(map(int,key.split(":")))
    return cfg.value("fixed/rw",4,int),cfg.value("fixed/rh",3,int)

def saved_region():
    cfg=QSettings()
    if cfg.value("fixed/mode","fixed")=="ratio":
        return "ratio",saved_ratio(cfg)
    return "fixed",(cfg.value("fixed/w",SIZES[0][0],int),cfg.value("fixed/h",SIZES[0][1],int))

class RegionPresetButton(QPushButton):
    def __init__(self,label,dimensions):
        super().__init__(label)
        self.dimensions=dimensions
        self.setAccessibleName(tr(label))
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self.text())+10,self.fontMetrics().height()+25)

    def minimumSizeHint(self):
        return self.sizeHint()

    def diagram_rect(self):
        # Fit both dimensions by the same factor, including narrow portrait and ultrawide presets.
        w,h=self.dimensions
        scale=min((self.width()-8)/w,18/h)
        return QRectF((self.width()-w*scale)/2,2+(18-h*scale)/2,w*scale,h*scale)

    def paintEvent(self,event):
        option=QStyleOptionButton()
        self.initStyleOption(option)
        option.text=""
        with QPainter(self) as p:
            self.style().drawControl(QStyle.CE_PushButton,option,p,self)
            ink=self.palette().highlightedText().color() if self.isChecked() else self.palette().link().color()
            fill=ink.toRgb()
            fill.setAlpha(36)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(ink,1))
            p.setBrush(fill)
            p.drawRect(self.diagram_rect())
            p.setPen(ink if self.isChecked() else self.palette().buttonText().color())
            p.drawText(self.rect().adjusted(1,20,-1,-1),Qt.AlignCenter,self.text())


class FixedRegionMenu(DisplayMenu):
    def __init__(self,parent,command):
        super().__init__("固定区域",parent)
        # Keep the command name for parent menus while the two section labels identify the popup.
        self.setProperty("fcHideMenuTitle",True)
        self.setObjectName("fcFixedRegionMenu")
        self.command=command
        self.setToolTipsVisible(True)
        body=QWidget()
        body.setObjectName("fcRegionGrid")
        grid=QGridLayout(body)
        grid.setContentsMargins(0,0,0,0)
        grid.setSpacing(0)
        action=QWidgetAction(self)
        action.setDefaultWidget(body)
        self.addAction(action)
        # Stack both sections on the same three columns so presets and footer fields align.
        for row,title in ((0,"固定大小"),(5,"固定比例")):
            label=QLabel(tr(title))
            label.setAlignment(Qt.AlignCenter)
            label.setFixedHeight(max(24,label.fontMetrics().height()+4))
            label.setProperty("topEdge",row!=0)
            grid.addWidget(label,row,0,1,3)
        self.sizes=self.choices(grid,1,[(f"{w}×{h}",(w,h)) for w,h in SIZES])
        self.width_box,self.height_box=self.pair(grid,4,"像素")
        self.sizes.buttonClicked.connect(self.choose_size)
        for field in (self.width_box,self.height_box):
            field.valueChanged.connect(self.sync_size)
        self.start_button(grid,4,"按此大小截图","fixed")
        self.preset=self.choices(grid,6,[(key,key) for key in RATIOS])
        self.ratio_w,self.ratio_h=self.pair(grid,9,"比例")
        self.preset.buttonClicked.connect(self.choose_ratio)
        for field in (self.ratio_w,self.ratio_h):
            field.installEventFilter(self)
            field.lineEdit().installEventFilter(self)
            field.valueChanged.connect(self.edit_ratio)
        self.start_button(grid,9,"按此比例框选","ratio")
        # Use the widest single cell as the common column minimum, including translated footer text.
        cell_width=max(grid.itemAt(i).widget().sizeHint().width() for i in range(2,grid.count()))
        for column in range(3):
            grid.setColumnMinimumWidth(column,cell_width)
            grid.setColumnStretch(column,1)
        self.aboutToShow.connect(self.load)
        self.load()

    def choices(self,grid,first_row,entries):
        group=QButtonGroup(grid.parentWidget())
        for i,(label,value) in enumerate(entries):
            dims=RATIOS.get(value,value)
            button=RegionPresetButton(label,dims)
            button.setAutoDefault(False)
            button.setCheckable(True)
            button.setProperty("presetValue",value)
            group.addButton(button,i)
            col=i%3
            button.setProperty("leftEdge",col!=0)
            grid.addWidget(button,first_row+i//3,col)
        return group

    def choose_size(self,button):
        w,h=button.property("presetValue")
        self.width_box.setValue(w)
        self.height_box.setValue(h)
        self.start_capture("fixed")

    def choose_ratio(self,button):
        self.set_ratio_fields(button.dimensions)
        self.start_capture("ratio")

    def set_ratio_fields(self,values):
        for field,value in zip((self.ratio_w,self.ratio_h),values):
            with QSignalBlocker(field):
                field.setValue(value)

    def edit_ratio(self):
        selected=self.preset.checkedButton()
        if selected:
            self.preset.setExclusive(False)
            selected.setChecked(False)
            self.preset.setExclusive(True)

    def eventFilter(self,widget,event):
        # A field click begins manual entry; selecting a diagram still starts capture immediately.
        if event.type()==QEvent.MouseButtonPress and event.button()==Qt.LeftButton:
            for field in (self.ratio_w,self.ratio_h):
                if widget is field or widget is field.lineEdit():
                    self.edit_ratio()
                    if widget is field.lineEdit():
                        field.setFocus()
                        field.selectAll()
                        return True
        return super().eventFilter(widget,event)

    def sync_size(self):
        # Typed dimensions and restored settings must highlight the matching preset, if any.
        size=(self.width_box.value(),self.height_box.value())
        self.sizes.setExclusive(False)
        for button in self.sizes.buttons():
            button.setChecked(tuple(button.property("presetValue"))==size)
        self.sizes.setExclusive(True)

    def pair(self,grid,row,unit):
        boxes=[]
        for column,title in enumerate(("宽","高")):
            box=QSpinBox()
            box.setRange(1,32000)
            box.setPrefix(title+" ")
            box.setAlignment(Qt.AlignCenter)
            box.setAccessibleName(tr(unit+title))
            box.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.MinimumExpanding)
            box.setProperty("leftEdge",column!=0)
            grid.addWidget(box,row,column)
            boxes.append(box)
        return boxes

    def start_button(self,grid,row,text,mode):
        button=QPushButton(text)
        from fastcapture.ui.icons import icon
        button.setIcon(icon("fixed" if mode=="fixed" else "region"))
        button.setProperty("leftEdge",True)
        button.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.MinimumExpanding)
        grid.addWidget(button,row,2)
        button.clicked.connect(lambda:self.start_capture(mode))

    def load(self):
        cfg=QSettings()
        self.width_box.setValue(cfg.value("fixed/w",SIZES[0][0],int))
        self.height_box.setValue(cfg.value("fixed/h",SIZES[0][1],int))
        self.edit_ratio()
        key=cfg.value("fixed/preset","4:3")
        if key in RATIOS:
            self.preset.button(list(RATIOS).index(key)).setChecked(True)
        self.set_ratio_fields(saved_ratio(cfg))
        self.sync_size()

    def start_capture(self,mode):
        cfg=QSettings()
        # Commit both fields together only when the user starts a capture.
        for box in (self.width_box,self.height_box,self.ratio_w,self.ratio_h):
            box.interpretText()
        if mode=="fixed":
            cfg.setValue("fixed/w",self.width_box.value())
            cfg.setValue("fixed/h",self.height_box.value())
        else:
            selected=self.preset.checkedButton()
            key=selected.property("presetValue") if selected else "custom"
            cfg.setValue("fixed/preset",key)
            if key=="custom":
                cfg.setValue("fixed/rw",self.ratio_w.value())
                cfg.setValue("fixed/rh",self.ratio_h.value())
        cfg.setValue("fixed/mode",mode)
        menu=self
        while isinstance(menu,QMenu):
            menu.close()
            menu=menu.parentWidget()
        self.command("fixed")
