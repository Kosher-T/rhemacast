"""S7b: Min size matters only while text Autosize is on."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from ui.theme_kit import Switch
from ui.widgets.theme_designer import ThemePropertyEditor


def _app():
    return QApplication.instance() or QApplication([])


def _theme(autosize=False):
    return {"schema_version": 2, "kind": "scripture",
            "canvas": {"width": 1920, "height": 1080}, "groups": {},
            "containers": [{
                "id": "c1", "type": "verse", "visible": True, "layer": 0,
                "position": {"mode": "canvas", "anchor": "top_left",
                             "canvas": {"x": 0, "y": 0}},
                "width": 400, "height": 300,
                "blocks": {"text": {"autosize": autosize, "size": 40,
                                    "min_size": 40}, "body": {}},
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


def test_autosize_off_ignores_min_size(qapp):
    app, w = _setup()
    _bound(w, "size").set_value(8, emit=True)
    app.processEvents()
    assert _value(w, "size") == 8
    assert _value(w, "min_size") == 40
    w.close()


def test_switch_on_writes_only_autosize_in_one_revision(qapp):
    app, w = _setup()
    _bound(w, "size").set_value(8, emit=True)
    app.processEvents()
    switch = _bound(w, "autosize")
    assert isinstance(switch, Switch)
    rev = w._document.revision
    QTest.mouseClick(switch, Qt.MouseButton.LeftButton)
    app.processEvents()
    assert w._document.revision - rev == 1
    assert _value(w, "autosize") is True
    # The floor is not captured from Size: that made the toggle a no-op.
    assert _value(w, "min_size") == 40
    w.close()


def test_on_clamps_only_while_on(qapp):
    app, w = _setup()
    switch = _bound(w, "autosize")
    QTest.mouseClick(switch, Qt.MouseButton.LeftButton)
    app.processEvents()
    _bound(w, "size").set_value(30, emit=True)
    app.processEvents()
    assert _value(w, "size") == 40  # clamped to the existing Min size
    assert _value(w, "min_size") == 40
    _bound(w, "min_size").set_value(50, emit=True)
    app.processEvents()
    assert _value(w, "min_size") == 40
    w.close()


def test_schema_clamps_only_when_autosize_on():
    from core.theme_schema import normalize_theme
    def norm(autosize):
        t = _theme(autosize)
        t["containers"][0]["blocks"]["text"].update({"size": 8, "min_size": 40})
        n, _r = normalize_theme(t)
        return n["containers"][0]["blocks"]["text"]
    assert norm(False)["size"] == 8
    assert norm(True)["size"] == 40
