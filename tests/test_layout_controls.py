"""Reference layout, configurable bindings, and edge-docked panel behavior."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import Qt,QPoint,QPointF,QRect,QSize,QSettings
from PySide6.QtGui import QColor,QImage,QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QMenu,QToolButton,QPushButton,QLabel
from fastcapture.documents.document import flatten,save_file,load_file
from fastcapture.editor.drawing import DrawDialog
from fastcapture.app.application import Controller,Panel
from fastcapture.capture.panel_dock import edge_position,nearest_edge
from fastcapture.app.shortcuts import DRAW,EDITOR,GLOBAL,ShortcutDialog
import fastcapture.integrations.windows as windows

class LayoutControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt=QApplication.instance() or QApplication([])
        cls.temp=tempfile.TemporaryDirectory()
        QSettings.setDefaultFormat(QSettings.IniFormat)
        QSettings.setPath(QSettings.IniFormat,QSettings.UserScope,cls.temp.name)
        cls.qt.setOrganizationName("FastCaptureLayoutTests")
        cls.qt.setApplicationName("Layout")
        cls.qt.setQuitOnLastWindowClosed(False)

    def setUp(self):
        QSettings().clear()
        self.app=Controller(viewer_only=True)
        self.img=QImage(80,80,QImage.Format.Format_ARGB32)
        self.img.fill(Qt.GlobalColor.white)

    def tearDown(self):
        for ed in self.app.editors[:]:
            ed.saved=ed.revision
            ed.close()
        self.app.panel.close()
        if self.app.hotkeys is not None:
            self.app.hotkeys.close()
        self.qt.processEvents()

    def test_select_all_draws_four_edges_in_browser_and_editor(self):
        viewer = self.app.edit(self.img)
        def check(canvas):
            canvas.window().activateWindow()
            canvas.setFocus()
            self.qt.processEvents()
            canvas.resetTransform()
            canvas.set_mask()
            before = canvas.viewport().grab().toImage()
            QTest.keyClick(canvas, Qt.Key_A, Qt.ControlModifier)
            self.qt.processEvents()
            self.assertEqual(canvas.mask.boundingRect(), canvas.sceneRect())
            after = canvas.viewport().grab().toImage()
            ratio = after.devicePixelRatio()
            origin = canvas.mapFromScene(canvas.sceneRect().topLeft())
            x, y = round(origin.x()*ratio), round(origin.y()*ratio)
            w, h = round(self.img.width()*ratio), round(self.img.height()*ratio)
            for edge in ([(x+i,y) for i in range(8,w-8)], [(x+i,y+h-1) for i in range(8,w-8)],
                         [(x,y+i) for i in range(8,h-8)], [(x+w-1,y+i) for i in range(8,h-8)]):
                self.assertGreater(sum(before.pixel(pt[0],pt[1]) != after.pixel(pt[0],pt[1]) for pt in edge),len(edge)//5)
            self.assertEqual(before.pixel(x+w//2,y+h//2), after.pixel(x+w//2,y+h//2))
        check(viewer.canvas)
        viewer.open_draw()
        editor = viewer.draw_window
        self.addCleanup(editor.reject)
        check(editor.ink.canvas)
        self.assertIs(editor.stack.currentWidget(), editor.ink)

    def test_header_above_tabs_and_shortcut_follows_active_document(self):
        ed=self.app.edit(self.img)
        other=self.app.edit(self.img)
        h=self.app.host
        self.qt.processEvents()
        self.assertFalse(h.bar.isVisible())
        self.assertLess(ed.header.height(),120)
        self.assertLess(h.caption.mapToGlobal(QPoint(0,h.caption.height()-1)).y(),
                        h.tabs[0].tabBar().mapToGlobal(QPoint()).y())
        self.assertEqual(other.menus.actions(),[])
        self.assertIs(h.caption.logo.menu(),other.logo_menu)
        entries=[a.text() for a in other.logo_menu.actions() if not a.isSeparator()]
        self.assertIn("在文件夹中显示",entries)
        self.assertIn("关闭标签页",entries)
        self.assertTrue(set(entries).isdisjoint({"文件","标签与工作区","捕捉","设置与帮助","自定义快捷键…"}))
        settings=h.caption.settings_button.menu()
        self.assertFalse(any(b.accessibleName()=="设置" for b in self.app.panel.findChildren(QToolButton)))
        self.assertEqual(entries,["最近打开的文件","在文件夹中显示","新建空白图片…","从剪贴板新建","从扫描仪获取…","文件属性…","另存为…","重命名文件…",
                                  "保存可编辑工程…","将文件移入回收站…","批量打印…","工作区","在新标签页中复制","保存所有更改","关闭标签页"])
        def labels(menu):
            return [name for a in menu.actions() for name in
                    ([a.text()]+(labels(a.menu()) if a.menu() else []))]
        names=labels(settings)
        for name in ("Gemini 设置…","自定义快捷键…","关于"):
            self.assertEqual(names.count(name),1)
        self.assertTrue(set(names).isdisjoint({"新建绘图","捕获","截图输出","屏幕录像","屏幕工具","批量打印…","编辑器操作说明","退出 FastCapture","外观","明亮模式","黑暗模式","打开图片…","从扫描仪获取…","从剪贴板打开",
                                               "纵向拼图…","横向拼图…","多图转 PDF…"}))
        with patch.object(self.app,"batch") as batch:
            next(a for a in other.logo_menu.actions() if a.text()=="批量打印…").trigger()
            batch.assert_called_once_with("print")
        self.assertEqual(h.caption.title.text(),"FastCapture")
        v=self.app.shortcuts.values()
        v[EDITOR+"/矩形选区"]="Ctrl+F8"
        self.app.apply_shortcuts(v)
        other.canvas.setFocus()
        QTest.keyClick(other.canvas,Qt.Key.Key_M)
        self.assertEqual(other.canvas.tool,"move")
        QTest.keyClick(other.canvas,Qt.Key.Key_F8,Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(other.canvas.tool,"select_rect")
        self.assertEqual(ed.canvas.tool,"move")
        h.tabs[0].setCurrentWidget(ed)
        self.assertIs(h.headers.currentWidget(),ed.header)
        self.assertIs(h.caption.logo.menu(),ed.logo_menu)
        self.assertIs(h.caption.settings_button.menu(),settings)
        QTest.keyClick(ed.canvas,Qt.Key.Key_F8,Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(ed.canvas.tool,"select_rect")
        self.assertEqual(Controller(True).shortcuts.values()[EDITOR+"/矩形选区"],"Ctrl+F8")

    def test_editor_toolbar_order_corner_menu_and_four_edges(self):
        from PySide6.QtCore import QTimer
        from fastcapture.ui.tool_buttons import MenuCorner
        ed=self.app.edit(self.img)
        host=self.app.host
        bar=ed.command_bar
        self.qt.processEvents()
        items=[a for a in bar.actions() if not a.isSeparator()]
        titles=[a.iconText() for a in items]
        self.assertEqual(titles,["编辑","打开","保存","矩形","裁剪","剪切","复制","粘贴","撤销","重做","识别","翻译","聚光灯","模糊8","旋转","大小","工具","放大","缩小","100%","打印","PDF","合并","Word","贴图","简洁"])
        self.assertNotIn(EDITOR+"/Gemini 智能改图…",self.app.shortcuts.values())
        self.assertEqual(len({(bar.widgetForAction(a).width(),bar.widgetForAction(a).height()) for a in items}),1)
        btn=bar.widgetForAction(next(a for a in items if a.iconText()=="100%"))
        marker=btn.findChild(MenuCorner)
        def pick():
            menu=btn.menu()
            choice=next(a for a in menu.actions() if a.text()=="200%")
            QTest.mouseClick(menu,Qt.LeftButton,pos=menu.actionGeometry(choice).center())
        QTimer.singleShot(50,pick)
        QTest.mouseClick(btn,Qt.LeftButton,pos=marker.geometry().center())
        self.assertEqual(ed.canvas.transform().m11(),2)
        QTest.mouseClick(btn,Qt.LeftButton,pos=btn.rect().center())
        self.assertEqual(ed.canvas.transform().m11(),1)
        for key,dest in [("left",QPoint(2,host.height()//2)),("bottom",QPoint(host.width()//2,host.height()-2)),
                         ("right",QPoint(host.width()-2,host.height()//2)),("top",QPoint(host.width()//2,host.caption.geometry().bottom()+2))]:
            start=QPoint(3,bar.height()//2) if bar.orientation()==Qt.Horizontal else QPoint(bar.width()//2,3)
            end=bar.mapFromGlobal(host.mapToGlobal(dest))
            QTest.mousePress(bar,Qt.LeftButton,pos=start)
            QTest.mouseMove(bar,end)
            QTest.mouseRelease(bar,Qt.LeftButton,pos=end)
            self.qt.processEvents()
            self.assertEqual(host.toolBarArea(bar),host.toolbar_edges[key])
            self.assertEqual(QSettings().value("editor/toolbarEdge"),key)
            other=self.app.edit(self.img)
            self.assertEqual(host.toolBarArea(other.command_bar),host.toolbar_edges[key])
            other.saved=other.revision
            other.close()
            self.qt.processEvents()
            self.assertIs(host.active_toolbar,bar)

    def test_shortcut_dialog_cancel_conflict_and_clear(self):
        e=self.app.edit(self.img)
        dlg=ShortcutDialog(self.app,e)
        ident=EDITOR+"/绘图"
        dlg.tree.setCurrentItem(dlg.items[ident])
        dlg.input.setKeySequence(QKeySequence("Ctrl+C"))
        dlg.accept()
        self.assertIn("复制",dlg.message.text())
        self.assertEqual(e.draw_action.shortcut().toString(),"D")
        dlg.input.setKeySequence(QKeySequence("Ctrl+F7"))
        dlg.reject()
        self.assertEqual(e.draw_action.shortcut().toString(),"D")
        dlg=ShortcutDialog(self.app,e)
        dlg.tree.setCurrentItem(dlg.items[ident])
        dlg.input.clear()
        dlg.accept()
        self.assertTrue(e.draw_action.shortcut().isEmpty())
        self.assertEqual(self.app.shortcuts.values()[ident],"")
        dlg=ShortcutDialog(self.app,e)
        dlg.reset_all()
        dlg.accept()
        self.assertEqual(e.draw_action.shortcut().toString(),"D")

    def test_style_drag_keeps_selection_zoom_and_one_undo_step(self):
        # A full canvas reload used to hide the active slider between consecutive mouse movements.
        mark=dict(kind="rect",points=[[10,10],[50,50]],width=3,color="#167966",fill="#dddddd")
        panel=DrawDialog(self.img,[mark])
        panel.canvas.selected=0
        panel.sync_selection()
        changes=[]
        panel.canvas.zoomed.connect(lambda:changes.append("zoom"))
        panel.canvas.objectSelectionChanged.connect(lambda:changes.append("selection"))
        width=panel.stroke_width
        width.slider.setSliderDown(True)
        for value in (4,10,19):
            width.setValue(value)
        width.slider.setSliderDown(False)
        self.assertEqual(changes,[])
        self.assertEqual((width.field.value(),panel.marks[0]["width"]),(19,19))
        self.assertEqual(len(panel.undo),1)
        self.assertEqual(panel.canvas.item.pixmap().toImage().pixelColor(9,30),QColor("#167966"))
        panel.history(False)
        self.assertEqual(panel.marks,[mark])
        panel.close()

    def test_draw_palette_presets_and_object_shadow_export(self):
        e=self.app.edit(self.img)
        values=self.app.shortcuts.values()
        values[DRAW+"/实心矩形"]="F16"
        self.app.apply_shortcuts(values)
        d=DrawDialog(e.image,[],e)
        d.show()
        d.activateWindow()
        self.assertTrue(QTest.qWaitForWindowActive(d))
        d.canvas.setFocus()
        self.qt.processEvents()
        QTest.keyClick(d.canvas,Qt.Key.Key_F16)
        QTest.qWait(150)  # QAbstractButton animates shortcut clicks before emitting clicked.
        self.assertEqual(d.preset,"solid_rect")
        self.assertTrue(d.shadow.isVisible())
        self.assertFalse(d.font_size.isVisible())
        self.assertEqual(d.stroke_width.value(),0)
        d.opacity.setValue(70)
        d.shadow.setChecked(True)
        mark=d.canvas.new_mark([12,12])
        mark["points"]=[[12,12],[45,45]]
        self.assertTrue(mark["no_outline"])
        self.assertTrue(mark["shadow"])
        self.assertEqual(mark["opacity"],70)
        path=Path(self.temp.name)/"shadow.fcimg"
        save_file(path,self.img,[mark])
        out=flatten(*load_file(path))
        self.assertNotEqual(out.pixelColor(46,46),QColor("white"))
        d.choose("text")
        self.assertTrue(d.font_size.slider.isVisible())
        self.assertFalse(d.filled.isVisible())
        d.choose("solid_rect")
        self.assertEqual(d.opacity.value(),70)
        self.assertTrue(d.shadow.isChecked())
        self.assertGreater(d.opacity.mapToGlobal(QPoint()).y(),d.canvas.mapToGlobal(QPoint(0,d.canvas.height()-1)).y())
        d.reject()

    def test_edge_hide_reveal_tray_and_restart(self):
        p=self.app.panel
        p.show()
        self.qt.processEvents()
        original=p.size()
        p.configure(vertical=True,auto_hide=True)
        self.assertGreater(p.height(),p.width())
        self.assertGreater(original.width(),original.height())
        a=p.screen_for_panel().availableGeometry()
        for edge in ("left","right","top","bottom"):
            origin=edge_position(a.center(),p.size(),a,edge)
            p.move(origin)
            p.finish_drag(p.geometry().center())
            self.assertEqual(p.edge,edge)
            with patch("fastcapture.capture.panel_dock.QCursor.pos",return_value=origin-QPoint(100,100)):
                p.last_inside=0
                p.check_edge()
                self.assertTrue(p.collapsed)
                self.assertEqual(p.mask().boundingRect(),p.strip())
            with patch("fastcapture.capture.panel_dock.QCursor.pos",return_value=p.mapToGlobal(p.strip().center())):
                p.check_edge()
                self.assertFalse(p.collapsed)
                self.assertTrue(p.mask().isEmpty())
        p.hide()
        self.assertFalse(p.watch.isActive())
        self.assertFalse(p.isVisible())
        restored=Panel(self.app)
        self.assertTrue(restored.vertical)
        self.assertTrue(restored.auto_hide)
        self.assertEqual(restored.edge,"bottom")
        restored.close()
        p.move(a.center()-QPoint(p.width()//2,p.height()//2))
        p.finish_drag(a.center())
        self.assertFalse(p.edge)
        self.assertFalse(p.watch.isActive())
        neg=QRect(-1920,-100,1920,1080)
        for edge in ("left","right","top","bottom"):
            pos=edge_position(neg.center(),QSize(50,400),neg,edge)
            self.assertEqual(nearest_edge(QRect(pos,QSize(50,400)),neg),edge)

    def test_panel_order_hover_names_and_fixed_region_menu(self):
        from fastcapture.capture.fixed_region import saved_region,FixedRegionMenu,RegionPresetButton
        p=self.app.panel
        buttons=[p.layout().itemAt(i).widget() for i in range(p.layout().count())]
        # No window control should take up a separate tool cell.
        self.assertIs(buttons[-1],p.controls)
        self.assertEqual([b.toolTip() for b in buttons[:-1]],["打开文件","窗口截图","矩形选区","手绘选区",
                         "全屏截图","滚动截图","固定区域","屏幕录像","桌面贴图","截图取字","截图翻译"])
        self.assertTrue(p.testAttribute(Qt.WA_AlwaysShowToolTips))
        self.assertTrue(all(b.toolTip() for b in [*p.buttons,p.window_button,p.grip,p.scale_grip]))
        menu=next(b.menu() for b in buttons if b.toolTip()=="固定区域")
        self.assertIsInstance(menu,FixedRegionMenu)
        self.assertEqual(menu.menuAction().text(),"固定区域")
        self.assertEqual(saved_region(),("fixed",(640,480)))
        self.assertEqual([b.dimensions for b in menu.sizes.buttons()],[
            (640,480),(1280,720),(1920,1080),(480,640),(720,1280),(1080,1920),
            (512,512),(1024,1024),(1080,1080)])
        self.assertEqual({b.text() for b in menu.preset.buttons()},
                         {"4:3","16:10","16:9","3:4","10:16","9:16","21:9","9:21","1:1"})
        self.assertIsNone(buttons[0].menu())
        from fastcapture.ui.tool_buttons import MenuCorner
        self.assertFalse(buttons[6].findChildren(MenuCorner))
        self.assertEqual(menu.preset.checkedButton().text(),"4:3")
        with patch.object(menu,"command") as start:
            menu.width_box.setValue(640)
            menu.height_box.setValue(360)
            next(b for b in menu.findChildren(QPushButton) if b.text()=="按此大小截图").click()
            self.assertEqual(saved_region(),("fixed",(640,360)))
            menu.popup(self.app.panel.screen().availableGeometry().center())
            self.qt.processEvents()
            from fastcapture.ui.ui_theme import apply_theme
            grid=menu.actions()[0].defaultWidget().layout()
            self.assertEqual((grid.rowCount(),grid.columnCount()),(10,3))
            self.assertEqual([grid.itemAtPosition(r,0).widget().text() for r in (0,5)],["固定大小","固定比例"])
            for theme in ("dark","light"):
                apply_theme(self.qt,theme)
                self.qt.processEvents()
                self.assertIsNone(menu.findChild(QLabel,"fcMenuTitle"))
                body=grid.parentWidget()
                self.assertEqual(body.geometry(),menu.rect().adjusted(1,1,-1,-1))
                for row in (1,2,3,4,6,7,8,9):
                    cells=[grid.itemAtPosition(row,c).widget().geometry() for c in range(3)]
                    self.assertEqual(cells[0].left(),0)
                    self.assertEqual(cells[-1].right(),body.width()-1)
                    self.assertLessEqual(max(c.width() for c in cells)-min(c.width() for c in cells),1)
                    for col,cell in enumerate(cells):
                        above=grid.itemAtPosition(row-1,col).widget().geometry()
                        self.assertEqual(cell.top(),above.bottom()+1)
                        self.assertEqual(cell.left(),grid.itemAtPosition(1,col).widget().geometry().left())
                        if col:
                            self.assertEqual(cell.left(),cells[col-1].right()+1)
                ratio_header=grid.itemAtPosition(5,0).widget().geometry()
                self.assertEqual(ratio_header.top(),grid.itemAtPosition(4,0).widget().geometry().bottom()+1)
                self.assertEqual(ratio_header.width(),body.width())
                self.assertEqual(cells[0].bottom(),body.height()-1)
            for group in (menu.sizes,menu.preset):
                for button in group.buttons():
                    if isinstance(button,RegionPresetButton):
                        box=button.diagram_rect()
                        w,h=button.dimensions
                        self.assertAlmostEqual(box.width()/box.height(),w/h)
            start.reset_mock()
            QTest.mouseClick(next(b for b in menu.sizes.buttons() if b.text()=="1080×1920"),Qt.LeftButton)
            start.assert_called_once_with("fixed")
            self.assertFalse(menu.isVisible())
            self.assertEqual(saved_region(),("fixed",(1080,1920)))
            start.reset_mock()
            next(b for b in menu.preset.buttons() if b.text()=="9:16").click()
            start.assert_called_once_with("fixed")
            self.assertEqual(saved_region(),("ratio",(9,16)))
            start.reset_mock()
            next(b for b in menu.preset.buttons() if b.text()=="16:9").click()
            start.assert_called_once_with("fixed")
            self.assertEqual(saved_region(),("ratio",(16,9)))
            menu.popup(self.app.panel.screen().availableGeometry().center())
            self.qt.processEvents()
            start.reset_mock()
            QTest.mouseClick(menu.ratio_w.lineEdit(),Qt.LeftButton)
            self.assertIsNone(menu.preset.checkedButton())
            self.assertEqual(menu.ratio_w.value(),16)
            QTest.keyClicks(menu.ratio_w,"21")
            QTest.mouseClick(menu.ratio_h.lineEdit(),Qt.LeftButton)
            QTest.keyClicks(menu.ratio_h,"8")
            start.assert_not_called()
            next(b for b in menu.findChildren(QPushButton) if b.text()=="按此比例框选").click()
            self.assertEqual(saved_region(),("ratio",(21,8)))
            start.assert_called_with("fixed")
        restored=FixedRegionMenu(p,lambda mode:None)
        self.assertEqual((restored.width_box.value(),restored.height_box.value()),(1080,1920))
        self.assertEqual((restored.ratio_w.value(),restored.ratio_h.value()),(21,8))
        self.assertIsNone(restored.preset.checkedButton())
        for key,size in (("3:2",(3,2)),("2:3",(2,3))):
            QSettings().setValue("fixed/preset",key)
            restored.load()
            self.assertIsNone(restored.preset.checkedButton())
            self.assertEqual((restored.ratio_w.value(),restored.ratio_h.value()),size)
            self.assertEqual(saved_region(),("ratio",size))

    def test_region_diagrams_launch_selection_on_one_click(self):
        panel=self.app.panel
        menu=panel.buttons[6].menu()
        screen=panel.screen()
        area=screen.availableGeometry()
        image=QImage(area.size(),QImage.Format_RGB32)
        image.fill(Qt.gray)
        with patch("fastcapture.app.application.desktop",return_value=(image,area,[(screen,area,image)])),patch("fastcapture.integrations.windows.cursor",return_value=area.center()):
            for group,label,mode,size in ((menu.sizes,"640×480","fixed",(640,480)),(menu.preset,"9:16","ratio",(9,16))):
                menu.popup(area.center())
                self.qt.processEvents()
                QTest.mouseClick(next(b for b in group.buttons() if b.text()==label),Qt.LeftButton)
                self.assertFalse(menu.isVisible())
                QTest.qWait(350)
                selection=self.app.selection
                self.assertEqual((selection.mode,selection.fixed_size),(mode,size))
                self.assertTrue(selection.layers[0].isVisible())
                selection.finish(True)

    def test_resident_panel_survives_document_close_and_startup_switch(self):
        from unittest.mock import MagicMock
        stored={}
        def read(key,name):
            if name not in stored:raise FileNotFoundError()
            return stored[name],windows.winreg.REG_SZ
        with patch.object(windows.winreg,"OpenKey",return_value=MagicMock()),patch.object(windows.winreg,"QueryValueEx",side_effect=read),patch.object(windows,"_shell_write",side_effect=lambda key,name,value:stored.update({name:value})),patch.object(windows.winreg,"DeleteValue",side_effect=lambda key,name:stored.pop(name)):
            menu=next(a.menu() for a in self.app.menu.actions() if a.text()=="桌面工具条")
            toggle=next(a for a in menu.actions() if "开机启动" in a.text())
            menu.aboutToShow.emit()
            toggle.trigger()
            self.assertTrue(toggle.isChecked())
            self.assertIn("main.py",stored[windows.PANEL_STARTUP])
            toggle.trigger()
            self.assertFalse(stored)
        with patch("fastcapture.integrations.windows.Hotkeys"),patch.object(QApplication,"quit") as quit_app:
            self.app.show_panel()
            ed=self.app.edit(self.img)
            ed.saved=ed.revision
            ed.open_draw()
            ed.draw_window.reject()
            self.assertTrue(self.app.host.close())
            QTest.qWait(80)
            self.assertTrue(self.app.panel.isVisible())
            quit_app.assert_not_called()

    def test_browser_tool_hints_and_drag_rotation(self):
        from fastcapture.capture.capture import position_tool_hint
        from fastcapture.editor.edit_dialogs import Parameters,RotationPreview
        ed=self.app.edit(self.img)
        host=self.app.host
        self.qt.processEvents()
        menus=[button.menu() for button in ed.command_bar.findChildren(QToolButton) if button.menu()]
        tools=next(m for m in menus if any(a.text()=="像素标尺" for a in m.actions()))
        self.assertNotIn("聚光灯",[a.text() for a in tools.actions()])
        anchor=host.tool_hint_position()
        box=QRect(0,0,220,28)
        self.assertTrue(position_tool_hint(host,box,None))
        self.assertEqual(box.center(),host.rect().center())
        self.assertTrue(position_tool_hint(host,box,anchor))
        self.assertEqual(host.mapToGlobal(QPoint(box.x()+110,box.y())),anchor)
        with patch.object(self.app,"command") as command:
            next(a for a in tools.actions() if a.text()=="取色器").trigger()
            command.assert_called_once_with("pick",hint_anchor=anchor)
        rotate=next(a for m in menus for a in m.actions() if a.text()=="任意角度旋转…")
        names={a.text() for m in menus for a in m.actions()}
        self.assertFalse(names & {"新建 PDF…","导出可编辑 Word…"})
        self.assertTrue({"导出 PDF…","发送到 Word…"}<=names)
        Parameters.save_preset("任意角度旋转",{"crop":True})
        rotate.trigger()
        view=ed.rotation_preview
        self.assertFalse(view.crop.isChecked())
        self.assertIsInstance(view,RotationPreview)
        self.assertIs(view.window(),host)
        self.assertIs(view.parentWidget(),ed.canvas.viewport())
        self.assertIsNone(QApplication.activeModalWidget())
        center=view.image_center().toPoint()
        QTest.mousePress(view,Qt.LeftButton,pos=center+QPoint(60,0))
        QTest.mouseMove(view,center+QPoint(42,42))
        QTest.mouseRelease(view,Qt.LeftButton,pos=center+QPoint(42,42))
        self.assertAlmostEqual(view.angle.value(),45,delta=2)
        QTest.keyClick(view,Qt.Key_Return)
        self.assertGreater(ed.image.width(),80)
        ed.history(False)
        self.assertEqual(ed.image,self.img)
        rotate.trigger()
        ed.rotation_preview.angle.setValue(28)
        self.app.edit(self.img)
        self.qt.processEvents()
        self.assertIsNone(ed.rotation_preview)
        self.assertEqual(ed.image,self.img)

    def test_panel_file_picker_and_browser_screen_tools(self):
        from fastcapture.documents.pdf_content import blank_pdf
        from fastcapture.documents.pdf_viewer import PdfViewer
        with tempfile.TemporaryDirectory() as tmp:
            image=Path(tmp)/"photo.png"
            pdf=Path(tmp)/"pages.pdf"
            self.img.save(str(image))
            pdf.write_bytes(blank_pdf())
            with patch("fastcapture.app.application.QFileDialog.getOpenFileNames",return_value=([str(image),str(pdf)],"")) as picker:
                self.app.panel.buttons[0].click()
            self.assertIn("*.pdf",picker.call_args.args[3])
            self.assertEqual(len(self.app.editors),2)
            self.assertIsInstance(self.app.host.current(),PdfViewer)
            host=self.app.host
            self.qt.processEvents()
            anchor=host.tool_hint_position()
            screen=host.screen()
            desktop=(self.img,screen.geometry(),[(screen,screen.geometry(),self.img)])
            ed=host.current()
            menu=next(b.menu() for b in ed.command_bar.findChildren(QToolButton) if b.menu() and b.menu().title()=="工具")
            with patch("fastcapture.app.application.desktop",return_value=desktop),patch("fastcapture.integrations.windows.cursor",return_value=anchor):
                for mode,label in (("pick","取色器"),("ruler","像素标尺"),("magnifier","放大镜"),("cross","十字线")):
                    next(a for a in menu.actions() if a.text()==label).trigger()
                    QTest.qWait(330)
                    if mode=="pick":
                        self.assertEqual(self.app.selection.hint_anchor,anchor)
                        self.app.selection.finish(True)
                    else:
                        overlay=self.app.aux[-1]
                        self.assertEqual((overlay.mode,overlay.hint_anchor),(mode,anchor))
                        overlay.close()
                    QTest.qWait(40)
                    self.assertFalse(self.app.busy)

    def test_fixed_region_and_ratio_on_offset_desktop(self):
        from fastcapture.capture.capture import ratio_rect,Selection
        area=QRect(-250,-100,900,680)
        anchor=QPoint(120,100)
        for sign_x,sign_y in [(1,1),(-1,-1),(-1,1),(1,-1)]:
            box=ratio_rect(anchor,anchor+QPoint(1100*sign_x,756*sign_y),area,(1920,1080))
            self.assertTrue(area.contains(box))
            self.assertTrue(box.contains(anchor))
            self.assertEqual(box.width()*9,box.height()*16)
        box=ratio_rect(anchor,anchor+QPoint(72,22),area,(1001,1000))
        self.assertLessEqual(abs(box.width()/box.height()-1.001),1/box.height())
        s=Selection.__new__(Selection)
        s.mode,s.pos,s.area,s.fixed_size="fixed",area.bottomRight(),area,(800,600)
        self.assertEqual(s.selection(),QRect(area.right()-799,area.bottom()-599,800,600))

    def test_delayed_hover_name_and_cancel(self):
        from PySide6.QtGui import QEnterEvent
        from PySide6.QtCore import QEvent
        from PySide6.QtWidgets import QToolTip
        p=self.app.panel
        p.show()
        self.qt.processEvents()
        button=next(b for b in p.findChildren(QToolButton) if b.toolTip()=="截图取字")
        pt=button.rect().center()
        # Inject enter/leave and observe the tooltip request without opening a desktop popup.
        with patch.object(QToolTip,"showText") as tooltip:
            def enter():
                self.qt.sendEvent(button,QEnterEvent(pt,button.mapTo(p,pt),button.mapToGlobal(pt)))
            enter()
            QTest.qWait(80)
            tooltip.assert_not_called()
            self.qt.sendEvent(button,QEvent(QEvent.Leave))
            self.assertFalse(p.tip_timer.isActive())
            enter()
            QTest.qWait(800)
            self.assertEqual(tooltip.call_args.args[1:3],("截图取字",button))

    def test_freehand_opposite_overlaps_in_capture_and_editor(self):
        from fastcapture.capture.capture import Selection
        points=[QPoint(x,y) for x,y in [(5,5),(50,5),(50,50),(5,50),(5,5),
                                      (20,20),(20,65),(65,65),(65,20),(20,20)]]
        s=Selection.__new__(Selection)
        from PySide6.QtCore import QObject
        QObject.__init__(s)
        s.points,s.mode,s.area,s.image,s.free_cache=points,"free",self.img.rect(),self.img,None
        result=[]
        s.finished.connect(result.append)
        s.resolve()
        image,bounds=result[0]
        c=self.app.edit(self.img).canvas
        c.gesture="select_free"
        c.vertices=[QPointF(p) for p in points]
        c.anchor=c.vertices[0]
        c.additive=False
        c.update_outline(c.vertices[-1])
        for p,inside in [(QPoint(10,10),True),(QPoint(32,32),True),(QPoint(60,60),True),(QPoint(60,10),False)]:
            self.assertEqual(image.pixelColor(p-bounds.topLeft()).alpha(),255 if inside else 0)
            self.assertEqual(c.outline.contains(QPointF(p)),inside)

    def test_win32_custom_modifiers_and_registration_conflict(self):
        self.assertEqual(windows.native_shortcut("Ctrl+Shift+F19"),(0x4006,0x82))
        with self.assertRaises(ValueError):
            windows.native_shortcut("A")
        key="Ctrl+Shift+Alt+F23"
        calls=[]
        flags,vk=windows.native_shortcut(key)
        def register(hwnd,ident,modifiers,code):
            calls.append((modifiers,code))
            return (modifiers,code)!=(flags,vk)
        # Simulate an occupied system key without stealing any shortcuts from the desktop.
        with patch.object(windows.user,"RegisterHotKey",side_effect=register),patch.object(windows.user,"UnregisterHotKey"):
            values=self.app.shortcuts.values()
            values[self.app.shortcuts.capture_ids["scroll"]]=key
            with self.assertRaisesRegex(ValueError,"滚动截图"):
                self.app.apply_shortcuts(values)
            self.assertEqual(self.app.shortcuts.values()[self.app.shortcuts.capture_ids["scroll"]],"")
            self.assertIn((flags,vk),calls)

    def test_border_drag_preview_crop_and_escape(self):
        mark=dict(kind="rect",points=[[25,25],[42,42]],width=1,color="#ff0000")
        e=self.app.edit(self.img,[mark])
        self.qt.processEvents()
        c=e.canvas
        c.resetTransform()
        c.scale(2,2)
        original=e.rendered()
        def drag(start,end,cancel=False):
            view=c.viewport()
            a,b=[c.mapFromScene(QPointF(*pt)) for pt in (start,end)]
            QTest.mousePress(view,Qt.LeftButton,pos=a)
            QTest.mouseMove(view,b)
            self.assertIsNotNone(c.trim_box)
            if cancel:
                QTest.keyClick(c,Qt.Key_Escape)
            QTest.mouseRelease(view,Qt.LeftButton,pos=b)
        drag((0,0),(12,15),True)
        self.assertFalse(e.undo_stack)
        drag((0,0),(12,15))
        self.assertEqual(e.image.size(),QSize(68,65))
        self.assertEqual(e.marks[0]["points"],[[13,10],[30,27]])
        self.assertEqual(e.rendered(),original.copy(12,15,68,65))
        e.history(False)
        self.assertEqual(e.marks,[mark])
        drag((80,40),(80,40))
        self.assertFalse(e.undo_stack)
        drag((80,40),(-5,40))
        self.assertEqual(e.image.size(),QSize(1,80))

    def test_panel_after_success_cancel_and_preference(self):
        panel=self.app.panel
        panel.show()
        self.app.restore_panel=True
        panel.hide()
        self.app.acquired("region",None)
        self.assertTrue(panel.isVisible())
        self.app.restore_panel=True
        panel.hide()
        with patch.object(self.app,"output"):
            self.app.acquired("region",(self.img,self.img.rect()))
            self.assertTrue(panel.isVisible())
            # Document capture stays available for another tab; other outputs honor collapse-after-use.
            self.app.destination="剪贴板"
            self.app.restore_panel=True
            panel.hide()
            self.app.acquired("region",(self.img,self.img.rect()))
        self.assertFalse(panel.isVisible())
        panel.show()
        root=QMenu()
        toggle=next(a for a in panel.placement_menu(root).actions() if a.text()=="完成操作后收起")
        toggle.trigger()
        panel.after_use(True)
        self.assertTrue(panel.isVisible())
        self.assertFalse(QSettings().value("panel/hideAfterUse",True,bool))
        toggle.trigger()
        panel.edge="top"
        panel.configure(auto_hide=True)
        edge=panel.mapToGlobal(panel.strip().center())
        with patch("fastcapture.capture.panel_dock.QCursor.pos",return_value=edge):
            panel.after_use(True)
            panel.check_edge()
            self.assertTrue(panel.collapsed)
        with patch("fastcapture.capture.panel_dock.QCursor.pos",return_value=edge+QPoint(0,50)):
            panel.check_edge()
        with patch("fastcapture.capture.panel_dock.QCursor.pos",return_value=edge):
            panel.check_edge()
            self.assertFalse(panel.collapsed)

    def test_old_external_destination_opens_internal_editor(self):
        settings = QSettings()
        settings.setValue("capture/destination", "外部编辑器")
        control = Controller(viewer_only=True)
        self.addCleanup(control.panel.close)
        self.assertEqual(settings.value("capture/destination"), "编辑器")
        menu = next(a.menu() for a in control.tray_menu.actions() if a.text()=="截图输出")
        self.assertNotIn("外部编辑器", [a.text() for a in menu.actions()])
        with patch.object(control, "output") as output:
            control.acquired("region", (self.img, self.img.rect()))
            output.assert_called_once_with(self.img, "编辑器", None, prefer_editor=True)
            output.reset_mock()
            control.scrolled(self.img, "")
            output.assert_called_once_with(self.img, "编辑器", None, prefer_editor=True)
        next(a for a in menu.actions() if a.text()=="剪贴板").trigger()
        self.assertEqual(control.capture_destination("region"), "剪贴板")
        control.panel_capture = True
        self.assertEqual(control.capture_destination("region"), "编辑器")
        self.assertEqual(control.capture_destination("autosave"), "自动保存")

    def test_new_symbols_draw_save_reload_and_visible_captions(self):
        d=DrawDialog(self.img,[])
        d.show()
        self.qt.processEvents()
        c=d.canvas
        c.resetTransform()
        for key in ("blockarrow","star","bracket","brace","check","cross"):
            b=d.buttons[key]
            self.assertTrue(not d.tool_actions[key].icon().isNull())
            d.tool_actions[key].trigger()
            self.assertEqual(b.text(),b.accessibleName())
            if key=="star":d.stroke_width.setValue(2)
            view=c.viewport()
            a,b=[c.mapFromScene(QPointF(*p)) for p in ((12,14),(62,56))]
            QTest.mousePress(view,Qt.LeftButton,pos=a)
            QTest.mouseMove(view,b)
            QTest.mouseRelease(view,Qt.LeftButton,pos=b)
            self.assertEqual(c.marks[-1]["kind"],key)
            self.assertNotEqual(flatten(self.img,[c.marks[-1]]),self.img)
        d.tool_actions["ovalcallout"].trigger()
        QTest.mouseClick(c.viewport(),Qt.LeftButton,pos=c.mapFromScene(QPointF(5,5)))
        d.content.setPlainText("说明\n第二行")
        QTest.keyClick(d.content,Qt.Key_Return,Qt.ControlModifier)
        self.assertEqual(len(c.marks),7)
        self.assertEqual(c.marks[-1]["text"],"说明\n第二行")
        self.assertNotEqual(flatten(self.img,[c.marks[-1]]),self.img)
        project=Path(self.temp.name)/"symbols.fcimg"
        save_file(project,self.img,c.marks)
        self.assertEqual(load_file(project)[1],c.marks)
        d.reject()

    def test_global_dispatch_and_sync_from_viewer(self):
        import ctypes
        from ctypes import wintypes
        resident=self.app
        viewer=Controller(True)
        with patch.object(windows.user,"RegisterHotKey",return_value=1),patch.object(windows.user,"UnregisterHotKey"),patch.object(resident,"command") as execute:
            resident.show_panel()
            values=viewer.shortcuts.values()
            values[viewer.shortcuts.capture_ids["scroll"]]="Ctrl+Shift+F16"
            viewer.apply_shortcuts(values)
            resident.sync_shortcuts()
            self.assertEqual(resident.global_values[resident.shortcuts.capture_ids["scroll"]],"Ctrl+Shift+F16")
            message=wintypes.MSG()
            message.message=0x0312
            message.wParam=max(resident.hotkeys.callbacks)
            handled,_=resident.hotkeys.nativeEventFilter(b"windows_generic_MSG",ctypes.addressof(message))
            self.assertTrue(handled)
            self.qt.processEvents()
            execute.assert_called_once_with("scroll")
            resident.hotkeys.close()
            resident.hotkeys=None
        resident.tray.hide()
        viewer.panel.close()

if __name__=="__main__":
    unittest.main()
