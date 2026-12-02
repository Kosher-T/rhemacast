"""Prompt P: marker follows text, X+Y ties, two-axis drag."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from ui.widgets.theme_designer import container_geometry as geometry  # noqa: E402

CANVAS = (1920.0, 1080.0)
POINTS = list(geometry.FRACTIONS)
_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["test"])
    return _QAPP


def _tied(anchor="top", target_point="bottom", x=0, y=0, target="a"):
    return {"mode": "edge",
            "edge": {"anchor": anchor, "targetPoint": target_point,
                     "x": x, "y": y, "unit": "px", "target": target}}


def _container(cid, position, width=300, height=200):
    return {"id": cid, "label": cid, "visible": True, "layer": 0,
            "width": width, "height": height, "border": "none",
            "blocks": {}, "position": position}


def _scene(containers):
    return geometry.resolve_scene(containers, CANVAS, styles={})


# ─── task 2: X and Y, pin = target + (X, Y), screen direction ───────────────

def test_pin_is_target_point_plus_xy_screen_direction():
    a = _container("a", {"mode": "canvas",
                         "canvas": {"aligned": "top_left",
                                    "anchor": "top_left", "x": 100, "y": 100,
                                    "offsets": True}}, 300, 200)
    b = _container("b", _tied("top_left", "top_left", 50, 70), 100, 50)
    scene = _scene([a, b])
    # target (100,100); my point top-left; +X right, +Y down.
    assert (scene["b"]["x"], scene["b"]["y"]) == pytest.approx(
        (150.0, 170.0), abs=0.01)


def test_all_81_my_point_target_point_combinations_resolve():
    a = _container("a", {"mode": "canvas",
                         "canvas": {"aligned": "top_left",
                                    "anchor": "top_left", "x": 500, "y": 400,
                                    "offsets": True}}, 300, 200)
    tx, ty = 500.0, 400.0
    tw, th = 300.0, 200.0
    width, height = 100.0, 50.0
    for anchor in POINTS:
        for target_point in POINTS:
            b = _container("b", _tied(anchor, target_point, 13, -7), width,
                           height)
            scene = _scene([a, b])
            ax, ay = geometry.fractions(anchor)
            fx, fy = geometry.fractions(target_point)
            want_x = (tx + fx * tw) - ax * width + 13
            want_y = (ty + fy * th) - ay * height - 7
            got = scene["b"]
            assert (got["x"], got["y"]) == pytest.approx(
                (want_x, want_y), abs=0.01), (anchor, target_point)


def test_old_direction_d_maps_to_xy_with_identical_rects():
    a = _container("a", {"mode": "canvas",
                         "canvas": {"aligned": "top_left",
                                    "anchor": "top_left", "x": 0, "y": 0,
                                    "offsets": True}}, 300, 200)
    # old shape: Direction X + d=n -> X=n, Y=0
    old_x = _container("b", {"mode": "edge",
                             "edge": {"anchor": "top", "targetPoint": "bottom",
                                      "axis": "x", "d": 51, "unit": "px",
                                      "target": "a", "edge": "left"}},
                       200, 100)
    # old shape: Direction Y + d=n -> X=0, Y=n
    old_y = _container("b", {"mode": "edge",
                             "edge": {"anchor": "top", "targetPoint": "bottom",
                                      "axis": "y", "d": 51, "unit": "px",
                                      "target": "a", "edge": "left"}},
                       200, 100)
    new_x = _container("b", _tied("top", "bottom", 51, 0), 200, 100)
    new_y = _container("b", _tied("top", "bottom", 0, 51), 200, 100)
    sx = _scene([a, old_x])["b"]
    sy = _scene([a, old_y])["b"]
    nx = _scene([a, new_x])["b"]
    ny = _scene([a, new_y])["b"]
    assert (sx["x"], sx["y"]) == pytest.approx((nx["x"], nx["y"]), abs=0.01)
    assert (sy["x"], sy["y"]) == pytest.approx((ny["x"], ny["y"]), abs=0.01)


def test_tie_offsets_mapping():
    target = {"x": 0, "y": 0, "width": 100, "height": 100}
    assert geometry.tie_offsets({"d": 51, "axis": "x"}, target) == (51.0, 0.0)
    assert geometry.tie_offsets({"d": 51, "axis": "y"}, target) == (0.0, 51.0)
    assert geometry.tie_offsets({"x": 51, "y": 0}, target) == (51.0, 0.0)
    assert geometry.tie_offsets({"x": 0, "y": 51}, target) == (0.0, 51.0)
    assert geometry.tie_offsets({"x": 10, "y": 20}, target) == (10.0, 20.0)


def test_no_d_box_and_no_direction_toggle(qapp):
    from ui.widgets.theme_designer import ThemePropertyEditor
    editor = ThemePropertyEditor()
    editor.load_theme(
        {"kind": "scripture", "canvas": {"width": 1920, "height": 1080},
         "containers": [_container("a", {"mode": "canvas",
                                         "canvas": {"x": 0, "y": 0}}, 300, 200),
                        _container("b", _tied("top", "bottom", 0, 4), 200,
                                   100)]}, "b")
    editor._pages.set_value("container")
    editor._on_page("container")
    editor.set_selected_container("b")
    qapp.processEvents()
    ui = editor._position
    rows = ui["rows"]
    # Both X and Y are visible together for a tie; no d; no Direction.
    assert rows["x"].isVisibleTo(editor) and rows["y"].isVisibleTo(editor)
    assert not rows["distance"].isVisibleTo(editor)
    assert not rows["direction"].isVisibleTo(editor)
    assert not ui["distance"].isVisibleTo(editor)
    assert not ui["axis"].isVisibleTo(editor)
    labels = {str(r.label()).lower() for r in editor._page_rows}
    assert "d" not in labels and "distance" not in labels
    assert "direction" not in labels
    editor.close()


# ─── task 1 + 3: marker == text; diagonal drag; one undo ────────────────────

def _workspace(qapp, containers):
    from ui.widgets.theme_designer.container_workspace import ContainerWorkspace
    from ui.widgets.theme_designer.document import ThemeDocument
    theme = {"kind": "scripture", "canvas": {"width": 1920, "height": 1080},
             "containers": containers}
    doc = ThemeDocument(theme)
    ws = ContainerWorkspace()
    ws.resize(900, 700)
    ws.bind_document(doc, "b")
    ws.show()
    qapp.processEvents()
    return ws, doc


def _marker_rect(ws, cid):
    surf = ws.canvas.surface
    box = next(b for b in surf._boxes if b.id == cid)
    r = surf._box_rect(box)
    return {"x": r.x() / surf._zoom, "y": r.y() / surf._zoom,
            "width": r.width() / surf._zoom, "height": r.height() / surf._zoom}


def test_marker_rect_equals_resolved_text_rect(qapp):
    a = _container("a", {"mode": "canvas",
                         "canvas": {"aligned": "top_left",
                                    "anchor": "top_left", "x": 200, "y": 200,
                                    "offsets": True}}, 300, 200)
    b = _container("b", _tied("top", "bottom", 0, 4), 200, 100)
    ws, doc = _workspace(qapp, [a, b])
    # Move the trunk; the tied branch marker must follow in the same frame.
    doc.set_container_rect("a", {"x": 400.0, "y": 300.0, "width": 300.0,
                                 "height": 200.0})
    qapp.processEvents()
    size = (1920.0, 1080.0)
    scene = geometry.resolve_scene(doc.containers(), size, styles=doc.groups())
    for cid in ("a", "b"):
        marker = _marker_rect(ws, cid)
        truth = scene[cid]
        for key in ("x", "y", "width", "height"):
            assert abs(marker[key] - truth[key]) <= 0.5, (cid, key, marker,
                                                          truth)
    ws.close()


def test_diagonal_drag_moves_x_and_y_one_undo(qapp):
    from PyQt6.QtCore import QPoint, Qt
    from PyQt6.QtTest import QTest
    a = _container("a", {"mode": "canvas",
                         "canvas": {"aligned": "top_left",
                                    "anchor": "top_left", "x": 0, "y": 0,
                                    "offsets": True}}, 300, 200)
    b = _container("b", _tied("top_left", "top_left", 0, 0, "a"), 100, 100)
    ws, doc = _workspace(qapp, [a, b])
    surf = ws.canvas.surface
    box = next(item for item in surf._boxes if item.id == "b")
    start = surf._box_rect(box).center().toPoint()
    QTest.mouseClick(surf, Qt.MouseButton.LeftButton, pos=start)
    qapp.processEvents()
    rev = doc.revision
    before = geometry.resolve_scene(doc.containers(), (1920.0, 1080.0),
                                    styles=doc.groups())["b"].copy()
    QTest.mousePress(surf, Qt.MouseButton.LeftButton, pos=start)
    step = max(1, int(round(surf._zoom)))
    # at least 60 diagonal steps, no axis lock
    for i in range(1, 61):
        QTest.mouseMove(surf, QPoint(start.x() + step * i,
                                     start.y() + step * i))
        qapp.processEvents()
    QTest.mouseRelease(surf, Qt.MouseButton.LeftButton,
                       pos=QPoint(start.x() + step * 60, start.y() + step * 60))
    qapp.processEvents()
    after = geometry.resolve_scene(doc.containers(), (1920.0, 1080.0),
                                   styles=doc.groups())["b"]
    assert after["x"] != before["x"] and after["y"] != before["y"]
    assert doc.revision == rev + 1  # one drag = one undo step
    # marker still equals text
    marker = _marker_rect(ws, "b")
    for key in ("x", "y", "width", "height"):
        assert abs(marker[key] - after[key]) <= 1.0, key
    ws.close()
