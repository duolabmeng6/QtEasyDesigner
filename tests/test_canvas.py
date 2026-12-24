from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from designer.canvas.surface import Workspace
from designer.core.document import Document
from designer.core.session import Session


@pytest.fixture
def workspace(qtbot):
    session = Session(Document.new())
    w = Workspace(session, Path("."))
    qtbot.addWidget(w)
    w.resize(850, 650)
    w.show()
    qtbot.waitExposed(w)
    w.canvas.snap = False
    return w


def drag(c, start, end):
    QTest.mousePress(c, Qt.MouseButton.LeftButton, pos=start)
    for k in range(1, 6):
        QTest.mouseMove(c, start + (end - start) * (k / 5))
    QTest.mouseRelease(c, Qt.MouseButton.LeftButton, pos=end)


@pytest.mark.parametrize("zoom", [1, 0.75, 1.5])
def test_draw_drag_resize_undo(workspace, qtbot, zoom):
    c = workspace.canvas
    c.set_zoom(zoom)
    s = workspace.session
    c.set_tool("QPushButton")
    start = c.to_canvas(QPoint(60, 60))
    drag(c, start, c.to_canvas(QPoint(180, 100)))
    n = s.selected[0]
    assert n.qt == "QPushButton"
    assert n.rect[:2] == (60, 60)
    center = c.to_canvas(QPoint(100, 80))
    assert c.hit(center) == n.id
    drag(c, center, center + QPoint(40, 20) * zoom)
    assert s.selected[0].rect[:2] == (100, 80)
    assert s.history.count() == 2
    handle = c.control_points()["se"]
    drag(c, handle, handle + QPoint(20, 8) * zoom)
    assert s.selected[0].rect[2:] == (n.rect[2] + 20, n.rect[3] + 8)
    s.history.undo()
    s.history.undo()
    assert s.selected[0].rect == n.rect


def test_nested_and_hidden(workspace):
    c = workspace.canvas
    s = workspace.session
    parent = s.insert("QGroupBox", (40, 40))
    c.place("QLineEdit", c.to_canvas(QPoint(80, 80)))
    node = s.selected[0]
    assert s.parents[node.id].id == parent
    assert node.rect[:2] == (40, 40)
    assert c.hit(c.to_canvas(QPoint(90, 90))) == node.id
    s.toggle("hidden", parent)
    assert c.hit(c.to_canvas(QPoint(90, 90))) == s.doc.root.id
    assert node.props["可视"] is True


def test_smart_snap_and_grid():
    from PySide6.QtCore import QRect

    from designer.canvas.geometry import snapping

    bounds = QRect(0, 0, 650, 480)
    siblings = [QRect(50, 60, 100, 32), QRect(50, 112, 100, 32)]
    correction, guides = snapping(QRect(54, 166, 100, 32), bounds, siblings, 5)
    assert correction == QPoint(-4, -2)
    assert (1, 164, "20 px") in guides
    correction, guides = snapping(QRect(371, 271, 82, 33), bounds, siblings, 5, 8)
    assert correction == QPoint(-3, 1)
    correction, guides = snapping(QRect(360, 200, 103, 32), bounds, siblings, 5, 0, "e")
    assert correction == QPoint(-3, 0)


@pytest.mark.parametrize("qt", ["QTabWidget", "QStackedWidget", "QScrollArea", "QSplitter"])
def test_content_pages(workspace, qt):
    s = workspace.session
    c = workspace.canvas
    host = s.insert(qt, (20, 20))
    n = s.nodes[host]
    if qt == "QTabWidget":
        bar = c.widgets[host].tabBar()
        pt = bar.mapTo(c.widgets[c.root.id], bar.tabRect(1).center())
        QTest.mouseClick(c, Qt.MouseButton.LeftButton, pos=c.to_canvas(pt))
        assert s.selected[0].id == n.children[1].id
        assert c.widgets[host].currentIndex() == 1
    if qt in ("QTabWidget", "QStackedWidget"):
        s.add_page()
        page = s.selected[0].id
        assert c.widgets[host].currentIndex() == 2
        assert s.nodes[host].props["当前页"] == 0
    else:
        page = n.children[0].id if qt == "QScrollArea" else host
    btn = s.insert("QPushButton", (12, 12), parent=host)
    assert s.parents[btn].id == page
    if qt in ("QTabWidget", "QStackedWidget"):
        s.select([n.children[0].id])
        assert s.inactive(btn)
        assert c.widgets[host].currentIndex() == 0
        s.select([btn])
        assert not s.inactive(btn)
        assert c.widgets[host].currentIndex() == 2
        s.select([page])
        s.delete()
        assert btn not in s.nodes
        s.history.undo()
        assert btn in s.nodes
        assert c.widgets[host].currentIndex() == 2


def test_form_handle_tracks_mouse_without_layout_jump(workspace):
    c = workspace.canvas
    before = c.origin
    start = c.control_points()["se"]
    QTest.mousePress(c, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(c, start + QPoint(60, 30))
    assert c.origin == before
    assert c.control_points()["se"] == start + QPoint(60, 30)
    QTest.mouseRelease(c, Qt.MouseButton.LeftButton, pos=start + QPoint(60, 30))
    assert c.root.rect[2:] == (700, 450)
    c.session.history.undo()
    assert c.root.rect[2:] == (640, 420)


def test_click_preserves_small_dimensions_and_history(workspace):
    c = workspace.canvas
    i = c.session.insert("QFrame", (50, 60), (80, 1))
    point = c.control_points()["s"]
    count = c.session.history.count()
    QTest.mouseClick(c, Qt.MouseButton.LeftButton, pos=point)
    assert c.session.nodes[i].rect == (50, 60, 80, 1)
    assert c.session.history.count() == count
