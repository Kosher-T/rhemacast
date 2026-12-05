"""S7a: container growth ignores text Autosize; painted rects move overlay."""
import copy
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLineEdit

import ui.tabs.theme_designer_tab as tabmod
from tests.test_highlight_alignment import _PreviewStub
from tests.test_s4a2_old_file_guard import _render_one

SCRIPT = "display/display.js"


def _theme(*, text_autosize=True, autosize=True, order=None, height=150):
    c1 = {"id": "c1", "label": "c1", "type": "verse", "visible": True,
          "layer": 0,
          "position": {"mode": "canvas", "anchor": "top_left",
                       "canvas": {"x": 0, "y": 0}},
          "width": 400, "height": height, "autosize": autosize,
          "max_height": 300,
          "blocks": {"text": {"size": "60px", "min_size": "20px",
                              "autosize": text_autosize,
                              "font_family": "sans-serif",
                              "line_height": 1.2}, "body": {}}}
    if order is not None:
        c1["blocks"]["text"]["autosize_order"] = order
    c2 = {"id": "c2", "label": "c2", "type": "reference", "visible": True,
          "layer": 1,
          "position": {"mode": "canvas", "anchor": "bottom_left",
                       "canvas": {"x": 0, "y": 0}},
          "width": 100, "height": 60, "blocks": {"reference": {"size": "20px"}}}
    return {"schema_version": 2, "name": "s7a", "kind": "scripture",
            "canvas": {"width": 1920, "height": 1080}, "groups": {},
            "containers": [c1, c2]}


def _text():
    return "lorem ipsum dolor sit amet consectetur " * 12


def _tab(qapp, monkeypatch, theme):
    monkeypatch.setattr(tabmod, "ThemePreview", _PreviewStub)
    tab = tabmod.ThemeDesignerTab()
    tab.resize(1400, 900)
    tab.show()
    qapp.processEvents()
    tab._document.replace(theme, source=object())
    qapp.processEvents()
    return tab


def _overlay_h(tab):
    surf = tab._workspace.canvas.surface
    zoom = getattr(surf, "_zoom", 1.0)
    for box in tab._workspace._boxes():
        if box.id == "c1":
            return surf._box_rect(box).height() / zoom
    return None


def test_text_autosize_off_container_grows_dom(qapp):
    theme = _theme(text_autosize=False)
    row = _render_one(SCRIPT, theme, _text())
    assert row["clientHeight"] > 150, row
    assert row["font"] == pytest.approx(60, abs=0.6), row


def test_overlay_follows_painted_rect_without_click(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch, _theme(text_autosize=False))
    before = _overlay_h(tab)
    painted = _render_one(SCRIPT, tab._document.snapshot(), _text())
    qapp.processEvents()
    QTest.qWait(16)
    tab._workspace._on_grown_rects({
        "c1": {"x": 0, "y": 0, "width": 400,
               "height": painted["clientHeight"]}})
    qapp.processEvents()
    after = _overlay_h(tab)
    assert abs(after - painted["clientHeight"]) <= 0.5, (before, after, painted)
    tab.close()


def test_panel_edit_moves_overlay_without_focus_change(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch, _theme(text_autosize=False))
    before = _overlay_h(tab)
    panel = tab._properties_panel
    panel._pages.set_value("container")
    panel._on_page("container")
    qapp.processEvents()
    field = next(w for w, s, p in panel._bound_widgets
                 if len(p) >= 2 and p[-1] == "height" and p[0] == "containers")
    edit = field.findChild(QLineEdit)
    QTest.mouseDClick(edit, Qt.MouseButton.LeftButton)
    QTest.keyClick(edit, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClicks(edit, "120")
    QTest.keyClick(edit, Qt.Key.Key_Return)
    qapp.processEvents()
    after = _overlay_h(tab)
    assert abs(after - 120) <= 0.5, (before, after)
    tab.close()


def test_no_overlay_traffic_when_rect_unchanged(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch, _theme(text_autosize=False))
    before = tab._workspace._overlay_update_count
    rect = {"c1": {"x": 0, "y": 0, "width": 400, "height": 150}}
    tab._workspace._on_grown_rects(rect)
    tab._workspace._on_grown_rects(rect)  # identical again
    # S8: the painted rect is overlay-only, so an update is counted on the
    # workspace instead of being re-emitted as a preview theme change.
    assert tab._workspace._overlay_update_count - before == 1
    tab.close()
