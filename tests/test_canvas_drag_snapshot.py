"""Canvas editing: a drag starts from one fresh snapshot of the stored
(nominal) rect and applies only the pointer movement to it.

Pressing or focusing changes nothing on screen model or in storage.
Late renderer (painted/grown) results arriving mid-drag never move
what is being dragged. Ties keep their stored gap at all times.
"""

from __future__ import annotations

import copy
import json
import os
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import QPointF, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
from PyQt6 import QtWebEngineWidgets  # noqa: F401,E402

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["canvas-drag"])
    return _QAPP


def _theme_copy() -> dict:
    path = (Path(__file__).resolve().parents[1]
            / "tests" / "fixtures" / "canvas_restore_theme.json")
    return json.loads(path.read_text(encoding="utf-8"))


def _settle(qapp, seconds):
    end = time.time() + seconds
    while time.time() < end:
        qapp.processEvents()
        time.sleep(0.05)


@pytest.fixture
def tab(qapp):
    """Real preview, longest sample: painted rects have grown well past
    nominal (verse paints 1800 wide against a 541 nominal), so painted
    and nominal space disagree everywhere a drag could mix them."""
    from ui.tabs.theme_designer_tab import ThemeDesignerTab

    widget = ThemeDesignerTab()
    widget.resize(1500, 950)
    widget.show()
    qapp.processEvents()
    time.sleep(0.5)
    qapp.processEvents()
    widget._document.replace(_theme_copy(), source=object())
    _settle(qapp, 1.5)
    widget._samples.set_current("longest", emit=True)
    _settle(qapp, 2.0)
    surface = widget._workspace.canvas.surface
    try:
        surface.snap.enabled = False
    except Exception:
        pass
    widget._workspace.canvas.set_zoom(0.5)
    qapp.processEvents()
    _settle(qapp, 0.5)
    # Precondition: growth really happened (otherwise the test proves
    # nothing about painted/nominal mixing).
    painted = widget._workspace._painted_rects.get("verse")
    assert painted and painted[2] > 2 * 541, painted
    yield widget
    widget.close()
    widget.deleteLater()
    qapp.processEvents()


def _surface(widget):
    return widget._workspace.canvas.surface


def _stored(widget):
    return {c["id"]: copy.deepcopy(c)
            for c in widget._document.snapshot()["containers"]}


def _nominal(widget):
    from ui.widgets.theme_designer import container_geometry as geometry

    theme = widget._document.snapshot()
    scene = geometry.resolve_scene(theme["containers"], (1920, 1080))
    return {cid: (r["x"], r["y"], r["width"], r["height"])
            for cid, r in scene.items()}


def _wait_frames(surface, count=2):
    flushes = 0
    waited = 0
    while flushes < count and waited < 800:
        QTest.qWait(10)
        waited += 10
        if surface._pending_pos is None:
            flushes += 1


def _press(qapp, surface, pos):
    QTest.mousePress(surface, Qt.MouseButton.LeftButton, pos=pos.toPoint())
    qapp.processEvents()


def _move_to(qapp, surface, pos):
    QTest.mouseMove(surface, pos=pos.toPoint())
    qapp.processEvents()
    _wait_frames(surface, 2)


def _release(qapp, surface, pos):
    QTest.mouseRelease(surface, Qt.MouseButton.LeftButton, pos=pos.toPoint())
    qapp.processEvents()
    _settle(qapp, 0.4)


def _double_click_at(qapp, surface, pos):
    from PyQt6.QtCore import QPointF as _PF
    from PyQt6.QtGui import QMouseEvent, QPointingDevice

    point = pos.toPoint()
    for _ in range(2):
        QTest.mousePress(surface, Qt.MouseButton.LeftButton, pos=point)
        QTest.mouseRelease(surface, Qt.MouseButton.LeftButton, pos=point)
    event = QMouseEvent(
        QMouseEvent.Type.MouseButtonDblClick, _PF(point), _PF(point),
        Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        QPointingDevice.primaryPointingDevice())
    QApplication.sendEvent(surface, event)
    qapp.processEvents()
    _settle(qapp, 0.3)


def _box_center(widget, cid):
    surface = _surface(widget)
    box = next(b for b in widget._workspace._boxes() if b.id == cid)
    return surface._box_rect(box).center()


def _design_delta(surface, dx, dy):
    zoom = surface._zoom
    return QPointF(dx * zoom, dy * zoom)


# ─── press / focus changes nothing ──────────────────────────────────────────

def test_press_without_moving_changes_nothing(qapp, tab):
    surface = _surface(tab)
    before = _stored(tab)
    revision = tab._document.revision
    _press(qapp, surface, _box_center(tab, "verse"))
    _release(qapp, surface, _box_center(tab, "verse"))
    assert _stored(tab) == before
    assert tab._document.revision == revision


def test_drag_out_and_back_restores_exactly(qapp, tab):
    surface = _surface(tab)
    before = _stored(tab)
    revision = tab._document.revision
    start = _box_center(tab, "verse")
    _press(qapp, surface, start)
    _move_to(qapp, surface, start + _design_delta(surface, 120, 60))
    _move_to(qapp, surface, start)
    _release(qapp, surface, start)
    assert _stored(tab) == before
    assert tab._document.revision == revision


# ─── trunk/group move applies only the pointer delta ────────────────────────

def test_trunk_drag_applies_only_pointer_delta(qapp, tab):
    surface = _surface(tab)
    before = _stored(tab)
    nominal_before = _nominal(tab)
    start = _box_center(tab, "verse")
    _press(qapp, surface, start)
    _move_to(qapp, surface, start + _design_delta(surface, 40, 25))
    # The drag reads the press-time nominal snapshot, not the painted
    # (grown) rect the overlay happens to show.
    assert surface._drag["live"].x() == pytest.approx(
        nominal_before["verse"][0] + 40, abs=3)
    assert surface._drag["live"].y() == pytest.approx(
        nominal_before["verse"][1] + 25, abs=3)
    _release(qapp, surface, start + _design_delta(surface, 40, 25))
    after = _stored(tab)
    assert after["verse"]["position"]["canvas"]["x"] - \
        before["verse"]["position"]["canvas"]["x"] == pytest.approx(40, abs=2)
    assert after["verse"]["position"]["canvas"]["y"] - \
        before["verse"]["position"]["canvas"]["y"] == pytest.approx(25, abs=2)
    # Size never written by a move; branches' stored data untouched.
    assert after["verse"]["width"] == before["verse"]["width"]
    assert after["verse"]["height"] == before["verse"]["height"]
    assert after["reference"] == before["reference"]
    assert after["translation"] == before["translation"]
    nominal_after = _nominal(tab)
    assert nominal_after["verse"][0] - nominal_before["verse"][0] == \
        pytest.approx(40, abs=2)


def test_group_drag_applies_delta_at_painted_right_edge(qapp, tab):
    surface = _surface(tab)
    before = _stored(tab)
    # Real group-frame press: the painted group touches the canvas
    # right edge (grown translation), the nominal group does not.
    scene = tab._workspace._group_scene()
    rect = scene["verse"]["rect"]
    box = next(b for b in tab._workspace._boxes() if b.id == "verse")
    brect = surface._box_rect(box)
    zoom = surface._zoom
    gx = rect["x"] * zoom + (brect.left() - box.x * zoom) + 3
    gy = rect["y"] * zoom + (brect.top() - box.y * zoom) + 3
    start = QPointF(gx, gy)
    # Select the group through the canvas's own selection API, then
    # press inside the surface's own group rect: the group-drag path.
    surface.set_selected_group("verse")
    qapp.processEvents()
    grect = surface._group_rect("verse")
    assert grect is not None
    start = grect.topLeft() + QPointF(3, 3)
    _press(qapp, surface, start)
    assert surface._drag is not None and surface._drag.get("kind") == "group", \
        surface._drag
    origin = surface._drag["rect"]
    # The snapshot is the nominal group union (verse is its leftmost
    # nominal member at x=689), not the painted union (x=60).
    assert origin.x() == pytest.approx(_nominal(tab)["verse"][0], abs=3)
    _move_to(qapp, surface, start + _design_delta(surface, 30, 20))
    assert surface._drag["live"].x() == pytest.approx(origin.x() + 30, abs=3)
    assert surface._drag["live"].y() == pytest.approx(origin.y() + 20, abs=3)
    _release(qapp, surface, start + _design_delta(surface, 30, 20))
    after = _stored(tab)
    assert after["verse"]["position"]["canvas"]["x"] - \
        before["verse"]["position"]["canvas"]["x"] == pytest.approx(30, abs=2)
    assert after["verse"]["position"]["canvas"]["y"] - \
        before["verse"]["position"]["canvas"]["y"] == pytest.approx(20, abs=2)
    assert after["reference"] == before["reference"]
    assert after["translation"] == before["translation"]


# ─── resize writes nominal deltas, never the painted size ───────────────────

def test_resize_writes_nominal_delta_not_painted_size(qapp, tab):
    surface = _surface(tab)
    before = _stored(tab)
    box = next(b for b in tab._workspace._boxes() if b.id == "verse")
    handle = surface._handle_rects(box)["e"].center()
    _press(qapp, surface, handle)
    _move_to(qapp, surface, handle + _design_delta(surface, 30, 0))
    _release(qapp, surface, handle + _design_delta(surface, 30, 0))
    after = _stored(tab)
    # Centre pin: east edge +30 design px mirrors to width +60.
    assert after["verse"]["width"] - before["verse"]["width"] == \
        pytest.approx(60, abs=3)
    assert after["verse"]["width"] < 1000  # never the 1800 painted width
    assert after["verse"]["height"] == before["verse"]["height"]


# ─── branch drag inside the group (drilled) ─────────────────────────────────

def test_branch_drag_moves_only_that_branch(qapp, tab):
    surface = _surface(tab)
    before = _stored(tab)
    nominal_before = _nominal(tab)
    # Double-click drills into the branch container (existing handling).
    _double_click_at(qapp, surface, _box_center(tab, "reference"))
    start = _box_center(tab, "reference")
    _press(qapp, surface, start)
    _move_to(qapp, surface, start + _design_delta(surface, 20, -10))
    _release(qapp, surface, start + _design_delta(surface, 20, -10))
    after = _stored(tab)
    assert after["verse"] == before["verse"]
    nominal_after = _nominal(tab)
    assert nominal_after["reference"][0] - nominal_before["reference"][0] == \
        pytest.approx(20, abs=3)
    assert nominal_after["reference"][1] - nominal_before["reference"][1] == \
        pytest.approx(-10, abs=3)
    # The tie above the branch follows it; sizes untouched.
    assert nominal_after["translation"][0] - nominal_before["translation"][0] == \
        pytest.approx(20, abs=3)
    assert after["reference"]["width"] == before["reference"]["width"]


# ─── growing content + late painted results mid-drag ────────────────────────

def test_drag_while_content_grows_keeps_tie_gaps(qapp, tab):
    surface = _surface(tab)
    before = _stored(tab)
    nominal_before = _nominal(tab)
    start = _box_center(tab, "verse")
    _press(qapp, surface, start)
    _move_to(qapp, surface, start + _design_delta(surface, 30, 10))
    _release(qapp, surface, start + _design_delta(surface, 30, 10))
    nominal_after = _nominal(tab)
    # Stored tie offsets never moved, so every nominal gap is intact.
    after = _stored(tab)
    assert after["reference"] == before["reference"]
    assert after["translation"] == before["translation"]
    for cid in ("reference", "translation"):
        assert nominal_after[cid][0] - nominal_before[cid][0] == \
            pytest.approx(30, abs=3), cid
        assert nominal_after[cid][1] - nominal_before[cid][1] == \
            pytest.approx(10, abs=3), cid


def test_late_painted_result_mid_drag_does_not_move_the_drag(qapp, tab):
    surface = _surface(tab)
    nominal_before = _nominal(tab)
    start = _box_center(tab, "verse")
    _press(qapp, surface, start)
    _move_to(qapp, surface, start + _design_delta(surface, 60, 30))
    # Content changes under the drag: the renderer repaints with the
    # shortest sample (painted shrinks) while the pointer is held.
    tab._samples.set_current("shortest", emit=True)
    _settle(qapp, 1.5)
    qapp.processEvents()
    # The drag still reads its press-time snapshot: live rect is the
    # nominal origin plus the pointer delta, nothing else.
    drag = surface._drag
    assert drag is not None
    assert drag["live"].x() == pytest.approx(
        nominal_before["verse"][0] + 60, abs=3)
    assert drag["live"].y() == pytest.approx(
        nominal_before["verse"][1] + 30, abs=3)
    _move_to(qapp, surface, start + _design_delta(surface, 90, 45))
    _release(qapp, surface, start + _design_delta(surface, 90, 45))
    nominal_after = _nominal(tab)
    assert nominal_after["verse"][0] - nominal_before["verse"][0] == \
        pytest.approx(90, abs=3)
    assert nominal_after["verse"][1] - nominal_before["verse"][1] == \
        pytest.approx(45, abs=3)
