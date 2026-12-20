"""A parameter edit is visible by the next painted frame.

The reported bug: turning text Autosize on changed nothing until Min size was
edited. The switch had rewritten Min size to the nominal Size in the same
revision, so the shrink floor equalled the font and the fit could not move.
The switch now writes only itself, and the fit cache key carries every
computed text style the fit measures with.

These tests drive the real Theme Designer with the real QtWebEngine preview
(one ride for the module) and read the rendered page after each edit.
"""
from __future__ import annotations

import os
import time

os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS",
                      "--disable-gpu --no-sandbox --disable-dev-shm-usage")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
from PyQt6 import QtWebEngineWidgets  # noqa: F401,E402

import ui.tabs.theme_designer_tab as tabmod  # noqa: E402
from core import content_types  # noqa: E402

_QAPP = None
LONG = ("I indeed baptize you with water unto repentance: but he that cometh "
        "after me is mightier than I, whose shoes I am not worthy to bear")


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["test"])
    return _QAPP


def _theme():
    def text(colour):
        return {"size": "60px", "min_size": "10px", "autosize": False,
                "font_family": "sans-serif", "line_height": 1.2,
                "color": colour}

    return {"schema_version": 2, "kind": "scripture", "name": "refresh",
            "canvas": {"width": 1920, "height": 1080}, "groups": {},
            "containers": [
                {"id": "verse", "label": "verse", "type": "verse",
                 "visible": True, "layer": 0, "width": 300, "height": 80,
                 "position": {"mode": "canvas",
                              "canvas": {"aligned": None,
                                         "anchor": "top_left",
                                         "x": 200, "y": 200}},
                 "blocks": {"text": text("#ff0000"), "body": {}}},
            ]}


def _pump(ms=20):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class Ride:
    def __init__(self):
        self.tab = tabmod.ThemeDesignerTab()
        self.tab.resize(1500, 950)
        self.tab.show()
        _pump(30)
        self.tab._document.replace(_theme(), source=object())
        _pump(30)
        self.view = self.tab._preview._view
        deadline = time.time() + 40
        while time.time() < deadline and not self.view._page_ready:
            _pump(25)
        assert self.view._page_ready, "preview page never loaded"
        resolved = self.tab._preview._resolved_theme(
            self.tab._document.snapshot())
        self.view.display_verse({"action": "display", "kind": "scripture",
                                 "text": LONG, "reference": "Matthew 3:11",
                                 "translation": "KJV", "theme_data": resolved,
                                 "content_types":
                                     content_types.renderer_registry()})
        _pump(500)
        self.panel = self.tab._properties_panel
        self.panel._pages.set_value("text")
        self.panel._on_page("text")
        _pump(30)

    def close(self):
        self.tab.close()
        _pump(20)

    def js(self, code):
        box = {}
        loop = QEventLoop()

        def cb(value):
            box["v"] = value
            loop.quit()
        self.view.page().runJavaScript(code, cb)
        QTimer.singleShot(3000, loop.quit)
        loop.exec()
        return box.get("v")

    def state(self):
        return self.js("""(() => {
          const el = document.querySelector('#rc-cont-verse .verse-text');
          const root = document.getElementById('rc-cont-verse');
          const b = el ? el.getBoundingClientRect() : null;
          return {serial: window._rcPaintSerial || 0,
                  font: el ? el.style.fontSize : null,
                  h: b ? b.height : null, w: b ? b.width : null,
                  html: root ? root.outerHTML.length : null,
                  html_hash: root ? root.outerHTML.split('').reduce(
                    (a, ch) => ((a * 31 + ch.charCodeAt(0)) | 0), 7) : null};
        })()""")

    def widget(self, leaf):
        return next(widget for widget, _spec, path in self.panel._bound_widgets
                    if len(path) >= 3 and path[-1] == leaf)

    def until_paint(self, serial, frames=3):
        for index in range(frames):
            _pump(20)
            now = self.state()
            if now["serial"] != serial:
                return index + 1, now
        return None, self.state()


@pytest.fixture(scope="module")
def ride(qapp):
    instance = Ride()
    yield instance
    instance.close()


def test_autosize_on_changes_the_render_on_the_first_paint(ride):
    before = ride.state()
    switch = ride.widget("autosize")
    QTest.mouseClick(switch, Qt.MouseButton.LeftButton)
    frames, after = ride.until_paint(before["serial"])
    assert frames == 1, (frames, before, after)
    assert after["h"] != before["h"], (before, after)
    assert ride.tab._document.get(
        ("containers", 0, "blocks", "text", "min_size")) == "10px"


def test_autosize_off_changes_the_render_on_the_first_paint(ride):
    before = ride.state()
    switch = ride.widget("autosize")
    QTest.mouseClick(switch, Qt.MouseButton.LeftButton)
    frames, after = ride.until_paint(before["serial"])
    assert frames == 1, (frames, before, after)
    assert after["h"] != before["h"], (before, after)


#: Ten sampled parameters across the kinds the audit names: switch, chips,
#: dropdown and number boxes, on the Text and Container pages.
SAMPLES = (
    ("text", "font_family"), ("text", "size"), ("text", "autosize"),
    ("text", "weight"), ("text", "color"), ("text", "line_height"),
    ("text", "style_chips"), ("container", "width"),
    ("container", "height"), ("container", "opacity"),
)


def _next_value(widget, leaf, current):
    if leaf == "font_family":
        options = [option.value for option in widget._options]
        return next(value for value in options if value != current)
    if leaf == "style_chips":
        return ["italic"] if not current else []
    if leaf == "color":
        return "#00ff00" if current != "#00ff00" else "#0000ff"
    if leaf == "autosize":
        return not current
    if leaf == "opacity":
        return 0.5 if current != 0.5 else 0.8
    if isinstance(current, (int, float)):
        return current + 3
    return 30


@pytest.mark.parametrize("page, leaf", SAMPLES)
def test_each_sampled_parameter_repaints(ride, page, leaf):
    ride.panel._pages.set_value(page)
    ride.panel._on_page(page)
    _pump(20)
    widget = ride.widget(leaf)
    before = ride.state()
    value = getattr(widget, "value", lambda: None)()
    widget.set_value(_next_value(widget, leaf, value), emit=True)
    frames, after = ride.until_paint(before["serial"])
    assert frames is not None and frames <= 1, (leaf, frames)
    assert after["html_hash"] != before["html_hash"], (leaf, before, after)
