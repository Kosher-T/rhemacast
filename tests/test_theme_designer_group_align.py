"""Group boxes and their independent position (Prompts K and L).

A group is the trunk plus its whole subtree: every valid tie joins its
target's group, so the trunk is the one container in the tree with no tie and
it places the box. Groups are *derived* from the tie tree; only style is
stored, under ``groups.<trunk>`` (``docs/theme_file_reference.md`` §5.6).

Prompt L adds an independent group position with a last-edit-wins driver:

* ``positionDriver: "trunk"`` (the default) — the trunk's own position places
  the box, which reproduces every pre-Prompt-L file;
* ``positionDriver: "group"`` — the stored group position places it, either on
  the canvas or tied to a container outside the group's own tree.

Only the driver's parameters are authoritative. The other side is computed at
resolve time and shown in its panel, never stored twice. The rules live in
``docs/theme_designer_spec.md`` §9.8 and the resolver is
``container_geometry.resolve_scene``.
"""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import QPoint, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from ui.theme_kit import panel_state  # noqa: E402
from ui.widgets.theme_designer import container_geometry as geometry  # noqa: E402
from ui.widgets.theme_designer.container_workspace import (  # noqa: E402
    ContainerWorkspace,
)
from ui.widgets.theme_designer.document import ThemeDocument  # noqa: E402

_QAPP = None

CHROME = (shutil.which("google-chrome-stable")
          or shutil.which("google-chrome")
          or shutil.which("chromium")
          or shutil.which("chromium-browser"))
RENDERERS = ["display/display.js", "ui/widgets/display_view.py"]

CANVAS = (1920.0, 1080.0)
GAP = 40.0


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["test"])
    return _QAPP


@pytest.fixture(autouse=True)
def saved_state(monkeypatch):
    """In-memory settings store, so tests never touch the app database."""
    panel_state.reset_cache()
    store: dict[str, dict[str, bool]] = {}
    monkeypatch.setattr(panel_state, "_read",
                        lambda panel: dict(store.get(panel, {})))
    monkeypatch.setattr(panel_state, "_write",
                        lambda panel, state: store.__setitem__(panel,
                                                               dict(state)))
    yield store
    panel_state.reset_cache()


# ─── helpers ─────────────────────────────────────────────────────────────────

def _canvas(aligned, anchor, x=0, y=0):
    return {"mode": "canvas",
            "canvas": {"aligned": aligned, "anchor": anchor,
                       "x": x, "y": y}}


def _pin(x, y, anchor="top_left"):
    """A free canvas pin: the anchor point goes to (x, y)."""
    return {"mode": "canvas",
            "canvas": {"aligned": None, "anchor": anchor, "x": x, "y": y}}


def _tie(target="a", d=GAP, *, anchor="top_left", target_point="top_right",
         axis="x", unit="px"):
    return {"mode": "edge",
            "edge": {"anchor": anchor, "edge": "left", "d": d, "unit": unit,
                     "target": target, "targetPoint": target_point,
                     "axis": axis}}


def _group(position=None, driver="group"):
    style = {"positionDriver": driver}
    if position is not None:
        style["position"] = position
    return style


def _container(cid, position, width=300, height=200, **extra):
    container = {"id": cid, "label": cid.upper(), "visible": True, "layer": 1,
                 "width": width, "height": height, "border": "none",
                 "blocks": {}, "position": position}
    container.update(extra)
    return container


def _theme(*containers, groups=None):
    theme = {"kind": "scripture",
             "canvas": {"width": 1920, "height": 1080},
             "containers": list(containers)}
    if groups is not None:
        theme["groups"] = groups
    return theme


def _pair(root_position, *, d=GAP, width=200, height=100,
          unit="px", **extra):
    """A 300×200 trunk and a member to its right, separated by ``d``."""
    return [_container("a", root_position, 300, 200),
            _container("b", _tie("a", d=d, unit=unit), width, height, **extra)]


def _scene(*containers, styles=None, errors=None):
    return geometry.resolve_scene(list(containers), CANVAS, styles=styles,
                                  errors=errors)


def _box_centre(rects, member_ids):
    left = min(rects[cid]["x"] for cid in member_ids)
    right = max(rects[cid]["x"] + rects[cid]["width"] for cid in member_ids)
    return (left + right) / 2.0


def _box_middle(rects, member_ids):
    top = min(rects[cid]["y"] for cid in member_ids)
    bottom = max(rects[cid]["y"] + rects[cid]["height"]
                 for cid in member_ids)
    return (top + bottom) / 2.0


def _group_box(containers, styles=None):
    scene = geometry.resolve_scene(containers, CANVAS, styles=styles)
    layout = geometry.group_layout(containers, CANVAS, "a")
    return geometry.group_rect_from_scene(scene, layout, "a"), scene


# ─── resolver: the tree is one box ───────────────────────────────────────────

def test_a_trunk_pin_centres_the_trunk_not_the_group_box():
    rects = _scene(*_pair(_canvas("center", "center", 960, 540)))

    # Prompt O: the trunk's own point is what the position places, so the
    # trunk centre is the canvas centre; the group box extends to the right.
    assert (rects["a"]["x"], rects["a"]["y"]) == pytest.approx((810.0, 440.0))
    assert (rects["b"]["x"], rects["b"]["y"]) == pytest.approx((1150.0, 440.0))
    assert rects["a"]["x"] + rects["a"]["width"] / 2 == pytest.approx(960.0)
    assert rects["a"]["y"] + rects["a"]["height"] / 2 == pytest.approx(540.0)
    assert _box_centre(rects, ("a", "b")) != pytest.approx(960.0)
    assert rects["b"]["x"] - (rects["a"]["x"] + rects["a"]["width"]) \
        == pytest.approx(GAP)


def test_the_trunk_and_branches_keep_their_relative_offsets():
    a, b = _pair(_canvas("center", "center", 960, 540))
    c = _container("c", _tie("b", d=20), 100, 100)
    rects = _scene(a, b, c)

    assert geometry.group_members([a, b, c], "a") == ["a", "b", "c"]
    assert rects["b"]["x"] - rects["a"]["x"] == pytest.approx(340.0)
    assert rects["c"]["x"] - rects["b"]["x"] == pytest.approx(220.0)
    assert rects["b"]["y"] == pytest.approx(rects["a"]["y"])
    # The trunk's centre is the canvas centre; the box hangs off it.
    assert rects["a"]["x"] + rects["a"]["width"] / 2 == pytest.approx(960.0)


def test_a_group_position_moves_the_whole_cluster():
    a, b = _pair(_canvas("center", "center", 960, 540))
    styles = {"a": _group(_pin(100, 50))}
    rects = _scene(a, b, styles=styles)

    assert (rects["a"]["x"], rects["a"]["y"]) == (100.0, 50.0)
    assert (rects["b"]["x"], rects["b"]["y"]) == (440.0, 50.0)
    # The cluster moved as one: the internal gap is untouched.
    assert rects["b"]["x"] - (rects["a"]["x"] + rects["a"]["width"]) \
        == pytest.approx(GAP)


def test_a_group_ties_to_a_container_outside_its_tree():
    a, b = _pair(_canvas("center", "center", 960, 540))
    outside = _container("z", _pin(100, 100), 200, 100)
    styles = {"a": _group(_tie("z", d=30, anchor="top_left",
                               target_point="bottom_right"))}
    rects = _scene(a, b, outside, styles=styles)

    # The group's top-left sits 30px below z's bottom-right corner.
    assert (rects["a"]["x"], rects["a"]["y"]) == (330.0, 200.0)
    assert (rects["b"]["x"], rects["b"]["y"]) == (670.0, 200.0)


def test_a_hidden_member_does_not_grow_the_box():
    a, b = _pair(_canvas("center", "center", 960, 540), visible=False)
    rects = _scene(a, b)

    # The box is A alone, so A keeps its own centred pin and B follows.
    assert (rects["a"]["x"], rects["a"]["y"]) == pytest.approx((810.0, 440.0))
    assert rects["b"]["x"] == pytest.approx(1150.0)


def test_a_group_tie_inside_its_own_tree_is_rejected():
    a, b = _pair(_canvas("center", "center", 960, 540))
    outside = _container("z", _canvas("top_left", "top_left", 0, 0), 100, 100)
    containers = [a, b, outside]

    assert geometry.group_tie_reason(containers, {}, "a", "b") \
        == "Target is in this group"
    assert geometry.group_tie_reason(containers, {}, "a", "a") \
        == "Target is in this group"
    assert geometry.group_tie_reason(containers, {}, "a", "z") == ""
    assert geometry.group_tie_reason(containers, {}, "a", "ghost") \
        == geometry.TIE_MISSING


def test_a_loop_leaves_the_group_and_does_not_recurse():
    a = _container("a", _tie("b", d=10), 300, 200)
    b = _container("b", _tie("a", d=40), 200, 100)
    errors: dict = {}
    rects = _scene(a, b, errors=errors)

    assert errors == {"a": geometry.TIE_LOOP, "b": geometry.TIE_LOOP}
    assert (rects["a"]["x"], rects["a"]["y"]) == (10.0, 0.0)
    assert (rects["b"]["x"], rects["b"]["y"]) == (40.0, 0.0)
    assert geometry.group_members([a, b], "a") == ["a"]
    assert geometry.group_members([a, b], "b") == ["b"]


def test_content_growth_moves_the_computed_side_not_the_driver():
    a, b = _pair(_canvas("center", "center", 960, 540))
    styles = {"a": _group(_pin(100, 50))}
    before = _scene(a, b, styles=styles)
    grown = copy.deepcopy(b)
    grown["width"] = 400
    after = _scene(a, grown, styles=styles)

    # The group drives at a fixed pin: the trunk does not move, the box grows
    # to the right around the content.
    assert (after["a"]["x"], after["a"]["y"]) \
        == (before["a"]["x"], before["a"]["y"])
    assert after["b"]["width"] == 400.0
    assert after["b"]["x"] == before["b"]["x"]


# ─── document: last edit wins ────────────────────────────────────────────────

def _document():
    a, b = _pair(_canvas("center", "center", 960, 540))
    return ThemeDocument(_theme(a, b))


def _scene_of(document):
    return geometry.resolve_scene(document.containers(), CANVAS,
                                  styles=document.groups())


def test_a_group_edit_moves_the_trunk_and_a_trunk_edit_leaves_the_driver():
    document = _document()
    box = {"x": 0.0, "y": 0.0, "width": 540.0, "height": 200.0}
    # A group move translates the trunk; the group payload is never written.
    assert document.set_group_rect("a", box)
    assert document.group_style("a").get("positionDriver", "trunk") == "trunk"
    scene = _scene_of(document)
    assert (scene["a"]["x"], scene["a"]["y"]) == (0.0, 0.0)
    assert (scene["b"]["x"], scene["b"]["y"]) == (340.0, 0.0)

    rect = {"x": 100.0, "y": 50.0, "width": 300.0, "height": 200.0}
    assert document.set_container_rect("a", rect)
    assert document.group_style("a").get("positionDriver", "trunk") == "trunk"
    scene = _scene_of(document)
    assert (scene["a"]["x"], scene["a"]["y"]) == (100.0, 50.0)
    assert (scene["b"]["x"], scene["b"]["y"]) == (440.0, 50.0)
    # The group panel now shows the pin its box resolves to.
    shown = geometry.resolved_group_position(
        document.containers(), CANVAS, document.groups(), "a", scene)
    assert shown["mode"] == "canvas"
    assert shown["canvas"]["x"] == pytest.approx(100.0)
    assert shown["canvas"]["y"] == pytest.approx(50.0)


def test_a_trunk_edit_positions_only_the_trunk_and_the_group_follows():
    document = _document()
    rect = {"x": 100.0, "y": 50.0, "width": 300.0, "height": 200.0}
    assert document.set_container_rect("a", rect)
    assert document.group_style("a").get("positionDriver", "trunk") == "trunk"

    box = {"x": 200.0, "y": 120.0, "width": 540.0, "height": 200.0}
    assert document.set_group_rect("a", box)
    # Prompt O: no group payload is written and the driver is unchanged.
    assert document.group_style("a").get("positionDriver", "trunk") == "trunk"
    assert "position" not in document.group_style("a")

    scene = _scene_of(document)
    assert (scene["a"]["x"], scene["a"]["y"]) == (200.0, 120.0)
    assert (scene["b"]["x"], scene["b"]["y"]) == (540.0, 120.0)
    shown = geometry.resolved_container_position(
        document.containers(), CANVAS, document.groups(), "a", scene)
    assert shown["mode"] == "canvas"
    resolved = geometry.container_rect(
        {"id": "a", "width": 300.0, "height": 200.0, "position": shown},
        CANVAS)
    assert (resolved["x"], resolved["y"]) == pytest.approx((200.0, 120.0))


def test_no_jump_editing_the_group_then_the_trunk_then_the_group():
    document = _document()
    # A group edit, then a trunk edit, then another group edit: no jumps.
    assert document.set_group_rect("a", {"x": 200.0, "y": 120.0,
                                         "width": 540.0, "height": 200.0})
    after_group = _scene_of(document)
    trunk_rect = {"x": after_group["a"]["x"], "y": after_group["a"]["y"],
                  "width": after_group["a"]["width"],
                  "height": after_group["a"]["height"]}
    # Editing the trunk to where it already renders moves nothing.
    document.set_container_rect("a", trunk_rect)
    assert _scene_of(document) == after_group
    # Re-asserting the same box is a no-op.
    layout = geometry.group_layout(document.containers(), CANVAS, "a")
    box = geometry.group_rect_from_scene(after_group, layout, "a")
    assert document.set_group_rect("a", box) is False
    assert _scene_of(document) == after_group


def test_a_group_drag_is_one_revision():
    document = _document()
    revision = document.revision
    emissions: list = []
    document.changed.connect(lambda paths, source: emissions.append(paths))

    document.set_group_rect("a", {"x": 0.0, "y": 0.0,
                                  "width": 540.0, "height": 200.0})

    assert document.revision == revision + 1
    assert len(emissions) == 1
    assert all(path[0] == "containers" for path in emissions[0])
    assert all(path[0] != "groups" for path in emissions[0])


def test_a_group_edit_hands_a_legacy_group_driver_to_the_trunk():
    a, b = _pair(_pin(100, 100))
    document = ThemeDocument(_theme(a, b, groups={"a": _group(_pin(300, 200))}))
    scene = _scene_of(document)
    # A stored legacy group driver still wins on load (identical render).
    assert (scene["a"]["x"], scene["a"]["y"]) == (300.0, 200.0)
    layout = geometry.group_layout(document.containers(), CANVAS, "a")
    box = geometry.group_rect_from_scene(scene, layout, "a")
    assert document.set_group_rect("a", box) is True  # driver handover
    assert document.group_style("a")["positionDriver"] == "trunk"
    assert _scene_of(document) == scene
    assert document.rename_container("a", "z")
    assert document.group_style("z")["positionDriver"] == "trunk"
    assert "a" not in document.groups()

    # A legacy group tied outside its tree keeps its stored payload when that
    # target is deleted: the tie is frozen to the canvas, the choice survives.
    c, d = _pair(_canvas("center", "center", 960, 540))
    outside = _container("z", _canvas("top_left", "top_left", 0, 0), 100, 100)
    other = ThemeDocument(_theme(c, d, outside,
                                 groups={"a": _group(_tie("z"))}))
    other.delete_container("z")
    style = other.group_style("a")
    assert style["positionDriver"] == "group"
    assert style["position"]["edge"]["target"] == "canvas"


# ─── schema ─────────────────────────────────────────────────────────────────

def _schema_theme(edge_extra=None, groups=None):
    edge = {"anchor": "top_left", "edge": "left", "d": 12, "unit": "px",
            "target": "b"}
    edge.update(edge_extra or {})
    theme = _theme(_container("a", {"mode": "edge", "edge": edge}),
                   _container("b", _canvas("center", "center", 960, 540)))
    if groups is not None:
        theme["groups"] = groups
    return theme


def test_a_file_with_group_align_loads_cleanly_and_ignores_it():
    from core import theme_schema

    for value in (True, False):
        stored, report = theme_schema.normalize_theme(
            _schema_theme({"groupAlign": value}), kind="scripture")
        edge = stored["containers"][0]["position"]["edge"]
        assert "groupAlign" not in edge
        assert not [item for item in report.warnings if "groupAlign" in item]


def test_the_schema_stores_group_style_and_drops_orphan_keys():
    from core import theme_schema

    theme = _schema_theme(groups={
        "a": {"name": "Pair", "positionDriver": "group",
              "position": _canvas("top_left", "top_left", 10, 20)},
        "ghost": {"name": "Nowhere"},
    })
    stored, report = theme_schema.normalize_theme(theme, kind="scripture")

    assert list(stored["groups"]) == ["a"]
    style = stored["groups"]["a"]
    assert style["name"] == "Pair"
    assert style["positionDriver"] == "group"
    assert style["position"]["canvas"]["x"] == pytest.approx(10.0)
    assert [item for item in report.notes if "no container" in item]


# ─── panel ──────────────────────────────────────────────────────────────────

def _editor(qapp, theme, selected="a"):
    from ui.widgets.theme_designer import ThemePropertyEditor

    editor = ThemePropertyEditor()
    editor.resize(240, 1000)
    editor.load_theme(theme, selected)
    editor._pages.set_value("container")
    editor._on_page("container")
    editor.show()
    qapp.processEvents()
    return editor


def _group_page(qapp, theme, selected="a"):
    editor = _editor(qapp, theme, selected)
    editor.set_selected_group("a")
    editor._pages.set_value("group")
    editor._on_page("group")
    qapp.processEvents()
    return editor


def test_the_group_panel_shows_the_derived_box_when_the_trunk_drives(qapp):
    theme = _theme(*_pair(_canvas("center", "center", 960, 540)))
    editor = _group_page(qapp, theme, "a")
    state = editor._group_position_state()

    # Prompt O: no driver/mode in the state; the box is derived.
    assert "driver" not in state
    assert state["canvas"]["aligned"] is None
    assert state["canvas"]["x"] == pytest.approx(810.0)
    assert state["canvas"]["y"] == pytest.approx(440.0)
    assert editor._group_position["section"].isVisibleTo(editor)
    editor.close()


def test_the_group_panel_is_hidden_off_the_trunk(qapp):
    theme = _theme(*_pair(_canvas("center", "center", 960, 540)))
    editor = _editor(qapp, theme, "b")
    editor._pages.set_value("group")
    editor._on_page("group")
    qapp.processEvents()
    assert editor._group_position["section"].isVisibleTo(editor) is False
    assert editor._group_position_state() == {}
    editor.close()


def test_editing_the_group_panel_translates_the_trunk_in_one_revision(qapp):
    theme = _theme(*_pair(_canvas("center", "center", 960, 540)))
    editor = _group_page(qapp, theme, "a")
    revision = editor._document.revision

    editor._group_position["x"].set_value(120, emit=True)
    qapp.processEvents()

    assert editor._document.revision == revision + 1
    style = editor._document.group_style("a")
    assert style.get("positionDriver", "trunk") == "trunk"
    assert "position" not in style
    scene = _scene_of(editor._document)
    assert scene["a"]["x"] == pytest.approx(120.0)
    assert scene["b"]["x"] == pytest.approx(460.0)
    editor.close()


# ─── Stage selection and dragging (real mouse events) ───────────────────────

def _workspace(qapp, theme):
    document = ThemeDocument(theme)
    workspace = ContainerWorkspace()
    workspace.resize(760, 700)
    workspace.bind_document(document, "a")
    workspace.show()
    qapp.processEvents()
    return workspace, document


def _click(surface, point, double=False):
    if double:
        QTest.mouseDClick(surface, Qt.MouseButton.LeftButton, pos=point)
    else:
        QTest.mouseClick(surface, Qt.MouseButton.LeftButton, pos=point)


def test_single_click_selects_the_group_and_double_click_the_container(qapp):
    workspace, _document = _workspace(
        qapp, _theme(*_pair(_canvas("center", "center", 960, 540))))
    surface = workspace.canvas.surface
    box = next(item for item in surface._boxes if item.id == "b")
    point = surface._box_rect(box).center().toPoint()

    _click(surface, point)
    qapp.processEvents()
    assert surface.selected_group() == "a"
    assert workspace._selected_id == "a"

    _click(surface, point, double=True)
    qapp.processEvents()
    assert surface.selected_group() == ""
    assert workspace._selected_id == "b"
    workspace.close()


def test_nested_groups_drill_one_level_per_double_click(qapp):
    theme = _theme(
        _container("a", _canvas("center", "center", 960, 540), 300, 200),
        _container("b", _tie("a"), 200, 100),
        # A second, separate group whose box sits inside the first.
        _container("c", _pin(850, 470), 100, 50),
        _container("d", _tie("c"), 100, 50),
    )
    workspace, _document = _workspace(qapp, theme)
    surface = workspace.canvas.surface
    box = next(item for item in surface._boxes if item.id == "d")
    point = surface._box_rect(box).center().toPoint()

    _click(surface, point)
    qapp.processEvents()
    assert surface.selected_group() == "a"      # outermost

    _click(surface, point, double=True)
    qapp.processEvents()
    assert surface.selected_group() == "c"      # one level in

    _click(surface, point, double=True)
    qapp.processEvents()
    assert surface.selected_group() == ""
    assert workspace._selected_id == "d"        # the container
    workspace.close()


def test_one_group_drag_is_one_revision(qapp):
    workspace, document = _workspace(
        qapp, _theme(*_pair(_canvas("center", "center", 960, 540))))
    surface = workspace.canvas.surface
    box = next(item for item in surface._boxes if item.id == "b")
    start = surface._box_rect(box).center().toPoint()

    _click(surface, start)
    qapp.processEvents()
    revision = document.revision

    step = max(1, int(round(surface._zoom * 80 / 3)))
    QTest.mousePress(surface, Qt.MouseButton.LeftButton, pos=start)
    for index in (1, 2, 3):
        QTest.mouseMove(surface, QPoint(start.x() + step * index, start.y()))
        qapp.processEvents()
    QTest.mouseRelease(surface, Qt.MouseButton.LeftButton,
                       pos=QPoint(start.x() + step * 3, start.y()))
    qapp.processEvents()

    assert document.revision == revision + 1
    assert document.group_style("a").get("positionDriver", "trunk") == "trunk"
    scene = _scene_of(document)
    assert scene["a"]["x"] > 810.0
    assert scene["b"]["x"] - scene["a"]["x"] == pytest.approx(340.0)
    workspace.close()


def test_selection_alone_is_not_an_undo_step(qapp):
    workspace, document = _workspace(
        qapp, _theme(*_pair(_canvas("center", "center", 960, 540))))
    surface = workspace.canvas.surface
    box = next(item for item in surface._boxes if item.id == "b")
    point = surface._box_rect(box).center().toPoint()

    revision = document.revision
    _click(surface, point)
    qapp.processEvents()
    _click(surface, point, double=True)
    qapp.processEvents()

    assert document.revision == revision
    assert document.groups() == {}
    workspace.close()


# ─── timing ─────────────────────────────────────────────────────────────────

def test_selecting_a_group_and_editing_its_position_are_fast(qapp):
    workspace, _document = _workspace(
        qapp, _theme(*_pair(_canvas("center", "center", 960, 540))))
    surface = workspace.canvas.surface
    box = next(item for item in surface._boxes if item.id == "b")
    point = surface._box_rect(box).center().toPoint()

    started = time.perf_counter()
    _click(surface, point)
    qapp.processEvents()
    selecting = (time.perf_counter() - started) * 1000.0

    editor = _group_page(qapp, _theme(*_pair(
        _canvas("center", "center", 960, 540))), "a")
    started = time.perf_counter()
    editor._group_position["x"].set_value(120, emit=True)
    qapp.processEvents()
    editing = (time.perf_counter() - started) * 1000.0

    # Generous budgets: a regression shows up, a slow CI machine does not flake.
    assert selecting < 500.0, selecting
    assert editing < 500.0, editing
    editor.close()
    workspace.close()


def test_a_group_drag_frame_and_double_click_are_fast(qapp):
    workspace, _document = _workspace(
        qapp, _theme(*_pair(_canvas("center", "center", 960, 540))))
    surface = workspace.canvas.surface
    box = next(item for item in surface._boxes if item.id == "b")
    point = surface._box_rect(box).center().toPoint()

    _click(surface, point)
    qapp.processEvents()
    assert surface.selected_group() == "a"

    step = max(1, int(round(surface._zoom * 40 / 3)))
    QTest.mousePress(surface, Qt.MouseButton.LeftButton, pos=point)
    frames = []
    for index in (1, 2, 3, 4, 5):
        started = time.perf_counter()
        QTest.mouseMove(surface, QPoint(point.x() + step * index, point.y()))
        qapp.processEvents()
        frames.append((time.perf_counter() - started) * 1000.0)
    QTest.mouseRelease(surface, Qt.MouseButton.LeftButton,
                       pos=QPoint(point.x() + step * 5, point.y()))
    qapp.processEvents()

    started = time.perf_counter()
    _click(surface, point, double=True)
    qapp.processEvents()
    drilling = (time.perf_counter() - started) * 1000.0

    # Generous budgets: the offscreen harness repaints the whole Stage, while
    # the regression these catch is work per frame or a panel rebuild.
    assert sorted(frames)[len(frames) // 2] < 60.0, frames
    assert drilling < 500.0, drilling
    workspace.close()


def test_a_group_edit_is_fast(qapp):
    theme = _theme(*_pair(_canvas("center", "center", 960, 540)))
    editor = _group_page(qapp, theme, "a")

    started = time.perf_counter()
    editor._group_position["x"].set_value(120, emit=True)
    qapp.processEvents()
    editing = (time.perf_counter() - started) * 1000.0

    assert editor._document.group_style("a").get("positionDriver",
                                                 "trunk") == "trunk"
    assert editing < 500.0, editing
    editor.close()


# ─── Prompt K: group style, tree shape and My point ─────────────────────────

def test_a_trunk_with_two_branches_makes_one_group(qapp):
    a = _container("a", _pin(960, 540), 300, 200)
    b = _container("b", _tie("a"), 200, 100)
    c = _container("c", _tie("a", anchor="top_left",
                             target_point="top_left"), 100, 100)
    document = ThemeDocument(_theme(a, b, c))

    assert document.group_ids() == ["a"]
    assert geometry.group_members(document.containers(), "a") == ["a", "b", "c"]


def test_a_branch_with_a_branch_gets_a_nested_group(qapp):
    a = _container("a", _pin(960, 540), 300, 200)
    b = _container("b", _tie("a"), 200, 100)
    d = _container("d", _tie("b"), 100, 50)
    document = ThemeDocument(_theme(a, b, d))

    assert sorted(document.group_ids()) == ["a", "b"]
    assert geometry.group_members(document.containers(), "a") == ["a", "b", "d"]
    assert geometry.nested_groups(document.containers())["b"] == ["b", "d"]


def test_tying_into_another_tree_moves_the_box_without_a_cycle(qapp):
    a = _container("a", _pin(100, 100), 300, 200)
    b = _container("b", _tie("a"), 200, 100)
    z = _container("z", _pin(700, 100), 300, 200)
    y = _container("y", _tie("z"), 200, 100)
    y = dict(y, position={"mode": "edge",
                          "edge": {"anchor": "top_left", "edge": "left",
                                   "d": 40, "unit": "px", "target": "b",
                                   "targetPoint": "top_right", "axis": "x"}})
    document = ThemeDocument(_theme(a, b, z, y))

    assert geometry.group_members(document.containers(), "z") == ["z"]
    assert geometry.group_members(document.containers(), "a") == ["a", "b", "y"]
    assert sorted(document.group_ids()) == ["a", "b"]
    errors: dict = {}
    scene = geometry.resolve_scene(document.containers(), CANVAS,
                                   styles=document.groups(), errors=errors)
    assert errors == {}
    assert scene["y"]["x"] > scene["b"]["x"]


def test_a_cycle_is_rejected_and_leaves_no_group(qapp):
    a = _container("a", _tie("b"), 300, 200)
    b = _container("b", _tie("a"), 200, 100)
    document = ThemeDocument(_theme(a, b))
    assert document.group_ids() == []


def test_rename_and_delete_keep_group_style(qapp):
    a, b = _pair(_pin(100, 100))
    document = ThemeDocument(_theme(
        a, b, groups={"a": {"name": "Pair", "opacity": 0.5,
                            "positionDriver": "group"}}))
    assert document.rename_container("a", "z")
    assert document.group_style("z")["name"] == "Pair"
    assert document.group_style("z")["positionDriver"] == "group"
    document.delete_container("z")
    assert "z" not in document.groups()


def test_group_style_survives_schema_round_trip():
    from core import theme_schema

    theme = _theme(*_pair(_pin(100, 100)), groups={"a": {
        "name": "Pair", "visible": False, "layer": 4, "opacity": 0.5,
        "fill": "#112233", "border": "none", "shadow": "none",
        "backdrop": "none", "padding": "12px", "positionDriver": "group"}})
    stored, report = theme_schema.normalize_theme(theme, kind="scripture")
    style = stored["groups"]["a"]
    assert style["opacity"] == pytest.approx(0.5)
    assert style["padding"] == pytest.approx(12.0)
    assert style["fill"] == "#112233"
    assert not [item for item in report.warnings if "groups" in item]


def test_the_group_panel_has_no_text_rows_and_a_read_only_position_note(qapp):
    theme = _theme(*_pair(_pin(100, 100)))
    editor = _editor(qapp, theme, "a")
    editor.set_selected_group("a")
    editor._pages.set_value("group")
    editor._on_page("group")
    qapp.processEvents()

    labels = {str(row.label()).lower() for row in editor._page_rows}
    assert not labels & {"text", "font", "color", "size", "width", "height"}
    assert editor._group_position["section"].isVisibleTo(editor)
    editor.close()


def test_editing_one_group_style_field_is_one_revision(qapp):
    theme = _theme(*_pair(_pin(100, 100)))
    editor = _editor(qapp, theme, "a")
    editor.set_selected_group("a")
    editor._pages.set_value("group")
    editor._on_page("group")
    qapp.processEvents()
    revision = editor._document.revision
    widget = next(widget for widget, _spec, path in editor._bound_widgets
                  if tuple(path) == ("groups", "a", "opacity"))
    widget.set_value(0.25, emit=True)
    qapp.processEvents()

    assert editor._document.revision == revision + 1
    assert editor._document.group_style("a")["opacity"] == pytest.approx(0.25)
    editor.close()


def test_my_point_shows_every_stored_value_across_rebinds(qapp):
    points = list(geometry.FRACTIONS)
    theme = _theme(*_pair(_pin(100, 100)))
    editor = _editor(qapp, theme, "b")
    control = editor._position["point"]
    for point in points:
        control.set_value(point, emit=True)
        qapp.processEvents()
        stored = editor.get_theme()["containers"][1]["position"]["edge"]
        assert stored["anchor"] == point
        assert control.value() == point
        editor.set_selected_container("a")
        qapp.processEvents()
        editor.set_selected_container("b")
        qapp.processEvents()
        assert editor._position["point"].value() == point
    editor.close()


# ─── Prompt K timing ─────────────────────────────────────────────────────────

def test_group_creation_selection_and_edits_are_fast(qapp):
    document = ThemeDocument(_theme(*_pair(_pin(100, 100))))
    editor = _editor(qapp, _theme(*_pair(_pin(100, 100))), "a")

    # Adding a tie creates the group in one revision.
    started = time.perf_counter()
    document.set(("containers", 1, "position"), _tie("a"))
    qapp.processEvents()
    creating = (time.perf_counter() - started) * 1000.0
    assert document.group_ids() == ["a"]

    started = time.perf_counter()
    editor.set_selected_group("a")
    qapp.processEvents()
    selecting = (time.perf_counter() - started) * 1000.0

    editor._pages.set_value("group")
    editor._on_page("group")
    qapp.processEvents()
    widget = next(widget for widget, _spec, path in editor._bound_widgets
                  if tuple(path) == ("groups", "a", "opacity"))
    started = time.perf_counter()
    widget.set_value(0.3, emit=True)
    qapp.processEvents()
    group_edit = (time.perf_counter() - started) * 1000.0

    editor._pages.set_value("container")
    editor._on_page("container")
    qapp.processEvents()
    started = time.perf_counter()
    editor._position["x"].set_value(150, emit=True)
    qapp.processEvents()
    container_edit = (time.perf_counter() - started) * 1000.0

    # Generous budgets; the offscreen harness repaints the whole page.
    assert creating < 500.0, creating
    assert selecting < 500.0, selecting
    assert group_edit < 500.0, group_edit
    assert container_edit < 500.0, container_edit
    editor.close()


# ─── renderers ──────────────────────────────────────────────────────────────

def _paired_block():
    return {
        "body": {"visible": True, "valign": "center", "gap": 0,
                 "padding": 0},
        "text": {"visible": True, "size": 32, "color": "#ffffff"},
        "reference": {"visible": True, "size": 18, "color": "#dddddd"},
    }


def _render_theme():
    return {
        "schema_version": 2,
        "name": "prompt_l_group",
        "kind": "scripture",
        "canvas": {"width": 1920, "height": 1080},
        "containers": [
            {"id": "a", "visible": True, "layer": 2,
             "position": _canvas("center", "center", 960, 540),
             "width": 300, "height": 200,
             "background": "rgba(15,23,42,0.6)",
             "border": "none", "blocks": _paired_block()},
            {"id": "b", "visible": True, "layer": 1,
             "position": _tie("a"),
             "width": 200, "height": 100,
             "background": "rgba(30,41,59,0.6)",
             "border": "none", "blocks": _paired_block()},
        ],
        "animations": {},
    }


GROUP_CASES = [
    ("trunk-centre", None, _canvas("center", "center", 960, 540)),
    ("trunk-top-left", None, _canvas("top_left", "top_left", 0, 0)),
    ("group-top-left", _group(_canvas("top_left", "top_left", 120, 60)),
     _canvas("center", "center", 960, 540)),
    ("group-edge", _group(_tie("canvas")),
     _canvas("center", "center", 960, 540)),
]

GROUP_DRIVER = r"""
window.__log = [];
window.__errs = [];
window.addEventListener("error", function (e) {
  window.__errs.push(String(e.message) + " @" + e.lineno + ":" + e.colno);
});
window.__wait = function (ms) { return new Promise(r => setTimeout(r, ms)); };
window.__box = function (id) {
  const el = document.getElementById("rc-cont-" + id);
  if (!el) return null;
  return {left: el.offsetLeft, top: el.offsetTop,
          width: el.offsetWidth, height: el.offsetHeight};
};
window.__run = async function () {
  const cases = window.__cases;
  for (let i = 0; i < cases.length; i++) {
    const entry = cases[i];
    const theme = JSON.parse(JSON.stringify(window.__base));
    theme.containers[0].position = entry.position;
    if (entry.group) {
      theme.groups = {a: entry.group};
    }
    applyTheme(theme);
    handlePayload({action: "display", theme_data: theme,
                   text: "Jesus wept.", reference: "John 11:35"});
    await window.__wait(150);
    window.__log.push({label: entry.label, a: window.__box("a"),
                       b: window.__box("b")});
  }
  window.__log.push({label: "errors", errs: window.__errs});
  const tag = document.createElement("script");
  tag.type = "text/plain";
  tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify(window.__log);
  document.body.appendChild(tag);
};
"""


def _drive_groups(script_path: str) -> dict:
    from tests.test_theme_v2_animation_runtime import _build_page

    base = _render_theme()
    driver = (GROUP_DRIVER
              + "\nwindow.__base = " + json.dumps(base) + ";\n"
              + "window.__cases = " + json.dumps(
                  [{"label": label, "group": group, "position": position}
                   for label, group, position in GROUP_CASES]) + ";\n")
    page_html = _build_page(script_path, theme=base, driver=driver)
    tmp = Path(tempfile.mkdtemp(prefix="rc-prompt-l-"))
    try:
        page = tmp / "page.html"
        page.write_text(page_html)
        out = subprocess.run(
            [CHROME, "--headless=new", "--disable-gpu", "--no-sandbox",
             "--window-size=1920,1080", "--force-device-scale-factor=1",
             f"--user-data-dir={tmp / 'profile'}", "--no-first-run",
             "--virtual-time-budget=9000", "--dump-dom", page.as_uri()],
            capture_output=True, text=True, timeout=180).stdout
        found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                           out, re.S)
        assert found, f"renderer produced no log: {out[:800]}"
        return {entry["label"]: entry for entry in json.loads(found[-1])
                if "label" in entry}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


PAINT_DRIVER = r"""
window.__errs = [];
window.addEventListener("error", function (e) { window.__errs.push(e.message); });
window.__run = async function () {
  const theme = JSON.parse(JSON.stringify(window.__base));
  applyTheme(theme);
  handlePayload({action: "display", theme_data: theme,
                 text: "Jesus wept.", reference: "John 11:35"});
  await new Promise(r => setTimeout(r, 200));
  const frames = [].slice.call(document.querySelectorAll("[id^=rc-group-frame-]"))
      .map(function (el) { return {id: el.id, z: Number(el.style.zIndex),
                                   left: el.offsetLeft, top: el.offsetTop}; });
  const members = ["a", "b", "c"].map(function (id) {
    const el = document.getElementById("rc-cont-" + id);
    return {id: id, z: Number(el.style.zIndex)};
  });
  const tag = document.createElement("script");
  tag.type = "text/plain";
  tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify({frames: frames, members: members,
                                    errs: window.__errs});
  document.body.appendChild(tag);
};
"""


def _drive_paint_order(script_path: str) -> dict:
    from tests.test_theme_v2_animation_runtime import _build_page

    base = _render_theme()
    nested = dict(base["containers"][1])
    nested["id"] = "b_member"
    base["containers"][1]["width"] = 120
    base["containers"][1]["height"] = 60
    child = dict(nested)
    child["id"] = "c"
    child["position"] = _tie("b", d=20)
    child["width"] = 80
    child["height"] = 40
    base["containers"].append(child)
    base["groups"] = {
        "a": {"fill": "rgba(255,0,0,0.2)", "border": "none"},
        "b": {"fill": "rgba(0,0,255,0.2)", "border": "none"},
    }
    driver = PAINT_DRIVER + "\nwindow.__base = " + json.dumps(base) + ";\n"
    page_html = _build_page(script_path, theme=base, driver=driver)
    tmp = Path(tempfile.mkdtemp(prefix="rc-prompt-k-paint-"))
    try:
        page = tmp / "page.html"
        page.write_text(page_html)
        out = subprocess.run(
            [CHROME, "--headless=new", "--disable-gpu", "--no-sandbox",
             "--window-size=1920,1080", "--force-device-scale-factor=1",
             f"--user-data-dir={tmp / 'profile'}", "--no-first-run",
             "--virtual-time-budget=7000", "--dump-dom", page.as_uri()],
            capture_output=True, text=True, timeout=180).stdout
        found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                           out, re.S)
        assert found, f"renderer produced no log: {out[:800]}"
        return json.loads(found[-1])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium available")
@pytest.mark.parametrize("renderer", RENDERERS)
def test_group_paint_is_outer_first_then_members(renderer):
    log = _drive_paint_order(renderer)
    assert log["errs"] == [], log["errs"]
    frames = {entry["id"]: entry for entry in log["frames"]}
    assert set(frames) == {"rc-group-frame-a", "rc-group-frame-b"}, frames
    assert frames["rc-group-frame-a"]["z"] < frames["rc-group-frame-b"]["z"]
    assert frames["rc-group-frame-b"]["z"] < min(
        member["z"] for member in log["members"])


@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium available")
@pytest.mark.parametrize("renderer", RENDERERS)
def test_the_renderers_place_a_group_like_the_resolver(renderer):
    log = _drive_groups(renderer)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]

    base = _render_theme()
    for label, group, position in GROUP_CASES:
        containers = copy.deepcopy(base["containers"])
        containers[0]["position"] = position
        styles = {"a": group} if group else None
        expected = geometry.resolve_scene(containers, CANVAS, styles=styles)
        for cid in ("a", "b"):
            box = log[label][cid]
            assert box is not None, (label, cid)
            assert (box["left"], box["top"]) == pytest.approx(
                (expected[cid]["x"], expected[cid]["y"]), abs=0.75), \
                (label, cid)
            assert (box["width"], box["height"]) == (
                expected[cid]["width"], expected[cid]["height"]), (label, cid)
