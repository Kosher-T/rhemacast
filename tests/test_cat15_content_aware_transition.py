"""CAT15: content-aware transition.

Covers the General setting and payload, the four AN14 sequencer rules, both
renderer copies, old/new theme ownership, rapid input and cloak cleanup, and
the removal of the Theme Designer Deck steps control while old themes load.
"""

from __future__ import annotations

import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

RENDERERS = ["display/display.js", "ui/widgets/display_view.py"]


@pytest.fixture(scope="module")
def qapp():
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    return app


def _content_types_prefix() -> str:
    from core import content_types
    return ("window.__contentTypes = "
            + json.dumps(content_types.renderer_registry()) + ";\n")


def _log_result(renderer: str, body: str) -> dict:
    from tests.harness.display_page import _drive

    driver = _content_types_prefix() + r"""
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
  document.getAnimations().forEach(function (a) {
    try {
      if (a.effect.getComputedTiming().iterations !== Infinity) a.cancel();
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
    return _drive(renderer, driver=driver, budget_ms=60000)


THEMES = r"""
function __def(type, duration) {
  return {type: type, duration_ms: duration, easing: "linear"};
}
function __containerTheme(name, outDur, inDur, opts) {
  opts = opts || {};
  const motion = {
    in_out: opts.inOut || "sequential",
    transition: opts.transition || "sequential",
    overlap_in_offset_ms: opts.offset != null ? opts.offset : 120,
    sustain_when_cloaked: "pause",
    deck_steps: "out_in"
  };
  return {
    schema_version: 3, name: name, animation_scope: "container",
    canvas: {width: 1920, height: 1080, background: "transparent"},
    motion: motion,
    containers: [{
      id: "main", type: "verse", visible: true, layer: 1,
      width: "100%", height: "100%", position: {anchor: "center"},
      opacity: 1, border: "4px solid #ffffff",
      blocks: {
        body: {visible: true, valign: "center", gap: 12},
        text: {visible: true, size: 64, color: "#ffffff",
               line_height: 1.2, text_align: "center",
               animation: {
                 entry: __def("fade_in", opts.entryDur || 60),
                 out: __def("fade_out", opts.outDur || 210),
                 transition: {
                   out: __def("fade_out", outDur),
                   in: __def("fade_in", inDur)
                 },
                 sustain: null
               }}
      }
    }],
    animations: {}
  };
}
function __slideTheme(name, outDur, inDur, opts) {
  opts = opts || {};
  return {
    schema_version: 3, name: name, animation_scope: "slide",
    canvas: {width: 1920, height: 1080, background: "transparent"},
    motion: {
      in_out: opts.inOut || "sequential",
      transition: opts.transition || "sequential",
      overlap_in_offset_ms: opts.offset != null ? opts.offset : 120,
      sustain_when_cloaked: "pause",
      deck_steps: "out_in"
    },
    containers: [{
      id: "main", type: "verse", visible: true, layer: 1,
      width: "100%", height: "100%", position: {anchor: "center"},
      opacity: 1,
      blocks: {
        body: {visible: true, valign: "center", gap: 12},
        text: {visible: true, size: 64, color: "#ffffff",
               line_height: 1.2, text_align: "center"}
      }
    }],
    slide_animation: {
      entry: __def("fade_in", opts.entryDur || 60),
      out: __def("fade_out", opts.outDur || 210),
      transition: {
        out: __def("fade_out", outDur),
        in: __def("fade_in", inDur)
      },
      sustain: null
    },
    animations: {}
  };
}
function __payload(theme, text, itemType, extra) {
  const base = {
    action: "display", content_types: window.__contentTypes,
    theme_data: theme, text: text, item_type: itemType,
    content_aware_transition: true
  };
  if (itemType === "slide") {
    base.kind = "freeform";
    base.deck_id = 7;
    base.ref = text;
    base.slots = {custom: text};
    base.deck_title = "Deck";
  } else {
    base.kind = "scripture";
    base.reference = "John 1:" + (window.__n = (window.__n || 0) + 1);
    base.translation = "KJV";
  }
  return Object.assign(base, extra || {});
}
function __startTrace() {
  window.__calls = [];
  const orig = _playElementAnimation;
  _playElementAnimation = function (el, def, opts) {
    const layer = !!(el && el.closest && el.closest(".rc-overlap-layer"));
    const rootLayer = !!(el && el.classList
                        && el.classList.contains("rc-overlap-layer"));
    window.__calls.push({
      phase: opts && opts.phase, type: def && def.type,
      dur: def && def.duration_ms,
      inLayer: layer, rootLayer: rootLayer
    });
    return orig.apply(this, arguments);
  };
  return orig;
}
"""


@pytest.mark.parametrize("renderer", RENDERERS)
def test_cat15_rule3_same_item_type_forces_overlap_both_themes(renderer):
    body = THEMES + r"""
const oldTheme = __containerTheme("old_container", 420, 999, {
  transition: "sequential", inOut: "sequential", offset: 900,
  entryDur: 50, outDur: 250
});
const newTheme = __containerTheme("new_container", 777, 180, {
  transition: "sequential", inOut: "sequential", offset: 120,
  entryDur: 50, outDur: 250
});
const results = {};
const cases = [
  ["scripture", "verse", {kind: "scripture", reference: "John 1:1"}],
  ["same_deck", "slide", {kind: "freeform", deck_id: 7}],
  ["different_deck", "slide", {kind: "freeform", deck_id: 8}],
  ["deck_step", "slide", {kind: "freeform", deck_id: 9, motion_step: true}]
];
for (const [label, itemType, extra] of cases) {
  handlePayload({action: "clear"}, true);
  await window.__wait(20);
  handlePayload(__payload(oldTheme, label + " alpha", itemType,
                          Object.assign({content_aware_transition: false}, extra)));
  await window.__wait(120);
  const orig = __startTrace();
  handlePayload(__payload(newTheme, label + " beta", itemType,
                          Object.assign({content_aware_transition: true}, extra)));
  const plan = window.__rcMotionState.plan;
  await window.__wait(30);
  const before = {
    calls: window.__calls.slice(),
    layers: document.querySelectorAll(".rc-overlap-layer").length
  };
  await window.__wait(150);
  const after = {
    calls: window.__calls.slice(),
    layers: document.querySelectorAll(".rc-overlap-layer").length
  };
  await window.__wait(500);
  _playElementAnimation = orig;
  const cont = document.getElementById("rc-cont-main");
  results[label] = {
    plan: plan, before: before, after: after,
    finalText: cont ? cont.textContent : "",
    layers: document.querySelectorAll(".rc-overlap-layer").length,
    state: window.__rcMotionState.state,
    seq: window.__rcDisplaySequencerState()
  };
}
window.__record("results", results);
"""
    log = _log_result(renderer, body)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    res = log["results"]["value"]
    assert set(res) == {"scripture", "same_deck", "different_deck",
                        "deck_step"}
    for label, item in res.items():
        assert item["plan"]["phases"] == ["transition_out", "transition_in"], (label, item)
        assert item["plan"]["order"] == "overlap", (label, item)
        assert item["plan"]["offset_ms"] == 120, (label, item)
        assert item["before"]["layers"] == 1, (label, item["before"])
        out_calls = [c for c in item["before"]["calls"]
                     if c["phase"] == "out"]
        assert out_calls, (label, item["before"])
        assert any(c["dur"] == 420 and c["inLayer"]
                   for c in out_calls), (label, out_calls)
        assert not [c for c in item["before"]["calls"]
                    if c["phase"] == "in"], (label, item["before"])
        in_calls = [c for c in item["after"]["calls"]
                    if c["phase"] == "in"]
        assert in_calls, (label, item["after"])
        assert any(c["dur"] == 180 and not c["inLayer"]
                   for c in in_calls), (label, in_calls)
        assert item["after"]["layers"] == 1, (label, item["after"])
        assert item["layers"] == 0, (label, item)
        assert "beta" in item["finalText"], (label, item)
        assert item["state"] == "shown", (label, item)
        assert item["seq"]["active"] is False, (label, item)
        assert item["seq"]["run"] is None, (label, item)


@pytest.mark.parametrize("renderer", RENDERERS)
def test_cat15_rule3_slide_scope_to_container_scope_own_themes(renderer):
    body = THEMES + r"""
const oldTheme = __slideTheme("old_slide_scope", 420, 999, {
  transition: "sequential", inOut: "sequential", offset: 900,
  entryDur: 50, outDur: 240
});
const newTheme = __containerTheme("new_container_scope", 777, 180, {
  transition: "sequential", inOut: "sequential", offset: 120,
  entryDur: 50, outDur: 240
});
handlePayload({action: "clear"}, true);
await window.__wait(20);
handlePayload(__payload(oldTheme, "Slide alpha", "slide",
                        {content_aware_transition: false, deck_id: 7}));
await window.__wait(140);
const orig = __startTrace();
handlePayload(__payload(newTheme, "Slide beta", "slide",
                        {content_aware_transition: true, deck_id: 8}));
const plan = window.__rcMotionState.plan;
await window.__wait(40);
const before = window.__calls.slice();
await window.__wait(150);
const after = window.__calls.slice();
await window.__wait(500);
_playElementAnimation = orig;
const cont = document.getElementById("rc-cont-main");
window.__record("result", {
  plan: plan, before: before, after: after,
  finalText: cont ? cont.textContent : "",
  layers: document.querySelectorAll(".rc-overlap-layer").length,
  state: window.__rcMotionState.state,
  seq: window.__rcDisplaySequencerState()
});
"""
    log = _log_result(renderer, body)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    res = log["result"]["value"]
    assert res["plan"]["phases"] == ["transition_out", "transition_in"], res
    assert res["plan"]["order"] == "overlap", res
    assert res["plan"]["offset_ms"] == 120, res
    out_calls = [c for c in res["before"] if c["phase"] == "out"]
    assert any(c["dur"] == 420 and c["rootLayer"] for c in out_calls), res["before"]
    assert not [c for c in res["before"] if c["phase"] == "in"], res["before"]
    in_calls = [c for c in res["after"] if c["phase"] == "in"]
    assert any(c["dur"] == 180 and not c["inLayer"] for c in in_calls), res["after"]
    assert res["layers"] == 0, res
    assert "Slide beta" in res["finalText"], res
    assert res["state"] == "shown", res
    assert res["seq"]["active"] is False, res


@pytest.mark.parametrize("renderer", RENDERERS)
def test_cat15_rule1_cloak_plays_no_animation(renderer):
    body = THEMES + r"""
const oldTheme = __containerTheme("old", 420, 180, {offset: 120});
const newTheme = __containerTheme("new", 420, 180, {offset: 120});
handlePayload({action: "clear"}, true);
await window.__wait(20);
handlePayload(__payload(oldTheme, "Alpha", "verse",
                        {content_aware_transition: true}));
await window.__wait(120);
const calls = [];
const orig = _playElementAnimation;
_playElementAnimation = function () {
  calls.push(arguments[2] && arguments[2].phase);
  return orig.apply(this, arguments);
};
handlePayload({action: "cloak"});
handlePayload(__payload(newTheme, "Beta", "verse",
                        {content_aware_transition: true}));
await window.__wait(250);
const whileCloaked = {
  calls: calls.slice(),
  layers: document.querySelectorAll(".rc-overlap-layer").length,
  state: window.__rcMotionState.state,
  stageHidden: document.getElementById("stage").style.visibility === "hidden",
  text: document.getElementById("rc-cont-main").textContent
};
handlePayload({action: "uncloak", reveal: true});
await window.__wait(80);
_playElementAnimation = orig;
window.__record("result", {
  whileCloaked: whileCloaked, callsAfter: calls.slice(),
  stateAfter: window.__rcMotionState.state,
  layersAfter: document.querySelectorAll(".rc-overlap-layer").length,
  textAfter: document.getElementById("rc-cont-main").textContent
});
"""
    log = _log_result(renderer, body)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    res = log["result"]["value"]
    assert res["whileCloaked"]["calls"] == [], res
    assert res["whileCloaked"]["layers"] == 0, res
    assert res["whileCloaked"]["state"] == "cloaked", res
    assert res["whileCloaked"]["stageHidden"] is True, res
    assert "Beta" in res["whileCloaked"]["text"], res
    assert res["callsAfter"] == [], res
    assert res["stateAfter"] == "shown", res
    assert res["layersAfter"] == 0, res
    assert "Beta" in res["textAfter"], res


@pytest.mark.parametrize("renderer", RENDERERS)
def test_cat15_rule2_out_and_cleared_play_entry(renderer):
    body = THEMES + r"""
const oldTheme = __containerTheme("old", 420, 180, {offset: 120,
                                                    entryDur: 50});
const newTheme = __containerTheme("new", 420, 180, {offset: 120,
                                                    entryDur: 130});
handlePayload({action: "clear"}, true);
await window.__wait(20);
handlePayload(__payload(oldTheme, "Alpha", "verse",
                        {content_aware_transition: true}));
await window.__wait(140);
handlePayload({action: "out"});
await window.__wait(300);
let orig = __startTrace();
handlePayload(__payload(newTheme, "Beta", "verse",
                        {content_aware_transition: true}));
const outCalls = window.__calls.slice();
await window.__wait(180);
_playElementAnimation = orig;
handlePayload({action: "clear"}, true);
orig = __startTrace();
handlePayload(__payload(newTheme, "Gamma", "verse",
                        {content_aware_transition: true}));
const clearCalls = window.__calls.slice();
await window.__wait(180);
_playElementAnimation = orig;
window.__record("result", {
  outCalls: outCalls, clearCalls: clearCalls,
  layers: document.querySelectorAll(".rc-overlap-layer").length,
  text: document.getElementById("rc-cont-main").textContent,
  state: window.__rcMotionState.state,
  seq: window.__rcDisplaySequencerState()
});
"""
    log = _log_result(renderer, body)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    res = log["result"]["value"]
    assert [c["phase"] for c in res["outCalls"]] == ["entry"], res
    assert res["outCalls"][0]["dur"] == 130, res
    assert [c["phase"] for c in res["clearCalls"]] == ["entry"], res
    assert res["clearCalls"][0]["dur"] == 130, res
    assert res["layers"] == 0, res
    assert "Gamma" in res["text"], res
    assert res["state"] == "shown", res
    assert res["seq"]["active"] is False, res


@pytest.mark.parametrize("renderer", RENDERERS)
def test_cat15_rule4_other_and_toggle_off_keep_todays_behavior(renderer):
    body = THEMES + r"""
const oldTheme = __containerTheme("old", 240, 100, {
  transition: "sequential", inOut: "sequential", offset: 200,
  entryDur: 50, outDur: 190
});
const newTheme = __containerTheme("new", 240, 100, {
  transition: "sequential", inOut: "sequential", offset: 70,
  entryDur: 130, outDur: 190
});
const overlapNewTheme = __containerTheme("overlap_new", 240, 100, {
  transition: "overlap", inOut: "overlap", offset: 70,
  entryDur: 130, outDur: 190
});
const result = {};

// Toggle on, different item types: today's OUT/IN pair.
handlePayload({action: "clear"}, true);
await window.__wait(20);
handlePayload(__payload(oldTheme, "Verse alpha", "verse",
                        {content_aware_transition: true}));
await window.__wait(130);
let orig = __startTrace();
handlePayload(__payload(newTheme, "Slide beta", "slide",
                        {content_aware_transition: true, deck_id: 7}));
result.mixedPlan = window.__rcMotionState.plan;
await window.__wait(60);
result.mixedMid = window.__calls.slice();
await window.__wait(260);
result.mixedCalls = window.__calls.slice();
_playElementAnimation = orig;

// Toggle off, same item type, sequential theme: stays sequential.
handlePayload({action: "clear"}, true);
await window.__wait(20);
handlePayload(__payload(oldTheme, "Off alpha", "verse",
                        {content_aware_transition: false}));
await window.__wait(130);
orig = __startTrace();
handlePayload(__payload(newTheme, "Off beta", "verse",
                        {content_aware_transition: false}));
result.offPlan = window.__rcMotionState.plan;
await window.__wait(80);
result.offMid = window.__calls.slice();
result.offLayersMid = document.querySelectorAll(".rc-overlap-layer").length;
await window.__wait(320);
result.offCalls = window.__calls.slice();
_playElementAnimation = orig;
result.offLayersEnd = document.querySelectorAll(".rc-overlap-layer").length;

// Toggle off, same item type, overlap theme: stays overlap at its own offset.
handlePayload({action: "clear"}, true);
await window.__wait(20);
handlePayload(__payload(oldTheme, "Over alpha", "verse",
                        {content_aware_transition: false}));
await window.__wait(130);
orig = __startTrace();
handlePayload(__payload(overlapNewTheme, "Over beta", "verse",
                        {content_aware_transition: false}));
result.overPlan = window.__rcMotionState.plan;
await window.__wait(100);
result.overCalls = window.__calls.slice();
await window.__wait(300);
_playElementAnimation = orig;
result.overLayersEnd = document.querySelectorAll(".rc-overlap-layer").length;
window.__record("result", result);
"""
    log = _log_result(renderer, body)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    res = log["result"]["value"]
    assert res["mixedPlan"]["phases"] == ["out", "in"], res
    assert res["mixedPlan"]["order"] == "sequential", res
    assert any(c["phase"] == "out" and c["dur"] == 190
               for c in res["mixedMid"]), res["mixedMid"]
    assert not [c for c in res["mixedMid"] if c["phase"] == "entry"], res["mixedMid"]
    assert any(c["phase"] == "entry" and c["dur"] == 130
               for c in res["mixedCalls"]), res["mixedCalls"]

    assert res["offPlan"]["phases"] == ["transition_out", "transition_in"], res
    assert res["offPlan"]["order"] == "sequential", res
    assert res["offPlan"]["offset_ms"] == 0, res
    assert res["offLayersMid"] == 0, res
    assert not [c for c in res["offMid"] if c["phase"] == "in"], res["offMid"]
    assert any(c["phase"] == "out" and c["dur"] == 240
               for c in res["offMid"]), res["offMid"]
    assert any(c["phase"] == "in" and c["dur"] == 100
               for c in res["offCalls"]), res["offCalls"]
    assert res["offLayersEnd"] == 0, res

    assert res["overPlan"]["order"] == "overlap", res
    assert res["overPlan"]["offset_ms"] == 70, res
    assert res["overLayersEnd"] == 0, res


@pytest.mark.parametrize("renderer", RENDERERS)
def test_cat15_rapid_next_previous_and_cloak_during_overlap_no_layers(renderer):
    body = THEMES + r"""
const oldTheme = __containerTheme("old", 300, 180, {offset: 60});
const newTheme = __containerTheme("new", 300, 180, {offset: 60});
const overlapNewTheme = __containerTheme("new2", 300, 180, {offset: 60});
handlePayload({action: "clear"}, true);
await window.__wait(20);
handlePayload(__payload(oldTheme, "Start", "verse",
                        {content_aware_transition: true}));
await window.__wait(120);

handlePayload(__payload(newTheme, "Next one", "verse",
                        {content_aware_transition: true}));
await window.__wait(20);
handlePayload(__payload(overlapNewTheme, "Next two", "verse",
                        {content_aware_transition: true}));
await window.__wait(15);
const duringRapid = document.querySelectorAll(".rc-overlap-layer").length;
handlePayload(__payload(oldTheme, "Previous", "verse",
                        {content_aware_transition: true}));
await window.__wait(20);
handlePayload({action: "cloak"});
const atCloak = {
  layers: document.querySelectorAll(".rc-overlap-layer").length,
  state: window.__rcMotionState.state,
  stageHidden: document.getElementById("stage").style.visibility === "hidden",
  seq: window.__rcDisplaySequencerState()
};
await window.__wait(600);
const afterCloak = {
  layers: document.querySelectorAll(".rc-overlap-layer").length,
  state: window.__rcMotionState.state,
  stageHidden: document.getElementById("stage").style.visibility === "hidden",
  runningFinite: document.getAnimations().filter(function (a) {
    try {
      return a.playState === "running"
        && a.effect.getComputedTiming().iterations !== Infinity;
    } catch (e) { return true; }
  }).length
};
handlePayload({action: "uncloak", reveal: true});
await window.__wait(20);
handlePayload(__payload(newTheme, "Final one", "verse",
                        {content_aware_transition: true}));
await window.__wait(20);
handlePayload(__payload(oldTheme, "Final two", "verse",
                        {content_aware_transition: true}));
await window.__wait(900);
window.__finishFinite();
const cont = document.getElementById("rc-cont-main");
window.__record("result", {
  duringRapid: duringRapid, atCloak: atCloak, afterCloak: afterCloak,
  finalLayers: document.querySelectorAll(".rc-overlap-layer").length,
  finalText: cont ? cont.textContent : "",
  finalState: window.__rcMotionState.state,
  finalSeq: window.__rcDisplaySequencerState(),
  finalFinite: document.getAnimations().filter(function (a) {
    try {
      return a.playState === "running"
        && a.effect.getComputedTiming().iterations !== Infinity;
    } catch (e) { return true; }
  }).length
});
"""
    log = _log_result(renderer, body)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    res = log["result"]["value"]
    assert res["duringRapid"] == 1, res
    assert res["atCloak"]["layers"] == 0, res
    assert res["atCloak"]["state"] == "cloaked", res
    assert res["atCloak"]["stageHidden"] is True, res
    assert res["atCloak"]["seq"]["active"] is False, res
    assert res["afterCloak"]["layers"] == 0, res
    assert res["afterCloak"]["state"] == "cloaked", res
    assert res["afterCloak"]["stageHidden"] is True, res
    assert res["afterCloak"]["runningFinite"] == 0, res["afterCloak"]
    assert res["finalLayers"] == 0, res
    assert "Final two" in res["finalText"], res
    assert res["finalState"] == "shown", res
    assert res["finalSeq"]["active"] is False, res
    assert res["finalSeq"]["run"] is None, res
    assert res["finalFinite"] == 0, res


def test_cat15_setting_toggle_persists_default_off(qapp, tmp_path, monkeypatch):
    import core.database as db
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QCheckBox
    from ui.tabs.settings_tab import SettingsTab

    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "app.db"))
    db.init_db()
    w = SettingsTab()
    w._switch_section("Display & Broadcast")
    w.show()
    qapp.processEvents()
    boxes = [b for b in w.findChildren(QCheckBox)
             if b.text() == "Content-aware transition"]
    assert len(boxes) == 1, [b.text() for b in w.findChildren(QCheckBox)]
    box = boxes[0]
    assert box.isChecked() is False
    assert db.get_setting("display.content_aware_transition", "0") in (None, "0")
    QTest.mouseClick(box, Qt.MouseButton.LeftButton,
                     pos=box.rect().center())
    qapp.processEvents()
    assert box.isChecked() is True
    assert db.get_setting("display.content_aware_transition", "0") in (
        "1", "true", "True")
    w.close()
    w.deleteLater()

    w2 = SettingsTab()
    w2.show()
    qapp.processEvents()
    boxes2 = [b for b in w2.findChildren(QCheckBox)
              if b.text() == "Content-aware transition"]
    assert len(boxes2) == 1
    assert boxes2[0].isChecked() is True
    w2.close()
    w2.deleteLater()


def test_cat15_payload_carries_item_type_and_setting(tmp_path, monkeypatch):
    import core.database as db
    from core import gateways

    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "app.db"))
    db.init_db()
    verse = gateways.build_display_payload(
        text="Jesus wept.", ref="[KJV] John 11:35", version="KJV",
        book="John", chapter="11", verse="35", content="verse")
    assert verse["item_type"] == "verse"
    assert verse["content_aware_transition"] is False
    db.set_setting("display.content_aware_transition", "1")
    slide = gateways.build_display_payload(
        text="Slide text", ref="Deck", content="slide", deck_id=7,
        deck_title="Deck")
    assert slide["item_type"] == "slide"
    assert slide["content_aware_transition"] is True
    again = gateways.retheme_payload(
        slide, {"item_type": "slide"}, "slide", "template", {})
    assert again["item_type"] == "slide"
    assert again["content_aware_transition"] is True


def test_cat15_deck_steps_control_removed_but_old_theme_loads(qapp):
    from core import theme_schema
    from ui.widgets.theme_designer.animation_panel import AnimationPanel

    theme = {
        "schema_version": 2,
        "name": "old_deck_steps",
        "motion": {
            "in_out": "sequential", "transition": "sequential",
            "sustain_when_cloaked": "pause", "deck_steps": "instant",
        },
        "containers": [{"id": "main", "type": "verse",
                        "blocks": {"text": {}}}],
    }
    resolved, report = theme_schema.normalize_theme(
        theme, kind="scripture", name="old_deck_steps")
    assert resolved["motion"]["deck_steps"] == "instant", report
    panel = AnimationPanel()
    panel.load_theme(resolved)
    qapp.processEvents()
    assert panel.motion_control("deck_steps") is None
    assert panel.motion_control("in_out") is not None
    panel.deleteLater()
