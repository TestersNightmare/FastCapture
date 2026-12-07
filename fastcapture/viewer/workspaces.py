"""A single editor window with independent documents and ten optional workspaces."""
from fastcapture.ui.i18n import DisplayMenu, tr
from pathlib import Path
from PySide6.QtCore import Qt,QSettings,QSignalBlocker,QUrl,QMimeData,QEvent,QRect,QSize,QPoint,QTimer
from PySide6.QtGui import QColor,QDesktopServices,QDrag,QKeySequence,QShortcut
from PySide6.QtWidgets import (QApplication,QFileDialog,QInputDialog,QLabel,QMainWindow,QMenu,
    QMessageBox,QStackedWidget,QTabBar,QTabWidget,QToolButton,QVBoxLayout,QWidget,QRubberBand,
    QHBoxLayout,QSizePolicy)
from fastcapture.ui.icons import icon
from fastcapture.ui.ui_theme import apply_theme
from fastcapture.editor.editor_layout import caption_button,style_command_bar,DOCUMENT_TAB_STYLE,DocumentTabBar
from fastcapture.ui.window_chrome import BROWSER_TITLE_HEIGHT,TitleLogo
from fastcapture.documents.document import siblings,save_file
from fastcapture.editor.edit_dialogs import Parameters

class WorkspaceBar(QTabBar):
    def __init__(self,host):
        super().__init__()
        self.host=host
        self.start=None
        self.setAcceptDrops(True)
        self.setExpanding(False)

    def dragEnterEvent(self,e):
        if e.mimeData().hasFormat("application/x-fastcapture-workspace"):
            e.acceptProposedAction()

    def dropEvent(self,e):
        idx=self.tabAt(e.position().toPoint())
        src=self.host.drag_source
        if idx>=0 and src:
            self.host.transfer(list(src),idx,bool(e.modifiers()&Qt.KeyboardModifier.ControlModifier))
            e.acceptProposedAction()

    def mousePressEvent(self,e):
        self.start=e.position().toPoint()
        super().mousePressEvent(e)

    def mouseMoveEvent(self,e):
        if self.start is not None and e.buttons()&Qt.MouseButton.LeftButton and (e.position().toPoint()-self.start).manhattanLength()>QApplication.startDragDistance():
            i=self.tabAt(self.start)
            self.start=None
            if i>=0:
                self.host.drag(self.host.docs(i),self)
                return
        super().mouseMoveEvent(e)

class TabAddButton(QToolButton):
    def sizeHint(self):
        # Reserve the same square on empty and populated workspaces.
        h=self.parentWidget().tabBar().row_height()
        return QSize(h,h)

class DocumentTabs(QTabWidget):
    def tabInserted(self,index):
        super().tabInserted(index)
        # Follow the document through reordering and use the usual close/save confirmation.
        doc=self.widget(index)
        bar=self.tabBar()
        close=QToolButton(bar)
        close.setObjectName("fcTabClose")
        close.setAccessibleName(tr("关闭标签页"))
        close.setToolTip(tr("关闭标签页"))
        close.setIcon(icon("close"))
        close.setIconSize(QSize(17,17))
        close.setFixedSize(20,20)
        def request_close():
            current=self.indexOf(doc)
            if current>=0:self.tabCloseRequested.emit(current)
        close.clicked.connect(request_close)
        bar.setTabButton(index,QTabBar.RightSide,close)

    def event(self,event):
        result=super().event(event)
        if event.type() in (QEvent.Resize,QEvent.Show,QEvent.LayoutRequest,QEvent.StyleChange,QEvent.FontChange):
            plus=self.cornerWidget()
            if plus is not None:
                # Fusion insets the corner widget one pixel below the row, even with a square size hint.
                bar=self.tabBar().geometry()
                # Empty workspaces still need a clickable capture entry even though Qt collapses their tab bar.
                h=bar.height() if self.count() else plus.sizeHint().height()
                plus.setGeometry(self.width()-h,bar.top() if self.count() else 0,h,h)
        return result

class DocumentBar(DocumentTabBar):
    def __init__(self,host):
        super().__init__()
        self.host=host
        self.start_tab=-1

    def mousePressEvent(self,e):
        self.start_tab=self.tabAt(e.position().toPoint())
        super().mousePressEvent(e)

    def mouseMoveEvent(self,e):
        if self.start_tab>=0 and e.buttons()&Qt.MouseButton.LeftButton and e.position().y() < -2:
            doc=self.host.tabs[self.host.index()].widget(self.start_tab)
            self.start_tab=-1
            if doc:
                self.host.drag([doc],self)
            return
        super().mouseMoveEvent(e)

class EditorCaption(QWidget):
    def __init__(self,host,headers):
        super().__init__(host)
        self.host=host
        self.setObjectName('fcTitle')
        self.setAttribute(Qt.WA_StyledBackground)
        self.setFixedHeight(BROWSER_TITLE_HEIGHT)
        row=QHBoxLayout(self)
        row.setContentsMargins(0,0,0,1)
        row.setSpacing(0)
        self.logo=QToolButton()
        self.logo.setObjectName("fcLogoMenu")
        self.logo.setAccessibleName(tr("浏览器菜单"))
        self.logo.setToolTip(tr("浏览器菜单"))
        self.logo.setPopupMode(QToolButton.InstantPopup)
        # The transparent artwork shares its renderer with the editor; the underlying button handles the menu.
        side=BROWSER_TITLE_HEIGHT-1
        TitleLogo(self.logo,QSize(side,side))
        self.logo.setFixedSize(BROWSER_TITLE_HEIGHT,side)
        row.addWidget(self.logo)
        # The tab already identifies the document; keep the visible caption stable when switching tabs.
        self.title=QLabel("FastCapture")
        self.title.setObjectName('fcFileTitle')
        self.title.setTextFormat(Qt.PlainText)
        self.title.setAlignment(Qt.AlignLeft|Qt.AlignVCenter)
        self.title.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        row.addWidget(self.title,1)
        row.addWidget(headers)
        # Theme and settings share the same caption geometry as the window controls.
        self.theme_button=caption_button(self,"切换到明亮模式","sun")
        self.theme_button.clicked.connect(self.toggle_theme)
        self.sync_theme_button()
        row.addWidget(self.theme_button)
        self.settings_button=caption_button(self,"设置与帮助","settings")
        self.settings_button.setPopupMode(QToolButton.InstantPopup)
        self.settings_button.setMenu(host.app.menu)
        row.addWidget(self.settings_button)
        for name,glyph,callback in (("最小化","minimize",host.showMinimized),
                                    ("最大化","maximize",self.toggle_maximized),
                                    ("关闭","close",host.close)):
            button=caption_button(self,name,glyph)
            if glyph=="close": button.setObjectName("fcClose")
            button.clicked.connect(callback)
            row.addWidget(button)
            if name=="最大化": self.maximize=button

    def sync_theme_button(self):
        dark=QApplication.instance().property("fcThemeMode")!="light"
        title="切换到明亮模式" if dark else "切换到黑暗模式"
        self.theme_button.setToolTip(tr(title))
        self.theme_button.setAccessibleName(tr(title))
        self.theme_button.setIcon(icon("sun" if dark else "moon"))

    def toggle_theme(self):
        app=QApplication.instance()
        apply_theme(app,"dark" if app.property("fcThemeMode")=="light" else "light")

    def changeEvent(self,event):
        super().changeEvent(event)
        # Also reflect theme changes initiated in a standalone editor.
        if event.type()==QEvent.PaletteChange and hasattr(self,"theme_button"):
            self.sync_theme_button()

    def toggle_maximized(self):
        if self.host.isMaximized() or self.host.isFullScreen(): self.host.showNormal()
        else: self.host.showMaximized()

    def update_state(self):
        restore=self.host.isMaximized() or self.host.isFullScreen()
        title="还原" if restore else "最大化"
        self.maximize.setAccessibleName(tr(title))
        self.maximize.setToolTip(tr(title))
        self.maximize.setIcon(icon("restore" if restore else "maximize"))


class EditorHost(QMainWindow):
    def __init__(self,app):
        super().__init__()
        self.app=app
        self.drag_source=[]
        self.setAcceptDrops(True)
        self.settings=QSettings()
        self.resize(1100,760)
        root=QWidget()
        self.setCentralWidget(root)
        layout=QVBoxLayout(root)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)
        # Keep command rows above workspace and document tabs as the document changes.
        self.headers=QStackedWidget()
        self.headers.setSizePolicy(QSizePolicy.Maximum,QSizePolicy.Preferred)
        self.caption=EditorCaption(self,self.headers)
        self.setMenuWidget(self.caption)
        self.active_toolbar=None
        self.toolbar_drag=None
        self.dock_preview=QRubberBand(QRubberBand.Shape.Rectangle,self)
        self.toolbar_edges={"top":Qt.TopToolBarArea,"left":Qt.LeftToolBarArea,
                            "right":Qt.RightToolBarArea,"bottom":Qt.BottomToolBarArea}
        self.toolbar_area=self.toolbar_edges.get(self.settings.value("editor/toolbarEdge","top"),Qt.TopToolBarArea)
        self.bar=WorkspaceBar(self)
        self.bar.installEventFilter(self)
        self.pages=QStackedWidget()
        layout.addWidget(self.bar)
        layout.addWidget(self.pages)
        self.tabs=[]
        for i in range(10):
            self.bar.addTab(self.name(i))
            tabs=DocumentTabs()
            tabs.setTabBar(DocumentBar(self))
            tabs.tabBar().setAcceptDrops(True)
            tabs.tabBar().installEventFilter(self)
            tabs.setMovable(True)
            tabs.setDocumentMode(True)
            # The window owns the side and bottom edges; the document pane draws only the tab divider.
            tabs.setStyleSheet(DOCUMENT_TAB_STYLE)
            tabs.tabBar().setDrawBase(False)
            tabs.tabCloseRequested.connect(lambda n,t=tabs:t.widget(n).close())
            tabs.currentChanged.connect(self.refresh)
            tabs.tabBar().setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            tabs.tabBar().customContextMenuRequested.connect(lambda pos,t=tabs:self.tab_menu(t,pos))
            plus=TabAddButton(tabs)
            plus.setObjectName("fcTabAdd")
            plus.setAccessibleName(tr("截图并打开编辑器"))
            plus.setFocusPolicy(Qt.StrongFocus)
            plus.setText("+")
            plus.setToolTip(tr("截图并打开编辑器 (Q)"))
            plus.clicked.connect(lambda:self.app.capture_from_editor("region"))
            tabs.setCornerWidget(plus)
            self.pages.addWidget(tabs)
            self.tabs.append(tabs)
        self.bar.currentChanged.connect(self.switch)
        self.bar.setVisible(self.settings.value("editor/workspaceBar",False,bool))
        self.bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.bar.customContextMenuRequested.connect(self.space_menu)
        for key,fn in [("Alt+Left",lambda:self.cycle(-1)),("Alt+Right",lambda:self.cycle(1)),("Tab",lambda:self.cycle(1)),
                       ("Alt+Home",lambda:self.tabs[self.index()].setCurrentIndex(0)),("Alt+End",lambda:self.tabs[self.index()].setCurrentIndex(self.tabs[self.index()].count()-1)),
                       ("Ctrl+Tab",lambda:self.switch((self.index()+1)%10)),("Ctrl+Right",lambda:self.switch((self.index()+1)%10)),
                       ("Ctrl+Left",lambda:self.switch((self.index()-1)%10)),("Ctrl+F12",self.configure),("Shift+W",self.open_folder),
                       ("Ctrl+W",self.close_current),("Ctrl+Shift+S",self.save_all),("Q",lambda:self.app.capture_from_editor("region"))]:
            self.shortcut(key,fn)
        for i in range(10):
            key=str((i+1)%10)
            self.shortcut("Ctrl+"+key,lambda n=i:self.switch(n))
            self.shortcut("Shift+"+key,lambda n=i:self.transfer([self.current()],n,False))
            self.shortcut("Ctrl+Shift+"+key,lambda n=i:self.transfer([self.current()],n,True))
            if i<9:
                self.shortcut("Alt+"+key,lambda n=i:self.open_recent(n))
        self.shortcut("Alt+A",lambda:self.open_recent(None))
        self.refresh()

    def tool_hint_position(self):
        # Anchor to the full tab strip even when the last tab ends well before its right edge.
        tabs=self.tabs[self.index()]
        return tabs.mapToGlobal(QPoint(tabs.width()//2,tabs.tabBar().geometry().bottom()+1))

    def show_tool_notice(self,text):
        if not hasattr(self,"tool_notice"):
            label=self.tool_notice=QLabel(self)
            label.setAttribute(Qt.WA_TransparentForMouseEvents)
            label.setStyleSheet("QLabel {background:palette(button);color:palette(button-text);border:1px solid palette(mid);padding:4px 8px;}")
            self.tool_notice_timer=QTimer(label,singleShot=True)
            self.tool_notice_timer.timeout.connect(label.hide)
        label=self.tool_notice
        label.setText(text)
        label.adjustSize()
        pos=self.mapFromGlobal(self.tool_hint_position())
        label.move(max(0,pos.x()-label.width()//2),pos.y())
        label.show()
        label.raise_()
        self.tool_notice_timer.start(2500)

    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type()==QEvent.WindowStateChange and hasattr(self,"caption"):
            self.caption.update_state()

    def dragEnterEvent(self,event):
        # Accept Explorer file drops across the host, including empty workspaces and the tab strip.
        if self.app.drop_paths(event.mimeData()):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self,event):
        paths = self.app.drop_paths(event.mimeData())
        if paths:
            event.acceptProposedAction()
            for path in paths:
                self.app.open_path(path)
        else:
            super().dropEvent(event)

    def shortcut(self,key,fn):
        from fastcapture.app.shortcuts import EDITOR,HOST_KEYS
        shortcut=QShortcut(self)
        self.app.shortcuts.bind(shortcut,EDITOR,HOST_KEYS[key],key)
        shortcut.activated.connect(fn)

    def toggle_workspaces(self):
        enabled=not self.settings.value("editor/workspaceBar",False,bool)
        self.settings.setValue("editor/workspaceBar",enabled)
        self.refresh()

    def docs(self,i):
        t=self.tabs[i]
        # Closing the host can refresh the caption while Qt is detaching a tab's editor.
        return [doc for j in range(t.count()) if (doc:=t.widget(j)) is not None]

    def index(self):
        return self.pages.currentIndex()

    def current(self):
        return self.tabs[self.index()].currentWidget()

    def name(self,i):
        return self.settings.value(f"workspace/{i}/name",tr(f"工作区 {i+1}"))

    def index_of(self,doc):
        return next((i for i,t in enumerate(self.tabs) if t.indexOf(doc)>=0),-1)

    def directory(self,i):
        return self.settings.value(f"workspace/{i}/last","") or self.settings.value(f"workspace/{i}/folder","") or str(Path.home())

    def remember(self,doc):
        if doc.path:
            self.settings.setValue(f"workspace/{self.index_of(doc)}/last",str(doc.path.parent))
            files=self.recent()
            self.settings.setValue("editor/recent",([str(doc.path)]+[s for s in files if s!=str(doc.path)])[:9])

    def recent(self):
        return self.settings.value("editor/recent",[],list)

    def open_recent(self,index):
        paths=self.recent()
        for path in paths if index is None else paths[index:index+1]:
            self.app.open_path(Path(path))

    def switch(self,i):
        self.pages.setCurrentIndex(i)
        self.bar.setCurrentIndex(i)
        self.refresh()

    def add(self,ed,i=None):
        i=self.index() if i is None else i
        self.headers.addWidget(ed.header)
        # A graphics scene consumes its viewport's drop before it can bubble to the host.
        surfaces = [ed.command_bar,ed.canvas.viewport()]
        if hasattr(ed,"overview"):
            surfaces.append(ed.overview.viewport())
        for surface in surfaces:
            surface.setAcceptDrops(True)
            surface.installEventFilter(self)
        self.tabs[i].addTab(ed,"")
        self.tabs[i].setCurrentWidget(ed)
        self.switch(i)
        ed.windowTitleChanged.connect(self.refresh)
        self.remember(ed)
        self.refresh()
        ed.canvas.setFocus()

    def remove(self,doc):
        if self.active_toolbar is doc.command_bar:
            self.show_document_toolbar(None)
        doc.command_bar.deleteLater()
        self.headers.removeWidget(doc.header)
        doc.header.hide()
        doc.header.deleteLater()
        i=self.index_of(doc)
        if i>=0:
            tabs=self.tabs[i]
            tabs.removeTab(tabs.indexOf(doc))
        if not self.app.editors:
            self.hide()
        elif i>=0 and self.current() is None:
            self.switch(self.index_of(self.app.editors[-1]))
        self.refresh()

    def refresh(self,*_):
        if not hasattr(self,"tabs") or len(self.tabs)<10:
            return
        for i,t in enumerate(self.tabs):
            docs=self.docs(i)
            self.bar.setTabText(i,self.name(i)+(" *" if docs else ""))
            self.bar.setTabTextColor(i,QColor("#ac402f") if any(d.saved!=d.revision for d in docs) else self.palette().windowText().color())
            for j,doc in enumerate(docs):
                t.setTabText(j,doc.windowTitle().split("  ·  ")[0])
                t.setTabToolTip(j,str(doc.path or tr("未保存截图")))
        ed=self.current()
        if ed:
            self.headers.setCurrentWidget(ed.header)
        self.show_document_toolbar(ed.command_bar if ed else None)
        self.caption.logo.setMenu(ed.logo_menu if ed else None)
        self.caption.logo.setEnabled(ed is not None)
        self.headers.setVisible(ed is not None and not hasattr(ed,'logo_menu'))
        # Keep empty workspaces navigable even when the optional workspace row is off.
        self.bar.setVisible(ed is None or self.settings.value("editor/workspaceBar",False,bool))
        self.setWindowTitle(ed.windowTitle() if ed else self.name(self.index())+" · FastCapture")

    def remember_toolbar_edge(self):
        if self.active_toolbar:
            area=self.toolBarArea(self.active_toolbar)
            if area in self.toolbar_edges.values() and area!=self.toolbar_area:
                self.toolbar_area=area
                style_command_bar(self.active_toolbar,area)
                self.settings.setValue("editor/toolbarEdge",next(k for k,v in self.toolbar_edges.items() if v==area))

    def eventFilter(self,widget,event):
        if event.type() in (QEvent.DragEnter,QEvent.DragMove,QEvent.Drop) and event.mimeData().hasUrls():
            paths = self.app.drop_paths(event.mimeData())
            if paths:
                event.acceptProposedAction()
                if event.type()==QEvent.Drop:
                    for path in paths:self.app.open_path(path)
                return True
        if widget is getattr(self,"active_toolbar",None):
            kind=event.type()
            if kind==QEvent.Type.MouseButtonPress and event.button()==Qt.LeftButton:
                # The colored dots and the drag hit area follow the same handle on all four edges.
                if widget.grip_rect().contains(event.position().toPoint()):
                    self.toolbar_drag=event.globalPosition().toPoint()
                    return True
            if self.toolbar_drag is not None and kind in (QEvent.Type.MouseMove,QEvent.Type.MouseButtonRelease):
                point=event.globalPosition().toPoint()
                moved=(point-self.toolbar_drag).manhattanLength()>=QApplication.startDragDistance()
                # Preview inside this window to avoid a floating toolbar blocking the opposite dock edge.
                # The inactive document header stack can keep a stale height even when hidden.
                frame=self.rect().adjusted(0,self.caption.geometry().bottom()+1 if self.caption.isVisible() else 0,0,0)
                pos=self.mapFromGlobal(point)
                distances={"left":abs(pos.x()-frame.left()),"right":abs(pos.x()-frame.right()),
                           "top":abs(pos.y()-frame.top()),"bottom":abs(pos.y()-frame.bottom())}
                edge=min(distances,key=distances.get)
                if kind==QEvent.Type.MouseButtonRelease:
                    self.toolbar_drag=None
                    self.dock_preview.hide()
                    if moved and self.rect().contains(pos):
                        self.addToolBar(self.toolbar_edges[edge],widget)
                        self.remember_toolbar_edge()
                elif moved and self.rect().contains(pos):
                    guide=QRect(frame)
                    if edge in ("left","right"):
                        guide.setWidth(8)
                        if edge=="right": guide.moveRight(frame.right())
                    else:
                        guide.setHeight(8)
                        if edge=="bottom": guide.moveBottom(frame.bottom())
                    self.dock_preview.setGeometry(guide)
                    self.dock_preview.show()
                else:
                    self.dock_preview.hide()
                return True
            if kind in (QEvent.Type.Hide,QEvent.Type.UngrabMouse):
                self.toolbar_drag=None
                self.dock_preview.hide()
        return super().eventFilter(widget,event)

    def show_document_toolbar(self,toolbar):
        if toolbar is self.active_toolbar:
            return
        # Carry the user's dock edge across tabs while keeping each toolbar's actions document-local.
        if self.active_toolbar:
            self.remember_toolbar_edge()
            self.active_toolbar.hide()
            self.removeToolBar(self.active_toolbar)
        self.active_toolbar=toolbar
        if toolbar:
            style_command_bar(toolbar,self.toolbar_area)
            self.addToolBar(self.toolbar_area,toolbar)
            toolbar.show()

    def cycle(self,delta):
        tabs=self.tabs[self.index()]
        if tabs.count():
            tabs.setCurrentIndex((tabs.currentIndex()+delta)%tabs.count())

    def close_current(self):
        doc=self.current()
        if doc:
            doc.close()

    def close_docs(self,docs):
        for doc in docs:
            if not doc.close():
                return False
        return True

    def save_all(self,sequence=False):
        docs=[doc for doc in self.app.editors if doc.saved!=doc.revision]
        base=None
        if sequence and any(d.path is None and not hasattr(d,'page_image') for d in docs):
            # Sequence export uses the same default as an individual new document.
            folder=self.settings.value("files/directory","") or self.directory(self.index())
            name,_=QFileDialog.getSaveFileName(self,"未命名图片的序列文件名",str(Path(folder)/"截图.png"),"PNG (*.png)")
            if not name:
                return
            base=Path(name).with_suffix(".png")
        counter=1
        for d in docs:
            if base and d.path is None and not hasattr(d,'page_image'):
                target=base.with_name(f"{base.stem}-{counter:03}.png")
                while target.exists():
                    counter+=1
                    target=base.with_name(f"{base.stem}-{counter:03}.png")
                try:
                    save_file(target,d.image,d.marks)
                except Exception as ex:
                    QMessageBox.warning(self,tr("保存失败"),str(ex))
                    return
                d.path,d.saved,d.files=target,d.revision,siblings(target)
                self.remember(d)
                d.status()
                counter+=1
            elif not d.save():
                return

    def transfer(self,docs,i,copy):
        for doc in docs:
            if not doc:
                continue
            old=self.index_of(doc)
            if old<0 or (old==i and not copy):
                continue
            if copy:
                self.switch(i)
                self.app.edit(doc.image,list(doc.marks))
            else:
                tab=self.tabs[old]
                tab.removeTab(tab.indexOf(doc))
                self.tabs[i].addTab(doc,"")
                self.tabs[i].setCurrentWidget(doc)
        self.switch(i)

    def drag(self,docs,source):
        if not docs:
            return
        self.drag_source=docs
        drag=QDrag(source)
        mime=QMimeData()
        mime.setData("application/x-fastcapture-workspace",b"1")
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.MoveAction|Qt.DropAction.CopyAction)
        self.drag_source=[]

    def transfer_menu(self,menu,docs):
        for label,copy in [("移动到工作区",False),("复制到工作区",True)]:
            sub=menu.addMenu(label)
            for i in range(10):
                sub.addAction(self.name(i),lambda n=i,c=copy:self.transfer(docs,n,c)).setProperty("fcUserText",True)

    def tab_menu(self,tabs,pos):
        n=tabs.tabBar().tabAt(pos)
        if n<0: return
        doc=tabs.widget(n)
        docs=self.docs(self.index_of(doc))
        m=DisplayMenu(self)
        self.transfer_menu(m,[doc])
        m.addAction("复制标签页",lambda:self.transfer([doc],self.index(),True))
        for label,targets in [("关闭", [doc]),("关闭其他标签页",[d for d in docs if d!=doc]),("关闭已保存的标签页",[d for d in docs if d.saved==d.revision]),
                              ("关闭左侧",docs[:n]),("关闭右侧",docs[n+1:]),("关闭本工作区全部",docs)]:
            m.addAction(label,lambda d=targets:self.close_docs(d))
        m.exec(tabs.tabBar().mapToGlobal(pos))

    def space_menu(self,pos):
        i=self.bar.tabAt(pos)
        if i<0: return
        m=DisplayMenu(self)
        self.transfer_menu(m,self.docs(i))
        m.addAction("设置工作区…",lambda:self.configure(i))
        m.exec(self.bar.mapToGlobal(pos))

    def configure(self,i=None):
        i=self.index() if i is None else i
        dlg=Parameters(self,"工作区设置",[("name","名称","text",self.name(i)),("folder","默认保存目录","text",self.settings.value(f"workspace/{i}/folder",""))])
        if dlg.exec():
            v=dlg.values()
            if v["folder"] and not Path(v["folder"]).is_dir():
                QMessageBox.warning(self,"目录无效","请选择已有目录")
                return
            self.settings.setValue(f"workspace/{i}/name",v["name"] or f"工作区 {i+1}")
            self.settings.setValue(f"workspace/{i}/folder",v["folder"])
            self.refresh()

    def open_folder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.directory(self.index())))

    def closeEvent(self,event):
        if self.close_docs(list(self.app.editors)):
            event.accept()
        else:
            event.ignore()
