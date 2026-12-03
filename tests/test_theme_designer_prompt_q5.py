"""Prompt Q5: tied containers and groups draggable freely."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import QPoint, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from ui.widgets.theme_designer import container_geometry as geometry  # noqa: E402

CANVAS = (1920.0, 1080.0)
_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["test"])
    return _QAPP


def _c(cid, x, y, w=150, h=100, layer=0, position=None):
    return {"id": cid, "label": cid, "visible": True, "layer": layer,
            "width": w, "height": h, "border": "none", "blocks": {},
            "position": position or {"mode": "canvas", "anchor": "top_left",
                                     "canvas": {"x": x, "y": y}}}


def _tied(branch_x=0, branch_y=0, anchor="top_left", target_point="top_left"):
    return {"mode": "edge", "anchor": anchor,
            "edge": {"anchor": anchor, "target": "verse",
                     "targetPoint": target_point, "x": branch_x, "y": branch_y,
                     "unit": "px"}}


def _verse_reference():
    verse = _c("verse", 200, 200, 300, 200, layer=0)
    reference = _c("reference", 200, 400, 200, 50, layer=1,
                   position=_tied(0, 4))
    return verse, reference


def _workspace(qapp, containers, selected):
    from ui.widgets.theme_designer.container_workspace import ContainerWorkspace
    from ui.widgets.theme_designer.document import ThemeDocument
    doc = ThemeDocument({"kind": "scripture",
                         "canvas": {"width": 1920, "height": 1080},
                         "containers": containers})
    ws = ContainerWorkspace(); ws.resize(900, 700); ws.bind_document(doc, selected)
    ws.show(); qapp.processEvents(); ws.bind_document(doc, selected); qapp.processEvents()
    return ws, doc


def _scene(doc):
    return geometry.resolve_scene(doc.containers(), CANVAS, styles=doc.groups())


def _pos(doc, cid):
    r = _scene(doc)[cid]; return r["x"], r["y"]


def _diagonal(qapp, surf, cid, steps=60, total=80, group=False, escape=False):
    box = next(b for b in surf._boxes if b.id == cid)
    start = surf._box_rect(box).center().toPoint()
    rect0 = dict(surf._rects()[cid])
    QTest.mousePress(surf, Qt.MouseButton.LeftButton, pos=start); qapp.processEvents()
    for i in range(1, steps + 1):
        QTest.mouseMove(surf, QPoint(start.x() + round(total * i / steps),
                                     start.y() + round(total * i / steps)))
        QTest.qWait(1); qapp.processEvents()
    if escape:
        QTest.keyClick(surf, Qt.Key.Key_Escape); qapp.processEvents()
    QTest.mouseRelease(surf, Qt.MouseButton.LeftButton,
                       pos=QPoint(start.x() + total, start.y() + total)); qapp.processEvents()
    return rect0


def test_tied_container_draggable_in_container_mode(qapp):
    verse, reference = _verse_reference()
    ws, doc = _workspace(qapp, [verse, reference], "reference")
    surf = ws.canvas.surface
    ws.canvas.surface.set_selected("reference"); qapp.processEvents()
    before = _scene(doc)
    edge_before = (doc.container("reference")["position"]["edge"]["x"],
                   doc.container("reference")["position"]["edge"]["y"])
    rev = doc.revision
    _diagonal(qapp, surf, "reference")
    after = _scene(doc)
    # both X and Y tie values changed (and in the same frame via per-frame sync)
    edge = doc.container("reference")["position"]["edge"]
    assert edge["x"] != edge_before[0] and edge["y"] != edge_before[1]
    assert edge["anchor"] == "top_left" and edge["targetPoint"] == "top_left"
    assert edge["target"] == "verse"
    # moved freely diagonally
    assert after["reference"]["x"] > before["reference"]["x"]
    assert after["reference"]["y"] > before["reference"]["y"]
    assert doc.revision == rev + 1
    # trunk unchanged
    assert after["verse"]["x"] == before["verse"]["x"] and after["verse"]["y"] == before["verse"]["y"]
    ws.close()


def test_group_drag_moves_trunk_and_branches_no_group_position(qapp):
    verse, reference = _verse_reference()
    ws, doc = _workspace(qapp, [verse, reference], "verse")
    surf = ws.canvas.surface
    surf.set_selected_group("verse"); qapp.processEvents()
    before = _scene(doc)
    groups_before = repr(doc.groups())
    rev = doc.revision
    _diagonal(qapp, surf, "verse", group=True)
    after = _scene(doc)
    dx = after["verse"]["x"] - before["verse"]["x"]; dy = after["verse"]["y"] - before["verse"]["y"]
    print(f"dragged=80,80 verse_moved=({dx:.2f},{dy:.2f}) reference_moved=({after['reference']['x']-before['reference']['x']:.2f},{after['reference']['y']-before['reference']['y']:.2f})")
    assert dx != 0 and dy != 0
    assert after["reference"]["x"] - before["reference"]["x"] == pytest.approx(dx, abs=1.0)
    assert after["reference"]["y"] - before["reference"]["y"] == pytest.approx(dy, abs=1.0)
    assert repr(doc.groups()) == groups_before  # no group position, no positionDriver
    assert str((doc.groups().get("verse") or {}).get("positionDriver", "trunk")) == "trunk" or "positionDriver" not in (doc.groups().get("verse") or {})
    assert doc.revision == rev + 1
    ws.close()


def test_group_drag_trunk_tied_to_container(qapp):
    base = _c("base", 0, 0, 300, 300, layer=0)
    trunk = _c("trunk", 0, 0, 150, 100, layer=1,
               position={"mode": "edge", "anchor": "top_left",
                         "edge": {"anchor": "top_left", "target": "base",
                                  "targetPoint": "top_left", "x": 50, "y": 50, "unit": "px"}})
    branch = _c("branch", 0, 0, 100, 50, layer=2,
                position={"mode": "edge", "anchor": "top_left",
                          "edge": {"anchor": "top_left", "target": "trunk",
                                   "targetPoint": "top_left", "x": 0, "y": 0, "unit": "px"}})
    ws, doc = _workspace(qapp, [base, trunk, branch], "trunk")
    surf = ws.canvas.surface; surf.set_selected_group("trunk"); qapp.processEvents()
    edge0 = doc.container("trunk")["position"]["edge"].copy()
    groups0 = repr(doc.groups())
    _diagonal(qapp, surf, "trunk", group=True)
    edge1 = doc.container("trunk")["position"]["edge"]
    assert edge1["x"] != edge0["x"] and edge1["y"] != edge0["y"]
    assert repr(doc.groups()) == groups0
    ws.close()


def test_click_without_movement_and_escape_zero_undo(qapp):
    verse, reference = _verse_reference()
    ws, doc = _workspace(qapp, [verse, reference], "reference"); surf = ws.canvas.surface
    surf.set_selected("reference"); qapp.processEvents()
    box = next(b for b in surf._boxes if b.id == "reference"); start = surf._box_rect(box).center().toPoint()
    rev = doc.revision
    QTest.mousePress(surf, Qt.MouseButton.LeftButton, pos=start); QTest.mouseRelease(surf, Qt.MouseButton.LeftButton, pos=start); qapp.processEvents()
    assert doc.revision == rev
    rev = doc.revision
    _diagonal(qapp, surf, "reference", escape=True)
    assert doc.revision == rev
    ws.close()

def test_move_cursor_only_when_press_target_container_or_group(qapp):
    verse, reference = _verse_reference()
    ws, doc = _workspace(qapp, [verse, reference], "reference"); surf = ws.canvas.surface
    surf.set_selected("reference"); qapp.processEvents()
    box = next(b for b in surf._boxes if b.id == "reference")
    inside = surf._box_rect(box).center().toPoint()
    # press_target agrees
    from PyQt6.QtCore import QPointF
    assert surf.press_target(QPointF(inside)) in ("container", "group")
    QTest.mouseMove(surf, inside); qapp.processEvents(); QTest.qWait(1); qapp.processEvents(); QTest.qWait(1); qapp.processEvents()
    assert surf.cursor().shape() == Qt.CursorShape.SizeAllCursor
    # empty canvas corner -> None -> arrow
    from PyQt6.QtCore import QPointF
    empty = QPointF(5, 5); qapp.processEvents()
    QTest.mouseMove(surf, QPoint(5, 5)); qapp.processEvents(); QTest.qWait(1); qapp.processEvents()
    if surf.press_target(empty) not in ("container", "group"):
        assert surf.cursor().shape() != Qt.CursorShape.SizeAllCursor
    ws.close()
