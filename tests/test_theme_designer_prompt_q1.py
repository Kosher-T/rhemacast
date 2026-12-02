"""Prompt Q1: resize keeps the pinned point. Real Qt mouse + pure function."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import QPoint, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from ui.widgets.theme_designer import container_geometry as geometry  # noqa: E402

CANVAS = (1920.0, 1080.0)
POINTS = list(geometry.FRACTIONS)
HANDLES = ["nw", "n", "ne", "e", "se", "s", "sw", "w"]
_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["test"])
    return _QAPP


def _pinned(point):
    fx, fy = geometry.fractions(point)
    return fx, fy


def _pin(rect, fx, fy):
    return (rect["x"] + fx * rect["width"], rect["y"] + fy * rect["height"])


# ─── pure function: 9 pins x 8 handles ──────────────────────────────────────

def test_resize_with_pin_all_9_pins_8_handles():
    origin = {"x": 100.0, "y": 100.0, "width": 200.0, "height": 200.0}
    d = 40.0  # outward movement of the dragged side
    for point in POINTS:
        fx, fy = _pinned(point)
        pin_before = _pin(origin, fx, fy)
        for handle in HANDLES:
            # cursor movement producing outward +d on the dragged side(s)
            mx = -d if "w" in handle else (d if "e" in handle else 0.0)
            my = -d if "n" in handle else (d if "s" in handle else 0.0)
            new_rect, off_dx, off_dy = geometry.resize_with_pin(
                origin, fx, fy, handle, mx, my, min_width=1.0, min_height=1.0)
            pin_after = _pin(new_rect, fx, fy)
            horiz = ("w" in handle) or ("e" in handle)
            vert = ("n" in handle) or ("s" in handle)
            s_x = 0 if "w" in handle else (1 if "e" in handle else None)
            s_y = 0 if "n" in handle else (1 if "s" in handle else None)

            def check_axis(p, length, f, s, np_, nl, pinb, pina, active):
                tag = (point, handle, f, s, nl, length)
                if not active:
                    assert nl == pytest.approx(length, abs=0.01), tag
                    assert pina == pytest.approx(pinb, abs=0.01), tag
                    assert np_ == pytest.approx(p, abs=0.01), tag
                    return
                if f == 0.5:
                    assert nl == pytest.approx(length + 2 * d, abs=0.01), tag
                    assert pina == pytest.approx(pinb, abs=0.01), tag
                elif f == s:
                    assert nl == pytest.approx(length + d, abs=0.01), tag
                    pin_move = -d if s == 0 else d
                    assert pina == pytest.approx(pinb + pin_move, abs=0.01), tag
                else:
                    assert nl == pytest.approx(length + d, abs=0.01), tag
                    assert pina == pytest.approx(pinb, abs=0.01), tag

            check_axis(origin["x"], origin["width"], fx, s_x, new_rect["x"],
                       new_rect["width"], pin_before[0], pin_after[0], horiz)
            check_axis(origin["y"], origin["height"], fy, s_y, new_rect["y"],
                       new_rect["height"], pin_before[1], pin_after[1], vert)
            assert off_dx == pytest.approx(pin_after[0] - pin_before[0], abs=0.01)
            assert off_dy == pytest.approx(pin_after[1] - pin_before[1], abs=0.01)


def test_resize_with_pin_min_size_clamp():
    origin = {"x": 100.0, "y": 100.0, "width": 200.0, "height": 200.0}
    # shrink right past minimum; pinned left stays
    rect, _dx, _dy = geometry.resize_with_pin(
        origin, 0.0, 0.0, "e", -10000.0, 0.0, min_width=12.0, min_height=12.0)
    assert rect["width"] == pytest.approx(12.0, abs=0.01)
    assert rect["x"] == pytest.approx(100.0, abs=0.01)


# ─── real mouse ─────────────────────────────────────────────────────────────

def _container(cid, position, width=300, height=200):
    return {"id": cid, "label": cid, "visible": True, "layer": 0,
            "width": width, "height": height, "border": "none", "blocks": {},
            "position": position}


def _workspace(qapp, containers):
    from ui.widgets.theme_designer.container_workspace import ContainerWorkspace
    from ui.widgets.theme_designer.document import ThemeDocument
    theme = {"kind": "scripture", "canvas": {"width": 1920, "height": 1080},
             "containers": containers}
    doc = ThemeDocument(theme)
    ws = ContainerWorkspace()
    ws.resize(900, 700)
    ws.bind_document(doc, containers[0]["id"])
    ws.show()
    qapp.processEvents()
    return ws, doc


def _scene(doc):
    return geometry.resolve_scene(doc.containers(), CANVAS, styles=doc.groups())


def _rect(doc, cid):
    r = _scene(doc)[cid]
    return {"x": r["x"], "y": r["y"], "width": r["width"], "height": r["height"]}


def _handle_pos(surf, cid, name):
    box = next(b for b in surf._boxes if b.id == cid)
    return surf._handle_rects(box)[name].center().toPoint()


def _drag_handle(qapp, surf, cid, handle, total_dx, total_dy, steps=60,
                 sample=None, escape=False):
    start = _handle_pos(surf, cid, handle)
    QTest.mousePress(surf, Qt.MouseButton.LeftButton, pos=start)
    qapp.processEvents()
    for i in range(1, steps + 1):
        pos = QPoint(start.x() + round(total_dx * i / steps),
                     start.y() + round(total_dy * i / steps))
        QTest.mouseMove(surf, pos)
        QTest.qWait(1)
        qapp.processEvents()
        if sample is not None:
            sample(i)
    if escape:
        QTest.keyClick(surf, Qt.Key.Key_Escape)
        qapp.processEvents()
        # release anyway after escape
        QTest.mouseRelease(surf, Qt.MouseButton.LeftButton,
                           pos=QPoint(start.x() + total_dx, start.y() + total_dy))
        qapp.processEvents()
    else:
        QTest.mouseRelease(surf, Qt.MouseButton.LeftButton,
                           pos=QPoint(start.x() + total_dx, start.y() + total_dy))
        qapp.processEvents()
    return start


def _center_pinned(cid="c"):
    return _container(cid, {"mode": "canvas", "anchor": "center",
                            "canvas": {"aligned": "center", "anchor": "center",
                                       "x": 0, "y": 0, "offsets": True}},
                      200, 200)


def test_align_centre_every_side_centre_stays_on_canvas_centre(qapp):
    for handle in ("nw", "n", "ne", "e", "se", "s", "sw", "w"):
        ws, doc = _workspace(qapp, [_center_pinned()])
        surf = ws.canvas.surface
        ws.bind_document(doc, "c")
        qapp.processEvents()
        cx = CANVAS[0] / 2.0
        cy = CANVAS[1] / 2.0
        dx, dy = 30, 30
        if handle in ("nw", "w", "sw"):
            dx = -dx
        if handle in ("n", "nw", "ne"):
            dy = -dy
        if handle in ("n", "s"):
            dx = 0
        if handle in ("w", "e"):
            dy = 0
        samples = []

        def sample(_i, samples=samples, doc=doc):
            r = _rect(doc, "c")
            samples.append((r["x"] + r["width"] / 2.0, r["y"] + r["height"] / 2.0))

        _drag_handle(qapp, surf, "c", handle, dx, dy, steps=60, sample=sample)
        assert samples, handle
        for px, py in samples:
            assert px == pytest.approx(cx, abs=0.5), (handle, px)
            assert py == pytest.approx(cy, abs=0.5), (handle, py)
        final = _rect(doc, "c")
        assert final["width"] != pytest.approx(200.0, abs=0.5) or             final["height"] != pytest.approx(200.0, abs=0.5), handle
        ws.close()


def test_top_left_pin_right_bottom_drags_keep_xy(qapp):
    base = {"mode": "canvas", "anchor": "top_left",
            "canvas": {"aligned": "top_left", "anchor": "top_left", "x": 200,
                       "y": 20, "offsets": True}}
    for handle in ("e", "s", "se"):
        ws, doc = _workspace(qapp, [_container("c", base, 200, 200)])
        surf = ws.canvas.surface
        ws.bind_document(doc, "c")
        qapp.processEvents()
        before = _rect(doc, "c")
        dx = dy = 25
        if handle == "e":
            dy = 0
        if handle == "s":
            dx = 0
        _drag_handle(qapp, surf, "c", handle, dx, dy, steps=60)
        after = _rect(doc, "c")
        assert after["x"] == pytest.approx(200.0, abs=0.5), handle
        assert after["y"] == pytest.approx(20.0, abs=0.5), handle
        assert after["x"] == pytest.approx(before["x"], abs=0.5)
        assert after["y"] == pytest.approx(before["y"], abs=0.5)
        ws.close()
    # dragging left or top changes X or Y
    for handle in ("w", "n"):
        ws, doc = _workspace(qapp, [_container("c", base, 200, 200)])
        surf = ws.canvas.surface
        ws.bind_document(doc, "c")
        qapp.processEvents()
        dx = -25 if handle == "w" else 0
        dy = -25 if handle == "n" else 0
        _drag_handle(qapp, surf, "c", handle, dx, dy, steps=60)
        after = _rect(doc, "c")
        moved = after["x"] != pytest.approx(200.0, abs=0.5) or \
            after["y"] != pytest.approx(20.0, abs=0.5)
        assert moved, handle
        ws.close()


def test_undo_counts_click_and_escape(qapp):
    ws, doc = _workspace(qapp, [_container("c", {"mode": "canvas",
                                                 "canvas": {"x": 200, "y": 20}},
                                           200, 200)])
    surf = ws.canvas.surface
    ws.bind_document(doc, "c")
    qapp.processEvents()
    rev = doc.revision
    # click without movement on a handle
    start = _handle_pos(surf, "c", "e")
    QTest.mousePress(surf, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseRelease(surf, Qt.MouseButton.LeftButton, pos=start)
    qapp.processEvents()
    assert doc.revision == rev
    # Escape during a drag
    rev = doc.revision
    QTest.mousePress(surf, Qt.MouseButton.LeftButton, pos=start)
    for i in range(1, 10):
        QTest.mouseMove(surf, QPoint(start.x() + i * 3, start.y()))
        qapp.processEvents()
    QTest.keyClick(surf, Qt.Key.Key_Escape)
    QTest.mouseRelease(surf, Qt.MouseButton.LeftButton, pos=QPoint(start.x() + 30, start.y()))
    qapp.processEvents()
    assert doc.revision == rev
    # one real drag = one undo
    rev = doc.revision
    _drag_handle(qapp, surf, "c", "e", 30, 0, steps=60)
    assert doc.revision == rev + 1
    ws.close()
