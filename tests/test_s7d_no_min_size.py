"""S7d: containers have no min_width/min_height."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_schema_drops_container_min_size():
    from core.theme_schema import normalize_theme
    theme = {"schema_version": 2, "kind": "scripture",
             "canvas": {"width": 1920, "height": 1080},
             "containers": [{"id": "c", "type": "verse", "width": 400,
                             "height": 300, "min_width": 100,
                             "min_height": 50,
                             "blocks": {"text": {}}}]}
    normalized, _report = normalize_theme(theme)
    c = normalized["containers"][0]
    assert "min_width" not in c
    assert "min_height" not in c


def test_panel_has_no_min_size_rows(qapp):
    from PyQt6.QtWidgets import QApplication
    from ui.widgets.theme_designer import ThemePropertyEditor
    app = QApplication.instance() or QApplication([])
    theme = {"schema_version": 2, "kind": "scripture",
             "canvas": {"width": 1920, "height": 1080}, "groups": {},
             "containers": [{"id": "c", "type": "verse", "visible": True,
                             "layer": 0, "width": 400, "height": 300,
                             "position": {"mode": "canvas",
                                          "anchor": "top_left",
                                          "canvas": {"x": 0, "y": 0}},
                             "blocks": {"text": {}, "body": {}}}]}
    w = ThemePropertyEditor()
    w.load_theme(theme)
    w.show()
    w._pages.set_value("container")
    w._on_page("container")
    app.processEvents()
    assert not any(p[-1] in ("min_width", "min_height")
                   for _widget, _spec, p in w._bound_widgets)
    w.close()


def test_resize_below_old_min():
    from ui.widgets.theme_designer import container_geometry as g
    rect = g.resize_with_pin({"x": 0, "y": 0, "width": 400, "height": 300},
                             0, 0, "e", -450, 0)[0]
    assert rect["width"] >= 1
