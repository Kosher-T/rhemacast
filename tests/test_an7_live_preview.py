"""AN7 Part A: the focused phase loops in the Designer preview.

Qt side: real QTest clicks and typing move panel focus, the panel reports
the focused phase, and PreviewManager drives the page loop (start,
refresh on edit, restart on the play button, stop on unfocus, cancel).
Page side: the deterministic virtual clock from AN3 drives
``previewLoop`` in headless Chrome and DOM state is asserted per phase,
for Text and Border, including reload-at-boundary and quiet states.
"""

from __future__ import annotations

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


def _theme() -> dict:
    return {
        "schema_version": 2, "kind": "scripture", "name": "an7",
        "containers": [{
            "id": "c1", "label": "Verse", "type": "verse",
            "border": "2px solid #ffffff", "layer": 1,
            "blocks": {"text": {"animation": {
                "entry": {"type": "fade_in", "duration_ms": 700},
                "transition": {
                    "in": {"type": "fade_in", "duration_ms": 600},
                    "out": {"type": "fade_out", "duration_ms": 400}},
                "sustain": {"type": "fade_in", "duration_ms": 500},
                "out": {"type": "fade_out", "duration_ms": 450},
            }}},
            "animation": {
                "entry": {"type": "border_draw_in", "duration_ms": 800,
                          "direction": "counterclockwise",
                          "from": 0, "to": 1, "easing": "linear"},
            },
        }],
    }


def _shown_panel(qapp):
    from ui.widgets.theme_designer.animation_panel import AnimationPanel

    # Shown under a host window, as in the real tab, so focus can also
    # leave the panel without leaving the window.
    host = QWidget()
    panel = AnimationPanel()
    panel._test_host = host  # keep the host window alive with the panel
    panel.setParent(host)
    panel.load_theme(_theme())
    panel.resize(420, 1000)
    host.resize(900, 1000)
    host.show()
    qapp.processEvents()
    return panel


def _close_all(qapp, *widgets) -> None:
    for widget in widgets:
        window = widget.window()
        widget.close()
        widget.deleteLater()
        if window is not None and window is not widget:
            window.close()
            window.deleteLater()
    _settle(qapp)


# ─── panel focus signal (real events) ──────────────────────────────────────

def test_panel_reports_the_phase_being_worked_on(qapp):
    panel = _shown_panel(qapp)
    seen: list = []
    panel.focused_phase_changed.connect(
        lambda phase, element, container: seen.append((phase, element, container)))
    try:
        # Expanding the Sustain card is a real header click.
        sustain = panel.card("sustain")
        QTest.mouseClick(sustain.header, Qt.MouseButton.LeftButton,
                         pos=sustain.header.rect().center())
        _settle(qapp)
        assert ("sustain", "text", "c1") in seen, seen

        # Clicking into the Entry card's Duration field moves focus there.
        entry = panel.card("entry")
        entry.set_expanded(True)
        qapp.processEvents()
        duration = entry.duration
        QTest.mouseClick(duration, Qt.MouseButton.LeftButton,
                         pos=duration.rect().center())
        _settle(qapp)
        assert ("entry", "text", "c1") in seen, seen

        # Typing and committing in that field commits the new duration
        # while the panel's focused phase stays on entry (the unchanged
        # report is deduped, so no second emission is expected).
        QTest.mouseDClick(duration._edit, Qt.MouseButton.LeftButton)
        _settle(qapp)
        duration._edit.selectAll()
        QTest.keyClicks(duration._edit, "650")
        QTest.keyClick(duration._edit, Qt.Key.Key_Return)
        _settle(qapp)
        assert panel.card("entry").duration.value() == 650
        assert panel._focused_phase == "entry"

        # Focus leaving the panel entirely clears the focused phase. The
        # button lives in the same window but outside the panel widget.
        outside = QPushButton("outside", panel.window())
        outside.resize(90, 26)
        outside.move(500, 0)
        outside.show()
        outside.raise_()
        qapp.processEvents()
        seen.clear()
        QTest.mouseClick(outside, Qt.MouseButton.LeftButton,
                         pos=outside.rect().center())
        _settle(qapp)
        assert seen and seen[-1][0] is None, seen
        outside.close()
        outside.deleteLater()
    finally:
        _close_all(qapp, panel)


def test_focusing_the_border_entry_card_reports_its_phase(qapp):
    panel = _shown_panel(qapp)
    try:
        # Border chip first (real chip click, as in AN1 tests), then a
        # real click into the Entry card's Duration field: the focused
        # phase is Entry on the Border element. There is no standalone
        # track section any more (AN9).
        chip = next(c for c in panel.element_chips()._chips
                    if c.option().value == "border")
        QTest.mouseClick(chip, Qt.MouseButton.LeftButton,
                         pos=chip.rect().center())
        _settle(qapp)
        assert not hasattr(panel, "_property_section")
        seen: list = []
        panel.focused_phase_changed.connect(
            lambda phase, element, container: seen.append((phase, element, container)))
        entry = panel.card("entry")
        entry.set_expanded(True)
        qapp.processEvents()
        QTest.mouseClick(entry.duration, Qt.MouseButton.LeftButton,
                         pos=entry.duration.rect().center())
        _settle(qapp)
        assert ("entry", "border", "c1") in seen, seen
    finally:
        _close_all(qapp, panel)


# ─── PreviewManager focused-loop wiring (stub preview) ─────────────────────

class _PreviewStub(QWidget):
    def __init__(self, *args, **kwargs):
        super().__init__()
        self.theme = {}
        self.replays: list = []
        self.loop_calls: list = []
        self.stop_calls = 0
        self.refresh_calls = 0
        self.play_all_calls: list = []
        self.stop_play_all_calls = 0
        self.refresh_play_all_calls = 0

    def apply_theme(self, theme, sample_id=None):
        self.theme = dict(theme)

    def apply_theme_in_place(self, theme, flush=False):
        self.theme = dict(theme)

    def replay_phase(self, phase, element=None, container=None):
        self.replays.append((phase, element, container))

    def loop_phase(self, phase, element=None, container=None):
        self.loop_calls.append((phase, element, container))

    def stop_loop_phase(self):
        self.stop_calls += 1

    def refresh_loop_phase(self):
        self.refresh_calls += 1

    def play_all(self, element=None, container=None):
        self.play_all_calls.append((element, container))

    def stop_play_all(self):
        self.stop_play_all_calls += 1

    def refresh_play_all(self):
        self.refresh_play_all_calls += 1

    def show_sample(self, sample_id, theme=None):
        pass

    def set_verse(self, sample_id):
        pass


def _manager(qapp):
    from ui.theme_kit.preview_manager import PreviewManager

    stub = _PreviewStub()
    manager = PreviewManager(stub, None, None, debounce_ms=20)
    manager.load_theme(_theme())
    return manager, stub


def test_manager_loops_the_focused_phase_and_suppresses_pending(qapp):
    manager, stub = _manager(qapp)
    try:
        manager.request_focus_loop("entry", "text", "c1")
        assert stub.loop_calls == [("entry", "text", "c1")]
        assert manager.focus_loop == ("entry", "text", "c1")

        # An edit refreshes the page loop payloads; no one-shot replay is
        # queued behind it (the loop reloads at its next boundary).
        stub.refresh_calls = 0
        manager.update_theme(_theme(), paths=[("containers", 0, "blocks",
                                                "text", "animation", "entry")])
        qapp.processEvents()
        QTest.qWait(120)
        assert stub.refresh_calls >= 1
        assert stub.replays == [], stub.replays

        # The play button for the looping phase restarts it at once.
        manager.request_replay(("entry", "text", "c1"))
        qapp.processEvents()
        assert stub.loop_calls[-1] == ("entry", "text", "c1")
        assert len(stub.loop_calls) == 2

        # A replay for another phase does not fight the focused loop.
        manager.request_replay(("out", "text", "c1"))
        qapp.processEvents()
        QTest.qWait(120)
        assert stub.replays == [], stub.replays

        # Switching focus cuts straight to the new phase's loop.
        manager.request_focus_loop("out", "text", "c1")
        assert stub.loop_calls[-1] == ("out", "text", "c1")
        assert manager.focus_loop == ("out", "text", "c1")

        # AN6's cancel (container switch) stops the page loop too.
        manager.cancel_replay()
        assert manager.focus_loop is None
        assert stub.stop_calls >= 1
    finally:
        manager.shutdown()


def test_manager_stops_the_loop_on_unfocus_and_load(qapp):
    manager, stub = _manager(qapp)
    try:
        manager.request_focus_loop("sustain", "text", "c1")
        manager.request_no_focus()
        assert manager.focus_loop is None
        assert stub.stop_calls >= 1

        manager.request_focus_loop("entry", "border", "c1")
        stops = stub.stop_calls
        manager.load_theme(_theme())
        assert manager.focus_loop is None
        assert stub.stop_calls > stops
    finally:
        manager.shutdown()


# ─── the page loop, under the virtual clock (both renderers) ───────────────

LOOP_DRIVER = r"""
window.__animCalls = [];
const _origAnimate = Element.prototype.animate;
if (_origAnimate) {
  Element.prototype.animate = function (frames, opts) {
    const anim = _origAnimate.call(this, frames, opts);
    let cls = "";
    try { cls = String(this.getAttribute("class") || ""); } catch (e) {}
    window.__animCalls.push({
      cls: cls,
      firstOpacity: frames && frames[0] ? String(frames[0].opacity) : "",
      duration: opts && opts.duration,
      iterations: opts && opts.iterations});
    return anim;
  };
}
window.__payload = function (animation, motion, containerAnimation) {
  const theme = window.__themeFor(animation);
  theme.motion = motion || {};
  if (containerAnimation) theme.containers[0].animation = containerAnimation;
  return {action: "display", kind: "scripture", text: "Jesus wept.",
          reference: "John 11:35", content_types: window.__contentTypes,
          theme_data: theme};
};
window.__textEl = function () {
  return document.querySelector("#rc-cont-main .verse-text");
};
window.__borderEl = function () {
  const layer = document.querySelector("#rc-cont-main .rc-border-layer");
  return layer;
};
window.__snap = function (label, el) {
  const stage = document.getElementById("stage");
  window.__log.push({label: label,
    anims: el ? el.getAnimations().length : -1,
    opacity: el ? parseFloat(getComputedStyle(el).opacity) : -1,
    hidden: stage ? stage.style.visibility === "hidden" : null,
    loopActive: window.previewLoopState ? previewLoopState().active : null,
    loopPhase: window.previewLoopState ? previewLoopState().phase : null,
    loopCalls: window.__animCalls.length});
};
window.__reset = function () {
  if (window.previewLoopStop) previewLoopStop();
  handlePayload({action: "clear"}, true);
  window.__animCalls.length = 0;
};
const F = function (type, duration_ms) {
  return {type: type, duration_ms: duration_ms, easing: "linear"};
};
window.__run = function () {
  try {
    // Entry loop: starts blank-side, restarts at each boundary.
    let p = window.__payload({entry: F("fade_in", 600)});
    window.__reset();
    previewLoop("entry", p, p, "text", "main");
    window.__advance(16);
    window.__snap("entry-start", window.__textEl());
    window.__advance(600);
    window.__snap("entry-boundary", window.__textEl());
    previewLoopStop();
    window.__advance(16);
    window.__snap("entry-stopped", window.__textEl());

    // Exit loop: content at start, exit running, snapping back each time.
    p = window.__payload({out: F("fade_out", 450)});
    window.__reset();
    previewLoop("out", p, p, "text", "main");
    window.__advance(16);
    window.__snap("out-start", window.__textEl());
    window.__advance(450);
    window.__snap("out-boundary", window.__textEl());
    previewLoopStop();

    // Sustain loop: content, one cycle replayed at each boundary. A
    // sustain-role definition (built-ins are IN/OUT only, per AN3).
    p = window.__payload({sustain: {
      type: "probe_pulse", duration_ms: 500, easing: "linear",
      definition: {format: 1, id: "probe_pulse", label: "Pulse",
                   role: "sustain", elements: ["text"], unit: "whole",
                   tracks: [{at: 0, opacity: 0}, {at: 100, opacity: 1}]}}});
    window.__reset();
    previewLoop("sustain", p, p, "text", "main");
    window.__advance(16);
    window.__snap("sustain-start", window.__textEl());
    window.__advance(500);
    window.__snap("sustain-boundary", window.__textEl());
    previewLoopStop();

    // Quiet states: nothing set means nothing loops, static state shown.
    p = window.__payload({});
    window.__reset();
    previewLoop("entry", p, p, "text", "main");
    window.__advance(32);
    window.__snap("entry-none", window.__textEl());
    window.__reset();
    previewLoop("out", p, p, "text", "main");
    window.__advance(32);
    window.__snap("out-none", window.__textEl());
    previewLoopStop();

    // Transition pair, sequential: out leg first, in leg at its boundary.
    p = window.__payload({transition: {in: F("fade_in", 600),
                                       out: F("fade_out", 400)}});
    window.__reset();
    previewLoop("transition_in", p, p, "text", "main");
    window.__advance(16);
    window.__snap("pair-seq-start", window.__textEl());
    window.__log.push({label: "pair-seq-calls-1",
                       calls: window.__animCalls.slice()});
    window.__advance(400);
    window.__snap("pair-seq-mid", window.__textEl());
    window.__log.push({label: "pair-seq-calls-2",
                       calls: window.__animCalls.slice()});
    window.__advance(600);
    window.__snap("pair-seq-boundary", window.__textEl());
    window.__log.push({label: "pair-seq-calls-3",
                       calls: window.__animCalls.slice()});
    previewLoopStop();

    // Transition pair, overlap: both legs are running at the offset.
    p = window.__payload({transition: {in: F("fade_in", 600),
                                       out: F("fade_out", 400)}},
                         {transition: "overlap", overlap_in_offset_ms: 200});
    window.__reset();
    previewLoop("transition_in", p, p, "text", "main");
    window.__advance(216);
    window.__snap("pair-overlap", window.__textEl());
    window.__log.push({label: "pair-overlap-calls",
                       calls: window.__animCalls.slice()});
    previewLoopStop();

    // Reload at the boundary: a refreshed payload's duration applies
    // from the next iteration, never mid-run.
    p = window.__payload({entry: F("fade_in", 600)});
    window.__reset();
    previewLoop("entry", p, p, "text", "main");
    window.__advance(200);
    const p2 = window.__payload({entry: F("fade_in", 1200)});
    previewLoopTheme(p2, p2);
    window.__log.push({label: "reload-calls-1",
                       calls: window.__animCalls.slice()});
    window.__advance(400);
    window.__log.push({label: "reload-calls-2",
                       calls: window.__animCalls.slice()});
    window.__advance(700);
    window.__snap("reload-mid-second", window.__textEl());
    previewLoopStop();

    // Focus switch cuts the old loop: entry loop, then out loop takes over.
    p = window.__payload({entry: F("fade_in", 600), out: F("fade_out", 450)});
    window.__reset();
    previewLoop("entry", p, p, "text", "main");
    window.__advance(200);
    previewLoop("out", p, p, "text", "main");
    window.__advance(16);
    window.__snap("switch-to-out", window.__textEl());
    window.__advance(600);
    window.__snap("switch-after-entry-total", window.__textEl());
    window.__log.push({label: "switch-state",
                       state: previewLoopState()});
    previewLoopStop();

    // Border element: container entry slot on the border layer.
    p = window.__payload({}, {}, {entry: F("fade_in", 700)});
    window.__reset();
    previewLoop("entry", p, p, "border", "main");
    window.__advance(16);
    window.__snap("border-entry-start", window.__borderEl());
    window.__advance(700);
    window.__snap("border-entry-boundary", window.__borderEl());
    previewLoopStop();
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


def _loop_log(renderer):
    import json

    from core import content_types
    from tests.harness.display_page import _drive
    from tests.test_an3_animation_panel import TIMING_DRIVER

    driver = ("window.__contentTypes = "
              + json.dumps(content_types.renderer_registry()) + ";\n"
              + TIMING_DRIVER.split("window.__run = function")[0]
              + LOOP_DRIVER)
    return _drive(renderer, driver=driver, budget_ms=30000)


@pytest.mark.parametrize(
    "renderer",
    __import__("tests.harness.display_page", fromlist=["RENDERERS"]).RENDERERS)
def test_the_page_loop_shapes(renderer):
    from tests.harness.display_page import CHROME

    if CHROME is None:
        pytest.skip("no Chrome installed")
    log = _loop_log(renderer)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]

    # Entry: running at start, running again at the boundary, stopped
    # cleanly on stop with content visible and nothing hidden.
    assert log["entry-start"]["anims"] >= 1, log["entry-start"]
    assert log["entry-start"]["opacity"] < 0.2, log["entry-start"]
    assert log["entry-boundary"]["anims"] >= 1, log["entry-boundary"]
    assert log["entry-boundary"]["loopCalls"] >= 2, log["entry-boundary"]
    assert log["entry-stopped"]["anims"] == 0, log["entry-stopped"]
    assert log["entry-stopped"]["hidden"] is False, log["entry-stopped"]

    # Exit: starts on content, snaps back and runs again at the boundary.
    assert log["out-start"]["anims"] >= 1, log["out-start"]
    assert log["out-boundary"]["anims"] >= 1, log["out-boundary"]

    # Sustain: running, never blank/hidden, replays at its boundary.
    assert log["sustain-start"]["anims"] >= 1, log["sustain-start"]
    assert log["sustain-start"]["hidden"] is False
    assert log["sustain-boundary"]["anims"] >= 1, log["sustain-boundary"]

    # Quiet states: entry shows blank, out shows content, nothing runs.
    assert log["entry-none"]["anims"] == 0, log["entry-none"]
    assert log["entry-none"]["hidden"] is True, log["entry-none"]
    assert log["entry-none"]["loopActive"] is False, log["entry-none"]
    assert log["out-none"]["anims"] == 0, log["out-none"]
    assert log["out-none"]["hidden"] is False, log["out-none"]

    # Sequential pair: first call is the outgoing leg (starts at opacity
    # 1), the incoming leg (starts at 0) begins only after 400 ms, and
    # the next iteration starts at 1000 ms with the outgoing leg again.
    calls1 = log["pair-seq-calls-1"]["calls"]
    calls2 = log["pair-seq-calls-2"]["calls"]
    calls3 = log["pair-seq-calls-3"]["calls"]
    assert calls1 and calls1[0]["firstOpacity"] != "0", calls1
    assert len(calls2) > len(calls1), (calls1, calls2)
    assert calls2[-1]["firstOpacity"] == "0", calls2
    assert len(calls3) > len(calls2), (calls2, calls3)

    # Overlap pair: at 216 ms (offset 200) the incoming leg has already
    # started, unlike sequential above.
    overlap_calls = log["pair-overlap-calls"]["calls"]
    assert any(c["firstOpacity"] == "0" for c in overlap_calls), overlap_calls

    # Reload: the running iteration keeps 600 ms; the next uses 1200 ms
    # and is still running 700 ms into it.
    reload1 = log["reload-calls-1"]["calls"]
    reload2 = log["reload-calls-2"]["calls"]
    assert reload1 and reload1[-1]["duration"] == 600, reload1
    assert reload2 and reload2[-1]["duration"] == 1200, reload2
    assert log["reload-mid-second"]["anims"] >= 1, log["reload-mid-second"]

    # Focus switch: the out loop owns the preview after the switch, past
    # the old entry total.
    assert log["switch-to-out"]["loopPhase"] == "out", log["switch-to-out"]
    assert log["switch-after-entry-total"]["loopPhase"] == "out"
    assert log["switch-state"]["state"]["phase"] == "out"

    # Border: the container entry animation runs on the border layer and
    # restarts at its boundary.
    assert log["border-entry-start"]["anims"] >= 1, log["border-entry-start"]
    assert log["border-entry-boundary"]["anims"] >= 1, log["border-entry-boundary"]


# ─── Part B: Play All in the Designer preview only ─────────────────────────

PLAYALL_DRIVER = r"""
window.__animCalls = [];
const _origAnimate2 = Element.prototype.animate;
if (_origAnimate2) {
  Element.prototype.animate = function (frames, opts) {
    const anim = _origAnimate2.call(this, frames, opts);
    let cls = "";
    try { cls = String(this.getAttribute("class") || ""); } catch (e) {}
    window.__animCalls.push({
      cls: cls,
      firstOpacity: frames && frames[0] ? String(frames[0].opacity) : "",
      duration: opts && opts.duration,
      iterations: opts && opts.iterations});
    return anim;
  };
}
window.__payload = function (animation, motion) {
  const theme = window.__themeFor(animation);
  theme.motion = motion || {};
  return {action: "display", kind: "scripture", text: "Jesus wept.",
          reference: "John 11:35", content_types: window.__contentTypes,
          theme_data: theme};
};
window.__textEl = function () {
  return document.querySelector("#rc-cont-main .verse-text");
};
window.__snap = function (label, el) {
  const stage = document.getElementById("stage");
  window.__log.push({label: label,
    anims: el ? el.getAnimations().length : -1,
    hidden: stage ? stage.style.visibility === "hidden" : null});
};
const F = function (type, duration_ms) {
  return {type: type, duration_ms: duration_ms, easing: "linear"};
};
const PULSE = {type: "probe_pulse", duration_ms: 500, easing: "linear",
  definition: {format: 1, id: "probe_pulse", label: "Pulse",
               role: "sustain", elements: ["text"], unit: "whole",
               tracks: [{at: 0, opacity: 0}, {at: 100, opacity: 1}]}};
const TRANSITION_ANIM = {
  entry: F("fade_in", 600), sustain: PULSE,
  transition: {in: F("fade_in", 600), out: F("fade_out", 400)},
  out: F("fade_out", 450)};
const OUTIN_ANIM = {
  entry: F("fade_in", 600), sustain: PULSE, out: F("fade_out", 450)};

window.__case = function (label, animation, motion, pairTotal) {
  if (window.previewPlayAllStop) previewPlayAllStop();
  if (window.previewLoopStop) previewLoopStop();
  handlePayload({action: "clear"}, true);
  const callStart = window.__animCalls.length;
  const p = window.__payload(animation, motion);
  previewPlayAll(p, p, "text", "main");
  window.__advance(16);
  window.__snap(label + "-entry", window.__textEl());
  window.__advance(600);
  window.__snap(label + "-shown", window.__textEl());
  window.__advance(500);
  window.__snap(label + "-pair", window.__textEl());
  const pairCallStart = window.__animCalls.length;
  window.__advance(216);
  window.__snap(label + "-pair-mid", window.__textEl());
  window.__log.push({label: label + "-pair-mid-calls",
                     calls: window.__animCalls.slice(pairCallStart)});
  window.__advance(pairTotal);
  window.__snap(label + "-exit", window.__textEl());
  window.__advance(10000);
  const state = previewPlayAllState ? previewPlayAllState() : {};
  window.__log.push({label: label + "-state", state: state,
                     anims: window.__textEl()
                       ? window.__textEl().getAnimations().length : -1,
                     hidden: (function () {
                       const stage = document.getElementById("stage");
                       return stage ? stage.style.visibility === "hidden"
                                    : null; })(),
                     calls: window.__animCalls.slice(callStart)});
  if (window.previewPlayAllStop) previewPlayAllStop();
};

const M = function (in_out, transition, deck_steps, cloak) {
  return {in_out: in_out, transition: transition, deck_steps: deck_steps,
          sustain_when_cloaked: cloak || "pause",
          overlap_in_offset_ms: 200};
};

window.__run = function () {
  try {
    window.__case("c1", TRANSITION_ANIM, M("sequential", "sequential", "out_in"), 1000);
    window.__case("c2", OUTIN_ANIM, M("sequential", "sequential", "instant"), 0);
    window.__case("c3", TRANSITION_ANIM, M("sequential", "overlap", "out_in"), 800);
    window.__case("c4", TRANSITION_ANIM, M("sequential", "overlap", "instant"), 800);
    window.__case("c5", OUTIN_ANIM, M("overlap", "sequential", "out_in"), 800);
    window.__case("c6", OUTIN_ANIM, M("overlap", "sequential", "instant"), 0);
    window.__case("c7", TRANSITION_ANIM, M("overlap", "overlap", "out_in"), 800);
    window.__case("c8", TRANSITION_ANIM, M("overlap", "overlap", "instant"), 800);
    // While cloaked on/off: same sequence, setting echoed (no cloak beat).
    window.__case("wc-pause", TRANSITION_ANIM,
                  M("sequential", "sequential", "out_in", "pause"), 1000);
    window.__case("wc-run", TRANSITION_ANIM,
                  M("sequential", "sequential", "out_in", "run"), 1000);
    // Nothing set: every step skipped, no stall, ends blank.
    window.__case("none", {}, M("sequential", "sequential", "out_in"), 0);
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


def _playall_log(renderer):
    import json

    from core import content_types
    from tests.harness.display_page import _drive
    from tests.test_an3_animation_panel import TIMING_DRIVER

    driver = ("window.__contentTypes = "
              + json.dumps(content_types.renderer_registry()) + ";\n"
              + TIMING_DRIVER.split("window.__run = function")[0]
              + PLAYALL_DRIVER)
    return _drive(renderer, driver=driver, budget_ms=60000)


@pytest.mark.parametrize(
    "renderer",
    __import__("tests.harness.display_page", fromlist=["RENDERERS"]).RENDERERS)
def test_play_all_sequences_for_all_eight_combinations(renderer):
    from tests.harness.display_page import CHROME

    if CHROME is None:
        pytest.skip("no Chrome installed")
    log = _playall_log(renderer)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]

    def state(label):
        return log[label + "-state"]["state"]

    def events(label):
        return state(label)["events"]

    # Entry plays, then Sustain governs the shown dwell in every case.
    for label in ("c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8"):
        assert log[label + "-entry"]["anims"] >= 1, (label, log[label + "-entry"])
        assert log[label + "-entry"]["hidden"] is False, label
        assert log[label + "-shown"]["anims"] >= 1, (label, log[label + "-shown"])
        assert log[label + "-exit"]["anims"] >= 1, (label, log[label + "-exit"])

    # The eight combinations (In/out x Transition x Deck steps).
    assert events("c1") == ["blank", "entry", "shown", "transition-out",
                            "transition-in", "exit", "blank"], events("c1")
    assert events("c2") == ["blank", "entry", "shown", "deck-instant",
                            "exit", "blank"], events("c2")
    assert events("c3") == ["blank", "entry", "shown", "transition-out",
                            "transition-in", "exit", "blank"], events("c3")
    assert events("c4") == events("c3"), (events("c4"), events("c3"))
    assert events("c5") == ["blank", "entry", "shown", "out", "in",
                            "exit", "blank"], events("c5")
    assert events("c6") == ["blank", "entry", "shown", "deck-instant",
                            "exit", "blank"], events("c6")
    assert events("c7") == events("c3"), (events("c7"), events("c3"))
    assert events("c8") == events("c3"), (events("c8"), events("c3"))

    # Overlap proofs: 216 ms into the pair (offset 200) the incoming leg
    # (first opacity 0) has started; sequential cases have not started it.
    def mid_calls(label):
        return log[label + "-pair-mid-calls"]["calls"]

    assert any(c["firstOpacity"] == "0" for c in mid_calls("c3")), mid_calls("c3")
    assert any(c["firstOpacity"] == "0" for c in mid_calls("c5")), mid_calls("c5")
    assert not any(c["firstOpacity"] == "0" for c in mid_calls("c1")), mid_calls("c1")

    # Settings are echoed from the selected container's theme motion.
    assert state("c3")["settings"]["transition"] == "overlap"
    assert state("c3")["settings"]["in_out"] == "sequential"
    assert state("c5")["settings"]["in_out"] == "overlap"
    assert state("c6")["settings"]["deck_steps"] == "instant"

    # While cloaked: no cloak beat in the lifecycle, so the visible
    # sequence is identical and only the echoed setting differs.
    assert events("wc-run") == events("wc-pause") == events("c1")
    assert state("wc-run")["settings"]["sustain_when_cloaked"] == "run"
    assert state("wc-pause")["settings"]["sustain_when_cloaked"] == "pause"

    # None everything: all steps skipped, no stall, ends blank and idle.
    none_state = state("none")
    assert none_state["active"] is False, none_state
    assert set(none_state["skipped"]) >= {"entry", "shown", "exit"}, none_state
    assert log["none-state"]["hidden"] is True
    assert log["none-state"]["anims"] == 0

    # Every full case ends inactive on blank.
    for label in ("c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8"):
        assert state(label)["active"] is False, (label, state(label))
        assert log[label + "-state"]["hidden"] is True, label


def test_play_all_guard_nothing_shared_with_display_tabs():
    """Part B is a Designer sandbox: no Display/cloak/deck-step wiring."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    forbidden = ("previewPlayAll", "previewLoop", "play_all")
    for rel in ("ui/tabs/presentation_tab.py", "ui/tabs/slides_tab.py",
                "core/display_state.py", "core/motion_state.py"):
        text = (root / rel).read_text(encoding="utf-8")
        for needle in forbidden:
            assert needle not in text, (rel, needle)
    # The Play All implementation itself never drives handlePayload's
    # live motion actions: it stays in the preview section.
    js = (root / "display/display.js").read_text(encoding="utf-8")
    start = js.index("Play All: the canonical sequence as a sandbox")
    end = js.index("window.previewPlayAll = previewPlayAll;", start)
    section = js[start:end]
    assert "handlePayload" not in section
    assert "MotionState" not in section
    assert "sandbox" in section.lower() or "demonstration" in section.lower()


def test_manager_play_all_stops_focus_loop_and_vice_versa(qapp):
    manager, stub = _manager(qapp)
    try:
        manager.request_focus_loop("entry", "text", "c1")
        manager.play_all("text", "c1")
        assert stub.play_all_calls == [("text", "c1")], stub.play_all_calls
        assert manager.focus_loop is None

        # Focusing a phase again cuts Play All off.
        manager.request_focus_loop("out", "text", "c1")
        assert stub.stop_play_all_calls >= 1
        assert manager.focus_loop == ("out", "text", "c1")

        # Container switch (AN6 cancel) stops Play All too.
        manager.play_all("text", "c1")
        stops = stub.stop_play_all_calls
        manager.cancel_replay()
        assert stub.stop_play_all_calls > stops
    finally:
        manager.shutdown()


def test_tab_play_all_button_and_focus_cut(qapp, monkeypatch):
    from ui.tabs import theme_designer_tab as module

    monkeypatch.setattr(module, "ThemePreview", _PreviewStub)
    tab = module.ThemeDesignerTab()
    tab.resize(1500, 950)
    tab.show()
    _settle(qapp)
    try:
        tab._document.replace(_theme(), source=object())
        _settle(qapp)
        stub = tab._preview
        QTest.mouseClick(tab._play_all_button, Qt.MouseButton.LeftButton,
                         pos=tab._play_all_button.rect().center())
        _settle(qapp)
        assert stub.play_all_calls == [("text", "c1")], stub.play_all_calls

        # Focusing a phase card cuts Play All off and starts the loop.
        card = tab._animations_panel.card("sustain")
        QTest.mouseClick(card.header, Qt.MouseButton.LeftButton,
                         pos=card.header.rect().center())
        _settle(qapp)
        assert stub.stop_play_all_calls >= 1
        assert ("sustain", "text", "c1") in stub.loop_calls, stub.loop_calls
    finally:
        tab.close()
        tab.deleteLater()
        _settle(qapp)
