"""Check the actual viewer menu, fixed parameter positions, and light-theme pixels."""
from pathlib import Path
base=Path(__file__).with_name("qa_custom_frame.py")
setup=base.read_text(encoding="utf8").split("drag(host._fc_outline.grip,QPoint(32,18),True)")[0]
exec(compile(setup,str(base),"exec"))
from PySide6.QtCore import QTimer,QEvent
from PySide6.QtWidgets import QMenu
from fastcapture.ui.ui_theme import apply_theme
apply_theme(app,"light")
# Use an ordinary picture so the document itself cannot be mistaken for the title-bar artwork.
sample=Path(temp.name)/"示例照片.jpg"
wallpaper=Path(os.environ["WINDIR"])/"Web/Wallpaper/Windows/img0.jpg"
preview=QImage(str(wallpaper if wallpaper.is_file() else Path("icon/jpg.png")))
assert preview.scaled(720,480,Qt.KeepAspectRatio,Qt.SmoothTransformation).save(str(sample))
assert QImage("icon/png.png").save(str(sample.with_name("另一张图片.png")))
ed=ctl.open_path(sample)
app.processEvents()
inside(host)
assert host.caption.logo.menu() is ed.logo_menu
def leaves(menu):
    for item in menu.actions():
        if item.menu(): yield from leaves(item.menu())
        elif not item.isSeparator() and item.text(): yield item
menu_actions=list(leaves(ed.logo_menu))
assert len(set(menu_actions))==len(menu_actions)  # Workspaces may share their label under Move and Copy.
toolbar=set(a for a in ed.command_bar.actions() if not a.isSeparator())
for item in list(toolbar):
    widget=ed.command_bar.widgetForAction(item)
    if widget.menu(): toolbar.update(leaves(widget.menu()))
assert {a.text() for a in toolbar}.isdisjoint(a.text() for a in menu_actions)
assert all(not a.text().startswith(("剪切","撤销","模糊","旋转","发送到","调整颜色","聚光灯")) for a in menu_actions)
menu_opened=[]
def check_popup():
    popup=app.activePopupWidget()
    assert popup is ed.logo_menu
    inside(popup)
    menu_opened.append(True)
    assert popup.grab().save("build/browser-logo-menu-light.png")
    popup.close()
QTimer.singleShot(100,check_popup)
QTest.mouseClick(host.caption.logo,Qt.LeftButton)
assert menu_opened
def check_settings():
    popup=app.activePopupWidget()
    assert popup is ctl.menu
    inside(popup)
    assert "自定义快捷键…" in [a.text() for a in popup.actions()]
    assert popup.grab().save("build/browser-settings-menu-light.png")
    menu_opened.append(True)
    popup.close()
QTimer.singleShot(100,check_settings)
QTest.mouseClick(host.caption.settings_button,Qt.LeftButton)
assert len(menu_opened)==2
# Exercise the actual caption control in both directions, including its target-mode glyph and tooltip.
toggle=host.caption.theme_button
gear=host.caption.settings_button
assert toggle.size()==gear.size() and toggle.geometry().topRight()+QPoint(1,0)==gear.geometry().topLeft()
for mode,label,glyph in (("dark","切换到明亮模式","sun"),("light","切换到黑暗模式","moon")):
    QTest.mouseClick(toggle,Qt.LeftButton)
    app.processEvents()
    assert QSettings().value("ui/theme")==mode==app.property("fcThemeMode")
    assert toggle.toolTip()==toggle.accessibleName()==label and toggle.icon().cacheKey()==icon(glyph).cacheKey()
    if mode=="dark": assert host.grab().save("build/browser-settings-dark.png")
    # Check layout before display as Qt does for nested menus, then verify Word's actual popup.
    pending=[ctl.menu,ed.logo_menu]+[b.menu() for b in ed.command_bar.findChildren(QToolButton) if b.menu()]
    seen=set()
    while pending:
        popup=pending.pop()
        if popup in seen: continue
        seen.add(popup)
        popup.ensurePolished()
        height=popup.sizeHint().height()
        rows=[popup.actionGeometry(a) for a in popup.actions() if a.isVisible() and not popup.actionGeometry(a).isEmpty()]
        if rows:
            gap=height-1-max(r.bottom() for r in rows)
            assert gap==2,(popup.title(),gap)
            if popup.title():
                assert rows[0].top()>popup._fc_menu_title.geometry().bottom()
        if popup.title()=="Word":
            popup.setScreen(left())
            popup.popup(area.center())
            QTest.qWait(40)
            inside(popup)
            assert popup.height()==height
            assert popup.grab().save("build/word-menu-"+mode+".png")
            popup.close()
        pending.extend(a.menu() for a in popup.actions() if a.menu())
    print(mode,len(seen),"popup menus checked",flush=True)
    del seen,pending,popup
def capture(window,name):
    QTest.qWait(80)
    app.processEvents()
    inside(window)
    image=window.grab().toImage()
    width,height=image.width(),image.height()
    for x,y in ((width//2,0),(width//2,height-1),(0,height//2),(width-1,height//2)):
        assert image.pixelColor(x,y)==QColor("black"),(x,y,image.pixelColor(x,y).name())
    assert image.save("build/"+name+".png")
original=ed.path
delta=1 if ed.files.index(original)<len(ed.files)-1 else -1
ed.navigate(delta)
assert ed.path!=original
ed.navigate(-delta)
assert ed.path==original
capture(host,"browser-light")
pm=icon("open").pixmap(32,32).toImage()
assert all(pm.pixelColor(x,y).alpha()==0 for x,y in [(1,1),(1,15),(15,1),(30,15)])
tools=next(b for b in ed.command_bar.findChildren(QToolButton) if b.menu() and b.menu().title()=="工具")
assert tools.font()==ed.selection_button.font()
moon=icon("moon").pixmap(32,32).toImage()
assert moon.pixelColor(22,20).alpha()==0
assert any(moon.pixelColor(x,y).alpha()>200 for x in range(32) for y in range(32))
assert all(moon.pixelColor(x,y).value()==0 for x in range(32) for y in range(32) if moon.pixelColor(x,y).alpha())
def check_screen_tools():
    popup=app.activePopupWidget()
    assert popup is tools.menu() and popup.actions()==ctl.screen_tools.actions()
    inside(popup)
    assert popup.font()==ed.selection_menu.font()
    assert popup.actionGeometry(popup.actions()[0]).height()==ed.selection_menu.actionGeometry(ed.selection_menu.actions()[0]).height()
    assert popup.grab().save("build/browser-tools-menu-light.png")
    assert [a.text() for a in popup.actions()]==["取色器","像素标尺","放大镜","十字线","聚光灯","从剪贴板贴图","剪辑录像…"]
    popup.close()
QTimer.singleShot(100,check_screen_tools)
QTest.mouseClick(tools,Qt.LeftButton)
from unittest.mock import patch
with patch.object(QFileDialog,"getOpenFileName",return_value=("","")) as choose_video:
    tools.menu().actions()[-1].trigger()
    assert choose_video.call_args.args[1]=="选择录像"
dialog=EditingWindow(ed)
place(dialog)
dialog.resize(1100,720)
dialog.move(area.center()-dialog.rect().center())
dialog.show()
ink=dialog.ink
# Export a selection made on the ink page through its normal window shortcut.
from PySide6.QtGui import QPainterPath
from unittest.mock import patch
region=QPainterPath()
region.addRect(10,10,30,20)
ink.canvas.set_mask(region)
app.processEvents()
export=dialog.editor.save_selection_action
assert export.isEnabled() and export in dialog.editor.palette_extras["输出"]
out=Path(temp.name)/"region.png"
with patch.object(QFileDialog,"getSaveFileName",return_value=(str(out),"PNG (*.png)")):
    dialog.activateWindow()
    ink.canvas.setFocus()
    QTest.qWait(70)
    QTest.keyClick(ink.canvas,Qt.Key_S,Qt.ShiftModifier)
    assert QImage(str(out)).size()==QSize(30,20)
dialog.switch(1)
ink.canvas.set_mask(QPainterPath())
positions=[]
for tool in ("rect","arrow","ellipse"):
    ink.choose(tool)
    app.processEvents()
    for w in (ink.stroke_width,ink.opacity_field,ink.shadow): assert w.isVisible()
    positions.append([w.mapTo(ink.property_view,QPoint()).x() for w in (ink.stroke_width,ink.opacity_field,ink.shadow)])
assert positions[0]==positions[1]==positions[2],positions
def bounds(widget,window):
    return QRect(widget.mapTo(window,QPoint()),widget.size())
def bands(window,widgets):
    for widget in widgets:
        r=bounds(widget,window)
        print(widget.objectName() or type(widget).__name__,r.getRect(),flush=True)
        assert (r.left(),r.right())==(1,window.width()-2),(widget,r,window.width())
bands(host,(host.caption,ed.command_bar,host.tabs[host.index()],ed.statusBar()))
tabs=host.tabs[host.index()]
bar=tabs.tabBar()
plus=tabs.cornerWidget()
tab_rect=bar.tabRect(0).translated(bar.mapTo(host,QPoint()))
plus_rect=bounds(plus,host)
print("tab row",tab_rect.getRect(),"add",plus_rect.getRect(),"tab bar",bounds(bar,host).getRect(),"right",bounds(tabs,host).right(),flush=True)
assert bounds(ink.ok,dialog).left()==bounds(dialog._fc_title.maximize,dialog).left()
assert plus_rect.top()==tab_rect.top() and plus_rect.bottom()==tab_rect.bottom()
assert plus_rect.right()==bounds(tabs,host).right() and plus_rect.width()==plus_rect.height()
assert host.caption.maximize.width()-1==host.caption.maximize.height()
assert dialog._fc_title.maximize.width()-1==dialog._fc_title.maximize.height()
# The divider must go through populated buttons, their group gaps, and the empty part of the toolbar.
bar_image=ed.command_bar.grab().toImage()
assert all(bar_image.pixelColor(x,bar_image.height()-1)==ed.palette().mid().color() for x in range(bar_image.width()))
assert host.caption.logo.size()==host.caption.maximize.size()
assert dialog._fc_title.logo.width()>dialog._fc_title.maximize.width()
def drag_to_edge(window,handle,start,edge):
    dest={"left":QPoint(2,window.height()//2),"right":QPoint(window.width()-3,window.height()//2),
          "bottom":QPoint(window.width()//2,window.height()-3),"top":QPoint(window.width()//2,2)}[edge]
    point=handle.mapToGlobal(start)
    assert area.contains(point) and area.contains(window.mapToGlobal(dest))
    assert window.childAt(window.mapFromGlobal(point)) is handle
    end=handle.mapFromGlobal(window.mapToGlobal(dest))
    QTest.mousePress(handle,Qt.LeftButton,pos=start)
    QTest.mouseMove(handle,end)
    QTest.mouseRelease(handle,Qt.LeftButton,pos=end)
    app.processEvents()
dialog.palette_dock.place("top")
app.processEvents()
for edge in ("left","right","bottom","top"):
    grip=dialog.palette_dock.grip
    drag_to_edge(dialog,grip,grip.rect().center(),edge)
    assert dialog.palette_dock.edge==edge
    app.processEvents()
    bands(dialog,(dialog._fc_title,dialog.palette_dock,ink.footer))
    dock=bounds(dialog.palette_dock,dialog)
    footer_rect=bounds(ink.footer,dialog)
    assert dock.top()==bounds(dialog._fc_title,dialog).bottom()+1
    assert footer_rect.top()==dock.bottom()+1 and footer_rect.bottom()==dialog.height()-2
    # Verify the same eight theme-colored dots are rendered in both orientations.
    grip=dialog.palette_dock.grip
    g=grip.grab().toImage()
    dots=[(x,y) for x in range(g.width()) for y in range(g.height()) if g.pixelColor(x,y)==grip.palette().link().color()]
    assert len(dots)==32,(edge,dots)
    assert (max(x for x,y in dots)-min(x for x,y in dots)+1)==(6 if edge in ("top","bottom") else 14)
    divider=dialog.palette_dock.separator
    assert divider.size()==(QSize(dock.width(),1) if edge in ("top","bottom") else QSize(1,dock.height()))
ink.choose("rounded")
capture(dialog,"editor-light")
# Check actual light-control pixels, excluding user-selected colors and the displayed picture.
from PySide6.QtWidgets import QSlider,QAbstractSpinBox,QComboBox
for w in ink.footer.findChildren(QWidget):
    if w.isVisible() and isinstance(w,(QSlider,QAbstractSpinBox,QComboBox)):
        tile=w.grab().toImage()
        assert all(tile.pixelColor(x,y)!=QColor("white") for x in range(tile.width()) for y in range(tile.height())),type(w)

footer=dialog.findChild(QWidget,"fcProperties")
assert footer.rect().contains(ink.property_view.mapTo(footer,ink.property_view.rect().bottomRight()))
# Sample the four actual sides of the white color button in the light theme.
swatch=ink.extra_strip.controls["outer_color"][1].grab().toImage()
w,h=swatch.width(),swatch.height()
for x,y in ((w//2,0),(w//2,h-1),(0,h//2),(w-1,h//2)):
    assert swatch.pixelColor(x,y).lightness()<200,(x,y,swatch.pixelColor(x,y))


from unittest.mock import patch
for tool in ink.tool_actions:
    with patch.object(QFileDialog,"getOpenFileName",return_value=("icon/logo.png","")):
        ink.tool_actions[tool].trigger()
    app.processEvents()
    assert ink.preset==tool,(ink.preset,tool)
print("All",len(ink.tool_actions),"drawing tools selected successfully.")
dialog.resize(610,650)
inside(dialog)
ink.choose("text")
app.processEvents()
scroll=ink.property_view.horizontalScrollBar()
assert scroll.maximum()>0
scroll.setValue(scroll.maximum())
assert scroll.value()==scroll.maximum() and ink.ok.isVisible()
print("Logo menu leaf commands",len(menu_actions),"and stable width/opacity/shadow positions",positions)
dialog.hide()
host.resize(945,720)
QTest.qWait(100)
inside(host)
extension=ed.command_bar.findChild(QToolButton,"qt_toolbar_ext_button")
assert extension and extension.isVisible()
# A docked Qt toolbar expands into additional rows; the actual buttons retain their submenu.
QTest.mouseClick(extension,Qt.LeftButton)
QTest.qWait(450)
tail=ed.command_bar.widgetForAction(ed.command_bar.actions()[-1])
assert tail.isVisible() and ed.command_bar.rect().contains(tail.geometry()),(tail.geometry(),ed.command_bar.rect())
assert all(w.menu().actions() for a in ed.command_bar.actions()
           if isinstance((w:=ed.command_bar.widgetForAction(a)),QToolButton) and w.menu())
QTest.mouseClick(extension,Qt.LeftButton)
QTest.qWait(400)
for edge,area_flag in host.toolbar_edges.items():
    drag_to_edge(host,ed.command_bar,ed.command_bar.grip_rect().center(),edge)
    assert host.toolBarArea(ed.command_bar)==area_flag,(edge,host.toolBarArea(ed.command_bar),ed.command_bar.grip_rect(),host.headers.height())
    QTest.qWait(90)
    inside(host)
    bar_image=ed.command_bar.grab().toImage()
    bw,bh=bar_image.width(),bar_image.height()
    first=ed.command_bar.findChild(QToolButton,"fcFirstCommand").geometry()
    leading=([(first.left(),y) for y in range(first.top()+1,first.bottom())] if edge in ("top","bottom")
             else [(x,first.top()) for x in range(first.left()+1,first.right())])
    assert all(bar_image.pixelColor(x,y)==ed.palette().mid().color() for x,y in leading),edge
    grip=ed.command_bar.grip_rect()
    dots=[(x,y) for x in range(grip.left(),grip.right()+1) for y in range(grip.top(),grip.bottom()+1)
          if bar_image.pixelColor(x,y)==ed.palette().link().color()]
    assert len(dots)==32,(edge,grip,dots)
    assert (max(x for x,y in dots)-min(x for x,y in dots)+1)==(6 if edge in ("top","bottom") else 14)
    line=([(x,bh-1 if edge=="top" else 0) for x in range(bw)] if edge in ("top","bottom")
          else [(bw-1 if edge=="left" else 0,y) for y in range(bh)])
    assert all(bar_image.pixelColor(x,y)==ed.palette().mid().color() for x,y in line),edge
# Use the normal file-open entry point with the launch position on the verified secondary screen.
with patch("fastcapture.app.application.QCursor.pos",return_value=area.center()):
    fresh=Controller(True)
    file_doc=fresh.open_path(Path("icon/logo.png"))
    QTest.qWait(100)
    inside(fresh.host)
    assert fresh.host.y()==area.top(),(fresh.host.geometry(),area)
    assert fresh.host.isActiveWindow()
    fresh.host.showMinimized()
    fresh.open_path(Path("icon/logo.png"))
    QTest.qWait(100)
    inside(fresh.host)
    assert not fresh.host.isMinimized() and fresh.host.y()==area.top()
    print("Fresh and restored viewer both at work-area top",area.top())
    fresh.host.hide()
host.hide()
QTimer.singleShot(0,app.quit)
app.exec()
