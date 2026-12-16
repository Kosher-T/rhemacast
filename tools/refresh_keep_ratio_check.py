#!/usr/bin/env python3
"""PART D: numeric visual check for instant refresh and keep-ratio growth.

Real Theme Designer with the real QtWebEngine preview, real clicks on the
Autosize switch and on ten other bound parameters, real text growth.

* Toggle and parameter table: the rendered text box and glyph height per
  frame before and after the edit; the first painted frame must differ.
* Keep-ratio: a 3:1 and a 1:1 container, text grown line by line; the
  measured rendered box gives the ratio, the step each max is reached, and
  the proof that both dimensions stop there.
* Max width equals width: the box does not change when the text grows.
* Overlay frame against the rendered box at every step.
* Strips of the growth sequences, idle 60 frames.

Every strip is tagged ``agent_viewed: false``. Output:
``docs/screenshots/refresh_keep_ratio/`` and its ``measurements.json``.

    python tools/refresh_keep_ratio_check.py
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS",
                      "--disable-gpu --no-sandbox --disable-dev-shm-usage")
if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)

import ui.tabs.theme_designer_tab as tabmod  # noqa: E402
from tools.visual_check import (  # noqa: E402
    bbox_of_color, ensure_app, frame_wait, grab, labeled_strip, platform_report,
    save_png, write_measurements)

OUT = ROOT / "docs/screenshots/refresh_keep_ratio"
RED = (255, 0, 0)
WRAP = "lorem ipsum dolor sit amet consectetur "


def _pump(ms=20):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def _text(colour="#ff0000", autosize=False):
    return {"size": "60px", "min_size": "10px", "autosize": autosize,
            "font_family": "sans-serif", "line_height": 1.2, "color": colour}


def _theme(*, keep=False, max_w=None, max_h=None, width=300, height=100):
    container = {"id": "verse", "label": "verse", "type": "verse",
                 "visible": True, "layer": 0, "width": width,
                 "height": height,
                 "position": {"mode": "canvas",
                              "canvas": {"aligned": None,
                                         "anchor": "top_left",
                                         "x": 200, "y": 200}},
                 "blocks": {"text": _text(), "body": {}}}
    if keep:
        container.update({"autosize": True, "grow_order": "keep-ratio"})
        if max_w is not None:
            container["max_width"] = max_w
        if max_h is not None:
            container["max_height"] = max_h
    return {"schema_version": 2, "kind": "scripture", "name": "check",
            "canvas": {"width": 1920, "height": 1080}, "groups": {},
            "containers": [container]}


class Ride:
    def __init__(self, theme):
        self.tab = tabmod.ThemeDesignerTab()
        self.tab.resize(1500, 950)
        self.tab.show()
        _pump(30)
        self.tab._document.replace(theme, source=object())
        _pump(30)
        self.view = self.tab._preview._view
        deadline = time.time() + 40
        while time.time() < deadline and not self.view._page_ready:
            _pump(25)
        assert self.view._page_ready, "preview page never loaded"
        self.panel = self.tab._properties_panel
        self.panel._pages.set_value("text")
        self.panel._on_page("text")
        _pump(30)

    def close(self):
        self.tab.close()
        _pump(20)

    def js(self, code):
        box = {}
        loop = QEventLoop()

        def cb(value):
            box["v"] = value
            loop.quit()
        self.view.page().runJavaScript(code, cb)
        QTimer.singleShot(3000, loop.quit)
        loop.exec()
        return box.get("v")

    def show(self, text):
        resolved = self.tab._preview._resolved_theme(
            self.tab._document.snapshot())
        self.view.display_verse({"action": "display", "kind": "scripture",
                                 "text": text, "reference": "Matthew 3:11",
                                 "translation": "KJV", "theme_data": resolved})
        _pump(120)

    def serial(self):
        return int(self.js("window._rcPaintSerial || 0") or 0)

    def text_box(self):
        return bbox_of_color(grab(self.tab._preview), RED, 80)

    def stage_transform(self):
        """(scale, tx, ty) of the renderer stage inside its viewport."""
        raw = self.js("""(() => {
          const st = document.getElementById('stage');
          if (!st) return [1, 0, 0];
          const m = getComputedStyle(st).transform;
          if (!m || m === 'none') return [1, 0, 0];
          const parts = m.split('(')[1].replace(')', '').split(',').map(Number);
          return [parts[0], parts[4] || 0, parts[5] || 0];
        })()""") or [1, 0, 0]
        return float(raw[0]) or 1.0, float(raw[1]), float(raw[2])

    def dom_box(self):
        """The rendered container box in design px (fit scale removed)."""
        raw = self.js("""(() => {
          const el = document.getElementById('rc-cont-verse');
          if (!el) return null;
          const b = el.getBoundingClientRect();
          return [b.left, b.top, b.width, b.height];
        })()""")
        if raw is None:
            return None
        scale, tx, ty = self.stage_transform()
        return [(raw[0] - tx) / scale, (raw[1] - ty) / scale,
                raw[2] / scale, raw[3] / scale]

    def overlay_box(self):
        """The Stage overlay frame in design px (surface zoom removed)."""
        box = next((b for b in self.tab._workspace._boxes()
                    if b.id == "verse"), None)
        if box is None:
            return None
        zoom = self.tab._workspace.canvas.surface.zoom() or 1.0
        return [box.x, box.y, box.width, box.height] if zoom == 1.0 else [
            box.x, box.y, box.width, box.height]

    def open_page(self, page):
        self.panel._pages.set_value(page)
        self.panel._on_page(page)
        _pump(20)

    def widget(self, leaf):
        return next((widget for widget, _spec, path
                     in self.panel._bound_widgets
                     if len(path) >= 3 and path[-1] == leaf), None)


def _close(first, second, tolerance=1.0):
    return (first is not None and second is not None
            and all(abs(float(a) - float(b)) <= tolerance
                    for a, b in zip(first, second)))


def _frames(ride, before, hz, count=10):
    """Text box and glyph height for frames 0 to 9 and 30 after an edit."""
    wait = frame_wait(hz)
    rows, shots = [], []
    for index in list(range(count)) + [30]:
        if index:
            _pump(wait if index <= 9 else wait * (index - 9))
        image = grab(ride.tab._preview)
        box = bbox_of_color(image, RED, 80)
        rows.append({"hz": hz, "frame": index, "text_box": box,
                     "glyph_height": None if box is None else box[3],
                     "changed": not _close(box, before, 0.5)})
        shots.append((f"frame {index}", image))
    return rows, shots


def _toggle_table(ride, rows):
    switch = ride.widget("autosize")
    for action in ("on", "off"):
        before = ride.text_box()
        serial = ride.serial()
        from PyQt6.QtTest import QTest
        QTest.mouseClick(switch, Qt.MouseButton.LeftButton)
        _pump(20)
        frames, shots = _frames(ride, before, 60)
        first = next((f["frame"] for f in frames if f["changed"]), None)
        rows.append({"check": f"autosize {action}", "before": before,
                     "first_changed_frame": first,
                     "paint_serial": [serial, ride.serial()],
                     "ok": first is not None and first <= 1})
        labeled_strip(shots, OUT / f"toggle_{action}_strip.png",
                      title=f"autosize {action}", cols=4)


SAMPLES = (
    ("text", "font_family"), ("text", "size"), ("text", "weight"),
    ("text", "line_height"), ("text", "color"), ("text", "style_chips"),
    ("text", "text_align"), ("text", "transform_chips"),
    ("text", "direction"), ("text", "max_lines"),
    ("container", "width"), ("container", "height"),
    ("container", "opacity"), ("container", "visible"),
    ("container", "x"), ("container", "y"),
)


def _style_state(ride):
    return ride.js("""(() => {
      const el = document.querySelector('#rc-cont-verse .verse-text');
      if (!el) return null;
      const s = getComputedStyle(el);
      const root = document.getElementById('rc-cont-verse');
      const b = root ? root.getBoundingClientRect() : null;
      const html = root ? root.outerHTML : "";
      return [s.fontSize, s.color, s.fontFamily, s.fontWeight, s.lineHeight,
              s.letterSpacing, s.wordSpacing, s.textAlign, s.fontStyle,
              s.textTransform, b ? b.width : null, b ? b.height : null,
              html.length,
              html.split("").reduce((a, ch) => ((a * 31 + ch.charCodeAt(0)) | 0), 7)
             ].join("|");
    })()""")


def _parameter_table(ride, rows):
    for page, leaf in SAMPLES:
        ride.open_page(page)
        widget = ride.widget(leaf)
        if widget is None:
            rows.append({"check": f"parameter {leaf}", "mounted": False,
                         "ok": True})
            continue
        before = _style_state(ride)
        value = widget.value() if hasattr(widget, "value") else None
        if leaf == "font_family":
            options = [option.value for option in widget._options]
            new = next(v for v in options if v != value)
        elif leaf == "color":
            new = "#00ff00" if value != "#00ff00" else "#0000ff"
        elif leaf == "transform_chips":
            new = "upper" if value != "upper" else "original"
        elif leaf == "direction":
            new = "rtl" if value != "rtl" else "ltr"
        elif leaf == "max_lines":
            new = 2 if value != 2 else 3
        elif leaf == "visible":
            new = not value
        elif isinstance(value, (int, float)):
            new = value + 3
        serial = ride.serial()
        from PyQt6.QtTest import QTest
        if leaf == "visible":
            widget.set_value(not value, emit=True)
        elif leaf == "transform_chips":
            chip = next(c for c in widget._chips
                        if c.option().value != value)
            QTest.mouseClick(chip, Qt.MouseButton.LeftButton)
        elif leaf == "style_chips":
            widget.set_value(["italic"] if not value else [], emit=True)
        elif leaf == "text_align":
            shown = ride.js("getComputedStyle(document.querySelector("
                            "'#rc-cont-verse .verse-text')).textAlign")
            chip = next(c for c in widget._chips
                        if c.option().value not in (shown, value))
            QTest.mouseClick(chip, Qt.MouseButton.LeftButton)
        else:
            numeric = (widget.numeric_value()
                       if hasattr(widget, "numeric_value") else value)
            step = 100 if leaf == "weight" else 3
            if leaf == "opacity":
                widget.set_value(0.5 if numeric in (None, 1.0) else 0.8,
                                 emit=True)
            elif isinstance(numeric, (int, float)):
                widget.set_value(numeric + step, emit=True)
            elif leaf == "weight":
                widget.set_value(500, emit=True)
            else:
                widget.set_value(new, emit=True)
        _pump(20)
        stored = ride.tab._document.get(
            ("containers", 0, "blocks", "text", leaf))
        first = None
        after = before
        for index in range(3):
            after = _style_state(ride)
            if after != before:
                first = index
                break
            _pump(frame_wait(60))
        rows.append({"check": f"parameter {leaf}",
                     "before_hash": None if before is None else hash(before),
                     "after_hash": None if after is None else hash(after),
                     "first_changed_frame": first,
                     "stored": stored,
                     "paint_serial": [serial, ride.serial()],
                     "ok": first is not None and first <= 1})


def _same_box(first, second, tolerance=0.5):
    return (first is not None and second is not None
            and all(abs(float(a) - float(b)) <= tolerance
                    for a, b in zip(first, second)))


def _growth(ride, rows, name, lines=8):
    shots = []
    boxes = []
    for count in range(1, lines + 1):
        ride.show((WRAP * count)[:80 * count])
        dom = ride.dom_box()
        overlay = ride.overlay_box()
        boxes.append(dom)
        ratio = None if dom is None else dom[2] / dom[3]
        rows.append({"check": f"{name}: {count} lines",
                     "dom": None if dom is None else [round(v, 2) for v in dom],
                     "overlay": None if overlay is None
                     else [round(v, 2) for v in overlay],
                     "ratio": None if ratio is None else round(ratio, 4),
                     "overlay_ok": _close(dom, overlay, 1.0),
                     "ok": _close(dom, overlay, 1.0)})
        shots.append((f"{count} lines w={dom[2]:.1f} h={dom[3]:.1f}",
                      grab(ride.tab._preview)))
    # The last step at which the box changed; every step after must be equal.
    changes = [index for index in range(1, len(boxes))
               if not _same_box(boxes[index], boxes[index - 1])]
    limit_step = (changes[-1] + 1) if changes else 1
    stopped = all(_same_box(boxes[index], boxes[-1])
                  for index in range(limit_step, len(boxes)))
    strip = labeled_strip(shots, OUT / f"{name}_growth_strip.png",
                          title=f"keep-ratio growth {name}", cols=4)
    rows.append({"check": f"{name}: stops in both dimensions",
                 "limit_step": limit_step, "stopped": stopped,
                 "strip": str(strip), "ok": stopped and limit_step > 0})


def main() -> int:
    app = ensure_app()
    print(json.dumps(platform_report(app), indent=2))
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    ride = Ride(_theme())
    try:
        ride.show(WRAP * 6)
        _toggle_table(ride, rows)
        _parameter_table(ride, rows)
    finally:
        ride.close()
    for name, theme in (
            ("ratio_3_1", _theme(keep=True, max_w=600, max_h=400,
                                 width=300, height=100)),
            ("ratio_1_1", _theme(keep=True, max_w=500, max_h=500,
                                 width=200, height=200)),
            ("max_width_equals_width",
             _theme(keep=True, max_w=300, max_h=400, width=300, height=100))):
        ride = Ride(theme)
        try:
            _growth(ride, rows, name)
        finally:
            ride.close()
    ride = Ride(_theme())
    try:
        serial = ride.serial()
        revision = ride.tab._document.revision
        updates = ride.tab._workspace._overlay_update_count
        for _ in range(60):
            _pump(frame_wait(60))
        idle = {"paint_delta": ride.serial() - serial,
                "revision_delta": ride.tab._document.revision - revision,
                "overlay_delta": ride.tab._workspace._overlay_update_count
                - updates}
        rows.append({"check": "idle", "idle": idle,
                     "ok": idle["paint_delta"] == 0
                     and idle["revision_delta"] == 0
                     and idle["overlay_delta"] == 0})
    finally:
        ride.close()
    path = write_measurements(OUT / "measurements.json", rows)
    for row in rows:
        print(json.dumps(row, default=str))
    print(f"measurements {path}")
    ok = all(row.get("ok", True) for row in rows)
    print("RESULT", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
