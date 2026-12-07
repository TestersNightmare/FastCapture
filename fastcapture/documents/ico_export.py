"""PNG-to-ICO command for the active browser tab."""
from pathlib import Path

from PySide6.QtGui import QImageReader
from PySide6.QtWidgets import (QButtonGroup, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout,
                               QLabel, QMessageBox, QPushButton, QSpinBox, QVBoxLayout)

from fastcapture.ui.i18n import tr
from fastcapture.documents.ico_codec import write_icon
from fastcapture.ui.option_widgets import NumericWidth
from fastcapture.ui.tool_buttons import compact_dialog, confirm_buttons
from fastcapture.ui.window_chrome import BROWSER_TITLE_HEIGHT


class IconSizeDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(tr("格式转换") + " · PNG → ICO")
        layout = QVBoxLayout(self)
        choices = QHBoxLayout()
        choices.setSpacing(0)
        layout.addLayout(choices)
        self.group = QButtonGroup(self)
        for name, side in (("小",16), ("中",32), ("大",256), ("自定义",0)):
            button = QPushButton(tr(name) + (f"\n{side} × {side}" if side else ""))
            button.setFixedSize(96, BROWSER_TITLE_HEIGHT + 16)
            button.setAutoDefault(False)
            button.setCheckable(True)
            self.group.addButton(button,side)
            choices.addWidget(button)
        footer = QHBoxLayout()
        layout.addLayout(footer)
        footer.addWidget(QLabel(tr("图标边长")))
        self.side = QSpinBox()
        self.side.setRange(1,256)
        self.side.setValue(32)
        self.side.setAccessibleName(tr("图标边长"))
        self.numeric_width = NumericWidth(self.side)
        footer.addWidget(self.side)
        footer.addWidget(QLabel("px"))
        footer.addStretch()
        buttons = confirm_buttons(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("保存")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        footer.addWidget(buttons)
        compact_dialog(layout,buttons)
        self.custom_side = 64
        self.group.idClicked.connect(self.choose)
        self.group.button(32).setChecked(True)
        self.side.setEnabled(False)

    def choose(self, preset):
        if self.side.isEnabled():
            self.custom_side = self.side.value()
        self.side.setValue(preset or self.custom_side)
        self.side.setEnabled(preset == 0)
        if not preset:
            self.side.setFocus()
            self.side.selectAll()


def export_png_icon(viewer):
    parent = viewer.window()
    source = viewer.path
    if (source and source.suffix.lower() == ".png") or (not source and not hasattr(viewer,"page_image")):
        # Use the document's pixels and annotations at their original resolution, independent of view zoom.
        image = viewer.rendered()
        source = source or Path(viewer.app.directory()) / (viewer.suggested_name or "capture.png")
    else:
        start = str(source.parent) if source else str(viewer.app.directory())
        name, _ = QFileDialog.getOpenFileName(parent,tr("选择 PNG 图片"),start,"PNG (*.png)")
        if not name:
            return
        source = Path(name)
        reader = QImageReader(name,b"png")
        reader.setAutoTransform(True)
        image = reader.read()
        if image.isNull():
            QMessageBox.warning(parent,tr("打开失败"),reader.errorString())
            return
    dialog = IconSizeDialog(parent)
    try:
        if dialog.exec() != QDialog.Accepted:
            return
        side = dialog.side.value()
    finally:
        dialog.deleteLater()
    suggestion = source.with_name(f"{source.stem}-{side}.ico")
    chooser = QFileDialog(parent,tr("导出 ICO"),str(suggestion.parent),"ICO (*.ico)")
    try:
        chooser.setAcceptMode(QFileDialog.AcceptSave)
        chooser.setDefaultSuffix("ico")
        chooser.selectFile(suggestion.name)
        if chooser.exec() != QDialog.Accepted:
            return
        target = Path(chooser.selectedFiles()[0])
    finally:
        chooser.deleteLater()
    if target.suffix.lower() != ".ico":
        QMessageBox.warning(parent,tr("导出失败"),tr("请使用 .ico 扩展名。"))
        return
    try:
        write_icon(image,target,(side,))
    except (ValueError,OSError) as exc:
        QMessageBox.warning(parent,tr("导出失败"),str(exc))
