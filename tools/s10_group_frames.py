#!/usr/bin/env python3
"""S10 B4: group frame follows rendered member growth at 60 Hz and 30 Hz.

Runs the production ThemeDesignerTab with a real QWebEngine preview. A text
change grows or shrinks an autosized member; every frame records the rendered
group frame (`#rc-group-frame-*`), the overlay group box (`_group_scene`), the
stored height, the paint serial and the fit-search count. The overlay must
show the rendered frame by the gate frame (2 at 60 Hz, 3 at 30 Hz) and must
settle there; stored values never move.

`python tools/s10_group_frames.py`
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS",
                      "--disable-gpu --no-sandbox --disable-dev-shm-usage")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtGui import QColor, QFont, QImage, QPainter  # noqa: E402

from PyQt6.QtWidgets import QApplication  # noqa: E402

from tools.frame_capture import Ride, pump, text_of  # noqa: E402

SHOTS = ROOT / "docs/screenshots/s10"
FRAMES = 10
SETTLE = 30


def _container(cid, kind, layer, *, size=None, height=150, autosize=False,
               target=None, target_kind="container", group_tie=False):
    c = {"id": cid, "label": cid, "type": kind, "visible": True,
         "layer": layer}
    if size is not None:
        c["width"] = size
    else:
        c["width"] = 400
    c["height"] = height
    if autosize:
        c["autosize"] = True
        c["max_height"] = 500
    if target is None:
        c["position"] = {"mode": "canvas", "anchor": "top_left",
                         "canvas": {"x": 0, "y": 0}}
    else:
        c["position"] = {"mode": "edge", "anchor": "top",
                         "edge": {"anchor": "top", "target": target,
                                  "targetPoint": "bottom",
                                  "targetKind": target_kind,
                                  "x": 0, "y": 0, "unit": "px"}}
    if kind == "verse":
        c["blocks"] = {"text": {"size": "60px", "min_size": "20px",
                                "autosize": True}, "body": {}}
    else:
        # One content type per container: the block is always `text`.
        c["blocks"] = {"text": {"size": "20px", "min_size": "12px",
                                "autosize": True}, "body": {}}
    return c


def group_theme(*, nested=False, group_tie=False):
    containers = [
        _container("c1", "verse", 0, height=150, autosize=True),
        _container("c2", "reference", 1, height=100, target="c1"),
    ]
    groups = {"c1": {"padding": 0, "fill": "#ffffff"}}
    if nested:
        containers[1] = _container("c2", "reference", 1, height=80,
                                   autosize=True, target="c1")
        containers.append(_container("c3", "reference", 2, height=60,
                                     target="c2"))
        groups["c2"] = {"padding": 2, "fill": "#ffffff"}
    if group_tie:
        containers.append(_container("c3", "reference", 2, height=40,
                                     target="c1", target_kind="group"))
        groups["c1"] = {"padding": 2, "fill": "#ffffff"}
    return {"schema_version": 2, "name": "s10b4", "kind": "scripture",
            "canvas": {"width": 800, "height": 600}, "groups": groups,
            "containers": containers}


class GroupRide(Ride):
    def __init__(self, data):
        super().__init__(data)

    def group_dom(self, trunk):
        raw = self.js("""(function(){
          const el = document.getElementById('rc-group-frame-%s');
          if (!el) return JSON.stringify(null);
          const b = el.getBoundingClientRect();
          return JSON.stringify({h: el.clientHeight, top: el.offsetTop,
                                 rect_h: b ? b.height : null});
        })()""" % trunk)
        return json.loads(raw) if raw else None

    def group_overlay(self, trunk):
        scene = self.tab._workspace._group_scene()
        group = scene.get(trunk)
        return group["rect"] if group else None

    def group_stored(self):
        return self.tab._document.get(("containers", 0, "height"))

    def serif(self):
        raw = self.js("""JSON.stringify({
          serial: (window._rcPaintSerial || 0),
          fits: (window._rcFitSearchCount || 0)})""")
        return json.loads(raw) if raw else {}


def record(ride, index, trunk, shots):
    dom = ride.group_dom(trunk)
    overlay = ride.group_overlay(trunk)
    if index in (0, 1, 2, 5, 9, SETTLE):
        shots.append((index, ride.tab._workspace.canvas.grab().toImage().copy()))
    return {"i": index, "stored": ride.group_stored(),
            "dom": (dom or {}).get("h"),
            "dom_top": (dom or {}).get("top"),
            "overlay": None if overlay is None else round(
                float(overlay["height"]), 2),
            "over_top": None if overlay is None else round(
                float(overlay["y"]), 2)}


def make_strip(shots, name, hz):
    cols = 4
    cell_w, cell_h = 320, 240
    rows = (len(shots) + cols - 1) // cols
    sheet = QImage(cols * cell_w, rows * (cell_h + 18),
                   QImage.Format.Format_RGB32)
    sheet.fill(QColor("#101014"))
    painter = QPainter(sheet)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.setPen(QColor("#ffffff"))
    painter.setFont(QFont("Sans Serif", 10))
    for n, (index, img) in enumerate(shots):
        x = (n % cols) * cell_w
        y = (n // cols) * (cell_h + 18)
        scaled = img.scaled(cell_w, cell_h, Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation)
        painter.drawImage(x, y + 18, scaled)
        painter.drawText(x + 6, y + 14, f"frame {index}")
    painter.end()
    path = SHOTS / f"{name}_{hz}hz_strip.png"
    sheet.save(str(path))
    return path


def frame_table(ride, name, *, hz, trunk, action, rules, baseline=None):
    period = int(1000 / hz)
    before = record(ride, -1, trunk, [])
    action()
    rows, shots = [], []
    for i in range(FRAMES):
        if i:
            pump(period)
        ride.tab._preview.request_grown_rects()
        pump(max(1, period // 2))
        rows.append(record(ride, i, trunk, shots))
    for _ in range(SETTLE - FRAMES + 1):
        pump(period)
    rows.append(record(ride, SETTLE, trunk, shots))
    strip = make_strip(shots, name, hz)
    print(f"\n{name} @ {hz} Hz   ({strip.name})")
    print(f"{'frame':>5} {'stored':>7} {'dom':>6} {'dom_top':>8} "
          f"{'overlay':>8} {'over_top':>9}")
    for row in rows:
        print(f"{row['i']:>5} {row['stored']:>7} {str(row['dom']):>6} "
              f"{str(row['dom_top']):>8} {str(row['overlay']):>8} "
              f"{str(row['over_top']):>9}")
    checks = []
    settle = rows[-1]
    gate = 2 if hz == 60 else 3
    gate_row = rows[min(gate, len(rows) - 1)]
    checks.append(("L1 by frame %d dom=overlay" % gate,
                   abs((gate_row["dom"] or 0)
                       - (gate_row["overlay"] or 0)) <= 0.5))
    checks.append(("L2 settle dom=overlay=frame 9",
                   abs((settle["dom"] or 0) - (settle["overlay"] or 0)) <= 0.5
                   and abs((settle["dom"] or 0)
                           - (rows[9]["dom"] or 0)) <= 0.5))
    checks.append(("stored never changes",
                   len({r["stored"] for r in rows}) == 1))
    heights = [r["overlay"] for r in rows]
    if rules == "grow":
        checks.append(("overlay monotonic",
                       all(b >= a for a, b in zip(heights, heights[1:]))))
        checks.append(("grew by more than 1 px",
                       (settle["overlay"] or 0)
                       - (before["overlay"] or 0) > 1.0))
    elif rules == "shrink":
        checks.append(("overlay monotonic down",
                       all(b <= a for a, b in zip(heights, heights[1:]))))
        checks.append(("restored to the pre-growth frame",
                       abs((settle["overlay"] or 0)
                           - (baseline if baseline is not None
                              else (before["overlay"] or 0))) <= 2.0))
    for label, value in checks:
        print(("PASS " if value else "FAIL ") + label)
    return rows, all(v for _l, v in checks)


def idle_run(ride, *, hz):
    period = int(1000 / hz)
    before = ride.serif()
    updates = ride.tab._workspace._overlay_update_count
    heights = []
    for _ in range(60):
        pump(period)
        heights.append(ride.group_overlay("c1")["height"])
    after = ride.serif()
    moved = len({round(h, 3) for h in heights}) > 1
    ok = (after.get("serial") == before.get("serial")
          and after.get("fits") == before.get("fits")
          and ride.tab._workspace._overlay_update_count == updates
          and not moved)
    print(f"\nIDLE 60 frames @ {hz} Hz: serial {before.get('serial')} -> "
          f"{after.get('serial')}, fits {before.get('fits')} -> "
          f"{after.get('fits')}, overlay updates "
          f"{ride.tab._workspace._overlay_update_count - updates}, "
          f"group height stable {not moved} "
          f"{'PASS' if ok else 'FAIL'}")
    return ok


def main() -> int:
    app = QApplication([sys.argv[0]])
    results = {}
    long_text = text_of(600)
    short_text = text_of(30)

    # Grow and shrink a two member group at both refresh rates.
    for hz in (60, 30):
        r = GroupRide(group_theme())
        r.show(short_text)
        rows, ok = frame_table(
            r, "b4_grow", hz=hz, trunk="c1",
            action=lambda: r.show(long_text, wait=False), rules="grow")
        results[f"grow_{hz}"] = ok
        results[f"idle_{hz}"] = idle_run(r, hz=hz)
        r.close()

        r = GroupRide(group_theme())
        r.show(short_text)
        short_height = r.group_overlay("c1")["height"]
        r.show(long_text)
        pump(300)
        rows, ok = frame_table(
            r, "b4_shrink", hz=hz, trunk="c1",
            action=lambda: r.show(short_text, wait=False), rules="shrink",
            baseline=short_height)
        results[f"shrink_{hz}"] = ok
        r.close()

    # Nested: c1 grows, c2's own frame and the outer frame both follow.
    for hz in (60, 30):
        r = GroupRide(group_theme(nested=True))
        r.show(short_text)
        rows, ok = frame_table(
            r, "b4_nested", hz=hz, trunk="c1",
            action=lambda: r.show(long_text, wait=False), rules="grow")
        results[f"nested_{hz}"] = ok
        r.close()

    # A member tied to the group bottom follows the grown bottom.
    for hz in (60, 30):
        r = GroupRide(group_theme(group_tie=True))
        r.show(short_text)
        rows, ok = frame_table(
            r, "b4_tie_group", hz=hz, trunk="c1",
            action=lambda: r.show(long_text, wait=False), rules="grow")
        tied = r.group_dom("c1")
        results[f"tie_group_{hz}"] = ok and bool(tied)
        r.close()

    print("\nRESULTS " + json.dumps(results, indent=2))
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
