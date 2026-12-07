"""Compact annotation stack shared by the capture and file workbenches."""
from fastcapture.ui.i18n import DisplayMenu, tr
from PySide6.QtCore import Qt, QRectF, QSignalBlocker
from PySide6.QtGui import QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractItemView, QBoxLayout, QFrame, QHBoxLayout,
    QLabel, QListWidget, QListWidgetItem, QMenu, QSlider, QStyle, QStyledItemDelegate,
    QStyleOptionViewItem, QToolButton, QVBoxLayout, QWidget)


class VisibilityDelegate(QStyledItemDelegate):
    """Paint the eye in the native check indicator's keyboard and pointer hit target."""
    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        state = index.data(Qt.CheckStateRole)
        if state is None:
            return
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        eye = opt.widget.style().subElementRect(QStyle.SE_ItemViewItemCheckIndicator, opt, opt.widget)
        selected = bool(opt.state & QStyle.State_Selected)
        p = painter
        p.save()
        background=opt.palette.alternateBase() if opt.widget.alternatingRowColors() and index.row()%2 else opt.palette.base()
        p.fillRect(eye, opt.palette.highlight() if selected else background)
        p.setRenderHint(QPainter.Antialiasing)
        color = opt.palette.link().color()
        p.setPen(QPen(color, 1))
        p.setBrush(Qt.NoBrush)
        box = QRectF(eye).adjusted(1, 1, -1, -1)
        x,y = box.center().toTuple()
        outline = QPainterPath()
        outline.moveTo(box.left(), y)
        outline.quadTo(x, box.top()-1, box.right(), y)
        outline.quadTo(x, box.bottom()+1, box.left(), y)
        p.drawPath(outline)
        if state == Qt.Checked.value:
            p.setBrush(color)
            p.drawEllipse(box.center(), 1.5, 1.5)
        else:
            p.drawLine(box.bottomLeft(), box.topRight())
        p.restore()


class LayerPanel(QFrame):
    def __init__(self, drawing):
        super().__init__()
        self.drawing = drawing
        self.signature = None
        self.hidden_focus = None
        self.row_layout = QBoxLayout(QBoxLayout.TopToBottom, self)
        self.row_layout.setContentsMargins(0, 0, 0, 0)
        self.row_layout.setSpacing(0)
        self.controls = QWidget()
        controls = QVBoxLayout(self.controls)
        controls.setContentsMargins(2, 1, 2, 1)
        controls.setSpacing(0)
        self.colors = QWidget()
        self.colors.setFixedHeight(36)
        self.wells = []
        for fill, title, x, y in ((True, "填充颜色", 26, 12), (False, "线条颜色", 5, 2)):
            button = QToolButton(self.colors)
            button.setGeometry(x, y, 28, 22)
            button.setToolTip(tr(title))
            button.setAccessibleName(tr(title))
            button.clicked.connect(lambda checked=False, f=fill: self.pick_color(f))
            self.wells.append(button)
        controls.addWidget(self.colors)
        self.label = QLabel(tr("不透明度"))
        self.label.setAlignment(Qt.AlignCenter)
        controls.addWidget(self.label)
        self.opacity = QSlider(Qt.Horizontal)
        self.opacity.setRange(0, 100)
        self.opacity.setAccessibleName(tr("图层不透明度"))
        self.opacity.sliderPressed.connect(drawing.begin_slider)
        self.opacity.sliderReleased.connect(drawing.end_slider)
        self.opacity.valueChanged.connect(self.set_opacity)
        controls.addWidget(self.opacity)
        self.row_layout.addWidget(self.controls)
        self.stack = QWidget()
        stack_layout = QVBoxLayout(self.stack)
        stack_layout.setContentsMargins(0, 0, 0, 0)
        stack_layout.setSpacing(0)
        bar = QHBoxLayout()
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(0)
        bar.addWidget(QLabel(tr("图层")), 1)
        self.order = []
        for step, glyph, name in ((1, "↑", "上移一层"), (-1, "↓", "下移一层")):
            button = QToolButton()
            button.setText(glyph)
            button.setToolTip(tr(name))
            button.setAccessibleName(tr(name))
            button.setFixedWidth(17)
            button.clicked.connect(lambda checked=False, s=step: self.reorder(s))
            bar.addWidget(button)
            self.order.append(button)
        stack_layout.addLayout(bar)
        self.rows = QListWidget()
        self.rows.setItemDelegate(VisibilityDelegate(self.rows))
        self.rows.setAccessibleName(tr("标注图层，从上至下"))
        self.rows.setFrameShape(QFrame.NoFrame)
        self.rows.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.rows.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.rows.setContextMenuPolicy(Qt.CustomContextMenu)
        self.rows.customContextMenuRequested.connect(self.context_menu)
        self.rows.currentRowChanged.connect(self.select)
        self.rows.itemChanged.connect(self.toggle)
        stack_layout.addWidget(self.rows, 1)
        self.row_layout.addWidget(self.stack, 1)

    def orient(self, vertical):
        # Keep the layer controls usable when the user docks the tools on a horizontal edge.
        self.row_layout.setDirection(QBoxLayout.TopToBottom if vertical else QBoxLayout.LeftToRight)
        self.colors.setVisible(vertical)
        self.controls.setFixedWidth(66 if vertical else 88)
        self.setMinimumSize(0 if vertical else 190, 130 if vertical else 0)
        self.setMaximumWidth(16777215 if vertical else 230)

    def index(self):
        row = self.rows.currentRow()
        return len(self.drawing.marks) - row - 1 if row >= 0 else -1

    def adjustment_page(self):
        d = self.drawing
        s = d.session
        return s.editor if s and getattr(s,"ink",None) is d and s.stack.currentWidget() is s.editor else None

    def activate_drawing(self):
        if self.adjustment_page() is not None:
            self.drawing.session.switch(1)

    def pick_color(self, fill):
        self.activate_drawing()
        self.drawing.pick_color(fill)

    def sync(self):
        from fastcapture.editor.drawing import TOOL_NAMES
        d = self.drawing
        page = self.adjustment_page()
        marks = page.marks if page is not None else d.marks
        signature = tuple((m.get("text") or TOOL_NAMES.get(m.get("source_tool", m["kind"]),
                           {"region":"选区", "bitmap":"图片", "cutmask":"剪切"}.get(m["kind"], "对象")),
                           m.get("visible", True)) for m in reversed(marks))
        with QSignalBlocker(self.rows):
            if signature != self.signature:
                # Keep items alive during a check-state change delivered by the list itself.
                resized = self.rows.count() != len(signature)+1
                self.signature = signature
                if resized:
                    self.rows.clear()
                for n, (name, visible) in enumerate(signature):
                    title = name.splitlines()[0] if name.splitlines() else "对象"
                    item = QListWidgetItem(self.rows) if resized else self.rows.item(n)
                    item.setText(title)
                    item.setToolTip(tr(f"第 {len(signature)-n} 层 · {title}\n勾选以显示图层"))
                    item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                    item.setCheckState(Qt.Checked if visible else Qt.Unchecked)
                if resized:
                    base = QListWidgetItem("底图",self.rows)
                    base.setFlags(Qt.NoItemFlags)
                    base.setToolTip(tr("原始画布，固定在底部"))
            i = d.canvas.selected if page is None else -1
            if page is None and i < 0 and self.hidden_focus is not None:
                i = next((j for j, m in enumerate(d.marks) if m is self.hidden_focus), -1)
            if i >= 0 and d.marks[i].get("visible", True):
                self.hidden_focus = None
            row = len(d.marks) - i - 1 if i >= 0 else -1
            if self.rows.currentRow() != row:
                self.rows.setCurrentRow(row)
        active = 0 <= i < len(d.marks)
        opacity = d.marks[i].get("opacity", 100) if active else 100
        with QSignalBlocker(self.opacity):
            self.opacity.setValue(opacity)
        self.opacity.setEnabled(active)
        self.label.setText(f"{opacity}%" if active else "不透明度")
        self.label.setToolTip(tr("图层不透明度"))
        self.order[0].setEnabled(active and i < len(d.marks)-1)
        self.order[1].setEnabled(active and i > 0)
        for button, color in zip(self.wells, (d.fill_color, d.canvas.color)):
            if button.property("swatch") != color:
                button.setProperty("swatch", color)
                button.setStyleSheet(f"QToolButton {{background:{color}; border:1px solid palette(text);}}")

    def select(self, row):
        d = self.drawing
        if row < 0:
            return
        self.activate_drawing()
        i = len(d.marks) - 1 - row
        if i < 0:
            return
        mark = d.marks[i]
        if d.preset != "move":
            d.choose("move")
        d.canvas.set_mask()
        d.canvas.multi.clear()
        d.canvas.selected = i if mark.get("visible", True) else -1
        self.hidden_focus = mark if d.canvas.selected < 0 else None
        if mark["kind"] == "region" and d.canvas.selected >= 0:
            from fastcapture.documents.document import region_path
            d.canvas.set_mask(region_path(mark))
            d.canvas.region_layer = mark
        d.sync_selection()
        d.canvas.viewport().update()

    def toggle(self, item):
        d = self.drawing
        row = self.rows.row(item)
        visible = item.checkState() == Qt.Checked
        self.activate_drawing()
        i = len(d.marks) - row - 1
        if not 0 <= i < len(d.marks):
            return
        updated = list(d.marks)
        updated[i] = dict(updated[i], visible=visible)
        d.canvas.set_mask()
        self.hidden_focus = None if visible else updated[i]
        d.change(updated, i if visible else -1)
        self.select(len(updated)-1-i)

    def set_opacity(self, value):
        d = self.drawing
        i = self.index()
        if not 0 <= i < len(d.marks):
            return
        updated = list(d.marks)
        updated[i] = dict(updated[i], opacity=value)
        if not updated[i].get("visible", True):
            self.hidden_focus = updated[i]
        d.change(updated, i, appearance=True)
        with QSignalBlocker(d.opacity_field):
            d.opacity_field.setValue(value)

    def reorder(self, step):
        d = self.drawing
        i = self.index()
        if not 0 <= i < len(d.marks):
            return
        target = max(0, min(len(d.marks)-1, i+step))
        marks = list(d.marks)
        mark = marks.pop(i)
        marks.insert(target, mark)
        d.change(marks, target if mark.get("visible", True) else -1)

    def context_menu(self, point):
        item = self.rows.itemAt(point)
        if item is None or not item.flags() & Qt.ItemIsSelectable:
            return
        self.rows.setCurrentItem(item)
        d = self.drawing
        i = self.index()
        menu = DisplayMenu("图层", self)
        up = menu.addAction("置于顶层")
        down = menu.addAction("置于底层")
        duplicate = menu.addAction("复制图层")
        delete = menu.addAction("删除图层")
        action = menu.exec(self.rows.viewport().mapToGlobal(point))
        menu.deleteLater()
        if action is up or action is down:
            self.reorder(len(d.marks) if action is up else -len(d.marks))
        elif action is duplicate or action is delete:
            marks = list(d.marks)
            d.canvas.set_mask()
            if action is duplicate:
                i += 1
                mark = dict(marks[i-1])
                marks.insert(i, mark)
                self.hidden_focus = None if mark.get("visible", True) else mark
                d.change(marks, i if mark.get("visible", True) else -1)
            else:
                marks.pop(i)
                self.hidden_focus = None
                d.change(marks)
