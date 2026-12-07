"""Corner marker and hit area shared by menu tool buttons."""
from PySide6.QtCore import Qt,QPoint,QEvent,QRect
from PySide6.QtGui import QPainter,QPolygon
from PySide6.QtWidgets import QWidget,QToolButton,QDialogButtonBox

PRIMARY_STYLE="QPushButton {background:palette(highlight);color:palette(highlighted-text);border:1px solid black;padding:3px 12px;font-weight:600;} QPushButton:hover {border-color:palette(link);} QPushButton:disabled {color:palette(mid);}"

def paint_toolbar_grip(painter,rect,palette,horizontal):
    # Two columns of theme-colored dots identify the same docking gesture in both toolbars.
    cols,rows=(2,4) if horizontal else (4,2)
    left=rect.x()+(rect.width()-(cols-1)*4-2)//2
    top=rect.y()+(rect.height()-(rows-1)*4-2)//2
    for row in range(rows):
        for col in range(cols):
            painter.fillRect(left+4*col,top+4*row,2,2,palette.link())

def compact_dialog(layout,footer=None):
    # The footer shares its row with the resize grip instead of reserving an entire empty bottom row.
    layout.setContentsMargins(8,6,8,4)
    layout.setSpacing(5)
    if footer is not None:
        from fastcapture.ui.window_chrome import GRIP
        layout.parentWidget().setProperty("fcGripInFooter",True)
        footer.setContentsMargins(0,0,GRIP-4,0)

def confirm_buttons(roles):
    buttons=QDialogButtonBox(roles)
    # Qt's Mac button layout keeps reset on the left and acceptance at the far right on Windows.
    buttons.setStyleSheet("QDialogButtonBox {button-layout:1;}")
    ok=buttons.button(QDialogButtonBox.Ok)
    for button in buttons.buttons():
        button.setAutoDefault(button is ok)
    ok.setText("确定")
    ok.setDefault(True)
    ok.setStyleSheet(PRIMARY_STYLE)
    buttons.button(QDialogButtonBox.Cancel).setText("取消")
    reset=buttons.button(QDialogButtonBox.Reset)
    if reset: reset.setText("重置")
    return buttons


class MenuCorner(QWidget):
    def __init__(self,button):
        super().__init__(button)
        self.button=button
        self.setFixedSize(8,8)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        button.installEventFilter(self)
        self.place()
        self.show()

    def place(self):
        b=self.button
        right=b.width()-3
        if b.toolButtonStyle()==Qt.ToolButtonStyle.ToolButtonTextUnderIcon:
            right=min(right,(b.width()+b.iconSize().width())//2)
        self.move(right-self.width(),2)

    def paintEvent(self,event):
        with QPainter(self) as painter:
            # Draw the menu indicator in the same accent as the command glyph.
            painter.setPen(Qt.NoPen)
            painter.setBrush(self.palette().link())
            painter.drawPolygon(QPolygon([QPoint(0,0),QPoint(7,0),QPoint(7,7)]))

    def eventFilter(self,button,event):
        if event.type() in (QEvent.Type.Resize,QEvent.Type.Show):
            self.place()
        if event.type() not in (QEvent.Type.MouseButtonPress,QEvent.Type.KeyPress):
            return False
        # A corner click opens the menu, leaving the icon and caption available for the primary action.
        if button.popupMode()==QToolButton.ToolButtonPopupMode.DelayedPopup and button.menu():
            if event.type()==QEvent.Type.MouseButtonPress and event.button()==Qt.MouseButton.LeftButton:
                if QRect(self.x()-3,0,button.width()-self.x()+3,16).contains(event.position().toPoint()):
                    button.showMenu()
                    return True
            if event.type()==QEvent.Type.KeyPress and event.key()==Qt.Key.Key_Down:
                button.showMenu()
                return True
        return False
