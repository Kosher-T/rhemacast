"""Ctrl+Z works repeatedly, whichever widget holds focus.

Every container-strip rebuild used to reparent its visible rows to nothing
without hiding them first, so each row became a visible top-level window and
could take activation away from the designer tab. The window-level undo
shortcut then stopped firing after the first undo. These tests drive real key
events, with no click between them, and require five undos and five redos to
work from the Stage, from a panel control and from the WebEngine preview.
"""
from __future__ import annotations

import os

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

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["test"])
    return _QAPP


def _theme():
    return {"schema_version": 2, "kind": "scripture",
            "canvas": {"width": 1920, "height": 1080}, "groups": {},
            "containers": [
                {"id": "a", "label": "a", "type": "verse", "visible": True,
                 "layer": 0, "width": 300, "height": 200,
                 "position": {"mode": "canvas",
                              "canvas": {"aligned": None,
                                         "anchor": "top_left",
                                         "x": 100, "y": 100}},
                 "blocks": {"text": {"size": 40, "min_size": 4,
                                     "color": "#ffffff"}}},
                {"id": "b", "label": "b", "type": "reference",
                 "visible": True, "layer": 1, "width": 200, "height": 100,
                 "position": {"mode": "canvas",
                              "canvas": {"aligned": None,
                                         "anchor": "top_left",
                                         "x": 500, "y": 400}},
                 "blocks": {"text": {"size": 20}}},
            ]}


def _pump(ms=20):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def _open_tab(qapp, monkeypatch, *, real_preview=False):
    if not real_preview:
        from tests.test_highlight_alignment import _PreviewStub
        monkeypatch.setattr(tabmod, "ThemePreview", _PreviewStub)
    tab = tabmod.ThemeDesignerTab()
    tab.resize(1200, 800)
    tab.show()
    tab.activateWindow()
    _pump(50)
    tab._document.replace(_theme(), source=object())
    _pump(50)
    return tab


def _push(document, count=5):
    for index in range(count):
        document.set(("containers", 0, "blocks", "text", "size"),
                     41 + index)


SIZE = ("containers", 0, "blocks", "text", "size")


def _five_undos_and_redos(qapp, tab, widget):
    """Five Ctrl+Z then five Ctrl+Shift+Z on one widget, no click between."""
    _push(tab._document, 5)
    original = tab._document.get(SIZE)
    widget.setFocus()
    _pump(30)
    for _ in range(5):
        QTest.keyClick(widget, Qt.Key.Key_Z,
                       Qt.KeyboardModifier.ControlModifier)
        _pump(20)
    undone = tab._document.get(SIZE)
    for _ in range(5):
        QTest.keyClick(widget, Qt.Key.Key_Z,
                       Qt.KeyboardModifier.ControlModifier
                       | Qt.KeyboardModifier.ShiftModifier)
        _pump(20)
    redone = tab._document.get(SIZE)
    return original, undone, redone


def test_strip_rebuild_leaves_no_visible_top_level_rows(qapp, monkeypatch):
    tab = _open_tab(qapp, monkeypatch)
    try:
        _push(tab._document, 3)
        # processEvents, not a nested loop: DeferredDelete must not run yet.
        qapp.processEvents()
        assert tab._workspace.strip.body.rows
        leaked = [w for w in QApplication.topLevelWidgets()
                  if w.isVisible() and w.metaObject().className()
                  == "QAbstractButton"]
        assert leaked == [], [(w.geometry().getRect(),
                               w.accessibleName()) for w in leaked]
    finally:
        tab.close()


def test_five_undos_and_redos_from_the_stage(qapp, monkeypatch):
    tab = _open_tab(qapp, monkeypatch)
    try:
        before = tab._document.get(SIZE)
        original, undone, redone = _five_undos_and_redos(
            qapp, tab, tab._workspace.canvas.surface)
        assert undone == before, (original, undone)
        assert redone == original
    finally:
        tab.close()


def test_five_undos_and_redos_from_a_panel_control(qapp, monkeypatch):
    tab = _open_tab(qapp, monkeypatch)
    try:
        panel = tab._properties_panel
        panel._pages.set_value("container")
        panel._on_page("container")
        _pump(30)
        switch = next(w for w, _s, p in panel._bound_widgets
                      if tuple(p) == ("containers", 0, "autosize"))
        before = tab._document.get(SIZE)
        original, undone, redone = _five_undos_and_redos(qapp, tab, switch)
        assert undone == before, (original, undone)
        assert redone == original
    finally:
        tab.close()


def test_focused_text_box_keeps_native_undo_while_typing(qapp, monkeypatch):
    tab = _open_tab(qapp, monkeypatch)
    try:
        panel = tab._properties_panel
        panel._pages.set_value("text")
        panel._on_page("text")
        _pump(30)
        field = next(w for w, _s, p in panel._bound_widgets
                     if tuple(p) == SIZE)
        edit = field._edit
        # Commit 55 first so the document has one entry to undo.
        edit.setFocus()
        _pump(20)
        QTest.mouseDClick(edit, Qt.MouseButton.LeftButton)
        QTest.keyClick(edit, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
        QTest.keyClicks(edit, "55")
        QTest.keyClick(edit, Qt.Key.Key_Return)
        _pump(20)
        assert tab._document.get(SIZE) == 55
        # A second typing session: Ctrl+Z is the line edit's own undo.
        QTest.mouseDClick(edit, Qt.MouseButton.LeftButton)
        QTest.keyClicks(edit, "66")
        _pump(20)
        assert edit.isModified()
        QTest.keyClick(edit, Qt.Key.Key_Z,
                       Qt.KeyboardModifier.ControlModifier)
        _pump(20)
        assert edit.text() == "55", "native text undo did not run"
        assert tab._document.get(SIZE) == 55, "the document moved"
        # Typing ended: the document owns Ctrl+Z again.
        QTest.keyClick(edit, Qt.Key.Key_Return)
        _pump(20)
        QTest.keyClick(edit, Qt.Key.Key_Z,
                       Qt.KeyboardModifier.ControlModifier)
        _pump(20)
        assert tab._document.get(SIZE) == 40
        assert tab._document.can_redo()
    finally:
        tab.close()


def test_five_undos_and_redos_from_the_webengine_preview(qapp, monkeypatch):
    import time
    tab = _open_tab(qapp, monkeypatch, real_preview=True)
    try:
        view = tab._preview._view
        deadline = time.time() + 40
        while time.time() < deadline and not view._page_ready:
            _pump(25)
        assert view._page_ready
        before = tab._document.get(SIZE)
        original, undone, redone = _five_undos_and_redos(qapp, tab, view)
        assert undone == before, (original, undone)
        assert redone == original
    finally:
        tab.close()


def test_theme_switch_clears_history(qapp, monkeypatch):
    import core.theme_loader
    tab = _open_tab(qapp, monkeypatch)
    try:
        tab._document.set(SIZE, 41)
        assert tab._document.can_undo()
        refs = core.theme_loader.get_theme_refs()
        name = next(iter(refs.values())).name
        tab.set_theme(name)
        _pump(30)
        assert not tab._document.can_undo()
        assert not tab._document.can_redo()
        assert not tab._document.undo()
    finally:
        tab.close()
