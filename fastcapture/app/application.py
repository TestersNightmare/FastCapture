"""FastCapture for Windows. A floating capture panel and a standalone image viewer."""
from fastcapture.ui.i18n import DisplayMenu, add_language_menu, display_filter, tr
import sys
from pathlib import Path
from fastcapture.app.release_version import VERSION
import fastcapture.app.release_update as release_update
from PySide6.QtCore import Qt,QTimer,QPoint,QSettings,QUrl,QStandardPaths,QIODevice,QSaveFile,QEvent
from PySide6.QtGui import QActionGroup,QPainter,QImage,QCursor,QDesktopServices,QPdfWriter
from PySide6.QtWidgets import (QApplication,QWidget,QHBoxLayout,QVBoxLayout,QToolButton,QMenu,QSystemTrayIcon,
    QMessageBox,QFileDialog,QInputDialog,QToolTip)
import fastcapture.integrations.windows as windows
from fastcapture.integrations.clipboard_history import ClipboardHistory
from fastcapture.ui.clipboard_history import ClipboardHistoryDialog
from fastcapture.ui.icons import icon
from fastcapture.capture.capture import desktop,Selection,ScrollJob
from fastcapture.documents.document import capture_names,load_file,save_timestamped_png,flatten,READ
from fastcapture.editor.editor import BROWSER_FILTER,OPEN_FILTER,paint_pages
from fastcapture.viewer.viewer import ImageViewer,EditingWindow
from fastcapture.capture.screen_tools import Pin,Measure
from fastcapture.capture.panel_dock import DockablePanel,PanelScaleGrip
from fastcapture.app.shortcuts import Shortcuts,ShortcutDialog,GLOBAL_COMMANDS
from fastcapture.capture.fixed_region import FixedRegionMenu,saved_region

from fastcapture.ui.ui_theme import STYLES, interface_font, apply_theme
from fastcapture.ui.window_chrome import install as install_chrome

CAPTURE_OUTPUTS = ("编辑器", "剪贴板", "自动保存", "屏幕贴图", "打印", "Word", "Excel", "PowerPoint", "Outlook")

class Grip(QWidget):
    def __init__(self,panel):
        super().__init__(panel)
        self.panel = panel
        self.setAccessibleName(tr("拖动面板"))
        self.setToolTip(tr("拖动面板"))
        self.setCursor(Qt.CursorShape.SizeAllCursor)

    def paintEvent(self,event):
        # Spread two columns of square dots across the middle third at each scale.
        with QPainter(self) as painter:
            length = self.width() if self.panel.vertical else self.height()
            center = (self.height() if self.panel.vertical else self.width()) // 2
            dot = 3 if length >= 19 else 2
            count = max(1, min(5, length // 3))
            spacing = min(5, (length - dot) // max(1, count - 1))
            first = (length - (count - 1) * spacing - dot) // 2
            for row in range(count):
                for x in (center-dot-1,center+1):
                    y=first+row*spacing
                    px,py=(y,x) if self.panel.vertical else (x,y)
                    painter.fillRect(px,py,dot,dot,self.palette().link())

    def mousePressEvent(self,e):
        if e.button()==Qt.MouseButton.LeftButton:
            self.panel.reveal()
            self.panel.dragging=True
            self.offset = e.globalPosition().toPoint()-self.panel.pos()
    def mouseMoveEvent(self,e):
        if self.panel.dragging and e.buttons() & Qt.MouseButton.LeftButton:
            self.panel.move(e.globalPosition().toPoint()-self.offset)
    def mouseReleaseEvent(self,e):
        if self.panel.dragging:
            self.panel.finish_drag(e.globalPosition().toPoint())

class Panel(DockablePanel):
    def __init__(self,app):
        super().__init__(None,Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle(tr("FastCapture · 截图面板"))
        self.setObjectName("fcPanel")
        self.controller = app
        self.setAcceptDrops(True)
        self.setAttribute(Qt.WA_StyledBackground)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(1,1,1,1)
        layout.setSpacing(0)
        # The background tool window should still show Qt's delayed hover labels.
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)
        self.buttons=[]
        for glyph,label in [("open","打开文件"),("window","窗口截图"),("region","矩形选区"),("free","手绘选区"),("screen","全屏截图"),("scroll","滚动截图"),("fixed","固定区域"),("video","屏幕录像"),("pin","桌面贴图"),("ocr","截图取字"),("translate","截图翻译")]:
            button = QToolButton(self)
            button.setIcon(icon(glyph))
            self.buttons.append(button)
            button.setToolTip(tr(label))
            button.setToolTipDuration(3000)
            button.setAccessibleName(tr(label))
            if glyph=="open":
                button.clicked.connect(app.open_file)
            elif glyph=="fixed":
                button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
                button.setMenu(FixedRegionMenu(button,lambda mode:app.command(mode,from_panel=True)))
            else:
                button.clicked.connect(lambda checked=False,g=glyph:app.command(g,from_panel=True))
            layout.addWidget(button)
        # Keep all three targets together when the toolbar rotates or docks.
        self.controls = QWidget(self)
        controls = QVBoxLayout(self.controls)
        controls.setContentsMargins(0,0,0,0)
        controls.setSpacing(0)
        self.window_button = QToolButton(self.controls)
        self.window_button.setStyleSheet("QToolButton { padding:0; border:0; }")
        self.window_menu = DisplayMenu("关闭按钮行为",self)
        self.window_callbacks = {"minimize":self.hide,"close":app.quit}
        self.window_choices = {}
        group = QActionGroup(self.window_menu)
        for key,title in (("minimize","最小化到托盘"),("close","关闭 FastCapture")):
            choice = self.window_menu.addAction(title,lambda checked=False,k=key:self.choose_window_action(k))
            choice.setCheckable(True)
            group.addAction(choice)
            self.window_choices[key] = choice
        # A plain button has one hit area. Its first-use picker also supplies the settings actions.
        self.window_button.clicked.connect(self.run_window_default)
        self.window_menu.aboutToShow.connect(self.refresh_window_default)
        self.refresh_window_default()
        self.grip=Grip(self)
        self.scale_grip=PanelScaleGrip(self)
        controls.addWidget(self.window_button)
        controls.addWidget(self.grip)
        controls.addWidget(self.scale_grip)
        layout.addWidget(self.controls)
        # A floating Tool window often stays inactive. Give each button its own delayed hover target.
        self.tip_target=None
        self.tip_timer=QTimer(self,interval=650,singleShot=True)
        self.tip_timer.timeout.connect(self.show_hover_name)
        for widget in (*self.buttons, self.window_button, self.grip, self.scale_grip):
            widget.installEventFilter(self)
        # Restore the expanded position; a hidden strip is transient.
        self.init_placement()

    def eventFilter(self,widget,event):
        kind=event.type()
        if kind==QEvent.Type.Enter:
            self.tip_target=widget
            self.tip_timer.start()
        elif kind in (QEvent.Type.Leave,QEvent.Type.Hide,QEvent.Type.MouseButtonPress) and self.tip_target is widget:
            self.tip_timer.stop()
            self.tip_target=None
            QToolTip.hideText()
        elif kind==QEvent.Type.ToolTip:
            return True
        return super().eventFilter(widget,event)

    def dragEnterEvent(self,event):
        if self.controller.drop_paths(event.mimeData()):
            event.acceptProposedAction()

    def dropEvent(self,event):
        paths = self.controller.drop_paths(event.mimeData())
        if paths:
            event.acceptProposedAction()
            for path in paths:
                self.controller.open_path(path)

    def show_hover_name(self):
        widget=self.tip_target
        if widget and widget.isVisible() and not self.collapsed and not QApplication.activePopupWidget():
            at=widget.mapToGlobal(QPoint(2,widget.height()+2))
            QToolTip.showText(at,tr(widget.toolTip()),widget,widget.rect(),3000)

    def set_window_default(self,key):
        self.window_default = key if key in self.window_choices else ""
        for value,action in self.window_choices.items():
            action.setChecked(value==self.window_default)
        # Use an unboxed mark so the small control remains legible.
        self.window_button.setIcon(icon("solid_panel_minimize" if key=="minimize" else "solid_panel_close"))
        tip = self.window_choices[key].text() if self.window_default else "窗口控制 · 选择最小化或关闭"
        self.window_button.setAccessibleName(tr(tip))
        self.window_button.setToolTip(tr(tip))

    def refresh_window_default(self):
        # The editor and resident panel can be in separate processes with the same preference.
        settings=QSettings()
        settings.sync()
        key=settings.value("panel/windowAction","")
        if getattr(self,"window_default",None)!=key:
            self.set_window_default(key)

    def choose_window_action(self,key):
        self.set_window_default(key)
        settings = QSettings()
        settings.setValue("panel/windowAction",key)
        settings.sync()

    def run_window_default(self):
        self.refresh_window_default()
        if not self.window_default:
            button=self.window_button
            at=QPoint(button.width(),0) if self.vertical else QPoint(0,button.height())
            if self.window_menu.exec(button.mapToGlobal(at)) is None:
                return
        if self.window_default:
            self.window_callbacks[self.window_default]()

class Controller:
    def __init__(self,viewer_only=False,background=False):
        self.viewer_only = viewer_only
        self.update_checked = False
        self.editors,self.aux = [],[]
        # Each document owns its history; the host only groups editor views into tabs.
        self.host = None
        self.editor_capture = None
        self.last_document=None
        self.capture_target=None
        self.panel_capture=False
        QApplication.instance().focusWindowChanged.connect(self.remember_document)
        self.busy = False
        self.selection = self.scrolljob = self.recorder = None
        self.restore_panel = False
        self.tool_hint_anchor = None
        self.delay = QSettings().value("capture/delay",0,int)
        self.set_destination(QSettings().value("capture/destination", "编辑器"))
        self.timer = QTimer()
        self.timer.timeout.connect(self.auto_frame)
        # Keep desktop capture commands available from the tray independently of browser preferences.
        self.menu = DisplayMenu("设置与帮助")
        self.tray_menu = DisplayMenu("FastCapture")
        self.shortcuts=Shortcuts()
        self.hotkeys=None
        self.keys_editing=False
        self.panel = Panel(self)
        # Keep clipboard monitoring in the resident instance even when the panel is hidden.
        self.clipboard_history = ClipboardHistory(self.panel)
        self.clipboard_dialog = None
        self.clipboard_history.openRequested.connect(self.show_clipboard_history)
        self.key_revision=self.shortcuts.settings.value("shortcutsRevision","")
        self.key_watch=QTimer(self.panel,interval=1500)
        self.key_watch.timeout.connect(self.sync_shortcuts)
        self.key_watch.start()
        self.build_menu()
        self.tray = QSystemTrayIcon(icon("brand"))
        self.tray.setToolTip("FastCapture")
        self.tray.activated.connect(self.tray_activated)
        self.clipboard_history.error.connect(self.clipboard_error)
        self.clipboard_history.imported.connect(
            lambda count: self.clipboard_notice(tr("已保存到剪贴板记录") + f" · {count}"))
        if self.clipboard_history.enabled and not self.clipboard_history.hotkey.installed:
            QTimer.singleShot(0, lambda: self.clipboard_error("Win+V"))
        if background:
            self.tray.show()
            self.start_hotkeys()
        elif not viewer_only:
            self.show_panel()

    def show_clipboard_history(self, target=0):
        if self.clipboard_dialog is None:
            self.clipboard_dialog = ClipboardHistoryDialog(
                self.clipboard_history, self.clipboard_notice, self.clipboard_target_directory)
        self.clipboard_dialog.open_at_cursor(target)

    def clipboard_target_directory(self, target):
        # Use the editor's active workspace only when it was the foreground target.
        if self.host and self.host.isVisible() and target == int(self.host.winId()):
            return self.host.directory(self.host.index())
        return None

    def clipboard_notice(self, message):
        self.tray.showMessage(tr("剪贴板记录"), message)

    def clipboard_error(self, message):
        self.clipboard_notice(tr("无法启用 Win+V 快捷键") if message == "Win+V"
                              else tr("剪贴板记录操作失败") + " · " + message)

    def tray_activated(self,reason):
        # Use the same styled popup as the gear so Windows' native tray menu cannot add checkmarks.
        if reason==QSystemTrayIcon.ActivationReason.Context:
            self.tray_menu.popup(QCursor.pos())
            self.tray_menu.activateWindow()
        elif reason in (QSystemTrayIcon.ActivationReason.Trigger,QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show_panel()

    def build_menu(self):
        m = self.menu
        show_panel=m.addAction("显示截图面板",self.show_panel)
        tray=self.tray_menu
        tray.addAction(show_panel)
        tray.addAction("新建绘图",lambda:self.command("draw"))
        tray.addSeparator()
        # The browser caption opens this shared settings menu, so keep history discoverable here.
        clipboard_menu = m.addMenu("剪贴板")
        clipboard_menu.addAction("剪贴板记录…", lambda: self.show_clipboard_history())
        history_enabled = clipboard_menu.addAction("启用剪贴板记录")
        history_enabled.setCheckable(True)
        history_enabled.setChecked(self.clipboard_history.enabled)
        history_enabled.triggered.connect(self.clipboard_history.set_enabled)
        # The standalone editor retains its display menu. The browser has a one-click caption control.
        self.theme_menu=DisplayMenu("外观",self.panel)
        themes=QActionGroup(self.theme_menu)
        for mode,title in (("dark","黑暗模式"),("light","明亮模式")):
            action=self.theme_menu.addAction(title)
            action.setCheckable(True)
            action.setData(mode)
            action.setChecked(mode==(QApplication.instance().property("fcThemeMode") or "dark"))
            action.triggered.connect(lambda checked=False,value=mode:apply_theme(QApplication.instance(),value))
            themes.addAction(action)
        def sync_theme():
            current=QApplication.instance().property("fcThemeMode") or "dark"
            for choice in themes.actions():
                choice.setChecked(choice.data()==current)
        self.theme_menu.aboutToShow.connect(sync_theme)
        caps = tray.addMenu("捕获")
        for mode,label in [("active","活动窗口"),("window","窗口截图"),("region","矩形区域"),("free","手绘区域"),("fixed","固定大小区域"),("screen","全部屏幕"),("repeat","上次区域"),("scroll","滚动窗口"),("pin","桌面贴图")]:
            if mode=="fixed":
                caps.addMenu(FixedRegionMenu(caps,self.command))
                continue
            caps.addAction(label,lambda g=mode:self.command(g))
        caps.addAction("截图取字",lambda:self.command("ocr"))
        caps.addAction("截图翻译",lambda:self.command("translate"))
        from fastcapture.integrations.gemini_settings import GeminiSettings
        caps.addAction("延时秒数…",self.set_delay)
        self.auto_action = caps.addAction("定时自动截图…",self.toggle_auto)
        dst = tray.addMenu("截图输出")
        group = QActionGroup(dst)
        for name in CAPTURE_OUTPUTS:
            act = dst.addAction(name)
            act.triggered.connect(lambda checked=False, n=name: self.set_destination(n))
            act.setCheckable(True)
            act.setChecked(self.destination==name)
            group.addAction(act)
        dst.addSeparator()
        dst.addAction("自动保存目录…",self.output_dir)
        recording=tray.addMenu("屏幕录像")
        recording.addAction("屏幕录像…",self.record)
        recording.addAction("框选区域录像…",lambda:self.command("recordarea"))
        self.screen_tools=tools=tray.addMenu("工具")
        for mode,label in [("pick","取色器"),("ruler","像素标尺"),("magnifier","放大镜"),("cross","十字线"),("focus","聚光灯")]:
            tools.addAction(label,lambda g=mode:self.command(g)).setData(mode)
        tools.addAction("剪辑录像…",self.edit_video)
        m.addSeparator()
        add_language_menu(m)
        m.addAction("Gemini 设置…",lambda:GeminiSettings(QApplication.activeWindow() or self.panel).exec())
        m.addAction("默认保存目录…",lambda:self.choose_save_directory(QApplication.activeWindow() or self.panel))
        m.addAction("注册为 Windows 图片查看器…",self.register)
        # Hold the shared submenu while its action is installed in the settings and tray menus.
        placement=self.placement_menu=self.panel.placement_menu(m)
        self.placement_action=placement.menuAction()
        startup=placement.addAction("开机启动桌面工具条")
        startup.setCheckable(True)
        def refresh_startup():
            try:
                startup.setChecked(windows.panel_startup_enabled())
            except OSError:
                startup.setChecked(False)
        def toggle_startup(enabled):
            try:
                windows.set_panel_startup(enabled)
            except OSError as exc:
                QMessageBox.warning(self.panel,tr("无法更改开机启动"),str(exc))
            refresh_startup()
        startup.triggered.connect(toggle_startup)
        placement.aboutToShow.connect(refresh_startup)
        refresh_startup()
        m.addMenu(self.panel.window_menu)
        m.addAction("自定义快捷键…",self.show_keys)
        # The last command always exits; the toolbar button's saved behavior is a separate setting.
        m.addAction("关于",lambda:QMessageBox.about(self.panel,tr("关于 FastCapture"),
            f"<b>FastCapture {VERSION}</b><p>适用于 Windows 的截图、绘图、录屏和图片浏览工具。</p>"))
        tray.addActions(m.actions()[1:])
        tray.addAction("编辑器操作说明",self.editor_help)
        tray.addAction("退出 FastCapture",self.quit)

    def editor_help(self):
        # Share help between the tray command and the existing document shortcut.
        QMessageBox.information(QApplication.activeWindow() or self.panel,tr("编辑器操作"),
            "拖动图片边线或四角裁剪，松开应用，Esc 取消。也可以建立选区后点击「裁剪」。\n"
            "点击浏览工具栏的「编辑」，在编辑器工具栏选择工具，在底部调整参数。\n"
            "点击浏览器右上角的设置齿轮，选择「自定义快捷键」查找或更改组合键。")

    def show_panel(self):
        self.viewer_only = False
        self.tray.show()
        self.panel.show()
        self.panel.reveal()
        self.panel.raise_()
        self.start_hotkeys()

    def start_hotkeys(self):
        # A shell invocation can start the resident service without opening the capture panel.
        if self.hotkeys is None:
            self.hotkeys = self.register_keys(self.shortcuts.values())
            if self.hotkeys.unavailable:
                self.tray.showMessage(tr("全局快捷键未注册"),"、".join(self.hotkeys.unavailable))

    def show_keys(self):
        dialog=ShortcutDialog(self,QApplication.activeWindow() or self.panel)
        # Temporarily release global bindings so the key recorder can receive them too.
        self.keys_editing=True
        if self.hotkeys is not None:
            self.hotkeys.close()
            self.hotkeys=None
        try:
            dialog.exec()
        finally:
            self.keys_editing=False
            if not self.viewer_only and self.hotkeys is None:
                self.hotkeys=self.register_keys(self.shortcuts.values())
            dialog.deleteLater()

    def register_keys(self,values,only=None):
        actions=[]
        for mode,title,_ in GLOBAL_COMMANDS:
            key=values[self.shortcuts.capture_ids[mode]]
            if key and (only is None or key in only):
                callback=self.show_panel if mode=="panel" else lambda m=mode:self.command(m)
                actions.append((key,title,callback))
        registration=windows.Hotkeys(actions)
        if only is None:
            self.global_values={i:values[i] for i in self.shortcuts.capture_ids.values()}
        return registration

    def apply_shortcuts(self,values):
        self.shortcuts.validate(values)
        previous=self.shortcuts.values()
        global_ids=self.shortcuts.capture_ids.values()
        if any(values[i]!=previous[i] for i in global_ids):
            if self.hotkeys is not None:
                self.hotkeys.close()
                self.hotkeys=None
            # The resident panel can already own unchanged keys when invoked via file association.
            new_keys={values[i] for i in global_ids}-{previous[i] for i in global_ids}
            probe=self.register_keys(values,only=new_keys if self.viewer_only else None)
            if probe.unavailable:
                probe.close()
                if not self.viewer_only and not self.keys_editing:
                    self.hotkeys=self.register_keys(previous)
                raise ValueError("Windows 无法注册以下快捷键，请改用其他组合："+"、".join(probe.unavailable))
            if self.viewer_only: probe.close()
            else: self.hotkeys=probe
        self.shortcuts.store(values)
        self.key_revision=self.shortcuts.settings.value("shortcutsRevision","")

    def sync_shortcuts(self):
        if self.keys_editing: return
        cfg=self.shortcuts.settings
        cfg.sync()
        revision=cfg.value("shortcutsRevision","")
        if self.key_revision==revision: return
        self.key_revision=revision
        values=self.shortcuts.values()
        self.shortcuts.refresh_bindings(values)
        if self.hotkeys is not None and any(values[i]!=k for i,k in self.global_values.items()):
            self.hotkeys.close()
            self.hotkeys=self.register_keys(values)
            if self.hotkeys.unavailable:
                self.tray.showMessage(tr("全局快捷键未注册"),"、".join(self.hotkeys.unavailable))

    def register(self):
        try:
            windows.register_viewer(READ)
            url = "ms-settings:defaultapps"
            if sys.getwindowsversion().build>=22621:
                url += "?registeredAppUser=FastCapture"
            if not QDesktopServices.openUrl(QUrl(url)):
                QMessageBox.information(None,"FastCapture","注册完成。可在 Windows 设置的“默认应用”中选择 FastCapture。")
        except OSError as ex:
            QMessageBox.warning(None,tr("注册失败"),str(ex))

    @staticmethod
    def drop_paths(mime):
        # Keep workspace drags internal and skip directories/unsupported files in mixed drops.
        from fastcapture.documents.document import PROJECT
        paths = [Path(url.toLocalFile()) for url in mime.urls() if url.isLocalFile()]
        return [p for p in paths if p.suffix.lower() in READ|{PROJECT,".pdf"} and p.is_file()]

    def new_pdf(self):
        # Keep a new document in memory until its first successful save.
        from fastcapture.documents.pdf_content import blank_pdf
        from fastcapture.documents.pdf_document import PdfSource
        source = PdfSource(blank_pdf())
        view = self.edit(source.render(0),pdf_source=source)
        view.open_draw()

    def open_file(self):
        # PDF uses the document-aware browser entry only; image-only pickers retain their filters.
        paths,_ = QFileDialog.getOpenFileNames(None,tr("打开图片或 PDF"),"",display_filter(BROWSER_FILTER))
        opened=False
        for path in paths:
            if self.open_path(Path(path)):
                opened=True
        if opened:
            self.panel.after_use(self.panel.isVisible())

    def open_path(self,path):
        try:
            path = path.resolve()
            if path.suffix.lower() == ".pdf":
                from fastcapture.documents.pdf_document import PdfSource
                source = PdfSource(path)
                return self.edit(source.render(0), path=path, pdf_source=source)
            image,marks = load_file(path)
            return self.edit(image,marks,path)
        except Exception as ex:
            QMessageBox.warning(None,tr("无法打开文件"),f"{path}\n{ex}")

    def edit(self,image,marks=None,path=None,pdf_source=None):
        from fastcapture.viewer.workspaces import EditorHost
        if self.host is None:
            self.host = EditorHost(self)
            # Resolve the self-drawn caption before positioning, so Qt does not add the native title height.
            self.host.ensurePolished()
            self.host.setScreen(QApplication.screenAt(QCursor.pos()) or self.panel.screen())
        if pdf_source is None:
            editor = ImageViewer(self,image,marks,path)
        else:
            from fastcapture.documents.pdf_viewer import PdfViewer
            editor = PdfViewer(self,image,path,pdf_source)
        self.editors.append(editor)
        opening=not self.host.isVisible() or self.host.isMinimized()
        self.host.add(editor)
        if opening and not self.host.isMaximized():
            # Place the first browser frame at the work area's top, including on offset monitors.
            screen=self.host.screen()
            area=screen.availableGeometry()
            self.host.setScreen(screen)
            self.host.resize(self.host.size().boundedTo(area.size()))
            self.host.move(area.x()+(area.width()-self.host.width())//2,area.top())
        self.host.show()
        if self.host.isMinimized():
            self.host.setWindowState(self.host.windowState() & ~Qt.WindowMinimized)
        self.host.raise_()
        self.host.activateWindow()
        self.last_document=self.host
        if getattr(sys,"frozen",False) and not self.update_checked:
            # Start network work only after the first browser is visible, once per resident process.
            self.update_checked=True
            QTimer.singleShot(0,release_update.start_check)
        return editor

    def remember_document(self,handle):
        # Panel activation and the temporary selection overlay should not change the recipient.
        if handle is None:return
        for window in [self.host,*self.aux]:
            if (window is self.host or isinstance(window,EditingWindow)) and window and window.windowHandle()==handle:
                self.last_document=window
                return

    def capture_recipient(self):
        windows=[self.last_document,*reversed(self.aux),self.host]
        return next((w for w in windows if w is not None and
                     (w is self.host or isinstance(w,EditingWindow) and w in self.aux) and w.isVisible()),None)

    def capture_name(self):
        # Include open unsaved tabs without creating empty files for cancelled captures.
        occupied={doc["title"] for window in self.aux if isinstance(window,EditingWindow)
                  for doc in window.workbench.documents}
        occupied.update(view.suggested_name for view in self.editors)
        folder=Path(QSettings().value("files/directory","") or self.directory())
        return next(name for name in capture_names() if name not in occupied and not (folder/name).exists())

    def edit_capture(self,image,screen=None,*,name=None):
        # A capture is an independent document, with no browser host or workspace tab.
        screen=screen or QApplication.screenAt(QCursor.pos()) or self.panel.screen()
        window=EditingWindow(app=self,image=image,screen=screen,title=name or self.capture_name())
        self.track(window)
        self.last_document=window
        return window

    def editor_closed(self,editor):
        # Closing the last browser tab only releases that document; the tray owns process lifetime.
        if editor in self.editors:
            if link:=getattr(editor,"capture_link",None):link.detach()
            self.editors.remove(editor)
            self.host.remove(editor)

    def track(self,widget):
        self.aux.append(widget)
        if isinstance(widget,EditingWindow):self.last_document=widget
        widget.destroyed.connect(lambda *_:self.release(widget))
        widget.show()
        widget.activateWindow()

    def release(self,widget):
        if widget in self.aux:
            self.aux.remove(widget)
        if self.last_document is widget:self.last_document=None

    def pin(self,image,bounds=None,screen=None):
        self.track(Pin(image,bounds,screen))

    def paste(self,pin=False,*,browser=False):
        image = QApplication.clipboard().image()
        if image.isNull():
            if browser:
                self.host.show_tool_notice("剪贴板中没有图片")
            else:
                QMessageBox.information(None,tr("剪贴板"),tr("剪贴板中没有图片"))
        else:
            (self.pin if pin else self.edit)(image)

    def set_delay(self):
        from fastcapture.editor.edit_dialogs import Parameters,number
        dialog=Parameters(self.panel,"延时截图",[number("delay","等待秒数",self.delay,0,60)])
        if dialog.exec():
            self.delay=dialog.values()["delay"]
            QSettings().setValue("capture/delay",self.delay)
        dialog.deleteLater()

    def choose_save_directory(self,parent):
        # Both Settings menus set the destination for new images, recordings and clip exports.
        settings=QSettings()
        folder=QFileDialog.getExistingDirectory(parent,tr("默认保存目录"),settings.value("files/directory",self.directory()))
        if folder:
            for key in ("files/directory","capture/dir","record/directory"):
                settings.setValue(key,folder)

    def output_dir(self):
        directory = QFileDialog.getExistingDirectory(self.panel,tr("自动保存目录"),self.directory())
        if directory:
            QSettings().setValue("capture/dir",directory)
        return directory

    def directory(self):
        return QSettings().value("capture/dir",QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation))

    def set_destination(self,name):
        # Migrate the old external-editor preference before tray and hotkey captures use it.
        self.destination = name if name in CAPTURE_OUTPUTS else "编辑器"
        settings = QSettings()
        if settings.value("capture/destination", "编辑器") != self.destination:
            settings.setValue("capture/destination", self.destination)

    def autosave(self,image):
        return save_timestamped_png(self.directory(),image,[])

    def toggle_auto(self):
        if self.timer.isActive():
            self.timer.stop()
            self.auto_action.setText("定时自动截图…")
            return
        seconds,ok = QInputDialog.getInt(self.panel,tr("定时自动截图"),"全屏截图间隔（秒）",10,1,86400)
        if ok and self.output_dir():
            self.timer.start(seconds*1000)
            self.auto_action.setText("停止定时自动截图")
            self.tray.showMessage("FastCapture","定时截图已开始。从托盘菜单可停止。")

    def auto_frame(self):
        if not self.busy and not QApplication.activeModalWidget():
            self.command("autosave")

    def command(self,mode,*,hint_anchor=None,from_panel=False):
        if mode=="draw":
            # The panel can open Draw without first requiring a screenshot or a file.
            blank = QImage(1280,720,QImage.Format.Format_ARGB32_Premultiplied)
            blank.fill(Qt.GlobalColor.white)
            self.panel.after_use(self.panel.isVisible())
            self.edit_capture(blank)
            return
        if mode=="open":
            self.open_file()
            return
        if mode=="video":
            self.record()
            return
        if self.busy or QApplication.activeModalWidget():
            return
        size = (800,600)
        if mode=="fixed":
            mode,size=saved_region()
        self.capture_target=self.host if self.editor_capture is not None else self.capture_recipient()
        self.panel_capture=from_panel
        self.busy = True
        self.tool_hint_anchor = hint_anchor
        self.restore_panel = self.panel.isVisible()
        self.restore_collapsed = self.panel.collapsed
        self.panel.hide()
        QTimer.singleShot(220+(0 if mode=="autosave" else self.delay*1000),lambda:self.grab(mode,size))

    def capture_from_editor(self,mode):
        # Capture against the desktop, then restore this browser and append its new tab.
        if self.busy or QApplication.activeModalWidget():
            return
        self.editor_capture=mode
        self.host.hide()
        self.command(mode)
        if not self.busy:
            self.restore()

    def grab(self,mode,size):
        try:
            image,area,tiles = desktop()
            if mode in ("screen","autosave"):
                self.acquired(mode,(image,area))
            elif mode in ("ruler","cross","focus","magnifier"):
                anchor=self.tool_hint_anchor
                tile=next((t for t in tiles if anchor is not None and t[0].geometry().contains(anchor)),None)
                screen,b,image = tile or next((t for t in tiles if t[1].contains(windows.cursor())),tiles[0])
                overlay = Measure(mode,screen,b,image,hint_anchor=anchor)
                overlay.destroyed.connect(lambda *_:self.restore())
                self.track(overlay)
            elif mode in ("active","repeat"):
                bounds = windows.bounds(windows.foreground()) if mode=="active" else QSettings().value("capture/last")
                if not bounds or not bounds.intersects(area):
                    raise ValueError("没有可用的窗口或上次选区")
                bounds = bounds.intersected(area)
                self.acquired(mode,(image.copy(bounds.translated(-area.topLeft())),bounds))
            else:
                self.selection = Selection("region" if mode=="recordarea" else mode,(image,area,tiles),size,
                                           hint_anchor=self.tool_hint_anchor)
                self.selection.finished.connect(lambda result:self.acquired(mode,result))
        except Exception as ex:
            self.restore()
            if mode=="autosave":
                self.timer.stop()
                self.auto_action.setText("定时自动截图…")
            QMessageBox.warning(None,tr("截图失败"),str(ex))

    def capture_destination(self,mode):
        # Panel captures belong to editor tabs even when the tray has a different output selected.
        if mode=="autosave":
            return "自动保存"
        if self.panel_capture or self.editor_capture is not None:
            return "编辑器"
        return self.destination

    def acquired(self,mode,result):
        self.selection = None
        if not result:
            self.restore()
            return
        image,bounds = result[:2]
        if mode in ("region","fixed","ratio","window","pin","free","scroll","ocr","translate"):
            QSettings().setValue("capture/last",bounds)
        if mode == "scroll":
            # Keep the clicked window and child control even when the viewport center is elsewhere.
            self.scrolljob = ScrollJob(image,bounds,target_info=result[2] if len(result)>2 else None)
            self.scrolljob.finished.connect(self.scrolled)
            self.tray.setToolTip(tr("正在滚动截图 · 按 Esc 结束"))
            self.scrolljob.progress.connect(lambda height:self.tray.setToolTip(tr(f"正在滚动截图 · {height} px · Esc 结束")))
            self.scrolljob.advance()
            return
        target=self.capture_target
        browser_hint=self.tool_hint_anchor is not None
        from_editor = self.editor_capture is not None
        destination=self.capture_destination(mode)
        document_shot=mode not in ("autosave","pin","recordarea","pick","ocr","translate") and destination=="编辑器"
        self.restore(used=not from_editor and mode!="autosave" and not document_shot)
        # The dedicated pin command bypasses the configured screenshot destination.
        if mode=="pin":
            self.pin(image,bounds)
        elif mode=="recordarea":
            self.record(bounds)
        elif mode=="pick":
            value = image.pixelColor(0,0).name().upper()
            QApplication.clipboard().setText(value)
            if browser_hint and self.host and self.host.isVisible():
                self.host.show_tool_notice("颜色已复制  "+value)
            else:
                self.tray.showMessage(tr("颜色已复制"),value)
        elif mode in ("ocr","translate"):
            # Route the selected pixels directly to Gemini and present only the result window.
            from fastcapture.integrations.ocr import OcrDialog
            self.track(OcrDialog(image,translate=mode=="translate"))
        else:
            self.output(image,destination,target,prefer_editor=destination=="编辑器")

    def scrolled(self,image,note):
        self.scrolljob = None
        self.tray.setToolTip("FastCapture")
        target=self.capture_target
        from_editor = self.editor_capture is not None
        destination=self.capture_destination("scroll")
        self.restore(used=image is not None and not from_editor and destination!="编辑器")
        # A failed first scroll must not masquerade as a completed one-screen capture.
        if image is None:
            QMessageBox.information(None,tr("滚动截图"),note or "没有捕获到滚动内容")
            return
        self.output(image,destination,target,prefer_editor=destination=="编辑器")
        if note:
            self.tray.showMessage(tr("滚动截图"),note)

    def restore(self,used=False):
        self.busy = False
        self.tool_hint_anchor = None
        self.capture_target=None
        self.panel_capture=False
        if self.editor_capture is not None:
            self.editor_capture=None
            if self.editors:self.host.show()
        # Cancellation and timed captures restore the previous panel state.
        if used:
            self.panel.after_use(self.restore_panel)
        elif self.restore_panel:
            self.panel.show()
            if getattr(self,"restore_collapsed",False):
                self.panel.collapse()
        self.restore_panel=False

    def output(self,image,dest,target=None,*,prefer_editor=False):
        try:
            if dest=="剪贴板":
                QApplication.clipboard().setImage(image)
            elif dest=="自动保存":
                self.autosave(image)
            elif dest=="屏幕贴图":
                self.pin(image)
            elif dest=="打印":
                from PySide6.QtPrintSupport import QPrinter
                from fastcapture.ui.print_dialog import PrintDialog
                printer=QPrinter(QPrinter.HighResolution)
                dialog=PrintDialog(printer,self.panel)
                if dialog.exec():paint_pages(printer,[image])
            elif dest in ("Word","Excel","PowerPoint","Outlook"):
                from fastcapture.integrations.integration import send_to
                send_to(None,image,dest)
            else:
                # Bind one pair per capture; panel focus must not redirect the second view.
                editor=next((w for w in (target,self.last_document,*reversed(self.aux))
                             if isinstance(w,EditingWindow) and w in self.aux and w.isVisible()),None)
                viewer=self.edit(image) if self.host and self.editors and self.host.isVisible() else None
                name=self.capture_name()
                if viewer:
                    viewer.suggested_name=name
                    viewer.status()
                if editor:
                    editor.workbench.add_capture(image,viewer,name=name)
                    if prefer_editor or target is not self.host:
                        if editor.isMinimized():editor.showNormal()
                        editor.raise_()
                        editor.activateWindow()
                        self.last_document=editor
                elif viewer is None or prefer_editor:
                    editor=self.edit_capture(image,name=name)
                    if viewer:
                        from fastcapture.editor.compact_workbench import CaptureLink
                        CaptureLink(editor.workbench,editor.workbench.documents[0],viewer)
        except Exception as ex:
            if self.timer.isActive():
                self.toggle_auto()
            QMessageBox.warning(None,tr("输出失败"),str(ex))
            self.edit_capture(image)

    def record(self,region=None):
        from fastcapture.recording.recorder import Recorder
        if self.recorder is None or (not self.recorder.isVisible() and self.recorder.state=="idle"):
            if self.recorder:
                self.recorder.deleteLater()
            self.recorder = Recorder()
        if region and self.recorder.state=="idle":
            self.recorder.set_region(region)
        self.panel.after_use(self.panel.isVisible())
        self.recorder.showNormal()
        self.recorder.raise_()
        self.recorder.activateWindow()

    def edit_video(self):
        from fastcapture.recording.video_editor import VideoEditor
        path,_ = QFileDialog.getOpenFileName(QApplication.activeWindow() or self.panel,tr("选择录像"),QSettings().value("record/directory",""),"视频与动图 (*.mp4 *.wmv *.mkv *.gif *.avi *.mov);;所有文件 (*)")
        if path:
            self.track(VideoEditor(Path(path)))

    def pdf(self,path,images):
        file = QSaveFile(path)
        if not file.open(QIODevice.OpenModeFlag.WriteOnly):
            QMessageBox.warning(None,tr("导出失败"),file.errorString())
            return
        try:
            writer = QPdfWriter(file)
            writer.setResolution(150)
            paint_pages(writer,images)
            del writer
            if not file.commit():
                raise OSError(file.errorString())
        except Exception as ex:
            file.cancelWriting()
            QMessageBox.warning(None,tr("导出失败"),str(ex))

    def batch(self,mode):
        paths,_ = QFileDialog.getOpenFileNames(None,tr("选择图片"),"",display_filter(OPEN_FILTER))
        if not paths:
            return
        try:
            images = [flatten(*load_file(Path(p))) for p in paths]
            if mode=="pdf":
                path,_ = QFileDialog.getSaveFileName(None,tr("多图转 PDF"),QSettings().value("files/directory",""),"PDF (*.pdf)")
                if path:
                    self.pdf(path,images)
            elif mode=="print":
                from PySide6.QtPrintSupport import QPrinter
                from fastcapture.ui.print_dialog import PrintDialog
                printer = QPrinter(QPrinter.PrinterMode.HighResolution)
                if PrintDialog(printer,self.panel,len(images)).exec():
                    paint_pages(printer,images[printer.fromPage()-1:printer.toPage()])
            else:
                vertical = mode=="vertical"
                width = (max if vertical else sum)(i.width() for i in images)
                height = (sum if vertical else max)(i.height() for i in images)
                if width*height>64_000_000:
                    raise ValueError("合成图片超过 6400 万像素")
                out = QImage(width,height,QImage.Format.Format_ARGB32_Premultiplied)
                out.fill(Qt.GlobalColor.white)
                with QPainter(out) as painter:
                    x = y = 0
                    for image in images:
                        painter.drawImage(x,y,image)
                        if vertical:
                            y += image.height()
                        else:
                            x += image.width()
                self.edit(out)
        except Exception as ex:
            QMessageBox.warning(None,tr("处理失败"),str(ex))

    def quit(self):
        if self.recorder and self.recorder.isVisible() and not self.recorder.close():
            return
        for editor in list(self.editors):
            if not editor.close():
                return
        QApplication.quit()

def main(args):
    from fastcapture.app.instance import InstanceBroker
    # Qt-owned file, color and message dialogs share the same client-drawn frame.
    QApplication.setAttribute(Qt.AA_DontUseNativeDialogs)
    application = QApplication(args)
    application.setStyle("Fusion")
    application.setFont(interface_font())
    application.setOrganizationName("FastCapture")
    application.setApplicationName("FastCapture")
    application.setApplicationVersion(VERSION)
    apply_theme(application)
    application.setWindowIcon(icon("brand"))
    install_chrome(application)
    # Apply shell-association upgrades even when a resident instance handles this launch.
    windows.refresh_viewer_art()
    shell_add = len(args) > 1 and args[1] == "--clipboard-add"
    files=[str(Path(file).resolve()) for file in args[2 if shell_add else 1:]]
    requests = ["--clipboard-add", *files] if shell_add else files
    try:
        broker=InstanceBroker()
        if not broker.start(requests):
            return 0
    except OSError as ex:
        QMessageBox.warning(None,"FastCapture",str(ex))
        return 1
    if getattr(sys,"frozen",False):
        # Queue forwarded files during the modal prompt before a document host exists.
        queued=files.extend
        broker.requested.connect(queued)
        try:
            if not release_update.startup_gate(files):
                broker.close()
                return 0
        finally:
            broker.requested.disconnect(queued)
    from fastcapture.ui.option_widgets import MenuArtwork
    menu_artwork=MenuArtwork(application)
    application.installEventFilter(menu_artwork)
    application.setQuitOnLastWindowClosed(False)
    # Explorer launches and logon launches share one resident panel and one set of hotkeys.
    control = Controller(background=shell_add)
    def activate(paths):
        if paths and paths[0] == "--clipboard-add":
            control.tray.show()
            control.clipboard_history.save_from_shell(paths[1:])
            return
        if not paths:
            control.show_panel()
        for file in paths:
            control.open_path(Path(file))
    broker.requested.connect(activate)
    try:
        if requests:
            activate(requests)
        return application.exec()
    finally:
        # Unhook the reserved shortcut and flush pending local writes on exit.
        control.clipboard_history.close()
        if control.hotkeys:
            control.hotkeys.close()
        broker.close()

if __name__=="__main__":
    sys.exit(main(sys.argv))

