"""Editor commands share the document history, persistent selection and file writers."""
from fastcapture.ui.i18n import DisplayMenu, tr
from datetime import datetime
from getpass import getuser
from pathlib import Path
from platform import node
from functools import lru_cache

from PySide6.QtCore import Qt,QRect,QRectF,QFile,QTimer,QPoint,QSettings
from PySide6.QtGui import QColor,QImage,QPainter,QPainterPath,QTransform,QKeySequence,QPixmap
from PySide6.QtWidgets import (QApplication,QDialog,QDialogButtonBox,QFileDialog,QHBoxLayout,QLabel,
    QMenu,QMessageBox,QPushButton,QToolButton,QVBoxLayout,QInputDialog,QColorDialog)
from fastcapture.documents.document import flatten,load_file,save_file,FORMATS,PROJECT
from fastcapture.editor.edit_dialogs import Parameters,CloneDialog,number,choice,color
from fastcapture.editor.selection import SHAPES,extract,rectangle,replace
import fastcapture.editor.image_effects as fx
from fastcapture.ui.icons import icon
from fastcapture.editor.edit_clipboard import write_pixels,write_object,paste_mark

def flag(key,label,value):
    return key,label,"bool",value

@lru_cache(maxsize=2)
def watermark_file(path,mtime):
    return flatten(*load_file(path))

class FileCommands:
    """File management also works on browser documents without installing edit gestures."""
    def __init__(self,editor):
        self.ed=editor

    def run(self,func):
        try:
            return func()
        except Exception as ex:
            QMessageBox.warning(self.ed,tr("编辑失败"),str(ex))

    def rename(self):
        ed=self.ed
        if not ed.path:
            ed.save(True)
            return
        name,ok=QInputDialog.getText(ed,tr("重命名文件"),tr("新文件名"),text=ed.path.name)
        if ok and name and name!=ed.path.name:
            target=ed.path.with_name(name)
            if target.suffix.lower()!=ed.path.suffix.lower():
                raise ValueError("要更换文件格式，请使用另存为")
            ed.path.rename(target)
            from fastcapture.documents.document import siblings
            ed.path,ed.files=target,siblings(target)
            ed.app.host.remember(ed)
            ed.status()

    def trash(self):
        ed=self.ed
        if not ed.path:
            return
        if QMessageBox.question(ed,"移入回收站",f"将 {ed.path.name} 移入回收站？当前画布会保留为未保存图片。")!=QMessageBox.StandardButton.Yes:
            return
        if not QFile(str(ed.path)).moveToTrash():
            raise OSError("未能移入回收站")
        ed.path,ed.files,ed.saved=None,[],-1
        ed.status()


class EditorCommands(FileCommands):
    def __init__(self,editor):
        self.ed = editor
        self.canvas = editor.canvas
        self.pending_effect=None
        self.canvas.selectionCreated.connect(self.add_region_layer)
        self.canvas.selectionCompleted.connect(self.finish_selection)
        self.canvas.cropRequested.connect(self.crop)
        self.canvas.pixelsMoved.connect(self.move_pixels)
        self.canvas.pixelsTransformed.connect(self.transform_selection)
        self.dependent = []
        self.canvas.selectionChanged.connect(self.selection_changed)
        self.canvas.objectSelectionChanged.connect(self.selection_changed)

    def install(self,file,view,edit,draw,out):
        from fastcapture.editor.editor import action
        ed,c = self.ed,self.canvas
        def add(menu,title,callback,key=None,needs=False):
            act = action(ed,menu,title,lambda:self.run(callback),key)
            if needs:
                self.dependent.append(act)
            return act
        # Group document actions under the same menus as the shared header.
        select=ed.selection_menu=edit.addMenu("选区")
        for kind,title in SHAPES.items():
            act = add(select,title,lambda k=kind:ed.choose_selection(k),"M" if kind=="select_rect" else None)
            act.setCheckable(True)
            ed.tool_actions.addAction(act)
            ed.tools[kind] = act
        select.addSeparator()
        add(select,"全选",lambda:c.set_mask(rectangle(c.sceneRect())),"Ctrl+A")
        add(select,"取消选区",c.set_mask,"Ctrl+D",True)
        add(select,"反选",lambda:c.set_mask(rectangle(c.sceneRect()).subtracted(c.mask)),"Ctrl+Shift+I",True)
        add(select,"设置选区位置和尺寸…",self.selection_size)
        add(select,"裁剪到选区",self.crop,"X",True)
        add(select,"将选区复制为独立对象",self.selection_to_object,"Ctrl+J",True)
        add(select,"选区统计…",self.statistics)
        # Share the same actions between the Edit menu and the canvas context menu.
        self.clip_actions=[add(edit,"剪切",lambda:self.copy(True),"Ctrl+X"),add(edit,"复制",self.copy,"Ctrl+C"),
                          add(edit,"粘贴",self.paste,"Ctrl+V"),add(edit,"原位粘贴",lambda:self.paste(True),"Ctrl+Shift+V")]
        add(edit,"合并复制",lambda:write_pixels(self.selected(),self.box().topLeft()),"Ctrl+Shift+C")
        self.clip_actions[1].setIcon(icon("copy"))
        c.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        c.customContextMenuRequested.connect(self.context_menu)
        add(edit,"删除选区内容",lambda:self.remove(False),"Delete",True)
        # Selection export belongs to the editor output menu and its document shortcut.
        if ed.session:
            ed.save_selection_action=add(out,"保存选区…",self.save_selection,"Shift+S",True)
        if ed.session is None:
            add(file,"新建空白图片…",self.new)
            add(file,"从剪贴板新建",ed.app.paste)
            add(file,"在新标签页中复制",lambda:ed.app.edit(QImage(ed.image),list(ed.marks)))
            from fastcapture.integrations.integration import scan
            add(file,"从扫描仪获取…",lambda:scan(ed,ed.app.edit))
            add(file,"文件属性…",self.statistics)
            host=ed.app.host
            add(file,"保存所有更改",host.save_all)
            add(file,"保存所有更改（新图片连续编号）…",lambda:host.save_all(True))
            add(file,"重命名文件…",self.rename)
            add(file,"将文件移入回收站…",self.trash)
            recent=file.addMenu("最近打开的文件")
            def recent_items():
                recent.clear()
                for path in host.recent():
                    recent.addAction(path,lambda name=path:ed.app.open_path(Path(name)))
            recent.aboutToShow.connect(recent_items)
            add(file,"关闭标签页",ed.close)
            caps=ed.sections["捕捉"]
            for mode,label in [("active","活动窗口"),("window","窗口截图"),("region","矩形区域"),("free","手绘区域"),
                               ("screen","全屏"),("scroll","滚动窗口"),("fixed","固定区域"),("ocr","截图识字"),("repeat","上次区域")]:
                # Screen capture and image-only browsing need independent shortcut assignments.
                act=add(caps,"全屏截图" if mode=="screen" else label,lambda m=mode:ed.app.capture_from_editor(m))
                act.setText(label)
                if mode=="fixed":
                    # Keep the editor's capture shortcut and use the shared two-group settings menu.
                    from fastcapture.capture.fixed_region import FixedRegionMenu
                    act.setMenu(FixedRegionMenu(caps,ed.app.capture_from_editor))
            add(caps,"屏幕录像…",ed.app.record)
            add(caps,"延时秒数…",ed.app.set_delay)
            work=ed.sections["标签"].addMenu("工作区")
            add(work,"设置当前工作区…",host.configure)
            add(work,"显示 / 隐藏工作区栏",host.toggle_workspaces)
            host.transfer_menu(work,[ed])
        add(edit,"任意角度旋转…",self.rotate)
        add(edit,"仿制图章…",self.clone)
        add(edit,"背景色转透明…",self.transparent)
        add(edit,"添加题注…",lambda:self.label(False),"T")
        add(edit,"添加日期时间戳…",lambda:self.label(True))
        colors = ed.sections["颜色"]
        add(colors,"调整颜色…",lambda:self.adjust("colors"))
        add(colors,"调整光照…",lambda:self.adjust("light"))
        palette=colors.addMenu("减少颜色")
        for count in (256,128,64,32,16,8,4,2):
            add(palette,f"{count} 色",lambda n=count:self.apply_effect("reduce",{"limit":n}))
        add(colors,"统计颜色…",self.statistics)
        add(colors,"屏幕取色器",lambda:ed.app.command("pick"))
        effects = ed.sections["特效"]
        add(effects,"边缘效果与水印…",self.edges,"G")
        add(effects,"倒影…",self.reflect)
        for kind,title in [("gray","灰度"),("sepia","怀旧棕褐色"),("negative","负片"),("sketch","素描")]:
            add(effects,title,lambda k=kind:self.apply_effect(k,{}))
        for kind,title,key in [("oil","油画…",None),("sharpen","锐化 / USM…",None),("blur","模糊 / 马赛克…","B"),("spotlight","聚光灯…","O")]:
            add(effects,title,lambda k=kind:self.adjust(k),key)
        add(view,"适应宽度",lambda:c.zoom(c.viewport().width()/ed.image.width()/c.transform().m11()))
        add(view,"缩放到选区",self.zoom_selection,"Z",True)
        for i in range(2,10):
            add(view,f"{i*100}%",lambda z=i:c.zoom(z/c.transform().m11()),str(i))
        add(view,"适应窗口大小",c.fit,"0")
        for key,dx,dy in [("Left",-1,0),("Right",1,0),("Up",0,-1),("Down",0,1)]:
            if dy:
                add(select,"向"+("上" if dy<0 else "下")+"微移",lambda x=dx,y=dy:self.nudge(x,y),key)
            add(select,"微调选区尺寸 / 移动对象 ("+key+")",lambda x=dx,y=dy:self.nudge(x,y,True),"Shift+"+key)
        for mode,label,key in [("pdf","多图转 PDF…","Ctrl+G"),("vertical","纵向拼图…","Ctrl+H"),("horizontal","横向拼图…",None)]:
            add(out,label,lambda m=mode:ed.app.batch(m),key)
        self.selection_changed()

    def finish_selection(self):
        pending=self.pending_effect
        if pending and self.canvas.mask.isEmpty():
            return
        # Completing a mask leaves the selected shape armed for the next gesture.
        if pending:
            # Remove the middle-field prompt as soon as its selection gesture is complete.
            self.ed.statusBar().clearMessage()
            self.pending_effect=None
            self.run(lambda:self.selection_effect(pending))
            bench=getattr(self.ed.session,"workbench",None)
            if bench:bench.reset_to_move()

    def selection_changed(self):
        active = not self.canvas.mask.isEmpty()
        if hasattr(self,"clip_actions"):
            self.clip_actions[0].setEnabled(active or (self.canvas.tool=="move" and 0<=self.canvas.selected<len(self.ed.marks)))
        self.ed.tools["crop"].setEnabled(active)
        for act in self.dependent:
            act.setEnabled(active)
        if hasattr(self.ed,"label"):
            self.ed.status()

    def selected(self):
        return extract(self.ed.rendered(),self.canvas.mask)

    def box(self):
        rect = self.canvas.mask.boundingRect().toAlignedRect()
        return rect if not rect.isEmpty() else self.ed.image.rect()

    def crop(self):
        if not self.canvas.mask.isEmpty():
            # A pixel-aligned rectangular selection uses the same object-aware crop as the image border.
            box=self.canvas.mask.boundingRect().toAlignedRect()
            if self.canvas.mask==rectangle(QRectF(box)):
                self.ed.apply_area("crop",box)
            else:
                self.ed.change(self.selected(),[])
                self.ed.resume_selection()
            self.canvas.set_mask()

    def add_region_layer(self):
        from fastcapture.editor.drawing_layers import selection_layer
        # A marquee requested by an effect is a temporary preview mask. Cancel must preserve history.
        if self.pending_effect:
            return
        layer=selection_layer(self.ed.marks,self.canvas.mask)
        if layer is not None:
            self.ed.change(self.ed.image,self.ed.marks+[layer])
            self.ed.tool("move")
            self.canvas.region_layer=layer
            self.canvas.selected=len(self.ed.marks)-1

    def move_pixels(self,path,delta,copy):
        self.transform_selection(path,QTransform.fromTranslate(delta.x(),delta.y()),copy)

    def transform_selection(self,path,transform,copy):
        from fastcapture.editor.drawing_layers import transform_layer
        result=transform_layer(self.canvas,self.ed.image,self.ed.marks,path,transform,copy)
        if result:
            image,marks,index,mask=result
            self.ed.change(image,marks)
            if copy:
                self.canvas.set_mask()
                self.ed.tool("move")
            else:
                self.canvas.set_mask(mask)
                self.canvas.region_layer=marks[index]
            self.canvas.selected=index
        else: self.ed.statusBar().showMessage("画布过大，请减小范围。",4000)

    def context_menu(self,pos):
        if getattr(self.canvas,"panned",False):
            self.canvas.panned=False
            return
        from fastcapture.editor.drawing_layers import hit_layers,layer_menu
        c=self.canvas
        hits=hit_layers(self.ed.marks,c.mapToScene(pos))
        def select_layers(i,ids):
            c.set_mask()
            self.ed.tool("move")
            c.multi=set(ids)
            c.selected=i
            c.viewport().update()
        def commit(marks,i,ids):
            self.ed.change(self.ed.image,marks)
            select_layers(i,ids)
        selected=c.multi|({c.selected} if c.selected>=0 else set())
        if hits and hits[0] not in selected and not set(hits)&selected:selected=set(hits[:1])
        m=DisplayMenu(self.ed)
        layer_menu(m,self.ed.marks,hits,selected,select_layers,commit)
        m.addActions(self.clip_actions)
        if not self.canvas.mask.isEmpty():
            m.addSeparator()
            if self.canvas.mask.contains(self.canvas.mapToScene(pos)):
                m.addAction("填充颜色…",self.fill_selection)
            m.addAction("裁剪到选区",self.crop)
            m.addAction("取消选区",self.canvas.set_mask)
        m.exec(self.canvas.viewport().mapToGlobal(pos))

    def fill_selection(self):
        mask=self.canvas.mask
        if mask.isEmpty():
            return
        color=QColorDialog.getColor(getattr(self,"fill_color",QColor("#167966")),self.ed,"选区填充颜色",QColorDialog.ShowAlphaChannel)
        if not color.isValid():
            return
        self.fill_color=color
        # A filled region retains its layer index, including when covered by another object.
        from fastcapture.editor.drawing_layers import apply_region_pixels
        box=self.box()
        layer=fx.surface(box.width(),box.height())
        with QPainter(layer) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.translate(-box.topLeft())
            painter.fillPath(mask,color)
        layers,active=apply_region_pixels(self.canvas,self.ed.marks,layer,box)
        self.ed.change(self.ed.image,layers)
        self.canvas.region_layer=active

    def copy(self,cut=False):
        ed,c=self.ed,self.canvas
        i=c.selected
        if c.mask.isEmpty() and c.tool=="move" and 0<=i<len(ed.marks):
            if not write_object(ed.marks[i],flatten(ed.image,ed.marks[:i])):
                ed.statusBar().showMessage(tr("无法写入剪贴板，请重试。"),4000)
            elif cut:
                ed.change(ed.image,ed.marks[:i]+ed.marks[i+1:])
            return
        # Whole-image copy is valid; destructive cut requires an explicit selection.
        if cut and c.mask.isEmpty():
            return
        if not write_pixels(self.selected(),self.box().topLeft()):
            ed.statusBar().showMessage(tr("无法写入剪贴板，请重试。"),4000)
        elif cut:
            self.erase_pixels()

    def selection_to_object(self):
        from fastcapture.editor.drawing import bitmap_mark
        pt=self.box().topLeft()
        self.add_pasted(bitmap_mark(self.selected(),pt.x(),pt.y()))

    def nudge(self,dx,dy,shift=False):
        c,ed=self.canvas,self.ed
        if not c.mask.isEmpty():
            c.nudge(dx,dy,shift)
            return True
        i=c.selected
        if c.tool=="move" and 0<=i<len(ed.marks):
            m=ed.marks[i]
            step=10 if shift else 1
            moved=dict(m,points=[[x+dx*step,y+dy*step] for x,y in m["points"]])
            ed.commit_canvas_edit(ed.marks[:i]+[moved]+ed.marks[i+1:])
            c.selected=i
            c.viewport().update()
            return True
        return False

    def remove(self,copy=False):
        if self.canvas.mask.isEmpty():
            return
        self.erase_pixels()

    def erase_pixels(self):
        from fastcapture.editor.drawing import bitmap_mark
        ed,c=self.ed,self.canvas
        if c.mask.isEmpty():
            return
        if not ed.marks:
            ed.change(replace(ed.rendered(),c.mask),[])
            return
        # A shaped erasure above the existing objects preserves their editable geometry.
        box=self.box()
        mask=fx.surface(box.width(),box.height())
        with QPainter(mask) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.translate(-box.topLeft())
            painter.fillPath(c.mask,Qt.GlobalColor.white)
        erased=bitmap_mark(mask,box.x(),box.y())
        erased["kind"]="cutmask"
        ed.change(ed.image,ed.marks+[erased])

    def paste(self,in_place=False):
        target=self.box().topLeft() if not self.canvas.mask.isEmpty() else None
        visible=self.canvas.mapToScene(self.canvas.viewport().rect()).boundingRect().intersected(self.canvas.sceneRect()).toAlignedRect()
        mark=paste_mark(target,in_place,visible)
        if mark is None:
            return
        self.add_pasted(mark)

    def add_pasted(self,mark):
        self.ed.change(self.ed.image,self.ed.marks+[mark])
        self.canvas.set_mask()
        self.ed.tool("move")
        self.canvas.selected=len(self.ed.marks)-1
        self.canvas.viewport().update()

    def save_selection(self):
        fmts={name:suffix for name,suffix in FORMATS.items() if "."+suffix!=PROJECT}
        filters=[f"{key} (*.{ext})" for key,ext in fmts.items()]
        # The shared folder is a starting location; a one-off export may go elsewhere.
        name,f=QFileDialog.getSaveFileName(self.ed,tr("保存选区"),QSettings().value("files/directory",""),";;".join(filters))
        if name:
            path=Path(name)
            save_file(path if path.suffix else path.with_suffix("."+fmts[f.split(" (")[0]]),self.selected(),[])

    def statistics(self):
        img=self.selected()
        alpha=img.convertToFormat(fx.RGBA)
        a=bytes(alpha.constBits()[3::4])
        colors=fx.native(img,"count",{})
        path=self.ed.path
        info=f"{path}\n{path.stat().st_size:,} 字节\n" if path and path.exists() else ""
        QMessageBox.information(self.ed,"图像与选区统计",info+f"{img.width()} × {img.height()} 像素\n可见像素 {len(a)-a.count(0):,}\n可见 RGB 颜色 {colors:,}")


    def parameters(self,title,fields):
        dlg=Parameters(self.ed,title,fields)
        try:
            return dlg.values() if dlg.exec() else None
        finally:
            dlg.deleteLater()

    def selection_size(self):
        b=self.box()
        im=self.ed.image
        v=self.parameters("选区位置和尺寸",[number("x","横坐标",b.x(),0,im.width()-1),number("y","纵坐标",b.y(),0,im.height()-1),
              number("w","宽度",b.width(),1,im.width()),number("h","高度",b.height(),1,im.height())])
        if v:
            self.ed.resume_selection()
            dest=QRectF(min(v["x"],im.width()-v["w"]),min(v["y"],im.height()-v["h"]),v["w"],v["h"])
            canvas=self.canvas
            if canvas.mask.isEmpty():
                canvas.set_mask(rectangle(dest))
                return
            # Position and size transform the existing contour, including holes and freehand edges.
            src=canvas.mask.boundingRect()
            t=QTransform.fromTranslate(dest.x(),dest.y())
            t.scale(dest.width()/src.width(),dest.height()/src.height())
            t.translate(-src.x(),-src.y())
            rounded=(t.mapRect(canvas.round_edit[0]),t.map(canvas.round_edit[1])) if canvas.round_edit else None
            if canvas.region_layer is not None:
                self.transform_selection(canvas.mask,t,False)
                canvas.round_edit=rounded
            else:
                canvas.set_mask(t.map(canvas.mask),rounded)

    def zoom_selection(self):
        c=self.canvas
        c.fit_mode=False
        c.fitInView(c.mask.boundingRect(),Qt.AspectRatioMode.KeepAspectRatio)
        c.zoomed.emit()

    def new(self):
        v=self.parameters("新建图片",[number("w","宽度",1024,1,32000),number("h","高度",768,1,32000),color("bg","背景色","#ffffff")])
        if v:
            self.ed.app.edit(fx.surface(v["w"],v["h"],v["bg"]))

    def resize(self):
        from fastcapture.editor.edit_dialogs import ResizeDialog
        dlg=ResizeDialog(self.ed.image.size(),self.ed)
        def render(image,v):
            if v["width"]*v["height"]>64_000_000:
                raise ValueError("目标尺寸超过 6400 万像素")
            mode=fx.SMOOTH if v["smooth"] else Qt.TransformationMode.FastTransformation
            return image.scaled(v["width"],v["height"],Qt.AspectRatioMode.IgnoreAspectRatio,mode)
        self.preview_on_canvas(dlg,render)

    def canvas_size(self):
        im=self.ed.rendered()
        v=self.parameters("调整画布尺寸",[number("w","宽度",im.width(),1,64000),number("h","高度",im.height(),1,64000),
                           choice("pos","原图位置",fx.POSITIONS,4),color("bg","背景色","#ffffffff")])
        if v:
            self.ed.change(fx.canvas(im,v["w"],v["h"],v["bg"],v["pos"]),[])

    def expand(self):
        fields=[number(k,title,10,0,32000) for k,title in [("left","左"),("top","上"),("right","右"),("bottom","下")]]
        v=self.parameters("扩展画布",fields+[color("bg","背景色","#ffffffff")])
        if v:
            self.ed.change(fx.expand(self.ed.rendered(),v["left"],v["top"],v["right"],v["bottom"],v["bg"]),[])

    def strip(self,horizontal,insert):
        im=self.ed.rendered()
        dim=im.height() if horizontal else im.width()
        box=self.box()
        start=box.y() if horizontal else box.x()
        length=box.height() if horizontal else box.width()
        if self.canvas.mask.isEmpty():
            start,length=dim//2,max(1,dim//10)
        fields=[number("start","起始像素",start,0,dim if insert else dim-1),number("length","条带宽度",length,1,32000)]
        if insert: fields.append(color("color","填充颜色","#ffffff"))
        v=self.parameters(("插入" if insert else "移除")+("水平" if horizontal else "垂直")+"条带",fields)
        if v:
            self.ed.change(fx.strip(im,horizontal,insert,v["start"],v["length"],v.get("color","transparent")),[])

    def rotate(self):
        if self.ed.session is None:
            from fastcapture.editor.edit_dialogs import RotationPreview
            active=getattr(self.ed,"rotation_preview",None)
            if active is None:
                active=self.ed.rotation_preview=RotationPreview(self.ed)
                active.show()
            active.raise_()
            active.setFocus()
            return
        def render(im,v):
            return fx.rotate(im,v["angle"],v["bg"],v["crop"])
        title="任意角度旋转"
        fields=[number("angle","角度 °",0,-360,360),color("bg","背景色","#00000000"),flag("crop","保持比例并裁去空角",False)]
        return self.transform_dialog(title,fields,render,rotation_grid=True)

    def effect_parameters(self,title,fields):
        from fastcapture.editor.edit_dialogs import StatusParameters
        bench=getattr(self.ed.session,"workbench",None)
        if bench and title!="任意角度旋转":
            return StatusParameters(bench,title,fields)
        return Parameters(self.ed,title,fields)

    def transform_dialog(self,title,fields,render,rotation_grid=False):
        dlg=self.effect_parameters(title,fields)
        dlg.restore_preset(title)
        values=self.preview_on_canvas(dlg,render,rotation_grid)
        if values is not None:
            Parameters.save_preset(title,values)
        return values

    def selection_effect(self,kind):
        ed,c=self.ed,self.canvas
        title="聚光灯" if kind=="spotlight" else "模糊 / 马赛克"
        if c.mask.isEmpty():
            ed.tool(getattr(c,"last_shape","select_rect"))
            self.pending_effect=kind
            ed.statusBar().showMessage(f"请框选{title}区域，按 Esc 取消。")
            c.setFocus()
            return
        mask=QPainterPath(c.mask)
        if kind=="spotlight":
            fields=[number("darkness","背景变暗 %",45,0,100),flag("gray","灰度背景",False),
                    number("blur","背景模糊",0,0,100),number("feather","边缘羽化",0,0,100)]
            self.transform_dialog(title,fields,lambda image,v:fx.spotlight(image,mask,v))
            return
        box=mask.boundingRect().toAlignedRect().intersected(ed.image.rect())
        fields=[("mode","方式","modes",(["平滑模糊","马赛克"],0)),number("intensity","强度",8,1,100)]
        def render(image,v):
            patch=fx.blur(image.copy(box),v["intensity"],v["mode"]=="马赛克")
            out=image.convertToFormat(fx.ARGB)
            with QPainter(out) as painter:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setClipPath(mask)
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
                painter.drawImage(box.topLeft(),patch)
            return out
        v=self.transform_dialog(title,fields,render)
        if v is not None:
            # Only the independent editing surface owns the blur toolbar button.
            ed.blur_action.setIconText("模糊"+str(v["intensity"]))

    def preview_on_canvas(self,dlg,render,rotation_grid=False):
        ed=self.ed
        return self.preview_surface(dlg,render,self.canvas,ed.rendered(),ed,lambda image:ed.change(image,[]),rotation_grid)

    @staticmethod
    def preview_surface(dlg,render,c,original,owner,commit,rotation_grid=False):
        # Both editor pages preview on their own canvas and commit once to the active page's undo history.
        old_pixmap=c.item.pixmap()
        old_scene=c.sceneRect()
        old_transform=c.transform()
        scroll_x,scroll_y=c.horizontalScrollBar(),c.verticalScrollBar()
        old_scroll=(scroll_x.value(),scroll_y.value())
        last_values=result=None
        error=QLabel()
        error.setTextFormat(Qt.TextFormat.PlainText)
        error.setWordWrap(True)
        dlg.layout().insertWidget(dlg.layout().count()-1,error)
        error.hide()
        def preview():
            nonlocal last_values,result
            values=dlg.values()
            if values==last_values:
                error.hide()
                return
            updated=render(original,values)
            if updated.isNull():
                raise ValueError("无法生成此尺寸的预览")
            c.item.setPixmap(QPixmap.fromImage(updated))
            frame=QRectF(updated.rect())
            if frame!=c.sceneRect():
                c.setSceneRect(frame)
                if c.fit_mode:
                    scale=min(1,max(.001,(c.viewport().width()-4)/frame.width()),max(.001,(c.viewport().height()-4)/frame.height()))
                    c.setTransform(QTransform.fromScale(scale,scale))
                    c.centerOn(frame.center())
            last_values,result=values,updated
            error.hide()
        timer=QTimer(dlg)
        timer.setSingleShot(True)
        timer.setInterval(100)
        def update_preview():
            try:
                preview()
            except Exception as ex:
                error.setText(str(ex))
                error.show()
        timer.timeout.connect(update_preview)
        dlg.valuesChanged.connect(lambda:timer.start())
        if dlg.isWindow():
            # Put the compact controls in the window corner with the least overlap with the selection.
            view=c.viewport()
            area=QRect(view.mapToGlobal(QPoint()),view.size()).intersected(view.screen().availableGeometry()).adjusted(8,8,-8,-8)
            selected=c.mapFromScene(c.mask.boundingRect() if not c.mask.isEmpty() else old_scene).boundingRect()
            selected.moveTopLeft(view.mapToGlobal(selected.topLeft()))
            # Account for the styled form and caption before choosing the preview corner.
            dlg.setScreen(view.screen())
            dlg.ensurePolished()
            if not dlg.testAttribute(Qt.WA_Resized):
                dlg.adjustSize()
            positions=[QPoint(x,y) for x in (area.left(),max(area.left(),area.right()-dlg.width()))
                       for y in (area.top(),max(area.top(),area.bottom()-dlg.height()))]
            def overlap(pos):
                hit=QRect(pos,dlg.size()).intersected(selected)
                return hit.width()*hit.height()
            screen_area=view.screen().availableGeometry()
            pos=min(positions,key=overlap)
            pos.setX(max(screen_area.left(),min(pos.x(),screen_area.right()-dlg.width()+1)))
            pos.setY(max(screen_area.top(),min(pos.y(),screen_area.bottom()-dlg.height()+1)))
            dlg.move(pos)
        movie=getattr(owner,"movie",None)
        playing=movie is not None and movie.state()==movie.MovieState.Running
        if playing: movie.setPaused(True)
        accepted=False
        c.rotation_grid=rotation_grid
        c.preview_active=True
        try:
            update_preview()
            if dlg.exec():
                timer.stop()
                preview()
                accepted=True
        finally:
            timer.stop()
            c.rotation_grid=False
            c.preview_active=False
            c.item.setPixmap(old_pixmap)
            c.setSceneRect(old_scene)
            c.setTransform(old_transform)
            scroll_x.setValue(old_scroll[0])
            scroll_y.setValue(old_scroll[1])
            c.viewport().update()
            if playing and owner.movie is movie: movie.setPaused(False)
            dlg.deleteLater()
        if accepted:
            commit(result)
            return last_values

    def commit_local(self,image):
        mask=self.canvas.mask
        self.ed.change(image if mask.isEmpty() else replace(self.ed.rendered(),mask,image),[])

    def apply_effect(self,kind,v):
        self.commit_local(fx.effect(self.ed.rendered(),kind,v))

    def adjust(self,kind):
        if kind in ("blur","spotlight"):
            return self.selection_effect(kind)
        if kind=="colors":
            fields=[number(k,title,0,-100,100) for k,title in [("brightness","亮度"),("contrast","对比度")]]
            fields += [number("gamma","伽马 ×100",100,10,500)]
            fields += [number(k,title,0,-255,255) for k,title in [("red","红"),("green","绿"),("blue","蓝")]]
            fields += [number("hue","色相 °",0,-180,180),number("saturation","饱和度",0,-100,100)]
        elif kind=="light":
            fields=[number("shadows","阴影",0,-100,100),number("highlights","高光",0,-100,100)]
        elif kind=="oil":
            fields=[number("radius","笔触半径",3,1,12)]
        elif kind=="sharpen":
            fields=[number("amount","锐化量 %",100,-100,500),number("radius","半径",2,1,6)]
        title={"colors":"调整颜色","light":"调整光照","oil":"油画","sharpen":"锐化 / USM"}[kind]
        mask=QPainterPath(self.canvas.mask)
        def render(image,v):
            out=fx.effect(image,kind,v)
            return out if mask.isEmpty() else replace(image,mask,out)
        self.transform_dialog(title,fields,render)

    def transparent(self):
        im=self.ed.rendered()
        key=im.pixelColor(self.box().topLeft())
        fields=[color("color","要移除的背景色",key.name()),number("tolerance","RGB 容差",0,0,255)]
        mask=QPainterPath(self.canvas.mask)
        def render(i,v):
            out=fx.transparent_color(i,QColor(v["color"]),v["tolerance"])
            return out if mask.isEmpty() else replace(i,mask,out)
        self.preview_on_canvas(self.effect_parameters("背景色转透明",fields),render)

    def clone(self):
        dlg=CloneDialog(self.ed.rendered(),self.ed)
        if dlg.exec() and dlg.view.undo:
            self.commit_local(dlg.view.image)
        dlg.deleteLater()

    def reflect(self):
        self.transform_dialog("倒影",[number("size","倒影高度 %",45,1,100),number("opacity","起始不透明度 %",60,0,100),
                 number("gap","间隔",0,0,1000),color("background","背景色","#00000000")],fx.reflection)

    def edges(self):
        fields=[number("border","边框宽度",1,0,1024),color("border_color","边框颜色","#202020"),
                number("depth","阴影偏移",5,0,200),number("soft","阴影柔化",3,0,100),number("darkness","阴影不透明度 %",50,0,100),
                number("tear","撕边深度",0,0,150),number("fade","渐隐宽度",0,0,500)]
        fields += [flag(k,title,True) for k,title in [("top","上边"),("right","右边"),("bottom","下边"),("left","左边")]]
        fields += [color("background","背景色","#00000000"),("file","水印图片","file",""),
                   choice("position","水印位置",fx.POSITIONS,8),number("size","水印宽度 %",25,1,100),
                   number("opacity","水印不透明度 %",65,0,100)]
        def render(i,v):
            path=Path(v["file"]) if v["file"] else None
            mark=watermark_file(path,path.stat().st_mtime_ns) if path else None
            return fx.edge(i,v,mark)
        self.transform_dialog("边缘效果与水印",fields,render)

    def label(self,stamp):
        fields=[("text","时间格式" if stamp else "题注","text","yyyy-MM-dd HH:mm:ss" if stamp else "{filename}"),
                ("font","字体","font","Microsoft YaHei UI"),number("size","字号（像素）",20,6,500),
                flag("bold","粗体",False),color("color","文字颜色","#ffffff" if stamp else "#111111"),
                number("margin","边距",8,0,500)]
        if stamp:
            fields += [choice("position","位置",fx.POSITIONS,8),flag("shadow","文字阴影",True)]
        else:
            fields += [choice("position","位置",["下方","上方"]),choice("align","文字对齐",["左对齐","居中","右对齐"],1),
                       color("background","背景色","#ffffff"),number("border","分隔线",1,0,100),color("border_color","线条颜色","#808080")]
        from PySide6.QtCore import QDateTime
        now=QDateTime.currentDateTime()
        def render(i,v):
            text=v["text"]
            if stamp:
                text=now.toString(text)
            else:
                for key,val in {"filename":self.ed.path.name if self.ed.path else "截图","date":now.date().toString("yyyy-MM-dd"),
                                "time":now.time().toString("HH:mm:ss"),"computer":node(),"user":getuser()}.items():
                    text=text.replace("{"+key+"}",val)
            return fx.label_image(i,text,v,stamp)
        self.transform_dialog("日期时间戳" if stamp else "题注 · 可用 {filename} {date} {time} {computer} {user}",fields,render)
