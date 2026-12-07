"""Use direct choices for short lists and pair familiar commands with their line icons."""
from fastcapture.ui.i18n import ChoiceCombo, DisplayMenu, tr
from functools import lru_cache
from PySide6.QtCore import QObject,QEvent,Qt,Signal
from PySide6.QtWidgets import QWidget,QHBoxLayout,QPushButton,QComboBox,QButtonGroup,QMenu,QWidgetAction,QSizePolicy
from fastcapture.ui.icons import icon,editor_icon,PATHS
from fastcapture.ui.window_chrome import BROWSER_TITLE_HEIGHT

# The final title-row pixel is the separator; square parameter faces fill the rest.
PARAMETER_CELL = BROWSER_TITLE_HEIGHT - 1

# Commands with a more specific meaning precede related generic actions.
SYMBOLS=[
    ("cut","剪辑"),("region","框选区域录像"),("pick","取色"),("dimension","标尺"),("region","十字线"),
    ("draw","编辑器 编辑"),("lens","查看"),("rounded","圆角矩形"),("ellipse","椭圆"),
    ("polygon","多边形"),("eraser","橡皮"),("doublearrow","双箭头"),("arrow","箭头"),("star","五角星"),
    ("stamp","图章"),("highlight","荧光框"),("marker","荧光笔"),("text","文字工具"),
    ("translate","翻译"),("ocr","取字 识字 文字识别"),("microphone","麦克风"),("speaker","声音 音频 音量"),
    ("camera","摄像"),("video","录像 录屏 视频 MKV MP4 WMV"),("gif","GIF 动图"),("pin","贴图 固定到屏幕"),
    ("scroll","滚动"),("fixed","固定区域 固定大小 比例"),("free","手绘"),("window","窗口 对象"),
    ("screen","全屏 显示器 屏幕"),("region","区域 选区 框选"),("cut","剪切 裁剪 剪辑"),("paste","粘贴 剪贴板"),
    ("copy","复制 副本"),("open","打开 目录 浏览 最近 导入"),("save","保存 导出 输出 上传 FTP"),
    ("undo","撤销 上次"),("redo","重做 重复"),("prev","上一 左转 上移"),("next","下一 右转 下移"),
    ("zoom_in","放大"),("zoom_out","缩小"),("fit","适应 尺寸 像素 实际大小 大小"),
    ("draw","绘图 画笔 线条 标注"),("text","文字 字体 题注"),("rotate","旋转 翻转"),
    ("mosaic","马赛克"),("blur","模糊 平滑"),("spotlight","聚光灯"),("pdf","PDF"),("print","打印"),
    ("office","Word Excel PowerPoint OneNote"),("mail","邮件 Outlook"),("combine","合并 拼图 批量 多图"),
    ("bucket","颜色 填充 色彩"),("minimize","最小化 托盘 隐藏"),("close","关闭 退出 删除 取消 清除"),
    ("settings","设置 配置 选项 自定义 快捷键"),("tools","工具 调整 特效"),("info","关于 帮助"),
    ("external","关联 外部 注册"),("move","移动 拖动 鼠标"),("fit","缩放 %"),("rect","矩形 横向 竖向"),
    ("clock","定时 延时"),("region","截图 捕获 捕捉 扫描"),("minimize","收起"),
    ("play","播放 继续"),("open","文件"),("menu","菜单 标签 工作区")
]

@lru_cache(maxsize=100)
def symbol(name):
    return icon(name)

def glyph(label,fallback=None):
    for name,words in SYMBOLS:
        if any(word.casefold() in label.casefold() for word in words.split()):
            return name
    return fallback

class MenuArtwork(QObject):
    def eventFilter(self,widget,event):
        # ActionAdded covers dynamic recent files, submenu headings and context-menu entries.
        if isinstance(widget,QMenu) and event.type() in (QEvent.ActionAdded,QEvent.Show):
            actions=[event.action()] if event.type()==QEvent.ActionAdded else widget.actions()
            for action in actions:
                if action.isSeparator() or not action.text() or isinstance(action,QWidgetAction) or not action.icon().isNull():
                    continue
                name=glyph(action.text(),glyph(widget.title()))
                if name:
                    action.setIcon(symbol(name))
        return False

class Choices(QWidget):
    currentIndexChanged=Signal(int)
    def __init__(self,default_icon="settings",always_buttons=False,label_width=None):
        super().__init__()
        self.default_icon=default_icon
        self.always_buttons=always_buttons
        self.label_width=label_width
        self.row=QHBoxLayout(self)
        self.row.setContentsMargins(0,0,0,0)
        self.row.setSpacing(3)
        self.combo=ChoiceCombo()
        self.combo.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        self.row.addWidget(self.combo,1)
        self.group=QButtonGroup(self)
        self.combo.currentIndexChanged.connect(self.changed)
        self.group.idClicked.connect(self.setCurrentIndex)

    def addItem(self,label,data=None,glyph_name=None):
        name=glyph_name or glyph(label,self.default_icon)
        artwork=symbol(name)
        button=QPushButton(artwork,label)
        if self.label_width:
            button.setProperty('fcFullCaption',label)
            button.setText(button.fontMetrics().elidedText(label,Qt.ElideRight,self.label_width))
            button.setToolTip(tr(label))
            button.setAccessibleName(tr(label))
            self.combo.setMinimumContentsLength(8)
            self.combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        button.setAutoDefault(False)
        button.setCheckable(True)
        # A common minimum keeps short and long captions in equal columns at compact widths.
        button.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        button.setStyleSheet("QPushButton:checked{background:palette(highlight);color:palette(highlighted-text);border:1px solid palette(link);border-radius:0;padding:3px;}")
        self.group.addButton(button,self.count())
        self.row.addWidget(button,1)
        self.combo.addItem(artwork,label,data)
        direct=self.always_buttons or self.count()<=3
        self.combo.setVisible(not direct)
        buttons=self.group.buttons()
        width=max(b.fontMetrics().horizontalAdvance(b.text())+b.iconSize().width()+16 for b in buttons)
        for b in buttons:
            b.setMinimumWidth(width)
            b.setVisible(direct)
        button.setChecked(self.group.id(button)==self.currentIndex())

    def changed(self,index):
        if self.group.button(index):
            self.group.button(index).setChecked(True)
        self.currentIndexChanged.emit(index)

    def addItems(self,items):
        for text in items: self.addItem(text)
    def count(self): return self.combo.count()
    def currentData(self): return self.combo.currentData()
    def currentText(self): return self.combo.currentText()
    def currentIndex(self): return self.combo.currentIndex()
    def setCurrentIndex(self,i): self.combo.setCurrentIndex(i)
    def setCurrentText(self,s): self.combo.setCurrentText(s)
    def findData(self,data): return self.combo.findData(data)
    def itemText(self,i): return self.combo.itemText(i)

# A compact parameter keeps its semantic value and keyboard focus even when its caption is an icon.
def size_parameter_button(button):
    from PySide6.QtCore import QSize
    # One square target with a centered, full-size glyph in both checked and normal states.
    button.setIconSize(QSize(PARAMETER_CELL,PARAMETER_CELL))
    button.setStyleSheet("padding:0px;")
    label=button.text()
    if label:
        font=button.font()
        font.setPixelSize(round(PARAMETER_CELL*(0.64 if len(label)<=2 else 0.45)))
        button.setFont(font)
    button.setFixedSize(max(PARAMETER_CELL,button.fontMetrics().horizontalAdvance(label)+4),PARAMETER_CELL)


class IconChoices(QWidget):
    currentIndexChanged=Signal(int)
    activated=Signal(int)

    def __init__(self,title):
        super().__init__()
        self.setAccessibleName(tr(title))
        self.labels=[]
        self.group=QButtonGroup(self)
        self.row=QHBoxLayout(self)
        self.row.setContentsMargins(0,0,0,0)
        self.row.setSpacing(0)
        self.group.idClicked.connect(self.clicked)
        self.folded = None

    def fit_choices(self, available):
        # On a narrow row the same choices open as one menu, with the current icon on its face.
        buttons = self.group.buttons()
        compact = sum(b.width() for b in buttons) > available
        if compact and self.folded is None:
            from PySide6.QtWidgets import QToolButton
            self.folded = QToolButton(self)
            from fastcapture.ui.tool_buttons import MenuCorner
            self.folded.setFixedSize(PARAMETER_CELL,PARAMETER_CELL)
            self.folded.setIconSize(buttons[0].iconSize())
            MenuCorner(self.folded)
            self.folded.setAccessibleName(self.accessibleName())
            self.folded.setPopupMode(QToolButton.InstantPopup)
            menu = DisplayMenu(self.folded)
            menu.aboutToShow.connect(self.populate_menu)
            self.folded.setMenu(menu)
            self.row.addWidget(self.folded)
        for button in buttons:
            button.setVisible(not compact)
        if self.folded is not None:
            self.folded.setVisible(compact)
            self.update_face()

    def populate_menu(self):
        menu = self.folded.menu()
        menu.clear()
        for i, label in enumerate(self.labels):
            button = self.group.button(i)
            action = menu.addAction(button.icon(),label,button.click)
            action.setCheckable(True)
            action.setChecked(button.isChecked())

    def update_face(self):
        current = self.group.checkedButton()
        if self.folded is not None and current:
            self.folded.setIcon(current.icon())
            self.folded.setText(current.text())
            self.folded.setFont(current.font())
            self.folded.setToolButtonStyle(current.toolButtonStyle())
            self.folded.setToolTip(current.toolTip())


    def addItem(self,art,label):
        from PySide6.QtWidgets import QToolButton
        button=QToolButton()
        button.setCheckable(True)
        button.setIcon(icon("symbol/"+art) if isinstance(art,str) else art)
        size_parameter_button(button)
        button.setAccessibleName(tr(label))
        button.setToolTip(tr(label if self.property("family") else self.accessibleName()+" · "+label))
        self.group.addButton(button,len(self.labels))
        self.labels.append(label)
        button.setProperty("fcChoiceFirst",len(self.labels)==1)
        previous=self.group.button(len(self.labels)-2)
        if len(self.labels)>1 and previous:previous.setProperty("fcChoiceLast",False)
        button.setProperty("fcChoiceLast",True)
        self.row.addWidget(button)
        button.show()
        if len(self.labels)==1:button.setChecked(True)

    def clear(self):
        for b in self.group.buttons():
            self.group.removeButton(b)
            self.row.removeWidget(b)
            b.hide()
            b.deleteLater()
        self.labels.clear()

    def clicked(self,i):
        self.update_face()
        self.currentIndexChanged.emit(i)
        self.activated.emit(i)

    def currentIndex(self):return self.group.checkedId()
    def currentText(self):
        i=self.currentIndex()
        return self.labels[i] if i>=0 else ""

    def setCurrentIndex(self,i):
        if i!=self.currentIndex() and self.group.button(i):
            self.group.button(i).setChecked(True)
            self.update_face()
            self.currentIndexChanged.emit(i)

    def setCurrentText(self,value):
        if value in self.labels:self.setCurrentIndex(self.labels.index(value))


def parameter_choices(title,key,options):
    # Compact symbols show the actual operation or pattern; the full name remains in its tooltip.
    marks={
        "mode":("select_replace","select_add","select_subtract","select_intersect"),"pattern":("▦","╱","⠿","▤","▥","▧","░"),
        "gradient":("▥","◎","◴","◫","◇"),"range":("●","◐","○"),"sponge":("−","+"),
        "dash_style":("━","╌","┈","╶·","╶··"),"line_start":("∅","◀","◁","❮","●","○","■","◆","│"),
        "line_end":("∅","▶","▷","❯","●","○","■","◆","│"),"anchor":("↖","↑","↗","←","⊙","→","↙","↓","↘"),
        "expand_mode":("↔","⊞"),"badge_size":("小","中","大"),"symbol_size":("▫","◻","□"),
        "badge":("number","number_square","number_round","number_diamond","number_plain"),
        "brush_effect":("∅","blur","mosaic"),"erase_mode":("eraser","bucket"),
        "cursor":("pointer","hand","text","＋","L","R","clock","↕","↔","⤡","⤢","move_axes","info","?","×","✓","⊗","!","emoji"),
        "marker_tip":("●","■"),"click":("∅","L","R")
    }
    if key=="mode" and tuple(options)!=("替换","添加","减去","交集"):
        marks.pop("mode")
    strip=IconChoices(title)
    for i,value in enumerate(options):
        art=marks[key][i] if key in marks else {"矩形":"rect","圆角矩形":"rounded","椭圆":"ellipse","自由手绘":"free",
            "多边形":"polygon","平滑模糊":"blur","马赛克":"mosaic"}.get(value,value)
        strip.addItem(editor_icon(art) if art in PATHS else art,value)
        if key=="badge_size":
            # Preview the 5:8:12 badge scale inside equal square hit targets.
            from fastcapture.editor.draw_styles import BADGE_FONT_SIZES
            from PySide6.QtGui import QIcon
            button=strip.group.button(i)
            font=button.font()
            font.setPixelSize(round(PARAMETER_CELL*.78*BADGE_FONT_SIZES[value]/max(BADGE_FONT_SIZES.values())))
            button.setFont(font)
            button.setIcon(QIcon())
            button.setText(value)
            button.setToolButtonStyle(Qt.ToolButtonTextOnly)
    return strip


def parameter_toggle(label,art,compact=True):
    from PySide6.QtWidgets import QToolButton,QCheckBox
    if not compact:return QCheckBox(label)
    button=QToolButton()
    button.setIcon(editor_icon(art))
    size_parameter_button(button)
    button.setToolTip(tr(label))
    button.setAccessibleName(tr(label))
    button.setCheckable(True)
    return button


class NumericWidth(QObject):
    """Reserve exactly the signed range and unit so the other parameters stay in place."""
    def __init__(self,spin,*,fit_width=True):
        super().__init__(spin)
        self.fit_width=fit_width
        self.spin=spin
        if spin.suffix().strip().lower()=="px":spin.setSuffix("")
        from PySide6.QtWidgets import QAbstractSpinBox
        spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
        spin.lineEdit().setTextMargins(0,0,0,0)
        spin.setAlignment(Qt.AlignCenter)
        spin.setStyleSheet("QSpinBox {padding:0px 1px;}")
        spin.lineEdit().installEventFilter(self)
        spin.installEventFilter(self)
        if fit_width:self.fit()

    def fit(self):
        from PySide6.QtWidgets import QStyle,QStyleOptionSpinBox
        s=self.spin
        opt=QStyleOptionSpinBox()
        s.initStyleOption(opt)
        rect=s.style().subControlRect(QStyle.CC_SpinBox,opt,QStyle.SC_SpinBoxEditField,s)
        fm=s.fontMetrics()
        self.bounds=(s.minimum(),s.maximum(),s.suffix(),s.prefix())
        text=max(fm.horizontalAdvance(s.prefix()+s.textFromValue(v)+s.suffix()) for v in (s.minimum(),s.maximum()))
        width=text+max(0,opt.rect.width()-rect.width())+4
        if s.property("fcParameterNumber"):
            width=((width+PARAMETER_CELL-1)//PARAMETER_CELL)*PARAMETER_CELL
        s.setFixedWidth(width)

    def eventFilter(self,obj,event):
        if self.fit_width and event.type() in (QEvent.Show,QEvent.StyleChange,QEvent.FontChange):self.fit()
        elif self.fit_width and event.type()==QEvent.Paint and obj is self.spin:
            s=self.spin
            if self.bounds!=(s.minimum(),s.maximum(),s.suffix(),s.prefix()):self.fit()
        elif event.type()==QEvent.MouseButtonRelease and event.button()==Qt.LeftButton:
            self.spin.lineEdit().setSelection(len(self.spin.prefix()),len(self.spin.cleanText()))
            return True
        return False
