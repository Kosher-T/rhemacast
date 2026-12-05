"""S7e: unit-aware steps and conversion."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLineEdit

from ui.theme_kit import NumberField
from core.theme_schema import FIELD_LIMITS


def test_em_step_is_one_tenth():
    app = QApplication.instance() or QApplication([])
    field = NumberField("1em", units=["px", "em"],
                        unit_ranges=FIELD_LIMITS["size"])
    field.setFocus()
    edit = field.findChild(QLineEdit)
    QTest.keyClick(edit, Qt.Key.Key_Up)
    app.processEvents()
    assert float(str(field.value()).replace("em", "")) == 1.1


def test_em_fine_step_with_ctrl():
    app = QApplication.instance() or QApplication([])
    field = NumberField("1em", units=["px", "em"],
                        unit_ranges=FIELD_LIMITS["size"])
    field.setFocus()
    edit = field.findChild(QLineEdit)
    QTest.keyClick(edit, Qt.Key.Key_Up,
                   Qt.KeyboardModifier.ControlModifier)
    app.processEvents()
    assert float(str(field.value()).replace("em", "")) == 1.01


def test_typed_em_two_decimals_and_ctrl_z_restores_unit():
    app = QApplication.instance() or QApplication([])
    field = NumberField("1em", units=["px", "em"],
                        unit_ranges=FIELD_LIMITS["size"])
    field.setFocus()
    edit = field.findChild(QLineEdit)
    QTest.mouseDClick(edit, Qt.MouseButton.LeftButton)
    QTest.keyClick(edit, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClicks(edit, "2.55")
    QTest.keyClick(edit, Qt.Key.Key_Return)
    app.processEvents()
    assert str(field.value()) == "2.55em"
    # switch unit then Ctrl+Z restores previous value and unit in one step
    field._on_unit_changed("px")
    app.processEvents()
    assert str(field.value()).endswith("px")
    QTest.keyClick(edit, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    app.processEvents()
    assert str(field.value()) == "2.55em"
