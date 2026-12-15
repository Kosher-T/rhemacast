#!/usr/bin/env python3
"""ITEM 4: numeric visual check for nominal width and height.

Boots the real Theme Designer (real QWebEngine preview), drives real QTest
mouse events on the Stage overlay, and measures:

* the selection frame on the overlay (pixels, against the box at the Stage
  scale, 1 px tolerance);
* the rendered text bounding box on the canvas (moves by the drag delta);
* the Size number-box values in the live panel (identical before and after);
* every frame of a drag at 60 and 30 Hz (no size flicker);
* 60 idle frames (zero renderer and overlay work).

Strips are tagged ``agent_viewed: false`` because an agent cannot see them;
a human still has to look. Every number lands in
``docs/screenshots/nominal_geometry/measurements.json``.

    python tools/nominal_geometry_check.py [--real]
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS",
                      "--disable-gpu --no-sandbox --disable-dev-shm-usage")
if "--real" not in sys.argv and not os.environ.get("VISUAL_REAL"):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QPoint, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication, QLineEdit  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)

import ui.tabs.theme_designer_tab as tabmod  # noqa: E402
from tools.visual_check import (  # noqa: E402
    _array, bbox_of_color, ensure_app, frame_wait, grab, labeled_strip,
    platform_report, pump, save_png, write_measurements)

WRAP = "lorem ipsum dolor sit amet consectetur "
OUT = ROOT / "docs/screenshots/nominal_geometry"
SELECTION = (139, 92, 246)
VERSE_RED = (255, 0, 0)
REFERENCE_GREEN = (0, 255, 0)


def text_of(n: int) -> str:
    return (WRAP * ((n // len(WRAP)) + 1))[:n]


def frame_bbox(image, colour, tolerance: int = 24):
    """The rectangle outline of ``colour``, ignoring handle overhang.

    A handle is a short run (8 px plus its border); the ring is a run as long
    as the box between handles. A row/column belongs to the frame only when
    its longest run is at least 70% of the longest run overall.
    """
    import numpy as np
    pixels = _array(image)
    diff = np.abs(pixels[:, :, :3].astype(int)
                  - np.array(tuple(colour)[:3])).max(axis=2)
    mask = diff <= tolerance
    if not mask.any():
        return None

    def longest(lines):
        out = []
        for line in lines:
            best = cur = 0
            for value in line:
                cur = cur + 1 if value else 0
                best = max(best, cur)
            out.append(best)
        return np.array(out)

    rows = longest(mask)
    cols = longest(mask.T)
    row_keep = np.flatnonzero(rows >= rows.max() * 0.7)
    col_keep = np.flatnonzero(cols >= cols.max() * 0.7)
    if not len(row_keep) or not len(col_keep):
        return None
    return (int(col_keep[0]), int(row_keep[0]),
            int(col_keep[-1] - col_keep[0] + 1),
            int(row_keep[-1] - row_keep[0] + 1))


def _pin(x, y):
    return {"mode": "canvas",
            "canvas": {"aligned": None, "anchor": "top_left", "x": x, "y": y}}


def _text(colour, *, autosize, margin=0):
    return {"size": "40px", "min_size": "10px", "autosize": autosize,
            "font_family": "sans-serif", "line_height": 1.2,
            "color": colour,
            "margin_top": margin, "margin_right": margin,
            "margin_bottom": margin, "margin_left": margin}


def make_theme(shape: str, *, autosize: bool, text_autosize: bool,
               margin: int = 0, max_size=None) -> dict:
    """One-container, two-container or verse+reference at 1920x1080."""
    verse = {"id": "verse", "label": "Verse", "type": "verse",
             "visible": True, "layer": 2, "width": 600, "height": 300,
             "position": _pin(160, 140),
             "blocks": {"text": _text("#ff0000", autosize=text_autosize,
                                      margin=margin), "body": {}}}
    if autosize:
        verse["autosize"] = True
        if max_size:
            verse["max_width"], verse["max_height"] = max_size
    containers = [verse]
    if shape == "two":
        containers.append(
            {"id": "second", "label": "Second", "type": "custom",
             "visible": True, "layer": 1, "width": 400, "height": 200,
             "position": _pin(1000, 620),
             "blocks": {"text": _text("#00ffff", autosize=False), "body": {}}})
    elif shape == "verse_reference":
        containers.append(
            {"id": "reference", "label": "Reference", "type": "reference",
             "visible": True, "layer": 1, "width": 420, "height": 80,
             "position": _pin(160, 700),
             "blocks": {"reference": {"size": "28px", "color": "#00ff00"},
                        "text": {}, "body": {}}})
    return {"schema_version": 2, "name": f"nominal-{shape}",
            "kind": "scripture",
            "canvas": {"width": 1920, "height": 1080},
            "groups": {}, "containers": containers}


class Ride:
    def __init__(self, data: dict, text: str):
        self.tab = tabmod.ThemeDesignerTab()
        self.tab.resize(1500, 950)
        self.tab.show()
        pump(30)
        self.tab._document.replace(data, source=object())
        pump(30)
        self.view = self.tab._preview._view
        deadline = time.time() + 40
        while time.time() < deadline and not self.view._page_ready:
            pump(25)
        assert self.view._page_ready, "preview page never loaded"
        self.show(text)
        self.select("verse")

    def close(self):
        self.tab.close()
        pump(20)

    def show(self, text: str) -> None:
        resolved = self.tab._preview._resolved_theme(
            self.tab._document.snapshot())
        self.view.display_verse({"action": "display", "kind": "scripture",
                                 "text": text, "reference": "John 11:35",
                                 "translation": "KJV",
                                 "theme_data": resolved})
        pump(500)

    def select(self, cid: str) -> None:
        self.tab._workspace.set_selected(cid, emit=True)
        pump(80)

    def surface(self):
        return self.tab._workspace.canvas.surface

    def box(self, cid: str):
        return next(b for b in self.tab._workspace._boxes() if b.id == cid)

    def stored(self, cid: str) -> tuple[float, float]:
        container = self.tab._document.container(cid)
        return float(container["width"]), float(container["height"])

    def painted(self, cid: str):
        return self.tab._workspace._painted_rects.get(cid)

    def overlay_frame(self, cid: str) -> dict:
        surface = self.surface()
        box = self.box(cid)
        expected = surface._box_rect(box)
        measured = frame_bbox(grab(surface), SELECTION)
        expected_edges = (expected.x(), expected.y(),
                          expected.x() + expected.width(),
                          expected.y() + expected.height())
        stored = self.stored(cid)
        nominal_edges = (box.x * surface.zoom(), box.y * surface.zoom(),
                         (box.x + stored[0]) * surface.zoom(),
                         (box.y + stored[1]) * surface.zoom())
        measured_edges = (None if measured is None else
                          (measured[0], measured[1],
                           measured[0] + measured[2],
                           measured[1] + measured[3]))
        return {
            "box": (round(box.width, 2), round(box.height, 2)),
            "expected": tuple(round(v, 2) for v in expected_edges),
            "measured": measured,
            "edge_delta": (None if measured_edges is None else
                           tuple(round(m - e, 2) for m, e in
                                 zip(measured_edges, expected_edges))),
            "nominal_edge_delta": (None if measured_edges is None else
                                   tuple(round(m - e, 2) for m, e in
                                         zip(measured_edges, nominal_edges))),
            "ok": measured_edges is not None and all(
                abs(m - e) <= 1.0
                for m, e in zip(measured_edges, expected_edges))}

    def text_bbox(self, colour) -> tuple[int, int, int, int] | None:
        return bbox_of_color(grab(self.tab._workspace.canvas.renderer()),
                             colour, tolerance=60)

    def size_fields(self) -> dict:
        panel = self.tab._properties_panel
        panel._pages.set_value("container")
        panel._on_page("container")
        pump(20)
        out = {}
        for widget, _spec, path in panel._bound_widgets:
            path = tuple(path)
            if len(path) >= 3 and path[0] == "containers" \
                    and path[-1] in ("width", "height"):
                edit = widget.findChild(QLineEdit)
                out[path[-1]] = edit.text() if edit is not None else None
        return out

    def paint_serial(self) -> int:
        box = {}
        loop = __import__("PyQt6.QtCore", fromlist=["QEventLoop"]).QEventLoop()
        from PyQt6.QtCore import QTimer

        def cb(value):
            box["v"] = value
            loop.quit()
        self.view.page().runJavaScript(
            "window._rcPaintSerial||0", cb)
        QTimer.singleShot(4000, loop.quit)
        loop.exec()
        return int(box.get("v") or 0)

    def drag(self, cid: str, dx: int, dy: int, settle: int = 350) -> None:
        surface = self.surface()
        rect = surface._box_rect(self.box(cid))
        start = QPoint(int(round(rect.center().x())),
                       int(round(rect.center().y())))
        end = start + QPoint(dx, dy)
        QTest.mousePress(surface, Qt.MouseButton.LeftButton, pos=start)
        pump(5)
        QTest.mouseMove(surface, end)
        pump(20)
        QTest.mouseRelease(surface, Qt.MouseButton.LeftButton, pos=end)
        pump(settle)


def strip_rows(ride: Ride, cid: str, dx: int, dy: int, hz: float,
               name: str) -> tuple[list[dict], list[Path]]:
    """Frames 0 to 9 and 30 around a drag start and end, measured per frame."""
    surface = ride.surface()
    rect = surface._box_rect(ride.box(cid))
    start = QPoint(int(round(rect.center().x())),
                   int(round(rect.center().y())))
    end = start + QPoint(dx, dy)
    wait = frame_wait(hz)
    indices = list(range(10)) + [30]
    rows: list[dict] = []
    paths: list[Path] = []
    QTest.mousePress(surface, Qt.MouseButton.LeftButton, pos=start)
    for phase in ("start", "end"):
        shots = []
        for index in indices:
            if index:
                pump(wait * (index - (indices[indices.index(index) - 1])))
            if phase == "start":
                if index and index <= 6:
                    point = QPoint(
                        int(round(start.x() + (end.x() - start.x())
                                  * index / 6)),
                        int(round(start.y() + (end.y() - start.y())
                                  * index / 6)))
                    QTest.mouseMove(surface, point)
            image = grab(surface)
            measured = frame_bbox(image, SELECTION)
            rows.append({"strip": name, "hz": hz, "phase": phase,
                         "frame": index,
                         "width": measured[2] if measured else None,
                         "height": measured[3] if measured else None})
            shots.append((f"{phase} frame {index}", image))
        if phase == "start":
            QTest.mouseRelease(surface, Qt.MouseButton.LeftButton, pos=end)
        path = labeled_strip(
            shots, OUT / f"{name}_{phase}_{int(hz)}hz_strip.png",
            title=f"{name} {phase}", cols=4)
        paths.append(path)
    return rows, paths


def no_flicker(rows: list[dict]) -> bool:
    sizes = {(row["width"], row["height"]) for row in rows}
    return len(sizes) == 1 and None not in next(iter(sizes))


def scenario(shape: str, kind: str, *, autosize: bool, text_autosize: bool,
             margin: int = 0, max_size=None, long_text: bool = False,
             strips: bool = False) -> dict:
    text = text_of(420) if long_text else text_of(24)
    ride = Ride(make_theme(shape, autosize=autosize,
                           text_autosize=text_autosize, margin=margin,
                           max_size=max_size), text)
    name = f"{shape}_{kind}"
    try:
        before = {
            "stored": ride.stored("verse"),
            "painted": ride.painted("verse"),
            "frame": ride.overlay_frame("verse"),
            "text": ride.text_bbox(VERSE_RED),
            "fields": ride.size_fields(),
            "serial": ride.paint_serial(),
            "overlay_updates": ride.tab._workspace._overlay_update_count,
        }
        panel_png = OUT / f"{name}_panel.png"
        save_png(ride.tab._properties_panel.grab().toImage(), panel_png)

        drags = [(12, 7), (-9, 11), (13, -5), (-7, -9), (10, 12),
                 (-12, 6), (6, -11), (-10, -7), (11, 5), (-6, 9)]
        for dx, dy in drags:
            ride.drag("verse", dx, dy)
        after = {
            "stored": ride.stored("verse"),
            "painted": ride.painted("verse"),
            "frame": ride.overlay_frame("verse"),
            "text": ride.text_bbox(VERSE_RED),
            "fields": ride.size_fields(),
            "serial": ride.paint_serial(),
            "overlay_updates": ride.tab._workspace._overlay_update_count,
        }
        strip_data = {"rows": [], "strips": []}
        if strips:
            for hz in (60, 30):
                rows, paths = strip_rows(ride, "verse", 14, 9, hz, name)
                strip_data["rows"] += rows
                strip_data["strips"] += [str(p) for p in paths]
        # 60 idle frames: no renderer paint, no overlay update.
        serial = ride.paint_serial()
        updates = ride.tab._workspace._overlay_update_count
        for _ in range(60):
            pump(frame_wait(60))
        idle = {"paint_delta": ride.paint_serial() - serial,
                "overlay_delta": ride.tab._workspace._overlay_update_count
                - updates}
        text_delta = None
        if before["text"] is not None and after["text"] is not None:
            text_delta = (after["text"][0] - before["text"][0],
                          after["text"][1] - before["text"][1])
        drag_sum = (sum(dx for dx, _dy in drags), sum(dy for _dx, dy in drags))
        result = {
            "name": name, "shape": shape, "kind": kind,
            "autosize": autosize, "text_autosize": text_autosize,
            "margin": margin, "max_size": max_size,
            "before": before, "after": after,
            "stored_unchanged": before["stored"] == after["stored"],
            "frame_size_unchanged": (
                before["frame"]["measured"] is not None
                and after["frame"]["measured"] is not None
                and before["frame"]["measured"][2:]
                == after["frame"]["measured"][2:]),
            "frame_ok_before": before["frame"]["ok"],
            "frame_ok_after": after["frame"]["ok"],
            "fields_unchanged": before["fields"] == after["fields"],
            "text_delta": text_delta, "drag_sum": drag_sum,
            "text_moved_by_drag": (
                text_delta is not None
                and abs(text_delta[0] - drag_sum[0]) <= 1
                and abs(text_delta[1] - drag_sum[1]) <= 1),
            "panel_png": str(panel_png),
            "strips": strip_data["strips"],
            "strip_no_flicker": (no_flicker(strip_data["rows"])
                                 if strip_data["rows"] else None),
            "idle": idle,
            "idle_clean": idle["paint_delta"] == 0
            and idle["overlay_delta"] == 0,
        }
        result["ok"] = bool(
            result["stored_unchanged"] and result["frame_ok_before"]
            and result["frame_ok_after"] and result["fields_unchanged"]
            and result["text_moved_by_drag"] and result["idle_clean"]
            and result["strip_no_flicker"] in (None, True))
        return result
    finally:
        ride.close()


def main() -> int:
    app = ensure_app()
    print(json.dumps(platform_report(app), indent=2))
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for shape in ("one", "two", "verse_reference"):
        # Bug A: autosize off, a margin makes the painted box smaller than
        # nominal. Bug B: autosize on, grown to the limits.
        rows.append(scenario(shape, "autosize_off", autosize=False,
                             text_autosize=True, margin=10, strips=True))
        rows.append(scenario(shape, "autosize_on", autosize=True,
                             text_autosize=False,
                             max_size=(1000, 700), long_text=True,
                             strips=True))
    path = write_measurements(OUT / "measurements.json", rows)
    print(f"\nmeasurements: {path}")
    for row in rows:
        print(f"{row['name']:<34} stored_unchanged={row['stored_unchanged']} "
              f"frame={row['frame_ok_before']}/{row['frame_ok_after']} "
              f"fields={row['fields_unchanged']} "
              f"text_drag={row['text_moved_by_drag']} "
              f"flicker={row['strip_no_flicker']} "
              f"idle={row['idle_clean']}")
    ok = all(row["ok"] for row in rows)
    print("RESULT", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
