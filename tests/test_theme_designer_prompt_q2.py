"""Prompt Q2: canvas end of the tie line stays fixed."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import QPoint, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from ui.widgets.theme_designer import container_geometry as geometry  # noqa: E402
from core import theme_schema as schema  # noqa: E402

CANVAS = (1920.0, 1080.0)
_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["test"])
    return _QAPP


def _container(cid, canvas_point, width=200, height=200):
    return {"id": cid, "label": cid, "visible": True, "layer": 0,
            "width": width, "height": height, "border": "none", "blocks": {},
            "position": {"mode": "edge", "anchor": "top_left",
                         "edge": {"anchor": "top_left", "canvasPoint":
                                  canvas_point, "x": 0, "y": 0, "unit": "px",
                                  "target": schema.POSITION_TARGET_DEFAULT}}}


def _workspace(qapp, containers):
    from ui.widgets.theme_designer.container_workspace import ContainerWorkspace
    from ui.widgets.theme_designer.document import ThemeDocument
    doc = ThemeDocument({"kind": "scripture",
                         "canvas": {"width": 1920, "height": 1080},
                         "containers": containers})
    ws = ContainerWorkspace(); ws.resize(900, 700); ws.bind_document(doc, containers[0]["id"])
    ws.show(); qapp.processEvents(); ws.bind_document(doc, containers[0]["id"]); qapp.processEvents()
    return ws, doc


def _canvas_rope(surf):
    return next(r for r in surf.ropes()
                if r.target == schema.POSITION_TARGET_DEFAULT)


def _screen(p, zoom):
    return (p.x() * zoom, p.y() * zoom)


def _canvas_point_screen(canvas_point, w, h, zoom):
    fx, fy = geometry.fractions(canvas_point)
    return (fx * w * zoom, fy * h * zoom)


def _drag_down_left_side(qapp, surf, steps=60, escape=False):
    box = next(b for b in surf._boxes if b.id == "c")
    # press inside, drag down along the left side
    start = QPoint(int(box.x * surf._zoom) + 5, int(box.y * surf._zoom) + 5)
    QTest.mousePress(surf, Qt.MouseButton.LeftButton, pos=start); qapp.processEvents()
    samples = []
    for i in range(1, steps + 1):
        pos = QPoint(start.x(), start.y() + round(100 * i / steps))
        QTest.mouseMove(surf, pos); QTest.qWait(1); qapp.processEvents()
        r = _canvas_rope(surf)
        start_pt, end_pt, _d = surf._rope_points(r)
        samples.append((_screen(end_pt, 1.0), r.end.x(), r.end.y()))
    QTest.mouseRelease(surf, Qt.MouseButton.LeftButton, pos=QPoint(start.x(), start.y() + 100))
    qapp.processEvents()
    return samples


def _assert_end_fixed(samples, expected):
    assert samples
    for scr, ex, ey in samples:
        assert scr[0] == pytest.approx(expected[0], abs=0.5), scr
        assert scr[1] == pytest.approx(expected[1], abs=0.5), scr


@pytest.mark.parametrize("canvas_point", ["top_left", "bottom_right", "center"])
def test_canvas_end_fixed_during_drag(qapp, canvas_point):
    ws, doc = _workspace(qapp, [_container("c", canvas_point)])
    surf = ws.canvas.surface
    zoom = surf._zoom
    w, h = surf._canvas_w, surf._canvas_h
    samples = _drag_down_left_side(qapp, surf, steps=60)
    expected = _canvas_point_screen(canvas_point, w, h, zoom)
    _assert_end_fixed(samples, expected)
    ws.close()


def test_canvas_end_fixed_on_zoom_change(qapp):
    ws, doc = _workspace(qapp, [_container("c", "top_left")])
    surf = ws.canvas.surface
    w, h = surf._canvas_w, surf._canvas_h
    base = _canvas_rope(surf)
    # zoom in and out; canvas end scales with canvas point, stays on it
    for z in (0.5, 1.0, 0.3, 1.5):
        surf.set_zoom(z); qapp.processEvents()
        r = _canvas_rope(surf)
        sx, sy = _screen(r.end, z)
        ex, ey = _canvas_point_screen("top_left", w, h, z)
        assert sx == pytest.approx(ex, abs=0.5) and sy == pytest.approx(ey, abs=0.5)
        assert (r.end.x(), r.end.y()) == (0.0, 0.0)
    ws.close()


def test_canvas_end_fixed_on_canvas_resize(qapp):
    ws, doc = _workspace(qapp, [_container("c", "bottom_right")])
    surf = ws.canvas.surface
    surf.set_canvas_size(1280, 720); qapp.processEvents()
    r = _canvas_rope(surf)
    assert (r.end.x(), r.end.y()) == (1280.0, 720.0)
    ws.close()


def test_container_target_end_follows_target(qapp):
    a = _container("a", "top_left")
    b = {"id": "b", "label": "b", "visible": True, "layer": 1, "width": 200,
         "height": 200, "border": "none", "blocks": {},
         "position": {"mode": "canvas", "anchor": "top_left",
                      "canvas": {"x": 500, "y": 500}}}
    # retarget a to container b
    a["position"]["edge"]["target"] = "b"
    a["position"]["edge"]["targetPoint"] = "top_left"
    ws, doc = _workspace(qapp, [a, b])
    surf = ws.canvas.surface
    rope = next(r for r in surf.ropes() if r.target == "b")
    assert (rope.end.x(), rope.end.y()) == (500.0, 500.0)
    ws.close()
