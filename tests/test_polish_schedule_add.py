"""Schedule add stays cheap without changing what the operator sees.

Characterization: rows, order, selection by uid, viewport, shared panels and
color assignment are the same before and after the keyed update. See
docs/POLISH_schedule_add.md.
"""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

_APP = None


@pytest.fixture(scope="module")
def qapp():
    global _APP
    _APP = QApplication.instance() or QApplication(["schedule"])
    return _APP


@pytest.fixture(autouse=True)
def _shared_flag():
    from ui.panels.schedule_panel import SchedulePanel
    old = SchedulePanel._shared_color_enabled
    SchedulePanel._shared_color_enabled = False
    yield
    SchedulePanel._shared_color_enabled = old


@pytest.fixture()
def panel(qapp):
    from core.schedule_model import ScheduleModel
    from ui.panels.schedule_panel import SchedulePanel
    model = ScheduleModel()
    widget = SchedulePanel(model=model)
    widget.resize(420, 600)
    widget.show()
    QTest.qWait(20)
    yield widget
    widget.close()
    widget.deleteLater()
    QTest.qWait(10)


def _item(i, kind="verse"):
    if kind == "slide":
        return {"item_type": "slide", "ref": f"Deck {i}",
                "name": f"Deck {i}", "deck_id": i,
                "slides": [{"section": None, "text": f"line {i}"}],
                "format": {}}
    return {"item_type": "verse", "ref": f"JOHN {i}:1", "text": "Jesus wept.",
            "translation": "KJV", "book": "John", "chapter": str(i),
            "verse_num": "1"}


def _fill(panel, count, kind="verse"):
    for i in range(count):
        panel.add_item(_item(i, kind))
    QTest.qWait(20)


def _uids(panel):
    out = []
    for i in range(panel.list_widget.count()):
        out.append(panel.list_widget.item(i).data(Qt.ItemDataRole.UserRole))
    return out


def test_adding_an_item_appends_one_row(panel):
    _fill(panel, 5)
    model_uids = [d["_sched_uid"] for d in panel.get_schedule()]
    assert panel.list_widget.count() == 5
    assert _uids(panel) == model_uids


def test_adding_preserves_selection_by_uid(panel):
    _fill(panel, 6)
    target = panel.list_widget.item(2)
    rect = panel.list_widget.visualItemRect(target)
    QTest.mouseClick(panel.list_widget.viewport(), Qt.MouseButton.LeftButton,
                     pos=rect.center())
    QTest.qWait(20)
    assert target.isSelected()
    uid = target.data(Qt.ItemDataRole.UserRole)
    panel.add_item(_item(99))
    QTest.qWait(20)
    kept = [panel.list_widget.item(i) for i in
            range(panel.list_widget.count())
            if panel.list_widget.item(i).data(Qt.ItemDataRole.UserRole) == uid]
    assert kept and kept[0].isSelected()


def test_adding_keeps_the_viewport(panel):
    _fill(panel, 40)
    bar = panel.list_widget.verticalScrollBar()
    assert bar.maximum() > 0
    bar.setValue(bar.maximum() // 2)
    middle = bar.value()
    panel.add_item(_item(100))
    QTest.qWait(20)
    assert bar.value() == middle
    bar.setValue(bar.maximum())
    panel.add_item(_item(101))
    QTest.qWait(20)
    assert bar.value() == bar.maximum()


def test_both_panels_update_from_one_add(qapp, panel):
    from ui.panels.schedule_panel import SchedulePanel
    other = SchedulePanel(model=panel._model)
    other.resize(420, 600)
    other.show()
    QTest.qWait(20)
    try:
        _fill(panel, 4)
        assert other.list_widget.count() == 4
        assert _uids(other) == _uids(panel)
    finally:
        other.close()
        other.deleteLater()
        QTest.qWait(10)


def test_color_assignment_matches_a_full_rebuild(qapp, panel):
    from ui.panels.schedule_panel import SchedulePanel
    panel._color_enabled = True
    _fill(panel, 8)
    for i in range(4):
        panel.add_item(_item(i, "slide"))
    panel.add_item(_item(20))
    QTest.qWait(20)
    fresh = SchedulePanel(model=panel._model)
    fresh.resize(420, 600)
    fresh.show()
    fresh._color_enabled = True
    QTest.qWait(20)
    try:
        fresh._rebuild()
        QTest.qWait(20)
        def colours(widget):
            return [widget.list_widget.item(i).data(
                        Qt.ItemDataRole.UserRole + 1)._bg_color
                    for i in range(widget.list_widget.count())]
        assert colours(panel) == colours(fresh)
    finally:
        fresh.close()
        fresh.deleteLater()
        QTest.qWait(10)


def test_delete_and_reorder_still_reach_the_rows(panel):
    _fill(panel, 6)
    uids = [d["_sched_uid"] for d in panel.get_schedule()]
    panel._model.remove_uids([uids[1], uids[3]])
    QTest.qWait(20)
    assert _uids(panel) == [uids[0], uids[2], uids[4], uids[5]]
    panel._model.set_order([uids[5], uids[0], uids[4], uids[2]])
    QTest.qWait(20)
    assert _uids(panel) == [uids[5], uids[0], uids[4], uids[2]]
