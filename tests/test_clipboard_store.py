"""File-level clipboard tests. These tests do not open application windows."""
from pathlib import Path
from contextlib import closing
from tempfile import TemporaryDirectory
import sqlite3
import unittest

from PySide6.QtGui import QColor, QImage
from PIL import Image

from fastcapture.integrations.animated_webp import convert_gif
from fastcapture.integrations.clipboard_files import copy_unique
from fastcapture.integrations.clipboard_store import HistoryStore


class ClipboardStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = HistoryStore(self.root / "history.sqlite3")

    def tearDown(self):
        self.temp.cleanup()

    def test_file_reference_and_unique_copy(self):
        source = self.root / "source.txt"
        source.write_text("hello", encoding="utf-8")
        self.store.add_file(source, 1)
        row = self.store.rows("", 2)[0]
        self.assertEqual(self.store.file_source(row[0]), str(source))
        destination = self.root / "destination"
        destination.mkdir()
        first = copy_unique(source, destination)
        second = copy_unique(source, destination)
        self.assertNotEqual(first, second)
        self.store.delete(row[0])
        self.assertTrue(source.exists())
        self.assertEqual(second.read_text(encoding="utf-8"), "hello")
        self.assertFalse(self.store.assets.exists())

    def test_popular_ten_then_recent(self):
        image = QImage(8, 8, QImage.Format.Format_RGB32)
        for index in range(15):
            image.fill(QColor(index * 12, 10, 30))
            self.store.add("image", image, index + 1)
        rows = self.store.rows("", 1)
        with self.store.connect() as db:
            for row in rows[5:15]:
                db.execute("UPDATE entries SET clicks=? WHERE id=?", (row[0], row[0]))
        ordered = self.store.rows("", 1)
        self.assertEqual([r[0] for r in ordered[:10]], list(range(10, 0, -1)))
        self.assertEqual([r[0] for r in ordered[10:]], list(range(15, 10, -1)))
        self.store.delete()
        self.assertEqual(self.store.rows("", 1), [])

    def test_image_click_is_persisted(self):
        image = QImage(12, 12, QImage.Format.Format_RGB32)
        image.fill(QColor("green"))
        self.store.add("image", image, 1)
        ident = self.store.rows("", 1)[0][0]
        self.assertFalse(self.store.item(ident)[2].isNull())
        self.assertEqual(self.store.rows("", 1)[0][8], 1)
        self.store.delete(ident)
        self.assertFalse(list(self.store.inline.rglob("*.png")))

    def test_animated_webp_converts_and_keeps_original(self):
        source = self.root / "animation.webp"
        frames = [Image.new("RGBA", (24, 24), color) for color in ("red", "blue")]
        frames[0].save(source, save_all=True, append_images=frames[1:],
                       duration=[100, 200], loop=0, lossless=True)
        destination = self.root / "animation.gif"
        self.assertTrue(convert_gif(source, destination))
        with Image.open(destination) as gif:
            self.assertEqual(gif.n_frames, 2)
            self.assertEqual(gif.info["loop"], 0)
            self.assertEqual(gif.info["duration"], 100)
            gif.seek(1)
            self.assertEqual(gif.info["duration"], 200)
        self.store.add_file(source, 1)
        row = self.store.rows("", 1)[0]
        gif_path = Path(self.store.item(row[0])[2])
        self.assertEqual(gif_path.suffix, ".gif")
        self.assertTrue(gif_path.is_file())
        self.store.delete(row[0])
        self.assertTrue(source.exists())
        self.assertFalse(list(self.store.converted.rglob("*.gif")))

    def test_inline_animation_keeps_only_gif(self):
        from io import BytesIO
        output = BytesIO()
        frames = [Image.new("RGBA", (16, 16), color) for color in ("red", "blue")]
        frames[0].save(output, format="WEBP", save_all=True, append_images=frames[1:],
                       duration=[100, 100], loop=0, lossless=True)
        self.store.add_webp(output.getvalue(), 1)
        self.store.add_webp(output.getvalue(), 2)
        row = self.store.rows("", 1)[0]
        self.assertEqual(Path(self.store.item(row[0])[2]).suffix, ".gif")
        self.assertFalse(list(self.store.inline.rglob("*.webp")))
        self.assertEqual(len(list(self.store.converted.rglob("*.gif"))), 1)

    def test_static_webp_is_not_converted(self):
        source = self.root / "still.webp"
        Image.new("RGBA", (20, 20), (10, 80, 200, 255)).save(source, lossless=True)
        destination = self.root / "still.gif"
        self.assertFalse(convert_gif(source, destination))
        self.assertFalse(destination.exists())
        self.assertTrue(source.exists())

    def test_bulk_clear_commits_before_file_cleanup(self):
        owned = self.store.inline / "owned.png"
        owned.parent.mkdir(parents=True)
        owned.write_bytes(b"image")
        external = self.root / "external.txt"
        external.write_text("keep", encoding="utf-8")
        with self.store.connect() as db:
            db.executemany("""INSERT INTO entries
                (digest,kind,text,width,height,created,size,source_path,owned)
                VALUES (?, 'file', '', 0, 0, ?, 0, ?, ?)""",
                ((str(i), i, str(owned if i % 2 else external), i % 2) for i in range(5000)))
        cleanup = self.store.delete(None, True)
        self.assertEqual(self.store.rows("", 2), [])
        self.assertTrue(owned.exists())
        self.store.cleanup(cleanup)
        self.assertFalse(owned.exists())
        self.assertTrue(external.exists())

    def test_migrate_legacy_asset(self):
        assets = self.store.assets
        assets.mkdir()
        (assets / "old.txt").write_text("old", encoding="utf-8")
        with closing(sqlite3.connect(self.store.path)) as db, db:
            db.execute("""CREATE TABLE entries (id INTEGER PRIMARY KEY, digest TEXT UNIQUE,
                kind TEXT, text TEXT, image BLOB, thumb BLOB, width INTEGER, height INTEGER,
                created INTEGER, size INTEGER, asset TEXT, gif_asset TEXT, gif_reason TEXT)""")
            db.execute("INSERT INTO entries VALUES (1,'a','file','old.txt',NULL,NULL,0,0,1,3,'old.txt',NULL,NULL)")
        self.assertEqual(self.store.file_source(1), str(assets / "old.txt"))
        self.store.delete(1)
        self.assertFalse((assets / "old.txt").exists())

    def test_existing_conversion_removes_only_owned_webp(self):
        with self.store.connect():
            pass
        # Use a fresh store to exercise startup migration on existing rows.
        original = self.store.inline / "old.webp"
        original.parent.mkdir(parents=True, exist_ok=True)
        original.write_bytes(b"old")
        gif = self.store.converted / "old.gif"
        gif.parent.mkdir(parents=True, exist_ok=True)
        gif.write_bytes(b"gif")
        self.store.upsert("old", "image_file", "old.webp", None, 1, 1, 1, 3,
                          original, gif, True)
        external = self.root / "external.webp"
        external.write_bytes(b"external")
        self.store.upsert("external", "image_file", "external.webp", None, 1, 1, 2, 8,
                          external, gif, False)
        reopened = HistoryStore(self.store.path)
        reopened.rows("", 1)
        self.assertFalse(original.exists())
        self.assertTrue(external.exists())
        self.assertTrue(gif.exists())


if __name__ == "__main__":
    unittest.main()
