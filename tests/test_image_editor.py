"""Pixel and interaction checks for the editor's public menus and clipboard shortcuts."""
from pathlib import Path
from unittest.mock import patch
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import Qt,QPoint,QRect,QRectF,QSettings,QPointF
from PySide6.QtGui import QImage,QColor,QPainter,QPainterPath
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from fastcapture.app.application import Controller
from fastcapture.editor.selection import rectangle
from fastcapture.documents.document import save_file,load_file,flatten
from fastcapture.editor.drawing import DrawDialog
from fastcapture.editor.edit_clipboard import OBJECT,write_pixels
import fastcapture.editor.image_effects as fx

class RegionGeometryTests(unittest.TestCase):
    def test_moving_a_contour_preserves_pixels_and_holes_until_copy(self):
        from types import SimpleNamespace
        from fastcapture.editor.drawing_layers import selection_layer,transform_layer
        from fastcapture.documents.document import region_path
        from PySide6.QtGui import QTransform
        image=fx.surface(90,60,"transparent")
        with QPainter(image) as painter:
            painter.fillRect(0,0,30,60,QColor(236,44,10,120))
        path=QPainterPath()
        path.addEllipse(QRectF(4,4,24,32))
        path.addRect(QRectF(12,16,5,6))
        layer=selection_layer([],path)
        self.assertNotIn("png",layer)
        canvas=SimpleNamespace(region_layer=layer)
        delta=QTransform.fromTranslate(38,3)
        base,layers,index,moved=transform_layer(canvas,image,[layer],path,delta,False)
        self.assertEqual(region_path(layers[index]),moved)
        self.assertEqual(flatten(base,layers),image)
        self.assertFalse(moved.contains(QPointF(52,21)))
        with tempfile.TemporaryDirectory() as folder:
            project=Path(folder)/"selection.fcimg"
            save_file(project,base,layers)
            _,stored=load_file(project)
            self.assertEqual(region_path(stored[index]),moved)
        base,copies,index,_=transform_layer(canvas,image,[layer],path,delta,True)
        self.assertEqual(copies[index]["kind"],"bitmap")
        self.assertEqual(flatten(base,copies).pixelColor(50,16),image.pixelColor(12,13))
        self.assertEqual(flatten(base,copies).pixelColor(52,21).alpha(),0)


class EditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
        cls.tmp=tempfile.TemporaryDirectory()
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat,QSettings.Scope.UserScope,cls.tmp.name)
        cls.app.setOrganizationName("FastCaptureEditorTests")
        cls.app.setApplicationName("EditorTests")
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.control=Controller(viewer_only=True)
        self.image=fx.surface(100,100,"white")
        with QPainter(self.image) as p:
            p.fillRect(15,15,70,70,QColor("red"))
        self.ed=self.control.edit(self.image)
        self.control.host.activateWindow()
        self.assertTrue(QTest.qWaitForWindowActive(self.control.host))
        self.ed.canvas.setFocus()
        self.app.processEvents()

    def tearDown(self):
        for doc in list(self.control.editors):
            doc.saved=doc.revision
            doc.close()
        self.control.panel.close()
        self.app.processEvents()

    def key(self,key,mod=Qt.KeyboardModifier.ControlModifier,target=None):
        QTest.keyClick(target or self.ed.canvas,key,mod)
        self.app.processEvents()

    def menu_action(self,section,*names):
        menu=self.ed.sections[section]
        for name in names:
            act=next(a for a in menu.actions() if a.text()==name)
            menu=act.menu()
        return act

    def test_default_image_pointer_and_selection_blur_preview(self):
        from fastcapture.editor.edit_dialogs import Parameters
        ed=self.ed
        c=ed.canvas
        view=c.viewport()
        start=c.mapFromScene(QPointF(8,8))
        end=c.mapFromScene(QPointF(49,46))
        # Send native Qt hover events without moving the user's physical pointer.
        from PySide6.QtCore import QEvent
        from PySide6.QtGui import QMouseEvent
        def hover(point):
            event=QMouseEvent(QEvent.MouseMove,QPointF(point),QPointF(view.mapToGlobal(point)),Qt.NoButton,Qt.NoButton,Qt.NoModifier)
            QApplication.sendEvent(view,event)
        hover(start)
        self.assertEqual(view.cursor().shape(),Qt.CursorShape.ArrowCursor)
        hover(QPoint(2,2))
        self.assertEqual(view.cursor().shape(),Qt.CursorShape.ArrowCursor)
        def drag():
            QTest.mousePress(view,Qt.MouseButton.LeftButton,pos=start)
            QTest.mouseMove(view,end)
            QTest.mouseRelease(view,Qt.MouseButton.LeftButton,pos=end)
        drag()
        self.assertEqual(c.mask.boundingRect().toAlignedRect(),QRect(8,8,41,38))
        c.set_mask()
        before=ed.rendered().convertToFormat(fx.ARGB)
        action=self.menu_action("特效","模糊 / 马赛克…")
        before_steps=len(ed.undo_stack)
        snapshots=[]
        def preview(dialog):
            self.assertTrue(c.preview_active)
            modes=dialog.controls["mode"]
            self.assertTrue(modes.exclusive())
            self.assertEqual(modes.button(0).size(),modes.button(1).size())
            self.assertEqual([b.text() for b in modes.buttons()],["平滑模糊","马赛克"])
            modes.button(1).click()
            self.assertFalse(modes.button(0).isChecked())
            dialog.controls["intensity"].setValue(17)
            QTest.qWait(160)
            shown=c.item.pixmap().toImage().convertToFormat(fx.ARGB)
            self.assertEqual(ed.rendered().convertToFormat(fx.ARGB),before)
            self.assertEqual(len(ed.undo_stack),before_steps)
            self.assertNotEqual(shown,before)
            self.assertEqual(shown.copy(QRect(50,0,50,100)),before.copy(QRect(50,0,50,100)))
            snapshots.append(shown)
            return len(snapshots)==2
        with patch.object(Parameters,"exec",preview):
            action.trigger()
            self.assertTrue(ed.commands.pending_effect)
            QTest.keyClick(c,Qt.Key_Escape)
            self.assertFalse(ed.commands.pending_effect)
            action.trigger()
            drag()
            self.assertEqual(len(snapshots),1)
            self.assertEqual(c.item.pixmap().toImage().convertToFormat(fx.ARGB),before)
            self.assertEqual(len(ed.undo_stack),before_steps)
            action.trigger()
        self.assertEqual(ed.rendered().convertToFormat(fx.ARGB),snapshots[1])
        self.assertEqual(len(ed.undo_stack),before_steps+1)
        ed.history(False)
        self.assertEqual(ed.rendered().convertToFormat(fx.ARGB),before)

    def test_zero_width_marquee_preserves_selected_pixels_and_export(self):
        c=self.ed.canvas
        c.set_mask(rectangle(QRect(20,20,50,40)))
        frame=self.image.copy()
        with QPainter(frame) as painter:
            c.drawForeground(painter,c.sceneRect())
        self.assertNotEqual(frame.pixelColor(5,5),self.image.pixelColor(5,5))
        self.assertEqual(frame.pixelColor(35,34),self.image.pixelColor(35,34))
        self.assertTrue(all(frame.pixel(x,20)==self.image.pixel(x,20) for x in range(25,39)))
        self.assertEqual(self.ed.rendered(),self.image)

    def test_shift_drag_regular_polygon_and_status_fields(self):
        from math import hypot
        ed,c=self.ed,self.ed.canvas
        ed.tools["select_polygon"].trigger()
        for name,count in (("自由多边形",6),("三角形",3),("五边形",5)):
            button=next(b for b in ed.polygon_buttons.buttons() if b.text()==name)
            QTest.mouseClick(button,Qt.LeftButton)
            a,b=(c.mapFromScene(QPointF(*point)) for point in [(10,10),(80,40)])
            QTest.mousePress(c.viewport(),Qt.LeftButton,Qt.ShiftModifier,a)
            QTest.mouseRelease(c.viewport(),Qt.LeftButton,Qt.ShiftModifier,b)
            polygon=c.mask.toFillPolygon()
            lengths=[hypot(q.x()-p.x(),q.y()-p.y()) for p,q in zip(polygon,list(polygon)[1:])]
            self.assertEqual(len(lengths),count)
            self.assertAlmostEqual(min(lengths),max(lengths),places=4)
            self.assertEqual(c.polygon_preset,name)
        self.assertLess(ed.polygon_controls.geometry().right(),ed.hint.x())
        self.assertLess(ed.hint.geometry().right(),ed.label.x())
        self.assertIn("100 × 100 px",ed.label.text())
        self.assertIn("文件大小：未保存",ed.label.text())

    def test_repeat_shape_radius_and_polygon_presets(self):
        ed,c=self.ed,self.ed.canvas
        def drag(x,y,w,h):
            a=c.mapFromScene(QPointF(x,y))
            b=c.mapFromScene(QPointF(x+w,y+h))
            QTest.mousePress(c.viewport(),Qt.LeftButton,pos=a)
            QTest.mouseMove(c.viewport(),b)
            QTest.mouseRelease(c.viewport(),Qt.LeftButton,pos=b)
        ed.tools["select_ellipse"].trigger()
        for x in (5,52):
            drag(x,10,32,40)
            self.assertEqual(c.tool,"move")
            self.assertFalse(c.mask.contains(QPointF(x+1,11)))
            self.assertTrue(c.mask.contains(QPointF(x+16,30)))
        ed.tools["select_round"].trigger()
        self.assertTrue(ed.round_controls.isVisible())
        drag(5,8,40,40)
        ed.radius_slider.setValue(0)
        self.assertTrue(c.mask.contains(QPointF(7,10)))
        ed.radius_slider.setValue(100)
        self.assertFalse(c.mask.contains(QPointF(7,10)))
        ed.tools["select_polygon"].trigger()
        self.assertFalse(ed.round_controls.isVisible())
        self.assertTrue(ed.polygon_controls.isVisible())
        outlines=[]
        for button in ed.polygon_buttons.buttons()[1:]:
            c.set_mask()
            button.click()
            drag(10,15,65,55)
            self.assertEqual(c.tool,"move")
            self.assertTrue(c.mask.contains(QPointF(43,42)))
            self.assertEqual(c.mask.boundingRect().toAlignedRect(),QRect(10,15,65,55))
            self.assertNotIn(c.mask,outlines)
            outlines.append(QPainterPath(c.mask))
        other=self.control.edit(self.image)
        self.assertEqual(other.canvas.tool,"select_polygon")
        self.assertEqual(other.canvas.polygon_preset,"五角星")
        self.assertEqual(other.radius_slider.value(),100)
        other.saved=other.revision
        other.close()
        self.app.processEvents()
        c.set_mask()
        ed.polygon_buttons.buttons()[0].click()
        for x,y in ((5,5),(70,10),(40,70)):
            QTest.mouseClick(c.viewport(),Qt.LeftButton,pos=c.mapFromScene(QPointF(x,y)))
        QTest.keyClick(c,Qt.Key_Return)
        self.assertTrue(c.mask.contains(QPointF(35,25)))

    def test_rotation_grid_only_on_canvas(self):
        action=self.menu_action("编辑","任意角度旋转…")
        action.trigger()
        preview=self.ed.rotation_preview
        self.assertTrue(preview.grid.isChecked())
        preview.angle.setValue(15)
        self.assertEqual(self.ed.rendered(),self.image)
        QTest.keyClick(preview.angle,Qt.Key_Escape)
        self.assertFalse(self.ed.undo_stack)
        action.trigger()
        preview=self.ed.rotation_preview
        preview.angle.setValue(15)
        QTest.mouseClick(preview.ok,Qt.LeftButton)
        self.assertEqual(len(self.ed.undo_stack),1)
        self.assertEqual(self.ed.rendered(),fx.rotate(self.image,15,"#00000000",False))

    def test_spotlight_canvas_preview_cancel_and_commit(self):
        from fastcapture.editor.edit_dialogs import Parameters
        from PySide6.QtWidgets import QDialogButtonBox
        ed,c=self.ed,self.ed.canvas
        action=self.menu_action("特效","聚光灯…")
        action.trigger()
        self.assertEqual(ed.commands.pending_effect,"spotlight")
        QTest.keyClick(c,Qt.Key_Escape)
        self.assertIsNone(ed.commands.pending_effect)
        mask=rectangle(QRect(28,28,30,30))
        c.set_mask(mask)
        before=ed.rendered().convertToFormat(fx.ARGB)
        snapshots=[]
        def adjust(dialog):
            dialog.show()
            self.app.processEvents()
            buttons=dialog.findChild(QDialogButtonBox)
            self.assertGreater(buttons.button(QDialogButtonBox.Ok).x(),buttons.button(QDialogButtonBox.Cancel).x())
            self.assertTrue(buttons.button(QDialogButtonBox.Ok).isDefault())
            dialog.controls["darkness"].setValue(70)
            QTest.qWait(170)
            shown=c.item.pixmap().toImage().convertToFormat(fx.ARGB)
            self.assertEqual(shown.pixelColor(40,40),before.pixelColor(40,40))
            self.assertNotEqual(shown.pixelColor(5,5),before.pixelColor(5,5))
            self.assertFalse(ed.undo_stack)
            snapshots.append(shown)
            return len(snapshots)==2
        with patch.object(Parameters,"exec",adjust),patch("fastcapture.editor.editor_commands.QMessageBox.warning") as warnings:
            action.trigger()
            self.assertEqual(c.item.pixmap().toImage().convertToFormat(fx.ARGB),before)
            action.trigger()
        warnings.assert_not_called()
        self.assertEqual(ed.rendered().convertToFormat(fx.ARGB),snapshots[-1])
        self.assertEqual(len(ed.undo_stack),1)

    def test_resized_preview_restores_canvas_geometry_on_cancel(self):
        from fastcapture.editor.edit_dialogs import ResizeDialog
        c=self.ed.canvas
        geometry=c.sceneRect()
        transform=c.transform()
        def resize(dialog):
            dialog.preset(200,True)
            QTest.qWait(170)
            self.assertEqual(c.sceneRect().size(),geometry.size()*2)
            self.assertEqual(c.item.pixmap().width(),self.image.width()*2)
            return False
        with patch.object(ResizeDialog,"exec",resize):
            self.menu_action("编辑","调整图片大小…").trigger()
        self.assertEqual(c.sceneRect(),geometry)
        self.assertEqual(c.transform(),transform)
        self.assertFalse(self.ed.undo_stack)

    def test_pdf_rotate_and_resize_controls(self):
        from fastcapture.editor.edit_dialogs import ResizeDialog
        from fastcapture.viewer.viewer import EditingWindow
        from PySide6.QtWidgets import QMenu
        dialog=EditingWindow(self.ed)
        self.addCleanup(dialog.close)
        dialog.switch(0)
        ed=dialog.editor
        menus={m.title():m for m in dialog.palette_dock.findChildren(QMenu)}
        exports=[a.text() for a in menus["输出"].actions()]
        self.assertTrue(all(any(label in text for text in exports) for label in ("导出 PDF","多图转 PDF","纵向拼图","横向拼图")))
        turns=[next(a for a in menus["大小与旋转"].actions() if a.text().split("\t")[0]==name)
               for name in ("逆时针旋转","顺时针旋转","旋转 180°","水平翻转","垂直翻转")]
        self.assertNotIn("画布与条带",[a.text() for a in ed.sections["编辑"].actions()])
        source=fx.surface(13,19,"blue")
        source.setPixelColor(0,0,QColor("red"))
        ed.change(source,[])
        for action,corner in zip(turns,[(0,12),(18,0),(12,18),(12,0),(0,18)]):
            action.trigger()
            self.assertEqual(ed.image.pixelColor(*corner),QColor("red"))
            ed.history(False)
        def resize(d):
            self.assertEqual(d.dimensions(),(13,19))
            from PySide6.QtWidgets import QPushButton,QMenu
            self.assertTrue(d.boxes[0][0].isEnabled())
            self.assertFalse(d.boxes[1][0].isEnabled())
            d.findChildren(QMenu)[0].actions()[0].trigger()
            self.assertEqual(d.dimensions()[0],640)
            next(b for b in d.findChildren(QPushButton) if b.text()=="200%").click()
            self.assertEqual(d.size_readouts[1][0].text(),"26 × 38")
            self.assertEqual(d.dimensions(),(26,38))
            d.lock.setChecked(False)
            d.boxes[1][1].setValue(100)
            self.assertEqual(d.dimensions(),(26,19))
            return True
        with patch.object(ResizeDialog,"exec",resize):
            next(a for a in menus["大小与旋转"].actions() if a.text().startswith("调整图片大小")).trigger()
        self.assertEqual((ed.image.width(),ed.image.height()),(26,19))

    def test_menu_effects_colors_geometry_and_numeric_controls(self):
        from fastcapture.editor.edit_dialogs import Parameters
        from PySide6.QtWidgets import QSlider
        ed=self.ed
        def confirm(dialog):
            self.assertTrue(ed.canvas.preview_active)
            for key,caption,kind,data in dialog.fields:
                if kind!="number" or data[2]-data[1]>4096:
                    continue
                box=dialog.controls[key]
                slider=box.parentWidget().findChild(QSlider)
                self.assertEqual(slider.accessibleName(),caption)
                self.assertEqual(slider.value(),box.value())
                slider.setValue(min(slider.maximum(),slider.value()+1))
                self.assertEqual(slider.value(),box.value())
                box.setValue(data[0])
                self.assertEqual(slider.value(),box.value())
            return True
        groups=[("特效",(),[a.text() for a in ed.sections["特效"].actions()]),
                ("颜色",(),["调整颜色…","调整光照…"]),
                ("颜色",("减少颜色",),[f"{n} 色" for n in (2,4,8,16,32,64,128,256)]),
                ("编辑",(),["旋转 180°","顺时针旋转","逆时针旋转","水平翻转","垂直翻转","任意角度旋转…","背景色转透明…","添加题注…","添加日期时间戳…"])]
        with patch.object(Parameters,"exec",confirm),patch("fastcapture.editor.editor_commands.QMessageBox.warning") as warning:
            for section,path,names in groups:
                for name in names:
                    with self.subTest(section=section,item=name):
                        ed.canvas.set_mask(rectangle(QRect(15,15,45,40)))
                        action=self.menu_action(section,*path,name)
                        self.assertTrue(action.isEnabled())
                        action.trigger()
                        if name=="任意角度旋转…":
                            ed.rotation_preview.angle.setValue(15)
                            ed.rotation_preview.apply()
                        warning.assert_not_called()
                        self.assertTrue(ed.undo_stack)
                        self.assertFalse(ed.rendered().isNull())
                        self.menu_action("编辑","撤销").trigger()
                        self.assertEqual(ed.rendered(),self.image)

    def test_browser_png_to_ico_sizes_and_transparency(self):
        import struct
        from PySide6.QtCore import QSize
        from PySide6.QtGui import QImage, QImageReader
        from fastcapture.documents.ico_codec import write_icon
        from fastcapture.documents.ico_export import IconSizeDialog
        from PySide6.QtWidgets import QFileDialog,QToolButton,QDialog
        source=Path(self.tmp.name)/"icon.source.PNG"
        image=QImage(80,40,QImage.Format_ARGB32)
        image.fill(QColor(200,30,10,128))
        self.assertTrue(image.save(str(source),"PNG"))
        self.control.open_path(source)
        viewer=self.control.host.current()
        tool=next(b for b in viewer.command_bar.findChildren(QToolButton) if b.text()=="工具")
        action=next(a for a in tool.menu().actions() if a.text()=="格式转换…")
        before=source.read_bytes()
        for preset,side in ((16,16),(32,32),(256,256),(0,37)):
            def select_size(dialog):
                self.assertEqual(dialog.side.value(),32)
                widths={b.width() for b in dialog.group.buttons()}
                self.assertEqual(len(widths),1)
                dialog.group.button(preset).click()
                self.assertEqual(dialog.side.isEnabled(),not preset)
                if not preset:
                    dialog.side.setValue(side)
                    dialog.group.button(16).click()
                    dialog.group.button(0).click()
                self.assertEqual(dialog.side.value(),side)
                return QDialog.Accepted
            with patch.object(IconSizeDialog,"exec",select_size),patch.object(QFileDialog,"exec",return_value=QDialog.Accepted):
                action.trigger()
            target=source.with_name(f"icon.source-{side}.ico")
            ico=target.read_bytes()
            self.assertEqual(struct.unpack_from("<HHH",ico),(0,1,1))
            w,h,_,_,planes,bits,length,offset=struct.unpack_from("<BBBBHHII",ico,6)
            self.assertEqual((w or 256,h or 256,planes,bits,length+offset),(side,side,1,32,len(ico)))
            decoded=QImageReader(str(target),"ico".encode()).read()
            self.assertEqual(decoded.size(),QSize(side,side))
            self.assertEqual(decoded.pixelColor(0,0).alpha(),0)
            self.assertEqual(decoded.pixelColor(side//2,side//2).alpha(),128)
        self.assertEqual(source.read_bytes(),before)
        self.assertEqual(viewer.path,source)
        for invalid in (0,257):
            with self.assertRaises(ValueError):write_icon(image,source,(invalid,))
        self.assertEqual(source.read_bytes(),before)

    def test_ico_from_other_tab_and_cancel(self):
        from fastcapture.documents.ico_export import export_png_icon,IconSizeDialog
        from PySide6.QtWidgets import QFileDialog,QDialog
        parent=Path(self.tmp.name)
        target=parent/"external.png"
        self.image.save(str(target))
        self.ed.path=parent/"unrelated.jpg"
        with patch.object(QFileDialog,"getOpenFileName",return_value=(str(target),"PNG")),patch.object(IconSizeDialog,"exec",return_value=QDialog.Rejected),patch.object(QFileDialog,"exec") as save:
            export_png_icon(self.ed)
            save.assert_not_called()
        with patch.object(QFileDialog,"getOpenFileName",return_value=(str(target),"PNG")),patch.object(IconSizeDialog,"exec",return_value=QDialog.Accepted),patch.object(QFileDialog,"exec",return_value=QDialog.Accepted):
            export_png_icon(self.ed)
        self.assertTrue(target.with_name("external-32.ico").exists())
        self.assertEqual(self.ed.path,parent/"unrelated.jpg")

    def test_menu_file_tools_tabs_and_zoom(self):
        from PySide6.QtWidgets import QFileDialog
        ed=self.ed
        root=Path(self.tmp.name)
        # The plain Save command now uses the capture timestamp and the configured directory.
        self.control.host.settings.setValue("files/directory",str(root))
        with patch.object(QFileDialog,"getSaveFileName",side_effect=AssertionError):
            self.menu_action("文件","保存").trigger()
        png_file=ed.path
        self.assertEqual(png_file.parent,root)
        self.assertRegex(png_file.name,r"^\d{4}\.\d{2}\.\d{2}_\d{2}\.\d{2}\.\d{2}(?:_\d+)?\.png$")
        self.assertEqual(flatten(*load_file(png_file)).convertToFormat(fx.ARGB),ed.rendered().convertToFormat(fx.ARGB))
        for name,suffix in [("另存为…",".bmp"),("保存可编辑工程…",".fcimg")]:
            path=root/("menu"+suffix)
            with patch.object(QFileDialog,"getSaveFileName",return_value=(str(path),"")):
                self.menu_action("文件",name).trigger()
            self.assertEqual(flatten(*load_file(path)).convertToFormat(fx.ARGB),ed.rendered().convertToFormat(fx.ARGB))
        for name in ["导出 PDF…","多图转 PDF…","纵向拼图…","横向拼图…"]:
            path=root/(name[:2]+".pdf")
            files=[str(png_file),str(root/"menu.bmp")]
            with patch.object(QFileDialog,"getOpenFileNames",return_value=(files,"")),patch.object(QFileDialog,"getSaveFileName",return_value=(str(path),"")):
                self.menu_action("工具",name).trigger()
            if "PDF" in name:
                self.assertTrue(path.read_bytes().startswith(b"%PDF"))
            else:
                other=self.control.host.current()
                self.assertEqual((other.image.width(),other.image.height()),(100,200) if name.startswith("纵") else (200,100))
                other.saved=other.revision
                other.close()
        self.menu_action("标签","在新标签页中复制").trigger()
        self.assertIsNot(self.control.host.current(),ed)
        self.assertEqual(self.control.host.current().rendered(),ed.rendered())
        for zoom in range(2,10):
            self.menu_action("查看",f"{100*zoom}%").trigger()
            self.assertAlmostEqual(ed.canvas.transform().m11(),zoom)
        self.menu_action("查看","实际大小").trigger()
        self.assertEqual(ed.canvas.transform().m11(),1)

    def test_capture_settings_help_and_external_menu_routes(self):
        from fastcapture.editor.edit_dialogs import Parameters
        # Exercise the real actions while substituting only external destinations.
        cases=["活动窗口","窗口截图","矩形区域","手绘区域","全屏","滚动窗口","固定区域","截图识字","上次区域"]
        with patch.object(self.control,"capture_from_editor") as capture:
            for name,mode in zip(cases,["active","window","region","free","screen","scroll","fixed","ocr","repeat"]):
                self.menu_action("捕捉",name).trigger()
                capture.assert_called_with(mode)
        def set_delay(dialog):
            dialog.controls["delay"].setValue(7)
            return True
        with patch.object(Parameters,"exec",set_delay):
            self.menu_action("捕捉","延时秒数…").trigger()
        self.assertEqual(self.control.delay,7)
        with patch("fastcapture.integrations.gemini_settings.GeminiSettings.exec",return_value=0) as settings:
            self.menu_action("工具","Gemini 设置…").trigger()
            settings.assert_called_once()
        with patch("fastcapture.app.application.QMessageBox.information") as help_box:
            next(a for a in self.control.tray_menu.actions() if a.text()=="编辑器操作说明").trigger()
            help_box.assert_called_once()
        with patch("fastcapture.integrations.integration.send_to") as destination:
            # Editor construction binds the destination callback to each menu action.
            self.ed=self.control.edit(self.image)
            for name in ["Word","Excel","PowerPoint","OneNote","Outlook","外部编辑器"]:
                self.menu_action("工具","发送到 "+name+"…").trigger()
                destination.assert_called_with(self.ed,self.ed.rendered(),name)
        with patch("fastcapture.editor.editor.PrintDialog.exec",return_value=1),patch("fastcapture.editor.editor.paint_pages") as print_job:
            self.menu_action("工具","打印…").trigger()
            self.assertEqual(print_job.call_args.args[1],[self.ed.rendered()])

    def test_ellipse_cut_paste_in_place_undo(self):
        c=self.ed.canvas
        self.ed.tool("select_ellipse")
        a,b=[c.mapFromScene(QPointF(v,v)) for v in (20,60)]
        QTest.mousePress(c.viewport(),Qt.MouseButton.LeftButton,pos=a)
        QTest.mouseMove(c.viewport(),b)
        QTest.mouseRelease(c.viewport(),Qt.MouseButton.LeftButton,pos=b)
        self.assertEqual(c.tool,"move")
        self.assertEqual(c.viewport().cursor().shape(),Qt.CursorShape.ArrowCursor)
        self.assertEqual(c.mask.boundingRect().toAlignedRect(),QRect(20,20,40,40))
        selected_layers=list(self.ed.marks)
        self.key(Qt.Key.Key_X)
        clip=QImage.fromData(QApplication.clipboard().mimeData().data("image/png"))
        self.assertEqual(clip.size().width(),40)
        self.assertEqual(clip.pixelColor(0,0).alpha(),0)
        self.assertEqual(self.ed.rendered().pixelColor(40,40).alpha(),0)
        self.assertEqual(self.ed.rendered().pixelColor(20,20),QColor("red"))
        self.key(Qt.Key.Key_D)
        self.key(Qt.Key.Key_V,Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(self.ed.marks[-1]["points"][0],[20,20])
        self.assertEqual(self.ed.rendered().pixelColor(40,40),QColor("red"))
        self.key(Qt.Key.Key_Z)
        self.assertEqual(self.ed.marks[-1]['kind'],'cutmask')
        self.key(Qt.Key.Key_Z)
        self.assertEqual(self.ed.marks,selected_layers)
        self.assertEqual(self.ed.rendered(),self.image)

    def test_whole_image_and_external_png_paste(self):
        self.key(Qt.Key.Key_C)
        self.assertEqual(QApplication.clipboard().image(),self.image)
        self.assertEqual(self.ed.revision,0)
        QApplication.clipboard().setText("keep previous clipboard")
        cut=self.ed.commands.clip_actions[0]
        self.assertFalse(cut.isEnabled())
        cut.trigger()
        self.key(Qt.Key.Key_X)
        self.ed.commands.copy(True)
        self.assertEqual(self.ed.image,self.image)
        self.assertEqual(self.ed.revision,0)
        self.assertFalse(self.ed.undo_stack)
        self.assertEqual(QApplication.clipboard().text(),"keep previous clipboard")
        patch=fx.surface(4,6,"#8040aa20")
        QApplication.clipboard().setImage(patch)
        self.ed.canvas.set_mask(rectangle(QRect(7,9,20,20)))
        self.key(Qt.Key.Key_V)
        self.assertEqual(self.ed.marks[-1]["points"],[[7,9],[11,15]])
        self.assertEqual(self.ed.canvas.selected,0)
        saved=Path(self.tmp.name)/"paste.fcimg"
        save_file(saved,self.ed.image,self.ed.marks)
        self.assertEqual(flatten(*load_file(saved)),self.ed.rendered())

    def test_cut_preserves_selected_pixels_if_clipboard_rejects_write(self):
        self.ed.canvas.set_mask(rectangle(QRect(10,10,40,30)))
        with patch("fastcapture.editor.editor_commands.write_pixels",return_value=False):
            self.menu_action("编辑","剪切").trigger()
        self.assertEqual(self.ed.image,self.image)
        self.assertFalse(self.ed.undo_stack)
        self.assertIn("剪贴板",self.ed.statusBar().currentMessage())

    def test_draw_structured_clipboard(self):
        obj=dict(kind="arrow",points=[[10,20],[55,65]],width=3,color="#486f80",text="")
        d=DrawDialog(self.image,[obj],self.ed)
        d.show()
        d.activateWindow()
        d.choose("move")
        d.canvas.selected=0
        self.app.processEvents()
        self.key(Qt.Key.Key_X,target=d.canvas)
        self.assertFalse(d.marks)
        mime=QApplication.clipboard().mimeData()
        self.assertTrue(mime.hasFormat(OBJECT))
        self.assertTrue(mime.hasImage())
        self.key(Qt.Key.Key_V,Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.ShiftModifier,d.canvas)
        self.assertEqual(d.marks,[obj])
        d.restyle(color="#000000")
        self.assertEqual(d.marks[0]["color"],"#000000")
        d.reject()
        self.assertFalse(self.ed.marks)

    def test_workspace_copy_move_history(self):
        host=self.control.host
        self.ed.commands.apply_effect("negative",{})
        host.transfer([self.ed],2,True)
        copied=host.current()
        self.assertIsNot(self.ed,copied)
        self.assertEqual(copied.image,self.ed.image)
        copied.history(False)
        self.assertFalse(copied.undo_stack)
        host.transfer([self.ed],1,False)
        self.ed.history(False)
        self.assertEqual(self.ed.image,self.image)
        self.assertNotEqual(self.ed.image,copied.image)
        host.switch(2)
        self.assertIs(host.current(),copied)

    def test_shortcuts_copy_between_tabs_and_move_paste(self):
        ed=self.ed
        ed.canvas.set_mask(rectangle(QRect(21,25,9,11)))
        self.key(Qt.Key.Key_C)
        other=self.control.edit(fx.surface(100,100,"transparent"))
        self.app.processEvents()
        self.key(Qt.Key.Key_V,Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.ShiftModifier,other.canvas)
        self.assertEqual(other.marks[0]["points"],[[21,25],[30,36]])
        self.assertFalse(ed.marks)
        a,b=[other.canvas.mapFromScene(QPointF(x,y)) for x,y in [(25,30),(45,43)]]
        QTest.mousePress(other.canvas.viewport(),Qt.MouseButton.LeftButton,pos=a)
        QTest.mouseMove(other.canvas.viewport(),b)
        QTest.mouseRelease(other.canvas.viewport(),Qt.MouseButton.LeftButton,pos=b)
        self.assertEqual(other.marks[0]["points"],[[41,38],[50,49]])
        self.assertEqual(other.rendered().pixelColor(44,40),QColor("red"))
        self.key(Qt.Key.Key_Z,target=other.canvas)
        self.assertEqual(other.marks[0]["points"][0],[21,25])

    def test_cut_preserves_existing_annotation_and_project(self):
        obj=dict(kind="curvetext",points=[[3,3],[3,3]],width=2,color="#123456",text="Test 测试",font_size=16,bend=65)
        self.ed.change(self.image,[obj])
        self.assertNotEqual(self.ed.rendered(),self.image)
        self.ed.canvas.set_mask(rectangle(QRect(30,30,10,10)))
        self.ed.commands.copy(True)
        self.assertEqual(self.ed.marks[0],obj)
        self.assertEqual(self.ed.rendered().pixelColor(33,33).alpha(),0)
        path=Path(self.tmp.name)/"cut.fcimg"
        save_file(path,self.ed.image,self.ed.marks)
        self.assertEqual(flatten(*load_file(path)),self.ed.rendered())

    def test_geometry_and_effect_dialog_renderers(self):
        v=dict(border=2,tear=3,fade=2,top=True,right=False,bottom=False,left=True,
               border_color="black",background="transparent",depth=3,soft=2,darkness=60)
        edge=fx.edge(self.image,v)
        self.assertEqual(edge.width(),115)
        reflection=fx.reflection(self.image,dict(size=40,gap=6,opacity=60,background="transparent"))
        self.assertEqual(reflection.height(),146)
        self.assertEqual(reflection.pixelColor(20,103).alpha(),0)
        self.assertGreater(reflection.pixelColor(20,106).alpha(),reflection.pixelColor(20,145).alpha())
        q=rectangle(QRect(20,20,30,30))
        spot=fx.spotlight(self.image,q,dict(darkness=40,gray=True,blur=0,feather=0))
        self.assertEqual(spot.pixelColor(30,30),QColor("red"))
        self.assertNotEqual(spot.pixelColor(10,10),QColor("white"))

    def test_mask_crop_and_effects(self):
        self.ed.canvas.set_mask(rectangle(QRect(20,20,10,20)))
        self.ed.commands.apply_effect("negative",{})
        self.assertEqual(self.ed.image.pixelColor(20,20),QColor("cyan"))
        self.assertEqual(self.ed.image.pixelColor(19,20),QColor("red"))
        self.ed.commands.crop()
        self.assertEqual(self.ed.image.rect(),QRect(0,0,10,20))
        self.ed.history(False)
        self.assertEqual(self.ed.canvas.mask.boundingRect().toAlignedRect(),QRect(20,20,10,20))
        for kind,params in [("gray",{}),("sepia",{}),("sketch",{}),("oil",{"radius":2}),("sharpen",{"radius":2,"amount":80}),("blur",{"mode":"平滑模糊","intensity":7}),("colors",{"red":-10}),("light",{"shadows":-10})]:
            with self.subTest(kind=kind):
                img=fx.effect(self.image,kind,params)
                self.assertEqual(img.size(),self.image.size())
                self.assertNotEqual(img.convertToFormat(fx.ARGB),self.image)

    def test_transparency_color_count_geometry(self):
        source=fx.surface(20,10,"transparent")
        with QPainter(source) as p:
            for x in range(20):
                p.fillRect(x,0,1,9,QColor.fromRgb(x*10,15,48,200))
        self.assertEqual(fx.native(source,"count",{}),20)
        limited=fx.effect(source,"reduce",{"limit":4})
        self.assertLessEqual(fx.native(limited,"count",{}),4)
        self.assertEqual(limited.pixelColor(4,0).alpha(),200)
        keyed=fx.transparent_color(source,source.pixelColor(3,0),1)
        self.assertEqual(keyed.pixelColor(3,0).alpha(),0)
        self.assertEqual(keyed.pixelColor(5,0).alpha(),200)
        bigger=fx.strip(source,True,True,3,5,"green")
        restored=fx.strip(bigger,True,False,3,5,"transparent")
        self.assertEqual(restored,source)
        self.assertEqual(fx.rotate(source,90,"transparent",False).size(),source.size().transposed())

if __name__=="__main__":
    unittest.main()
