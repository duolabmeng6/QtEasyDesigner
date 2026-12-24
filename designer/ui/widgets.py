from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QLineEdit, QToolButton, QWidget

from designer.ui.icons import icon


def label(text, style=""):
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setObjectName(style)
    return w


def button(tooltip, slot, name="plain", size=24):
    w = QToolButton()
    w.setToolTip(tooltip)
    w.setAccessibleName(tooltip)
    w.setObjectName(name)
    w.setFixedSize(size, size)
    w.setIconSize(QSize(16, 16))
    w.clicked.connect(slot)
    return w


def search(placeholder):
    w = QLineEdit()
    w.setPlaceholderText(placeholder)
    w.setAccessibleName(placeholder)
    w.setClearButtonEnabled(True)
    w.setMinimumHeight(31)
    w.addAction(icon("search", "#8492a7"), QLineEdit.ActionPosition.LeadingPosition)
    return w


class ChoiceBox(QComboBox):
    """Draw the chevron even on styles that drop it when QSS overrides the border."""

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        arrow = icon("down", self.palette().text().color().name())
        arrow.paint(painter, self.width() - 20, (self.height() - 14) // 2, 14, 14)
        painter.end()


class DockTitle(QWidget):
    def __init__(self, dock, graphic):
        super().__init__()
        self.graphic = graphic
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setObjectName("dockTitle")
        row = QHBoxLayout(self)
        row.setContentsMargins(13, 5, 7, 5)
        row.setSpacing(7)
        self.pic = QLabel()
        row.addWidget(self.pic)
        row.addWidget(label(dock.windowTitle(), "title"))
        row.addStretch()
        self.float_button = button("浮动 / 停靠", lambda: dock.setFloating(not dock.isFloating()))
        self.close_button = button("隐藏面板", dock.hide)
        row.addWidget(self.float_button)
        row.addWidget(self.close_button)
        self.setFixedHeight(37)

    def recolor(self, t):
        self.pic.setPixmap(icon(self.graphic, t.accent).pixmap(17, 17))
        self.float_button.setIcon(icon("jump", t.subtle))
        self.close_button.setIcon(icon("close", t.subtle))
