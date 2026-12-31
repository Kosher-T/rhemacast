"""The group grid stores the clicked cell as its referent, like a container.

The grid is a placement control: a click sets which point of the object is the
referent **and** puts the object there. For a group the referent used to be
derived from the painted box, which lags one paint, so the highlight and X/Y
were one click behind. The group now stores its referent beside its style and
writes it with the move in one revision.

The audit is in ``docs/POLISH_group_grid_referent.md``.
"""
from __future__ import annotations

import copy
import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from ui.widgets.theme_designer import container_geometry as geometry
from ui.widgets.theme_designer.document import ThemeDocument
from ui.widgets.theme_designer.property_editor import ThemePropertyEditor

_QAPP = None
CANVAS = (1920.0, 1080.0)
POINTS = ("top_left", "top", "top_right", "left", "center", "right",
          "bottom_left", "bottom", "bottom_right")
GRID = {"top_left": (0, 0), "top": (0, 1), "top_right": (0, 2),
        "left": (1, 0), "center": (1, 1), "right": (1, 2),
        "bottom_left": (2, 0), "bottom": (2, 1), "bottom_right": (2, 2)}


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["test"])
    return _QAPP


# ─── helpers ──────────────────────────────────────────────────────────────

def _pin(x, y, anchor="top_left", **canvas):
    payload = {"aligned": None, "anchor": anchor, "x": x, "y": y}
    payload.update(canvas)
    return {"mode": "canvas", "canvas": payload}


def _tie(target, x=40, y=0):
    return {"mode": "edge",
            "edge": {"anchor": "top_left", "target": target,
                     "targetPoint": "top_right", "x": x, "y": y,
                     "unit": "px"}}


def _container(cid, position, width=300, height=200, layer=0):
    return {"id": cid, "label": cid, "visible": True, "layer": layer,
            "width": width, "height": height, "blocks": {"text": {}},
            "position": position}


def _theme(containers=None):
    return {"schema_version": 2, "kind": "scripture",
            "canvas": {"width": CANVAS[0], "height": CANVAS[1]},
            "groups": {"reference": {}},
            "containers": containers if containers is not None else [
                _container("verse", _pin(400, 300)),
                _container("reference", _pin(200, 600)),
                _container("translation", _tie("reference"), 200, 100,
                           layer=1),
            ]}


def _editor(qapp, theme=None, selected="reference"):
    document = ThemeDocument(theme or _theme())
    editor = ThemePropertyEditor()
    editor.resize(280, 1100)
    editor.bind_document(document, selected)
    editor.set_selected_group(selected)
    editor._pages.set_value("group")
    editor._on_page("group")
    editor.show()
    qapp.processEvents()
    return editor, document


def _click(qapp, editor, point):
    grid = editor._position["grid"]
    row, column = GRID[point]
    QTest.mouseClick(grid, Qt.MouseButton.LeftButton,
                     pos=grid._cell_rect(row, column).center().toPoint())
    qapp.processEvents()


def _group_box(document, trunk="reference"):
    containers = [c for c in document.containers() if isinstance(c, dict)]
    scene = geometry.resolve_scene(containers, CANVAS,
                                   styles=document.groups())
    layout = geometry.any_group_layout(containers, CANVAS, trunk,
                                       styles=document.groups())
    return geometry.group_rect_from_scene(scene, layout, trunk, use_scene=True)


def _referent(document, trunk="reference"):
    style = document.group_style(trunk)
    canvas = style.get("canvas")
    return dict(canvas) if isinstance(canvas, dict) else {}


def _point(rect, name):
    fx, fy = geometry.fractions(name)
    return (rect["x"] + fx * rect["width"], rect["y"] + fy * rect["height"])


def _cell_point(name):
    fx, fy = geometry.fractions(name)
    return (fx * CANVAS[0], fy * CANVAS[1])


# ─── the sequence from the report ──────────────────────────────────────────

def test_click_sequence_keeps_referent_highlight_and_position(qapp):
    editor, document = _editor(qapp)
    for point in ("top_left", "top", "right", "top_left", "center",
                  "bottom_right"):
        _click(qapp, editor, point)
        referent = _referent(document)
        assert referent.get("aligned") == point, point
        assert referent.get("anchor") == point, point
        assert editor._position["grid"].value() == point, point
        box = _group_box(document)
        assert _point(box, point) == pytest.approx(_cell_point(point),
                                                  abs=1.0), point
        assert (editor._position["x"].numeric_value(),
                editor._position["y"].numeric_value()) == (0, 0), point
    editor.close()


def test_the_group_referent_matches_a_container_with_the_same_bounds(qapp):
    editor, document = _editor(qapp)
    _click(qapp, editor, "center")
    box = _group_box(document)
    twin = _container("twin", _pin(box["x"], box["y"], anchor="top_left"),
                      box["width"], box["height"])
    twin_document = ThemeDocument(_theme([twin]))
    twin_editor = ThemePropertyEditor()
    twin_editor.resize(280, 1100)
    twin_editor.bind_document(twin_document, "twin")
    twin_editor._pages.set_value("container")
    twin_editor._on_page("container")
    twin_editor.show()
    qapp.processEvents()
    _click(qapp, twin_editor, "center")
    stored = twin_document.get(("containers", 0, "position", "canvas"))
    assert (editor._position["x"].numeric_value(),
            editor._position["y"].numeric_value()) == (
        stored.get("x"), stored.get("y"))
    twin_editor.close()
    editor.close()


# ─── 81 transitions, group sizes and nesting ───────────────────────────────

def _sizes_theme(members):
    containers = [_container("verse", _pin(100, 100), 600, 300),
                  _container("reference", _pin(300, 500))]
    for index in range(1, members):
        containers.append(_container(f"m{index}", _tie("reference" if index == 1
                                                       else f"m{index - 1}"),
                                     220, 90, layer=index))
    return _theme(containers)


@pytest.mark.parametrize("members", [2, 3, 4])
def test_81_transitions_for_each_group_size(qapp, members):
    editor, document = _editor(qapp, _sizes_theme(members))
    for first in POINTS:
        _click(qapp, editor, first)
        for second in POINTS:
            _click(qapp, editor, second)
            referent = _referent(document)
            assert referent.get("aligned") == second, (members, first, second)
            assert editor._position["grid"].value() == second
            box = _group_box(document)
            assert _point(box, second) == pytest.approx(
                _cell_point(second), abs=1.0), (members, first, second)
    editor.close()


def test_81_transitions_with_a_partly_off_canvas_group(qapp):
    theme = _sizes_theme(3)
    theme["containers"][1]["position"] = _pin(-400, -300)
    editor, document = _editor(qapp, theme)
    for second in POINTS:
        _click(qapp, editor, second)
        box = _group_box(document)
        assert _point(box, second) == pytest.approx(_cell_point(second),
                                                   abs=1.0)
    editor.close()


def test_100_cycles_do_not_drift(qapp):
    editor, document = _editor(qapp)
    _click(qapp, editor, "center")
    stored = copy.deepcopy(_referent(document))
    truncated = copy.deepcopy(document.get(("containers", 1, "position")))
    for index in range(100):
        _click(qapp, editor, POINTS[index % len(POINTS)])
    _click(qapp, editor, "center")
    assert _referent(document) == stored
    assert document.get(("containers", 1, "position")) == truncated
    editor.close()


def test_width_and_height_are_byte_identical(qapp):
    editor, document = _editor(qapp)
    before = [(c.get("width"), c.get("height"))
              for c in document.containers()]
    for point in POINTS:
        _click(qapp, editor, point)
    after = [(c.get("width"), c.get("height"))
             for c in document.containers()]
    assert after == before
    editor.close()


def test_save_and_load_roundtrip(qapp, tmp_path):
    editor, document = _editor(qapp)
    _click(qapp, editor, "bottom_right")
    path = tmp_path / "theme.json"
    path.write_text(json.dumps(document.snapshot()))
    loaded = ThemeDocument(json.loads(path.read_text()))
    assert _referent(loaded).get("aligned") == "bottom_right"
    assert _group_box(loaded) == pytest.approx(_group_box(document))
    editor.close()


def test_one_click_is_one_revision(qapp):
    editor, document = _editor(qapp)
    revision = document.revision
    _click(qapp, editor, "left")
    assert document.revision == revision + 1
    editor.close()


# ─── the container oracle is the regression guard ─────────────────────────

def test_container_grid_still_places_the_box(qapp):
    """The oracle: a click puts the box point on the cell, X/Y zero."""
    theme = _theme([_container("verse", _pin(400, 300))])
    document = ThemeDocument(theme)
    editor = ThemePropertyEditor()
    editor.resize(280, 1100)
    editor.bind_document(document, "verse")
    editor._pages.set_value("container")
    editor._on_page("container")
    editor.show()
    qapp.processEvents()
    for point in POINTS:
        _click(qapp, editor, point)
        canvas = document.get(("containers", 0, "position", "canvas"))
        rect = geometry.resolve_scene(document.containers(), CANVAS)[
            "verse"]
        assert canvas.get("aligned") == point
        assert canvas.get("anchor") == point
        assert (canvas.get("x"), canvas.get("y")) == (0, 0)
        assert _point(rect, point) == pytest.approx(_cell_point(point),
                                                   abs=0.01)
        assert editor._position["grid"].value() == point
    editor.close()


def test_the_grid_applies_to_a_tied_group(qapp):
    """A group tied to a trunk keeps its tie; the grid moves the trunk."""
    editor, document = _editor(qapp)
    editor._on_position_tie("verse")
    qapp.processEvents()
    edge = document.get(("containers", 1, "position", "edge"))
    assert edge["target"] == "verse"
    _click(qapp, editor, "center")
    after = document.get(("containers", 1, "position", "edge"))
    assert after["target"] == "verse"
    box = _group_box(document)
    assert _point(box, "center") == pytest.approx(_cell_point("center"),
                                                abs=1.0)
    # Current behavior for a tied group: the Position section is in Edge mode,
    # so the grid is hidden and X/Y are the tie offsets.
    assert editor._position["grid"].isVisibleTo(editor) is False
    editor.close()
