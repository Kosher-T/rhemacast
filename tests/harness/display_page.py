"""The shared headless-Chrome display-page harness.

Builds the real display page (display.html + themes.css + one renderer copy)
with a driver script appended, runs it in headless Chrome, and returns the
JSON log the driver publishes. Moved here from the deleted animation runtime
test file so the surviving tests and tools keep one harness.

``RENDERERS`` are the two renderer copies; ``CHROME`` is None when no browser
is installed (callers skip).
"""

from __future__ import annotations

import copy
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHROME = (shutil.which("google-chrome-stable")
          or shutil.which("google-chrome")
          or shutil.which("chromium")
          or shutil.which("chromium-browser"))

RENDERERS = ["display/display.js", "ui/widgets/display_view.py"]

THEME = {
    "schema_version": 2,
    "name": "animation_runtime",
    "kind": "scripture",
    "canvas": {"width": 1920, "height": 1080, "fit": "contain",
               "background": "transparent"},
    "containers": [{
        "id": "main", "visible": True, "layer": 1,
        "width": "100%", "height": "100%",
        "position": {"anchor": "center"},
        # Resolved themes fill this default; the renderer writes it inline.
        "opacity": 1,
        "blocks": {
            "body": {"visible": True, "valign": "center", "gap": 12,
                     "padding": 0},
            "text": {"visible": True, "size": 64, "color": "#ffffff",
                     "line_height": 1.2, "text_align": "center",
                     "animation": {"entry": "fade_up",
                                   "transition": {"out": "fade_down",
                                                  "in": "typewriter"},
                                   "out": "fade_out"}},
            "reference": {"visible": True, "size": 28, "color": "#dddddd"},
        },
    }],
    "animations": {
        "fade_up": {
            "type": "fade_up", "duration_ms": 300, "easing": "linear",
            "keyframes": [{"at": 0, "opacity": 0, "translate_y": 20},
                          {"at": 100, "opacity": "base", "translate_y": 0}],
        },
        "fade_down": {
            "type": "fade_down", "duration_ms": 300, "easing": "linear",
            "keyframes": [{"at": 0, "opacity": "base", "translate_y": 0},
                          {"at": 100, "opacity": 0, "translate_y": 20}],
        },
        "fade_out": {
            "type": "fade_out", "duration_ms": 300, "easing": "linear",
            "keyframes": [{"at": 0, "opacity": "base"},
                          {"at": 100, "opacity": 0}],
        },
        "typewriter": {
            "type": "typewriter", "duration_ms": 400, "delay_ms": 0,
            "easing": "linear", "reveal": "char",
            "cursor": {"char": "|", "color": "currentColor",
                       "blink_ms": 0, "hide_after_ms": 50},
        },
    },
}

DRIVER = r"""
window.__log = [];
window.__renders = [];
window.__errs = [];
window.addEventListener("error", function (e) {
  window.__errs.push(String(e.message) + " @" + e.lineno + ":" + e.colno);
});


// Test instrumentation only: records each committed render so coalescing can
// prove that a superseded payload never reached the DOM.
const _origRender = _renderDisplay;
window._renderDisplay = function (data, silent, changed, phase) {
  window.__renders.push(data.text == null ? "" : String(data.text));
  return _origRender(data, silent, changed, phase);
};

window.__snap = function (label) {
  const vt = document.getElementById("verse-text");
  const ct = document.getElementById("container");
  const cs = ct ? getComputedStyle(ct) : null;
  const anims = vt && vt.getAnimations ? vt.getAnimations() : [];
  // The typewriter cursor is decoration, not content: drop it before
  // comparing text, or the insertion point splits the asserted word.
  let text = "";
  if (vt) {
    const copy = vt.cloneNode(true);
    copy.querySelectorAll(".rc-tw-cursor").forEach(e => e.remove());
    text = copy.textContent;
  }
  const dyn = Array.prototype.map.call(
    document.querySelectorAll(".rc-dynamic-container"),
    el => ({id: el.id, hidden: el.classList.contains("hidden"),
            opacity: getComputedStyle(el).opacity,
            visibility: getComputedStyle(el).visibility}));
  window.__log.push({
    label: label, t: +performance.now().toFixed(0),
    text: text,
    tw: document.querySelectorAll("[data-rc-tw]").length,
    anims: anims.length,
    running: anims.filter(a => a.playState === "running").length,
    opacity: vt ? getComputedStyle(vt).opacity : "",
    hidden: !!(ct && ct.classList.contains("hidden")),
    containerOpacity: cs ? cs.opacity : "",
    containerVisibility: cs ? cs.visibility : "",
    dyn: dyn,
  });
};
window.__payload = function (p) {
  handlePayload({action: "display", kind: "scripture", theme_data: window.__theme, ...p});
};
window.__wait = function (ms) { return new Promise(r => setTimeout(r, ms)); };

window.__run = async function () {
  window.__payload({text: "Jesus wept.", reference: "John 11:35"});
  window.__snap("entry-start");
  await window.__wait(500);
  window.__snap("entry-done");

  window.__payload({text: "Jesus wept.", reference: "John 11:35"});
  window.__snap("same-content");

  window.__payload({text: "Alpha beta gamma.", reference: "Gen 1:1"});
  window.__snap("trans-out-start");
  await window.__wait(150);
  window.__snap("trans-out-mid");
  await window.__wait(350);
  window.__snap("trans-swapped");
  await window.__wait(2000);
  window.__snap("trans-done");

  handlePayload({action: "clear"});
  window.__snap("clear-start");
  await window.__wait(150);
  window.__snap("clear-mid");
  await window.__wait(400);
  window.__snap("clear-done");

  window.__payload({text: "First rapid.", reference: "A 1:1"});
  await window.__wait(1000);
  window.__snap("rapid-a-done");
  window.__payload({text: "Second rapid.", reference: "B 2:2"});
  await window.__wait(100);
  window.__payload({text: "Third rapid.", reference: "C 3:3"});
  window.__snap("rapid-c-start");
  await window.__wait(1500);
  window.__snap("rapid-c-done");

  window.__log.push({label: "renders", texts: window.__renders});
  window.__log.push({label: "errors", errs: window.__errs});
  const tag = document.createElement("script");
  tag.type = "text/plain";
  tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify(window.__log);
  document.body.appendChild(tag);
};
"""


def _script_text(rel_path: str) -> str:
    src = (ROOT / rel_path).read_text()
    if rel_path.endswith(".py"):
        html = src.split('_DISPLAY_HTML = r"""', 1)[1].split('"""', 1)[0]
        src = "\n".join(re.findall(r"<script>(.*?)</script>", html, re.S))
    return src


def _build_page(script_path: str, *, outline: bool = False,
                theme: dict | None = None, driver: str = DRIVER) -> str:
    theme = copy.deepcopy(theme if theme is not None else THEME)
    if outline:
        theme["containers"][0]["blocks"]["text"]["text_outline"] = "2px #000000"
    html = (ROOT / "display/display.html").read_text()
    css = (ROOT / "display/themes.css").read_text()
    css = css.replace("url('./fonts/",
                      "url('file://" + str(ROOT / "display/fonts") + "/")
    html = html.replace('<link rel="stylesheet" href="themes.css">',
                        f"<style>{css}</style>")
    # The temp page cannot resolve relative script srcs; inline the generated
    # defaults so RC_ANIM_DEFAULTS matches the shipped OBS page.
    defaults = (ROOT / "display/animation_defaults.js").read_text()
    html = html.replace('<script src="animation_defaults.js"></script>',
                        f"<script>{defaults}</script>")
    html = html.replace('<script src="display.js"></script>',
                        f"<script>{_script_text(script_path)}</script>")
    html = html.replace(
        "</head>",
        "<script>window.WebSocket = function () {this.close = function () {};"
        "this.send = function () {}; this.readyState = 3;}</script></head>", 1)
    boot = ("<script>window.__theme = " + json.dumps(theme) + ";\n" + driver
            + "__run();</script>")
    return html.replace("</body>", boot + "</body>", 1)

def _drive(script_path: str, *, reduced: bool = False,
           outline: bool = False, theme: dict | None = None,
           driver: str = DRIVER, budget_ms: int = 15000,
           debug: bool = False) -> dict:
    from tests.harness.webengine import run_chrome

    page_html = _build_page(script_path, outline=outline, theme=theme,
                            driver=driver)
    extra = ("--force-prefers-reduced-motion",) if reduced else ()
    out = run_chrome(page_html, window_size=(1920, 1080),
                     budget_ms=budget_ms, timeout=120, query="debug=1" if debug else "",
                     extra_args=("--force-device-scale-factor=1", *extra))
    found = re.findall(
        r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>', out, re.S)
    assert found, f"renderer produced no log: {out[:1000]}"
    log = json.loads(found[-1])
    return {entry["label"]: entry for entry in log if "label" in entry}

def _motion_theme(mode: str, offset: int | None = None) -> dict:
    theme = copy.deepcopy(THEME)
    theme["name"] = "animation_runtime_" + mode
    theme["motion"] = {"in_out": mode, "transition": mode,
                       "sustain_when_cloaked": "pause",
                       "deck_steps": "out_in"}
    if offset is not None:
        theme["motion"]["overlap_in_offset_ms"] = offset
    return theme
