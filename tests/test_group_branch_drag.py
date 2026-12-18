"""A group drag starts where the group is drawn, even when the group is a
branch of a container trunk.

The group frame on the Stage is the union of the members' painted rects, so a
member that grew makes the frame differ from the stored nominal box. The drag
press captures the painted box, and the preview and the commit must measure
their delta from that same box. They used to use the nominal box, so the
difference was applied once on the first frame: the reported teleport.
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

_QAPP = None
MOVE = 12  # screen px, above the drag threshold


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


def _theme(target=(900, 600)):
    # c is the trunk; a is tied to c; b is tied to a. The group trunk is a.
    return {"schema_version": 2, "kind": "scripture",
            "canvas": {"width": 1920, "height": 1080}, "groups": {},
            "containers": [
                _container("c", _pin(*target), 200, 100, 0),
                _container("a", _tie("c"), 300, 200, 1),
                _container("b", _tie("a", 400, 300), 200, 100, 2),
                _container("d", _pin(1500, 200), 150, 80, 3),
            ]}


def _ride(qapp, painted=True, target=(900, 600)):
    tabmod.ThemePreview = _PreviewStub
    tab = tabmod.ThemeDesignerTab()
    tab.resize(1400, 900)
    tab.show()
    tab.activateWindow()
    qapp.processEvents()
    tab._document.replace(_theme(target), source=object())
    qapp.processEvents()
    workspace = tab._workspace
    if painted:
        # The renderer reported a painted box 10 px up and 10 px left of the
        # nominal one: the group frame follows the painted rects.
        workspace._painted_rects = {
            "a": (target[0] - 10.0, target[1] + 10.0, 280.0, 180.0)}
    workspace._sync_canvas()
    qapp.processEvents()
    # This file measures the raw pointer delta; the snap magnet is a separate
    # feature with its own tests (test_snap_drag.py).
    workspace.canvas.surface.snap.enabled = False
    return tab, workspace, workspace.canvas.surface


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


def _press_drag(surface, start, delta):
    QTest.mousePress(surface, Qt.MouseButton.LeftButton,
                     pos=start.toPoint())
    QTest.mouseMove(surface, (start + QPointF(delta, delta)).toPoint())
    _wait_frames(surface, 1)
    QTest.mouseRelease(surface, Qt.MouseButton.LeftButton,
                       pos=(start + QPointF(delta, delta)).toPoint())
    QApplication.instance().processEvents()


def _edge(tab, index=1):
    edge = tab._document.get(("containers", index, "position", "edge"))
    return edge or {}


def test_group_branch_preview_moves_by_the_pointer_delta(qapp):
    tab, workspace, surface = _ride(qapp)
    try:
        workspace._on_group_selected("a")
        qapp.processEvents()
        start = surface._group_rect("a").center()
        design = MOVE / surface._zoom
        QTest.mousePress(surface, Qt.MouseButton.LeftButton,
                         pos=start.toPoint())
        QTest.mouseMove(surface, (start + QPointF(MOVE, MOVE)).toPoint())
        _wait_frames(surface, 1)
        edge = next(c for c in workspace._theme["containers"]
                    if c["id"] == "a")["position"]["edge"]
        assert edge["x"] == pytest.approx(design, abs=0.5), edge
        assert edge["y"] == pytest.approx(design, abs=0.5), edge
        QTest.mouseRelease(surface, Qt.MouseButton.LeftButton,
                           pos=(start + QPointF(MOVE, MOVE)).toPoint())
    finally:
        tab.close()


def test_group_branch_commit_moves_by_the_pointer_delta(qapp):
    tab, workspace, surface = _ride(qapp)
    try:
        workspace._on_group_selected("a")
        qapp.processEvents()
        start = surface._group_rect("a").center()
        design = MOVE / surface._zoom
        _press_drag(surface, start, MOVE)
        edge = _edge(tab)
        assert edge.get("x") == pytest.approx(design, abs=0.5), edge
        assert edge.get("y") == pytest.approx(design, abs=0.5), edge
    finally:
        tab.close()


def test_group_drag_is_exact_without_painted_rects(qapp):
    tab, workspace, surface = _ride(qapp, painted=False)
    try:
        workspace._on_group_selected("a")
        qapp.processEvents()
        start = surface._group_rect("a").center()
        design = MOVE / surface._zoom
        _press_drag(surface, start, MOVE)
        edge = _edge(tab)
        assert edge.get("x") == pytest.approx(design, abs=0.5), edge
        assert edge.get("y") == pytest.approx(design, abs=0.5), edge
    finally:
        tab.close()


def test_container_drag_stays_exact_with_painted_rects(qapp):
    """The control the operator calls perfect: a plain container drag."""
    tab, workspace, surface = _ride(qapp)
    try:
        box = next(b for b in workspace._boxes() if b.id == "d")
        start = surface._box_rect(box).center()
        design = MOVE / surface._zoom
        _press_drag(surface, start, MOVE)
        canvas = tab._document.get(("containers", 3, "position", "canvas"))
        assert canvas["x"] == pytest.approx(1500 + design, abs=0.5), canvas
        assert canvas["y"] == pytest.approx(200 + design, abs=0.5), canvas
    finally:
        tab.close()


def test_group_stays_under_the_pointer_while_painted_rects_update(qapp):
    """The renderer repaints the moved members after every frame."""
    from ui.widgets.theme_designer import container_geometry as geometry
    tab, workspace, surface = _ride(qapp, target=(900, 300))
    try:
        workspace._on_group_selected("a")
        qapp.processEvents()
        start = surface._group_rect("a").center()
        zoom = surface._zoom
        QTest.mousePress(surface, Qt.MouseButton.LeftButton,
                         pos=start.toPoint())
        for frame in range(1, 6):
            QTest.mouseMove(surface, (start + QPointF(4 * frame,
                                                     4 * frame)).toPoint())
            _wait_frames(surface, 1)
            expected = 4 * frame / zoom
            edge = next(c for c in workspace._theme["containers"]
                        if c["id"] == "a")["position"]["edge"]
            assert edge["x"] == pytest.approx(expected, abs=0.5), (frame,
                                                                  edge)
            assert edge["y"] == pytest.approx(expected, abs=0.5), (frame,
                                                                  edge)
            # What the renderer reports after painting this frame.
            containers = workspace._theme["containers"]
            size = (workspace._theme["canvas"]["width"],
                    workspace._theme["canvas"]["height"])
            scene = geometry.resolve_scene(containers, size)
            workspace._painted_rects = {
                cid: (box["x"], box["y"], box["width"], box["height"])
                for cid, box in scene.items()}
            workspace._sync_canvas()
        QTest.mouseRelease(surface, Qt.MouseButton.LeftButton,
                           pos=(start + QPointF(20, 20)).toPoint())
    finally:
        tab.close()
