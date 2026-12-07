"""Integration with locally installed desktop Office, WIA scanners and external editors."""
from fastcapture.ui.i18n import tr
from pathlib import Path
import subprocess
import tempfile
from uuid import uuid4

from PySide6.QtCore import QStandardPaths,QSettings
from PySide6.QtWidgets import QFileDialog,QMessageBox
from PySide6.QtAxContainer import QAxObject
from fastcapture.documents.document import save_file,load_file

def child(parent,signature,*args):
    result = parent.querySubObject(signature,*args)
    if not result or result.isNull():
        raise RuntimeError("组件未返回所需对象："+signature)
    return result

def native(progid):
    result = QAxObject(progid)
    if result.isNull():
        raise RuntimeError("未找到可用组件："+progid)
    return result

def image_copy(image):
    folder = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation))/"exports"
    folder.mkdir(parents=True,exist_ok=True)
    path = folder/(uuid4().hex+".png")
    save_file(path,image,[])
    return path

def send_to(parent,image,where):
    try:
        if where=="OneNote":
            # Desktop OneNote accepts image clipboard data through its /paste switch.
            import winreg
            from fastcapture.editor.edit_clipboard import write_pixels
            exe=QStandardPaths.findExecutable("onenote.exe")
            for hive in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
                if exe:
                    break
                for view in (winreg.KEY_WOW64_64KEY,winreg.KEY_WOW64_32KEY):
                    try:
                        with winreg.OpenKey(hive,r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\OneNote.exe",0,winreg.KEY_READ|view) as key:
                            exe=winreg.QueryValueEx(key,None)[0].strip('"')
                            break
                    except OSError:
                        continue
            if not exe:
                raise RuntimeError("未找到 OneNote 桌面版")
            write_pixels(image)
            subprocess.Popen([exe,"/paste"])
            return
        if where=="外部编辑器":
            exe,_ = QFileDialog.getOpenFileName(parent,tr("选择编辑器"),"","应用程序 (*.exe)")
            if exe:
                # The exported copy follows the user's configured file destination.
                path,_ = QFileDialog.getSaveFileName(parent,"导出供编辑的图片",QSettings().value("files/directory",""),"PNG (*.png)")
                if path:
                    save_file(Path(path),image,[])
                    subprocess.Popen([exe,path])
            return
        path = image_copy(image)
        try:
            if where=="Outlook":
                app = native("Outlook.Application")
                draft = child(app,"CreateItem(int)",0)
                attachments = child(draft,"Attachments")
                child(attachments,"Add(const QString&)",str(path))
                draft.dynamicCall("Display()")
            elif where=="Word":
                app = native("Word.Application")
                app.setProperty("Visible",True)
                doc = child(child(app,"Documents"),"Add()")
                child(child(doc,"InlineShapes"),"AddPicture(const QString&,bool,bool)",str(path),False,True)
            elif where=="Excel":
                app = native("Excel.Application")
                app.setProperty("Visible",True)
                book = child(child(app,"Workbooks"),"Add()")
                sheet = child(book,"ActiveSheet")
                child(child(sheet,"Shapes"),"AddPicture(const QString&,int,int,double,double,double,double)",str(path),0,-1,8.,8.,-1.,-1.)
            elif where=="PowerPoint":
                app = native("PowerPoint.Application")
                app.setProperty("Visible",True)
                presentation = child(child(app,"Presentations"),"Add()")
                slide = child(child(presentation,"Slides"),"Add(int,int)",1,12)
                shape = child(child(slide,"Shapes"),"AddPicture(const QString&,int,int,double,double,double,double)",str(path),0,-1,12.,12.,-1.,-1.)
                page = child(presentation,"PageSetup")
                scale = min(1.,(page.property("SlideWidth")-24)/shape.property("Width"),(page.property("SlideHeight")-24)/shape.property("Height"))
                shape.setProperty("LockAspectRatio",-1)
                shape.setProperty("Width",shape.property("Width")*scale)
        finally:
            path.unlink(missing_ok=True)
    except Exception as ex:
        QMessageBox.warning(parent,tr("输出失败"),str(ex))

def scan(parent,accept):
    try:
        dialog = native("WIA.CommonDialog")
        # WIA owns device selection, preview and driver-specific scanner options.
        acquired = dialog.querySubObject("ShowAcquireImage(int,int,int,const QString&,bool,bool,bool)",
                                        1,0,0,"{B96B3CAF-0728-11D3-9D7B-0000F81EF32E}",True,True,False)
        if not acquired or acquired.isNull():
            return
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"scan.png"
            acquired.dynamicCall("SaveFile(const QString&)",str(path))
            accept(*load_file(path))
    except Exception as ex:
        QMessageBox.warning(parent,"扫描失败",str(ex))

