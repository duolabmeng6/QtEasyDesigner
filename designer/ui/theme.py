"""Designer-only styling. The preview is a separate top-level Qt window."""

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication


@dataclass(frozen=True)
class Theme:
    dark: bool
    panel: str
    field: str
    chrome: str
    canvas: str
    line: str
    dots: str
    ink: str
    muted: str
    subtle: str
    accent: str
    hover: str
    selected: str
    success: str
    danger: str


LIGHT = Theme(
    False,
    "#ffffff",
    "#f6f8fb",
    "#f8f9fc",
    "#edf0f5",
    "#dfe4ec",
    "#cbd2de",
    "#1e293b",
    "#55657c",
    "#8492a7",
    "#2863db",
    "#f1f4f9",
    "#e7efff",
    "#0a9462",
    "#cc3b46",
)
DARK = Theme(
    True,
    "#24272e",
    "#1c1f26",
    "#20232a",
    "#191c23",
    "#363b45",
    "#343a46",
    "#e4e9f3",
    "#abb5c8",
    "#8a95a9",
    "#80acff",
    "#303643",
    "#293d62",
    "#5ed4a2",
    "#fa8990",
)


def theme_for(key):
    system_dark = QApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    return DARK if key == "深色" or (key == "跟随系统" and system_dark) else LIGHT


def stylesheet(t):
    return f"""
    QWidget {{
        color:{t.ink}; font-size:13px;
        font-family:"Microsoft YaHei UI","PingFang SC","Noto Sans CJK SC","Segoe UI",sans-serif;
        selection-background-color:{t.selected}; selection-color:{t.accent};
    }}
    QMainWindow, QSplitter {{ background:{t.line}; }}
    QMainWindow::separator, QSplitter::handle {{ background:{t.line}; width:1px; height:1px; }}
    QMainWindow::separator:hover,QSplitter::handle:hover {{ background:{t.accent}; }}
    QDockWidget, QDialog, QMessageBox, QWidget#panel, QWidget#titlebar, QToolBar, QMenuBar, QMenu,
    QStatusBar, QWidget#inspector, QTabWidget::pane {{ background:{t.panel}; border:0; }}
    QMenuBar::item {{ padding:5px 9px; border-radius:5px; }}
    QMenuBar::item:selected,QMenu::item:selected {{ background:{t.selected}; color:{t.accent}; }}
    QMenu {{ border:1px solid {t.line}; padding:5px; }}
    QMenu::item {{ padding:6px 28px 6px 24px; border-radius:4px; }}
    QMenu::separator {{ height:1px; margin:4px; background:{t.line}; }}
    QToolBar {{ spacing:4px; padding:6px 12px; border-top:1px solid {t.line}; border-bottom:1px solid {t.line}; }}
    QToolBar::separator, QFrame#divider {{ width:1px; background:{t.line}; margin:5px 5px; }}
    QToolButton,QPushButton {{ padding:5px 7px; border-radius:5px; border:1px solid transparent; background:transparent; }}
    QToolButton:hover,QPushButton:hover {{ background:{t.hover}; }}
    QToolButton:checked,QToolButton:pressed,QPushButton:pressed {{ background:{t.selected}; color:{t.accent}; }}
    QToolButton::menu-indicator {{ image:none; }}
    QPushButton {{ border-color:{t.line}; padding:5px 12px; }}
    QToolButton#plain {{ padding:1px; border:0; }}
    QToolButton#primary,QPushButton#primary {{ background:#2863db; color:white; padding:5px 12px; }}
    QToolButton#primary:hover,QPushButton#primary:hover {{ background:#1d54c8; }}
    QToolButton#preview {{ border-color:{t.line}; padding:5px 10px; }}
    QToolButton#danger {{ color:{t.danger}; }}
    QWidget:disabled {{ color:{t.subtle}; }}
    QLabel#heading {{ font-size:17px; font-weight:700; }}
    QLabel#pythonResult {{ color:{t.muted}; background:{t.field}; border-radius:7px; padding:10px; }}
    QLabel#pythonResult[state="ok"] {{ color:{t.success}; }}
    QLabel#pythonResult[state="error"] {{ color:{t.danger}; }}
    QPushButton#primary:disabled {{ background:{t.line}; color:{t.muted}; }}
    QLabel#brand {{ font-size:14px; font-weight:700; }}
    QLabel#title {{ font-size:13px; font-weight:600; }}
    QLabel#secondary, QLabel#footnote {{ color:{t.muted}; font-size:12px; }}
    QLabel#version {{ background:{t.selected}; color:{t.accent}; border-radius:4px; padding:1px 5px; font-size:11px; font-weight:600; }}
    QLabel#success {{ color:{t.success}; }}
    QLabel#error {{ color:{t.danger}; }}
    QWidget#dockTitle {{ background:{t.panel}; border-bottom:1px solid {t.line}; }}
    QWidget#subtle, QWidget#footer {{ background:{t.chrome}; border-top:1px solid {t.line}; }}
    QLineEdit,QComboBox,QSpinBox,QPlainTextEdit,QTextEdit {{
        background:{t.field}; border:1px solid {t.line}; border-radius:5px; padding:4px 6px;
    }}
    QLineEdit:focus,QComboBox:focus,QSpinBox:focus,QPlainTextEdit:focus {{ border-color:{t.accent}; }}
    QComboBox::drop-down {{ width:22px; border:0; }}
    ChoiceBox::down-arrow {{ image:none; }}
    QAbstractItemView, QScrollArea {{ border:0; outline:0; background:{t.panel}; alternate-background-color:{t.chrome}; }}
    QAbstractItemView::item:hover {{ background:{t.hover}; }}
    QAbstractItemView::item:selected {{ background:{t.selected}; color:{t.accent}; }}
    QAbstractItemView QLineEdit,QAbstractItemView QComboBox,QAbstractItemView QSpinBox {{ padding:1px 3px; border-radius:2px; }}
    QTreeView::item {{ padding:2px; }}
    QTreeView#tools::item {{ padding:1px 2px; border-radius:4px; }}
    QTreeView#properties::item {{ border-bottom:1px solid {t.line}; padding:1px 4px; }}
    QTreeView#properties::item:selected {{ color:{t.ink}; }}
    QHeaderView::section {{ background:{t.chrome}; border:0; text-align:left; padding:4px; }}
    QScrollBar:vertical {{ width:9px; margin:0; background:transparent; }}
    QScrollBar:horizontal {{ height:9px; margin:0; background:transparent; }}
    QScrollBar::handle {{ background:{t.dots}; border-radius:4px; min-height:24px; min-width:24px; }}
    QScrollBar::handle:hover {{ background:{t.subtle}; }}
    QScrollBar::add-line,QScrollBar::sub-line {{ width:0; height:0; }}
    QScrollBar::add-page,QScrollBar::sub-page {{ background:transparent; }}
    QWidget#tabCorner {{ background:{t.chrome}; }}
    QTabWidget::tab-bar {{ left:0; }}
    QTabBar {{ background:{t.chrome}; }}
    QTabBar::tab {{ padding:8px 15px; background:{t.chrome}; color:{t.muted}; border-bottom:2px solid transparent; }}
    QTabBar::tab:hover {{ color:{t.ink}; background:{t.hover}; }}
    QTabBar::tab:selected {{ color:{t.accent}; border-bottom:2px solid {t.accent}; background:{t.panel}; }}
    QTabWidget#documents QTabBar::tab {{ min-width:100px; padding:8px 12px; border-right:1px solid {t.line}; border-bottom:1px solid {t.line}; border-top:2px solid transparent; }}
    QTabWidget#documents QTabBar::tab:selected {{ border-top:2px solid {t.accent}; border-bottom-color:{t.panel}; }}

    QStatusBar {{ border-top:1px solid {t.line}; padding:1px 6px; }}
    QStatusBar::item {{ border:0; }}
    QStatusBar QLabel,QStatusBar QToolButton {{ font-size:12px; color:{t.muted}; }}
    QPlainTextEdit#console {{ background:{t.panel}; font-family:Consolas,"Noto Sans Mono CJK SC",monospace; border:0; }}
    QToolTip {{ background:{t.panel}; color:{t.ink}; padding:5px; border:1px solid {t.line}; }}
    """
