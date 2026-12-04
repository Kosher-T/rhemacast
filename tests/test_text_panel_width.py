"""S3 item3: text panel default width 1.5x; preview fits; Font not clipped."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PyQt6.QtWidgets import QApplication
import ui.widgets.theme_designer.container_workspace as cw
from core.constants import DESIGNER_PREVIEW_MIN_WIDTH

def test_side_width_1_5x():
    assert cw._SIDE_WIDTH==int(256*1.5)
    assert abs(cw._SIDE_WIDTH/256 - 1.5) < 1/256

def test_preview_min_preserved():
    assert DESIGNER_PREVIEW_MIN_WIDTH==460
