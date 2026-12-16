"""Reference-style command strip. Menu and toolbar entries share a QAction."""
from fastcapture.ui.i18n import DisplayMenu, tr
from PySide6.QtCore import Qt,QSize
from PySide6.QtGui import QAction,QKeySequence,QIcon,QPainter,QColor
from PySide6.QtWidgets import QMenu,QMenuBar,QToolBar,QStyleOptionToolBar,QToolButton,QApplication,QStyle,QStyleOptionMenuItem,QTabBar
from fastcapture.ui.icons import icon
from fastcapture.ui.tool_buttons import MenuCorner,paint_toolbar_grip
from fastcapture.ui.window_chrome import BROWSER_TITLE_HEIGHT

EDITOR_ICON_SIZE=QSize(23,23)

# Both document windows use a single divider under the tab strip, including the add cell.
DOCUMENT_TAB_STYLE=(
    "QTabWidget::pane {border:0;} "
    "QTabWidget::right-corner {subcontrol-position:top right;}"
    "QTabBar {background:palette(button);border-bottom:1px solid palette(mid);}"
    "QTabBar::tab {padding:0 6px;border-bottom:1px solid palette(mid);}"
    "QToolButton#fcTabClose {background:transparent;padding:0;border:0;}"
    "QToolButton#fcTabClose:hover,QToolButton#fcTabClose:pressed {background:#c0392b;}"
    "QToolButton#fcTabAdd {padding:0;border:0;color:palette(link);border-left:1px solid palette(mid);"
    "border-bottom:1px solid palette(mid);}")

class DocumentTabBar(QTabBar):
    def row_height(self):
        # Standard text fits the 23 px row; allow larger accessibility fonts to extend it.
        return max(23,self.fontMetrics().height()+2)

    def tabSizeHint(self,index):
        size=super().tabSizeHint(index)
        size.setHeight(self.row_height())
        return size


def editor_button_size():
    # Caption and command buttons share a hit area tall enough for the toolbar's text labels.
    return QSize(39,max(45,27+QApplication.fontMetrics().height()))

class CommandBar(QToolBar):
    def grip_rect(self):
        option=QStyleOptionToolBar()
        self.initStyleOption(option)
        return self.style().subElementRect(QStyle.SE_ToolBarHandle,option,self)

    def paintEvent(self,event):
        super().paintEvent(event)
        if self.isMovable():
            # Keep the native handle layout and docking hit area while matching the editor artwork.
            with QPainter(self) as painter:
                paint_toolbar_grip(painter,self.grip_rect(),self.palette(),self.orientation()==Qt.Horizontal)

def style_command_bar(bar,area):
    # Buttons cover the final toolbar pixel in Fusion. Give that pixel to the same divider across every group.
    side={Qt.TopToolBarArea:"bottom",Qt.BottomToolBarArea:"top",
          Qt.LeftToolBarArea:"right",Qt.RightToolBarArea:"left"}[area]
    between="right" if side in ("top","bottom") else "bottom"
    leading="left" if between=="right" else "top"
    rule=f"border-{side}:1px solid palette(mid);"
    bar.setStyleSheet("QToolBar {spacing:0;padding:0;background:palette(button);border:0;"+rule+"}"
                      "QToolBar::handle {width:16px;height:16px;background:transparent;}"
                      "QToolBar::separator {width:0;height:0;margin:0;padding:0;border:0;}"
                      "QToolButton {margin:0;padding:0;background-clip:border;border-radius:0;font-size:11px;border:0;"+rule+f"border-{between}:1px solid palette(mid);}}"
                      # The grip has no trailing border, so the first button supplies the shared edge.
                      f"QToolButton#fcFirstCommand {{border-{leading}:1px solid palette(mid);}}"
                      "QToolButton::menu-indicator {image:none;width:0;height:0;}")

def caption_button(parent,name,glyph):
    # Use one widget and metrics for the gear and all three window controls.
    button=QToolButton(parent)
    button.setAutoRaise(True)
    button.setAccessibleName(tr(name))
    button.setToolTip(tr(name))
    button.setIcon(icon(glyph))
    # Deduct the left separator so the visible button face matches the square logo.
    button.setIconSize(QSize(17,17))
    button.setFixedSize(QSize(BROWSER_TITLE_HEIGHT,BROWSER_TITLE_HEIGHT-1))
    return button

class CaptionMenuBar(QMenuBar):
    def paintEvent(self,event):
        # The Fusion menu renderer still paints 16px pixmaps inside larger items.
        # Keep QMenuBar's input and layout, and render its icons at the actual caption-button size.
        with QPainter(self) as painter:
            background=QStyleOptionMenuItem()
            background.initFrom(self)
            self.style().drawControl(QStyle.CE_MenuBarEmptyArea,background,painter,self)
            for action in self.actions():
                rect=self.actionGeometry(action)
                if not action.isVisible() or not rect.intersects(event.rect()): continue
                option=QStyleOptionMenuItem()
                self.initStyleOption(option,action)
                option.rect=rect
                artwork=action.icon()
                if artwork.isNull():
                    self.style().drawControl(QStyle.CE_MenuBarItem,option,painter,self)
                    continue
                if option.state & QStyle.State_Selected:
                    painter.fillRect(rect,self.palette().highlight() if option.state & QStyle.State_Sunken else self.palette().light())
                target=QStyle.alignedRect(self.layoutDirection(),Qt.AlignCenter,EDITOR_ICON_SIZE,rect)
                artwork.paint(painter,target,Qt.AlignCenter,QIcon.Normal if action.isEnabled() else QIcon.Disabled)

GROUPS=[
    [("编辑","编辑","draw"),("打开图片…","打开","open"),("保存","保存","save")],
    [("矩形选区","矩形","marquee")],
    [("裁剪","裁剪","crop"),("剪切","剪切","cut"),("复制","复制","copy"),("粘贴","粘贴","paste")],
    [("撤销","撤销","undo"),("重做","重做","redo")],
    [("Gemini 文字识别…","识别","ocr"),("Gemini 截图翻译…","翻译","translate")],
    [("聚光灯…","聚光灯","spotlight"),("模糊 / 马赛克…","模糊","blur"),("顺时针旋转","旋转","rotate"),
     ("调整图片大小…","大小","resize")],
]
ZOOM_GROUP=[("放大","放大","zoom_in"),("缩小","缩小","zoom_out"),("实际大小","100%","lens")]
OUTPUT_GROUP=[("打印…","打印","print"),("导出 PDF…","PDF","pdf"),("纵向拼图…","合并","combine"),("发送到 Word…","Word","office")]

def finish_header(ed):
    from fastcapture.editor.editor import action
    from fastcapture.integrations.gemini_settings import GeminiSettings
    actions={a.text():a for a in ed.findChildren(QAction) if not a.menu()}
    if ed.session:
        # Drawing and adjustment commands live in the same dock. Keep their original QAction bindings.
        ed.adjustment_groups=[]
        for name,entries in (
                ("大小与旋转",(("调整图片大小…","resize"),("顺时针旋转","rotate"),("逆时针旋转","rotate"),
                           ("旋转 180°","rotate"),("任意角度旋转…","rotate"),("水平翻转","rotate"),("垂直翻转","rotate"))),
                ("颜色与光照",(("调整颜色…","bucket"),("调整光照…","spotlight"),("背景色转透明…","mask"),
                           ("统计颜色…","pick"),("屏幕取色器","pick"))),
                ("图像特效",(("边缘效果与水印…","edgefx"),("倒影…","reflect"),("锐化 / USM…","sharpen"),
                         ("模糊 / 马赛克…","blur"),("聚光灯…","spotlight"),("灰度","mask"),("怀旧棕褐色","bucket"),
                         ("负片","mask"),("素描","draw"),("油画…","draw"))),
                ("识别与翻译",(("Gemini 文字识别…","ocr"),("Gemini 截图翻译…","translate")))):
            items=[]
            for title,glyph in entries:
                actions[title].setIcon(icon(glyph))
                items.append(actions[title])
            if name=="颜色与光照":
                items.extend(a for a in ed.sections["颜色"].actions() if a.menu())
            ed.adjustment_groups.append((name,items))
        # Move editing commands to the existing palette families. File browsing stays with the viewer.
        ed.palette_extras={
            "输出":[actions[n] for n in ("固定到屏幕","导出 PDF…","保存选区…")],
            "显示比例":[actions[n] for n in ("适应宽度","缩放到选区")],
            "选区操作":[actions[n] for n in ("全选","取消选区","反选","设置选区位置和尺寸…","将选区复制为独立对象","选区统计…")]}
        # The standalone capture editor can switch theme through its existing display menu.
        ed.palette_extras["显示比例"].append(ed.app.theme_menu.menuAction())
        # Batch assembly and multi-image export now live beside the single-image exports.
        ed.palette_extras["输出"].extend(actions[n] for n in ("多图转 PDF…","纵向拼图…","横向拼图…"))
        ed.palette_extras["剪贴板"]=[actions["合并复制"]]
        send=DisplayMenu("发送图像",ed)
        send.setIcon(icon("office"))
        for label in ("Word","Excel","PowerPoint","OneNote","Outlook","外部编辑器"):
            send.addAction(actions["发送到 "+label+"…"])
        send.addAction(actions["上传到 FTP / FTPS…"])
        ed.palette_extras["输出"].append(send.menuAction())
        ed.page_commands={name:actions[title] for name,title in (
            ("剪切","剪切"),("复制","复制"),("粘贴","粘贴"),("原位粘贴","原位粘贴"),("删除","删除选区内容"),
            ("撤销","撤销"),("重做","重做"),("放大","放大"),("缩小","缩小"),("实际大小","实际大小"),
            ("适应窗口","适应窗口"),("打印","打印…"))}
        ed.drawing_commands={}
        for family,title,glyph in (("stamp","仿制图章…","stamp"),("text","添加题注…","caption"),("text","添加日期时间戳…","clock")):
            actions[title].setIcon(icon(glyph))
            ed.drawing_commands.setdefault(family,[]).append(actions[title])
        groups=[]
        ed.command_bar.hide()
        ed.blur_action=actions["模糊 / 马赛克…"]
        for title in ("文件","捕捉","标签","帮助"):
            ed.menus.removeAction(ed.sections[title].menuAction())
    else:
        # Keep existing document shortcuts while both gears display the application-owned menu.
        action(ed,ed.sections["工具"],"自定义快捷键…",ed.app.show_keys)
        action(ed,ed.sections["工具"],"Gemini 设置…",lambda:GeminiSettings(ed).exec())
        action(ed,ed.sections["文件"],"默认保存目录…",lambda:ed.app.choose_save_directory(ed))
        action(ed,ed.sections["帮助"],"编辑器操作说明",ed.app.editor_help)
        tabs=ed.sections["标签"]
        for title in ("在新标签页中复制","保存所有更改","关闭标签页"):
            tabs.addAction(actions[title])
        if hasattr(ed,"image_only"):
            # Keep file navigation on the viewer. Each logo menu belongs to the active document.
            pure=next(a for a in ed.sections["查看"].actions() if a.text()=="全屏")
            pure.setText("简洁")
            actions["简洁"]=pure
            ed.blur_action=actions["模糊 / 马赛克…"]
            # A document-local button action lets Qt attach the shared menu without creating a split arrow.
            actions["工具"]=QAction("工具",ed)
            groups=[*GROUPS, [("工具","工具","screen")], ZOOM_GROUP, OUTPUT_GROUP,
                    [("固定到屏幕","贴图","pin"),("简洁","简洁","image_only")]]
            # Preserve document-local keyboard bindings when the old menu bar is detached.
            for act in ed.findChildren(QAction):
                if act.parent() is ed:
                    act.setShortcutContext(Qt.WidgetWithChildrenShortcut)
                    ed.addAction(act)
            for entry in ed.menus.actions(): ed.menus.removeAction(entry)
            ed.menus.hide()
            ed.logo_menu=DisplayMenu("图片浏览器",ed)
            # Share the existing document actions with the logo menu so shortcuts and enabled states stay in sync.
            # Match the reference order and keep the dynamic recent-file submenu intact.
            file_actions={a.text():a for a in ed.sections["文件"].actions()}
            for title in ("最近打开的文件","在文件夹中显示","新建空白图片…","从剪贴板新建","从扫描仪获取…","文件属性…",
                          "另存为…","重命名文件…","保存可编辑工程…","将文件移入回收站…"):
                ed.logo_menu.addAction(actions[title] if title=="在文件夹中显示" else file_actions[title])
            ed.logo_menu.addAction(icon("print"),"批量打印…",lambda:ed.app.batch("print"))
            ed.logo_menu.addSeparator()
            ed.logo_menu.addActions(tabs.actions())
        else:
            groups=[*GROUPS,ZOOM_GROUP,OUTPUT_GROUP,[("关闭标签页","关闭","close")]]
    # Keep all reference commands visible at 1014 logical pixels, including the three-character labels.
    button_size=editor_button_size()
    # QMenuBar uses its own icon metric and per-item padding, independently of the window buttons.
    extra=QSize(36,36)-EDITOR_ICON_SIZE
    x,y=extra.width()//2,extra.height()//2
    ed.menus.setStyleSheet(
        f"QMenuBar{{spacing:0;icon-size:{EDITOR_ICON_SIZE.width()}px;}}"
        f"QMenuBar::item{{padding:{y}px {extra.width()-x}px {extra.height()-y}px {x}px;}}"
        "QMenuBar::item:selected{background:palette(light);border-radius:0;}"
        "QMenuBar::item:pressed{background:palette(highlight);}")
    ed.command_bar.setIconSize(EDITOR_ICON_SIZE)
    for index,group in enumerate(groups):
        if index: ed.command_bar.addSeparator()
        for title,caption,glyph in group:
            act=actions[title]
            if title=="模糊 / 马赛克…":
                from fastcapture.editor.edit_dialogs import Parameters
                ed.blur_action=act
                caption="模糊"+str(Parameters.preset("模糊 / 马赛克").get("intensity",8))
            act.setIcon(icon(glyph))
            act.setIconText(caption)
            act.setToolTip(tr("截图取字" if glyph=="ocr" else title.rstrip("…")))
            if glyph=="pin": act.setToolTip(tr("贴图在桌面"))
            if glyph=="image_only": act.setToolTip(tr("简洁 · 滚轮切图 · Ctrl+滚轮缩放 · Esc 返回"))
            ed.command_bar.addAction(act)
            btn=ed.command_bar.widgetForAction(act)
            if title=="编辑": btn.setObjectName("fcFirstCommand")
            # Let the widget paint hover/press across the full cell, including the grouped menu corner.
            btn.setAutoRaise(False)
            btn.setFixedSize(button_size)
            if title=="工具":
                # Each tab owns its popup. Closing a tab must not destroy the tray menu or another tab's tools.
                menu=DisplayMenu(caption,btn)
                for tool in ed.app.screen_tools.actions():
                    mode=tool.data()
                    if mode=="focus":
                        continue
                    if mode=="paste_pin":
                        menu.addAction(tool.icon(),tool.text(),lambda:ed.app.paste(True,browser=True))
                    elif mode:
                        entry=menu.addAction(tool.icon(),tool.text())
                        entry.triggered.connect(lambda checked=False,m=mode:ed.app.command(m,hint_anchor=ed.app.host.tool_hint_position()))
                    else:
                        menu.addAction(tool)
                from fastcapture.documents.ico_export import export_png_icon
                from fastcapture.documents.webp_export import export_webp_gif
                menu.addSeparator()
                # Keep the existing ICO export available alongside WebP conversion.
                formats = menu.addMenu(icon("resize"), "格式转换…")
                formats.addAction("PNG → ICO", lambda: export_png_icon(ed))
                formats.addAction("WebP → GIF", lambda: export_webp_gif(ed))
                btn.setMenu(menu)
            if title=="矩形选区":
                btn.setMenu(ed.selection_menu)
                ed.selection_button=btn
            if title in ("顺时针旋转","导出 PDF…","纵向拼图…","发送到 Word…","实际大小"):
                menu=DisplayMenu(caption,btn)
                names={"纵向拼图…":("纵向拼图…","横向拼图…"),
                       "导出 PDF…":("导出 PDF…",*(["页面管理与对象编辑…","按页导出 PNG…"] if "按页导出 PNG…" in actions else []),"多图转 PDF…"),
                       "顺时针旋转":("逆时针旋转","顺时针旋转","旋转 180°","水平翻转","垂直翻转","任意角度旋转…"),
                       "发送到 Word…":("发送到 Word…","发送到 Excel…","发送到 PowerPoint…","发送到 OneNote…"),
                       "实际大小":("适应窗口","适应宽度","缩放到选区",*(f"{i*100}%" for i in range(2,10)))}[title]
                for name in names:
                    if name in ("逆时针旋转","顺时针旋转"):
                        menu.addAction("向左旋转 90°" if name=="逆时针旋转" else "向右旋转 90°",actions[name].trigger)
                    else:
                        menu.addAction(actions[name])
                btn.setMenu(menu)
            if btn.menu():
                # Rotate opens the choice list; PDF retains single-image export as its primary action.
                btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup if title in ("顺时针旋转","工具") else QToolButton.ToolButtonPopupMode.DelayedPopup)
                if title=="顺时针旋转": btn.setToolTip(tr("旋转或翻转"))
                MenuCorner(btn)
    ed.menu_row.addStretch()
    ed.history_buttons=(actions["撤销"],actions["重做"])
