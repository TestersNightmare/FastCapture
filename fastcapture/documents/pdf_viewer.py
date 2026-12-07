"""Keep one browser tab per PDF and page-local editing state."""
from fastcapture.ui.i18n import tr
from pathlib import Path
from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtGui import QPainter, QPainterPath
from PySide6.QtWidgets import (QFileDialog,QMessageBox,QSpinBox,QStackedWidget,QToolButton,
    QButtonGroup,QWidget,QHBoxLayout)

from fastcapture.documents.document import flatten, PROJECT, save_file
from fastcapture.documents.pdf_document import EDIT_DPI, difference
from fastcapture.viewer.viewer import ImageViewer


class PdfViewer(ImageViewer):
    save_prompt = ("保存 PDF", "保存这份 PDF 所有已修改页面和内容？")

    def __init__(self, app, image, path, source):
        self.source = source
        self.page_index = 0
        self.document_version = self.version_counter = 0
        self.saved_version = 0 if path else -1
        self.doc_undo,self.doc_redo = [],[]
        self.spread = 1
        self.states = {}
        self.saved_pages = {}
        super().__init__(app, image, path=path)
        self.files = []
        self.pager = QSpinBox()
        self.pager.setRange(1, source.count)
        self.pager.setSuffix(f" / {source.count} 页")
        self.pager.setAccessibleName(tr("PDF 页码"))
        self.pager.setKeyboardTracking(False)
        self.pager.valueChanged.connect(lambda page: self.navigate(page-1-self.page_index))
        from fastcapture.documents.pdf_edit_ui import PageOverview
        self.views = QStackedWidget()
        self.views.addWidget(self.takeCentralWidget())
        self.overview = PageOverview(self)
        self.views.addWidget(self.overview)
        self.setCentralWidget(self.views)
        strip = QWidget()
        row = QHBoxLayout(strip)
        row.setContentsMargins(0,0,0,0)
        row.setSpacing(0)
        self.spreads = QButtonGroup(self)
        for n in range(1,5):
            button = QToolButton()
            button.setText(str(n))
            button.setToolTip(tr("每屏显示 {n} 页").format(n=n))
            button.setAccessibleName(button.toolTip())
            button.setCheckable(True)
            button.setFixedSize(self.pager.sizeHint().height(),self.pager.sizeHint().height())
            row.addWidget(button)
            self.spreads.addButton(button,n)
        self.spreads.button(1).setChecked(True)
        self.spreads.idClicked.connect(self.set_spread)
        row.addWidget(self.pager)
        self.statusBar().insertPermanentWidget(0,strip)
        self.status()

    def status(self):
        # Host tab titles and close/save-all use the document-wide dirty flag.
        other_dirty = any(state[2] != self.saved_pages.get(i, 0)
                          for i,state in self.states.items() if i != self.page_index)
        self.saved = -2 if other_dirty or self.document_version!=self.saved_version else self.saved_pages.get(self.page_index, 0)
        super().status()
        if self.spread>1 and any(i==self.page_index for _,i in self.overview.tiles):
            self.label.setText(self.label.text().rsplit(" · ",1)[0]+f" · {self.overview.page_scale():.0%}")
        if not self.path:
            self.setWindowTitle("* 未命名.pdf  ·  FastCapture")
        if hasattr(self,"history_buttons"):
            self.history_buttons[0].setEnabled(bool(self.undo_stack or self.doc_undo))
            self.history_buttons[1].setEnabled(bool(self.redo_stack or self.doc_redo))

    def remember_page(self):
        if self.revision or self.undo_stack or self.redo_stack:
            self.states[self.page_index] = (self.image, self.marks, self.revision,
                                            self.undo_stack, self.redo_stack)
        else:
            self.states.pop(self.page_index, None)

    def navigate(self, delta):
        target = max(0, min(self.source.count-1, self.page_index+delta))
        if target == self.page_index:
            return
        try:
            state = self.states.get(target)
            if state is None:
                state = self.source.render(target), [], 0, [], []
        except Exception as exc:
            with QSignalBlocker(self.pager):
                self.pager.setValue(self.page_index+1)
            QMessageBox.warning(self,"无法翻页",str(exc))
            return
        self.remember_page()
        self.page_index = target
        self.image, self.marks, self.revision, self.undo_stack, self.redo_stack = state
        self.canvas.set_mask(QPainterPath())
        self.canvas.region_layer = None
        self.canvas.selected = -1
        self.canvas.display(self.image, self.marks, True)
        with QSignalBlocker(self.pager):
            self.pager.setValue(target+1)
        self.status()
        if self.spread>1:
            self.overview.rebuild()

    def set_spread(self,count):
        self.spread = count
        self.spreads.button(count).setChecked(True)
        self.views.setCurrentIndex(int(count>1))
        if count>1:
            self.overview.rebuild()
        self.status()

    def change(self, image, marks):
        if image.size() != self.image.size() and not image.isNull():
            # Crop and resize change the PDF page itself, including its physical page box.
            from fastcapture.documents.pdf_content import raster_page
            from fastcapture.documents.pdf_document import PdfSource
            try:
                data = self.source.content_data((i,im) for i,im in self.pending_images() if i!=self.page_index)
                data = raster_page(data,self.page_index,flatten(image,marks),
                                   (image.width()*72/EDIT_DPI,image.height()*72/EDIT_DPI))
                self.commit_document(PdfSource(data),self.page_index)
            except Exception as exc:
                QMessageBox.warning(self,"无法改变 PDF 页面尺寸",str(exc))
            return
        self.doc_redo.clear()
        super().change(image, marks)
        if self.spread>1:self.overview.rebuild()

    def pending_images(self):
        self.remember_page()
        return ((i,flatten(state[0],state[1])) for i,state in self.states.items() if state[2])

    def snapshot(self):
        self.remember_page()
        return self.source,self.document_version,self.states,self.page_index

    def commit_document(self,source,index):
        self.doc_undo.append(self.snapshot())
        self.doc_undo = self.doc_undo[-8:]
        self.doc_redo.clear()
        self.version_counter += 1
        self.restore((source,self.version_counter,{},index))

    def restore(self,snapshot):
        self.source,self.document_version,self.states,self.page_index = snapshot
        state = self.states.get(self.page_index)
        if state is None:
            state = self.source.render(self.page_index),[],0,[],[]
        self.image,self.marks,self.revision,self.undo_stack,self.redo_stack = state
        self.canvas.set_mask(QPainterPath())
        self.canvas.region_layer = None
        self.canvas.display(self.image,self.marks,True)
        with QSignalBlocker(self.pager):
            self.pager.setRange(1,self.source.count)
            self.pager.setSuffix(f" / {self.source.count} 页")
            self.pager.setValue(self.page_index+1)
        if self.spread>1:self.overview.rebuild()
        self.status()

    def history(self,redo):
        local = self.redo_stack if redo else self.undo_stack
        stack,dest = (self.doc_redo,self.doc_undo) if redo else (self.doc_undo,self.doc_redo)
        if local:
            super().history(redo)
            if self.spread>1:self.overview.rebuild()
        elif stack:
            dest.append(self.snapshot())
            self.restore(stack.pop())

    def content_version(self):
        self.remember_page()
        return (self.document_version,{i:state[2] for i,state in self.states.items() if state[2]})

    def confirm_leave(self):
        editor=getattr(self,"draw_window",None)
        if editor is not None:
            editor.raise_()
            editor.activateWindow()
            self.statusBar().showMessage(tr("请先应用或取消正在编辑的 PDF。"),4000)
            return False
        return super().confirm_leave()

    def open_draw(self):
        from fastcapture.documents.pdf_page_editor import PdfPageEditor
        self.open_pdf_editor(PdfPageEditor)

    def open_object_editor(self):
        from fastcapture.documents.pdf_edit_ui import PdfContentEditor
        self.open_pdf_editor(PdfContentEditor)

    def open_pdf_editor(self, editor_type):
        # Bind the transaction to the document version, independently of the browser's visible page.
        from fastcapture.documents.pdf_document import PdfSource
        if getattr(self,"draw_window",None):
            if self.draw_window.isMinimized():
                self.draw_window.showNormal()
            self.draw_window.raise_()
            self.draw_window.activateWindow()
            return
        try:
            opened_version = self.content_version()
            source = PdfSource(self.source.content_data(self.pending_images())) if opened_version[1] else self.source
            dialog = editor_type(self,source)
        except Exception as exc:
            QMessageBox.warning(self,"无法编辑 PDF",str(exc))
            return
        self.draw_window = dialog
        def finished(result):
            self.draw_window = None
            if result and dialog.source.data!=source.data:
                if self.content_version()==opened_version:
                    self.commit_document(dialog.source,dialog.page)
                else:
                    # Keep both versions when the browser changed independently during modeless editing.
                    copy=self.app.edit(dialog.source.render(0),pdf_source=dialog.source)
                    copy.navigate(dialog.page)
                    copy.statusBar().showMessage("原文档已有其他更改，编辑结果已在新标签页打开。",6000)
            elif result:
                self.navigate(dialog.page-self.page_index)
            dialog.deleteLater()
        dialog.finished.connect(finished)
        self.app.track(dialog)
        dialog.raise_()
        dialog.activateWindow()

    def page_edited(self, index):
        if index == self.page_index:
            return bool(self.revision)
        state = self.states.get(index)
        return bool(state and state[2])

    def page_image(self, index, dpi=EDIT_DPI, annotated=True):
        self.remember_page()
        state = self.states.get(index) if annotated else None
        if state and state[2]:
            edited = flatten(state[0], state[1])
            if dpi == EDIT_DPI:
                return edited
            overlay = difference(self.source.render(index), edited)
            image = self.source.render(index, dpi)
            with QPainter(image) as painter:
                painter.setRenderHint(QPainter.SmoothPixmapTransform)
                painter.drawImage(image.rect(), overlay)
            return image
        return self.source.render(index, dpi)

    def save(self, as_new=False, project=False):
        if project:
            chosen,_ = QFileDialog.getSaveFileName(self,tr("保存当前页工程"),
                        f"{self.path.stem if self.path else 'PDF'}-{self.page_index+1}{PROJECT}",f"FastCapture (*{PROJECT})")
            if not chosen:
                return False
            try:
                save_file(Path(chosen), self.image, self.marks)
            except Exception as exc:
                QMessageBox.warning(self,"工程保存失败",str(exc))
                return False
            return True
        default = self.path or Path("文档.pdf")
        if not getattr(self, "saved_copy", False) or as_new:
            default = default.with_name(default.stem+"-编辑.pdf" if self.path else "未命名.pdf")
        chosen,_ = QFileDialog.getSaveFileName(self,tr("保存 PDF 文档"),str(default),"PDF (*.pdf)")
        if not chosen:
            return False
        self.remember_page()
        try:
            self.source.save(chosen, ((i, flatten(s[0],s[1])) for i,s in self.states.items() if s[2]))
        except Exception as exc:
            QMessageBox.warning(self,tr("PDF 保存失败"),str(exc))
            return False
        self.saved_version = self.document_version
        self.saved_copy = True
        self.path = Path(chosen)
        self.saved_pages = {i:s[2] for i,s in self.states.items()}
        self.size_key = None
        self.app.host.remember(self)
        self.status()
        return True

    def pdf(self):
        self.save(True)

