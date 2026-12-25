"""Headless Chrome coverage for border draw as a slot animation (AN9).

The renderer draws the container border as one rounded SVG path and reveals
it by animating `stroke-dashoffset`. The static border is hidden while the
overlay owns the ring, then restored when the draw finishes or is cancelled.
Border draw is the `border_draw_in`/`border_draw_out` definition on the
Border element (the old property track converted on load, AN9 item 3).
"""

from __future__ import annotations

import shutil

import pytest

from tests.harness.display_page import RENDERERS, _drive

CHROME = (shutil.which("google-chrome-stable")
          or shutil.which("google-chrome")
          or shutil.which("chromium")
          or shutil.which("chromium-browser"))


DRIVER = r"""
window.__log = [];
window.__errs = [];
window.addEventListener("error", function (e) {
  window.__errs.push(String(e.message) + " @" + e.lineno + ":" + e.colno);
});
window.__snap = function (label) {
  const el = document.getElementById("rc-cont-main")
    || document.getElementById("container");
  // The ring is painted on the container's border layer, not on the
  // container itself (docs/theme_file_reference.md §5.0). Older paths with
  // no layer draw on the element, so fall back to it.
  const ring = el ? (el.querySelector(".rc-border-layer") || el) : null;
  const svg = ring ? ring.querySelector(".rc-border-draw") : null;
  const path = svg ? svg.querySelector("path") : null;
  const anims = path && path.getAnimations ? path.getAnimations() : [];
  const cs = ring ? getComputedStyle(ring) : null;
  const pcs = path ? getComputedStyle(path) : null;
  window.__log.push({
    label: label, t: +performance.now().toFixed(0),
    svg: !!svg,
    d: path ? path.getAttribute("d") : null,
    direction: svg ? svg.getAttribute("data-rc-direction") : null,
    duration: svg ? svg.getAttribute("data-rc-duration-ms") : null,
    perimeter: svg ? svg.getAttribute("data-rc-perimeter") : null,
    transform: path ? path.getAttribute("transform") : null,
    dash: path ? path.getAttribute("stroke-dashoffset") : null,
    dashComputed: pcs ? pcs.strokeDashoffset : null,
    anims: anims.length,
    state: anims.length ? anims[0].playState : "",
    border: cs ? cs.borderTopColor : "",
    width: ring ? ring.clientWidth : 0,
    height: ring ? ring.clientHeight : 0,
  });
};
window.__payload = function (p) {
  handlePayload({action: "display", kind: "scripture",
                 theme_data: window.__theme, ...p});
};
window.__wait = function (ms) { return new Promise(r => setTimeout(r, ms)); };
window.__run = async function () {
  window.__payload({text: "Border draw", reference: "John 1:1"});
  window.__snap("start");
  await window.__wait(120);
  window.__snap("mid");
  await window.__wait(700);
  window.__snap("done");
  window.__log.push({label: "errors", errs: window.__errs});
  const tag = document.createElement("script");
  tag.type = "text/plain";
  tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify(window.__log);
  document.body.appendChild(tag);
};
"""


def _theme(slot=None, reduced_hint=None):
    if slot is None:
        slot = {"type": "border_draw_in", "duration_ms": 600,
                "easing": "linear", "direction": "clockwise",
                "from": 0, "to": 1}
    return {
        "schema_version": 2,
        "name": "border_draw_probe",
        "kind": "scripture",
        "canvas": {"width": 960, "height": 540, "fit": "contain",
                   "background": "transparent"},
        "containers": [{
            "id": "main", "visible": True, "layer": 1,
            "width": 400, "height": 200,
            "position": {"anchor": "center"},
            "opacity": 1, "overflow": "hidden",
            "border": {"width": 3, "style": "solid", "color": "#ff00ff"},
            "animation": {"entry": dict(slot)},
            "blocks": {
                "body": {"visible": True, "valign": "center", "gap": 8,
                         "padding": 0},
                "text": {"visible": True, "size": 36, "color": "#ffffff",
                         "line_height": 1.2, "text_align": "center"},
                "reference": {"visible": True, "size": 18, "color": "#dddddd"},
            },
        }],
        "animations": {},
    }


@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium available")
@pytest.mark.parametrize("renderer", RENDERERS)
def test_border_draw_clockwise_uses_duration_and_reaches_the_ring(renderer):
    log = _drive(renderer, theme=_theme(), driver=DRIVER, budget_ms=6000)
    start = log["start"]
    mid = log["mid"]
    done = log["done"]

    assert log["errors"]["errs"] == []
    assert start["svg"] is True
    assert start["direction"] == "top clockwise"
    assert start["transform"] is None
    assert start["border"] == "rgba(0, 0, 0, 0)"
    assert start["anims"] == 1 and start["state"] == "running"
    perimeter = int(start["perimeter"])
    assert perimeter > 0
    # Duration is the run time (AN3): no speed override any more.
    assert int(start["duration"]) == 600
    assert start["d"].startswith("M ")
    assert start["d"].endswith(" Z")

    assert mid["svg"] is True
    assert mid["border"] == "rgba(0, 0, 0, 0)"

    # End state: fully drawn (dashoffset 0). The overlay's finished
    # promise does not deliver under the harness virtual-time budget
    # (verified in AN9), so removal itself is not asserted here.
    assert float(str(done["dashComputed"]).replace("px", "")) == 0


@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium available")
@pytest.mark.parametrize("renderer", RENDERERS)
def test_border_draw_counterclockwise_mirrors_the_path(renderer):
    theme = _theme({
        "type": "border_draw_in",
        "direction": "start:left counterclockwise",
        "duration_ms": 500,
        "from": 0,
        "to": 1,
    })
    log = _drive(renderer, theme=theme, driver=DRIVER, budget_ms=6000)
    start = log["start"]

    assert log["errors"]["errs"] == []
    assert start["svg"] is True
    assert start["direction"] == "left counterclockwise"
    assert "scale(-1,1)" in (start["transform"] or "")
    assert start["anims"] == 1


@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium available")
@pytest.mark.parametrize("renderer", RENDERERS)
def test_border_draw_partial_state_keeps_the_overlay(renderer):
    theme = _theme({
        "type": "border_draw_in", "direction": "clockwise",
        "duration_ms": 200, "from": 0, "to": 0.4,
    })
    log = _drive(renderer, theme=theme, driver=DRIVER, budget_ms=6000)
    done = log["done"]

    assert log["errors"]["errs"] == []
    assert done["svg"] is True
    assert done["border"] == "rgba(0, 0, 0, 0)"
    assert done["anims"] == 1


@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium available")
@pytest.mark.parametrize("renderer", RENDERERS)
def test_border_draw_reduced_motion_keeps_the_static_border(renderer):
    theme = _theme()
    log = _drive(renderer, theme=theme, driver=DRIVER, budget_ms=3000,
                 reduced=True)

    assert log["errors"]["errs"] == []
    assert log["start"]["svg"] is False
    assert log["start"]["border"] == "rgb(255, 0, 255)"
