"""Nominal width and height are inviolable.

Rule: a container's nominal W/H may change ONLY from the Size number boxes or
from dragging one of the eight boundary handles. Every drag here is a real
QTest press/move/release on the Stage overlay, never a model setter.

The renderer's painted rect (margin-inset, or grown by container autosize) is
fed exactly as the live preview feeds it, through ``_on_grown_rects``. The
inventory and the root causes are in docs/POLISH_nominal_geometry.md.
"""
from __future__ import annotations

import json
import os
import random
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLineEdit

from ui.widgets.theme_designer import container_geometry as geometry
from ui.widgets.theme_designer.container_workspace import ContainerWorkspace
from ui.widgets.theme_designer.document import ThemeDocument

_QAPP = None
CANVAS = (1920, 1080)


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["test"])
    return _QAPP


# ─── theme and workspace helpers ───────────────────────────────────────────

def _pin(x, y):
    return {"mode": "canvas",
            "canvas": {"aligned": None, "anchor": "top_left",
                       "x": x, "y": y}}


def _tie(target, *, kind=None):
    edge = {"anchor": "top_left", "target": target,
            "targetPoint": "top_right", "x": 40, "y": 0, "unit": "px"}
    if kind:
        edge["targetKind"] = kind
    return {"mode": "edge", "edge": edge}


def _container(cid, position, *, width=400, height=200, layer=0,
               autosize=None, max_width=None, max_height=None,
               margin=0, text_autosize=True):
    text = {"size": "40px", "min_size": "10px", "autosize": text_autosize,
            "margin_top": margin, "margin_right": margin,
            "margin_bottom": margin, "margin_left": margin}
    container = {"id": cid, "label": cid.upper(), "type": "verse",
                 "visible": True, "layer": layer,
                 "width": width, "height": height, "position": position,
                 "blocks": {"text": text, "body": {}}}
    if autosize is not None:
        container["autosize"] = autosize
    if max_width is not None:
        container["max_width"] = max_width
    if max_height is not None:
        container["max_height"] = max_height
    return container


def _theme(containers, groups=None):
    return {"kind": "scripture",
            "canvas": {"width": CANVAS[0], "height": CANVAS[1]},
            "containers": containers, "groups": groups or {}}


def _workspace(qapp, theme, selected="a"):
    document = ThemeDocument(theme)
    workspace = ContainerWorkspace()
    workspace.resize(900, 700)
    workspace.bind_document(document, selected)
    workspace.show()
    qapp.processEvents()
    return workspace, document


def _box(workspace, cid):
    return next(b for b in workspace._boxes() if b.id == cid)


def _stored(workspace, cid):
    container = workspace._document.container(cid)
    return float(container["width"]), float(container["height"])


def _sizes(document):
    return {str(c["id"]): (float(c["width"]), float(c["height"]))
            for c in document.containers()}


def _painted(workspace, cid, *, inset=0, grown=None, overrides=None):
    """Feed the renderer's painted rect the way the live preview does."""
    container = workspace._document.container(cid)
    rect = geometry.container_rect(container, workspace._canvas(),
                                   workspace._document.containers())
    if grown is not None:
        width, height = float(grown[0]), float(grown[1])
        x, y = float(rect["x"]), float(rect["y"])
    else:
        width = max(1.0, float(rect["width"]) - 2 * inset)
        height = max(1.0, float(rect["height"]) - 2 * inset)
        x, y = float(rect["x"]) + inset, float(rect["y"]) + inset
    rects = {cid: {"x": x, "y": y, "width": width, "height": height}}
    rects.update(overrides or {})
    workspace._on_grown_rects(rects)
    QApplication.instance().processEvents()


def _drag(workspace, cid, dx, dy):
    """Press, move and release on the overlay with real QTest events."""
    app = QApplication.instance()
    surface = workspace.canvas.surface
    rect = surface._box_rect(_box(workspace, cid))
    start = QPoint(int(round(rect.center().x())),
                   int(round(rect.center().y())))
    end = start + QPoint(int(dx), int(dy))
    QTest.mousePress(surface, Qt.MouseButton.LeftButton, pos=start)
    app.processEvents()
    QTest.mouseMove(surface, end)
    app.processEvents()
    QTest.mouseRelease(surface, Qt.MouseButton.LeftButton, pos=end)
    app.processEvents()


def _drag_group(workspace, trunk, dx, dy):
    app = QApplication.instance()
    surface = workspace.canvas.surface
    rect = surface._group_rect(trunk)
    assert rect is not None
    start = QPoint(int(round(rect.center().x())),
                   int(round(rect.center().y())))
    end = start + QPoint(int(dx), int(dy))
    QTest.mousePress(surface, Qt.MouseButton.LeftButton, pos=start)
    app.processEvents()
    QTest.mouseMove(surface, end)
    app.processEvents()
    QTest.mouseRelease(surface, Qt.MouseButton.LeftButton, pos=end)
    app.processEvents()


# ─── Bug A: autosize off, the painted box is inset ─────────────────────────

def test_autosize_off_50_drags_keep_width_and_height(qapp):
    """50 real drags in random directions, including all four canvas edges."""
    workspace, _document = _workspace(
        qapp, _theme([_container("a", _pin(700, 400), margin=10)]))
    rng = random.Random(7)
    directions = [(-4000, 0), (4000, 0), (0, -4000), (0, 4000)]
    directions += [(rng.randint(-60, 60) or 20, rng.randint(-60, 60) or 20)
                   for _ in range(46)]
    for index, (dx, dy) in enumerate(directions):
        _painted(workspace, "a", inset=10)
        _drag(workspace, "a", dx, dy)
        assert _stored(workspace, "a") == (400.0, 200.0), (
            f"drag {index} changed the nominal size")
    workspace.close()


# ─── Bug B: autosize on, the painted box is grown to max ───────────────────

@pytest.mark.parametrize("text_autosize", [True, False])
def test_autosize_on_grown_50_drags_keep_width_and_height(qapp, text_autosize):
    workspace, _document = _workspace(
        qapp, _theme([_container("a", _pin(300, 300), autosize=True,
                                 max_width=600, max_height=400,
                                 text_autosize=text_autosize)]))
    rng = random.Random(11)
    for index in range(50):
        _painted(workspace, "a", grown=(600, 400))
        _drag(workspace, "a", rng.randint(-50, 50) or 15,
              rng.randint(-50, 50) or 15)
        assert _stored(workspace, "a") == (400.0, 200.0), (
            f"drag {index} wrote the grown size")
    workspace.close()


def test_a_size_already_at_max_is_untouched_by_a_drag(qapp):
    workspace, _document = _workspace(
        qapp, _theme([_container("a", _pin(300, 300), width=600, height=400,
                                 autosize=True, max_width=600,
                                 max_height=400)]))
    _painted(workspace, "a", grown=(600, 400))
    _drag(workspace, "a", 40, 30)
    assert _stored(workspace, "a") == (600.0, 400.0)
    workspace.close()


# ─── groups ────────────────────────────────────────────────────────────────

def _group_theme(grown_member=True):
    groups = {"a": {}}
    return _theme([_container("a", _pin(200, 200), width=300, height=150),
                   _container("b", _tie("a"), width=300, height=150,
                              layer=1)],
                  groups)


def test_dragging_one_group_member_keeps_every_size(qapp):
    workspace, document = _workspace(qapp, _group_theme())
    _painted(workspace, "b", grown=(520, 380))
    before = _sizes(document)
    workspace.canvas.set_selected_group("")
    workspace.set_selected("b")
    _drag(workspace, "b", 35, 25)
    assert _sizes(document) == before
    workspace.close()


def test_dragging_the_whole_group_keeps_every_size(qapp):
    workspace, document = _workspace(qapp, _group_theme())
    _painted(workspace, "b", grown=(520, 380))
    before = _sizes(document)
    workspace.canvas.set_selected_group("a")
    _drag_group(workspace, "a", 35, 25)
    assert _sizes(document) == before
    workspace.close()


# ─── keyboard, save/load, external edit ───────────────────────────────────

def test_keyboard_nudge_keeps_size(qapp):
    workspace, _document = _workspace(
        qapp, _theme([_container("a", _pin(300, 300), autosize=True,
                                 max_width=600, max_height=400)]))
    _painted(workspace, "a", grown=(600, 400))
    surface = workspace.canvas.surface
    surface.setFocus()
    for key in (Qt.Key.Key_Right, Qt.Key.Key_Down, Qt.Key.Key_Left,
                Qt.Key.Key_Up):
        QTest.keyClick(surface, key)
        qapp.processEvents()
        assert _stored(workspace, "a") == (400.0, 200.0)
    workspace.close()


def test_save_and_load_roundtrip_keeps_size(qapp):
    workspace, document = _workspace(
        qapp, _theme([_container("a", _pin(300, 300), autosize=True,
                                 max_width=600, max_height=400)]))
    _painted(workspace, "a", grown=(600, 400))
    _drag(workspace, "a", 40, 30)
    saved = json.loads(json.dumps(document.snapshot()))
    loaded = ThemeDocument(saved)
    container = loaded.container("a")
    assert (container["width"], container["height"]) == (400, 200)
    workspace.close()


def test_external_edit_then_drag_keeps_size(qapp):
    workspace, document = _workspace(
        qapp, _theme([_container("a", _pin(300, 300), autosize=True,
                                 max_width=600, max_height=400)]))
    document.set(("containers", 0, "blocks", "text", "size"), "30px",
                 source=object())
    qapp.processEvents()
    _painted(workspace, "a", grown=(600, 400))
    _drag(workspace, "a", 40, 30)
    assert _stored(workspace, "a") == (400.0, 200.0)
    workspace.close()


# ─── regressions: the two allowed sources still work ───────────────────────

def _handle_point(surface, cid):
    box = next(b for b in surface._boxes if b.id == cid)
    return {name: (point.x(), point.y()) for name, point
            in surface._handle_points(surface._box_rect(box)).items()}


def test_eight_handles_still_change_size(qapp):
    moves = {"nw": (-30, -20), "n": (0, -20), "ne": (30, -20), "e": (30, 0),
             "se": (30, 20), "s": (0, 20), "sw": (-30, 20), "w": (-30, 0)}
    for handle, (dx, dy) in moves.items():
        workspace, _document = _workspace(
            qapp, _theme([_container("a", _pin(500, 400))]))
        surface = workspace.canvas.surface
        x, y = _handle_point(surface, "a")[handle]
        start = QPoint(int(round(x)), int(round(y)))
        end = start + QPoint(dx, dy)
        QTest.mousePress(surface, Qt.MouseButton.LeftButton, pos=start)
        qapp.processEvents()
        QTest.mouseMove(surface, end)
        qapp.processEvents()
        QTest.mouseRelease(surface, Qt.MouseButton.LeftButton, pos=end)
        qapp.processEvents()
        width, height = _stored(workspace, "a")
        assert (width, height) != (400.0, 200.0), handle
        if handle in ("n", "s"):
            assert width == 400.0, handle
        if handle in ("e", "w"):
            assert height == 200.0, handle
        workspace.close()


def test_the_size_number_boxes_still_change_size(qapp):
    from ui.widgets.theme_designer import ThemePropertyEditor

    workspace, document = _workspace(
        qapp, _theme([_container("a", _pin(300, 300))]))
    editor = ThemePropertyEditor()
    editor.resize(240, 1000)
    editor.bind_document(document, "a")
    editor._pages.set_value("container")
    editor._on_page("container")
    editor.show()
    qapp.processEvents()
    field = next(w for w, _spec, path in editor._bound_widgets
                 if tuple(path) == ("containers", 0, "width"))
    edit = field.findChild(QLineEdit)
    QTest.mouseDClick(edit, Qt.MouseButton.LeftButton)
    QTest.keyClick(edit, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClicks(edit, "450")
    QTest.keyClick(edit, Qt.Key.Key_Return)
    qapp.processEvents()
    assert _stored(workspace, "a") == (450.0, 200.0)
    editor.close()
    workspace.close()


def test_the_grown_frame_still_renders_at_the_grown_size(qapp):
    workspace, _document = _workspace(
        qapp, _theme([_container("a", _pin(300, 300), autosize=True,
                                 max_width=600, max_height=400)]))
    _painted(workspace, "a", grown=(600, 400))
    box = _box(workspace, "a")
    assert (box.width, box.height) == (600.0, 400.0)
    workspace.close()


def test_the_move_commit_stays_under_a_generous_budget(qapp):
    """200 position-only commits on a bare document: no UI listeners.

    Budget 1000 ms is generous (measured well under 100 ms); it only catches
    a regression that makes one move commit expensive.
    """
    document = ThemeDocument(
        _theme([_container("a", _pin(300, 300))]))
    started = time.perf_counter()
    for index in range(200):
        document.move_container("a", 1 if index % 2 == 0 else -1, 0)
    elapsed = (time.perf_counter() - started) * 1000
    print(f"\nmove commit 200x: {elapsed:.2f} ms")
    assert elapsed < 1000, elapsed
    container = document.container("a")
    assert (container["width"], container["height"]) == (400, 200)


# ─── the document-level guard ──────────────────────────────────────────────

def test_only_number_boxes_and_handles_change_size(qapp):
    """Scan every geometry edit entry point; only the two allowed ones write.

    Each entry point runs against a document whose painted box differs from
    nominal (grown and margin-inset), so a path that leaks the displayed size
    into the document shows up here.
    """
    from ui.widgets.theme_designer import ThemePropertyEditor

    workspace, document = _workspace(
        qapp, _theme([_container("a", _pin(300, 300), autosize=True,
                                 max_width=600, max_height=400),
                      _container("c", _pin(1000, 500), layer=2)],
                     {"a": {"padding": 0}}))
    editor = ThemePropertyEditor()
    editor.resize(240, 1000)
    editor.bind_document(document, "a")
    editor._pages.set_value("container")
    editor._on_page("container")
    editor.show()
    qapp.processEvents()

    changes = []

    def run(name, action):
        _painted(workspace, "a", grown=(600, 400))
        before = _sizes(document)
        action()
        qapp.processEvents()
        after = _sizes(document)
        changed = {cid: (before[cid], after[cid]) for cid in before
                   if before[cid] != after[cid]}
        if changed:
            changes.append((name, changed))
        document.replace(json.loads(json.dumps(document.snapshot())),
                         source=object())
        qapp.processEvents()

    run("canvas move drag", lambda: _drag(workspace, "a", 40, 25))
    run("canvas edge drag", lambda: _drag(workspace, "a", 4000, 4000))
    run("keyboard nudge",
        lambda: QTest.keyClick(workspace.canvas.surface, Qt.Key.Key_Right))
    run("position x field", lambda: editor._on_position_xy("x", 250))
    run("anchor grid", lambda: editor._on_position_align("bottom_right"))
    run("tie target", lambda: editor._on_position_tie("c"))
    run("clear group position",
        lambda: document.clear_group_position("a"))

    assert changes == [], changes
    editor.close()
    workspace.close()
