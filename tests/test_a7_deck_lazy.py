"""A7: opening a large deck shows the visible part at once and loads the
rest in short background slices from the full data.

See docs/A7_live_model.md and docs/POLISH_deck_lazy.md.
"""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import ui.widgets.display_view  # noqa: F401  (WebEngine pre-import first)

from PyQt6.QtCore import QTimer  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402
import pytest  # noqa: E402

_APP = None


@pytest.fixture(scope="module")
def qapp():
    global _APP
    _APP = QApplication.instance() or QApplication(["a7lazy"])
    return _APP


@pytest.fixture(autouse=True)
def _state(tmp_path):
    import core.database as db
    from core.display_state import reset_display_states
    old = db.DB_PATH
    db.DB_PATH = str(tmp_path / "app.db")
    db.init_db()
    reset_display_states()
    yield
    reset_display_states()
    db.DB_PATH = old


_OPEN = []


@pytest.fixture()
def tab(qapp):
    from core.schedule_model import ScheduleModel
    from core.slide_service import create_deck
    from ui.tabs.slides_tab import SlidesTab

    body = "# Long\n\n\n" + "\n\n---\n\n".join(
        f"line {i} of the long deck, with enough words to wrap a card" for i in range(150))
    deck = create_deck(body)
    widget = SlidesTab(schedule_model=ScheduleModel())
    widget.show()
    qapp.processEvents()
    widget.preview_grid.set_deck(deck, select_index=0)
    qapp.processEvents()
    _OPEN.append(widget)
    yield widget, deck
    while _OPEN:
        open_tab = _OPEN.pop()
        try:
            open_tab.close()
            open_tab.deleteLater()
        except RuntimeError:
            pass
    qapp.processEvents()


def _wait_build(qapp, grid, timeout_ms=20000):
    waited = 0
    while grid._build_pos < len(grid._build_jobs) and waited < timeout_ms:
        QTest.qWait(10)
        waited += 10
    assert grid._build_pos == len(grid._build_jobs)


def test_visible_rows_exist_before_the_background_finishes(tab, qapp):
    widget, deck = tab
    grid = widget.preview_grid
    grid.set_deck(deck, select_index=0)
    qapp.processEvents()
    assert grid._build_pos < len(grid._build_jobs), "the whole deck built at once"
    assert grid._card_at(0) is not None
    _wait_build(qapp, grid)
    assert grid._card_at(len(deck["slides"]) - 1) is not None


def test_no_stall_above_a_frame_while_loading(tab, qapp):
    widget, deck = tab
    grid = widget.preview_grid
    gaps = [0.0]
    import time
    last = [time.perf_counter()]
    beat = QTimer()
    beat.setInterval(1)

    def tick():
        now = time.perf_counter()
        gaps[0] = max(gaps[0], (now - last[0]) * 1000.0)
        last[0] = now

    # Warm up once: the first open pays lazy imports and allocator growth,
    # which is not the steady-state stall this test protects.
    grid.set_deck(deck, select_index=None)
    _wait_build(qapp, grid)
    beat.timeout.connect(tick)
    last[0] = time.perf_counter()
    beat.start()
    try:
        grid.set_deck(deck, select_index=None)
        _wait_build(qapp, grid)
    finally:
        beat.stop()
    # A generous ceiling: the pre-slice code measured 100 to 225 ms stalls.
    assert gaps[0] < 40.0, gaps[0]


def test_opening_another_deck_cancels_the_first(tab, qapp):
    widget, deck = tab
    grid = widget.preview_grid
    other = {"id": 9999, "title": "Other",
             "slides": [{"section": None, "text": f"other {i}"}
                        for i in range(20)],
             "format": {}}
    grid.set_deck(deck, select_index=None)
    assert grid._build_pos < len(grid._build_jobs)
    grid.set_deck(other, select_index=None)
    _wait_build(qapp, grid)
    texts = [card._body.text() for card in grid.findChildren(
        type(grid._card_at(0)))]
    assert len(texts) == 20, texts
    assert all(text.startswith("other") for text in texts), texts[:3]


def test_a_publish_mid_load_snapshots_the_whole_queue(tab, qapp):
    widget, deck = tab
    grid = widget.preview_grid
    grid.set_deck(deck, select_index=0)
    qapp.processEvents()
    assert grid._build_pos < len(grid._build_jobs)
    widget._on_preview_slide_double_clicked(0)
    qapp.processEvents()
    snapshot = widget._display.live_snapshot
    assert snapshot is not None
    assert snapshot.count() == len(deck["slides"])
