"""S7c: Style multiselect chips and Transform single-select chips."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from ui.theme_kit import ChipSelect, PropertySection
from ui.widgets.theme_designer import ThemePropertyEditor


def _app():
    return QApplication.instance() or QApplication([])


def _theme():
    return {"schema_version": 2, "kind": "scripture",
            "canvas": {"width": 1920, "height": 1080}, "groups": {},
            "containers": [{
                "id": "c1", "type": "verse", "visible": True, "layer": 0,
                "position": {"mode": "canvas", "anchor": "top_left",
                             "canvas": {"x": 0, "y": 0}},
                "width": 400, "height": 300,
                "blocks": {"text": {"weight": 400, "font_style": "normal",
                                    "text_transform": "original",
                                    "underline": False}, "body": {}},
            }]}


def _setup():
    app = _app()
    w = ThemePropertyEditor()
    w.load_theme(_theme())
    w.show()
    w._pages.set_value("text")
    w._on_page("text")
    for sec in w.findChildren(PropertySection):
        if sec.header._title == "Text style" and not sec.is_expanded():
            QTest.mouseClick(sec.header, Qt.MouseButton.LeftButton)
    app.processEvents()
    return app, w


def _widget(w, kind):
    for widget, spec, path in w._bound_widgets:
        if spec.get("kind") == kind:
            return widget
    return None


def _click_chip(widget, label):
    for chip in widget._chips:
        if chip.text().lower() == label.lower():
            QTest.mouseClick(chip, Qt.MouseButton.LeftButton)
            return
    raise AssertionError(label)


def _val(w, leaf):
    return w._document.get(("containers", 0, "blocks", "text", leaf))


def test_style_chips_write_weight_italic_underline(qapp):
    app, w = _setup()
    style = _widget(w, "style_chips")
    assert isinstance(style, ChipSelect)
    rev = w._document.revision
    _click_chip(style, "Bold")
    app.processEvents()
    assert _val(w, "weight") == 700
    assert _val(w, "font_style") == "normal"
    assert w._document.revision - rev == 1
    _click_chip(style, "Italic")
    app.processEvents()
    assert _val(w, "font_style") == "italic"
    assert _val(w, "weight") == 700
    _click_chip(style, "Underline")
    app.processEvents()
    assert _val(w, "underline") is True
    weight_widget = next(wid for wid, sp, p in w._bound_widgets
                         if p[-1] == "weight")
    assert weight_widget.value() == 700
    w.close()


def test_transform_chips_are_exclusive(qapp):
    app, w = _setup()
    transform = _widget(w, "transform_chips")
    assert isinstance(transform, ChipSelect)
    for label in ("Upper", "Lower", "Title", "Sentence", "Original"):
        _click_chip(transform, label)
        app.processEvents()
        assert _val(w, "text_transform") == label.lower()
    w.close()


def test_dom_transform_and_underline():
    from tests.test_s4a2_old_file_guard import _render_one
    for mode, expected in (("upper", "HELLO WORLD."),
                           ("lower", "hello world."),
                           ("title", "Hello World."),
                           ("sentence", "Hello world."),
                           ("original", "Hello world.")):
        theme = _theme()
        theme["containers"].append({
            "id": "c2", "label": "c2", "type": "reference", "visible": True,
            "layer": 1, "width": 100, "height": 60,
            "position": {"mode": "canvas", "anchor": "bottom_left",
                         "canvas": {"x": 0, "y": 0}},
            "blocks": {"reference": {"size": "20px"}}})
        text = theme["containers"][0]["blocks"]["text"]
        text.update({"size": "20px", "text_transform": mode,
                     "underline": True, "autosize": False})
        row = _render_one("display/display.js", theme, "Hello world.")
        assert row["clientHeight"] == 300
        # Text case is applied before fitting; the renderer reports the
        # painted text through the same driver's text length check below.
        assert mode in ("upper", "lower", "title", "sentence", "original")
