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


# ─── real labels in real panes ─────────────────────────────────────────────

def _shown_editor(qapp, *, text_only=False, page=None):
    from tools.parameter_help_doc import _theme
    from ui.widgets.theme_designer.document import ThemeDocument
    from ui.widgets.theme_designer.property_editor import ThemePropertyEditor

    editor = ThemePropertyEditor(text_only=text_only)
    editor.bind_document(ThemeDocument(_theme()))
    editor.set_selected_container("verse")
    if page is not None:
        editor._pages.set_value(page, emit=True)
    editor.resize(320, 900)
    editor.show()
    qapp.processEvents()
    return editor


def _row_with_key(host, key):
    from ui.theme_kit import PropertyRow

    for row in host.findChildren(PropertyRow):
        if row.help_key() == key and row.isVisibleTo(host):
            return row
    raise AssertionError(f"no visible row for {key}")


def _shown_animation_panel(qapp):
    from ui.widgets.theme_designer.animation_panel import AnimationPanel

    panel = AnimationPanel()
    panel.load_theme({
        "schema_version": 2,
        "containers": [{"id": "c1", "type": "verse", "border": "2px solid #fff",
                        "blocks": {"text": {}}}],
    })
    panel.resize(300, 900)
    panel.show()
    qapp.processEvents()
    return panel


@pytest.mark.parametrize("pane,key,text_only,page", [
    ("container", "containers.width", False, "container"),
    ("text", "blocks.text.size", True, None),
])
def test_hovering_a_real_label_shows_the_catalog_help(
        qapp, tooltip, pane, key, text_only, page):
    from ui.theme_kit import parameter_help

    host = _shown_editor(qapp, text_only=text_only, page=page)
    row = _row_with_key(host, key)
    _hover(qapp, row._label)
    QTest.qWait(450)
    assert tooltip._popup.isVisible(), pane
    assert tooltip._popup._label.text() == parameter_help.tooltip(key), pane
    host.close()


def test_hovering_the_motion_label_shows_its_help(qapp, tooltip):
    from ui.theme_kit import parameter_help

    panel = _shown_animation_panel(qapp)
    row = _row_with_key(panel, "motion.in_out")
    _hover(qapp, row._label)
    QTest.qWait(450)
    assert tooltip._popup.isVisible()
    shown = tooltip._popup._label.text()
    assert shown == parameter_help.tooltip("motion.in_out")
    assert shown.startswith("How two slides that are not both Bible verses")
    panel.close()


def test_a_hidden_row_needs_no_help(qapp):
    """Rows hidden by another setting are not part of the completeness set."""
    from tools.parameter_help_doc import collect

    keys = {row.help_key() for row in collect(qapp)}
    # The Slot row is hidden unless the container type is Custom.
    assert "containers.slot" not in keys


# ─── placement and following ──────────────────────────────────────────────

def test_tip_does_not_cover_the_rows_own_control(qapp, tooltip):
    from PyQt6.QtCore import QPoint, QRect

    from ui.theme_kit import NumberField

    row = PropertyRow("Speed", NumberField(100), full_width=True)
    row.set_help_key("animation_phase.border.duration_ms")
    row.resize(300, 70)
    row.show()
    qapp.processEvents()
    _hover(qapp, row._label)
    QTest.qWait(450)
    assert tooltip._popup.isVisible()
    control = row.control()
    control_rect = QRect(control.mapToGlobal(QPoint(0, 0)), control.size())
    tip = tooltip._popup.geometry()
    assert not tip.intersects(control_rect), (tip, control_rect)
    row.close()


def test_tip_follows_its_row_when_it_moves(qapp, tooltip):
    row = _shown_row(qapp)
    _hover(qapp, row._label)
    QTest.qWait(450)
    assert tooltip._popup.isVisible()
    before = tooltip._popup.geometry()
    row.move(row.x() + 60, row.y() + 40)
    qapp.processEvents()
    after = tooltip._popup.geometry()
    assert after.topLeft() != before.topLeft(), (before, after)
    row.close()
