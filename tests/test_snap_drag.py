"""Drags snap with real mouse events: to containers, groups and the canvas.

Drives the Stage with QTest mouse and key events. Snap options are set in
memory here (the Snap bar itself is covered by test_snap_settings.py), so each
test enables exactly the lines it means to prove. The Stage is zoomed to 0.5
because the offscreen window is tiny and a 3 px drag threshold would otherwise
swallow the small design deltas.
"""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import QPointF, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
from PyQt6 import QtWebEngineWidgets  # noqa: F401,E402

import ui.tabs.theme_designer_tab as tabmod  # noqa: E402
from tests.test_highlight_alignment import _PreviewStub  # noqa: E402
from ui.widgets.theme_designer import snapping  # noqa: E402

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["test"])
    return _QAPP


def _pin(x, y):
    return {"mode": "canvas",
            "canvas": {"aligned": None, "anchor": "top_left",
                       "x": x, "y": y}}


def _tie(target, x=0, y=0):
    return {"mode": "edge",
            "edge": {"anchor": "top_left", "target": target,
                     "targetPoint": "top_left", "x": x, "y": y,
                     "unit": "px"}}


def _container(cid, position, width, height, layer):
    return {"id": cid, "label": cid, "type": "verse", "visible": True,
            "layer": layer, "width": width, "height": height,
            "position": position,
            "blocks": {"text": {"size": 40, "color": "#ffffff"}}}


def _pair_theme():
    # Two containers only: c is the reference, d is dragged. No other line can
    # capture a snap, so each assertion is about the option it enables.
    return {"schema_version": 2, "kind": "scripture",
            "canvas": {"width": 1920, "height": 1080}, "groups": {},
            "containers": [
                _container("c", _pin(900, 600), 200, 100, 0),
                _container("d", _pin(950, 200), 150, 80, 1),
            ]}


def _group_theme():
    # a is a group trunk; b is its member; d is a loose container.
    return {"schema_version": 2, "kind": "scripture",
            "canvas": {"width": 1920, "height": 1080}, "groups": {},
            "containers": [
                _container("a", _pin(600, 400), 300, 200, 0),
                _container("b", _tie("a", 400, 300), 200, 100, 1),
                _container("d", _pin(950, 200), 150, 80, 2),
            ]}


class Ride:
    def __init__(self, app, theme=None):
        tabmod.ThemePreview = _PreviewStub
        self.app = app
        self.tab = tabmod.ThemeDesignerTab()
        self.tab.resize(1400, 900)
        self.tab.show()
        self.tab.activateWindow()
        app.processEvents()
        self.tab._document.replace(theme or _pair_theme(), source=object())
        app.processEvents()
        self.workspace = self.tab._workspace
        self.panel = self.tab._properties_panel
        self.surface = self.workspace.canvas.surface
        self.workspace.canvas.set_zoom(0.5)
        self.surface.snap.enabled = True
        self.surface.snap.threshold = 8.0

    def only(self, target, *lines):
        self.surface.snap.options = {
            name: (set(lines) if name == target else set())
            for name in snapping.SNAP_TARGETS}

    def box(self, cid):
        return next(b for b in self.surface._boxes if b.id == cid)

    def group_rect(self, trunk):
        return self.workspace._group_scene()[trunk]["rect"]

    def stored(self, index):
        canvas = self.tab._document.get(
            ("containers", index, "position", "canvas")) or {}
        return float(canvas.get("x", 0.0)), float(canvas.get("y", 0.0))

    def close(self):
        self.tab.close()
        self.app.processEvents()


def _wait_frames(surface, count=1, timeout=500):
    """Condition wait: `count` frame flushes, not a fixed sleep."""
    flushes = 0
    waited = 0
    while flushes < count and waited < timeout:
        QTest.qWait(10)
        waited += 10
        if surface._pending_pos is None:
            flushes += 1
    assert flushes >= count, (flushes, waited)


def _press(surface, point):
    QTest.mousePress(surface, Qt.MouseButton.LeftButton, pos=point.toPoint())


def _move(surface, point):
    QTest.mouseMove(surface, point.toPoint())
    _wait_frames(surface, 1)


def _release(surface, point):
    QTest.mouseRelease(surface, Qt.MouseButton.LeftButton, pos=point.toPoint())
    QApplication.instance().processEvents()


def _ride(qapp, theme=None):
    return Ride(qapp, theme)


def test_a_drag_near_a_container_edge_lands_exactly_on_it(qapp):
    ride = _ride(qapp)
    try:
        ride.only("containers", "left")
        d = ride.box("d")
        c = ride.box("c")
        start = ride.surface._box_rect(d).center()
        _press(ride.surface, start)
        _move(ride.surface, start + QPointF(-round((d.x - c.x - 10)
                                                  * ride.surface._zoom), 0))
        _release(ride.surface, start + QPointF(-round((d.x - c.x - 10)
                                                     * ride.surface._zoom), 0))
        x, y = ride.stored(1)
        assert x == pytest.approx(c.x, abs=0.51), (x, c.x)
        assert y == pytest.approx(200.0, abs=0.51)
        assert ride.box("c").x == pytest.approx(c.x, abs=0.01)
    finally:
        ride.close()


def test_a_drag_far_from_every_line_does_not_snap(qapp):
    ride = _ride(qapp)
    try:
        ride.only("containers", "left")
        d = ride.box("d")
        c = ride.box("c")
        start = ride.surface._box_rect(d).center()
        delta = QPointF(-round((d.x - c.x - 40) * ride.surface._zoom), 0)
        _press(ride.surface, start)
        _move(ride.surface, start + delta)
        _release(ride.surface, start + delta)
        x, _y = ride.stored(1)
        assert x == pytest.approx(c.x + 40, abs=1.0), (x, c.x)
    finally:
        ride.close()


def test_alt_mid_drag_releases_the_snap(qapp):
    ride = _ride(qapp)
    try:
        ride.only("containers", "left")
        d = ride.box("d")
        c = ride.box("c")
        start = ride.surface._box_rect(d).center()
        delta = QPointF(-round((d.x - c.x - 10) * ride.surface._zoom), 0)
        _press(ride.surface, start)
        _move(ride.surface, start + delta)
        assert ride.surface._drag["live"].x() == pytest.approx(c.x, abs=0.51)
        QTest.keyPress(ride.surface, Qt.Key.Key_Alt)
        qapp.processEvents()
        assert ride.surface._drag["live"].x() == pytest.approx(
            c.x + 10, abs=1.5)
        _release(ride.surface, start + delta)
        x, _y = ride.stored(1)
        assert x == pytest.approx(c.x + 10, abs=1.5), (x, c.x)
    finally:
        ride.close()


def test_the_number_boxes_show_the_snapped_position(qapp):
    from tests.test_group_ties import _click_page
    ride = _ride(qapp)
    try:
        ride.only("containers", "left")
        d = ride.box("d")
        c = ride.box("c")
        start = ride.surface._box_rect(d).center()
        delta = QPointF(-round((d.x - c.x - 10) * ride.surface._zoom), 0)
        _press(ride.surface, start)
        _move(ride.surface, start + delta)
        _release(ride.surface, start + delta)
        _click_page(qapp, ride.panel, "container")
        assert ride.panel._position["x"].value() == pytest.approx(
            c.x, abs=0.51)
        assert ride.panel._position["y"].value() == pytest.approx(
            200.0, abs=0.51)
    finally:
        ride.close()


def test_a_canvas_center_snap_uses_the_drawn_rect(qapp):
    ride = _ride(qapp)
    try:
        ride.only("canvas", "horizontal_center")
        d = ride.box("d")
        start = ride.surface._box_rect(d).center()
        delta = QPointF(-round(((d.x + d.width / 2) - 960 - 8)
                               * ride.surface._zoom), 0)
        _press(ride.surface, start)
        _move(ride.surface, start + delta)
        _release(ride.surface, start + delta)
        x, _y = ride.stored(1)
        assert x + d.width / 2 == pytest.approx(960.0, abs=0.51), x
    finally:
        ride.close()


def test_a_container_snaps_to_its_own_group_boundary(qapp):
    ride = _ride(qapp, _group_theme())
    try:
        ride.only("groups", "left")
        d = ride.box("d")
        group = ride.group_rect("a")
        start = ride.surface._box_rect(d).center()
        delta = QPointF(-round((d.x - group["x"] - 10) * ride.surface._zoom), 0)
        _press(ride.surface, start)
        _move(ride.surface, start + delta)
        _release(ride.surface, start + delta)
        x, _y = ride.stored(2)
        assert x == pytest.approx(group["x"], abs=0.51), (x, group["x"])
    finally:
        ride.close()


def test_a_group_drag_ignores_its_own_members_and_boundary(qapp):
    ride = _ride(qapp, _group_theme())
    try:
        ride.workspace._on_group_selected("a")
        qapp.processEvents()
        ride.only("groups", "left")
        trunk = ride.box("a")
        zoom = ride.surface._zoom
        start = ride.surface._group_rect("a").center()
        delta = QPointF(round(30 * zoom), 0)
        _press(ride.surface, start)
        _move(ride.surface, start + delta)
        _release(ride.surface, start + delta)
        stored = ride.tab._document.get(
            ("containers", 0, "position", "canvas")) or {}
        assert float(stored.get("x", 0)) == pytest.approx(
            trunk.x + 30, abs=1.0 / zoom + 0.5)
    finally:
        ride.close()


def test_the_snap_holds_until_the_pointer_leaves_the_threshold(qapp):
    ride = _ride(qapp)
    try:
        ride.only("containers", "left")
        d = ride.box("d")
        c = ride.box("c")
        zoom = ride.surface._zoom
        threshold = ride.surface.snap.threshold / zoom
        start = ride.surface._box_rect(d).center()
        first = -round((d.x - c.x - threshold / 2) * zoom)
        second = first + round(threshold * 0.4 * zoom)
        third = second + round(threshold * 0.8 * zoom)
        _press(ride.surface, start)
        _move(ride.surface, start + QPointF(first, 0))
        assert ride.surface._drag["live"].x() == pytest.approx(
            c.x, abs=0.51)
        _move(ride.surface, start + QPointF(second, 0))
        assert ride.surface._drag["live"].x() == pytest.approx(
            c.x, abs=0.51)
        _move(ride.surface, start + QPointF(third, 0))
        assert ride.surface._drag["live"].x() > c.x + 1
        _release(ride.surface, start + QPointF(third, 0))
    finally:
        ride.close()


def _guide_pixels(surface):
    """Pixels painted in the snap-guide colour (overlay render, no file)."""
    from ui.widgets.theme_designer.stage_view import _SNAP_GUIDE
    image = surface.grab().toImage()
    red, green, blue, _alpha = _SNAP_GUIDE
    count = 0
    for y in range(image.height()):
        for x in range(image.width()):
            color = image.pixelColor(x, y)
            if abs(color.red() - red) <= 6 and abs(color.green() - green) <= 6 \
                    and abs(color.blue() - blue) <= 6 and color.alpha() > 100:
                count += 1
    return count


def test_a_guide_is_painted_only_while_the_snap_holds(qapp):
    ride = _ride(qapp)
    try:
        ride.only("containers", "left")
        d = ride.box("d")
        c = ride.box("c")
        start = ride.surface._box_rect(d).center()
        delta = QPointF(-round((d.x - c.x - 10) * ride.surface._zoom), 0)
        assert _guide_pixels(ride.surface) == 0
        _press(ride.surface, start)
        _move(ride.surface, start + delta)
        assert ride.surface._drag["snap_matches"]
        assert _guide_pixels(ride.surface) > 0
        # Alt releases the snap: the guide goes with it, before release.
        QTest.keyPress(ride.surface, Qt.Key.Key_Alt)
        qapp.processEvents()
        assert ride.surface._drag["snap_matches"] == ()
        assert _guide_pixels(ride.surface) == 0
        QTest.keyRelease(ride.surface, Qt.Key.Key_Alt)
        qapp.processEvents()
        assert ride.surface._drag["snap_matches"]
        assert _guide_pixels(ride.surface) > 0
        _release(ride.surface, start + delta)
        assert _guide_pixels(ride.surface) == 0
    finally:
        ride.close()


def _select(surface, box):
    QTest.mouseClick(surface, Qt.MouseButton.LeftButton,
                     pos=surface._box_rect(box).center().toPoint())
    QApplication.instance().processEvents()


def test_a_boundary_handle_snaps_only_its_moving_edge(qapp):
    ride = _ride(qapp)
    try:
        ride.only("containers", "left")
        d = ride.box("d")
        c = ride.box("c")
        _select(ride.surface, d)
        handle = ride.surface._handle_rects(d)["w"].center()
        zoom = ride.surface._zoom
        delta = QPointF(-round(((d.x - c.x) - 10) * zoom), 0)
        _press(ride.surface, handle)
        _move(ride.surface, handle + delta)
        _release(ride.surface, handle + delta)
        canvas = ride.tab._document.get(
            ("containers", 1, "position", "canvas")) or {}
        x = float(canvas.get("x", 0.0))
        width = float(ride.tab._document.get(
            ("containers", 1, "width")) or 0.0)
        assert x == pytest.approx(c.x, abs=0.51), (x, c.x)
        # The opposite edge stayed and the nominal width followed the handle.
        assert x + width == pytest.approx(d.x + d.width, abs=0.51)
        assert width == pytest.approx(d.width + (d.x - c.x), abs=0.51)
    finally:
        ride.close()


def test_alt_mid_resize_releases_the_edge_snap(qapp):
    ride = _ride(qapp)
    try:
        ride.only("containers", "horizontal_center")
        d = ride.box("d")
        c = ride.box("c")
        _select(ride.surface, d)
        handle = ride.surface._handle_rects(d)["e"].center()
        zoom = ride.surface._zoom
        delta = QPointF(-round(((d.x + d.width - c.x - c.width / 2) - 10)
                               * zoom), 0)
        _press(ride.surface, handle)
        _move(ride.surface, handle + delta)
        assert ride.surface._drag["live"].right() == pytest.approx(
            c.x + c.width / 2, abs=0.51)
        QTest.keyPress(ride.surface, Qt.Key.Key_Alt)
        qapp.processEvents()
        assert ride.surface._drag["live"].right() == pytest.approx(
            c.x + c.width / 2 + 10, abs=1.5)
        _release(ride.surface, handle + delta)
        canvas = ride.tab._document.get(
            ("containers", 1, "position", "canvas")) or {}
        width = float(ride.tab._document.get(
            ("containers", 1, "width")) or 0.0)
        assert float(canvas.get("x", 0.0)) == pytest.approx(d.x, abs=0.51)
        assert float(canvas.get("x", 0.0)) + width == pytest.approx(
            c.x + c.width / 2 + 10, abs=1.5)
    finally:
        ride.close()


def test_a_snapped_drag_is_one_undo_step(qapp):
    ride = _ride(qapp)
    try:
        ride.only("containers", "left")
        d = ride.box("d")
        c = ride.box("c")
        start = ride.surface._box_rect(d).center()
        delta = QPointF(-round((d.x - c.x - 10) * ride.surface._zoom), 0)
        entries = len(ride.tab._document._undo)
        _press(ride.surface, start)
        _move(ride.surface, start + delta)
        _release(ride.surface, start + delta)
        assert len(ride.tab._document._undo) == entries + 1
        assert ride.stored(1)[0] == pytest.approx(c.x, abs=0.51)
        QTest.keyClick(ride.surface, Qt.Key.Key_Z,
                       Qt.KeyboardModifier.ControlModifier)
        qapp.processEvents()
        assert ride.stored(1)[0] == pytest.approx(d.x, abs=0.51)
        QTest.keyClick(ride.surface, Qt.Key.Key_Z,
                       Qt.KeyboardModifier.ControlModifier
                       | Qt.KeyboardModifier.ShiftModifier)
        qapp.processEvents()
        assert ride.stored(1)[0] == pytest.approx(c.x, abs=0.51)
    finally:
        ride.close()
