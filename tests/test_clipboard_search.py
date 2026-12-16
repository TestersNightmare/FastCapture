"""Category filters operate on temporary history, never the system clipboard."""
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fastcapture.integrations.clipboard_search import SYMBOL_NAMES, matching_symbols
from fastcapture.integrations.clipboard_store import HistoryStore


class ClipboardSearchTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = HistoryStore(Path(temp.name) / "history.sqlite3")
        self.created = int(datetime(2026, 12, 16, 0, 15).timestamp()) * 1_000_000_000

    def insert(self, key, kind, name, path=None, width=0, height=0):
        self.store.upsert(key, kind, name, None, width, height, self.created, 0, path, None, False)

    def results(self, query, category, mode="all"):
        return [row[2] for row in self.store.rows(query, category, mode=mode)]

    def test_text_terms_phrase_and_full_content(self):
        self.store.add("text", "Straße\n" + "x" * 530 + " 笔记_10%", self.created)
        self.store.add("text", "笔记_10% Straße", self.created + 1)
        self.assertEqual(len(self.results("STRASSE 笔记_10%", 0)), 2)
        self.assertEqual(self.results("笔记_10% STRASSE", 0, "phrase"), ["笔记_10% Straße"])
        self.assertEqual(self.results("笔记_11%", 0), [])
        self.assertIn("笔记_10%", self.results("笔记_10%", 0)[1])
        self.assertEqual(len(self.results("  ", 0)), 2)

    def test_images_cover_unnamed_png_and_updated_dimensions(self):
        self.insert("raw", "image", None, width=1920, height=1080)
        self.insert("gif", "image_file", "PNG预览.gif", width=640, height=480)
        self.assertEqual(self.results(".PNG", 1, "extension"), [None])
        self.assertEqual(self.results("png", 1, "name"), ["PNG预览.gif"])
        self.assertEqual(self.results("*.gif 640 × 480", 1), ["PNG预览.gif"])
        self.assertEqual(self.results("1920*1080", 1, "size"), [None])
        self.assertEqual(self.results("1080", 1, "size"), [None])
        self.insert("gif", "image_file", "PNG预览.gif", width=300, height=200)
        self.assertEqual(self.results("640x480", 1, "size"), [])
        self.assertEqual(self.results("300X200", 1, "size"), ["PNG预览.gif"])

    def test_file_name_extension_and_folder_are_distinct(self):
        self.insert("one", "file", "汇总.PDF", r"C:\Work Files\年度\汇总.PDF")
        self.insert("two", "file", "年度.pdf.txt", r"D:\归档\年度.pdf.txt")
        self.assertEqual(self.results("年度", 2, "name"), ["年度.pdf.txt"])
        self.assertEqual(self.results("c:/work files/年度", 2, "path"), ["汇总.PDF"])
        self.assertEqual(self.results("年度 *.pdf", 2), ["汇总.PDF"])
        for query in ("pdf", ".PDF", "*.pdf"):
            self.assertEqual(self.results(query, 2, "extension"), ["汇总.PDF"])
        self.assertEqual(self.results("汇总", 0), [])

    def test_local_date_and_filtered_pagination(self):
        self.store.PAGE_SIZE = 2
        for i in range(6):
            self.store.add("text", str(i), self.created - (i % 2) * 3600_000_000_000)
        self.assertEqual(self.results("2026-12-16", 0, "date"), ["4", "2"])
        page = self.store.rows("2026-12-16", 0, 2, "date")
        self.assertEqual([row[2] for row in page], ["0"])
        self.assertEqual(self.results("2026-12-15", 0, "date"), ["5", "3"])

    def test_symbols_by_alias_group_literal_and_unicode(self):
        self.assertEqual(list(matching_symbols("")), list(SYMBOL_NAMES))
        self.assertEqual(list(matching_symbols("打勾", "name")), ["✓", "✔"])
        self.assertIn("→", matching_symbols("右箭头"))
        self.assertIn("→", matching_symbols("arrow", "name"))
        self.assertIn("≈", matching_symbols("数学"))
        self.assertEqual(list(matching_symbols("★")), ["★"])
        self.assertEqual(list(matching_symbols("U+2192")), ["→"])
        self.assertEqual(list(matching_symbols("2714", "unicode")), ["✔"])
