"""S4a2 item3: fit cache + zero searches over 60 no-content-change frames.

Cache key: text, width, nominal size, min size, max_height, order. Cached
grown height + fitted font. Cache lives on page state; cleared on theme
change. Order rules (font-first / container-first) unchanged.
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
window.addEventListener("error", function (e) {
  window.__errs.push(String(e.message));
});
window.__RC_PREVIEW = true;
window.__run = async function () {
  const th = window.__th, text = window.__text;
  const payload = function (theme, txt) {
    return {action: "display", theme_data: theme, kind: "scripture",
            text: txt, reference: "", translation: ""};
  };
  applyTheme(th);
  handlePayload(payload(th, text), true);
  await new Promise(function (r) { setTimeout(r, 60); });
  const out = {};
  out.c0 = window._rcFitSearchCount || 0;
  for (let i = 0; i < 60; i++) { _autoFitPanels(); }   // 60 no-change frames
  out.c1 = window._rcFitSearchCount || 0;

  // A content change recomputes once, then caches.
  handlePayload(payload(th, text + " extra words here"), true);
  await new Promise(function (r) { setTimeout(r, 60); });
  out.c2 = window._rcFitSearchCount || 0;
  for (let i = 0; i < 60; i++) { _autoFitPanels(); }
  out.c3 = window._rcFitSearchCount || 0;

  // A width change recomputes once, then caches.
  const th2 = JSON.parse(JSON.stringify(th));
  th2.containers[0].width = 400;
  handlePayload(payload(th2, text + " extra words here"), true);
  await new Promise(function (r) { setTimeout(r, 60); });
  out.c4 = window._rcFitSearchCount || 0;
  for (let i = 0; i < 60; i++) { _autoFitPanels(); }
  out.c5 = window._rcFitSearchCount || 0;

  out.errs = window.__errs;
  const tag = document.createElement("script");
  tag.type = "text/plain"; tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify(out); document.body.appendChild(tag);
};
"""


def _theme():
    return {
        "schema_version": 2, "name": "cache", "kind": "scripture",
        "canvas": {"width": 800, "height": 600, "background": "#f7f7f7"},
        "groups": {},
        "containers": [{
            "id": "c1", "label": "c1", "type": "verse", "visible": True,
            "layer": 1,
            "position": {"mode": "canvas", "anchor": "top_left",
                         "canvas": {"anchor": "top_left", "x": 0, "y": 0}},
            "width": 600, "height": 150, "autosize": True,
            "max_height": 300,
            "blocks": {"text": {"size": "60px", "min_size": "20px",
                                "autosize": True, "font_family": "sans-serif",
                                "line_height": 1.2}, "body": {}},
        }, {
            "id": "c2", "label": "c2", "type": "reference", "visible": True,
            "layer": 0,
            "position": {"mode": "canvas", "anchor": "bottom_left",
                         "canvas": {"anchor": "bottom_left", "x": 0, "y": 0}},
            "width": 300, "height": 60,
            "blocks": {"reference": {"size": "20px"}},
        }],
    }


def _run():
    if CHROME is None:
        pytest.skip("no Chrome/Chromium")
    from tests.test_theme_v2_animation_runtime import _build_page

    th = _theme()
    text = "lorem ipsum dolor sit amet consectetur " * 6
    driver = (DRIVER + "\nwindow.__th = " + json.dumps(th)
              + ";\nwindow.__text = " + json.dumps(text) + ";\n")
    page_html = _build_page(str(ROOT / "display/display.js"),
                            theme=th, driver=driver)
    tmp = Path(tempfile.mkdtemp(prefix="s4a2-cache-"))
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
        return data
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_zero_searches_over_60_no_content_change():
    d = _run()
    print(json.dumps(d), flush=True)
    assert d["c1"] == d["c0"], d  # 60 no-change frames: no extra searches


def test_content_change_recomputes_once_then_caches():
    d = _run()
    assert d["c2"] == d["c1"] + 1, d
    assert d["c3"] == d["c2"], d


def test_width_change_recomputes_once_then_caches():
    d = _run()
    assert d["c4"] == d["c3"] + 1, d
    assert d["c5"] == d["c4"], d
