#!/usr/bin/env python3
"""ITEM 5: numeric visual check for the group grid referent.

Real Theme Designer and QtWebEngine, real mouse clicks on the nine cells.
The failing sequence a, b, c is measured on a group and on a container side by
side: drawn highlighted cell, boundary rectangle, the boundary's referent point
in pixels, and the X/Y readouts. Then the 81 transitions (destination point on
the clicked cell), the measured cell rectangles, the pixel-derived offset
against X/Y, live frames at 60/30 Hz, panel screenshots and 60 idle frames.

Every strip is tagged ``agent_viewed: false``. Output:
``docs/screenshots/group_grid_referent/`` and its ``measurements.json``.

    python tools/group_grid_referent_check.py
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
from PyQt6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)

import ui.tabs.theme_designer_tab as tabmod  # noqa: E402
from tools.container_grid_check import (  # noqa: E402
    GRID, POINTS, _close, _components, ring_frame)
from tools.group_ties_check import frame_rect  # noqa: E402
from ui import tokens  # noqa: E402
from tools.visual_check import (  # noqa: E402
    bbox_of_color, ensure_app, frame_wait, grab, labeled_strip,
    platform_report, pump, save_png, write_measurements)

OUT = ROOT / "docs/screenshots/group_grid_referent"
CANVAS = (1920.0, 1080.0)


_FR = {"top_left": (0, 0), "top": (0.5, 0), "top_right": (1, 0),
       "left": (0, 0.5), "center": (0.5, 0.5), "right": (1, 0.5),
       "bottom_left": (0, 1), "bottom": (0.5, 1), "bottom_right": (1, 1)}


def _text():
    return {"size": "40px", "min_size": "8px", "font_family": "sans-serif",
            "line_height": 1.2}


def _container(cid, position, width, height, layer, kind):
    return {"id": cid, "label": cid, "type": kind, "visible": True,
            "layer": layer, "width": width, "height": height,
            "position": position,
            "blocks": {"text": _text(), "body": {}}}


def _pin(x, y):
    return {"mode": "canvas",
            "canvas": {"aligned": None, "anchor": "top_left", "x": x, "y": y}}


def _tie(target, x=40, y=0):
    return {"mode": "edge",
            "edge": {"anchor": "top_left", "target": target,
                     "targetPoint": "top_right", "x": x, "y": y,
                     "unit": "px"}}


def _theme():
    return {"schema_version": 2, "name": "group grid", "kind": "scripture",
            "canvas": {"width": CANVAS[0], "height": CANVAS[1]},
            "groups": {"reference": {}},
            "containers": [
                _container("verse", _pin(300, 300), 500, 250, 0, "verse"),
                _container("reference", _pin(400, 600), 300, 160, 1,
                           "reference"),
                _container("translation", _tie("reference"), 220, 90, 2,
                           "translation"),
            ]}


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
        resolved = self.tab._preview._resolved_theme(
            self.tab._document.snapshot())
        self.view.display_verse({"action": "display", "kind": "scripture",
                                 "text": "I indeed baptize you with water unto "
                                         "repentance: but he that cometh after "
                                         "me is mightier than I",
                                 "reference": "Matthew 3:11",
                                 "translation": "KJV",
                                 "theme_data": resolved})
        pump(400)
        self.panel = self.tab._properties_panel
        self.workspace = self.tab._workspace

    def close(self):
        self.tab.close()
        pump(20)

    def surface(self):
        return self.workspace.canvas.surface

    def zoom(self):
        return self.surface().zoom()

    def grid(self):
        return self.panel._position["grid"]

    def click(self, point):
        from PyQt6.QtTest import QTest
        row, column = GRID[point]
        QTest.mouseClick(self.grid(), Qt.MouseButton.LeftButton,
                         pos=self.grid()._cell_rect(row, column).center().toPoint())
        pump(120)

    def select_group(self, trunk="reference"):
        self.workspace.select_group(trunk)
        self.workspace.group_selected.emit(trunk)
        pump(150)

    def select_container(self, cid):
        self.workspace.canvas.set_selected_group("")
        self.workspace.set_selected(cid, emit=True)
        pump(100)

    def box(self, subject):
        if subject == "group":
            return frame_rect(grab(self.surface()), selected=True)
        ring = bbox_of_color(grab(self.surface()), (139, 92, 246), 30)
        if ring is None:
            return None
        # The 1.5 px ring is centred on the box edge.
        return (ring[0] + 0.75, ring[1] + 0.75,
                ring[2] - 1.5, ring[3] - 1.5)

    def fields(self):
        return (self.panel._position["x"].numeric_value(),
                self.panel._position["y"].numeric_value())

    def referent(self, subject):
        if subject == "group":
            canvas = self.tab._document.group_style("reference").get("canvas")
        else:
            canvas = self.tab._document.get(
                ("containers", 0, "position", "canvas"))
        return dict(canvas or {})

    def paint_serial(self):
        from PyQt6.QtCore import QEventLoop, QTimer
        box, loop = {}, QEventLoop()

        def cb(value):
            box["v"] = value
            loop.quit()
        self.view.page().runJavaScript("window._rcPaintSerial||0", cb)
        QTimer.singleShot(4000, loop.quit)
        loop.exec()
        return int(box.get("v") or 0)


def _point(rect, name):
    fx, fy = _FR[name]
    return (rect[0] + fx * rect[2], rect[1] + fy * rect[3])


def _cell_px(ride, name):
    fx, fy = _FR[name]
    return (fx * CANVAS[0] * ride.zoom(), fy * CANVAS[1] * ride.zoom())


def _rgb(value):
    value = str(value).lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def _cells(ride):
    import numpy as np
    from tools.visual_check import _array
    ride.grid().clearFocus()
    pump(20)
    image = grab(ride.grid())
    boxes = _components(_array(image)[:, :, 3] > 0, minimum=20)
    return image, boxes


def _selected_cell(ride, image):
    import numpy as np
    from tools.visual_check import _array
    pixels = _array(image)
    accent = np.array(_rgb(tokens.ACCENT))
    best, best_distance = None, None
    for point, (row, column) in GRID.items():
        rect = ride.grid()._cell_rect(row, column)
        x = int(rect.center().x())
        y = int(rect.top())
        for dy in range(0, 3):
            rgb = pixels[y + dy, x, :3].astype(int)
            distance = float(np.abs(rgb - accent).max())
            if best_distance is None or distance < best_distance:
                best, best_distance = point, distance
    return best if best_distance is not None and best_distance <= 40 else None


def _sequence(ride, subject, rows):
    if subject == "group":
        ride.select_group("reference")
    else:
        ride.select_container("verse")
    shots = []
    for point in ("top_left", "top", "right"):
        ride.click(point)
        image = grab(ride.surface())
        drawn = _selected_cell(ride, grab(ride.grid()))
        rect = ride.box(subject)
        referent = ride.referent(subject)
        shown = point if subject == "group" else referent.get("aligned")
        expected = _point(rect, shown) if rect and shown else None
        cell = _cell_px(ride, point)
        fields = ride.fields()
        rows.append({"subject": subject, "clicked": point,
                     "highlighted": drawn, "referent": referent.get("aligned"),
                     "boundary": None if rect is None
                     else [round(v, 2) for v in rect],
                     "referent_px": None if expected is None
                     else [round(v, 2) for v in expected],
                     "cell_px": [round(v, 2) for v in cell],
                     "xy": fields,
                     "ok": drawn == point == referent.get("aligned")
                     and expected is not None
                     and max(abs(a - b) for a, b in zip(expected, cell)) <= 1.0
                     and fields == (0, 0)})
        shots.append((f"{subject} clicked {point} -> drawn {drawn}", image))
        save_png(grab(ride.panel), OUT /
                  f"panel_{subject}_{point}.png")
    labeled_strip(shots, OUT / f"sequence_{subject}.png",
                  title=f"{subject} sequence", cols=3)


def _transitions(ride, rows):
    ride.select_group("reference")
    for first in POINTS:
        ride.click(first)
        for second in POINTS:
            ride.click(second)
            rect = ride.box("group")
            referent = ride.referent("group")
            point = referent.get("aligned")
            expected = _point(rect, point) if rect and point else None
            cell = _cell_px(ride, second)
            rows.append({"check": "transition", "from": first, "to": second,
                         "referent": point,
                         "delta": None if expected is None
                         else [round(a - b, 2)
                               for a, b in zip(expected, cell)],
                         "ok": point == second and expected is not None
                         and max(abs(a - b)
                                 for a, b in zip(expected, cell)) <= 1.0})


def _live(ride, hz, rows):
    ride.select_group("reference")
    ride.click("top_left")
    serial = ride.paint_serial()
    rows_before = len(rows)
    shots = []
    from PyQt6.QtTest import QTest
    row, column = GRID["center"]
    target = ride.grid()._cell_rect(row, column).center().toPoint()
    QTest.mouseClick(ride.grid(), Qt.MouseButton.LeftButton, pos=target)
    wait = frame_wait(hz)
    for index in list(range(10)) + [30]:
        pump(wait if index <= 9 else wait * (index - 9))
        shots.append((f"frame {index}", grab(ride.surface())))
    strip = labeled_strip(shots, OUT / f"live_click_{int(hz)}hz_strip.png",
                          title="live click", cols=4)
    rows.append({"check": f"live {int(hz)}hz", "strip": str(strip),
                 "highlight": ride.grid().value(),
                 "referent": ride.referent("group").get("aligned"),
                 "paint_serial": [serial, ride.paint_serial()],
                 "ok": ride.grid().value() == "center"
                 and ride.referent("group").get("aligned") == "center"})


def main() -> int:
    app = ensure_app()
    print(json.dumps(platform_report(app), indent=2))
    OUT.mkdir(parents=True, exist_ok=True)
    ride = Ride()
    rows = []
    try:
        for subject in ("group", "container"):
            _sequence(ride, subject, rows)
        _transitions(ride, rows)
        for hz in (60, 30):
            _live(ride, hz, rows)
        image, boxes = _cells(ride)
        for point, (row, column) in GRID.items():
            expected = tuple(ride.grid()._cell_rect(row, column).getRect())
            match = min(boxes, key=lambda b: abs(b[0] - expected[0])
                        + abs(b[1] - expected[1]))
            rows.append({"check": f"cell {point}", "expected": expected,
                         "measured": match,
                         "ok": _close(match, expected, 2.0)})
        serial = ride.paint_serial()
        revision = ride.tab._document.revision
        updates = ride.workspace._overlay_update_count
        for _ in range(60):
            pump(frame_wait(60))
        idle = {"paint_delta": ride.paint_serial() - serial,
                "revision_delta": ride.tab._document.revision - revision,
                "overlay_delta": ride.workspace._overlay_update_count - updates}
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
    print("RESULT", "PASS" if all(r.get("ok") for r in rows) else "FAIL")
    return 0 if all(r.get("ok") for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
