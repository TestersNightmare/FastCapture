"""Single-canvas PhotoCraft tools and layer edits on the left secondary display."""
import unittest
from unittest.mock import patch
from pathlib import Path
from PySide6.QtCore import Qt,QPointF,QRectF
from PySide6.QtGui import QColor,QImage,QPainterPath
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from fastcapture.app.application import Controller
from fastcapture.viewer.viewer import EditingWindow
from fastcapture.documents.document import flatten
from fastcapture.editor.compact_workbench import SLOTS


class CompactWorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.app=QApplication.instance()
        left,=[s for s in self.app.screens() if s!=self.app.primaryScreen() and s.geometry().right()<self.app.primaryScreen().geometry().left()]
        self.image=QImage(320,200,QImage.Format_ARGB32_Premultiplied)
        self.image.fill(QColor("#c4c9ce"))
        self.win=EditingWindow(app=Controller(True),image=self.image,screen=left)
        self.win.resize(1090,735)
        self.win.move(left.availableGeometry().center()-self.win.rect().center())
        self.win.show()
        self.app.processEvents()
        self.assertTrue(left.availableGeometry().contains(self.win.frameGeometry()))
        self.b=self.win.workbench
        self.d=self.win.ink
        self.addCleanup(self.win.reject)
        errors=patch("fastcapture.editor.compact_workbench.QMessageBox.warning",side_effect=lambda w,title,msg: self.fail(title+" "+msg))
        errors.start()
        self.addCleanup(errors.stop)

    def test_compact_annotations_and_layers(self):
        self.assertFalse(hasattr(self.win,"layout_button"))
        self.assertEqual(self.win._fc_title.height(),29)
        self.assertEqual(len(self.b.buttons),len(SLOTS))
        self.b.layer_action("new")
        self.b.values["fill"].setValue(65)
        self.b.buttons["arrow"].click()
        self.b.apply_preset(1)
        canvas=self.d.canvas
        for position,op in (((32,42),"press"),((210,140),"move"),((210,140),"release")):
            p=canvas.mapFromScene(QPointF(*position))
            if op=="press":QTest.mousePress(canvas.viewport(),Qt.LeftButton,pos=p)
            elif op=="move":QTest.mouseMove(canvas.viewport(),p)
            else:QTest.mouseRelease(canvas.viewport(),Qt.LeftButton,pos=p)
        self.assertEqual(len(self.d.marks),1)
        self.assertEqual(self.d.marks[0]["line_end"],"空心箭头")
        self.assertEqual(self.d.marks[0]["fill_opacity"],65)
        mark=dict(kind="rect",points=[[80,40],[180,120]],width=2,color="#345678",fill="#557788")
        self.d.change(self.d.marks+[mark],1)
        before=flatten(self.d.base,self.d.marks)
        self.b.layer_action("merge")
        self.assertEqual(len(self.d.marks),1)
        after=flatten(self.d.base,self.d.marks)
        # Rasterizing a translucent stack introduces at most one rounding level per channel.
        delta=max(abs(a-b) for a,b in zip(bytes(before.constBits()),bytes(after.constBits())))
        self.assertLessEqual(delta,1)
        self.d.history(False)
        self.assertEqual(len(self.d.marks),2)
        self.b.buttons["polyline"].click()
        self.app.processEvents()
        self.assertLess(self.d.property_view.mapTo(self.win,self.d.property_view.rect().bottomLeft()).y(),
                        self.b.tabs.mapTo(self.win,self.b.tabs.rect().topLeft()).y())
        self.assertTrue(self.win.grab().save(str(Path("build/compact-photocraft.png").resolve())))

    def test_shift_layer_copy_delete_and_adjacent_focus(self):
        b,d=self.b,self.d
        for name in "ABCD":
            mark=dict(kind="rect",points=[[10,10],[20,20]],width=1,color="#225566",layer_name=name)
            d.change(d.marks+[mark],len(d.marks))
        view=b.rows
        def click(row,mods=Qt.NoModifier):
            pos=view.visualItemRect(view.item(row)).center()
            QTest.mouseClick(view.viewport(),Qt.LeftButton,mods,pos)
        click(1)
        click(2,Qt.ShiftModifier)
        self.assertEqual(sorted(view.row(v) for v in view.selectedItems()),[1,2])
        b.sync()
        from PySide6.QtWidgets import QPushButton
        buttons={btn.accessibleName():btn for btn in b.rail.findChildren(QPushButton)}
        buttons["复制图层"].click()
        self.assertEqual([m["layer_name"] for m in d.marks],["A","B","C","B 副本","C 副本","D"])
        self.assertIsNot(d.marks[1]["points"],d.marks[3]["points"])
        self.assertEqual(len(view.selectedItems()),2)
        buttons["删除图层"].click()
        self.assertEqual(d.marks[b.selected()]["layer_name"],"C")
        self.assertEqual(len(view.selectedItems()),1)
        buttons["删除图层"].click()
        self.assertEqual(d.marks[b.selected()]["layer_name"],"B")
        click(view.count()-2)
        buttons["删除图层"].click()
        self.assertEqual(b.selected(),-1)
        d.history(False)
        self.assertEqual([m["layer_name"] for m in d.marks],["A","B","D"])

    def test_status_modes_radius_and_numeric_width(self):
        b,d=self.b,self.d
        self.choose("RectMarquee")
        modes=b.craft.fields["mode"][1]
        radius=b.craft.fields["radius"][1]
        self.assertEqual(radius.value(),0)
        self.app.processEvents()
        self.assertTrue(radius.isVisible())
        self.assertLess(radius.mapTo(self.win,radius.rect().bottomLeft()).y(),
                        b.tabs.mapTo(self.win,b.tabs.rect().topLeft()).y())
        short=radius.width()
        radius.setValue(999)
        self.assertEqual(radius.width(),short)
        self.assertEqual(radius.suffix(),"")
        QTest.mouseClick(radius.lineEdit(),Qt.LeftButton)
        self.assertEqual(radius.lineEdit().selectedText(),"999")
        radius.setValue(15)
        self.gesture([(30,30),(100,90)])
        self.assertTrue(d.canvas.mask.contains(QPointF(55,55)))
        self.assertFalse(d.canvas.mask.contains(QPointF(31,31)))
        modes.group.button(1).click()
        self.gesture([(120,40),(180,90)])
        self.assertTrue(d.canvas.mask.contains(QPointF(55,55)))
        self.assertTrue(d.canvas.mask.contains(QPointF(150,60)))
        modes.group.button(2).click()
        self.gesture([(110,30),(190,100)])
        self.assertFalse(d.canvas.mask.contains(QPointF(150,60)))
        self.choose("EllipseMarquee")
        self.assertFalse(radius.isVisible())
        self.choose("arrow")
        b.preset.group.button(1).click()
        self.assertEqual(d.extra["line_end"],"空心箭头")
        field=d.extra_strip.controls["line_end"][1]
        field.group.button(4).click()
        self.assertEqual(d.extra["line_end"],"圆点")
        self.assertFalse(any("任意角度" in label for _,label in b.families["adjust"]))

    def test_grouped_tool_parameters_at_two_widths(self):
        from fastcapture.editor.compact_workbench import NATIVE_NAMES, ZOOMS
        from fastcapture.editor.draw_styles import FIELDS
        b,d=self.b,self.d
        bar=b.parameters
        # Every declared annotation parameter has a reachable field, even when it is conditional.
        bound={widget for fields in bar.fields.values() for _,widget in fields}
        self.assertTrue(all(d.extra_strip.controls[k][0] in bound for k,*_ in FIELDS))
        for width in (1090,560):
            self.choose("move")
            self.app.processEvents()
            self.win.resize(width,self.win.height())
            self.app.processEvents()
            # Changing tools may raise the window minimum for its footer. Exercise the option row
            # at the requested width independently of that separate window constraint.
            b.options.setMaximumWidth(width-b.rail.width()-2)
            commands={"adjust","colors","effects","picker","undo","redo","save",*ZOOMS}
            for family in [tool for _,tools in SLOTS for tool in tools if tool not in commands]:
                self.choose(family)
                self.app.processEvents()
                current=b.craft.panel if family in NATIVE_NAMES else bar
                self.assertLessEqual(current.width(),width-b.rail.width())
                seen=set()
                for i,(key,_,cells,_) in enumerate(current.pages):
                    current.select_page(i)
                    current.row.activate()
                    for cell in cells:
                        self.assertTrue(cell.isVisible(),(width,family,key))
                        side=self.win._fc_title.height()-1
                        self.assertEqual((cell.y(),cell.height(),cell.x()%side,cell.width()%side),(0,side,0,0))
                        self.assertTrue(current.rect().contains(cell.geometry()),(width,family,key,cell.geometry(),current.rect()))
                        self.assertNotIn(cell,seen)
                        seen.add(cell)
                if family=="arrow":
                    self.assertIn(d.extra_strip.controls["end_size"][0],bar.omit)
                if family=="number":
                    self.assertIn(d.extra_strip.controls["badge"][0].parentWidget(),seen)
                    self.assertNotIn(d.font_size.parentWidget(),seen)
                if family=="Hand":
                    self.assertFalse(current.pages)
        self.choose("arrow")
        i=next(i for i,(_,_,cells,_) in enumerate(bar.pages) if d.extra_strip.controls["line_end"][0].parentWidget() in cells)
        bar.select_page(i)
        choice=d.extra_strip.controls["line_end"][1]
        self.assertTrue(choice.isVisible())
        choice.group.button(2).click()
        self.assertEqual(d.extra["line_end"],"空心箭头")
        self.assertEqual(bar.current[0],"端点")
        b.options.setMaximumWidth(16777215)
        self.win.resize(1090,self.win.height())
        self.choose("arrow")
        bar.select_page(0)
        self.app.processEvents()
        from fastcapture.ui.ui_theme import apply_theme
        for theme in ("dark","light"):
            apply_theme(self.app,theme)
            self.app.processEvents()
            cell=d.stroke_button.parentWidget()
            cell_image=cell.grab().toImage().scaled(cell.size())
            y=cell.height()//2
            self.assertEqual(cell_image.pixelColor(cell.width()-1,y),cell.palette().mid().color())
            self.assertEqual(cell_image.pixelColor(cell.width()-2,y),cell.palette().button().color())
        self.assertTrue(b.option_row.grab().save(str(Path("build/editor-arrow-parameters.png").resolve())))

    def test_shape_faces_and_typography_grid(self):
        from fastcapture.editor.compact_workbench import PRESETS, RailGrip
        from fastcapture.ui.option_widgets import PARAMETER_CELL
        from fastcapture.editor.draw_styles import BADGE_FONT_SIZES
        b,d=self.b,self.d
        self.assertEqual(b.options.height(),self.win._fc_title.height())
        self.assertEqual(b.parameters.height(),PARAMETER_CELL)
        grip=b.rail.findChild(RailGrip)
        image=grip.grab().toImage().scaled(grip.size())
        self.assertTrue(all(image.pixelColor(x,grip.height()-1)==grip.palette().mid().color()
                            for x in range(grip.width())))
        for family in ("rect","solid_rect"):
            button=b.buttons[family]
            self.assertIsNone(button.menu())
            button.click()
            for i,(label,tool,props) in enumerate(PRESETS[family]):
                face=b.preset.group.button(i)
                self.assertTrue(face.isVisible(),(family,i,face.isHidden(),b.preset.isHidden(),b.option_row.strip.isHidden(),b.option_row.isVisible()))
                self.assertEqual((face.width(),face.height()),(PARAMETER_CELL,PARAMETER_CELL))
                face.click()
                self.assertEqual((d.preset, d.extra["geometry_style"]),(tool,props["geometry_style"]))
            self.choose("move")
            button.click()
            self.assertEqual(b.preset.currentText(),PRESETS[family][-1][0])
        self.choose("text")
        self.assertEqual(b.parameters.current,("字体",0))
        self.assertTrue(d.font_size.field.isVisible())
        self.assertFalse(d.bend.isVisible())
        self.assertTrue(b.option_row.grab().save(str(Path("build/editor-text-grid.png").resolve())))
        self.choose("number")
        self.assertIsNone(b.buttons["number"].menu())
        self.assertTrue(b.preset.isHidden())
        badge=d.extra_strip.controls["badge"][1]
        self.assertTrue(badge.isVisible())
        badge.group.button(3).click()
        self.assertEqual(d.extra["badge"],"菱形")
        sizes=d.extra_strip.controls["badge_size"][1]
        for i,(name,size) in enumerate(BADGE_FONT_SIZES.items()):
            button=sizes.group.button(i)
            self.assertTrue(button.isVisible())
            self.assertEqual(button.text(),name)
            self.assertEqual(button.font().pixelSize(),round(button.height()*.78*size/12))
        self.assertFalse(d.font_size.isVisible())
        self.assertTrue(b.options.grab().save(str(Path("build/editor-number-grid.png").resolve())))

    def test_left_variant_strip_and_number_cell_edges(self):
        from fastcapture.editor.compact_workbench import NATIVE_NAMES, PRESETS
        from fastcapture.ui.option_widgets import PARAMETER_CELL
        from fastcapture.ui.ui_theme import apply_theme
        b,d=self.b,self.d
        for family,entries in b.families.items():
            self.assertIsNone(b.buttons[family].menu())
            b.buttons[family].click()
            self.app.processEvents()
            self.assertEqual(b.preset.labels,[label for _,label in entries])
            self.assertEqual([b.preset.group.button(i).toolTip() for i in range(len(entries))],b.preset.labels)
            self.assertEqual(b.option_row.strip.x(),0)
            self.assertEqual(b.options.x(),b.option_row.strip.width())
            if family in ("adjust","colors","effects","zoom"):continue
            for i,(tool,_) in enumerate(entries):
                button=b.preset.group.button(i)
                button.click()
                if tool in NATIVE_NAMES:
                    self.assertEqual(b.craft.tool,tool)
                    self.assertIs(b.options.currentWidget(),b.craft_options)
                else:
                    self.assertEqual(d.preset,tool)
                    self.assertIs(b.options.currentWidget(),b.annotation_options)
        b.buttons["colors"].click()
        b.option_row.setMaximumWidth(360)
        self.app.processEvents()
        next_button=b.option_row.arrows[1]
        self.assertTrue(next_button.isVisible() and next_button.isEnabled())
        next_button.click()
        self.assertGreater(b.option_row.view.horizontalScrollBar().value(),0)
        b.option_row.arrows[0].click()
        self.assertEqual(b.option_row.view.horizontalScrollBar().value(),0)
        b.option_row.setMaximumWidth(16777215)
        self.click_variant("text","曲线文字")
        self.assertEqual(d.current_kind(),"curvetext")
        self.app.processEvents()
        self.assertEqual(b.parameters.tabs.mapTo(b.option_row,b.parameters.tabs.rect().topLeft()).x(),2*PARAMETER_CELL)
        self.assertTrue(b.option_row.grab().save(str(Path("build/editor-text-variant-strip.png").resolve())))
        self.choose("number")
        for theme in ("light","dark"):
            apply_theme(self.app,theme)
            self.app.processEvents()
            for key in ("badge","badge_size"):
                box,choices=d.extra_strip.controls[key]
                cell=box.parentWidget()
                label=box.layout().itemAt(0).widget()
                btn=choices.group.checkedButton()
                self.assertEqual(btn.size().toTuple(),(PARAMETER_CELL,PARAMETER_CELL))
                self.assertEqual(cell.width(),label.width()+len(choices.labels)*PARAMETER_CELL)
                self.assertEqual(choices.mapTo(cell,choices.rect().topLeft()).x(),label.width())
                image=btn.grab().toImage().scaled(btn.size())
                for x,y in ((1,1),(btn.width()-2,btn.height()-2)):
                    self.assertEqual(image.pixelColor(x,y),btn.palette().highlight().color())

    def test_switch_effect_from_variant_strip_rolls_back_preview(self):
        from PySide6.QtCore import QTimer
        b,d=self.b,self.d
        source=d.base.copy()
        states=[]
        def first():
            bar=b.inline_effect
            bar.controls["brightness"].setValue(80)
            self.app.processEvents()
            b.preset.group.button(b.preset.labels.index("调整光照…")).click()
        def second():
            bar=b.inline_effect
            if bar is None or "shadows" not in bar.controls:
                QTimer.singleShot(10,second)
                return
            states.append(b.win.editor.image==source)
            bar.reject()
        QTimer.singleShot(0,first)
        QTimer.singleShot(10,second)
        self.click_variant("colors","调整颜色…")
        QTest.qWait(120)
        self.assertEqual(states,[True])
        self.assertEqual(d.base,source)
        self.assertFalse(d.undo)

    def test_grouped_watermark_effect_and_folded_choices(self):
        from PySide6.QtCore import QTimer
        b=self.b
        self.win.resize(560,self.win.height())
        failures=[]
        inspected=[]
        def check():
            try:
                bar=b.inline_effect.parameters
                inspected.append(bar.isVisible())
                self.assertEqual({p[0][0] for p in bar.pages},{"边框","阴影","水印"})
                bar.setFixedWidth(230)
                self.app.processEvents()
                control=b.inline_effect.controls["position"]
                i=next(i for i,(_,_,cells,_) in enumerate(bar.pages) if control.parentWidget() in cells)
                bar.select_page(i)
                self.app.processEvents()
                self.assertTrue(control.isVisible())
                self.assertTrue(control.folded and control.folded.isVisible())
                control.populate_menu()
                control.folded.menu().actions()[1].trigger()
                self.assertEqual(b.inline_effect.values()["position"],control.labels[1])
                for i,(_,_,cells,_) in enumerate(bar.pages):
                    bar.select_page(i)
                    bar.row.activate()
                    for cell in cells:
                        self.assertTrue(bar.rect().contains(cell.geometry()),(bar.current,bar.width(),cell.geometry(),bar.selector.width()))
            except Exception as exc:failures.append(exc)
            finally:
                if b.inline_effect:b.inline_effect.reject()
        QTimer.singleShot(0,check)
        self.click_variant("effects","边缘效果与水印…")
        self.assertEqual(inspected,[True])
        if failures:raise failures[0]

    def test_status_effect_preview_apply_cancel_and_undo(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QSlider
        b,d=self.b,self.d
        original=d.base.copy()
        observations=[]
        def adjust(accept):
            bar=b.inline_effect
            if bar is None:return
            try:
                observations.append((bar.isWindow(),bar.isVisible(),bar.isEnabled() and bar.parentWidget() is b.options and bar.mapTo(self.win,bar.rect().bottomLeft()).y()<b.tabs.mapTo(self.win,b.tabs.rect().topLeft()).y(),
                                     len(bar.findChildren(QSlider))))
                bar.controls["brightness"].setValue(50)
            finally:
                if accept:bar.accept()
                else:bar.reject()
        for accept in (False,True):
            QTimer.singleShot(0,lambda ok=accept:adjust(ok))
            self.click_variant("colors","调整颜色…")
            self.assertEqual(observations[-1],(False,True,True,0))
            self.assertEqual(d.preset,"move")
            self.assertEqual(d.base==original,not accept)
        b.buttons["undo"].click()
        self.assertEqual(d.base,original)

    def test_screen_picker_updates_foreground_and_cancels(self):
        from PySide6.QtGui import QScreen,QPixmap
        b,d=self.b,self.d
        view=d.canvas.viewport()
        pos=view.rect().center()
        point=view.mapToGlobal(pos)
        screen=self.win.screen()
        self.assertTrue(screen.geometry().contains(point))
        pixel=QPixmap(1,1)
        pixel.fill(QColor("#336699"))
        b.buttons["picker"].click()
        self.assertTrue(b.picker.active)
        with patch.object(QScreen,"grabWindow",autospec=True,return_value=pixel) as sample:
            QTest.mouseClick(view,Qt.LeftButton,pos=pos)
            local=point-screen.geometry().topLeft()
            self.assertEqual(sample.call_args.args[-5:],(0,local.x(),local.y(),1,1))
        self.assertFalse(b.picker.active)
        self.assertEqual(b.wells[1].property("color"),"#336699")
        self.assertFalse(d.undo)
        self.choose("arrow")
        self.assertEqual(d.canvas.color,"#336699")
        original=d.canvas.color
        b.buttons["picker"].click()
        QTest.keyClick(view,Qt.Key_Escape)
        self.assertFalse(b.picker.active)
        self.assertEqual(d.canvas.color,original)

    def test_native_glyph_and_parameter_ink(self):
        from fastcapture.ui.icons import EDITOR_ART,editor_icon,icon
        from fastcapture.ui.ui_theme import apply_theme
        for theme in ("dark","light"):
            apply_theme(self.app,theme)
            expected=self.app.palette().link().color().name()
            for art in (editor_icon("draw"),editor_icon("magnet"),icon("symbol/▶")):
                image=art.pixmap(32,32).toImage()
                colors={image.pixelColor(x,y).name() for x in range(32) for y in range(32)
                        if image.pixelColor(x,y).alpha()==255}
                self.assertEqual(colors,{expected})
        self.assertEqual(EDITOR_ART["draw"],"pencil")
        self.choose("RectMarquee")
        button=self.b.craft.fields["mode"][1].group.button(0)
        self.assertEqual(button.width(),button.height())
        self.assertEqual(button.iconSize().width(),self.win._fc_title.height()-1)

    def test_editor_single_dividers_and_shared_accent(self):
        from fastcapture.ui.icons import icon
        from fastcapture.ui.ui_theme import apply_theme
        b=self.b
        fill,opacity=b.values["fill"],b.values["opacity"]
        self.assertEqual(fill.width(),opacity.width())
        self.assertEqual(fill.x(),0)
        self.assertEqual(fill.geometry().right()+1,opacity.x())
        self.assertEqual(opacity.geometry().right(),opacity.parentWidget().rect().right())
        self.assertEqual(fill.width()*2,b.buttons["move"].width()*3)
        for theme in ("light","dark","light"):
            apply_theme(self.app,theme)
            self.app.processEvents()
            ink=self.app.palette().link().color().name()
            self.choose("move")
            for art in (icon("moon"),icon("open"),icon("editor/gradient"),b.buttons["move"].icon(),icon("palette/256")):
                image=art.pixmap(48,48).toImage()
                colors={image.pixelColor(x,y).name() for x in range(image.width()) for y in range(image.height())
                        if image.pixelColor(x,y).alpha()==255}
                self.assertEqual(colors,{ink})
            move=b.buttons["move"]
            # Sample the first two cells together so a doubled line or an inset highlight is visible.
            strip=move.parentWidget().grab().toImage().scaled(move.parentWidget().size())
            x=move.geometry().right()
            y=move.y()+2
            self.assertEqual(strip.pixelColor(x-1,y),move.palette().highlight().color())
            self.assertEqual(strip.pixelColor(x,y),move.palette().mid().color())
            self.assertNotEqual(strip.pixelColor(x+1,y),move.palette().mid().color())

    def test_text_creates_new_layer_and_commits_to_move(self):
        b,d=self.b,self.d
        b.layer_action("new")
        before=b.rows.count()
        self.choose("text")
        self.gesture([(44,30)])
        d.content.setPlainText("第一行")
        self.assertEqual(b.rows.count(),before+1)
        self.gesture([(180,125)])
        self.assertEqual(d.marks[-1]["text"],"第一行")
        self.assertTrue(d.marks[0].get("blank_layer"))
        self.assertEqual(b.rows.count(),before+1)
        self.assertEqual(d.canvas.selected,1)
        self.assertTrue(b.buttons["move"].isChecked())
        d.history(False)
        self.assertEqual(b.rows.count(),before)
        self.choose("text")
        self.gesture([(60,64)])
        d.content.setPlainText("放弃")
        QTest.keyClick(d.content,Qt.Key_Escape)
        self.assertEqual(b.rows.count(),before)

    def test_capture_panel_repeats_into_active_document(self):
        from PySide6.QtCore import QRect
        control=self.win.editor.app
        screen=self.win.screen()
        browser=control.edit(self.image.copy())
        control.viewer_only=False
        control.panel.show()
        def take(color):
            shot=self.image.copy()
            shot.fill(QColor(color))
            # Deliver the scheduled capture deterministically, using only a synthetic left-screen tile.
            bounds=QRect(screen.geometry().topLeft(),shot.size())
            with patch("fastcapture.app.application.QTimer.singleShot") as schedule:
                control.command("screen")
                self.assertTrue(control.busy)
            with patch("fastcapture.app.application.desktop",return_value=(shot,bounds,[(screen,bounds,shot)])):
                schedule.call_args.args[-1]()
            self.app.processEvents()
            self.assertTrue(control.panel.isVisible())
        take("#263849")
        self.assertEqual(len(control.editors),2)
        self.assertEqual(control.host.current().image.pixelColor(0,0).name(),"#263849")
        # A non-panel capture must also open the internal editor when only the browser was visible.
        self.assertIsInstance(control.last_document, EditingWindow)
        self.assertEqual(control.last_document.workbench.tabs.count(), 1)
        browser.open_draw()
        editor=browser.draw_window
        self.assertIsNone(QApplication.activeModalWidget())
        QTest.qWait(40)
        original_mark=dict(kind="rect",points=[[10,10],[25,25]],width=1,color="#334455")
        editor.ink.change([original_mark],0)
        take("#abc123")
        take("#345678")
        self.assertEqual(editor.workbench.tabs.count(),3)
        self.assertEqual(editor.ink.base.pixelColor(0,0).name(),"#345678")
        editor.workbench.tabs.setCurrentIndex(1)
        self.assertEqual(editor.ink.base.pixelColor(0,0).name(),"#abc123")
        self.assertEqual(len(control.editors),4)
        paired=control.editors[2]
        editor.ink.change([original_mark],0)
        self.assertEqual(paired.marks,[original_mark])
        editor.workbench.tabs.setCurrentIndex(2)
        paired.history(False)
        self.assertFalse(editor.workbench.documents[1]["marks"])
        paired.history(True)
        self.assertEqual(editor.workbench.documents[1]["marks"],[original_mark])
        paired.change(paired.image,[])
        self.assertFalse(editor.workbench.documents[1]["marks"])
        self.assertEqual(editor.ink.base.pixelColor(0,0).name(),"#345678")
        control.host.raise_()
        control.host.activateWindow()
        QTest.qWait(70)
        take("#cc1749")
        self.assertEqual(len(control.editors),5)
        self.assertEqual(editor.workbench.tabs.count(),4)
        editor.workbench.tabs.setCurrentIndex(0)
        self.assertEqual(editor.ink.marks,[original_mark])
        from PySide6.QtWidgets import QMessageBox
        with patch("fastcapture.editor.compact_workbench.QMessageBox.question",return_value=QMessageBox.Discard):
            editor.accept()
        self.assertEqual(browser.marks,[original_mark])
        control.panel.hide()
        control.host.hide()

    def test_capture_project_save_as_keeps_dotted_seconds(self):
        from datetime import datetime
        from fastcapture.documents.document import PROJECT
        editor=self.win.editor
        editor.suggested_name=None
        with patch("fastcapture.documents.document.datetime") as clock, patch("fastcapture.editor.editor.QFileDialog.getSaveFileName",return_value=("","")) as choose:
            clock.now.return_value=datetime(2026,12,7,14,16,53)
            self.assertFalse(editor.save(as_new=True,project=True))
        self.assertEqual(Path(choose.call_args.args[2]).name,"2026.12.07_14.16.53"+PROJECT)

    def test_panel_screenshots_open_one_editor_with_named_tabs(self):
        from datetime import datetime
        from tempfile import TemporaryDirectory
        from PySide6.QtCore import QRect,QSettings
        control=self.win.editor.app
        control.viewer_only=False
        browser=control.edit(self.image.copy())
        screen=self.win.screen()
        bounds=QRect(screen.geometry().topLeft(),self.image.size())
        button=next(b for b in control.panel.buttons if b.toolTip()=="全屏截图")
        # Panel captures still open editor tabs when the tray has an explicit Office output.
        control.set_destination("Word")
        with TemporaryDirectory() as folder:
            QSettings().setValue("files/directory",folder)
            with patch("fastcapture.documents.document.datetime") as clock,patch("fastcapture.app.application.desktop",return_value=(self.image,bounds,[(screen,bounds,self.image)])),patch("fastcapture.integrations.integration.send_to") as external:
                clock.now.return_value=datetime(2026,12,7,12,34,56)
                for _ in range(2):
                    with patch("fastcapture.app.application.QTimer.singleShot") as schedule:button.click()
                    schedule.call_args.args[-1]()
                    self.app.processEvents()
                external.assert_not_called()
            editor,=[w for w in control.aux if isinstance(w,EditingWindow)]
            bench=editor.workbench
            names=["2026.12.07_12.34.56.png","2026.12.07_12.34.56_01.png"]
            self.assertEqual([bench.tabs.tabText(i) for i in range(bench.tabs.count())],names)
            self.assertEqual(bench.tab_index,1)
            self.assertEqual(list(Path(folder).iterdir()),[])
            self.assertEqual([v.suggested_name for v in control.editors[1:]],names)
            bench.tabs.setCurrentIndex(0)
            editor.accept()
            self.assertEqual((bench.tabs.count(),bench.tabs.tabText(0)),(1,names[1]))
            self.assertEqual(bench.tab_index,0)
            editor.accept()
            self.assertEqual(sorted(p.name for p in Path(folder).iterdir()),names)
            self.assertEqual([v.path.name for v in control.editors[1:]],names)
            self.assertIsNone(control.editors[1].capture_link)
            self.assertIsNone(control.editors[2].capture_link)
        control.host.hide()

    def test_capture_during_live_effect(self):
        from PySide6.QtCore import QTimer
        b,d=self.b,self.d
        control=self.win.editor.app
        control.aux.append(self.win)
        control.edit(self.image.copy())
        observed=[]
        def capture():
            try:
                control.output(self.image,"编辑器",self.win)
                control.output(self.image,"编辑器",self.win)
                observed.extend((b.tabs.count(),len(control.editors),b.tab_index,
                                 control.editors[-1].capture_link.doc is b.documents[-1]))
            finally:b.inline_effect.accept()
        QTimer.singleShot(0,capture)
        self.click_variant("colors","调整颜色…")
        self.app.processEvents()
        self.assertEqual(observed,[3,3,0,True])
        self.assertEqual(b.tab_index,2)
        self.assertEqual(d.base,self.image)
        self.assertFalse(d.undo)
        for i in (2,1):b.close_tab(i,force=True)
        control.host.hide()

    def test_capture_link_save_detach_and_editor_only(self):
        from tempfile import TemporaryDirectory
        control=self.win.editor.app
        control.aux.append(self.win)
        control.output(self.image,"编辑器",self.win)
        self.assertEqual(self.b.tabs.count(),2)
        self.assertFalse(control.editors)
        self.b.close_tab(1,force=True)
        control.edit(self.image.copy())
        control.output(self.image,"编辑器",self.win)
        v=control.editors[-1]
        mark=dict(kind="rect",points=[[20,25],[80,90]],color="#cc2010",width=3)
        v.change(v.image,[mark])
        self.assertEqual(self.d.marks,[mark])
        with TemporaryDirectory() as folder:
            control.host.settings.setValue("files/directory",folder)
            with patch("fastcapture.editor.editor.QFileDialog.getSaveFileName",side_effect=AssertionError):
                self.assertTrue(v.save())
            path=v.path
            self.assertEqual(path.parent,Path(folder))
            self.assertEqual(self.b.documents[1]["path"],path)
            self.assertTrue(path.is_file())
            self.d.history(False)
            self.assertFalse(v.marks)
            self.assertTrue(self.b.close_tab(1,force=True))
            self.assertIsNone(v.capture_link)
            v.history(True)
            self.assertEqual(v.marks,[mark])
        control.output(self.image,"编辑器",self.win)
        closing=control.editors[-1]
        control.editor_closed(closing)
        self.assertNotIn("link",self.b.documents[-1])
        self.d.change([mark],0)
        self.assertEqual(self.d.marks,[mark])
        self.b.close_tab(1,force=True)
        control.host.hide()

    def test_continuous_tools_and_mixed_history(self):
        b,d=self.b,self.d
        self.choose("number")
        self.gesture([(40,50)])
        self.gesture([(100,60)])
        self.assertEqual(d.preset,"number")
        self.assertEqual(len(d.marks),2)
        self.assertEqual(d.marks[1]["step_index"],d.marks[0]["step_index"]+1)
        previous=flatten(d.base,d.marks)
        self.click_variant("adjust","顺时针旋转")
        self.assertEqual(d.preset,"move")
        rotated=flatten(d.base,d.marks)
        self.assertEqual(rotated.width(),previous.height())
        b.buttons["undo"].click()
        self.assertEqual(flatten(d.base,d.marks),previous)
        b.buttons["undo"].click()
        self.assertEqual(len(d.marks),1)
        b.buttons["redo"].click()
        b.buttons["redo"].click()
        self.assertEqual(flatten(d.base,d.marks),rotated)

    def test_callout_preview_and_rail(self):
        from PySide6.QtWidgets import QSlider
        b,d=self.b,self.d
        self.choose("callout")
        self.gesture([(20,40)])
        self.assertIsNotNone(d.bubble_preview())
        self.assertTrue(d.content.hasFocus())
        d.content.setPlainText("说明")
        d.apply_text()
        self.assertEqual(d.preset,"callout")
        self.assertEqual(d.marks[-1]["text"],"说明")
        self.assertFalse(any(s.isVisible() for s in d.property_view.findChildren(QSlider)))
        self.assertTrue(b.rows.alternatingRowColors())
        self.assertEqual(b.rows.visualItemRect(b.rows.item(0)).height(),24)
        self.assertEqual(b.values["fill"].mapTo(b.rail,b.values["fill"].rect().bottomLeft()).y()+1,
                         b.rows.mapTo(b.rail,b.rows.rect().topLeft()).y())
        self.assertEqual([label for _,label in b.families["zoom"]],["放大","缩小","适应窗口","实际大小"])
        self.assertEqual(b.families["adjust"][0][1],"旋转视图")
        self.assertIsNone(b.buttons["Hand"].menu())
        for _ in range(14):b.layer_action("new")
        self.app.processEvents()
        from PySide6.QtWidgets import QScrollArea
        viewport=b.rail.findChild(QScrollArea).viewport()
        save=b.buttons["save"]
        self.assertTrue(viewport.rect().contains(save.mapTo(viewport,save.rect().bottomRight())))

    def test_native_cursor_and_selection_history(self):
        b,d=self.b,self.d
        self.choose("Pencil")
        self.assertEqual(d.canvas.viewport().cursor().shape(),Qt.BitmapCursor)
        self.choose("Hand")
        self.gesture([(30,25),(70,35)])
        self.assertEqual(d.canvas.viewport().cursor().shape(),Qt.OpenHandCursor)
        self.choose("RectMarquee")
        self.gesture([(80,50),(150,110)])
        mask=QPainterPath(d.canvas.mask)
        self.assertFalse(mask.isEmpty())
        b.buttons["undo"].click()
        self.assertTrue(d.canvas.mask.isEmpty())
        self.assertEqual(d.preset,"move")
        b.buttons["redo"].click()
        self.assertEqual(d.canvas.mask,mask)

    def test_flyout_faces_and_wheel_parameters(self):
        from PySide6.QtCore import QPoint
        from PySide6.QtGui import QWheelEvent
        b,d=self.b,self.d
        self.choose("arrow")
        b.apply_preset(1)
        hollow=b.buttons["arrow"].icon().cacheKey()
        self.choose("move")
        b.buttons["arrow"].click()
        self.assertEqual(d.extra["line_end"],"空心箭头")
        self.assertEqual(b.buttons["arrow"].icon().cacheKey(),hollow)
        spin=d.stroke_width.field
        start=spin.value()
        pos=spin.rect().center()
        wheel=QWheelEvent(pos,spin.mapToGlobal(pos),QPoint(),QPoint(0,120),Qt.NoButton,Qt.NoModifier,Qt.NoScrollPhase,False)
        self.app.sendEvent(spin,wheel)
        self.assertGreater(spin.value(),start)
        self.choose("blockarrow")
        self.assertEqual(b.buttons["arrow"].property("tool"),"blockarrow")
        self.assertNotEqual(b.buttons["arrow"].icon().cacheKey(),hollow)
        self.click_variant("zoom","实际大小")
        self.assertAlmostEqual(d.canvas.zoom_factor(),1)
        self.assertEqual(d.preset,"move")
        crop=b.buttons["Crop"]
        crop.click()
        self.gesture([(20,20),(50,40),(110,100)])
        self.gesture([(55,60),(65,66)])
        self.assertEqual(d.base.size(),self.image.size())
        QTest.keyClick(d.canvas,Qt.Key_Escape)
        self.assertIsNone(b.craft.crop_box)
        self.assertEqual(b.craft.tool,"Crop")

    def test_marquee_float_and_nudge_history(self):
        from PySide6.QtGui import QPainter
        image=self.image.copy()
        with QPainter(image) as p:p.fillRect(30,30,20,20,Qt.red)
        self.d.change([],base=image)
        self.choose("RectMarquee")
        self.gesture([(26,26),(55,55)])
        before=QPainterPath(self.d.canvas.mask)
        QTest.keyClick(self.d.canvas,Qt.Key_Right)
        self.assertEqual(self.d.canvas.mask,before.translated(1,0))
        self.assertEqual(self.b.craft.tool,"RectMarquee")
        self.gesture([(38,38),(100,38)],Qt.ControlModifier)
        self.assertEqual(self.d.base.pixelColor(38,38).alpha(),0)
        self.assertEqual(self.d.base.pixelColor(100,38),QColor(Qt.red))
        self.b.buttons["undo"].click()
        self.assertEqual(self.d.base,image)
        self.assertEqual(self.d.canvas.mask,before.translated(1,0))

    def test_four_marquees_keep_tool_and_move_outline(self):
        import time
        d,b=self.d,self.b
        pixels=d.base.copy()
        for tool in ("RectMarquee","EllipseMarquee","SingleRowMarquee","SingleColumnMarquee"):
            d.canvas.set_mask()
            self.choose(tool)
            self.gesture([(32,40),(110,120)])
            self.assertFalse(d.canvas.mask.isEmpty(),tool)
            self.assertTrue(b.buttons["RectMarquee"].isChecked(),tool)
            self.assertFalse(b.buttons["move"].isChecked(),tool)
            self.assertEqual(b.craft.tool,tool)
            middle=d.canvas.mask.boundingRect().center()
            # Deliver a hover to this verified secondary-screen viewport independently of OS cursor polling.
            from PySide6.QtCore import QEvent
            from PySide6.QtGui import QMouseEvent
            for point,expected in ((middle,Qt.SizeAllCursor),(QPointF(12,15),Qt.CrossCursor)):
                pos=d.canvas.viewportTransform().map(point)
                global_pos=d.canvas.viewport().mapToGlobal(pos)
                self.assertTrue(self.win.screen().geometry().contains(global_pos.toPoint()))
                event=QMouseEvent(QEvent.MouseMove,QPointF(pos),QPointF(global_pos),Qt.NoButton,Qt.NoButton,Qt.NoModifier)
                self.app.sendEvent(d.canvas.viewport(),event)
                self.assertEqual(d.canvas.viewport().cursor().shape(),expected,tool)
            self.assertEqual(d.base,pixels)
        d.canvas.set_mask()
        self.choose("RectMarquee")
        self.gesture([(32,40)])
        self.assertEqual(b.craft.tool,"RectMarquee")
        b.craft.fields["feather"][1].setValue(3)
        self.gesture([(32,40),(108,110)])
        before=QPainterPath(d.canvas.mask)
        alpha=b.craft.soft_mask.pixelColor(33,42).alpha()
        self.gesture([(58,65),(68,75)])
        self.assertEqual(d.canvas.mask,before.translated(10,10))
        self.assertEqual(b.craft.soft_mask.pixelColor(43,52).alpha(),alpha)
        self.assertEqual(d.base,pixels)
        b.buttons["undo"].click()
        self.assertEqual(d.canvas.mask,before)
        image=QImage(1280,900,QImage.Format_ARGB32)
        image.fill(Qt.white)
        d.change([],base=image)
        self.choose("EllipseMarquee")
        b.craft.complete([QPointF(10,20),QPointF(110,120)],Qt.NoModifier)
        deadline=time.monotonic()+4
        while b.craft.future is not None and time.monotonic()<deadline:QTest.qWait(10)
        self.assertEqual(b.craft.tool,"EllipseMarquee")
        self.assertTrue(d.canvas.mask.contains(QPointF(60,70)))
        self.choose("RectMarquee")
        b.craft.complete([QPointF(10,20),QPointF(120,120)],Qt.NoModifier)
        self.choose("Pencil")
        QTest.qWait(80)
        self.assertEqual(b.craft.tool,"Pencil")

    def test_native_press_release_and_retouch_modifiers(self):
        import fastcapture.editor.craft_pixels as craft_pixels
        canvas=self.d.canvas
        self.choose("MagicWand")
        at=canvas.mapFromScene(QPointF(40,42))
        QTest.mousePress(canvas.viewport(),Qt.LeftButton,pos=at)
        self.assertTrue(canvas.mask.contains(QPointF(40,42)))
        QTest.mouseRelease(canvas.viewport(),Qt.LeftButton,pos=at)
        canvas.set_mask()
        self.choose("PaintBucket")
        previous=self.d.base.copy()
        QTest.mousePress(canvas.viewport(),Qt.LeftButton,pos=at)
        self.assertEqual(self.d.base,previous)
        QTest.mouseRelease(canvas.viewport(),Qt.LeftButton,pos=at)
        self.assertNotEqual(self.d.base,previous)
        for original,inverse in (("Burn","Dodge"),("Dodge","Burn"),("Blur","Sharpen"),("Sharpen","Blur")):
            self.choose(original)
            with patch("fastcapture.editor.craft_pixels.retouch",wraps=craft_pixels.retouch) as fn:
                self.gesture([(50,52),(60,57)],Qt.AltModifier)
                from fastcapture.editor.craft_canvas import EFFECTS
                self.assertEqual(fn.call_args.args[1],EFFECTS.index(inverse))
            self.assertEqual(self.b.craft.tool,original)
        self.choose("CloneStamp")
        with patch("fastcapture.editor.craft_canvas.QMessageBox.information") as alert:
            self.gesture([(30,45)])
            alert.assert_called_once()
        self.gesture([(30,45)],Qt.AltModifier)
        anchor=self.b.craft.anchor
        self.choose("PatternStamp")
        self.gesture([(80,75)],Qt.AltModifier)
        self.assertEqual(self.b.craft.anchor,anchor)
        self.assertEqual(len(set(craft_pixels.pattern_tile(i).cacheKey() for i in range(7))),7)

    def test_quick_selection_pencil_and_smudge(self):
        from PySide6.QtGui import QPainterPath
        b,d=self.b,self.d
        first=QPainterPath()
        first.addRect(20,30,30,30)
        second=first.translated(80,0)
        self.choose("QuickSelection")
        with patch("fastcapture.editor.craft_pixels.selection",side_effect=[first,second,first]):
            self.gesture([(30,40)])
            self.gesture([(110,40)])
            self.assertEqual(d.canvas.mask,first.united(second))
            self.gesture([(30,40)],Qt.AltModifier)
            self.assertEqual(d.canvas.mask,second)
        d.canvas.set_mask()
        self.choose("Pencil")
        self.gesture([(25,25),(35,25)])
        self.gesture([(95,65)],Qt.ShiftModifier)
        self.assertEqual(d.base.pixelColor(65,45),QColor(d.canvas.color))
        self.choose("Smudge")
        import fastcapture.editor.craft_pixels as craft_pixels
        for strength,setting,uses_foreground in ((50,False,False),(100,False,True),(100,True,False)):
            b.craft.fields["strength"][1].setValue(strength)
            b.craft.fields["finger"][1].setChecked(setting)
            with patch("fastcapture.editor.craft_pixels.smudge",wraps=craft_pixels.smudge) as fn:
                self.gesture([(75,30),(100,30)],Qt.AltModifier)
                self.assertEqual(fn.call_args.args[-1] is not None,uses_foreground)
                self.assertEqual(b.craft.option("finger"),setting)
        self.choose("MagneticLasso")
        for point in [(30,30),(90,40),(65,90)]:self.gesture([point],Qt.AltModifier)
        QTest.keyClick(d.canvas,Qt.Key_Backspace)
        self.assertEqual(len(b.craft.fastened),2)
        self.gesture([(65,100)],Qt.AltModifier)
        QTest.keyClick(d.canvas,Qt.Key_Return)
        self.assertTrue(d.canvas.mask.contains(QPointF(63,54)))
        self.assertEqual(b.craft.tool,"MagneticLasso")

    def test_view_double_click_target(self):
        b,d=self.b,self.d
        b.buttons["adjust"].click()
        self.assertEqual((b.preset.currentIndex(),b.craft.tool),(0,"RotateView"))
        d.canvas.rotate(24)
        point=d.canvas.mapFromScene(QPointF(32,40))
        QTest.mouseDClick(d.canvas.viewport(),Qt.LeftButton,pos=point)
        QTest.mouseRelease(d.canvas.viewport(),Qt.LeftButton,pos=point)
        self.assertAlmostEqual(b.craft.angle(),24)
        QTest.mouseDClick(b.buttons["adjust"],Qt.LeftButton)
        self.assertAlmostEqual(b.craft.angle(),0)
        self.assertEqual(b.craft.tool,"RotateView")
        self.choose("Hand")
        d.canvas.zoom(2)
        QTest.mouseDClick(b.buttons["Hand"],Qt.LeftButton)
        self.assertTrue(d.canvas.fit_mode)
        self.assertEqual(b.craft.tool,"Hand")

    def test_direct_zoom_and_rotation(self):
        initial=self.d.canvas.transform().m11()
        self.click_variant("zoom","放大")
        self.assertGreater(self.d.canvas.transform().m11(),initial)
        self.click_variant("adjust","顺时针旋转")
        self.assertEqual(self.win.editor.image.width(),self.image.height())
        self.assertIsNone(self.b.buttons["adjust"].menu())

    def test_tabs_background_and_effect_merge(self):
        b,d=self.b,self.d
        idx=b.add_tab("副图",self.image,[],None)
        b.tabs.setCurrentIndex(idx)
        b.rows.setCurrentRow(b.rows.count()-1)
        b.values["opacity"].setValue(75)
        self.assertEqual(d.marks[0]["opacity"],75)
        shape=dict(kind="rect",points=[[20,20],[150,120]],width=2,color="#115599",fill="#115599")
        erase=dict(kind="eraser",points=[[24,40],[132,85]],width=22,color="#000000")
        d.change(d.marks+[shape,erase],2)
        before=flatten(d.base,d.marks)
        b.layer_action("merge")
        self.assertEqual(len(d.marks),2)
        self.assertEqual(before,flatten(d.base,d.marks))
        b.tabs.setCurrentIndex(0)
        self.assertEqual(d.marks,[])
        b.tabs.setCurrentIndex(1)
        self.assertEqual(len(d.marks),2)
        self.assertTrue(b.close_tab(1,force=True))
        self.assertEqual(d.marks,[])

    def click_variant(self,family,label):
        self.b.buttons[family].click()
        self.b.preset.group.button(self.b.preset.labels.index(label)).click()

    def choose(self,tool):
        for _,group in SLOTS:
            if tool in group:
                self.b.dispatch(tool,group[0],self.b.buttons[group[0]])
                return
        self.fail(tool)

    def gesture(self,points,modifiers=Qt.NoModifier):
        canvas=self.d.canvas
        coords=[canvas.mapFromScene(QPointF(x,y)) for x,y in points]
        QTest.mousePress(canvas.viewport(),Qt.LeftButton,modifiers,coords[0])
        for p in coords[1:]:QTest.mouseMove(canvas.viewport(),p)
        QTest.mouseRelease(canvas.viewport(),Qt.LeftButton,modifiers,coords[-1])
        self.app.processEvents()

    def test_shape_arc_and_arrow_handles(self):
        from fastcapture.editor.canvas import rotation_handles,handle_box
        from fastcapture.documents.document import checked_mark
        from fastcapture.editor.draw_styles import line_path
        b,d=self.b,self.d
        self.assertNotIn("rounded",[key for key,_ in b.families["rect"]])
        self.assertNotIn("solid_rounded",[key for key,_ in b.families["solid_rect"]])
        self.click_variant("solid_rect","实心五角星")
        self.gesture([(30,20),(80,70)])
        star=d.marks[-1]
        self.assertEqual(star["kind"],"star")
        self.assertEqual(flatten(d.base,[star]).pixelColor(55,45),QColor(star["fill"]))
        self.click_variant("solid_rect","实心矩形")
        self.assertEqual(d.radius.value(),0)
        d.radius.setValue(12)
        self.gesture([(30,20),(80,70)])
        self.assertTrue(d.marks[-1]["round_rect"])
        self.assertEqual(d.marks[-1]["radius"],12)
        for tool in ("rect","solid_ellipse"):
            self.choose(tool)
            self.gesture([(65,55),(135,115)])
            self.assertEqual((d.preset,d.canvas.selected),("move",len(d.marks)-1))
        mark=d.marks[-1]
        frame=handle_box(mark)
        self.gesture([frame.bottomRight().toTuple(),(155,135)])
        self.assertGreater(handle_box(d.marks[-1]).width(),frame.width())
        frame=handle_box(d.marks[-1])
        handle=next(rotation_handles(d.canvas,frame))
        self.gesture([handle.toTuple(),(frame.center().x(),frame.top()-12)])
        self.assertIn("matrix",checked_mark(d.marks[-1]))
        d.history(False)
        self.assertNotIn("matrix",d.marks[-1])
        self.choose("curve")
        for point in [(60,110),(100,60),(140,110)]:self.gesture([point])
        arc=d.marks[-1]
        self.assertTrue(arc["three_point_arc"])
        self.assertEqual(d.preset,"move")
        self.assertAlmostEqual(line_path(arc).pointAtPercent(.5).y(),60,delta=1)
        self.gesture([(100,60),(104,42)])
        self.assertAlmostEqual(d.marks[-1]["points"][1][1],42,delta=1)
        self.choose("blockarrow")
        self.gesture([(40,60),(170,70)])
        self.assertEqual(b.preset.currentText(),"粗箭头")
        self.assertTrue(all(k in d.extra_strip.shown for k in ("head_length","head_width","shaft_width")))
        old=flatten(d.base,d.marks)
        d.extra_strip.controls["head_length"][1].setValue(65)
        self.assertNotEqual(old,flatten(d.base,d.marks))

    def test_click_to_close_irregular_polygons(self):
        from fastcapture.editor.canvas import object_outline
        b,d=self.b,self.d
        points=[(50,50),(152,50),(96,81),(144,124),(50,124)]
        for tool,filled in (("polygon",False),("solid_polygon",True)):
            self.choose(tool)
            previous=len(d.marks)
            for point in points:self.gesture([point])
            self.assertEqual(len(d.marks),previous)
            self.gesture([(52,50)])
            self.assertEqual(len(d.marks),previous+1)
            mark=d.marks[-1]
            self.assertEqual(mark["points"],[list(p) for p in points])
            self.assertEqual(d.preset,"move")
            self.assertEqual(d.canvas.selected,previous)
            self.assertEqual(bool(mark.get("fill")),filled)
            outline=object_outline(mark)
            self.assertTrue(outline.contains(QPointF(70,80)))
            self.assertFalse(outline.contains(QPointF(135,80)))
            image=flatten(self.image,[mark])
            self.assertNotEqual(image,self.image)
            self.assertEqual(image.pixelColor(70,80)!=self.image.pixelColor(70,80),filled)
            d.history(False)
            self.assertEqual(len(d.marks),previous)
        self.choose("polygon")
        for point in points[:3]:self.gesture([point])
        QTest.keyClick(d.canvas,Qt.Key_Escape)
        self.assertFalse(d.canvas.vertices)
        self.assertFalse(d.marks)
        for point in points:self.gesture([point])
        QTest.keyClick(d.canvas,Qt.Key_Return)
        self.assertEqual(len(d.marks[-1]["points"]),len(points))

    def test_arrow_heads_taper_with_thick_strokes(self):
        from fastcapture.editor.compact_workbench import PRESETS
        for label,tool,props in PRESETS["arrow"]:
            mark=dict(kind=tool,points=[[45,100],[245,100]],color="#a02020",width=16,text="",
                      fill="#a02020",line_start="无",line_end="无")
            mark.update(props)
            result=flatten(self.image,[mark])
            def thickness(x):
                return sum(result.pixelColor(x,y)!=self.image.pixelColor(x,y) for y in range(60,141))
            # A round shaft cap produces a full-width disk where the two sides should converge.
            if tool!="blockarrow":
                self.assertLess(thickness(245),12,label)
            else:
                self.assertLess(thickness(257),thickness(245),label)
            if tool=="doublearrow":self.assertLess(thickness(44),12,label)
            self.assertGreater(thickness(235),0,label)

    def test_editor_caption_minimizes_and_restores_same_document(self):
        from PySide6.QtWidgets import QToolButton
        from fastcapture.ui.i18n import tr
        caption=self.win._fc_title
        minimize=next(b for b in caption.findChildren(QToolButton) if b.accessibleName()==tr("最小化"))
        self.assertEqual(minimize.size(),caption.maximize.size())
        self.assertEqual(minimize.geometry().right()+1,caption.maximize.geometry().left())
        index=self.b.tab_index
        QTest.mouseClick(minimize,Qt.LeftButton)
        self.app.processEvents()
        self.assertTrue(self.win.isMinimized())
        self.win.showNormal()
        self.app.processEvents()
        self.assertFalse(self.win.isMinimized())
        self.assertEqual(self.b.tab_index,index)

    def test_menu_and_dialog_caption_grid(self):
        from PySide6.QtWidgets import QColorDialog,QInputDialog,QMenu,QToolButton
        from fastcapture.ui.window_chrome import BROWSER_TITLE_HEIGHT
        expected=self.win._fc_title.height()
        self.assertEqual(expected,BROWSER_TITLE_HEIGHT)
        for dialog in (QColorDialog(self.win),QInputDialog(self.win)):
            dialog.show()
            try:
                self.app.processEvents()
                self.assertEqual(dialog._fc_title.height(),expected)
                self.assertEqual(dialog._fc_title.logo.height(),expected-1)
                close=dialog._fc_title.findChild(QToolButton,"fcClose")
                self.assertEqual((close.width(),close.height()),(expected,expected-1))
            finally:dialog.close()
        menu=QMenu("颜色",self.win)
        item=menu.addAction("选择颜色")
        menu.ensurePolished()
        menu.resize(menu.sizeHint())
        self.assertEqual(menu._fc_menu_title.height(),expected)
        self.assertGreater(menu.actionGeometry(item).top(),menu._fc_menu_title.geometry().bottom())

    def test_rotating_native_mask_and_crop(self):
        from fastcapture.editor.canvas import rotation_handles
        b,d=self.b,self.d
        self.choose("RectMarquee")
        self.gesture([(60,70),(140,110)])
        mask=QPainterPath(d.canvas.mask)
        handle=next(rotation_handles(d.canvas,mask.boundingRect()))
        self.gesture([handle.toTuple(),(100,46)])
        self.assertNotEqual(d.canvas.mask,mask)
        self.assertEqual(d.base,self.image)
        d.history(False)
        self.assertEqual(d.canvas.mask,mask)
        d.canvas.set_mask()
        self.choose("Crop")
        self.gesture([(60,70),(140,110)])
        frame=QRectF(*b.craft.crop_box).normalized()
        self.gesture([next(rotation_handles(d.canvas,frame)).toTuple(),(100,46)])
        self.assertFalse(b.craft.crop_pose.isIdentity())
        QTest.keyClick(d.canvas,Qt.Key_Return)
        self.assertEqual(d.base.size(),frame.toAlignedRect().size())
        d.history(False)
        self.assertEqual(d.base,self.image)
        self.click_variant("adjust","旋转视图")
        self.assertTrue(b.craft.option("grid"))
        with_grid=d.canvas.viewport().grab().toImage()
        b.craft.fields["grid"][1].click()
        self.assertNotEqual(with_grid,d.canvas.viewport().grab().toImage())
        self.assertEqual(d.base,self.image)

    def test_number_sizes_and_border(self):
        from fastcapture.documents.document import natural_bounds
        self.choose("number")
        sizes=[]
        for size in ("小","中","大"):
            self.d.extra_strip.controls["badge_size"][1].setCurrentText(size)
            self.gesture([(100,70)])
            mark=self.d.marks[-1]
            self.assertEqual(mark["border_color"],"#d93630")
            from fastcapture.documents.document import checked_mark,font_for
            pixels={"小":5,"中":8,"大":12}[size]
            self.assertEqual(font_for(checked_mark(mark)).pixelSize(),pixels)
            self.assertEqual(self.d.font_size.value(),pixels)
            sizes.append(natural_bounds(mark).width())
        self.assertEqual(sizes,[8,11,15])

    def test_source_selections_and_hot_switch(self):
        from PySide6.QtGui import QPainter
        with QPainter(self.image) as p:p.fillRect(45,40,75,70,QColor("#ffaa33"))
        self.d.change([],base=self.image)
        canvas=self.d.canvas
        for tool in ("RectMarquee","EllipseMarquee","SingleRowMarquee","SingleColumnMarquee","Lasso","MagneticLasso","MagicWand","QuickSelection","ObjectSelection"):
            # Each case starts a fresh contour; a pressed handle on the previous one edits that contour.
            canvas.set_mask()
            self.choose(tool)
            samples=[(50,45),(112,47),(113,102),(52,101)] if "Lasso" in tool else [(54,56),(102,91)]
            if tool=="ObjectSelection":samples=[(34,32),(133,121)]
            self.gesture(samples)
            if tool=="MagneticLasso":
                self.assertTrue(self.b.craft.vertices)
                QTest.keyClick(canvas,Qt.Key_Return)
            self.assertFalse(canvas.mask.isEmpty(),tool)
            self.assertIs(self.d.canvas,canvas)
        self.choose("PolygonLasso")
        for point in [(40,40),(130,40),(80,100)]:self.gesture([point])
        QTest.keyClick(canvas,Qt.Key_Return)
        self.assertTrue(canvas.mask.contains(QPointF(80,56)))
        self.choose("move")
        self.assertTrue(canvas.mask.contains(QPointF(80,56)))
        self.assertIsNone(self.b.craft.tool)

    def test_source_brush_layers_undo_and_geometry(self):
        self.b.layer_action("new")
        self.assertEqual(self.b.rows.item(0).text(),"02")
        self.assertEqual(self.b.rows.item(1).text(),"01")
        self.choose("Pencil")
        self.gesture([(22,45),(80,45)])
        self.assertEqual(len(self.d.marks),1)
        before=flatten(self.d.base,self.d.marks)
        self.assertNotEqual(before.pixelColor(50,45),self.image.pixelColor(50,45))
        self.choose("Eraser")
        self.gesture([(40,45),(60,45)])
        self.assertEqual(flatten(self.d.base,self.d.marks).pixelColor(50,45),self.image.pixelColor(50,45))
        self.b.buttons["undo"].click()
        self.assertEqual(flatten(self.d.base,self.d.marks),before)
        self.b.rows.setCurrentRow(1)
        for tool in ("Burn","Dodge","Sponge","Blur","Sharpen","Smudge","PatternStamp","Gradient","PaintBucket","CloneStamp"):
            self.choose(tool)
            if tool=="CloneStamp":self.gesture([(30,40)],Qt.AltModifier)
            self.gesture([(65,45),(88,60)])
            self.assertIs(self.d.canvas,self.b.craft.canvas)
        self.choose("Crop")
        self.gesture([(25,25),(125,115)])
        self.assertEqual(self.d.base.size(),self.image.size())
        QTest.keyClick(self.d.canvas,Qt.Key_Return)
        self.assertAlmostEqual(self.d.base.width(),100,delta=2)
        self.assertAlmostEqual(self.d.base.height(),90,delta=2)

    def test_source_gradient_smudge_and_feather(self):
        import fastcapture.editor.craft_pixels as craft_pixels
        from PySide6.QtCore import QSize
        from PySide6.QtGui import QPainter
        size=QSize(100,60)
        a,b=QPointF(30,30),QPointF(55,30)
        black,white=QColor("black"),QColor("white")
        linear=craft_pixels.gradient(size,a,b,0,black,white)
        radial=craft_pixels.gradient(size,a,b,1,black,white)
        self.assertLess(linear.pixelColor(30,50).red(),12)
        self.assertGreater(radial.pixelColor(30,50).red(),170)
        original=QImage(size,QImage.Format_RGBA8888)
        original.fill(black)
        with QPainter(original) as p:p.fillRect(50,0,50,60,white)
        dragged=craft_pixels.smudge(original,[QPointF(40,25),QPointF(62,25)],12,85)
        self.assertLess(dragged.pixelColor(52,25).red(),245)
        self.assertEqual(dragged.pixelColor(52,2),white)
        frame=QPainterPath()
        frame.addRect(QRectF(25,15,50,30))
        soft=craft_pixels.feather(frame,size,3,True)
        self.assertGreater(soft.pixelColor(24,30).alpha(),0)
        self.assertLess(soft.pixelColor(25,30).alpha(),255)
        self.assertEqual(soft.pixelColor(50,30).alpha(),255)

    def test_large_selection_finishes_on_current_document_only(self):
        import time
        from PySide6.QtGui import QPainter
        image=QImage(1400,900,QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.gray)
        with QPainter(image) as paint:paint.fillRect(450,350,500,200,Qt.black)
        self.d.change([],base=image)
        self.choose("MagicWand")
        craft=self.b.craft
        craft.complete([QPointF(600,420)],Qt.NoModifier)
        self.assertIsNotNone(craft.future)
        limit=time.monotonic()+5
        while craft.future and time.monotonic()<limit:QTest.qWait(10)
        self.assertIsNone(craft.future)
        self.assertTrue(self.d.canvas.mask.contains(QPointF(600,420)))
        self.assertFalse(self.d.canvas.mask.contains(QPointF(20,20)))
        mask=QPainterPath(self.d.canvas.mask)
        craft.complete([QPointF(20,20)],Qt.NoModifier)
        self.choose("move")
        self.assertIsNone(craft.future)
        QTest.qWait(180)
        self.assertEqual(self.d.canvas.mask,mask)
