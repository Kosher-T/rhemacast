"""S6a A1: Font section order and fully hidden autosize rows (real QTest)."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLabel

from ui.theme_kit import PropertyRow, Switch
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
                "blocks": {"text": {"autosize": autosize, "size": "40px",
                                    "min_size": "20px"}, "body": {}},
            }]}


def _setup(autosize):
    app = _app()
    w = ThemePropertyEditor()
    w.load_theme(_theme(autosize))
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


def _row(widget):
    p = widget
    while p is not None and not isinstance(p, PropertyRow):
        p = p.parentWidget()
    return p


def _visible(w, leaf):
    widget = _bound(w, leaf)
    row = _row(widget) if widget is not None else None
    labels = row.findChildren(QLabel) if row is not None else []
    return (bool(widget and widget.isVisible()),
            bool(row and row.isVisible()),
            any(l.text() in ("Min size", "Resize order") and l.isVisible()
                for l in labels))


def _order(w):
    keys = ("font_family", "size", "autosize", "min_size",
            "autosize_order", "weight", "font_style")
    return [p[-1] for _wid, _sp, p in w._bound_widgets
            if len(p) >= 3 and p[-1] in keys and p[1] == 0]


def test_autosize_off_hides_whole_rows(qapp):
    app, w = _setup(False)
    for leaf in ("min_size", "autosize_order"):
        widget_vis, row_vis, label_vis = _visible(w, leaf)
        assert not widget_vis and not row_vis and not label_vis, (leaf, _visible(w, leaf))
    cap = getattr(w, "_autosize_caption", None)
    assert cap is None or not cap.isVisible()
    w.close()


def test_click_autosize_shows_rows_and_keeps_order(qapp):
    app, w = _setup(False)
    switch = _bound(w, "autosize")
    assert isinstance(switch, Switch)
    QTest.mouseClick(switch, Qt.MouseButton.LeftButton)
    app.processEvents()
    for leaf in ("min_size", "autosize_order"):
        widget_vis, row_vis, label_vis = _visible(w, leaf)
        assert widget_vis and row_vis and label_vis, (leaf, _visible(w, leaf))
    cap = getattr(w, "_autosize_caption", None)
    assert cap is not None and cap.isVisible()
    assert _order(w)[:5] == ["font_family", "size", "autosize",
                             "min_size", "autosize_order"], _order(w)
    w.close()
