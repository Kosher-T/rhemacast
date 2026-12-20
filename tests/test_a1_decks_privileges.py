"""A1: Decks click privileges and In/Out under the cloak, with real events.

Every interaction is a QTest mouse or key event on the real widget (slide
cards, schedule rows, deck rows, the Cloak and In/Out buttons). The display
state is the shared DisplayState, reset per test.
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
    widget.live_grid.set_deck(deck, select_index=0)
    widget.preview_grid.set_deck(deck, select_index=0)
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


def _pump(qapp):
    qapp.processEvents()


def _click(qapp, widget, button=Qt.MouseButton.LeftButton):
    QTest.mouseClick(widget, button)
    _pump(qapp)


def _double(qapp, widget):
    QTest.mouseDClick(widget, Qt.MouseButton.LeftButton)
    _pump(qapp)


def _card(tab, grid, index):
    card = grid._card_at(index)
    assert card is not None, index
    return card


def _cloak(tab, qapp):
    if not tab._cloak:
        _click(qapp, tab.live_preview.btn_clear)
    assert tab._cloak is True


def _show_live(tab, qapp, index=0):
    _double(qapp, _card(tab, tab.live_grid, index))


def _preview(tab, qapp, index=1):
    _double(qapp, _card(tab, tab.preview_grid, index))


def _schedule_item(tab):
    panel = tab.schedule_panel
    item = panel.list_widget.item(0)
    assert item is not None
    widget = item.data(Qt.ItemDataRole.UserRole + 1)
    assert widget is not None
    return widget


def test_preview_double_click_pushes_but_keeps_the_cloak(tab, qapp):
    _show_live(tab, qapp, 0)
    _cloak(tab, qapp)
    _preview(tab, qapp, 1)
    assert tab._cloak is True
    assert tab._current_display["slide_index"] == 1
    assert tab._display.live_payload["slots"]["custom"] == "l2"
    assert tab._display.motion.covered_name == "shown"
    assert tab._obs_gated({"action": "display"}) is True


def test_live_double_click_is_the_one_that_decloaks(tab, qapp):
    _show_live(tab, qapp, 0)
    _cloak(tab, qapp)
    _double(qapp, _card(tab, tab.live_grid, 2))
    assert tab._cloak is False
    assert tab._current_display["slide_index"] == 2


def test_schedule_double_click_keeps_the_cloak(tab, qapp):
    from core.slide_service import get_deck
    tab._on_deck_to_schedule(get_deck(1))
    qapp.processEvents()
    _cloak(tab, qapp)
    _double(qapp, _schedule_item(tab))
    assert tab._cloak is True
    assert tab._current_display is not None


def test_single_click_on_a_preview_card_is_preview_only(tab, qapp):
    _show_live(tab, qapp, 0)
    _cloak(tab, qapp)
    live_before = dict(tab._display.live_payload)
    preview_before = tab._display.preview_data
    _click(qapp, _card(tab, tab.preview_grid, 3))
    assert tab._cloak is True
    assert tab._display.live_payload == live_before
    assert tab._display.preview_data is not preview_before
    assert tab._display.preview_data["slide_index"] == 3


def test_a_search_result_single_click_is_preview_only(tab, qapp):
    view = tab.deck_panel._view
    model = view.model()
    assert model.rowCount() >= 1
    live_before = tab._display.live_payload
    _cloak(tab, qapp)
    rect = view.visualRect(model.index(0, 0))
    assert rect.isValid()
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton,
                     pos=rect.center())
    qapp.processEvents()
    assert tab._cloak is True
    assert tab._display.live_payload == live_before
    assert tab._display.preview_data is not None


def test_in_out_button_works_under_the_cloak(tab, qapp):
    _show_live(tab, qapp, 0)
    button = tab.live_preview.btn_motion
    assert button.text() == "OUT"
    _cloak(tab, qapp)
    # Cloak alone never changes the button.
    assert button.text() == "OUT"
    assert button.isEnabled() is True
    _click(qapp, button)
    assert button.text() == "IN"
    assert tab._display.motion.covered_name == "out"
    # The command is accepted but nothing rendered: still cloaked.
    assert tab._cloak is True
    _click(qapp, tab.live_preview.btn_clear)  # decloak
    assert tab._cloak is False
    assert tab._display.motion.is_out


def test_decloak_after_out_stays_blank(tab, qapp):
    _show_live(tab, qapp, 0)
    _cloak(tab, qapp)
    _click(qapp, tab.live_preview.btn_motion)  # command Out behind the cloak
    assert tab._display.motion.covered_name == "out"
    _click(qapp, tab.live_preview.btn_clear)  # decloak
    assert tab._cloak is False
    assert tab._display.motion.is_out


def test_the_slide_1_to_5_sequence_decloaks_on_5(tab, qapp):
    _show_live(tab, qapp, 0)
    _cloak(tab, qapp)
    for index in (1, 2, 3, 4):
        _click(qapp, tab.live_grid._card_at(index) or _card(tab, tab.live_grid, index))
    assert tab._current_display["slide_index"] == 4
    revealed = []
    tab._display.revealed.connect(revealed.append)
    _click(qapp, tab.live_preview.btn_clear)
    assert tab._cloak is False
    assert revealed and revealed[-1]["slots"]["custom"] == "l5", revealed
    assert tab._current_display["slide_index"] == 4


def test_rapid_button_clicks_are_deterministic(tab, qapp):
    _show_live(tab, qapp, 0)
    button = tab.live_preview.btn_motion
    for _ in range(5):
        _click(qapp, button)
    machine = tab._display.motion
    assert button.text() == ("IN" if machine.toggle_target == "in" else "OUT")
    assert tab._display.motion.state.value in ("shown", "out")
    for _ in range(5):
        _click(qapp, tab.live_preview.btn_clear)
    assert tab._cloak is True


def test_scripture_still_decloaks_from_its_preview_screen(qapp):
    """Pinned: Scripture keeps today's decloak behavior (out of scope)."""
    from ui.tabs.presentation_tab import PresentationTab
    pres = PresentationTab()
    pres.show()
    qapp.processEvents()
    try:
        pres._display.publish_preview(
            {"action": "display", "text": "x", "kind": "scripture"},
            {"item_type": "verse", "text": "x", "ref": "A 1:1"})
        pres._display.set_cloaked(True)
        assert pres._cloak is True
        _double(qapp, pres.live_preview._preview_overlay)
        assert pres._cloak is False
    finally:
        pres.close()
        pres.deleteLater()
        qapp.processEvents()


def test_the_decloak_policy_is_per_tab():
    from ui.tabs.presentation_tab import PresentationTab
    from ui.tabs.slides_tab import SlidesTab
    assert SlidesTab.DECLOAK_GESTURES == frozenset({"live_item"})
    assert "preview_item" in PresentationTab.DECLOAK_GESTURES
    assert "live_item" in PresentationTab.DECLOAK_GESTURES


def test_out_behind_the_cloak_then_decloak_then_override(tab, qapp):
    """The reported sequence: cloak, Out, decloak, then double click preview.

    The button flips to OUT the moment the override is accepted, so the
    screen must not stay in the cloak's blank state (the renderer half is
    proven in test_a1_cloak_frames.py).
    """
    _show_live(tab, qapp, 0)
    _cloak(tab, qapp)
    _click(qapp, tab.live_preview.btn_motion)      # Out behind the cloak
    assert tab._display.motion.covered_name == "out"
    _click(qapp, tab.live_preview.btn_clear)       # decloak: stays blank
    assert tab._cloak is False
    assert tab._display.motion.is_out
    _preview(tab, qapp, 1)                         # the override
    assert tab._display.motion.state.value == "shown"
    assert tab.live_preview.btn_motion.text() == "OUT"
    assert tab._current_display["slide_index"] == 1
