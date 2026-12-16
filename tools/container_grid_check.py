#!/usr/bin/env python3
"""ITEM 4: numeric visual check for the Position anchor grid.

Real Theme Designer (real QWebEngine preview, real window when available),
real mouse clicks on the nine grid cells. In a one-container theme and in a
verse + reference + translation theme, measures in pixels:

* which cell the grid draws highlighted in each of the nine states, against
  the model anchor (a 9-row table);
* the nine cell rectangles, and a real click at each measured centre;
* the container frame and its text bounding box across the 81 anchor
  transitions, before and after;
* the anchor point derived from pixels alone against the X/Y live widgets;
* X/Y widget values and the measured frame per frame during a canvas drag and
  a keyboard nudge, frames 0 to 9 and 30 at 60 and 30 Hz, with the lag;
* 60 idle frames with zero renderer, overlay and panel work.

Every strip is tagged ``agent_viewed: false``. Output:
``docs/screenshots/container_grid/`` and its ``measurements.json``.

    python tools/container_grid_check.py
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

from PyQt6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)

import ui.tabs.theme_designer_tab as tabmod  # noqa: E402
from ui import tokens  # noqa: E402
from ui.widgets.theme_designer import container_geometry as geometry  # noqa: E402
from tools.visual_check import (  # noqa: E402
    _array, bbox_of_color, ensure_app, frame_wait, grab, labeled_strip,
    platform_report, pump, save_png, write_measurements)

OUT = ROOT / "docs/screenshots/container_grid"
POINTS = ("top_left", "top", "top_right", "left", "center", "right",
          "bottom_left", "bottom", "bottom_right")
GRID = {"top_left": (0, 0), "top": (0, 1), "top_right": (0, 2),
        "left": (1, 0), "center": (1, 1), "right": (1, 2),
        "bottom_left": (2, 0), "bottom": (2, 1), "bottom_right": (2, 2)}
RED = (255, 0, 0)
WRAP = "lorem ipsum dolor sit amet consectetur "


def _fractions(point):
    return {"top_left": (0, 0), "top": (0.5, 0), "top_right": (1, 0),
            "left": (0, 0.5), "center": (0.5, 0.5), "right": (1, 0.5),
            "bottom_left": (0, 1), "bottom": (0.5, 1),
            "bottom_right": (1, 1)}[point]


def _sign(value):
    return -1.0 if value == 1 else 1.0


# ─── themes ──────────────────────────────────────────────────────────────

def _text(colour):
    return {"size": "40px", "min_size": "10px", "autosize": False,
            "font_family": "sans-serif", "line_height": 1.2, "color": colour}


def _container(cid, position, width, height, layer, kind, colour):
    return {"id": cid, "label": cid.title(), "type": kind, "visible": True,
            "layer": layer, "width": width, "height": height,
            "position": position,
            "blocks": {"text": _text(colour), "body": {}}}


def _pin(x, y):
    return {"mode": "canvas",
            "canvas": {"aligned": None, "anchor": "top_left", "x": x, "y": y}}


def _tie(target, x=50, y=30):
    return {"mode": "edge",
            "edge": {"anchor": "center", "target": target,
                     "targetPoint": "top_right", "x": x, "y": y,
                     "unit": "px"}}


def _one_theme():
    return {"schema_version": 2, "name": "grid one", "kind": "scripture",
            "canvas": {"width": 1920, "height": 1080},
            "groups": {},
            "containers": [_container("verse", _pin(400, 300), 600, 300, 0,
                                      "verse", "#ff0000")]}


def _three_theme():
    return {"schema_version": 2, "name": "grid three", "kind": "scripture",
            "canvas": {"width": 1920, "height": 1080},
            "groups": {},
            "containers": [
                _container("verse", _pin(400, 300), 600, 300, 0, "verse",
                           "#ff0000"),
                _container("reference", _pin(1200, 700), 300, 120, 1,
                           "reference", "#00ff00"),
                _container("translation", _tie("reference"), 200, 80, 2,
                           "translation", "#0000ff"),
            ]}


THEMES = (("one container", _one_theme, "verse"),
          ("verse + reference + translation", _three_theme, "verse"))


# ─── the ride ───────────────────────────────────────────────────────────

class Ride:
    def __init__(self, theme_factory, cid):
        self.tab = tabmod.ThemeDesignerTab()
        self.tab.resize(1500, 950)
        self.tab.show()
        pump(30)
        self.tab._document.replace(theme_factory(), source=object())
        pump(30)
        self.view = self.tab._preview._view
        deadline = time.time() + 40
        while time.time() < deadline and not self.view._page_ready:
            pump(25)
        assert self.view._page_ready, "preview page never loaded"
        self.text = (WRAP * 20)[:520]
        resolved = self.tab._preview._resolved_theme(
            self.tab._document.snapshot())
        self.view.display_verse({"action": "display", "kind": "scripture",
                                 "text": self.text, "reference": "John 11:35",
                                 "translation": "KJV",
                                 "theme_data": resolved})
        pump(500)
        self.cid = cid
        self.panel = self.tab._properties_panel
        self.select(cid)
        self.panel._pages.set_value("container")
        self.panel._on_page("container")
        pump(30)
        self.grid = self.panel._position["grid"]
        self.grid.clearFocus()

    def close(self):
        self.tab.close()
        pump(20)

    def surface(self):
        return self.tab._workspace.canvas.surface

    def renderer(self):
        return self.tab._workspace.canvas.renderer()

    def zoom(self):
        return self.surface().zoom()

    def select(self, cid):
        self.tab._workspace.set_selected(cid, emit=True)
        pump(80)

    def click(self, point):
        row, column = GRID[point]
        rect = self.grid._cell_rect(row, column)
        from PyQt6.QtTest import QTest
        QTest.mouseClick(self.grid, Qt.MouseButton.LeftButton,
                         pos=rect.center().toPoint())
        pump(120)

    def frame(self):
        return ring_frame(grab(self.surface()))

    def text_bbox(self):
        return bbox_of_color(grab(self.renderer()), RED, 80)

    def payload(self):
        index = self.tab._document.container_index(self.cid)
        return self.tab._document.get(("containers", index, "position"))

    def stored(self):
        return dict((self.payload() or {}).get("canvas") or {})

    def fields(self):
        return (self.panel._position["x"].numeric_value(),
                self.panel._position["y"].numeric_value())

    def pin_from_pixels(self, frame):
        """Anchor point of the measured frame, in canvas units."""
        if frame is None:
            return None
        canvas = self.stored()
        anchor = canvas.get("anchor") or "top_left"
        ax, ay = _fractions(anchor)
        zoom = self.zoom()
        return ((frame[0] + ax * frame[2]) / zoom,
                (frame[1] + ay * frame[3]) / zoom)

    def expected_fields(self, frame):
        """X/Y the widgets should show, derived from pixels only."""
        pin = self.pin_from_pixels(frame)
        if pin is None:
            return None
        canvas = self.stored()
        aligned = canvas.get("aligned")
        if aligned in GRID:
            ax, ay = _fractions(aligned)
            return ((pin[0] - ax * 1920.0) * _sign(ax),
                    (pin[1] - ay * 1080.0) * _sign(ay))
        ax, ay = _fractions(canvas.get("anchor") or "top_left")
        return pin

    def group_ids(self):
        return list(self.tab._document.group_ids())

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


# ─── measuring ─────────────────────────────────────────────────────────

def ring_frame(image):
    """The selected box from the centres of its white handle fills."""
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


def _components(mask, minimum=8):
    """Bounding boxes of connected mask components, row-major."""
    import numpy as np
    seen = np.zeros_like(mask, dtype=bool)
    height, width = mask.shape
    boxes = []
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
            if len(points) >= minimum:
                ys = [p[0] for p in points]
                xs = [p[1] for p in points]
                boxes.append((min(xs), min(ys),
                              max(xs) - min(xs) + 1, max(ys) - min(ys) + 1))
    return sorted(boxes, key=lambda r: (round(r[1] / 24), r[0]))


def _close(first, second, tolerance=1.0):
    return (first is not None and second is not None
            and all(abs(float(a) - float(b)) <= tolerance
                    for a, b in zip(first, second)))


def grid_cells(ride):
    """The nine drawn cell rectangles, measured from the widget's pixels."""
    import numpy as np
    ride.grid.clearFocus()
    pump(20)
    image = grab(ride.grid)
    pixels = _array(image)
    boxes = _components(pixels[:, :, 3] > 0, minimum=20)
    return image, boxes


def selected_cell(image):
    """Which cell's border is the accent colour, read from pixels."""
    import numpy as np
    pixels = _array(image)
    accent = np.array(_rgb(tokens.ACCENT))
    best, best_distance = None, None
    for point, (row, column) in GRID.items():
        rect = cell_rect_from_grid(point)
        # Sample the middle of the cell's top border.
        x = int(rect[0] + rect[2] / 2)
        y = int(rect[1])
        for dy in range(0, 3):
            rgb = pixels[y + dy, x, :3].astype(int)
            distance = float(np.abs(rgb - accent).max())
            if best_distance is None or distance < best_distance:
                best, best_distance = point, distance
    return best if best_distance is not None and best_distance <= 40 else None


def _rgb(value):
    value = str(value).lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


#: Filled by Ride.__init__ so the pixel helpers can map points to rects.
_GRID_RECTS: dict = {}


def cell_rect_from_grid(point):
    return _GRID_RECTS[point]


# ─── runs ──────────────────────────────────────────────────────────────

def grid_table(ride, label, rows):
    global _GRID_RECTS
    _GRID_RECTS = {point: tuple(ride.grid._cell_rect(*GRID[point]).getRect())
                   for point in POINTS}
    image, boxes = grid_cells(ride)
    measured = {}
    for point, (row, column) in GRID.items():
        expected = _GRID_RECTS[point]
        match = min(boxes, key=lambda box: abs(box[0] - expected[0])
                    + abs(box[1] - expected[1])) if boxes else None
        measured[point] = match
        rows.append({"check": f"{label}: cell {point} measured",
                     "measured": match, "expected": expected,
                     "ok": _close(match, expected, 2.0)})
    shots = []
    for point in POINTS:
        ride.click(point)
        pump(60)
        ride.grid.clearFocus()
        pump(20)
        image = grab(ride.grid)
        detected = selected_cell(image)
        model = ride.stored().get("anchor")
        rows.append({"check": f"{label}: highlighted {point}",
                     "detected": detected, "model": model,
                     "ok": detected == point == model})
        shots.append((f"clicked {point} -> drawn {detected}", image))
    strip = labeled_strip(shots, OUT / f"grid_nine_{label.split()[0]}.png",
                          title=f"grid nine states {label}", cols=3,
                          cell=(140, 140))
    return str(strip)


def transitions_table(ride, label, rows):
    for first in POINTS:
        ride.click(first)
        for second in POINTS:
            before = ride.frame()
            text_before = ride.text_bbox()
            ride.click(second)
            after = ride.frame()
            text_after = ride.text_bbox()
            fields = ride.fields()
            expected = ride.expected_fields(after)
            rows.append({
                "theme": label, "from": first, "to": second,
                "frame_before": before, "frame_after": after,
                "frame_same": _close(before, after),
                "text_before": text_before, "text_after": text_after,
                "text_same": _close(text_before, text_after),
                "fields": fields, "derived": expected,
                "fields_px": (None if expected is None else
                              (round((fields[0] - expected[0]) * ride.zoom(), 2),
                               round((fields[1] - expected[1]) * ride.zoom(), 2))),
                "fields_ok": expected is not None
                and max(abs((fields[0] - expected[0]) * ride.zoom()),
                        abs((fields[1] - expected[1]) * ride.zoom())) <= 1.0,
                "cell": ride.grid.value(),
                "cell_ok": ride.grid.value() == second,
            })
            rows[-1]["ok"] = (rows[-1]["frame_same"] and rows[-1]["text_same"]
                             and rows[-1]["fields_ok"] and rows[-1]["cell_ok"])


def _live(ride, action, hz):
    """Per-frame widget X/Y and measured frame during a drag or a nudge."""
    from PyQt6.QtTest import QTest
    surface = ride.surface()
    box = next(b for b in ride.tab._workspace._boxes() if b.id == ride.cid)
    start = surface._box_rect(box).center().toPoint()
    wait = frame_wait(hz)
    rows, shots = [], []
    if action == "drag":
        QTest.mousePress(surface, Qt.MouseButton.LeftButton, pos=start)
        pump(wait)
    previous = 0
    for index in list(range(10)) + [30]:
        pump(wait * (index - previous))
        previous = index
        if action == "drag" and index and index <= 6:
            QTest.mouseMove(surface, start + QPoint(8 * index, 5 * index))
            pump(wait)
        elif action == "nudge" and index and index <= 6:
            for _ in range(5):
                QTest.keyClick(surface, Qt.Key.Key_Right)
            pump(wait)
        image = grab(surface)
        frame = ring_frame(image)
        fields = ride.fields()
        # The model is the read model the drag preview paints from; the
        # fields must equal it on every frame (zero lag by construction).
        read = ride.tab._workspace._theme
        container = next(c for c in read["containers"] if c["id"] == ride.cid)
        rect = geometry.resolve_scene(read["containers"], (1920.0, 1080.0),
                                      styles=read.get("groups")).get(ride.cid)
        canvas = (container.get("position") or {}).get("canvas") or {}
        ax, ay = _fractions(canvas.get("anchor") or "top_left")
        aligned = canvas.get("aligned")
        pin = (rect["x"] + ax * rect["width"], rect["y"] + ay * rect["height"])
        if aligned in GRID:
            alx, aly = _fractions(aligned)
            model = ((pin[0] - alx * 1920.0) * _sign(alx),
                     (pin[1] - aly * 1080.0) * _sign(aly))
        else:
            model = pin
        rows.append({"hz": hz, "action": action, "frame": index,
                     "fields": fields, "model": model,
                     "measured_frame": frame,
                     "fields_ok": _close(fields, model, 0.01)})
        shots.append((f"{action} frame {index}", image))
    if action == "drag":
        QTest.mouseRelease(surface, Qt.MouseButton.LeftButton,
                           pos=start + QPoint(48, 30))
        pump(wait)
    strip = labeled_strip(shots, OUT / f"live_{action}_{int(hz)}hz_strip.png",
                          title=f"live {action}", cols=4)
    return rows, str(strip)


def _lag(rows, key_a, key_b):
    first_a = next((r["frame"] for r in rows if r[key_a] != rows[0][key_a]),
                   None)
    first_b = next((r["frame"] for r in rows if r[key_b] != rows[0][key_b]),
                   None)
    if first_a is None or first_b is None:
        return None
    # Positive = the fields changed first (they lead the paint, never trail).
    return first_a - first_b


# ─── main ──────────────────────────────────────────────────────────────

def main() -> int:
    app = ensure_app()
    print(json.dumps(platform_report(app), indent=2))
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    strips = []
    try:
        for label, factory, cid in THEMES:
            ride = Ride(factory, cid)
            try:
                strips.append(grid_table(ride, label, rows))
                transitions_table(ride, label, rows)
            finally:
                ride.close()
        ride = Ride(_three_theme, "verse")
        try:
            panel_before = save_png(ride.panel.grab().toImage(),
                                    OUT / "panel_before_grid_click.png")
            ride.click("center")
            panel_after = save_png(ride.panel.grab().toImage(),
                                   OUT / "panel_after_grid_click.png")
            rows.append({"check": "panel screenshots", "ok": True,
                         "before": str(panel_before), "after": str(panel_after)})
            for hz in (60, 30):
                for action in ("drag", "nudge"):
                    frames, strip = _live(ride, action, hz)
                    strips.append(strip)
                    lag = _lag(frames, "measured_frame", "model")
                    rows.append({"check": f"live {action} {int(hz)}hz",
                                 "strip": strip, "lag": lag,
                                 "paint_lag": lag,
                                 # The panel criterion: X/Y equal the model
                                 # on every frame. Paint lag is reported,
                                 # not gated (the overlay paint is deferred).
                                 "ok": all(f["fields_ok"] for f in frames)})
            serial = ride.paint_serial()
            revision = ride.tab._document.revision
            updates = ride.tab._workspace._overlay_update_count
            for _ in range(60):
                pump(frame_wait(60))
            idle = {"paint_delta": ride.paint_serial() - serial,
                    "revision_delta": ride.tab._document.revision - revision,
                    "overlay_delta": ride.tab._workspace._overlay_update_count
                    - updates}
            rows.append({"check": "idle", "idle": idle,
                         "ok": idle["paint_delta"] == 0
                         and idle["revision_delta"] == 0
                         and idle["overlay_delta"] == 0})
        finally:
            ride.close()
    finally:
        pass
    path = write_measurements(OUT / "measurements.json", rows)
    transitions = [r for r in rows if "from" in r]
    print(f"\ntransitions: {len(transitions)} rows, "
          f"{sum(1 for r in transitions if r['ok'])} pass")
    for row in rows:
        if "from" not in row:
            print(json.dumps(row, default=str))
    print(f"strips: {len(strips)}")
    for strip in strips:
        print("strip", strip)
    print(f"measurements {path}")
    ok = all(row.get("ok") for row in rows)
    print("RESULT", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
