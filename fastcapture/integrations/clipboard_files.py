"""Resolve the foreground folder and copy a referenced file without overwriting."""
import ctypes
from ctypes import wintypes
from pathlib import Path
import shutil
import subprocess


def target_directory(hwnd, preferred=None):
    if preferred and Path(preferred).is_dir():
        return preferred
    if not hwnd:
        return None
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    name = ctypes.create_unicode_buffer(256)
    user.GetClassNameW(hwnd, name, len(name))
    if name.value not in ("CabinetWClass", "ExploreWClass", "Progman", "WorkerW"):
        return None
    if name.value in ("Progman", "WorkerW"):
        from PySide6.QtCore import QStandardPaths
        return QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DesktopLocation)
    # Explorer exposes the active folder through its shell automation interface.
    script = (
        "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); "
        "$shell = New-Object -ComObject Shell.Application; "
        f"foreach ($window in $shell.Windows()) {{ if ([long]$window.HWND -eq {int(hwnd)}) "
        "{ try { [Console]::Write($window.Document.Folder.Self.Path) } catch {} ; break } }"
    )
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, timeout=8, creationflags=subprocess.CREATE_NO_WINDOW)
        folder = result.stdout.decode("utf-8", errors="replace").strip()
        return folder if folder and Path(folder).is_dir() else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def copy_unique(source, directory):
    source, directory = Path(source), Path(directory)
    if not source.is_file() or not directory.is_dir():
        raise FileNotFoundError("原文件或目标目录不存在")
    for index in range(100000):
        name = source.name if index == 0 else f"{source.stem} ({index}){source.suffix}"
        destination = directory / name
        try:
            output = destination.open("xb")
        except FileExistsError:
            continue
        try:
            with output, source.open("rb") as original:
                shutil.copyfileobj(original, output, 1024 * 1024)
        except BaseException:
            destination.unlink(missing_ok=True)
            raise
        try:
            shutil.copystat(source, destination)
        except OSError:
            pass
        return destination
    raise FileExistsError("无法创建不重复的文件名")
