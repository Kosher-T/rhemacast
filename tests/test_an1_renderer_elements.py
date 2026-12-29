"""AN1: what the renderer actually plays per element.

Real display page in headless Chrome (tests/harness/display_page.py), both
renderer copies. Proves that:

- a typewriter stored on the Border element plays nothing and leaves the text
  whole, while the same typewriter on Text reveals it;
- a Body animation plays nothing (the element was removed);
- a fade on Border runs on the border layer, not on the text.

The Designer and the schema agree with this (tests/test_an1_animation_elements.py).
"""
from __future__ import annotations

import copy
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

from tests.harness.display_page import (  # noqa: E402
    CHROME, RENDERERS, _drive,
)

pytestmark = pytest.mark.skipif(CHROME is None, reason="no Chrome installed")


def _theme() -> dict:
    return {
        "schema_version": 2,
        "name": "an1_renderer",
        "kind": "scripture",
        "canvas": {"width": 1920, "height": 1080, "fit": "contain",
                   "background": "transparent"},
        "containers": [{
            "id": "main", "type": "verse", "visible": True, "layer": 1,
            "width": "100%", "height": "100%",
            "position": {"anchor": "center"},
            "opacity": 1,
            "border": "4px solid #ffffff",
            "blocks": {
                "body": {"visible": True, "valign": "center", "gap": 12},
                "text": {"visible": True, "size": 64, "color": "#ffffff",
                         "line_height": 1.2, "text_align": "center"},
            },
        }],
        "animations": {
            "typing": {
                "type": "typewriter", "duration_ms": 400,
                "easing": "linear", "reveal": "char",
                "cursor": {"char": "|", "color": "currentColor",
                           "blink_ms": 0, "hide_after_ms": 50},
            },
            "fade": {
                "type": "fade_in", "duration_ms": 300, "easing": "linear",
                "keyframes": [{"at": 0, "opacity": 0},
                              {"at": 100, "opacity": "base"}],
            },
        },
    }


DRIVER = r"""
window.__log = [];
window.__errs = [];
window.addEventListener("error", function (e) {
  window.__errs.push(String(e.message) + " @" + e.lineno + ":" + e.colno);
});
window.__wait = function (ms) { return new Promise(r => setTimeout(r, ms)); };
function anims(selector) {
  const el = document.querySelector(selector);
  if (!el || !el.getAnimations) return [];
  return el.getAnimations().map(a => a.playState);
}
window.__payload = function (p) {
  handlePayload({action: "display", kind: "scripture",
                 content_types: window.__contentTypes,
                 theme_data: window.__theme, ...p});
};
window.__snap = function (label) {
  const text = document.querySelector("#rc-cont-main .verse-text");
  window.__log.push({
    label: label,
    textAnims: anims("#rc-cont-main .verse-text"),
    borderAnims: anims("#rc-cont-main .rc-border-layer"),
    bodyAnims: anims("#rc-cont-main > .verse-content"),
    allAnims: document.getAnimations().map(a => ({
      state: a.playState,
      target: a.effect && a.effect.target
        ? (a.effect.target.className || a.effect.target.id || "") : ""})),
    twSpans: document.querySelectorAll("[data-rc-tw]").length,
    text: text ? text.textContent : "",
  });
};
window.__run = async function () {
  window.__payload({text: "Jesus wept.", reference: "John 11:35"});
  await window.__wait(60);
  window.__snap("start");
  await window.__wait(500);
  window.__snap("mid");
  await window.__wait(800);
  window.__snap("done");
  window.__log.push({label: "errors", errs: window.__errs});
  const tag = document.createElement("script");
  tag.type = "text/plain";
  tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify(window.__log);
  document.body.appendChild(tag);
};
"""


def _run(renderer: str, theme: dict) -> dict:
    from core import content_types
    import json

    driver = ("window.__contentTypes = "
              + json.dumps(content_types.renderer_registry()) + ";\n" + DRIVER)
    log = _drive(renderer, theme=theme, driver=driver, budget_ms=15000)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    return log


@pytest.mark.parametrize("renderer", RENDERERS)
def test_typewriter_on_border_plays_nothing_and_keeps_the_text(renderer):
    theme = _theme()
    theme["containers"][0]["animation"] = {"entry": "typing"}
    log = _run(renderer, theme)
    texts = []
    for label in ("start", "mid", "done"):
        entry = log[label]
        assert entry["borderAnims"] == [], entry
        assert entry["twSpans"] == 0, entry
        assert "Jesus wept." in entry["text"], entry
        texts.append(entry["text"])
    # The frame check: the text never changes, so nothing was revealed.
    assert len(set(texts)) == 1, texts


@pytest.mark.parametrize("renderer", RENDERERS)
def test_typewriter_on_text_reveals_it(renderer):
    theme = _theme()
    theme["containers"][0]["blocks"]["text"]["animation"] = {"entry": "typing"}
    log = _run(renderer, theme)
    start = log["start"]
    # Fade reveal, layout first: the wrapped units exist and the whole
    # final text is already in the DOM at opacity 0 (no partial text,
    # no cursor splitting a word). Proof is the units, not WAAPI.
    assert start["twSpans"] > 0, start
    assert start["text"].strip() == "35 Jesus wept.", start


@pytest.mark.parametrize("renderer", RENDERERS)
@pytest.mark.parametrize("animation", ["fade", "typing"])
def test_body_animation_plays_nothing(renderer, animation):
    theme = _theme()
    theme["containers"][0]["blocks"]["body"]["animation"] = {"entry": animation}
    log = _run(renderer, theme)
    start = log["start"]
    assert start["allAnims"] == [], start


@pytest.mark.parametrize("renderer", RENDERERS)
def test_a_fade_on_border_runs_on_the_border_layer_not_the_text(renderer):
    theme = _theme()
    theme["containers"][0]["animation"] = {"entry": "fade"}
    log = _run(renderer, theme)
    start = log["start"]
    assert start["borderAnims"], start
    assert start["textAnims"] == [], start
