"""Regression coverage for real tool gestures and the shared annotation stack."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6.QtCore import QPoint, QPointF, QSettings, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from fastcapture.documents.document import flatten, load_file, save_file
from fastcapture.editor.drawing import DrawDialog, SOLID_TOOLS
from fastcapture.editor.drawing_layers import hit_layers
from fastcapture.ui.ui_theme import apply_theme


class EditorLayerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if QApplication.instance() is None:
            cls.qt = QApplication([])
            cls.prefs = TemporaryDirectory()
            cls.addClassCleanup(cls.prefs.cleanup)
            QSettings.setDefaultFormat(QSettings.IniFormat)
            QSettings.setPath(QSettings.IniFormat,QSettings.UserScope,cls.prefs.name)
            cls.qt.setOrganizationName("FastCaptureTests")
            cls.qt.setApplicationName("LayerPanel")

    def setUp(self):
        app = QApplication.instance()
        self.screen, = [s for s in app.screens() if not s is app.primaryScreen()
                        and s.geometry().right() < app.primaryScreen().geometry().left()]
        self.image = QImage(300, 190, QImage.Format_ARGB32_Premultiplied)
        self.image.fill(QColor("#dddddd"))
        self.d = DrawDialog(self.image, [])
        self.d.setScreen(self.screen)
        self.d.resize(760, 800)
        self.d.move(self.screen.availableGeometry().center() - self.d.rect().center())
        self.d.show()
        app.processEvents()
        self.d.canvas.fit()
        self.addCleanup(self.d.reject)

    def test_each_tool_gesture(self):
        d = self.d
        c = d.canvas
        view = c.viewport()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "stamp.png"
            self.image.save(str(path))
            with patch("fastcapture.editor.drawing.QFileDialog.getOpenFileName", return_value=(str(path), "PNG")):
                for tool, action in d.tool_actions.items():
                    with self.subTest(tool=tool):
                        d.base = self.image
                        c.set_mask()
                        d.set_marks([])
                        action.trigger()
                        self.assertEqual(d.preset, tool)
                        a,b,e = [c.mapFromScene(QPointF(x,y)) for x,y in ((44,41),(126,107),(181,60))]
                        if tool == "move":
                            QTest.mouseClick(view, Qt.LeftButton, pos=a)
                            self.assertEqual(d.marks, [])
                            continue
                        if tool == "expand":
                            d.expand_canvas()
                            self.assertNotEqual(self.image.size(), d.base.size())
                            continue
                        for pos in ([a,b,e] if tool in ("polyline","polygon","solid_polygon","curve") else [a]):
                            QTest.mousePress(view, Qt.LeftButton, pos=pos)
                            end = pos if tool in ("polyline","polygon","solid_polygon","curve") else b
                            QTest.mouseMove(view, end)
                            QTest.mouseRelease(view, Qt.LeftButton, pos=end)
                        if c.vertices:
                            QTest.keyClick(view, Qt.Key_Return)
                        if d.text_point is not None:
                            d.content.setPlainText("标注")
                            QTest.keyClick(d.content, Qt.Key_Return, Qt.ControlModifier)
                        self.assertEqual(len(d.marks), 1)
                        expected = {"stamp":"bitmap","emoji":"bitmap","pointer":"bitmap","bucket":"bitmap","crop":"region"}
                        self.assertEqual(d.marks[0]["kind"], expected.get(tool, SOLID_TOOLS.get(tool,tool)))
                        project = Path(tmp) / "tool.fcimg"
                        save_file(project,d.base,d.marks)
                        base,marks = load_file(project)
                        self.assertEqual(marks,d.marks)
                        self.assertEqual(flatten(base,marks),flatten(d.base,d.marks))

    def test_layer_controls_export_and_history(self):
        d = self.d
        panel = d.layers
        red = dict(kind="rect", points=[[12,20],[160,125]], width=1, color="#cc2222",fill="#cc2222")
        blue = dict(red,color="#2244cc",fill="#2244cc",points=[[65,50],[225,155]])
        d.change([red,blue])
        item = panel.rows.item(0)
        rect = panel.rows.visualItemRect(item)
        QTest.mouseClick(panel.rows.viewport(),Qt.LeftButton,pos=rect.center())
        self.assertEqual(d.canvas.selected,1)
        self.assertEqual(panel.opacity.value(),100)
        history = len(d.undo)
        slider = panel.opacity
        start = QPoint(slider.width()-6,slider.height()//2)
        QTest.mousePress(slider,Qt.LeftButton,pos=start)
        for x in (slider.width()*3//4,slider.width()//2):
            QTest.mouseMove(slider,QPoint(x,start.y()))
        QTest.mouseRelease(slider,Qt.LeftButton,pos=QPoint(slider.width()//2,start.y()))
        self.assertEqual(len(d.undo),history+1)
        self.assertTrue(35 <= d.marks[1]["opacity"] <= 65)
        pix = lambda: d.canvas.item.pixmap().toImage().pixelColor(110,85)
        self.assertNotIn(pix().name(),(red["color"],blue["color"]))
        self.assertEqual(pix(),flatten(d.base,d.marks).pixelColor(110,85))
        d.history(False)
        self.assertEqual(pix().name(),blue["color"])
        d.history(True)
        panel.rows.setCurrentRow(0)
        panel.order[1].click()
        self.assertEqual(pix().name(),red["color"])
        panel.order[0].click()
        QTest.mouseClick(panel.rows.viewport(),Qt.LeftButton,pos=QPoint(7,rect.center().y()))
        self.assertFalse(d.marks[-1]["visible"])
        self.assertEqual(pix().name(),red["color"])
        self.assertEqual(hit_layers(d.marks,QPointF(110,85)),[0])
        with TemporaryDirectory() as tmp:
            for ext in (".png",".fcimg"):
                out = Path(tmp)/("layers"+ext)
                save_file(out,d.base,d.marks)
                image,marks = load_file(out)
                self.assertEqual(flatten(image,marks).pixelColor(110,85),pix())
                if ext == ".fcimg":
                    self.assertEqual(marks,d.marks)
        QTest.mouseClick(panel.rows.viewport(),Qt.LeftButton,pos=QPoint(7,rect.center().y()))
        self.assertTrue(d.marks[-1]["visible"])
        for mode in ("dark","light"):
            apply_theme(QApplication.instance(),mode)
            for edge in ("top","right","bottom","left"):
                d.dock.place(edge)
                QApplication.processEvents()
                self.assertGreater(panel.rows.viewport().height(),12)
                self.assertGreater(panel.rows.viewport().width(),30)
                self.assertTrue(panel.rows.isVisibleTo(d))
                self.assertTrue(self.screen.availableGeometry().contains(d.frameGeometry()))

    def test_eraser_opacity_on_translucent_pixels(self):
        self.image.fill(QColor(20, 40, 60, 128))
        mark = dict(kind="eraser", points=[[15,20],[120,20]], color="#000000", width=8)
        for opacity, alpha in ((0,128),(25,96),(50,64),(75,32),(100,0)):
            image = flatten(self.image, [dict(mark, opacity=opacity)])
            self.assertEqual(image.pixelColor(65,20).alpha(), alpha)

    def test_adjustments_and_layer_stack_share_document(self):
        from fastcapture.app.application import Controller
        from fastcapture.viewer.viewer import EditingWindow
        app = QApplication.instance()
        window = EditingWindow(app=Controller(True),image=self.image,screen=self.screen)
        window.resize(610,800)
        window.move(self.screen.availableGeometry().center()-window.rect().center())
        window.show()
        self.addCleanup(window.reject)
        app.processEvents()
        ink = window.ink
        marks = [
            dict(kind="rounded", points=[[28,28],[263,153]], color="#43776e", fill="#bfdbcf", width=2),
            dict(kind="text",points=[[47,54],[188,115]],color="#233a36",width=2,
                 text="FastCapture",font_size=23),
            dict(kind="arrow",points=[[97,129],[221,108]],color="#ad543d",width=3)
        ]
        ink.change(marks)
        menu = next(b.menu() for b in window.palette_dock.entries if b.text()=="图像调整")
        self.assertEqual([a.text() for a in menu.actions()], [name for name,_ in window.editor.adjustment_groups])
        rotate = next(a for a in menu.actions()[0].menu().actions() if a.text()=="顺时针旋转")
        rotate.trigger()
        self.assertIs(window.stack.currentWidget(),window.editor)
        self.assertEqual(window.editor.image.size(),self.image.size().transposed())
        self.assertTrue(window.workbench.rows.isVisible())
        self.assertEqual(window.workbench.rows.count(),len(window.editor.marks)+1)
        # A rotated bitmap may flatten the annotations. Undo must restore all three rows.
        window.editor.history(False)
        self.assertEqual(window.workbench.rows.count(),4)
        window.workbench.rows.setCurrentRow(0)
        self.assertIs(window.stack.currentWidget(),ink)
        self.assertEqual(ink.canvas.selected,2)
        self.assertEqual(ink.marks,marks)
        for theme in ("dark","light"):
            apply_theme(app,theme)
            app.processEvents()
            self.assertTrue(self.screen.availableGeometry().contains(window.frameGeometry()))
            self.assertLess(window.workbench.rail.width(),ink.canvas.width())
            self.assertGreater(window.workbench.rows.mapTo(window,QPoint()).y(),
                               window.workbench.buttons["move"].mapTo(window,QPoint()).y())
            self.assertTrue(window.grab().save(str(Path(__file__).resolve().parents[1]/"build"/f"editor-workbench-{theme}.png")))

    def test_layer_menu_duplicate_stack_and_delete(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QMenu
        d = self.d
        panel = d.layers
        mark = dict(kind="rect", points=[[15,15],[70,60]], width=1,color="#335566")
        d.change([mark],0)
        def choose(title):
            pos = panel.rows.visualItemRect(panel.rows.currentItem()).center()
            def click():
                menu = QApplication.activePopupWidget()
                self.assertIsInstance(menu,QMenu)
                action = next(a for a in menu.actions() if a.text()==title)
                QTest.mouseClick(menu,Qt.LeftButton,pos=menu.actionGeometry(action).center())
            QTimer.singleShot(50,click)
            panel.context_menu(pos)
        choose("复制图层")
        self.assertEqual(d.marks,[mark,mark])
        self.assertEqual(d.canvas.selected,1)
        choose("置于底层")
        self.assertEqual(d.canvas.selected,0)
        choose("置于顶层")
        self.assertEqual(d.canvas.selected,1)
        choose("删除图层")
        self.assertEqual(d.marks,[mark])
        d.history(False)
        self.assertEqual(len(d.marks),2)
