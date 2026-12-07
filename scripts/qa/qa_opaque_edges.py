from pathlib import Path
import os,sys,ctypes as C
from ctypes import wintypes as W
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from PySide6.QtCore import Qt,QRect
from PySide6.QtWidgets import QApplication,QWidget,QLabel
from PySide6.QtTest import QTest
from fastcapture.recording.recording_border import Edge, RecordingBorder
from fastcapture.app.application import STYLES
import fastcapture.integrations.windows as windows
app=QApplication([])
app.setStyle("Fusion")
app.setStyleSheet(STYLES)
primary=app.primaryScreen()
left=[s for s in app.screens() if s!=primary and s.geometry().right()<primary.geometry().left()]
assert len(left)==1
s=left[0]
area=windows.screen_bounds(s,windows.monitors())
for sig in (app.screenAdded,app.screenRemoved,app.primaryScreenChanged,s.geometryChanged):
    sig.connect(lambda *_:os._exit(3))
class R(QWidget):
    camera_only=lambda self:False
    def stop_recording(self): pass
    def toggle_pause(self): pass
r=R()
r.duration=QLabel("00:00:00",r)
r.setScreen(s)
r.setGeometry(s.availableGeometry().adjusted(125,125,-125,-125))
r.setStyleSheet("background:#808080")
r.show()
assert area.contains(windows.bounds(int(r.winId())))
r.capture_hwnd=0
r.preselected=None
r.state="paused"
from types import SimpleNamespace
r.scope=SimpleNamespace(checkedButton=lambda:SimpleNamespace(property=lambda _:"screen"))
r.border=RecordingBorder(r)
getdc=windows.api("GetDC",W.HDC,W.HWND)
release=windows.api("ReleaseDC",C.c_int,W.HWND,W.HDC)
getpixel=C.WinDLL("gdi32").GetPixel
getpixel.argtypes=[W.HDC,C.c_int,C.c_int]
getpixel.restype=W.DWORD
for box in (windows.bounds(int(r.winId())).adjusted(25,25,-25,-25), area,area.adjusted(0,0,0,-48)):
    r.capture_box=box
    r.border.set_recording(True)
    assert len(r.border.edges)==4
    for e in r.border.edges.values(): windows.user.SetWindowDisplayAffinity(e.handle,0)
    QTest.qWait(180)
    dc=getdc(None)
    try:
        for key,e in r.border.edges.items():
            b=windows.bounds(int(e.winId()))
            assert area.contains(b)
            horiz=b.width()>b.height()
            sample={getpixel(dc,b.x()+(i if horiz else 0),b.y()+(0 if horiz else i)) for i in range(6,38)}
            im=e.grab().toImage()
            print(key[1],b,e.geometry(),e.rect(),e.physical,im.size(),[hex(c) for c in sample],flush=True)
            assert sample=={0xebf4d4,0x505b19},sample
    finally: release(None,dc)
    r.border.set_recording(False)
    QTest.qWait(30)
print("PASS screen compositor: region, whole screen and work area, all four opaque sides")
