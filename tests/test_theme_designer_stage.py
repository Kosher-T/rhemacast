"""The merged Stage: real renderer, one selection, drag/resize, tie ropes.

These use real mouse sequences (press → move → release) on the Stage's
interaction layer. The renderer itself is a plain placeholder here: the page
is covered by the display-renderer tests, and the parity test below pins the
Stage's geometry to the one resolver both JS renderers mirror.

What the Stage adds is editing aids only. Their absence from the document and
from the renderer is asserted explicitly.
"""

from __future__ import annotations

import copy
import os
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import QPoint, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from core import theme_schema as schema  # noqa: E402
from ui.theme_kit import BlockTabBar, NumberField, PropertyRow  # noqa: E402
from ui.widgets.theme_designer import container_geometry as geometry  # noqa: E402
from ui.widgets.theme_designer.container_workspace import (  # noqa: E402
    ContainerWorkspace,
)
from ui.widgets.theme_designer.document import ThemeDocument  # noqa: E402
from ui.widgets.theme_designer.property_editor import ThemePropertyEditor  # noqa: E402

_QAPP = None
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["test"])
    return _QAPP


def _pin(x, y, anchor="top_left"):
    return {"mode": "canvas",
            "canvas": {"aligned": None, "anchor": anchor, "x": x, "y": y}}


def _tie(target, *, axis="y", d=20, anchor="top", point="bottom",
         group=False, unit="px"):
    return {"mode": "edge",
            "edge": {"anchor": anchor, "edge": "top", "d": d, "unit": unit,
                     "target": target, "targetPoint": point, "axis": axis,
                     "groupAlign": group}}


def _container(cid, content_type="verse", *, layer=10, visible=True,
               position=None, width=400, height=160, text=None, **extra):
    container = {
        "id": cid, "label": cid.title(), "type": content_type,
        "layer": layer, "visible": visible,
        "position": position or _pin(100, 100),
        "width": width, "height": height,
        "blocks": {"text": dict(text or {"size": 40}),
                   "body": {"valign": "center", "gap": 0, "padding": 4}},
    }
    container.update(extra)
    return container


def _theme(*containers):
    return {
        "schema_version": 2, "name": "stage-probe", "label": "Stage probe",
        "kind": "scripture",
        "canvas": {"width": 1920, "height": 1080,
                   "background": "transparent"},
        "containers": list(containers),
    }


def _workspace(qapp, theme):
    document = ThemeDocument(theme)
    workspace = ContainerWorkspace()
    workspace.resize(980, 680)
    workspace.bind_document(document)
    workspace.show()
    qapp.processEvents()
    return workspace, document


def _surface(workspace):
    return workspace.canvas.surface


def _box(workspace, cid):
    return next(box for box in _surface(workspace)._boxes if box.id == cid)


def _rect(workspace, cid):
    return _surface(workspace)._box_rect(_box(workspace, cid))


def _point(workspace, cid, fx=0.5, fy=0.5):
    rect = _rect(workspace, cid)
    return QPoint(int(rect.left() + fx * rect.width()),
                  int(rect.top() + fy * rect.height()))


def _wait_for_frame(surface, timeout=2.0) -> bool:
    """Wait for the Stage's coalescing timer to publish the pending drag."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        _qapp_process()
        if surface._pending_pos is None:
            return True
        QTest.qWait(4)
    return False


def _step(workspace, start: QPoint, delta: QPoint, steps=4):
    """One real drag. Returns the last live frame the Stage showed."""
    surface = _surface(workspace)
    QTest.mousePress(surface, Qt.MouseButton.LeftButton, pos=start)
    point = start
    for _ in range(steps):
        point = point + delta / steps
        QTest.mouseMove(surface, point)
        assert _wait_for_frame(surface), "the Stage never flushed a drag frame"
    live = None
    if surface._drag is not None:
        rect = surface._drag["live"]
        live = {"x": rect.x(), "y": rect.y(),
                "width": rect.width(), "height": rect.height()}
    QTest.mouseRelease(surface, Qt.MouseButton.LeftButton, pos=point)
    _qapp_process()
    return live


def _qapp_process():
    app = QApplication.instance()
    if app is not None:
        app.processEvents()


def _click(workspace, point: QPoint):
    QTest.mousePress(_surface(workspace), Qt.MouseButton.LeftButton, pos=point)
    QTest.mouseRelease(_surface(workspace), Qt.MouseButton.LeftButton, pos=point)
    _qapp_process()


def _drill(workspace, point: QPoint):
    """Double-click: select the container under the pointer inside its group."""
    QTest.mouseDClick(_surface(workspace), Qt.MouseButton.LeftButton,
                      pos=point)
    _qapp_process()


# ─── selection ──────────────────────────────────────────────────────────────

def test_click_selects_the_topmost_container_and_again_cycles(qapp):
    theme = _theme(
        _container("under", layer=10, position=_pin(300, 300)),
        _container("over", layer=20, position=_pin(320, 320)),
    )
    workspace, _ = _workspace(qapp, theme)
    point = _point(workspace, "over", 0.1, 0.1)

    _click(workspace, point)
    assert workspace.selected_id() == "over"
    _click(workspace, point)
    assert workspace.selected_id() == "under"
    _click(workspace, point)
    assert workspace.selected_id() == "over"

    # Empty canvas clears both the Stage and the bar.
    _click(workspace, QPoint(_surface(workspace).width() - 4, 4))
    assert workspace.selected_id() == ""
    assert workspace.canvas.selected_id() == ""
    assert workspace.text_panel.container_id() == ""
    workspace.close()


def test_stage_selection_is_the_sidebar_selection(qapp):
    theme = _theme(_container("one"), _container("two", _pin(700, 200)))
    document = ThemeDocument(theme)
    workspace = ContainerWorkspace()
    workspace.resize(980, 680)
    workspace.bind_document(document)
    panel = ThemePropertyEditor()
    panel.bind_document(document)
    workspace.container_selected.connect(panel.set_selected_container)
    workspace.show()
    panel.show()
    qapp.processEvents()

    _click(workspace, _point(workspace, "two"))
    assert workspace.selected_id() == "two"
    assert panel.container_id() == "two"
    assert workspace.canvas.selected_id() == "two"
    assert workspace.strip.selected_id() == "two"

    # The other direction: a sidebar pick moves the Stage.
    workspace.set_selected("one", emit=True)
    assert workspace.canvas.surface.selected_id() == "one"
    assert panel.container_id() == "one"
    panel.close()
    workspace.close()


def test_hidden_and_textless_containers_stay_selectable(qapp):
    theme = _theme(
        _container("gone", visible=False, position=_pin(80, 80)),
        _container("pad", content_type="none", position=_pin(600, 300)),
    )
    workspace, _ = _workspace(qapp, theme)
    workspace.set_selected("gone")
    assert workspace.canvas.surface.selected_id() == "gone"
    assert workspace._boxes()[0].visible is False
    workspace.set_selected("pad")
    assert workspace.canvas.surface.selected_id() == "pad"
    assert _surface(workspace)._is_empty("pad") is True
    workspace.close()


# ─── drag rules ─────────────────────────────────────────────────────────────

def test_canvas_drag_writes_x_y_and_clears_the_alignment(qapp):
    theme = _theme(_container(
        "a", position={"mode": "canvas",
                       "canvas": {"aligned": "center", "anchor": "center",
                                  "x": 960, "y": 540}}))
    workspace, document = _workspace(qapp, theme)
    workspace.set_selected("a")
    before = geometry.container_rect(document.containers()[0],
                                     (1920.0, 1080.0))
    live = _step(workspace, _point(workspace, "a"), QPoint(40, 20))
    canvas = document.containers()[0]["position"]["canvas"]
    # Prompt N: a drag keeps the canvas anchor and the align grid, and
    # rewrites the signed offsets. The old model detached the box instead.
    assert canvas["aligned"] == "center"
    assert canvas["offsets"] is True
    assert canvas["x"] > 0 and canvas["y"] > 0
    after = geometry.container_rect(document.containers()[0],
                                    (1920.0, 1080.0))
    # The committed rect is exactly the last frame the Stage showed.
    assert (round(after["x"]), round(after["y"])) == (
        round(live["x"]), round(live["y"]))
    assert after["x"] > before["x"] and after["y"] > before["y"]
    workspace.close()


def test_edge_drag_edits_only_the_tied_axis(qapp):
    """Prompt P: a drag writes X/Y screen offsets, there is no axis lock.

    The name is the old model's; the assertions below are today's: the drag
    moves the box on the axis it was dragged on and leaves the other offset
    alone, and `d` is gone from the payload.
    """
    theme = _theme(
        _container("a", position=_pin(100, 100)),
        _container("tied", position=_tie("a", axis="y", d=20, anchor="top",
                                         point="bottom")),
    )
    workspace, document = _workspace(qapp, theme)
    _drill(workspace, _point(workspace, "tied"))
    _step(workspace, _point(workspace, "tied"), QPoint(48, 0))
    edge = document.containers()[1]["position"]["edge"]
    assert "d" not in edge
    assert edge["x"] > 0
    assert edge["y"] == pytest.approx(20, abs=0.5)

    live = _step(workspace, _point(workspace, "tied"), QPoint(0, 24))
    edge = document.containers()[1]["position"]["edge"]
    assert edge["axis"] == "y"
    assert edge["y"] > 20
    after = geometry.container_rect(document.containers()[1],
                                    (1920.0, 1080.0), document.containers())
    assert (round(after["x"]), round(after["y"])) == (
        round(live["x"]), round(live["y"]))
    workspace.close()


def test_canvas_edge_drag_edits_the_pinned_distance(qapp):
    position = {"mode": "edge",
                "edge": {"anchor": "top_left", "edge": "left", "d": 80,
                         "unit": "px", "target": "canvas"}}
    theme = _theme(_container("edge", position=position))
    workspace, document = _workspace(qapp, theme)
    workspace.set_selected("edge")
    _step(workspace, _point(workspace, "edge"), QPoint(0, 40))
    # Prompt O: a canvas-targeted edge is a nine-point point plus X/Y, so a
    # vertical drag moves the box and leaves the fixed canvas point alone.
    edge = document.containers()[0]["position"]["edge"]
    assert edge["canvasPoint"] == "left"
    assert edge["x"] == 80
    vertical = edge["y"]
    assert vertical != 0
    _step(workspace, _point(workspace, "edge"), QPoint(30, 0))
    edge = document.containers()[0]["position"]["edge"]
    assert edge["x"] > 80
    assert edge["y"] == pytest.approx(vertical)
    workspace.close()


def test_dragging_a_group_root_moves_the_whole_group(qapp):
    theme = _theme(
        _container("root", position=_pin(300, 300)),
        _container("member", position=_tie("root", axis="y", d=10,
                                           group=True)),
    )
    workspace, document = _workspace(qapp, theme)
    workspace.set_selected("root")
    before = geometry.resolve_scene(document.containers(), (1920.0, 1080.0),
                                    styles=document.groups())
    _step(workspace, _point(workspace, "root"), QPoint(36, 18))
    after = geometry.resolve_scene(document.containers(), (1920.0, 1080.0),
                                   styles=document.groups())
    # No stored group position, so no positionDriver: the drag translates the
    # trunk and the group box follows it.
    assert "positionDriver" not in document.group_style("root")
    assert after["root"]["x"] > before["root"]["x"] + 10
    assert after["member"]["x"] - before["member"]["x"] == pytest.approx(
        after["root"]["x"] - before["root"]["x"], abs=1)
    assert after["member"]["y"] - before["member"]["y"] == pytest.approx(
        after["root"]["y"] - before["root"]["y"], abs=1)
    workspace.close()


def test_dragging_a_member_changes_only_its_own_tie(qapp):
    theme = _theme(
        _container("root", position=_pin(300, 300)),
        _container("member", position=_tie("root", axis="y", d=10,
                                           group=True)),
    )
    workspace, document = _workspace(qapp, theme)
    _drill(workspace, _point(workspace, "member"))
    root_before = copy.deepcopy(document.containers()[0])
    _step(workspace, _point(workspace, "member"), QPoint(0, 30))
    assert document.containers()[0] == root_before
    edge = document.containers()[1]["position"]["edge"]
    assert edge["target"] == "root"
    # Prompt P: the tie carries X/Y offsets; the old `d` is gone.
    assert "d" not in edge
    assert edge["x"] == 0
    assert edge["y"] > 10
    workspace.close()


@pytest.mark.parametrize("handle, delta, size_key, opposite", [
    ("nw", (30, 30), "width", "right"),
    ("n", (0, 30), "height", "bottom"),
    ("ne", (-30, 30), "width", "left"),
    ("e", (-30, 0), "width", "left"),
    ("se", (-30, -30), "width", "left"),
    ("s", (0, -30), "height", "top"),
    ("sw", (30, -30), "width", "right"),
    ("w", (30, 0), "width", "right"),
])
def test_each_resize_handle_keeps_the_opposite_edge_fixed(
        qapp, handle, delta, size_key, opposite):
    theme = _theme(_container("box", position=_pin(300, 300),
                              width=400, height=200))
    workspace, document = _workspace(qapp, theme)
    workspace.set_selected("box")
    before = _rect(workspace, "box")
    zoom = workspace.canvas.zoom()
    points = {
        "nw": (0.0, 0.0), "n": (0.5, 0.0), "ne": (1.0, 0.0),
        "e": (1.0, 0.5), "se": (1.0, 1.0), "s": (0.5, 1.0),
        "sw": (0.0, 1.0), "w": (0.0, 0.5),
    }
    _step(workspace, _point(workspace, "box", *points[handle]),
          QPoint(int(delta[0]), int(delta[1])))
    after = _rect(workspace, "box")
    if opposite == "right":
        assert after.right() == pytest.approx(before.right(), abs=2)
    elif opposite == "left":
        assert after.left() == pytest.approx(before.left(), abs=2)
    elif opposite == "bottom":
        assert after.bottom() == pytest.approx(before.bottom(), abs=2)
    else:
        assert after.top() == pytest.approx(before.top(), abs=2)
    # The dragged dimension moved in the pointer's direction.
    resolved = geometry.container_rect(document.containers()[0],
                                       (1920.0, 1080.0))
    if size_key == "width":
        assert resolved["width"] != pytest.approx(
            geometry.container_rect(
                dict(document.containers()[0], width=400,
                     position=_pin(300, 300)), (1920.0, 1080.0))["width"])
    else:
        assert resolved["height"] != 200
    workspace.close()


def test_resize_respects_min_and_max(qapp):
    theme = _theme(_container("box", position=_pin(100, 100), width=400,
                              height=200, min_width=420, max_width=520,
                              min_height=180, max_height=260))
    workspace, document = _workspace(qapp, theme)
    workspace.set_selected("box")
    # East handle dragged far left cannot render below Min (the authored
    # preferred size stays as it is: bounds are applied on the rendered box).
    _step(workspace, _point(workspace, "box", 1.0, 0.5), QPoint(-900, 0))
    rect = geometry.container_rect(document.containers()[0], (1920.0, 1080.0))
    assert rect["width"] >= 420
    # South handle dragged far down cannot exceed Max.
    _step(workspace, _point(workspace, "box", 0.5, 1.0), QPoint(0, 2000))
    rect = geometry.container_rect(document.containers()[0], (1920.0, 1080.0))
    assert rect["height"] <= 260
    workspace.close()


def test_one_drag_is_one_document_revision(qapp):
    theme = _theme(_container("box", position=_pin(200, 200)))
    workspace, document = _workspace(qapp, theme)
    workspace.set_selected("box")
    before = document.revision
    _step(workspace, _point(workspace, "box"), QPoint(60, 40), steps=8)
    assert document.revision == before + 1
    workspace.close()


def test_arrow_keys_still_nudge(qapp):
    theme = _theme(_container("box", position=_pin(200, 200)))
    workspace, document = _workspace(qapp, theme)
    workspace.set_selected("box")
    surface = _surface(workspace)
    surface.setFocus()
    before = geometry.container_rect(document.containers()[0],
                                     (1920.0, 1080.0))
    QTest.keyClick(surface, Qt.Key.Key_Right)
    _qapp_process()
    after = geometry.container_rect(document.containers()[0],
                                    (1920.0, 1080.0))
    assert after["x"] == pytest.approx(before["x"] + 1)
    workspace.close()


# ─── ropes ──────────────────────────────────────────────────────────────────

def test_every_tie_and_canvas_tie_has_a_rope(qapp):
    canvas_tie = {"mode": "edge",
                  "edge": {"anchor": "top_left", "edge": "right", "d": 40,
                           "unit": "px", "target": "canvas"}}
    theme = _theme(
        _container("root", position=_pin(400, 200)),
        _container("member", position=_tie("root", axis="y", d=12,
                                           group=True)),
        _container("edge", position=canvas_tie),
        _container("missing", position=_tie("nobody", axis="x", d=5)),
    )
    workspace, _ = _workspace(qapp, theme)
    ropes = {rope.owner: rope for rope in _surface(workspace).ropes()}
    assert set(ropes) == {"member", "edge", "missing"}
    assert ropes["member"].target == "root"
    assert ropes["member"].label.startswith("y · d 12 px")
    assert ropes["edge"].target == "canvas"
    assert ropes["edge"].label == "right · d 40 px"
    # A dangling tie says so instead of showing a distance.
    assert ropes["missing"].applied is False
    assert ropes["missing"].label.startswith("Tie not applied:")
    workspace.close()


def test_hovering_a_rope_shows_its_stored_distance(qapp):
    theme = _theme(
        _container("root", position=_pin(300, 300)),
        _container("member", position=_tie("root", axis="y", d=24)),
    )
    workspace, _ = _workspace(qapp, theme)
    surface = _surface(workspace)
    rope = surface.ropes()[0]
    start, end, distance = surface._rope_points(rope)
    hover = QPoint(int((start.x() + end.x()) / 2),
                   int((start.y() + end.y()) / 2) + 6)
    QTest.mouseMove(surface, hover)
    _qapp_process()
    assert surface._hover_rope is not None
    assert surface._hover_rope.label == "y · d 24 px"
    # The rope never steals the click: the container under it still selects.
    workspace.set_selected("")
    _click(workspace, hover)
    assert workspace.selected_id()
    workspace.close()


def test_ropes_follow_the_resolved_geometry_during_a_drag(qapp):
    theme = _theme(
        _container("root", position=_pin(300, 300)),
        _container("member", position=_tie("root", axis="y", d=10)),
    )
    workspace, _ = _workspace(qapp, theme)
    rope = _surface(workspace).ropes()[0]
    before = rope.start
    workspace.set_selected("member")
    QTest.mousePress(_surface(workspace), Qt.MouseButton.LeftButton,
                     pos=_point(workspace, "member"))
    QTest.mouseMove(_surface(workspace), _point(workspace, "member")
                    + QPoint(0, 30))
    assert _wait_for_frame(_surface(workspace)), \
        "the Stage never flushed a drag frame"
    moving = _surface(workspace).ropes()[0]
    assert moving.start.y() != before.y()
    QTest.mouseRelease(_surface(workspace), Qt.MouseButton.LeftButton,
                       pos=_point(workspace, "member") + QPoint(0, 30))
    _qapp_process()
    after = _surface(workspace).ropes()[0]
    assert after.start.y() != before.y()
    workspace.close()


# ─── parity and no trace in the display ─────────────────────────────────────

def test_the_stage_uses_the_renderers_resolved_scene(qapp):
    theme = _theme(
        _container("root", position=_pin(300, 300)),
        _container("member", position=_tie("root", axis="y", d=20)),
    )
    workspace, document = _workspace(qapp, theme)
    scene = geometry.resolve_scene(document.containers(), (1920.0, 1080.0))
    for box in workspace.canvas.surface._boxes:
        rect = scene[box.id]
        assert (round(box.x), round(box.y),
                round(box.width), round(box.height)) == (
            round(rect["x"]), round(rect["y"]),
            round(rect["width"]), round(rect["height"]))
    workspace.close()


def test_editing_aids_never_enter_the_document_or_the_renderer(qapp):
    theme = _theme(_container("root", position=_pin(300, 300)),
                   _container("member", position=_tie("root", axis="y", d=8)))
    workspace, document = _workspace(qapp, theme)
    workspace.set_selected("root")
    _step(workspace, _point(workspace, "root"), QPoint(20, 10))
    def keys(value):
        if isinstance(value, dict):
            for key, item in value.items():
                yield str(key)
                yield from keys(item)
        elif isinstance(value, list):
            for item in value:
                yield from keys(item)

    for word in ("rope", "outline", "handle", "selection", "stage"):
        assert not [key for key in keys(workspace.theme()) if word in key]
    assert workspace.canvas.surface.ropes()
    # The aids live in a Qt overlay, not in either display renderer.
    display_js = (ROOT / "display/display.js").read_text()
    for word in ("StageRope", "_paint_ropes", "Tie not applied"):
        assert word not in display_js
    workspace.close()


# ─── text panel moved into the Stage bar ────────────────────────────────────

def test_text_parameters_live_in_the_stage_bar_and_edit_the_selection(qapp):
    theme = _theme(_container("one"), _container("two", _pin(700, 200)))
    workspace, document = _workspace(qapp, theme)
    panel = workspace.text_panel
    assert workspace.findChild(BlockTabBar) is None
    assert panel._page() == "text"

    workspace.set_selected("two")
    row = next(row for row in panel.findChildren(PropertyRow)
               if row.label() == "Size")
    field = row.control()
    assert isinstance(field, NumberField)
    field.set_value(52, emit=True)
    qapp.processEvents()
    assert document.containers()[1]["blocks"]["text"]["size"] == 52
    assert "size" not in document.containers()[0]["blocks"]["text"] or \
        document.containers()[0]["blocks"]["text"]["size"] != 52
    workspace.close()


def test_body_fields_are_under_the_text_panel(qapp):
    theme = _theme(_container("one"))
    workspace, document = _workspace(qapp, theme)
    panel = workspace.text_panel
    labels = {row.label() for row in panel.findChildren(PropertyRow)}
    assert {"Align", "Gap", "Padding"} <= labels
    gap = next(row for row in panel.findChildren(PropertyRow)
               if row.label() == "Gap").control()
    gap.set_value(12, emit=True)
    qapp.processEvents()
    assert document.containers()[0]["blocks"]["body"]["gap"] == 12
    # The stored path is unchanged: Body was folded in, not migrated.
    assert "body" in panel.field_paths()[0] or any(
        path.startswith("containers.0.blocks.body")
        for path in panel.field_paths())
    workspace.close()


def test_the_sidebar_offers_canvas_container_and_group(qapp):
    theme = _theme(_container("one"))
    document = ThemeDocument(theme)
    panel = ThemePropertyEditor()
    panel.bind_document(document)
    panel.show()
    pages = [option.value for option in panel._pages._options]
    assert pages == ["canvas", "container", "group"]
    assert panel.findChild(BlockTabBar) is None
    assert schema.BLOCK_IDS["scripture"] == ("body", "text")
    panel.close()
