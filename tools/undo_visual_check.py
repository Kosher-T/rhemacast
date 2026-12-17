#!/usr/bin/env python3
"""Numeric before / after / undone / redone check for document undo.

For each scenario (drag, resize, size change, grid click, tie, group growth)
the real Theme Designer performs the gesture with QTest events, then Ctrl+Z
and Ctrl+Shift+Z. Four frames are captured (before, after, undone, redone) for
the Stage overlay and the properties panel. Bounding boxes of the painted
content must match: before vs undone, and after vs redone, within 1 px.
The preview must change on the first painted frame after the gesture.

Every strip is written with ``agent_viewed: false``: the tool cannot say what
the pictures look like, only what the numbers say.

    python tools/undo_visual_check.py
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QPoint, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
from PyQt6 import QtWebEngineWidgets  # noqa: F401,E402

from tools.visual_check import (bbox_non_background, compare_rect,  # noqa: E402
                                ensure_app, grab, labeled_strip, pump,
                                save_png, write_measurements)

SHOTS = ROOT / "docs/screenshots/undo_check"


def _theme():
    def container(cid, kind, x, y, width, height, layer):
        return {"id": cid, "label": cid, "type": kind, "visible": True,
                "layer": layer, "width": width, "height": height,
                "position": {"mode": "canvas",
                             "canvas": {"aligned": None,
                                        "anchor": "top_left",
                                        "x": x, "y": y}},
                "blocks": {"text": {"size": 40, "min_size": 4,
                                    "color": "#ffffff"}}}
    return {"schema_version": 2, "kind": "scripture",
            "canvas": {"width": 1920, "height": 1080}, "groups": {},
            "containers": [
                container("a", "verse", 100, 100, 300, 200, 0),
                container("b", "reference", 500, 400, 200, 100, 1),
                container("c", "translation", 900, 600, 180, 90, 2),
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
        self.panel = self.tab._properties_panel
        self.surface = self.tab._workspace.canvas.surface
        self.reset()

    def reset(self):
        self.tab._document.replace(_theme(), source=object())
        pump(30)

    def page(self, name):
        self.panel._pages.set_value(name)
        self.panel._on_page(name)
        pump(20)

    def select(self, container_id):
        self.tab._on_container_selected(container_id)
        pump(10)

    def key(self, key, modifiers):
        self.surface.setFocus()
        pump(10)
        QTest.keyClick(self.surface, key, modifiers)
        pump(20)

    def close(self):
        self.tab.close()
        pump(20)


def _box(ride, container_id):
    return next(b for b in ride.tab._workspace._boxes()
                if b.id == container_id)


def _png_rect(ride, container_id):
    return ride.surface._box_rect(_box(ride, container_id)).toRect()


def setup_select_a(ride):
    ride.select("a")


def setup_page_container(ride):
    ride.select("a")
    ride.page("container")


def setup_page_text(ride):
    ride.page("text")


def scenario_drag(ride):
    rect = _png_rect(ride, "a")
    centre = rect.center()
    QTest.mousePress(ride.surface, Qt.MouseButton.LeftButton, pos=centre)
    for step in range(1, 11):
        QTest.mouseMove(ride.surface, centre + QPoint(4 * step, 2 * step))
    QTest.mouseRelease(ride.surface, Qt.MouseButton.LeftButton,
                       pos=centre + QPoint(40, 20))


def scenario_resize(ride):
    handles = ride.surface._handle_rects(_box(ride, "a"))
    target = handles["se"].center().toPoint()
    QTest.mousePress(ride.surface, Qt.MouseButton.LeftButton, pos=target)
    for step in range(1, 6):
        QTest.mouseMove(ride.surface, target + QPoint(4 * step, 3 * step))
    QTest.mouseRelease(ride.surface, Qt.MouseButton.LeftButton,
                       pos=target + QPoint(20, 15))


def scenario_size(ride):
    field = next(w for w, _s, p in ride.panel._bound_widgets
                 if p[-1] == "size" and "verse_num" not in p)
    edit = field._edit
    QTest.mouseDClick(edit, Qt.MouseButton.LeftButton)
    QTest.keyClick(edit, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClicks(edit, "55")
    QTest.keyClick(edit, Qt.Key.Key_Return)


def scenario_grid(ride):
    grid = ride.panel._position["grid"]
    index = next(i for i, value in enumerate(grid.options())
                 if value != grid.value())
    row, column = divmod(index, 3)
    QTest.mouseClick(grid, Qt.MouseButton.LeftButton,
                     pos=grid._cell_rect(row, column).center().toPoint())


def _choose(ride, key, value):
    field = ride.panel._position[key]
    QTest.mouseClick(field, Qt.MouseButton.LeftButton)
    pump(10)
    popup = field._popup
    index = next(i for i, option in enumerate(field._options)
                 if option.value == value)
    rect = popup.view.visualRect(popup.model.index(index, 0))
    QTest.mouseClick(popup.view.viewport(), Qt.MouseButton.LeftButton,
                     pos=rect.center())
    pump(20)


def setup_select_b(ride):
    ride.select("b")
    ride.page("container")


def scenario_tie(ride):
    _choose(ride, "tie", "a")


def setup_group(ride):
    # One group already exists; c joins it in the measured action.
    ride.select("b")
    ride.page("container")
    _choose(ride, "tie", "a")
    pump(20)
    ride.select("c")


def scenario_group(ride):
    _choose(ride, "tie", "a")


#: name, setup (not measured), action, which capture must show the change.
SCENARIOS = (
    ("drag", setup_select_a, scenario_drag, "stage"),
    ("resize", setup_select_a, scenario_resize, "stage"),
    ("size", setup_page_text, scenario_size, "panel"),
    ("grid", setup_page_container, scenario_grid, "stage"),
    ("tie", setup_select_b, scenario_tie, "stage"),
    ("group", setup_group, scenario_group, "stage"),
)


def _same_image(first, second) -> bool:
    if first.size() != second.size():
        return False
    return first == second


def _capture(ride):
    return (grab(ride.surface), grab(ride.panel))


def main() -> int:
    app = ensure_app()
    ride = Ride(app)
    rows = []
    strips = []
    try:
        for name, setup, action, witness in SCENARIOS:
            ride.reset()
            setup(ride)
            pump(16)
            before_stage, before_panel = _capture(ride)
            action(ride)
            pump(16)  # exactly the next painted frame
            after_stage, after_panel = _capture(ride)

            ride.key(Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
            undone_stage, undone_panel = _capture(ride)
            ride.key(Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier
                     | Qt.KeyboardModifier.ShiftModifier)
            redone_stage, redone_panel = _capture(ride)

            if witness == "panel":
                updated = not _same_image(before_panel, after_panel)
            else:
                updated = not _same_image(before_stage, after_stage)
            stage_rows = []
            for label, expected, measured in (
                    ("stage before vs undone", before_stage, undone_stage),
                    ("stage after vs redone", after_stage, redone_stage)):
                result = compare_rect(
                    bbox_non_background(measured),
                    bbox_non_background(expected) or (0, 0, 0, 0))
                result["check"] = f"{name}: {label}"
                stage_rows.append(result)
            panel_rows = []
            for label, expected, measured in (
                    ("panel before vs undone", before_panel, undone_panel),
                    ("panel after vs redone", after_panel, redone_panel)):
                result = compare_rect(
                    bbox_non_background(measured),
                    bbox_non_background(expected) or (0, 0, 0, 0))
                result["check"] = f"{name}: {label}"
                panel_rows.append(result)
            rows.extend(stage_rows)
            rows.extend(panel_rows)
            rows.append({"check": f"{name}: preview updated on the next "
                                  "frame", "ok": updated,
                         "measured": updated, "expected": True,
                         "delta": None})
            strip = labeled_strip(
                [("before stage", before_stage), ("after stage", after_stage),
                 ("undone stage", undone_stage), ("redone stage", redone_stage),
                 ("before panel", before_panel), ("after panel", after_panel),
                 ("undone panel", undone_panel), ("redone panel", redone_panel)],
                SHOTS / f"{name}_strip.png", title=f"undo {name}")
            strips.append(str(strip))
            for tag, image in (("before", before_stage), ("after", after_stage),
                               ("undone", undone_stage),
                               ("redone", redone_stage)):
                save_png(image, SHOTS / f"{name}_{tag}_stage.png")
    finally:
        ride.close()
    path = write_measurements(SHOTS / "measurements.json", rows)
    payload = json.loads(path.read_text())
    print(json.dumps({"measurements": str(path),
                      "passed": payload["passed"],
                      "failed": payload["failed"],
                      "strips": strips,
                      "agent_viewed": False}, indent=2))
    return 0 if payload["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
