"""AN3: the animation panel shows fewer, truer controls.

Real QTest events on shown widgets, plus the headless-Chrome harness for the
timing proof. One section per AN3 item.
"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import QEvent  # noqa: E402
from PyQt6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication([])
    return _QAPP


# ─── item 1: the purple bar ────────────────────────────────────────────────

def _accent_pixels(widget) -> int:
    from ui import tokens

    image = QImage(widget.size(), QImage.Format.Format_ARGB32)
    image.fill(QColor("black"))
    painter = QPainter(image)
    widget.render(painter)
    painter.end()
    accent = QColor(tokens.ACCENT)
    count = 0
    for y in range(image.height()):
        for x in range(image.width()):
            pixel = image.pixelColor(x, y)
            if (abs(pixel.red() - accent.red()) <= 6
                    and abs(pixel.green() - accent.green()) <= 6
                    and abs(pixel.blue() - accent.blue()) <= 6
                    and pixel.alpha() > 128):
                count += 1
    return count


def test_the_phase_header_has_no_timing_bar(qapp):
    from ui.theme_kit.animation_phase import _PhaseHeader

    header = _PhaseHeader("Entry")
    header.resize(320, 26)
    # The bar was driven by a delay/duration summary; both the fields and the
    # setter are gone, so nothing can paint it again.
    assert not hasattr(header, "set_summary"), "the timing summary is back"
    assert not hasattr(header, "_delay"), "the delay bar state is back"
    assert not hasattr(header, "_duration"), "the duration bar state is back"
    assert _accent_pixels(header) == 0
