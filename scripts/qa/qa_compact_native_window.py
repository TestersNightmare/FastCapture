"""Capture only the verified left-screen editor client while testing the packaged native surface."""
from pathlib import Path
import os,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from tempfile import TemporaryDirectory
from PySide6.QtCore import QSettings,Qt
from PySide6.QtGui import QColor,QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from unittest.mock import patch
from fastcapture.ui.ui_theme import apply_theme,interface_font
from fastcapture.ui.window_chrome import install
from fastcapture.editor import compact_workbench
from fastcapture.app.application import Controller
from fastcapture.viewer.viewer import EditingWindow
app=QApplication([])
app.setStyle("Fusion");app.setFont(interface_font())
left,=[s for s in app.screens() if s!=app.primaryScreen() and s.geometry().right()<app.primaryScreen().geometry().left()]
for signal in (app.screenRemoved,app.screenAdded,app.primaryScreenChanged,*[s.geometryChanged for s in app.screens()]):
    signal.connect(lambda *_:os._exit(23))
area=left.availableGeometry()
with TemporaryDirectory() as tmp:
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat,QSettings.UserScope,tmp)
    app.setOrganizationName("FastCaptureQA");app.setApplicationName("NativeLayout")
    apply_theme(app,"light");install(app)
    image=QImage(550,285,QImage.Format_ARGB32_Premultiplied);image.fill(QColor("#d1dbdc"))
    w=EditingWindow(app=Controller(True),image=image,screen=left)
    w.resize(985,720);w.move(area.center()-w.rect().center())
    assert area.contains(w.frameGeometry())
    w.show();QTest.qWait(120)
    b=w.workbench
    def capture(name):
        QTest.qWait(300)
        assert area.contains(w.frameGeometry()) and w.screen()==left
        # All controls and the canvas are now Qt children of this verified left-screen window.
        pix=w.grab()
        assert not pix.isNull() and pix.save("build/"+name+".png")
    with patch("fastcapture.editor.compact_workbench.QMessageBox.warning",side_effect=lambda w,t,m:(_ for _ in ()).throw(AssertionError(t+m))):
        try:
            # Exercise the double-digit layer rows at the window width in the reference screenshot.
            marks=[dict(kind="rect",points=[[36+40*i,176-(i%4)*11],[58+40*i,197]],width=1,
                        color="#52757a",fill="#688a90") for i in range(12)]
            marks.append(dict(kind="text",points=[[100,58],[420,133]],color="#365659",width=2,font_size=32,text="FastCapture"))
            w.ink.change(marks)
            b.buttons["polyline"].click()
            capture("photocraft-compact")
            assert not hasattr(w,"layout_button")
            b.dispatch("MagneticLasso","Lasso",b.buttons["Lasso"])
            capture("photocraft-options")
            import time,statistics
            durations=[]
            for _,tools in compact_workbench.SLOTS:
                if tools[0] in compact_workbench.NATIVE_NAMES:
                    for tool in tools:
                        start=time.perf_counter()
                        b.dispatch(tool,tools[0],b.buttons[tools[0]])
                        app.processEvents()
                        durations.append((time.perf_counter()-start)*1000)
                        assert b.craft.tool==tool,tool
            print(f"Tool switches (550x285, 14 layer rows): {len(durations)}, median {statistics.median(durations):.2f} ms, max {max(durations):.2f} ms")
            w.theme_button.click()
            assert app.property("fcThemeMode")=="dark"
            b.buttons["arrow"].click()
            b.apply_preset(1)
            capture("photocraft-compact-dark")
            print("Compact layout, both themes and all source-backed flyout tools passed")
        finally:w.reject()

