"""S6b item1: nominal is the cap. Font == nominal unless it does not fit.
No growth above nominal. No max_size growth. Container autosize explicit.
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
          or shutil.which("google-chrome") or shutil.which("chromium"))

DRIVER = r"""
window.__errs = [];
window.addEventListener("error", function (e) { window.__errs.push(String(e.message)); });
window.__RC_PREVIEW = true;
window.__run = async function () {
  const out = [];
  for (const frame of window.__frames) {
    applyTheme(frame.theme);
    handlePayload({action: "display", theme_data: frame.theme, kind: "scripture",
                   text: frame.text, reference: "", translation: ""}, true);
    await new Promise(function (r) { setTimeout(r, 50); });
    const el = document.getElementById("rc-cont-c1");
    const h1 = el ? el.querySelector(".verse-text") : null;
    out.push({font: h1 ? parseFloat(getComputedStyle(h1).fontSize) : null,
              height: el ? el.clientHeight : null});
  }
  const tag = document.createElement("script");
  tag.type = "text/plain"; tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify({rows: out, errs: window.__errs});
  document.body.appendChild(tag);
};
"""


def _theme(*, size="60px", text_autosize=True, order=None, autosize="ABSENT",
           max_height=None, max_size=None, min_size="20px", height=300):
    text = {"size": size, "min_size": min_size, "autosize": text_autosize,
            "font_family": "sans-serif", "line_height": 1.2}
    if order is not None:
        text["autosize_order"] = order
    if max_size is not None:
        text["max_size"] = max_size
    c1 = {"id": "c1", "label": "c1", "type": "verse", "visible": True,
          "layer": 1, "position": {"mode": "canvas", "anchor": "top_left",
                                   "canvas": {"x": 0, "y": 0}},
          "width": 600, "height": height, "blocks": {"text": text, "body": {}}}
    if autosize != "ABSENT":
        c1["autosize"] = autosize
    if max_height is not None:
        c1["max_height"] = max_height
    c2 = {"id": "c2", "label": "c2", "type": "reference", "visible": True,
          "layer": 0, "position": {"mode": "canvas", "anchor": "bottom_left",
                                   "canvas": {"x": 0, "y": 0}},
          "width": 300, "height": 60, "blocks": {"reference": {"size": "20px"}}}
    return {"schema_version": 2, "name": "s6b", "kind": "scripture",
            "canvas": {"width": 800, "height": 600, "background": "#f7f7f7"},
            "containers": [c1, c2], "groups": {}}


def _render(frames):
    if CHROME is None:
        pytest.skip("no Chrome/Chromium")
    from tests.test_theme_v2_animation_runtime import _build_page

    driver = DRIVER + "\nwindow.__frames = " + json.dumps(frames) + ";\n"
    page_html = _build_page(str(ROOT / "display/display.js"),
                            theme=frames[0]["theme"], driver=driver)
    tmp = Path(tempfile.mkdtemp(prefix="s6b-"))
    try:
        page = tmp / "page.html"
        page.write_text(page_html)
        out = subprocess.run(
            [CHROME, "--headless=new", "--disable-gpu", "--no-sandbox",
             "--window-size=800,743",
             f"--user-data-dir={tmp / 'profile'}", "--no-first-run",
             "--virtual-time-budget=12000", "--dump-dom", page.as_uri()],
            capture_output=True, text=True, timeout=180).stdout
        found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                           out, re.S)
        assert found, f"renderer produced no log: {out[:600]}"
        data = json.loads(found[-1])
        assert data["errs"] == [], data["errs"]
        return data["rows"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _short():
    return "hello"


def test_text_fits_font_is_nominal_both_orders_and_autosize():
    for order in (None, "font-first", "container-first"):
        for autosize in (True, False):
            rows = _render([{"theme": _theme(order=order,
                                             text_autosize=autosize,
                                             autosize=autosize),
                             "text": _short()}])
            assert rows[0]["font"] == pytest.approx(60, abs=0.6), (order, autosize, rows)


def test_size_40_to_90_short_text_follows_no_rebuild():
    sizes = [40, 90]
    frames = [{"theme": _theme(size=f"{s}px"), "text": _short()}
              for s in sizes]
    rows = _render(frames)
    assert [round(r["font"]) for r in rows] == [40, 90], rows


def test_legacy_max_size_short_text_renders_at_nominal():
    rows = _render([{"theme": _theme(max_size="300px"), "text": _short()}])
    assert rows[0]["font"] == pytest.approx(60, abs=0.6), rows


def test_container_autosize_absent_never_grows_ui_off():
    text = "lorem ipsum dolor sit amet consectetur " * 10
    rows = _render([{"theme": _theme(autosize="ABSENT", max_height=300,
                                     height=150, size="60px", min_size="20px"),
                     "text": text}])
    assert rows[0]["height"] <= 150.6, rows
