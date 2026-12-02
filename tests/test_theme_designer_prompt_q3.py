"""Prompt Q3: double click selects the exact item in the left sidebar."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

import PyQt6.QtWebEngineWidgets  # noqa: E402,F401
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from ui.widgets.theme_designer.document import ThemeDocument  # noqa: E402

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts,
                              True)
    _QAPP = QApplication.instance() or QApplication(["test"])
    return _QAPP


def _c(cid, x, y, w=150, h=100, layer=0):
    return {"id": cid, "label": cid, "visible": True, "layer": layer,
            "width": w, "height": h, "border": "none", "blocks": {},
            "position": {"mode": "canvas", "anchor": "top_left",
                         "canvas": {"x": x, "y": y}}}


def test_double_click_container_selects_exact_container_tab(qapp):
    from ui.tabs.theme_designer_tab import ThemeDesignerTab
    tab = ThemeDesignerTab()
    theme = {"kind": "scripture", "canvas": {"width": 1920, "height": 1080},
             "containers": [_c("a", 0, 0), _c("b", 500, 500)]}
    tab._working_theme = theme
    tab._workspace.bind_document(ThemeDocument(theme), "a")
    tab.show(); qapp.processEvents()
    surf = tab._workspace.canvas.surface
    box = next(b for b in surf._boxes if b.id == "b")
    pos = surf._box_rect(box).center().toPoint()
    # first click then double click through the Qt event loop
    QTest.mouseClick(surf, Qt.MouseButton.LeftButton, pos=pos); qapp.processEvents()
    QTest.mouseDClick(surf, Qt.MouseButton.LeftButton, pos=pos); qapp.processEvents()
    panel = tab._properties_panel
    assert panel._page() == "container", panel._page()
    assert tab._container_ids()[panel._container_index] == "b" or \
        panel._selected_id == "b" or tab._selected_container_id == "b"
    assert tab._selected_container_id == "b"
    tab.close()


def test_double_click_branch_inside_group_selects_branch(qapp):
    from ui.tabs.theme_designer_tab import ThemeDesignerTab
    tab = ThemeDesignerTab()
    branch = _c("branch", 200, 0, layer=1)
    branch["position"] = {"mode": "edge", "anchor": "top_left",
        "edge": {"anchor": "top_left", "target": "trunk",
                 "targetPoint": "top_left", "x": 0, "y": 0, "unit": "px"}}
    theme = {"kind": "scripture", "canvas": {"width": 1920, "height": 1080},
             "containers": [_c("trunk", 0, 0), branch]}
    doc = ThemeDocument(theme)
    tab._working_theme = theme
    tab._workspace.bind_document(doc, "trunk"); tab.show(); qapp.processEvents()
    surf = tab._workspace.canvas.surface; qapp.processEvents()
    box = next(b for b in surf._boxes if b.id == "branch")
    pos = surf._box_rect(box).center().toPoint()
    QTest.mouseClick(surf, Qt.MouseButton.LeftButton, pos=pos); qapp.processEvents()
    QTest.mouseDClick(surf, Qt.MouseButton.LeftButton, pos=pos); qapp.processEvents()
    panel = tab._properties_panel
    assert panel._page() == "container"
    assert tab._selected_container_id == "branch"  # not trunk, not group
    assert panel._pages.value() != "group" if hasattr(panel._pages, "value") else True
    tab.close()
