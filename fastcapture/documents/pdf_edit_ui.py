"""A page-content editor and a grouped PDF browsing surface."""
from fastcapture.ui.i18n import display_filter, tr
from collections import OrderedDict
import ctypes
import math
from pathlib import Path
from PySide6.QtCore import Qt, QPointF, QRect, QRectF, QSize, Signal
from PySide6.QtGui import QImage, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog,
    QFormLayout, QGraphicsItem, QGraphicsScene, QGraphicsView, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit,
    QSpinBox, QToolButton, QVBoxLayout)
from fastcapture.documents.document import flatten, load_file
from fastcapture.editor.editor import BROWSER_FILTER, OPEN_FILTER
from fastcapture.ui.icons import icon
from fastcapture.documents.pdf_content import (page_items, modify_object, page_command, painted_page, put_image, put_text, raw)
import pypdfium2 as pdfium
from fastcapture.documents.pdf_document import PdfSource
from fastcapture.ui.tool_buttons import compact_dialog, confirm_buttons


class PageView(QGraphicsView):
    step = Signal(int)

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.SmoothPixmapTransform)
        self.setBackgroundBrush(self.palette().window())
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.delta = 0

    def fit(self):
        if not self.sceneRect().isEmpty():
            self.fitInView(self.sceneRect().adjusted(-3,-3,3,3),Qt.KeepAspectRatio)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.fit()

    def wheelEvent(self,event):
        if event.modifiers() & Qt.ControlModifier:
            dy = event.angleDelta().y() or event.pixelDelta().y()
            self.scale(1.2 if dy>0 else 1/1.2,1.2 if dy>0 else 1/1.2)
        else:
            self.delta += event.angleDelta().y() or event.pixelDelta().y()*3
            steps = int(self.delta/120)
            self.delta -= steps*120
            if steps:
                self.step.emit(-steps)
        event.accept()


class SpreadPage(QGraphicsItem):
    def __init__(self, overview, index):
        super().__init__()
        self.overview, self.index = overview, index
        viewer = overview.viewer
        self.handle = overview.tile_document[index]
        self.box = QRectF(QPointF(),viewer.source.qt.pagePointSize(index))
        self.setFlag(QGraphicsItem.ItemUsesExtendedStyleOption)
        self.overlay = None
        if viewer.page_edited(index):
            # Keep original text at display resolution beneath pending browser pixel edits.
            from fastcapture.documents.pdf_document import difference
            self.overlay = difference(viewer.source.render(index),viewer.page_image(index))

    def boundingRect(self):
        return self.box

    def render_tile(self,size,clip):
        # Integer offsets keep glyphs on the same pixel grid on either side of a tile boundary.
        image = QImage(clip.size(),QImage.Format_RGB32)
        image.fill(Qt.white)
        address = ctypes.addressof(ctypes.c_char.from_buffer(image.bits()))
        bitmap = raw.FPDFBitmap_CreateEx(clip.width(),clip.height(),raw.FPDFBitmap_BGRx,address,image.bytesPerLine())
        if not bitmap:
            raise MemoryError("无法分配 PDF 显示区域")
        try:
            args = (bitmap,self.handle,-clip.x(),-clip.y(),size.width(),size.height(),0,raw.FPDF_ANNOT)
            raw.FPDF_RenderPageBitmap(*args)
            if self.handle.formenv:
                raw.FPDF_FFLDraw(self.handle.formenv,*args)
        finally:
            raw.FPDFBitmap_Destroy(bitmap)
        return image

    def paint(self,painter,option,widget=None):
        # Include monitor DPI and zoom. Render only visible device-pixel tiles, even at high magnification.
        scale = abs(painter.deviceTransform().m11())
        size = QSize(max(1,math.ceil(self.box.width()*scale)),max(1,math.ceil(self.box.height()*scale)))
        sx,sy = size.width()/self.box.width(),size.height()/self.box.height()
        visible = option.exposedRect.intersected(self.box)
        painter.fillRect(visible,Qt.white)
        cache = self.overview.tile_cache
        for y in range(max(0,int(visible.top()*sy)//512*512),math.ceil(visible.bottom()*sy),512):
            for x in range(max(0,int(visible.left()*sx)//512*512),math.ceil(visible.right()*sx),512):
                clip = QRect(x,y,min(512,size.width()-x),min(512,size.height()-y))
                if clip.isEmpty():
                    continue
                key = (self.index,size.width(),size.height(),x,y)
                if key not in cache:
                    cache[key] = self.render_tile(size,clip)
                    if len(cache)>48:
                        cache.popitem(last=False)
                cache.move_to_end(key)
                painter.drawImage(QRectF(x/sx,y/sy,clip.width()/sx,clip.height()/sy),cache[key])
        if self.overlay is not None:
            painter.drawImage(self.box,self.overlay)


class PageOverview(PageView):
    def __init__(self,viewer):
        super().__init__()
        self.viewer = viewer
        self.step.connect(lambda n:viewer.navigate(n*viewer.spread))
        self.tiles = []
        self.tile_cache = OrderedDict()
        self.group = None
        self.cached_source = None
        self.setDragMode(QGraphicsView.ScrollHandDrag)

    def rebuild(self):
        v = self.viewer
        start = v.page_index//v.spread*v.spread
        new_group = (start,v.spread)
        refit = self.cached_source is not v.source or self.group!=new_group
        if self.cached_source is not v.source:
            self.tile_cache.clear()
            self.tile_document = pdfium.PdfDocument(v.source.data)
            self.tile_document.init_forms()
        self.cached_source,self.group = v.source,new_group
        scene = self.scene()
        scene.clear()
        self.tiles.clear()
        cols = 2 if v.spread==4 else v.spread
        for offset,index in enumerate(range(start,min(start+v.spread,v.source.count))):
            size = v.source.qt.pagePointSize(index)
            page = SpreadPage(self,index)
            scene.addItem(page)
            factor = min(300/size.width(),380/size.height())
            page.setScale(factor)
            col,row = offset%cols,offset//cols
            page.setPos(col*312+(300-size.width()*factor)/2,row*415)
            box = page.sceneBoundingRect()
            color = self.palette().link().color() if index==v.page_index else self.palette().mid().color()
            scene.addRect(box,QPen(color,3 if index==v.page_index else 1))
            label = scene.addSimpleText(str(index+1))
            label.setBrush(self.palette().windowText())
            label.setPos(box.center().x()-label.boundingRect().width()/2,box.bottom()+2)
            self.tiles.append((box,index))
        self.setSceneRect(scene.itemsBoundingRect())
        if refit:
            self.fit()

    def page_scale(self):
        v = self.viewer
        item_box = next(box for box,i in self.tiles if i==v.page_index)
        return self.transform().m11()*item_box.width()/v.image.width()

    def run_zoom(self,label):
        # The browser toolbar and its shortcuts operate on the visible spread.
        if not self.tiles:
            return False
        if label in ("适应窗口","适应窗口大小"):
            self.fit()
        elif label=="适应宽度":
            factor = (self.viewport().width()-4)/(self.sceneRect().width()*self.transform().m11())
            self.scale(factor,factor)
        elif label in ("放大","缩小","实际大小") or (label.endswith("%") and label[:-1].isdigit()):
            current = self.page_scale()
            if label in ("放大","缩小"):
                target = current*(1.2 if label=="放大" else 1/1.2)
            else:
                target = 1 if label=="实际大小" else int(label[:-1])/100
            factor = max(.02,min(16,target))/current
            self.scale(factor,factor)
        else:
            return False
        self.viewer.status()
        return True

    def wheelEvent(self,event):
        if event.modifiers() & Qt.ControlModifier:
            delta = event.angleDelta().y() or event.pixelDelta().y()
            if delta:
                self.run_zoom("放大" if delta>0 else "缩小")
            event.accept()
        else:
            super().wheelEvent(event)

    def hit(self,event):
        point = self.mapToScene(event.position().toPoint())
        return next((i for box,i in self.tiles if box.contains(point)),None)

    def mousePressEvent(self,event):
        index = self.hit(event)
        if index is not None and event.button()==Qt.LeftButton:
            self.viewer.navigate(index-self.viewer.page_index)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self,event):
        index = self.hit(event)
        if index is not None and event.button()==Qt.LeftButton:
            self.viewer.navigate(index-self.viewer.page_index)
            self.viewer.open_draw()


class ObjectCanvas(PageView):
    def __init__(self,editor):
        super().__init__()
        self.editor = editor
        self.press = None
        self.border = self.handle = None
        self.resizing = False
        self.step.connect(editor.turn_page)

    def show_page(self,image,space):
        self.scene().clear()
        self.border = self.handle = None
        self.press = None
        item = self.scene().addPixmap(QPixmap.fromImage(image))
        from PySide6.QtGui import QTransform
        item.setTransform(QTransform.fromScale(space.width/image.width(),space.height/image.height()))
        item.setTransformationMode(Qt.SmoothTransformation)
        self.setSceneRect(0,0,space.width,space.height)
        self.fit()

    def mark(self,rect):
        if self.border is not None:
            self.scene().removeItem(self.border)
            self.scene().removeItem(self.handle)
            self.border = self.handle = None
        if rect is not None:
            pen = QPen(self.palette().link().color())
            pen.setCosmetic(True)
            pen.setStyle(Qt.DashLine)
            self.border = self.scene().addRect(rect,pen)
            self.handle = self.scene().addRect(-3,-3,6,6,pen,self.palette().highlight())
            self.handle.setFlag(QGraphicsItem.ItemIgnoresTransformations)
            self.handle.setPos(rect.bottomRight())

    def mousePressEvent(self,event):
        if event.button()!=Qt.LeftButton:
            return super().mousePressEvent(event)
        point = self.mapToScene(event.position().toPoint())
        if not self.sceneRect().contains(point):
            return
        editor = self.editor
        if editor.mode!="move":
            editor.place(point)
            return
        self.resizing = (editor.selected is not None and not editor.selected.rect.isEmpty() and
                         (self.mapFromScene(editor.selected.rect.bottomRight())-event.position().toPoint()).manhattanLength()<=7)
        if self.resizing:
            self.press=point
            return
        item = next((x for x in reversed(editor.items) if x.rect.adjusted(-1,-1,1,1).contains(point)),None)
        editor.select(item)
        self.press = point if item else None

    def mouseMoveEvent(self,event):
        if self.press is not None and self.border is not None:
            delta=self.mapToScene(event.position().toPoint())-self.press
            rect=self.editor.selected.rect
            if self.resizing:
                updated=QRectF(rect.topLeft(),QSizeF(max(1,rect.width()+delta.x()),max(1,rect.height()+delta.y())))
                self.border.setRect(updated)
                self.handle.setPos(updated.bottomRight())
            else:
                self.border.setPos(delta)
                self.handle.setPos(rect.bottomRight()+delta)

    def mouseReleaseEvent(self,event):
        if self.press is not None:
            delta = self.mapToScene(event.position().toPoint())-self.press
            self.press = None
            if self.resizing and delta.manhattanLength()>1:
                e=self.editor
                size=QSizeF(max(1,e.selected.rect.width()+delta.x()),max(1,e.selected.rect.height()+delta.y()))
                e.execute(lambda:modify_object(e.source.data,e.page,e.selected,size=size))
            elif delta.manhattanLength()>1:
                self.editor.move_object(delta)
            elif self.border is not None:
                self.border.setPos(0,0)

    def mouseDoubleClickEvent(self,event):
        self.press = None
        if self.editor.selected:
            self.editor.replace()


class PdfContentEditor(QDialog):
    def __init__(self,viewer,source):
        super().__init__(viewer.window())
        self.setWindowTitle(tr("PDF 编辑")+" · "+(viewer.path.name if viewer.path else tr("新文档")))
        self.setWindowFlag(Qt.WindowMaximizeButtonHint)
        # Leave the capture panel and browser available while this document has staged edits.
        self.setWindowModality(Qt.NonModal)
        self.resize(viewer.window().size().boundedTo(viewer.screen().availableGeometry().size()))
        self.setScreen(viewer.screen())
        self.source = source
        self.page = viewer.page_index
        self.original = source.data
        self.undo, self.redo = [], []
        self.mode = "move"
        self.selected = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)
        tools = QHBoxLayout()
        tools.setSpacing(0)
        layout.addLayout(tools)
        self.buttons = {}
        def button(title,glyph,fn):
            b = QToolButton()
            b.setText(title)
            b.setIcon(icon(glyph))
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            b.clicked.connect(fn)
            tools.addWidget(b)
            self.buttons[title]=b
            return b
        for title,glyph,mode in (("选择","move","move"),("文字","text","text"),("图片","open","image")):
            button(title,glyph,lambda checked=False,m=mode:self.tool(m)).setCheckable(True)
        button("替换","draw",self.replace)
        button("删除对象","close",self.delete_object)
        button("撤销","undo",lambda:self.history(False))
        button("重做","redo",lambda:self.history(True))
        tools.addStretch()
        row = QHBoxLayout()
        row.setSpacing(0)
        layout.addLayout(row)
        tools = row
        for title,glyph,cmd in (("空白页","region","blank"),("插入文件","open","insert"),("前移","prev","left"),
                                ("后移","next","right"),("旋转页","rotate","rotate"),("删除页","close","delete")):
            button(title,glyph,lambda checked=False,c=cmd:self.pages(c))
        row.addStretch()
        self.canvas = ObjectCanvas(self)
        layout.addWidget(self.canvas,1)
        footer = QHBoxLayout()
        self.pager = QSpinBox()
        self.pager.setKeyboardTracking(False)
        self.pager.valueChanged.connect(lambda n:self.turn_page(n-1-self.page))
        footer.addWidget(self.pager)
        self.note = QLabel()
        footer.addWidget(self.note,1)
        buttons = confirm_buttons(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("应用到文档")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        footer.addWidget(buttons)
        layout.addLayout(footer)
        for key,fn in (("Ctrl+Z",lambda:self.history(False)),("Ctrl+Y",lambda:self.history(True)),
                       ("Delete",self.delete_object),("PgUp",lambda:self.turn_page(-1)),("PgDown",lambda:self.turn_page(1))):
            QShortcut(QKeySequence(key),self,activated=fn)
        self.refresh()

    def refresh(self):
        self.space,self.items = page_items(self.source.data,self.page)
        self.canvas.show_page(self.source.render(self.page),self.space)
        self.pager.blockSignals(True)
        self.pager.setRange(1,self.source.count)
        self.pager.setSuffix(f" / {self.source.count} 页")
        self.pager.setValue(self.page+1)
        self.pager.blockSignals(False)
        self.buttons["撤销"].setEnabled(bool(self.undo))
        self.buttons["重做"].setEnabled(bool(self.redo))
        self.buttons["前移"].setEnabled(self.page>0)
        self.buttons["后移"].setEnabled(self.page+1<self.source.count)
        self.buttons["删除页"].setEnabled(self.source.count>1)
        self.tool("move")
        self.select(None)

    def select(self,item):
        self.selected = item
        self.canvas.mark(item.rect if item else None)
        self.buttons["替换"].setEnabled(bool(item and item.kind in (raw.FPDF_PAGEOBJ_TEXT,raw.FPDF_PAGEOBJ_IMAGE)))
        self.buttons["删除对象"].setEnabled(item is not None)
        self.note.setText((item.text[:60] or tr("拖动可移动对象，拖右下角可调整尺寸")) if item else tr("双击文字或图片可替换，滚轮翻页"))

    def turn_page(self,delta):
        target = max(0,min(self.source.count-1,self.page+delta))
        if target!=self.page:
            self.page=target
            self.refresh()

    def tool(self,mode):
        self.mode=mode
        for name,key in (("选择","move"),("文字","text"),("图片","image")):
            self.buttons[name].setChecked(key==mode)
        self.canvas.viewport().setCursor(Qt.ArrowCursor if mode=="move" else Qt.CrossCursor)
        if mode!="move":
            self.note.setText(tr("点击页面选择插入位置"))

    def record(self,data,index):
        source = PdfSource(data)
        self.undo.append((self.source.data,self.page))
        while len(self.undo)>1 and (len(self.undo)>20 or sum(len(x[0]) for x in self.undo)>128*1024*1024):
            self.undo.pop(0)
        self.redo.clear()
        self.source,self.page=source,index
        self.refresh()

    def history(self,redo):
        stack,dest = (self.redo,self.undo) if redo else (self.undo,self.redo)
        if stack:
            data,index = stack.pop()
            dest.append((self.source.data,self.page))
            self.source,self.page = PdfSource(data),index
            self.refresh()

    def execute(self,operation,index=None):
        try:
            self.record(operation(),self.page if index is None else index)
        except Exception as exc:
            QMessageBox.warning(self,tr("PDF 编辑失败"),str(exc))

    def move_object(self,delta):
        if self.selected:
            self.execute(lambda:modify_object(self.source.data,self.page,self.selected,(delta.x(),delta.y())))

    def delete_object(self):
        if self.selected:
            self.execute(lambda:modify_object(self.source.data,self.page,self.selected))

    def pages(self,cmd):
        other = None
        if cmd=="insert":
            path,_ = QFileDialog.getOpenFileName(self,tr("插入 PDF 或图片"),"",display_filter(BROWSER_FILTER))
            if not path:return
            try:
                if Path(path).suffix.lower()==".pdf":
                    other = PdfSource(path).data
                else:
                    image = flatten(*load_file(Path(path)))
                    w,h = self.space.width,self.space.height
                    scale = min(w/image.width(),h/image.height())
                    size = QSizeF(image.size())*scale
                    rect = QRectF((w-size.width())/2,(h-size.height())/2,size.width(),size.height())
                    other = painted_page(w,h,lambda p:p.drawImage(rect,image))
            except Exception as exc:
                QMessageBox.warning(self,"无法插入文件",str(exc))
                return
        new_index = self.page + {"left":-1,"right":1,"blank":1,"insert":1}.get(cmd,0)
        if cmd=="delete":
            new_index = min(self.page,self.source.count-2)
        self.execute(lambda:page_command(self.source.data,self.page,cmd,other),new_index)

    def replace(self):
        item=self.selected
        if item and item.kind in (raw.FPDF_PAGEOBJ_TEXT,raw.FPDF_PAGEOBJ_IMAGE):
            self.place(item.rect.topLeft(),item)

    def place(self,point,item=None):
        text_mode = item.kind==raw.FPDF_PAGEOBJ_TEXT if item else self.mode=="text"
        if text_mode:
            dlg = QDialog(self)
            dlg.setWindowTitle(tr("编辑文字" if item else "插入文字"))
            form=QFormLayout(dlg)
            compact_dialog(form)
            field=QPlainTextEdit()
            field.setPlainText(item.text if item else "")
            form.addRow(field)
            size=QDoubleSpinBox()
            size.setRange(1,1000)
            size.setValue(item.size if item else 14)
            form.addRow(tr("字号（pt）"),size)
            ok=confirm_buttons(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
            ok.accepted.connect(dlg.accept)
            ok.rejected.connect(dlg.reject)
            form.addRow(ok)
            if not dlg.exec():return
            text=field.toPlainText()
            if not text:
                if item:self.delete_object()
                return
            origin=item.origin if item else (point.x(),point.y()+size.value())
            self.execute(lambda:put_text(self.source.data,self.page,text,origin,size.value(),item))
        else:
            path,_=QFileDialog.getOpenFileName(self,tr("选择图片"),"",display_filter(OPEN_FILTER))
            if not path:return
            try:
                image=flatten(*load_file(Path(path)))
            except Exception as exc:
                QMessageBox.warning(self,"无法读取图片",str(exc))
                return
            scale=min(self.space.width*.4/image.width(),self.space.height*.4/image.height(),1)
            rect=item.rect if item else QRectF(point,QSizeF(image.size())*scale)
            self.execute(lambda:put_image(self.source.data,self.page,image,rect,item))

