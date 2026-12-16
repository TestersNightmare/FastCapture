"""Windows handling for the reserved Win+V clipboard shortcut."""
import ctypes as C
from ctypes import wintypes as W
from threading import Event, Thread
from time import monotonic

from PySide6.QtCore import QObject, Signal, QTimer

user = C.WinDLL("user32", use_last_error=True)
kernel = C.WinDLL("kernel32", use_last_error=True)
LRESULT = C.c_ssize_t
HOOKPROC = C.WINFUNCTYPE(LRESULT, C.c_int, W.WPARAM, W.LPARAM)
user.SetWindowsHookExW.argtypes = [C.c_int, HOOKPROC, W.HINSTANCE, W.DWORD]
user.SetWindowsHookExW.restype = W.HANDLE
user.CallNextHookEx.argtypes = [W.HANDLE, C.c_int, W.WPARAM, W.LPARAM]
user.CallNextHookEx.restype = LRESULT
user.UnhookWindowsHookEx.argtypes = [W.HANDLE]
user.GetForegroundWindow.restype = W.HWND
user.GetAsyncKeyState.argtypes = [C.c_int]
user.GetAsyncKeyState.restype = C.c_short
user.SetForegroundWindow.argtypes = [W.HWND]
user.IsWindow.argtypes = [W.HWND]
user.keybd_event.argtypes = [W.BYTE, W.BYTE, W.DWORD, C.c_size_t]
user.PeekMessageW.argtypes = [C.POINTER(W.MSG), W.HWND, W.UINT, W.UINT, W.UINT]
user.GetMessageW.argtypes = [C.POINTER(W.MSG), W.HWND, W.UINT, W.UINT]
user.GetMessageW.restype = W.BOOL
user.TranslateMessage.argtypes = [C.POINTER(W.MSG)]
user.DispatchMessageW.argtypes = [C.POINTER(W.MSG)]
user.DispatchMessageW.restype = LRESULT
user.PostThreadMessageW.argtypes = [W.DWORD, W.UINT, W.WPARAM, W.LPARAM]
kernel.GetModuleHandleW.argtypes = [W.LPCWSTR]
kernel.GetModuleHandleW.restype = W.HMODULE
kernel.GetCurrentThreadId.restype = W.DWORD


class KeyData(C.Structure):
    _fields_ = [("vk",W.DWORD),("scan",W.DWORD),("flags",W.DWORD),
                ("time",W.DWORD),("extra",C.c_size_t)]


def down(key):
    return bool(user.GetAsyncKeyState(key) & 0x8000)


def key_event(key, up=False):
    user.keybd_event(key,0,2 if up else 0,0)


class ClipboardHotkey(QObject):
    activated = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.thread = None
        self.thread_id = 0
        self.ready = Event()
        self.installed = False

    def start(self):
        if self.thread:
            return self.installed
        self.ready.clear()
        self.thread = Thread(target=self._run, name="FastCapture clipboard shortcut", daemon=True)
        self.thread.start()
        self.ready.wait(1)
        return self.installed

    def _run(self):
        self.thread_id = kernel.GetCurrentThreadId()
        swallowed = False

        @HOOKPROC
        def callback(code, message, address):
            nonlocal swallowed
            if code >= 0:
                data = C.cast(address,C.POINTER(KeyData)).contents
                if data.vk == 0x56 and not data.flags & 0x10:
                    if message in (0x100,0x104):
                        win = down(0x5b) or down(0x5c)
                        other = any(down(k) for k in (0x10,0x11,0x12))
                        if swallowed:
                            return 1
                        if win and not other:
                            swallowed = True
                            # Prevent the shell opening Start when Win is released
                            # after V has been consumed. Injected events pass through.
                            key_event(0x11)
                            key_event(0x11,True)
                            self.activated.emit(int(user.GetForegroundWindow() or 0))
                            return 1
                    elif message in (0x101,0x105) and swallowed:
                        swallowed = False
                        return 1
            return user.CallNextHookEx(None,code,message,address)

        # Create the message queue before publishing the thread id to stop().
        msg = W.MSG()
        user.PeekMessageW(C.byref(msg),None,0,0,0)
        hook = user.SetWindowsHookExW(13,callback,kernel.GetModuleHandleW(None),0)
        self.installed = bool(hook)
        self.ready.set()
        if not hook:
            return
        try:
            while user.GetMessageW(C.byref(msg),None,0,0)>0:
                user.TranslateMessage(C.byref(msg))
                user.DispatchMessageW(C.byref(msg))
        finally:
            user.UnhookWindowsHookEx(hook)
            self.installed = False

    def stop(self):
        if self.thread:
            if self.thread.is_alive() and self.thread_id:
                user.PostThreadMessageW(self.thread_id,0x12,0,0)
                self.thread.join(timeout=1)
            self.thread = None
            self.thread_id = 0
            self.installed = False


def paste_after_restore(target, failed):
    """Restore the original window before sending Ctrl+V, once Win is released."""
    deadline = monotonic()+2
    def attempt():
        if not target or not user.IsWindow(target) or monotonic()>deadline:
            failed()
            return
        if any(down(k) for k in (0x5b,0x5c,0x10,0x11,0x12,0x56)):
            QTimer.singleShot(40,attempt)
            return
        if user.GetForegroundWindow() != target:
            user.SetForegroundWindow(target)
            QTimer.singleShot(40,attempt)
            return
        key_event(0x11)
        key_event(0x56)
        key_event(0x56,True)
        key_event(0x11,True)
    QTimer.singleShot(40,attempt)
