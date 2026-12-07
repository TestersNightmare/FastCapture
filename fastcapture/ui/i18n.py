"""Localize presentation while preserving document data, action keys and button geometry."""
import ctypes
from functools import lru_cache

from PySide6.QtCore import QEvent, QLocale, QObject, QSettings, Qt
from PySide6.QtGui import QActionGroup
from PySide6.QtWidgets import (QAbstractButton, QCheckBox, QComboBox, QMenu, QPushButton,
                               QRadioButton, QStyle, QStyledItemDelegate, QStyleOptionButton,
                               QStyleOptionToolButton, QStylePainter, QToolButton, QToolTip)

from fastcapture.ui.ui_strings import ROWS

LANGUAGES = {"system": None, "zh_CN": "简体中文", "zh_TW": "繁體中文",
             "en": "English", "ja": "日本語", "de": "Deutsch", "fr": "Français"}
LANGUAGE_KEY = "ui/language"
_COLUMNS = {"en": 1, "ja": 2, "de": 3, "fr": 4}
_catalog = {}
for line in ROWS.splitlines():
    row = tuple(line.split("|"))
    if len(row) != 5 or row[0] in _catalog or not all(row):
        raise ValueError(f"Invalid language catalog row: {line}")
    _catalog[row[0]] = row

_language = "zh_CN"
_TW_TERMS = {
    "界面语言": "介面語言", "设置与帮助": "設定與說明", "跟随系统": "跟隨系統",
    "文件": "檔案", "打开文件": "開啟檔案", "打开": "開啟", "保存": "儲存",
    "另存为": "另存新檔", "默认保存目录": "預設儲存資料夾", "屏幕录像": "螢幕錄影",
    "桌面工具条": "桌面工具列", "自定义快捷键": "自訂快速鍵", "剪贴板": "剪貼簿",
}
_STANDARD_BUTTONS = {"&Yes":"是", "&No":"否", "Cancel":"取消", "Close":"关闭", "Save":"保存",
                     "Discard":"放弃", "Apply":"应用", "Reset":"重置", "Open":"打开"}


def resolve_language(preference, system=None):
    if preference in LANGUAGES and preference != "system":
        return preference
    locale = system or QLocale.system()
    if system is None and locale.uiLanguages():
        # Windows display language can differ from regional number and date formats.
        locale = QLocale(locale.uiLanguages()[0])
    if locale.language() == QLocale.Chinese:
        return "zh_TW" if locale.script() == QLocale.TraditionalHanScript else "zh_CN"
    language = locale.name().split("_")[0]
    return language if language in _COLUMNS else "en"


@lru_cache(maxsize=1024)
def _traditional(source):
    # Only catalogued interface text reaches Windows' linguistic mapping.
    if source in _TW_TERMS:
        return _TW_TERMS[source]
    mapping = ctypes.windll.kernel32.LCMapStringEx
    size = mapping("zh-TW", 0x04000000, source, -1, None, 0, None, None, 0)
    if not size:
        return source
    result = ctypes.create_unicode_buffer(size)
    if mapping("zh-TW", 0x04000000, source, -1, result, size, None, None, 0):
        return result.value
    return source


def tr(source):
    if _language == "zh_CN" or not source:
        return source
    row = _catalog.get(source)
    if row:
        return _traditional(source) if _language == "zh_TW" else row[_COLUMNS[_language]]
    if source.endswith(("…", "...")):
        key = source.removesuffix("…").removesuffix("...")
        return tr(key) + source[len(key):]
    if source.endswith("参数") and source[:-2] in _catalog:
        return tr(source[:-2])
    base, space, page = source.rpartition(" ")
    if space and page.isdigit() and base in _catalog:
        return tr(base) + space + page
    if source.startswith("发送到 "):
        return tr("发送到 {name}").format(name=tr(source[4:]))
    if source.startswith("模糊") and source[2:].isdigit():
        return tr("模糊{value}").format(value=source[2:])
    if " · " in source:
        return " · ".join(tr(part) for part in source.split(" · "))
    return source


def display_filter(filters):
    # File extensions are data for Qt's matching engine and must keep their original spelling.
    groups = []
    for group in filters.split(";;"):
        title, separator, patterns = group.partition(" (")
        groups.append(tr(title) + separator + patterns)
    return ";;".join(groups)


def add_language_menu(parent):
    menu = parent.addMenu("界面语言")
    group = QActionGroup(menu)
    selected = QSettings().value(LANGUAGE_KEY, "system")
    for code, name in LANGUAGES.items():
        action = menu.addAction(name or "跟随系统")
        action.setData(code)
        action.setCheckable(True)
        group.addAction(action)
        action.setChecked(code == selected)
    # Apply all translations together at startup, including Qt's own dialog strings.
    group.triggered.connect(lambda action: QSettings().setValue(LANGUAGE_KEY, action.data()))
    menu.addSeparator()
    menu.addAction("重启后生效").setEnabled(False)
    return menu


class DisplayMenu(QMenu):
    def addMenu(self, *args):
        if args and isinstance(args[-1], str):
            submenu = DisplayMenu(args[-1], self)
            if len(args) == 2:
                submenu.setIcon(args[0])
            super().addMenu(submenu)
            return submenu
        return super().addMenu(*args)

    def sizeHint(self):
        size = super().sizeHint()
        if _language == "zh_CN" or self.title() == "最近打开的文件":
            return size
        # QMenu computes its action rectangles from QAction.text(), even when the visual option is translated.
        source_width = display_width = 0
        metrics = self.fontMetrics()
        for action in self.actions():
            if action.isSeparator() or not action.isVisible():
                continue
            text = action.text().partition("\t")[0]
            source_width = max(source_width, metrics.horizontalAdvance(text))
            display = text if action.property("fcUserText") else tr(text)
            display_width = max(display_width, metrics.horizontalAdvance(display))
        size.setWidth(size.width() + max(0, display_width - source_width))
        return size

    def initStyleOption(self, option, action):
        super().initStyleOption(option, action)
        # Paint the translated menu while callers dispatch the original QAction.
        label, sep, shortcut = option.text.partition("\t")
        if self.title() != "最近打开的文件" and not action.property("fcUserText"):
            option.text = tr(label) + sep + shortcut


class _ChoiceDelegate(QStyledItemDelegate):
    def displayText(self, value, locale):
        return tr(super().displayText(value, locale))


class ChoiceCombo(QComboBox):
    """Display enum choices in the UI language without altering the underlying model."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setItemDelegate(_ChoiceDelegate(self))

    def initStyleOption(self, option):
        super().initStyleOption(option)
        option.currentText = tr(option.currentText)


class DisplayText(QObject):
    def eventFilter(self, widget, event):
        kind = event.type()
        if kind == QEvent.ToolTip:
            source = widget.toolTip() if hasattr(widget, "toolTip") else ""
            if not source and isinstance(widget, QAbstractButton):
                source = widget.text()
            label = tr(source)
            if label and label != source:
                QToolTip.showText(event.globalPos(), label, widget)
                return True
        elif kind == QEvent.Paint and isinstance(widget, QAbstractButton):
            if not widget.text():
                return False
            source = widget.property("fcFullCaption") or widget.text()
            source = _STANDARD_BUTTONS.get(source,source)
            caption = tr(source)
            if caption == source:
                return False
            if isinstance(widget, QToolButton):
                if widget.toolButtonStyle() == Qt.ToolButtonIconOnly:
                    return False
                option = QStyleOptionToolButton()
                widget.initStyleOption(option)
                width = widget.width() - 4
                if widget.toolButtonStyle() == Qt.ToolButtonTextBesideIcon:
                    width -= option.iconSize.width() + 4
                option.text = option.fontMetrics.elidedText(caption, Qt.ElideRight, max(0, width))
                with QStylePainter(widget) as painter:
                    painter.drawComplexControl(QStyle.CC_ToolButton, option)
                return True
            control = (QStyle.CE_CheckBox if isinstance(widget, QCheckBox) else
                       QStyle.CE_RadioButton if isinstance(widget, QRadioButton) else
                       QStyle.CE_PushButton if type(widget) is QPushButton else None)
            if control is not None:
                option = QStyleOptionButton()
                widget.initStyleOption(option)
                contents = {QStyle.CE_CheckBox: QStyle.SE_CheckBoxContents,
                            QStyle.CE_RadioButton: QStyle.SE_RadioButtonContents,
                            QStyle.CE_PushButton: QStyle.SE_PushButtonContents}[control]
                width = widget.style().subElementRect(contents, option, widget).width()
                if not option.icon.isNull():
                    width -= option.iconSize.width() + 4
                option.text = option.fontMetrics.elidedText(caption, Qt.ElideRight, max(0, width))
                with QStylePainter(widget) as painter:
                    painter.drawControl(control, option)
                return True
        return False


def install(app):
    global _language
    _language = resolve_language(QSettings().value(LANGUAGE_KEY, "system"))
    if _language != "zh_CN":
        app._fc_display_text = DisplayText(app)
        app.installEventFilter(app._fc_display_text)
    return _language

