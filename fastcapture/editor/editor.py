from fastcapture.ui.i18n import DisplayMenu, display_filter, tr
from pathlib import Path
import os
from PySide6.QtCore import Qt,QTimer,QSize,QSettings,QRectF
from PySide6.QtGui import (QAction,QActionGroup,QColor,QImage,QPainter,QTransform,QKeySequence,
                           QPageLayout,QPdfWriter,QDesktopServices,QMovie,QPixmap,QImageReader,QIcon,QPen)
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (QApplication,QMainWindow,QToolButton,QMenu,QFileDialog,
    QMessageBox,QInputDialog,QColorDialog,QLabel,QVBoxLayout,QHBoxLayout,QWidget,QSizePolicy,QSlider,QButtonGroup,QStatusBar)
from PySide6.QtPrintSupport import QPrinter
from fastcapture.ui.print_dialog import PrintDialog
from fastcapture.editor.selection import SelectionCanvas,POLYGONS,SHAPES,preset_polygon
from fastcapture.editor.editor_commands import EditorCommands
from fastcapture.documents.document import capture_names,load_file,save_file,save_timestamped_png,flatten,crop_document,siblings,READ,PROJECT,FORMATS
from fastcapture.ui.icons import icon
from fastcapture.integrations.ocr import OcrDialog

def open_filter(suffixes, label):
    return label + " (" + " ".join("*"+ext for ext in sorted(suffixes)) + ");;所有文件 (*)"

OPEN_FILTER = open_filter(READ | {PROJECT}, "图片与工程")
BROWSER_FILTER = open_filter(READ | {PROJECT, ".pdf"}, "图片、PDF 与工程")

def action(parent,menu,label,callback,key=None,glyph=None):
    item = QAction(icon(glyph),label,parent) if glyph else QAction(label,parent)
    def invoke():
        preview=getattr(parent,"rotation_preview",None)
        if preview is not None and label!="任意角度旋转…":
            preview.dismiss()
        # PDF spreads have a separate viewport for zoom actions shared with the image browser.
        if getattr(parent,"spread",1)>1 and parent.overview.run_zoom(label):
            return
        # Shared adjustment buttons must commit pending ink and target the currently displayed selection.
        if parent.session and getattr(parent.session,"ink",None) is not None:
            ink=parent.session.ink
            if parent.session.stack.currentWidget() is ink and label in ("全选","撤销","重做","剪切","复制","粘贴","原位粘贴"):
                ink.actions[label].trigger()
                return
            parent.session.switch(0)
        callback()
    item.triggered.connect(invoke)
    # The menu action also drives the toolbar and the user's shortcut binding.
    from fastcapture.app.shortcuts import EDITOR
    parent.app.shortcuts.bind(item,EDITOR,label,key)
    if parent.session:
        item.setShortcutContext(Qt.WidgetWithChildrenShortcut)
        parent.addAction(item)
    menu.addAction(item)
    return item

def paint_pages(device,images):
    painter = QPainter()
    if not painter.begin(device):
        raise OSError("无法创建打印页面")
    try:
        for i,image in enumerate(images):
            if i and not device.newPage():
                raise OSError("无法创建下一页")
            page = device.pageLayout().paintRectPixels(device.resolution())
            size = image.size().scaled(page.size(),Qt.AspectRatioMode.KeepAspectRatio)
            from PySide6.QtCore import QRect
            box = QRect((page.width()-size.width())//2,(page.height()-size.height())//2,size.width(),size.height())
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawImage(box,image)
    finally:
        painter.end()

class EditorStatusBar(QStatusBar):
    """Route temporary prompts to the middle label while leaving both side fields visible."""
    def __init__(self,parent):
        super().__init__(parent)
        self.message=""
        self.timer=QTimer(self,singleShot=True)
        self.timer.timeout.connect(self.clearMessage)

    def showMessage(self,message,timeout=0):
        self.timer.stop()
        self.message=message
        self.messageChanged.emit(message)
        if timeout:
            self.timer.start(timeout)

    def clearMessage(self):
        self.showMessage("")

    def currentMessage(self):
        return self.message

class Editor(QMainWindow):
    def __init__(self,app,image,marks=None,path=None,session=None):
        super().__init__()
        self.app = app
        self.session = session
        browser = getattr(self,"read_only",False)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.resize(1000,710)
        # The editor retains pixel selections separately from drawing objects.
        self.canvas = SelectionCanvas()
        self.canvas.extend_edges=not browser
        self.setCentralWidget(self.canvas)
        self.image,self.marks,self.path = image,marks or [],path
        self.suggested_name=None
        self.movie = None
        self.files = siblings(path) if path else []
        self.undo_stack,self.redo_stack = [],[]
        self.revision = self.serial = 0
        self.saved = 0 if path else -1
        # Browsing permits marquee copying without installing pixel-mutating commands.
        self.canvas.read_only = browser
        if not browser:
            self.canvas.edit.connect(self.commit_canvas_edit)
            self.canvas.operationFinished.connect(self.resume_selection)
            self.canvas.crop.connect(self.apply_area)
        self.canvas.navigate.connect(self.navigate)
        self.canvas.zoomed.connect(self.status)
        self.label = QLabel()
        strip=QWidget()
        row=QHBoxLayout(strip)
        from fastcapture.ui.window_chrome import GRIP
        row.setContentsMargins(8,2,GRIP+4 if hasattr(self,'image_only') else 8,2)
        row.setSpacing(8)
        self.tool_name=QLabel()
        row.addWidget(self.tool_name)
        if not browser:
            self.make_selection_controls(row)
        self.hint=QLabel()
        self.hint.setMinimumWidth(0)
        self.hint.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.hint.setAlignment(Qt.AlignCenter)
        row.addWidget(self.hint,1)
        row.addWidget(self.label)
        self.setStatusBar(EditorStatusBar(self))
        self.statusBar().setSizeGripEnabled(False)
        self.statusBar().addPermanentWidget(strip,1)
        self.statusBar().messageChanged.connect(lambda msg:self.hint.setText(msg or self.hint.toolTip()))
        if not browser:
            self.commands = EditorCommands(self)
        self.make_ui()
        if not browser and getattr(app,"selection_shape",None) in SHAPES:
            self.tool(app.selection_shape)
        self.canvas.display(image,self.marks,True)
        self.status()
        QTimer.singleShot(0,self.canvas.fit)
        self.start_animation()

    def start_animation(self):
        self.animated_source = False
        if self.path and self.path.suffix.lower() in (".gif",".webp"):
            reader = QImageReader(str(self.path))
            if reader.supportsAnimation() and reader.imageCount()>1:
                self.animated_source = True
                self.movie = QMovie(str(self.path),parent=self)
                self.movie.frameChanged.connect(self.show_frame)
                self.movie.start()

    def show_frame(self,index):
        if self.movie:
            frame = self.movie.currentImage()
            if not frame.isNull():
                self.image = self.canvas.image = frame
                self.canvas.item.setPixmap(QPixmap.fromImage(frame))

    def stop_animation(self):
        if self.movie:
            self.movie.stop()
            self.movie.deleteLater()
            self.movie = None

    def make_ui(self):
        # The host places the active document's command area above its tab strip.
        self.header=QWidget(self)
        if self.session:self.header.hide()
        layout=QVBoxLayout(self.header)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)
        from fastcapture.editor.editor_layout import CaptionMenuBar,CommandBar,finish_header,style_command_bar
        menu=self.menus=CaptionMenuBar(self.header)
        self.menu_row=QHBoxLayout()
        self.menu_row.setSpacing(2)
        layout.addLayout(self.menu_row)
        menu.setSizePolicy(QSizePolicy.Policy.Maximum,QSizePolicy.Policy.Fixed)
        self.menu_row.addWidget(menu)
        # The host docks the active document's toolbar; its menu stays above the tabs.
        bar=CommandBar("图片工具",self)
        bar.setAllowedAreas(Qt.ToolBarArea.AllToolBarAreas)
        bar.setMovable(True)
        bar.setFloatable(False)
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        style_command_bar(bar,Qt.TopToolBarArea)
        self.command_bar=bar
        sections={title:DisplayMenu(title,menu) for title in ("文件","捕捉","编辑","颜色","特效","查看","标签","工具","帮助")}
        for submenu in sections.values(): menu.addMenu(submenu)
        self.sections=sections
        file,view,edit,out=sections["文件"],sections["查看"],sections["编辑"],sections["工具"]
        # The editing session exposes annotation commands in its shared dock.
        draw=DisplayMenu(self) if self.session else edit.addMenu("标注工具")
        if self.session is None:
            self.draw_action=action(self,edit,"编辑",self.open_draw,"D","draw")
        for where,label,cb,key,glyph,inbar in [
            (file,"打开图片…",self.app.open_file,"Ctrl+O","open",True),
            (file,"保存",self.save,"Ctrl+S","save",True),
            (file,"另存为…",lambda:self.save(True),"F12",None,False),
            (file,"保存可编辑工程…",lambda:self.save(True,True),None,None,False),
            (file,"截图面板",self.app.show_panel,None,"region",False),
            (view,"上一张 / 左移选区",lambda:self.step(-1),"Left","prev",True),
            (view,"下一张 / 右移选区",lambda:self.step(1),"Right","next",True),
            (view,"适应窗口",self.canvas.fit,"F","fit",True),
            (view,"实际大小",lambda:self.canvas.zoom(1/self.canvas.transform().m11()),"1",None,False),
            (view,"放大",lambda:self.canvas.zoom(1.2),"+",None,False),
            (view,"缩小",lambda:self.canvas.zoom(1/1.2),"-",None,False),
            (view,"全屏",lambda:self.window().showNormal() if self.window().isFullScreen() else self.window().showFullScreen(),"F11",None,False),
            (view,"注册为图片查看器…",self.app.register,None,None,False),
            (edit,"撤销",lambda:self.history(False),"Ctrl+Z","undo",True),
            (edit,"重做",lambda:self.history(True),"Ctrl+Y","redo",True),
            (edit,"调整图片大小…",lambda:self.commands.run(self.commands.resize),"Ctrl+R",None,False),
            (edit,"顺时针旋转",lambda:self.transform(QTransform().rotate(90)),None,None,False),
            (edit,"逆时针旋转",lambda:self.transform(QTransform().rotate(-90)),None,None,False),
            (edit,"旋转 180°",lambda:self.transform(QTransform().rotate(180)),None,None,False),
            (edit,"水平翻转",lambda:self.transform(QTransform().scale(-1,1)),None,None,False),
            (edit,"垂直翻转",lambda:self.transform(QTransform().scale(1,-1)),None,None,False),
            (out,"固定到屏幕",lambda:self.app.pin(self.rendered(),screen=self.screen()),None,"pin",False),
            (out,"Gemini 文字识别…",self.ocr,None,"ocr",True),
            (out,"打印…",self.print_image,"Ctrl+P","print",False),
            (out,"导出 PDF…",self.pdf,None,None,False),
            (out,"在文件夹中显示",self.show_folder,None,None,False)
        ]:
            if self.session and (where is file or label in ("注册为图片查看器…","全屏","在文件夹中显示")):
                continue
            if label=="全屏" and hasattr(self,"image_only"):
                cb=self.image_only  # Keep the existing F11 binding for the chrome-free browser.
            if self.session and label in ("上一张 / 左移选区","下一张 / 右移选区"):
                # Keep the configured arrow key for nudging without installing file navigation.
                dx=-1 if key=="Left" else 1
                entry=action(self,where,label,lambda d=dx:self.commands.nudge(d,0),key,glyph)
                entry.setText("向左微移" if dx<0 else "向右微移")
            else:
                action(self,where,label,cb,key,glyph)
        # The Word menu keeps Office automation alongside local, editable DOCX export.
        if self.session is None:
            action(self,out,"新建 PDF…",self.app.new_pdf)
            def word_document():
                from fastcapture.documents.document_export import export_word
                export_word(self)
            action(self,out,"导出可编辑 Word…",word_document)
            if hasattr(self,"page_image"):
                # Keep page management and editable PDF objects available beside page export.
                action(self,out,"页面管理与对象编辑…",self.open_object_editor)
                def png_pages():
                    from fastcapture.documents.document_export import export_png
                    export_png(self)
                action(self,out,"按页导出 PNG…",png_pages)
        from fastcapture.integrations.integration import send_to
        for name,key in [("Word","Alt+W"),("Excel","Alt+E"),("PowerPoint","Alt+P"),("OneNote","Alt+O"),("Outlook",None),("外部编辑器","E")]:
            action(self,out,"发送到 "+name+"…",lambda n=name:send_to(self,self.rendered(),n),key)
        from fastcapture.integrations.upload import Upload
        action(self,out,"Gemini 截图翻译…",lambda:OcrDialog(self.rendered(),self,translate=True).exec(),glyph="translate")
        # Only registered editor actions appear in menus and can activate saved shortcuts.
        action(self,out,"上传到 FTP / FTPS…",lambda:Upload(self.rendered(),(self.path.stem if self.path else "capture")+".png",self).exec())
        self.tool_actions = QActionGroup(self)
        self.tools = {}
        for kind,label in [("move","选择"),("pen","画笔"),("arrow","箭头"),("line","直线"),("rect","矩形"),("ellipse","椭圆"),("highlight","荧光标记"),("text","文字"),("number","序号"),("crop","裁剪"),("pixel","马赛克")]:
            # The toolbar crop command accepts a selection, or starts a fresh border crop.
            def select_tool(k=kind):
                if self.session:
                    self.session.ink.choose({"pixel":"mosaic"}.get(k,k))
                elif k=="crop" and not self.canvas.mask.isEmpty(): self.commands.crop()
                else: self.tool(k)
            act=action(self,draw,label,select_tool)
            if self.session: self.addAction(act)
            act.setCheckable(True)
            self.tools[kind] = act
            self.tool_actions.addAction(act)
        self.canvas.set_tool("move")
        self.tools["browse"]=self.tools["move"]
        self.tools["move"].setChecked(True)
        draw.addSeparator()
        for title,callback in (("线条颜色…",self.choose_color),("线宽…",self.choose_width)):
            if self.session:
                cmd=action(self,draw,title,lambda color=title=="线条颜色…":self.session.ink.run_command(lambda:self.session.ink.focus_property(color)))
                self.addAction(cmd)
            else: action(self,draw,title,callback)
        self.commands.install(file,view,edit,draw,out)
        finish_header(self)
        self.setAcceptDrops(self.session is None)

    def step(self,delta):
        # Arrow keys nudge an active selection; the wheel always navigates files.
        if not self.commands.nudge(delta,0):
            self.navigate(delta)

    def commit_canvas_edit(self,marks):
        drawing=self.canvas.tool not in ("move","browse")
        image=self.image
        i=self.canvas.selected
        if self.canvas.tool=="move" and len(marks)==len(self.marks) and 0<=i<len(marks):
            from fastcapture.editor.canvas import expanded_frame
            box=expanded_frame(image,marks[i])
            if box!=image.rect():
                if box.width()*box.height()>max(64000000,image.width()*image.height()):
                    self.statusBar().showMessage("画布过大，请减小范围。",4000)
                    return
                image,marks=crop_document(image,marks,box)
        self.change(image,marks)
        if drawing:
            self.resume_selection()

    def make_selection_controls(self,row_layout):
        self.round_controls=QWidget()
        row=QHBoxLayout(self.round_controls)
        row.setContentsMargins(2,0,2,0)
        row.addWidget(QLabel(tr("圆角")))
        self.radius_slider=QSlider(Qt.Orientation.Horizontal)
        self.radius_slider.setAccessibleName(tr("圆角弧度"))
        self.radius_slider.setToolTip(tr("圆角半径占短边一半的比例"))
        self.radius_slider.setRange(0,100)
        self.radius_slider.setFixedWidth(120)
        self.canvas.round_percent=getattr(self.app,"selection_round_percent",self.canvas.round_percent)
        self.radius_slider.setValue(self.canvas.round_percent)
        row.addWidget(self.radius_slider)
        value=QLabel(f"{self.canvas.round_percent}%")
        row.addWidget(value)
        def change_radius(n):
            self.app.selection_round_percent=n
            self.canvas.set_round_percent(n)
            value.setText(f"{n}%")
        self.radius_slider.valueChanged.connect(change_radius)
        self.polygon_controls=QWidget()
        presets=QHBoxLayout(self.polygon_controls)
        presets.setContentsMargins(2,0,2,0)
        presets.setSpacing(2)
        self.polygon_buttons=QButtonGroup(self.polygon_controls)
        self.canvas.polygon_preset=getattr(self.app,"selection_polygon",POLYGONS[0])
        for name in POLYGONS:
            button=QToolButton()
            if name!=POLYGONS[0]:
                # Reuse the actual selection path so toolbar thumbnails match the dragged silhouette.
                glyph=QPixmap(32,32)
                glyph.fill(Qt.transparent)
                with QPainter(glyph) as painter:
                    painter.setRenderHint(QPainter.Antialiasing)
                    painter.setPen(QPen(self.palette().link().color(),2))
                    painter.drawPath(preset_polygon(QRectF(3,3,26,26),name))
                button.setIcon(QIcon(glyph))
            else:
                button.setIcon(icon("polygon"))
            button.setIconSize(QSize(14,14))
            button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            button.setText(name)
            button.setCheckable(True)
            button.setToolTip(tr("逐点单击，双击或回车完成；Shift 拖动绘制正六边形" if name==POLYGONS[0] else "拖动框选"+name+"，Shift 锁定规则比例"))
            button.setStyleSheet("QToolButton:checked {background:palette(highlight); color:palette(highlighted-text);}")
            self.polygon_buttons.addButton(button)
            button.setChecked(name==self.canvas.polygon_preset)
            presets.addWidget(button)
        def change_polygon(button):
            self.app.selection_polygon=button.text()
            self.canvas.set_polygon_preset(button.text())
            self.status()
        self.polygon_buttons.buttonClicked.connect(change_polygon)
        for widget in (self.round_controls,self.polygon_controls):
            row_layout.addWidget(widget)
            widget.hide()

    def choose_selection(self,kind):
        # New screenshots inherit the last manually chosen shape in this session.
        self.app.selection_shape=kind
        self.tool(kind)

    def resume_selection(self):
        self.tool(getattr(self.canvas,"last_shape","move"))

    def tool(self,kind):
        self.statusBar().clearMessage()
        self.commands.pending_effect=None
        if kind!="browse":
            self.stop_animation()
        self.canvas.set_tool(kind)
        shape=getattr(self.canvas,"last_shape",None) if kind=="move" else kind
        self.round_controls.setVisible(shape=="select_round")
        self.polygon_controls.setVisible(shape=="select_polygon")
        self.tools[kind].setChecked(True)
        if kind.startswith("select_") and hasattr(self,"selection_button"):
            # The primary half repeats the most recently chosen selection shape.
            act=self.tools[kind]
            act.setIcon(icon({"select_rect":"marquee","select_free":"free","select_ellipse":"ellipse","select_round":"rounded","select_polygon":"polygon"}[kind]))
            act.setIconText({"select_free":"手绘","select_round":"圆角"}.get(kind,act.text().removesuffix("选区")))
            self.selection_button.setDefaultAction(act)
        self.status()

    def open_draw(self):
        from fastcapture.editor.drawing import DrawDialog
        # Stage the whole drawing session so Cancel restores the original document.
        if self.movie:
            self.movie.setPaused(True)
        dialog = DrawDialog(self.image,self.marks,self)
        if dialog.exec() and (dialog.marks!=self.marks or dialog.base.cacheKey()!=self.image.cacheKey()):
            self.change(dialog.base,dialog.marks)
        elif self.movie:
            self.movie.setPaused(False)
        dialog.deleteLater()

    def status(self):
        # Image adjustments may bake or transform marks while the shared layer stack is visible.
        if self.session and getattr(self.session,"ink",None) and self.session.stack.currentWidget() is self:
            self.session.ink.layers.sync()
            if hasattr(self.session,"workbench"):self.session.workbench.sync()
        if hasattr(self,"history_buttons"):
            ink=self.session.ink if getattr(self.session,"workbench",None) else None
            self.history_buttons[0].setEnabled(bool(ink.undo if ink else self.undo_stack))
            self.history_buttons[1].setEnabled(bool(ink.redo if ink else self.redo_stack))
        if not hasattr(self,"label"):
            return
        name = self.path.name if self.path else self.suggested_name or "未命名截图"
        self.setWindowTitle(f"{'* ' if self.revision!=self.saved else ''}{name}  ·  FastCapture")
        index = f"{self.files.index(self.path)+1} / {len(self.files)}   ·   " if self.path in self.files else ""
        box = self.canvas.mask.boundingRect().toAlignedRect()
        selected = f"   ·   选区 {box.width()} × {box.height()}" if not box.isEmpty() else ""
        key=(self.path,self.saved)
        if getattr(self,"size_key",None)!=key:
            self.size_key=key
            try:
                self.file_bytes=self.path.stat().st_size if self.path else None
            except OSError:
                self.file_bytes=None
        # A browsed file keeps its on-disk size even while edits are pending.
        saved_file=self.file_bytes is not None
        count=self.file_bytes if saved_file else self.image.sizeInBytes()
        size=f"{count/1048576:.2f} MiB" if count>=1048576 else f"{count/1024:.1f} KiB"
        self.label.setText(f"{self.image.width()} × {self.image.height()} px  ·  {tr('文件 {size}' if saved_file else '像素数据 {size}').format(size=size)}")
        if hasattr(self,"tools"):
            kind=self.canvas.tool
            self.tool_name.setText(self.tools[kind].text())
            self.tool_name.setVisible(kind not in ("select_round","select_polygon"))
            hint="滚轮切图 · Ctrl+滚轮缩放"
            if kind=="browse": hint="拖动框选 · "+hint
            if kind=="select_polygon": hint="逐点单击 · Shift 拖动正六边形" if self.canvas.polygon_preset==POLYGONS[0] else "Shift 拖动锁定规则比例"
            message=f"{index}{hint}{selected}  ·  {self.canvas.transform().m11()*100:.0f}%"
            self.hint.setToolTip(tr(message))
            self.hint.setText(self.statusBar().currentMessage() or message)

    def rendered(self):
        return flatten(self.image,self.marks)

    def change(self,image,marks):
        self.stop_animation()
        if image.isNull():
            QMessageBox.warning(self,tr("编辑失败"),"图片尺寸无效或内存不足")
            return
        # Restore the matching selection alongside the pixels when undoing a crop.
        self.undo_stack.append((self.image,self.marks,self.revision,self.canvas.mask))
        self.undo_stack = self.undo_stack[-24:]
        self.redo_stack.clear()
        self.serial += 1
        self.revision = self.serial
        # Capture each adjustment before another command or page change can supersede it.
        if getattr(self.session,"workbench",None) and self.session.stack.currentWidget() is self:
            self.session.ink.change(marks,base=image)
        self.image,self.marks = image,marks
        self.canvas.display(image,marks)
        self.status()

    def history(self,redo):
        if getattr(self.session,"workbench",None):
            self.session.switch(1)
            self.session.ink.history(redo)
            return
        source,dest = (self.redo_stack,self.undo_stack) if redo else (self.undo_stack,self.redo_stack)
        if source:
            dest.append((self.image,self.marks,self.revision,self.canvas.mask))
            self.image,self.marks,self.revision,mask = source.pop()
            self.canvas.display(self.image,self.marks)
            self.canvas.set_mask(mask)
            if not mask.isEmpty():
                from fastcapture.documents.document import region_path
                for i in reversed(range(len(self.marks))):
                    mark=self.marks[i]
                    if mark["kind"]=="region" and region_path(mark)==mask:
                        self.canvas.region_layer=mark
                        self.canvas.selected=i
                        break
            self.status()

    def confirm_leave(self):
        if self.revision==self.saved:
            return True
        b = QMessageBox.StandardButton
        # Keep Escape/cancel and failed saves non-destructive while putting Save at the far right.
        from fastcapture.ui.tool_buttons import PRIMARY_STYLE
        from fastcapture.ui.icons import save_question_pixmap
        title,question = getattr(self,"save_prompt",("保存图片","保存当前图片的更改？"))
        prompt=QMessageBox(QMessageBox.NoIcon,tr(title),tr(question),b.Save|b.Discard|b.Cancel,getattr(self,"compact_window",None) or self)
        prompt.setOption(QMessageBox.DontUseNativeDialog,True)
        prompt.setIconPixmap(save_question_pixmap(prompt))
        prompt.setStyleSheet("QDialogButtonBox {button-layout:1;}")
        for key,title in ((b.Save,"保存"),(b.Discard,"不保存"),(b.Cancel,"取消")):
            prompt.button(key).setText(title)
        prompt.button(b.Save).setStyleSheet(PRIMARY_STYLE)
        prompt.setDefaultButton(b.Save)
        prompt.setEscapeButton(b.Cancel)
        answer=prompt.exec()
        return answer==b.Discard or (answer==b.Save and self.save())

    def navigate(self,delta):
        if self.path not in self.files or len(self.files)<2:
            return
        pos = max(0,min(len(self.files)-1,self.files.index(self.path)+delta))
        target = self.files[pos]
        if target==self.path or not self.confirm_leave():
            return
        try:
            image,marks = load_file(target)
        except Exception as ex:
            QMessageBox.warning(self,tr("打开失败"),str(ex))
            # Drop unreadable siblings so the following wheel step can advance.
            self.files.remove(target)
            return
        self.stop_animation()
        if link:=getattr(self,"capture_link",None):link.detach()
        self.path,self.image,self.marks = target,image,marks
        self.revision = self.serial = self.saved = 0
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.resume_selection()
        self.canvas.display(image,marks,True)
        self.start_animation()
        self.status()

    def save(self,as_new=False,project=False):
        path = self.path
        auto_name=not path and not (as_new or project)
        new_target=as_new or self.animated_source or not path or path.suffix.lower() not in {".png",".jpg",".jpeg",".webp",".tiff",".tif",".bmp",".pcx",".tga",PROJECT}
        if new_target:
            # Start a new document in the workspace's chosen capture directory.
            if self.session:
                folder=Path(QSettings().value("files/directory","") or self.app.directory())
            else:
                host=self.app.host
                idx=host.index_of(self)
                fallback=self.app.directory() if auto_name else (path.parent if path else host.directory(idx))
                folder=Path(host.settings.value("files/directory","") or host.settings.value(f"workspace/{idx}/folder","") or fallback)
        if new_target and not auto_name:
            # Keep the seconds in a dotted timestamp when replacing the image extension with a project extension.
            name = path.name if path else self.suggested_name or next(capture_names())
            default = (folder/name).with_suffix(PROJECT if project else ".png")
            filters = [f"{k} (*.{ext})" for k,ext in FORMATS.items()]
            chosen,fmt = QFileDialog.getSaveFileName(self.session or getattr(self,"compact_window",None) or self,tr("保存图片"),str(default),";;".join(filters),filters[-1] if project else filters[0])
            if not chosen:
                return False
            path = Path(chosen)
            if not path.suffix:
                path = path.with_suffix("."+FORMATS[fmt.split(" (")[0]])
        try:
            if auto_name:
                path=save_timestamped_png(folder,self.image,self.marks,self.suggested_name)
            else:
                save_file(path,self.image,self.marks)
        except Exception as ex:
            QMessageBox.warning(self.session or self,tr("保存失败"),str(ex))
            return False
        self.path,self.saved = path,self.revision
        self.stop_animation()
        self.animated_source = False
        if self.session is None:
            self.files = siblings(path)
            self.app.host.remember(self)
        self.size_key=None
        self.status()
        return True

    def transform(self,matrix):
        self.change(self.rendered().transformed(matrix,Qt.TransformationMode.SmoothTransformation),[])

    def invert(self):
        image = self.rendered().copy()
        image.invertPixels()
        self.change(image,[])

    def resize_image(self):
        w,ok = QInputDialog.getInt(self,tr("等比缩放"),"新宽度（像素）",self.image.width(),1,32000)
        if ok and w*self.image.height()*w/self.image.width()<=64_000_000:
            self.change(self.rendered().scaledToWidth(w,Qt.TransformationMode.SmoothTransformation),[])
        elif ok:
            QMessageBox.warning(self,tr("图片过大"),"目标尺寸超过 6400 万像素")

    def apply_area(self,kind,box):
        if kind=="crop":
            if not self.image.rect().contains(box) and box.width()*box.height()>max(64_000_000,self.image.width()*self.image.height()):
                self.statusBar().showMessage("画布过大，请缩小扩展范围。",4000)
                return
            self.change(*crop_document(self.image,self.marks,box))
        else:
            image = self.rendered()
            out = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
            tile = image.copy(box).scaled(max(1,box.width()//12),max(1,box.height()//12))
            with QPainter(out) as p:
                p.drawImage(box,tile)
            self.change(out,[])
        self.resume_selection()

    def watermark(self):
        path,_ = QFileDialog.getOpenFileName(self,tr("选择水印图片"),"",display_filter(OPEN_FILTER))
        if not path:
            return
        try:
            mark = flatten(*load_file(Path(path)))
            w = max(1,self.image.width()//4)
            mark = mark.scaledToWidth(min(mark.width(),w),Qt.TransformationMode.SmoothTransformation)
            out = self.rendered().convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
            with QPainter(out) as p:
                p.setOpacity(.65)
                p.drawImage(max(0,out.width()-mark.width()-10),max(0,out.height()-mark.height()-10),mark)
            self.change(out,[])
        except Exception as ex:
            QMessageBox.warning(self,"添加水印失败",str(ex))

    def choose_color(self):
        col = QColorDialog.getColor(QColor(self.canvas.color),self)
        if col.isValid():
            self.canvas.color = col.name()

    def choose_width(self):
        from fastcapture.editor.edit_dialogs import number
        v=self.commands.parameters("线宽",[number("width","像素",self.canvas.width_px,1,40)])
        if v:
            self.canvas.width_px=v["width"]

    def print_image(self):
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        if PrintDialog(printer,self).exec():
            try:
                # Print uses the same shaped cutout as clipboard and selection export.
                from fastcapture.editor.selection import extract
                paint_pages(printer,[extract(self.rendered(),self.canvas.mask)])
            except OSError as ex:
                QMessageBox.warning(self,tr("打印失败"),str(ex))

    def pdf(self):
        path,_ = QFileDialog.getSaveFileName(self,tr("导出 PDF"),QSettings().value("files/directory",""),"PDF (*.pdf)")
        if path:
            self.app.pdf(path,[self.rendered()])

    def show_folder(self):
        if self.path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.path.parent)))

    def ocr(self):
        OcrDialog(self.rendered(),self).exec()

    def smart_edit(self):
        from fastcapture.integrations.smart_edit import ImageEditDialog
        dialog=ImageEditDialog(self.rendered(),self)
        if dialog.exec() and dialog.result_image is not None:
            self.app.edit(dialog.result_image)
        dialog.deleteLater()

    def dragEnterEvent(self,event):
        if self.app.drop_paths(event.mimeData()):
            event.acceptProposedAction()

    def dropEvent(self,event):
        paths = self.app.drop_paths(event.mimeData())
        if paths:
            event.acceptProposedAction()
            for path in paths:
                self.app.open_path(path)

    def closeEvent(self,e):
        if self.confirm_leave():
            self.app.editor_closed(self)
            e.accept()
        else:
            e.ignore()

