"""Regression checks for scrolling an article beside a fixed sidebar."""
import random
import unittest
from unittest.mock import Mock, patch

from PySide6.QtCore import QPoint
from PySide6.QtGui import QColor, QImage, QPainter
from fastcapture.capture import capture
from fastcapture.capture.capture import (_scroll_panel, _scroll_unchanged, _strip_alignment,
                                         scroll_alignment, scroll_content_alignment)


def page_frame(offset):
    image = QImage(400, 220, QImage.Format.Format_RGB32)
    image.fill(QColor(235, 238, 242))
    rng = random.Random(41)
    with QPainter(image) as painter:
        painter.fillRect(40, 25, 240, 195, QColor("white"))
        for document_y in range(offset, offset+195):
            y = 25+document_y-offset
            if document_y % 7 < 3:
                line = random.Random(document_y//7)
                painter.fillRect(48, y, line.randint(35, 215), 1, QColor(35, 35, 35))
        for y in range(25, 220):
            painter.fillRect(295, y, 75, 1, QColor(rng.randrange(60, 220), 110, 150))
        painter.fillRect(0, 0, 400, 25, QColor(220, 220, 220))
    return image


class ScrollColumnTests(unittest.TestCase):
    def article(self, offset):
        # Simulate a browser header, a fixed sidebar, and a narrow repaint
        # through the article that breaks every exact full-width scanline.
        page = page_frame(offset)
        with QPainter(page) as painter:
            painter.fillRect(40, 25, 240, 195, QColor("white"))
            for y in range(25, page.height()):
                if (offset + y) % 16 >= 7:
                    continue
                line = random.Random(offset + y)
                for x in range(52, 260, 16):
                    painter.fillRect(x, y, line.randint(1, 12), 1, QColor("#363636"))
            painter.fillRect(185, 25, 4, 195, QColor(60 + offset % 130, 80, 70))
        return page

    def test_repainted_strip_does_not_break_article_match(self):
        before, after = self.article(0), self.article(69)
        self.assertIsNone(scroll_alignment(before, after))
        before_column = before.copy(40, 0, 240, 220)
        after_column = after.copy(40, 0, 240, 220)
        self.assertIsNone(scroll_alignment(before_column, after_column))
        left, width, (shift, cut, _) = scroll_content_alignment(before, after, 140)
        self.assertEqual((left, width, shift), (40, 240, 69))
        self.assertTrue(25 <= cut < before.height() - shift)
        self.assertIsNone(_strip_alignment(before, before))
        self.assertIsNone(_strip_alignment(after, before))

    def test_two_repainting_badges_at_bottom(self):
        bottom = self.article(73)
        redraw = bottom.copy()
        with QPainter(redraw) as p:
            p.fillRect(50, 40, 22, 10, QColor("blue"))
            p.fillRect(240, 170, 22, 10, QColor("red"))
        self.assertTrue(_scroll_unchanged(bottom, redraw))
        self.assertFalse(_scroll_unchanged(bottom, self.article(75)))

    def test_no_overlap_retries_then_keeps_only_verified_frames(self):
        first = self.article(0)
        unrelated = first.copy()
        unrelated.fill(QColor("red"))
        with patch.object(capture.windows, "bounds", return_value=first.rect()), \
                patch.object(capture.windows.user, "GetAsyncKeyState", return_value=0), \
                patch.object(capture.windows, "scroll_down", return_value=True) as wheel:
            job = capture.ScrollJob(first, first.rect(), target_info=(1, 1, QPoint(140, 95)))
            job.target_visible = lambda: True
            job.timer = Mock()
            job.read_region = lambda: unrelated
            job.detents = 2
            result = []
            job.finished.connect(lambda image, note: result.append((image, note)))
            job.ticks = 9
            job.sample()
            wheel.assert_called_once_with(1, job.point, -1)
            self.assertFalse(job.done)
            job.ticks = 9
            job.sample()
            self.assertTrue(job.done)
            self.assertEqual(result, [(None, "当前画面缺少可靠重叠。")])

    def test_short_last_step_and_automatic_completion(self):
        # Exercise the capture state machine without sending desktop input.
        first = self.article(0)
        with patch.object(capture.windows, "bounds", return_value=first.rect()), \
                patch.object(capture.windows.user, "GetAsyncKeyState", return_value=0):
            job = capture.ScrollJob(first, first.rect(), target_info=(1, 1, QPoint(140, 95)))
            job.target_visible = lambda: True
            job.advance = Mock()
            completed = []
            job.finished.connect(lambda image, note: completed.append((image, note)))
            def sample(frame):
                job.ticks = 9
                job.read_region = lambda: frame
                job.sample()
            sample(self.article(35))
            self.assertEqual(job.steps, 1)
            self.assertGreater(job.detents, 1)
            last = self.article(39).copy(40, 0, 240, 220)
            sample(last)
            self.assertEqual(job.detents, 1)
            for _ in range(3):
                sample(last)
            self.assertTrue(job.done)
            self.assertEqual(len(completed), 1)
            image, note = completed[0]
            self.assertEqual(note, "")
            self.assertEqual((image.width(), image.height()), (240, 259))

    def test_fixed_sidebar_preserves_clicked_article(self):
        old, new = page_frame(0), page_frame(35)
        self.assertIsNone(scroll_alignment(old, new))
        self.assertEqual(_scroll_panel(old, 140), (40, 280))
        left, width, match = scroll_content_alignment(old, new, 140)
        self.assertEqual((left, width, match[0]), (40, 240, 35))
        self.assertEqual(scroll_alignment(old.copy(40, 0, 240, 220),
                                          new.copy(40, 0, 240, 220))[0], 35)

    def test_stationary_or_unrelated_frames_are_not_treated_as_scrolling(self):
        old = page_frame(0)
        self.assertIsNone(scroll_content_alignment(old, old, 140))
        unrelated = QImage(old.size(), QImage.Format.Format_RGB32)
        unrelated.fill(QColor("red"))
        self.assertIsNone(scroll_content_alignment(old, unrelated, 140))

    def test_click_outside_frame_does_not_select_a_panel(self):
        self.assertIsNone(scroll_content_alignment(page_frame(0), page_frame(35), -1))

    def test_local_hover_change_is_stationary_but_scrolling_is_not(self):
        old = page_frame(0).copy(40, 0, 240, 220)
        hover = old.copy()
        with QPainter(hover) as painter:
            painter.fillRect(100, 100, 18, 18, QColor("blue"))
        self.assertTrue(_scroll_unchanged(old, hover))
        self.assertFalse(_scroll_unchanged(old, page_frame(35).copy(40, 0, 240, 220)))


if __name__ == "__main__":
    unittest.main()
