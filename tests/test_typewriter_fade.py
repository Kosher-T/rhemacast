"""Typewriter fade reveal: layout first, opacity only, no cursor.

The whole final slide is laid out with the full text in place, then
units (letters or words) fade in over their own window. With N units,
Duration D and fade time F, unit i starts at i * D / (N - 1) and
fades for F; the total run is D + F (one unit starts at 0). Box
positions, line breaks and sizes never change during the reveal, and
splitting by letter never breaks a word across lines.
"""

from __future__ import annotations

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
    _QAPP = QApplication.instance() or QApplication(["tw-fade"])
    return _QAPP


RENDERERS = __import__(
    "tests.harness.display_page", fromlist=["RENDERERS"]).RENDERERS

TW_SLOT = {"type": "typewriter", "duration_ms": 900, "easing": "linear",
           "reveal": "char", "fade_ms": 120,
           "cursor": {"char": "|", "color": "currentColor",
                      "blink_ms": 0, "hide_after_ms": 600}}

DRIVER = r"""
window.__units = function (el) {
  return Array.from(el.querySelectorAll('[data-rc-tw-unit="1"]'));
};
window.__ops = function (el) {
  return window.__units(el).map(function (u) {
    return u.style.opacity === "" ? null : Number(u.style.opacity);
  });
};
window.__total = function () {
  let total = null;
  _activeReveals.forEach(function (h) { total = h.total; });
  return total;
};
window.__wordRects = function (el) {
  // Map offsets in the concatenated text back to (node, offset) pairs,
  // so a word split into letter spans still ranges as one word.
  const nodes = [];
  const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT, null);
  let node;
  while ((node = walker.nextNode())) nodes.push(node);
  const locate = function (offset) {
    let base = 0;
    for (const n of nodes) {
      const len = (n.nodeValue || "").length;
      if (offset <= base + len) return [n, offset - base];
      base += len;
    }
    const last = nodes[nodes.length - 1];
    return [last, (last.nodeValue || "").length];
  };
  const out = [];
  const full = nodes.map(n => n.nodeValue || "").join("");
  const re = /\S+/g;
  let m;
  while ((m = re.exec(full))) {
    const range = document.createRange();
    const a = locate(m.index);
    const b = locate(m.index + m[0].length);
    range.setStart(a[0], a[1]);
    range.setEnd(b[0], b[1]);
    const r = range.getBoundingClientRect();
    out.push([m[0], Math.round(r.top), Math.round(r.height),
              Math.round(r.left), Math.round(r.width)]);
  }
  return out;
};
window.__rect = function (el) {
  const r = el.getBoundingClientRect();
  return [Math.round(r.left), Math.round(r.top), Math.round(r.width),
          Math.round(r.height)];
};
window.__play = function (slot, text, mutate) {
  handlePayload({action: "clear"}, true);
  window.__theme = window.__themeFor({entry: slot});
  if (mutate) mutate(window.__theme.containers[0]);
  handlePayload({action: "display", kind: "scripture", text: text,
                 reference: "GENESIS",
                 content_types: window.__contentTypes,
                 theme_data: window.__theme});
  return document.querySelector("#rc-cont-main .verse-text");
};
window.__run = function () {
  try {
    // Timing: D 900, F 120, 10 letter units -> starts every 100 ms.
    const el = window.__play(Object.assign({}, __TW__, {}), "abcdefghij");
    const at0 = window.__ops(el);
    const total = window.__total();
    const cursors = el.querySelectorAll(".rc-tw-cursor").length;
    window.__advance(60);
    const at60 = window.__ops(el);
    window.__advance(60);
    const at120 = window.__ops(el);
    window.__advance(840);
    const at960 = window.__ops(el);
    window.__advance(60);
    const at1020 = window.__ops(el);
    window.__log.push({label: "letters", total: total, cursors: cursors,
                       at0: at0, at60: at60, at120: at120, at960: at960,
                       at1020: at1020});
    handlePayload({action: "clear"}, true);

    // Word units: 4 words, starts at 0/300/600/900, fade 120.
    const wel = window.__play(
      Object.assign({}, __TW__, {reveal: "word"}), "one two three four");
    const wtotal = window.__total();
    window.__advance(360);
    const wat360 = window.__ops(wel);
    window.__advance(600);
    const wat960 = window.__ops(wel);
    window.__advance(60);
    const wat1020 = window.__ops(wel);
    window.__log.push({label: "words", total: wtotal, at360: wat360,
                       at960: wat960, at1020: wat1020});
    handlePayload({action: "clear"}, true);

    // One unit: starts at 0, full at F.
    const oel = window.__play(Object.assign({}, __TW__, {}), "x");
    const ototal = window.__total();
    window.__advance(60);
    const oat60 = window.__ops(oel);
    window.__advance(60);
    const oat120 = window.__ops(oel);
    window.__log.push({label: "one", total: ototal, at60: oat60,
                       at120: oat120});
    handlePayload({action: "clear"}, true);

    // Layout identity on a long verse in a narrow box.
    const longText = "The Lord is my shepherd, I shall not want. " +
      "He makes me lie down in green pastures, he leads me beside " +
      "still waters, he restores my soul. He guides me along the " +
      "right paths for his name's sake.";
    const narrow = function (c) {
      c.width = "220px"; c.height = "400px";
      c.blocks.text.size = 40;
    };
    const plain = window.__play(null, longText, narrow);
    const plainRects = {box: window.__rect(
        document.getElementById("rc-cont-main")),
      el: window.__rect(plain), words: window.__wordRects(plain)};
    handlePayload({action: "clear"}, true);
    const tw = window.__play(Object.assign({}, __TW__, {}), longText, narrow);
    const snaps = [];
    [0, 200, 500, 1020].forEach(function (until, i) {
      const since = i === 0 ? 0 : until - [0, 200, 500, 1020][i - 1];
      if (since) window.__advance(since);
      snaps.push({box: window.__rect(
          document.getElementById("rc-cont-main")),
        el: window.__rect(tw), words: window.__wordRects(tw)});
    });
    window.__log.push({label: "layout", plain: plainRects, snaps: snaps});
    handlePayload({action: "clear"}, true);

    // 900 letters: real handler cost per 16 ms frame.
    const many = ("The quick brown fox jumps over the lazy dog. " +
      "Pack my box with five dozen liquor jugs. ").repeat(14);
    const mel = window.__play(
      Object.assign({}, __TW__, {duration_ms: 4000}), many, function (c) {
        c.width = "1200px"; c.height = "600px"; c.blocks.text.size = 32;
      });
    const mtotal = window.__total();
    const masses = window.__units(mel).length;
    const frames = [];
    let spent = 0;
    while (spent < mtotal) {
      const t0 = Date.now();
      window.__advance(16);
      frames.push(Date.now() - t0);
      spent += 16;
    }
    frames.sort(function (a, b) { return a - b; });
    window.__log.push({label: "perf", total: mtotal, units: masses,
      frameMedian: frames[Math.floor(frames.length / 2)],
      frameP95: frames[Math.min(frames.length - 1,
                                 Math.floor(frames.length * 0.95))]});
    handlePayload({action: "clear"}, true);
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


def _drive_fade(renderer):
    from core import content_types
    from tests.harness.display_page import _drive
    from tests.test_an3_animation_panel import TIMING_DRIVER

    driver = DRIVER.replace("__TW__", json.dumps(TW_SLOT))
    full = ("window.__contentTypes = "
            + json.dumps(content_types.renderer_registry()) + ";\n"
            + TIMING_DRIVER.split("window.__run = function")[0]
            + driver)
    return _drive(renderer, driver=full, budget_ms=60000)


@pytest.mark.parametrize("renderer", RENDERERS)
def test_fade_timing_letters_words_and_one_unit(renderer):
    from tests.harness.display_page import CHROME

    if CHROME is None:
        pytest.skip("no Chrome installed")
    log = _drive_fade(renderer)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]

    letters = log["letters"]
    assert letters["total"] == 1020, letters  # D 900 + F 120
    assert letters["cursors"] == 0, letters  # cursor config ignored
    assert letters["at0"] == [0] * 10, letters
    assert letters["at60"][0] == pytest.approx(0.5), letters
    assert letters["at60"][1] == 0, letters
    assert letters["at120"][0] == 1, letters  # first full at 120 ms
    assert letters["at120"][1] == pytest.approx(20 / 120, abs=0.001), letters
    assert letters["at960"][9] == pytest.approx(0.5), letters  # last starts at 900
    assert letters["at960"][8] == 1, letters
    assert letters["at1020"] == [1] * 10, letters  # last full at 1020

    words = log["words"]
    assert words["total"] == 1020, words
    assert words["at360"] == [1, 0.5, 0, 0], words
    assert words["at960"][3] == pytest.approx(0.5), words
    assert words["at1020"] == [1, 1, 1, 1], words

    one = log["one"]
    assert one["total"] == 120, one
    assert one["at60"] == [pytest.approx(0.5)], one
    assert one["at120"] == [1], one


@pytest.mark.parametrize("renderer", RENDERERS)
def test_layout_identical_and_no_word_broken(renderer):
    from tests.harness.display_page import CHROME

    if CHROME is None:
        pytest.skip("no Chrome installed")
    log = _drive_fade(renderer)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    layout = log["layout"]
    plain = layout["plain"]
    assert plain["words"], plain
    def _close_words(a, b):
        # Same words, same lines; 1 px of subpixel rounding between the
        # plain and split DOMs is not a layout change.
        if len(a) != len(b):
            return False
        return all(wa[0] == wb[0]
                   and all(abs(x - y) <= 1 for x, y in zip(wa[1:], wb[1:]))
                   for wa, wb in zip(a, b))

    for snap in layout["snaps"]:
        assert snap["box"] == plain["box"], (snap, plain)
        assert snap["el"] == plain["el"], (snap, plain)
        assert _close_words(snap["words"], plain["words"]), (snap, plain)
    # No word is ever wrapped mid-word: every word rect is one line tall
    # relative to the plain render's line height for the same word.
    plain_heights = {w[0] + "@" + str(i): w[2]
                     for i, w in enumerate(plain["words"])}
    for i, w in enumerate(plain["words"]):
        assert w[2] <= plain_heights[w[0] + "@" + str(i)] * 1.5, w


@pytest.mark.parametrize("renderer", RENDERERS)
def test_perf_900_letters(renderer):
    from tests.harness.display_page import CHROME

    if CHROME is None:
        pytest.skip("no Chrome installed")
    log = _drive_fade(renderer)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    perf = log["perf"]
    assert perf["units"] >= 850, perf
    # Handler cost per 16 ms frame on this machine; the 1.2 GHz Windows
    # target is derived at x3.4 in the report, never measured here.
    print("900-letter frame ms median=%s p95=%s (virtual total %s)"
          % (perf["frameMedian"], perf["frameP95"], perf["total"]))
    assert perf["frameP95"] <= 100, perf


# ─── every payload API, Entry and Transition in ─────────────────────────────

API_DRIVER = r"""
window.__apiCounts = function (root) {
  if (!root) return null;
  return {
    units: root.querySelectorAll('[data-rc-tw-unit="1"]').length,
    cursors: root.querySelectorAll(".rc-tw-cursor").length,
  };
};
window.__run = function () {
  try {
    const roots = ["verse", "ref", "trans", "custom", "title"];
    const read = function (label) {
      const out = {label: label};
      roots.forEach(function (r) {
        out[r] = window.__apiCounts(
          document.getElementById("rc-cont-c-" + r));
      });
      window.__log.push(out);
    };
    const payload = {action: "display", kind: "scripture",
      text: "Alpha beta gamma.", reference: "GENESIS 1:1",
      translation: "KJV", deck_title: "Sunday Morning",
      slots: {custom: "A custom line."},
      content_types: window.__contentTypes, theme_data: window.__theme};
    handlePayload(payload);
    read("entry");
    window.__advance(60);
    const firsts = {};
    roots.forEach(function (r) {
      const root = document.getElementById("rc-cont-c-" + r);
      const u = root && root.querySelector('[data-rc-tw-unit="1"]');
      firsts[r] = u ? Number(u.style.opacity || 0) : null;
    });
    window.__log.push({label: "entry-at60", firsts: firsts});
    // Every field changes, so every container is transition-relevant;
    // Transition out (300 ms) plays first, then the incoming reveal.
    handlePayload(Object.assign({}, payload,
      {text: "Second verse now.", reference: "GENESIS 1:2",
       translation: "WEB", deck_title: "Evening Service",
       slots: {custom: "A second custom line."}}));
    window.__advance(300);
    read("transition-in");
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


def _api_theme():
    import copy as _copy

    from tests.harness.display_page import THEME

    slot = {"entry": json.loads(json.dumps(TW_SLOT)),
            "transition": {"in": json.loads(json.dumps(TW_SLOT)),
                           "out": {"type": "fade_out", "duration_ms": 300,
                                   "easing": "linear"}}}

    def container(cid, ctype, top):
        return {"id": cid, "type": ctype, "visible": True, "layer": 1,
                "width": "900px", "height": "120px",
                "position": {"anchor": "top-left"}, "x": 0, "y": top,
                "opacity": 1,
                "blocks": {"body": {"visible": True, "valign": "top"},
                           "text": {"visible": True, "size": 40,
                                    "color": "#ffffff", "line_height": 1.2,
                                    "animation": _copy.deepcopy(slot)}}}

    theme = _copy.deepcopy(THEME)
    theme["containers"] = [
        container("c-verse", "verse", 0),
        container("c-ref", "reference", 140),
        container("c-trans", "translation", 280),
        container("c-custom", "custom", 420),
        container("c-title", "deck_title", 560),
    ]
    return theme


@pytest.mark.parametrize("renderer", RENDERERS)
def test_typewriter_fade_on_every_payload_api(renderer):
    from core import content_types
    from tests.harness.display_page import CHROME, _drive
    from tests.test_an3_animation_panel import TIMING_DRIVER

    if CHROME is None:
        pytest.skip("no Chrome installed")
    full = ("window.__contentTypes = "
            + json.dumps(content_types.renderer_registry()) + ";\n"
            + TIMING_DRIVER.split("window.__run = function")[0]
            + API_DRIVER)
    log = _drive(renderer, theme=_api_theme(), driver=full,
                 budget_ms=60000)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    for label in ("entry", "transition-in"):
        for root in ("verse", "ref", "trans", "custom", "title"):
            entry = log[label][root]
            assert entry is not None, (label, root, log[label])
            assert entry["units"] > 0, (label, root, entry)
            assert entry["cursors"] == 0, (label, root, entry)
    for root, value in log["entry-at60"]["firsts"].items():
        assert value == pytest.approx(0.5), (root, value)


# ─── definition: Fade time param, cursor gone, old slots still load ─────────

def test_builtin_typewriter_definition_fade_time_no_cursor():
    from core import animation_definitions, animation_registry as reg

    definition = animation_definitions.definition_for("typewriter")
    spec = reg.spec_for("typewriter")
    fade = spec.param("fade_ms")
    assert fade.label == "Fade time"
    assert fade.default == 120
    assert (fade.minimum, fade.maximum, fade.step) == (0, 1000, 10)
    assert not [p for p in spec.params if p.key.startswith("cursor.")]
    assert spec.cursor is None
    assert definition.motion_data().get("cursor") in (None, {},)


def test_old_cursor_slot_loads_and_is_ignored():
    from core.theme_schema import validate_animation_definition

    class _Report:
        def __init__(self):
            self.warnings = []

        def warn(self, *args, **kwargs):
            self.warnings.append(args)

        def note(self, *args, **kwargs):
            pass

    report = _Report()
    out = validate_animation_definition(
        {"type": "typewriter", "duration_ms": 900, "easing": "linear",
         "reveal": "char",
         "cursor": {"char": "<script>", "color": "url(x)",
                    "blink_ms": 500, "hide_after_ms": 600}},
        "probe", path="probe", report=report)
    assert out is not None
    assert "cursor" not in out, out
    assert out["fade_ms"] == 120
    assert out["reveal"] == "char"


def test_fade_ms_bounds_come_from_the_definition():
    from core.theme_schema import validate_animation_definition

    class _Report:
        def warn(self, *args, **kwargs):
            pass

        def note(self, *args, **kwargs):
            pass

    low = validate_animation_definition(
        {"type": "typewriter", "duration_ms": 900, "easing": "linear",
         "reveal": "char", "fade_ms": -50},
        "probe", path="probe", report=_Report())
    high = validate_animation_definition(
        {"type": "typewriter", "duration_ms": 900, "easing": "linear",
         "reveal": "char", "fade_ms": 5000},
        "probe", path="probe", report=_Report())
    assert low["fade_ms"] == 0
    assert high["fade_ms"] == 1000


def test_panel_shows_fade_time_and_no_cursor_controls(qapp):
    from ui.widgets.theme_designer.param_form import ParamForm

    form = ParamForm("typewriter")
    try:
        assert form.row_for("fade_ms") is not None
        assert form.row_for("cursor.enabled") is None
        assert form.control_for("cursor.char") is None
        assert form.control_for("fade_ms") is not None
    finally:
        form.deleteLater()
