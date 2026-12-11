"""Item 2: autosize off hides Min size, Resize order and caption everywhere."""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

from ui.theme_kit import PropertySection, Switch
from ui.widgets.theme_designer import ThemePropertyEditor
from tools.frame_capture import Ride, pump

LEAVES = ("min_size", "autosize_order")


def _container(i, autosize):
    return {"id": f"c{i}", "type": "verse", "visible": True, "layer": i - 1,
            "position": {"mode": "canvas", "anchor": "top_left",
                         "canvas": {"x": 0, "y": 0}},
            "width": 400, "height": 300,
            "blocks": {"text": {"autosize": autosize, "size": 40},
                       "body": {}}}


def _theme(c1=False, c2=True):
    return {"schema_version": 2, "name": "autosize-visibility",
            "kind": "scripture", "canvas": {"width": 1920, "height": 1080},
            "groups": {}, "containers": [_container(1, c1), _container(2, c2)]}


def _open_text(panel, page="text"):
    panel._pages.set_value(page)
    panel._on_page(page)
    pump(20)
    for sec in panel.findChildren(PropertySection):
        if sec.header._title == "Font" and not sec.is_expanded():
            QTest.mouseClick(sec.header, Qt.MouseButton.LeftButton)
            pump(20)
            break


def _prefix(panel):
    return ("containers", panel._container_index, "blocks", "text")


def _assert_autosize_rows(panel, expected):
    prefix = _prefix(panel)
    assert panel._document.get(prefix + ("autosize",)) is expected
    for leaf in LEAVES:
        row = panel._bound_rows.get(prefix + (leaf,))
        assert row is not None, leaf
        assert row.isVisible() is expected, (leaf, expected)
    caption = panel._autosize_caption
    assert caption is not None
    assert caption.isVisible() is expected
    assert (caption.text() != "") is expected
    if expected:
        assert caption.text() in ("Font shrinks first.", "Container grows first.")
    if expected:
        order = (panel._document.get(prefix + ("autosize_order",))
                 if panel._document is not None else None) or "font-first"
        assert caption.text() == ("Font shrinks first." if order == "font-first"
                                  else "Container grows first.")


def _find_switch(panel):
    prefix = _prefix(panel)
    widget = next(w for w, _spec, path in panel._bound_widgets
                  if tuple(path) == prefix + ("autosize",))
    assert isinstance(widget, Switch)
    return widget


def _check_left(qapp):
    w = ThemePropertyEditor()
    w.load_theme(_theme(c1=False, c2=True), "c1")
    w.show(); qapp.processEvents(); _open_text(w); pump(30)
    _assert_autosize_rows(w, False)
    QTest.mouseClick(_find_switch(w), Qt.MouseButton.LeftButton)
    pump(30); _assert_autosize_rows(w, True)
    QTest.mouseClick(_find_switch(w), Qt.MouseButton.LeftButton)
    pump(30); _assert_autosize_rows(w, False)
    w.set_selected_container("c2"); pump(30); _assert_autosize_rows(w, True)
    w.set_selected_container("c1"); pump(30); _assert_autosize_rows(w, False)
    return w


def test_left_panel_all_triggers(qapp):
    """Inventory 13: first open, one toggle, selection, replace, external edit."""
    w = _check_left(qapp)
    # Theme switch / replace.
    w._document.replace(_theme(c1=True, c2=False), source=object())
    pump(30); _assert_autosize_rows(w, True)
    w._document.replace(_theme(c1=False, c2=True), source=object())
    pump(30); _assert_autosize_rows(w, False)
    # External edit against the currently selected container.
    w._document.set(("containers", w._container_index, "blocks", "text",
                     "autosize"), True, source=object())
    pump(30); _assert_autosize_rows(w, True)
    w._document.set(("containers", w._container_index, "blocks", "text",
                     "autosize"), False, source=object())
    pump(30); _assert_autosize_rows(w, False)
    w.close()


def test_stage_text_panel_all_triggers(qapp, monkeypatch):
    """Inventory 13 in the stage text panel, keyed rebind, no rebuild."""
    r = Ride(_theme(c1=False, c2=True))
    panel = r.tab._workspace.text_panel
    _open_text(panel); pump(30); _assert_autosize_rows(panel, False)

    rebuilds = {"n": 0}
    original_rebuild = panel._rebuild
    def counted_rebuild(*args, **kwargs):
        rebuilds["n"] += 1
        return original_rebuild(*args, **kwargs)
    monkeypatch.setattr(panel, "_rebuild", counted_rebuild)

    QTest.mouseClick(_find_switch(panel), Qt.MouseButton.LeftButton)
    pump(30); _assert_autosize_rows(panel, True)
    QTest.mouseClick(_find_switch(panel), Qt.MouseButton.LeftButton)
    pump(30); _assert_autosize_rows(panel, False)
    panel.set_selected_container("c2"); pump(30); _assert_autosize_rows(panel, True)
    panel.set_selected_container("c1"); pump(30); _assert_autosize_rows(panel, False)
    panel._document.replace(_theme(c1=True, c2=False), source=object())
    pump(30); _assert_autosize_rows(panel, True)
    panel._document.replace(_theme(c1=False, c2=True), source=object())
    pump(30); _assert_autosize_rows(panel, False)
    rebuilds["n"] = 0  # full replacement may rebuild; autosize edits may not
    panel._document.set(("containers", panel._container_index, "blocks", "text",
                         "autosize"), True, source=object())
    pump(30); _assert_autosize_rows(panel, True)
    panel._document.set(("containers", panel._container_index, "blocks", "text",
                         "autosize"), False, source=object())
    pump(30); _assert_autosize_rows(panel, False)
    assert rebuilds["n"] == 0
    r.close()
