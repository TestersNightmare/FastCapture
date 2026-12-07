"""Editor parameter controls and the clone-stamp editing surface."""
from fastcapture.ui.i18n import ChoiceCombo, DisplayMenu, tr
from fastcapture.ui.tool_buttons import compact_dialog,confirm_buttons
from fastcapture.ui.option_widgets import Choices,glyph,symbol
from PySide6.QtCore import Qt, QTimer, QPointF, QRectF, QSignalBlocker, Signal, QEvent
from PySide6.QtGui import QColor,QFont,QImage,QPainter,QPixmap,QRadialGradient
from PySide6.QtWidgets import (QCheckBox,QColorDialog,QComboBox,QDialog,QDialogButtonBox,QFileDialog,
    QFontComboBox,QFormLayout,QFrame,QGraphicsScene,QGraphicsView,QHBoxLayout,QLabel,QLineEdit,
    QMessageBox,QPushButton,QScrollArea,QSlider,QSpinBox,QVBoxLayout,QWidget,QGridLayout,QGroupBox,QRadioButton,QButtonGroup,QMenu)
from fastcapture.editor.selection import ARGB

def number(key,label,value,low,high):
    return key,label,"number",(value,low,high)


class RotationPreview(QWidget):
    """A transient rotation surface belonging to the visible browser viewport."""
    def __init__(self,editor):
        self.view=editor.overview if getattr(editor,"spread",1)>1 else editor.canvas
        super().__init__(self.view.viewport())
        self.editor=editor
        self.movie=editor.movie
        self.playing=self.movie is not None and self.movie.state()==self.movie.MovieState.Running
        if self.playing:
            self.movie.setPaused(True)
        self.image=editor.rendered()
        self.source=self.document_key()
        self.last=None
        self.drag_angle=0.
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.OpenHandCursor)
        self.setGeometry(self.parentWidget().rect())
        self.parentWidget().installEventFilter(self)
        saved=Parameters.preset("任意角度旋转")
        self.strip=QFrame(self)
        self.strip.setAutoFillBackground(True)
        self.strip.setCursor(Qt.ArrowCursor)
        row=QHBoxLayout(self.strip)
        row.setContentsMargins(4,1,4,1)
        row.setSpacing(3)
        self.angle=QSpinBox()
        self.angle.setRange(-360,360)
        self.angle.setSuffix("°")
        self.angle.setAccessibleName(tr("旋转角度"))
        self.bg=QLineEdit(saved.get("bg","#00000000"))
        self.bg.setMaxLength(9)
        self.bg.setFixedWidth(self.fontMetrics().horizontalAdvance("#FFFFFFFF")+14)
        self.bg.setToolTip(tr("背景色 · #AARRGGBB 或 #RRGGBB"))
        self.bg.setAccessibleName(tr("背景色"))
        self.crop=QCheckBox("裁去空角")
        self.grid=QCheckBox("九宫格")
        # Cropping is an explicit choice for each browser rotation.
        self.crop.setChecked(False)
        self.grid.setChecked(bool(saved.get("grid",True)))
        self.ok=QPushButton("确定")
        cancel=QPushButton("取消")
        for widget in (QLabel(tr("旋转")),self.angle,QLabel(tr("背景")),self.bg,self.crop,self.grid,self.ok,cancel):
            row.addWidget(widget)
        self.strip.adjustSize()
        self.angle.valueChanged.connect(self.update)
        self.crop.toggled.connect(self.update)
        self.grid.toggled.connect(self.update)
        self.bg.textChanged.connect(self.update_color)
        self.update_color()
        self.ok.clicked.connect(self.apply)
        cancel.clicked.connect(self.dismiss)
        self.installEventFilter(self)
        for widget in self.strip.findChildren(QWidget):
            widget.installEventFilter(self)

    def document_key(self):
        ed=self.editor
        return (ed.image.cacheKey(),ed.revision,getattr(ed,"page_index",None),getattr(ed,"spread",1))

    def update_color(self,*_):
        self.ok.setEnabled(QColor(self.bg.text()).isValid())
        self.update()

    def eventFilter(self,obj,event):
        if obj is self.parentWidget():
            if event.type()==QEvent.Resize:
                self.setGeometry(obj.rect())
            elif event.type()==QEvent.Hide:
                self.dismiss()
        if event.type() in (QEvent.ShortcutOverride,QEvent.KeyPress) and event.key() in (Qt.Key_Escape,Qt.Key_Return,Qt.Key_Enter):
            event.accept()
            if event.type()==QEvent.KeyPress:
                self.dismiss() if event.key()==Qt.Key_Escape else self.apply()
            return True
        return super().eventFilter(obj,event)

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Escape:
            self.dismiss()
        elif event.key() in (Qt.Key_Enter,Qt.Key_Return):
            self.apply()
        else:
            super().keyPressEvent(event)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,"strip"):
            self.strip.move(max(0,(self.width()-self.strip.width())//2),0)

    def image_center(self):
        if self.view is self.editor.canvas and not self.view.fit_mode:
            return QPointF(self.view.mapFromScene(self.view.sceneRect().center()))
        return QPointF(self.width()/2,(self.height()+self.strip.height())/2)

    def paintEvent(self,event):
        from fastcapture.editor.canvas import paint_rotation_guides
        from fastcapture.editor.image_effects import rotation_size
        # Transform the original once on screen; allocate full-resolution output only on Apply.
        angle=self.angle.value()
        w,h=rotation_size(self.image,angle,self.crop.isChecked())
        center=self.image_center()
        if self.view is self.editor.canvas and not self.view.fit_mode:
            scale=self.view.transform().m11()
        else:
            scale=min(1,max(1,self.width()-4)/w,max(1,self.height()-self.strip.height()-4)/h)
        frame=QRectF(0,0,w*scale,h*scale)
        frame.moveCenter(center)
        with QPainter(self) as p:
            p.fillRect(self.rect(),self.palette().window())
            p.save()
            p.setClipRect(frame)
            color=QColor(self.bg.text())
            if color.isValid():
                p.fillRect(frame,color)
            p.translate(center)
            p.scale(scale,scale)
            p.rotate(angle)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(QPointF(-self.image.width()/2,-self.image.height()/2),self.image)
            p.restore()
            if self.grid.isChecked():
                paint_rotation_guides(p,frame)

    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton:
            self.setFocus()
            self.last=event.position()
            self.drag_angle=self.angle.value()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self,event):
        if self.last is not None:
            from fastcapture.editor.craft_canvas import rotation_delta
            self.drag_angle=(self.drag_angle+rotation_delta(self.image_center(),self.last,event.position())+180)%360-180
            self.last=event.position()
            self.angle.setValue(round(self.drag_angle))

    def mouseReleaseEvent(self,event):
        self.last=None
        self.setCursor(Qt.OpenHandCursor)

    def mouseDoubleClickEvent(self,event):
        if event.button()==Qt.LeftButton:
            self.angle.setValue(0)
            self.drag_angle=0.

    def apply(self):
        if not self.ok.isEnabled() or self.editor.rotation_preview is not self:
            return
        self.angle.interpretText()
        values=dict(angle=self.angle.value(),bg=self.bg.text(),crop=self.crop.isChecked(),grid=self.grid.isChecked())
        result=None
        if self.document_key()==self.source and (values["angle"]%360 or QColor(values["bg"]).alpha()):
            from fastcapture.editor.image_effects import rotate
            try:
                result=rotate(self.image,values["angle"],values["bg"],values["crop"])
            except (ValueError,MemoryError) as exc:
                self.editor.statusBar().showMessage(str(exc),4000)
                return
        Parameters.save_preset("任意角度旋转",values)
        self.dismiss()
        if result is not None:
            self.editor.change(result,[])

    def dismiss(self):
        if getattr(self.editor,"rotation_preview",None) is self:
            self.editor.rotation_preview=None
            self.parentWidget().removeEventFilter(self)
            self.hide()
            if self.playing and self.editor.movie is self.movie:
                self.movie.setPaused(False)
            self.deleteLater()


def choice(key,label,items,default=0):
    return key,label,"choice",(items,default)

def color(key,label,value):
    return key,label,"color",value

def slider_field(box,label):
    # Keep the spin box as the exact value used by previews, presets and keyboard entry.
    field=QWidget()
    row=QHBoxLayout(field)
    row.setContentsMargins(0,0,0,0)
    slider=QSlider(Qt.Orientation.Horizontal)
    slider.setAccessibleName(tr(label))
    slider.setRange(box.minimum(),box.maximum())
    slider.setValue(box.value())
    # Reserve the full numeric range so crossing a digit boundary never moves the slider.
    box.setKeyboardTracking(False)
    box.setFixedWidth(box.sizeHint().width())
    box.setAccessibleName(tr(label))
    slider.valueChanged.connect(box.setValue)
    box.valueChanged.connect(slider.setValue)
    row.addWidget(slider,1)
    row.addWidget(box)
    field.setFocusProxy(box)
    return field

class Parameters(QDialog):
    valuesChanged=Signal()

    def __init__(self,parent,title,fields):
        super().__init__(parent)
        self.setWindowTitle(tr(title))
        self.fields,self.controls = fields,{}
        outer = QVBoxLayout(self)
        self.setProperty("fcResizeGrip",True)
        # Lay out actual rows first; native scroll-area hints omit the custom caption and clip the last row.
        form_widget=QWidget()
        columns=QHBoxLayout(form_widget)
        columns.setContentsMargins(0,0,0,0)
        columns.setSpacing(14)
        form=QFormLayout()
        form.setVerticalSpacing(4)
        form.setHorizontalSpacing(8)
        columns.addLayout(form,1)
        for key,label,kind,data in fields:
            if kind=="number":
                value,low,high = data
                box = QSpinBox()
                box.setRange(low,high)
                box.setValue(value)
                box.valueChanged.connect(self.schedule)
            elif kind=="modes":
                field=QWidget()
                modes=QHBoxLayout(field)
                modes.setContentsMargins(0,0,0,0)
                box=QButtonGroup(field)
                for index,title_text in enumerate(data[0]):
                    button=QPushButton(title_text)
                    button.setIcon(symbol(glyph(title_text,"tools")))
                    button.setCheckable(True)
                    button.setAutoDefault(False)
                    button.setStyleSheet("QPushButton:checked {background:palette(highlight); color:palette(highlighted-text); border:1px solid palette(link); border-radius:0;}")
                    modes.addWidget(button)
                    box.addButton(button,index)
                # Size both choices for the longer caption, also when its checked style is active.
                buttons=box.buttons()
                width=max(button.sizeHint().width() for button in buttons)
                height=max(button.sizeHint().height() for button in buttons)
                for button in buttons: button.setFixedSize(width,height)
                modes.addStretch()
                box.button(data[1]).setChecked(True)
                box.idToggled.connect(lambda _,checked:self.schedule() if checked else None)
            elif kind=="choice":
                if len(data[0])<=3:
                    box=Choices(glyph(label,"tools"))
                    box.addItems(data[0])
                else:
                    box=ChoiceCombo()
                    for item in data[0]:
                        box.addItem(symbol(glyph(item,glyph(label,"tools"))),item)
                box.setCurrentIndex(data[1])
                box.currentIndexChanged.connect(self.schedule)
            elif kind=="bool":
                box = QCheckBox()
                box.setAccessibleName(tr(label))
                box.setChecked(data)
                box.toggled.connect(self.schedule)
            elif kind=="color":
                box = QPushButton(data)
                box.clicked.connect(lambda checked=False,b=box:self.pick_color(b))
            elif kind=="font":
                box = QFontComboBox()
                box.setCurrentFont(QFont(data))
                box.currentFontChanged.connect(self.schedule)
            elif kind=="file":
                box = QPushButton("选择图片…")
                box.setProperty("path","")
                box.clicked.connect(lambda checked=False,b=box:self.pick_file(b))
            else:
                box = QLineEdit(data)
                box.textChanged.connect(self.schedule)
            self.controls[key] = box
            # Large pixel dimensions and long time intervals need exact entry.
            if kind!="modes":
                field=slider_field(box,label) if kind=="number" and high-low<=4096 else box
            form.addRow(label,field)
        outer.addWidget(form_widget,1)
        buttons = confirm_buttons(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel|QDialogButtonBox.StandardButton.Reset)
        buttons.button(QDialogButtonBox.StandardButton.Reset).clicked.connect(self.reset)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        compact_dialog(outer,buttons)
        self.ensurePolished()
        available=(parent.screen() if parent is not None else self.screen()).availableGeometry().size()
        # Keep short panels as a single column; balance long forms if both columns fit the screen.
        if form.rowCount()>10 or self.sizeHint().height()>available.height():
            if 2*form.sizeHint().width()+columns.spacing()+20<=available.width():
                second=QFormLayout()
                second.setVerticalSpacing(form.verticalSpacing())
                second.setHorizontalSpacing(form.horizontalSpacing())
                columns.addLayout(second,1)
                split=(form.rowCount()+1)//2
                # Keep adjacent switches (such as the four image edges) together.
                while split>1 and fields[split-1][2]==fields[split][2]=="bool":
                    split-=1
                while form.rowCount()>split:
                    row=form.takeRow(split)
                    second.addRow(row.labelItem.widget(),row.fieldItem.widget())
        self.setMinimumWidth(min(285,available.width()))
        if self.sizeHint().height()>available.height() or self.sizeHint().width()>available.width():
            # Retain access on unusually small work areas without introducing a scrollbar on ordinary screens.
            outer.removeWidget(form_widget)
            scroller=QScrollArea()
            scroller.setWidgetResizable(True)
            scroller.setFrameShape(QFrame.NoFrame)
            scroller.setWidget(form_widget)
            outer.insertWidget(0,scroller,1)
            self.resize(form_widget.sizeHint().width()+40,available.height())
            self.resize(self.size().boundedTo(available))
        else:
            self.adjustSize()

    def schedule(self,*_):
        self.valuesChanged.emit()

    def pick_color(self,box):
        value = QColorDialog.getColor(QColor(box.text()),self,options=QColorDialog.ColorDialogOption.ShowAlphaChannel)
        if value.isValid():
            box.setText(value.name(QColor.NameFormat.HexArgb))
            self.schedule()

    def pick_file(self,box):
        path,_ = QFileDialog.getOpenFileName(self,tr("选择水印图片"))
        if path:
            box.setProperty("path",path)
            from pathlib import Path
            box.setText(Path(path).name)
            self.schedule()

    def values(self):
        v = {}
        for key,_,kind,_ in self.fields:
            b = self.controls[key]
            if kind=="number": v[key]=b.value()
            elif kind=="choice": v[key]=b.currentText()
            elif kind=="modes": v[key]=b.checkedButton().text()
            elif kind=="bool": v[key]=b.isChecked()
            elif kind=="font": v[key]=b.currentFont().family()
            elif kind=="file": v[key]=b.property("path")
            else: v[key]=b.text()
        return v

    @staticmethod
    def preset(title):
        import json
        from PySide6.QtCore import QSettings
        try:
            values=json.loads(QSettings().value("editor/effects/"+title,"{}"))
            return values if isinstance(values,dict) else {}
        except (ValueError,TypeError):
            return {}

    @staticmethod
    def save_preset(title,values):
        import json
        from PySide6.QtCore import QSettings
        QSettings().setValue("editor/effects/"+title,json.dumps(values,ensure_ascii=False))

    def restore_preset(self,title):
        from pathlib import Path
        saved=self.preset(title)
        for key,_,kind,_ in self.fields:
            if key not in saved: continue
            value=saved[key]
            b=self.controls[key]
            if kind=="number": b.setValue(value)
            elif kind=="choice": b.setCurrentText(value)
            elif kind=="modes":
                for button in b.buttons():
                    if button.text()==value: button.setChecked(True)
            elif kind=="bool": b.setChecked(value)
            elif kind=="font": b.setCurrentFont(QFont(value))
            elif kind=="file":
                if value and Path(value).is_file():
                    b.setProperty("path",value)
                    b.setText(Path(value).name)
            else: b.setText(value)
        self.schedule()

    def reset(self):
        for key,_,kind,data in self.fields:
            b=self.controls[key]
            if kind=="number": b.setValue(data[0])
            elif kind=="choice": b.setCurrentIndex(data[1])
            elif kind=="modes": b.button(data[1]).setChecked(True)
            elif kind=="bool": b.setChecked(data)
            elif kind=="font": b.setCurrentFont(QFont(data))
            elif kind=="file":
                b.setProperty("path","")
                b.setText("选择图片…")
            else: b.setText(data)
        self.schedule()

class StatusParameters(Parameters):
    """Reuse effect values, presets and the canvas preview transaction in the shared options row."""
    def __init__(self,bench,title,fields):
        from fastcapture.ui.option_widgets import NumericWidth,PARAMETER_CELL,parameter_choices,parameter_toggle
        QDialog.__init__(self,bench.options)
        self.setWindowFlags(Qt.Widget)
        self.setWindowTitle(tr(title))
        self.bench=bench
        self.controls={}
        self.fields=[]
        self.sizes=[]
        row=QHBoxLayout(self)
        row.setContentsMargins(0,0,0,0)
        row.setSpacing(0)
        from fastcapture.editor.parameter_bar import ParameterBar
        self.parameters=ParameterBar()
        self.parameters.setAccessibleName(tr(title+"参数"))
        heading=QLabel(tr(title.split(" · ")[0]))
        heading.setToolTip(tr(title))
        heading.setMargin(3)
        row.addWidget(heading)
        row.addWidget(self.parameters,1)
        # Group fields by the part of this effect they control; preview and history use the original keys.
        sections={}
        if title=="调整颜色":
            sections={"色调":("brightness","contrast","gamma","hue","saturation"),"色彩通道":("red","green","blue")}
        elif any(key=="file" for key,*_ in fields):
            sections={"边框":("border","border_color","tear","fade","top","right","bottom","left","background"),
                      "阴影":("depth","soft","darkness"),"水印":("file","position","size","opacity")}
        elif any(key=="font" for key,*_ in fields):
            sections={"文字":("text","font","size","bold","color"),"布局":("margin","position","align","shadow","background","border","border_color")}
        elif title=="聚光灯":
            sections={"背景":("darkness","gray","blur"),"边缘":("feather",)}
        for key,label,kind,data in fields:
            if kind=="modes":kind="choice"
            self.fields.append((key,label,kind,data))
            if kind=="number":
                box=QSpinBox()
                box.setRange(data[1],data[2])
                box.setValue(data[0])
                box.setKeyboardTracking(False)
                self.sizes.append(NumericWidth(box))
                box.valueChanged.connect(self.schedule)
            elif kind=="bool":
                box=parameter_toggle(label,{"top":"edge_top","bottom":"edge_bottom","left":"edge_left","right":"edge_right","gray":"grayscale"}.get(key,"mask"))
                box.setChecked(data)
                box.toggled.connect(self.schedule)
            elif kind=="choice":
                box=parameter_choices(label,"anchor" if key=="position" and len(data[0])==9 else key,data[0])
                box.setCurrentIndex(data[1])
                box.currentIndexChanged.connect(self.schedule)
            elif kind=="color":
                box=QPushButton(data)
                box.clicked.connect(lambda checked=False,b=box:self.pick_color(b))
            elif kind=="file":
                box=QPushButton("选择图片…")
                box.clicked.connect(lambda checked=False,b=box:self.pick_file(b))
                box.setProperty("path","")
            elif kind=="font":
                box=QFontComboBox()
                box.setCurrentFont(QFont(data))
                box.currentFontChanged.connect(self.schedule)
            else:
                box=QLineEdit(data)
                box.textChanged.connect(self.schedule)
            self.controls[key]=box
            box.setAccessibleName(tr(label))
            box.setToolTip(tr(label))
            section=next((name for name,keys in sections.items() if key in keys),"调整")
            if kind in ("number","color","file","font","text"):
                self.parameters.add_field(section,QLabel(label),box)
            else:self.parameters.add_field(section,box)
        self.parameters.refresh(title)
        for title,callback in (("重置",self.reset),("取消",self.reject),("应用",self.accept)):
            btn=QPushButton(title)
            btn.setAutoDefault(False)
            btn.setObjectName("fcParameterAction")
            btn.setFixedHeight(PARAMETER_CELL)
            btn.clicked.connect(callback)
            row.addWidget(btn)

    def exec(self):
        from PySide6.QtCore import QEventLoop
        b=self.bench
        footer=b.win.confirm if b.win.stack.currentWidget() is b.win.editor else b.ink.footer
        # Keep preview parameters in the shared options row without disabling that row's parent.
        stack=b.options
        previous,hidden=stack.currentWidget(),stack.isHidden()
        stack.addWidget(self)
        stack.setCurrentWidget(self)
        stack.show()
        controls=(b.rail,b.win.stack,b.tabs.parentWidget(),footer)
        enabled=[w.isEnabled() for w in controls]
        for widget in controls:widget.setEnabled(False)
        b.inline_effect=self
        self.loop=QEventLoop(self)
        try:
            self.setFocus()
            return self.loop.exec()
        finally:
            b.inline_effect=None
            # Apply/cancel completes the current document transaction before activating another shot.
            if b.pending_activation is not None:
                doc=b.pending_activation
                b.pending_activation=None
                QTimer.singleShot(0,b.win,lambda:b.focus_document(doc))
            for widget,state in zip(controls,enabled):widget.setEnabled(state)
            stack.setCurrentWidget(previous)
            stack.removeWidget(self)
            stack.setVisible(not hidden)
            self.hide()
            if b.pending_variant:
                family,index=b.pending_variant
                b.pending_variant=None
                source=b.documents[b.tab_index]
                def switch_variant():
                    # A queued capture may already have moved focus to another document.
                    if b.documents[b.tab_index] is not source:return
                    b.group=family
                    b.sync()
                    b.activate_variant(index)
                QTimer.singleShot(0,b.win,switch_variant)

    def accept(self):
        if hasattr(self,"loop"):self.loop.exit(1)

    def reject(self):
        if hasattr(self,"loop"):self.loop.exit(0)


class ResizeDialog(QDialog):
    valuesChanged=Signal()
    def __init__(self,original,parent):
        super().__init__(parent)
        self.original=original
        self.setWindowTitle(tr("调整大小"))
        outer=QVBoxLayout(self)
        compact_dialog(outer)
        self.setMinimumWidth(436)
        summary=QGroupBox()
        summary_row=QGridLayout(summary)
        summary_row.setContentsMargins(6,5,6,5)
        summary_row.setVerticalSpacing(3)
        summary_row.setHorizontalSpacing(15)
        summary_row.setColumnStretch(0,1)
        summary_row.setColumnStretch(4,1)
        self.size_readouts=[]
        for row,caption in enumerate(("原始尺寸：","新的尺寸：")):
            size,mp=QLabel(),QLabel()
            summary_row.addWidget(QLabel(caption),row,1)
            summary_row.addWidget(size,row,2,Qt.AlignmentFlag.AlignCenter)
            summary_row.addWidget(mp,row,3,Qt.AlignmentFlag.AlignCenter)
            self.size_readouts.append((size,mp))
        outer.addWidget(summary)
        self.units=QButtonGroup(self)
        self.boxes=[]
        self.unit_widgets=[]
        self.lock=QCheckBox("保持宽高比例")
        self.smooth=QCheckBox("消除锯齿")
        self.lock.setChecked(True)
        self.smooth.setChecked(True)
        for i,label in enumerate(("像素","百分比")):
            group=QGroupBox()
            grid=QGridLayout(group)
            grid.setContentsMargins(10,12,10,10)
            grid.setVerticalSpacing(9)
            grid.setHorizontalSpacing(4)
            grid.setColumnMinimumWidth(0,85)
            grid.setColumnMinimumWidth(3,22)
            grid.setColumnMinimumWidth(6,20)
            grid.setColumnStretch(0,1)
            mode=QRadioButton(label)
            self.units.addButton(mode,i)
            grid.addWidget(mode,0,0)
            pair=[]
            members=[]
            for axis,(caption,value) in enumerate((("宽度",original.width()),("高度",original.height()))):
                box=QSpinBox()
                box.setRange(1,64000)
                box.setFixedWidth(max(63,box.fontMetrics().horizontalAdvance("64000")+29))
                box.setValue(100 if i else value)
                box.setKeyboardTracking(False)
                box.setAccessibleName(tr(label+caption))
                col=1+3*axis
                desc=QLabel(caption+"：")
                grid.addWidget(desc,0,col)
                grid.addWidget(box,0,col+1)
                suffix=QLabel("%" if i else ("×" if axis==0 else ""))
                grid.addWidget(suffix,0,col+2,Qt.AlignmentFlag.AlignCenter)
                box.valueChanged.connect(lambda _,a=axis:self.sync(a))
                pair.append(box)
                members.extend((box,desc,suffix))
            self.boxes.append(pair)
            more=QPushButton("…")
            more.setFixedWidth(24)
            more.setAccessibleName(tr("常用百分比" if i else "常用像素宽度"))
            menu=DisplayMenu(more)
            for value in ((10,25,50,75,100,125,150,200,300,400) if i else (640,800,1024,1280,1920,2560)):
                menu.addAction(str(value)+("%" if i else " px"),lambda n=value,pct=bool(i):self.preset(n,pct))
            more.setMenu(menu)
            more.setStyleSheet("QPushButton::menu-indicator {image:none; width:0;}")
            grid.addWidget(more,0,7)
            members.append(more)
            self.unit_widgets.append(members)
            if i:
                quick=QHBoxLayout()
                quick.setSpacing(9)
                quick.addStretch()
                for pct in (25,50,75,200):
                    button=QPushButton(str(pct)+"%")
                    button.setAutoDefault(False)
                    button.setCursor(Qt.CursorShape.PointingHandCursor)
                    button.setStyleSheet("QPushButton {border:0; padding:0; text-decoration:underline;} QPushButton:focus {border:1px dotted palette(mid);}")
                    button.clicked.connect(lambda _,n=pct:self.preset(n,True))
                    quick.addWidget(button)
                grid.addLayout(quick,1,0,1,8)
            outer.addWidget(group)
        options=QHBoxLayout()
        options.setSpacing(6)
        options.addWidget(self.lock)
        options.addWidget(self.smooth)
        options.addStretch()
        self.buttons=confirm_buttons(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        for role,title in ((QDialogButtonBox.Ok,"确定"),(QDialogButtonBox.Cancel,"取消")):
            button=self.buttons.button(role)
            button.setText(title)
            button.setMinimumWidth(72)
        self.buttons.button(QDialogButtonBox.Ok).setDefault(True)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        options.addWidget(self.buttons)
        outer.addLayout(options)
        self.setStyleSheet("QGroupBox {border:1px solid palette(mid); border-radius:0; margin:0;}")
        self.units.button(0).setChecked(True)
        self.units.idToggled.connect(lambda _,checked:self.sync() if checked else None)
        self.smooth.toggled.connect(lambda _:self.valuesChanged.emit())
        self.lock.toggled.connect(lambda _:self.sync())
        self.sync()
        self.boxes[0][0].setFocus()
        self.boxes[0][0].selectAll()

    def preset(self,value,percent):
        self.units.button(int(percent)).setChecked(True)
        boxes=self.boxes[int(percent)]
        boxes[0].setValue(value)
        if percent: boxes[1].setValue(value)
        self.sync()

    def sync(self,axis=0):
        # Derive both readouts from the source dimensions to avoid cumulative rounding.
        mode=self.units.checkedId()
        active=self.boxes[mode]
        original=(self.original.width(),self.original.height())
        if self.lock.isChecked():
            scale=1 if mode else original[1-axis]/original[axis]
            with QSignalBlocker(active[1-axis]):
                active[1-axis].setValue(max(1,round(active[axis].value()*scale)))
        for i,target in enumerate(self.boxes[1-mode]):
            value=active[i].value()
            converted=value*original[i]/100 if mode else value*100/original[i]
            with QSignalBlocker(target):
                target.setValue(max(1,round(converted)))
        for index,members in enumerate(self.unit_widgets):
            for widget in members:
                widget.setEnabled(index==mode)
        w,h=self.dimensions()
        for (size,mp),(width,height) in zip(self.size_readouts,(original,(w,h))):
            size.setText(f"{width} × {height}")
            mp.setText(f"{width*height/1e6:.2f} MP")
        ok=self.buttons.button(QDialogButtonBox.Ok)
        ok.setEnabled(w*h<=64_000_000)
        ok.setToolTip(tr("" if ok.isEnabled() else "目标尺寸超过 6400 万像素"))
        self.valuesChanged.emit()

    def values(self):
        w,h=self.dimensions()
        return {"width":w,"height":h,"smooth":self.smooth.isChecked()}

    def dimensions(self):
        if self.units.checkedId()==0:
            return tuple(box.value() for box in self.boxes[0])
        return tuple(max(1,round(n*box.value()/100)) for n,box in zip((self.original.width(),self.original.height()),self.boxes[1]))

class CloneView(QGraphicsView):
    def __init__(self,image,panel):
        super().__init__()
        self.panel = panel
        self.setScene(QGraphicsScene(self))
        self.image = image.convertToFormat(ARGB)
        self.item = self.scene().addPixmap(QPixmap.fromImage(self.image))
        self.external = None
        self.source = self.offset = self.last = None
        self.before = self.snapshot = None
        self.undo,self.redo = [],[]
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.fitInView(self.item,Qt.AspectRatioMode.KeepAspectRatio)

    def history(self,redo):
        stack,target = (self.redo,self.undo) if redo else (self.undo,self.redo)
        if stack:
            target.append(self.image)
            self.image = stack.pop()
            self.item.setPixmap(QPixmap.fromImage(self.image))

    def mousePressEvent(self,event):
        if event.button()!=Qt.MouseButton.LeftButton:
            return super().mousePressEvent(event)
        pt = self.mapToScene(event.position().toPoint())
        if not self.sceneRect().contains(pt):
            return
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.source,self.offset = pt,None
            self.panel.note.setText("已取样。拖动目标区域以仿制。")
            return
        if self.source is None:
            return
        if self.offset is None:
            self.offset = self.source-pt
        self.before = QImage(self.image)
        self.snapshot = self.external if self.external is not None else self.before
        self.last = pt
        self.dab(pt)
        self.item.setPixmap(QPixmap.fromImage(self.image))

    def dab(self,pt):
        size = self.panel.size_box.value()
        radius = size/2
        patch = QImage(size,size,ARGB)
        patch.fill(Qt.GlobalColor.transparent)
        with QPainter(patch) as p:
            sample = pt+self.offset
            p.drawImage(QRectF(0,0,size,size),self.snapshot,QRectF(sample.x()-radius,sample.y()-radius,size,size))
            g = QRadialGradient(radius,radius,radius)
            g.setColorAt(0,Qt.GlobalColor.white)
            g.setColorAt(min(.999,self.panel.hardness.value()/100),Qt.GlobalColor.white)
            g.setColorAt(1,Qt.GlobalColor.transparent)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
            p.fillRect(patch.rect(),g)
        with QPainter(self.image) as p:
            p.drawImage(QPointF(pt.x()-radius,pt.y()-radius),patch)

    def mouseMoveEvent(self,event):
        if self.last is None:
            return super().mouseMoveEvent(event)
        pt = self.mapToScene(event.position().toPoint())
        delta = pt-self.last
        steps = max(1,int(delta.manhattanLength()/max(1,self.panel.size_box.value()/5)))
        for i in range(1,steps+1):
            self.dab(self.last+delta*(i/steps))
        self.last = pt
        self.item.setPixmap(QPixmap.fromImage(self.image))

    def mouseReleaseEvent(self,event):
        if self.last is not None:
            self.mouseMoveEvent(event)
            self.undo = (self.undo+[self.before])[-24:]
            self.redo.clear()
            self.last = self.before = self.snapshot = None
        else:
            super().mouseReleaseEvent(event)

class CloneDialog(QDialog):
    def __init__(self,image,parent):
        super().__init__(parent)
        self.setWindowTitle(tr("仿制图章"))
        self.resize(850,620)
        layout = QVBoxLayout(self)
        self.note = QLabel("Ctrl＋单击取样，再在目标区域拖动。")
        layout.addWidget(self.note)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.size_box,self.hardness = QSpinBox(),QSpinBox()
        for label,box,low,high,val in [("笔刷直径",self.size_box,1,500,32),("硬度 %",self.hardness,0,100,80)]:
            row.addWidget(QLabel(label))
            box.setRange(low,high)
            box.setValue(val)
            row.addWidget(slider_field(box,label))
        self.view = CloneView(image,self)
        for title,fn in [("外部取样图…",self.external),("撤销",lambda:self.view.history(False)),("重做",lambda:self.view.history(True))]:
            button=QPushButton(title)
            button.clicked.connect(fn)
            row.addWidget(button)
        layout.addWidget(self.view,1)
        buttons=confirm_buttons(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        compact_dialog(layout,buttons)

    def external(self):
        from fastcapture.documents.document import load_file,flatten
        from pathlib import Path
        name,_=QFileDialog.getOpenFileName(self,"选择仿制源图")
        if name:
            try:
                source=flatten(*load_file(Path(name)))
            except Exception as ex:
                QMessageBox.warning(self,tr("打开失败"),str(ex))
                return
            chooser=QDialog(self)
            chooser.setWindowTitle("单击源图选择取样点")
            layout=QVBoxLayout(chooser)
            scene=QGraphicsScene(chooser)
            view=QGraphicsView(scene)
            item=scene.addPixmap(QPixmap.fromImage(source))
            layout.addWidget(view)
            chooser.resize(650,480)
            def pick(event):
                pt=view.mapToScene(event.position().toPoint())
                if item.contains(pt):
                    self.view.external,self.view.source,self.view.offset=source,pt,None
                    chooser.accept()
            view.mousePressEvent=pick
            QTimer.singleShot(0,lambda:view.fitInView(item,Qt.AspectRatioMode.KeepAspectRatio))
            chooser.exec()
