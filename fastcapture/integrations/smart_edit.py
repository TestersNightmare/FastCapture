"""Prompt-based image editing. Only a completed, decoded image becomes a new document."""
from fastcapture.ui.i18n import tr
import base64
from fastcapture.ui.tool_buttons import compact_dialog
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtNetwork import QNetworkAccessManager
from PySide6.QtWidgets import QDialog,QDialogButtonBox,QLabel,QPlainTextEdit,QVBoxLayout
from fastcapture.integrations.gemini_settings import config,image_model,GeminiSettings
from fastcapture.integrations.ocr import inline_image,post_content,response_body

def edited_image(body):
    candidates=body.get("candidates",[])
    for candidate in candidates:
        if candidate.get("finishReason") not in (None,"STOP"):
            continue
        for part in candidate.get("content",{}).get("parts",[]):
            if part.get("thought"):
                continue
            blob=part.get("inlineData") or part.get("inline_data") or {}
            mime=blob.get("mimeType") or blob.get("mime_type","")
            if mime.startswith("image/") and blob.get("data"):
                data=base64.b64decode(blob["data"],validate=True)
                image=QImage.fromData(data)
                if image.isNull():
                    raise ValueError("无法读取 Gemini 返回的图片。")
                return image
    reason=body.get("promptFeedback",{}).get("blockReason")
    if candidates:
        reason=candidates[0].get("finishReason") or reason
    raise ValueError("Gemini 未返回修改后的图片。"+(f"（{reason}）" if reason else ""))

class ImageEditDialog(QDialog):
    def __init__(self,image,parent):
        super().__init__(parent)
        self.setWindowTitle(tr("智能改图"))
        self.resize(470,245)
        self.image=image
        self.result_image=None
        self.reply=None
        self.network=QNetworkAccessManager(self)
        layout=QVBoxLayout(self)
        layout.addWidget(QLabel(tr("希望怎样修改当前图片？")))
        self.prompt=QPlainTextEdit()
        self.prompt.setAccessibleName(tr("图片修改提示词"))
        layout.addWidget(self.prompt)
        self.note=QLabel("将当前图片和提示词发送给 Gemini，结果在新标签页打开。")
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.settings=buttons.addButton("Gemini 设置",QDialogButtonBox.ButtonRole.ActionRole)
        self.settings.clicked.connect(lambda:GeminiSettings(self).exec())
        self.submit=buttons.addButton("发送",QDialogButtonBox.ButtonRole.ActionRole)
        self.submit.clicked.connect(self.send)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        compact_dialog(layout,buttons)

    def send(self):
        prompt=self.prompt.toPlainText().strip()
        if self.reply is not None:
            return
        if not prompt:
            self.note.setText(tr("请输入图片修改提示词。"))
            self.prompt.setFocus()
            return
        key=config()[0]
        if not key:
            if not GeminiSettings(self,"保存并发送").exec():
                return
            key=config()[0]
        try:
            body={"contents":[{"parts":[{"text":prompt},inline_image(self.image)]}],
                  "generationConfig":{"responseModalities":["TEXT","IMAGE"]}}
            self.reply=post_content(self.network,key,image_model(),body,180000)
        except ValueError as ex:
            self.note.setText(str(ex))
            return
        self.note.setText(tr("Gemini 正在修改图片…"))
        for w in (self.prompt,self.submit,self.settings):
            w.setEnabled(False)
        self.reply.finished.connect(self.finished_request)

    def finished_request(self):
        reply,self.reply=self.reply,None
        if reply is None:
            return
        try:
            self.result_image=edited_image(response_body(reply))
        except (ValueError,TypeError,KeyError,AttributeError) as ex:
            self.note.setText(str(ex))
            for w in (self.prompt,self.submit,self.settings):
                w.setEnabled(True)
        else:
            self.accept()
        finally:
            reply.deleteLater()

    def done(self,result):
        if self.reply is not None:
            reply,self.reply=self.reply,None
            reply.abort()
            reply.deleteLater()
        super().done(result)
