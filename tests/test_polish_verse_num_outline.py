"""Verse number must stay folded into the first line of the outlined verse.

Inventory in docs/POLISH_verse_num_outline.md. The raised 0.6em verse-num box
has a different top from the text line; grouping by top alone gave it its own
SVG line and pushed the verse down by one full line.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ui.theme_kit import PropertySection  # noqa: F401  (kept out of the driver)
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

ROOT = Path(__file__).resolve().parents[1]

TEXT = ("I indeed baptize you with water unto repentance: but he that cometh "
        "after me is mightier than I, whose shoes I am not worthy to bear: he "
        "shall baptize you with the Holy Ghost, and with fire:")

DRIVER = r"""
window.__errs = [];
window.addEventListener("error", function (e) { window.__errs.push(String(e.message)); });
window.__RC_PREVIEW = true;
window.__run = async function () {
  applyTheme(window.__th);
  handlePayload({action: "display", theme_data: window.__th, kind: "scripture",
                 text: window.__text, reference: window.__ref || "",
                 translation: ""}, true);
  await new Promise(function (r) { setTimeout(r, 120); });
  const h1 = document.querySelector("#rc-cont-c1 .verse-text");
  const out = {errs: window.__errs};
  if (h1) {
    const hr = h1.getBoundingClientRect();
    out.height = Math.round(hr.height);
    out.svgs = Array.from(h1.querySelectorAll("svg")).map(function (svg) {
      const texts = svg.querySelectorAll("text");
      const fill = texts[texts.length - 1];
      return fill ? fill.textContent : "";
    });
    out.words = Array.from(h1.querySelectorAll("svg")).map(function (svg) {
      const texts = svg.querySelectorAll("text");
      const fill = texts[texts.length - 1];
      if (!fill) return [];
      return Array.from(fill.querySelectorAll("tspan")).filter(function (t) {
        return t.textContent.trim();
      }).map(function (t) {
        const b = t.getBBox();
        return {w: t.textContent, x: parseFloat(t.getAttribute("x")) || 0,
                width: b.width, fs: t.getAttribute("font-size")};
      });
    });
  }
  const tag = document.createElement("script"); tag.type = "text/plain";
  tag.setAttribute("data-rc", "log"); tag.textContent = JSON.stringify(out);
  document.body.appendChild(tag);
};
"""


def _theme(text_outline="3px #000000"):
    return {"schema_version": 2, "kind": "scripture",
            "canvas": {"width": 1920, "height": 1080}, "groups": {},
            "containers": [{
                "id": "c1", "type": "verse", "visible": True, "layer": 0,
                "position": {"mode": "canvas", "anchor": "top_left",
                             "canvas": {"x": 0, "y": 0}},
                "width": 700, "height": 500,
                "blocks": {"text": {"text_align": "justify",
                                    "text_outline": text_outline,
                                    "autosize": False, "size": "22px",
                                    "verse_num": {"size": "0.6em"}},
                           "body": {}}}]}


def _render(reference):
    from tests.test_theme_v2_animation_runtime import _build_page
    from tests.harness.webengine import run_chrome
    theme = _theme()
    driver = (DRIVER + "\nwindow.__th = " + json.dumps(theme)
              + ";\nwindow.__text = " + json.dumps(TEXT)
              + ";\nwindow.__ref = " + json.dumps(reference) + ";\n")
    html = _build_page(str(ROOT / "display/display.js"), theme=theme,
                       driver=driver)
    out = run_chrome(html, window_size=(1200, 800), budget_ms=12000,
                     timeout=180, extra_args=("--window-size=1200,800",))
    found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>', out, re.S)
    assert found, out[:1000]
    data = json.loads(found[-1])
    assert data["errs"] == [], data["errs"]
    return data


def test_verse_number_folds_into_the_first_line_under_outline():
    """Inventory BUG: the number adds no extra line and stays on line 1."""
    with_num = _render("Mark 1:8")
    without = _render("")
    assert with_num["svgs"] and without["svgs"], (with_num, without)
    # Same number of rendered lines: the number does not own a line.
    assert len(with_num["svgs"]) == len(without["svgs"]), (with_num, without)
    # Same block height: no extra line pushed the verse down.
    assert abs(with_num["height"] - without["height"]) <= 1, (with_num, without)
    # The number is painted inside the first line, before its text.
    first = with_num["svgs"][0]
    assert first.startswith("8"), first
    assert first[1:].startswith("I"), first


def test_first_line_words_do_not_overlap():
    """Inventory BUG: the number and text words keep their own x positions.

    Each run's tokens must consume their own characters. A per-run cursor
    reset put later words on earlier words (indeed/baptize overlapped 98 px).
    """
    data = _render("Mark 1:8")
    first = data["words"][0]
    assert len(first) > 3, first
    for prev, nxt in zip(first, first[1:]):
        assert prev["x"] + prev["width"] <= nxt["x"] + 1, (prev, nxt)


def test_first_line_words_keep_the_block_font_size():
    """Inventory BUG: the 0.6em verse number must not shrink the whole line.

    The SVG <text> took its font-size from the first run, which is the verse
    number. Every tspan now carries its own run size.
    """
    data = _render("Mark 1:8")
    first = data["words"][0]
    others = [w for svg in data["words"][1:] for w in svg]
    assert first and others, data["words"]
    text_words = [w for w in first if w["w"] != "8"]
    assert text_words, first
    sizes = {round(float(w["fs"]), 1) for w in text_words}
    other_sizes = {round(float(w["fs"]), 1) for w in others}
    assert len(sizes) == 1, sizes
    assert sizes == other_sizes, (sizes, other_sizes)
    # The number keeps its smaller size.
    num = next(w for w in first if w["w"] == "8")
    assert float(num["fs"]) < min(sizes), (num, sizes)
