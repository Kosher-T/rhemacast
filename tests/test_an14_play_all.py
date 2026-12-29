"""AN14 item 4: Play all rebuilt in the Animations pane.

The button moves into the right pane. Play all runs its own sequencer
instance built by the same factory as the Display sequencer. The sequence
is fixed: blank 1 s, Entry + Sustain together, wait 2 s, B, C, D (each with
a 2 s wait), Exit to blank and a 2 s wait, then restore the prior view.
"""

from __future__ import annotations

import copy
import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtWidgets import QApplication, QPushButton, QWidget  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
from PyQt6 import QtWebEngineWidgets  # noqa: F401,E402

RENDERERS = ["display/display.js", "ui/widgets/display_view.py"]

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication([])
    return _QAPP


def _settle(qapp, rounds: int = 4) -> None:
    for _ in range(rounds):
        qapp.processEvents()


# ─── Python side: pane, payloads, manager policy ───────────────────────────

class _PreviewStub(QWidget):
    def __init__(self, *args, **kwargs):
        super().__init__()
        self.calls: list = []

    def apply_theme(self, theme, sample_id=None):
        self.calls.append(("apply_theme", sample_id))

    def apply_theme_in_place(self, theme, flush=False):
        self.calls.append(("apply_theme_in_place", bool(flush)))

    def play_all(self, element=None, container=None):
        self.calls.append(("play_all", element, container))

    def stop_play_all(self):
        self.calls.append(("stop_play_all",))

    def refresh_play_all(self):
        self.calls.append(("refresh_play_all",))

    def show_sample(self, sample_id, theme=None):
        self.calls.append(("show_sample", sample_id))

    def clear(self):
        pass


def _theme() -> dict:
    return {
        "schema_version": 3, "name": "an14_play_all",
        "animation_scope": "container",
        "motion": {"in_out": "sequential", "transition": "sequential",
                   "overlap_in_offset_ms": 0,
                   "sustain_when_cloaked": "pause",
                   "deck_steps": "out_in"},
        "canvas": {"width": 1920, "height": 1080,
                   "background": "transparent"},
        "containers": [{
            "id": "c1", "label": "Verse", "type": "verse", "visible": True,
            "layer": 1, "width": "100%", "height": "100%",
            "position": {"anchor": "center"}, "opacity": 1,
            "border": "2px solid #ffffff",
            "blocks": {"text": {"visible": True, "size": 48,
                                "color": "#ffffff", "animation": {
                                    "entry": {"type": "fade_in",
                                              "duration_ms": 300}}}},
        }],
        "animations": {},
    }


def test_play_all_lives_in_animations_pane_and_old_button_is_gone(qapp,
                                                                  monkeypatch):
    from ui.tabs import theme_designer_tab as module
    from ui.widgets.theme_designer.animation_panel import AnimationPanel

    panel = AnimationPanel()
    panel.load_theme(_theme())
    button = panel.play_all_button()
    assert isinstance(button, QPushButton)
    assert button.text() == "Play all"
    assert button.parent() is panel or panel.isAncestorOf(button)
    seen: list = []
    panel.play_all_requested.connect(lambda: seen.append(True))
    button.click()
    assert seen == [True]
    panel.deleteLater()

    monkeypatch.setattr(module, "ThemePreview", _PreviewStub)
    tab = module.ThemeDesignerTab()
    tab.resize(1500, 950)
    tab.show()
    _settle(qapp)
    try:
        tab._document.replace(_theme(), source=object())
        _settle(qapp)
        assert not hasattr(tab, "_play_all_button")
        panel_btn = tab._animations_panel.play_all_button()
        assert panel_btn.text() == "Play all"
        assert tab._animations_panel.isAncestorOf(panel_btn)
        tab._preview.calls.clear()
        panel_btn.click()
        _settle(qapp)
        assert ("play_all", "text", "c1") in tab._preview.calls, \
            tab._preview.calls
        # The Stage row still holds the sample selector; Play all is not
        # beside it any more.
        layout = tab._samples.parentWidget().layout()
        assert layout is not None
        found_stage_button = False
        for index in range(layout.count()):
            widget = layout.itemAt(index).widget()
            if isinstance(widget, QPushButton) and widget.text() == "Play all":
                found_stage_button = True
        assert not found_stage_button
    finally:
        tab.close()
        tab.deleteLater()
        _settle(qapp)


def _multi_theme(scope: str) -> dict:
    containers = [
        {"id": "c1", "label": "Verse", "type": "verse", "visible": True,
         "layer": 1, "width": "100%", "height": "100px",
         "position": {"anchor": "center"}, "opacity": 1,
         "blocks": {"text": {"visible": True, "size": 40,
                             "color": "#ffffff"}}},
        {"id": "c2", "label": "Ref", "type": "reference", "visible": True,
         "layer": 1, "width": "100%", "height": "60px",
         "position": {"anchor": "center"}, "opacity": 1,
         "blocks": {"text": {"visible": True, "size": 30,
                             "color": "#ffffff"}}},
        {"id": "c3", "label": "Custom", "type": "custom", "slot": "announce",
         "visible": True, "layer": 1, "width": "100%", "height": "60px",
         "position": {"anchor": "center"}, "opacity": 1,
         "blocks": {"text": {"visible": True, "size": 30,
                             "color": "#ffffff"}}},
        {"id": "c4", "label": "Deck", "type": "deck_title", "visible": True,
         "layer": 1, "width": "100%", "height": "60px",
         "position": {"anchor": "center"}, "opacity": 1,
         "blocks": {"text": {"visible": True, "size": 30,
                             "color": "#ffffff"}}},
        {"id": "c5", "label": "Tr", "type": "translation", "visible": True,
         "layer": 1, "width": "100%", "height": "60px",
         "position": {"anchor": "center"}, "opacity": 1,
         "blocks": {"text": {"visible": True, "size": 30,
                             "color": "#ffffff"}}},
    ]
    theme = {
        "schema_version": 3, "name": "an14_multi",
        "animation_scope": scope,
        "canvas": {"width": 1920, "height": 1080,
                   "background": "transparent"},
        "containers": containers,
        "animations": {},
    }
    if scope == "slide":
        theme["slide_animation"] = {
            "entry": {"type": "fade_in", "duration_ms": 300}}
    return theme


def _preview_for(theme: dict):
    from core.theme_schema import normalize_theme
    from ui.widgets.theme_preview import ThemePreview

    resolved, report = normalize_theme(copy.deepcopy(theme), name="an14")
    assert report.errors == [], report.errors
    preview = ThemePreview.__new__(ThemePreview)
    preview._theme_data = resolved
    preview._verse_key = "medium"
    return preview


def test_play_all_payloads_container_scope_changes_only_focused_container():
    from ui.theme_kit import sample_content as library

    preview = _preview_for(_multi_theme("container"))
    cases = {
        "c1": ("text", "verse"),
        "c2": ("reference", "reference"),
        "c4": ("deck_title", "deck_title"),
        "c5": ("translation", "translation"),
    }
    base = preview._play_all_payloads("c1")[0]
    for container_id, (field, type_id) in cases.items():
        payloads = preview._play_all_payloads(container_id)
        assert len(payloads) == 4
        a, b, c, d = payloads
        assert a[field] == base[field]
        assert (b[field], c[field], d[field]) == (
            library.sample_text(type_id, "short"),
            library.sample_text(type_id, "medium"),
            library.sample_text(type_id, "long"))
        # INTENDED (canvas-restore): reference/translation restored to
        # AN12 short texts, so they no longer vary across selections;
        # verse/custom and deck_title still do.
        if field in ("text", "deck_title"):
            assert len({b[field], c[field], d[field]}) == 3
        for other_field in ("text", "reference", "translation",
                            "deck_title"):
            if other_field != field:
                assert b[other_field] == base[other_field]
                assert c[other_field] == base[other_field]
                assert d[other_field] == base[other_field]
        assert b["slots"]["custom"] == base["slots"]["custom"]

    # Custom focused container uses its named slot from the shared pool.
    payloads = preview._play_all_payloads("c3")
    a, b, c, d = payloads
    assert (b["slots"]["announce"], c["slots"]["announce"],
            d["slots"]["announce"]) == (
        library.sample_text("custom", "short"),
        library.sample_text("custom", "medium"),
        library.sample_text("custom", "long"))
    assert b["slots"]["custom"] == a["slots"]["custom"]
    assert b["text"] == a["text"]


def test_play_all_payloads_slide_scope_changes_every_container_from_pool():
    from ui.theme_kit import sample_content as library

    preview = _preview_for(_multi_theme("slide"))
    payloads = preview._play_all_payloads("c1")
    assert len(payloads) == 4
    a, b, c, d = payloads
    for key, payload in zip(("short", "medium", "long"), (b, c, d)):
        assert payload["text"] == library.sample_text("verse", key)
        assert payload["reference"] == library.sample_text(
            "reference", key)
        assert payload["translation"] == library.sample_text(
            "translation", key)
        assert payload["deck_title"] == library.sample_text(
            "deck_title", key)
        assert payload["title"] == payload["deck_title"]
        assert payload["slots"]["announce"] == library.sample_text(
            "custom", key)
        assert payload["slots"]["custom"] == library.sample_text(
            "custom", key)
    # INTENDED (canvas-restore): AN12 sample texts restored; verse and
    # deck_title still grow across selections, reference/translation
    # are the short AN12 strings in every selection.
    for field in ("text", "deck_title"):
        assert len({b[field], c[field], d[field]}) == 3
        assert len(b[field]) < len(c[field]) < len(d[field])
    assert (b["translation"], c["translation"], d["translation"]) == (
        "KJV", "KJV", "KJV")
    assert (b["reference"], c["reference"], d["reference"]) == (
        "JOHN 11:35", "JOHN 11:25-26", "SONG OF SOLOMON 2:10-12")


def test_play_all_payloads_test_preview_call_passes_three_versions(qapp):
    from ui.widgets.theme_preview import ThemePreview

    class _ViewStub:
        def __init__(self):
            self.calls: list = []

        def play_all_preview(self, *args, **kwargs):
            self.calls.append((args, kwargs))

    preview = ThemePreview.__new__(ThemePreview)
    preview._theme_data = None
    preview._verse_key = "medium"
    preview._view = _ViewStub()
    preview._payload = lambda key, theme_data=None: {
        "kind": "scripture", "text": key,
        "theme_data": {"containers": [{"id": "c1", "type": "verse"}]}}
    preview.play_all("text", "c1")
    assert len(preview._view.calls) == 1
    args, kwargs = preview._view.calls[0]
    assert len(args) == 4
    assert all(isinstance(item, dict) for item in args)
    assert kwargs == {"element": "text", "container": "c1"}


def test_manager_stops_and_restores_on_edit_focus_and_again(qapp):
    from ui.theme_kit.preview_manager import PreviewManager

    stub = _PreviewStub()
    manager = PreviewManager(stub, None, None, debounce_ms=20)
    manager.load_theme(_theme())
    stub.calls.clear()

    manager.play_all("text", "c1")
    assert ("play_all", "text", "c1") in stub.calls
    # Play all again stops the previous run before starting the new one.
    stub.calls.clear()
    manager.play_all("text", "c1")
    assert [call[0] for call in stub.calls] == ["stop_play_all", "play_all"]

    # Editing stops Play all, restores, then lands the edited theme.
    stub.calls.clear()
    manager.update_theme(_theme(), [("motion", "transition")])
    assert [call[0] for call in stub.calls] == [
        "stop_play_all", "apply_theme_in_place"]
    assert manager._playing_all is False
    assert not any(call[0] == "refresh_play_all" for call in stub.calls)

    # Focus change stops Play all.
    manager.play_all("text", "c1")
    stub.calls.clear()
    manager.request_focus_loop("out", "text", "c1")
    assert stub.calls[0] == ("stop_play_all",)
    manager.request_no_focus()

    # Container switch stops Play all.
    manager.play_all("text", "c1")
    stub.calls.clear()
    manager.cancel_replay()
    assert ("stop_play_all",) in stub.calls

    # A phase replay request stops Play all before replaying.
    manager.play_all("text", "c1")
    stub.calls.clear()
    manager.request_replay(("entry", "text", "c1"))
    assert stub.calls[0] == ("stop_play_all",)
    manager._debounce.stop()

    # Sample change stops Play all too.
    manager.play_all("text", "c1")
    stub.calls.clear()
    manager.set_sample("longest", _theme())
    assert stub.calls[0] == ("stop_play_all",)
    manager.shutdown()


def test_play_all_has_its_own_sequencer_and_no_display_state():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    js = (root / "display/display.js").read_text(encoding="utf-8")
    start = js.index("// ─── Play All: the display sequence as a preview")
    end = js.index("window.previewPlayAll = previewPlayAll;", start)
    section = js[start:end]
    for forbidden in ("handlePayload", "_displaySeq", "_motionState",
                      "_prevPayload", "__rcMotionState", "_lastPlan",
                      "_startSustain", "_stopSustain"):
        assert forbidden not in section, forbidden
    assert '_makeSequencer("playAll")' in section
    assert "_runSequencerSteps(_playAllSeq" in section
    view = (root / "ui/widgets/display_view.py").read_text(encoding="utf-8")
    assert section in view
    # Display tabs and core state stay unaware of Play all.
    for rel in ("ui/tabs/presentation_tab.py", "ui/tabs/slides_tab.py",
                "core/display_state.py", "core/motion_state.py"):
        text = (root / rel).read_text(encoding="utf-8")
        for needle in ("previewPlayAll", "play_all"):
            assert needle not in text, (rel, needle)


# ─── Renderer side: deterministic timing, scopes, overlap, None ────────────

_DRIVER_PREFIX = r"""
window.__log = [];
window.__errs = [];
window.addEventListener("error", function (e) {
  window.__errs.push(String(e.message) + " @" + e.lineno);
});
window.__calls = [];
const __origAnimate = Element.prototype.animate;
if (__origAnimate) {
  Element.prototype.animate = function (frames, opts) {
    const parent = this.closest && this.closest(".rc-container");
    window.__calls.push({
      at: Math.round(performance.now()),
      tag: String(this.id || this.getAttribute("class") || this.tagName),
      parent: parent ? parent.id : "",
      opacity0: frames && frames[0] ? String(frames[0].opacity) : "",
      duration: opts && opts.duration,
      infinite: !!(opts && opts.iterations === Infinity)
    });
    return __origAnimate.call(this, frames, opts);
  };
}
window.__defs = function () {
  return {
    entry_a: {type: "fade_in", duration_ms: 80, easing: "linear"},
    out_a: {type: "fade_out", duration_ms: 80, easing: "linear"},
    tout_a: {type: "fade_out", duration_ms: 100, easing: "linear"},
    tin_a: {type: "fade_in", duration_ms: 120, easing: "linear"},
    pulse_a: {type: "probe_pulse", duration_ms: 40, easing: "linear",
      definition: {format: 1, id: "probe_pulse", label: "Pulse",
                   role: "sustain", elements: ["text"], unit: "whole",
                   slide_eligible: true,
                   tracks: [{at: 0, opacity: 0.6}, {at: 100, opacity: 1}]}}
  };
};
window.__slots = function (none) {
  if (none) {
    return {entry: null, out: null, sustain: null,
            transition: {out: null, in: null}};
  }
  return {entry: "entry_a", out: "out_a",
          transition: {out: "tout_a", in: "tin_a"}, sustain: "pulse_a"};
};
window.__containerTheme = function (order, none) {
  return {
    schema_version: 3, name: "an14_play_container",
    animation_scope: "container",
    canvas: {width: 1920, height: 1080, background: "transparent"},
    motion: {in_out: "sequential", transition: order,
             overlap_in_offset_ms: 30, sustain_when_cloaked: "pause",
             deck_steps: "out_in"},
    containers: [
      {id: "c1", type: "verse", visible: true, layer: 1,
       width: "100%", height: "120px", position: {anchor: "center"},
       opacity: 1, border: "4px solid #ffffff",
       blocks: {body: {visible: true, valign: "center", gap: 12},
                text: {visible: true, size: 64, color: "#ffffff",
                       line_height: 1.2, text_align: "center",
                       animation: window.__slots(none)}}},
      {id: "c2", type: "reference", visible: true, layer: 1,
       width: "100%", height: "60px", position: {anchor: "center"},
       opacity: 1,
       blocks: {body: {visible: true, valign: "center", gap: 12},
                text: {visible: true, size: 32, color: "#ffffff",
                       line_height: 1.2, text_align: "center",
                       animation: window.__slots(none)}}}
    ],
    animations: window.__defs()
  };
};
window.__slideTheme = function (order) {
  return {
    schema_version: 3, name: "an14_play_slide",
    animation_scope: "slide",
    canvas: {width: 1920, height: 1080, background: "transparent"},
    motion: {in_out: "sequential", transition: order,
             overlap_in_offset_ms: 30, sustain_when_cloaked: "pause",
             deck_steps: "out_in"},
    containers: [
      {id: "c1", type: "verse", visible: true, layer: 1,
       width: "100%", height: "120px", position: {anchor: "center"},
       opacity: 1,
       blocks: {body: {visible: true, valign: "center", gap: 12},
                text: {visible: true, size: 64, color: "#ffffff",
                       line_height: 1.2, text_align: "center"}}},
      {id: "c2", type: "reference", visible: true, layer: 1,
       width: "100%", height: "60px", position: {anchor: "center"},
       opacity: 1,
       blocks: {body: {visible: true, valign: "center", gap: 12},
                text: {visible: true, size: 32, color: "#ffffff",
                       line_height: 1.2, text_align: "center"}}}
    ],
    slide_animation: window.__slots(false),
    animations: window.__defs()
  };
};
window.__mkPayload = function (theme, text, ref) {
  return {action: "display", kind: "scripture", book: "John",
          chapter: "11", verse: 35, text: text, reference: ref,
          translation: "KJV", deck_title: "Deck",
          slots: {custom: text},
          content_types: window.__contentTypes, theme_data: theme};
};
window.__record = function (label, value) {
  window.__log.push({label: label, value: value});
};
window.__advanceUntil = function (event, max) {
  let elapsed = 0;
  while (elapsed < (max || 40000)) {
    const state = previewPlayAllState();
    if (state.events.indexOf(event) !== -1) return state;
    window.__advance(16);
    elapsed += 16;
  }
  return previewPlayAllState();
};
window.__advanceUntilText = function (needle, max) {
  let elapsed = 0;
  while (elapsed < (max || 40000)) {
    const el = document.getElementById("rc-cont-c1");
    if (el && el.textContent.indexOf(needle) !== -1) return true;
    window.__advance(16);
    elapsed += 16;
  }
  return false;
};
window.__cont = function (id) {
  const el = document.getElementById("rc-cont-" + id);
  return {
    text: el ? el.textContent : "",
    hidden: el ? el.classList.contains("hidden") : null,
    opacity: el ? getComputedStyle(el).opacity : null,
    visibility: el ? getComputedStyle(el).visibility : null,
    anims: el ? el.getAnimations({subtree: true}).length : -1
  };
};
window.__visibleCloneText = function () {
  const layers = document.querySelectorAll(".rc-overlap-layer");
  if (!layers.length) return "";
  const clone = layers[layers.length - 1];
  const el = clone.querySelector("#rc-cont-c1");
  return el ? el.textContent : "";
};
window.__run = function () {
  try {
    const seqCalls0 = window.__calls.length;
    // ── Sequential container scope, focused c1, c2 stays visible/still ──
    handlePayload({action: "clear"}, true);
    const A = window.__mkPayload(window.__containerTheme("sequential"),
                                 "AAAA", "Ref stays");
    const B = window.__mkPayload(A.theme_data, "BB", "Ref stays");
    const C = window.__mkPayload(A.theme_data, "CCCCCC", "Ref stays");
    const D = window.__mkPayload(A.theme_data, "DDDDDDDDDD", "Ref stays");
    const seqBefore = window.__rcDisplaySequencerState();
    const seqStart = previewPlayAll(A, B, C, D, "text", "c1");
    window.__advance(400);
    const blank = {state: previewPlayAllState(),
                   c1: window.__cont("c1"), c2: window.__cont("c2")};
    window.__record("seq-start", seqStart);
    window.__record("blank", blank);

    window.__advanceUntil("entry");
    window.__advance(8);
    const entryCalls = window.__calls.slice(seqCalls0);
    const entryC1 = entryCalls.filter(c => c.parent === "rc-cont-c1");
    const entryC2 = entryCalls.filter(c => c.parent === "rc-cont-c2");
    window.__record("entry", {
      state: previewPlayAllState(), c1: window.__cont("c1"),
      c2: window.__cont("c2"),
      c1Calls: entryC1, c2Calls: entryC2
    });

    window.__advanceUntil("wait");
    window.__advance(32);
    window.__record("wait", {state: previewPlayAllState(),
                             c1: window.__cont("c1"),
                             c2: window.__cont("c2")});

    window.__advanceUntilText("BB");
    window.__record("b-shown", {state: previewPlayAllState(),
                                c1: window.__cont("c1"),
                                c2: window.__cont("c2")});
    window.__advanceUntilText("CCCCCC");
    window.__record("c-shown", {state: previewPlayAllState(),
                                c1: window.__cont("c1"),
                                c2: window.__cont("c2")});
    window.__advanceUntilText("DDDDDDDDDD");
    window.__record("d-shown", {state: previewPlayAllState(),
                                c1: window.__cont("c1"),
                                c2: window.__cont("c2")});

    window.__advanceUntil("exit");
    window.__advance(16);
    window.__record("exit", {state: previewPlayAllState(),
                             c1: window.__cont("c1"),
                             c2: window.__cont("c2")});
    window.__advanceUntil("restore");
    window.__advance(16);
    window.__record("done", {
      state: previewPlayAllState(), c1: window.__cont("c1"),
      c2: window.__cont("c2"),
      hiddenPage: document.getElementById("stage").style.visibility,
      seqAfter: window.__rcDisplaySequencerState(),
      seqBefore: seqBefore,
      playSeq: window.__rcPlayAllSequencerState(),
      totalCalls: window.__calls.length,
      c2CallsAll: window.__calls.filter(c => c.parent === "rc-cont-c2").length
    });

    // ── Overlap order container scope ──
    handlePayload({action: "clear"}, true);
    previewPlayAllStop();
    const ovTheme = window.__containerTheme("overlap");
    const OA = window.__mkPayload(ovTheme, "OVAA", "Ref OV");
    const OB = window.__mkPayload(ovTheme, "OVBB", "Ref OV");
    const OC = window.__mkPayload(ovTheme, "OVCCCC", "Ref OV");
    const OD = window.__mkPayload(ovTheme, "OVDDDDDD", "Ref OV");
    const ovCaseCalls0 = window.__calls.length;
    previewPlayAll(OA, OB, OC, OD, "text", "c1");
    window.__advanceUntil("transition-b");
    const ovStateB = previewPlayAllState();
    window.__advance(48);
    const ovCalls48 = window.__calls.slice(ovCaseCalls0).map(c => ({
      at: c.at, parent: c.parent, opacity0: c.opacity0,
      duration: c.duration, infinite: c.infinite}));
    const ovMid = {clone: window.__visibleCloneText(),
                   c1: window.__cont("c1"), c2: window.__cont("c2")};
    window.__advance(140);
    const ovAfterB = {clone: window.__visibleCloneText(),
                      c1: window.__cont("c1"), c2: window.__cont("c2"),
                      state: previewPlayAllState()};
    window.__advanceUntil("transition-c", 40000);
    const ovStateC = previewPlayAllState();
    window.__advance(32);
    const ovDuringWait = {c1: window.__cont("c1"),
                          c2: window.__cont("c2"),
                          clone: window.__visibleCloneText()};
    window.__advanceUntil("restore", 40000);
    window.__advance(16);
    window.__record("overlap", {
      calls48: ovCalls48, stateB: ovStateB, stateC: ovStateC,
      mid: ovMid, afterB: ovAfterB, duringWait: ovDuringWait,
      done: previewPlayAllState()
    });

    // ── All None theme: instant phases, waits remain ──
    handlePayload({action: "clear"}, true);
    previewPlayAllStop();
    const noneTheme = window.__containerTheme("sequential", true);
    const NA = window.__mkPayload(noneTheme, "NONE A", "Ref N");
    const NB = window.__mkPayload(noneTheme, "NONE BB", "Ref N");
    const NC = window.__mkPayload(noneTheme, "NONE CCC", "Ref N");
    const ND = window.__mkPayload(noneTheme, "NONE DDDD", "Ref N");
    const noneCalls0 = window.__calls.length;
    previewPlayAll(NA, NB, NC, ND, "text", "c1");
    window.__advanceUntil("restore", 40000);
    window.__advance(16);
    window.__record("none", {
      state: previewPlayAllState(), c1: window.__cont("c1"),
      c2: window.__cont("c2"),
      calls: window.__calls.length - noneCalls0
    });

    // ── Slide scope: every container changes; stage is the target ──
    handlePayload({action: "clear"}, true);
    previewPlayAllStop();
    const slideTheme = window.__slideTheme("sequential");
    const SA = window.__mkPayload(slideTheme, "SLIDE A", "Slide Ref A");
    const SB = window.__mkPayload(slideTheme, "SLIDE BB", "Slide Ref BB");
    const SC = window.__mkPayload(slideTheme, "SLIDE CCC", "Slide Ref CCC");
    const SD = window.__mkPayload(slideTheme, "SLIDE DDDD", "Slide Ref DDDD");
    const slideCalls0 = window.__calls.length;
    previewPlayAll(SA, SB, SC, SD, "text", "c1");
    window.__advance(400);
    const slideBlank = {
      state: previewPlayAllState(),
      pageHidden: document.getElementById("stage").style.visibility,
      c1: window.__cont("c1"), c2: window.__cont("c2")};
    window.__advanceUntil("entry");
    window.__advance(8);
    const slideEntryCalls = window.__calls.slice(slideCalls0);
    const slideEntry = {
      state: previewPlayAllState(),
      c1: window.__cont("c1"), c2: window.__cont("c2"),
      calls: slideEntryCalls};
    window.__advanceUntilText("SLIDE BB");
    const slideB = {c1: window.__cont("c1"), c2: window.__cont("c2")};
    window.__advanceUntilText("SLIDE CCC");
    const slideC = {c1: window.__cont("c1"), c2: window.__cont("c2")};
    window.__advanceUntilText("SLIDE DDDD");
    const slideD = {c1: window.__cont("c1"), c2: window.__cont("c2")};
    window.__advanceUntil("restore", 40000);
    window.__advance(16);
    window.__record("slide", {
      blank: slideBlank, entry: slideEntry,
      b: slideB, c: slideC, d: slideD,
      done: Object.assign({}, previewPlayAllState(), {
        pageHidden: document.getElementById("stage").style.visibility}),
      c1: window.__cont("c1"), c2: window.__cont("c2")
    });

    // ── Play all again and stop restore the prior view ──
    handlePayload({action: "clear"}, true);
    previewPlayAllStop();
    document.querySelectorAll(".rc-container").forEach(function (el) {
      el.classList.remove("hidden");
    });
    document.getElementById("stage").style.visibility = "";
    previewPlayAll(A, B, C, D, "text", "c1");
    window.__advanceUntil("transition-b");
    window.__advance(200);
    const mid = previewPlayAllState();
    const restarted = previewPlayAll(A, B, C, D, "text", "c1");
    const afterRestart = {
      midActive: mid.active, restartedEvents: restarted.events,
      restartedStep: restarted.step,
      c1: window.__cont("c1"), c2: window.__cont("c2")};
    window.__advance(400);
    const stopped = previewPlayAllStop();
    window.__advance(32);
    window.__record("stop-restart", {
      afterRestart: afterRestart, stopped: stopped,
      c1: window.__cont("c1"), c2: window.__cont("c2"),
      pageHidden: document.getElementById("stage").style.visibility,
      playSeq: window.__rcPlayAllSequencerState()
    });
  } catch (e) {
    window.__errs.push("run: " + e + " " + (e && e.stack));
  }
  window.__record("errors", window.__errs);
  const tag = document.createElement("script");
  tag.type = "text/plain";
  tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify(window.__log);
  document.body.appendChild(tag);
};
"""


def _playall_log(renderer: str) -> dict:
    from core import content_types
    from tests.harness.display_page import _drive
    from tests.test_an3_animation_panel import TIMING_DRIVER

    driver = ("window.__contentTypes = "
              + json.dumps(content_types.renderer_registry()) + ";\n"
              + TIMING_DRIVER.split("window.__run = function")[0]
              + _DRIVER_PREFIX)
    return _drive(renderer, driver=driver, budget_ms=60000)


@pytest.mark.parametrize("renderer", RENDERERS)
def test_play_all_exact_sequence_scopes_and_independence(renderer):
    from tests.harness.display_page import CHROME

    if CHROME is None:
        pytest.skip("no Chrome installed")
    log = _playall_log(renderer)
    assert log["errors"]["value"] == [], log["errors"]["value"]
    val = lambda label: log[label]["value"]

    start = val("seq-start")
    assert start["events"] == ["blank"]
    assert start["scope"] == "container"
    assert start["sequencer"]["name"] == "playAll"
    assert start["sequencer"]["active"] is True

    blank = val("blank")
    assert blank["state"]["events"] == ["blank"]
    assert blank["state"]["step"] == "blank"
    assert blank["c1"]["hidden"] is True
    assert blank["c2"]["hidden"] is False
    assert "AAAA" in blank["c1"]["text"]

    entry = val("entry")
    assert entry["state"]["events"] == ["blank", "entry"]
    assert entry["c1"]["hidden"] is False
    assert entry["c2"]["hidden"] is False
    assert "AAAA" in entry["c1"]["text"]
    assert "Ref stays" in entry["c2"]["text"]
    c1calls = entry["c1Calls"]
    entry_calls = [c for c in c1calls if not c["infinite"]]
    sustain_calls = [c for c in c1calls if c["infinite"]]
    assert entry_calls and sustain_calls, c1calls
    # Entry and Sustain start in the same moment on the focused container.
    assert entry_calls[0]["at"] == sustain_calls[0]["at"], c1calls
    assert entry["c2Calls"] == []

    wait = val("wait")
    assert wait["state"]["events"] == ["blank", "entry", "wait"]
    assert wait["state"]["step"] == "wait"
    assert "AAAA" in wait["c1"]["text"]
    assert wait["c1"]["anims"] >= 1
    assert wait["c2"]["hidden"] is False
    assert "Ref stays" in wait["c2"]["text"]
    assert wait["c2"]["anims"] == 0

    b = val("b-shown")
    c = val("c-shown")
    d = val("d-shown")
    assert "BB" in b["c1"]["text"] and "AAAA" not in b["c1"]["text"]
    assert "CCCCCC" in c["c1"]["text"]
    assert "DDDDDDDDDD" in d["c1"]["text"]
    for snap in (b, c, d):
        assert snap["c2"]["hidden"] is False
        assert "Ref stays" in snap["c2"]["text"]
        assert snap["c2"]["anims"] == 0
    assert len("BB") < len("CCCCCC") < len("DDDDDDDDDD")

    exit_snap = val("exit")
    assert exit_snap["state"]["step"] == "exit"
    assert exit_snap["c2"]["hidden"] is False
    assert "Ref stays" in exit_snap["c2"]["text"]
    assert exit_snap["c2"]["anims"] == 0

    done = val("done")
    events = done["state"]["events"]
    assert events == ["blank", "entry", "wait", "transition-b",
                      "transition-c", "transition-d", "exit", "restore"]
    assert done["state"]["active"] is False
    assert done["state"]["step"] is None
    assert "AAAA" in done["c1"]["text"]
    assert done["c1"]["hidden"] is False
    assert done["c2"]["hidden"] is False
    assert "Ref stays" in done["c2"]["text"]
    assert done["c1"]["anims"] == 0
    assert done["c2"]["anims"] == 0
    assert done["hiddenPage"] != "hidden"
    assert done["c2CallsAll"] == 0
    assert done["playSeq"]["name"] == "playAll"
    assert done["playSeq"]["active"] is False
    # Own instance: Display sequencer token and run never changed.
    assert done["seqAfter"] == done["seqBefore"], (done["seqBefore"],
                                                   done["seqAfter"])

    timeline = {row["step"]: row["at_ms"] for row in done["state"]["timeline"]}
    assert abs(timeline["blank"]) <= 32
    assert 960 <= timeline["entry"] <= 1060, timeline
    assert abs((timeline["wait"] - timeline["entry"]) - 80) <= 64, timeline
    assert 1960 <= timeline["transition-b"] - timeline["wait"] <= 2080, \
        timeline
    for later, earlier in (("transition-c", "transition-b"),
                           ("transition-d", "transition-c")):
        gap = timeline[later] - timeline[earlier]
        assert 2140 <= gap <= 2300, timeline
    exit_gap = timeline["exit"] - timeline["transition-d"]
    assert 2140 <= exit_gap <= 2300, timeline
    restore_gap = timeline["restore"] - timeline["exit"]
    assert 2000 <= restore_gap <= 2180, timeline

    # Overlap order: outgoing and incoming both run inside the out leg.
    overlap = val("overlap")
    calls48 = overlap["calls48"]
    out_calls = [x for x in calls48
                 if x["parent"] == "rc-cont-c1" and x["duration"] == 100
                 and x["opacity0"] != "0"]
    in_calls = [x for x in calls48
                if x["parent"] == "rc-cont-c1" and x["duration"] == 120
                and x["opacity0"] == "0"]
    assert out_calls and in_calls, calls48
    assert 0 < in_calls[0]["at"] - out_calls[0]["at"] < 100, calls48
    assert all(x["parent"] == "rc-cont-c1"
               for x in out_calls + in_calls), calls48
    assert "OVAA" in overlap["mid"]["clone"]
    assert overlap["mid"]["c2"]["hidden"] is False
    assert "OVBB" in overlap["afterB"]["c1"]["text"]
    assert overlap["afterB"]["clone"] == ""
    assert overlap["afterB"]["c2"]["hidden"] is False
    assert overlap["duringWait"]["c1"]["hidden"] is False
    assert overlap["duringWait"]["c2"]["hidden"] is False
    ov_tl = {row["step"]: row["at_ms"]
             for row in overlap["stateB"]["timeline"]}
    ov_tl_c = {row["step"]: row["at_ms"]
               for row in overlap["stateC"]["timeline"]}
    ov_gap = ov_tl_c["transition-c"] - ov_tl["transition-b"]
    assert 2040 <= ov_gap <= 2210, (ov_tl, ov_tl_c)
    assert overlap["done"]["active"] is False

    # All None: no animation starts; all waits stay.
    none = val("none")
    assert none["calls"] == 0
    assert none["state"]["events"] == events
    assert none["state"]["active"] is False
    none_tl = {row["step"]: row["at_ms"]
               for row in none["state"]["timeline"]}
    assert 1960 <= none_tl["transition-b"] - none_tl["wait"] <= 2080
    for later, earlier in (("transition-c", "transition-b"),
                           ("transition-d", "transition-c"),
                           ("exit", "transition-d")):
        assert 1960 <= none_tl[later] - none_tl[earlier] <= 2080, none_tl
    assert 1960 <= none_tl["restore"] - none_tl["exit"] <= 2080, none_tl
    assert "NONE A" in none["c1"]["text"]
    assert "Ref N" in none["c2"]["text"]

    # Slide scope: every container changes content; the stage animates.
    slide = val("slide")
    assert slide["blank"]["state"]["scope"] == "slide"
    assert slide["blank"]["pageHidden"] == "hidden"
    assert slide["blank"]["state"]["sequencer"]["name"] == "playAll"
    entry_calls = slide["entry"]["calls"]
    assert any(not c["infinite"] for c in entry_calls), entry_calls
    assert any(c["infinite"] for c in entry_calls), entry_calls
    assert all(c["parent"] == "" for c in entry_calls), entry_calls
    for snap in (slide["b"], slide["c"], slide["d"]):
        assert snap["c1"]["hidden"] is False
        assert snap["c2"]["hidden"] is False
        assert "SLIDE" in snap["c1"]["text"]
        assert "Slide Ref" in snap["c2"]["text"]
    assert "SLIDE BB" in slide["b"]["c1"]["text"]
    assert "SLIDE CCC" in slide["c"]["c1"]["text"]
    assert "SLIDE DDDD" in slide["d"]["c1"]["text"]
    assert "Slide Ref BB" in slide["b"]["c2"]["text"]
    assert "Slide Ref DDDD" in slide["d"]["c2"]["text"]
    assert slide["done"]["active"] is False
    assert "SLIDE A" in slide["c1"]["text"]
    assert "Slide Ref A" in slide["c2"]["text"]
    assert slide["done"]["pageHidden"] != "hidden"

    # Play all again stops/restores, then starts fresh; stop restores.
    sr = val("stop-restart")
    assert sr["afterRestart"]["midActive"] is True
    assert sr["afterRestart"]["restartedEvents"] == ["blank"]
    assert sr["afterRestart"]["restartedStep"] == "blank"
    assert sr["stopped"]["active"] is False
    assert "AAAA" in sr["c1"]["text"]
    assert sr["c1"]["hidden"] is False
    assert "Ref stays" in sr["c2"]["text"]
    assert sr["c1"]["anims"] == 0
    assert sr["pageHidden"] != "hidden"
    assert sr["playSeq"]["active"] is False
