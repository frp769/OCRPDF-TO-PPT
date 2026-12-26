"""Qt widgets shared by the start screen and format inspector."""
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)


WORKSPACE_STYLE = """
QTabWidget::pane { background: white; border-bottom: 1px solid #D6DEE9; }
QTabBar::tab { padding: 9px 22px; color: #536379; }
QTabBar::tab:selected { background: white; color: #AB391B; border-bottom: 3px solid #DA502A; }
QScrollArea#RightPanelScroll QWidget#RightPanel { background: #FFFFFF; }
#RightPanel QLabel { color: #475773; font-weight: 600; }
#RightPanel QLabel#FormatTitle { color: #162B46; font-size: 18px; font-weight: 700; }
#RightPanel QLabel#StyleSource { font-weight: 400; color: #55718A; }
#RightPanel QComboBox, #RightPanel QDoubleSpinBox, #RightPanel QTextEdit {
    background: #F8FAFD; border: 1px solid #CCD6E3; border-radius: 6px; padding: 6px;
}
#RightPanel QComboBox:focus, #RightPanel QDoubleSpinBox:focus, #RightPanel QTextEdit:focus {
    border-color: #C34726; background: white;
}
#RightPanel QPushButton:checked { background: #FCE9E2; border-color: #DF7657; color: #A8391C; }
#RightPanel QPushButton:disabled { border-color: #E7EBF1; color: #909BAA; }
#RightPanel QSlider::groove:horizontal { background: #D7DFE9; height: 4px; }
#RightPanel QSlider::sub-page:horizontal { background: #CF4927; border-radius: 2px; }
#RightPanel QSlider::handle:horizontal { background: #C34221; width: 14px; margin: -5px 0; border-radius: 7px; }
#RightPanel QSlider::handle:horizontal:disabled { background: #9BAABA; }
QScrollBar:vertical { width: 10px; background: #F3F6FA; }
QScrollBar:horizontal { height: 10px; background: #F3F6FA; }
QScrollBar::handle { background: #B5C3D2; border-radius: 4px; min-height: 26px; min-width: 26px; }
QScrollBar::handle:hover { background: #879BB1; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
#Start { background: #E9EFF6; }
#Start QFrame#Paper { background: white; border: 1px solid #D4DDE9; border-radius: 12px; }
#Paper QLabel { background: transparent; color: #51637C; font-size: 13px; }
#Paper QLabel#Brand { color: #B43B19; font-weight: 700; font-size: 13px; }
#Paper QLabel#Headline { color: #172D48; font-size: 22px; font-weight: 700; }
#Paper QPushButton {
    background: white; padding: 11px 18px; border: 1px solid #C9D3E0;
    border-radius: 7px; color: #203A57; font-weight: 600; font-size: 13px;
}
#Paper QPushButton:hover { background: #F1F6FC; }
#Paper QPushButton#OpenPdf { background: #BF4021; border-color: #BF4021; color: white; }
#Paper QPushButton#OpenPdf:hover { background: #A43619; }
#Paper QPushButton:focus { border: 2px solid #2D6DC5; }
QFrame#StatusBar { background: #192F4B; border: none; }
"""


class SlideMark(QWidget):
    """Decorative editable-slide symbol for the empty canvas."""
    def __init__(self):
        super().__init__()
        self.setFixedSize(100, 78)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#DCE7F4"))
        painter.drawRoundedRect(16, 16, 76, 53, 6, 6)
        painter.setBrush(QColor("#F7FAFF"))
        painter.setPen(QPen(QColor("#90AAC6"), 1.5))
        painter.drawRoundedRect(8, 7, 76, 53, 6, 6)
        painter.setPen(QPen(QColor("#CC4720"), 1.5))
        painter.drawRect(19, 17, 46, 17)
        painter.setPen(Qt.NoPen)
        for x, y in ((19, 17), (65, 17), (19, 34), (65, 34)):
            painter.setBrush(QColor("#CC4720"))
            painter.drawEllipse(x - 2, y - 2, 5, 5)
        painter.setBrush(QColor("#253F62"))
        for x, y, width in ((25, 24, 34), (19, 41, 53), (19, 48, 33)):
            painter.drawRoundedRect(QRectF(x, y, width, 3), 1, 1)
        painter.end()


def start_page(window):
    tr = window._t
    page = QWidget()
    page.setObjectName("Start")
    outer = QVBoxLayout(page)
    outer.setContentsMargins(20, 16, 20, 16)
    paper = QFrame()
    paper.setObjectName("Paper")
    paper.setMinimumWidth(430)
    paper.setMaximumWidth(560)
    layout = QVBoxLayout(paper)
    layout.setContentsMargins(36, 32, 36, 32)
    layout.setSpacing(11)

    def line(content, name=""):
        label = QLabel(content)
        label.setObjectName(name)
        label.setWordWrap(True)
        label.setAlignment(Qt.AlignCenter)
        layout.addWidget(label)

    layout.addWidget(SlideMark(), 0, Qt.AlignCenter)
    line("PowerOCR", "Brand")
    line(tr("将 PDF 或图片转为可编辑的 PPT", "Turn a document into editable slides"), "Headline")
    line(tr("文字版 PDF 可直接提取原文，扫描件和图片请使用 OCR。",
            "Extract PDF text directly or use OCR for scans and images."))
    layout.addSpacing(10)
    buttons = QHBoxLayout()
    buttons.setSpacing(12)
    for name, text, action in (
        ("OpenPdf", tr("导入 PDF", "Import PDF"), window.act_import_pdfs),
        ("OpenImage", tr("导入图片", "Import image"), window.act_import_images),
    ):
        button = QPushButton(text)
        button.setObjectName(name)
        button.clicked.connect(action.trigger)
        button.setToolTip(action.shortcut().toString())
        buttons.addWidget(button)
    layout.addLayout(buttons)
    line(tr("支持拖入文件，也可按 Ctrl + V 粘贴截图", "Drop files here or paste a screenshot with Ctrl + V"))
    outer.addWidget(paper, 0, Qt.AlignCenter)
    return page
