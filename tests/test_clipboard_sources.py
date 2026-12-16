"""Exercise the listener with real MIME payloads and an isolated history database."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from PySide6.QtCore import QMimeData, QObject, QUrl
from PySide6.QtGui import QImage

from fastcapture.editor import edit_clipboard
from fastcapture.integrations import clipboard_history as history
from fastcapture.integrations.clipboard_store import HistoryStore, png_bytes


class ClipboardSourceTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        # Avoid installing a global hotkey or touching the real Windows clipboard.
        self.listener = history.ClipboardHistory.__new__(history.ClipboardHistory)
        QObject.__init__(self.listener)
        self.listener.store = HistoryStore(self.root / "test.sqlite3")
        self.listener.enabled = True
        self.listener.writing = False
        self.listener.last_sequence = 0
        self.listener.clipboard = Mock()
        self.listener.submit = lambda fn, *args, **kwargs: fn(*args)
        self.user = self.enterContext(patch.object(history, "user"))
        self.kernel = self.enterContext(patch.object(history, "kernel"))
        self.enterContext(patch.object(history, "history_allowed", return_value=True))
        self.user.GetClipboardSequenceNumber.return_value = 1
        self.user.GetClipboardOwner.return_value = 123
        self.user.GetWindowThreadProcessId.side_effect = self.window_pid
        self.kernel.QueryFullProcessImageNameW.side_effect = self.process_name
        self.pid = os.getpid() + 1
        self.exe = "Photoshop.exe"
        self.image = QImage(16, 12, QImage.Format_RGB32)
        self.image.fill(0xff336699)
        self.mime = QMimeData()
        self.listener.clipboard.mimeData.return_value = self.mime
        self.listener.clipboard.image.return_value = self.image

    def window_pid(self, hwnd, pid):
        pid._obj.value = self.pid
        return 42

    def process_name(self, handle, flags, buffer, length):
        buffer.value = str(self.root / self.exe)
        return True

    def rows(self, category=-1):
        return self.listener.store.rows("", category)

    def test_fastcapture_copy_token_survives_missing_owner(self):
        clipboard = self.listener.clipboard
        clipboard.setMimeData.side_effect = lambda mime: setattr(clipboard.mimeData, "return_value", mime)
        with patch.object(edit_clipboard, "QApplication") as app:
            app.clipboard.return_value = clipboard
            self.assertTrue(edit_clipboard.write_pixels(self.image))
        self.user.GetClipboardOwner.return_value = None
        self.listener.on_clipboard()
        self.assertFalse(self.rows())
        self.assertEqual(clipboard.mimeData().imageData(), self.image)
        self.user.GetClipboardOwner.assert_not_called()

    def test_own_process_image_without_token(self):
        self.pid = os.getpid()
        self.mime.setImageData(self.image)
        self.listener.on_clipboard()
        self.assertFalse(self.rows())
        self.kernel.OpenProcess.assert_not_called()

    def test_editor_images_are_skipped_before_decoding_or_text_fallback(self):
        self.mime.setImageData(self.image)
        self.mime.setText("image preview")
        self.mime.setData("image/webp", b"RIFF0000WEBP")
        for exe in ("Photoshop.exe", "FASTCAPTURE.EXE", "mspaint.exe", "paintdotnet.exe",
                    "Krita.exe", "gimp-3.0.exe", "AffinityPhoto2.exe"):
            with self.subTest(exe=exe):
                self.exe = exe
                self.user.GetClipboardSequenceNumber.return_value += 1
                self.listener.on_clipboard()
                self.assertFalse(self.rows())
        self.listener.clipboard.image.assert_not_called()
        self.assertEqual(self.kernel.CloseHandle.call_count, 7)
        self.assertFalse(self.listener.store.inline.exists())

    def test_text_from_an_editor_is_still_recorded(self):
        self.mime.setText("plain text")
        self.listener.on_clipboard()
        self.assertEqual(self.rows(0)[0][2], "plain text")
        self.kernel.OpenProcess.assert_not_called()

    def test_chrome_png_takes_priority_over_page_url(self):
        self.exe = "chrome.exe"
        self.mime.setUrls([QUrl("https://example.org/item")])
        self.mime.setData("image/png", png_bytes(self.image))
        self.listener.on_clipboard()
        self.assertEqual(self.rows(1)[0][4:6], (16, 12))
        self.assertFalse(self.rows(0))

    def test_edge_webp_takes_priority_over_bitmap(self):
        self.exe = "msedge.exe"
        self.mime.setImageData(self.image)
        data = b"RIFF0000WEBP"
        self.mime.setData("image/webp", data)
        with patch.object(self.listener.store, "add_webp") as save:
            self.listener.on_clipboard()
            self.assertEqual(save.call_args.args[0], data)
        self.listener.clipboard.image.assert_not_called()

    def test_other_browsers_and_unknown_owners_keep_bitmap(self):
        self.exe = "firefox.exe"
        self.mime.setImageData(self.image)
        self.listener.on_clipboard()
        self.assertEqual(len(self.rows(1)), 1)
        self.user.GetClipboardSequenceNumber.return_value += 1
        self.user.GetClipboardOwner.return_value = None
        self.image.fill(0xff224488)
        self.listener.on_clipboard()
        self.assertEqual(len(self.rows(1)), 2)

    def test_explorer_files_take_priority_over_thumbnail(self):
        self.exe = "explorer.exe"
        image = self.root / "picture.png"
        self.image.save(str(image))
        doc = self.root / "sample.txt"
        doc.write_text("test")
        self.mime.setUrls([QUrl.fromLocalFile(str(p)) for p in (image, doc)])
        self.mime.setImageData(self.image)
        self.listener.on_clipboard()
        self.assertEqual(self.rows(1)[0][1:3], ("image_file", image.name))
        self.assertEqual(self.rows(2)[0][-1], str(doc))
        self.listener.clipboard.image.assert_not_called()

    def test_explicit_shell_save_bypasses_automatic_filter(self):
        self.pid = os.getpid()
        image = self.root / "explicit.png"
        self.image.save(str(image))
        self.mime.setUrls([QUrl.fromLocalFile(str(image))])
        self.listener.on_clipboard()
        self.assertFalse(self.rows())
        self.listener.save_from_shell([image])
        self.assertEqual(self.rows(1)[0][2], image.name)

    def test_changed_sequence_does_not_mix_source_and_payload(self):
        self.exe = "chrome.exe"
        self.mime.setImageData(self.image)
        self.user.GetClipboardSequenceNumber.side_effect = (1, 2)
        with patch.object(history, "QTimer") as timer:
            self.listener.on_clipboard()
            timer.singleShot.assert_called_once()
        self.listener.clipboard.image.assert_not_called()
        self.assertFalse(self.rows())
