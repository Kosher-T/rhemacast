"""AN14 item 2: one deterministic Display sequencer.

Covers In/Out/Next/Previous/Cloak, sequential and overlap transition order,
container and slide scopes, Scripture and Decks (including cross-deck), None
phases, rapid input (latest wins), and a seeded stress run.
"""

from __future__ import annotations

import json
import pytest

RENDERERS = ["display/display.js", "ui/widgets/display_view.py"]


def _content_types_prefix() -> str:
    from core import content_types

    return ("window.__contentTypes = "
            + json.dumps(content_types.renderer_registry()) + ";\n")


def _drive(renderer: str, driver: str, theme: dict | None = None):
    from tests.harness.display_page import _drive

    full = _content_types_prefix() + driver
    return _drive(renderer, theme=theme, driver=full, budget_ms=60000)


def _log_result(renderer: str, body: str, prefix: str = "") -> dict:
    driver = prefix + r"""
window.__log = [];
window.__errs = [];
window.addEventListener("error", function (e) {
  window.__errs.push(String(e.message) + " @" + e.lineno);
});
window.__wait = function (ms) { return new Promise(r => setTimeout(r, ms)); };
window.__record = function (label, value) {
  window.__log.push({label: label, value: value});
};
window.__finishFinite = function () {
  // Headless virtual time fast-forwards our timers but not WAAPI's clock.
  // Drop finite phase animations (they would have ended by now in real
  // time) so the remaining running set can be checked for "only Sustain".
  document.getAnimations().forEach(function (a) {
    try {
      const it = a.effect.getComputedTiming().iterations;
      if (it !== Infinity) a.cancel();
    } catch (e) {}
  });
};
window.__run = async function () {
  try {
""" + body + r"""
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
    return _drive(renderer, driver)


THEMES = r"""
function __defs(dur) {
  dur = dur || 1;
  return {
    entry_a: {type: "fade_in", duration_ms: 80 * dur, easing: "linear"},
    out_a: {type: "fade_out", duration_ms: 80 * dur, easing: "linear"},
    tout_a: {type: "fade_out", duration_ms: 100 * dur, easing: "linear"},
    tin_a: {type: "fade_in", duration_ms: 120 * dur, easing: "linear"},
    pulse_a: {type: "probe_pulse", duration_ms: 40, easing: "linear",
      definition: {format: 1, id: "probe_pulse", label: "Pulse",
                   role: "sustain", elements: ["text"], unit: "whole",
                   slide_eligible: true,
                   tracks: [{at: 0, opacity: 0.6}, {at: 100, opacity: 1}]}}
  };
}
function __slots(withSustain) {
  return {
    entry: "entry_a", out: "out_a",
    transition: {out: "tout_a", in: "tin_a"},
    sustain: withSustain === false ? null : "pulse_a"
  };
}
function __containerTheme(order, withSustain) {
  return {
    schema_version: 3, name: "an14_container", animation_scope: "container",
    canvas: {width: 1920, height: 1080, background: "transparent"},
    motion: {in_out: order, transition: order,
             overlap_in_offset_ms: 30, sustain_when_cloaked: "pause",
             deck_steps: "out_in"},
    containers: [{id: "main", type: "verse", visible: true, layer: 1,
      width: "100%", height: "100%", position: {anchor: "center"},
      opacity: 1, border: "4px solid #ffffff",
      blocks: {body: {visible: true, valign: "center", gap: 12},
               text: {visible: true, size: 64, color: "#ffffff",
                      line_height: 1.2, text_align: "center",
                      animation: __slots(withSustain)}}}],
    animations: __defs()
  };
}
function __slideTheme(order, withSustain) {
  return {
    schema_version: 3, name: "an14_slide", animation_scope: "slide",
    canvas: {width: 1920, height: 1080, background: "transparent"},
    motion: {in_out: order, transition: order,
             overlap_in_offset_ms: 30, sustain_when_cloaked: "pause",
             deck_steps: "out_in"},
    containers: [{id: "main", type: "verse", visible: true, layer: 1,
      width: "100%", height: "100%", position: {anchor: "center"},
      opacity: 1,
      blocks: {body: {visible: true, valign: "center", gap: 12},
               text: {visible: true, size: 64, color: "#ffffff",
                      line_height: 1.2, text_align: "center"}}}],
    slide_animation: __slots(withSustain),
    animations: __defs()
  };
}
function __payload(theme, text, mode, n) {
  const base = {action: "display", content_types: window.__contentTypes,
                theme_data: theme, text: text};
  if (mode === "deck") {
    base.kind = "freeform";
    base.deck_id = 7 + (n % 2);          // cross-deck on odd steps
    base.ref = text;
    base.slots = {custom: text};
    base.deck_title = "Deck " + base.deck_id;
  } else {
    base.kind = "scripture";
    base.reference = "John 1:" + (n + 1);
    base.translation = "KJV";
  }
  return base;
}
"""


@pytest.mark.parametrize("renderer", RENDERERS)
def test_an14_rapid_input_latest_wins_and_only_sustain_runs(renderer):
    body = THEMES + r"""
const theme = __containerTheme("sequential", true);
handlePayload({action: "clear"}, true);
handlePayload(__payload(theme, "One", "deck", 0));
await window.__wait(150);                 // Entry done, Sustain live

// Next -> Next -> In -> Out -> Next, all inside the first durations.
handlePayload(__payload(theme, "Two", "deck", 1));
await window.__wait(15);
handlePayload(__payload(theme, "Three", "deck", 2));
await window.__wait(15);
handlePayload({action: "in"});
await window.__wait(15);
handlePayload({action: "out"});
await window.__wait(15);
handlePayload(__payload(theme, "Final target", "deck", 3));
await window.__wait(500);
window.__finishFinite();

const cont = document.getElementById("rc-cont-main");
const running = document.getAnimations().filter(a => a.playState === "running");
const nonInfinite = running.filter(function (a) {
  try { return a.effect.getComputedTiming().iterations !== Infinity; }
  catch (e) { return true; }
});
const infinite = running.filter(function (a) {
  try { return a.effect.getComputedTiming().iterations === Infinity; }
  catch (e) { return false; }
});
window.__record("final", {
  text: cont ? cont.textContent : "",
  hidden: cont ? cont.classList.contains("hidden") : null,
  state: window.__rcMotionState.state,
  sequential: window.__rcDisplaySequencerState(),
  nonInfinite: nonInfinite.length,
  infinite: infinite.length
});

// Cloak while a transition is running must cancel at once and cover it.
handlePayload(__payload(theme, "Cloak target", "deck", 4));
await window.__wait(20);
handlePayload({action: "cloak"});
const cloakCont = document.getElementById("rc-cont-main");
const cloakNow = {
  state: window.__rcMotionState.state,
  stageHidden: document.getElementById("stage").style.visibility === "hidden",
  contHidden: cloakCont ? cloakCont.classList.contains("hidden") : null,
  seq: window.__rcDisplaySequencerState()
};
await window.__wait(400);
handlePayload({action: "uncloak", reveal: false});
handlePayload({action: "in"});
await window.__wait(300);
window.__record("cloak", cloakNow);
const afterCont = document.getElementById("rc-cont-main");
window.__record("after-cloak", {
  text: afterCont ? afterCont.textContent : "",
  state: window.__rcMotionState.state,
  hidden: afterCont ? afterCont.classList.contains("hidden") : null
});
"""
    log = _log_result(renderer, body)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    final = log["final"]["value"]
    assert "Final target" in final["text"], final
    assert final["hidden"] is False, final
    assert final["state"] == "shown", final
    assert final["sequential"]["active"] is False, final
    assert final["sequential"]["run"] is None, final
    assert final["nonInfinite"] == 0, final
    assert final["infinite"] >= 1, final
    cloak = log["cloak"]["value"]
    assert cloak["state"] == "cloaked", cloak
    assert cloak["stageHidden"] is True, cloak
    assert cloak["contHidden"] is True, cloak
    assert cloak["seq"]["active"] is False, cloak
    after = log["after-cloak"]["value"]
    assert "Cloak target" in after["text"], after
    assert after["hidden"] is False, after
    assert after["state"] == "shown", after


@pytest.mark.parametrize("renderer", RENDERERS)
def test_an14_none_phases_mean_no_motion(renderer):
    body = THEMES + r"""
function __noneSlots() {
  return {entry: null, out: null, sustain: null,
          transition: {out: null, in: null}};
}
const theme = __containerTheme("overlap", true);
theme.containers[0].blocks.text.animation = __noneSlots();
const calls = [];
const orig = _playElementAnimation;
_playElementAnimation = function () {
  calls.push(arguments[1] && arguments[1].type);
  return orig.apply(this, arguments);
};
handlePayload({action: "clear"}, true);
handlePayload(__payload(theme, "Quiet one", "scripture", 0));
let cont = document.getElementById("rc-cont-main");
const first = {calls: calls.slice(), hidden: cont.classList.contains("hidden")};
handlePayload(__payload(theme, "Quiet two", "scripture", 1));
cont = document.getElementById("rc-cont-main");
const second = {calls: calls.slice(), text: cont.textContent,
                hidden: cont.classList.contains("hidden")};
handlePayload({action: "out"});
cont = document.getElementById("rc-cont-main");
const out = {calls: calls.slice(), state: window.__rcMotionState.state,
             hidden: cont.classList.contains("hidden")};
handlePayload({action: "in"});
cont = document.getElementById("rc-cont-main");
const inb = {calls: calls.slice(), state: window.__rcMotionState.state,
             hidden: cont.classList.contains("hidden")};
handlePayload({action: "cloak"});
cont = document.getElementById("rc-cont-main");
const cloak = {calls: calls.slice(), state: window.__rcMotionState.state,
               hidden: cont.classList.contains("hidden")};
window.__record("none", {first, second, out, inb, cloak});
"""
    log = _log_result(renderer, body)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    res = log["none"]["value"]
    assert res["first"]["calls"] == [], res
    assert res["first"]["hidden"] is False, res
    assert res["second"]["calls"] == [], res
    assert "Quiet two" in res["second"]["text"], res
    assert res["out"]["state"] == "out", res
    assert res["out"]["hidden"] is True, res
    assert res["inb"]["state"] == "shown", res
    assert res["inb"]["hidden"] is False, res
    assert res["cloak"]["state"] == "cloaked", res
    assert all(not s["calls"] for s in
               (res["out"], res["inb"], res["cloak"])), res


@pytest.mark.parametrize("renderer", RENDERERS)
def test_an14_transition_pair_order_both_scopes_and_decks(renderer):
    from tests.test_an3_animation_panel import TIMING_DRIVER

    prefix = TIMING_DRIVER.split("window.__run = function")[0]
    body = THEMES + r"""
const out = {};
for (const order of ["sequential", "overlap"]) {
  for (const scope of ["container", "slide"]) {
    for (const mode of ["scripture", "deck"]) {
      const theme = scope === "slide" ? __slideTheme(order, true)
                                      : __containerTheme(order, true);
      handlePayload({action: "clear"}, true);
      window.__advance(30);
      handlePayload(__payload(theme, "A", mode, 0));
      window.__advance(200);
      const log = [];
      const orig = _playElementAnimation;
      _playElementAnimation = function (el, def, opts) {
        log.push({phase: opts && opts.phase, type: def && def.type});
        return orig.apply(this, arguments);
      };
      handlePayload(__payload(theme, "B", mode, 1));
      window.__advance(50);
      const mid = log.slice();
      window.__advance(310);
      _playElementAnimation = orig;
      const finalText = document.getElementById("rc-cont-main").textContent;
      out[order + "-" + scope + "-" + mode] = {
        mid: mid, all: log.slice(), final: finalText,
        state: window.__rcMotionState.state,
        plan: window.__rcMotionState.plan,
        seq: window.__rcDisplaySequencerState()
      };
    }
  }
}
window.__record("order", out);
"""
    log = _log_result(renderer, body, prefix=prefix)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    res = log["order"]["value"]
    assert len(res) == 8
    for key, item in res.items():
        order = key.split("-")[0]
        # ANIMATION TRIGGERS FINAL RULE: the deck payloads here
        # alternate deck_id 7 -> 8 (cross-deck) with awareness OFF,
        # so decks play Exit then Entry; scripture pairs Transition.
        if key.endswith("-deck"):
            assert item["plan"]["phases"] == ["out", "in"], (key, item)
        else:
            assert item["plan"]["phases"] == ["transition_out",
                                              "transition_in"], (key, item)
        assert item["plan"]["order"] == order, (key, item)
        # Incoming phase name: "in" for Transition, "entry" after Exit.
        incoming = "entry" if key.endswith("-deck") else "in"
        phases = [c["phase"] for c in item["all"]
                  if c["phase"] in ("out", "in", "entry")]
        assert phases[0] == "out", (key, phases)
        assert incoming in phases, (key, phases)
        if order == "sequential":
            # The incoming phase starts only after the 100 ms out phase.
            assert incoming not in [c["phase"] for c in item["mid"]], \
                (key, item["mid"])
        else:
            # Overlap starts the incoming phase at the 30 ms offset, while
            # the outgoing phase is still inside its 100 ms duration.
            assert incoming in [c["phase"] for c in item["mid"]], (key, item["mid"])
        assert "B" in item["final"], (key, item)
        assert item["state"] == "shown", (key, item)
        assert item["seq"]["active"] is False, (key, item)


@pytest.mark.parametrize("renderer", RENDERERS)
def test_an14_seeded_stress_random_actions_both_scopes(renderer):
    """Seeded random In/Out/Next/Previous/Cloak, including rapid bursts."""
    body = THEMES + r"""
window.__record("stress", await (async function () {
  const results = {};
  const configs = [
    ["container", "sequential", "scripture", 7],
    ["container", "overlap", "deck", 19],
    ["slide", "sequential", "deck", 7],
    ["slide", "overlap", "scripture", 19]
  ];
  for (const cfg of configs) {
    const scope = cfg[0], order = cfg[1], mode = cfg[2];
    let state = cfg[3];
    function rand() {
      state = (state * 1664525 + 1013904223) >>> 0;
      return state / 4294967296;
    }
    const theme = scope === "slide" ? __slideTheme(order, true)
                                    : __containerTheme(order, true);
    handlePayload({action: "clear"}, true);
    await window.__wait(20);
    let index = 0;
    handlePayload(__payload(theme, "Seed start", mode, index));
    await window.__wait(160);

    // Force several actions inside one duration (80-120 ms phases).
    const burst = [
      ["next", "Burst one", 0], ["next", "Burst two", 5],
      ["out", null, 5], ["in", null, 5],
      ["previous", "Burst back", 5], ["cloak", null, 0]
    ];
    for (const step of burst) {
      if (step[2]) await window.__wait(step[2]);
      if (step[0] === "next") {
        index += 1;
        handlePayload(__payload(theme, step[1], mode, index));
      } else if (step[0] === "previous") {
        index += 1;
        handlePayload(__payload(theme, step[1], mode, index));
      } else if (step[0] === "cloak") {
        handlePayload({action: "cloak"});
      } else {
        handlePayload({action: step[0]});
      }
    }
    await window.__wait(25);
    handlePayload({action: "uncloak", reveal: true});
    await window.__wait(120);

    for (let i = 0; i < 12; i += 1) {
      const pick = Math.floor(rand() * 5);
      const delay = Math.floor(rand() * 90);
      if (pick === 0) {
        index += 1;
        handlePayload(__payload(theme, "Forward " + index, mode, index));
      } else if (pick === 1) {
        index += 1;
        handlePayload(__payload(theme, "Back " + index, mode, index));
      } else if (pick === 2) {
        handlePayload({action: "in"});
      } else if (pick === 3) {
        handlePayload({action: "out"});
      } else {
        if (window.__rcMotionState.state === "cloaked") {
          handlePayload({action: "uncloak", reveal: true});
        } else {
          handlePayload({action: "cloak"});
        }
      }
      if (delay) await window.__wait(delay);
    }

    // End on a visible latest target and let everything settle.
    if (window.__rcMotionState.state === "cloaked") {
      handlePayload({action: "uncloak", reveal: true});
    }
    index += 1;
    const finalText = "Final " + scope + " " + order + " " + index;
    handlePayload(__payload(theme, finalText, mode, index));
    await window.__wait(700);
    window.__finishFinite();

    const cont = document.getElementById("rc-cont-main");
    const running = document.getAnimations().filter(a => a.playState === "running");
    const nonInfinite = running.filter(function (a) {
      try { return a.effect.getComputedTiming().iterations !== Infinity; }
      catch (e) { return true; }
    });
    const infinite = running.filter(function (a) {
      try { return a.effect.getComputedTiming().iterations === Infinity; }
      catch (e) { return false; }
    });
    results[cfg.join("|")] = {
      text: cont ? cont.textContent : "",
      hidden: cont ? cont.classList.contains("hidden") : null,
      state: window.__rcMotionState.state,
      seq: window.__rcDisplaySequencerState(),
      nonInfinite: nonInfinite.length,
      infinite: infinite.length,
      details: running.map(function (a) {
        try {
          return {d: a.effect.getTiming().duration,
                  it: a.effect.getComputedTiming().iterations,
                  st: a.playState,
                  el: a.effect.target && (a.effect.target.id
                      || a.effect.target.tagName)};
        } catch (e) { return String(e); }
      })
    };
  }
  return results;
})());
"""
    log = _log_result(renderer, body)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    res = log["stress"]["value"]
    assert len(res) == 4
    for key, item in res.items():
        assert item["state"] == "shown", (key, item)
        assert item["hidden"] is False, (key, item)
        assert item["seq"]["active"] is False, (key, item)
        assert item["seq"]["run"] is None, (key, item)
        assert item["nonInfinite"] == 0, (key, item["details"])
        assert item["infinite"] >= 1, (key, item)
        assert "Final " in item["text"], (key, item)
