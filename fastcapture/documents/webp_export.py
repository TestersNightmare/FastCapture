"""WebP to GIF conversion for the image browser."""
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Qt, Signal, Slot
from PySide6.QtWidgets import QFileDialog, QMessageBox, QProgressDialog

from fastcapture.integrations.animated_webp import convert_gif
from fastcapture.ui.i18n import tr

_active = set()


class ConversionSignals(QObject):
    finished = Signal(str, str)


class ConversionWorker(QRunnable):
    def __init__(self, source, destination):
        super().__init__()
        self.source = source
        self.destination = destination
        self.signals = ConversionSignals()

    def run(self):
        error = ""
        try:
            if not convert_gif(self.source, self.destination):
                error = tr("仅支持动态 WebP 转换")
        except Exception as exc:
            error = str(exc) or tr("图片转换失败")
        self.signals.finished.emit(str(self.destination), error)


class ConversionProgress(QObject):
    def __init__(self, parent, source, destination):
        super().__init__(parent)
        self.parent_window = parent
        self.dialog = QProgressDialog(tr("正在转换图片…"), "", 0, 0, parent)
        self.dialog.setCancelButton(None)
        self.dialog.setWindowTitle(tr("格式转换"))
        self.dialog.setWindowModality(Qt.WindowModality.WindowModal)
        self.dialog.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
        self.dialog.setMinimumDuration(0)
        self.worker = ConversionWorker(source, destination)
        self.worker.signals.finished.connect(self.finished, Qt.ConnectionType.QueuedConnection)
        _active.add(self)
        parent.destroyed.connect(self.release)
        self.dialog.show()
        QThreadPool.globalInstance().start(self.worker)

    @Slot()
    def release(self):
        _active.discard(self)

    @Slot(str, str)
    def finished(self, destination, error):
        self.dialog.close()
        if error:
            QMessageBox.warning(self.parent_window, tr("导出失败"), error)
        else:
            QMessageBox.information(self.parent_window, tr("格式转换"), destination)
        self.dialog.deleteLater()
        self.release()
        self.deleteLater()


def export_webp_gif(viewer):
    parent = viewer.window()
    source = viewer.path
    start = str(source.parent) if source else str(viewer.app.directory())
    if not source or source.suffix.casefold() != ".webp":
        name, _ = QFileDialog.getOpenFileName(parent, tr("选择 WebP 图片"), start, "WebP (*.webp)")
        if not name:
            return
        source = Path(name)
    try:
        from PIL import Image
        with Image.open(source) as image:
            if image.format != "WEBP":
                raise ValueError(tr("请选择有效的 WebP 图片"))
            animated = getattr(image, "n_frames", 1) > 1
    except (OSError, ValueError, ImportError) as exc:
        QMessageBox.warning(parent, tr("导出失败"), str(exc))
        return
    if not animated:
        QMessageBox.information(parent, tr("格式转换"), tr("静态 WebP 无需转换为 GIF"))
        return
    suggestion = source.with_suffix(".gif")
    name, _ = QFileDialog.getSaveFileName(parent, tr("导出 GIF"), str(suggestion), "GIF (*.gif)")
    if not name:
        return
    destination = Path(name)
    if destination.suffix.casefold() != ".gif":
        destination = destination.with_suffix(".gif")
        if destination.exists() and QMessageBox.question(
                parent, tr("格式转换"), tr("覆盖现有文件？")) != QMessageBox.StandardButton.Yes:
            return
    if source.resolve() == destination.resolve():
        QMessageBox.warning(parent, tr("导出失败"), tr("请选择有效的 WebP 图片"))
        return
    ConversionProgress(parent, source, destination)
