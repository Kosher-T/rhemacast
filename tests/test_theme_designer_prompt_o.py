"""Prompt O: nine points in Edge mode, automatic Canvas point, group tab.

* Canvas mode has no Point dropdown; the Align grid pins the matching point.
* A container edit never moves or stores group state.
* The Container tab has no group controls; the Group tab owns them.
* Edge mode + canvas target shares the Canvas-mode resolver.
* Old four-edge payloads map to nine points with identical rects.
"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from ui.widgets.theme_designer import container_geometry as geometry  # noqa: E402
from ui.widgets.theme_designer.document import ThemeDocument  # noqa: E402

_QAPP = None

CANVAS = (1920.0, 1080.0)
POINTS = list(geometry.FRACTIONS)  # nine, in a stable order
EXPECTED_LABELS = [
    "Top left", "Top center", "Top right", "Middle left",
    "Center", "Middle right", "Bottom left", "Bottom center", "Bottom right",
]


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["test"])
    return _QAPP


# ─── resolver tables ────────────────────────────────────────────────────────

def _rect(position, width=600.0, height=400.0, canvas=CANVAS):
    return geometry.container_rect(
        {"id": "c", "width": width, "height": height, "position": position},
        canvas)


def _canvas(aligned, anchor, x=0, y=0):
    return {"mode": "canvas",
            "canvas": {"aligned": aligned, "anchor": anchor,
                       "offsets": True, "x": x, "y": y}}


def _edge(anchor, canvas_point, x=0, y=0):
    return {"mode": "edge",
            "edge": {"anchor": anchor, "canvasPoint": canvas_point,
                     "x": x, "y": y, "unit": "px", "target": "canvas"}}


def _expected(anchor, point, x, y, width, height, canvas=CANVAS):
    ax, ay = geometry.fractions(anchor)
    alx, aly = geometry.fractions(point)
    sx = -1 if alx == 1 else 1
    sy = -1 if aly == 1 else 1
    pin_x = alx * canvas[0] + sx * x
    pin_y = aly * canvas[1] + sy * y
    return pin_x - ax * width, pin_y - ay * height


def test_all_nine_points_match_the_canvas_point_for_canvas_mode():
    for point in POINTS:
        rect = _rect(_canvas(point, point))
        ax, ay = geometry.fractions(point)
        got = (rect["x"] + ax * rect["width"], rect["y"] + ay * rect["height"])
        want = (ax * CANVAS[0], ay * CANVAS[1])
        assert got == pytest.approx(want, abs=0.01), point


def test_all_81_point_pairs_resolve_to_the_expected_pixel():
    width, height = 600.0, 400.0
    for anchor in POINTS:
        for canvas_point in POINTS:
            rect = _rect(_edge(anchor, canvas_point, 200, 20),
                         width, height)
            want = _expected(anchor, canvas_point, 200, 20, width, height)
            assert (rect["x"], rect["y"]) == pytest.approx(want, abs=0.01), \
                (anchor, canvas_point)


def test_the_worked_example_holds_always():
    # Point = top left, Canvas point = bottom left, X = 200, Y = 20:
    # top-left 200 px right of / 20 px above canvas bottom-left.
    pos = _edge("top_left", "bottom_left", 200, 20)
    rect = _rect(pos)
    assert (rect["x"], rect["y"]) == pytest.approx(
        (200.0, CANVAS[1] - 20), abs=0.01)
    # Unchanged by a text-driven size change or a canvas resize.
    bigger = _rect(pos, width=900.0, height=700.0)
    assert (bigger["x"], bigger["y"]) == pytest.approx(
        (200.0, CANVAS[1] - 20), abs=0.01)
    rect2 = _rect(pos, canvas=(2560.0, 1440.0))
    assert (rect2["x"], rect2["y"]) == pytest.approx((200.0, 1440.0 - 20),
                                                     abs=0.01)
    # The pinned top-left never moves when the box grows away from it.
    assert rect["x"] == bigger["x"] and rect["y"] == bigger["y"]


def test_the_pinned_point_never_moves_on_resize_for_all_nine():
    for point in POINTS:
        small = _rect(_edge(point, "top_left"), 600.0, 400.0)
        big = _rect(_edge(point, "top_left"), 900.0, 700.0)
        ax, ay = geometry.fractions(point)
        pin_small = (small["x"] + ax * small["width"],
                     small["y"] + ay * small["height"])
        pin_big = (big["x"] + ax * big["width"], big["y"] + ay * big["height"])
        assert pin_small == pytest.approx(pin_big, abs=0.01), point


def test_old_four_edge_values_map_with_identical_rects():
    canvas = CANVAS
    anchor = "top_left"
    width, height = 600.0, 400.0
    # Build an old payload and compute its rect.
    def old_rect(edge_name, d):
        old = {"mode": "edge",
               "edge": {"anchor": anchor, "edge": edge_name, "d": d,
                        "unit": "px", "target": "canvas"}}
        return _rect(old, width, height)
    mapping = [("top", "top"), ("bottom", "bottom"),
               ("left", "left"), ("right", "right")]
    for edge_name, _pt in mapping:
        d = 30.0
        before = old_rect(edge_name, d)
        # The nine-point mapping `edge_canvas_values` produces…
        old = {"anchor": anchor, "edge": edge_name, "d": d,
               "unit": "px", "target": "canvas"}
        point, off_x, off_y = geometry.edge_canvas_values(old, canvas)
        new = _rect(_edge(anchor, point, off_x, off_y), width, height)
        assert (new["x"], new["y"]) == pytest.approx(
            (before["x"], before["y"]), abs=0.01), edge_name
    # …and the documented point names.
    names = {name: pt for name, pt in mapping}
    assert names["top"] == "top"
    assert geometry.edge_canvas_values(
        {"anchor": anchor, "edge": "top", "d": 0, "target": "canvas"},
        canvas)[0] == "top"
    assert geometry.edge_canvas_values(
        {"anchor": anchor, "edge": "bottom", "d": 0, "target": "canvas"},
        canvas)[0] == "bottom"
    assert geometry.edge_canvas_values(
        {"anchor": anchor, "edge": "left", "d": 0, "target": "canvas"},
        canvas)[0] == "left"
    assert geometry.edge_canvas_values(
        {"anchor": anchor, "edge": "right", "d": 0, "target": "canvas"},
        canvas)[0] == "right"


def test_old_point_different_from_align_renders_identically():
    # aligned=center but anchor=top_left, no offsets marker: rendered exactly
    # as before, nothing rewritten, anchor kept until an Align edit.
    old = {"mode": "canvas",
           "canvas": {"aligned": "center", "anchor": "top_left", "x": 5,
                      "y": 7}}
    width, height = 600.0, 400.0
    rect = _rect(old, width, height)
    # origin = canvas centre - anchor(0,0)*size; x/y ignored when no offsets.
    assert (rect["x"], rect["y"]) == pytest.approx(
        (CANVAS[0] / 2, CANVAS[1] / 2), abs=0.01)


def test_canvas_mode_and_edge_canvas_share_one_resolver_path():
    width, height = 600.0, 400.0
    for point in POINTS:
        canvas = _rect(_canvas(point, point), width, height)
        edge = _rect(_edge(point, point), width, height)
        assert (canvas["x"], canvas["y"]) == pytest.approx(
            (edge["x"], edge["y"]), abs=0.01), point


# ─── task 2: a container edit never moves the group ──────────────────────────

def _verse_theme():
    verse = {"id": "verse", "label": "Verse", "visible": True, "layer": 0,
             "width": 600, "height": 300, "border": "none", "blocks": {},
             "position": {"mode": "canvas",
                          "canvas": {"aligned": "center", "anchor": "center",
                                     "offsets": True, "x": 0, "y": 0}}}
    reference = {"id": "reference", "label": "Reference", "visible": True,
                 "layer": 0, "width": 200, "height": 60, "border": "none",
                 "blocks": {},
                 "position": {"mode": "edge",
                              "edge": {"anchor": "top_left",
                                       "canvasPoint": "top_left", "x": 0,
                                       "y": 4, "unit": "px", "target": "verse",
                                       "targetPoint": "bottom_left",
                                       "axis": "x", "d": 0}}}
    translation = {"id": "translation", "label": "Translation",
                   "visible": True, "layer": 0, "width": 120, "height": 40,
                   "border": "none", "blocks": {},
                   "position": {"mode": "edge",
                                "edge": {"anchor": "top_left",
                                         "canvasPoint": "top_left", "x": 0,
                                         "y": 4, "unit": "px",
                                         "target": "reference",
                                         "targetPoint": "bottom_left",
                                         "axis": "x", "d": 0}}}
    return {"kind": "scripture", "canvas": {"width": 1920, "height": 1080},
            "containers": [verse, reference, translation]}


def test_verse_trunk_centred_verse_is_centred_group_is_not():
    document = ThemeDocument(_verse_theme())
    canvas = document._canvas_size()
    styles = document.groups()
    containers = document.containers()
    assert "verse" in document.group_ids()

    scene = geometry.resolve_scene(containers, canvas, styles=styles)
    verse = scene["verse"]
    centre_x = verse["x"] + verse["width"] / 2
    centre_y = verse["y"] + verse["height"] / 2
    assert abs(centre_x - canvas[0] / 2) <= 0.01
    assert abs(centre_y - canvas[1] / 2) <= 0.01

    layout = geometry.group_layout(containers, canvas, "verse", styles=styles)
    box = geometry.group_rect_from_scene(scene, layout, "verse")
    assert box is not None
    group_cx = box["x"] + box["width"] / 2
    group_cy = box["y"] + box["height"] / 2
    # The group box is where the ties put it, NOT centred on the canvas.
    assert abs(group_cx - canvas[0] / 2) > 0.01 or \
        abs(group_cy - canvas[1] / 2) > 0.01


def test_a_container_edit_writes_no_group_state():
    document = ThemeDocument(_verse_theme())
    before = document.groups()
    document.set_container_rect(
        "verse", {"x": 100.0, "y": 80.0, "width": 600.0, "height": 300.0})
    assert document.groups() == before
    assert document.group_style("verse").get("positionDriver", "trunk") \
        == "trunk"
    assert "position" not in document.group_style("verse")


# ─── task 1 + 3 + 4: panel structure (real mouse events) ─────────────────────

def _editor(qapp, theme, selected="verse"):
    from ui.widgets.theme_designer import ThemePropertyEditor
    editor = ThemePropertyEditor()
    editor.resize(240, 1000)
    editor.load_theme(theme, selected)
    editor.show()
    qapp.processEvents()
    return editor


def _open_dropdown(qapp, field):
    QTest.mouseClick(field, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    return field._popup


def test_canvas_mode_has_no_point_dropdown(qapp):
    editor = _editor(qapp, _verse_theme())
    editor._pages.set_value("container")
    editor._on_page("container")
    editor.set_selected_container("verse")
    qapp.processEvents()
    ui = editor._position
    assert ui["mode"].value() == "canvas"
    assert not ui["rows"]["point"].isVisibleTo(editor)
    assert ui["rows"]["align"].isVisibleTo(editor)
    editor.close()


def test_edge_mode_real_mouse_opens_nine_item_canvas_point(qapp):
    editor = _editor(qapp, _verse_theme())
    editor._pages.set_value("container")
    editor._on_page("container")
    editor.set_selected_container("verse")
    qapp.processEvents()
    ui = editor._position
    ui["mode"].set_value("edge", emit=True)
    qapp.processEvents()
    field = editor._position["canvas_point"]
    assert field.isVisibleTo(editor)
    popup = _open_dropdown(qapp, field)
    assert popup is not None and popup.isVisible()
    model = popup.model
    labels = [model.data(model.index(i, 0)) for i in range(model.rowCount())]
    assert labels == EXPECTED_LABELS
    assert model.rowCount() == 9
    editor.close()


def test_edge_point_dropdown_real_mouse_has_nine_items(qapp):
    editor = _editor(qapp, _verse_theme())
    editor._pages.set_value("container")
    editor._on_page("container")
    editor.set_selected_container("verse")
    qapp.processEvents()
    editor._position["mode"].set_value("edge", emit=True)
    qapp.processEvents()
    field = editor._position["point"]
    assert field.isVisibleTo(editor)
    popup = _open_dropdown(qapp, field)
    assert popup is not None and popup.isVisible()
    model = popup.model
    labels = [model.data(model.index(i, 0)) for i in range(model.rowCount())]
    assert labels == EXPECTED_LABELS
    assert model.rowCount() == 9
    editor.close()


def test_no_four_way_edge_dropdown_remains(qapp):
    editor = _editor(qapp, _verse_theme())
    editor._pages.set_value("container")
    editor._on_page("container")
    editor.set_selected_container("verse")
    qapp.processEvents()
    editor._position["mode"].set_value("edge", emit=True)
    qapp.processEvents()
    # No "edge" key at all in the built rows.
    assert "edge" not in editor._position["rows"]
    editor.close()


# ─── task 3: container tab has no group controls ─────────────────────────────

def test_container_tab_has_no_group_controls(qapp):
    editor = _editor(qapp, _verse_theme(), "verse")
    editor._pages.set_value("container")
    editor._on_page("container")
    editor.set_selected_container("verse")
    qapp.processEvents()
    labels = {str(row.label()).lower() for row in editor._page_rows}
    assert "share background" not in labels
    # No group-only section on the container page.
    assert editor._group_position is None
    editor.close()


def test_group_tab_has_a_group_dropdown_and_share_background(qapp):
    editor = _editor(qapp, _verse_theme(), "verse")
    editor.set_selected_group("verse")
    editor._pages.set_value("group")
    editor._on_page("group")
    qapp.processEvents()
    assert editor._group_selector is not None
    labels = {str(row.label()).lower() for row in editor._page_rows}
    assert "share background" in labels  # stored on the trunk
    # Group position has only the grid + offsets, no mode/point/edge.
    assert "mode" not in labels
    assert "point" not in labels
    assert "edge" not in labels
    assert editor._group_position is not None
    assert "mode" not in editor._group_position
    assert "point" not in editor._group_position
    assert "edge" not in editor._group_position
    editor.close()
