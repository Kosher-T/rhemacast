"""Autosize runs before Max lines crops.

Max lines is the final crop, not an input to the fit: the clamp is lifted
while the box grows and the font shrinks, then put back. See
docs/POLISH_max_lines_autosize.md.
"""
from __future__ import annotations

import json
import os
import re

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from core import content_types
from tests.harness.display_page import CHROME, _build_page
from tests.harness.webengine import run_chrome

pytestmark = pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium")

RENDERERS = ["display/display.js", "ui/widgets/display_view.py"]
WRAP = "lorem ipsum dolor sit amet consectetur "


def _text(n):
    return (WRAP * ((n // len(WRAP)) + 1))[:n]


def _theme(*, max_lines=2, container_autosize=True, text_autosize=True,
           order=None, grow_order=None, max_height=300, max_width=600):
    text = {"size": "60px", "min_size": "20px", "autosize": text_autosize,
            "font_family": "sans-serif", "line_height": 1.2,
            "color": "#111111"}
    if max_lines is not None:
        text["max_lines"] = max_lines
    if order:
        text["autosize_order"] = order
    container = {
        "id": "c1", "label": "c1", "type": "verse", "visible": True,
        "layer": 1,
        "position": {"mode": "canvas", "anchor": "top_left",
                     "canvas": {"x": 100, "y": 100}},
        "width": 600, "height": 150, "max_width": max_width,
        "max_height": max_height,
        "blocks": {"text": text, "body": {}},
    }
    if container_autosize:
        container["autosize"] = True
    if grow_order:
        container["grow_order"] = grow_order
    return {"schema_version": 2, "name": "maxlines", "canvas": {
        "width": 1920, "height": 1080, "background": "#101010"},
        "containers": [container]}


DRIVER = """
window.__payload = %s;
window.__run = function () {
  applyTheme(window.__theme);
  handlePayload(window.__payload, true);
  setTimeout(function () {
    const el = document.getElementById("rc-cont-c1");
    const t = el ? el.querySelector(".verse-text") : null;
    const cs = t ? getComputedStyle(t) : null;
    const tag = document.createElement("script");
    tag.type = "text/plain"; tag.setAttribute("data-rc", "log");
    tag.textContent = JSON.stringify({
      font: cs ? parseFloat(cs.fontSize) : null,
      height: el ? el.clientHeight : null,
      width: el ? el.offsetWidth : null,
      clamp: cs ? cs.webkitLineClamp : null,
      textHeight: t ? t.offsetHeight : null,
      fullHeight: t ? t.scrollHeight : null,
      storedW: window.__theme.containers[0].width,
      storedH: window.__theme.containers[0].height,
    });
    document.body.appendChild(tag);
  }, 450);
};
"""


def _measure(renderer, theme, text=None):
    payload = {"action": "display", "kind": "scripture", "content": "verse",
               "text": text if text is not None else _text(400),
               "reference": "JOHN 3:16", "translation": "KJV",
               "content_types": content_types.renderer_registry()}
    driver = DRIVER % json.dumps(payload)
    page = _build_page(renderer, theme=theme, driver=driver)
    out = run_chrome(page, window_size=(1280, 720), budget_ms=10000,
                     timeout=120)
    found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                       out, re.S)
    assert found, out[:800]
    return json.loads(found[-1])


@pytest.mark.parametrize("renderer", RENDERERS)
def test_max_lines_does_not_stop_autosize(renderer):
    """The requested change: the fit runs on the whole text, then crops."""
    row = _measure(renderer, _theme())
    assert row["font"] < 60 or row["height"] > 150, (renderer, row)
    assert row["font"] >= 20, (renderer, row)
    assert row["height"] <= 300, (renderer, row)
    # Max lines is still the final crop.
    assert row["clamp"] == "2", (renderer, row)
    assert row["textHeight"] <= 2 * 60 * 1.2 + 2, (renderer, row)
    assert row["storedW"] == 600 and row["storedH"] == 150, (renderer, row)


@pytest.mark.parametrize("renderer", RENDERERS)
def test_max_lines_keeps_a_short_text_untouched(renderer):
    row = _measure(renderer, _theme(), text="Short.")
    assert row["font"] == 60, (renderer, row)
    assert row["height"] == 150, (renderer, row)


@pytest.mark.parametrize("renderer", RENDERERS)
def test_max_lines_alone_does_not_grow_or_shrink(renderer):
    """Autosize off: max lines only crops, as today."""
    row = _measure(renderer, _theme(container_autosize=False,
                                   text_autosize=False))
    assert row["font"] == 60, (renderer, row)
    assert row["height"] == 150, (renderer, row)
    assert row["clamp"] == "2", (renderer, row)


@pytest.mark.parametrize("renderer", RENDERERS)
def test_max_lines_respects_the_resize_order(renderer):
    font_first = _measure(renderer, _theme(order="font-first"))
    container_first = _measure(renderer, _theme(order="container-first"))
    assert (font_first["font"], font_first["height"]) != (
        container_first["font"], container_first["height"]), (
        renderer, font_first, container_first)


@pytest.mark.parametrize("renderer", RENDERERS)
def test_max_lines_never_exceeds_max(renderer):
    row = _measure(renderer, _theme(max_height=120, max_width=620))
    assert row["height"] <= 120, (renderer, row)
    assert row["width"] <= 620, (renderer, row)
