"""A3: one theme and one payload produce one layout on every surface.

The external display is the truth. The Theme Designer stage and the in-app
preview/live panes are mirrors: same renderer, same fractions of the stage,
same text breaks. The only surface-specific rule allowed is the one for a
surface with a different shape, and it must be the same rule everywhere.
"""
from __future__ import annotations

import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from core import content_types

RENDERERS = ["display/display.js", "ui/widgets/display_view.py"]


def _run(renderer, body):
    from tests.test_display_js import run
    return run(renderer, body)


@pytest.mark.parametrize("renderer", RENDERERS)
def test_the_preview_uses_the_same_aspect_rule_as_the_external_display(renderer):
    """One rule: contain the whole canvas, letterbox, never reshape.

    The in-app preview used to force a 16:9 box before containing, so a
    non-16:9 canvas in a non-16:9 pane was scaled differently from the
    external display. The rule must not depend on the surface.
    """
    out = _run(renderer, """
window.innerWidth = 500;
window.innerHeight = 900;
applyCanvas({width: 1440, height: 1080});
const external = document.getElementById("stage").style.transform;
window.__RC_PREVIEW = true;
applyCanvas({width: 1440, height: 1080});
const preview = document.getElementById("stage").style.transform;
console.log(JSON.stringify({external: external, preview: preview}));
""")
    assert out["preview"] == out["external"], out
    # And the scale really is the plain contain scale, not a reshaped one.
    scale = min(500 / 1440, 900 / 1080)
    assert f"scale({scale})" in out["external"], out


@pytest.mark.parametrize("renderer", RENDERERS)
def test_container_fractions_do_not_depend_on_the_surface_size(renderer):
    theme = {
        "schema_version": 2, "name": "parity", "canvas": {
            "width": 1920, "height": 1080, "background": "#101010"},
        "containers": [
            {"id": "verse", "type": "verse", "visible": True, "layer": 1,
             "width": 1000, "height": 400,
             "position": {"mode": "canvas", "anchor": "top_left",
                          "canvas": {"aligned": None, "anchor": "top_left",
                                     "x": 100, "y": 100}},
             "blocks": {"text": {"size": 60, "autosize": True,
                                 "min_size": 12},
                        "body": {"valign": "center"}}},
            {"id": "reference", "type": "reference", "visible": True,
             "layer": 2, "width": 400, "height": 100,
             "position": {"mode": "edge", "anchor": "top",
                          "edge": {"anchor": "top", "target": "verse",
                                   "targetPoint": "bottom", "x": 0, "y": 24,
                                   "unit": "px", "axis": "y"}},
             "blocks": {"text": {"size": 30}}},
            {"id": "translation", "type": "translation", "visible": True,
             "layer": 3, "width": 300, "height": 80,
             "position": {"mode": "edge", "anchor": "left",
                          "edge": {"anchor": "left", "target": "reference",
                                   "targetPoint": "right", "x": 16, "y": 0,
                                   "unit": "px", "axis": "x"}},
             "blocks": {"text": {"size": 30}}},
        ],
    }
    payload = {
        "action": "display", "kind": "scripture", "content": "verse",
        "text": "For God so loved the world that he gave his only Son.",
        "reference": "JOHN 3:16", "translation": "NKJV",
    }
    body = """
const theme = %s;
const payload = %s;
payload.content_types = __ct;
function measure(w, h) {
  window.innerWidth = w;
  window.innerHeight = h;
  applyTheme(theme);
  handlePayload(payload, true);
  const cw = theme.canvas.width, ch = theme.canvas.height;
  const out = {};
  theme.containers.forEach(function (c) {
    const el = document.getElementById("rc-cont-" + c.id);
    out[c.id] = {x: parseFloat(el.style.left) / cw,
                 y: parseFloat(el.style.top) / ch,
                 w: parseFloat(el.style.width) / cw,
                 h: parseFloat(el.style.height) / ch};
  });
  return out;
}
console.log(JSON.stringify({big: measure(1920, 1080),
                            small: measure(640, 360),
                            wide: measure(1280, 500),
                            portrait: measure(500, 900)}));
""" % (json.dumps(theme), json.dumps(payload))
    out = _run(renderer, body)
    base = out["big"]
    for name in ("small", "wide", "portrait"):
        for cid in base:
            for key in "xywh":
                assert abs(out[name][cid][key] - base[cid][key]) <= 1 / 1920, (
                    renderer, name, cid, key, out[name][cid][key],
                    base[cid][key])


# ─── whole surfaces: external vs designer vs preview vs live ──────────────

CHROME = None
try:
    from tests.harness.display_page import CHROME as _CHROME
    CHROME = _CHROME
except Exception:
    pass


@pytest.fixture(scope="module")
def qapp():
    from PyQt6.QtWidgets import QApplication
    from PyQt6.QtCore import Qt
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    import ui.widgets.display_view  # noqa: F401  (WebEngine pre-import)
    return QApplication.instance() or QApplication(["parity"])


def _theme_and_payload():
    from core.theme_schema import normalize_theme
    from tools.render_parity import probe_theme, payload_for
    theme, _report = normalize_theme(probe_theme(), name="parity_probe")
    return theme, payload_for("scripture")


def _assert_same(reference: dict, measured: dict, label: str):
    from tools.render_parity import TOLERANCE
    for cid in reference:
        assert (cid in measured) == (reference[cid] is not None), (label, cid)
        if reference[cid] is None:
            continue
        a, b = reference[cid]["rect"], measured[cid]["rect"]
        for index, (x, y) in enumerate(zip(a, b)):
            assert abs(x - y) <= TOLERANCE, (label, cid, index, x, y)


@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium")
def test_external_and_the_in_app_panes_agree_at_every_shape(qapp):
    """The panes are mirrors: same fractions as the external display, at
    16:9 and at shapes the panes never take (they are 16:9 widgets)."""
    from tools.render_parity import measure_external, measure_panes

    theme, payload = _theme_and_payload()
    for width, height in ((1280, 720), (1024, 768)):
        external = measure_external(theme, payload, width, height)
        panes = measure_panes(theme, payload, None, width, height)
        for surface in ("preview", "live"):
            _assert_same(external, panes[surface],
                         f"{surface} {width}x{height}")


@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium")
def test_the_designer_stage_agrees_with_the_external_display(qapp):
    from tools.render_parity import measure_designer, measure_external

    theme, payload = _theme_and_payload()
    external = measure_external(theme, payload, 1280, 720)
    designer = measure_designer(theme, payload, 1500, 900)
    _assert_same(external, designer["containers"], "designer")
    # The interaction overlay consumes the renderer's painted rects, so its
    # boxes are the same fractions (it may draw handles on top, never move
    # content).
    for cid, rect in designer["overlay"].items():
        expected = external[cid]["rect"]
        for index, (x, y) in enumerate(zip(rect, expected)):
            assert abs(x - y) <= 1 / 1920, (cid, index, x, y)


def test_a_translation_past_the_canvas_edge_is_not_clipped_differently():
    """The regression shape: a tied pair near the right edge.

    Every surface must agree on the outside-canvas rect and on the text it
    shows; no surface may clip the translation on its own.
    """
    from tests.test_display_js import run
    theme = {
        "schema_version": 2, "name": "edge", "canvas": {
            "width": 1920, "height": 1080, "background": "#101010"},
        "containers": [
            {"id": "verse", "type": "verse", "visible": True, "layer": 1,
             "width": 500, "height": 300,
             "position": {"mode": "canvas", "anchor": "top_left",
                          "canvas": {"aligned": None, "anchor": "top_left",
                                     "x": 1350, "y": 200}},
             "blocks": {"text": {"size": 50, "autosize": True,
                                 "max_size": 120},
                        "body": {"valign": "center"}}},
            {"id": "reference", "type": "reference", "visible": True,
             "layer": 2, "width": 400, "height": 90,
             "position": {"mode": "edge", "anchor": "left",
                          "edge": {"anchor": "left", "target": "verse",
                                   "targetPoint": "right", "x": 10, "y": 0,
                                   "unit": "px", "axis": "x"}},
             "blocks": {"text": {"size": 34}}},
            {"id": "translation", "type": "translation", "visible": True,
             "layer": 3, "width": 220, "height": 70,
             "position": {"mode": "edge", "anchor": "left",
                          "edge": {"anchor": "left", "target": "reference",
                                   "targetPoint": "right", "x": 10, "y": 0,
                                   "unit": "px", "axis": "x"}},
             "blocks": {"text": {"size": 34}}},
        ],
    }
    payload = {
        "action": "display", "kind": "scripture", "content": "verse",
        "text": "Deep calls to deep.", "reference": "PSALM 42:7",
        "translation": "NKJV",
    }
    body = """
const theme = %s;
const payload = %s;
payload.content_types = __ct;
applyTheme(theme);
handlePayload(payload, true);
const out = {};
theme.containers.forEach(function (c) {
  const el = document.getElementById("rc-cont-" + c.id);
  const text = el && el.children.length > 1 ? el.children[1] : null;
  out[c.id] = {
    left: parseFloat(el.style.left), width: parseFloat(el.style.width),
    text: text ? text.textContent : "",
    clipped: text ? (text.scrollWidth > text.clientWidth + 1) : null,
  };
});
console.log(JSON.stringify(out));
""" % (json.dumps(theme), json.dumps(payload))
    out = _run("display/display.js", body)
    # Outside the canvas is allowed; inconsistent clipping is not.
    assert out["translation"]["left"] + out["translation"]["width"] > 1920
    assert out["translation"]["text"] == "NKJV"
    assert not out["translation"]["clipped"], out
    assert not out["reference"]["clipped"], out


def test_every_surface_shares_the_one_stage_transform():
    """Guard: no surface may grow its own layout rule.

    The stage transform is `applyCanvas` only, it is the same in both
    renderer copies, and it never branches on the surface.
    """
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    external = (root / "display/display.js").read_text()
    embedded = (root / "ui/widgets/display_view.py").read_text()
    start = "function applyCanvas(canvas) {"
    end = "if (typeof window !== \"undefined\" && window.addEventListener)"
    def block(src):
        return src[src.index(start):src.index(end)]
    assert block(external) == block(embedded)
    body = block(external)
    assert "__RC_PREVIEW" not in body
    assert len(re.findall(r"stg\.style\.transform\s*=", body)) == 1
    assert "scale(" in body
    # The panes cannot install a second scale on the stage.
    for src in (external, embedded):
        assert len(re.findall(r'stg\.style\.transform\s*=', src)) == 1
