"""Stage a verified public release after the browser opens. Installation happens on a later launch."""
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import NamedTemporaryFile
from threading import Thread
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from fastcapture.app.release_version import ASSET, PARTS, REPOSITORY, VERSION, version_parts

LATEST = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
LIMIT = 1024 * 1024 * 1024
ALLOWED_HOSTS = {"api.github.com", "github.com", "release-assets.githubusercontent.com",
                 "objects.githubusercontent.com", "github-releases.githubusercontent.com"}


class ReleaseRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if target.scheme != "https" or target.hostname not in ALLOWED_HOSTS or target.username or target.port not in (None, 443):
            raise ValueError("Unexpected release redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    request = Request(url, headers={"User-Agent": f"FastCapture/{VERSION}",
                                    "Accept": "application/vnd.github+json" if url == LATEST else "application/octet-stream"})
    return build_opener(ReleaseRedirect()).open(request, timeout=12)


def valid_asset(data):
    if not isinstance(data, dict):
        return False
    return (isinstance(data.get("sha256"), str) and re.fullmatch("[a-f0-9]{64}", data["sha256"])
            and type(data.get("size")) is int and 0 < data["size"] <= LIMIT)


def release_asset(release):
    if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
        return None
    tag = release.get("tag_name")
    if version_parts(tag) <= PARTS:
        return None
    url = f"https://github.com/{REPOSITORY}/releases/download/{tag}/{ASSET}"
    for entry in release.get("assets", []):
        if entry.get("name") == ASSET and entry.get("state") == "uploaded" and entry.get("browser_download_url") == url:
            digest = entry.get("digest") or ""
            data = {"version": tag, "size": entry.get("size"), "sha256": digest.removeprefix("sha256:")}
            if digest.startswith("sha256:") and valid_asset(data):
                return url, data
    return None


def asset_path(folder, data):
    return folder / ("setup-" + data["sha256"] + ".exe")


def verified(path, data):
    if path.stat().st_size != data["size"]:
        return False
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest() == data["sha256"]


def stage_latest(folder, download=fetch):
    with download(LATEST) as response:
        raw = response.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("Release metadata too large")
    asset = release_asset(json.loads(raw))
    if not asset:
        return
    url, data = asset
    folder.mkdir(parents=True, exist_ok=True)
    # The broker permits one staging writer. Only a complete verified EXE can acquire a ready marker.
    for partial in folder.glob("download-*.part"):
        partial.unlink(missing_ok=True)
    with NamedTemporaryFile(dir=folder, prefix="download-", suffix=".part", delete=False) as temp:
        partial = Path(temp.name)
    try:
        digest = hashlib.sha256()
        count = 0
        with partial.open("wb") as target, download(url) as stream:
            while block := stream.read(1024 * 1024):
                count += len(block)
                if count > data["size"]:
                    raise ValueError("Release download exceeded advertised size")
                digest.update(block)
                target.write(block)
        if count != data["size"] or digest.hexdigest() != data["sha256"]:
            raise ValueError("Incomplete or incorrect release download")
        os.replace(partial, asset_path(folder, data))
        partial.write_text(json.dumps(data), encoding="utf8")
        os.replace(partial, folder / "ready.json")
    finally:
        partial.unlink(missing_ok=True)


def ready_update(folder):
    marker = folder / "ready.json"
    try:
        data = json.loads(marker.read_text("utf8"))
        if not valid_asset(data):
            return None
        path = asset_path(folder, data)
        if version_parts(data["version"]) <= PARTS:
            # An installer can still have its EXE open when it relaunches us. Retry cleanup on next launch.
            path.unlink(missing_ok=True)
            marker.unlink(missing_ok=True)
        elif verified(path, data):
            return data["version"].removeprefix("v"), path
    except (OSError, KeyError, ValueError):
        pass
    return None


def cache_folder():
    from PySide6.QtCore import QStandardPaths
    installation = hashlib.sha256(os.path.normcase(sys.executable).encode("utf8")).hexdigest()[:16]
    return Path(QStandardPaths.writableLocation(QStandardPaths.CacheLocation)) / "updates" / installation


def start_check():
    folder = cache_folder()
    def worker():
        try:
            stage_latest(folder)
        except Exception as exc:
            # Offline use, rate limiting and interrupted downloads never interrupt a working browser.
            logging.getLogger(__name__).info("Release check deferred: %s", exc)
    Thread(target=worker, name="FastCapture release check", daemon=True).start()


def start_installer(path):
    folder = Path(sys.executable).resolve().parent
    args = [str(path), "/SILENT", "/NORESTART", "/FCUPDATE=1", f"/FCPID={os.getpid()}", f"/DIR={folder}"]
    if not (folder / "unins000.dat").is_file():
        args.append("/FCPORTABLE=1")
    subprocess.Popen(args, cwd=path.parent, close_fds=True)


def startup_gate(files):
    """True allows startup. A staged mandatory update offers install or exit before any document is opened."""
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QMessageBox
    from fastcapture.ui.i18n import tr
    settings = QSettings()
    saved = settings.value("updates/openAfterInstall", [], type=list)
    pending = ready_update(cache_folder())
    if not pending:
        files[:] = list(dict.fromkeys([*saved, *files]))
        settings.remove("updates/openAfterInstall")
        return True
    version, installer = pending
    box = QMessageBox()
    box.setWindowTitle(tr("软件更新"))
    box.setText(tr("新版 {version} 已下载，安装后可继续使用。").format(version=version))
    install = box.addButton(tr("立即更新"), QMessageBox.AcceptRole)
    leave = box.addButton(tr("退出"), QMessageBox.RejectRole)
    box.setDefaultButton(install)
    box.setEscapeButton(leave)
    box.exec()
    if box.clickedButton() is install:
        try:
            # Include files forwarded by another Explorer launch while the update prompt was open.
            settings.setValue("updates/openAfterInstall", list(dict.fromkeys([*saved, *files])))
            settings.sync()
            start_installer(installer)
        except OSError as exc:
            QMessageBox.warning(None, tr("更新失败"), str(exc))
    return False
