"""Runtime proof that a displayed slide is still unless the theme moves it.

Drives the real renderer in headless Chrome (tests/harness/display_page.py)
and inspects the live DOM: no entry
in ``document.getAnimations()``, no computed ``animation-name`` or non-zero
``transition-duration`` anywhere (shadow roots and SVG included, pseudo
elements included), no renderer-scheduled rAF or timer, and a DOM signature
that stops changing after the first painted frame of a slide change.

The pixel-level frame diff lives in tests/test_a0_no_motion_pixels.py; this
file proves the mechanism, that file proves what the audience sees.
"""
from __future__ import annotations

import copy
import shutil

import pytest

from tests.harness.display_page import RENDERERS, _drive

CHROME = (shutil.which("google-chrome-stable")
          or shutil.which("google-chrome")
          or shutil.which("chromium")
          or shutil.which("chromium-browser"))

NO_KEYS_THEME = {
    "schema_version": 2,
    "name": "no_animation_keys",
    "kind": "scripture",
    "canvas": {"width": 1920, "height": 1080, "fit": "contain",
               "background": "transparent"},
    # `type` is what the renderer reads; a container without one paints only
    # its box.
    "containers": [{
        "id": "verse", "type": "verse", "visible": True, "layer": 1,
        "width": "100%", "height": "100%",
        "position": {"anchor": "center"},
        "opacity": 1,
        "blocks": {
            "body": {"visible": True, "valign": "center", "gap": 12,
                     "padding": 0},
            "text": {"visible": True, "size": 64, "color": "#ffffff",
                     "line_height": 1.2, "text_align": "center"},
        },
    }],
}

MOVING_THEME = copy.deepcopy(NO_KEYS_THEME)
MOVING_THEME["containers"][0]["blocks"]["text"]["animation"] = {
    "entry": "fade_in"}
MOVING_THEME["animations"] = {
    "fade_in": {"type": "fade_in", "duration_ms": 500, "easing": "linear",
                "keyframes": [{"at": 0, "opacity": 0},
                              {"at": 100, "opacity": "base"}]},
}

INSTRUMENT = r"""
window.__log = [];
window.__errs = [];
window.addEventListener("error", function (e) {
  window.__errs.push(String(e.message) + " @" + e.lineno + ":" + e.colno);
});

// Instrument the motion entry points before any payload of this driver.
window.__raf = [];
const __raf = window.requestAnimationFrame.bind(window);
window.requestAnimationFrame = function (cb) {
  const stack = String((new Error()).stack || "").split("\n")
    .slice(1, 3).join(" | ");
  window.__raf.push({at: +performance.now().toFixed(1), stack: stack});
  return __raf(cb);
};
window.__timers = [];
const __st = window.setTimeout.bind(window);
window.setTimeout = function (cb, ms) {
  const stack = String((new Error()).stack || "").split("\n")
    .slice(1, 3).join(" | ");
  window.__timers.push({at: +performance.now().toFixed(1), ms: ms,
                        stack: stack});
  return __st(cb, ms);
};
// Harness waits use the native timer, so they never appear in __timers.
window.__wait = function (ms) { return new Promise(r => __st(r, ms)); };

window.__mutations = 0;
new MutationObserver(function (records) {
  window.__mutations += records.length;
}).observe(document.documentElement, {subtree: true, attributes: true,
                                      childList: true, characterData: true});

function _allElements(root, out) {
  out = out || [];
  if (!root || !root.querySelectorAll) return out;
  root.querySelectorAll("*").forEach(function (el) {
    out.push(el);
    if (el.shadowRoot) _allElements(el.shadowRoot, out);
  });
  return out;
}

function _scanStyles() {
  const els = [document.documentElement, document.body].concat(_allElements(document));
  const bad = [];
  els.forEach(function (el) {
    ["", "::before", "::after"].forEach(function (pseudo) {
      let cs = null;
      try { cs = getComputedStyle(el, pseudo); } catch (e) { return; }
      if (!cs) return;
      const anim = cs.animationName;
      const dur = cs.animationDuration;
      if (anim && anim !== "none" && parseFloat(dur) > 0) {
        bad.push({where: el.tagName + "#" + el.id, pseudo: pseudo,
                  kind: "animation", name: anim, duration: dur});
      }
      const trans = cs.transitionDuration;
      const prop = cs.transitionProperty;
      if (prop && prop !== "none" && trans
          && trans.split(",").some(function (v) { return parseFloat(v) > 0; })) {
        bad.push({where: el.tagName + "#" + el.id, pseudo: pseudo,
                  kind: "transition", property: prop, duration: trans});
      }
    });
  });
  return {bad: bad, animations: document.getAnimations().length,
          elements: els.length};
}

function _hash(text) {
  let h = 2166136261;
  for (let i = 0; i < text.length; i++) {
    h ^= text.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return (h >>> 0).toString(16);
}

window.__samples = [];
window.__sample = function (label) {
  const els = [document.documentElement, document.body].concat(_allElements(document));
  const sig = [];
  els.forEach(function (el, i) {
    const cs = getComputedStyle(el);
    sig.push([i, el.tagName, cs.opacity, cs.transform, cs.visibility,
              cs.display, cs.fontSize, cs.color, cs.width, cs.height,
              cs.animationName, cs.transitionDuration,
              (el.textContent || "").length].join("~"));
  });
  window.__samples.push({
    label: label,
    t: +performance.now().toFixed(0),
    animations: document.getAnimations().length,
    mutations: window.__mutations,
    hash: _hash(sig.join("|")),
    text: ((document.getElementById("stage") || {}).textContent || "")
        .replace(/\s+/g, " ").trim(),
  });
};

window.__payload = function (p) {
  handlePayload({action: "display", kind: "scripture",
                 content_types: window.__contentTypes,
                 theme_data: window.__theme, ...p});
};

window.__publish = function () {
  window.__log.push({label: "scan", scan: window.__scan});
  window.__log.push({label: "samples", samples: window.__samples});
  window.__log.push({label: "raf", raf: window.__raf});
  window.__log.push({label: "timers", timers: window.__timers});
  window.__log.push({label: "errors", errs: window.__errs});
  const tag = document.createElement("script");
  tag.type = "text/plain";
  tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify(window.__log);
  document.body.appendChild(tag);
};
"""

STILL_DRIVER = INSTRUMENT + r"""
window.__scan = _scanStyles();
window.__run = async function () {
  window.__payload({text: "Jesus wept.", reference: "John 11:35",
                    translation: "KJV"});
  await window.__wait(300);
  window.__samples = [];
  window.__raf.length = 0;
  window.__timers.length = 0;
  // The slide change: the render is rAF-coalesced, so poll until the
  // new slide is actually painted before sampling frame 0.
  window.__payload({text: "The Lord is my shepherd.", reference: "Psalm 23:1",
                    translation: "KJV"});
  for (let i = 0; i < 120; i++) {
    const stageText = ((document.getElementById("stage") || {}).textContent || "");
    if (stageText.includes("The Lord is my shepherd")) break;
    await window.__wait(16);
  }
  window.__sample("change-0");
  for (let i = 1; i <= 20; i++) {
    await window.__wait(16);
    window.__sample("change-" + i);
  }
  // A re-broadcast of the same content must change nothing at all.
  window.__payload({text: "The Lord is my shepherd.", reference: "Psalm 23:1",
                    translation: "KJV"});
  await window.__wait(100);
  window.__sample("same-content");
  window.__publish();
};
"""

MOVING_DRIVER = INSTRUMENT + r"""
window.__scan = _scanStyles();
window.__run = async function () {
  // One real animation: the entry fade, 500 ms. The same checks must detect it.
  window.__payload({text: "Jesus wept.", reference: "John 11:35",
                    translation: "KJV"});
  for (let i = 0; i < 120; i++) {
    const el = document.querySelector(".verse-text");
    if (el && el.getAnimations().length >= 1) break;
    await window.__wait(16);
  }
  window.__sample("entry-0");
  for (let i = 1; i <= 20; i++) {
    await window.__wait(16);
    window.__sample("entry-" + i);
  }
  window.__publish();
};
"""


def _content_types_prefix() -> str:
    import json

    from core import content_types

    return ("window.__contentTypes = "
            + json.dumps(content_types.renderer_registry()) + ";\n")


def _drive_still(renderer, theme):
    return _drive(renderer, theme=theme,
                  driver=_content_types_prefix() + STILL_DRIVER,
                  budget_ms=12000)


@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium available")
@pytest.mark.parametrize("renderer", RENDERERS)
@pytest.mark.parametrize("theme_name", ["no_animation_keys", "all_slots_none"])
def test_a_slide_change_is_still_without_theme_animations(renderer, theme_name):
    theme = (NO_KEYS_THEME if theme_name == "no_animation_keys"
             else copy.deepcopy(NO_KEYS_THEME))
    if theme_name == "all_slots_none":
        theme["containers"][0]["animation"] = {
            "entry": None, "sustain": "", "out": "none",
            "transition": {"in": {}, "out": "does_not_exist"},
        }
        theme["containers"][0]["blocks"]["text"]["animation"] = {
            "entry": "none", "sustain": None,
            "transition": {"in": "does_not_exist", "out": ""},
        }
        theme["animations"] = {}
    log = _drive_still(renderer, theme)
    scan = log["scan"]["scan"]
    assert scan["bad"] == [], scan["bad"]
    assert scan["animations"] == 0, scan
    assert scan["elements"] > 5
    samples = log["samples"]["samples"]
    assert len(samples) == 22
    assert all(s["animations"] == 0 for s in samples), samples
    assert "The Lord is my shepherd" in samples[0]["text"], samples[0]
    # A change is a single-frame jump: after the first sample, nothing moves.
    assert len({s["hash"] for s in samples[1:]}) == 1, [
        s["hash"] for s in samples[1:]]
    # No DOM write at all between the first frame and the last frame of the
    # window (the re-broadcast below may rebuild the same DOM, so it is not
    # part of this span).
    assert samples[20]["mutations"] == samples[1]["mutations"], samples[20]
    # The re-broadcast of the same content is a no-op.
    assert samples[-1]["hash"] == samples[-2]["hash"]
    # The one allowed rAF is the one-shot border-shadow layout sync
    # (docs/A0_animation_audit.md #7): no interpolation, no motion.
    motion_raf = [r for r in log["raf"]["raf"]
                  if "_scheduleBorderShadowSync" not in r["stack"]]
    assert motion_raf == [], motion_raf
    assert log["timers"]["timers"] == [], log["timers"]["timers"]
    assert log["errors"]["errs"] == []


@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium available")
@pytest.mark.parametrize("renderer", RENDERERS)
def test_the_same_checks_detect_one_real_entry_fade(renderer):
    """Sanity: a fade must show up as animations and a changing signature."""
    log = _drive(renderer, theme=MOVING_THEME,
                 driver=_content_types_prefix() + MOVING_DRIVER,
                 budget_ms=8000)
    samples = log["samples"]["samples"]
    assert samples[0]["animations"] >= 1, samples[0]
    assert any(s["animations"] >= 1 for s in samples[:10]), samples
    assert len({s["hash"] for s in samples[:20]}) > 1, "fade not seen"
    assert log["errors"]["errs"] == []


# ─── AN13: the same no-motion proof under slide animation scope ────────────

SLIDE_NONE_THEME = copy.deepcopy(NO_KEYS_THEME)
SLIDE_NONE_THEME["schema_version"] = 3
SLIDE_NONE_THEME["animation_scope"] = "slide"
SLIDE_NONE_THEME["slide_animation"] = {
    "entry": None, "sustain": None, "out": None,
    "transition": {"in": None, "out": None},
}


@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium available")
@pytest.mark.parametrize("renderer", RENDERERS)
def test_a_slide_scope_theme_with_all_slide_slots_none_is_still(renderer):
    log = _drive_still(renderer, SLIDE_NONE_THEME)
    scan = log["scan"]["scan"]
    assert scan["bad"] == [], scan["bad"]
    assert scan["animations"] == 0, scan
    samples = log["samples"]["samples"]
    assert len(samples) == 22
    assert all(s["animations"] == 0 for s in samples), samples
    assert "The Lord is my shepherd" in samples[0]["text"], samples[0]
    assert len({s["hash"] for s in samples[1:]}) == 1, [
        s["hash"] for s in samples[1:]]
    assert samples[20]["mutations"] == samples[1]["mutations"], samples[20]
    assert samples[-1]["hash"] == samples[-2]["hash"]
    motion_raf = [r for r in log["raf"]["raf"]
                  if "_scheduleBorderShadowSync" not in r["stack"]]
    assert motion_raf == [], motion_raf
    assert log["timers"]["timers"] == [], log["timers"]["timers"]
    assert log["errors"]["errs"] == []
