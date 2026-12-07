from fastcapture.ui.i18n import tr
import base64
import ctypes as C
from ctypes import wintypes as W
import os
import re
from fastcapture.ui.tool_buttons import compact_dialog
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QDialog,QFormLayout,QLineEdit,QComboBox,QCheckBox,QPushButton,QLabel

_session_key = ""
DEFAULT_IMAGE_MODEL="gemini-3.1-flash-image"

def image_model():
    return QSettings().value("gemini/imageModel",DEFAULT_IMAGE_MODEL)

class Blob(C.Structure):
    _fields_=[("size",W.DWORD),("data",C.c_void_p)]

def protect(data,encrypt):
    """Protect the optional saved API key under the current Windows user's DPAPI context."""
    src=C.create_string_buffer(data)
    incoming=Blob(len(data),C.addressof(src))
    outgoing=Blob()
    lib=C.WinDLL("crypt32",use_last_error=True)
    call=lib.CryptProtectData if encrypt else lib.CryptUnprotectData
    if not call(C.byref(incoming),None,None,None,None,1,C.byref(outgoing)):
        raise C.WinError(C.get_last_error())
    try:
        return C.string_at(outgoing.data,outgoing.size)
    finally:
        C.windll.kernel32.LocalFree(C.c_void_p(outgoing.data))

def config():
    settings=QSettings()
    key=_session_key
    if not key:
        encrypted=settings.value("ocr/protectedKey","")
        if encrypted:
            try:
                key=protect(base64.b64decode(encrypted,validate=True),False).decode("utf-8")
            except (ValueError,OSError):
                pass
    key=key or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY","")
    model=settings.value("ocr/model",os.getenv("GEMINI_MODEL","gemini-flash-latest"))
    return key,model,settings.value("ocr/language","简体中文")

class GeminiSettings(QDialog):
    def __init__(self,parent=None,submit="保存"):
        super().__init__(parent)
        self.setWindowTitle(tr("Gemini 设置"))
        self.resize(425,210)
        key,model,lang=config()
        form=QFormLayout(self)
        compact_dialog(form)
        self.key=QLineEdit(key)
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.model=QLineEdit(model)
        self.language=QComboBox()
        self.language.setEditable(True)
        self.language.addItems(["简体中文","繁體中文","English","日本語","한국어","Français","Deutsch","Español"])
        self.language.setCurrentText(lang)
        self.remember=QCheckBox("在此 Windows 用户下记住密钥")
        self.remember.setChecked(bool(QSettings().value("ocr/protectedKey","")))
        form.addRow(tr("API 密钥"),self.key)
        form.addRow(tr("识别 / 翻译模型"),self.model)
        form.addRow(tr("翻译目标语言"),self.language)
        form.addRow(self.remember)
        self.note=QLabel()
        self.note.setWordWrap(True)
        form.addRow(self.note)
        save=QPushButton(submit)
        save.clicked.connect(self.accept)
        form.addRow(save)

    def accept(self):
        global _session_key
        key,model,lang=self.key.text().strip(),self.model.text().strip(),self.language.currentText().strip()
        if not key or not re.fullmatch(r"[A-Za-z0-9._-]+",model) or not lang:
            self.note.setText(tr("请填写密钥、识别 / 翻译模型名称和翻译目标语言。"))
            return
        settings=QSettings()
        if self.remember.isChecked():
            try:
                encoded=base64.b64encode(protect(key.encode(),True)).decode("ascii")
            except OSError:
                self.note.setText(tr("Windows 无法保存密钥，取消勾选后可在本次会话使用。"))
                return
            settings.setValue("ocr/protectedKey",encoded)
        else:
            settings.remove("ocr/protectedKey")
        settings.setValue("ocr/model",model)
        # Preserve the saved image model while its UI is hidden.
        settings.setValue("ocr/language",lang)
        _session_key=key
        super().accept()

