#!/usr/bin/env python3
"""S4a1 item3: height-growth table and order asserts on real display.js.

Headless Chrome (google-chrome-stable --headless=new --no-sandbox). One
theme, two containers (the multi-container path is the one that owns
_fitPanelText), max_height 300, min_size 20, nominal 60. Nominal height is
150 so growth has room; the prompt fixes max_height but not the nominal.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.test_theme_v2_animation_runtime import _build_page  # noqa: E402

CHROME = (shutil.which("google-chrome-stable")
          or shutil.which("google-chrome")
          or shutil.which("chromium"))
LENGTHS = [5, 10, 20, 40, 60, 100, 150, 200, 300, 400]
ORDERS = ("font-first", "container-first")
NOMINAL_H = 150
MAX_H = 300
MIN_FONT = 20
NOMINAL_FONT = 60
WRAP = "lorem ipsum dolor sit amet consectetur "


def text_of(n: int) -> str:
    return (WRAP * ((n // len(WRAP)) + 1))[:n]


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
    const el = document.getElementById("rc-cont-c1");
    let font = null, h = null, overflow = null;
    if (el) {
      const h1 = el.querySelector(".verse-text");
      const ref = el.querySelector(".verse-ref");
      const cs = getComputedStyle(el);
      font = h1 ? parseFloat(getComputedStyle(h1).fontSize) : null;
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


TIMING_DRIVER = r"""
window.__errs = [];
window.addEventListener("error", function (e) {
  window.__errs.push(String(e.message));
});
// synchronous: no preview paint scheduler
window.__run = async function () {
  const th = window.__timing_theme;
  const baseText = window.__timing_text;
  const times = [];
  const edit = JSON.parse(JSON.stringify(th));  // 60 nominal-size edits
  for (let i = 0; i < 61; i++) {
    edit.containers[0].blocks.text.size = (40 + (i % 51)) + "px";  // 40..90
    applyTheme(edit);
    const t0 = performance.now();
    handlePayload({action: "display", theme_data: edit, kind: "scripture",
                   text: baseText, reference: "John 11:35", translation: ""},
                  true);
    const el = document.getElementById("rc-cont-c1");
    if (el) el.clientHeight;  // force layout before stopping the clock
    times.push(performance.now() - t0);
    await new Promise(function (r) { setTimeout(r, 16); });
  }
  const tag = document.createElement("script");
  tag.type = "text/plain";
  tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify({times: times, errs: window.__errs});
  document.body.appendChild(tag);
};
"""


def timing_for(order: str) -> dict:
    th = theme(order)
    driver = (TIMING_DRIVER
              + "\nwindow.__timing_theme = " + json.dumps(th) + ";\n"
              + "window.__timing_text = " + json.dumps(text_of(400)) + ";\n")
    page_html = _build_page(str(ROOT / "display/display.js"),
                            theme=th, driver=driver)
    tmp = Path(tempfile.mkdtemp(prefix="s4a1-time-"))
    try:
        out = _run_page(page_html, ["--window-size=800,743",
                                    "--dump-dom"], tmp)
        found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                           out, re.S)
        assert found, f"renderer produced no log: {out[:600]}"
        data = json.loads(found[-1])
        assert data["errs"] == [], data["errs"]
        return data["times"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def theme(order: str, text_autosize: bool = True) -> dict:
    return {
        "schema_version": 2, "name": "s4a1-table", "kind": "scripture",
        "canvas": {"width": 800, "height": 600, "background": "#f7f7f7"},
        "groups": {},
        "containers": [{
            "id": "c1", "label": "c1", "type": "verse", "visible": True,
            "layer": 1, "background": "#ffffff",
            "position": {"mode": "canvas", "anchor": "top_left",
                         "canvas": {"x": 0, "y": 0}},
            "width": 600, "height": NOMINAL_H, "autosize": True,
            "max_height": MAX_H,
            # S9: keep the width fixed so this table stays the S8 height table
            # (growth may widen the box when a max width is unset).
            "max_width": 600,
            "blocks": {
                "text": {"size": f"{NOMINAL_FONT}px",
                         "min_size": f"{MIN_FONT}px", "autosize": text_autosize,
                         "autosize_order": order, "color": "#111111",
                         "font_family": "sans-serif", "line_height": 1.2},
                "body": {},
            },
        }, {
            "id": "c2", "label": "c2", "type": "reference", "visible": True,
            "layer": 0,
            "position": {"mode": "canvas", "anchor": "bottom_left",
                         "canvas": {"x": 0, "y": 0}},
            "width": 300, "height": 60,
            "blocks": {"reference": {"size": "20px"}},
        }],
    }


def _run_page(page_html: str, extra: list[str], _tmp: Path) -> str:
    """One Chrome run through the shared test helper (timeout, group kill)."""
    from tests.harness.webengine import run_chrome

    shot = next((arg for arg in extra if arg.startswith("--screenshot=")), None)
    return run_chrome(page_html, window_size=(800, 743), budget_ms=15000,
                      timeout=180, dump=shot is None,
                      extra_args=(shot,) if shot else ())


def rows_for(order: str, text_autosize: bool = True) -> list[dict]:
    th = theme(order, text_autosize)
    frames = [{"theme": th, "text": text_of(n)} for n in LENGTHS]
    driver = DRIVER + "\nwindow.__frames = " + json.dumps(frames) + ";\n"
    page_html = _build_page(str(ROOT / "display/display.js"),
                            theme=th, driver=driver)
    tmp = Path(tempfile.mkdtemp(prefix="s4a1-table-"))
    try:
        out = _run_page(page_html, ["--window-size=800,743",
                                    "--dump-dom"], tmp)
        found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                           out, re.S)
        assert found, f"renderer produced no log: {out[:600]}"
        data = json.loads(found[-1])
        assert data["errs"] == [], data["errs"]
        return data["rows"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def screenshot(order: str, path: Path) -> None:
    th = theme(order)
    frames = [{"theme": th, "text": text_of(400)}]
    driver = DRIVER + "\nwindow.__frames = " + json.dumps(frames) + ";\n"
    page_html = _build_page(str(ROOT / "display/display.js"),
                            theme=th, driver=driver)
    tmp = Path(tempfile.mkdtemp(prefix="s4a1-shot-"))
    try:
        _run_page(page_html, ["--window-size=800,743",
                              f"--screenshot={path}"], tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    if CHROME is None:
        print("NOT DONE: no google-chrome-stable/google-chrome on PATH")
        return 2
    ok = True
    for text_autosize in (True, False):
      for order in ORDERS:
        rows = rows_for(order, text_autosize)
        print(f"\nORDER {order}  TEXT_AUTOSIZE {text_autosize}  "
              f"nominal height {NOMINAL_H}  "
              f"max_height {MAX_H}  nominal font {NOMINAL_FONT}  "
              f"min_size {MIN_FONT}")
        print("length\tfont_px\tcontainer_height_px\toverflow")
        for r in rows:
            print(f"{r['length']}\t{r['font']:.1f}\t{r['height']:.1f}\t"
                  f"{'yes' if r['overflow'] else 'no'}")
        if text_autosize and order == "font-first":
            for r in rows:
                if r["height"] > NOMINAL_H + 0.5:
                    if r["font"] > MIN_FONT + 0.6:
                        ok = False
                        print(f"ASSERT FAIL font-first grew at length "
                              f"{r['length']} with font {r['font']:.1f}")
        elif text_autosize and order == "container-first":
            for r in rows:
                if r["font"] < NOMINAL_FONT - 0.6:
                    if r["height"] < MAX_H - 0.5:
                        ok = False
                        print(f"ASSERT FAIL container-first shrank at length "
                              f"{r['length']} with height {r['height']:.1f}")
    for order in ORDERS:
        times = timing_for(order)
        ordered = sorted(times[1:])
        median = ordered[len(ordered) // 2]
        p95 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))]
        print(f"TIMING {order}: first {times[0]:.1f} ms, "
              f"60 nominal-size edits median {median:.1f} ms, p95 {p95:.1f} ms")
    shots = ROOT / "docs/screenshots/s4a1"
    shots.mkdir(parents=True, exist_ok=True)
    for order in ORDERS:
        path = shots / f"{order.replace('-', '_')}_400.png"
        screenshot(order, path)
        print(f"SCREENSHOT {path}")
    print("ORDER ASSERTS", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
