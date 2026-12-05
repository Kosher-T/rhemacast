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
