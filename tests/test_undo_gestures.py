"""A gesture is one undo step, however many events it produced.

A 50-move drag, each resize handle, a held stepper, a position grid click and
the structural actions (create, delete, tie, untie, group creation) each land
as exactly one entry. Undo restores stored values exactly, keeps the current
selection when it still exists, and updates groups, ropes and the grid.
Ctrl+Z during an active drag is ignored: the gesture is not finished yet.
"""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import QPoint, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
from PyQt6 import QtWebEngineWidgets  # noqa: F401,E402

from ui.widgets.theme_designer import document as document_module  # noqa: E402
from tests.test_group_ties import _choose, _ropes  # noqa: E402
from tests.test_undo_parameter_matrix import _open_tab  # noqa: E402

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["test"])
    return _QAPP


def _pump(app, ms=0):
    if ms:
        QTest.qWait(ms)
    app.processEvents()


def _fresh(tab, app):
    import copy
    from tests.test_undo_parameter_matrix import _theme
    theme = _theme()
    second = copy.deepcopy(theme["containers"][0])
    second.update({"id": "b", "label": "b", "type": "reference",
                   "layer": 1, "width": 200, "height": 100,
                   "position": {"mode": "canvas",
                                "canvas": {"aligned": None,
                                           "anchor": "top_left",
                                           "x": 500, "y": 400}}})
    theme["containers"].append(second)
    tab._document.replace(theme, source=object())
    app.processEvents()


def _surface(tab):
    return tab._workspace.canvas.surface


def _container_page(app, panel):
    panel._pages.set_value("container")
    panel._on_page("container")
    app.processEvents()


def _box(tab, container_id="a"):
    return next(b for b in tab._workspace._boxes() if b.id == container_id)


def _select_by_click(tab, app, container_id="a"):
    surf = _surface(tab)
    rect = surf._box_rect(_box(tab, container_id))
    QTest.mouseClick(surf, Qt.MouseButton.LeftButton,
                     pos=rect.center().toPoint())
    _pump(app, 10)
    return surf, rect


def test_fifty_move_drag_is_one_entry(qapp):
    tab, _panel = _open_tab(qapp)
    try:
        _fresh(tab, qapp)
        surf, rect = _select_by_click(tab, qapp)
        center = rect.center().toPoint()
        before = tab._document.snapshot()
        sizes = [(c["width"], c["height"]) for c in tab._document.containers()]
        QTest.mousePress(surf, Qt.MouseButton.LeftButton, pos=center)
        for step in range(1, 51):
            QTest.mouseMove(surf, center + QPoint(step, step // 2))
        QTest.mouseRelease(surf, Qt.MouseButton.LeftButton,
                           pos=center + QPoint(50, 25))
        _pump(qapp, 20)
        assert len(tab._document._undo) == 1
        assert tab._document.snapshot() != before
        assert [(c["width"], c["height"])
                for c in tab._document.containers()] == sizes
        assert tab._document.undo()
        _pump(qapp, 10)
        assert tab._document.snapshot() == before
    finally:
        tab.close()


HANDLES = ("nw", "n", "ne", "e", "se", "s", "sw", "w")


@pytest.mark.parametrize("handle", HANDLES)
def test_each_resize_handle_is_one_entry(qapp, handle):
    tab, _panel = _open_tab(qapp)
    try:
        _fresh(tab, qapp)
        surf, rect = _select_by_click(tab, qapp)
        handles = surf._handle_rects(_box(tab))
        assert handle in handles, sorted(handles)
        target = handles[handle].center()
        centre = rect.center()
        dx = 0 if abs(target.x() - centre.x()) < 2 else (
            20 if target.x() > centre.x() else -20)
        dy = 0 if abs(target.y() - centre.y()) < 2 else (
            20 if target.y() > centre.y() else -20)
        before = tab._document.snapshot()
        QTest.mousePress(surf, Qt.MouseButton.LeftButton,
                         pos=target.toPoint())
        for step in range(1, 6):
            QTest.mouseMove(surf, target.toPoint()
                            + QPoint(dx * step // 5, dy * step // 5))
        QTest.mouseRelease(surf, Qt.MouseButton.LeftButton,
                           pos=target.toPoint() + QPoint(dx, dy))
        _pump(qapp, 20)
        assert len(tab._document._undo) == 1, handle
        assert tab._document.snapshot() != before, handle
        assert tab._document.undo()
        _pump(qapp, 10)
        assert tab._document.snapshot() == before, handle
    finally:
        tab.close()


def test_held_stepper_is_one_entry(qapp):
    tab, panel = _open_tab(qapp)
    try:
        _fresh(tab, qapp)
        field = next(w for w, _s, p in panel._bound_widgets
                     if p[-1] == "size" and "verse_num" not in p)
        edit = field._edit
        edit.setFocus()
        _pump(qapp, 10)
        before = tab._document.snapshot()
        for _ in range(6):
            QTest.keyClick(edit, Qt.Key.Key_Up)
            qapp.processEvents()
        assert tab._document.snapshot() != before
        assert len(tab._document._undo) == 1, "stepper hold split"
        assert tab._document.undo()
        assert tab._document.snapshot() == before
    finally:
        tab.close()


def test_position_grid_click_is_one_entry(qapp):
    tab, panel = _open_tab(qapp)
    try:
        _fresh(tab, qapp)
        _container_page(qapp, panel)
        grid = panel._position["grid"]
        current = grid.value()
        options = grid.options()
        index = next(i for i, value in enumerate(options) if value != current)
        row, column = divmod(index, 3)
        before = tab._document.snapshot()
        QTest.mouseClick(grid, Qt.MouseButton.LeftButton,
                         pos=grid._cell_rect(row, column).center().toPoint())
        _pump(qapp, 10)
        assert tab._document.snapshot() != before
        assert len(tab._document._undo) == 1
        assert tab._document.undo()
        assert tab._document.snapshot() == before
        assert grid.value() == current
    finally:
        tab.close()


def test_create_and_delete_are_one_entry_each(qapp, monkeypatch):
    import ui.dialogs as dialogs
    monkeypatch.setattr(dialogs, "get_validated_text",
                        lambda *a, **k: ("gesture-test", True))
    tab, _panel = _open_tab(qapp)
    try:
        _fresh(tab, qapp)
        strip = tab._workspace.strip
        count = len(tab._document.containers())
        QTest.mouseClick(strip.add_button, Qt.MouseButton.LeftButton)
        _pump(qapp, 20)
        assert len(tab._document.containers()) == count + 1
        assert len(tab._document._undo) == 1
        assert tab._document.undo()
        assert len(tab._document.containers()) == count
        assert tab._document.redo()
        assert len(tab._document.containers()) == count + 1

        # Delete the selected one from the strip button.
        row = next(r for r in strip.body.rows
                   if r.box().id == tab._workspace._selected_id)
        QTest.mouseClick(row, Qt.MouseButton.LeftButton,
                         pos=QPoint(60, row.height() // 2))
        _pump(qapp, 10)
        QTest.mouseClick(strip.delete_button, Qt.MouseButton.LeftButton)
        _pump(qapp, 20)
        assert len(tab._document.containers()) == count
        entries = len(tab._document._undo)
        assert tab._document.undo()
        assert len(tab._document.containers()) == count + 1
        assert tab._document.redo()
        assert len(tab._document.containers()) == count
        assert len(tab._document._undo) == entries
    finally:
        tab.close()


def test_tie_and_untie_are_one_entry_each_and_groups_follow(qapp):
    from core import theme_schema as schema
    tab, panel = _open_tab(qapp)
    try:
        _fresh(tab, qapp)
        tab._on_container_selected("b")
        _container_page(qapp, panel)
        _pump(qapp, 10)
        groups_before = list(tab._document.group_ids())
        ropes_before = _ropes(tab)
        before = tab._document.snapshot()
        _choose(qapp, panel, "tie", "a")
        _pump(qapp, 20)
        groups_tied = list(tab._document.group_ids())
        assert groups_tied != groups_before
        assert len(tab._document._undo) == 1
        assert _ropes(tab) != ropes_before
        assert tab._document.undo()
        _pump(qapp, 10)
        assert tab._document.snapshot() == before
        assert list(tab._document.group_ids()) == groups_before
        assert _ropes(tab) == ropes_before
        assert tab._document.redo()
        assert list(tab._document.group_ids()) == groups_tied
        _choose(qapp, panel, "tie", schema.POSITION_TARGET_DEFAULT)
        _pump(qapp, 20)
        assert list(tab._document.group_ids()) == groups_before
        assert tab._document.undo()
        assert list(tab._document.group_ids()) == groups_tied
    finally:
        tab.close()


def test_selection_survives_an_undo(qapp):
    tab, panel = _open_tab(qapp)
    try:
        _fresh(tab, qapp)
        tab._on_container_selected("b")
        _container_page(qapp, panel)
        _pump(qapp, 10)
        QTest.mouseClick(panel._position["grid"], Qt.MouseButton.LeftButton,
                         pos=panel._position["grid"]._cell_rect(0, 0)
                         .center().toPoint())
        _pump(qapp, 10)
        assert tab._workspace._selected_id == "b"
        assert tab._document.undo()
        _pump(qapp, 10)
        assert tab._workspace._selected_id == "b"
    finally:
        tab.close()


def test_ctrl_z_during_a_drag_is_ignored(qapp):
    tab, panel = _open_tab(qapp)
    try:
        _fresh(tab, qapp)
        # A prior entry, so an unguarded Ctrl+Z would visibly undo it.
        field = next(w for w, _s, p in panel._bound_widgets
                     if p[-1] == "size" and "verse_num" not in p)
        edit = field._edit
        edit.setFocus()
        for _ in range(2):
            QTest.keyClick(edit, Qt.Key.Key_Up)
            qapp.processEvents()
        _pump(qapp, 20)
        assert len(tab._document._undo) == 1

        surf, rect = _select_by_click(tab, qapp)
        center = rect.center().toPoint()
        before = tab._document.snapshot()
        QTest.mousePress(surf, Qt.MouseButton.LeftButton, pos=center)
        QTest.mouseMove(surf, center + QPoint(15, 0))
        _pump(qapp, 10)
        assert surf._drag is not None
        QTest.keyClick(surf, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        _pump(qapp, 10)
        assert tab._document.snapshot() == before, "undo ran mid-drag"
        assert len(tab._document._undo) == 1
        QTest.mouseRelease(surf, Qt.MouseButton.LeftButton,
                           pos=center + QPoint(15, 0))
        _pump(qapp, 20)
        assert len(tab._document._undo) == 2, "the drag is one entry"
        assert tab._document.undo()
        _pump(qapp, 10)
        assert tab._document.snapshot() == before
    finally:
        tab.close()
