"""A group tie is anchored on the group's boundary, not on its trunk.

The group frame is what the operator sees and moves; the trunk is only its
handle. The rope therefore starts on the group box, and the X/Y offsets of an
edge tie are read and written as offsets of the group point. The stored
payload stays a normal container tie, so the renderer needs no change.
"""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
from PyQt6 import QtWebEngineWidgets  # noqa: F401,E402

import ui.tabs.theme_designer_tab as tabmod  # noqa: E402
from tests.test_highlight_alignment import _PreviewStub  # noqa: E402
from ui.widgets.theme_designer import container_geometry as geometry  # noqa: E402

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["test"])
    return _QAPP


def _pin(x, y):
    return {"mode": "canvas",
            "canvas": {"aligned": None, "anchor": "top_left",
                       "x": x, "y": y}}


def _tie(target, anchor="center", x=0, y=0, point="center"):
    return {"mode": "edge",
            "edge": {"anchor": anchor, "target": target,
                     "targetPoint": point, "x": x, "y": y,
                     "unit": "px"}}


def _container(cid, position, width, height, layer, kind="verse"):
    return {"id": cid, "label": cid, "type": kind, "visible": True,
            "layer": layer, "width": width, "height": height,
            "position": position,
            "blocks": {"text": {"size": 30, "color": "#ffffff"}}}


def _theme():
    # verse is the target; reference is the group trunk (tied to verse);
    # translation is tied to reference, so the group box is bigger.
    return {"schema_version": 2, "kind": "scripture",
            "canvas": {"width": 1920, "height": 1080}, "groups": {},
            "containers": [
                _container("verse", _pin(200, 100), 400, 150, 0),
                _container("reference", _tie("verse"), 300, 80, 1,
                           "reference"),
                _container("translation",
                           _tie("reference", anchor="top_left",
                                x=250, y=100, point="top_left"),
                           200, 60, 2, "translation"),
            ]}


class Ride:
    def __init__(self, app):
        tabmod.ThemePreview = _PreviewStub
        self.app = app
        self.tab = tabmod.ThemeDesignerTab()
        self.tab.resize(1400, 900)
        self.tab.show()
        self.tab.activateWindow()
        app.processEvents()
        self.tab._document.replace(_theme(), source=object())
        app.processEvents()
        self.workspace = self.tab._workspace
        self.panel = self.tab._properties_panel
        self.surface = self.workspace.canvas.surface
        self.workspace._on_group_selected("reference")
        app.processEvents()

    def group_rect(self):
        return self.workspace._group_scene()["reference"]["rect"]

    def trunk_rect(self):
        box = next(b for b in self.workspace._boxes()
                   if b.id == "reference")
        return {"x": box.x, "y": box.y, "width": box.width,
                "height": box.height}

    def group_point(self, anchor="center"):
        rect = self.group_rect()
        fx, fy = geometry.fractions(anchor)
        return (rect["x"] + fx * rect["width"],
                rect["y"] + fy * rect["height"])

    def close(self):
        self.tab.close()
        self.app.processEvents()


def _ride(qapp):
    return Ride(qapp)


def test_rope_starts_on_the_group_boundary(qapp):
    ride = _ride(qapp)
    try:
        rope = next(r for r in ride.surface.ropes()
                    if r.owner == "reference" and r.target == "verse")
        expected = ride.group_point("center")
        assert (rope.start.x(), rope.start.y()) == pytest.approx(
            expected, abs=0.01)
    finally:
        ride.close()


def test_xy_boxes_show_group_offsets(qapp):
    ride = _ride(qapp)
    try:
        group = ride.group_point("center")
        trunk = ride.trunk_rect()
        fx, fy = geometry.fractions("center")
        trunk_point = (trunk["x"] + fx * trunk["width"],
                       trunk["y"] + fy * trunk["height"])
        delta = (group[0] - trunk_point[0], group[1] - trunk_point[1])
        stored = ride.tab._document.get(
            ("containers", 1, "position", "edge"))
        assert ride.panel._position["x"].value() == pytest.approx(
            float(stored["x"]) + delta[0], abs=0.01)
        assert ride.panel._position["y"].value() == pytest.approx(
            float(stored["y"]) + delta[1], abs=0.01)
    finally:
        ride.close()


def test_xy_edit_moves_the_group_point(qapp):
    ride = _ride(qapp)
    try:
        anchor_y = ride.group_point("center")[1]
        field = ride.panel._position["x"]
        edit = field._edit
        QTest.mouseDClick(edit, Qt.MouseButton.LeftButton)
        QTest.keyClick(edit, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
        QTest.keyClicks(edit, "50")
        QTest.keyClick(edit, Qt.Key.Key_Return)
        qapp.processEvents()
        group_now = ride.group_point("center")
        # The target's center x is 400; the group point goes 50 to its right.
        assert group_now[0] == pytest.approx(450, abs=1.0), group_now
        assert group_now[1] == pytest.approx(anchor_y, abs=1.0), group_now
        stored = ride.tab._document.get(
            ("containers", 1, "position", "edge"))
        # The group point is 50 right of the target; the trunk point is 75
        # left of the group point, so the stored container offset is -25.
        assert float(stored["x"]) == pytest.approx(-25, abs=1.0), stored
        before = ride.tab._document.snapshot()
        assert ride.tab._document.undo()
        qapp.processEvents()
        ride.tab._document.redo()
        assert ride.tab._document.snapshot() == before
    finally:
        ride.close()


def test_tying_the_group_does_not_move_it(qapp):
    """The tie action preserves the group box, as it preserved the trunk."""
    from tests.test_group_ties import _choose
    ride = _ride(qapp)
    try:
        _choose(qapp, ride.panel, "tie", "canvas")
        qapp.processEvents()
        before = ride.group_rect()
        _choose(qapp, ride.panel, "tie", "verse")
        qapp.processEvents()
        after = ride.group_rect()
        for key in ("x", "y", "width", "height"):
            assert after[key] == pytest.approx(before[key], abs=0.5), (
                key, before, after)
        stored = ride.tab._document.get(
            ("containers", 1, "position", "edge"))
        group = ride.group_point("center")
        trunk = ride.trunk_rect()
        fx, fy = geometry.fractions("center")
        trunk_point = (trunk["x"] + fx * trunk["width"],
                       trunk["y"] + fy * trunk["height"])
        assert ride.panel._position["x"].value() == pytest.approx(
            float(stored["x"]) + group[0] - trunk_point[0], abs=0.5)
    finally:
        ride.close()


def test_canvas_edge_xy_boxes_show_group_offsets(qapp):
    """The Canvas edge target speaks the group point too, not the trunk."""
    from tests.test_group_ties import _choose
    ride = _ride(qapp)
    try:
        _choose(qapp, ride.panel, "tie", "canvas")
        qapp.processEvents()
        group = ride.group_point("center")
        trunk = ride.trunk_rect()
        fx, fy = geometry.fractions("center")
        trunk_point = (trunk["x"] + fx * trunk["width"],
                       trunk["y"] + fy * trunk["height"])
        delta = (group[0] - trunk_point[0], group[1] - trunk_point[1])
        stored = ride.tab._document.get(
            ("containers", 1, "position", "edge"))
        assert ride.panel._position["x"].value() == pytest.approx(
            float(stored["x"]) + delta[0], abs=0.01)
        assert ride.panel._position["y"].value() == pytest.approx(
            float(stored["y"]) + delta[1], abs=0.01)
        point_name, _ox, _oy = geometry.edge_canvas_values(stored, (1920, 1080))
        fx, fy = geometry.fractions(point_name)
        canvas_point = (fx * 1920, fy * 1080)
        anchor_y = ride.group_point("center")[1]
        edit = ride.panel._position["x"]._edit
        QTest.mouseDClick(edit, Qt.MouseButton.LeftButton)
        QTest.keyClick(edit, Qt.Key.Key_A,
                       Qt.KeyboardModifier.ControlModifier)
        QTest.keyClicks(edit, "50")
        QTest.keyClick(edit, Qt.Key.Key_Return)
        qapp.processEvents()
        group_now = ride.group_point("center")
        assert group_now[0] == pytest.approx(canvas_point[0] + 50, abs=1.0), (
            group_now, canvas_point)
        assert group_now[1] == pytest.approx(anchor_y, abs=1.0), group_now
    finally:
        ride.close()


def test_group_box_excludes_renderer_empty_members(qapp):
    """The panel's group box matches the Stage frame, hidden members out."""
    ride = _ride(qapp)
    try:
        theme = _theme()
        theme["containers"].append(
            _container("note", _tie("reference", x=400, y=300), 100, 50, 3))
        ride.tab._document.replace(theme, source=object())
        qapp.processEvents()
        ride.workspace._on_group_selected("reference")
        qapp.processEvents()
        painted = {box.id: {"x": box.x, "y": box.y,
                            "width": box.width, "height": box.height}
                   for box in ride.workspace._boxes()}
        ride.workspace._on_renderer_empty({"note": True})
        ride.workspace._on_grown_rects(painted)
        ride.tab._on_renderer_rects(None)
        qapp.processEvents()
        stage_box = ride.workspace._group_scene()["reference"]["rect"]
        panel_box = ride.panel._group_box_state()["rect"]
        for key in ("x", "y", "width", "height"):
            assert float(panel_box[key]) == pytest.approx(
                float(stage_box[key]), abs=0.01), (key, panel_box, stage_box)
        # The excluded member really is outside the frame: the box is smaller
        # than the union of every painted member.
        union_w = (max(painted[cid]["x"] + painted[cid]["width"]
                       for cid in painted)
                   - min(painted[cid]["x"] for cid in painted))
        assert float(stage_box["width"]) < union_w
    finally:
        ride.close()


def test_group_position_caption_describes_the_group_frame(qapp):
    ride = _ride(qapp)
    try:
        caption = ride.panel._position["marker"].text().lower()
        assert "group frame" in caption, caption
        assert "lead container" not in caption, caption
    finally:
        ride.close()
