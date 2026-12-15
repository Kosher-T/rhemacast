"""Verse number styling section: gated on verse num on, and its rows.

Inventory in docs/POLISH_verse_num_styling.md. Real QTest events on a shown
Theme Designer text panel.
"""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from ui.theme_kit import PropertySection
from ui.widgets.theme_designer import ThemePropertyEditor


def _app():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _reset_state():
    from ui.theme_kit import panel_state
    panel_state.reset_cache()
    try:
        from core.database import set_setting
        set_setting("ui.designer.panel.container", "")
    except Exception:
        pass
    panel_state.reset_cache()


def _container(cid, index, *, kind="verse", verse_on=True):
    c = {"id": cid, "label": cid, "type": kind, "visible": True,
         "layer": index, "position": {"mode": "canvas", "anchor": "top_left",
                                      "canvas": {"x": 0, "y": 0}},
         "width": 400, "height": 300,
         "blocks": {"text": {}, "body": {}}}
    # Absent means on (schema default), so the off case stores False.
    c["show_verse_numbers"] = bool(verse_on)
    return c


def _make(container):
    _reset_state()
    editor = ThemePropertyEditor(text_only=True)
    editor.load_theme({"kind": "scripture",
                       "canvas": {"width": 1920, "height": 1080},
                       "groups": {}, "containers": [container]})
    editor.show()
    _app().processEvents()
    return editor


def _section(editor):
    for sec in editor.findChildren(PropertySection):
        if sec.header._title == "Verse numbers":
            return sec
    raise AssertionError("Verse numbers section not built")


def test_section_hidden_when_verse_num_is_off(qapp):
    """Inventory 2: Verse numbers rows appear only when the number is on."""
    on = _make(_container("c1", 0, verse_on=True))
    assert _section(on).isVisible(), "verse num on must show the section"
    on.close()

    off = _make(_container("c1", 0, verse_on=False))
    assert not _section(off).isVisible(), "verse num off must hide the section"
    off.close()


def test_section_hidden_for_non_verse_container(qapp):
    """Inventory 1: only verse containers own the Verse numbers section."""
    editor = _make(_container("c1", 0, kind="translation", verse_on=True))
    assert not _section(editor).isVisible()
    editor.close()


def _bound(editor, leaf):
    for widget, spec, path in editor._bound_widgets:
        p = tuple(path)
        if p[-1] == leaf and "verse_num" in p:
            return widget, tuple(p)
    raise AssertionError(leaf)


def test_verse_num_styling_rows_are_bound_to_the_schema_paths(qapp):
    """Inventory 1+4: every supported sub-style has one bound row."""
    editor = _make(_container("c1", 0))
    prefix = ("containers", 0, "blocks", "text", "verse_num")
    for leaf in ("mode", "font_family", "size", "weight", "opacity", "color",
                 "line_height", "vertical_align", "margin_right"):
        _widget, path = _bound(editor, leaf)
        assert path == prefix + (leaf,), path
    editor.close()


def test_line_height_edit_writes_verse_num_line_height(qapp):
    """Inventory 4: the new Line height row writes the stored path."""
    editor = _make(_container("c1", 0))
    widget, path = _bound(editor, "line_height")
    QTest.mouseDClick(widget._edit, Qt.MouseButton.LeftButton)
    QTest.keyClick(widget._edit, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClicks(widget._edit, "1.5")
    QTest.keyClick(widget._edit, Qt.Key.Key_Return)
    qapp.processEvents()
    assert editor._document.get(path) == 1.5
    editor.close()


def test_font_inherit_is_stored_verbatim(qapp):
    """Inventory 4: Inherit is a real value, not an expanded font stack."""
    editor = _make(_container("c1", 0))
    widget, path = _bound(editor, "font_family")
    widget.set_value("inherit", emit=True)
    qapp.processEvents()
    assert editor._document.get(path) == "inherit"
    editor.close()
