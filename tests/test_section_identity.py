"""Deck sections are invisible to the display.

Moving within a section and across a section boundary of the same
deck must look exactly the same: same animation, same timing, no
blank frame, however the slide is sent.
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
        app = QApplication(["section-identity"])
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


def _deck_slides():
    slides = []
    for section, count in (("Verse", 50), ("Chorus", 40), ("Bridge", 30)):
        for i in range(count):
            slides.append({"section": section,
                           "text": f"{section} line {i}"})
    return slides


@pytest.fixture()
def tab(qapp):
    from core.schedule_model import ScheduleModel
    from core.slide_service import create_deck_from_slides
    from ui.tabs.slides_tab import SlidesTab

    deck = create_deck_from_slides(title="Hymn", slides=_deck_slides())
    widget = SlidesTab(schedule_model=ScheduleModel())
    widget.show()
    qapp.processEvents()
    widget.preview_grid.set_deck(deck, select_index=0)
    qapp.processEvents()
    QTest.mouseDClick(widget.preview_grid._card_at(0),
                      Qt.MouseButton.LeftButton)
    _settle(qapp, 1.0)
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


def _settle(qapp, seconds=0.7):
    end = time.time() + seconds
    while time.time() < end:
        qapp.processEvents()
        time.sleep(0.02)


def _payload(widget):
    return copy.deepcopy(widget._display.live_payload)


def _click_live(qapp, widget, index):
    QTest.mouseClick(widget.live_grid._card_at(index),
                     Qt.MouseButton.LeftButton)
    qapp.processEvents()
    _settle(qapp, 0.5)
    return _payload(widget)


def test_real_send_paths_carry_only_slots_text(qapp, tab):
    """Every real send path produces the same payload shape across a
    section boundary: same deck_id, body only in slots, and the ref
    is the only section-shaped difference."""
    widget, deck = tab
    payloads = [_payload(widget)]
    payloads.append(_click_live(qapp, widget, 1))    # within section
    payloads.append(_click_live(qapp, widget, 50))   # across to Chorus
    widget._step_live(1)                             # Next within Chorus
    qapp.processEvents()
    _settle(qapp, 0.5)
    payloads.append(_payload(widget))
    widget.song_nav_step(1)                          # Next Section (deferred)
    widget._end_song_nav()
    qapp.processEvents()
    _settle(qapp, 0.5)
    payloads.append(_payload(widget))
    for payload in payloads:
        assert payload.get("deck_id") == deck["id"], payload
        assert payload.get("text") in (None, ""), payload
        assert payload["slots"]["custom"], payload


DRIVER = r"""
window.__calls = [];
const _origPlay = _playElementAnimation;
_playElementAnimation = function (el, def, opts) {
  window.__calls.push({phase: (opts && opts.phase) || "?",
                      type: def && def.type});
  return _origPlay.apply(this, arguments);
};
window.__case = function (label, a, b) {
  handlePayload({action: "clear"}, true);
  window.__advance(50);
  handlePayload(a);
  window.__advance(2500);
  window.__calls = [];
  _lastPlan = null;
  handlePayload(b);
  const plan = _lastPlan ? _lastPlan.phases.join("+") + "/" + _lastPlan.order : null;
  const callsAt0 = window.__calls.slice();
  const frames = [];
  for (let t = 0; t <= 1600; t += 16) {
    const stage = document.getElementById("stage");
    frames.push({empty: !stage || !stage.textContent.trim()});
    window.__advance(16);
  }
  window.__log.push({label: label, plan: plan, callsAt0: callsAt0,
                     calls: window.__calls.slice(),
                     blankFrames: frames.filter(f => f.empty).length});
  handlePayload({action: "clear"}, true);
  window.__advance(50);
};
window.__run = function () {
  try {
    for (const pc of __CASES__) {
      window.__case(pc.label, pc.a, pc.b);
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


@pytest.mark.parametrize("renderer", __import__(
    "tests.harness.display_page", fromlist=["RENDERERS"]).RENDERERS)
@pytest.mark.parametrize("aware", [False, True])
def test_section_crossing_matches_within_section(qapp, tab, renderer, aware):
    from tests.harness.display_page import CHROME, _drive
    from tests.test_an3_animation_panel import TIMING_DRIVER

    if CHROME is None:
        pytest.skip("no Chrome installed")
    widget, _deck = tab
    p0 = _payload(widget)
    p_within = _click_live(qapp, widget, 1)
    p_last_verse = _click_live(qapp, widget, 49)
    p_chorus = _click_live(qapp, widget, 50)
    for payload in (p0, p_within, p_last_verse, p_chorus):
        payload["content_aware_transition"] = aware
    cases = [
        {"label": "within", "a": p0, "b": p_within},
        {"label": "across", "a": p_last_verse, "b": p_chorus},
    ]
    driver = (TIMING_DRIVER.split("window.__run = function")[0]
              + DRIVER.replace("__CASES__", json.dumps(cases)))
    log = _drive(renderer, theme=p0["theme_data"], driver=driver,
                 budget_ms=60000)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    within, across = log["within"], log["across"]
    # Identical decisions apart from the text itself.
    assert within["plan"] == across["plan"], (within, across)
    assert [c["phase"] for c in within["calls"]] == \
        [c["phase"] for c in across["calls"]], (within, across)
    assert within["plan"] is not None, within
    assert within["blankFrames"] == 0, within
    assert across["blankFrames"] == 0, across
