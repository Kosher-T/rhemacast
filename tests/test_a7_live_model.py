"""A7: live state is app-owned, so Next follows the last push from any tab.

See docs/A7_live_model.md.
"""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import ui.widgets.display_view  # noqa: F401  (WebEngine pre-import first)

from PyQt6.QtWidgets import QApplication  # noqa: E402
import pytest  # noqa: E402

_APP = None


@pytest.fixture(scope="module")
def qapp():
    global _APP
    _APP = QApplication.instance() or QApplication(["a7"])
    return _APP


@pytest.fixture(autouse=True)
def _state(tmp_path, qapp):
    import core.database as db
    from core.display_state import reset_display_states
    old = db.DB_PATH
    db.DB_PATH = str(tmp_path / "app.db")
    db.init_db()
    reset_display_states()
    yield
    _close(qapp)
    reset_display_states()
    db.DB_PATH = old


_OPEN = []


def _close(qapp):
    while _OPEN:
        widget = _OPEN.pop()
        try:
            widget.close()
            widget.deleteLater()
        except RuntimeError:
            pass
    qapp.processEvents()


def _slides_tab(qapp):
    from core.schedule_model import ScheduleModel
    from ui.tabs.slides_tab import SlidesTab
    tab = SlidesTab(schedule_model=ScheduleModel())
    tab.show()
    qapp.processEvents()
    _OPEN.append(tab)
    return tab


def _presentation_tab(qapp):
    from ui.tabs.presentation_tab import PresentationTab
    tab = PresentationTab()
    tab.show()
    qapp.processEvents()
    _OPEN.append(tab)
    return tab


def _deck(i):
    from core.slide_service import create_deck
    return create_deck(f"# Deck {i}\n\n\nd{i}-1\n\n\nd{i}-2\n\n\nd{i}-3")


def test_next_follows_the_last_push_from_another_tab(qapp):
    """The reproduction: push deck A, then push deck B from Scripture, Next."""
    decks = _slides_tab(qapp)
    pres = _presentation_tab(qapp)
    a, b = _deck(1), _deck(2)
    decks._show_slide(a, 0, live=True, publish=True)
    qapp.processEvents()
    assert pres._display.live_data["text"] == "d1-1"

    # Push deck B from the Scripture tab (a Schedule item there).
    pres._apply_slide_display({"item_type": "slide", "deck_id": b["id"]},
                              "Deck 2", b["slides"], 0)
    qapp.processEvents()
    assert pres._display.live_data["text"] == "d2-1"

    # Next, the real entry point the hotkey and the button use.
    pres._on_next_verse()
    qapp.processEvents()
    assert pres._display.live_data["text"] == "d2-2", pres._display.live_data
    assert pres._display.live_data["slides"][1]["text"] == "d2-2"


def test_next_works_when_the_deck_tab_was_never_built(qapp):
    """Lazy build: no Decks tab exists, Scripture still steps the pushed deck."""
    pres = _presentation_tab(qapp)
    b = _deck(2)
    pres._apply_slide_display({"item_type": "slide", "deck_id": b["id"]},
                              "Deck 2", b["slides"], 0)
    qapp.processEvents()
    pres._on_next_verse()
    qapp.processEvents()
    assert pres._display.live_data["text"] == "d2-2"
    assert pres._display.live_data["slide_index"] == 1


def test_cloak_and_in_out_are_one_state_across_tabs(qapp):
    decks = _slides_tab(qapp)
    pres = _presentation_tab(qapp)
    # One scope: the same motion machine and cloak state for both tabs.
    assert pres._display.motion is decks._display.motion
    assert pres._display.scope is decks._display.scope
    decks._display.set_cloaked(True)
    qapp.processEvents()
    assert pres._cloak is True
    assert pres.live_preview.btn_clear.property("cloaked") is True
    pres._display.set_cloaked(False)
    qapp.processEvents()
    assert decks._cloak is False
    assert decks.live_preview.btn_clear.property("cloaked") is False


def test_next_and_payload_do_not_read_the_live_widget():
    """Guard: live state comes from the model, never from a strip widget."""
    import ast
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    src = (root / "ui/tabs/slides_tab.py").read_text()
    tree = ast.parse(src)
    for name in ("_step_live", "_on_next", "_on_prev", "_build_payload",
                 "_payload_for_display"):
        fn = next(n for n in ast.walk(tree)
                  if isinstance(n, ast.FunctionDef) and n.name == name)
        body = ast.get_source_segment(src, fn)
        assert "live_grid.deck" not in body, name
        assert "live_grid._deck" not in body, name
