"""Freeze the desktop in physical pixels and select across per-monitor Qt overlays."""
from fastcapture.ui.i18n import tr
from PySide6.QtCore import Qt, QPoint, QRect, QRectF, QTimer, QObject, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPolygon, QTransform, QPainterPath, QPixmap
from fastcapture.editor.canvas import paint_selection
from math import gcd
from fastcapture.capture.freehand import freehand_path
from PySide6.QtWidgets import QApplication, QWidget, QLabel, QHBoxLayout
from time import monotonic
import fastcapture.integrations.windows as windows

def desktop():
    displays = windows.monitors()
    tiles = []
    area = QRect()
    for screen in QApplication.screens():
        pix = screen.grabWindow(0)
        image = pix.toImage()
        if image.isNull():
            raise RuntimeError(f"无法读取屏幕 {screen.name()}")
        image.setDevicePixelRatio(1)
        bounds = displays.get(screen.name().lower(), QRect(screen.geometry().topLeft(), image.size()))
        tiles.append((screen, bounds, image))
        area = area.united(bounds)
    if area.isEmpty():
        raise RuntimeError("没有可捕获的显示器")
    full = QImage(area.size(), QImage.Format.Format_RGB32)
    full.fill(Qt.GlobalColor.black)
    with QPainter(full) as painter:
        for _, bounds, image in tiles:
            painter.drawImage(bounds.translated(-area.topLeft()), image)
    return full, area, tiles

def ratio_rect(start,pos,area,ratio):
    if start is None or start==pos:
        return QRect()
    dx,dy=pos.x()-start.x(),pos.y()-start.y()
    rw,rh=ratio
    common=gcd(rw,rh)
    rw,rh=rw//common,rh//common
    avail_w=(area.right()-start.x() if dx>=0 else start.x()-area.left())+1
    avail_h=(area.bottom()-start.y() if dy>=0 else start.y()-area.top())+1
    limit=min(avail_w/rw,avail_h/rh)
    scale=min(limit,max((abs(dx)+1)/rw,(abs(dy)+1)/rh))
    # Common presets use exact pixel multiples. Large coprime custom values still drag smoothly.
    if max(rw,rh)<=32:
        if limit<1:
            return QRect()
        scale=max(1,min(round(scale),int(limit)))
    w,h=max(1,round(rw*scale)),max(1,round(rh*scale))
    return QRect(start.x() if dx>=0 else start.x()-w+1,start.y() if dy>=0 else start.y()-h+1,w,h)

def position_tool_hint(overlay,box,anchor):
    # Qt global positions are logical coordinates even on a mixed-DPI desktop.
    if anchor is None:
        box.moveCenter(overlay.rect().center())
    else:
        local=overlay.mapFromGlobal(anchor)
        if not overlay.rect().contains(local):
            return False
        box.moveTo(max(0,min(local.x()-box.width()//2,overlay.width()-box.width())),
                   max(0,min(local.y(),overlay.height()-box.height())))
    return True


class Selection(QObject):
    finished = Signal(object)
    def __init__(self, mode, snapshot, size=(800, 600), *, hint_anchor=None):
        super().__init__()
        self.mode = "window" if mode=="object" else mode
        self.image, self.area, tiles = snapshot
        self.tiles = tiles
        self.fixed_size = size
        self.hint_anchor = hint_anchor
        if mode=="fixed" and (size[0]>self.area.width() or size[1]>self.area.height()):
            raise ValueError("固定区域大于桌面，请在固定大小菜单中减小宽度或高度。")
        self.free_cache=None
        self.start = None
        self.pos = windows.cursor()
        self.points = []
        self.done = False
        self.layers = [Overlay(self, screen, bounds, image) for screen, bounds, image in tiles]
        if self.mode in ("window","scroll"):
            # Cache desktop Z order before showing our window selection overlay.
            self.candidates=[(hwnd,windows.bounds(hwnd)) for hwnd,_ in windows.visible_windows(include_untitled=self.mode=="window")]
        if self.mode=="window":
            from concurrent.futures import ThreadPoolExecutor
            self.candidates=[(h,r) for h,r in self.candidates if windows.picker_window(h)]
            self.worker=ThreadPoolExecutor(max_workers=2)
            self.snapshots={}
            self.root=None
            self.window_box=self.combined=self.fallback=QRect()
            self.last_point=None
            self.pending=[]
            self.confirm_deadline=None
            self.over_window=False
            self.poll=QTimer(self,interval=30)
            self.poll.timeout.connect(self.check_object)
            self.update_object()
            self.poll.start()
        for layer in self.layers:
            layer.show()
            layer.raise_()
        active = next((l for l in self.layers if l.bounds.contains(self.pos)), self.layers[0])
        active.activateWindow()
        active.setFocus()

    def selection(self):
        if self.mode=="window":
            return (self.combined or self.fallback) if self.over_window else QRect()
        if self.mode=="scroll":
            self.hover_root=next((hwnd for hwnd,rect in self.candidates if rect.contains(self.pos)),None)
            _,viewport=windows.scroll_viewport(self.hover_root,self.pos)
            return viewport.intersected(self.area)
        if self.mode == "fixed":
            w,h=self.fixed_size
            return QRect(max(self.area.left(),min(self.pos.x(),self.area.right()-w+1)),
                         max(self.area.top(),min(self.pos.y(),self.area.bottom()-h+1)),w,h)
        if self.mode=="ratio":
            return ratio_rect(self.start,self.pos,self.area,self.fixed_size)
        if self.mode == "free":
            return QPolygon(self.points).boundingRect()
        return QRect(self.start, self.pos).normalized() if self.start is not None else QRect()

    def refresh(self):
        self.free_cache=None
        if self.mode=="window":
            self.update_object()
        for layer in self.layers:
            layer.update()

    def update_object(self):
        if self.confirm_deadline is not None or self.done:
            return
        root,whole=next(((h,r) for h,r in self.candidates if r.contains(self.pos)),(None,QRect()))
        self.over_window=bool(root)
        if not root:
            self.last_point=None
            return
        if root!=self.root:
            # A new top-level window starts a new group, even when returning to a visited window.
            self.root=root
            self.window_box=whole.intersected(self.area)
            self.client=windows.client_bounds(root)
            scale=next((screen.devicePixelRatio() for screen,box,_ in self.tiles if box.contains(self.pos)),1)
            self.margin=max(4,round(7*scale))
            self.chrome=windows.picker_chrome(root,whole,self.client,self.margin)
            self.combined=QRect()
            self.fallback=self.window_box
            self.last_point=None
            self.pending=[]
            if root not in self.snapshots:
                self.snapshots[root]=self.worker.submit(windows.accessible_targets,root)
        point=QPoint(self.pos)
        if point==self.last_point or self.combined==self.window_box:
            return
        self.last_point=point
        if (any(band.contains(point) for band in self.chrome) or
            (point.y()<whole.top()+self.margin*12 and windows.caption_hit(root,point))):
            self.combined=self.window_box
            self.pending.clear()
            return
        # Keep all delivered mouse positions until UI Automation is ready, including a fast pass
        # over a windowless control and a click before the provider returns.
        child,_=windows.scroll_viewport(root,point)
        native=windows.bounds(child).intersected(self.window_box) if child and child!=root else QRect()
        self.pending.append((point,native))
        self.fallback=native
        self.check_object()

    def check_object(self):
        if self.done or not self.root:
            return
        future=self.snapshots[self.root]
        expired=self.confirm_deadline is not None and monotonic()>=self.confirm_deadline
        if self.pending and (future.done() or expired):
            objects=future.result() if future.done() else []
            for point,native in self.pending:
                candidate=QRect()
                container=QRect()
                for box,kind in objects:
                    top_menu=kind==3 and box.top()<=self.client.top()+self.margin*10
                    if kind==2 or top_menu:
                        if box.adjusted(-self.margin,-self.margin,self.margin,self.margin).contains(point):
                            self.combined=self.window_box
                            break
                    elif box.contains(point):
                        if kind and candidate.isEmpty():
                            candidate=box
                        elif not kind and container.isEmpty():
                            container=box
                if self.combined==self.window_box:
                    break
                # A native hosting widget can cover all the windowless controls beneath it.
                # Only add it when it is a more precise hit or exposes no smaller object.
                if native and ((candidate and candidate.contains(native)) or
                               (not candidate and not any(k and r!=native and native.contains(r) for r,k in objects))):
                    candidate=native
                candidate=candidate.intersected(self.window_box)
                # Blank client backgrounds may be entire panes. Keep them as a fallback so crossing
                # the gap between controls doesn't absorb the rest of the window into the selection.
                self.fallback=candidate or container.intersected(self.window_box) or native or self.window_box
                if candidate and candidate!=self.window_box and candidate!=self.client:
                    self.combined=self.combined.united(candidate)
            self.pending.clear()
            for layer in self.layers:
                layer.update()
        if self.confirm_deadline is not None and not self.pending:
            self.finish()

    def free_path(self):
        if self.free_cache is None:
            self.free_cache=freehand_path(self.points)
        return self.free_cache

    def event_position(self,event):
        # Map the delivered pointer event to captured pixels, including mixed-DPI displays.
        pos=event.globalPosition()
        for screen,bounds,_ in self.tiles:
            geometry=screen.geometry()
            if geometry.contains(pos.toPoint()):
                x=round((pos.x()-geometry.x())*bounds.width()/geometry.width())
                y=round((pos.y()-geometry.y())*bounds.height()/geometry.height())
                return bounds.topLeft()+QPoint(min(x,bounds.width()-1),min(y,bounds.height()-1))
        return windows.cursor()

    def finish(self, cancel=False):
        if self.done:
            return
        if self.mode=="window" and not cancel and self.over_window and self.pending:
            if self.confirm_deadline is None:
                self.confirm_deadline=monotonic()+1.2
            return
        self.done = True
        if self.mode=="window":
            # Commit the rectangle actually highlighted at the click, even if focus subsequently moves.
            self.poll.stop()
            self.worker.shutdown(wait=False,cancel_futures=True)
        for layer in self.layers:
            layer.hide()
            layer.deleteLater()
        if cancel:
            self.finished.emit(None)
            return
        # Resolve the native window after overlays disappear from hit testing.
        QTimer.singleShot(80, self.resolve)

    def resolve(self):
        b = self.selection()
        target_info=None
        if self.mode=="scroll":
            # Activate the highlighted window before reading frame one: the frozen desktop
            # may still contain another window over part of the chosen content.
            root=self.hover_root
            if not root:
                self.finished.emit(None)
                return
            from ctypes import wintypes
            windows.user.SetForegroundWindow(wintypes.HWND(root))
            windows.dwm.DwmFlush()
            if windows.window_under(self.pos)!=root:
                self.finished.emit(None)
                return
            target,b=windows.scroll_viewport(root,self.pos)
            target_info=(root,target,QPoint(self.pos))
        if self.mode=="manualscroll" and max(b.width(),b.height())<=5:
            b = windows.client_bounds(windows.window_under(self.pos,True))
        if self.mode in ("pick", "magnify"):
            b = QRect(self.pos.x(), self.pos.y(), 1, 1) if self.mode == "pick" else QRect(self.pos.x()-40, self.pos.y()-40, 81, 81)
        b = b.intersected(self.area)
        if b.isEmpty():
            self.finished.emit(None)
            return
        source,origin=self.image,self.area
        if target_info:
            try:
                source,origin,_=desktop()
            except RuntimeError:
                self.finished.emit(None)
                return
        image = source.copy(b.translated(-origin.topLeft()))
        if self.mode == "free":
            mask = QImage(image.size(), QImage.Format.Format_ARGB32_Premultiplied)
            mask.fill(Qt.GlobalColor.transparent)
            with QPainter(mask) as p:
                p.setClipPath(self.free_path().translated(-b.x(),-b.y()))
                p.drawImage(0, 0, image)
            image = mask
        self.finished.emit((image,b,target_info) if target_info else (image,b))

class Overlay(QWidget):
    def __init__(self, selection, screen, bounds, image):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.s, self.bounds, self.image = selection, bounds, image
        self.setScreen(screen)
        self.setGeometry(screen.geometry())
        if selection.mode!="window":
            self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)

    def local(self, point):
        diff = point - self.bounds.topLeft()
        return QPoint(round(diff.x()*self.width()/self.bounds.width()), round(diff.y()*self.height()/self.bounds.height()))

    def paintEvent(self, event):
        s = self.s
        with QPainter(self) as p:
            p.drawImage(self.rect(), self.image)
            p.fillRect(self.rect(), QColor(8, 21, 24, 65))
            b = s.selection()
            if b.isValid():
                dest = QRect(self.local(b.topLeft()), self.local(b.bottomRight())).normalized()
                p.save()
                if s.mode == "free":
                    transform=QTransform.fromScale(self.width()/self.bounds.width(),self.height()/self.bounds.height())
                    transform.translate(-self.bounds.x(),-self.bounds.y())
                    path=transform.map(s.free_path())
                else:
                    path=QPainterPath()
                    path.addRect(QRectF(dest))
                p.setClipPath(path)
                p.drawImage(self.rect(), self.image)
                p.restore()
                paint_selection(p,path,tint=True)
            v = self.local(s.pos)
            p.setPen(self.palette().link().color())
            if s.mode!="window":
                p.drawLine(v.x(), 0, v.x(), self.height())
                p.drawLine(0, v.y(), self.width(), v.y())
            # Only the pointer's capture display draws the default hint on a multi-monitor desktop.
            if s.hint_anchor is None and not self.bounds.contains(s.pos):
                return
            hint = {"window":"移动合并控件 · 菜单栏或标题栏选整窗 · 单击确认", "pin":"框选区域 · 松开贴到桌面", "pick":"点击取色", "magnify":"点击放大此处",
                    "fixed":"点击放置固定区域", "ratio":tr("按 {ratio} 拖动框选").format(ratio=f"{s.fixed_size[0]}∶{s.fixed_size[1]}"),
                    "free":"按住鼠标勾选轮廓", "scroll":"单击要滚动的窗口 · 到底自动完成",
                    "manualscroll":"选区内向下滚动，停顿 4 秒或按 Esc 完成",
                    "ocr":"框选文字 · 松开后识别原文", "translate":"框选文字 · 松开后翻译"}.get(s.mode,"拖动选择区域")
            text = tr(hint) + "   ·   " + tr("Esc 取消")
            if b.isValid(): text += f"    {b.width()} × {b.height()} px"
            box = p.fontMetrics().boundingRect(text).adjusted(-9,-6,9,6)
            if not position_tool_hint(self,box,s.hint_anchor):
                return
            p.fillRect(box,self.palette().button().color())
            p.setPen(self.palette().buttonText().color())
            p.drawText(box, Qt.AlignmentFlag.AlignCenter,text)

    def mousePressEvent(self,e):
        if e.button() == Qt.MouseButton.RightButton:
            self.s.finish(True)
        elif e.button() == Qt.MouseButton.LeftButton:
            self.s.start = self.s.pos = self.s.event_position(e)
            self.s.points = [self.s.pos]
            self.s.refresh()

    def mouseMoveEvent(self,e):
        self.s.pos = self.s.event_position(e)
        if self.s.mode == "free" and self.s.start is not None:
            self.s.points.append(self.s.pos)
        self.s.refresh()

    def mouseReleaseEvent(self,e):
        if e.button() == Qt.MouseButton.LeftButton and self.s.start is not None:
            self.s.pos = self.s.event_position(e)
            if self.s.mode=="window":
                self.s.update_object()
            if self.s.mode=="free" and self.s.points[-1]!=self.s.pos:
                self.s.points.append(self.s.pos)
                self.s.free_cache=None
            self.s.finish()

    def keyPressEvent(self,e):
        if e.key() == Qt.Key.Key_Escape:
            self.s.finish(True)

def _rows(image):
    """Keep every scanline. Small differences between text rows carry alignment information."""
    width = min(256,image.width())
    scaled = image.scaled(width,image.height(),Qt.AspectRatioMode.IgnoreAspectRatio,
                          Qt.TransformationMode.SmoothTransformation).convertToFormat(QImage.Format.Format_Grayscale8)
    data = bytes(scaled.constBits())
    stride = scaled.bytesPerLine()
    margin = min(4,width//12)
    return [data[y*stride+margin:y*stride+width-margin] for y in range(image.height())]


def scroll_alignment(previous,current):
    """Measure displacement, a verified splice row, and the height of moving content."""
    from collections import Counter,defaultdict
    h = previous.height()
    if h<32 or previous.size()!=current.size():
        return None
    if previous==current:
        return 0,0,h
    old,new = _rows(previous),_rows(current)
    if old==new:
        return 0,0,h
    minimum = max(16,h//10)
    positions = defaultdict(list)
    for y,row in enumerate(old):
        positions[row].append(y)
    frequency = Counter(new)
    votes = Counter()
    for y,row in enumerate(new):
        ys = positions.get(row)
        if not ys or max(len(ys),frequency[row])>16:
            continue
        weight = 1/max(len(ys),frequency[row])
        for previous_y in ys:
            shift = previous_y-y
            if 0<shift<=h-minimum:
                votes[shift] += weight
    matches = []
    for shift,_ in votes.most_common(16):
        count = h-shift
        # Find a continuous matching band. A seam inside it excludes fixed headers and footers.
        start = 0
        best = (0,0,0)
        for row in range(count+1):
            if row<count and old[row+shift]==new[row]:
                continue
            if row-start>=minimum:
                unique = len(set(new[start:row]))
                if unique>=3:
                    score = sum(1/max(1,frequency[line]) for line in new[start:row])
                    best = max(best,(score,row-start,(row+start)//2))
            start = row+1
        if best[0]>=2:
            matches.append((best[0],votes[shift],shift,best[2],min(h,shift+best[1])))
    matches.sort(reverse=True)
    if not matches:
        return None
    if len(matches)>1 and matches[1][0]>=matches[0][0]*.94 and matches[1][1]>=matches[0][1]*.94:
        return None
    return matches[0][2:]

def match_scroll(previous,current):
    match=scroll_alignment(previous,current)
    return match[:2] if match is not None else None

def overlap(previous,current):
    match = match_scroll(previous,current)
    return match[0] if match is not None else None


class ScrollHint(QWidget):
    def __init__(self, box, first, manual):
        flags = Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus
        super().__init__(None, flags)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setStyleSheet("background:palette(button);color:palette(window-text);border:1px solid black;")
        row = QHBoxLayout(self)
        row.setContentsMargins(6,3,6,3)
        self.thumbnail, self.message = QLabel(), QLabel()
        row.addWidget(self.thumbnail)
        row.addWidget(self.message)
        self.manual = manual
        self.refresh(first,first.height())
        # Center the progress hint on the display containing the largest part of the capture.
        monitors = windows.monitors()
        screens = [(s,monitors.get(s.name().lower(),s.geometry())) for s in QApplication.screens()]
        def visible_area(entry):
            part=entry[1].intersected(box)
            return part.width()*part.height()
        screen,physical=max(screens,key=visible_area)
        self.setScreen(screen)
        area=box.intersected(physical)
        geom=screen.geometry()
        scale=geom.width()/physical.width()
        self.adjustSize()
        self.resize(min(self.width(),max(1,round(area.width()*scale))),self.height())
        self.move(geom.center()-self.rect().center())
        self.show()
        import ctypes
        import sys
        self.excluded = (sys.getwindowsversion().build >= 19041 and
                         windows.user.SetWindowDisplayAffinity(ctypes.c_void_p(int(self.winId())),0x11))

    def refresh(self,image,height):
        self.thumbnail.setPixmap(QPixmap.fromImage(image.scaled(52,36,Qt.KeepAspectRatio,Qt.SmoothTransformation)))
        instruction="向下滚动 · Esc 完成" if self.manual else "到底自动完成 · Esc 停止并保留"
        self.message.setText(f"滚动截图  {image.width()} × {height} px\n{instruction}")

class ScrollJob(QObject):
    finished = Signal(object,str)
    progress = Signal(int)

    def __init__(self,first,bounds,manual=False,target_info=None):
        super().__init__()
        self.parts = [first]
        self.last,self.bounds = first,bounds
        self.point = bounds.center()
        if target_info:
            self.root,self.target,clicked = target_info
            if bounds.contains(clicked):
                self.point = clicked
        else:
            self.target = windows.window_under(self.point,True)
            self.root = windows.window_under(self.point)
        self.initial_bounds=windows.bounds(self.root)
        self.detents=1
        self.step_limit=80
        self.recovering=False
        self.hint=None
        self.escape=QTimer(self,interval=25)
        self.escape.timeout.connect(self.check_escape)
        self.height = first.height()
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.sample)
        self.pending = None
        self.ticks = self.steps = self.stalls = 0
        self.use_input = False
        self.original_cursor = None
        self.done = False
        self.manual = manual
        self.last_motion = monotonic()

    def advance(self):
        if self.done:
            return
        if min(self.bounds.height(),self.bounds.width())<32:
            self.complete("选区过小，请框选至少 32 × 32 像素的内容区。")
            return
        if not self.target or not self.target_visible():
            self.complete("目标窗口已移动或被遮挡")
            return
        if self.hint is None:
            self.hint=ScrollHint(self.bounds,self.last,self.manual)
            windows.user.GetAsyncKeyState(0x1B)
            self.escape.start()
        if self.manual:
            self.timer.start(100)
            return
        if self.use_input:
            if self.original_cursor is None:
                self.original_cursor = windows.cursor()
                windows.user.SetCursorPos(self.point.x(),self.point.y())
            if windows.cursor()!=self.point or not windows.wheel_input(self.detents):
                self.complete("目标窗口未继续滚动，已保留捕获内容。",keep_first=True)
                return
        elif not windows.scroll_down(self.target,self.point,self.detents):
            self.use_input = True
            self.advance()
            return
        self.pending = None
        self.ticks = 0
        self.timer.start(160)

    def target_visible(self):
        return windows.window_under(self.point)==self.root and windows.bounds(self.root)==self.initial_bounds

    def check_escape(self):
        # Catch a short tap between animation samples while another window has keyboard focus.
        if windows.user.GetAsyncKeyState(0x1B) & 0x8001:
            self.complete("已按 Esc 停止",keep_first=True)

    def sample(self):
        try:
            if windows.user.GetAsyncKeyState(0x1B) & 0x8000 or (self.manual and windows.user.GetAsyncKeyState(0x0D)&0x8000):
                self.complete("已手动结束",keep_first=True)
                return
            if not self.target_visible():
                self.complete("目标窗口已被遮挡")
                return
            # Earlier Windows 10 releases cannot exclude a visible hint from desktop captures.
            if self.hint and not self.hint.excluded:
                self.hint.hide()
                windows.dwm.DwmFlush()
            frame = self.read_region()
            if self.hint and not self.hint.isVisible():
                self.hint.show()
            self.ticks += 1
            if self.manual and frame==self.last:
                if monotonic()-self.last_motion>(4 if self.steps else 18):
                    self.complete("" if self.steps else "没有检测到手动滚动。")
                else:
                    self.timer.start(110)
                return
            # Wait for delayed redraws and smooth wheel animations without issuing another scroll.
            if frame==self.last and self.ticks<5:
                self.timer.start(115)
                return
            if not self.manual and self.pending!=frame and self.ticks<10:
                self.pending = frame
                self.timer.start(115)
                return
            match = scroll_alignment(self.last,frame)
            if match is None:
                # Smooth scrolling or zoom can change the distance per notch. Recover a shared band
                # by backing up part of this page, then keep subsequent steps smaller.
                if not self.manual and not self.recovering and self.detents>1:
                    rewind=max(1,self.detents//2)
                    moved=(windows.cursor()==self.point and windows.wheel_input(-rewind) if self.use_input
                           else windows.scroll_down(self.target,self.point,-rewind))
                    if moved:
                        self.detents-=rewind
                        self.step_limit=self.detents
                        self.recovering=True
                        self.ticks=0
                        self.pending=None
                        self.timer.start(160)
                        return
                self.complete("当前画面缺少可靠重叠。可缩小选区，避开视频或动画。")
                return
            shift,cut,moving_height = match
            if not shift:
                self.stalls += 1
                if not self.steps and self.stalls==1 and not self.use_input:
                    self.advance()
                elif not self.steps and not self.use_input:
                    self.use_input = True
                    self.advance()
                else:
                    self.complete("" if self.steps else "窗口内容没有继续滚动，已保留当前画面。",keep_first=True)
                return
            self.stalls = 0
            if (self.height+shift)*frame.width()>48_000_000 or self.steps>=300:
                self.complete("已到单次长图上限")
                return
            trim = frame.height()-(cut+shift)
            while trim and self.parts:
                tail = self.parts.pop()
                if trim<tail.height():
                    self.parts.append(tail.copy(0,0,tail.width(),tail.height()-trim))
                    break
                trim -= tail.height()
            self.parts.append(frame.copy(0,cut,frame.width(),frame.height()-cut))
            self.height += shift
            self.steps += 1
            self.last = frame
            if not self.manual:
                # Advance almost a page of moving content. Fixed headers and footers are outside
                # the measured band; reserve enough tail rows for the next head to match.
                shared=max(24,round(moving_height*.16),frame.height()//10+4)
                self.detents=max(1,min(self.step_limit,int(self.detents*(moving_height-shared)/shift)))
                self.recovering=False
            self.hint.refresh(frame,self.height)
            self.last_motion = monotonic()
            self.progress.emit(self.height)
            self.advance()
        except Exception as ex:
            self.complete(str(ex))

    def read_region(self):
        # Read only intersecting displays; keep the same physical mapping as the selection overlay.
        displays = windows.monitors()
        frame = QImage(self.bounds.size(),QImage.Format.Format_RGB32)
        frame.fill(Qt.GlobalColor.black)
        with QPainter(frame) as p:
            for screen in QApplication.screens():
                origin = screen.geometry().topLeft()
                physical = displays.get(screen.name().lower(),QRect(origin,screen.size()*screen.devicePixelRatio()))
                if not physical.intersects(self.bounds):
                    continue
                tile = screen.grabWindow(0).toImage()
                if tile.isNull():
                    raise RuntimeError("无法读取滚动窗口所在的屏幕")
                tile.setDevicePixelRatio(1)
                if screen.name().lower() not in displays:
                    physical.setSize(tile.size())
                p.drawImage(physical.translated(-self.bounds.topLeft()),tile)
        return frame

    def complete(self,note,keep_first=False):
        if self.done:
            return
        self.done = True
        self.timer.stop()
        self.escape.stop()
        if self.hint is not None:
            self.hint.close()
            self.hint.deleteLater()
        if self.original_cursor is not None and windows.cursor()==self.point:
            windows.user.SetCursorPos(self.original_cursor.x(),self.original_cursor.y())
        if not self.steps:
            self.finished.emit(self.last if keep_first else None,note)
            return
        out = QImage(self.last.width(),self.height,QImage.Format.Format_RGB32)
        with QPainter(out) as p:
            y = 0
            for image in self.parts:
                p.drawImage(0,y,image)
                y += image.height()
        self.finished.emit(out,note)
