"""Shared geometry for Qt file choosers. Qt retains navigation, file models and accept/reject handling."""
from fastcapture.ui.i18n import tr
from PySide6.QtCore import QLibraryInfo, QSize, Qt, QTranslator
from PySide6.QtWidgets import (QComboBox, QDialogButtonBox, QFileDialog, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QListView, QSplitter, QToolButton, QTreeView)
from fastcapture.ui.icons import icon


class FileDialogTranslator(QTranslator):
    def translate(self,context,source,disambiguation=None,n=-1):
        # Keep the chooser, its file model and their messages in the same language as the editor.
        if context in ("QFileDialog","QFileDialogPrivate","QFileSystemModel","QSidebar","QFileSystemModelPrivate","QColorDialog","QInputDialog","QMessageBox","QLineEdit","QWidgetTextControl","QPrintDialog"):
            return super().translate(context,source,disambiguation,n)
        return None


def install_file_translations(app,language):
    translator=FileDialogTranslator(app)
    if translator.load("qtbase_"+language,QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(translator)
        app._fc_file_translator=translator


def style_file_dialog(dialog):
    grid=dialog.layout()
    if not isinstance(grid,QGridLayout):
        return
    sidebar=dialog.findChild(QListView,"sidebar")
    splitter=dialog.findChild(QSplitter,"splitter")
    location=dialog.findChild(QComboBox,"lookInCombo")
    name_field=dialog.findChild(QLineEdit,"fileNameEdit")
    types=dialog.findChild(QComboBox,"fileTypeCombo")
    box=dialog.findChild(QDialogButtonBox,"buttonBox")
    nav=dialog.findChild(QHBoxLayout,"hboxLayout")
    if not all((sidebar,splitter,location,name_field,types,box,nav)):
        return
    dialog.setLabelText(QFileDialog.LookIn,tr("位置"))
    dialog.setLabelText(QFileDialog.FileName,tr("目录" if dialog.fileMode()==QFileDialog.Directory else "文件名(&N)"))
    dialog.setLabelText(QFileDialog.FileType,tr("类型"))
    dialog.setLabelText(QFileDialog.Reject,"取消")
    dialog.setProperty("fcGripInFooter",True)
    # Use the existing chooser grid so its actions, selection modes and keyboard bindings stay native to Qt.
    grid.setContentsMargins(0,0,0,0)
    grid.setSpacing(0)
    grid.setRowStretch(1,1)
    grid.setColumnStretch(1,1)
    nav.setSpacing(0)
    box.layout().setSpacing(0)
    box.setAttribute(Qt.WA_StyledBackground)
    splitter.setHandleWidth(1)
    sidebar.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    sidebar.setTextElideMode(Qt.ElideRight)
    grid.setColumnMinimumWidth(0,sidebar.width()+splitter.handleWidth())
    side=max(28,dialog.fontMetrics().height()+10)
    for key,art,title in (("backButton","back","后退"),("forwardButton","forward","前进"),
                          ("toParentButton","parent","上一级目录"),("newFolderButton","folder","新建文件夹"),
                          ("listModeButton","list","列表视图"),("detailModeButton","details","详细视图")):
        button=dialog.findChild(QToolButton,key)
        if button:
            button.setAutoRaise(False)
            button.setToolTip(tr(title))
            button.setAccessibleName(tr(title))
            button.setIcon(icon("file_nav_"+art))
            button.setFixedSize(side,side)
            button.setIconSize(QSize(side-8,side-8))
    label_width=0
    for key in ("lookInLabel","fileNameLabel","fileTypeLabel"):
        label=dialog.findChild(QLabel,key)
        if label:
            label.setFixedHeight(side)
            label.setAlignment(Qt.AlignLeft|Qt.AlignVCenter)
            label_width=max(label_width,label.sizeHint().width())
    sidebar.setMinimumWidth(label_width)
    tree=dialog.findChild(QTreeView,"treeView")
    if tree:
        # Keep formatted sizes and timestamps legible while leaving detail columns user-resizable.
        header=tree.header()
        for column,sample in ((1,"1,024.00 MiB"),(3,"2026/12/01 23:59")):
            width=tree.fontMetrics().horizontalAdvance(sample)+16
            if header.sectionSize(column)<width:
                header.resizeSection(column,width)
    for field in (location,name_field,types,*box.buttons()):
        field.setFixedHeight(side)
    # The last navigation column continues below as the grip cell, clear of both action buttons.
    box.setContentsMargins(0,0,side,0)
    action_width=3*side  # Reserve the same action column in every language.
    box.setFixedWidth(action_width+side)
    for button in box.buttons():
        button.setFixedWidth(action_width)
