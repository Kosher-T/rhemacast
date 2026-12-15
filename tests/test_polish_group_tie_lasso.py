"""Group-owned ties draw a rope, and the group boundary follows them.

Inventory in docs/POLISH_group_tie_lasso.md. The Stage's rope list is read
directly, like the other rope tests; the Group tab write path uses a shown
ThemePropertyEditor.
"""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import QPointF
from PyQt6.QtWidgets import QApplication

from ui.widgets.theme_designer.container_workspace import ContainerWorkspace
from ui.widgets.theme_designer.document import ThemeDocument

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["test"])
    return _QAPP


def _pin(x, y):
    return {"mode": "canvas",
            "canvas": {"aligned": None, "anchor": "top_left", "x": x, "y": y}}


def _tie(target, *, kind=None, anchor="top_left", point="top_right",
         x=40, y=0, unit="px", d=None, canvas_point=None):
    edge = {"anchor": anchor, "target": target, "targetPoint": point,
            "x": x, "y": y, "unit": unit}
    if kind:
        edge["targetKind"] = kind
    if canvas_point is not None:
        edge.pop("targetPoint", None)
        edge["canvasPoint"] = canvas_point
        edge["edge"] = "left"
    if d is not None:
        edge.pop("x", None)
        edge.pop("y", None)
        edge["edge"] = "left"
        edge["d"] = d
        edge["axis"] = "x"
    return {"mode": "edge", "edge": edge}


def _container(cid, position, width=300, height=200, layer=0):
    return {"id": cid, "label": cid.upper(), "type": "verse", "visible": True,
            "layer": layer, "width": width, "height": height,
            "position": position, "blocks": {"text": {}, "body": {}}}


def _theme(containers, groups=None):
    return {"kind": "scripture", "canvas": {"width": 1920, "height": 1080},
            "containers": containers, "groups": groups or {}}


def _workspace(qapp, theme, selected=""):
    document = ThemeDocument(theme)
    workspace = ContainerWorkspace()
    workspace.resize(900, 700)
    workspace.bind_document(document, selected)
    workspace.show()
    qapp.processEvents()
    return workspace, document


def _ropes(workspace):
    return {(rope.owner, rope.target): rope
            for rope in workspace.canvas.surface.ropes()}


# ─── the lasso ──────────────────────────────────────────────────────────────

def test_group_tied_to_a_container_draws_a_rope(qapp):
    """Inventory 5: a group's own tie draws a rope like a container tie."""
    theme = _theme(
        [_container("a", _pin(100, 100)),
         _container("b", _tie("a"), layer=1),
         _container("c", _pin(900, 100), layer=2)],
        {"a": {"positionDriver": "group",
               "position": _tie("c", point="top_left", x=-800)}})
    workspace, _document = _workspace(qapp, theme, "a")

    rope = _ropes(workspace)[("a", "c")]
    assert rope.group is True
    # Start: the group box's own anchor point (a+b box starts at 100,100).
    assert rope.start == QPointF(100.0, 100.0)
    # End: the target container's chosen target point.
    assert rope.end == QPointF(900.0, 100.0)
    workspace.close()


def test_group_tied_to_a_group_ends_on_the_target_box(qapp):
    """Inventory 5: a group target uses the target group's box point."""
    theme = _theme(
        [_container("a", _pin(100, 100)),
         _container("b", _tie("a"), layer=1),
         _container("d", _pin(900, 100)),
         _container("e", _tie("d"), layer=1)],
        {"a": {"positionDriver": "group",
               "position": _tie("d", kind="group")}})
    workspace, _document = _workspace(qapp, theme, "a")

    rope = _ropes(workspace)[("a", "d")]
    # d's group box is 900..1540 wide; top_right is its right edge.
    assert rope.end == QPointF(1540.0, 100.0)
    assert rope.start.x() == pytest.approx(1580.0)
    workspace.close()


def test_group_tied_to_the_canvas_draws_to_the_canvas_point(qapp):
    """Inventory 5: a canvas-target group tie keeps the canvas end rule."""
    theme = _theme(
        [_container("a", _pin(100, 100)),
         _container("b", _tie("a"), layer=1)],
        {"a": {"positionDriver": "group",
               "position": _tie("canvas", canvas_point="top_left")}})
    workspace, _document = _workspace(qapp, theme, "a")

    rope = _ropes(workspace)[("a", "canvas")]
    assert rope.end == QPointF(0.0, 0.0)
    assert rope.label.startswith("x ")
    workspace.close()


def test_a_group_placed_by_its_trunk_draws_no_group_rope(qapp):
    """Inventory 6: a stored group position is ignored when the trunk drives."""
    theme = _theme(
        [_container("a", _pin(100, 100)),
         _container("b", _tie("a"), layer=1),
         _container("c", _pin(900, 100), layer=2)],
        {"a": {"positionDriver": "trunk", "position": _tie("c")}})
    workspace, _document = _workspace(qapp, theme, "a")

    assert ("a", "c") not in _ropes(workspace)
    workspace.close()


# ─── the group box ─────────────────────────────────────────────────────────

def test_group_box_is_drawn_for_a_group_with_its_own_tie(qapp):
    """Inventory 7: the boundary stays on the resolved box of the group."""
    theme = _theme(
        [_container("a", _pin(100, 100)),
         _container("b", _tie("a"), layer=1),
         _container("c", _pin(900, 100), layer=2)],
        {"a": {"positionDriver": "group",
               "position": _tie("c", point="top_left", x=-800)}})
    workspace, _document = _workspace(qapp, theme, "a")

    box = workspace._group_scene()["a"]["rect"]
    assert (box["x"], box["y"]) == (100.0, 100.0)
    assert (box["width"], box["height"]) == (640.0, 200.0)
    workspace.close()


def test_container_tied_to_a_group_ends_on_the_padded_box(qapp):
    """Inventory 2: the rope ends on the group box the Stage draws."""
    theme = _theme(
        [_container("d", _pin(900, 100)),
         _container("e", _tie("d"), layer=1),
         _container("b", _tie("d", kind="group"), layer=2)],
        {"d": {"padding": 20}})
    workspace, _document = _workspace(qapp, theme, "b")

    rope = _ropes(workspace)[("b", "d")]
    # Members end at 1540; the padded group box adds 20.
    assert rope.end.x() == pytest.approx(1560.0)
    workspace.close()


# ─── the Group tab write path ───────────────────────────────────────────────

def test_the_group_tab_tie_row_writes_the_group_position(qapp):
    """Inventory 5: tying from the Group tab stores the group's own tie."""
    from ui.widgets.theme_designer import ThemePropertyEditor

    theme = _theme(
        [_container("a", _pin(100, 100)),
         _container("b", _tie("a"), layer=1),
         _container("c", _pin(900, 100), layer=2)])
    editor = ThemePropertyEditor()
    editor.resize(240, 1000)
    editor.load_theme(theme, "a")
    editor._pages.set_value("container")
    editor._on_page("container")
    editor.show()
    qapp.processEvents()
    editor.set_selected_group("a")
    editor._pages.set_value("group")
    editor._on_page("group")
    qapp.processEvents()

    editor._on_position_tie("c")
    qapp.processEvents()

    style = editor._document.groups()["a"]
    assert style["position"]["edge"]["target"] == "c"
    assert style["position"]["edge"]["targetKind"] == "container"
    assert style["positionDriver"] == "group"
    editor.close()
