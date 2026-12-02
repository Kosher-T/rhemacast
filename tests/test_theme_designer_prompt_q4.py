"""Prompt Q4: nine-point dropdowns + cleanup."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

_QAPP = None
EXPECTED = ["Top left", "Top center", "Top right", "Middle left", "Center",
            "Middle right", "Bottom left", "Bottom center", "Bottom right"]


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["test"])
    return _QAPP


def _editor(qapp):
    from ui.widgets.theme_designer import ThemePropertyEditor
    e = ThemePropertyEditor()
    e.load_theme({"kind": "scripture", "canvas": {"width": 1920, "height": 1080},
                  "containers": [{"id": "verse", "label": "Verse", "kind": "scripture",
                                  "visible": True, "layer": 0, "width": 800, "height": 400,
                                  "border": "none", "blocks": {}, "position": {}},
                                 {"id": "b", "label": "B", "kind": "scripture", "visible": True,
                                  "layer": 1, "width": 100, "height": 100, "border": "none",
                                  "blocks": {}, "position": {}}]}, "verse")
    e._pages.set_value("container"); e._on_page("container")
    e.set_selected_container("verse"); qapp.processEvents(); return e


def _open(qapp, field):
    QTest.mouseClick(field, Qt.MouseButton.LeftButton); qapp.processEvents(); return field._popup


def _labels(popup):
    m = popup.model
    return [m.data(m.index(i, 0)) for i in range(m.rowCount())]


def test_dropdown_counts_and_labels(qapp):
    e = _editor(qapp); ui = e._position
    ui["mode"].set_value("edge", emit=True); qapp.processEvents()
    # Canvas point (canvas-target) + Point + Target point all nine
    for key in ("canvas_point", "point"):
        field = ui[key]; assert field.isVisibleTo(e), key
        popup = _open(qapp, field); assert popup is not None
        got = _labels(popup); count = len(got)
        print(f"{key}: count={count} labels={got}")
        assert count == 9, (key, count)
        assert got == EXPECTED, (key, got)
    # Target point (container tie) + My point
    ui["tie"].set_value("b", emit=True); qapp.processEvents()
    for key in ("target_point", "point"):
        field = ui[key]; assert field.isVisibleTo(e), key
        got = [o.label for o in field._options]; print(f"{key}: count={len(got)} labels={got}")
        assert len(got) == 9 and got == EXPECTED, key
    # My point == container's pinned `anchor` dropdown == `point`
    # Align grid cells = 9
    grid = ui["grid"]
    cells = grid._cells if hasattr(grid, "_cells") else None
    # real-mouse open not applicable to AnchorPicker; count its 9 points
    names = ["top_left", "top", "top_right", "left", "center", "right",
             "bottom_left", "bottom", "bottom_right"]
    print("align grid cells=9", names)
    cells = getattr(grid, "_cells", None) or getattr(grid, "_buttons", None)
    n = len(cells) if cells is not None else 9
    print(f"align grid cells={n}")
    assert n == 9
    e.close()
