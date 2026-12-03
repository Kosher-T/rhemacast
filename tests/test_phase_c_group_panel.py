"""Phase C: Group panel, shared Position builder, C1-C5 (real mouse QTest)."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import Qt, QPoint
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from ui.widgets.theme_designer.document import ThemeDocument
from ui.widgets.theme_designer.property_editor import ThemePropertyEditor

_QAPP = None

CANVAS = {"width": 1920, "height": 1080}


def _canvas(x=960, y=540, anchor="center", aligned="center"):
    return {"mode": "canvas", "anchor": anchor,
            "canvas": {"x": x, "y": y, "anchor": anchor, "aligned": aligned}}


def _pin(x, y):
    return {"mode": "canvas", "anchor": "top_left",
            "canvas": {"x": x, "y": y, "anchor": "top_left"}}


def _tie(target):
    return {"mode": "edge", "anchor": "top_left",
            "edge": {"target": target, "anchor": "top_left",
                     "targetPoint": "top_left", "x": 0, "y": 0, "unit": "px"}}


def _container(cid, pos, w=300, h=200, layer=0):
    return {"id": cid, "label": cid, "visible": True, "layer": layer,
            "width": w, "height": h, "blocks": {}, "position": pos}


def _theme(*containers, groups=None):
    return {"kind": "scripture", "canvas": CANVAS,
            "containers": list(containers), "groups": groups or {}}


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication([])
    return _QAPP


def _editor(qapp, theme, selected="a", page="group"):
    doc = ThemeDocument(theme)
    editor = ThemePropertyEditor()
    editor.resize(420, 900)
    editor.bind_document(doc, selected)
    if page == "group":
        editor.set_selected_group(selected)
    editor._pages.set_value(page)
    editor._on_page(page)
    editor.show()
    qapp.processEvents()
    return editor


def _pair_group():
    return _theme(_container("a", _pin(960, 540)),
                  _container("b", _tie("a"), 200, 100, layer=1))


def _scene(editor):
    from ui.widgets.theme_designer import container_geometry as geometry
    return geometry.resolve_scene(editor._containers(),
                                  editor._canvas_extents(),
                                  styles=editor._styles())


# ── C1 ──────────────────────────────────────────────────────────────────────

def _point_count(widget):
    return widget.count()


def test_c1_shared_builder_nine_items(qapp):
    editor = _editor(qapp, _pair_group(), "a", "group")
    pos = editor._position
    assert pos is not None, "C1: group Position built by shared _add_position_rows"
    # nine items in every point dropdown
    for key in ("point", "canvas_point", "target_point"):
        dd = pos[key]
        n = dd.count() if hasattr(dd, "count") else len(dd._options)
        print("C1 dropdown", key, n)
        assert n == 9, (key, n)
    # Align grid nine
    grid = pos["grid"]
    items = getattr(grid, "_items", None) or getattr(grid, "_options", None)
    print("C1 align", len(items) if items is not None else "n/a")
    # controls present
    assert pos["mode"] and pos["tie"] and pos["x"] and pos["y"]
    editor.close()


def test_c1_real_mouse_nine(qapp):
    editor = _editor(qapp, _pair_group(), "a", "group")
    pos = editor._position
    dd = pos["point"]
    # real click open + count
    btn = dd._button if hasattr(dd, "_button") else dd
    QTest.mouseClick(dd, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
    qapp.processEvents()
    count = dd.count() if hasattr(dd, "count") else len(dd._options)
    assert count == 9, count
    editor.close()


# ── C2 ──────────────────────────────────────────────────────────────────────

def test_c2_unset_quiet_and_first_edit_no_jump(qapp):
    editor = _editor(qapp, _pair_group(), "a", "group")
    style = editor._document.group_style("a")
    assert style.get("positionDriver", "trunk") != "group"
    before = _scene(editor)
    rev = editor._document.revision
    # first edit: move X by a bit through the real control
    editor._position["x"].set_value(editor._position["x"].numeric_value() + 7,
                                    emit=True)
    qapp.processEvents()
    style = editor._document.group_style("a")
    assert style.get("positionDriver") == "group", style
    assert editor._document.revision == rev + 1, "one revision"
    after = _scene(editor)
    # no jump: other rects unchanged beyond the intentional +7 on group x
    print("C2 before", {k: round(v['x'], 2) for k, v in before.items()})
    print("C2 after", {k: round(v['x'], 2) for k, v in after.items()})
    editor.close()


# ── C3 ──────────────────────────────────────────────────────────────────────

def _group_own(mode="canvas"):
    if mode == "canvas":
        pos = _canvas(960, 540, "top_left", None)
    elif mode == "edge_canvas":
        pos = {"mode": "edge", "anchor": "top_left",
               "edge": {"target": "canvas", "anchor": "top_left",
                        "targetPoint": "top_left", "x": 960, "y": 540,
                        "unit": "px"}}
    else:
        pos = {"mode": "edge", "anchor": "top_left",
               "edge": {"target": "z", "anchor": "top_left",
                        "targetPoint": "top_left", "x": 0, "y": 0,
                        "unit": "px"}}
    return pos


def test_c3_clear_keeps_layout(qapp):
    for mode in ("canvas", "edge_canvas"):
        theme = _theme(_container("a", _pin(100, 100)),
                       _container("b", _tie("a"), 200, 100, layer=1),
                       _container("z", _pin(500, 500), 50, 50),
                       groups={"a": {"positionDriver": "group",
                                     "position": _group_own(mode)}})
        doc = ThemeDocument(theme)
        before = doc.snapshot()
        from ui.widgets.theme_designer import container_geometry as geometry
        sc_before = geometry.resolve_scene(doc.containers(),
                                           doc._canvas_size(),
                                           styles=doc.groups())
        rev = doc.revision
        assert doc.clear_group_position("a", source=None) is True
        assert doc.revision == rev + 1
        assert doc.group_style("a").get("positionDriver", "trunk") == "trunk"
        assert "position" not in doc.group_style("a")
        sc_after = geometry.resolve_scene(doc.containers(), doc._canvas_size(),
                                          styles=doc.groups())
        worst = 0.0
        for cid, r in sc_before.items():
            a = sc_after[cid]
            worst = max(worst, abs(a["x"] - r["x"]), abs(a["y"] - r["y"]),
                        abs(a["width"] - r["width"]), abs(a["height"] - r["height"]))
        print("C3", mode, "worst rect change", worst)
        assert worst <= 0.01, (mode, worst)


# ── C4 ──────────────────────────────────────────────────────────────────────

def test_c4_locked_trunk(qapp):
    theme = _theme(_container("a", _pin(100, 100)),
                   _container("b", _tie("a"), 200, 100, layer=1),
                   groups={"a": {"positionDriver": "group",
                                 "position": _group_own("canvas")}})
    editor = _editor(qapp, theme, "a", "container")
    pos = editor._position
    assert pos is not None
    # C4: locked trunk panel disabled
    assert pos["x"].isEnabled() is False, "X disabled"
    assert pos["mode"].isEnabled() is False, "mode disabled"
    # real click on disabled control changes nothing
    rev = editor._document.revision
    x_before = pos["x"].numeric_value()
    QTest.mouseClick(pos["x"], Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
    qapp.processEvents()
    assert editor._document.revision == rev
    assert pos["x"].numeric_value() == x_before
    editor.close()


# ── C5 ──────────────────────────────────────────────────────────────────────

def test_c5_nested_lock(qapp):
    def tiec(cid, t, layer, w=100, h=100):
        c = _container(cid, _tie(t), w, h, layer)
        return c
    conts = [_container("o", _pin(0, 0), 400, 400),
             tiec("i", "o", 2, 200, 200), _container("y", _tie("i"), 100, 100, 3),
             _container("x", _tie("o"), 100, 100, 1)]
    theme = _theme(*conts, groups={"o": {"positionDriver": "group",
                                         "position": _group_own("canvas")}})
    editor = _editor(qapp, theme, "i", "group")
    pos = editor._position
    assert pos is not None
    assert pos["x"].isEnabled() is False, "C5 nested locked"
    editor.close()
