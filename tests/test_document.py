import json
from copy import deepcopy

import pytest

from designer.components import CATALOG
from designer.core.document import DesignError, Document, Node
from designer.core.presentation import render
from designer.core.session import Session
from designer.project.serialization import dumps, loads, upgraded


def test_legacy_roundtrip(legacy):
    doc = loads(legacy.read_bytes())
    assert doc.version == 1
    assert len(doc.root.children) == 10
    assert doc.root.children[1].props["内容"] == "单行编辑框1"
    assert doc.root.children[0].events == doc.root.children[2].events
    doc.root.children[0].props["标题"] = "查询"
    old = json.loads(dumps(doc))
    assert old["子组件"][0]["子组件"][0]["组件属性"]["标题"] == "查询"
    assert loads(dumps(doc)).version == 1
    upgraded_doc = upgraded(doc)
    assert upgraded_doc.version == 2
    assert loads(dumps(upgraded_doc)) == upgraded_doc


@pytest.mark.parametrize("text", ['{"x":', "{}", '{"格式版本":7}', '{"x":1,"x":2}', "[]"])
def test_bad_files(text):
    with pytest.raises(DesignError):
        loads(text)


def test_state_and_history(qapp):
    s = Session(Document.new())
    ids = [s.insert("QPushButton", (x, x)) for x in (10, 62, 148)]
    s.select(ids)
    s.set_property("标题", "统一")
    assert {n.props["标题"] for n in s.selected} == {"统一"}
    s.align("左对齐")
    assert [n.rect[0] for n in s.selected] == [10] * 3
    s.history.undo()
    assert [n.rect[0] for n in s.selected] == [10, 62, 148]
    s.history.redo()
    s.history.setClean()
    s.move(1, 1)
    assert not s.history.isClean()
    s.history.undo()
    assert s.history.isClean()
    before = deepcopy(s.doc)
    with pytest.raises(DesignError):
        s.set_property("名称", "class")
    assert s.doc == before
    s.toggle("locked", ids[0])
    with pytest.raises(DesignError):
        s.delete()
    s.toggle("locked", ids[0])
    s.delete()
    assert len(s.nodes) == 1
    s.history.undo()
    assert s.doc == before


def test_tree_and_duplicate(qapp):
    s = Session(Document.new())
    group = s.insert("QGroupBox")
    b = s.insert("QPushButton", parent=group)
    s.bind(b, "被点击", "处理")
    s.insert("QPushButton", parent=group)
    s.select([group, b])
    s.paste(s.top_selection())
    assert len(s.nodes) == 7
    assert len({n.name for n in s.nodes.values()}) == 7
    assert s.doc.handlers() == ["处理"]
    new = s.selected[0]
    s.reparent(new.id, group)
    with pytest.raises(DesignError):
        s.reparent(group, new.id)
    s.delete()
    s.history.undo()
    assert len(s.nodes) == 7
    assert s.parents[new.id].id == group


@pytest.mark.parametrize("layout", ["自由布局", "水平布局", "垂直布局", "网格布局", "表单布局"])
def test_catalog_and_layout(qapp, layout):
    doc = Document.new()
    doc.root.props["布局"] = layout
    for component in list(CATALOG.values())[1:]:
        doc.root.children.append(Node.create(component.qt, component.name + "1"))
    assert loads(dumps(doc)) == doc
    win, objects = render(doc.root)
    assert len(objects) == sum(n.spec.visual for n in doc.root.walk())
    assert win.centralWidget().layout() is not None or layout == "自由布局"
    win.deleteLater()


def test_partial_layout_does_not_move_other_controls(qapp):
    session = Session(Document.new())
    ids = [session.insert("QPushButton", (x, 24)) for x in (40, 190, 340)]
    session.select(ids[:2])
    before = deepcopy(session.doc)
    session.layout("水平布局")
    assert len(session.doc.root.children) == 2
    group = session.selected[0]
    assert group.managed and len(group.children) == 2
    assert session.nodes[ids[2]].rect == before.root.children[2].rect
    assert session.nodes[ids[0]].rect[:2] == (0, 0)
    session.history.undo()
    assert session.doc == before
    session.history.redo()
    session.set_property("伸缩比例", 2, [ids[1]])
    assert session.nodes[ids[1]].props["伸缩比例"] == 2
    session.layout("自由布局")
    assert not session.selected[0].managed


def test_invalid_fields_rejected_but_unknown_metadata_preserved(qapp):
    s = Session(Document.new())
    s.insert("QPushButton")
    for k, v in [
        ("名称", "show"),
        ("名称", "__init__"),
        ("名称", "ui"),
        ("宽度", -10),
        ("高度", 100000),
    ]:
        with pytest.raises(DesignError):
            s.set_property(k, v)
    raw = json.loads(dumps(s.doc))
    raw["根组件"]["子组件"][0]["属性"]["列表项"] = {"future": 42}
    doc = loads(json.dumps(raw))
    form, _ = render(doc.root)
    assert json.loads(dumps(doc)) == raw
    form.deleteLater()


def test_all_legacy_boolean_properties_roundtrip(legacy):
    doc = loads(legacy.read_bytes())
    doc.root.props["固定大小"] = True
    doc.root.children[1].props.update({"密码模式": True, "只读": True})
    doc.root.children.append(Node.create("QLabel", "说明", 自动换行=True))
    result = loads(dumps(doc))
    assert result.root.props["固定大小"] is True
    assert result.root.children[1].props["密码模式"] is True
    assert result.root.children[1].props["只读"] is True
    assert result.root.children[-1].props["自动换行"] is True
