"""Container position, round 6: a tie can align a whole group as one box.

``groupAlign`` on a container-to-container tie joins that container to its
target's group. Every group is placed twice: its members are laid out locally
with the root at ``(0, 0)``, then the group's bounding box is put where the
root's own position rule would put the root. Centring the root therefore
centres the pair, and the gap and the order inside the box are preserved.

The rules live in ``docs/theme_designer_spec.md`` §9.7 and the payload in
``docs/theme_file_reference.md`` §5.1.1. The resolver is Python
(``container_geometry.resolve_scene``) plus the two JS renderers, so the same
case table runs through all three.
"""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import subprocess
import tempfile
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


def _tie(target="a", d=GAP, *, anchor="top_left", target_point="top_right",
         axis="x", unit="px", group=True):
    edge = {"anchor": anchor, "edge": "left", "d": d, "unit": unit,
            "target": target, "targetPoint": target_point, "axis": axis}
    if group is not None:
        edge["groupAlign"] = bool(group)
    return {"mode": "edge", "edge": edge}


def _container(cid, position, width=300, height=200, **extra):
    container = {"id": cid, "label": cid.upper(), "visible": True, "layer": 1,
                 "width": width, "height": height, "border": "none",
                 "blocks": {}, "position": position}
    container.update(extra)
    return container


def _theme(*containers):
    return {"kind": "scripture",
            "canvas": {"width": 1920, "height": 1080},
            "containers": list(containers)}


def _pair(root_position, *, d=GAP, group=True, width=200, height=100,
          unit="px", **extra):
    """A 300×200 root and a member to its right, separated by ``d``."""
    return [_container("a", root_position, 300, 200),
            _container("b", _tie("a", d=d, group=group, unit=unit), width,
                       height, **extra)]


def _scene(*containers, errors=None):
    return geometry.resolve_scene(list(containers), CANVAS, errors=errors)


def _box_centre(rects, member_ids):
    left = min(rects[cid]["x"] for cid in member_ids)
    right = max(rects[cid]["x"] + rects[cid]["width"] for cid in member_ids)
    return (left + right) / 2.0


def _box_middle(rects, member_ids):
    top = min(rects[cid]["y"] for cid in member_ids)
    bottom = max(rects[cid]["y"] + rects[cid]["height"]
                 for cid in member_ids)
    return (top + bottom) / 2.0


# ─── resolver: the pair moves as one box ─────────────────────────────────────

def test_a_grouped_pair_centres_as_one_box():
    rects = _scene(*_pair(_canvas("center", "center", 960, 540)))

    assert (rects["a"]["x"], rects["a"]["y"]) == pytest.approx((690.0, 440.0))
    assert (rects["b"]["x"], rects["b"]["y"]) == pytest.approx((1030.0, 440.0))
    # The pair's own centre is the canvas centre, not the root's.
    assert _box_centre(rects, ("a", "b")) == pytest.approx(960.0)
    assert _box_middle(rects, ("a", "b")) == pytest.approx(540.0)
    # The gap and the member's own size are untouched.
    assert rects["b"]["x"] - (rects["a"]["x"] + rects["a"]["width"]) \
        == pytest.approx(GAP)
    assert (rects["b"]["width"], rects["b"]["height"]) == (200.0, 100.0)


def test_a_grouped_pair_pins_at_the_top_left():
    rects = _scene(*_pair(_canvas("top_left", "top_left", 0, 0)))

    assert (rects["a"]["x"], rects["a"]["y"]) == (0.0, 0.0)
    assert (rects["b"]["x"], rects["b"]["y"]) == (340.0, 0.0)


def test_a_grouped_pair_stays_flush_at_the_bottom_right():
    rects = _scene(*_pair(_canvas("bottom_right", "bottom_right", 1920, 1080)))

    assert (rects["a"]["x"], rects["a"]["y"]) == (1380.0, 880.0)
    assert (rects["b"]["x"], rects["b"]["y"]) == (1720.0, 880.0)
    assert _box_centre(rects, ("a", "b")) + 270.0 == pytest.approx(1920.0)
    assert rects["a"]["y"] + rects["a"]["height"] == pytest.approx(1080.0)
    assert rects["b"]["x"] + rects["b"]["width"] == pytest.approx(1920.0)


def test_resizing_a_member_keeps_the_gap_and_the_box_centred():
    rects = _scene(*_pair(_canvas("center", "center", 960, 540),
                          width=280, height=300))

    assert _box_centre(rects, ("a", "b")) == pytest.approx(960.0)
    assert _box_middle(rects, ("a", "b")) == pytest.approx(540.0)
    assert rects["b"]["x"] - (rects["a"]["x"] + rects["a"]["width"]) \
        == pytest.approx(GAP)
    assert (rects["b"]["width"], rects["b"]["height"]) == (280.0, 300.0)


def test_a_third_member_joins_the_same_box():
    a, b = _pair(_canvas("center", "center", 960, 540))
    c = _container("c", _tie("b", d=20, group=True), 100, 100)
    rects = _scene(a, b, c)

    # a 0..300, b 340..540, c 560..660 locally: a 660-wide box.
    assert geometry.group_members([a, b, c], "a") == ["a", "b", "c"]
    assert rects["a"]["x"] == pytest.approx(630.0)
    assert rects["b"]["x"] == pytest.approx(970.0)
    assert rects["c"]["x"] == pytest.approx(1190.0)
    assert _box_centre(rects, ("a", "b", "c")) == pytest.approx(960.0)


def test_a_middle_container_with_the_group_off_starts_its_own_group():
    a = _container("a", _canvas("center", "center", 960, 540), 300, 200)
    b = _container("b", _tie("a", group=False), 200, 100)
    c = _container("c", _tie("b", d=20, group=True), 100, 100)

    assert geometry.group_members([a, b, c], "a") == ["a"]
    assert geometry.group_members([a, b, c], "b") == ["b", "c"]
    assert geometry.group_members([a, b, c], "c") == ["b", "c"]

    rects = _scene(a, b, c)
    # A keeps its own centred pin; B's group is tied to A's top-right corner.
    assert (rects["a"]["x"], rects["a"]["y"]) == pytest.approx((810.0, 440.0))
    assert (rects["b"]["x"], rects["b"]["y"]) == pytest.approx((1150.0, 440.0))
    assert (rects["c"]["x"], rects["c"]["y"]) == pytest.approx((1370.0, 440.0))


def test_a_percent_distance_is_measured_on_the_target():
    rects = _scene(*_pair(_canvas("center", "center", 960, 540), d=10,
                          unit="percent"))

    # 10% of the target's 300px width is 30px: a 530px box, centred.
    assert rects["a"]["x"] == pytest.approx(695.0)
    assert rects["b"]["x"] == pytest.approx(1025.0)
    assert rects["b"]["x"] - (rects["a"]["x"] + rects["a"]["width"]) \
        == pytest.approx(30.0)


def test_a_negative_distance_overlaps_and_the_box_is_the_union():
    rects = _scene(*_pair(_canvas("center", "center", 960, 540), d=-60))

    # B starts 60px inside A: the 440px union box is the one centred.
    assert rects["a"]["x"] == pytest.approx(740.0)
    assert rects["b"]["x"] == pytest.approx(980.0)
    assert rects["b"]["x"] < rects["a"]["x"] + rects["a"]["width"]
    assert _box_centre(rects, ("a", "b")) == pytest.approx(960.0)


def test_min_and_max_are_applied_before_the_box_is_measured():
    grown = _scene(*_pair(_canvas("center", "center", 960, 540),
                          width=200, min_width=260))
    assert grown["b"]["width"] == 260.0
    assert _box_centre(grown, ("a", "b")) == pytest.approx(960.0)

    shrunk = _scene(*_pair(_canvas("center", "center", 960, 540),
                           width=200, max_width=120))
    assert shrunk["b"]["width"] == 120.0
    assert _box_centre(shrunk, ("a", "b")) == pytest.approx(960.0)


def test_an_edge_mode_root_places_the_group_box():
    root = _container("a", {"mode": "edge",
                            "edge": {"anchor": "top_right", "edge": "right",
                                     "d": 100, "unit": "px",
                                     "target": "canvas"}}, 300, 200)
    member = _container("b", _tie("a"), 200, 100)
    rects = _scene(root, member)

    # The 540px box is 100px in from the right canvas edge.
    assert (rects["a"]["x"], rects["a"]["y"]) == (1280.0, 0.0)
    assert (rects["b"]["x"], rects["b"]["y"]) == (1620.0, 0.0)
    assert 1920.0 - (rects["b"]["x"] + rects["b"]["width"]) \
        == pytest.approx(100.0)


# ─── resolver: fallbacks ────────────────────────────────────────────────────

def test_a_missing_target_leaves_the_group():
    a = _container("a", _canvas("center", "center", 960, 540))
    b = _container("b", _tie("ghost", group=True), 200, 100)
    errors: dict = {}
    rects = _scene(a, b, errors=errors)

    assert errors == {"b": geometry.TIE_MISSING}
    # A is alone again and keeps its own pin; B renders its canvas fallback.
    assert (rects["a"]["x"], rects["a"]["y"]) == pytest.approx((810.0, 440.0))
    assert (rects["b"]["x"], rects["b"]["y"]) == pytest.approx((GAP, 0.0))
    assert geometry.group_members([a, b], "b") == ["b"]


def test_a_loop_leaves_the_group_and_does_not_recurse():
    a = _container("a", _tie("b", d=10, group=True), 300, 200)
    b = _container("b", _tie("a", d=40, group=True), 200, 100)
    errors: dict = {}
    rects = _scene(a, b, errors=errors)

    assert errors == {"a": geometry.TIE_LOOP, "b": geometry.TIE_LOOP}
    # Each falls back to its own canvas arithmetic (d as the left distance).
    assert (rects["a"]["x"], rects["a"]["y"]) == (10.0, 0.0)
    assert (rects["b"]["x"], rects["b"]["y"]) == (40.0, 0.0)
    assert geometry.group_members([a, b], "a") == ["a"]
    assert geometry.group_members([a, b], "b") == ["b"]


def test_hidden_members_still_count_in_the_box():
    a = _container("a", _canvas("center", "center", 960, 540))
    b = _container("b", _tie("a"), 200, 100, visible=False)
    rects = _scene(a, b)

    assert _box_centre(rects, ("a", "b")) == pytest.approx(960.0)
    assert rects["b"]["x"] == pytest.approx(1030.0)


# ─── schema ─────────────────────────────────────────────────────────────────

def _schema_theme(edge_extra):
    edge = {"anchor": "top_left", "edge": "left", "d": 12, "unit": "px",
            "target": "b"}
    edge.update(edge_extra)
    return _theme(_container("a", {"mode": "edge", "edge": edge}))


def test_the_schema_keeps_the_group_flag_and_never_invents_it():
    from core import theme_schema

    plain, report = theme_schema.normalize_theme(_schema_theme({}),
                                                 kind="scripture")
    assert "groupAlign" not in plain["containers"][0]["position"]["edge"]
    assert not [item for item in report.warnings if "groupAlign" in item]

    for value in (True, False):
        stored, report = theme_schema.normalize_theme(
            _schema_theme({"groupAlign": value}), kind="scripture")
        assert stored["containers"][0]["position"]["edge"]["groupAlign"] \
            is value
        assert not [item for item in report.warnings if "groupAlign" in item]

    coerced, report = theme_schema.normalize_theme(
        _schema_theme({"groupAlign": "true"}), kind="scripture")
    assert coerced["containers"][0]["position"]["edge"]["groupAlign"] is True
    assert [item for item in report.warnings if "groupAlign" in item]


# ─── panel ──────────────────────────────────────────────────────────────────

def _editor(qapp, theme, selected="b"):
    from ui.widgets.theme_designer import ThemePropertyEditor

    editor = ThemePropertyEditor()
    editor.resize(240, 1000)
    editor.load_theme(theme, selected)
    editor._pages.set_value("container")
    editor._on_page("container")
    editor.show()
    qapp.processEvents()
    return editor


def _position(editor):
    assert editor._position is not None, "the Position heading is missing"
    return editor._position


def _stored(editor, cid):
    containers = editor.get_theme()["containers"]
    return next(c for c in containers if c["id"] == cid)["position"]


def _rects(editor):
    return geometry.resolve_scene(editor.get_theme()["containers"], CANVAS)


def test_the_group_switch_lives_on_the_tied_container_only(qapp):
    theme = _theme(*_pair(_canvas("center", "center", 960, 540),
                          group=None))
    editor = _editor(qapp, theme, "b")
    ui = _position(editor)

    assert ui["rows"]["group"].isVisibleTo(editor)
    assert ui["group"].text() == "Align as one group with a"
    assert not ui["group"].value()

    editor.set_selected_container("a")
    qapp.processEvents()
    assert not _position(editor)["rows"]["group"].isVisibleTo(editor)
    editor.close()

    # Pointing the tie at the canvas hides the switch, not just disables it.
    editor = _editor(qapp, copy.deepcopy(theme), "b")
    editor._position["tie"].set_value("canvas", emit=True)
    qapp.processEvents()
    assert not _position(editor)["rows"]["group"].isVisibleTo(editor)
    editor.close()


def test_ticking_the_switch_moves_the_pair_in_one_edit(qapp):
    theme = _theme(*_pair(_canvas("center", "center", 960, 540),
                          group=None))
    editor = _editor(qapp, theme, "b")
    first = _rects(editor)
    assert first["a"]["x"] == pytest.approx(810.0)
    assert first["b"]["x"] == pytest.approx(1150.0)

    revision = editor._document.revision
    emissions: list = []
    editor._document.changed.connect(
        lambda paths, source: emissions.append(paths))
    switch = _position(editor)["group"]
    switch.set_value(True, emit=True)
    qapp.processEvents()

    assert editor._document.revision == revision + 1
    assert len(emissions) == 1
    stored = _stored(editor, "b")["edge"]
    assert stored["groupAlign"] is True
    moved = _rects(editor)
    assert _box_centre(moved, ("a", "b")) == pytest.approx(960.0)

    # The root carries the read-only sentence, with member ids.
    editor.set_selected_container("a")
    qapp.processEvents()
    note = _position(editor)["group_note"]
    assert note.text() == "Aligned as a group with b"
    assert note.isVisibleTo(editor)

    # Unticking is the same single edit in reverse.
    editor.set_selected_container("b")
    qapp.processEvents()
    revision = editor._document.revision
    _position(editor)["group"].set_value(False, emit=True)
    qapp.processEvents()
    assert editor._document.revision == revision + 1
    assert _stored(editor, "b")["edge"]["groupAlign"] is False
    back = _rects(editor)
    assert (back["a"]["x"], back["b"]["x"]) == pytest.approx((810.0, 1150.0))
    editor.close()


def test_the_flag_survives_a_trip_through_canvas_and_back(qapp):
    theme = _theme(*_pair(_canvas("center", "center", 960, 540),
                          group=None))
    editor = _editor(qapp, theme, "b")
    ui = _position(editor)
    ui["group"].set_value(True, emit=True)
    qapp.processEvents()

    ui["tie"].set_value("canvas", emit=True)
    qapp.processEvents()
    stored = _stored(editor, "b")["edge"]
    assert stored["target"] == "canvas"
    assert stored["groupAlign"] is True

    ui["tie"].set_value("a", emit=True)
    qapp.processEvents()
    assert _stored(editor, "b")["edge"]["groupAlign"] is True
    assert _box_centre(_rects(editor), ("a", "b")) == pytest.approx(960.0)
    editor.close()


def test_a_tie_file_without_the_flag_loads_untouched(qapp):
    theme = _theme(*_pair(_canvas("center", "center", 960, 540),
                          group=None))
    snapshot = copy.deepcopy(theme)
    editor = _editor(qapp, theme, "b")

    assert _stored(editor, "b") == snapshot["containers"][1]["position"]
    assert "groupAlign" not in _stored(editor, "b")["edge"]
    editor.close()


def test_a_dangling_tie_shows_the_marker_and_rewrites_nothing(qapp):
    theme = _theme(_container("a", _canvas("center", "center", 960, 540)),
                   _container("b", _tie("ghost", group=True), 200, 100))
    snapshot = copy.deepcopy(theme)
    editor = _editor(qapp, theme, "b")

    ui = _position(editor)
    assert ui["marker"].isVisibleTo(editor)
    assert geometry.TIE_MISSING in ui["marker"].text()
    assert editor.get_theme()["containers"] == snapshot["containers"]
    assert geometry.group_members(snapshot["containers"], "b") == ["b"]
    editor.close()


# ─── delete ─────────────────────────────────────────────────────────────────

def test_deleting_the_target_freezes_the_member_and_keeps_the_flag():
    containers = _pair(_canvas("center", "center", 960, 540))
    document = ThemeDocument(_theme(*containers))
    before = geometry.resolve_scene(containers, CANVAS)

    revision = document.revision
    document.delete_container("a")
    assert document.revision == revision + 1

    surviving = document.snapshot()["containers"]
    assert [c["id"] for c in surviving] == ["b"]
    position = surviving[0]["position"]
    assert position["mode"] == "canvas"
    assert position["edge"]["target"] == "canvas"
    assert position["edge"]["groupAlign"] is True

    after = geometry.resolve_scene(surviving, CANVAS)
    assert (after["b"]["x"], after["b"]["y"]) == pytest.approx(
        (before["b"]["x"], before["b"]["y"]))
    # Inert while the tie points at the canvas.
    assert geometry.group_members(surviving, "b") == ["b"]


def test_deleting_the_root_keeps_every_member_where_it_rendered():
    a, b = _pair(_canvas("center", "center", 960, 540))
    c = _container("c", _tie("b", d=20, group=True), 100, 100)
    containers = [a, b, c]
    before = geometry.resolve_scene(containers, CANVAS)
    document = ThemeDocument(_theme(*containers))

    document.delete_container("a")
    surviving = document.snapshot()["containers"]
    after = geometry.resolve_scene(surviving, CANVAS)

    for cid in ("b", "c"):
        assert (after[cid]["x"], after[cid]["y"]) == pytest.approx(
            (before[cid]["x"], before[cid]["y"])), cid
    # No re-forming: B keeps its group, and C still follows B.
    assert geometry.group_members(surviving, "b") == ["b", "c"]


# ─── real mouse: tick, then resize the member on the canvas ─────────────────

def test_a_mouse_resize_keeps_the_group_centred(qapp):
    theme = _theme(*_pair(_canvas("center", "center", 960, 540),
                          group=None))
    document = ThemeDocument(theme)
    editor = _editor(qapp, theme, "b")
    editor.bind_document(document, "b")
    workspace = ContainerWorkspace()
    workspace.resize(760, 700)
    workspace.bind_document(document, "b")
    workspace.show()
    qapp.processEvents()

    _position(editor)["group"].set_value(True, emit=True)
    qapp.processEvents()
    assert _box_centre(_rects(editor), ("a", "b")) == pytest.approx(960.0)

    surface = workspace.canvas.surface
    box = next(item for item in surface._boxes if item.id == "b")
    handle = surface._handle_rects(box)["e"].center()
    start = QPoint(int(handle.x()), int(handle.y()))
    step = max(1, int(round(surface._zoom * 80 / 3)))
    QTest.mousePress(surface, Qt.MouseButton.LeftButton, pos=start)
    for index in (1, 2, 3):
        QTest.mouseMove(surface, QPoint(start.x() + step * index, start.y()))
        qapp.processEvents()
    QTest.mouseRelease(surface, Qt.MouseButton.LeftButton,
                       pos=QPoint(start.x() + step * 3, start.y()))
    qapp.processEvents()

    resized = next(c for c in editor.get_theme()["containers"]
                   if c["id"] == "b")
    assert resized["width"] > 200, "the resize did not land"
    rects = _rects(editor)
    assert _box_centre(rects, ("a", "b")) == pytest.approx(960.0)
    assert rects["b"]["x"] - (rects["a"]["x"] + rects["a"]["width"]) \
        == pytest.approx(GAP)
    editor.close()
    workspace.close()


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
        "name": "round6_group",
        "kind": "scripture",
        "canvas": {"width": 1920, "height": 1080},
        "containers": [
            {"id": "a", "visible": True, "layer": 2,
             "position": _canvas("center", "center", 960, 540),
             "width": 300, "height": 200, "background": "rgba(15,23,42,0.6)",
             "border": "none", "blocks": _paired_block()},
            {"id": "b", "visible": True, "layer": 1,
             "position": _tie("a", group=True),
             "width": 200, "height": 100, "background": "rgba(30,41,59,0.6)",
             "border": "none", "blocks": _paired_block()},
        ],
        "animations": {},
    }


GROUP_CASES = [
    ("centre", _canvas("center", "center", 960, 540)),
    ("top-left", _canvas("top_left", "top_left", 0, 0)),
    ("bottom-right", _canvas("bottom_right", "bottom_right", 1920, 1080)),
    ("edge-right", {"mode": "edge",
                    "edge": {"anchor": "top_right", "edge": "right",
                             "d": 100, "unit": "px", "target": "canvas"}}),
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
                  [{"label": label, "position": position}
                   for label, position in GROUP_CASES]) + ";\n")
    page_html = _build_page(script_path, theme=base, driver=driver)
    tmp = Path(tempfile.mkdtemp(prefix="rc-round6-"))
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


@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium available")
@pytest.mark.parametrize("renderer", RENDERERS)
def test_the_renderers_place_a_grouped_pair_like_the_resolver(renderer):
    log = _drive_groups(renderer)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]

    base = _render_theme()
    for label, position in GROUP_CASES:
        containers = copy.deepcopy(base["containers"])
        containers[0]["position"] = position
        expected = geometry.resolve_scene(containers, CANVAS)
        for cid in ("a", "b"):
            box = log[label][cid]
            assert box is not None, (label, cid)
            assert (box["left"], box["top"]) == pytest.approx(
                (expected[cid]["x"], expected[cid]["y"]), abs=0.75), \
                (label, cid)
            assert (box["width"], box["height"]) == (
                expected[cid]["width"], expected[cid]["height"]), (label, cid)
