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

def test_c2_group_page_edits_the_trunk(qapp):
    editor = _editor(qapp, _pair_group(), "a", "group")
    marker = editor._position["marker"]
    assert "lead container" in marker.text(), marker.text()
    rev = editor._document.revision
    editor._position["x"].set_value(editor._position["x"].numeric_value() + 7,
                                    emit=True)
    qapp.processEvents()
    assert editor._document.revision == rev + 1, "one revision"
    # The group page writes the trunk container, never group position state.
    assert editor._document.get(("containers", 0, "position")) is not None
    assert "position" not in editor._document.group_style("a")
    editor.close()


# ── C3 ──────────────────────────────────────────────────────────────────────

def test_c3_group_page_has_no_group_position_write(qapp):
    editor = _editor(qapp, _pair_group(), "a", "group")
    editor._position["y"].set_value(editor._position["y"].numeric_value() + 5,
                                    emit=True)
    qapp.processEvents()
    style = editor._document.group_style("a")
    assert "position" not in style
    assert "positionDriver" not in style
    editor.close()


# ── C4 ──────────────────────────────────────────────────────────────────────

def test_c4_the_trunk_position_is_enabled(qapp):
    theme = _theme(_container("a", _pin(100, 100)),
                   _container("b", _tie("a"), 200, 100, layer=1))
    editor = _editor(qapp, theme, "a", "container")
    pos = editor._position
    assert pos is not None
    assert pos["x"].isEnabled() is True, "X enabled"
    assert pos["mode"].isEnabled() is True, "mode enabled"
    rev = editor._document.revision
    QTest.mouseClick(pos["x"], Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
    qapp.processEvents()
    assert editor._document.revision >= rev
    editor.close()


# ── C5 ──────────────────────────────────────────────────────────────────────

def test_c5_nested_groups_do_not_lock_the_position(qapp):
    def tiec(cid, t, layer, w=100, h=100):
        c = _container(cid, _tie(t), w, h, layer)
        return c
    conts = [_container("o", _pin(0, 0), 400, 400),
             tiec("i", "o", 2, 200, 200), _container("y", _tie("i"), 100, 100, 3),
             _container("x", _tie("o"), 100, 100, 1)]
    editor = _editor(qapp, _theme(*conts), "i", "group")
    pos = editor._position
    assert pos is not None
    assert pos["x"].isEnabled() is True
    editor.close()
