"""Scrollable, zoomable design surface over real, off-screen Qt widgets."""

from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QScrollArea, QWidget

from designer.canvas.geometry import handles, resized, snapping
from designer.components import CATALOG, PAGED
from designer.core.document import DesignError
from designer.core.presentation import render
from designer.ui.icons import icon
from designer.ui.theme import LIGHT

MIME = "application/x-qteasydesigner-component"
MOD = Qt.KeyboardModifier
MOUSE = Qt.MouseButton
CURSOR = Qt.CursorShape
CURSORS = {
    "ne": CURSOR.SizeBDiagCursor,
    "sw": CURSOR.SizeBDiagCursor,
    "nw": CURSOR.SizeFDiagCursor,
    "se": CURSOR.SizeFDiagCursor,
    "w": CURSOR.SizeHorCursor,
    "e": CURSOR.SizeHorCursor,
    "n": CURSOR.SizeVerCursor,
    "s": CURSOR.SizeVerCursor,
}
HEADER = 34


class Canvas(QWidget):
    message = Signal(str)
    activated = Signal(str)
    context = Signal(QPoint)
    created = Signal(str)
    zoom_changed = Signal(float)

    def __init__(self, session, scroll, directory=Path(".")):
        super().__init__()
        self.session, self.scroll, self.directory = session, scroll, directory
        self.theme = LIGHT
        self.zoom = 1.0
        self.auto_zoom = True
        self.show_grid = True
        self.grid_size = 8
        self.snap = True
        self.tool = None
        self.continuous = False
        self.form = None
        self.space = False
        self.mode = ""
        self.handle = ""
        self.hover = None
        self.guides = []
        self.marquee = QRect()
        self.tray = {}
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setAccessibleName("窗口设计画布")
        self.setObjectName("canvas")
        session.changed.connect(self.rebuild)
        session.view_changed.connect(self.rebuild)
        session.selection_changed.connect(self.update)
        self.rebuild()

    @property
    def root(self):
        return self.session.doc.root

    @property
    def bounds(self):
        return QRect(0, 0, *self.root.rect[2:])

    @property
    def origin(self):
        if self.mode == "resize" and self.root.id in self.initial:
            return self.drag_origin
        w, h = self.form_size()
        return QPoint(
            max(42, (self.width() - w) // 2),
            max(68, (self.height() - h - self.tray_height()) // 2 + 14),
        )

    def form_size(self):
        return round(self.form.width() * self.zoom), round(self.form.height() * self.zoom)

    def tray_height(self):
        count = sum(not n.spec.visual for n in self.root.children)
        return 0 if not count else 16 + ((count + 3) // 4) * 35

    def to_canvas(self, point):
        return self.origin + QPoint(round(point.x() * self.zoom), round(point.y() * self.zoom))

    def to_form(self, point):
        return (point - self.origin) / self.zoom

    def screen_rect(self, r):
        return QRect(self.to_canvas(r.topLeft()), r.size() * self.zoom)

    def rect_for(self, node_id):
        if node_id == self.root.id:
            return QRect(QPoint(), self.form.size())
        obj = self.widgets[node_id]
        return QRect(obj.mapTo(self.widgets[self.root.id], QPoint()), obj.size())

    def rebuild(self):
        self.mode = ""
        self.hover = None
        self.guides = []
        self.marquee = QRect()
        if self.form:
            self.form.deleteLater()
        self.form, self.widgets = render(
            self.root, self.directory, design=True, hidden=self.session.view.hidden
        )
        for n in self.session.nodes.values():
            if n.qt in PAGED and n.children:
                active = self.session.content(n)
                self.widgets[n.id].setCurrentWidget(self.widgets[active.id])
        self.image = self.form.grab()
        self.resize_surface()

    def resize_surface(self):
        w, h = self.form_size()
        self.setMinimumSize(
            max(260, w + 86, 560 if self.tray_height() else 0), h + 116 + self.tray_height()
        )
        self.update()

    def set_zoom(self, value, *, automatic=False):
        self.auto_zoom = automatic
        self.zoom = round(max(0.15, min(3.0, value)), 2)
        self.resize_surface()
        self.zoom_changed.emit(self.zoom)

    def fit(self, automatic=False):
        size = self.scroll.viewport().size()
        self.set_zoom(
            min(
                (size.width() - 96) / self.form.width(),
                (size.height() - 132 - self.tray_height()) / self.form.height(),
                1.0 if automatic else 1.5,
            ),
            automatic=automatic,
        )

    def set_tool(self, qt):
        self.tool = qt
        self.setCursor(CURSOR.CrossCursor if qt else CURSOR.ArrowCursor)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        t = self.theme
        p.fillRect(self.rect(), QColor(t.canvas))
        font = QFont(self.font())
        font.setPixelSize(11)
        p.setFont(font)
        o = self.origin
        w, h = self.form_size()
        content = QRect(o, QSize(w, h))
        caption = QRect(o.x(), o.y() - HEADER, w, HEADER)
        frame = caption.united(content)
        if self.show_grid:
            p.setPen(QColor(t.dots))
            step = max(8, round(self.grid_size * 2 * self.zoom))
            area = event.rect()
            p.drawPoints(
                [
                    QPoint(x, y)
                    for x in range(area.left() // step * step, area.right() + 1, step)
                    for y in range(area.top() // step * step, area.bottom() + 1, step)
                ]
            )
        self._rulers(p)
        p.setPen(Qt.PenStyle.NoPen)
        for i in (10, 7, 4, 2):
            p.setBrush(QColor(4, 21, 52, 5 + i // 2))
            p.drawRoundedRect(frame.adjusted(-i, 3 - i, i, 5 + i), 8, 8)
        p.setBrush(QColor("#ffffff"))
        p.drawRoundedRect(frame, 7, 7)
        p.fillRect(caption.adjusted(0, 8, 0, 0), QColor("#ffffff"))
        p.save()
        p.setClipRect(caption)
        icon("window", "#4167aa").paint(p, caption.x() + 11, caption.y() + 9, 16, 16)
        p.setPen(QColor("#24324b"))
        font.setPixelSize(12)
        p.setFont(font)
        text = p.fontMetrics().elidedText(
            self.root.props["标题"], Qt.TextElideMode.ElideRight, max(0, w - 140)
        )
        p.drawText(caption.adjusted(34, 0, -90, 0), Qt.AlignmentFlag.AlignVCenter, text)
        for pos, name in enumerate(("close", "window", "minus")):
            icon(name, "#6c7687").paint(p, caption.right() - 25 - pos * 30, caption.y() + 10, 14, 14)
        p.restore()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.drawPixmap(content, self.image)
        p.setPen(QColor("#e0e5ee"))
        p.drawLine(o, o + QPoint(w, 0))
        self._tray(p, content)
        self._selection(p, content)
        p.end()

    def _rulers(self, p):
        t = self.theme
        p.save()
        p.setPen(QColor(t.subtle))
        for axis, limit, start in (
            (0, self.width(), self.origin.x()),
            (1, self.height(), self.origin.y()),
        ):
            p.fillRect(
                QRect(0, 0, limit, 19) if not axis else QRect(0, 0, 19, limit), QColor(t.chrome)
            )
            tick = 10 if self.zoom >= 0.75 else 20 if self.zoom >= 0.4 else 50
            first = int(-start / self.zoom // tick)
            last = int((limit - start) / self.zoom // tick) + 1
            for i in range(first, last):
                pos = start + round(i * tick * self.zoom)
                if pos < 20:
                    continue
                length = 7 if i % 5 == 0 else 3
                if axis:
                    p.drawLine(19 - length, pos, 19, pos)
                else:
                    p.drawLine(pos, 19 - length, pos, 19)
                if i % 5 == 0:
                    p.save()
                    if axis:
                        p.translate(11, pos - 3)
                        p.rotate(-90)
                    else:
                        p.translate(pos + 3, 12)
                    p.drawText(0, 0, str(i * tick))
                    p.restore()
        p.fillRect(0, 0, 19, 19, QColor(t.chrome))
        p.restore()

    def _tray(self, p, content):
        self.tray.clear()
        for node in self.root.children:
            if node.spec.visual:
                continue
            i = len(self.tray)
            r = QRect(
                max(27, content.x()) + i % 4 * 128, content.bottom() + 22 + i // 4 * 35, 122, 30
            )
            self.tray[node.id] = r
            p.setPen(
                QColor(
                    self.theme.accent if node.id in self.session.view.selected else self.theme.line
                )
            )
            p.setBrush(QColor(self.theme.panel))
            p.drawRoundedRect(r, 5, 5)
            icon(node.spec.icon, self.theme.accent).paint(p, r.x() + 8, r.y() + 7, 16, 16)
            p.setPen(QColor(self.theme.ink))
            p.drawText(r.adjusted(30, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter, node.name)

    def _selection(self, p, content):
        s = self.session
        blue = QColor("#2b6ff0")
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor("#95aaca"), 1, Qt.PenStyle.DashLine))
        for n in s.nodes.values():
            if n.qt == "QWidget" and not s.has_flag("hidden", n.id) and not s.inactive(n.id):
                p.drawRect(self.screen_rect(self.rect_for(n.id)))
        if self.hover in self.widgets and self.hover not in s.view.selected:
            p.setPen(QColor("#6ba5fa"))
            p.drawRect(self.screen_rect(self.rect_for(self.hover)))
        for i in s.view.selected:
            if i not in self.widgets or s.has_flag("hidden", i) or s.inactive(i):
                continue
            color = blue if not s.has_flag("locked", i) else QColor("#8794a6")
            p.setPen(QPen(color, 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            r = self.screen_rect(self.rect_for(i))
            p.drawRect(r)
            if len(s.view.selected) == 1:
                p.setBrush(QColor("white"))
                for pt in self.control_points().values():
                    p.drawRect(QRect(pt - QPoint(3, 3), QSize(6, 6)))
            if self.mode in ("resize", "move") and i == s.view.selected[0]:
                g = self.widgets[i].geometry()
                value = f"{g.x()}, {g.y()}   {g.width()} × {g.height()}"
                tag = QRect(r.x(), r.bottom() + 8, p.fontMetrics().horizontalAdvance(value) + 16, 24)
                p.fillRect(tag, blue)
                p.setPen(QColor("white"))
                p.drawText(tag, Qt.AlignmentFlag.AlignCenter, value)
        p.setPen(QPen(QColor("#df479b"), 1, Qt.PenStyle.DashLine))
        for axis, value, label in self.guides:
            pt = self.to_canvas(QPoint(value, value))
            if axis == 0:
                p.drawLine(pt.x(), content.top(), pt.x(), content.bottom())
            else:
                p.drawLine(content.left(), pt.y(), content.right(), pt.y())
            if label:
                p.save()
                tag = (
                    QRect(pt.x() + 3, content.top() + 4, 86, 20)
                    if axis == 0
                    else QRect(content.left() + 3, pt.y() - 20, 86, 20)
                )
                p.fillRect(tag, QColor("#c12d79"))
                p.setPen(QColor("white"))
                p.drawText(tag, Qt.AlignmentFlag.AlignCenter, label)
                p.restore()
        if self.mode in ("create", "select"):
            p.setBrush(QColor(40, 112, 250, 28))
            p.setPen(QPen(blue, 1, Qt.PenStyle.DashLine))
            p.drawRect(self.marquee)

    def control_points(self):
        s = self.session
        if len(s.view.selected) != 1:
            return {}
        node = s.selected[0]
        if node.id not in self.widgets or s.has_flag("hidden", node.id):
            return {}
        pts = handles(self.screen_rect(self.rect_for(node.id)))
        if node is self.root:
            return {k: pts[k] for k in ("s", "se", "e")}
        return pts if s.movable(node.id) else {}

    def handle_at(self, pt):
        for key, p in self.control_points().items():
            if (pt - p).manhattanLength() <= 7:
                return key
        return ""

    def hit(self, pt, container=False):
        for i, r in self.tray.items():
            if not container and r.contains(pt):
                return i
        local = self.to_form(pt)
        if not self.rect_for(self.root.id).contains(local):
            return None
        for i in reversed(self.widgets):
            if (
                i == self.root.id
                or self.session.inactive(i)
                or self.session.has_flag("hidden", i)
                or self.session.has_flag("locked", i)
            ):
                continue
            if container and not self.session.nodes[i].spec.container:
                continue
            if self.rect_for(i).contains(local):
                parent = self.session.parents[i]
                while parent is not self.root and self.rect_for(parent.id).contains(local):
                    parent = self.session.parents[parent.id]
                if parent is self.root:
                    return i
        return self.root.id

    def place(self, qt, pt=None, size=None):
        try:
            parent = self.hit(pt, True) if pt is not None else None
            if pt is None:
                selected = self.session.selected[0]
                if selected.spec.container:
                    parent = selected.id
                else:
                    parent = self.session.parents[selected.id].id
            parent = self.session.content(self.session.nodes[parent or self.root.id]).id
            if pt is not None:
                pos = self.to_form(pt) - self.rect_for(parent).topLeft()
            else:
                count = len(self.session.nodes[parent].visual_children())
                pos = QPoint(24, 28) + QPoint(16, 16) * (count % 10)
            pos = QPoint(max(0, pos.x()), max(0, pos.y()))
            self.session.insert(qt, pos.toTuple(), size, parent)
            self.created.emit(qt)
            if not self.continuous:
                self.set_tool(None)
            self.setFocus()
        except DesignError as exc:
            self.message.emit(str(exc))

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(MIME):
            event.acceptProposedAction()

    def dropEvent(self, event):
        qt = bytes(event.mimeData().data(MIME)).decode("ascii", errors="ignore")
        if qt in CATALOG and qt != "QMainWindow":
            self.place(qt, event.position().toPoint())
            event.acceptProposedAction()

    def mousePressEvent(self, event):
        pt = event.position().toPoint()
        self.start = pt
        self.mode = ""
        self.handle = ""
        s = self.session
        target = self.hit(pt)
        if event.button() == MOUSE.MiddleButton or (
            event.button() == MOUSE.LeftButton and self.space
        ):
            self.mode = "pan"
            self.pan_at = event.globalPosition().toPoint()
            self.setCursor(CURSOR.ClosedHandCursor)
            return
        if event.button() == MOUSE.RightButton:
            if target not in s.view.selected:
                s.select([target])
            self.context.emit(event.globalPosition().toPoint())
            return
        if event.button() != MOUSE.LeftButton:
            return
        if target and self.session.nodes[target].qt == "QTabWidget":
            tabbar = self.widgets[target].tabBar()
            tab = tabbar.tabAt(tabbar.mapFrom(self.widgets[self.root.id], self.to_form(pt)))
            if tab >= 0:
                self.session.select([self.session.nodes[target].children[tab].id])
                return
        if self.tool and self.hit(pt, True):
            self.mode = "create"
            self.marquee = QRect(pt, pt)
            return
        self.handle = self.handle_at(pt)
        if self.handle:
            self.drag_origin = self.origin
            self.initial = {s.view.selected[0]: self.rect_for(s.view.selected[0])}
            self.mode = "resize"
        elif target in (None, self.root.id):
            self.mode = "select"
            self.marquee = QRect(pt, pt)
            self.prior = s.view.selected if event.modifiers() & MOD.ControlModifier else []
            s.select(self.prior)
        elif event.modifiers() & MOD.ControlModifier:
            s.select(
                [i for i in s.view.selected if i != target]
                if target in s.view.selected
                else [*s.view.selected, target]
            )
        else:
            if target not in s.view.selected:
                s.select([target])
            if s.movable(target):
                self.initial = {
                    n.id: self.rect_for(n.id) for n in s.top_selection() if s.movable(n.id)
                }
                if self.initial:
                    self.mode = "move"
        self.update()

    def _position(self, pt, modifiers):
        s = self.session
        delta = (pt - self.start) / self.zoom
        key = next(iter(self.initial))
        first = self.initial[key]
        rect = resized(first, self.handle, delta) if self.handle else first.translated(delta)
        self.guides = []
        if (
            self.snap
            and not modifiers & MOD.AltModifier
            and key != self.root.id
            and not delta.isNull()
        ):
            parent = s.parents[key]
            siblings = [
                self.rect_for(n.id)
                for n in parent.visual_children()
                if n.id not in self.initial and not s.has_flag("hidden", n.id)
            ]
            bounds = self.rect_for(parent.id)
            adjust, self.guides = snapping(
                rect,
                bounds,
                siblings,
                max(1, round(5 / self.zoom)),
                self.grid_size if self.show_grid else 0,
                self.handle,
            )
            delta += adjust
        for i, start in self.initial.items():
            rect = resized(start, self.handle, delta) if self.handle else start.translated(delta)
            if i == self.root.id:
                self.form.resize(rect.size().expandedTo(QSize(100, 60)))
                self.form.layout().activate()
            else:
                rect.translate(-self.rect_for(s.parents[i].id).topLeft())
                self.widgets[i].setGeometry(rect)
        self.image = self.form.grab()
        self.update()

    def mouseMoveEvent(self, event):
        pt = event.position().toPoint()
        if self.mode == "pan":
            pos = event.globalPosition().toPoint()
            self._pan(pos - self.pan_at)
            self.pan_at = pos
        elif self.mode in ("create", "select"):
            self.marquee = QRect(self.start, pt).normalized()
            self.update()
        elif self.mode in ("move", "resize"):
            self._position(pt, event.modifiers())
        else:
            self.hover = self.hit(pt)
            if self.hover == self.root.id:
                self.hover = None
            cursor = CURSORS.get(self.handle_at(pt), CURSOR.ArrowCursor)
            if self.space:
                cursor = CURSOR.OpenHandCursor
            elif self.tool:
                cursor = CURSOR.CrossCursor
            elif self.hover and self.session.movable(self.hover) and cursor == CURSOR.ArrowCursor:
                cursor = CURSOR.SizeAllCursor
            self.setCursor(cursor)
            self.update()

    def mouseReleaseEvent(self, event):
        pt = event.position().toPoint()
        s = self.session
        mode = self.mode
        self.mode = ""
        self.setCursor(CURSOR.OpenHandCursor if self.space else CURSOR.ArrowCursor)
        if mode in ("move", "resize") and pt == self.start:
            # Clicking a handle must not clamp a small component or change history.
            if any(self.rect_for(i) != r for i, r in self.initial.items()):
                self.rebuild()
        elif mode in ("move", "resize"):
            self._position(pt, event.modifiers())
            rects = {
                i: (
                    self.form.geometry() if i == self.root.id else self.widgets[i].geometry()
                ).getRect()
                for i in self.initial
            }
            try:
                s.geometry(rects, "调整尺寸" if self.handle else "移动组件")
            except DesignError as exc:
                self.message.emit(str(exc))
                self.rebuild()
        elif mode == "create":
            r = QRect(self.start, pt).normalized()
            size = (r.size() / self.zoom).toTuple() if min(r.width(), r.height()) > 4 else None
            self.place(self.tool, r.topLeft(), size)
        elif mode == "select" and (self.start - pt).manhattanLength() > 4:
            r = QRect(self.start, pt).normalized()
            ids = [
                i
                for i in self.widgets
                if i != self.root.id
                and not s.inactive(i)
                and not s.has_flag("hidden", i)
                and not s.has_flag("locked", i)
                and r.intersects(self.screen_rect(self.rect_for(i)))
            ]
            s.select([*self.prior, *ids])
        self.guides = []
        self.marquee = QRect()
        self.update()

    def mouseDoubleClickEvent(self, event):
        self.mode = ""
        target = self.hit(event.position().toPoint())
        if target:
            self.session.select([target])
            self.activated.emit(target)

    def _pan(self, delta):
        for bar, value in (
            (self.scroll.horizontalScrollBar(), delta.x()),
            (self.scroll.verticalScrollBar(), delta.y()),
        ):
            bar.setValue(bar.value() - value)

    def wheelEvent(self, event):
        if event.modifiers() & MOD.ControlModifier:
            point = event.position().toPoint()
            anchor = self.to_form(point)
            self.set_zoom(self.zoom + (0.1 if event.angleDelta().y() > 0 else -0.1))
            self._pan(point - self.to_canvas(anchor))
            event.accept()
        else:
            event.ignore()

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.set_tool(None)
            self.rebuild()
            self.session.select([])
        elif key == Qt.Key.Key_Space:
            self.space = True
            self.setCursor(CURSOR.OpenHandCursor)
        elif key in (Qt.Key.Key_Right, Qt.Key.Key_Left, Qt.Key.Key_Up, Qt.Key.Key_Down):
            d = 10 if event.modifiers() & MOD.ShiftModifier else 1
            try:
                self.session.move(
                    d * (int(key == Qt.Key.Key_Right) - int(key == Qt.Key.Key_Left)),
                    d * (int(key == Qt.Key.Key_Down) - int(key == Qt.Key.Key_Up)),
                )
            except DesignError as exc:
                self.message.emit(str(exc))
        else:
            super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        if event.key() == Qt.Key.Key_Space:
            self.space = False
            self.setCursor(CURSOR.ArrowCursor)
        super().keyReleaseEvent(event)

    def focusOutEvent(self, event):
        self.space = False
        super().focusOutEvent(event)

    def leaveEvent(self, event):
        self.hover = None
        self.update()


class Workspace(QScrollArea):
    def __init__(self, session, directory):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.session = session
        self.session.setParent(self)
        self.canvas = Canvas(session, self, directory)
        self.setWidget(self.canvas)
        self.project = None
        self.python_override = ""
        self.setFocusProxy(self.canvas)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "canvas") and self.canvas.auto_zoom and self.width() > 120:
            self.canvas.fit(automatic=True)
