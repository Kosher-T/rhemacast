"""Characterization + regression for `blocks.text.text_align: justify`.

Rendered line rectangles, not just model value or computed `text-align`, are
checked. Scope is only justify; left/center/right are untouched.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

from ui.theme_kit import ChipSelect, PropertySection
from ui.widgets.theme_designer import ThemePropertyEditor

ROOT = Path(__file__).resolve().parents[1]

LONG_TEXT = (
    "lorem ipsum dolor sit amet consectetur adipiscing elit sed do eiusmod "
    "tempor incididunt ut labore et dolore magna aliqua ut enim ad minim "
    "veniam quis nostrud exercitation ullamco laboris nisi ut aliquip ex "
    "ea commodo consequat duis aute irure dolor in reprehenderit voluptate"
)

DRIVER = r"""
window.__errs = [];
window.addEventListener("error", function (e) { window.__errs.push(String(e.message)); });
window.__RC_PREVIEW = true;
window.__run = async function () {
  const rows = [];
  for (const count of window.__counts) {
    const th = JSON.parse(JSON.stringify(window.__th));
    while (th.containers.length < count) {
      const c = JSON.parse(JSON.stringify(th.containers[0]));
      c.id = "c" + (th.containers.length + 1);
      c.position.canvas.x = th.containers.length * 500;
      th.containers.push(c);
    }
    th.containers.slice(0, count).forEach(function (c) {
      c.blocks.text.text_align = window.__align;
      c.blocks.text.autosize = false;
      c.blocks.text.size = "20px";
      c.blocks.text.margin_top = 0; c.blocks.text.margin_right = 0;
      c.blocks.text.margin_bottom = 0; c.blocks.text.margin_left = 0;
      c.blocks.text.padding = 0; c.blocks.text.padding_top = 0;
      c.blocks.text.padding_right = 0; c.blocks.text.padding_bottom = 0;
      c.blocks.text.padding_left = 0;
    });
    applyTheme(th);
    handlePayload({action: "display", theme_data: th, kind: "scripture",
                   text: window.__text, reference: "", translation: ""}, true);
    await new Promise(function (r) { setTimeout(r, 60); });
    const rendered = document.querySelectorAll("[id^='rc-cont-c'] .verse-text");
    rendered.forEach(function (h1, index) {
      if (index >= count) return;
      const hr = h1.getBoundingClientRect(); const cs = getComputedStyle(h1);
      let walker = document.createTreeWalker(h1, NodeFilter.SHOW_TEXT);
      let words = []; let node;
      while (node = walker.nextNode()) {
        let s = node.textContent; let m; let re = /\S+/g;
        while (m = re.exec(s)) {
          let range = document.createRange(); range.setStart(node, m.index);
          range.setEnd(node, m.index + m[0].length);
          let b = range.getBoundingClientRect();
          if (b.width || b.height) words.push({left: b.left, right: b.right,
              top: b.top, word: m[0]});
        }
      }
      let groups = {};
      words.forEach(function (w) { let k = Math.round(w.top); (groups[k] = groups[k] || []).push(w); });
      let lines = Object.keys(groups).sort(function (a,b) { return a-b; }).map(function (k) {
        let a = groups[k].sort(function (x,y) { return x.left - y.left; });
        return {leftGap: a[0].left - hr.left,
                rightGap: hr.right - a[a.length - 1].right,
                lastWord: a[a.length - 1].word, n: a.length};
      });
      rows.push({id: h1.parentElement.id, computedAlign: cs.textAlign,
                 computedLast: cs.textAlignLast || "", lines: lines});
    });
  }
  const tag = document.createElement("script"); tag.type = "text/plain";
  tag.setAttribute("data-rc", "log"); tag.textContent = JSON.stringify({rows: rows, errs: window.__errs});
  document.body.appendChild(tag);
};
"""


def _container(i=0):
    return {"id": f"c{i + 1}", "type": "verse", "visible": True, "layer": i,
            "position": {"mode": "canvas", "anchor": "top_left",
                         "canvas": {"x": 0, "y": 0}},
            "width": 400, "height": 300,
            "blocks": {"text": {"text_align": "justify"}, "body": {}}}


def _render(count=1, reload=False, text=LONG_TEXT, text_outline=None,
            align="justify"):
    """One-line docstring: justify renders real justified lines after reload."""
    from tests.test_theme_v2_animation_runtime import _build_page
    from tests.harness.webengine import run_chrome

    theme = {"schema_version": 2, "name": "justify", "kind": "scripture",
             "canvas": {"width": 1920, "height": 1080}, "groups": {},
             "containers": [_container(0)]}
    if text_outline is not None:
        theme["containers"][0]["blocks"]["text"]["text_outline"] = text_outline
    if reload:
        from core.theme_schema import normalize_theme
        theme, _report = normalize_theme(theme)
    driver = (DRIVER + "\nwindow.__th = " + json.dumps(theme)
              + ";\nwindow.__text = " + json.dumps(text)
              + ";\nwindow.__counts = " + json.dumps([count])
              + ";\nwindow.__align = " + json.dumps(align) + ";\n")
    html = _build_page(str(ROOT / "display/display.js"), theme=theme,
                       driver=driver)
    out = run_chrome(html, window_size=(1200, 800), budget_ms=12000,
                     timeout=180, extra_args=("--window-size=1200,800",))
    found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>', out, re.S)
    assert found, out[:1000]
    data = json.loads(found[-1]); assert data["errs"] == [], data["errs"]
    return data["rows"]


@pytest.mark.parametrize("count", [1, 3])
@pytest.mark.parametrize("reload", [False, True])
def test_justify_renders_actual_justification(count, reload):
    """Inventory FEATURE: every wrapped line reaches both edges.

    The last line is excluded: the operator refined Justify so the last line
    keeps its natural width (see test_justify_last_line_is_not_stretched).
    """
    rows = _render(count=count, reload=reload)
    assert len(rows) == count, rows
    for row in rows:
        assert row["computedAlign"] == "justify", row
        assert len(row["lines"]) > 1, row
        for line in row["lines"][:-1]:
            assert abs(line["leftGap"]) <= 0.5, (row, line)
            assert abs(line["rightGap"]) <= 0.5, (row, line)


def test_justify_renders_under_block_outline():
    """Inventory BUG: a block outline must not re-lay words at natural spacing.

    The outline pass rebuilds each line as an inline SVG. It used to place
    words by sequential advances, so every justified line collapsed to Left.
    """
    rows = _render(count=1, text_outline="3px #000000",
                   text=LONG_TEXT + " finis")
    assert len(rows) == 1, rows
    row = rows[0]
    assert row["computedAlign"] == "justify", row
    assert len(row["lines"]) > 1, row
    for line in row["lines"][:-1]:
        assert abs(line["leftGap"]) <= 1.5, (row, line)
        assert abs(line["rightGap"]) <= 1.5, (row, line)
    # The last line keeps its natural width even with an outline.
    assert row["lines"][-1]["rightGap"] > 20, row


def test_justify_last_line_is_not_stretched():
    """Inventory FEATURE: wrapped lines justify, the last line does not.

    Operator refinement after the first justify fix: the last line must keep
    its natural width. Compared against a Left render of the same text, so
    the check does not depend on where the browser happens to wrap.
    """
    short_last = LONG_TEXT + " finis"
    justified = _render(count=1, text=short_last)[0]
    left = _render(count=1, text=short_last, align="left")[0]
    assert justified["computedLast"] == "auto", justified
    assert len(justified["lines"]) == len(left["lines"])
    for line in justified["lines"][:-1]:
        assert abs(line["rightGap"]) <= 0.5, (justified, line)
    last_j, last_l = justified["lines"][-1], left["lines"][-1]
    assert last_l["rightGap"] > 20, (left, last_l)
    assert abs(last_j["rightGap"] - last_l["rightGap"]) <= 0.5, (last_j, last_l)


def test_justify_single_line_keeps_natural_width():
    """Inventory FEATURE: a single line is a last line, so it is not stretched."""
    row = _render(count=1, text="Hello world")[0]
    assert len(row["lines"]) == 1, row
    line = row["lines"][0]
    assert abs(line["leftGap"]) <= 0.5, line
    assert line["rightGap"] > 20, line


def test_justify_chip_is_single_select_and_writes_justify(qapp):
    """Inventory FEATURE: one active Align chip writes `text_align=justify`."""
    w = ThemePropertyEditor(); w.load_theme({"schema_version": 2,
        "kind": "scripture", "canvas": {"width": 1920, "height": 1080},
        "groups": {}, "containers": [_container()]})
    w.show(); w._pages.set_value("text"); w._on_page("text"); qapp.processEvents()
    for sec in w.findChildren(PropertySection):
        if sec.header._title == "Text style" and not sec.is_expanded():
            QTest.mouseClick(sec.header, Qt.MouseButton.LeftButton); break
    qapp.processEvents()
    chips = next(widget for widget, _spec, path in w._bound_widgets
                 if tuple(path)[-1] == "text_align")
    assert isinstance(chips, ChipSelect)
    target = next(chip for chip in chips._chips if chip.option().value == "justify")
    QTest.mouseClick(target, Qt.MouseButton.LeftButton); qapp.processEvents()
    assert w._document.get(("containers", 0, "blocks", "text", "text_align")) == "justify"
    assert len([chip for chip in chips._chips if chip.isChecked()]) == 1
    w.close()
