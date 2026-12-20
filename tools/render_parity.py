#!/usr/bin/env python3
"""A3: measure one theme + payload on every surface at several shapes.

Surfaces:
  external  headless Chrome on display.html + display.js (the truth)
  designer  the Theme Designer's Stage (ThemePreview, embedded renderer)
  preview   the in-app operator preview pane
  live      the in-app live pane (same payload unless --live-alternate)

Every container is reported as a fraction of the stage (x, y, w, h), its
text, and its line boxes from Range.getClientRects(). Rectangles come from
getBoundingClientRect inside each page, never from screenshots (grabbing
QWebEngineView pixels offscreen returns black).

    python tools/render_parity.py
    python tools/render_parity.py --theme themes/template.json --kind scripture
    python tools/render_parity.py --json /tmp/opencode/parity.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS",
                      "--disable-gpu --no-sandbox --disable-dev-shm-usage")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import content_types  # noqa: E402

#: 1 px at the largest surface, as a fraction of its stage.
TOLERANCE = 1.0 / 1920.0

SHAPES = [
    ("16:9 large", 1920, 1080),
    ("16:9 medium", 1280, 720),
    ("16:9 small", 960, 540),
    ("4:3", 1024, 768),
    ("21:9", 1680, 720),
    ("portrait", 720, 1280),
]

MEASURE_JS = r"""
(function () {
  const stg = document.getElementById("stage");
  if (!stg) return JSON.stringify({error: "no stage"});
  const sr = stg.getBoundingClientRect();
  const out = {stage: {x: sr.x, y: sr.y, w: sr.width, h: sr.height},
               containers: {}};
  const seen = {};
  (_currentAllContainers || _currentContainers || []).forEach(function (c) {
    if (!c || seen[c.id]) return;
    seen[c.id] = true;
    const el = document.getElementById("rc-cont-" + c.id);
    if (!el) { out.containers[c.id] = null; return; }
    const r = el.getBoundingClientRect();
    const text = el.querySelector(".verse-text");
    const lines = [];
    let value = "";
    if (text && text.firstChild && document.createRange) {
      value = text.textContent || "";
      const range = document.createRange();
      range.selectNodeContents(text);
      Array.prototype.forEach.call(range.getClientRects(), function (q) {
        lines.push([q.x, q.y, q.width, q.height]);
      });
    }
    out.containers[c.id] = {
      rect: [r.x, r.y, r.width, r.height],
      text: value,
      lines: lines,
      font: text ? parseFloat(getComputedStyle(text).fontSize) : null,
      shown: el.style.display !== "none",
    };
  });
  return JSON.stringify(out);
})()
"""

MEASURE_DRIVER = """
window.__measure = function () {
  const tag = document.createElement("script");
  tag.type = "text/plain"; tag.setAttribute("data-rc", "log");
  tag.textContent = %s;
  document.body.appendChild(tag);
};
""" % MEASURE_JS


def probe_theme() -> dict:
    """A theme with three apart containers, a tie, a group and a grown box."""
    return {
        "schema_version": 2, "name": "parity_probe",
        "label": "Parity probe",
        "canvas": {"width": 1920, "height": 1080, "background": "#101010"},
        "groups": {"verse": {"fill": "#20242c", "padding": 12}},
        "containers": [
            {"id": "verse", "label": "Verse", "type": "verse",
             "visible": True, "layer": 10, "width": 1100, "height": 360,
             "autosize": True, "max_height": 700,
             "position": {"mode": "canvas", "anchor": "top_left",
                          "canvas": {"aligned": None, "anchor": "top_left",
                                     "x": 140, "y": 140}},
             "group_background": True, "group_padding": True,
             "group_padding_px": 12,
             "blocks": {"text": {"size": 64, "min_size": 16,
                                 "max_size": 200, "autosize": True,
                                 "color": "#ffffff",
                                 "line_height": 1.2},
                        "body": {"valign": "center", "padding": 0}}},
            {"id": "reference", "label": "Reference", "type": "reference",
             "visible": True, "layer": 11, "width": 460, "height": 90,
             "autosize": True, "max_width": 900, "max_height": 200,
             "position": {"mode": "edge", "anchor": "top",
                          "edge": {"anchor": "top", "target": "verse",
                                   "targetPoint": "bottom", "x": 0, "y": 24,
                                   "unit": "px", "axis": "y",
                                   "targetKind": "container"}},
             "blocks": {"text": {"size": 36, "color": "#ffd479"},
                        "body": {"valign": "center"}}},
            {"id": "translation", "label": "Translation",
             "type": "translation", "visible": True, "layer": 12,
             "width": 220, "height": 70,
             "autosize": True, "max_width": 600, "max_height": 200,
             "position": {"mode": "edge", "anchor": "left",
                          "edge": {"anchor": "left", "target": "reference",
                                   "targetPoint": "right", "x": 20, "y": 0,
                                   "unit": "px", "axis": "x",
                                   "targetKind": "container"}},
             "blocks": {"text": {"size": 34, "color": "#9fd0ff"},
                        "body": {"valign": "center"}}},
        ],
    }


def payload_for(kind: str) -> dict:
    if kind == "decks":
        return {
            "action": "display", "content": "slide", "kind": "freeform",
            "slots": {"custom": "Worthy is the Lamb who was slain, "
                                 "holy, holy, holy is the Lord."},
            "deck_title": "Sunday Morning",
            "content_types": content_types.renderer_registry(),
        }
    return {
        "action": "display", "content": "verse", "kind": "scripture",
        "text": "For God so loved the world that he gave his only begotten "
                "Son, that whosoever believeth in him should not perish.",
        "reference": "JOHN 3:16", "translation": "NKJV",
        "book": "John", "chapter": "3", "verse": "16",
        "content_types": content_types.renderer_registry(),
    }


def _fractions(raw: dict, stage: dict) -> dict:
    """Normalize a measurement to stage fractions."""
    out = {}
    for cid, item in (raw or {}).items():
        if not item:
            out[cid] = None
            continue
        x, y, w, h = item["rect"]
        sx, sy = stage["x"], stage["y"]
        sw, sh = max(1.0, stage["w"]), max(1.0, stage["h"])
        out[cid] = {
            "rect": [round((x - sx) / sw, 5), round((y - sy) / sh, 5),
                     round(w / sw, 5), round(h / sh, 5)],
            "text": item["text"],
            "lines": [[round((q[0] - sx) / sw, 5), round((q[1] - sy) / sh, 5),
                       round(q[2] / sw, 5), round(q[3] / sh, 5)]
                      for q in item["lines"]],
            "font": item.get("font"),
            "shown": item["shown"],
        }
    return out


# ─── external display: headless Chrome ────────────────────────────────────

def measure_external(theme: dict, payload: dict, width: int, height: int):
    from tests.harness.display_page import _build_page
    from tests.harness.webengine import run_chrome

    driver = ("window.__theme = " + json.dumps(theme) + ";\n"
              "window.__payload = " + json.dumps(payload) + ";\n"
              + MEASURE_DRIVER + """
window.__run = function () {
  applyTheme(window.__theme);
  handlePayload(window.__payload, true);
  setTimeout(window.__measure, 350);
};
""")
    page = _build_page("display/display.js", theme=theme, driver=driver)
    out = run_chrome(page, window_size=(width, height), budget_ms=8000,
                     timeout=120)
    found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                       out, re.S)
    raw = json.loads(found[-1])
    return _fractions(raw["containers"], raw["stage"])


# ─── Qt surfaces: designer, preview pane, live pane ───────────────────────

_APP = None


def _qapp():
    global _APP
    from PyQt6.QtWidgets import QApplication
    from PyQt6.QtCore import Qt
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    import ui.widgets.display_view  # noqa: F401  (WebEngine pre-import)
    _APP = QApplication.instance() or QApplication(["render-parity"])
    return _APP


def _pump(ms=30):
    from PyQt6.QtTest import QTest
    QTest.qWait(ms)


def _wait_ready(view, timeout=30.0):
    import time
    deadline = time.time() + timeout
    while time.time() < deadline and not getattr(view, "_page_ready", False):
        _pump(25)
    assert getattr(view, "_page_ready", False), "preview page never loaded"


def _qt_measure(view, theme: dict, payload: dict) -> dict:
    view.display_verse({**payload, "theme_data": theme})
    _pump(400)
    box = {}
    view.page().runJavaScript(MEASURE_JS, lambda value: box.setdefault(
        "v", value))
    import time
    deadline = time.time() + 5
    while "v" not in box and time.time() < deadline:
        _pump(20)
    raw = json.loads(box["v"])
    return _fractions(raw["containers"], raw["stage"])


def measure_designer(theme: dict, payload: dict, width: int, height: int):
    from ui.tabs.theme_designer_tab import ThemeDesignerTab
    _qapp()
    tab = ThemeDesignerTab()
    tab.resize(width, height)
    tab.show()
    _pump(50)
    try:
        # The overlay reads the designer's document, so it must be the same
        # theme the payload renders (the tab otherwise opens the last one).
        tab._document.replace(theme, source=object())
        _pump(80)
        view = tab._preview._view
        _wait_ready(view)
        measured = _qt_measure(view, theme, payload)
        overlay = {}
        for box in tab._workspace._boxes():
            overlay[box.id] = [round(box.x / 1920, 5),
                              round(box.y / 1080, 5),
                              round(box.width / 1920, 5),
                              round(box.height / 1080, 5)]
        return {"containers": measured, "overlay": overlay,
                "view_size": [view.width(), view.height()]}
    finally:
        tab.close()
        _pump(30)


def measure_panes(theme: dict, payload: dict, alternate: dict | None,
                  width: int, height: int):
    from ui.panels.live_preview_panel import LivePreviewPanel
    _qapp()
    panel = LivePreviewPanel()
    panel.resize(width, height)
    panel.show()
    _pump(50)
    try:
        _wait_ready(panel.preview_view)
        _wait_ready(panel.live_view)
        preview = _qt_measure(panel.preview_view, theme, payload)
        live = _qt_measure(panel.live_view, theme, alternate or payload)
        return {"preview": preview, "live": live,
                "preview_size": [panel.preview_view.width(),
                                 panel.preview_view.height()],
                "live_size": [panel.live_view.width(),
                              panel.live_view.height()]}
    finally:
        panel.close()
        _pump(30)


# ─── diff ────────────────────────────────────────────────────────────────

def first_diff(table: dict) -> dict | None:
    """Name the first container and field that differs beyond tolerance."""
    names = list(table)
    base_name = names[0]
    base = table[base_name]
    for other_name in names[1:]:
        other = table[other_name]
        for cid in sorted(set(base) | set(other)):
            a, b = base.get(cid), other.get(cid)
            if (a is None) != (b is None):
                return {"container": cid, "field": "presence",
                        "surfaces": [base_name, other_name],
                        "values": [a is not None, b is not None]}
            if a is None:
                continue
            for field in ("rect", "lines", "font", "text", "shown"):
                va, vb = a[field], b[field]
                if field == "rect":
                    for i, (x, y) in enumerate(zip(va, vb)):
                        if abs(x - y) > TOLERANCE:
                            return {"container": cid,
                                    "field": f"rect[{i}]",
                                    "surfaces": [base_name, other_name],
                                    "values": [x, y]}
                elif field == "lines":
                    if len(va) != len(vb):
                        return {"container": cid, "field": "line count",
                                "surfaces": [base_name, other_name],
                                "values": [len(va), len(vb)]}
                    for li, (la, lb) in enumerate(zip(va, vb)):
                        for i, (x, y) in enumerate(zip(la, lb)):
                            if abs(x - y) > TOLERANCE:
                                return {"container": cid,
                                        "field": f"line[{li}][{i}]",
                                        "surfaces": [base_name, other_name],
                                        "values": [x, y]}
                elif field == "font":
                    if va is None or vb is None:
                        if va != vb:
                            return {"container": cid, "field": field,
                                    "surfaces": [base_name, other_name],
                                    "values": [va, vb]}
                    elif abs(float(va) - float(vb)) > 1:
                        return {"container": cid, "field": field,
                                "surfaces": [base_name, other_name],
                                "values": [va, vb]}
                elif va != vb:
                    return {"container": cid, "field": field,
                            "surfaces": [base_name, other_name],
                            "values": [va, vb]}
    return None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--theme", help="theme JSON (default: probe theme)")
    parser.add_argument("--kind", choices=["scripture", "decks"],
                        default="scripture")
    parser.add_argument("--payload", help="payload JSON (default: sample)")
    parser.add_argument("--json", help="write the full table here")
    parser.add_argument("--surfaces",
                        default="external,designer,preview,live",
                        help="comma separated subset")
    args = parser.parse_args(argv)

    from core.theme_schema import normalize_theme
    raw = (json.loads(Path(args.theme).read_text()) if args.theme
           else probe_theme())
    theme, _report = normalize_theme(raw, name=raw.get("name") or "parity")
    payload = (json.loads(Path(args.payload).read_text()) if args.payload
               else payload_for(args.kind))
    payload.setdefault("content_types", content_types.renderer_registry())

    wanted = [w.strip() for w in args.surfaces.split(",") if w.strip()]
    table = {}
    for label, width, height in SHAPES:
        row = {}
        if "external" in wanted:
            row["external"] = measure_external(theme, payload, width, height)
        if "designer" in wanted:
            row["designer"] = measure_designer(theme, payload, width, height)
        if "preview" in wanted or "live" in wanted:
            panes = measure_panes(theme, payload, None, width, height)
            if "preview" in wanted:
                row["preview"] = panes["preview"]
            if "live" in wanted:
                row["live"] = panes["live"]
        table[label] = row
        diff = first_diff({k: v["containers"] if isinstance(v, dict)
                           and "containers" in v else v
                           for k, v in row.items()}) if row else None
        print(f"== {label} ({width}x{height})")
        print(json.dumps(row, indent=2, sort_keys=True))
        print("   first diff:", json.dumps(diff))
    if args.json:
        Path(args.json).write_text(json.dumps(table, indent=2))
        print("wrote", args.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
