"""Local clipboard history and its Windows clipboard listener."""
import ctypes as C
from ctypes import wintypes as W
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import sqlite3
import time

from PySide6.QtCore import (QObject, QSettings,
                            QStandardPaths, QTimer, Qt, Signal, QMimeData, QUrl)
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from fastcapture.documents.document import READ
from fastcapture.editor.edit_clipboard import COPY_ID
from .clipboard_hotkey import ClipboardHotkey
from .clipboard_store import HistoryStore

user = C.WinDLL("user32", use_last_error=True)
kernel = C.WinDLL("kernel32", use_last_error=True)
user.OpenClipboard.argtypes = [W.HWND]
user.GetClipboardData.argtypes = [W.UINT]
user.GetClipboardData.restype = W.HANDLE
user.RegisterClipboardFormatW.argtypes = [W.LPCWSTR]
user.RegisterClipboardFormatW.restype = W.UINT
kernel.GlobalLock.argtypes = [W.HGLOBAL]
kernel.GlobalLock.restype = C.c_void_p
kernel.GlobalUnlock.argtypes = [W.HGLOBAL]
kernel.GlobalSize.argtypes = [W.HGLOBAL]
kernel.GlobalSize.restype = C.c_size_t
user.GetClipboardSequenceNumber.restype = W.DWORD
user.GetClipboardOwner.restype = W.HWND
user.GetWindowThreadProcessId.argtypes = [W.HWND, C.POINTER(W.DWORD)]
user.GetWindowThreadProcessId.restype = W.DWORD
kernel.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
kernel.OpenProcess.restype = W.HANDLE
kernel.QueryFullProcessImageNameW.argtypes = [W.HANDLE, W.DWORD, W.LPWSTR, C.POINTER(W.DWORD)]
kernel.QueryFullProcessImageNameW.restype = W.BOOL
kernel.CloseHandle.argtypes = [W.HANDLE]
_exclude = user.RegisterClipboardFormatW("ExcludeClipboardContentFromMonitorProcessing")
_include = user.RegisterClipboardFormatW("CanIncludeInClipboardHistory")

# Match executables, never document titles or web page names. Other sources remain eligible.
IMAGE_EDITORS = {
    "fastcapture.exe", "photoshop.exe", "photoshopbeta.exe", "photoshopelementseditor.exe",
    "mspaint.exe", "paintdotnet.exe", "krita.exe", "affinityphoto.exe", "affinityphoto2.exe",
    "clipstudiopaint.exe", "sai.exe", "sai2.exe", "illustrator.exe", "inkscape.exe",
    "coreldrw.exe", "corelpp.exe",
}


def image_editor_owns_clipboard():
    # Focus may already have moved to the destination when the notification arrives.
    owner = user.GetClipboardOwner()
    pid = W.DWORD()
    if not owner or not user.GetWindowThreadProcessId(owner, C.byref(pid)):
        return False
    if pid.value == os.getpid():
        return True
    process = kernel.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not process:
        return False
    try:
        path = C.create_unicode_buffer(32768)
        length = W.DWORD(len(path))
        if not kernel.QueryFullProcessImageNameW(process, 0, path, C.byref(length)):
            return False
        name = Path(path.value).name.casefold()
        return name in IMAGE_EDITORS or bool(re.fullmatch(r"gimp(?:-\d+(?:\.\d+)*)?\.exe", name))
    finally:
        kernel.CloseHandle(process)


def history_allowed():
    # Respect applications that explicitly exclude their data from history.
    if not user.OpenClipboard(None):
        return None
    try:
        if _exclude and user.IsClipboardFormatAvailable(_exclude):
            return False
        if _include and user.IsClipboardFormatAvailable(_include):
            handle = user.GetClipboardData(_include)
            if handle and kernel.GlobalSize(handle) >= 4:
                pointer = kernel.GlobalLock(handle)
                if pointer:
                    try:
                        return bool(C.cast(pointer, C.POINTER(W.DWORD)).contents.value)
                    finally:
                        kernel.GlobalUnlock(handle)
        return True
    finally:
        user.CloseClipboard()


class ClipboardHistory(QObject):
    changed = Signal()
    deleteFinished = Signal(object)
    deleteFailed = Signal()
    rowsReady = Signal(int, object)
    fileResult = Signal(object)
    itemReady = Signal(object)
    imported = Signal(int)
    openRequested = Signal(object)
    error = Signal(str)
    workerError = Signal(str)
    workerImported = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        root = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
        self.store = HistoryStore(Path(root) / "clipboard-history.sqlite3")
        # Keep deletion and reads responsive while large WebP files are being converted.
        self.worker = ThreadPoolExecutor(max_workers=3, thread_name_prefix="clipboard-history")
        self.conversions = ThreadPoolExecutor(max_workers=1, thread_name_prefix="clipboard-import")
        self.cleanup_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="clipboard-cleanup")
        self.clipboard = QApplication.clipboard()
        self.hotkey = ClipboardHotkey(self)
        self.hotkey.activated.connect(self.openRequested, Qt.ConnectionType.QueuedConnection)
        self.enabled = False
        self.closed = False
        self.writing = False
        self.last_sequence = 0
        self.workerError.connect(self.error, Qt.ConnectionType.QueuedConnection)
        self.workerImported.connect(self.imported, Qt.ConnectionType.QueuedConnection)
        self.set_enabled(QSettings().value("clipboardHistory/enabled", True, bool))

    def submit(self, fn, *args, done=None, failed=None, importing=False, cleaning=False):
        if self.closed:
            return
        executor = self.cleanup_worker if cleaning else self.conversions if importing else self.worker
        future = executor.submit(fn, *args)
        def finish(result):
            try:
                value = result.result()
                if done:
                    done(value)
            except Exception as exc:
                if failed:
                    failed()
                self.workerError.emit(str(exc))
        future.add_done_callback(finish)

    def set_enabled(self, enabled):
        if self.closed or self.enabled == enabled:
            return
        self.enabled = enabled
        settings = QSettings()
        settings.setValue("clipboardHistory/enabled", enabled)
        if enabled:
            self.clipboard.dataChanged.connect(self.on_clipboard)
            if not self.hotkey.start():
                self.error.emit("Win+V")
        else:
            self.clipboard.dataChanged.disconnect(self.on_clipboard)
            self.hotkey.stop()

    def on_clipboard(self):
        if not self.enabled or self.writing:
            return
        sequence = user.GetClipboardSequenceNumber()
        if sequence and sequence == self.last_sequence:
            return
        allowed = history_allowed()
        if allowed is None:
            QTimer.singleShot(100, self.on_clipboard)
            return
        self.last_sequence = sequence
        if not allowed:
            return
        mime = self.clipboard.mimeData()
        if mime is None:
            return
        def unchanged():
            if sequence == user.GetClipboardSequenceNumber():
                return True
            QTimer.singleShot(100, self.on_clipboard)
            return False
        # Ignore editor transfers before requesting pixels or falling back to their text preview.
        # The copy token also survives when Windows cannot identify the clipboard owner.
        if mime.hasFormat(COPY_ID):
            return
        urls = mime.hasUrls()
        webp = mime.hasFormat("image/webp")
        png = mime.hasFormat("image/png")
        bitmap = mime.hasImage()
        editor = (urls or webp or png or bitmap) and image_editor_owns_clipboard()
        if not unchanged():
            return
        if urls:
            paths = [url.toLocalFile() for url in mime.urls() if url.isLocalFile()]
            paths = [path for path in paths if Path(path).is_file()]
            if paths:
                # Explorer file copies take precedence over any thumbnail on the clipboard.
                if editor:
                    paths = [path for path in paths if Path(path).suffix.casefold() not in READ]
                if paths and unchanged():
                    self.add_paths(paths)
                return
        if editor and (webp or png or bitmap):
            return
        if webp:
            data = bytes(mime.data("image/webp"))
            if data[:4] == b"RIFF" and data[8:12] == b"WEBP" and unchanged():
                self.submit(self.store.add_webp, data, time.time_ns(),
                            done=lambda _: self.changed.emit(), importing=True)
                return
        if bitmap or png:
            # Browser copies may offer only a PNG payload alongside the page URL.
            image = self.clipboard.image() if bitmap else QImage()
            if image.isNull() and png:
                image = QImage.fromData(mime.data("image/png"), "PNG")
            if not image.isNull():
                if unchanged():
                    self.add("image", image.copy())
                return
        if mime.hasText():
            value = mime.text()
            if value and unchanged():
                self.add("text", value)

    def add(self, kind, value):
        self.submit(self.store.add, kind, value, time.time_ns(), done=lambda _: self.changed.emit(), importing=True)

    def add_paths(self, paths, announce=False):
        created = time.time_ns()
        def store_files():
            count, errors = 0, []
            for index, path in enumerate(paths):
                try:
                    self.store.add_file(path, created + index)
                    count += 1
                except (OSError, ValueError, sqlite3.Error) as exc:
                    errors.append(str(exc))
            return count, errors
        def finished(result):
            count, errors = result
            self.changed.emit()
            if announce and count:
                self.workerImported.emit(count)
            if errors:
                self.workerError.emit("\n".join(errors))
        self.submit(store_files, done=finished, importing=True)

    def mark_clipboard_written(self):
        self.last_sequence = user.GetClipboardSequenceNumber()

    def write_clipboard(self, write):
        self.writing = True
        try:
            write()
            self.mark_clipboard_written()
        finally:
            self.writing = False

    def save_from_shell(self, paths):
        paths = [str(Path(path).resolve()) for path in paths if Path(path).is_file()]
        if not paths:
            self.error.emit("没有可保存的文件")
            return
        # The shell verb also places the selected files on the Windows clipboard.
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(path) for path in paths])
        self.write_clipboard(lambda: self.clipboard.setMimeData(mime))
        self.add_paths(paths, announce=True)

    def request_rows(self, query, category, offset, generation, mode="all"):
        # Capture the selected field with the page request before switching threads.
        self.submit(self.store.rows, query, category, offset, mode,
                    done=lambda rows: self.rowsReady.emit(generation, rows))

    def request_file(self, ident, target, preferred, original=False):
        from .clipboard_files import target_directory, copy_unique
        def copy():
            source = self.store.file_source(ident, original)
            directory = target_directory(target, preferred)
            if directory:
                return "copied", str(copy_unique(source, directory))
            return "choose", source
        self.submit(copy, done=self.fileResult.emit)

    def copy_file(self, source, directory):
        from .clipboard_files import copy_unique
        self.submit(copy_unique, source, directory,
                    done=lambda path: self.fileResult.emit(("copied", str(path))))

    def request_item(self, ident, original=False):
        self.submit(self.store.item, ident, original, done=self.itemReady.emit)

    def delete(self, ident=None):
        def deleted(paths):
            self.changed.emit()
            self.deleteFinished.emit(ident)
            self.submit(self.store.cleanup, paths, cleaning=True)
        self.submit(self.store.delete, ident, True, done=deleted, failed=self.deleteFailed.emit)

    def close(self):
        if self.closed:
            return
        self.closed = True
        if self.enabled:
            self.clipboard.dataChanged.disconnect(self.on_clipboard)
        self.hotkey.stop()
        self.conversions.shutdown(wait=False, cancel_futures=True)
        self.cleanup_worker.shutdown(wait=False)
        self.worker.shutdown(wait=False, cancel_futures=True)
