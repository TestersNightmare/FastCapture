"""Windows shell registration, physical desktop coordinates and global shortcuts."""
import ctypes as C
from ctypes import wintypes as W
from fastcapture.paths import RESOURCE_ROOT
from pathlib import Path
import sys
import subprocess
import winreg
from fastcapture.integrations.format_art import FORMAT_ART, thumbnail_class
from functools import lru_cache

from PySide6.QtCore import QAbstractNativeEventFilter, QRect, QPoint
from PySide6.QtGui import QGuiApplication

user = C.WinDLL("user32", use_last_error=True)
dwm = C.WinDLL("dwmapi")

def api(name, restype, *args):
    func = getattr(user, name)
    func.restype, func.argtypes = restype, args
    return func

foreground = api("GetForegroundWindow", W.HWND)
window_at = api("WindowFromPoint", W.HWND, W.POINT)
ancestor = api("GetAncestor", W.HWND, W.HWND, W.UINT)
window_rect = api("GetWindowRect", W.BOOL, W.HWND, C.POINTER(W.RECT))
monitor_at = api("MonitorFromPoint", W.HANDLE, W.POINT, W.DWORD)
dwm.DwmGetWindowAttribute.argtypes = [W.HWND, W.DWORD, C.c_void_p, W.DWORD]
post_message = api("PostMessageW", W.BOOL, W.HWND, W.UINT, W.WPARAM, W.LPARAM)

class Monitor(C.Structure):
    _fields_ = [("size", W.DWORD), ("rect", W.RECT), ("work", W.RECT),
                ("flags", W.DWORD), ("name", W.WCHAR * 32)]

def rect(r):
    return QRect(r.left, r.top, r.right - r.left, r.bottom - r.top)

def monitors():
    found = {}
    callback = C.WINFUNCTYPE(W.BOOL, W.HANDLE, W.HDC, C.POINTER(W.RECT), W.LPARAM)
    @callback
    def visit(handle, dc, bounds, data):
        info = Monitor()
        info.size = C.sizeof(info)
        if user.GetMonitorInfoW(W.HANDLE(handle), C.byref(info)):
            found[info.name.lower()] = rect(info.rect)
        return True
    user.EnumDisplayMonitors(None, None, visit, 0)
    return found

def cursor():
    p = W.POINT()
    user.GetCursorPos(C.byref(p))
    return QPoint(p.x, p.y)

def screen_bounds(screen,displays):
    # Qt may return the EDID product name instead of the Win32 DISPLAY device name.
    origin=screen.geometry().topLeft()
    return displays.get(screen.name().lower()) or next((r for r in displays.values() if r.topLeft()==origin),
                   QRect(origin,screen.size()*screen.devicePixelRatio()))

def bounds(handle):
    r = W.RECT()
    if handle and (dwm.DwmGetWindowAttribute(handle, 9, C.byref(r), C.sizeof(r)) == 0
                   or window_rect(handle, C.byref(r))):
        return rect(r)
    return QRect()

def window_under(p, child=False):
    handle = window_at(W.POINT(p.x(), p.y()))
    return handle if child or not handle else ancestor(handle, 2)

def visible_windows(include_untitled=False):
    result = []
    callback = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    @callback
    def collect(hwnd, data):
        hwnd = W.HWND(hwnd)
        if user.IsWindowVisible(hwnd) and not user.IsIconic(hwnd):
            title = C.create_unicode_buffer(512)
            user.GetWindowTextW(hwnd,title,len(title))
            cloaked=W.DWORD()
            dwm.DwmGetWindowAttribute(hwnd,14,C.byref(cloaked),C.sizeof(cloaked))
            if (title.value or include_untitled) and not cloaked.value and not bounds(hwnd.value).isEmpty():
                result.append((hwnd.value,title.value))
        return True
    user.EnumWindows(collect,0)
    return result

def scroll_down(handle, p, detents=1):
    coords = ((p.y() & 0xffff) << 16) | (p.x() & 0xffff)
    return post_message(handle, 0x020A, (-120 * detents & 0xffff) << 16, coords)

def wheel_input(detents=1):
    """Deliver a real wheel detent when a control ignores posted WM_MOUSEWHEEL messages."""
    class MouseInput(C.Structure):
        _fields_ = [("dx",W.LONG),("dy",W.LONG),("data",W.DWORD),("flags",W.DWORD),
                    ("time",W.DWORD),("extra",C.c_size_t)]
    class Input(C.Structure):
        _fields_ = [("kind",W.DWORD),("mouse",MouseInput)]
    event = Input(0,MouseInput(0,0,(-120 * detents)&0xffffffff,0x0800,0,0))
    return user.SendInput(1,C.byref(event),C.sizeof(event))==1

def client_bounds(handle):
    r,origin = W.RECT(),W.POINT()
    if handle and user.GetClientRect(W.HWND(handle),C.byref(r)) and user.ClientToScreen(W.HWND(handle),C.byref(origin)):
        return QRect(origin.x,origin.y,r.right,r.bottom)
    return QRect()

def scroll_viewport(root, point):
    """Find the wheel recipient and content pane beneath the frozen selection overlay."""
    if not root:
        return None, QRect()
    target = root
    viewport = client_bounds(root)
    child_at = api("ChildWindowFromPointEx", W.HWND, W.HWND, W.POINT, W.UINT)
    to_client = api("ScreenToClient", W.BOOL, W.HWND, C.POINTER(W.POINT))
    while True:
        pos = W.POINT(point.x(), point.y())
        if not to_client(target, C.byref(pos)):
            break
        child = child_at(target, pos, 7)
        if not child or child == target:
            break
        target = child
        pane = client_bounds(child).intersected(viewport)
        # Small controls receive wheel events, but their pixels are not a scrollable page.
        if pane.contains(point) and pane.width() >= 100 and pane.height() >= 100:
            viewport = pane
    return target, viewport

def picker_window(handle):
    name=C.create_unicode_buffer(128)
    user.GetClassNameW(W.HWND(handle),name,len(name))
    return name.value not in ("WorkerW","Progman","tooltips_class32")

class MenuBarInfo(C.Structure):
    _fields_=[("size",W.DWORD),("bar",W.RECT),("menu",W.HANDLE),("window",W.HWND),("flags",W.DWORD)]

def picker_chrome(root,whole,client,margin):
    # Win32 menu geometry does not depend on the application's accessibility provider.
    bands=[]
    info=MenuBarInfo()
    info.size=C.sizeof(info)
    if user.GetMenuBarInfo(W.HWND(root),-3,0,C.byref(info)):
        menu=rect(info.bar)
        if not menu.isEmpty():
            bands.append(menu.adjusted(-margin,-margin,margin,margin))
    if not client.isEmpty() and client.top()>whole.top():
        bands.append(QRect(whole.x(),whole.y(),whole.width(),client.top()-whole.top()+margin))
    elif (user.GetWindowLongW(W.HWND(root),-16) & 0x00c00000)==0x00c00000:
        # Extended-frame windows can expose a caption style while their client begins at row zero.
        height=round(23*margin/7)
        bands.append(QRect(whole.x(),whole.y(),whole.width(),height+margin))
    return bands

def caption_hit(root,point):
    # Custom title bars can live entirely in the client area and expose only WM_NCHITTEST.
    reply=C.c_size_t()
    send=api("SendMessageTimeoutW",W.LPARAM,W.HWND,W.UINT,W.WPARAM,W.LPARAM,W.UINT,W.UINT,C.POINTER(C.c_size_t))
    coords=(point.x()&0xffff)|((point.y()&0xffff)<<16)
    return bool(send(root,0x84,0,coords,2,24,C.byref(reply))) and reply.value in (2,3,5,8,9,20,21)

_report_target=C.CFUNCTYPE(None,C.POINTER(W.RECT),C.c_int)

def accessible_targets(root):
    # Only the worker reads the provider. Hit tests use these frozen physical rectangles.
    targets=[]
    fn=_target_library()
    if fn is not None:
        fn(root,_report_target(lambda r,kind:targets.append((rect(r.contents),kind))))
    targets.sort(key=lambda entry:entry[0].width()*entry[0].height())
    return targets

@lru_cache(maxsize=1)
def _target_library():
    directory=Path(sys._MEIPASS) if hasattr(sys,"_MEIPASS") else RESOURCE_ROOT/"build"
    try:
        fn=C.CDLL(str(directory/"pixels"/"window_target.dll")).collect_targets
    except (AttributeError,OSError):
        return None
    fn.argtypes=[W.HWND,_report_target]
    fn.restype=None
    return fn

def _shell_write(key, name, value):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as opened:
        winreg.SetValueEx(opened, name, 0, winreg.REG_SZ, value)


def _shell_default(key):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as opened:
            return winreg.QueryValueEx(opened, "")[0]
    except FileNotFoundError:
        return None


_SHARED_PROG = r"Software\Classes\FastCapture.Image"
_OPEN_WITH = r"Software\Classes\Applications\FastCapture.exe"
_THUMBNAIL = r"\ShellEx\{E357FCCD-A995-4576-B01F-234630154E96}"


def restore_content_thumbnails():
    # Older builds registered format artwork as content previews on these application-owned ProgIDs.
    # Match both key and provider before removing a binding; leave icon handlers and UserChoice alone.
    bases = [_SHARED_PROG, _OPEN_WITH, *(_SHARED_PROG + "." + name for name in FORMAT_ART)]
    previous = {thumbnail_class(i).casefold() for i in [100, *(resource for resource, _ in FORMAT_ART.values())]}
    changed = False
    for base in bases:
        path = base + _THUMBNAIL
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                provider, _ = winreg.QueryValueEx(key, "")
                if not isinstance(provider, str) or provider.casefold() not in previous:
                    continue
                children, values, _ = winreg.QueryInfoKey(key)
            if children or values > 1:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as key:
                    winreg.DeleteValue(key, "")
            else:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)
            changed = True
        except FileNotFoundError:
            continue
    if changed:
        C.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
    return changed


def _register_shared_art(library, command, bases):
    # A shared ProgID needs a per-file icon handler, even in icon-only Explorer views.
    clsid = thumbnail_class(100)
    server = "Software\\Classes\\CLSID\\" + clsid + r"\InprocServer32"
    _shell_write(server, "", str(library))
    _shell_write(server, "ThreadingModel", "Apartment")
    for base in bases:
        _shell_write(base + r"\shell\open\command", "", command)
        _shell_write(base + r"\ShellEx\IconHandler", "", clsid)
        _shell_write(base + r"\DefaultIcon", "", "%1")


def refresh_viewer_art():
    # Upgrade an existing association owned by this installed executable on launch.
    # Other installations and Windows default-app choices belong to the user.
    if not getattr(sys, "frozen", False):
        return
    exe = Path(sys.executable).resolve()
    library = RESOURCE_ROOT / "pixels" / "format_thumbnails.dll"
    clsid = thumbnail_class(100)
    command = subprocess.list2cmdline([str(exe)]) + ' "%1"'
    try:
        restore_content_thumbnails()
        owned = []
        for base in (_SHARED_PROG, _OPEN_WITH):
            existing = _shell_default(base + r"\shell\open\command")
            if existing and existing.casefold() in (command.casefold(), f'"{exe}" "%1"'.casefold()):
                owned.append(base)
        if not owned or not library.is_file():
            return
        server = "Software\\Classes\\CLSID\\" + clsid + r"\InprocServer32"
        if (_shell_default(server) == str(library) and
                all(_shell_default(base + r"\DefaultIcon") == "%1" and
                    _shell_default(base + r"\ShellEx\IconHandler") == clsid for base in owned)):
            return
        _register_shared_art(library, command, owned)
        C.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
    except OSError as error:
        # A restricted desktop can still open pictures; explicit registration reports errors in the UI.
        C.windll.kernel32.OutputDebugStringW(f"FastCapture: {error}")


def launcher_arguments():
    exe = Path(sys.executable).resolve()
    frozen = getattr(sys, "frozen", False)
    launcher = exe if frozen else exe.with_name("pythonw.exe")
    return [str(launcher)] if frozen else [str(launcher), str((RESOURCE_ROOT / "main.py"))]


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
PANEL_STARTUP = "FastCapture"

def panel_startup_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,RUN_KEY) as key:
            value,_ = winreg.QueryValueEx(key,PANEL_STARTUP)
        return value==subprocess.list2cmdline(launcher_arguments())
    except FileNotFoundError:
        return False

def set_panel_startup(enabled):
    # The no-file launch starts the panel and forwards to an existing instance at logon.
    if enabled:
        _shell_write(RUN_KEY,PANEL_STARTUP,subprocess.list2cmdline(launcher_arguments()))
    else:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,RUN_KEY,0,winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key,PANEL_STARTUP)
        except FileNotFoundError:
            pass

def register_viewer(extensions):
    frozen = getattr(sys, "frozen", False)
    command = subprocess.list2cmdline(launcher_arguments()) + ' "%1"'
    caps = r"Software\FastCapture\Capabilities"
    prog = "FastCapture.Image"
    base = "Software\\Classes\\" + prog
    _shell_write(base, "", "FastCapture 图片")
    _shell_write(caps, "ApplicationName", "FastCapture")
    _shell_write(caps, "ApplicationDescription", "截图、图片浏览与标注")
    # Set file-type icons while letting Explorer generate thumbnails from the image content.
    # Keep the former ProgID usable for existing associations and unillustrated formats.
    root = RESOURCE_ROOT
    library = (root / ("pixels" if frozen else "build/pixels") / "format_thumbnails.dll")
    restore_content_thumbnails()
    _register_shared_art(library, command, [base, _OPEN_WITH] if frozen else [base])
    format_progs = {}
    for name, (resource, suffixes) in FORMAT_ART.items():
        if not set(suffixes).intersection(extensions):
            continue
        format_prog = prog + "." + name
        format_base = "Software\\Classes\\" + format_prog
        _shell_write(format_base, "", f"FastCapture {name.upper()} 图片")
        _shell_write(format_base + r"\shell\open\command", "", command)
        _shell_write(format_base + r"\DefaultIcon", "", f'"{library}",-{resource}')
        format_progs.update(dict.fromkeys(suffixes, format_prog))
    for ext in extensions:
        active_prog = format_progs.get(ext, prog)
        _shell_write(caps + r"\FileAssociations", ext, active_prog)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Software\\Classes\\" + ext + r"\OpenWithProgids") as k:
            winreg.SetValueEx(k, active_prog, 0, winreg.REG_NONE, b"")
    _shell_write(r"Software\RegisteredApplications", "FastCapture", caps)
    C.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)

def native_shortcut(value):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeySequence
    seq=QKeySequence(value)
    if seq.count()!=1:
        raise ValueError("全局快捷键需要一个组合键")
    chord=seq[0]
    key=chord.key()
    mods=chord.keyboardModifiers()
    flags=0x4000
    for qt,win in [(Qt.KeyboardModifier.AltModifier,1),(Qt.KeyboardModifier.ControlModifier,2),
                   (Qt.KeyboardModifier.ShiftModifier,4),(Qt.KeyboardModifier.MetaModifier,8)]:
        if mods & qt: flags|=win
    if Qt.Key.Key_F1<=key<=Qt.Key.Key_F24:
        vk=0x70+int(key)-int(Qt.Key.Key_F1)
    elif int(key) in range(48,58) or int(key) in range(65,91):
        vk=int(key)
    else:
        keys={Qt.Key.Key_Print:0x2c,Qt.Key.Key_Pause:0x13,Qt.Key.Key_Insert:0x2d,Qt.Key.Key_Delete:0x2e,
              Qt.Key.Key_Home:0x24,Qt.Key.Key_End:0x23,Qt.Key.Key_PageUp:0x21,Qt.Key.Key_PageDown:0x22,
              Qt.Key.Key_Space:0x20,Qt.Key.Key_Left:0x25,Qt.Key.Key_Up:0x26,Qt.Key.Key_Right:0x27,Qt.Key.Key_Down:0x28}
        vk=keys.get(key)
        if vk is None and 32<=int(key)<=126:
            mapped=user.VkKeyScanW(ord(chr(int(key))))
            if mapped!=-1 and mapped & 0xffff!=0xffff:
                vk=mapped&255
                if mapped & 0x100: flags|=4
        if vk is None: raise ValueError(f"Windows 全局快捷键不支持 {value}")
    if flags==0x4000 and not (0x70<=vk<=0x87 or vk in (0x2c,0x13)):
        raise ValueError("全局字母、数字及导航键请搭配 Ctrl、Alt、Shift 或 Win")
    return flags,vk

class Hotkeys(QAbstractNativeEventFilter):
    def __init__(self, actions):
        super().__init__()
        self.callbacks = {}
        self.unavailable = []
        for i, (key, label, callback) in enumerate(actions, 0x4f00):
            # Register the configured modifier/key pair on the Qt GUI thread.
            if user.RegisterHotKey(None,i,*native_shortcut(key)):
                self.callbacks[i] = callback
            else:
                self.unavailable.append(label)
        QGuiApplication.instance().installNativeEventFilter(self)

    def nativeEventFilter(self, kind, message):
        if bytes(kind) == b"windows_generic_MSG" or bytes(kind) == b"windows_dispatcher_MSG":
            msg = W.MSG.from_address(int(message))
            if msg.message == 0x0312 and msg.wParam in self.callbacks:
                from PySide6.QtCore import QTimer
                QTimer.singleShot(0, self.callbacks[msg.wParam])
                return True, 0
        return False, 0

    def close(self):
        for i in self.callbacks:
            user.UnregisterHotKey(None, i)
        QGuiApplication.instance().removeNativeEventFilter(self)
        self.callbacks.clear()

