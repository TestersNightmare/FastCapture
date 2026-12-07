import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPdfWriter
from PySide6.QtWidgets import QDialog
from pypdf import PdfWriter

from fastcapture.documents.pdf_document import PdfSource, page_range
from fastcapture.documents.word_document import write_docx, preview_text, W
from fastcapture.documents.document_export import WordReview


class PdfExportTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.original = self.root/"双页.pdf"
        writer = QPdfWriter(str(self.original))
        writer.setResolution(72)
        with QPainter(writer) as painter:
            painter.drawText(20, 40, "Editable vector text")
            writer.newPage()
            image = QImage(140,80,QImage.Format_RGB32)
            image.fill(Qt.darkGreen)
            painter.drawImage(30,50,image)
        del writer

    def test_pdf_bitmap_edit_rotated_and_cropped(self):
        writer = PdfWriter(clone_from=self.original)
        page = writer.pages[0]
        page.cropbox.lower_left = (9, 17)
        page.rotate(90)
        rotated = self.root/"rotated.pdf"
        writer.write(rotated)
        source = PdfSource(rotated)
        self.assertIn("Editable",source.text(0))
        self.assertTrue(source.has_images(1))
        image = source.render(0)
        with QPainter(image) as p:
            p.fillRect(45,80,30,20,Qt.red)
        result = self.root/"marked.pdf"
        source.save(result,[(0,image)])
        after = PdfSource(result)
        self.assertEqual(after.count,2)
        self.assertFalse(after.reader.pages[0].annotations)
        self.assertEqual(after.render(0).pixelColor(58,87),QColor(Qt.red))
        self.assertEqual(after.render(1),source.render(1))

    def test_pdf_browser_pages_save_and_png(self):
        from fastcapture.app.application import Controller
        from fastcapture.documents.document_export import export_png, ExportOptions
        app = Controller(True)
        with patch("fastcapture.app.application.QMessageBox.warning",side_effect=AssertionError):
            view = app.open_path(self.original)
        self.assertIsNotNone(view)
        self.addCleanup(lambda:app.host.hide())
        result = self.root/"browser.pdf"
        first = view.image.copy()
        with QPainter(first) as p:
            p.fillRect(30,40,20,25,Qt.blue)
        view.change(first,[])
        view.pager.setValue(2)
        self.assertIn("*",view.windowTitle())
        view.pager.setValue(1)
        self.assertEqual(view.image.pixelColor(35,45),QColor(Qt.blue))
        view.history(False)
        self.assertEqual(view.revision,view.saved)
        view.history(True)
        with patch("fastcapture.documents.pdf_viewer.QFileDialog.getSaveFileName",return_value=(str(result),"")):
            self.assertTrue(view.save())
        self.assertEqual(view.saved,view.revision)
        def select(dialog):
            dialog.pages.setText("1-2")
            dialog.mode.setCurrentText("96")
            dialog.accept()
            return QDialog.Accepted
        with patch.object(ExportOptions,"exec",select), patch("fastcapture.documents.document_export.QFileDialog.getExistingDirectory",return_value=str(self.root)):
            export_png(view)
        files = sorted((self.root/"browser-PNG").glob("*.png"))
        self.assertEqual(len(files),2)
        first = QImage(str(files[0]))
        self.assertEqual(first.pixelColor(24,31),QColor(Qt.blue))
        self.assertEqual(first.size(),view.source.render(0,96).size())
        self.assertEqual(view.page_image(0,96,False),view.source.render(0,96))
        view.close()

    def test_pdf_native_table_and_mixed_page(self):
        table_file = self.root/"layout.pdf"
        pdf = QPdfWriter(str(table_file))
        pdf.setResolution(72)
        with QPainter(pdf) as painter:
            for y, row in ((50,("Name","Count")), (75,("Apple","12"))):
                for x, cell in zip((35,180),row):
                    painter.drawText(x,y,cell)
            painter.drawImage(35,120,PdfSource(self.original).render(1,72).scaledToWidth(45))
        del pdf
        source = PdfSource(table_file)
        self.assertTrue(source.has_images(0))
        table = preview_text(source.text(0))
        self.assertIn("Name\tCount",table)
        self.assertIn("Apple\t12",table)
        target = self.root/"table.docx"
        write_docx(target,[(table,None)])
        with ZipFile(target) as z:
            xml = ET.fromstring(z.read("word/document.xml"))
            self.assertEqual(len(xml.findall(".//w:tbl/w:tr/w:tc",{"w":W})),4)

    def test_pdf_editor_commit_and_ocr_consent(self):
        from fastcapture.documents.document_export import export_word, ExportOptions
        from fastcapture.app.application import Controller
        from PySide6.QtWidgets import QMessageBox
        app = Controller(True)
        view = app.open_path(self.original)
        with patch("fastcapture.documents.pdf_viewer.QMessageBox.warning",side_effect=lambda _,t,m:self.fail(t+" "+m)):
            view.open_object_editor()
        window = view.draw_window
        # Commit a real text object; local extraction now includes it on the edited page.
        from fastcapture.documents.pdf_content import put_text
        window.record(put_text(window.source.data,0,"New",(20,90)),0)
        window.accept()
        self.assertIn("New",view.source.text(0))
        def select(dialog):
            dialog.mode.setCurrentIndex(1)
            dialog.accept()
            return QDialog.Accepted
        def review(dialog):
            self.assertEqual(dialog.texts[1],"项目\t金额\n甲\t12")
            self.assertFalse(dialog.pictures[1])
            dialog.accept()
            return QDialog.Accepted
        target = self.root/"ocr.docx"
        with patch.object(ExportOptions,"exec",select), patch("fastcapture.documents.document_export.QMessageBox.question",return_value=QMessageBox.No), patch("fastcapture.documents.document_export.recognize",side_effect=AssertionError) as no_upload:
            export_word(view)
            no_upload.assert_not_called()
        with patch.object(ExportOptions,"exec",select), patch("fastcapture.documents.document_export.QMessageBox.question",return_value=QMessageBox.Yes), patch("fastcapture.documents.document_export.config",return_value=("test","test","")), patch("fastcapture.documents.document_export.recognize",return_value="项目\t金额\n甲\t12") as ocr, patch.object(WordReview,"exec",review), patch("fastcapture.documents.document_export.QFileDialog.getSaveFileName",return_value=(str(target),"")), patch("fastcapture.documents.document_export.QMessageBox.warning",side_effect=lambda _,t,m:self.fail(t+m)):
            export_word(view)
            self.assertEqual(ocr.call_count,1)
        with ZipFile(target) as z:
            doc = ET.fromstring(z.read("word/document.xml"))
            self.assertEqual(len(doc.findall(".//w:tbl",{"w":W})),1)
        view.history(False)
        view.close()

    def test_word_local_text_tables_images_and_page_ranges(self):
        from fastcapture.documents.document_export import ExportOptions, export_word
        from fastcapture.app.application import Controller
        self.assertEqual(page_range("2, 1-2",2),[1,0])
        for item in ("","0","2-1","1-3","9,1"):
            with self.assertRaises(ValueError):
                page_range(item,2)
        self.assertEqual(preview_text("Name    Value\nItem    3"),"Name\tValue\nItem\t3")
        app = Controller(True)
        view = app.open_path(self.original)
        self.addCleanup(view.close)
        target = self.root/"editable.docx"
        def select(d):
            d.accept()
            return QDialog.Accepted
        def review(d):
            self.assertIn("Editable",d.texts[0])
            self.assertTrue(d.pictures[1])
            d.edit.appendPlainText("名称\t数量\n苹果\t3")
            d.accept()
            return QDialog.Accepted
        with patch("fastcapture.documents.document_export.QMessageBox.warning",side_effect=lambda _,t,m:self.fail(t+" "+m)), patch.object(ExportOptions,"exec",select), patch.object(WordReview,"exec",review), patch("fastcapture.documents.document_export.recognize",side_effect=AssertionError), patch("fastcapture.documents.document_export.QFileDialog.getSaveFileName",return_value=(str(target),"")):
            export_word(view)
        with ZipFile(target) as z:
            self.assertIsNone(z.testzip())
            doc = ET.fromstring(z.read("word/document.xml"))
            self.assertIn("Editable","".join(doc.itertext()))
            self.assertEqual(len(doc.findall(".//w:tbl/w:tr",{"w":W})),2)
            self.assertIn("word/media/page-2.png",z.namelist())
            self.assertEqual(len(doc.findall(".//w:br",{"w":W})),1)

