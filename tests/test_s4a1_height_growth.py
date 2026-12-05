"""S4a1: container height growth on the real display.js (headless Chrome).

Growth is opt-in: it needs text autosize on, effective container autosize on
and a max_height. Everything else keeps today's fit-to-panel font path.
"""

from __future__ import annotations

import copy
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHROME = (shutil.which("google-chrome-stable")
          or shutil.which("google-chrome")
          or shutil.which("chromium"))

DRIVER = r"""
window.__errs = [];
window.addEventListener("error", function (e) {
  window.__errs.push(String(e.message));
});
window.__RC_PREVIEW = true;
window.__run = async function () {
  const out = [];
  for (const frame of window.__frames) {
    applyTheme(frame.theme);
    handlePayload({action: "display", theme_data: frame.theme,
                   kind: "scripture", text: frame.text,
                   reference: "John 11:35", translation: ""}, true);
    await new Promise(function (r) { setTimeout(r, 60); });
    const el = document.getElementById("rc-cont-" + frame.cid);
    let font = null, h = null, overflow = null;
    if (el) {
      const h1 = el.querySelector(".verse-text");
      const ref = el.querySelector(".verse-ref");
      const cs = getComputedStyle(el);
      font = h1 ? parseFloat(getComputedStyle(h1).fontSize) : null;
      // Layout pixels, not the scaled stage: _fitPanelText measures the
      // container with clientHeight, so the table must use the same axis.
      h = el.clientHeight;
      const pad = (parseFloat(cs.paddingTop) || 0)
                + (parseFloat(cs.paddingBottom) || 0);
      const target = Math.max(1, el.clientHeight - pad);
      let need = null;
      if (h1) {
        const m = parseInt(getComputedStyle(h1).marginBottom) || 0;
        const gap = parseFloat(getComputedStyle(el).rowGap) || 0;
        need = h1.offsetHeight + m + (ref ? ref.offsetHeight : 0)
             + (ref ? gap : 0);
      }
      overflow = need != null ? (need > target + 0.5) : null;
    }
    out.push({length: frame.text.length, font: font, height: h,
              overflow: overflow});
  }
  const tag = document.createElement("script");
  tag.type = "text/plain";
  tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify({rows: out, errs: window.__errs});
  document.body.appendChild(tag);
};
"""


def _render(theme, texts, cid="c1"):
    if CHROME is None:
        pytest.skip("no Chrome/Chromium")
    from tests.test_theme_v2_animation_runtime import _build_page

    frames = [{"theme": theme, "text": text, "cid": cid} for text in texts]
    driver = DRIVER + "\nwindow.__frames = " + json.dumps(frames) + ";\n"
    page_html = _build_page(str(ROOT / "display/display.js"),
                            theme=theme, driver=driver)
    tmp = Path(tempfile.mkdtemp(prefix="s4a1-"))
    try:
        page = tmp / "page.html"
        page.write_text(page_html)
        out = subprocess.run(
            [CHROME, "--headless=new", "--disable-gpu", "--no-sandbox",
             "--window-size=800,743",
             f"--user-data-dir={tmp / 'profile'}", "--no-first-run",
             "--virtual-time-budget=15000", "--dump-dom", page.as_uri()],
            capture_output=True, text=True, timeout=180).stdout
        found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                           out, re.S)
        assert found, f"renderer produced no log: {out[:600]}"
        data = json.loads(found[-1])
        assert data["errs"] == [], data["errs"]
        return data["rows"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _theme(*, height=150, max_height=300, autosize=True, order=None,
           text_autosize=True, min_size="20px", size="60px"):
    text = {"size": size, "min_size": min_size, "autosize": text_autosize,
            "font_family": "sans-serif", "line_height": 1.2}
    if order is not None:
        text["autosize_order"] = order
    c1 = {
        "id": "c1", "label": "c1", "type": "verse", "visible": True,
        "layer": 1,
        "position": {"mode": "canvas", "anchor": "top_left",
                     "canvas": {"x": 0, "y": 0}},
        "width": 600, "height": height, "autosize": autosize,
        "blocks": {"text": text, "body": {}},
    }
    if max_height is not None:
        c1["max_height"] = max_height
    c2 = {
        "id": "c2", "label": "c2", "type": "reference", "visible": True,
        "layer": 0,
        "position": {"mode": "canvas", "anchor": "bottom_left",
                     "canvas": {"x": 0, "y": 0}},
        "width": 300, "height": 60, "blocks": {"reference": {"size": "20px"}},
    }
    return {"schema_version": 2, "name": "s4a1", "kind": "scripture",
            "canvas": {"width": 800, "height": 600,
                       "background": "transparent"},
            "containers": [c1, c2], "groups": {}}


def _old_theme():
    return json.loads((ROOT / "themes/scripture/default.json").read_text())


def _text(n):
    base = "lorem ipsum dolor sit amet consectetur "
    return (base * ((n // len(base)) + 1))[:n]


def test_growth_off_matches_the_old_fixture():
    """Container autosize off, and font-first with it off, change nothing."""
    base = _old_theme()
    off = copy.deepcopy(base)
    for c in off["containers"]:
        c["autosize"] = False
        if c.get("id") == "verse":
            c["blocks"]["text"]["autosize_order"] = "font-first"
    texts = [_text(5), _text(400)]
    a = _render(base, texts, cid="verse")
    b = _render(off, texts, cid="verse")
    assert a == b, (a, b)


def test_text_autosize_off_container_grows():
    # S7a: container autosize works without text autosize; font stays nominal.
    rows = _render(_theme(height=100, text_autosize=False), [_text(400)])
    assert rows[0]["font"] == pytest.approx(60, abs=0.6)
    assert rows[0]["height"] > 100
    assert rows[0]["height"] <= 300.6


def test_container_autosize_off_never_grows():
    rows = _render(_theme(autosize=False), [_text(5), _text(400)])
    assert all(r["height"] == pytest.approx(150, abs=0.6) for r in rows)
    # S6b: font is always nominal unless it does not fit; never exceeds
    # nominal. Container autosize off means no growth; height stays 150.
    assert rows[0]["font"] == pytest.approx(60, abs=0.6)
    assert rows[1]["font"] <= 60.6


def test_font_first_shrinks_to_min_then_grows_height():
    rows = _render(_theme(order="font-first"), [_text(5), _text(400)])
    short, long = rows
    assert short["font"] == pytest.approx(60, abs=0.6)
    assert short["height"] == pytest.approx(150, abs=0.6)
    assert short["overflow"] is False
    # Font reached min first; only then did the container grow.
    assert long["font"] == pytest.approx(20, abs=0.6)
    assert 150 < long["height"] <= 300
    assert long["overflow"] is False


def test_container_first_grows_height_then_shrinks_font():
    rows = _render(_theme(order="container-first"), [_text(5), _text(400)])
    short, long = rows
    assert short["font"] == pytest.approx(60, abs=0.6)
    assert short["height"] == pytest.approx(150, abs=0.6)
    # Height hit max first; only then did the font shrink below nominal.
    assert long["height"] == pytest.approx(300, abs=0.6)
    assert 20 < long["font"] < 60
    assert long["overflow"] is False


def test_both_limits_reached_keeps_overflow():
    rows = _render(_theme(height=100, max_height=100), [_text(400)])
    row = rows[0]
    assert row["font"] == pytest.approx(20, abs=0.6)
    assert row["height"] == pytest.approx(100, abs=0.6)
    assert row["overflow"] is True


def test_order_invariants_across_lengths():
    lengths = [5, 10, 20, 40, 60, 100, 150, 200, 300, 400]
    texts = [_text(n) for n in lengths]
    font_first = _render(_theme(order="font-first"), texts)
    container_first = _render(_theme(order="container-first"), texts)
    # Font-first only grows the box once the font is already at min.
    for row in font_first:
        if row["height"] > 150.5:
            assert row["font"] <= 20.6, row
    # Container-first only shrinks the font once the box is at max.
    for row in container_first:
        if row["font"] < 59.4:
            assert row["height"] >= 299.5, row
