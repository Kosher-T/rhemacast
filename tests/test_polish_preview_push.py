"""Characterization: the Decks preview-queue double click, before polish.

These pin what the operator gets today, so the optimization can prove it
changed cost, not behavior:
- a preview card double click pushes that slide to live and selects it there
- a stale live strip (same deck id, edited slides) is refreshed by the push
- every active output gets its own payload, built from its own theme
- a single click stays preview-only
- a push while the display is Out sets In
"""
from __future__ import annotations

import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import ui.widgets.display_view  # noqa: F401  (WebEngine pre-import first)

from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402
import pytest  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(["test"])
    return app


@pytest.fixture(autouse=True)
def _isolated_state(tmp_path):
    import core.database as db
    from core.display_state import reset_display_states
    old_path = db.DB_PATH
    db.DB_PATH = str(tmp_path / "app.db")
    db.init_db()
    reset_display_states()
    try:
        yield
    finally:
        reset_display_states()
        db.DB_PATH = old_path


_OPEN = []


@pytest.fixture()
def tab(qapp):
    from core.schedule_model import ScheduleModel
    from core.slide_service import create_deck, get_deck
    from ui.tabs.slides_tab import SlidesTab

    create_deck("# T\n\n\nl1\n\n\nl2\n\n\nl3\n\n\nl4\n\n\nl5")
    widget = SlidesTab(schedule_model=ScheduleModel())
    widget.show()
    qapp.processEvents()
    deck = get_deck(1)
    widget.preview_grid.set_deck(deck, select_index=0)
    widget.live_grid.set_deck(deck, select_index=0)
    qapp.processEvents()
    _OPEN.append(widget)
    yield widget
    while _OPEN:
        open_tab = _OPEN.pop()
        try:
            open_tab.close()
            open_tab.deleteLater()
        except RuntimeError:
            pass
    qapp.processEvents()


def _double(qapp, widget):
    QTest.mouseDClick(widget, Qt.MouseButton.LeftButton)
    qapp.processEvents()


def _preview_double(qapp, tab, index):
    card = tab.preview_grid._card_at(index)
    assert card is not None, index
    _double(qapp, card)


def test_a_preview_double_click_pushes_that_slide_to_live(tab, qapp):
    _preview_double(qapp, tab, 2)
    assert tab._current_display["slide_index"] == 2
    assert tab._display.live_payload["slots"]["custom"] == "l3"
    assert tab.live_grid.selected_index == 2


def test_a_stale_live_strip_is_refreshed_by_the_push(tab, qapp):
    from core.slide_service import get_deck, update_slide
    update_slide(1, 2, "CHANGED")
    fresh = get_deck(1)
    tab.preview_grid.set_deck(fresh, select_index=2)
    qapp.processEvents()
    # The live strip still holds the old copy of the same deck.
    assert "l3" in tab.live_grid._card_at(2)._body.text()
    _preview_double(qapp, tab, 2)
    assert "CHANGED" in tab.live_grid._card_at(2)._body.text()
    assert tab._display.live_payload["slots"]["custom"] == "CHANGED"


def test_every_active_output_gets_its_own_payload(tab, qapp):
    built = []
    original = type(tab)._build_payload

    def spy(self, *args, **kwargs):
        output_id = kwargs.get("output_id")
        if output_id is None and len(args) > 3:
            output_id = args[3]
        if output_id is not None:  # the per-output fan-out, not the seed
            built.append(output_id)
        return original(self, *args, **kwargs)

    type(tab)._build_payload = spy
    try:
        _preview_double(qapp, tab, 1)
    finally:
        type(tab)._build_payload = original
    assert sorted(built) == sorted(tab._themes_by_output), built


def test_a_single_click_is_preview_only(tab, qapp):
    live = tab._display.live_payload
    card = tab.preview_grid._card_at(3)
    QTest.mouseClick(card, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    assert tab._display.live_payload == live
    assert tab._display.preview_data["slide_index"] == 3


def test_a_push_while_out_sets_in(tab, qapp):
    _preview_double(qapp, tab, 0)
    tab._display.motion.out()
    assert tab._display.motion.is_out
    _preview_double(qapp, tab, 1)
    assert tab._display.motion.state.value == "shown"


def test_a_sectioned_slide_pushes_the_bare_deck_title(tab, qapp):
    """Deck title content is the title, not the "Title · Section" identity.

    The ref keeps the section (logs and the queue); the display's Deck title
    container shows the deck's title only.
    """
    from core.slide_service import create_deck, get_deck
    create_deck("# Sunday Morning\n\n* Verse 1\n\n\nl1\n\n\nl2")
    deck = get_deck(2)
    tab.preview_grid.set_deck(deck, select_index=0)
    qapp.processEvents()
    _preview_double(qapp, tab, 0)
    assert tab._display.live_payload["deck_title"] == "Sunday Morning"
    assert tab._current_display["ref"] == "Sunday Morning \u00b7 Verse 1"
