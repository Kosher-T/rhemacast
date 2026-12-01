"""No popup may flash while the operator drags on the Stage.

The kit draws its own popups rather than using native QComboBox/QMenu ones, so
the only surfaces that could flash are ``PopupSurface`` windows (``Qt.Popup``)
and the shared ``_TooltipPopup`` (``Qt.ToolTip``). This drives a real Stage
drag through QTest with a QApplication-wide event filter that records every
Show and ToolTip event, and counts new visible top-level popup/tooltip windows.
"""

from __future__ import annotations

import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import QEvent, QObject, QPoint, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import (  # noqa: E402
    QApplication, QLabel, QWidget,
)

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)

from ui.theme_kit.number_field import NumberField  # noqa: E402
from ui.theme_kit.popup import TooltipManager  # noqa: E402
from ui.widgets.theme_designer import property_editor as pe  # noqa: E402

from tests.test_highlight_alignment import (  # noqa: E402
    _point, _surface, _tab,
)

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["popup-test"])
    return _QAPP


class PopupWatch(QObject):
    """Event filter counting popup/tooltip windows and ToolTip events."""

    def __init__(self):
        super().__init__()
        self.shown: list[tuple[str, str]] = []
        self.tooltip_events = 0

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.ToolTip:
            self.tooltip_events += 1
        if event.type() in (QEvent.Type.Show, QEvent.Type.ShowToParent) \
                and isinstance(obj, QWidget):
            kind = obj.windowType()
            if kind in (Qt.WindowType.Popup, Qt.WindowType.ToolTip):
                self.shown.append((type(obj).__name__, str(kind)))
        return False


def _popup_windows() -> list[QWidget]:
    return [w for w in QApplication.topLevelWidgets()
            if w.windowType() in (Qt.WindowType.Popup, Qt.WindowType.ToolTip)]


def _visible_popups() -> list[QWidget]:
    return [w for w in _popup_windows() if w.isVisible()]


def _tooltip_label(tab: QWidget) -> QLabel:
    return next(w for w in tab.findChildren(QLabel)
                if w.isVisible() and w.property("_rc_kit_tooltip"))


def test_a_real_stage_drag_opens_no_popup_or_tooltip(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    surf = _surface(tab)
    point = _point(tab, "verse")
    watch = PopupWatch()
    qapp.installEventFilter(watch)
    try:
        before = {id(w) for w in _visible_popups()}
        QTest.mousePress(surf, Qt.MouseButton.LeftButton, pos=point)
        qapp.processEvents()
        for step in range(60):
            QTest.mouseMove(surf, QPoint(point.x() + step,
                                         point.y() + step // 2))
            qapp.processEvents()
        QTest.mouseRelease(surf, Qt.MouseButton.LeftButton,
                           pos=QPoint(point.x() + 59, point.y() + 29))
        qapp.processEvents()

        assert watch.shown == [], watch.shown
        assert [w for w in _visible_popups() if id(w) not in before] == []
    finally:
        qapp.removeEventFilter(watch)
        tab.close()


def test_a_tooltip_event_during_a_drag_is_ignored_but_hover_still_works(
        qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    surf = _surface(tab)
    point = _point(tab, "verse")
    label = _tooltip_label(tab)
    tooltip = TooltipManager.instance()._popup
    try:
        tooltip.hide()
        QTest.mousePress(surf, Qt.MouseButton.LeftButton, pos=point)
        qapp.processEvents()
        for step in range(60):
            QTest.mouseMove(surf, QPoint(point.x() + step,
                                         point.y() + step // 2))
            qapp.processEvents()

        # Qt can still send a ToolTip event for a control the pointer crossed
        # during a drag; the manager must not map the popup (no timer trick).
        QApplication.sendEvent(label, QEvent(QEvent.Type.ToolTip))
        qapp.processEvents()
        assert not tooltip.isVisible(), "a tooltip flashed during the drag"

        QTest.mouseRelease(surf, Qt.MouseButton.LeftButton,
                           pos=QPoint(point.x() + 59, point.y() + 29))
        qapp.processEvents()

        # Normal hover after the drag is unaffected.
        QApplication.sendEvent(label, QEvent(QEvent.Type.ToolTip))
        qapp.processEvents()
        assert tooltip.isVisible(), "hover tooltips stopped working"
        tooltip.hide()

        # Sensitivity check: without the drag guard the very same event would
        # map a tooltip, which is exactly what the old code did.
        with monkeypatch.context() as unmocked:
            unmocked.setattr(TooltipManager, "_dragging",
                             staticmethod(lambda: False))
            QApplication.sendEvent(label, QEvent(QEvent.Type.ToolTip))
            qapp.processEvents()
            assert tooltip.isVisible(), "the regression test is not sensitive"
            tooltip.hide()
    finally:
        tab.close()


def test_one_offset_edit_is_keyed_and_cheap(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    editor = tab.findChildren(pe.ThemePropertyEditor)[0]
    surf = _surface(tab)
    point = _point(tab, "verse")
    QTest.mouseClick(surf, Qt.MouseButton.LeftButton, pos=point)
    qapp.processEvents()
    editor._pages.set_value("container")
    editor._on_page("container")
    qapp.processEvents()

    keys = ("mode", "grid", "point", "canvas_point", "x", "y", "distance", "tie")
    before_controls = {key: id(editor._position[key]) for key in keys}
    rebuilds = [0]
    original = pe.ThemePropertyEditor._rebuild

    def counted(self, *args, **kwargs):
        rebuilds[0] += 1
        return original(self, *args, **kwargs)

    monkeypatch.setattr(pe.ThemePropertyEditor, "_rebuild", counted)
    started = time.perf_counter()
    editor._position["x"].set_value(37, emit=True)
    qapp.processEvents()
    elapsed = (time.perf_counter() - started) * 1000.0

    assert rebuilds[0] == 0, "one offset rebuilt the whole Property page"
    assert {key: id(editor._position[key]) for key in keys} == before_controls
    assert editor._position["x"].value() == 37
    assert elapsed < 250.0, f"offset edit took {elapsed:.1f} ms"
    tab.close()


def test_clamping_past_a_bound_never_opens_a_popup(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    TooltipManager.instance().hide()
    field = next(w for w in tab.findChildren(NumberField)
                 if w.isVisible())
    watch = PopupWatch()
    qapp.installEventFilter(watch)
    try:
        before = {id(w) for w in _visible_popups()}
        low, high, _step = field._active_limits()
        assert high is not None
        field._set_numeric(high + 1000)
        field._clamp(field.numeric_value() + 1000)
        qapp.processEvents()
        assert field.numeric_value() <= high
        assert watch.shown == [], watch.shown
        assert [w for w in _visible_popups() if id(w) not in before] == []
    finally:
        qapp.removeEventFilter(watch)
        tab.close()
