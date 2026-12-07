"""Exercise title and tab geometry on the verified left display under different Qt scale factors."""
from pathlib import Path
from unittest.mock import patch
base=Path(__file__).with_name("qa_custom_frame.py")
exec(compile(base.read_text(encoding="utf8").split("host.resize(1130,720)")[0],str(base),"exec"))
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QTabBar
from fastcapture.ui.ui_theme import apply_theme
from fastcapture.ui.window_chrome import TitleLogo
host.resize(min(940,area.width()-80),min(600,area.height()-80))
host.move(area.center()-host.rect().center())
with patch("fastcapture.app.application.QCursor.pos",return_value=area.center()):
    ed=ctl.edit(im,path=None)
    ctl.edit(im.copy(),path=None)
QTest.qWait(80)
inside(host)
tabs=host.tabs[0]
plus=tabs.cornerWidget()
def aligned():
    QTest.qWait(60)
    inside(host)
    row=tabs.tabBar()
    r=row.tabRect(0).translated(row.pos())
    assert (r.top(),r.bottom(),tabs.width()-1)==(plus.y(),plus.geometry().bottom(),plus.geometry().right()),(r,plus.geometry())
    assert plus.width()==plus.height()
    for b in host.caption.findChildren(QToolButton):
        if b.accessibleName() in ("最小化","最大化","关闭","还原"):
            assert b.width()-1==b.height()
for mode in ("dark","light"):
    apply_theme(app,mode)
    for font_size in (13,17):
        font=QFont(app.font())
        font.setPixelSize(font_size)
        app.setFont(font)
        aligned()
    logo=host.caption.logo.findChild(TitleLogo)
    tile=logo.grab().toImage()
    scale=tile.devicePixelRatio()
    assert host.caption.height()==29 and logo.width()==logo.height()==28
    panel=tile.pixelColor(tile.width()//2,int(logo.height()*.9*scale))
    ink=logo.palette().link().color()
    channel=max(("red","green","blue"),key=lambda c:abs(getattr(panel,c)()-getattr(ink,c)()))
    bg=getattr(panel,channel)()
    delta=getattr(ink,channel)()-bg
    # Integrate anti-aliased coverage across a horizontal stroke at its unoccluded midpoint.
    x=tile.width()//2
    mass=sum((getattr(tile.pixelColor(x,y),channel)()-bg)/delta for y in range(int((logo.height()-2)*scale),tile.height()))
    assert .9 < mass < 1.1,(mode,scale,mass)
    close=tabs.tabBar().tabButton(0,QTabBar.RightSide)
    assert close.icon().cacheKey()==host.caption.findChild(QToolButton,"fcClose").icon().cacheKey()
    assert tabs.tabBar().tabRect(0).height()==max(23,tabs.tabBar().fontMetrics().height()+2)
    if scale==1:
        frame=host.grab().toImage()
        bottom=tabs.tabBar().mapTo(host,QPoint(0,tabs.tabBar().height()-1)).y()
        top=tabs.currentWidget().statusBar().mapTo(host,QPoint()).y()
        mid=ed.palette().mid().color()
        for y in (bottom,top):
            for x in (12,host.width()//2,host.width()-8):
                assert frame.pixelColor(x,y)==mid,(mode,x,y,frame.pixelColor(x,y).name(),mid.name())
            assert frame.pixelColor(host.width()//2,y-1)!=mid
            assert frame.pixelColor(host.width()//2,y+1)!=mid
host.resize(min(640,area.width()-80),host.height())
aligned()
with patch.object(ctl,"capture_from_editor") as capture:
    inside(host)
    assert area.contains(plus.mapToGlobal(plus.rect().center()))
    QTest.mouseClick(plus,Qt.LeftButton)
    capture.assert_called_once_with("region")
host.switch(1)
QTest.qWait(50)
empty_plus=host.tabs[1].cornerWidget()
assert empty_plus.isVisible() and empty_plus.height()>0,empty_plus.geometry()
host.switch(0)
aligned()
bar=tabs.tabBar()
doc=tabs.widget(0)
remaining=tabs.widget(1)
close=bar.tabButton(0,QTabBar.RightSide)
bar.moveTab(0,1)
tabs.setCurrentIndex(0)
assert bar.tabButton(1,QTabBar.RightSide) is close
with patch.object(doc,"confirm_leave",return_value=False) as cancel:
    QTest.mouseClick(close,Qt.LeftButton)
    cancel.assert_called_once_with()
    assert tabs.count()==2 and tabs.currentWidget() is remaining
doc.saved=doc.revision
QTest.mouseClick(close,Qt.LeftButton)
QTest.qWait(60)
assert tabs.count()==1 and tabs.currentWidget() is remaining
print("Verified font changes, tabs, both themes, square caption faces and logo stroke at scale",scale,flush=True)
host.hide()
from PySide6.QtCore import QTimer
QTimer.singleShot(0,app.quit)
app.exec()
