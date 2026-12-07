import io
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtCore import QPoint, QPointF, QRectF, QSizeF, Qt, QMimeData, QUrl
from PySide6.QtGui import QColor, QDragEnterEvent, QDropEvent, QImage, QWheelEvent
from PySide6.QtWidgets import QApplication
from pypdf import PdfWriter

from fastcapture.documents.pdf_content import (blank_pdf, put_text, put_image, modify_object, page_items,
                         page_command, raw, pdf_bytes)
from fastcapture.documents.pdf_document import PdfSource
from fastcapture.app.application import Controller


class PdfProductionTests(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name)
        self.data=put_text(blank_pdf(300,400),0,"Original",(36,54),18)
        self.path=self.folder/"source.pdf"
        self.path.write_bytes(self.data)

    def test_native_text_and_image_edit_roundtrip(self):
        writer=PdfWriter(clone_from=io.BytesIO(self.data))
        writer.pages[0].cropbox.lower_left=(9,15)
        writer.pages[0].rotate(90)
        data=pdf_bytes(writer)
        space,items=page_items(data,0)
        item=next(i for i in items if i.text=="Original")
        changed=put_text(data,0,"中文 New",item.origin,item.size,item)
        page=PdfSource(changed)
        self.assertNotIn("Original",page.text(0))
        self.assertIn("中文",page.text(0))
        self.assertFalse(page.reader.pages[0].annotations)
        new=next(i for i in page_items(changed,0)[1] if i.text)
        self.assertAlmostEqual(item.origin[0],new.origin[0],delta=1)
        self.assertAlmostEqual(item.origin[1],new.origin[1],delta=1)
        image=QImage(32,18,QImage.Format_RGB32)
        image.fill(Qt.blue)
        changed=put_image(changed,0,image,QRectF(40,80,64,36))
        obj=next(i for i in page_items(changed,0)[1] if i.kind==raw.FPDF_PAGEOBJ_IMAGE)
        self.assertEqual(PdfSource(changed).render(0,72).pixelColor(60,95),QColor(Qt.blue))
        moved=modify_object(changed,0,obj.index,(30,0))
        self.assertEqual(PdfSource(moved).render(0,72).pixelColor(60,95),QColor(Qt.white))
        obj=next(i for i in page_items(moved,0)[1] if i.kind==raw.FPDF_PAGEOBJ_IMAGE)
        image.fill(Qt.red)
        replaced=put_image(moved,0,image,obj.rect,obj)
        self.assertEqual(PdfSource(replaced).render(0,72).pixelColor(90,95),QColor(Qt.red))
        obj=next(i for i in page_items(replaced,0)[1] if i.kind==raw.FPDF_PAGEOBJ_IMAGE)
        enlarged=modify_object(replaced,0,obj,size=QSizeF(84,50))
        resized=next(i for i in page_items(enlarged,0)[1] if i.kind==raw.FPDF_PAGEOBJ_IMAGE)
        self.assertAlmostEqual(resized.rect.left(),obj.rect.left(),delta=.02)
        self.assertAlmostEqual(resized.rect.top(),obj.rect.top(),delta=.02)
        self.assertAlmostEqual(resized.rect.width(),84,delta=.02)
        self.assertAlmostEqual(resized.rect.height(),50,delta=.02)
        deleted=modify_object(enlarged,0,resized)
        self.assertFalse(PdfSource(deleted).has_images(0) and any(i.kind==raw.FPDF_PAGEOBJ_IMAGE for i in page_items(deleted,0)[1]))

    def test_new_pdf_and_direct_canvas_typing(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QDialog,QPlainTextEdit
        app=Controller(True)
        with patch("fastcapture.documents.pdf_viewer.QMessageBox.warning",side_effect=lambda _,t,m:self.fail(t+" "+m)):
            app.new_pdf()
        view=app.host.current()
        from fastcapture.documents.pdf_page_editor import PdfPageEditor
        self.assertIsInstance(view.draw_window,PdfPageEditor)
        view.draw_window.reject()
        view.open_object_editor()
        editor=view.draw_window
        self.addCleanup(app.host.hide)
        QApplication.processEvents()
        self.assertIsNone(view.path)
        def type_text(content):
            def submit():
                dialog=QApplication.activeModalWidget()
                field=dialog.findChild(QPlainTextEdit)
                field.setPlainText(content)
                dialog.accept()
            QTimer.singleShot(100,submit)
        editor.buttons["文字"].click()
        pos=editor.canvas.mapFromScene(QPointF(52,82))
        type_text("第一行")
        QTest.mouseClick(editor.canvas.viewport(),Qt.LeftButton,pos=pos)
        self.assertIn("第一行",editor.source.text(0))
        item=next(i for i in editor.items if i.text)
        pos=editor.canvas.mapFromScene(item.rect.center())
        QTest.mouseClick(editor.canvas.viewport(),Qt.LeftButton,pos=pos)
        type_text("替换后的正文")
        QTest.mouseDClick(editor.canvas.viewport(),Qt.LeftButton,pos=pos)
        self.assertNotIn("第一行",editor.source.text(0))
        self.assertIn("替换后的正文",editor.source.text(0))
        editor.accept()
        path=self.folder/"created.pdf"
        with patch("fastcapture.documents.pdf_viewer.QFileDialog.getSaveFileName",return_value=(str(path),"")):
            self.assertTrue(view.save())
        self.assertIn("替换后的正文",PdfSource(path).text(0))
        view.close()

    def test_page_creation_insert_order_and_delete(self):
        two=page_command(self.data,0,"blank")
        two=put_text(two,1,"Second",(20,40))
        data=page_command(two,0,"right")
        self.assertIn("Second",PdfSource(data).text(0))
        data=page_command(data,1,"left")
        self.assertIn("Original",PdfSource(data).text(0))
        data=page_command(data,1,"insert",self.data)
        self.assertEqual(PdfSource(data).count,3)
        data=page_command(data,2,"rotate")
        self.assertEqual(PdfSource(data).reader.pages[2].rotation,90)
        data=page_command(data,1,"delete")
        self.assertEqual(PdfSource(data).count,2)
        self.assertIn("Original",PdfSource(data).text(1))

    def test_file_drop_overview_editor_wheel_and_save(self):
        app=Controller(True)
        view=app.open_path(self.path)
        host=app.host
        self.addCleanup(host.hide)
        other=self.folder/"second.pdf"
        data=self.data
        for i in range(4):
            data=page_command(data,i,"blank")
        other.write_bytes(data)
        picture=self.folder/"image.png"
        image=QImage(16,16,QImage.Format_RGB32)
        image.fill(Qt.blue)
        image.save(str(picture))
        mime=QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(p)) for p in (picture,other)])
        drag=QDragEnterEvent(QPoint(15,15),Qt.CopyAction,mime,Qt.LeftButton,Qt.NoModifier)
        QApplication.sendEvent(host,drag)
        self.assertTrue(drag.isAccepted())
        drop=QDropEvent(QPointF(15,15),Qt.CopyAction,mime,Qt.LeftButton,Qt.NoModifier)
        QApplication.sendEvent(host,drop)
        self.assertTrue(drop.isAccepted())
        self.assertEqual(len(app.editors),3)
        view=host.current()
        # Qt routes Explorer drops through child surfaces as well as through the host.
        single=QMimeData()
        single.setUrls([QUrl.fromLocalFile(str(picture))])
        for surface in (view.canvas.viewport(),host.tabs[host.index()].tabBar(),app.panel):
            count=len(app.editors)
            event=QDragEnterEvent(QPoint(5,5),Qt.CopyAction,single,Qt.LeftButton,Qt.NoModifier)
            QApplication.sendEvent(surface,event)
            self.assertTrue(event.isAccepted(),surface)
            event=QDropEvent(QPointF(5,5),Qt.CopyAction,single,Qt.LeftButton,Qt.NoModifier)
            QApplication.sendEvent(surface,event)
            self.assertEqual(len(app.editors),count+1,surface)
            app.editors[-1].close()
        for n in (2,3,4):
            view.spreads.button(n).click()
            self.assertEqual(len(view.overview.tiles),n)
        def wheel(canvas,dy):
            pos=canvas.viewport().rect().center()
            event=QWheelEvent(pos,canvas.viewport().mapToGlobal(pos),QPoint(),QPoint(0,dy),
                              Qt.NoButton,Qt.NoModifier,Qt.ScrollUpdate,False)
            QApplication.sendEvent(canvas.viewport(),event)
        wheel(view.overview,-120)
        self.assertEqual(view.page_index,4)
        self.assertEqual(len(view.overview.tiles),1)
        with patch("fastcapture.documents.pdf_viewer.QMessageBox.warning",side_effect=lambda _,t,m:self.fail(t+" "+m)):
            view.open_object_editor()
        editor=view.draw_window
        wheel(editor.canvas,120)
        self.assertEqual(editor.page,3)
        editor.pages("blank")
        self.assertEqual(editor.source.count,6)
        editor.history(False)
        self.assertEqual(editor.source.count,5)
        editor.history(True)
        editor.accept()
        self.assertEqual(view.source.count,6)
        view.history(False)
        self.assertEqual(view.source.count,5)
        view.history(True)
        path=self.folder/"result.pdf"
        with patch("fastcapture.documents.pdf_viewer.QFileDialog.getSaveFileName",return_value=(str(path),"")):
            self.assertTrue(view.save())
        self.assertEqual(PdfSource(path).count,6)
        self.assertEqual(PdfSource(other).count,5)
        count=len(app.editors)
        view.change(view.image.copy(0,0,240,360),[])
        self.assertEqual(len(app.editors),count)
        self.assertEqual(view.source.qt.pagePointSize(view.page_index),QSizeF(120,180))
        view.history(False)
        self.assertEqual(view.revision,view.saved)
        for doc in list(app.editors):doc.close()

    def test_default_bitmap_pages_cancel_apply_and_history(self):
        from PySide6.QtGui import QPainter
        from fastcapture.documents.pdf_page_editor import PdfPageEditor
        data=page_command(self.data,0,"blank")
        data=put_text(data,1,"Untouched",(20,40))
        data=page_command(data,1,"blank")
        # A direct /Contents array reaches the same Apply, undo and save path as production files.
        from pypdf.generic import ArrayObject, NameObject
        writer=PdfWriter(clone_from=io.BytesIO(data))
        page=writer.pages[0]
        old=page["/Contents"]
        page[NameObject("/Contents")]=ArrayObject(old if isinstance(old,ArrayObject) else [page.raw_get("/Contents")])
        data=pdf_bytes(writer)
        self.path.write_bytes(data)
        app=Controller(True)
        view=app.open_path(self.path)
        self.addCleanup(app.host.hide)
        for apply in (False,True):
            with patch("fastcapture.documents.pdf_viewer.QMessageBox.warning",side_effect=lambda _,t,m:self.fail(t+" "+m)):
                view.open_draw()
            window=view.draw_window
            self.assertIsInstance(window,PdfPageEditor)
            self.assertEqual(window.ink.base.width(),1250)
            image=window.ink.base.copy()
            with QPainter(image) as painter:
                painter.fillRect(80,80,80,80,Qt.blue)
            window.ink.change([],base=image)
            window.pager.setValue(3)
            window.ink.change([],base=window.ink.base.copy(0,0,625,800))
            canvas=window.ink.canvas.viewport()
            pos=canvas.rect().center()
            wheel=QWheelEvent(pos,canvas.mapToGlobal(pos),QPoint(),QPoint(0,240),
                              Qt.NoButton,Qt.NoModifier,Qt.ScrollUpdate,False)
            QApplication.sendEvent(canvas,wheel)
            self.assertEqual(window.page,0)
            self.assertEqual(window.ink.base.pixelColor(110,110),QColor(Qt.blue))
            view.navigate(1)
            if apply:
                window.workbench.buttons["save"].click()
            else:
                window.reject()
                self.assertEqual(view.source.data,data)
                view.navigate(-1)
        self.assertEqual(view.page_index,0)
        self.assertFalse(view.source.text(0).strip())
        self.assertIn("Untouched",view.source.text(1))
        self.assertEqual(view.source.qt.pagePointSize(2).width(),150)
        target=self.folder/"bitmap.pdf"
        with patch("fastcapture.documents.pdf_viewer.QFileDialog.getSaveFileName",return_value=(str(target),"")):
            self.assertTrue(view.save())
        self.assertEqual(PdfSource(target).render(0,72).pixelColor(26,26),QColor(Qt.blue))
        self.assertEqual(self.path.read_bytes(),data)
        view.history(False)
        self.assertIn("Original",view.source.text(0))
        view.history(True)
        self.assertEqual(view.revision,view.saved)
        view.open_draw()
        version=view.document_version
        view.draw_window.accept()
        self.assertEqual(view.document_version,version)
        view.close()

    def test_raster_replacement_with_shared_content_streams(self):
        from pypdf.generic import ArrayObject, DecodedStreamObject, NameObject
        from fastcapture.documents.pdf_content import raster_pages
        writer=PdfWriter()
        key=NameObject("/Contents")
        def stream(commands):
            obj=DecodedStreamObject()
            obj.set_data(commands)
            return writer._add_object(obj)
        blue=stream(b"0 0 1 rg 0 0 60 60 re f\n")
        private=stream(b"% private-old-page-content\n")
        shared_array=writer._add_object(ArrayObject([blue]))
        for contents in (ArrayObject([private,blue]),shared_array,shared_array,blue,blue,None):
            page=writer.add_blank_page(60,60)
            if contents is not None:
                page[key]=contents
        original=PdfSource(pdf_bytes(writer))
        image=QImage(60,60,QImage.Format_RGB32)
        image.fill(Qt.red)
        changed=(0,1,3,5)
        output=raster_pages(original.data,((i,image,None) for i in changed))
        self.assertNotIn(b"private-old-page-content",output)
        result=PdfSource(output)
        self.assertEqual(result.count,6)
        for i in range(6):
            if i in changed:
                self.assertEqual(result.render(i,72).pixelColor(30,30),QColor(Qt.red))
            else:
                self.assertEqual(original.render(i,72).pixelColor(30,30),QColor(Qt.blue))
                self.assertEqual(result.render(i,72),original.render(i,72))

    def test_page_editor_preserves_concurrent_browser_changes(self):
        app=Controller(True)
        view=app.open_path(self.path)
        self.addCleanup(app.host.hide)
        view.open_draw()
        window=view.draw_window
        original=window.ink.base
        window.ink.change([],base=original.copy(0,0,625,800))
        other=view.image.copy()
        other.fill(Qt.red)
        view.change(other,[])
        window.accept()
        copy=app.host.current()
        self.assertIsNot(copy,view)
        self.assertEqual(view.image.pixelColor(0,0),QColor(Qt.red))
        self.assertEqual(copy.source.qt.pagePointSize(0).width(),150)
        self.assertEqual(len(app.editors),2)

    def test_inline_browser_rotation_targets_current_pdf_page(self):
        self.path.write_bytes(page_command(self.data,0,"blank"))
        app=Controller(True)
        view=app.open_path(self.path)
        self.addCleanup(app.host.hide)
        view.set_spread(2)
        view.commands.rotate()
        self.assertIs(view.rotation_preview.parentWidget(),view.overview.viewport())
        view.rotation_preview.angle.setValue(45)
        view.navigate(1)
        self.assertIsNone(view.rotation_preview)
        view.commands.rotate()
        view.rotation_preview.angle.setValue(90)
        view.rotation_preview.apply()
        self.assertEqual(view.source.qt.pagePointSize(1),QSizeF(400,300))
        self.assertIn("Original",view.source.text(0))
        view.history(False)
        self.assertEqual(view.source.qt.pagePointSize(1),QSizeF(300,400))

    def test_spread_renders_at_device_resolution_and_zoom(self):
        from PySide6.QtCore import QSize,QRect
        from PySide6.QtGui import QAction
        from fastcapture.documents.pdf_edit_ui import SpreadPage
        self.path.write_bytes(page_command(self.data,0,"blank"))
        app=Controller(True)
        view=app.open_path(self.path)
        self.addCleanup(app.host.hide)
        view.set_spread(2)
        overview=view.overview
        QApplication.processEvents()
        self.assertTrue(overview.tile_cache)
        before=overview.page_scale()
        action=next(a for a in view.findChildren(QAction) if a.text()=="300%")
        action.trigger()
        QApplication.processEvents()
        self.assertGreater(overview.page_scale(),before)
        self.assertAlmostEqual(overview.page_scale(),3)
        self.assertTrue(any(h>720 for _,w,h,x,y in overview.tile_cache))
        size=QSize(1200,1600)
        clip=QRect(115,115,200,160)
        page=next(item for item in overview.scene().items() if isinstance(item,SpreadPage) and item.index==0)
        tile=page.render_tile(size,clip)
        self.assertEqual(tile,page.render_tile(size,QRect(QPoint(),size)).copy(clip))
        self.assertTrue(any(tile.pixelColor(x,y).value()<64 for x in range(0,200,4) for y in range(0,160,4)))
        view.close()

