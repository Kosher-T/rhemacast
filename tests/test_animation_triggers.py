"""ANIMATION TRIGGERS: FINAL RULE.

One decision decides Entry / Exit / Transition / nothing from what is
visible on this output and what is coming in. A deck is one source;
all scripture is one source; a section is never a source. Which
button, key, tab or queue sent it does not matter.

awareness OFF              awareness ON
In/Out button and hotkey   Entry / Exit              Entry / Exit
same deck, any section     Transition                Transition
scripture to scripture     Transition                Transition
deck A to different deck   Exit, then Entry          Transition
deck to scripture / back   Exit, then Entry          Exit, then Entry
anything else              NOTHING                   NOTHING

First content on an empty screen: Entry. Cloak, uncloak, Clear,
identical resend, theme/setting changes, renames, selecting without
sending, and loading: NOTHING. Sustain and Play all unchanged.
"""

from __future__ import annotations

import copy
import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
from PyQt6 import QtWebEngineWidgets  # noqa: F401,E402

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["trig"])
    return _QAPP


RENDERERS = __import__(
    "tests.harness.display_page", fromlist=["RENDERERS"]).RENDERERS

# Distinct durations identify the phase that actually ran:
#   entry 310, exit (out slot) 320, transition out 420, transition in 410.
DUR = {"entry": 310, "exit": 320, "trans_out": 420, "trans_in": 410}


def _theme():
    from tests.harness.display_page import THEME

    theme = copy.deepcopy(THEME)
    theme["containers"][0]["type"] = "verse"
    theme["animations"] = {
        "entry_anim": {
            "type": "fade_up", "duration_ms": DUR["entry"],
            "easing": "linear",
            "keyframes": [{"at": 0, "opacity": 0, "translate_y": 20},
                          {"at": 100, "opacity": "base"}]},
        "exit_anim": {
            "type": "fade_out", "duration_ms": DUR["exit"],
            "easing": "linear",
            "keyframes": [{"at": 0, "opacity": "base"},
                          {"at": 100, "opacity": 0}]},
        "trans_out_anim": {
            "type": "fade_down", "duration_ms": DUR["trans_out"],
            "easing": "linear",
            "keyframes": [{"at": 0, "opacity": "base"},
                          {"at": 100, "opacity": 0, "translate_y": 20}]},
        "trans_in_anim": {
            "type": "fade_in", "duration_ms": DUR["trans_in"],
            "easing": "linear",
            "keyframes": [{"at": 0, "opacity": 0},
                          {"at": 100, "opacity": "base"}]},
    }
    theme["containers"][0]["blocks"]["text"]["animation"] = {
        "entry": "entry_anim",
        "transition": {"out": "trans_out_anim", "in": "trans_in_anim"},
        "out": "exit_anim",
    }
    return theme


DRIVER = r"""
window.__durations = function () {
  // Document-wide: an overlap outgoing phase plays on the cloned
  // layer, not on the incoming element.
  if (!document.getAnimations) return [];
  return document.getAnimations()
    .filter(a => a.playState === "running")
    .map(a => Math.round(a.effect.getTiming().duration))
    .sort((x, y) => x - y);
};
window.__state = function () {
  const dyn = document.querySelector("#rc-cont-main");
  return {
    plan: _lastPlan ? _lastPlan.phases.join("+") + "/" + _lastPlan.order : null,
    motion: (window.__rcMotionState || {}).state || null,
    hidden: dyn ? dyn.classList.contains("hidden") : null,
    text: dyn ? dyn.textContent : null,
    durations: window.__durations(),
  };
};
window.__send = function (p) { handlePayload(p); };
window.__settle = function () { window.__advance(2500); };
window.__case = function (label, a, b) {
  handlePayload({action: "clear"}, true);
  window.__advance(50);
  window.__send(a);
  window.__settle();
  _lastPlan = null;
  window.__send(b);
  const at0 = window.__state();
  window.__advance(2000);
  const end = window.__state();
  window.__log.push({label: label, at0: at0, end: end});
  handlePayload({action: "clear"}, true);
  window.__advance(50);
};
window.__slide = function (text, ref, deckId, aware) {
  const p = {action: "display", kind: "freeform", content: "slide",
             text: text, ref: ref, deck_title: "Deck",
             content_types: window.__contentTypes,
             theme_data: window.__theme};
  if (deckId !== undefined) p.deck_id = deckId;
  if (aware !== undefined) p.content_aware_transition = aware;
  return p;
};
window.__verse = function (text, ref, aware) {
  const p = {action: "display", kind: "scripture", content: "verse",
             text: text, reference: ref,
             content_types: window.__contentTypes,
             theme_data: window.__theme};
  if (aware !== undefined) p.content_aware_transition = aware;
  return p;
};
window.__other = function (text) {
  return {action: "display", kind: "other", content: "other",
          text: text, ref: text,
          content_types: window.__contentTypes,
          theme_data: window.__theme};
};
window.__run = function () {
  try {
    const S = window.__slide, V = window.__verse;
    window.__case("same-deck-section-off",
      S("Alpha verse.", "Deck · Verse 1", 7),
      S("Beta verse.", "Deck · Chorus", 7));
    window.__case("same-deck-section-no-id-on-b",
      S("Alpha verse.", "Deck · Verse 1", 7),
      S("Beta verse.", "Deck · Chorus", undefined));
    window.__case("same-deck-section-no-id-on-a",
      S("Alpha verse.", "Deck · Verse 1", undefined),
      S("Beta verse.", "Deck · Chorus", 7));
    window.__case("deck-a-to-b-off",
      S("Alpha verse.", "DeckA", 7), S("Gamma verse.", "DeckB", 9));
    window.__case("deck-a-to-b-on",
      S("Alpha verse.", "DeckA", 7), S("Gamma verse.", "DeckB", 9, true));
    window.__case("deck-to-scripture-off",
      S("Alpha verse.", "DeckA", 7), V("In the beginning.", "Genesis 1:1"));
    window.__case("deck-to-scripture-on",
      S("Alpha verse.", "DeckA", 7),
      V("In the beginning.", "Genesis 1:1", true));
    window.__case("scripture-to-deck-off",
      V("In the beginning.", "Genesis 1:1"), S("Alpha verse.", "DeckA", 7));
    window.__case("scripture-to-deck-on",
      V("In the beginning.", "Genesis 1:1"),
      S("Alpha verse.", "DeckA", 7, true));
    window.__case("scripture-to-scripture-off",
      V("In the beginning.", "Genesis 1:1"),
      V("The earth was formless.", "Genesis 1:2"));
    window.__case("scripture-to-scripture-on",
      V("In the beginning.", "Genesis 1:1"),
      V("The earth was formless.", "Genesis 1:2", true));
    window.__case("identical-resend",
      S("Alpha verse.", "DeckA", 7), S("Alpha verse.", "DeckA", 7));
    window.__case("other-to-other",
      window.__other("First other."), window.__other("Second other."));
    // First content on an empty screen: Entry only.
    handlePayload({action: "clear"}, true);
    window.__advance(50);
    _lastPlan = null;
    window.__send(S("Alpha verse.", "DeckA", 7));
    window.__log.push({label: "first-content", at0: window.__state()});
    window.__settle();
    // In/Out button path: exit then entry, nothing else.
    _lastPlan = null;
    window.__send({action: "out"});
    const outState = window.__state();
    window.__advance(2000);
    _lastPlan = null;
    window.__send({action: "in"});
    const inState = window.__state();
    window.__log.push({label: "out-in-button", out: outState, in: inState});
    window.__settle();
    // Clear: NOTHING (no exit animation, hidden at once).
    _lastPlan = null;
    window.__send({action: "clear"});
    const clearState = window.__state();
    window.__log.push({label: "clear", at0: clearState});
    window.__advance(2000);
    // Cloak staging and uncloak: NOTHING.
    window.__send(S("Alpha verse.", "DeckA", 7));
    window.__settle();
    window.__send({action: "cloak"});
    _lastPlan = null;
    window.__send(S("Beta verse.", "Deck · Chorus", 7));
    const cloaked = window.__state();
    window.__send({action: "uncloak"});
    const uncloaked = window.__state();
    window.__log.push({label: "cloak-staging", cloaked: cloaked,
                       uncloaked: uncloaked});
    handlePayload({action: "clear"}, true);
    window.__advance(50);
    // Section crossing never blanks: sample hidden/text through it.
    window.__send(S("Alpha verse.", "Deck · Verse 1", 7));
    window.__settle();
    _lastPlan = null;
    window.__send(S("Beta verse.", "Deck · Chorus", 7));
    const frames = [];
    for (let t = 0; t <= 1600; t += 16) {
      const s = window.__state();
      frames.push({t: t, hidden: s.hidden, empty: !s.text});
      window.__advance(16);
    }
    window.__log.push({label: "section-no-blank", frames: frames,
                       plan: _lastPlan ? _lastPlan.phases.join("+") : null});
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


def _drive(renderer):
    from core import content_types
    from tests.harness.display_page import _drive
    from tests.test_an3_animation_panel import TIMING_DRIVER

    full = ("window.__contentTypes = "
            + json.dumps(content_types.renderer_registry()) + ";\n"
            + TIMING_DRIVER.split("window.__run = function")[0]
            + DRIVER)
    return _drive(renderer, theme=_theme(), driver=full, budget_ms=60000)


def _phases(entry):
    """Phase names inferred from the plan string, e.g. out+in/sequential."""
    plan = entry["at0"]["plan"] or ""
    return plan.split("/")[0]


@pytest.mark.parametrize("renderer", RENDERERS)
def test_trigger_table(renderer):
    from tests.harness.display_page import CHROME

    if CHROME is None:
        pytest.skip("no Chrome installed")
    log = _drive(renderer)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]

    def check(label, phases, out_dur, in_dur):
        entry = log[label]
        assert _phases(entry) == phases, (label, entry)
        assert entry["at0"]["durations"] == ([out_dur] if out_dur else []), \
            (label, entry)
        end = entry["end"]
        assert end["durations"] == ([in_dur] if in_dur else []) \
            or (in_dur is None and end["durations"] == []), (label, entry)

    # same deck, any section: Transition, both settings.
    check("same-deck-section-off", "transition_out+transition_in",
          DUR["trans_out"], DUR["trans_in"])
    # A deck payload without deck_id is never the same deck (no title
    # fallback): awareness OFF gives Exit then Entry.
    for label in ("same-deck-section-no-id-on-b",
                  "same-deck-section-no-id-on-a"):
        check(label, "out+in", DUR["exit"], DUR["entry"])
    # deck A to a different deck: OFF = Exit then Entry.
    check("deck-a-to-b-off", "out+in", DUR["exit"], DUR["entry"])
    # ON = Transition (overlap when the theme supports it).
    entry = log["deck-a-to-b-on"]
    assert _phases(entry) == "transition_out+transition_in", entry
    assert "/overlap" in entry["at0"]["plan"], entry
    # deck <-> scripture: Exit then Entry under both settings.
    for label in ("deck-to-scripture-off", "deck-to-scripture-on",
                  "scripture-to-deck-off", "scripture-to-deck-on"):
        check(label, "out+in", DUR["exit"], DUR["entry"])
    # scripture to scripture: Transition under both settings.
    for label in ("scripture-to-scripture-off", "scripture-to-scripture-on"):
        check(label, "transition_out+transition_in",
              DUR["trans_out"], DUR["trans_in"])
    # Identical resend and other-to-other: NOTHING plays.
    for label in ("identical-resend", "other-to-other"):
        entry = log[label]
        assert entry["at0"]["plan"] is None, (label, entry)
        assert entry["at0"]["durations"] == [], (label, entry)
        assert entry["end"]["durations"] == [], (label, entry)
    # The new content still landed in the nothing cases.
    assert "Alpha" in log["identical-resend"]["end"]["text"]
    assert "Second" in log["other-to-other"]["end"]["text"]

    first = log["first-content"]
    assert first["at0"]["durations"] == [DUR["entry"]], first
    assert first["at0"]["plan"] is None, first

    out_in = log["out-in-button"]
    assert out_in["out"]["durations"] == [DUR["exit"]], out_in
    assert out_in["in"]["durations"] == [DUR["entry"]], out_in

    clear = log["clear"]
    assert clear["at0"]["durations"] == [], clear
    assert clear["at0"]["hidden"] is True, clear
    assert clear["at0"]["motion"] == "empty", clear

    cloak = log["cloak-staging"]
    assert cloak["cloaked"]["durations"] == [], cloak
    assert cloak["cloaked"]["plan"] is None, cloak
    assert cloak["uncloaked"]["durations"] == [], cloak
    assert "Beta" in cloak["uncloaked"]["text"], cloak

    section = log["section-no-blank"]
    assert section["plan"] == "transition_out+transition_in", section
    assert not [f for f in section["frames"] if f["hidden"]], section
    assert not [f for f in section["frames"] if f["empty"]], section


# ─── sender side: deck identity survives every builder ──────────────────────

def test_retheme_keeps_deck_id_and_targets():
    from core.gateways import build_display_payload, retheme_payload

    theme = _theme()
    payload = build_display_payload(
        text="Body.", ref="Deck", content="slide", theme_name="t",
        theme_data=theme, deck_id=7, targets={"Lyrics": "Sung."})
    other = copy.deepcopy(theme)
    moved = retheme_payload(payload, {}, "slide", "other", other)
    assert moved["deck_id"] == 7
    assert moved["targets"] == {"Lyrics": "Sung."}
    assert moved["slots"]["custom"] == "Body."
