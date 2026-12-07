"""Serialize startup and forward Explorer launches to the user's running desktop instance."""
from ctypes import WinDLL, byref, create_unicode_buffer, get_last_error, set_last_error, windll, wintypes
from hashlib import sha256
from time import monotonic, sleep
import json
import os

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket


class InstanceBroker(QObject):
    requested = Signal(list)

    def __init__(self):
        super().__init__()
        session = wintypes.DWORD()
        if not windll.kernel32.ProcessIdToSessionId(os.getpid(),byref(session)):
            raise OSError("无法读取 Windows 会话")
        name=create_unicode_buffer(257)
        length=wintypes.DWORD(len(name))
        if not windll.advapi32.GetUserNameW(name,byref(length)):
            raise OSError("无法读取 Windows 用户名")
        identity = f"{name.value}|{session.value}".casefold()
        self.name = "FastCapture-"+sha256(identity.encode()).hexdigest()[:32]
        self.server = QLocalServer(self)
        # Use the Windows token's default pipe ACL; setting an explicit descriptor can fail
        # under a restricted desktop token even when creation of the local pipe is permitted.
        self.server.newConnection.connect(self.accept)
        self.kernel=WinDLL("kernel32",use_last_error=True)
        self.kernel.CreateMutexW.argtypes=[wintypes.LPVOID,wintypes.BOOL,wintypes.LPCWSTR]
        self.kernel.CreateMutexW.restype=wintypes.HANDLE
        self.kernel.CloseHandle.argtypes=[wintypes.HANDLE]
        self.handle=None

    def start(self,paths):
        # Election precedes creation of any panel, tray icon or global shortcut.
        deadline = monotonic()+7
        while monotonic()<deadline:
            # A Windows mutex disappears on process exit even after a crash or forced update.
            set_last_error(0)
            handle=self.kernel.CreateMutexW(None,False,"Local\\"+self.name)
            if not handle:
                raise OSError(get_last_error(),"无法创建单实例互斥锁")
            if get_last_error()!=183:  # ERROR_ALREADY_EXISTS
                self.handle=handle
                if not self.server.listen(self.name):
                    self.close()
                    raise OSError(self.server.errorString())
                return True
            self.kernel.CloseHandle(handle)
            socket = QLocalSocket()
            socket.connectToServer(self.name)
            if socket.waitForConnected(150):
                # Transfer Explorer's foreground permission to the instance opening this file.
                server_pid=wintypes.ULONG()
                if paths and self.kernel.GetNamedPipeServerProcessId(wintypes.HANDLE(int(socket.socketDescriptor())),byref(server_pid)):
                    windll.user32.AllowSetForegroundWindow(server_pid.value)
                packet=json.dumps(paths,ensure_ascii=False).encode("utf-8")+b"\n"
                socket.write(packet)
                socket.flush()
                if socket.bytesToWrite() and not socket.waitForBytesWritten(2000):
                    raise OSError("无法向已有窗口发送请求")
                if not socket.canReadLine():
                    socket.waitForReadyRead(6000)
                if bytes(socket.readLine())!=b"OK\n":
                    raise OSError("已有窗口未确认打开请求")
                return False
            sleep(.05)
        raise OSError("已有 FastCapture 实例未响应")

    def accept(self):
        while self.server.hasPendingConnections():
            socket=self.server.nextPendingConnection()
            socket.disconnected.connect(socket.deleteLater)
            socket.readyRead.connect(lambda s=socket:self.receive(s))
            self.receive(socket)

    def receive(self,socket):
        if not socket.canReadLine():
            return
        try:
            paths=json.loads(bytes(socket.readLine()))
            if not isinstance(paths,list) or not all(isinstance(path,str) for path in paths):
                raise ValueError
        except (UnicodeError,ValueError):
            socket.disconnectFromServer()
            return
        # Acknowledge before opening files so a modal image error cannot stall the launcher.
        socket.write(b"OK\n")
        socket.flush()
        socket.disconnectFromServer()
        self.requested.emit(paths)

    def close(self):
        self.server.close()
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle=None
