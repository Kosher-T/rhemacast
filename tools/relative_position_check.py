#!/usr/bin/env python3
"""ITEM 4: numeric visual check for relative position.

Real Theme Designer (real QWebEngine preview, real window when available),
real dropdown clicks and real Stage drags. Measures, in pixels:

* the branch frame on the overlay and the branch text on the canvas, before
  and after each of the 81 My point / Tie to pairs;
* the offset derived from pixels alone (branch point minus trunk point,
  converted to canvas units) against the X/Y shown by the live widgets;
* X/Y widget values and branch pixel position for every frame of a branch
  drag and a trunk drag, frames 0 to 9 and 30 at 60 and 30 Hz, with the lag;
* 60 idle frames with zero renderer, overlay and panel work.

Every strip is tagged ``agent_viewed: false``. Output:
``docs/screenshots/relative_position/`` and its ``measurements.json``.

    python tools/relative_position_check.py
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

from PyQt6.QtCore import QPoint, Qt  # noqa: E402
from PyQt6.QtWidgets import QApplication, QLineEdit  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)

import ui.tabs.theme_designer_tab as tabmod  # noqa: E402
from tools.visual_check import (  # noqa: E402
    _array, bbox_of_color, ensure_app, frame_wait, grab, labeled_strip,
    platform_report, pump, save_png, write_measurements)

OUT = ROOT / "docs/screenshots/relative_position"
POINTS = ("top_left", "top", "top_right", "left", "center", "right",
          "bottom_left", "bottom", "bottom_right")
SELECTION = (139, 92, 246)
BLUE = (0, 0, 255)
WRAP = "lorem ipsum dolor sit amet consectetur "


def _fractions(point):
    return {"top_left": (0, 0), "top": (0.5, 0), "top_right": (1, 0),
            "left": (0, 0.5), "center": (0.5, 0.5), "right": (1, 0.5),
            "bottom_left": (0, 1), "bottom": (0.5, 1),
            "bottom_right": (1, 1)}[point]


def ring_frame(image):
    """The selected box from the centres of its white handle fills.

    A handle is an 8 px square with a 1.5 px accent border, so its white fill
    is a small solid square centred exactly on the box edge. The extreme
    centroids are the corner handles, so min/max is the box rect. Works on a
    short box, where the ring itself is hidden behind the handles.
    """
    import numpy as np
    pixels = _array(image)
    diff = np.abs(pixels[:, :, :3].astype(int) - 255).max(axis=2)
    mask = diff <= 12
    seen = np.zeros_like(mask, dtype=bool)
    height, width = mask.shape
    centres = []
    for y in range(height):
        for x in range(width):
            if not mask[y, x] or seen[y, x]:
                continue
            stack = [(y, x)]
            seen[y, x] = True
            points = []
            while stack:
                cy, cx = stack.pop()
                points.append((cy, cx))
                for ny, nx in ((cy + 1, cx), (cy - 1, cx),
                               (cy, cx + 1), (cy, cx - 1)):
                    if (0 <= ny < height and 0 <= nx < width
                            and mask[ny, nx] and not seen[ny, nx]):
                        seen[ny, nx] = True
                        stack.append((ny, nx))
            if len(points) >= 20:
                centres.append((sum(p[1] for p in points) / len(points),
                                sum(p[0] for p in points) / len(points)))
    if len(centres) < 2:
        return None
    xs = [c[0] for c in centres]
    ys = [c[1] for c in centres]
    return (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))


def _close(first, second, tolerance=1.0):
    return (first is not None and second is not None
            and all(abs(float(a) - float(b)) <= tolerance
                    for a, b in zip(first, second)))


def _theme():
    def text(colour):
        return {"size": "40px", "min_size": "10px", "autosize": False,
                "font_family": "sans-serif", "line_height": 1.2,
                "color": colour}

    return {
        "schema_version": 2, "name": "relative", "kind": "scripture",
        "canvas": {"width": 1920, "height": 1080},
        "groups": {"verse": {}},
        "containers": [
            {"id": "verse", "label": "Verse", "type": "verse",
             "visible": True, "layer": 0, "width": 600, "height": 300,
             "position": {"mode": "canvas",
                          "canvas": {"aligned": None, "anchor": "top_left",
                                     "x": 160, "y": 140}},
             "blocks": {"text": text("#ff0000"), "body": {}}},
            {"id": "reference", "label": "Reference", "type": "reference",
             "visible": True, "layer": 1, "width": 420, "height": 120,
             "position": {"mode": "edge",
                          "edge": {"anchor": "top_left",
                                   "target": "verse",
                                   "targetPoint": "bottom_left",
                                   "x": 60, "y": 40, "unit": "px"}},
             "blocks": {"text": text("#00ff00"), "body": {}}},
            {"id": "translation", "label": "Translation",
             "type": "translation", "visible": True, "layer": 2,
             "width": 320, "height": 90,
             "position": {"mode": "edge",
                          "edge": {"anchor": "center",
                                   "target": "reference",
                                   "targetPoint": "top_right",
                                   "x": 50, "y": 30, "unit": "px"}},
             "blocks": {"text": text("#0000ff"), "body": {}}},
        ],
    }


class Ride:
    def __init__(self):
        self.tab = tabmod.ThemeDesignerTab()
        self.tab.resize(1500, 950)
        self.tab.show()
        pump(30)
        self.tab._document.replace(_theme(), source=object())
        pump(30)
        self.view = self.tab._preview._view
        deadline = time.time() + 40
        while time.time() < deadline and not self.view._page_ready:
            pump(25)
        assert self.view._page_ready, "preview page never loaded"
        self.show_text()
        self.panel = self.tab._properties_panel
        self.panel._pages.set_value("container")
        self.panel._on_page("container")
        pump(30)
        self.select("translation")

    def close(self):
        self.tab.close()
        pump(20)

    def show_text(self):
        resolved = self.tab._preview._resolved_theme(
            self.tab._document.snapshot())
        text = (WRAP * 30)[:700]
        self.view.display_verse({"action": "display", "kind": "scripture",
                                 "text": text, "reference": "John 11:35",
                                 "translation": "KJV",
                                 "theme_data": resolved})
        pump(500)

    def surface(self):
        return self.tab._workspace.canvas.surface

    def renderer(self):
        return self.tab._workspace.canvas.renderer()

    def select(self, cid):
        self.tab._workspace.set_selected(cid, emit=True)
        pump(80)

    def zoom(self):
        return self.surface().zoom()

    def text_bbox(self):
        return bbox_of_color(grab(self.renderer()), BLUE, 80)

    def xy(self):
        position = self.panel._position
        return (position["x"].numeric_value(),
                position["y"].numeric_value())

    def choose(self, key, value):
        field = self.panel._position[key]
        from PyQt6.QtTest import QTest
        QTest.mouseClick(field, Qt.MouseButton.LeftButton)
        pump(0)
        popup = field._popup
        assert popup is not None and popup.isVisible(), (
            key, field.value(), field.isVisible(), field.isEnabled())
        index = next(i for i, option in enumerate(field._options)
                     if option.value == value)
        rect = popup.view.visualRect(popup.model.index(index, 0))
        QTest.mouseClick(popup.view.viewport(), Qt.MouseButton.LeftButton,
                         pos=rect.center())
        pump(250)

    def paint_serial(self):
        from PyQt6.QtCore import QEventLoop, QTimer
        box = {}
        loop = QEventLoop()

        def cb(value):
            box["v"] = value
            loop.quit()
        self.view.page().runJavaScript("window._rcPaintSerial||0", cb)
        QTimer.singleShot(4000, loop.quit)
        loop.exec()
        return int(box.get("v") or 0)


def _point_pixel(frame, point):
    fx, fy = _fractions(point)
    return (frame[0] + fx * frame[2], frame[1] + fy * frame[3])


def _live_drag(ride, cid, dx, dy, hz):
    """Per-frame widget values, selected ring and branch text during a drag."""
    from PyQt6.QtTest import QTest
    surface = ride.surface()
    ride.select(cid)
    rect = surface._box_rect(next(b for b in ride.tab._workspace._boxes()
                                  if b.id == cid))
    start = QPoint(int(round(rect.center().x())),
                   int(round(rect.center().y())))
    wait = frame_wait(hz)
    rows, shots = [], []
    QTest.mousePress(surface, Qt.MouseButton.LeftButton, pos=start)
    pump(wait)
    previous = 0
    for index in list(range(10)) + [30]:
        pump(wait * (index - previous))
        previous = index
        if index and index <= 6:
            QTest.mouseMove(surface, start + QPoint(dx * index // 6,
                                                   dy * index // 6))
            pump(wait)
        ring = ring_frame(grab(ride.surface()))
        text = ride.text_bbox()
        x, y = ride.xy()
        rows.append({"hz": hz, "cid": cid, "frame": index, "x": x, "y": y,
                     "ring": ring, "text": text})
        shots.append((f"{cid} frame {index}", grab(ride.surface())))
    QTest.mouseRelease(surface, Qt.MouseButton.LeftButton,
                       pos=start + QPoint(dx, dy))
    pump(wait)
    strip = labeled_strip(shots, OUT / f"live_{cid}_{int(hz)}hz_strip.png",
                          title=f"live drag {cid}", cols=4)
    return rows, str(strip)


def _lag(rows, key):
    """Frames between the first widget change and the first pixel change."""
    if not rows:
        return None
    base_xy = (rows[0]["x"], rows[0]["y"])
    base_px = rows[0][key]
    xy_frame = next((r["frame"] for r in rows
                     if (r["x"], r["y"]) != base_xy), None)
    px_frame = next((r["frame"] for r in rows
                     if r[key] != base_px), None)
    if xy_frame is None or px_frame is None:
        return None
    return abs(px_frame - xy_frame)


def main() -> int:
    app = ensure_app()
    print(json.dumps(platform_report(app), indent=2))
    OUT.mkdir(parents=True, exist_ok=True)
    ride = Ride()
    rows = []
    try:
        zoom = ride.zoom()
        # The trunk frame does not move across the 81 pairs: measure once.
        ride.select("reference")
        trunk = ring_frame(grab(ride.surface()))
        ride.select("translation")
        assert trunk is not None and zoom > 0
        for my in POINTS:
            for to in POINTS:
                frame_before = ring_frame(grab(ride.surface()))
                text_before = ride.text_bbox()
                ride.choose("point", my)
                ride.choose("target_point", to)
                frame_after = ring_frame(grab(ride.surface()))
                text_after = ride.text_bbox()
                x, y = ride.xy()
                branch_point = _point_pixel(frame_after, my) \
                    if frame_after else (None, None)
                trunk_point = _point_pixel(trunk, to)
                derived = (None if branch_point[0] is None else
                           ((branch_point[0] - trunk_point[0]) / zoom,
                            (branch_point[1] - trunk_point[1]) / zoom))
                rows.append({
                    "my": my, "tie_to": to,
                    "frame_before": frame_before,
                    "frame_after": frame_after,
                    "frame_same": _close(frame_before, frame_after),
                    "text_before": text_before,
                    "text_after": text_after,
                    "text_same": _close(text_before, text_after),
                    "widget_xy": (x, y),
                    "derived_xy": derived,
                    "offset_canvas": (None if derived[0] is None else
                                      (derived[0] - x, derived[1] - y)),
                    # The 1 px tolerance is a pixel tolerance: handle
                    # centroids quantise to 0.5 screen px, which is 2.6 canvas
                    # units at this zoom, so compare back in screen px.
                    "offset_ok": derived[0] is not None
                    and abs(derived[0] - x) * zoom <= 1
                    and abs(derived[1] - y) * zoom <= 1,
                })
                rows[-1]["ok"] = (rows[-1]["frame_same"]
                                 and rows[-1]["text_same"]
                                 and rows[-1]["offset_ok"])

        # One sample pair of Position panel screenshots.
        ride.choose("point", "center")
        ride.choose("target_point", "center")
        before_png = save_png(ride.panel.grab().toImage(),
                              OUT / "panel_center_before.png")
        ride.choose("point", "top_left")
        ride.choose("target_point", "top_left")
        after_png = save_png(ride.panel.grab().toImage(),
                             OUT / "panel_top_left_after.png")

        live = {}
        for hz in (60, 30):
            for cid, dx, dy in (("translation", 30, 20),
                               ("reference", 30, 20)):
                frames, strip = _live_drag(ride, cid, dx, dy, hz)
                live[f"{cid}@{hz}"] = {
                    "frames": frames, "strip": strip,
                    "lag_ring": _lag(frames, "ring"),
                    "lag_text": _lag(frames, "text")}

        serial = ride.paint_serial()
        revision = ride.tab._document.revision
        updates = ride.tab._workspace._overlay_update_count
        for _ in range(60):
            pump(frame_wait(60))
        idle = {"paint_delta": ride.paint_serial() - serial,
                "revision_delta": ride.tab._document.revision - revision,
                "overlay_delta": ride.tab._workspace._overlay_update_count
                - updates}
        all_rows = rows + [
            {"check": "panel_before", "path": str(before_png), "ok": True},
            {"check": "panel_after", "path": str(after_png), "ok": True},
            {"check": "idle", "ok": idle["paint_delta"] == 0
             and idle["revision_delta"] == 0 and idle["overlay_delta"] == 0,
             "idle": idle},
        ]
        for key, value in live.items():
            all_rows.append({"check": f"live {key}",
                             "lag_ring": value["lag_ring"],
                             "lag_text": value["lag_text"],
                             "strip": value["strip"],
                             "ok": value["lag_ring"] is not None
                             and value["lag_ring"] <= 1})
        path = write_measurements(OUT / "measurements.json", all_rows)

        print(f"\nzoom {zoom:.4f}  trunk frame {trunk}")
        print("\n81 rows: my point -> tie to | frame same | text same | "
              "derived X/Y vs widget X/Y")
        for row in rows:
            print(f"{row['my']:>12} -> {row['tie_to']:<12} "
                  f"frame={str(row['frame_same']):<5} "
                  f"text={str(row['text_same']):<5} "
                  f"derived={tuple(round(v, 2) for v in row['derived_xy'])} "
                  f"widget={tuple(round(v, 2) for v in row['widget_xy'])} "
                  f"px={tuple(round(v, 2) for v in row['offset_canvas'])} "
                  f"{'PASS' if row['offset_ok'] else 'FAIL'}")
        print(f"\npanel {before_png}\npanel {after_png}")
        for key, value in live.items():
            print(f"live {key}: ring lag {value['lag_ring']} "
                  f"text lag {value['lag_text']} strip {value['strip']}")
        print(f"idle {idle}")
        print(f"measurements {path}")
        ok = (all(r["frame_same"] and r["text_same"] and r["offset_ok"]
                  for r in rows)
              and all(v["lag_ring"] is not None and v["lag_ring"] <= 1
                      for v in live.values())
              and idle["paint_delta"] == 0 and idle["revision_delta"] == 0
              and idle["overlay_delta"] == 0)
        print("RESULT", "PASS" if ok else "FAIL")
        return 0 if ok else 1
    finally:
        ride.close()


if __name__ == "__main__":
    raise SystemExit(main())
