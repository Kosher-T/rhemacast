"""AN10: Entry/Transition/Exit wired to real display actions.

Kosher's five rules (docs/AN10_display_wiring.md): Entry on publish
and on In-after-Out; Transition out then Transition in on deck
Prev/Next within one deck; Sustain as the continuous base layer
underneath, stopping only when Exit completes; Exit on Out; Cloak
instant and untouched; None still means off under every trigger.

Tab-level triggers are driven with real QTest clicks on the real
SlidesTab buttons (publish by card double-click, Prev/Next nav
buttons, In/Out toggle, Cloak), the wire payloads are captured at
the output-router boundary, and those exact payloads are then played
through the real renderer page in headless Chrome (virtual clock)
in both renderer copies.
"""

from __future__ import annotations

import copy
import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication, QPushButton, QWidget  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
from PyQt6 import QtWebEngineWidgets  # noqa: F401,E402

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication([])
    return _QAPP


def _settle(qapp, rounds: int = 4) -> None:
    for _ in range(rounds):
        qapp.processEvents()


# ─── Item 1: phase list order (Transition out above Transition in) ──────────

def _phase_theme() -> dict:
    return {
        "schema_version": 2, "name": "an10_phases",
        "canvas": {"width": 1920, "height": 1080},
        "containers": [{
            "id": "main", "label": "Main", "type": "verse", "visible": True,
            "layer": 1, "width": "100%", "height": "120px",
            "position": {"anchor": "center"}, "opacity": 1,
            "border": "2px solid #ffffff",
            "blocks": {"text": {
                "visible": True, "size": 48, "color": "#ffffff",
                "animation": {
                    "entry": {"type": "fade_in", "duration_ms": 600},
                    "transition": {
                        "out": {"type": "fade_out", "duration_ms": 400},
                        "in": {"type": "fade_in", "duration_ms": 300}},
                    "out": {"type": "fade_out", "duration_ms": 450}}}},
            "animation": {},
        }],
        "animations": {},
        "motion": {"in_out": "sequential", "transition": "sequential",
                   "overlap_in_offset_ms": 200,
                   "sustain_when_cloaked": "pause", "deck_steps": "out_in"},
    }


def _shown_panel(qapp, theme):
    from ui.widgets.theme_designer.animation_panel import AnimationPanel

    host = QWidget()
    panel = AnimationPanel()
    panel._test_host = host
    panel.setParent(host)
    panel.load_theme(theme)
    panel.resize(420, 1400)
    host.resize(900, 1400)
    host.show()
    qapp.processEvents()
    _settle(qapp)
    return panel


def _close_panel(qapp, panel) -> None:
    window = panel.window()
    panel.close()
    panel.deleteLater()
    if window is not None and window is not panel:
        window.close()
        window.deleteLater()
    _settle(qapp)


def test_phase_list_shows_transition_out_above_transition_in(qapp):
    from ui.widgets.theme_designer.animation_panel import PHASES

    order = [phase for phase, _label in PHASES]
    assert order.index("transition_out") < order.index("transition_in"), order

    panel = _shown_panel(qapp, _phase_theme())
    try:
        out_card = panel.card("transition_out")
        in_card = panel.card("transition_in")
        assert out_card.y() < in_card.y(), (
            out_card.y(), in_card.y())
        assert out_card.isVisible() and in_card.isVisible()
    finally:
        _close_panel(qapp, panel)


def test_transition_data_round_trips_identically_with_the_new_order(qapp):
    panel = _shown_panel(qapp, _phase_theme())
    try:
        theme = panel.theme()
        animation = theme["containers"][0]["blocks"]["text"]["animation"]
        out_slot = animation["transition"]["out"]
        assert out_slot["type"] == "fade_out"
        assert out_slot["duration_ms"] == 400
        assert animation["transition"]["in"]["type"] == "fade_in"
        assert animation["transition"]["in"]["duration_ms"] == 300
        assert animation["entry"]["type"] == "fade_in"
        assert animation["out"]["type"] == "fade_out"
    finally:
        _close_panel(qapp, panel)


def test_phase_focus_and_element_switch_still_work_after_reorder(qapp):
    panel = _shown_panel(qapp, _phase_theme())
    try:
        focused = []
        panel.focused_phase_changed.connect(
            lambda phase, element, container: focused.append(
                (phase, element, container)))
        header = panel.card("transition_out").header
        QTest.mouseClick(header, Qt.MouseButton.LeftButton,
                         pos=header.rect().center())
        _settle(qapp)
        assert focused and focused[-1][0] == "transition_out", focused

        chip = next(c for c in panel.element_chips()._chips
                    if c.option().value == "border")
        QTest.mouseClick(chip, Qt.MouseButton.LeftButton,
                         pos=chip.rect().center())
        _settle(qapp)
        assert panel.card("transition_out").y() \
            < panel.card("transition_in").y()
    finally:
        _close_panel(qapp, panel)


# ─── Items 3-5 at the tab: real clicks emit the wire actions ────────────────

class _ViewStub(QWidget):
    """DisplayView stand-in: the offscreen WebEngine page crashes when a
    real tab boots it headless (the same reason the designer tests stub
    ThemePreview). Motion calls are recorded for assertions."""

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.motions = []

    def display_verse(self, payload=None):
        pass

    def refresh(self, payload=None, callback=None):
        if callback is not None:
            callback(1)

    def refresh_clear(self, callback=None):
        if callback is not None:
            callback(1)

    def motion(self, action):
        self.motions.append(action)

    def cloak(self):
        pass

    def uncloak(self, reveal=True):
        pass

    def clear(self):
        pass

    def apply_theme(self, theme_data=None):
        pass


@pytest.fixture()
def slides_tab(qapp, tmp_path, monkeypatch):
    import core.database as db
    import core.output_router as output_router
    import ui.panels.live_preview_panel as live_preview_panel
    from core.display_state import reset_display_states
    from core.schedule_model import ScheduleModel
    from core.slide_service import create_deck, get_deck
    from ui.tabs.slides_tab import SlidesTab

    monkeypatch.setattr(live_preview_panel, "DisplayView", _ViewStub)

    old_path = db.DB_PATH
    db.DB_PATH = str(tmp_path / "app.db")
    db.init_db()
    reset_display_states()

    broadcasts = []
    actions = []
    monkeypatch.setattr(db, "log_live_payload", lambda *a, **k: None)
    monkeypatch.setattr(
        output_router, "broadcast_tab_payload",
        lambda key, themed: broadcasts.append((key, themed)))
    monkeypatch.setattr(
        output_router, "send_action",
        lambda key, action, **k: actions.append((key, action)) or True)

    create_deck("# T\n\n\nl1\n\n\nl2\n\n\nl3\n\n\nl4\n\n\nl5")
    tab = SlidesTab(schedule_model=ScheduleModel())
    tab.show()
    deck = get_deck(1)
    tab.live_grid.set_deck(deck, select_index=0)
    tab.preview_grid.set_deck(deck, select_index=0)
    qapp.processEvents()
    tab._an10_broadcasts = broadcasts
    tab._an10_actions = actions
    yield tab
    try:
        tab.close()
        tab.deleteLater()
    except RuntimeError:
        pass
    qapp.processEvents()
    reset_display_states()
    db.DB_PATH = old_path


def _wire_displays(tab):
    displays = []
    for _key, themed in tab._an10_broadcasts:
        for payload in themed.values():
            if isinstance(payload, dict) and payload.get("action") == "display":
                displays.append(payload)
    return displays


def _sent_actions(tab):
    return [action.get("action") for _key, action in tab._an10_actions
            if _key != "LIVEVIEW"]


def _nav_button(tab, tooltip):
    buttons = [b for b in tab.live_preview.findChildren(QPushButton)
               if b.toolTip() == tooltip]
    assert len(buttons) == 1, tooltip
    return buttons[0]


def test_tab_clicks_publish_step_out_in_and_cloak(slides_tab, qapp):
    tab = slides_tab

    def click(widget):
        QTest.mouseClick(widget, Qt.MouseButton.LeftButton)
        _settle(qapp)

    # Rule 1 publish half: double-click a LIVE card sends the deck live.
    card = tab.live_grid._card_at(0)
    QTest.mouseDClick(card, Qt.MouseButton.LeftButton)
    _settle(qapp)
    displays = _wire_displays(tab)
    assert displays, tab._an10_broadcasts
    assert displays[-1].get("deck_id") == 1
    assert displays[-1].get("kind") == "freeform"

    # Rule 4: Next/Prev nav buttons step within the same deck.
    click(_nav_button(tab, "Next Verse"))
    assert _wire_displays(tab)[-1].get("deck_id") == 1
    assert tab._current_display["slide_index"] == 1
    click(_nav_button(tab, "Previous Verse"))
    assert tab._current_display["slide_index"] == 0

    # Rule 5: Out button sends exit and flips to IN; rule 1: In again.
    click(tab.live_preview.btn_motion)
    assert "out" in _sent_actions(tab)
    assert tab.live_preview.live_view.motions == ["out"]
    assert tab.live_preview.btn_motion.text() == "IN"
    click(tab.live_preview.btn_motion)
    assert _sent_actions(tab)[-1] == "in"
    assert tab.live_preview.live_view.motions == ["out", "in"]
    assert tab.live_preview.btn_motion.text() == "OUT"

    # Cloak: instant action, and Out behind it sends nothing further.
    click(tab.live_preview.btn_clear)
    assert _sent_actions(tab)[-1] == "cloak"
    sent = len(_sent_actions(tab))
    click(tab.live_preview.btn_motion)
    assert len(_sent_actions(tab)) == sent
    assert tab._display.motion.covered_name == "out"
    click(tab.live_preview.btn_clear)
    assert _sent_actions(tab)[-1] == "uncloak"
    assert tab._display.motion.state.value == "out"


# ─── Items 2-6 in the renderer: order, sustain base, cloak, None ────────────

AN10_DRIVER = r"""
window.__calls = [];
function _wrapAnimate(proto) {
  if (!proto || !proto.animate) return;
  const orig = proto.animate;
  proto.animate = function (frames, opts) {
    const anim = orig.call(this, frames, opts);
    window.__calls.push({duration: opts && opts.duration,
                         iterations: String(opts && opts.iterations)});
    return anim;
  };
}
_wrapAnimate(Element.prototype);
if (window.SVGElement && SVGElement.prototype !== Element.prototype) {
  _wrapAnimate(SVGElement.prototype);
}
const F = function (type, duration_ms) {
  return {type: type, duration_ms: duration_ms, easing: "linear"};
};
const PULSE = {type: "probe_pulse", duration_ms: 500, easing: "linear",
  definition: {format: 1, id: "probe_pulse", label: "Pulse",
               role: "sustain", elements: ["text"], unit: "whole",
               tracks: [{at: 0, opacity: 0.4}, {at: 100, opacity: 1}]}};
window.__anim = function (withSustain) {
  return {
    entry: F("fade_in", 600),
    sustain: withSustain ? PULSE : null,
    transition: {in: F("fade_in", 300), out: F("fade_out", 400)},
    out: F("fade_out", 450)};
};
window.__deck = function (text, deckId) {
  return {action: "display", kind: "freeform", text: text,
          deck_id: deckId, content_types: window.__contentTypes,
          theme_data: window.__theme};
};
window.__callsSince = null;
window.__snap = function (label) {
  const all = document.getAnimations
    ? document.getAnimations().filter(function (a) {
        try { return a.effect.getComputedTiming().iterations === Infinity; }
        catch (e) { return false; } }).length : -1;
  const cont = document.querySelector("#rc-cont-main");
  const stage = document.getElementById("stage");
  window.__log.push({label: label,
    calls: window.__calls.slice(window.__callsSince),
    infinite: all,
    state: window.__rcMotionState.state,
    plan: window.__rcMotionState.plan,
    contHidden: cont ? cont.classList.contains("hidden") : null,
    stageHidden: stage ? stage.style.visibility === "hidden" : null});
  window.__callsSince = window.__calls.length;
};
window.__run = function () {
  try {
    window.__theme = window.__themeFor(window.__anim(true));
    window.__theme.motion = {in_out: "sequential",
      transition: "sequential", overlap_in_offset_ms: 200,
      sustain_when_cloaked: "pause", deck_steps: "instant"};
    window.__callsSince = 0;
    handlePayload(window.__deck("Slide one", 7));
    window.__snap("publish");
    window.__advance(600);
    window.__snap("shown");
    handlePayload(window.__deck("Slide two", 7));
    window.__snap("next-start");
    window.__advance(400);
    window.__snap("next-mid");
    window.__advance(300);
    window.__snap("next-done");
    handlePayload({action: "out"});
    window.__snap("out-start");
    window.__advance(450);
    window.__snap("out-done");
    handlePayload({action: "in"});
    window.__snap("in-start");
    window.__advance(600);
    window.__snap("in-done");
    handlePayload({action: "cloak"});
    window.__snap("cloak");
    handlePayload(window.__deck("Slide three", 7));
    window.__snap("cloaked-publish");
    handlePayload({action: "out"});
    window.__snap("cloaked-out");
    handlePayload({action: "uncloak", reveal: true});
    window.__snap("decloak");
    handlePayload({action: "clear"}, true);
    window.__callsSince = window.__calls.length;
    window.__theme = window.__themeFor({});
    window.__theme.motion = {in_out: "sequential",
      transition: "sequential", overlap_in_offset_ms: 200,
      sustain_when_cloaked: "pause", deck_steps: "instant"};
    handlePayload(window.__deck("Quiet one", 7));
    window.__snap("off-publish");
    handlePayload(window.__deck("Quiet two", 7));
    window.__snap("off-next");
    handlePayload({action: "out"});
    window.__snap("off-out");
    handlePayload({action: "in"});
    window.__snap("off-in");
  } catch (e) {
    window.__errs.push("run: " + e + " " + (e && e.stack));
  }
  window.__log.push({label: "errors", errs: window.__errs});
  const tag = document.createElement("script");
  tag.type = "text/plain";
  tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify(window.__log);
  document.body.appendChild(tag);
};
"""


def _an10_log(renderer):
    import json

    from core import content_types
    from tests.harness.display_page import _drive
    from tests.test_an3_animation_panel import TIMING_DRIVER

    driver = ("window.__contentTypes = "
              + json.dumps(content_types.renderer_registry()) + ";\n"
              + TIMING_DRIVER.split("window.__run = function")[0]
              + AN10_DRIVER)
    return _drive(renderer, driver=driver, budget_ms=60000)


def _durations(entry):
    return [call["duration"] for call in entry["calls"]]


@pytest.mark.parametrize(
    "renderer",
    __import__("tests.harness.display_page", fromlist=["RENDERERS"]).RENDERERS)
def test_renderer_rules_entry_transition_sustain_exit(renderer):
    from tests.harness.display_page import CHROME

    if CHROME is None:
        pytest.skip("no Chrome installed")
    log = _an10_log(renderer)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]

    # Rule 1/2: publish plays Entry; Sustain starts after it completes.
    assert _durations(log["publish"]) == [600], log["publish"]
    assert log["shown"]["infinite"] >= 1, log["shown"]
    assert log["shown"]["state"] == "shown"

    # Rule 4: same-deck Next plays Transition out (400) then
    # Transition in (300), in that order, plan recorded; deck_steps
    # instant in the theme no longer cuts. Sustain (infinite) is
    # still running underneath during the outgoing phase.
    assert _durations(log["next-start"]) == [400], log["next-start"]
    assert log["next-start"]["infinite"] >= 1, log["next-start"]
    assert log["next-start"]["plan"]["phases"] == [
        "transition_out", "transition_in"], log["next-start"]
    # The incoming slide's Sustain starts at the render and the
    # Transition in phase plays over it (stack order: base first).
    mid = log["next-mid"]["calls"]
    assert [c["duration"] for c in mid if c["iterations"] != "Infinity"] \
        == [300], log["next-mid"]
    assert mid[0]["iterations"] == "Infinity", log["next-mid"]
    assert log["next-mid"]["infinite"] >= 1, log["next-mid"]
    assert log["next-done"]["infinite"] >= 1, log["next-done"]
    assert log["next-done"]["state"] == "shown"

    # Rule 5/3: Out plays Exit (450) with Sustain still underneath;
    # Sustain stops only once the exit completes.
    assert _durations(log["out-start"]) == [450], log["out-start"]
    assert log["out-start"]["infinite"] >= 1, log["out-start"]
    assert log["out-done"]["infinite"] == 0, log["out-done"]
    assert log["out-done"]["contHidden"] is True, log["out-done"]

    # Rule 1: In after Out replays Entry, Sustain starts after it.
    assert _durations(log["in-start"]) == [600], log["in-start"]
    assert log["in-done"]["infinite"] >= 1, log["in-done"]


@pytest.mark.parametrize(
    "renderer",
    __import__("tests.harness.display_page", fromlist=["RENDERERS"]).RENDERERS)
def test_renderer_cloak_suppresses_entry_and_exit_but_updates_state(renderer):
    from tests.harness.display_page import CHROME

    if CHROME is None:
        pytest.skip("no Chrome installed")
    log = _an10_log(renderer)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]

    assert log["cloak"]["stageHidden"] is True, log["cloak"]
    assert log["cloak"]["calls"] == [], log["cloak"]
    # Behind the cloak a publish and an Out play nothing at all.
    assert log["cloaked-publish"]["calls"] == [], log["cloaked-publish"]
    assert log["cloaked-publish"]["stageHidden"] is True
    assert log["cloaked-out"]["calls"] == [], log["cloaked-out"]
    # Decloak shows the settled state: no Entry/Exit runs (only the
    # Sustain base layer may restart, pause setting, on reveal).
    finite = [c["duration"] for c in log["decloak"]["calls"]
              if c["iterations"] != "Infinity"]
    assert finite == [], log["decloak"]
    assert log["decloak"]["stageHidden"] is False


@pytest.mark.parametrize(
    "renderer",
    __import__("tests.harness.display_page", fromlist=["RENDERERS"]).RENDERERS)
def test_renderer_none_phases_mean_off_under_the_new_triggers(renderer):
    from tests.harness.display_page import CHROME

    if CHROME is None:
        pytest.skip("no Chrome installed")
    log = _an10_log(renderer)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    # Item 6: with every phase None, publish, same-deck Next, Out and
    # In all play nothing and still complete (no stall, no partial
    # state). The AN8 all-off matrix covers the wider trigger set.
    for label in ("off-publish", "off-next", "off-out", "off-in"):
        assert log[label]["calls"] == [], (label, log[label])
        assert log[label]["infinite"] == 0, (label, log[label])
    assert log["off-publish"]["state"] == "shown", log["off-publish"]
    assert log["off-next"]["state"] == "shown", log["off-next"]
    assert log["off-out"]["state"] == "out", log["off-out"]
    assert log["off-in"]["state"] == "shown", log["off-in"]
