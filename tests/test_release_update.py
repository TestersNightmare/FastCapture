"""Keep release downloads silent and gate only a later launch with a fully verified installer."""
import hashlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastcapture.app.release_version import ASSET, REPOSITORY, version_parts
import fastcapture.app.release_update as updates


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.payload = b"test installer bytes"
        self.url = f"https://github.com/{REPOSITORY}/releases/download/v2.0.0/{ASSET}"
        self.asset = {"name": ASSET, "state": "uploaded", "browser_download_url": self.url,
                      "size": len(self.payload), "digest": "sha256:" + hashlib.sha256(self.payload).hexdigest()}
        self.release = {"tag_name": "v2.0.0", "draft": False, "prerelease": False, "assets": [self.asset]}
        current = patch.object(updates, "PARTS", (1,0,0))
        current.start()
        self.addCleanup(current.stop)

    def download(self, url):
        if url == updates.LATEST:
            return io.BytesIO(json.dumps(self.release).encode())
        self.assertEqual(url,self.url)
        return io.BytesIO(self.payload)

    def test_only_stable_newer_official_installer(self):
        self.assertGreater(version_parts("v1.10.0"),version_parts("1.9.9"))
        for key, value in (("draft",True),("prerelease",True),("tag_name","v1.0.0"),("tag_name","0.9.3")):
            self.assertIsNone(updates.release_asset(dict(self.release, **{key:value})))
        for k,v in (("digest",None),("size",-1),("name","FastCapture.exe"),
                    ("browser_download_url","https://example.com/setup.exe")):
            self.assertIsNone(updates.release_asset(dict(self.release, assets=[dict(self.asset, **{k:v})])))

    def test_verified_download_is_staged_until_next_start(self):
        with patch.object(updates,"start_installer") as launch:
            updates.stage_latest(self.folder,self.download)
            launch.assert_not_called()
        tag,path=updates.ready_update(self.folder)
        self.assertEqual(tag,"2.0.0")
        self.assertEqual(path.read_bytes(),self.payload)
        path.write_bytes(b"x"*len(self.payload))
        self.assertIsNone(updates.ready_update(self.folder))
        with patch.object(updates,"PARTS",(2,0,0)):
            self.assertIsNone(updates.ready_update(self.folder))
            self.assertFalse(path.exists())

    def test_incomplete_or_corrupt_asset_never_becomes_ready(self):
        for invalid in (self.payload[:-1], b"x"*len(self.payload), self.payload+b"x"):
            with self.assertRaises(ValueError):
                updates.stage_latest(self.folder,lambda url:self.download(url) if url==updates.LATEST else io.BytesIO(invalid))
            self.assertEqual(list(self.folder.iterdir()),[])

    def test_next_start_install_or_exit_preserves_open_requests(self):
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QMessageBox
        updates.stage_latest(self.folder,self.download)
        settings=QSettings()
        key="updates/openAfterInstall"
        settings.remove(key)
        self.addCleanup(settings.remove,key)
        files=["示例 1.png"]
        with patch.object(updates,"cache_folder",return_value=self.folder), patch.object(updates,"start_installer") as start:
            with patch.object(QMessageBox,"exec",lambda box:box.escapeButton().click()):
                self.assertFalse(updates.startup_gate(files))
                start.assert_not_called()
            def install(box):
                files.append("another.pdf")
                box.defaultButton().click()
            with patch.object(QMessageBox,"exec",install):
                self.assertFalse(updates.startup_gate(files))
                start.assert_called_once()
            with patch.object(updates,"PARTS",(2,0,0)):
                reopened=[]
                self.assertTrue(updates.startup_gate(reopened))
                self.assertEqual(reopened,files)

    def test_check_starts_only_after_browser_is_shown_once(self):
        from PySide6.QtGui import QImage
        from PySide6.QtWidgets import QApplication
        from fastcapture.app.application import Controller
        import sys
        image=QImage(40,30,QImage.Format_RGB32)
        with patch.object(sys,"frozen",True,create=True), patch.object(updates,"start_check") as check:
            controller=Controller(viewer_only=True)
            QApplication.processEvents()
            check.assert_not_called()
            # A shown browser starts background work. Opening another tab cannot start a second download.
            for i in range(2):
                doc=controller.edit(image)
                doc.saved=doc.revision
                QApplication.processEvents()
                self.assertTrue(controller.host.isVisible())
                check.assert_called_once()
            controller.host.close()
            controller.panel.close()
