"""S6c B2/B3: Width/Height edits and growth move the drawn boundary.

Four numbers: stored, Python resolve_scene, renderer DOM, StageSurface overlay
(divided by zoom into design px). Real QTest mouse double-click + type.
"""
import copy
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

import ui.tabs.theme_designer_tab as tabmod
from tests.test_highlight_alignment import _PreviewStub, renderer_rects
from ui.widgets.theme_designer import container_geometry as geometry

SCRIPT = "display/display.js"
EPS = 0.01


def _theme(*, tied=False, autosize=None, order=None):
    c1 = {"id": "c1", "label": "c1", "type": "verse", "visible": True,
          "layer": 0,
          "position": {"mode": "canvas", "anchor": "top_left",
                       "canvas": {"x": 0, "y": 0}},
          "width": 800, "height": 300,
          "blocks": {"text": {"size": "60px", "min_size": "20px",
                              "autosize": True}, "body": {}}}
    if autosize is not None:
        c1["autosize"] = autosize
        c1["max_height"] = 600
    if order is not None:
        c1["blocks"]["text"]["autosize_order"] = order
    pos = ({"mode": "edge", "anchor": "top_left",
            "edge": {"anchor": "top_left", "target": "c1",
                     "targetPoint": "top_right", "x": 0, "y": 0,
                     "unit": "px"}} if tied else
           {"mode": "canvas", "anchor": "bottom_left",
            "canvas": {"x": 0, "y": 0}})
    c2 = {"id": "c2", "label": "c2", "type": "reference", "visible": True,
          "layer": 1, "position": pos, "width": 100, "height": 100,
          "blocks": {"reference": {"size": "20px"}}}
    return {"schema_version": 2, "name": "c", "kind": "scripture",
            "canvas": {"width": 1920, "height": 1080}, "groups": {},
            "containers": [c1, c2]}


def _make_tab(qapp, monkeypatch, theme):
    monkeypatch.setattr(tabmod, "ThemePreview", _PreviewStub)
    tab = tabmod.ThemeDesignerTab()
    tab.resize(1400, 900)
    tab.show()
    qapp.processEvents()
    tab._document.replace(theme, source=object())
    panel = tab._properties_panel
    panel._pages.set_value("container")
    panel._on_page("container")
    qapp.processEvents()
    return tab


def _field(tab, leaf):
    for widget, spec, path in tab._properties_panel._bound_widgets:
        if len(path) >= 2 and path[-1] == leaf and path[0] == "containers":
            return widget
    return None


def _type(tab, leaf, value):
    qapp = tabmod.QApplication.instance()
    field = _field(tab, leaf)
    edit = field.findChild(tabmod.QLineEdit) if hasattr(tabmod, "QLineEdit") else None
    if edit is None:
        from PyQt6.QtWidgets import QLineEdit
        edit = field.findChild(QLineEdit)
    assert edit is not None, leaf
    QTest.mouseDClick(edit, Qt.MouseButton.LeftButton)
    QTest.keyClick(edit, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClicks(edit, str(value))
    QTest.keyClick(edit, Qt.Key.Key_Return)
    qapp.processEvents()


def _overlay_design(tab):
    surf = tab._workspace.canvas.surface
    zoom = getattr(surf, "_zoom", 1.0)
    for box in tab._workspace._boxes():
        if box.id == "c1":
            r = surf._box_rect(box)
            return (r.left() / zoom, r.top() / zoom,
                    r.width() / zoom, r.height() / zoom)
    return None


def _rects(theme_before, theme_after, qapp):
    frames = [{"theme": theme_before, "ids": ["c1"]},
              {"theme": theme_after, "ids": ["c1"]}]
    return renderer_rects(SCRIPT, frames, (1920, 1080))


def _assert_four(tab, leaf, value, before, after, dom_before, dom_after,
                 before_theme, after_theme):
    snap = tab._document.snapshot()
    stored = snap["containers"][0][leaf]
    assert stored == value, (leaf, stored)
    pairs = []
    for th in (before_theme, after_theme):
        pairs.append(geometry.resolve_scene(
            th["containers"], (1920, 1080), styles=th.get("groups") or {})["c1"])
    for idx, dom in enumerate((dom_before, dom_after)):
        r = pairs[idx]
        ov = (before, after)[idx]
        assert abs(r["width"] - dom["width"]) <= EPS, (r, dom)
        assert abs(r["height"] - dom["height"]) <= EPS, (r, dom)
        assert abs(r["width"] - ov[2]) <= 0.6, (r, ov)  # overlay 0.01 px after zoom round
        assert abs(r["height"] - ov[3]) <= 0.6, (r, ov)


@pytest.mark.parametrize("tied", [False, True])
@pytest.mark.parametrize("leaf,value", [("width", 500), ("height", 150)])
def test_width_height_edit_moves_boundary(qapp, monkeypatch, tied, leaf, value):
    theme = _theme(tied=tied)
    tab = _make_tab(qapp, monkeypatch, theme)
    before_overlay = _overlay_design(tab)
    before_theme = copy.deepcopy(tab._document.snapshot())
    _type(tab, leaf, value)
    after_overlay = _overlay_design(tab)
    after_theme = copy.deepcopy(tab._document.snapshot())
    dom = _rects(before_theme, after_theme, qapp)
    _assert_four(tab, leaf, value, before_overlay, after_overlay,
                 dom[0]["c1"]["scene"], dom[1]["c1"]["scene"],
                 before_theme, after_theme)
    tab.close()


def test_grown_boundary_can_follow_both_orders(qapp, monkeypatch):
    from tests.test_s4a2_old_file_guard import _render_one
    for order in ("font-first", "container-first"):
        theme = _theme(autosize=True, order=order)
        theme["containers"][0]["height"] = 150
        theme["containers"][0]["width"] = 400
        tab = _make_tab(qapp, monkeypatch, theme)
        long_text = "lorem ipsum dolor sit amet consectetur " * 12
        rendered = _render_one(SCRIPT, theme, long_text)
        grown_h = rendered["clientHeight"]
        assert grown_h > 150, (order, grown_h)
        # The designer overlay follows the same resolved rect when the grown
        # size is fed through its preview path (the drag/resize entry point).
        tab._workspace._on_canvas_preview("c1", {"x": 0, "y": 0,
                                                  "width": 800,
                                                  "height": grown_h})
        qapp.processEvents()
        ov = _overlay_design(tab)
        assert abs(ov[3] - grown_h) <= 0.6, (order, ov, grown_h)
        tab.close()
