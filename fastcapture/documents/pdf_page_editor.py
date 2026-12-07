"""Stage bitmap edits to individual PDF pages inside the shared image workbench."""
from fastcapture.ui.i18n import tr
from PySide6.QtCore import QEvent, QSignalBlocker, Qt
from PySide6.QtGui import QKeySequence, QPainterPath, QShortcut
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QMessageBox, QSpinBox

from fastcapture.documents.document import flatten
from fastcapture.documents.pdf_content import raster_pages
from fastcapture.documents.pdf_document import PdfSource
from fastcapture.viewer.viewer import EditingWindow


class PdfPageEditor(EditingWindow):
    def __init__(self, viewer, source):
        self.source = source
        self.page = viewer.page_index
        self.filename = viewer.path.name if viewer.path else "未命名.pdf"
        self.drafts = {}
        self.wheel_delta = 0
        image = source.editing_image(self.page)
        super().__init__(viewer, image=image, title=self.page_title(self.page))
        self.workbench.documents[0]["original_size"] = image.size()
        self.pager = QSpinBox()
        self.pager.setRange(1, source.count)
        self.pager.setSuffix(f" / {source.count} 页")
        self.pager.setValue(self.page+1)
        self.pager.setKeyboardTracking(False)
        self.pager.setAccessibleName(tr("PDF 编辑页码"))
        self.ink.footer.layout().insertWidget(1, self.pager)
        self.pager.valueChanged.connect(lambda n:self.turn_page(n-1))
        self.workbench.tabs.currentChanged.connect(lambda i:self.pager.setVisible(i==0))
        for canvas in (self.ink.canvas, self.editor.canvas):
            canvas.viewport().installEventFilter(self)
        for key, step in (("PgUp",-1),("PgDown",1)):
            QShortcut(QKeySequence(key),self,activated=lambda n=step:self.turn_page(self.page+n))
        # The workbench Save key and toolbar apply the PDF draft; unrelated image tabs keep their own save path.
        action = self.ink.actions["保存绘图"]
        action.triggered.disconnect()
        action.triggered.connect(self.accept)
        action.setShortcutContext(Qt.WindowShortcut)
        self.addAction(action)
        self.confirm.button(QDialogButtonBox.Ok).setText("应用到文档")

    def page_title(self, index):
        return tr("{name} · 第 {page} 页").format(name=self.filename,page=index+1)

    def eventFilter(self, obj, event):
        if (event.type()==QEvent.Wheel and self.workbench.tab_index==0
                and not event.modifiers() and not event.buttons()
                and not self.workbench.inline_effect):
            self.wheel_delta += event.angleDelta().y() or event.pixelDelta().y()*3
            steps = int(self.wheel_delta/120)
            self.wheel_delta -= 120*steps
            if steps:
                self.turn_page(self.page-steps)
            event.accept()
            return True
        return super().eventFilter(obj,event)

    def store_page(self):
        bench = self.workbench
        bench.store_tab()
        doc = bench.documents[0]
        if doc["saved"] != (doc["base"].cacheKey(), doc["marks"]):
            self.drafts[self.page] = doc
        else:
            self.drafts.pop(self.page,None)

    def turn_page(self, index):
        bench = self.workbench
        index = max(0,min(self.source.count-1,index))
        if index==self.page or bench.tab_index or bench.inline_effect:
            with QSignalBlocker(self.pager):
                self.pager.setValue(self.page+1)
            return
        doc = self.drafts.get(index)
        if doc is None:
            try:
                image = self.source.editing_image(index)
            except Exception as exc:
                with QSignalBlocker(self.pager):
                    self.pager.setValue(self.page+1)
                QMessageBox.warning(self,tr("无法打开页面"),str(exc))
                return
            doc = dict(title=self.page_title(index),base=image,marks=[],path=None,
                       saved=(image.cacheKey(),[]),original_size=image.size(),
                       undo=[],redo=[],mask=QPainterPath(),selected=-1)
        bench.reset_to_move()
        bench.craft.anchor = bench.craft.pencil_end = None
        self.store_page()
        self.page = index
        bench.documents[0] = doc
        bench.load_tab(0)
        bench.tabs.setTabText(0,doc["title"])
        self.ink.canvas.fit()
        with QSignalBlocker(self.pager):
            self.pager.setValue(index+1)

    def changed_images(self):
        for index, doc in self.drafts.items():
            image = flatten(doc["base"],doc["marks"])
            original = doc["original_size"]
            size = None
            if image.size()!=original:
                # A crop changes the physical box proportionally, even on oversized sheets.
                points = self.source.qt.pagePointSize(index)
                size = (points.width()*image.width()/original.width(),
                        points.height()*image.height()/original.height())
            else:
                # Selections or a fully undone operation may leave new layer records with identical pixels.
                from fastcapture.documents.pdf_document import opaque
                if opaque(image)==self.source.editing_image(index):
                    continue
            yield index,image,size

    def accept(self):
        bench = self.workbench
        if bench.inline_effect or bench.tab_index:
            return super().accept()
        if not bench.close_other_tabs():
            return
        bench.end_tool()
        self.store_page()
        try:
            if self.drafts:
                data = raster_pages(self.source.data,self.changed_images())
                if data is not self.source.data:
                    self.source = PdfSource(data)
        except Exception as exc:
            QMessageBox.warning(self,tr("无法应用 PDF 修改"),str(exc))
            return
        bench.craft.close()
        QDialog.accept(self)
