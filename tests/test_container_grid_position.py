"""The Position grid changes what X/Y mean; it never moves a free container.

Clicking an anchor cell sets the box point X/Y refer to and re-solves X/Y in
the same revision, so the rendered rectangle is identical. X/Y always show the
true position for the active payload. The group page's grid is a placement
control (it uses the virtual group points) and is covered in
``test_group_ties.py``.

The audit is in ``docs/POLISH_container_grid_position.md``.
"""
from __future__ import annotations

import copy
import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import QPoint, QPointF, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from ui.widgets.theme_designer import container_geometry as geometry
from ui.widgets.theme_designer.container_workspace import (
    ContainerWorkspace,
)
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
                     "targetPoint": "top_left", "x": x, "y": y, "unit": "px"}}


def _container(cid, position, width=300, height=200, layer=0):
    return {"id": cid, "label": cid, "visible": True, "layer": layer,
            "width": width, "height": height, "blocks": {"text": {}},
            "position": position}


def _theme(containers=None, groups=None):
    return {"schema_version": 2, "kind": "scripture",
            "canvas": {"width": CANVAS[0], "height": CANVAS[1]},
            "containers": containers if containers is not None else [
                _container("verse", _pin(400, 300), 600, 300),
                _container("reference", _pin(1200, 700), 300, 120, layer=1),
                _container("translation", _tie("reference"), 200, 80, layer=2),
            ],
            "groups": groups if groups is not None else {}}


def _editor(qapp, theme=None, selected="verse"):
    document = ThemeDocument(theme or _theme())
    editor = ThemePropertyEditor()
    editor.resize(280, 1100)
    editor.bind_document(document, selected)
    editor._pages.set_value("container")
    editor._on_page("container")
    editor.show()
    qapp.processEvents()
    return editor, document


def _click_grid(qapp, editor, point):
    grid = editor._position["grid"]
    row, column = GRID[point]
    QTest.mouseClick(grid, Qt.MouseButton.LeftButton,
                     pos=grid._cell_rect(row, column).center().toPoint())
    qapp.processEvents()


def _scene(document, cid="verse"):
    return geometry.resolve_scene(document.containers(), CANVAS,
                                  styles=document.groups())[cid]


def _stored(document, cid="verse"):
    index = document.container_index(cid)
    return document.get(("containers", index, "position", "canvas"))


def _same(first, second, tolerance=0.01):
    return all(abs(float(first[key]) - float(second[key])) <= tolerance
               for key in ("x", "y", "width", "height"))


def _reproduces(document, cid="verse"):
    """Stored payload, through the resolver, gives the rendered rect."""
    index = document.container_index(cid)
    container = document.get(("containers", index))
    return geometry.container_rect(container, CANVAS,
                                   document.containers())


def _field_xy(editor):
    return (editor._position["x"].numeric_value(),
            editor._position["y"].numeric_value())


def _model_xy(document, cid="verse"):
    """The pin X/Y of the active payload, as the fields should show it."""
    position = document.get(("containers", document.container_index(cid),
                             "position"))
    rect = _scene(document, cid)
    canvas = dict((position or {}).get("canvas") or {})
    aligned = canvas.get("aligned")
    if aligned in geometry.FRACTIONS and canvas.get("offsets"):
        ax, ay = geometry.fractions(canvas.get("anchor") or aligned)
        pin_x = rect["x"] + ax * rect["width"]
        pin_y = rect["y"] + ay * rect["height"]
        alx, aly = geometry.fractions(aligned)
        return ((pin_x - alx * CANVAS[0]) * geometry.offset_sign(alx),
                (pin_y - aly * CANVAS[1]) * geometry.offset_sign(aly))
    anchor = canvas.get("anchor") or "top_left"
    ax, ay = geometry.fractions(anchor)
    return (rect["x"] + ax * rect["width"], rect["y"] + ay * rect["height"])


# ─── ITEM 1: the 81 transitions preserve the rect ─────────────────────────

def test_81_anchor_transitions_keep_the_rect(qapp):
    editor, document = _editor(qapp)
    for first in POINTS:
        _click_grid(qapp, editor, first)
        for second in POINTS:
            before = dict(_scene(document))
            stored_w = document.get(("containers", 0, "width"))
            stored_h = document.get(("containers", 0, "height"))
            _click_grid(qapp, editor, second)
            after = _scene(document)
            assert _same(before, after), (first, second)
            payload = _stored(document)
            assert payload["aligned"] == second, (first, second)
            assert payload["anchor"] == second, (first, second)
            assert _same(_reproduces(document), after), (first, second)
            assert editor._position["grid"].value() == second
            assert document.get(("containers", 0, "width")) == stored_w
            assert document.get(("containers", 0, "height")) == stored_h
    editor.close()


def test_grid_click_is_one_revision(qapp):
    editor, document = _editor(qapp)
    revision = document.revision
    _click_grid(qapp, editor, "center")
    assert document.revision == revision + 1
    editor.close()


def _pin_of(rect, point):
    ax, ay = geometry.fractions(point)
    return (rect["x"] + ax * rect["width"], rect["y"] + ay * rect["height"])


def test_grown_container_keeps_its_painted_pin(qapp):
    editor, document = _editor(qapp)
    scene = geometry.resolve_scene(document.containers(), CANVAS)
    painted = {cid: (r["x"], r["y"], r["width"], r["height"])
               for cid, r in scene.items()}
    painted["verse"] = (painted["verse"][0], painted["verse"][1],
                        painted["verse"][2], painted["verse"][3] + 140)
    editor.set_painted_rects(painted)
    grown = {"x": painted["verse"][0], "y": painted["verse"][1],
             "width": painted["verse"][2], "height": painted["verse"][3]}
    for point in POINTS:
        _click_grid(qapp, editor, point)
        resolved = _reproduces(document)
        assert _pin_of(resolved, point) == pytest.approx(
            _pin_of(grown, point), abs=0.01), point
    editor.close()


def test_partly_off_canvas_is_not_clamped(qapp):
    theme = _theme([_container("verse", _pin(-200, -120), 400, 260)])
    editor, document = _editor(qapp, theme)
    for point in POINTS:
        before = _scene(document)
        _click_grid(qapp, editor, point)
        after = _scene(document)
        assert _same(before, after), point
    editor.close()


def test_one_container_theme(qapp):
    theme = _theme([_container("verse", _pin(500, 400))])
    editor, document = _editor(qapp, theme)
    for point in POINTS:
        before = _scene(document)
        _click_grid(qapp, editor, point)
        assert _same(before, _scene(document)), point
        assert _stored(document)["aligned"] == point
    editor.close()


def test_container_in_a_group_keeps_its_rect(qapp):
    editor, document = _editor(qapp, _theme([
        _container("verse", _pin(400, 300), 600, 300),
        _container("reference", _pin(1200, 700), 300, 120, layer=1),
        _container("translation", _tie("reference"), 200, 80, layer=2),
    ]), selected="translation")
    for point in POINTS:
        before = _scene(document, "translation")
        _click_grid(qapp, editor, point)
        after = _scene(document, "translation")
        assert _same(before, after), point
    editor.close()


def test_grid_uses_painted_rect_when_grown(qapp):
    editor, document = _editor(qapp)
    painted = {cid: (r["x"], r["y"], r["width"], r["height"])
               for cid, r in geometry.resolve_scene(
                   document.containers(), CANVAS).items()}
    painted["verse"] = (painted["verse"][0], painted["verse"][1],
                        painted["verse"][2] + 80,
                        painted["verse"][3] + 40)
    editor.set_painted_rects(painted)
    _click_grid(qapp, editor, "center")
    resolved = _reproduces(document)
    grown = {"x": painted["verse"][0], "y": painted["verse"][1],
             "width": painted["verse"][2], "height": painted["verse"][3]}
    # The solved payload keeps the painted box's centre, and no size is stored.
    assert _pin_of(resolved, "center") == pytest.approx(
        _pin_of(grown, "center"), abs=0.01)
    assert (resolved["width"], resolved["height"]) == pytest.approx((600, 300))
    editor.close()


def test_100_cycles_do_not_drift(qapp):
    editor, document = _editor(qapp)
    _click_grid(qapp, editor, "center")
    stored = copy.deepcopy(_stored(document))
    for index in range(100):
        _click_grid(qapp, editor, POINTS[index % len(POINTS)])
    _click_grid(qapp, editor, "center")
    assert _stored(document) == stored
    editor.close()


def test_save_and_load_roundtrip(qapp, tmp_path):
    editor, document = _editor(qapp)
    _click_grid(qapp, editor, "bottom_right")
    path = tmp_path / "theme.json"
    path.write_text(json.dumps(document.snapshot()))
    loaded = ThemeDocument(json.loads(path.read_text()))
    assert _same(_scene(loaded), _scene(document))
    assert _stored(loaded) == _stored(document)
    editor.close()


# ─── ITEM 1: hit areas match the drawn cells ───────────────────────────────

def test_every_cell_centre_and_edge_hits_its_cell(qapp):
    editor, _document = _editor(qapp)
    grid = editor._position["grid"]
    for point, (row, column) in GRID.items():
        rect = grid._cell_rect(row, column)
        assert grid._anchor_at(rect.center()) == point, point
        for x in (rect.left() + 1, rect.right() - 1):
            for y in (rect.top() + 1, rect.bottom() - 1):
                assert grid._anchor_at(QPointF(x, y)) == point, (point, x, y)
    editor.close()


def test_the_grid_has_nine_cells_and_no_fill(qapp):
    editor, _document = _editor(qapp)
    grid = editor._position["grid"]
    assert grid.options() == list(POINTS)
    editor.close()


# ─── ITEM 2: X and Y follow the model on every route ───────────────────────

def test_x_y_after_a_grid_click(qapp):
    editor, document = _editor(qapp)
    for point in POINTS:
        _click_grid(qapp, editor, point)
        want = _model_xy(document)
        assert _field_xy(editor) == pytest.approx(want, abs=0.01), point
    editor.close()


def test_x_y_after_typing_in_the_field(qapp):
    editor, document = _editor(qapp)
    editor._position["x"].set_value(250, emit=True)
    qapp.processEvents()
    assert _field_xy(editor)[0] == pytest.approx(250)
    assert _scene(document)["x"] == pytest.approx(250)
    editor.close()


def test_x_y_after_a_keyboard_nudge(qapp):
    editor, document = _editor(qapp)
    workspace = ContainerWorkspace()
    workspace.resize(700, 600)
    workspace.bind_document(document, "verse")
    workspace.show()
    qapp.processEvents()
    QTest.keyClick(workspace.canvas.surface, Qt.Key.Key_Right)
    qapp.processEvents()
    assert _field_xy(editor) == pytest.approx(_model_xy(document), abs=0.01)
    workspace.close()
    editor.close()


def test_x_y_after_selection_change(qapp):
    editor, document = _editor(qapp)
    _click_grid(qapp, editor, "center")
    editor.set_selected_container("reference")
    qapp.processEvents()
    assert editor._position["grid"].value() == "top_left"
    editor.set_selected_container("verse")
    qapp.processEvents()
    assert editor._position["grid"].value() == "center"
    editor.close()


def test_x_y_after_external_edit(qapp):
    editor, document = _editor(qapp)
    changed = document.snapshot()
    changed["containers"][0]["position"] = {
        "mode": "canvas",
        "canvas": {"aligned": "bottom_right", "anchor": "bottom_right",
                   "offsets": True, "x": 10, "y": 20}}
    document.replace(changed, source=object())
    qapp.processEvents()
    assert editor._position["grid"].value() == "bottom_right"
    assert _field_xy(editor) == pytest.approx(_model_xy(document), abs=0.01)
    editor.close()


def test_preview_snapshot_updates_x_y_in_place(qapp):
    editor, document = _editor(qapp)
    preview = document.snapshot()
    preview["containers"][0]["position"] = _pin(900, 700)
    editor.preview_snapshot(preview)
    assert _field_xy(editor) == pytest.approx((900, 700))
    editor.close()


def test_x_y_follow_a_canvas_drag_every_frame(qapp):
    """The drag preview updates the X/Y boxes in place, frame by frame."""
    editor, document = _editor(qapp)
    workspace = ContainerWorkspace()
    workspace.resize(700, 600)
    workspace.bind_document(document, "verse")
    workspace.show()
    qapp.processEvents()
    workspace.preview_changed.connect(editor.preview_snapshot)
    surface = workspace.canvas.surface
    box = next(b for b in workspace._boxes() if b.id == "verse")
    start = surface._box_rect(box).center().toPoint()

    QTest.mousePress(surface, Qt.MouseButton.LeftButton, pos=start)
    try:
        for step in range(1, 5):
            QTest.mouseMove(surface, start + QPoint(10 * step, 6 * step))
            QTest.qWait(25)
            qapp.processEvents()
            read = workspace._theme
            container = next(c for c in read["containers"] if c["id"] == "verse")
            rect = geometry.resolve_scene(read["containers"], CANVAS,
                                          styles=read.get("groups")).get("verse")
            canvas = (container.get("position") or {}).get("canvas") or {}
            ax, ay = geometry.fractions(canvas.get("anchor") or "top_left")
            want = (rect["x"] + ax * rect["width"],
                    rect["y"] + ay * rect["height"])
            assert _field_xy(editor) == pytest.approx(want, abs=0.01), step
    finally:
        QTest.mouseRelease(surface, Qt.MouseButton.LeftButton,
                           pos=start + QPoint(40, 24))
        qapp.processEvents()
        workspace.close()
        editor.close()
