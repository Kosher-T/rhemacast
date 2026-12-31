"""Deck identity: every real send path carries deck_id.

Two different decks can share a title; they are different sources.
A section change within one deck is the same source. The renderer
must not fall back to the title: a deck payload without an id is an
error, logged, and never treated as the same deck by title.
"""

from __future__ import annotations

import copy
import json
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import ui.widgets.display_view  # noqa: F401

from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402
import pytest  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(["deck-id"])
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


def _two_same_title_decks():
    from core.slide_service import create_deck_from_slides

    deck_a = create_deck_from_slides(title="Hymn", slides=[
        {"section": "Verse", "text": "A verse line"},
        {"section": "Chorus", "text": "A chorus line"},
    ])
    deck_b = create_deck_from_slides(title="Hymn", slides=[
        {"section": "Verse", "text": "B verse line"},
        {"section": "Chorus", "text": "B chorus line"},
    ])
    assert deck_a["id"] != deck_b["id"]
    return deck_a, deck_b


@pytest.fixture()
def tab(qapp):
    from core.schedule_model import ScheduleModel
    from ui.tabs.slides_tab import SlidesTab

    widget = SlidesTab(schedule_model=ScheduleModel())
    widget.show()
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


def _settle(qapp, seconds=0.8):
    end = time.time() + seconds
    while time.time() < end:
        qapp.processEvents()
        time.sleep(0.02)


def _last_payload(widget):
    return copy.deepcopy(widget._display.live_payload)


def _push_deck(qapp, widget, deck):
    widget.preview_grid.set_deck(deck, select_index=0)
    qapp.processEvents()
    QTest.mouseDClick(widget.preview_grid._card_at(0),
                      Qt.MouseButton.LeftButton)
    _settle(qapp, 1.0)


def test_real_send_paths_always_carry_deck_id(qapp, tab):
    deck_a, deck_b = _two_same_title_decks()
    _push_deck(qapp, tab, deck_a)
    payload_a0 = _last_payload(tab)
    assert payload_a0.get("deck_id") == deck_a["id"], payload_a0

    # Section change within deck A through a real live-card click.
    QTest.mouseClick(tab.live_grid._card_at(1), Qt.MouseButton.LeftButton)
    qapp.processEvents()
    _settle(qapp, 0.5)
    payload_a1 = _last_payload(tab)
    assert payload_a1.get("deck_id") == deck_a["id"], payload_a1

    # A different deck with the same title, pushed the same way.
    _push_deck(qapp, tab, deck_b)
    payload_b0 = _last_payload(tab)
    assert payload_b0.get("deck_id") == deck_b["id"], payload_b0

    # Next within deck B through the real stepping path.
    tab._step_live(1)
    qapp.processEvents()
    _settle(qapp, 0.5)
    payload_b1 = _last_payload(tab)
    assert payload_b1.get("deck_id") == deck_b["id"], payload_b1


def test_legacy_schedule_item_without_deck_id_resolves_it(qapp, tab):
    deck_a, _deck_b = _two_same_title_decks()
    item = {
        "item_type": "slide",
        "name": "Hymn",
        "ref": "Hymn",
        "slides": copy.deepcopy(deck_a["slides"]),
        "format": deck_a.get("format"),
    }
    assert "deck_id" not in item
    tab._on_schedule_click(item)
    qapp.processEvents()
    _settle(qapp, 0.5)
    # The preview send already carries the resolved id.
    preview_payload = tab._display.preview_payload or {}
    assert preview_payload.get("deck_id") == deck_a["id"], preview_payload
    # And pushing that preview live (double-click push path) keeps it.
    tab._on_preview_double_click()
    qapp.processEvents()
    _settle(qapp, 0.5)
    payload = _last_payload(tab)
    assert payload.get("deck_id") == deck_a["id"], payload


def test_lite_designer_preview_payload_carries_deck_id(qapp, monkeypatch):
    from ui.widgets.lite_designer.lite_designer import LiteDesigner

    _deck_a, _deck_b = _two_same_title_decks()
    captured = {}

    class _StubPreview:
        def display_verse(self, payload):
            captured.update(payload)

    designer = LiteDesigner(deck_id=_deck_a["id"], freeform_enabled=True)
    designer._preview = _StubPreview()
    qapp.processEvents()
    # Drive the same preview refresh the editor uses on edits.
    method = getattr(designer, "_refresh_preview", None) or \
        getattr(designer, "_show_preview", None)
    assert method is not None, [m for m in dir(designer)
                                if "preview" in m.lower()]
    method()
    qapp.processEvents()
    assert captured.get("deck_id") == _deck_a["id"], captured
    designer.close()
    designer.deleteLater()


# ─── renderer decision on payloads captured from the real paths ─────────────

CAPTURE_DRIVER = r"""
window.__errs = window.__errs || [];
window.__consoleErrors = [];
const _origError = console.error;
console.error = function () {
  window.__consoleErrors.push(Array.prototype.join.call(arguments, " "));
  return _origError.apply(console, arguments);
};
window.__run = function () {
  try {
    for (const pc of __CASES__) {
      handlePayload({action: "clear"}, true);
      window.__advance(50);
      _lastPlan = null;
      window.__consoleErrors = [];
      handlePayload(pc.a);
      window.__advance(2000);
      _lastPlan = null;
      window.__consoleErrors = [];
      handlePayload(pc.b);
      const plan = _lastPlan ? _lastPlan.phases.join("+") : null;
      const errs = window.__consoleErrors.slice();
      const frames = [];
      for (let t = 0; t <= 1200; t += 16) {
        // Blank = no text anywhere on the output stage. (In overlap
        // the base containers are hidden under the outgoing layer by
        // design; the layer still shows the old slide.)
        const stage = document.getElementById("stage");
        const anyText = !!stage && !!stage.textContent.trim();
        frames.push({empty: !anyText});
        window.__advance(16);
      }
      window.__log.push({label: pc.label, plan: plan, errs: errs,
                         blankFrames: frames.filter(f => f.empty).length});
      handlePayload({action: "clear"}, true);
      window.__advance(50);
    }
  } catch (e) {
    window.__errs.push("run: " + e + " " + (e.stack || ""));
  }
  window.__log.push({label: "errors", errs: window.__errs});
  const tag = document.createElement("script");
  tag.type = "text/plain";
  tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify(window.__log);
  document.body.appendChild(tag);
};
"""


def _captured_payloads(qapp, tab):
    deck_a, deck_b = _two_same_title_decks()
    _push_deck(qapp, tab, deck_a)
    a0 = _last_payload(tab)
    QTest.mouseClick(tab.live_grid._card_at(1), Qt.MouseButton.LeftButton)
    qapp.processEvents()
    _settle(qapp, 0.5)
    a1 = _last_payload(tab)
    _push_deck(qapp, tab, deck_b)
    b0 = _last_payload(tab)
    QTest.mouseClick(tab.live_grid._card_at(1), Qt.MouseButton.LeftButton)
    qapp.processEvents()
    _settle(qapp, 0.5)
    b1 = _last_payload(tab)
    return a0, a1, b0, b1


@pytest.mark.parametrize("renderer", __import__(
    "tests.harness.display_page", fromlist=["RENDERERS"]).RENDERERS)
def test_same_title_different_decks_are_different_sources(qapp, tab,
                                                          renderer):
    from tests.harness.display_page import CHROME, _drive
    from tests.test_an3_animation_panel import TIMING_DRIVER

    if CHROME is None:
        pytest.skip("no Chrome installed")
    a0, a1, b0, b1 = _captured_payloads(qapp, tab)
    for payload in (a0, a1, b0, b1):
        assert payload.get("deck_id") is not None, payload.get("ref")

    cases = [
        {"label": "section-change", "a": a0, "b": a1},
        {"label": "same-title-cross-deck", "a": a1, "b": b0},
        {"label": "section-change-b", "a": b0, "b": b1},
    ]
    driver = CAPTURE_DRIVER.replace("__CASES__", json.dumps(cases))
    full = (TIMING_DRIVER.split("window.__run = function")[0] + driver)
    log = _drive(renderer, theme=_theme_for_captured(a0), driver=full,
                 budget_ms=60000)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    # Section change within one deck: Transition, no blank frames.
    assert log["section-change"]["plan"] == \
        "transition_out+transition_in", log["section-change"]
    assert log["section-change"]["blankFrames"] == 0
    assert log["section-change"]["errs"] == []
    # Same title, different deck (awareness OFF in these payloads):
    # Exit then Entry, never a same-source Transition.
    assert log["same-title-cross-deck"]["plan"] == "out+in", \
        log["same-title-cross-deck"]
    assert log["section-change-b"]["plan"] == \
        "transition_out+transition_in", log["section-change-b"]
    assert log["section-change-b"]["blankFrames"] == 0


def _theme_for_captured(payload):
    return payload["theme_data"]


@pytest.mark.parametrize("renderer", __import__(
    "tests.harness.display_page", fromlist=["RENDERERS"]).RENDERERS)
def test_deck_payload_without_id_logs_error_and_is_not_same_deck(renderer):
    from tests.harness.display_page import CHROME, THEME, _drive
    from tests.test_an3_animation_panel import TIMING_DRIVER

    if CHROME is None:
        pytest.skip("no Chrome installed")
    theme = copy.deepcopy(THEME)
    theme["containers"][0]["type"] = "verse"
    driver = CAPTURE_DRIVER.replace("__CASES__", json.dumps([
        {"label": "missing-id",
         "a": {"action": "display", "kind": "freeform", "content": "slide",
               "text": "Alpha.", "ref": "Hymn · Verse",
               "deck_title": "Hymn", "slots": {"custom": "Alpha."},
               "theme_data": theme},
         "b": {"action": "display", "kind": "freeform", "content": "slide",
               "text": "Beta.", "ref": "Hymn · Chorus",
               "deck_title": "Hymn", "slots": {"custom": "Beta."},
               "theme_data": theme}},
    ]))
    full = (TIMING_DRIVER.split("window.__run = function")[0] + driver)
    log = _drive(renderer, theme=theme, driver=full, budget_ms=60000)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    entry = log["missing-id"]
    # No title fallback: not the same deck, so awareness OFF gives
    # Exit then Entry, and the missing id is logged as an error.
    assert entry["plan"] == "out+in", entry
    assert any("deck_id" in e for e in entry["errs"]), entry
