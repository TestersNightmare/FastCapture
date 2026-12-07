"""Single-row parameter groups shared by annotation, PhotoCraft and image adjustments."""
from fastcapture.ui.i18n import ChoiceCombo, tr
from PySide6.QtCore import Qt, QSize, QSignalBlocker
from PySide6.QtWidgets import QWidget, QHBoxLayout, QToolButton, QComboBox, QSizePolicy, QLabel, QAbstractButton, QAbstractSpinBox, QLineEdit
from fastcapture.ui.option_widgets import IconChoices, PARAMETER_CELL


def grid_width(width):
    return max(1,(width+PARAMETER_CELL-1)//PARAMETER_CELL)*PARAMETER_CELL


class ParameterCell(QWidget):
    """Keep the shared trailing line inside the last control’s hit area."""
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.divider.setGeometry(self.width()-1,0,1,self.height())
        self.divider.raise_()


class ParameterBar(QWidget):
    """Keep bound editors alive. Narrow rows page between whole fields, never through a field."""
    def __init__(self, parent=None):
        super().__init__(parent)
        from fastcapture.ui.ui_theme import PARAMETER_STYLE
        self.setObjectName("fcParameterBar")
        self.setStyleSheet(PARAMETER_STYLE)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.setFixedHeight(PARAMETER_CELL)
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(0)
        self.selector = ChoiceCombo()
        self.selector.setObjectName("fcParameterSelector")
        self.selector.setAccessibleName(tr("参数分组"))
        self.selector.setToolTip(tr("选择参数分组"))
        self.selector.setFixedHeight(PARAMETER_CELL)
        self.row.addWidget(self.selector)
        self.selector.activated.connect(self.select_page)
        self.tabs = QWidget()
        self.tabs.setObjectName("fcParameterTabs")
        self.tab_row = QHBoxLayout(self.tabs)
        self.tab_row.setContentsMargins(0, 0, 0, 0)
        self.tab_row.setSpacing(0)
        self.row.addWidget(self.tabs)
        self.row.addStretch()
        self.fields = {}
        self.by_tool = {}
        self.arrangement = None
        self.omit = set()
        self.buttons = {}
        self.pages = []
        self.current = None
        self.context = None

    def minimumSizeHint(self):
        return QSize(0, PARAMETER_CELL)

    def add_field(self, group, *widgets):
        """An optional caption and its editor form a single unit for keyboard and paging."""
        cell = ParameterCell(self)
        cell.setObjectName("fcParameterCell")
        cell.captions=[]
        line = QHBoxLayout(cell)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(0)
        for widget in widgets:
            hidden = widget.isHidden() and widget.testAttribute(Qt.WA_WState_ExplicitShowHide)
            line.addWidget(widget)
            widget.setVisible(not hidden)
            for control in [widget, *widget.findChildren(QWidget)]:
                if isinstance(control,QLabel):
                    control.setAlignment(Qt.AlignCenter)
                    cell.captions.append(control)
                if isinstance(control,QAbstractSpinBox):
                    control.setProperty("fcParameterNumber",True)
                inner=control.layout()
                if isinstance(inner,QHBoxLayout) and not isinstance(control,QAbstractSpinBox):
                    # Labels, choice buttons and value boxes meet on the same grid line.
                    inner.setSpacing(0)
                    inner.setContentsMargins(0,0,0,0)
                    inner.setAlignment(Qt.Alignment())
                if isinstance(control,IconChoices):
                    control.setSizePolicy(QSizePolicy.Fixed,QSizePolicy.Fixed)

                if isinstance(control, (QAbstractButton, QAbstractSpinBox, QComboBox, QLineEdit)):
                    if isinstance(control,QLineEdit) and isinstance(control.parentWidget(),(QComboBox,QAbstractSpinBox)):
                        continue
                    control.setFixedHeight(PARAMETER_CELL)
            if isinstance(widget, QLabel):
                widget.setBuddy(widgets[-1])
        cell.divider=QWidget(cell)
        cell.divider.setObjectName("fcParameterDivider")
        cell.divider.setAttribute(Qt.WA_TransparentForMouseEvents)
        cell.setFixedHeight(PARAMETER_CELL)
        self.row.insertWidget(self.row.count()-1, cell)
        self.fields.setdefault(group, []).append((cell, widgets[-1]))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.refresh(self.context)

    def select_page(self, index):
        if 0 <= index < len(self.pages):
            self.current = self.pages[index][0]
            self.refresh(self.context)

    def refresh(self, context=None):
        if context != self.context:
            self.context, self.current = context, None
        room = max(1, self.width())
        # Reserve the compact group picker before splitting; the normal row uses text tabs.
        kind=context[0] if isinstance(context,tuple) else context
        arrangement=self.by_tool.get(kind,self.fields)
        if arrangement is not self.arrangement:
            # Reorder the original editors only when the tool changes its parameter layout.
            self.arrangement=arrangement
            for fields in self.fields.values():
                for cell,_ in fields:cell.hide()
            for fields in arrangement.values():
                for cell,_ in fields:
                    self.row.removeWidget(cell)
                    self.row.insertWidget(self.row.count()-1,cell)
        # Fit the actual group names and a possible page number, leaving room for compound fields.
        picker_width=grid_width(max((self.fontMetrics().horizontalAdvance(name+" 9") for name in arrangement),default=0)+18)
        limit=max(PARAMETER_CELL,room-picker_width)
        pages=[]
        for name, fields in arrangement.items():
            chunks, chunk, used = [], [], 0
            for cell, editor in fields:
                if editor.isHidden() or editor in self.omit:
                    cell.hide()
                    continue
                for choices in ([editor] if isinstance(editor, IconChoices) else cell.findChildren(IconChoices)):
                    choices.fit_choices(limit-12)
                for label in cell.captions:
                    if not label.isHidden():
                        # Measure the original caption so every language uses the same parameter grid.
                        source = label.text()
                        if source != label.property("fcShownCaption"):
                            label.setProperty("fcSourceCaption",source)
                        source = label.property("fcSourceCaption")
                        width = grid_width(label.fontMetrics().horizontalAdvance(source)+2)
                        translated = tr(source)
                        shown = label.fontMetrics().elidedText(translated,Qt.ElideRight,width-2)
                        label.setProperty("fcShownCaption",shown)
                        if label.text()!=shown: label.setText(shown)
                        if translated!=source: label.setToolTip(tr(translated))
                        label.setFixedWidth(width)
                        label.setFixedHeight(PARAMETER_CELL)
                cell.layout().activate()
                width = grid_width(cell.layout().sizeHint().width())
                cell.setFixedWidth(width)
                if chunk and used+width > limit:
                    chunks.append((chunk, used))
                    chunk, used = [], 0
                chunk.append(cell)
                used += width
            if chunk:
                chunks.append((chunk, used))
            for n, (cells, width) in enumerate(chunks):
                key = (name, n)
                caption = name if len(chunks)==1 else f"{name} {n+1}"
                pages.append((key, caption, cells, width))
        self.pages = pages
        keys = [p[0] for p in pages]
        if self.current not in keys:
            self.current = next((k for k in keys if self.current and k[0]==self.current[0]), keys[0] if keys else None)
        index = keys.index(self.current) if self.current else -1
        captions = tuple(p[1] for p in pages)
        if getattr(self, "_captions", None) != captions:
            self._captions = captions
            with QSignalBlocker(self.selector):
                self.selector.clear()
                self.selector.addItems(captions)
        tabs_width = sum(grid_width(self.fontMetrics().horizontalAdvance(s)+6) for s in captions)
        use_tabs = len(pages)>1 and tabs_width+max(p[3] for p in pages)<=room
        self.selector.setFixedWidth(picker_width)
        self.selector.setVisible(len(pages)>1 and not use_tabs)
        self.selector.setCurrentIndex(index)
        self.tabs.setVisible(use_tabs)
        for n, (key, caption, cells, _) in enumerate(pages):
            if use_tabs:
                if n not in self.buttons:
                    button = QToolButton()
                    button.setFixedHeight(PARAMETER_CELL)
                    button.setCheckable(True)
                    button.clicked.connect(lambda checked=False, i=n:self.select_page(i))
                    self.tab_row.addWidget(button)
                    self.buttons[n] = button
                button = self.buttons[n]
                button.setText(caption)
                button.setAccessibleName(tr(caption+"参数"))
                button.setFixedWidth(grid_width(self.fontMetrics().horizontalAdvance(caption)+6))
                button.setChecked(n==index)
                button.show()
            for cell in cells:
                cell.setVisible(n==index)
        for n, button in self.buttons.items():
            if n>=len(pages):
                button.hide()



def annotation_parameters(d, presets):
    """Lay out the existing bound controls by what they edit, including selected objects."""
    bar = ParameterBar()
    d.parameter_bar = bar
    d.parameter_presets = presets
    def field(group, widget):
        label = d.prop_labels.get(widget)
        bar.add_field(group, *((label, widget) if label is not None else (widget,)))

    for widget in (d.stroke_button, d.stroke_width, d.radius, d.detail, d.elbow_direction):
        field("常用", widget)
    for widget in d.format_buttons.values():
        field("常用", widget)
    field("常用", d.letter)
    bar.add_field("常用", d.opacity_label, d.opacity_field)
    for widget in (d.font_choice, d.font_size, *d.font_flags.values(), *d.align_buttons.values(), d.bend,
                   *d.text_colors.values()):
        field("文字", widget)
    for widget in (d.filled, d.fill_button):
        field("配色", widget)
    for widget in (d.tolerance, d.transparent_fill, d.reset_tolerance, d.expansion):
        field("常用", widget)
    field("常用", d.scheme_button)
    field("阴影", d.shadow)

    groups = {
        "常用": "badge_size head_length head_width shaft_width badge round_rect box_round area_shape strength region_mode select_shape expand_mode",
        "端点": "line_start line_end end_size",
        "线条": "dash_style outer_width outer_color smooth_path closed_path start_dot fade_in round_join bracket_shape",
        "配色": "border_color step_fill step_ink box_bg",
        "文字": "text_edge_width line_space text_top",
        "阴影": "shadow_x shadow_y softness darkness",
        "画布": "anchor expand_w expand_h",
        "边缘": "edge_first edge_border edge_color edge_depth edge_soft edge_dark edge_tear edge_fade edge_top edge_right edge_bottom edge_left",
        "样式": "brush_effect marker_tip highlight_border indent polygon_highlight erase_mode lens_percent lens_shine symbol symbol_size cursor click cursor_hl",
    }
    for name, keys in groups.items():
        for key in keys.split():
            field(name, d.extra_strip.controls[key][0])
    field("阴影", d.reset_shadow)
    order = ("常用","文字","线条","端点","配色","样式","阴影","画布","边缘")
    bar.fields = {name:bar.fields[name] for name in order if name in bar.fields}
    # A single size owner per tool. Keep typography, paragraph spacing and outline thickness distinct.
    entry={editor:(cell,editor) for fields in bar.fields.values() for cell,editor in fields}
    extra={key:box for key,(box,_) in d.extra_strip.controls.items()}
    def fields(*editors):
        return [entry[editor] for editor in editors]

    d.font_choice.setAccessibleName(tr("字体"))
    d.font_choice.setToolTip(tr("字体"))
    for key,caption in (("badge","外形"),("badge_size","大小")):
        label=extra[key].layout().itemAt(0).widget()
        label.setText(caption)
    typography=fields(d.font_choice,d.font_size,*d.font_flags.values(),d.stroke_button)
    bar.by_tool["text"]=bar.by_tool["curvetext"]={
        "字体":typography,
        "排版":fields(*d.align_buttons.values(),extra["line_space"],d.bend),
        "外观":fields(d.text_colors["text_edge"],extra["text_edge_width"],d.text_colors["text_bg"],
                      d.opacity_field,d.scheme_button),
        "阴影":bar.fields["阴影"],
    }
    bar.by_tool["number"]={
        "编号":fields(extra["badge"],extra["badge_size"],*d.format_buttons.values(),d.detail,d.letter),
        "字体":fields(d.font_choice,*d.font_flags.values(),extra["step_ink"]),
        "外观":fields(d.stroke_width,extra["border_color"],extra["step_fill"],d.opacity_field,d.scheme_button),
        "阴影":bar.fields["阴影"],
    }
    for button in d.format_buttons.values():
        button.setFixedSize(PARAMETER_CELL,PARAMETER_CELL)
    # All edit signals, undo transactions and style storage remain bound to the original widgets.
    old = d.property_view.takeWidget()
    old.setParent(d)
    old.hide()
    d.property_view.setWidget(bar)
    d.property_view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    d.property_view.setFixedHeight(PARAMETER_CELL)
    d.property_view.show()
    return bar


def update_annotation_parameters(d):
    from fastcapture.editor.drawing import TEXT_TOOLS
    kind = d.current_kind()
    preset = d.parameter_presets
    family = preset.property("family") if not preset.isHidden() else None
    extra = d.extra_strip.controls
    omit = set()
    if family in ("rect","solid_rect"):
        omit.add(extra["round_rect"][0])
    if family=="callout":
        omit.add(extra["box_round"][0])
    if kind=="number":
        # The badge renderer uses its own ink and fill colors; the generic line color has no effect.
        omit.add(d.stroke_button)
        if d.step_format in ("A","a"):
            omit.add(d.detail)
    if kind in ("arrow","doublearrow","dimension"):
        # Both percentages multiply the same arrowhead dimensions. Expose the continuous scale.
        omit.add(extra["end_size"][0])
    for widget in (d.font_choice, *d.font_flags.values()):
        widget.setVisible(kind in TEXT_TOOLS)
    d.parameter_bar.omit = omit
    context = (kind,family)
    d.parameter_bar.refresh(context)
