"""Qt print setup so Windows printing uses the application's own title and frame."""
from fastcapture.ui.i18n import ChoiceCombo, tr
from PySide6.QtGui import QPageLayout, QPageSize
from PySide6.QtPrintSupport import QPrinter, QPrinterInfo
from PySide6.QtWidgets import (QCheckBox,QComboBox,QDialog,QDialogButtonBox,QFileDialog,
                               QFormLayout,QSpinBox,QVBoxLayout)
from fastcapture.ui.tool_buttons import compact_dialog,confirm_buttons


class PrintDialog(QDialog):
    def __init__(self,printer,parent=None,page_count=1):
        super().__init__(parent)
        self.setWindowTitle(tr("打印"))
        self.printer = printer
        layout = QVBoxLayout(self)
        compact_dialog(layout)
        form = QFormLayout()
        layout.addLayout(form)
        self.devices = QComboBox()
        for name in QPrinterInfo.availablePrinterNames():
            self.devices.addItem(name,name)
        self.devices.addItem(tr("保存为 PDF"),"")
        form.addRow(tr("打印机"),self.devices)
        self.paper,self.orientation,self.colors,self.duplex = (ChoiceCombo() for _ in range(4))
        self.orientation.addItem("纵向",QPageLayout.Portrait)
        self.orientation.addItem("横向",QPageLayout.Landscape)
        for label,widget in (("纸张",self.paper),("方向",self.orientation),
                             ("色彩",self.colors),("双面",self.duplex)):
            form.addRow(tr(label),widget)
        self.copies = QSpinBox()
        self.copies.setRange(1,999)
        self.copies.setValue(printer.copyCount())
        form.addRow(tr("份数"),self.copies)
        self.collate = QCheckBox("逐份打印")
        self.collate.setChecked(printer.collateCopies())
        form.addRow("",self.collate)
        self.first,self.last = QSpinBox(self),QSpinBox(self)
        for field in (self.first,self.last): field.setRange(1,page_count)
        self.last.setValue(page_count)
        self.first.valueChanged.connect(self.last.setMinimum)
        self.last.valueChanged.connect(self.first.setMaximum)
        if page_count>1:
            form.addRow(tr("起始页"),self.first)
            form.addRow(tr("结束页"),self.last)
        else:
            self.first.hide()
            self.last.hide()
        buttons = confirm_buttons(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("打印")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.devices.setCurrentIndex(max(0,self.devices.findData(printer.printerName())))
        self.devices.currentIndexChanged.connect(self.device_changed)
        self.device_changed()

    def device_changed(self):
        name = self.devices.currentData()
        info = QPrinterInfo.printerInfo(name) if name else QPrinterInfo()
        self.paper.clear()
        sizes = info.supportedPageSizes() or [QPageSize(QPageSize.A4),QPageSize(QPageSize.Letter)]
        default = info.defaultPageSize()
        for i,size in enumerate(sizes):
            self.paper.addItem(size.name(),size)
            if size.isEquivalentTo(default): self.paper.setCurrentIndex(i)
        self.colors.clear()
        for mode in info.supportedColorModes() or [QPrinter.Color,QPrinter.GrayScale]:
            self.colors.addItem("彩色" if mode==QPrinter.Color else "灰度",mode)
        self.colors.setCurrentIndex(max(0,self.colors.findData(info.defaultColorMode())))
        names = {QPrinter.DuplexNone:"单面",QPrinter.DuplexLongSide:"长边翻转",
                 QPrinter.DuplexShortSide:"短边翻转",QPrinter.DuplexAuto:"自动"}
        self.duplex.clear()
        for mode in info.supportedDuplexModes() or [QPrinter.DuplexNone]:
            self.duplex.addItem(names[mode],mode)
        self.duplex.setCurrentIndex(max(0,self.duplex.findData(info.defaultDuplexMode())))
        self.duplex.setEnabled(self.duplex.count()>1)
        self.copies.setEnabled(bool(name))
        self.collate.setEnabled(bool(name))

    def accept(self):
        name = self.devices.currentData()
        printer = self.printer
        if name:
            printer.setPrinterName(name)
        else:
            path,_ = QFileDialog.getSaveFileName(self,tr("保存打印文件"),"","PDF (*.pdf)")
            if not path: return
            printer.setOutputFormat(QPrinter.PdfFormat)
            printer.setOutputFileName(path)
        printer.setPageSize(self.paper.currentData())
        printer.setPageOrientation(self.orientation.currentData())
        printer.setColorMode(self.colors.currentData())
        if name:
            printer.setDuplex(self.duplex.currentData())
            printer.setCopyCount(self.copies.value())
            printer.setCollateCopies(self.collate.isChecked())
        printer.setFromTo(self.first.value(),self.last.value())
        super().accept()
