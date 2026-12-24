"""Crisp 24-unit line drawings. No icon fonts or network resources required."""

from functools import lru_cache

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

PATHS = {
    "calendar": "M3 5h18v16H3zM3 10h18M8 3v4m8-4v4M7 14h1m3 0h1m3 0h1m-9 3h1m3 0h1",
    "keyboard": "M2 5h20v14H2zM6 9h1m3 0h1m3 0h1m3 0h.1M6 12h1m3 0h1m3 0h1m3 0h.1M8 15h8",
    "tabs": "M3 8V4h7v4h11v12H3zM3 8h7m3-4h6",
    "scroll": "M3 3h18v18H3zM15 3v18M18 8v5M7 8h4m-4 4h4m-4 4h4",
    "new": "M5 21V3h10l4 4v5M14 3v5h5M5 21h6m6-7v8m-4-4h8",
    "open": "M3 18V5h7l2 3h8v3M3 19l3-8h16l-3 8z",
    "save": "M4 3h13l4 4v14H4z M8 3v6h8V3M8 21v-8h9v8",
    "copy": "M9 9h12v12H9z M5 15H3V3h12v2",
    "cut": "M10 9l10 10M20 4 9 15M9 6a3 3 0 1 1-6 0 3 3 0 0 1 6 0M9 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0",
    "paste": "M9 5H5v16h14V5h-4M9 3h6v5H9zM9 12h6M9 16h4",
    "delete": "M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7",
    "undo": "M9 5l-6 6 6 6M4 11h10q6 0 6 7",
    "redo": "M15 5l6 6-6 6m5-6H10q-6 0-6 7",
    "cursor": "M4 3l16 8-8 2-2 8Z",
    "grid": "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
    "snap": "M5 3v12a7 7 0 0 0 14 0V3h-5v12a2 2 0 0 1-4 0V3z M5 8h5m4 0h5",
    "align": "M4 3v18M7 5h13v5H7zM7 14h8v5H7z",
    "center": "M12 2v3m0 5v4m0 5v3M3 5h18v5H3zM6 14h12v5H6z",
    "dist": "M3 4v16M21 4v16M7 7h3v10H7zm7 0h3v10h-3z",
    "layout": "M3 4h18v16H3zM10 4v16m0-8h11",
    "play": "M6 3l14 9-14 9z",
    "stop": "M5 5h14v14H5z",
    "eye": "M2 12q10-15 20 0-10 15-20 0M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0",
    "hidden": "M3 3l18 18M4 9l-2 3q6 8 13 6M9 6q7-2 13 6l-2 3",
    "lock": "M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3M12 14v3",
    "unlock": "M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0M12 14v3",
    "preview": "M3 4h18v13H3zM12 17v4M8 21h8M10 8l4 2.5L10 13z",
    "terminal": "M3 5h18v14H3zM7 9l3 3-3 3m5 0h5",
    "code": "M7 6l-6 6 6 6M17 6l6 6-6 6M14 3l-4 18",
    "window": "M3 4h18v16H3zM3 9h18M6 6.5h.1m3 0h.1",
    "button": "M3 6h18v12H3zM8 12h8",
    "input": "M2 6h20v12H2zM7 9v6m-1-6h2m-2 6h2m3-3h7",
    "label": "M4 7V4h16v3M12 4v16m-4 0h8",
    "check": "M4 4h16v16H4zM8 12l3 3 6-7",
    "radio": "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0",
    "combo": "M2 6h20v12H2zM6 12h4m4-1 2 2 2-2",
    "text": "M3 3h18v18H3zM7 8h10M7 12h10M7 16h6",
    "rich": "M4 5h10M9 5v9m-3 0h6M4 19h16M16 10h4m-4 4h4",
    "number": "M4 8h16M3 16h16M10 3 6 21M18 3l-4 18",
    "slider": "M2 12h5m6 0h9m-9 0a3 3 0 1 1-6 0 3 3 0 0 1 6 0",
    "progress": "M2 8h20v8H2zM5 11v2m3-2v2m3-2v2",
    "list": "M4 5h1m3 0h12M4 12h1m3 0h12M4 19h1m3 0h12",
    "tree": "M3 3h7v5H3zM14 10h7v4h-7zM14 18h7v4h-7zM6 8v12h8m-8-8h8",
    "table": "M3 4h18v16H3zM3 9h18M3 14h18M9 9v11m6-11v11",
    "group": "M4 7H2v13h20V7h-5M7 4h7v5H7z",
    "box": "M3 8V4h5M16 4h5v4M3 16v4h5m8 0h5v-4M8 8h8v8H8z",
    "timer": "M12 5v-3M9 2h6m1 13-4-2V8M20 13a8 8 0 1 1-16 0 8 8 0 0 1 16 0",
    "star": "M12 2l3 6.5 7 1-5 5 1 7-6-3.5-6 3.5 1-7-5-5 7-1z",
    "settings": "M3 6h6m5 0h7M3 12h11m5 0h2M3 18h3m5 0h10M9 4h5v4H9zM14 10h5v4h-5zM6 16h5v4H6z",
    "event": "M14 2 4 14h7l-1 8 10-13h-7z",
    "style": "M4 15l10-10 5 5-10 10H4zM12 7l5 5M13 20h8",
    "search": "M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0M15 15l6 6",
    "jump": "M10 5H4v15h15v-6M14 4h6v6M20 4l-9 9",
    "down": "M6 9l6 6 6-6",
    "right": "M9 6l6 6-6 6",
    "close": "M6 6l12 12M18 6 6 18",
    "add": "M12 5v14M5 12h14",
    "minus": "M5 12h14",
    "reset": "M4 4v6h6M4 10a8 8 0 1 1 1 7",
    "moon": "M19 16A9 9 0 0 1 8 4a9 9 0 1 0 11 12Z",
    "sun": "M17 12a5 5 0 1 1-10 0 5 5 0 0 1 10 0M12 1v2m0 18v2M1 12h2m18 0h2M4 4l1.5 1.5m13 13L20 20M4 20l1.5-1.5m13-13L20 4",
    "fit": "M9 4H4v5m11-5h5v5M4 15v5h5m6 0h5v-5M8 9h8v6H8z",
    "warning": "M12 3 2 21h20zM12 10v4m0 3v.2",
    "ok": "M4 12l5 5L20 6",
}
LOGO = """<rect x="1" y="1" width="22" height="22" rx="6" fill="#3069EE"/>
<path d="M6 7h12v9H6zM6 10h12" stroke="white" stroke-width="1.55" fill="none" />
<path d="M12 12l8 4-4 1-1 4z" fill="#ffffff" stroke="#3069EE" stroke-linejoin="round"/>"""


@lru_cache(maxsize=400)
def icon(name, color="#475569", filled=False):
    if name == "logo":
        body = LOGO
    else:
        fill = color if filled else "none"
        body = f'<path d="{PATHS[name]}" fill="{fill}" stroke="{color}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>'
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{body}</svg>'
    renderer = QSvgRenderer(svg.encode())
    result = QIcon()
    for size in (16, 20, 32, 48):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        renderer.render(painter)
        painter.end()
        result.addPixmap(pixmap)
    return result
