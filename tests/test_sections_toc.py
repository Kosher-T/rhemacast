"""Section headers + deck ToC.

Headers: only the section text, centered, thin line each side, no
count/dot/accent bar; elided withtooltip when long. ToC: a click is
exactly a single click on that section's first live card (same
state, same output, same animations); a double click is the same
single click again and never decloaks.
"""

from __future__ import annotations

import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import ui.widgets.display_view  # noqa: F401

from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtGui import QMouseEvent, QPointingDevice  # noqa: E402
from PyQt6.QtCore import QPointF  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402
import pytest  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(["sections-toc"])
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
    from core.slide_service import create_deck_from_slides
    from ui.tabs.slides_tab import SlidesTab

    slides = []
    for section, count in (("Verse", 3), ("Chorus", 2), ("Verse", 2),
                           ("Bridge", 1)):
        for i in range(count):
            slides.append({"section": section,
                           "text": f"{section} line {i}"})
    deck = create_deck_from_slides(title="Hymn", slides=slides)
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


def _settle(qapp, seconds=0.6):
    end = time.time() + seconds
    while time.time() < end:
        qapp.processEvents()
        time.sleep(0.02)


def _publish_live(qapp, widget):
    QTest.mouseDClick(widget.preview_grid._card_at(0),
                      Qt.MouseButton.LeftButton)
    _settle(qapp, 1.0)


def _live_body(widget):
    slots = widget._display.live_payload.get("slots") or {}
    return slots.get("custom", "")


def _state(widget):
    return {
        "body": _live_body(widget),
        "index": widget._current_display.get("slide_index")
        if widget._current_display else None,
        "selected": widget.live_grid.selected_index,
        "cloaked": widget._display.cloaked,
    }


def _toc_rows(widget):
    from ui.panels.deck_list_panel import _TocRow

    rows = widget.deck_panel.findChildren(_TocRow)
    return sorted(rows, key=lambda r: r._toc_index)


def _switch_toc(qapp, widget):
    widget.deck_panel._switch_page(2)
    qapp.processEvents()
    _settle(qapp, 0.8)


def _click_live_card(qapp, widget, index):
    QTest.mouseClick(widget.live_grid._card_at(index),
                     Qt.MouseButton.LeftButton)
    qapp.processEvents()
    _settle(qapp, 0.3)


# ─── Item 1: section headers ────────────────────────────────────────────────

def _headers(panel):
    from ui.panels.slide_grid_panel import SectionHeaderRow

    return panel.findChildren(SectionHeaderRow)


def _grid_deck(sections):
    slides = []
    for section in sections:
        slides.append({"section": section, "text": "body text here"})
    return {"id": 1, "title": "T", "slides": slides}


def test_header_is_text_only_centered_with_lines(qapp):
    from ui.panels.slide_grid_panel import SlideGridPanel

    panel = SlideGridPanel("LIVE")
    panel.resize(900, 400)
    panel.show()
    qapp.processEvents()
    panel.set_deck(_grid_deck(["Verse", "Chorus", "Verse"]))
    qapp.processEvents()
    _settle(qapp, 0.5)
    headers = _headers(panel)
    assert [h.full_text for h in headers] == ["Verse", "Chorus", "Verse"]
    for header in headers:
        assert header.label.text() == header.full_text
        assert header.label.toolTip() in ("", header.full_text)
        assert header.left_line.width() > 20
        assert header.right_line.width() > 20
        # Centered: label center near widget center.
        center = header.label.mapTo(header, header.label.rect().center())
        assert abs(center.x() - header.width() / 2) < 30
    panel.close()


def test_header_elides_long_text_narrow_with_tooltip(qapp):
    from ui.panels.slide_grid_panel import SlideGridPanel

    long_name = "A Very Long Section Name That Cannot Possibly Fit"
    panel = SlideGridPanel("LIVE")
    panel.resize(260, 300)
    panel.show()
    qapp.processEvents()
    panel.set_deck(_grid_deck([long_name, "Short"]))
    qapp.processEvents()
    _settle(qapp, 0.5)
    headers = _headers(panel)
    assert len(headers) == 2
    long_header = headers[0]
    assert long_header.label.text() != long_name  # elided
    assert long_header.label.text().endswith("…") or "..." in \
        long_header.label.text()
    assert long_header.label.toolTip() == long_name
    # A short line remains on each side even when elided.
    assert long_header.left_line.width() >= 8
    assert long_header.right_line.width() >= 8
    # Wide again: full text returns, lines refill.
    panel.resize(900, 300)
    qapp.processEvents()
    assert long_header.label.text() == long_name
    assert long_header.left_line.width() > 100
    panel.close()


def test_header_empty_text_is_one_unbroken_line(qapp):
    from ui.panels.slide_grid_panel import SlideGridPanel

    panel = SlideGridPanel("LIVE")
    panel.resize(600, 300)
    panel.show()
    qapp.processEvents()
    panel.set_deck(_grid_deck(["", "Verse"]))
    qapp.processEvents()
    _settle(qapp, 0.5)
    headers = _headers(panel)
    assert len(headers) == 2
    empty = headers[0]
    assert empty.full_text == ""
    assert not empty.label.isVisible()
    assert empty.left_line.width() > 100
    assert empty.right_line.width() > 100
    panel.close()


# ─── Item 2: ToC tab ────────────────────────────────────────────────────────

def test_toc_lists_live_sections_in_order_with_repeats(qapp, tab):
    widget, _deck = tab
    _publish_live(qapp, widget)
    _switch_toc(qapp, widget)
    rows = _toc_rows(widget)
    assert [r._toc_name for r in rows] == ["Verse", "Chorus", "Verse",
                                          "Bridge"]
    assert [r._toc_index for r in rows] == [0, 3, 5, 7]


def test_toc_empty_without_live_deck(qapp, tab):
    widget, _deck = tab
    _switch_toc(qapp, widget)
    assert _toc_rows(widget) == []


def test_toc_never_shows_preview_deck(qapp, tab):
    widget, deck = tab
    # Preview holds the deck but nothing was pushed live.
    _switch_toc(qapp, widget)
    assert _toc_rows(widget) == []
    _publish_live(qapp, widget)
    _settle(qapp, 0.5)
    _switch_toc(qapp, widget)
    assert _toc_rows(widget)


def test_toc_single_click_equals_live_card_single_click(qapp, tab):
    widget, _deck = tab
    _publish_live(qapp, widget)
    # Baseline: real single click on the first Chorus live card (3).
    _click_live_card(qapp, widget, 3)
    baseline = _state(widget)
    # Reset to slide 0 the same way, then click the ToC Chorus row.
    _click_live_card(qapp, widget, 0)
    _switch_toc(qapp, widget)
    widget.activateWindow()
    QApplication.setActiveWindow(widget)
    qapp.processEvents()
    row = _toc_rows(widget)[1]
    QTest.mouseClick(row, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    _settle(qapp, 0.3)
    assert _state(widget) == baseline
    # Focus sits on the first Chorus live card or a focusable
    # ancestor of it (the walk the F1 handler itself makes).
    card = widget.live_grid._card_at(3)
    focus = QApplication.focusWidget()
    ancestry = []
    node = card
    while node is not None:
        ancestry.append(node)
        node = node.parentWidget()
    assert focus is not None and focus in ancestry, (focus, card)


def test_toc_double_click_is_single_and_never_decloaks(qapp, tab):
    widget, _deck = tab
    _publish_live(qapp, widget)
    widget._set_cloak(True)
    qapp.processEvents()
    _switch_toc(qapp, widget)
    row = _toc_rows(widget)[1]  # Chorus
    # Real press/release pair at the row point plus the dblclick
    # event Qt synthesizes for a double click (mouseDClick's global
    # cursor move is unreliable offscreen with several rows).
    center = row.rect().center()
    for _ in range(2):
        QTest.mousePress(row, Qt.MouseButton.LeftButton, pos=center)
        QTest.mouseRelease(row, Qt.MouseButton.LeftButton, pos=center)
        qapp.processEvents()
    QApplication.sendEvent(row, QMouseEvent(
        QMouseEvent.Type.MouseButtonDblClick,
        QPointF(center), QPointF(center),
        Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        QPointingDevice.primaryPointingDevice()))
    qapp.processEvents()
    _settle(qapp, 0.3)
    state = _state(widget)
    assert state["cloaked"] is True
    assert state["index"] == 3
    assert state["body"] == "Chorus line 0"
    # Contrast: the live card's own double click DOES decloak.
    QTest.mouseDClick(widget.live_grid._card_at(3),
                      Qt.MouseButton.LeftButton)
    qapp.processEvents()
    _settle(qapp, 0.3)
    assert _state(widget)["cloaked"] is False


def test_toc_click_on_unbuilt_section_builds_then_selects(qapp, tab):
    widget, _deck = tab
    _publish_live(qapp, widget)
    _switch_toc(qapp, widget)
    rows = _toc_rows(widget)
    bridge = rows[3]
    # Click immediately: the click handler must build the card first.
    QTest.mouseClick(bridge, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    _settle(qapp, 0.3)
    state = _state(widget)
    assert state["index"] == 7
    assert state["selected"] == 7
    assert widget.live_grid._card_at(7) is not None
    assert state["body"] == "Bridge line 0"


def test_toc_rebuilt_on_new_live_deck(qapp, tab):
    widget, deck = tab
    _publish_live(qapp, widget)
    _switch_toc(qapp, widget)
    assert [r._toc_name for r in _toc_rows(widget)][0] == "Verse"
    # Push a different deck live: preview it, then double-click push.
    from core.slide_service import create_deck_from_slides

    other = create_deck_from_slides(
        title="Other", slides=[{"section": "Intro", "text": "other 0"},
                               {"section": "Outro", "text": "other 1"}])
    widget.preview_grid.set_deck(other, select_index=0)
    qapp.processEvents()
    _publish_live(qapp, widget)
    _settle(qapp, 0.8)
    rows = _toc_rows(widget)
    assert [r._toc_name for r in rows] == ["Intro", "Outro"]


def test_toc_on_189_slide_deck_while_loading(qapp):
    from core.schedule_model import ScheduleModel
    from core.slide_service import create_deck_from_slides
    from ui.tabs.slides_tab import SlidesTab

    slides = []
    for section, count in (("Verse", 50), ("Chorus", 40), ("Verse", 50),
                           ("Bridge", 49)):
        for i in range(count):
            slides.append({"section": section,
                           "text": f"{section} line {i}"})
    assert len(slides) == 189
    deck = create_deck_from_slides(title="Big", slides=slides)
    widget = SlidesTab(schedule_model=ScheduleModel())
    widget.show()
    qapp.processEvents()
    _OPEN.append(widget)
    try:
        widget.preview_grid.set_deck(deck, select_index=0)
        qapp.processEvents()
        _publish_live(qapp, widget)
        # Minimal extra event processing: still loading.
        qapp.processEvents()
        widget.deck_panel._switch_page(2)
        qapp.processEvents()
        _settle(qapp, 0.5)
        rows = _toc_rows(widget)
        assert [r._toc_name for r in rows] == ["Verse", "Chorus", "Verse",
                                              "Bridge"]
        assert [r._toc_index for r in rows] == [0, 50, 90, 140]
        bridge = rows[3]
        QTest.mouseClick(bridge, Qt.MouseButton.LeftButton)
        qapp.processEvents()
        _settle(qapp, 0.3)
        state = _state(widget)
        assert state["index"] == 140
        assert state["selected"] == 140
        assert state["body"] == "Bridge line 0"
        assert widget.live_grid._card_at(140) is not None
    finally:
        _OPEN.remove(widget)
        widget.close()
        widget.deleteLater()
        qapp.processEvents()


# ─── Addendum: F1 Double Click hotkey after a ToC click ─────────────────────

@pytest.fixture(scope="module")
def window(qapp):
    from core.display_state import reset_display_states

    reset_display_states()
    from ui.main_window import MainWindow

    w = MainWindow()
    w.show()
    w.resize(1500, 950)
    w.activateWindow()
    QApplication.setActiveWindow(w)
    qapp.processEvents()
    try:
        yield w
    finally:
        w.close()
        w.deleteLater()
        qapp.processEvents()


def test_f1_after_toc_click_acts_on_live_card(window, qapp, monkeypatch):
    from core.schedule_model import ScheduleModel
    from core.slide_service import create_deck_from_slides
    from ui.tabs.slides_tab import SlidesTab

    slides = [{"section": "Verse", "text": "v0"},
              {"section": "Chorus", "text": "c0"},
              {"section": "Chorus", "text": "c1"}]
    deck = create_deck_from_slides(title="Hymn", slides=slides)
    tab = SlidesTab(schedule_model=ScheduleModel())
    window._tabs["SLIDES"] = tab
    # The window's own tab registry normally owns this; drive the tab
    # directly through the window shortcut instead.
    tab.show()
    qapp.processEvents()
    tab.preview_grid.set_deck(deck, select_index=0)
    qapp.processEvents()
    QTest.mouseDClick(tab.preview_grid._card_at(0), Qt.MouseButton.LeftButton)
    _settle(qapp, 1.0)
    tab._set_cloak(True)
    qapp.processEvents()
    tab.deck_panel._switch_page(2)
    qapp.processEvents()
    _settle(qapp, 0.5)
    rows = _toc_rows(tab)
    chorus_row = rows[1]
    QTest.mouseClick(chorus_row, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    _settle(qapp, 0.3)
    assert _state(tab)["cloaked"] is True
    assert _state(tab)["index"] == 1
    # F1 with the card as the widget under the cursor (hit-test stubbed:
    # offscreen widgetAt depends on layout timing, as in
    # test_prev_next_semantics; the key event itself is real).
    card = tab.live_grid._card_at(1)
    monkeypatch.setattr(QApplication, "widgetAt",
                        staticmethod(lambda point: card))
    window.activateWindow()
    QApplication.setActiveWindow(window)
    window.setFocus()
    qapp.processEvents()
    QTest.keyClick(window, Qt.Key.Key_F1)
    qapp.processEvents()
    _settle(qapp, 0.5)
    state = _state(tab)
    # Exactly the live card double-click outcome: decloaked, same slide.
    assert state["cloaked"] is False, state
    assert state["index"] == 1, state
    assert state["body"] == "c0", state
