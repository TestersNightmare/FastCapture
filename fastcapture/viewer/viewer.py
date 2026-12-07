"""File browsing, staged edits and independent capture editing windows."""
from fastcapture.ui.i18n import DisplayMenu, tr
from PySide6.QtCore import Qt,QSize
from PySide6.QtGui import QKeySequence,QShortcut
from PySide6.QtWidgets import (QDialog,QDialogButtonBox,QHBoxLayout,QPushButton,
    QMenu,QStackedWidget,QToolButton,QVBoxLayout)
from fastcapture.capture.screen_tools import Pin
from fastcapture.editor.editor import Editor
from fastcapture.ui.icons import icon
from fastcapture.ui.tool_buttons import PRIMARY_STYLE


class ImageOnlyWindow(Pin):
    def __init__(self,viewer):
        # Reuse desktop pin painting and dragging, including translucent pixels and the edge shadow.
        super().__init__(viewer.canvas.item.pixmap().toImage(),screen=viewer.screen())
        self.setAttribute(Qt.WA_DeleteOnClose,False)
        self.setWindowTitle(tr("简洁"))
        self.close_button.setAccessibleName(tr("返回浏览器"))
        self.close_button.setToolTip(tr("返回浏览器"))
        self.viewer=viewer
        self.wheel_total=0
        for key,callback in (("Left",lambda:self.navigate(-1)),("Right",lambda:self.navigate(1)),
                             ("F11",self.reject),("Esc",self.reject)):
            QShortcut(QKeySequence(key),self,activated=callback)
        if viewer.movie:
            viewer.movie.frameChanged.connect(self.update_frame)

    def update_frame(self,*_):
        self.image=self.viewer.canvas.item.pixmap().toImage()
        self.update()

    def navigate(self,delta):
        # Page navigation can update the canvas while keeping the same PDF path.
        old=(self.viewer.path,getattr(self.viewer,"page_index",None))
        self.viewer.navigate(delta)
        if (self.viewer.path,getattr(self.viewer,"page_index",None))==old: return
        center=self.geometry().center()
        self.update_frame()
        if self.viewer.movie:
            self.viewer.movie.frameChanged.connect(self.update_frame)
        work=self.screen().availableGeometry()
        padding=QSize(2*self.margin,2*self.margin)
        size=self.image.size()/self.devicePixelRatioF()
        limit=work.size()-padding
        if size.width()>limit.width() or size.height()>limit.height():
            size.scale(limit,Qt.KeepAspectRatio)
        self.resize(size+padding)
        pos=center-self.rect().center()
        self.move(max(work.left(),min(pos.x(),work.right()+1-self.width())),
                  max(work.top(),min(pos.y(),work.bottom()+1-self.height())))

    def wheelEvent(self,event):
        delta=event.angleDelta().y() or event.pixelDelta().y()*3
        if event.modifiers() & Qt.ControlModifier:
            self.wheel_total=0
            if delta:
                factor=1.2**(max(-1200,min(1200,delta))/120)
                size=self.content().size()*factor
                if size!=self.content().size() and size.width()>0 and size.height()>0 and max(size.width(),size.height())<=10000:
                    center=self.geometry().center()
                    self.resize(size+QSize(2*self.margin,2*self.margin))
                    self.move(center-self.rect().center())
        else:
            self.wheel_total+=delta
            steps=int(self.wheel_total/120)
            self.wheel_total-=steps*120
            if steps: self.navigate(-steps)
        event.accept()


class ImageViewer(Editor):
    def make_ui(self):
        # Use the same selection, clipboard, preview and undo implementations in both windows.
        self.canvas.extend_edges=True
        super().make_ui()
        self.command_bar.setWindowTitle(tr("浏览工具"))

    def image_only(self):
        dialog=self.compact_window=ImageOnlyWindow(self)
        host=self.window()
        host.hide()
        try:
            dialog.exec()
        finally:
            self.compact_window=None
            dialog.deleteLater()
            host.show()
            host.raise_()
            host.activateWindow()
            self.canvas.setFocus()

    def status(self):
        # Moving to another file or PDF page invalidates a staged rotation on this viewport.
        preview=getattr(self,"rotation_preview",None)
        if preview is not None and preview.source!=preview.document_key():
            preview.dismiss()
        super().status()
        if link:=getattr(self,"capture_link",None):
            history=(link.bench.ink.undo,link.bench.ink.redo) if link.active() else (link.doc["undo"],link.doc["redo"])
            for button,steps in zip(self.history_buttons,history):button.setEnabled(bool(steps))
        if hasattr(self,"hint"):
            self.tool_name.hide()
            if self.canvas.tool!="select_polygon":
                self.hint.setToolTip("")
                self.hint.setText(self.statusBar().currentMessage())
            index=self.files.index(self.path) if self.path in self.files else -1
            prefix=f"{index+1}/{len(self.files)} · " if index>=0 else ""
            # Preserve the resolution and disk size calculated by Editor, alongside browser navigation.
            details=self.label.text()
            if self.file_bytes is None:
                state="未保存" if self.path is None else "未知"
                details=f"{self.image.width()} × {self.image.height()} px · {tr('文件大小：{size}').format(size=state)}"
            self.label.setText(f"{prefix}{details} · {self.canvas.transform().m11()*100:.0f}%")

    def change(self,image,marks):
        super().change(image,marks)
        if link:=getattr(self,"capture_link",None):link.from_browser()

    def save(self,as_new=False,project=False):
        if not super().save(as_new,project):return False
        if link:=getattr(self,"capture_link",None):link.saved(self.path)
        return True

    def history(self,redo):
        if link:=getattr(self,"capture_link",None):link.history(redo)
        else:super().history(redo)

    def open_draw(self):
        if link:=getattr(self,"capture_link",None):
            bench=link.bench
            bench.focus_document(link.doc)
            if bench.win.isMinimized():bench.win.showNormal()
            bench.win.raise_()
            bench.win.activateWindow()
            return
        # A modeless document editor lets the floating capture panel accept another shot.
        dialog=getattr(self,"draw_window",None)
        if dialog is not None:
            dialog.showNormal() if dialog.isMinimized() else dialog.show()
            dialog.raise_()
            dialog.activateWindow()
            return
        dialog=self.draw_window=EditingWindow(self)
        source=(self.path,self.revision,self.image.cacheKey())
        original=(dialog.editor.image.cacheKey(),list(dialog.editor.marks))
        movie=self.movie
        if movie:movie.setPaused(True)
        dialog.setAttribute(Qt.WA_DeleteOnClose)
        def finished(result):
            self.draw_window=None
            # Switching capture tabs can synchronize pixels without incrementing the adjustment-page revision.
            if result and (dialog.editor.image.cacheKey(),dialog.editor.marks)!=original:
                if self in self.app.editors and (self.path,self.revision,self.image.cacheKey())==source:
                    self.change(dialog.editor.image,dialog.editor.marks)
                else:
                    # A closed or independently edited source tab must not lose either version.
                    self.app.edit(dialog.editor.image,dialog.editor.marks)
            if self in self.app.editors and movie and self.movie is movie:movie.setPaused(False)
        dialog.finished.connect(finished)
        self.app.track(dialog)


class EditingWindow(QDialog):
    def __init__(self,viewer=None,*,app=None,image=None,screen=None,title=None):
        # The controller owns modeless editors so minimizing or closing the browser leaves them accessible.
        super().__init__()
        self.setProperty("fcWorkbench",True)
        self.setProperty('fcResizeGrip',True)
        self.setProperty('fcGripInFooter',True)
        self.capture=viewer is None
        marks=[]
        size=QSize(1014,710)
        if viewer is not None:
            app=viewer.app
            # PDF sessions supply their own print-resolution page instead of the browser preview.
            if image is None:
                image,marks=viewer.image,list(viewer.marks)
            screen=viewer.screen()
            size=viewer.window().size()
            if not title and viewer.path:title=viewer.path.name
        suggested=(title or app.capture_name()) if self.capture else viewer.suggested_name
        self.setWindowTitle(tr("编辑 · {name}").format(name=title or suggested or tr("未命名截图")))
        self.setWindowIcon(icon("brand"))
        # The shared custom title bar creates the same minimize control as the browser from this flag.
        self.setWindowFlag(Qt.WindowMinimizeButtonHint)
        self.setWindowFlag(Qt.WindowMaximizeButtonHint)
        self.setScreen(screen)
        area=screen.availableGeometry()
        self.resize(size.boundedTo(area.size()))
        if self.capture:self.setAttribute(Qt.WA_DeleteOnClose)
        self.move(area.center()-self.rect().center())
        outer=QVBoxLayout(self)
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(0)
        from fastcapture.editor.drawing import DrawDialog,PaletteDock
        self.stack=QStackedWidget()
        self.palette_dock=PaletteDock(self.stack)
        outer.addWidget(self.palette_dock,1)
        self.editor=Editor(app,image,marks,session=self)
        self.editor.suggested_name=suggested
        if viewer is not None and image is viewer.image:
            self.editor.canvas.set_mask(viewer.canvas.mask)
            self.editor.canvas.region_layer=viewer.canvas.region_layer
        self.stack.addWidget(self.editor)
        self.ink=DrawDialog(self.editor.image,self.editor.marks,self.editor)
        # The same export action must follow the visible canvas selection and accept Shift+S on either page.
        export=self.editor.save_selection_action
        self.ink.region_actions.append(export)
        export.setShortcutContext(Qt.WindowShortcut)
        self.addAction(export)
        # Keep the two-column rail for annotation tools; the original adjustment actions keep their menus.
        adjustments=self.palette_dock.button("图像调整",icon("tools"))
        adjustment_menu=self.palette_dock.menu(adjustments,"图像调整")
        adjustments.setPopupMode(QToolButton.InstantPopup)
        self.adjustment_menus=[]
        for title,actions in self.editor.adjustment_groups:
            # Keep the submenu wrappers alive across PySide action lookups and page changes.
            group=DisplayMenu(title,adjustment_menu)
            self.adjustment_menus.append(group)
            adjustment_menu.addMenu(group)
            for action in actions:group.addAction(action)
        if self.capture:
            # The same saved shortcut must also work while an image adjustment has focus.
            save=self.ink.actions["保存绘图"]
            save.setShortcutContext(Qt.WindowShortcut)
            self.addAction(save)
        self.ink.setParent(self.stack,Qt.Widget)
        self.stack.addWidget(self.ink)
        # The footer spans the entire window even when the palette is docked on a side.
        outer.addWidget(self.ink.footer)
        self.ink.accepted.connect(self.accept)
        self.ink.rejected.connect(self.reject)
        self.confirm=QDialogButtonBox(QDialogButtonBox.Cancel|QDialogButtonBox.Ok)
        self.confirm.button(QDialogButtonBox.Ok).setText("保存并关闭" if self.capture else "确定")
        self.confirm.button(QDialogButtonBox.Cancel).setText("取消")
        self.confirm.button(QDialogButtonBox.Ok).setStyleSheet(PRIMARY_STYLE)
        self.confirm.accepted.connect(self.accept)
        self.confirm.rejected.connect(self.reject)
        from fastcapture.ui.window_chrome import GRIP
        self.confirm.setContentsMargins(0,0,GRIP,0)
        outer.addWidget(self.confirm)
        self.editor.canvas.selectionChanged.connect(self.sync_page_region)
        for name,source in self.editor.page_commands.items():
            source.changed.connect(lambda n=name,a=source:self.sync_page_action(n,a))
        self.switch(1)
        from fastcapture.editor.compact_workbench import Workbench
        self.workbench=Workbench(self,outer)
        if self.capture:
            self.finished.connect(self.detach_capture)

    def detach_capture(self,*_):
        if link:=self.workbench.documents[0].get("link"):
            link.detach()

    def toggle_theme(self):
        from fastcapture.ui.ui_theme import apply_theme
        from PySide6.QtWidgets import QApplication
        app=QApplication.instance()
        dark=app.property("fcThemeMode")=="dark"
        apply_theme(app,"light" if dark else "dark")
        self.theme_button.setIcon(icon("moon" if dark else "sun"))

    def sync_page_region(self):
        if self.stack.currentWidget() is self.editor:
            active=not self.editor.canvas.mask.isEmpty()
            for action in self.ink.region_actions:action.setEnabled(active)

    def sync_page_action(self,name,action):
        if self.stack.currentWidget() is self.editor:
            self.ink.actions[name].setEnabled(action.isEnabled())

    def sync_ink(self):
        if self.stack.currentWidget() is self.ink:
            self.ink.finish_pending()
            if self.ink.base.cacheKey()!=self.editor.image.cacheKey() or self.ink.marks!=self.editor.marks:
                self.editor.change(self.ink.base,self.ink.marks)

    def switch(self,index):
        if not index and hasattr(self,"workbench"):self.workbench.end_tool()
        page=self.ink if index else self.editor
        if self.stack.currentWidget() is not page:
            if index:
                # Adjustments can replace pixels or transform marks. Retain the transition in the same document history.
                if self.ink.base.cacheKey()!=self.editor.image.cacheKey() or self.ink.marks!=self.editor.marks:
                    self.ink.change(list(self.editor.marks),base=self.editor.image)
            else:
                self.sync_ink()
            previous=self.stack.currentWidget().canvas
            page.canvas.set_mask(previous.mask,previous.round_edit)
            page.canvas.region_layer=next((m for m in page.canvas.marks if m is previous.region_layer),None)
            if page.canvas.region_layer is not None:
                page.canvas.selected=next(i for i,m in enumerate(page.canvas.marks) if m is page.canvas.region_layer)
            self.stack.setCurrentWidget(page)
        self.ink.footer.setVisible(bool(index))
        if hasattr(self,"workbench"):self.workbench.options.setVisible(bool(index))
        self.confirm.setVisible(not index)
        if not index:
            for b in self.ink.buttons.values():
                if b.isChecked():
                    group=b.group()
                    group.setExclusive(False)
                    b.setChecked(False)
                    group.setExclusive(True)
        else:
            self.ink.buttons[self.ink.preset].setChecked(True)
        self.ink.layers.sync()
        self.palette_dock.reflow()
        if index: self.ink.sync_selection()
        else:
            self.editor.commands.selection_changed()
            for name,source in self.editor.page_commands.items():
                self.sync_page_action(name,source)
            self.sync_page_region()
            self.palette_dock.reflow()
        page.canvas.setFocus()

    def reject(self):
        if hasattr(self,"workbench") and self.workbench.inline_effect:
            self.workbench.inline_effect.reject()
            return
        if hasattr(self,"workbench"):
            if not self.workbench.close_other_tabs():return
            self.workbench.craft.close()
        super().reject()

    def accept(self):
        if hasattr(self,"workbench") and self.workbench.inline_effect:
            self.workbench.inline_effect.accept()
            return
        if hasattr(self,"workbench"):
            if self.workbench.tab_index or self.capture and len(self.workbench.documents)>1:
                if self.workbench.save_tab():self.workbench.close_tab(self.workbench.tab_index,force=True)
                return
            if not self.workbench.close_other_tabs():return
        self.sync_ink()
        if self.capture and not self.editor.save():
            return
        if self.capture and (link:=self.workbench.documents[0].get("link")):
            link.saved(self.editor.path)
        if hasattr(self,"workbench"):self.workbench.craft.close()
        super().accept()
