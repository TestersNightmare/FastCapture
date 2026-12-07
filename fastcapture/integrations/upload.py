"""Interactive upload of the current export to a user-selected FTP(S) server."""
from fastcapture.ui.i18n import tr
import io
import ssl
from ftplib import FTP,FTP_TLS
from fastcapture.ui.tool_buttons import compact_dialog
from PySide6.QtCore import QThread,Signal
from PySide6.QtWidgets import QDialog,QFormLayout,QLineEdit,QComboBox,QPushButton,QLabel
from fastcapture.documents.document import png

class Transfer(QThread):
    outcome = Signal(bool,str)
    def __init__(self,parent,config,data):
        super().__init__(parent)
        self.config,self.data = config,data

    def run(self):
        host,port,user,password,path,tls = self.config
        try:
            client = FTP_TLS(context=ssl.create_default_context()) if tls else FTP()
            with client:
                client.connect(host,port,timeout=30)
                client.login(user,password)
                if tls:
                    client.prot_p()
                with io.BytesIO(self.data) as stream:
                    client.storbinary("STOR "+path,stream)
            self.outcome.emit(True,"上传完成")
        except Exception as ex:
            self.outcome.emit(False,str(ex))
        finally:
            self.config = self.data = None

class Upload(QDialog):
    def __init__(self,image,name,parent):
        super().__init__(parent)
        self.setWindowTitle(tr("上传当前图片"))
        self.resize(440,260)
        self.image,self.worker = image,None
        layout = QFormLayout(self)
        compact_dialog(layout)
        from fastcapture.ui.option_widgets import Choices
        self.protocol = Choices("external")
        self.protocol.addItems(["FTPS（显式 TLS）","FTP（明文）"])
        layout.addRow(tr("连接方式"),self.protocol)
        self.fields = []
        for label,text in [("服务器",""),("端口","21"),("用户名",""),("密码",""),("远程 PNG 路径",name)]:
            edit = QLineEdit(text)
            self.fields.append(edit)
            layout.addRow(tr(label),edit)
        self.fields[3].setEchoMode(QLineEdit.EchoMode.Password)
        self.note = QLabel(tr("上传会写入指定的远程路径。"))
        self.note.setWordWrap(True)
        layout.addRow(self.note)
        self.go = QPushButton("上传 PNG")
        layout.addRow(self.go)
        self.go.clicked.connect(self.start)

    def start(self):
        host,port,user,pw,path = [f.text() for f in self.fields]
        if not host or not port.isdigit() or not 1<=int(port)<=65535 or not path or any(c in path for c in "\r\n\0"):
            self.note.setText(tr("请填写服务器、端口和远程文件路径"))
            return
        try:
            data = png(self.image)
        except ValueError as ex:
            self.note.setText(str(ex))
            return
        self.go.setEnabled(False)
        self.note.setText(tr("正在上传…"))
        self.worker = Transfer(self,(host,int(port),user,pw,path,self.protocol.currentIndex()==0),data)
        self.worker.outcome.connect(lambda ok,msg:self.note.setText(tr(msg)))
        self.worker.finished.connect(lambda:self.go.setEnabled(True))
        self.worker.start()

    def done(self,value):
        if not self.worker or not self.worker.isRunning():
            super().done(value)

