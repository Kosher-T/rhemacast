#!/usr/bin/env python3
"""Numeric snap check: canvas center, container side, group boundary, Alt.

For each scenario the real Theme Designer Stage is driven with QTest mouse and
key events, and three frames are captured from the editing overlay (before,
during the snapped drag, after release; plus the Alt-released frame). The
guide's pixel bounding box must sit within 1 px of the target line, the
selection ring must agree, and the guide must be gone after release. A numeric
table is written next to the strips.

Every strip is written with ``agent_viewed: false``: this deployment cannot
report image content, only the numbers.

    python tools/snap_visual_check.py
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QPointF, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
from PyQt6 import QtWebEngineWidgets  # noqa: F401,E402

from tools.visual_check import (bbox_of_color, ensure_app, grab,  # noqa: E402
                                labeled_strip, pump, write_measurements)
from ui.widgets.theme_designer import snapping  # noqa: E402
from ui.widgets.theme_designer.stage_view import _SNAP_GUIDE  # noqa: E402

SHOTS = ROOT / "docs/screenshots/snap_check"
RING = (139, 92, 246)  # the selection ring colour


def _pin(x, y):
    return {"mode": "canvas",
            "canvas": {"aligned": None, "anchor": "top_left",
                       "x": x, "y": y}}


def _tie(target, x=0, y=0):
    return {"mode": "edge",
            "edge": {"anchor": "top_left", "target": target,
                     "targetPoint": "top_left", "x": x, "y": y,
                     "unit": "px"}}


def _container(cid, position, width, height, layer):
    return {"id": cid, "label": cid, "type": "verse", "visible": True,
            "layer": layer, "width": width, "height": height,
            "position": position,
            "blocks": {"text": {"size": 40, "color": "#ffffff"}}}


def _pair_theme():
    return {"schema_version": 2, "kind": "scripture",
            "canvas": {"width": 1920, "height": 1080}, "groups": {},
            "containers": [
                _container("c", _pin(900, 600), 200, 100, 0),
                _container("d", _pin(950, 200), 150, 80, 1),
            ]}


def _group_theme():
    return {"schema_version": 2, "kind": "scripture",
            "canvas": {"width": 1920, "height": 1080}, "groups": {},
            "containers": [
                _container("a", _pin(600, 400), 300, 200, 0),
                _container("b", _tie("a", 400, 300), 200, 100, 1),
                _container("d", _pin(950, 200), 150, 80, 2),
            ]}


class Ride:
    def __init__(self, app):
        import ui.tabs.theme_designer_tab as tabmod
        from tests.test_highlight_alignment import _PreviewStub
        tabmod.ThemePreview = _PreviewStub
        self.app = app
        self.tab = tabmod.ThemeDesignerTab()
        self.tab.resize(1400, 900)
        self.tab.show()
        self.tab.activateWindow()
        pump(50)
        self.workspace = self.tab._workspace
        self.surface = self.workspace.canvas.surface
        self.workspace.canvas.set_zoom(0.5)
        self.surface.snap.enabled = True
        self.surface.snap.threshold = 8.0
        self.load(_pair_theme())

    def load(self, theme):
        self.tab._document.replace(theme, source=object())
        pump(30)

    def only(self, target, *lines):
        self.surface.snap.options = {
            name: (set(lines) if name == target else set())
            for name in snapping.SNAP_TARGETS}

    def box(self, cid):
        return next(b for b in self.surface._boxes if b.id == cid)

    def group_rect(self, trunk):
        return self.workspace._group_scene()[trunk]["rect"]

    def stored(self, index, axis="x"):
        canvas = self.tab._document.get(
            ("containers", index, "position", "canvas")) or {}
        return float(canvas.get(axis, 0.0))

    def close(self):
        self.tab.close()
        self.app.processEvents()


def _wait_frames(surface, count=1, timeout=500):
    flushes = 0
    waited = 0
    while flushes < count and waited < timeout:
        QTest.qWait(10)
        waited += 10
        if surface._pending_pos is None:
            flushes += 1
    assert flushes >= count, (flushes, waited)


FRACTIONS = {"left": 0.0, "horizontal_center": 0.5, "right": 1.0}


def scenario(ride, name, target, line, dragged, want, *, alt=False,
             box_index=1):
    """One drag 10 design px short of ``want``; returns measurements."""
    ride.only(target, line)
    d = ride.box("d")
    start = ride.surface._box_rect(d).center()
    design = want - (d.x + FRACTIONS[dragged] * d.width) - 10
    zoom = ride.surface._zoom
    screen = round(design * zoom)
    end = start + QPointF(screen, 0)
    before = grab(ride.surface)
    QTest.mousePress(ride.surface, Qt.MouseButton.LeftButton,
                     pos=start.toPoint())
    QTest.mouseMove(ride.surface, end.toPoint())
    _wait_frames(ride.surface, 1)
    during = grab(ride.surface)
    during_alt = None
    if alt:
        QTest.keyPress(ride.surface, Qt.Key.Key_Alt)
        ride.app.processEvents()
        during_alt = grab(ride.surface)
    QTest.mouseRelease(ride.surface, Qt.MouseButton.LeftButton,
                       pos=end.toPoint())
    pump(30)
    after = grab(ride.surface)
    target_px = want * zoom
    guide = bbox_of_color(during, _SNAP_GUIDE[:3], tolerance=8)
    # With Alt the box is released, so the ring must be read after Alt.
    ring = bbox_of_color(during_alt if during_alt is not None else during,
                         RING, tolerance=24)
    alt_guide = (bbox_of_color(during_alt, _SNAP_GUIDE[:3], tolerance=8)
                 if during_alt is not None else None)
    after_guide = bbox_of_color(after, _SNAP_GUIDE[:3], tolerance=8)
    stored = ride.stored(box_index)
    expected = want - FRACTIONS[dragged] * d.width
    ring_center = (round(ring[0] + ring[2] / 2.0, 2)
                   if ring is not None else None)
    box_center = (stored + d.width / 2.0) * zoom
    checks = [
        {"name": f"{name}: guide on the target line",
         "ok": guide is not None and abs(guide[0] - target_px) <= 1.0,
         "measured": None if guide is None else guide[0],
         "expected": round(target_px, 2), "tolerance": 1.0},
        {"name": f"{name}: ring centre on the "
                    + ("released" if alt else "caught") + " box",
         "ok": ring_center is not None
         and abs(ring_center - box_center) <= 1.0,
         "measured": ring_center, "expected": round(box_center, 2),
         "tolerance": 1.0},
        {"name": f"{name}: no guide after release",
         "ok": after_guide is None, "measured": after_guide},
    ]
    if alt:
        checks.append({
            "name": f"{name}: Alt releases the guide and the box",
            "ok": alt_guide is None and abs(stored - expected) >= 3.0,
            "measured": alt_guide, "stored": round(stored, 2),
            "expected_not": round(expected, 2)})
    else:
        checks.append({
            "name": f"{name}: caught box lands on the line",
            "ok": abs(stored - expected) <= 0.51,
            "measured": round(stored, 2), "expected": round(expected, 2),
            "tolerance": 0.51})
    shots = [("before", before), ("during snap", during)]
    if during_alt is not None:
        shots.append(("during Alt", during_alt))
    shots.append(("after release", after))
    strip = labeled_strip(shots, SHOTS / f"{name}.png", title=name, cols=4)
    return checks, strip


def main() -> int:
    app = ensure_app()
    ride = Ride(app)
    rows = []
    strips = []
    try:
        checks, strip = scenario(
            ride, "canvas_center", "canvas", "horizontal_center",
            "horizontal_center", ride.surface._canvas_w / 2)
        rows += checks
        strips.append(strip)
        ride.load(_pair_theme())
        checks, strip = scenario(
            ride, "container_left", "containers", "left", "left",
            ride.box("c").x)
        rows += checks
        strips.append(strip)
        ride.load(_group_theme())
        checks, strip = scenario(
            ride, "group_left", "groups", "left", "left",
            ride.group_rect("a")["x"], box_index=2)
        rows += checks
        strips.append(strip)
        ride.load(_pair_theme())
        checks, strip = scenario(
            ride, "alt_held", "containers", "left", "left",
            ride.box("c").x, alt=True)
        rows += checks
        strips.append(strip)
    finally:
        ride.close()
    path = write_measurements(SHOTS / "measurements.json", rows)
    for row in rows:
        mark = "PASS" if row.get("ok") else "FAIL"
        print(f"{mark}  {row['name']:<44} "
              f"measured={row.get('measured')} expected={row.get('expected')}")
    print(f"\n{sum(1 for r in rows if r.get('ok'))} of {len(rows)} checks pass")
    print("measurements:", path)
    print("strips (agent_viewed false):", ", ".join(str(s) for s in strips))
    return 0 if all(row.get("ok") for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
