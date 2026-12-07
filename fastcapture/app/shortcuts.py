"""User-editable commands, with independent editor and drawing contexts."""
from fastcapture.ui.i18n import tr
from uuid import uuid4
from fastcapture.ui.tool_buttons import compact_dialog,confirm_buttons
from PySide6.QtCore import Qt,QSettings
from PySide6.QtGui import QAction,QKeySequence,QShortcut
from PySide6.QtWidgets import (QApplication,QDialog,QDialogButtonBox,QHBoxLayout,QKeySequenceEdit,
    QLabel,QLineEdit,QPushButton,QTreeWidget,QTreeWidgetItem,QVBoxLayout)

GLOBAL="桌面全局"
EDITOR="图片编辑"
DRAW="绘图窗口"
GLOBAL_COMMANDS=[
    ("region","矩形截图","Ctrl+Alt+R"),("screen","全屏截图","Ctrl+Alt+S"),("active","活动窗口","Ctrl+Alt+W"),
    ("window","窗口截图",""),("pin","桌面贴图",""),("free","手绘截图",""),("fixed","固定区域",""),
    ("scroll","滚动截图",""),("manualscroll","手动滚动截图",""),("repeat","重复上次区域",""),
    ("ocr","截图取字",""),("translate","截图翻译",""),("video","屏幕录像",""),("recordarea","区域录像",""),
    ("draw","新建绘图",""),("open","打开图片",""),("panel","显示截图面板",""),
    ("pick","取色器",""),("ruler","标尺",""),("magnifier","放大镜",""),("cross","十字线",""),("focus","屏幕聚光灯","")]
EDITOR_DEFAULTS={"打开图片…":"Ctrl+O","保存":"Ctrl+S","另存为…":"F12","绘图":"D","矩形选区":"M",
    "剪切":"Ctrl+X","复制":"Ctrl+C","粘贴":"Ctrl+V","原位粘贴":"Ctrl+Shift+V","撤销":"Ctrl+Z","重做":"Ctrl+Y",
    "调整图片大小…":"Ctrl+R","裁剪到选区":"X","添加题注…":"T","边缘效果与水印…":"G","聚光灯…":"O",
    "模糊 / 马赛克…":"B","全选":"Ctrl+A","取消选区":"Ctrl+D","将选区复制为独立对象":"Ctrl+J",
    "放大":"+","缩小":"-","实际大小":"1","全屏":"F11","打印…":"Ctrl+P","导出 PDF…":"",
    "调整颜色…":"","调整光照…":"","仿制图章…":"","新建空白图片…":"","多图转 PDF…":"Ctrl+G","纵向拼图…":"Ctrl+H"}
HOST_KEYS={"Alt+Left":"上一标签页","Alt+Right":"下一标签页","Tab":"循环标签页","Alt+Home":"首个标签页","Alt+End":"末个标签页",
    "Ctrl+Tab":"循环工作区","Ctrl+Right":"下一工作区","Ctrl+Left":"上一工作区","Ctrl+F12":"设置工作区","Shift+W":"打开工作区目录",
    "Ctrl+W":"关闭当前标签页","Ctrl+Shift+S":"保存全部标签页","Q":"截图并打开编辑器","Alt+A":"打开全部最近文件"}
# Reserve built-in bindings even when Settings is opened before the first image.
EDITOR_DEFAULTS.update({"上一张 / 左移选区":"Left","下一张 / 右移选区":"Right","向上微移":"Up","向下微移":"Down",
    "适应窗口":"F","适应窗口大小":"0","缩放到选区":"Z","反选":"Ctrl+Shift+I","合并复制":"Ctrl+Shift+C",
    "删除选区内容":"Del","保存选区…":"Shift+S","发送到 Word…":"Alt+W","发送到 Excel…":"Alt+E",
    "发送到 PowerPoint…":"Alt+P","发送到 OneNote…":"Alt+O","发送到 外部编辑器…":"E"})
for arrow in ("Left","Right","Up","Down"):
    EDITOR_DEFAULTS["微调选区尺寸 / 移动对象 ("+arrow+")"]="Shift+"+arrow
for zoom in range(2,10):
    EDITOR_DEFAULTS[f"{zoom*100}%"]=str(zoom)
for n in range(10):
    key=str((n+1)%10)
    for prefix,title in [("Ctrl+","切换到工作区"),("Shift+","移动到工作区"),("Ctrl+Shift+","复制到工作区")]:
        HOST_KEYS[prefix+key]=title+str(n+1)
    if n<9: HOST_KEYS["Alt+"+key]="打开最近文件 "+str(n+1)

def portable(seq):
    return QKeySequence(seq).toString(QKeySequence.SequenceFormat.PortableText)

class Shortcuts:
    def __init__(self):
        from fastcapture.editor.drawing import TOOL_NAMES,DRAW_KEYS
        self.spec={}
        self.labels={}
        self.capture_ids={}
        for mode,title,key in GLOBAL_COMMANDS:
            self.capture_ids[mode]=self.define(GLOBAL,title,key,mode)
        for name,key in EDITOR_DEFAULTS.items():
            self.define(EDITOR,"编辑" if name=="绘图" else name,key,"绘图" if name=="绘图" else None)
        for key,name in HOST_KEYS.items():
            self.define(EDITOR,name,key)
        for tool,name in TOOL_NAMES.items():
            self.define(DRAW,name,DRAW_KEYS.get(tool,""))
        for name,key in {"撤销":"Ctrl+Z","重做":"Ctrl+Y","删除":"Delete","创建副本":"Ctrl+D","剪切":"Ctrl+X","复制":"Ctrl+C",
                         "粘贴":"Ctrl+V","原位粘贴":"Ctrl+Shift+V","上移一层":"","下移一层":"","实际大小":"1","放大":"+","缩小":"-","打印":"Ctrl+P","适应窗口":""}.items():
            self.define(DRAW,name,key)
        self.bindings={}
        self.settings=QSettings()
        # The clockwise half-turn already used the merged key. Inherit the left binding if needed.
        left_turn="shortcuts/"+EDITOR+"/向左旋转 180°"
        half_turn="shortcuts/"+EDITOR+"/旋转 180°"
        if self.settings.contains(left_turn):
            if not self.settings.value(half_turn,""):
                self.settings.setValue(half_turn,self.settings.value(left_turn))
            self.settings.remove(left_turn)
        # Respect existing user bindings when adding FastStone's default drawing accelerators.
        if not self.settings.value("draw/referenceKeysInitialized",False,bool):
            reserved={self.settings.value(k) for k in self.settings.allKeys() if k.startswith(("shortcuts/"+DRAW+"/","shortcuts/"+GLOBAL+"/"))}
            for ident,default in self.spec.items():
                setting="shortcuts/"+ident
                if ident.startswith(DRAW+"/") and default and default in reserved and not self.settings.contains(setting):
                    self.settings.setValue(setting,"")
            self.settings.setValue("draw/referenceKeysInitialized",True)
        # Keep one existing pointer binding per context after merging selection and dragging.
        for scope,old_names in ((DRAW,("浏览 ／ 拖动",)),(EDITOR,("移动 ／ 删除标注","浏览 ／ 拖动"))):
            dest="shortcuts/"+scope+"/选择"
            for name in old_names:
                old_key="shortcuts/"+scope+"/"+name
                if self.settings.contains(old_key):
                    if not self.settings.contains(dest): self.settings.setValue(dest,self.settings.value(old_key))
                    self.settings.remove(old_key)
        # Carry a customized object shortcut into the merged picker when no window key was set.
        old="shortcuts/"+GLOBAL+"/object"
        window="shortcuts/"+self.capture_ids["window"]
        if self.settings.contains(old):
            if not self.settings.value(window,""):
                self.settings.setValue(window,self.settings.value(old))
            self.settings.remove(old)

    def define(self,scope,title,default,code=None):
        # The capture destination changed, but existing user-assigned keys keep their identity.
        if scope==EDITOR and title=="截图并打开编辑器":code="截图到新标签页"
        ident=scope+"/"+(code or title.replace("/","／"))
        self.spec[ident]=portable(default or "")
        self.labels[ident]=(scope,title)
        return ident

    def values(self):
        return {i:self.settings.value("shortcuts/"+i,d) for i,d in self.spec.items()}

    def bind(self,obj,scope,title,default=""):
        code=None
        if scope==EDITOR and title=="窗口截图":
            code="窗口 ／ 对象"  # Keep the editor shortcut previously attached to the combined entry.
        if scope==EDITOR and title=="编辑":
            code="绘图"  # Preserve the user's binding after renaming the entry.
        ident=self.define(scope,title,default,code)
        targets=self.bindings.setdefault(ident,{})
        uid=id(obj)
        targets[uid]=obj
        obj.destroyed.connect(lambda *_:targets.pop(uid,None))
        self.assign(obj,self.settings.value("shortcuts/"+ident,self.spec[ident]))
        return obj

    @staticmethod
    def assign(obj,value):
        seq=QKeySequence(value,QKeySequence.SequenceFormat.PortableText)
        if isinstance(obj,QShortcut): obj.setKey(seq)
        else: obj.setShortcut(seq)

    def validate(self,values):
        used={}
        for ident,value in values.items():
            if not value: continue
            scope,title=self.labels[ident]
            seq=QKeySequence(value)
            if seq.count()!=1 or seq[0].key() in (Qt.Key.Key_unknown,Qt.Key.Key_Control,Qt.Key.Key_Shift,Qt.Key.Key_Alt,Qt.Key.Key_Meta):
                raise ValueError("请为「"+title+"」输入一个有效的组合键")
            if scope==GLOBAL:
                from fastcapture.integrations.windows import native_shortcut
                native_shortcut(value)
            groups=(EDITOR,DRAW) if scope==GLOBAL else (scope,)
            for group in groups:
                k=(group,portable(seq))
                if k in used:
                    raise ValueError(f"{value} 已分配给「{used[k]}」和「{title}」")
                used[k]=title

    def store(self,values):
        for ident,key in values.items():
            setting="shortcuts/"+ident
            if key==self.spec[ident]: self.settings.remove(setting)
            else: self.settings.setValue(setting,key)
            for target in self.bindings.get(ident,{}).values():
                self.assign(target,key)
        self.settings.setValue("shortcutsRevision",uuid4().hex)
        self.settings.sync()

    def refresh_bindings(self,values):
        for ident,targets in self.bindings.items():
            for target in targets.values():
                self.assign(target,values[ident])

class ShortcutDialog(QDialog):
    def __init__(self,app,parent=None):
        super().__init__(parent)
        self.app=app
        self.registry=app.shortcuts
        self.values=self.registry.values()
        self.initial=dict(self.values)
        self.setWindowTitle(tr("自定义快捷键"))
        self.resize(530,565)
        layout=QVBoxLayout(self)
        self.search=QLineEdit(placeholderText=tr("查找功能或快捷键"))
        layout.addWidget(self.search)
        self.tree=QTreeWidget()
        self.tree.setHeaderLabels([tr("功能"),tr("快捷键")])
        self.tree.setColumnWidth(0,290)
        layout.addWidget(self.tree)
        self.items={}
        for scope in (GLOBAL,EDITOR,DRAW):
            group=QTreeWidgetItem(self.tree,[tr(scope)])
            group.setFlags(group.flags() & ~Qt.ItemFlag.ItemIsSelectable)
            for ident,(category,title) in self.registry.labels.items():
                if scope!=category: continue
                item=QTreeWidgetItem(group,[tr(title),self.values[ident]])
                item.setData(0,Qt.ItemDataRole.UserRole,ident)
                self.items[ident]=item
            group.setExpanded(scope==GLOBAL)
        row=QHBoxLayout()
        layout.addLayout(row)
        self.input=QKeySequenceEdit()
        self.input.setMaximumSequenceLength(1)
        self.input.setClearButtonEnabled(True)
        row.addWidget(QLabel(tr("按下新快捷键")))
        row.addWidget(self.input,1)
        default=QPushButton("恢复此项默认")
        row.addWidget(default)
        default.clicked.connect(self.reset_current)
        self.message=QLabel()
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        buttons=confirm_buttons(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel|QDialogButtonBox.StandardButton.RestoreDefaults)
        layout.addWidget(buttons)
        compact_dialog(layout,buttons)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults).clicked.connect(self.reset_all)
        self.tree.currentItemChanged.connect(self.selected)
        self.input.keySequenceChanged.connect(self.record)
        self.search.textChanged.connect(self.filter)
        self.tree.setCurrentItem(next(iter(self.items.values())))
        if app.hotkeys and app.hotkeys.unavailable:
            self.message.setText("系统未能注册："+"、".join(app.hotkeys.unavailable))

    def selected(self,item,*_):
        self.current=item.data(0,Qt.ItemDataRole.UserRole) if item else None
        self.input.setEnabled(bool(self.current))
        self.input.setKeySequence(QKeySequence(self.values.get(self.current,"")))

    def record(self,seq):
        if self.current:
            self.values[self.current]=portable(seq)
            self.items[self.current].setText(1,self.values[self.current])
            self.message.clear()

    def reset_current(self):
        if self.current:
            self.input.setKeySequence(QKeySequence(self.registry.spec[self.current]))

    def reset_all(self):
        self.values=dict(self.registry.spec)
        for ident,item in self.items.items(): item.setText(1,self.values[ident])
        self.selected(self.tree.currentItem())

    def filter(self,text):
        for ident,item in self.items.items():
            visible=text.casefold() in (item.text(0)+item.text(1)).casefold()
            item.setHidden(not visible)
            if text and visible: item.parent().setExpanded(True)

    def accept(self):
        try:
            # Keep unrelated preferences another open viewer may have changed meanwhile.
            merged=self.registry.values()
            merged.update({i:v for i,v in self.values.items() if v!=self.initial[i]})
            self.app.apply_shortcuts(merged)
        except ValueError as ex:
            self.message.setText(str(ex))
            return
        super().accept()
