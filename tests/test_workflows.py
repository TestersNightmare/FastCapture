"""Regression checks for user-visible gestures, editing and desktop integration."""
import base64
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import Qt,QPointF,QPoint,QEvent,QSettings,QRect,QByteArray,QIODevice,QBuffer
from PySide6.QtGui import QImage,QColor,QWheelEvent,QPainter
from PySide6.QtWidgets import QApplication
from PySide6.QtNetwork import QNetworkReply
from PySide6.QtTest import QTest
from fastcapture.capture.capture import overlap
from fastcapture.documents.document import flatten,save_file,load_file
from fastcapture.app.application import Controller
from fastcapture.integrations.ocr import OcrDialog

class Workflows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])
        cls.dir = tempfile.TemporaryDirectory()
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat,QSettings.Scope.UserScope,cls.dir.name)
        cls.qt.setOrganizationName("FastCaptureTests")
        cls.qt.setApplicationName("FastCaptureTests")
        cls.qt.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.root = Path(self.dir.name)
        self.control = Controller(viewer_only=True)
        self.image = QImage(300,220,QImage.Format.Format_RGB32)
        self.image.fill(QColor("white"))

    def tearDown(self):
        for ed in self.control.editors[:]:
            ed.saved = ed.revision
            ed.close()
        self.control.panel.close()
        self.qt.processEvents()

    def wheel(self,ed,delta,ctrl=False):
        view = ed.canvas.viewport()
        point = view.rect().center()
        ev = QWheelEvent(QPointF(point),QPointF(view.mapToGlobal(point)),QPoint(),QPoint(0,delta),Qt.MouseButton.NoButton,
                         Qt.KeyboardModifier.ControlModifier if ctrl else Qt.KeyboardModifier.NoModifier,
                         Qt.ScrollPhase.NoScrollPhase,False)
        self.qt.sendEvent(view,ev)

    def test_viewer_wheel(self):
        for n in (1,10,2):
            save_file(self.root/f"样图 {n}.png",self.image,[])
        self.control.open_path(self.root/"样图 2.png")
        ed = self.control.editors[0]
        self.qt.processEvents()
        self.wheel(ed,-60)
        self.assertEqual(ed.path.name,"样图 2.png")
        self.wheel(ed,-60)
        self.assertEqual(ed.path.name,"样图 10.png")
        self.wheel(ed,120)
        self.assertEqual(ed.path.name,"样图 2.png")
        zoom = ed.canvas.transform().m11()
        self.wheel(ed,120,True)
        self.assertGreater(ed.canvas.transform().m11(),zoom)
        self.wheel(ed,-120,True)
        self.assertAlmostEqual(ed.canvas.transform().m11(),zoom)
        self.assertEqual(ed.path.name,"样图 2.png")

    def test_annotation_undo_project_and_crop(self):
        ed = self.control.edit(self.image)
        self.qt.processEvents()
        ed.tool("arrow")
        view = ed.canvas.viewport()
        a,b = (ed.canvas.mapFromScene(QPointF(x,y)) for x,y in [(20,20),(130,80)])
        QTest.mousePress(view,Qt.MouseButton.LeftButton,pos=a)
        QTest.mouseMove(view,b)
        QTest.mouseRelease(view,Qt.MouseButton.LeftButton,pos=b)
        self.assertEqual(len(ed.marks),1)
        self.assertEqual(ed.canvas.tool,"move")
        self.assertEqual(view.cursor().shape(),Qt.CursorShape.ArrowCursor)
        path = self.root/"标注.fcimg"
        save_file(path,ed.image,ed.marks)
        base,marks = load_file(path)
        self.assertEqual(marks,ed.marks)
        self.assertNotEqual(flatten(base,marks),base)
        ed.history(False)
        self.assertFalse(ed.marks)
        ed.history(True)
        self.assertEqual(ed.marks,marks)
        ed.apply_area("crop",QRect(5,5,42,58))
        self.assertEqual((ed.image.width(),ed.image.height()),(42,58))
        ed.history(False)
        self.assertEqual(ed.image.size(),self.image.size())

    def test_scroll_overlap_and_pdf(self):
        for y in range(self.image.height()):
            with QPainter(self.image) as p:
                p.setPen(QColor.fromRgb((y*855991)%0xffffff))
                p.drawLine(0,y,299,y)
        a,b = self.image.copy(0,0,300,140), self.image.copy(0,53,300,140)
        self.assertEqual(overlap(a,a),0)
        self.assertEqual(overlap(a,b),53)
        pdf = self.root/"multi.pdf"
        self.control.pdf(str(pdf),[a,b])
        self.assertTrue(pdf.read_bytes().startswith(b"%PDF"))
        self.assertIn(b"/Count 2",pdf.read_bytes())

    def test_draw_workspace_commit_cancel_and_export(self):
        from fastcapture.editor.drawing import DrawDialog
        ed = self.control.edit(self.image)
        self.qt.processEvents()
        states = []
        def paint(accept):
            self.assertIsNone(self.qt.activeModalWidget())
            window = ed.draw_window
            dialog = window.ink
            states.append(isinstance(dialog,DrawDialog))
            dialog.buttons["rect"].click()
            dialog.tool_actions["rounded"].trigger()
            dialog.filled.setChecked(True)
            view = dialog.canvas.viewport()
            a,b = (dialog.canvas.mapFromScene(QPointF(x,y)) for x,y in [(12,12),(110,90)])
            QTest.mousePress(view,Qt.MouseButton.LeftButton,pos=a)
            QTest.mouseMove(view,b)
            QTest.mouseRelease(view,Qt.MouseButton.LeftButton,pos=b)
            states.append(len(dialog.marks))
            dialog.accept() if accept else dialog.reject()
        ed.draw_action.trigger()
        paint(False)
        self.assertEqual(ed.marks,[])
        self.assertEqual(ed.undo_stack,[])
        ed.draw_action.trigger()
        paint(True)
        self.assertEqual(states,[True,1,True,1])
        self.assertEqual(ed.marks[0]["kind"],"rounded")
        path=self.root/"绘图.fcimg"
        save_file(path,ed.image,ed.marks)
        bg,marks=load_file(path)
        self.assertEqual(marks,ed.marks)
        self.assertEqual(flatten(bg,marks),ed.rendered())
        self.assertEqual(ed.rendered().pixelColor(40,40).name(),"#ffe574")
        ed.history(False)
        self.assertFalse(ed.marks)

    def test_capture_saves_without_a_browser_and_keeps_failed_edits(self):
        from fastcapture.viewer.viewer import EditingWindow
        from datetime import datetime
        QSettings().setValue("files/directory",str(self.root))
        written=[]
        mark=dict(kind="rect",points=[[12,14],[52,55]],width=2,color="#006633",fill="#ffe574")
        with patch.object(self.control,"track") as track,patch.object(self.control,"edit",side_effect=AssertionError("unexpected browser")):
            for destination in ("编辑器","绘图"):
                with patch("fastcapture.documents.document.datetime") as clock:
                    clock.now.return_value=datetime(2026,12,7,12,34,56)
                    self.control.output(self.image,destination)
                dialog=track.call_args.args[0]
                self.assertIsInstance(dialog,EditingWindow)
                self.assertTrue(dialog.capture)
                self.assertTrue(dialog.editor.header.isHidden())
                dialog.ink.change([mark],0)
                with patch("fastcapture.documents.document.save_file",side_effect=OSError),patch("fastcapture.editor.editor.QMessageBox.warning"):
                    dialog.ink.ok.click()
                self.assertEqual(dialog.result(),0)
                self.assertEqual(dialog.ink.marks,[mark])
                with patch("fastcapture.editor.editor.QFileDialog.getSaveFileName",side_effect=AssertionError):
                    dialog.ink.actions["保存绘图"].trigger()
                self.assertEqual(dialog.result(),1)
                path=dialog.editor.path
                written.append(path.name)
                image,marks=load_file(path)
                self.assertFalse(marks)
                self.assertEqual(image.pixelColor(30,30),QColor("#ffe574"))
            self.assertEqual(written,["2026.12.07_12.34.56.png","2026.12.07_12.34.56_01.png"])
            self.assertIsNone(self.control.host)
            self.assertFalse(self.control.editors)

    def test_draw_objects_fill_erase_and_handles(self):
        from fastcapture.editor.drawing import DrawDialog,bucket_mark
        dialog=DrawDialog(self.image,[])
        dialog.show()
        self.qt.processEvents()
        canvas=dialog.canvas
        def drag(a,b):
            a,b=[canvas.mapFromScene(QPointF(*v)) for v in (a,b)]
            QTest.mousePress(canvas.viewport(),Qt.MouseButton.LeftButton,pos=a)
            QTest.mouseMove(canvas.viewport(),b)
            QTest.mouseRelease(canvas.viewport(),Qt.MouseButton.LeftButton,pos=b)
        dialog.choose("doublearrow")
        drag((30,30),(100,100))
        self.assertEqual(canvas.tool,"move")
        self.assertEqual(canvas.viewport().cursor().shape(),Qt.CursorShape.ArrowCursor)
        self.assertEqual(canvas.selected,0)
        dialog.choose("move")
        drag((60,60),(70,70))
        drag((110,110),(150,100))
        self.assertEqual(dialog.marks[0]["points"],[[40,40],[150,100]])
        dialog.opacity.setValue(55)
        self.assertEqual(dialog.marks[0]["opacity"],55)
        dialog.object_action("copy")
        self.assertEqual(len(dialog.marks),2)
        dialog.history(False)
        self.assertEqual(len(dialog.marks),1)
        dialog.choose("polygon")
        for x,y in [(60,10),(110,10),(80,45)]:
            QTest.mouseClick(canvas.viewport(),Qt.MouseButton.LeftButton,pos=canvas.mapFromScene(QPointF(x,y)))
        QTest.keyClick(canvas,Qt.Key.Key_Return)
        self.assertEqual(len(dialog.marks[-1]["points"]),3)
        self.assertEqual(canvas.tool,"move")
        mark=bucket_mark(self.image,[0,0],QColor("blue"))
        dialog.change([mark])
        dialog.choose("eraser")
        dialog.stroke_width.setValue(10)
        drag((25,20),(25,90))
        rendered=flatten(self.image,dialog.marks)
        self.assertEqual(rendered.pixelColor(25,40).alpha(),0)
        self.assertEqual(rendered.pixelColor(70,70).name(),"#0000ff")
        path=self.root/"绘图像素效果.fcimg"
        save_file(path,self.image,dialog.marks)
        self.assertEqual(flatten(*load_file(path)),rendered)
        dialog.reject()

    def test_scroll_sticky_header_and_footer(self):
        from fastcapture.capture.capture import match_scroll
        frame = self.image.copy(0,0,300,150)
        samples=[]
        for offset in (0,33):
            sample=frame.copy()
            with QPainter(sample) as p:
                p.fillRect(0,0,300,18,QColor("gray"))
                p.fillRect(0,130,300,20,QColor("black"))
                for y in range(18,130):
                    if (y+offset)%13<3:
                        p.fillRect(8,y,12+(y+offset)%70,1,QColor("black"))
            samples.append(sample)
        shift,cut=match_scroll(*samples)
        self.assertEqual(shift,33)
        self.assertGreaterEqual(cut,18)
        self.assertLess(cut+shift,130)

    def test_ocr_response_and_input(self):
        dlg = OcrDialog(self.image,None)
        with patch("fastcapture.integrations.ocr.config",return_value=("","gemini-flash-latest","简体中文")):
            dlg.run()
        self.assertTrue(dlg.go.isEnabled())
        class Response(QBuffer):
            def error(self):
                return QNetworkReply.NetworkError.NoError
        response = Response()
        response.setData(QByteArray(json.dumps({"candidates":[{"content":{"parts":[{"text":"你好\nFastCapture"}]}}]}).encode()))
        response.open(QIODevice.OpenModeFlag.ReadOnly)
        dlg.reply = response
        dlg.done_request()
        self.assertEqual(dlg.output.toPlainText(),"你好\nFastCapture")
        dlg.close()

    def test_screenshot_recognition_and_translation_submit_once(self):
        import json
        from PySide6.QtCore import QObject,Signal
        requests=[]
        class Reply(QBuffer):
            finished=Signal()
            def error(self):
                return QNetworkReply.NetworkError.NoError
        class Network(QObject):
            def post(self,request,data):
                body=json.loads(bytes(data))
                requests.append((request.url().toString(),body))
                result="Hello\nworld" if "generationConfig" not in body else json.dumps({"original":"Hello\nworld","translation":"你好\n世界"})
                reply=Reply(self)
                reply.setData(json.dumps({"candidates":[{"content":{"parts":[{"text":result}]}}]}).encode())
                reply.open(QIODevice.OpenModeFlag.ReadOnly)
                return reply
        with patch("fastcapture.integrations.ocr.config",return_value=("unit-test-key","model-test","简体中文")),patch("fastcapture.integrations.ocr.QNetworkAccessManager",Network):
            for index,mode in enumerate(("ocr","translate"),1):
                self.control.acquired(mode,(self.image,self.image.rect()))
                self.qt.processEvents()
                dlg=self.control.aux[-1]
                self.assertEqual(len(requests),index)
                self.assertEqual(len(self.control.editors),0)
                dlg.run()
                dlg.reply.finished.emit()
                self.assertEqual(dlg.output.toPlainText(),"Hello\nworld")
                self.assertEqual(len(requests),index)
                self.assertTrue(requests[-1][0].endswith("/model-test:generateContent"))
                pic=requests[-1][1]["contents"][0]["parts"][1]["inline_data"]
                self.assertEqual(QImage.fromData(base64.b64decode(pic["data"])).size(),self.image.size())
                if mode=="translate":
                    self.assertEqual(dlg.translated.toPlainText(),"你好\n世界")
                else:
                    self.assertIsNone(dlg.translated)
                dlg.hide()
                dlg.show()
                self.qt.processEvents()
                self.assertEqual(len(requests),index)
                dlg.close()

    def test_shell_registration(self):
        import fastcapture.integrations.windows as windows
        from unittest.mock import MagicMock
        writes = []
        class Key(str):
            def __enter__(self): return self
            def __exit__(self,*args): pass
        with patch.object(windows.winreg,"CreateKey",side_effect=lambda _,p:Key(p)), \
             patch.object(windows.winreg,"SetValueEx",side_effect=lambda k,n,_,t,v:writes.append((str(k),n,v))), \
             patch.object(windows.C.windll.shell32,"SHChangeNotify"):
            with patch.object(windows,"restore_content_thumbnails") as migrate:
                windows.register_viewer({".png",".jpg",".jpeg",".jfif",".gif",".bmp",".svg",".webp",".tiff"})
            migrate.assert_called_once_with()
        self.assertFalse(any(k.endswith(windows._THUMBNAIL) for k,n,v in writes))
        associations = {n:v for k,n,v in writes if k.endswith(r"\FileAssociations")}
        for ext in (".png",".jpg",".gif",".bmp",".svg",".webp"):
            prog = "FastCapture.Image" + ext
            self.assertEqual(associations[ext], prog)
            base = "Software\\Classes\\" + prog
            resource = windows.FORMAT_ART[ext[1:]][0]
            server = "Software\\Classes\\CLSID\\" + windows.thumbnail_class(100) + r"\InprocServer32"
            library = next(v for k,n,v in writes if k==server and n=="")
            self.assertIn((base + r"\DefaultIcon", "", f'"{library}",-{resource}'), writes)
        self.assertEqual(associations[".jfif"], associations[".jpeg"])
        self.assertEqual(associations[".jpeg"], associations[".jpg"])
        self.assertEqual(associations[".tiff"], "FastCapture.Image")
        command = next(v for k,n,v in writes if k.endswith(r"\shell\open\command"))
        self.assertTrue(command.endswith(' "%1"'))
        self.assertFalse(any("UserChoice" in k for k,n,v in writes))

    def test_upgrade_shared_file_art(self):
        import fastcapture.integrations.windows as windows
        exe = Path(sys.executable).resolve()
        command = f'"{exe}" "%1"'
        registry = {
            windows._SHARED_PROG + r"\shell\open\command": command,
            windows._OPEN_WITH + r"\shell\open\command": r'"D:\Other\FastCapture.exe" "%1"'
        }
        def write(key, name, value):
            if not name:
                registry[key] = value
        with patch.object(windows,"restore_content_thumbnails") as migrate, \
             patch.object(windows.sys, "frozen", True, create=True), \
             patch.object(Path, "is_file", return_value=True), \
             patch.object(windows, "_shell_default", side_effect=registry.get), \
             patch.object(windows, "_shell_write", side_effect=write) as writes, \
             patch.object(windows.C.windll.shell32, "SHChangeNotify") as notify:
            windows.refresh_viewer_art()
            self.assertEqual(registry[windows._SHARED_PROG + r"\DefaultIcon"], "%1")
            self.assertEqual(registry[windows._SHARED_PROG + r"\ShellEx\IconHandler"], windows.thumbnail_class(100))
            self.assertFalse(any(key.startswith(windows._OPEN_WITH + r"\ShellEx") for key in registry))
            writes.reset_mock()
            windows.refresh_viewer_art()
            writes.assert_not_called()
            notify.assert_called_once()
            self.assertEqual(migrate.call_count,2)
            self.assertFalse(any(key.endswith(windows._THUMBNAIL) for key in registry))

    def test_restore_content_thumbnails(self):
        import fastcapture.integrations.windows as windows
        from unittest.mock import MagicMock
        def path(name): return windows._SHARED_PROG + name + windows._THUMBNAIL
        registry={path(".png"):{"":windows.thumbnail_class(104).lower()},
                  path(".jpg"):{"":windows.thumbnail_class(103),"other":"keep"},
                  path(".bmp"):{"":"third-party"},
                  path(""):{"":windows.thumbnail_class(100)}}
        def open_key(root,key,*_):
            self.assertEqual(root,windows.winreg.HKEY_CURRENT_USER)
            if key not in registry: raise FileNotFoundError()
            handle=MagicMock()
            handle.__enter__.return_value=key
            return handle
        def query(key,name):
            if name not in registry[key]: raise FileNotFoundError()
            return registry[key][name],windows.winreg.REG_SZ
        with patch.object(windows.winreg,"OpenKey",side_effect=open_key), \
             patch.object(windows.winreg,"QueryValueEx",side_effect=query), \
             patch.object(windows.winreg,"QueryInfoKey",side_effect=lambda k:(0,len(registry[k]),0)), \
             patch.object(windows.winreg,"DeleteValue",side_effect=lambda k,n:registry[k].pop(n)), \
             patch.object(windows.winreg,"DeleteKey",side_effect=lambda root,k:registry.pop(k)), \
             patch.object(windows.C.windll.shell32,"SHChangeNotify") as notify:
            self.assertTrue(windows.restore_content_thumbnails())
            self.assertEqual(registry,{path(".jpg"):{"other":"keep"},path(".bmp"):{"":"third-party"}})
            self.assertFalse(windows.restore_content_thumbnails())
            notify.assert_called_once()

    def test_smart_edit_new_tab_and_retry(self):
        from PySide6.QtCore import QObject,Signal,QTimer
        from fastcapture.documents.document import png
        from fastcapture.integrations.smart_edit import ImageEditDialog
        from fastcapture.integrations.gemini_settings import GeminiSettings,image_model
        src=self.control.edit(self.image,[dict(kind="rect",points=[[10,10],[40,40]],width=4,color="#ff0000")])
        before=png(src.rendered())
        output=QImage(32,18,QImage.Format_RGB32)
        output.fill(Qt.GlobalColor.blue)
        requests=[]
        class Reply(QBuffer):
            finished=Signal()
            def error(self): return QNetworkReply.NetworkError.NoError
            def abort(self): self.finished.emit()
        class Network(QObject):
            def post(self,request,data):
                requests.append((request.url().toString(),json.loads(bytes(data))))
                reply=Reply(self)
                part={"inlineData":{"mimeType":"image/png","data":base64.b64encode(png(output)).decode()}}
                reply.setData(json.dumps({"candidates":[{"content":{"parts":[dict(part,thought=True),part]}}]}).encode())
                reply.open(QIODevice.ReadOnly)
                return reply
        QSettings().setValue("gemini/imageModel","qa-image-model")
        model=GeminiSettings()
        from PySide6.QtWidgets import QLabel
        self.assertFalse(any("改图" in label.text() for label in model.findChildren(QLabel)))
        model.key.setText("test-key")
        with patch("fastcapture.integrations.gemini_settings._session_key",""):
            model.accept()
            self.assertEqual(image_model(),"qa-image-model")
        def submit():
            dlg=QApplication.activeModalWidget()
            dlg.prompt.setPlainText("把背景改成蓝色")
            dlg.submit.click()
            dlg.send()
            dlg.reply.finished.emit()
        with patch("fastcapture.integrations.smart_edit.config",return_value=("test-key","unused","中文")),patch("fastcapture.integrations.smart_edit.QNetworkAccessManager",Network):
            QTimer.singleShot(10,submit)
            src.smart_edit()
            result=self.control.host.current()
            self.assertIsNot(result,src)
            self.assertIsNone(result.path)
            self.assertEqual(result.image.pixelColor(0,0),output.pixelColor(0,0))
            self.assertEqual(png(src.rendered()),before)
            self.assertEqual(len(requests),1)
            url,body=requests[0]
            self.assertTrue(url.endswith("/qa-image-model:generateContent"))
            parts=body["contents"][0]["parts"]
            self.assertEqual(parts[0]["text"],"把背景改成蓝色")
            self.assertEqual(base64.b64decode(parts[1]["inline_data"]["data"]),before)
            dlg=ImageEditDialog(self.image,src)
            dlg.prompt.setPlainText("测试")
            dlg.send()
            dlg.reply.close()
            dlg.reply.setData(b'{}')
            dlg.reply.open(QIODevice.ReadOnly)
            dlg.reply.finished.emit()
            self.assertTrue(dlg.submit.isEnabled())
            self.assertIsNone(dlg.result_image)
            dlg.send()
            dlg.reject()
            self.assertIsNone(dlg.reply)

    def test_menu_width_and_checked_background(self):
        from fastcapture.app.application import STYLES
        from PySide6.QtWidgets import QMenu,QSystemTrayIcon
        m=QMenu()
        m.setStyleSheet(STYLES)
        current=m.addAction("当前")
        current.setCheckable(True)
        current.setChecked(True)
        m.addAction("其他")
        small=m.sizeHint().width()
        # The longest label and the shortcut column must both participate in layout.
        current.setText("按当前显示比例打开图片")
        wide=m.sizeHint().width()
        self.assertGreater(wide,small)
        current.setShortcut("Ctrl+Shift+F12")
        self.assertGreater(m.sizeHint().width(),wide)
        m.resize(m.sizeHint())
        row=m.actionGeometry(current)
        image=m.grab().toImage()
        self.assertEqual(image.pixelColor(row.left()+2,row.center().y()),m.palette().highlight().color())
        self.assertEqual(image.pixelColor(row.right()-2,row.center().y()),m.palette().highlight().color())
        m.close()
        with patch.object(self.control.tray_menu,"popup") as popup:
            self.control.tray.activated.emit(QSystemTrayIcon.ActivationReason.Context)
            popup.assert_called_once()

    def test_panel_menu_about_and_exit(self):
        from fastcapture.app.application import STYLES
        from PySide6.QtWidgets import QMessageBox
        menu=self.control.tray_menu
        menu.setStyleSheet(STYLES)
        pref,keys,about,help_entry,leave=menu.actions()[-5:]
        self.assertEqual([a.text() for a in (pref,keys,help_entry,about,leave)],
                         ["关闭按钮行为","自定义快捷键…","编辑器操作说明","关于","退出 FastCapture"])
        self.assertIs(pref.menu(),self.control.panel.window_menu)
        with patch.object(QMessageBox,"about") as show_about,patch.object(QApplication,"quit") as quit_app:
            self.control.panel.choose_window_action("minimize")
            about.trigger()
            show_about.assert_called_once()
            quit_app.assert_not_called()
            leave.trigger()
            quit_app.assert_called_once()
            self.assertEqual(QSettings().value("panel/windowAction"),"minimize")
        menu.resize(menu.sizeHint())
        menu.setActiveAction(leave)
        image=menu.grab().toImage()
        row=menu.actionGeometry(leave)
        def red(x,y):
            color=image.pixelColor(x,y)
            return color.red()>180 and color.red()-color.green()>80
        for action in (about,leave):
            bounds=menu.actionGeometry(action)
            self.assertFalse(any(red(x,y) for x in range(bounds.left(),bounds.right())
                                 for y in range(bounds.top(),bounds.bottom())))
        for action in (keys,about):
            bounds=menu.actionGeometry(action)
            self.assertEqual(image.pixelColor(bounds.right()-2,bounds.center().y()),menu.palette().base().color())
        self.assertEqual(image.pixelColor(row.right()-2,row.center().y()),menu.palette().light().color())

    def test_panel_button_sizes_and_five_row_grip(self):
        from PySide6.QtWidgets import QToolButton
        panel=self.control.panel
        grip=panel.grip
        for vertical in (False,True):
            panel.vertical=vertical
            panel.show()
            # Each pixel belongs to exactly one target, including at uneven scales.
            for side in (18,25,33,38,72):
                panel.cell_size=side
                panel.realign()
                self.qt.processEvents()
                length=panel.controls.width() if vertical else panel.controls.height()
                # Rotating the toolbar must preserve the compact strip and fit the icon.
                self.assertEqual(panel.controls.height() if vertical else panel.controls.width(),14)
                self.assertLessEqual(panel.window_button.iconSize().width(),min(14,round(length/3)))
                for pos in range(length):
                    point=QPoint(pos,1) if vertical else QPoint(1,pos)
                    expected=panel.window_button if pos<round(length/3) else (
                        panel.grip if pos<round(2*length/3) else panel.scale_grip)
                    self.assertIs(panel.controls.childAt(point),expected)
            # The compact action must not consume a regular tool cell or cover the drag dots.
            tools=panel.findChildren(QToolButton,options=Qt.FindChildOption.FindDirectChildrenOnly)
            self.assertEqual(tools,panel.buttons)
            self.assertEqual(len(tools),11)
            for button in tools:
                self.assertEqual(button.size(),tools[0].size())
                self.assertEqual(button.iconSize(),tools[0].iconSize())
            self.assertLess(panel.window_button.width(),tools[0].width())
            self.assertEqual(panel.window_button.pos(),QPoint(0,0))
            self.assertEqual(grip.pos(),QPoint(round(length/3),0) if vertical else QPoint(0,round(length/3)))
            self.assertFalse(grip.geometry().intersects(panel.window_button.geometry()))
            image=grip.grab().toImage().scaled(grip.size())
            rows=[any(image.pixelColor(x,y)!=image.pixelColor(0,y) for x in range(image.width()))
                  for y in range(image.height())]
            cols=[any(image.pixelColor(x,y)!=image.pixelColor(x,0) for y in range(image.height()))
                  for x in range(image.width())]
            groups=lambda occupied:sum(on and not prev for on,prev in zip(occupied,[False]+occupied))
            self.assertEqual((groups(cols),groups(rows)),(5,2) if vertical else (2,5))

    def test_drag_to_scale_panel(self):
        from fastcapture.app.application import Panel
        p=self.control.panel
        p.show()
        area=p.screen_for_panel().availableGeometry()
        p.move(area.center()-p.rect().center())
        def drag(delta):
            grip=p.scale_grip
            start=grip.rect().center()
            end=grip.mapToGlobal(start)+delta
            QTest.mousePress(grip,Qt.LeftButton,pos=start)
            QTest.mouseMove(grip,grip.mapFromGlobal(end))
            QTest.mouseRelease(grip,Qt.LeftButton,pos=grip.mapFromGlobal(end))
            self.qt.processEvents()
            self.assertTrue(area.contains(p.geometry()))
        drag(QPoint(60,0))
        self.assertEqual(p.cell_size,38)
        self.assertEqual(p.buttons[0].iconSize().width(),30)
        p.configure(vertical=True)
        p.edge="bottom"
        p.realign()
        drag(QPoint(0,-48))
        self.assertEqual(p.cell_size,42)
        self.assertEqual(p.geometry().bottom(),area.bottom())
        p.configure(auto_hide=True)
        p.collapse()
        p.reveal()
        self.assertEqual(p.buttons[0].width(),42)
        self.assertEqual(p.window_button.width(),14)
        p.configure(vertical=False)
        p.edge="right"
        p.realign()
        drag(QPoint(-48,0))
        self.assertEqual(p.cell_size,46)
        self.assertEqual(p.geometry().right(),area.right())
        drag(QPoint(0,-8))
        self.assertEqual(p.cell_size,38)
        restored=Panel(self.control)
        self.assertEqual(restored.buttons[0].width(),38)
        self.assertEqual(restored.window_button.height(),13)
        restored.close()

    def test_window_button_minimize_restore_and_close(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QSystemTrayIcon,QMessageBox
        from fastcapture.app.application import Panel
        with patch("fastcapture.integrations.windows.Hotkeys"),patch.object(QApplication,"quit") as quit_app:
            self.control.show_panel()
            panel=self.control.panel
            menu=panel.window_menu
            self.assertIsNone(panel.window_button.menu())
            self.assertEqual(panel.controls.layout().indexOf(panel.window_button),0)
            self.assertEqual(panel.controls.layout().indexOf(panel.grip),1)
            self.assertEqual(panel.controls.layout().indexOf(panel.scale_grip),2)
            self.assertEqual(panel.grip.toolTip(),"拖动面板")
            self.assertEqual([a.text() for a in menu.actions()],["最小化到托盘","关闭 FastCapture"])
            def choose(index):
                point=menu.actionGeometry(menu.actions()[index]).center()
                QTest.mouseClick(menu,Qt.MouseButton.LeftButton,pos=point)
            QSettings().remove("panel/windowAction")
            QTimer.singleShot(30,menu.close)
            QTest.mouseClick(panel.window_button,Qt.MouseButton.LeftButton)
            self.assertIsNone(QSettings().value("panel/windowAction"))
            QTimer.singleShot(30,lambda:choose(0))
            QTest.mouseClick(panel.window_button,Qt.MouseButton.LeftButton)
            self.assertFalse(panel.isVisible())
            self.assertEqual(QSettings().value("panel/windowAction"),"minimize")
            self.assertTrue(panel.window_choices["minimize"].isChecked())
            self.assertIn(menu.menuAction(),self.control.menu.actions())
            self.control.tray.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)
            self.assertTrue(panel.isVisible())
            with patch.object(menu,"exec",side_effect=AssertionError("重复显示首次选择")):
                QTest.mouseClick(panel.window_button,Qt.MouseButton.LeftButton)
            self.assertFalse(panel.isVisible())
            self.control.show_panel()
            ed=self.control.edit(self.image)
            self.assertIn(menu.menuAction(),self.control.host.caption.settings_button.menu().actions())
            panel.window_choices["close"].trigger()
            self.assertTrue(panel.window_choices["close"].isChecked())
            self.assertFalse(panel.window_choices["minimize"].isChecked())
            quit_app.assert_not_called()
            with patch.object(QMessageBox,"exec",return_value=QMessageBox.StandardButton.Cancel):
                QTest.mouseClick(panel.window_button,Qt.MouseButton.LeftButton)
                self.assertTrue(ed.isVisible())
                quit_app.assert_not_called()
                self.assertEqual(QSettings().value("panel/windowAction"),"close")
            restored=Panel(self.control)
            self.assertEqual(restored.window_default,"close")
            self.assertIsNone(restored.window_button.menu())
            self.assertTrue(restored.window_choices["close"].isChecked())
            with patch.object(QMessageBox,"exec",return_value=QMessageBox.StandardButton.Discard):
                restored.show()
                QTest.mouseClick(restored.window_button,Qt.MouseButton.LeftButton)
                quit_app.assert_called_once()
            restored.close()
            self.control.tray.hide()

if __name__=="__main__":
    unittest.main()

