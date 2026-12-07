"""Verify translated captions independently of command routing and control geometry."""
import unittest
from string import Formatter
from unittest.mock import patch

from PySide6.QtCore import QLocale, Qt
from PySide6.QtWidgets import QApplication, QPushButton, QStyleOptionMenuItem, QToolButton, QWidget, QHBoxLayout

import fastcapture.ui.i18n as i18n


class LanguageTests(unittest.TestCase):
    def test_locale_catalog_and_selection(self):
        self.assertEqual(i18n.resolve_language("system", QLocale("zh_HK")), "zh_TW")
        self.assertEqual(i18n.resolve_language("system", QLocale("en_US")), "en")
        self.assertEqual(i18n.resolve_language("system", QLocale("it_IT")), "en")
        self.assertEqual(i18n.resolve_language("ja", QLocale("de_DE")), "ja")
        for code in i18n.LANGUAGES.keys() - {"system"}:
            with patch.object(i18n, "_language", code):
                self.assertIn("R.保存.png", i18n.tr("编辑 · {name}").format(name="R.保存.png"))
                self.assertIn("(*.png);;", i18n.display_filter("图片与工程 (*.png);;所有文件 (*)"))
                self.assertEqual(i18n.tr("untitled.图.png"), "untitled.图.png")
                if code == "zh_TW":
                    self.assertEqual(i18n.tr("设置与帮助"), "設定與說明")
        for row in i18n._catalog.values():
            fields = lambda text: {key for _,key,_,_ in Formatter().parse(text) if key is not None}
            for translation in row[1:]:
                self.assertEqual(fields(translation), fields(row[0]), row[0])
        menu = i18n.DisplayMenu()
        choices = i18n.add_language_menu(menu)
        german = next(a for a in choices.actions() if a.data() == "de")
        with patch("fastcapture.ui.i18n.QSettings") as settings:
            german.trigger()
            settings.return_value.setValue.assert_called_once_with(i18n.LANGUAGE_KEY, "de")

    def test_localized_menu_and_button_geometry(self):
        app = QApplication.instance()
        left, = [s for s in app.screens() if s != app.primaryScreen()
                 and s.geometry().right() < app.primaryScreen().geometry().left()]
        window = QWidget()
        window.setScreen(left)
        layout = QHBoxLayout(window)
        button = QPushButton("另存为…")
        tool = QToolButton()
        tool.setText("编辑")
        tool.setToolButtonStyle(Qt.ToolButtonTextOnly)
        tool.setFixedSize(39,45)
        combo = i18n.ChoiceCombo()
        combo.addItems(["默认", "旋转视图"])
        combo.setCurrentIndex(1)
        for item in (tool, button, combo):
            layout.addWidget(item)
        window.adjustSize()
        window.move(left.availableGeometry().center() - window.rect().center())
        window.show()
        self.addCleanup(window.close)
        app.processEvents()
        sizes = [w.size() for w in (tool, button, combo)]
        graphic = tool.grab().toImage()
        translator = i18n.DisplayText(app)
        app.installEventFilter(translator)
        self.addCleanup(app.removeEventFilter, translator)
        with patch.object(i18n, "_language", "de"):
            menu = i18n.DisplayMenu()
            nested = menu.addMenu("工具")
            action = nested.addAction("另存为…")
            option = QStyleOptionMenuItem()
            nested.initStyleOption(option, action)
            self.assertEqual(option.text, "Speichern unter…")
            self.assertEqual(action.text(), "另存为…")
            # Exercise the native Qt menu sizing/painting path, not only the Python override.
            nested.addAction("注册为 Windows 图片查看器…")
            with patch.object(i18n, "_language", "zh_CN"):
                reference = i18n.DisplayMenu()
                reference.addAction("注册为 Windows 图片查看器…")
                original_width = reference.sizeHint().width()
            self.assertGreater(nested.sizeHint().width(), original_width)
            nested.setScreen(left)
            nested.resize(nested.sizeHint())
            nested.move(left.availableGeometry().center() - nested.rect().center())
            german_menu = nested.grab().toImage()
            with patch.object(i18n, "_language", "zh_CN"):
                self.assertNotEqual(nested.grab().toImage(), german_menu)
            self.assertEqual(combo.currentText(), "旋转视图")
            self.assertEqual(combo.itemDelegate().displayText(combo.currentText(), QLocale()), "Ansicht drehen")
            for item in (tool, button, combo):
                item.repaint()
            self.assertNotEqual(graphic, tool.grab().toImage())
            self.assertEqual(sizes, [w.size() for w in (tool, button, combo)])
            self.assertTrue(left.availableGeometry().contains(window.frameGeometry()))


    def test_translated_browser_editor_and_panel_share_command_geometry(self):
        from PySide6.QtGui import QImage
        from fastcapture.app.application import Controller
        from fastcapture.viewer.viewer import EditingWindow
        app = QApplication.instance()
        left, = [s for s in app.screens() if s != app.primaryScreen()
                 and s.geometry().right() < app.primaryScreen().geometry().left()]
        sample = QImage(96,64,QImage.Format_RGB32)
        sample.fill(Qt.white)
        translator = i18n.DisplayText(app)
        app.installEventFilter(translator)
        self.addCleanup(app.removeEventFilter, translator)
        original = None
        for language in ("zh_CN","en","de","ja","fr","zh_TW"):
            with self.subTest(language=language), patch.object(i18n,"_language",language):
                control = Controller(viewer_only=True)
                browser = control.edit(sample)
                editor = EditingWindow(app=control,image=sample,screen=left,title="保存.png")
                editor.move(left.availableGeometry().center()-editor.rect().center())
                editor.show()
                app.processEvents()
                try:
                    self.assertIn("保存.png",editor.windowTitle())
                    self.assertEqual(control.panel.buttons[0].toolTip(),i18n.tr("打开文件"))
                    rect_button = editor.workbench.buttons["rect"]
                    rect_button.click()
                    self.assertEqual(editor.ink.preset,"rect")
                    editor.workbench.buttons["move"].click()
                    self.assertEqual(editor.ink.preset,"move")
                    sizes = tuple(w.size() for w in (*control.panel.buttons,
                                  *browser.command_bar.findChildren(QToolButton),
                                  *editor.workbench.buttons.values()))
                    if original is None:
                        original = sizes
                    self.assertEqual(sizes,original)
                    self.assertTrue(left.availableGeometry().contains(editor.frameGeometry()))
                finally:
                    editor.reject()
                    browser.saved = browser.revision
                    browser.close()
                    control.panel.close()
                    control.host.hide()
                    app.processEvents()
