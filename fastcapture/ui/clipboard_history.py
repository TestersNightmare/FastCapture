"""A compact, themed clipboard history picker."""
from datetime import datetime

from PySide6.QtCore import Qt, QSize, QTimer, QEvent, QMimeData, QUrl, QSignalBlocker
from PySide6.QtGui import QCursor, QIcon, QPixmap, QPainter
from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel, QLineEdit,
                               QFileDialog, QListView, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QTabBar,
                               QVBoxLayout)

from fastcapture.integrations.clipboard_hotkey import paste_after_restore, user
from fastcapture.integrations.clipboard_search import SYMBOL_NAMES, matching_symbols
from fastcapture.ui.icons import icon
from fastcapture.ui.i18n import ChoiceCombo, tr
from fastcapture.ui.window_chrome import GRIP

DATE = ("date", "复制日期", "YYYY-MM-DD")
NAME = ("name", "文件名", "搜索文件名")
SEARCH_FIELDS = (
    (("all", "关键词", "输入文字，多个词用空格分隔"), ("phrase", "连续短语", "按原顺序搜索短语"), DATE),
    (("all", "全部", "搜索图片名称、格式或尺寸"), NAME, ("extension", "格式", "PNG / JPG / GIF / WebP"),
     ("size", "尺寸", "1920×1080 / 1920"), DATE),
    (("all", "全部", "搜索文件名、扩展名或路径"), NAME, ("extension", "扩展名", "PDF / .docx / *.zip"),
     ("path", "路径", "搜索文件路径"), DATE),
    (("all", "全部", "搜索符号、名称或 Unicode"), ("name", "名称", "箭头、数学、对勾…"),
     ("unicode", "Unicode", "U+2192 / 2192")),
)


class ClipboardHistoryDialog(QDialog):
    def __init__(self, history, notify, directory_for_target=None, parent=None):
        super().__init__(parent, Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint |
                         Qt.WindowType.WindowTitleHint | Qt.WindowType.WindowCloseButtonHint)
        self.history = history
        self.notify = notify
        self.directory_for_target = directory_for_target
        self.preferred = None
        self.generation = 0
        self.offset = 0
        self.loading = False
        self.has_more = False
        self.target = 0
        self.pending = False
        self.clearing = False
        self.confirmation = None
        self.auto_category = True
        self.setWindowTitle(tr("剪贴板记录"))
        self.setMinimumSize(340, 260)
        # Share the footer with the resize handle so the shorter window keeps its list height.
        self.setProperty("fcGripInFooter", True)
        self.resize(520, 400)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 6)
        layout.setSpacing(4)
        content = QVBoxLayout()
        content.setSpacing(6)
        layout.addLayout(content, 1)
        search_row = QHBoxLayout()
        self.field = ChoiceCombo(self)
        self.field.setAccessibleName(tr("搜索方式"))
        self.search = QLineEdit(self)
        self.search.setClearButtonEnabled(True)
        search_row.addWidget(self.field)
        search_row.addWidget(self.search, 1)
        content.addLayout(search_row)
        self.tabs = QTabBar(self)
        for label in ("文字", "图片", "文件", "特殊符号"):
            self.tabs.addTab(tr(label))
        content.addWidget(self.tabs)
        self.list = QListWidget(self)
        self.list.setIconSize(QSize(48, 32))
        self.list.setUniformItemSizes(True)
        self.list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.list.setSpacing(2)
        self.list.setAccessibleDescription(tr("选择记录以粘贴"))
        content.addWidget(self.list, 1)
        self.empty = QLabel(tr("暂无剪贴板记录"), self)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        content.addWidget(self.empty)
        footer = QHBoxLayout()
        # Keep the entire corner drag target clear of the destructive action.
        footer.setContentsMargins(0, 0, GRIP + 1 - layout.contentsMargins().right(), 0)
        footer.setSpacing(6)
        footer.addStretch(1)
        self.remove = QPushButton(tr("删除"), self)
        self.clear = QPushButton(tr("清空记录"), self)
        for button in (self.remove, self.clear):
            button.setStyleSheet("QPushButton { padding: 2px 6px; }")
            footer.addWidget(button)
        layout.addLayout(footer)
        self.delay = QTimer(self, interval=150, singleShot=True)
        self.delay.timeout.connect(self.refresh)
        self.searches = {}
        self.restore_search(0)
        self.search.textChanged.connect(self.search_edited)
        self.field.currentIndexChanged.connect(self.field_changed)
        self.tabs.currentChanged.connect(self.change_category)
        self.list.itemActivated.connect(self.choose)
        self.list.itemClicked.connect(self.choose)
        self.list.verticalScrollBar().valueChanged.connect(self.load_more)
        self.list.currentRowChanged.connect(lambda row: self.remove.setEnabled(row >= 0))
        self.remove.clicked.connect(self.remove_selected)
        self.clear.clicked.connect(self.clear_all)
        self.list.installEventFilter(self)
        self.search.installEventFilter(self)
        history.changed.connect(self.refresh_if_visible)
        history.deleteFinished.connect(self.delete_finished)
        history.deleteFailed.connect(self.delete_failed)
        history.rowsReady.connect(self.show_rows)
        history.itemReady.connect(self.receive_item)
        history.fileResult.connect(self.file_result)
        history.error.connect(self.on_error)
        self.remove.setEnabled(False)

    def open_at_cursor(self, target=0):
        if self.isVisible():
            self.hide()
            return
        self.target = target or 0
        self.preferred = self.directory_for_target(self.target) if self.directory_for_target else None
        self.pending = False
        self.auto_category = True
        # Do not carry the last session's search into the latest clipboard category.
        self.searches.clear()
        self.restore_search(self.tabs.currentIndex())
        point = QCursor.pos()
        screen = QApplication.screenAt(point) or QApplication.primaryScreen()
        if screen:
            area = screen.availableGeometry()
            x = max(area.left(), min(point.x(), area.right() - self.width() + 1))
            y = max(area.top(), min(point.y(), area.bottom() - self.height() + 1))
            self.move(x, y)
        self.show()
        self.raise_()
        self.activateWindow()
        user.SetForegroundWindow(int(self.winId()))
        self.search.setFocus()
        self.refresh()

    def refresh_if_visible(self):
        if self.isVisible() and not self.clearing:
            self.refresh()

    def restore_search(self, index):
        # Each category has its own query and field for this popup session.
        field, query = self.searches.get(index, (0, ""))
        with QSignalBlocker(self.field), QSignalBlocker(self.search):
            self.field.clear()
            for key, label, _ in SEARCH_FIELDS[index]:
                self.field.addItem(tr(label), key)
            self.field.setCurrentIndex(field)
            self.search.setText(query)
        self.search.setPlaceholderText(tr(SEARCH_FIELDS[index][field][2]))
        self.invalidate_results()

    def invalidate_results(self):
        # During the debounce interval neither keyboard nor mouse should paste a stale row.
        self.delay.stop()
        self.generation += 1
        self.has_more = False
        self.list.setEnabled(False)
        self.remove.setEnabled(False)
        self.clear.setEnabled(False)
        self.empty.hide()

    def search_edited(self, query):
        self.auto_category = False
        self.searches[self.tabs.currentIndex()] = (self.field.currentIndex(), query)
        self.invalidate_results()
        self.delay.start()

    def field_changed(self, index):
        self.search.setPlaceholderText(tr(SEARCH_FIELDS[self.tabs.currentIndex()][index][2]))
        self.search_edited(self.search.text())
        self.search.setFocus()

    def refresh(self):
        if self.clearing:
            return
        # Limit each UI update to one page of thumbnails after a deletion.
        self.delay.stop()
        self.generation += 1
        self.offset = 0
        self.loading = False
        self.has_more = False
        if not self.auto_category and self.tabs.currentIndex() == 3:
            self.show_rows(self.generation, [])
            return
        self.loading = True
        self.history.request_rows(self.search.text(), -1 if self.auto_category else self.tabs.currentIndex(),
                                  0, self.generation, self.field.currentData())

    def load_more(self, value):
        bar = self.list.verticalScrollBar()
        if self.clearing or self.loading or not self.has_more or value < bar.maximum() - 100:
            return
        self.loading = True
        self.history.request_rows(self.search.text(), self.tabs.currentIndex(), self.offset,
                                  self.generation, self.field.currentData())

    def change_category(self, index):
        self.auto_category = False
        self.restore_search(index)
        self.refresh()

    def show_rows(self, generation, rows):
        if not self.isVisible() or self.clearing or generation != self.generation:
            return
        query = self.search.text()
        categories = {"text": 0, "image": 1, "image_file": 1, "file": 2}
        if self.auto_category:
            self.auto_category = False
            self.tabs.blockSignals(True)
            self.tabs.setCurrentIndex(categories.get(rows[0][1], 0) if rows else 0)
            self.tabs.blockSignals(False)
            self.restore_search(self.tabs.currentIndex())
            self.refresh()
            return
        category = self.tabs.currentIndex()
        append = self.offset > 0
        self.loading = True
        self.has_more = len(rows) == self.history.store.PAGE_SIZE and category != 3
        self.offset += len(rows)
        self.list.setUpdatesEnabled(False)
        grid = category in (1, 3)
        self.list.setViewMode(QListView.ViewMode.IconMode if grid else QListView.ViewMode.ListMode)
        self.list.setMovement(QListView.Movement.Static)
        self.list.setResizeMode(QListView.ResizeMode.Adjust)
        self.list.setGridSize(QSize(76, 76) if category == 1 else QSize(44, 44) if category == 3 else QSize())
        self.list.setIconSize(QSize(64, 64) if category == 1 else QSize(48, 32))
        current = self.list.currentItem()
        selected = current.data(Qt.ItemDataRole.UserRole) if current else None
        if not append:
            self.list.clear()
        if category == 3:
            for symbol in matching_symbols(query, self.field.currentData()):
                item = QListWidgetItem(symbol)
                item.setToolTip(f"{SYMBOL_NAMES[symbol]} · U+{ord(symbol):04X}")
                item.setData(Qt.ItemDataRole.UserRole, symbol)
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                font = item.font()
                font.setPointSize(16)
                item.setFont(font)
                item.setSizeHint(QSize(42, 42))
                self.list.addItem(item)
        for ident, kind, text, thumb, width, height, created, gif_asset, clicks, reason, path in rows:
            if categories.get(kind) != category:
                continue
            if kind in ("image", "image_file"):
                pixmap = QPixmap()
                pixmap.loadFromData(thumb or b"", "PNG")
                tile = QPixmap(64, 64)
                tile.fill(Qt.GlobalColor.transparent)
                if not pixmap.isNull():
                    scaled = pixmap.scaled(60, 60, Qt.AspectRatioMode.KeepAspectRatio,
                                           Qt.TransformationMode.SmoothTransformation)
                    painter = QPainter(tile)
                    painter.drawPixmap((64-scaled.width())//2, (64-scaled.height())//2, scaled)
                    painter.end()
                artwork = QIcon(tile)
                label = ""
            elif kind == "file":
                artwork = icon("open")
                label = text
            else:
                artwork = icon("text")
                label = " ".join(text.split())
            item = QListWidgetItem(artwork, label)
            item.setData(Qt.ItemDataRole.UserRole, ident)
            item.setData(Qt.ItemDataRole.UserRole + 2, kind)
            item.setSizeHint(QSize(72, 72) if category == 1 else QSize(0, 42))
            stamp = datetime.fromtimestamp(created / 1_000_000_000).strftime("%Y-%m-%d %H:%M:%S")
            note = tr("动图转换失败，已保留原始 WebP") if reason == "codec" else ""
            # Expose the matching dimensions or path without widening the grid.
            details = f"{text or 'PNG'} · {width}×{height}" if category == 1 else (path or text)
            item.setToolTip((details + "\n" if category in (1, 2) else "") +
                            stamp + ("\n" + text[:500] if kind == "text" else "") +
                            ("\n" + note if note else ""))
            self.list.addItem(item)
            if ident == selected:
                self.list.setCurrentItem(item)
        if self.list.count() and self.list.currentRow() < 0:
            self.list.setCurrentRow(0)
        self.list.setEnabled(True)
        self.empty.setText(tr("没有匹配结果" if query.strip() else "暂无剪贴板记录"))
        self.empty.setVisible(not self.list.count())
        self.clear.setEnabled(category != 3 and bool(self.list.count()))
        self.remove.setEnabled(category != 3 and self.list.currentRow() >= 0)
        self.list.setUpdatesEnabled(True)
        self.loading = False
        if self.has_more and self.list.verticalScrollBar().maximum() == 0:
            QTimer.singleShot(0, lambda: self.load_more(0))

    def choose(self, item, original=False):
        if self.pending or not self.list.isEnabled() or not item:
            return
        if self.tabs.currentIndex() == 3:
            self.history.write_clipboard(
                lambda: QApplication.clipboard().setText(item.data(Qt.ItemDataRole.UserRole)))
            self.paste_target()
            return
        self.pending = True
        if item.data(Qt.ItemDataRole.UserRole + 2) == "file":
            self.history.request_file(item.data(Qt.ItemDataRole.UserRole), self.target, self.preferred, original)
            return
        self.history.request_item(item.data(Qt.ItemDataRole.UserRole), original)

    def file_result(self, result):
        self.pending = False
        action, path = result
        if action == "choose":
            if not self.isVisible():
                return
            directory = QFileDialog.getExistingDirectory(self, tr("选择目标目录"), self.preferred or "")
            if directory:
                self.pending = True
                self.history.copy_file(path, directory)
            return
        self.hide()
        self.notify(tr("文件已复制") + " · " + path)

    def receive_item(self, row):
        if not self.pending:
            return
        self.pending = False
        if not row:
            self.refresh_if_visible()
            return
        kind, text, data, preview = row
        if kind == "image":
            image = data
            if image is None or image.isNull():
                self.notify(tr("剪贴板记录操作失败"))
                return
            self.history.write_clipboard(lambda: QApplication.clipboard().setImage(image))
        elif kind in ("file", "image_file"):
            if not data:
                self.notify(tr("剪贴板记录操作失败"))
                return
            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(data)])
            if kind == "image_file" and preview is not None and not preview.isNull():
                mime.setImageData(preview)
            self.history.write_clipboard(lambda: QApplication.clipboard().setMimeData(mime))
        else:
            self.history.write_clipboard(lambda: QApplication.clipboard().setText(text))
        self.paste_target()

    def paste_target(self):
        target = self.target
        self.hide()
        if target and target != int(self.winId()):
            paste_after_restore(target, lambda: self.notify(tr("已复制到剪贴板")))
        else:
            self.notify(tr("已复制到剪贴板"))

    def on_error(self, message):
        self.pending = False

    def delete_failed(self):
        if self.clearing:
            self.set_clearing(False)
            self.refresh_if_visible()

    def set_clearing(self, clearing):
        self.clearing = clearing
        self.list.setEnabled(not clearing)
        self.clear.setEnabled(not clearing)
        self.remove.setEnabled(not clearing and self.list.currentRow() >= 0)

    def delete_finished(self, ident):
        if ident is None and self.clearing:
            self.clear_visible_items()

    def clear_visible_items(self):
        # Yield to the event loop between batches when many pages have been loaded.
        self.list.setUpdatesEnabled(False)
        previous = self.list.blockSignals(True)
        for _ in range(min(64, self.list.count())):
            self.list.takeItem(self.list.count() - 1)
        self.list.blockSignals(previous)
        if self.list.count():
            QTimer.singleShot(0, self.clear_visible_items)
            return
        self.list.setUpdatesEnabled(True)
        self.set_clearing(False)
        self.refresh_if_visible()

    def remove_selected(self):
        item = self.list.currentItem()
        if item and self.tabs.currentIndex() != 3:
            self.history.delete(item.data(Qt.ItemDataRole.UserRole))

    def clear_all(self):
        if self.clearing or (self.confirmation and self.confirmation.isVisible()):
            return
        # The picker is topmost, so its confirmation must share that window level.
        box = QMessageBox(self)
        box.setOption(QMessageBox.Option.DontUseNativeDialog, True)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(tr("清空记录"))
        box.setText(tr("确定清空剪贴板记录吗？"))
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.setDefaultButton(QMessageBox.StandardButton.No)
        box.setEscapeButton(QMessageBox.StandardButton.No)
        box.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.WindowTitleHint |
                           Qt.WindowType.WindowCloseButtonHint | Qt.WindowType.WindowStaysOnTopHint)
        box.setWindowModality(Qt.WindowModality.WindowModal)
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.confirmation = box
        box.finished.connect(self.confirm_clear)
        box.adjustSize()
        center = self.frameGeometry().center()
        area = self.screen().availableGeometry()
        x = max(area.left(), min(center.x() - box.width() // 2, area.right() - box.width() + 1))
        y = max(area.top(), min(center.y() - box.height() // 2, area.bottom() - box.height() + 1))
        box.move(x, y)
        box.open()
        box.raise_()
        box.activateWindow()
        QTimer.singleShot(0, lambda: self.raise_confirmation(box))

    def raise_confirmation(self, box):
        if self.confirmation is box and box.isVisible():
            box.raise_()
            box.activateWindow()
            user.SetForegroundWindow(int(box.winId()))

    def confirm_clear(self, result):
        self.confirmation = None
        if result == QMessageBox.StandardButton.Yes:
            # Invalidate pending pages before the background deletion starts.
            self.generation += 1
            self.set_clearing(True)
            self.history.delete()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.choose(self.list.currentItem())
                return True
            if obj is self.list and event.key() == Qt.Key.Key_Delete:
                self.remove_selected()
                return True
            if obj is self.search and event.key() == Qt.Key.Key_Down:
                self.list.setFocus()
                return True
        return super().eventFilter(obj, event)

    def event(self, event):
        if event.type() == QEvent.Type.WindowDeactivate:
            # Allow the confirmation dialog to take focus without dismissing this picker.
            QTimer.singleShot(100, self.hide_if_inactive)
        return super().event(event)

    def hide_if_inactive(self):
        if (self.isVisible() and not self.isActiveWindow() and
                not (self.confirmation and self.confirmation.isVisible()) and
                not QApplication.activeModalWidget() and not QApplication.activePopupWidget()):
            self.hide()

    def hideEvent(self, event):
        self.pending = False
        super().hideEvent(event)
