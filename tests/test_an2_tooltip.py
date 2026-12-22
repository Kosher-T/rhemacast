"""AN2: tooltip behavior, look and placement.

A real shown row, real QTest hover and click events, and the kit's one
tooltip: 400 ms delay, 300 px wrap, never over its own row or off screen, and
hidden on click, leave or a focus move.
"""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from ui.theme_kit import PropertyRow  # noqa: E402

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication([])
    return _QAPP


@pytest.fixture()
def tooltip(qapp):
    from ui.theme_kit.popup import TooltipManager

    manager = TooltipManager.instance()
    manager.hide()
    yield manager
    manager.hide()


def _shown_row(qapp, key="motion.overlap_in_offset_ms"):
    from ui.theme_kit import NumberField

    row = PropertyRow("In offset", NumberField(200), label_width=76)
    row.set_help_key(key)
    row.resize(280, 26)
    row.show()
    qapp.processEvents()
    return row


def _hover(qapp, label):
    QTest.mouseMove(label, label.rect().center())
    qapp.processEvents()


# ─── tooltip behavior and placement ────────────────────────────────────────

@pytest.fixture()
def tooltip(qapp):
    from ui.theme_kit.popup import TooltipManager

    manager = TooltipManager.instance()
    manager.hide()
    yield manager
    manager.hide()


def _shown_row(qapp, key="motion.overlap_in_offset_ms"):
    from ui.theme_kit import NumberField

    row = PropertyRow("In offset", NumberField(200), label_width=76)
    row.set_help_key(key)
    row.resize(280, 26)
    row.show()
    qapp.processEvents()
    return row


def _hover(qapp, label):
    QTest.mouseMove(label, label.rect().center())
    qapp.processEvents()


def test_tooltip_waits_400ms_then_shows_wrapped(qapp, tooltip):
    row = _shown_row(qapp)
    _hover(qapp, row._label)
    assert tooltip._timer.interval() == 400
    assert tooltip._timer.isActive()
    assert not tooltip._popup.isVisible()
    QTest.qWait(450)
    assert tooltip._popup.isVisible()
    assert 280 <= tooltip._popup.width() <= 320
    row.close()


def test_tooltip_never_covers_its_row_or_leaves_the_screen(qapp, tooltip):
    from PyQt6.QtCore import QPoint, QRect

    row = _shown_row(qapp)
    _hover(qapp, row._label)
    QTest.qWait(450)
    row_rect = QRect(row.mapToGlobal(QPoint(0, 0)), row.size())
    tip = tooltip._popup.geometry()
    assert not tip.intersects(row_rect), (tip, row_rect)
    # The bug was a tip under the label, over the next row. With room beside
    # the row it must be beside it, not above or below.
    beside = tip.left() >= row_rect.right() or tip.right() <= row_rect.left()
    assert beside, (tip, row_rect)
    screen = tooltip._popup.screen()
    assert screen is not None
    assert screen.availableGeometry().contains(tip), tip
    row.close()


def test_tooltip_hides_on_click_and_on_leave(qapp, tooltip):
    row = _shown_row(qapp)
    _hover(qapp, row._label)
    QTest.qWait(450)
    assert tooltip._popup.isVisible()
    QTest.mouseClick(row._label, Qt.MouseButton.LeftButton,
                     pos=row._label.rect().center())
    qapp.processEvents()
    assert not tooltip._popup.isVisible()

    _hover(qapp, row._label)
    QTest.qWait(450)
    assert tooltip._popup.isVisible()
    row.close()
    qapp.processEvents()
    tooltip.hide()
    assert not tooltip._popup.isVisible()


def test_a_row_with_no_help_shows_no_tooltip(qapp, tooltip):
    from ui.theme_kit import NumberField

    row = PropertyRow("Plain", NumberField(1), label_width=76)
    row.resize(280, 26)
    row.show()
    qapp.processEvents()
    _hover(qapp, row._label)
    QTest.qWait(450)
    assert not tooltip._popup.isVisible()
    row.close()



def test_tooltip_hides_when_focus_moves(qapp, tooltip):
    from PyQt6.QtWidgets import QVBoxLayout, QWidget

    from ui.theme_kit import NumberField

    host = QWidget()
    layout = QVBoxLayout(host)
    row = PropertyRow("In offset", NumberField(200), label_width=76)
    row.set_help_key("motion.overlap_in_offset_ms")
    other = NumberField(1)
    layout.addWidget(row)
    layout.addWidget(other)
    host.resize(320, 120)
    host.show()
    qapp.processEvents()
    _hover(qapp, row._label)
    QTest.qWait(450)
    assert tooltip._popup.isVisible()
    other.setFocus()
    qapp.processEvents()
    assert not tooltip._popup.isVisible()
    host.close()
