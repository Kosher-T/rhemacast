"""S6a A2: Size >= Min size, Min size <= Size, one revision per clamp."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from ui.theme_kit import Switch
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
                "blocks": {"text": {"autosize": False, "size": 40,
                                    "min_size": 20}, "body": {}},
            }]}


def _setup():
    app = _app()
    w = ThemePropertyEditor()
    w.load_theme(_theme())
    w.show()
    w._pages.set_value("text")
    w._on_page("text")
    app.processEvents()
    return app, w


def _bound(w, leaf):
    for widget, spec, path in w._bound_widgets:
        if len(path) >= 3 and path[-1] == leaf:
            return widget
    return None


def _value(w, leaf):
    return w._document.get(("containers", 0, "blocks", "text", leaf))


def test_min_above_size_clamps_to_size_one_revision(qapp):
    app, w = _setup()
    field = _bound(w, "min_size")
    before = w._document.snapshot()
    rev = w._document.revision
    field.set_value(50, emit=True)
    app.processEvents()
    assert _value(w, "min_size") == 40, _value(w, "min_size")
    assert w._document.revision - rev == 1
    w._document.replace(before, source=object())
    app.processEvents()
    assert _value(w, "min_size") == 20
    w.close()


def test_size_below_min_clamps_to_min_one_revision(qapp):
    app, w = _setup()
    field = _bound(w, "size")
    before = w._document.snapshot()
    rev = w._document.revision
    field.set_value(10, emit=True)
    app.processEvents()
    assert _value(w, "size") == 20, _value(w, "size")
    assert w._document.revision - rev == 1
    w._document.replace(before, source=object())
    app.processEvents()
    assert _value(w, "size") == 40
    w.close()


def test_schema_clamps_size_at_min_on_load():
    from core.theme_schema import normalize_theme
    theme = {"schema_version": 2, "kind": "scripture",
             "canvas": {"width": 1920, "height": 1080},
             "containers": [{"id": "c", "type": "verse", "width": 400,
                             "height": 300,
                             "blocks": {"text": {"size": 10,
                                                 "min_size": 20}}}]}
    normalized, _report = normalize_theme(theme)
    text = normalized["containers"][0]["blocks"]["text"]
    assert text["size"] == 20
    assert text["min_size"] == 20
