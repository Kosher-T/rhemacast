"""Newlines in display text are rendered, not collapsed.

The slide parser keeps interior newlines verbatim and the payload carries
them unchanged; the renderer must draw them. See docs/POLISH_newlines.md.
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
THREE_LINES = "The one who answer prayers\nis your name\nand your mercy"


def _container(cid, kind, **extra):
    c = {"id": cid, "label": cid, "type": kind, "visible": True, "layer": 1,
         "width": 700, "height": 260,
         "position": {"mode": "canvas", "anchor": "top_left",
                      "canvas": {"aligned": None, "anchor": "top_left",
                                 "x": 80, "y": 80}},
         "blocks": {"text": {"size": 40, "autosize": False,
                             "line_height": 1.2},
                    "body": {"valign": "top"}}}
    c.update(extra)
    return c


def _theme(*containers):
    return {"schema_version": 2, "name": "newlines", "canvas": {
        "width": 1920, "height": 1080, "background": "#101010"},
        "containers": list(containers)}


def _render(renderer, theme, payload):
    driver = """
window.__payload = %s;
window.__run = function () {
  applyTheme(window.__theme);
  handlePayload(window.__payload, true);
  setTimeout(function () {
    const out = {};
    window.__theme.containers.forEach(function (c) {
      const el = document.getElementById("rc-cont-" + c.id);
      const t = el ? el.querySelector(".verse-text") : null;
      const lines = [];
      if (t && t.firstChild && document.createRange) {
        const range = document.createRange();
        range.selectNodeContents(t);
        Array.prototype.forEach.call(range.getClientRects(), function (q) {
          lines.push([Math.round(q.x), Math.round(q.y),
                      Math.round(q.width), Math.round(q.height)]);
        });
      }
      out[c.id] = {height: t ? t.offsetHeight : null,
                   lineHeight: t ? parseFloat(getComputedStyle(t).lineHeight) : null,
                   lines: lines,
                   text: t ? t.textContent : ""};
    });
    const tag = document.createElement("script");
    tag.type = "text/plain"; tag.setAttribute("data-rc", "log");
    tag.textContent = JSON.stringify(out);
    document.body.appendChild(tag);
  }, 450);
};
""" % json.dumps(payload)
    page = _build_page(renderer, theme=theme, driver=driver)
    out = run_chrome(page, window_size=(1280, 720), budget_ms=10000,
                     timeout=120)
    found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                       out, re.S)
    assert found, out[:800]
    return json.loads(found[-1])


def _payload(**fields):
    return {"action": "display", "kind": "freeform", "content": "slide",
            "content_types": content_types.renderer_registry(), **fields}


@pytest.mark.parametrize("renderer", RENDERERS)
def test_slide_newlines_are_line_breaks(renderer):
    """Inventory 4: three lines render as three lines, not one."""
    row = _render(
        renderer, _theme(_container("c", "custom")),
        _payload(slots={"custom": THREE_LINES}))["c"]
    # One Range rect per rendered line.
    assert len(row["lines"]) >= 3, (renderer, row)
    assert row["height"] >= 3 * row["lineHeight"] - 1, (renderer, row)


@pytest.mark.parametrize("renderer", RENDERERS)
def test_every_newline_counts(renderer):
    """Inventory 1 and 4: a blank line between words is preserved."""
    row = _render(
        renderer, _theme(_container("c", "custom")),
        _payload(slots={"custom": "a\n\n\nb"}))["c"]
    # "a", two empty lines, "b": four line boxes, measured by the element
    # height (empty lines have no ink rect to count).
    assert row["height"] >= 4 * row["lineHeight"] - 1, (renderer, row)


@pytest.mark.parametrize("renderer", RENDERERS)
def test_verse_text_newlines_use_the_same_rule(renderer):
    """One renderer: the rule is not special to slides."""
    row = _render(
        renderer, _theme(_container("c", "verse")),
        {"action": "display", "kind": "scripture", "content": "verse",
         "text": "first line\nsecond line\nthird line",
         "reference": "JOHN 1:1", "translation": "KJV",
         "content_types": content_types.renderer_registry()})["c"]
    tops = sorted({line[1] for line in row["lines"]})
    assert len(tops) >= 3, (renderer, row)


@pytest.mark.parametrize("renderer", RENDERERS)
def test_newlines_can_grow_an_autosized_container(renderer):
    """Inventory 6: the extra lines are real height for the fit."""
    theme = _theme(_container("c", "custom", height=60, max_height=500,
                              autosize=True))
    row = _render(renderer, theme,
                  _payload(slots={"custom": THREE_LINES}))["c"]
    assert row["height"] > 60, (renderer, row)
