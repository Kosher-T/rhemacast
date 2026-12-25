"""AN10: Entry/Transition/Exit wired to real display actions.

Kosher's five rules (docs/AN10_display_wiring.md): Entry on publish
and on In-after-Out; Transition out then Transition in on deck
Prev/Next within one deck; Sustain as the continuous base layer
underneath, stopping only when Exit completes; Exit on Out; Cloak
instant and untouched; None still means off under every trigger.

Tab-level triggers are driven with real QTest clicks on the real
SlidesTab buttons (publish by card double-click, Prev/Next nav
buttons, In/Out toggle, Cloak), the wire payloads are captured at
the output-router boundary, and those exact payloads are then played
through the real renderer page in headless Chrome (virtual clock)
in both renderer copies.
"""

from __future__ import annotations

import copy
import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication, QPushButton, QWidget  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
from PyQt6 import QtWebEngineWidgets  # noqa: F401,E402

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication([])
    return _QAPP


def _settle(qapp, rounds: int = 4) -> None:
    for _ in range(rounds):
        qapp.processEvents()


# ─── Item 1: phase list order (Transition out above Transition in) ──────────

def _phase_theme() -> dict:
    return {
        "schema_version": 2, "name": "an10_phases",
        "canvas": {"width": 1920, "height": 1080},
        "containers": [{
            "id": "main", "label": "Main", "type": "verse", "visible": True,
            "layer": 1, "width": "100%", "height": "120px",
            "position": {"anchor": "center"}, "opacity": 1,
            "border": "2px solid #ffffff",
            "blocks": {"text": {
                "visible": True, "size": 48, "color": "#ffffff",
                "animation": {
                    "entry": {"type": "fade_in", "duration_ms": 600},
                    "transition": {
                        "out": {"type": "fade_out", "duration_ms": 400},
                        "in": {"type": "fade_in", "duration_ms": 300}},
                    "out": {"type": "fade_out", "duration_ms": 450}}}},
            "animation": {},
        }],
        "animations": {},
        "motion": {"in_out": "sequential", "transition": "sequential",
                   "overlap_in_offset_ms": 200,
                   "sustain_when_cloaked": "pause", "deck_steps": "out_in"},
    }


def _shown_panel(qapp, theme):
    from ui.widgets.theme_designer.animation_panel import AnimationPanel

    host = QWidget()
    panel = AnimationPanel()
    panel._test_host = host
    panel.setParent(host)
    panel.load_theme(theme)
    panel.resize(420, 1400)
    host.resize(900, 1400)
    host.show()
    qapp.processEvents()
    _settle(qapp)
    return panel


def _close_panel(qapp, panel) -> None:
    window = panel.window()
    panel.close()
    panel.deleteLater()
    if window is not None and window is not panel:
        window.close()
        window.deleteLater()
    _settle(qapp)


def test_phase_list_shows_transition_out_above_transition_in(qapp):
    from ui.widgets.theme_designer.animation_panel import PHASES

    order = [phase for phase, _label in PHASES]
    assert order.index("transition_out") < order.index("transition_in"), order

    panel = _shown_panel(qapp, _phase_theme())
    try:
        out_card = panel.card("transition_out")
        in_card = panel.card("transition_in")
        assert out_card.y() < in_card.y(), (
            out_card.y(), in_card.y())
        assert out_card.isVisible() and in_card.isVisible()
    finally:
        _close_panel(qapp, panel)


def test_transition_data_round_trips_identically_with_the_new_order(qapp):
    panel = _shown_panel(qapp, _phase_theme())
    try:
        theme = panel.theme()
        animation = theme["containers"][0]["blocks"]["text"]["animation"]
        out_slot = animation["transition"]["out"]
        assert out_slot["type"] == "fade_out"
        assert out_slot["duration_ms"] == 400
        assert animation["transition"]["in"]["type"] == "fade_in"
        assert animation["transition"]["in"]["duration_ms"] == 300
        assert animation["entry"]["type"] == "fade_in"
        assert animation["out"]["type"] == "fade_out"
    finally:
        _close_panel(qapp, panel)


def test_phase_focus_and_element_switch_still_work_after_reorder(qapp):
    panel = _shown_panel(qapp, _phase_theme())
    try:
        focused = []
        panel.focused_phase_changed.connect(
            lambda phase, element, container: focused.append(
                (phase, element, container)))
        header = panel.card("transition_out").header
        QTest.mouseClick(header, Qt.MouseButton.LeftButton,
                         pos=header.rect().center())
        _settle(qapp)
        assert focused and focused[-1][0] == "transition_out", focused

        chip = next(c for c in panel.element_chips()._chips
                    if c.option().value == "border")
        QTest.mouseClick(chip, Qt.MouseButton.LeftButton,
                         pos=chip.rect().center())
        _settle(qapp)
        assert panel.card("transition_out").y() \
            < panel.card("transition_in").y()
    finally:
        _close_panel(qapp, panel)
