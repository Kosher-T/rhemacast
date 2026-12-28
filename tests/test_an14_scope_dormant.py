"""AN14 item 1: switching scope keeps the inactive data in a validated store."""
from __future__ import annotations

import copy
import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication, QWidget  # noqa: E402

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication([])
    return _QAPP


def _theme() -> dict:
    return {
        "schema_version": 3,
        "name": "an14_scope",
        "label": "AN14 Scope",
        "animation_scope": "container",
        "canvas": {"width": 1920, "height": 1080,
                   "background": "transparent"},
        "containers": [{
            "id": "main", "label": "Main", "type": "verse", "visible": True,
            "layer": 1, "width": "100%", "height": "120px",
            "position": {"anchor": "center"}, "opacity": 1,
            "border": "2px solid #ffffff",
            "animation": {
                "entry": {"type": "fade_in", "duration_ms": 350,
                          "easing": "linear"},
            },
            "blocks": {"text": {
                "visible": True, "size": 48, "color": "#ffffff",
                "animation": {
                    "entry": {"type": "fade_in", "duration_ms": 400,
                              "easing": "linear"},
                    "out": {"type": "fade_out", "duration_ms": 250,
                            "easing": "linear"},
                },
            }},
        }],
        "animations": {},
    }


def _round_trip(theme: dict) -> tuple[dict, object]:
    from core.theme_schema import normalize_theme

    resolved, report = normalize_theme(copy.deepcopy(theme), name="an14_scope")
    assert report.errors == [], report.errors
    # Save and reload are JSON; normalization must see the same document again.
    saved = json.loads(json.dumps(resolved))
    again, report = normalize_theme(saved, name="an14_scope")
    assert report.errors == [], report.errors
    assert again == resolved
    return resolved, report


def test_schema_accepts_validated_dormant_slide_data_under_container_scope():
    theme = _theme()
    theme["dormant_animations"] = {"slide": {
        "entry": {"type": "fade_in", "duration_ms": 300,
                  "easing": "linear"},
        "out": {"type": "fade_out", "duration_ms": 200,
                "easing": "linear"},
    }}
    resolved, _report = _round_trip(theme)
    dormant = resolved["dormant_animations"]["slide"]
    assert dormant["entry"]["type"] == "fade_in"
    assert dormant["out"]["duration_ms"] == 200
    # Dormant data is never active render data.
    assert "slide_animation" not in resolved


def test_schema_rejects_ineligible_slide_animation_in_dormant_store():
    from core.theme_schema import normalize_theme

    theme = _theme()
    theme["dormant_animations"] = {"slide": {
        "entry": {"type": "typewriter", "duration_ms": 300}}}
    resolved, report = normalize_theme(copy.deepcopy(theme), name="x")
    assert any("not slide eligible" in str(error) for error in report.errors), \
        report.errors
    assert resolved["name"] == "SAFE_THEME"


def test_schema_accepts_validated_dormant_container_data_under_slide_scope():
    from core.theme_schema import normalize_theme

    theme = _theme()
    # Slide scope active tree has no container animations.
    del theme["containers"][0]["animation"]
    del theme["containers"][0]["blocks"]["text"]["animation"]
    theme["animation_scope"] = "slide"
    theme["slide_animation"] = {
        "entry": {"type": "fade_in", "duration_ms": 300,
                  "easing": "linear"}}
    theme["dormant_animations"] = {"container": {"main": {
        "animation": {"entry": {"type": "fade_in", "duration_ms": 350,
                                "easing": "linear"}},
        "blocks": {"text": {"animation": {
            "entry": {"type": "fade_in", "duration_ms": 400,
                      "easing": "linear"}}}},
    }}}
    resolved, report = normalize_theme(copy.deepcopy(theme), name="x")
    assert report.errors == [], report.errors
    dormant = resolved["dormant_animations"]["container"]["main"]
    assert dormant["animation"]["entry"]["duration_ms"] == 350
    assert dormant["blocks"]["text"]["animation"]["entry"]["duration_ms"] == 400


def test_schema_rejects_active_scope_data_inside_dormant_store():
    from core.theme_schema import normalize_theme

    theme = _theme()
    theme["dormant_animations"] = {"container": {"main": {
        "animation": {"entry": {"type": "fade_in", "duration_ms": 350}}}}}
    _resolved, report = normalize_theme(copy.deepcopy(theme), name="x")
    assert any("dormant" in str(error).lower() for error in report.errors), \
        report.errors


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
    return panel


def _click_scope(qapp, panel, value):
    chip = next(c for c in panel.scope_chips()._chips
                if c.option().value == value)
    QTest.mouseClick(chip, Qt.MouseButton.LeftButton,
                     pos=chip.rect().center())
    for _ in range(4):
        qapp.processEvents()


def _close_panel(qapp, panel):
    window = panel.window()
    panel.close()
    panel.deleteLater()
    if window is not None and window is not panel:
        window.close()
        window.deleteLater()
    for _ in range(4):
        qapp.processEvents()


def test_scope_switch_moves_container_data_to_dormant_and_back(qapp):
    panel = _shown_panel(qapp, _theme())
    try:
        _click_scope(qapp, panel, "slide")
        theme = panel.theme()
        assert theme["animation_scope"] == "slide"
        assert "animation" not in theme["containers"][0]
        assert "animation" not in theme["containers"][0]["blocks"]["text"]
        dormant = theme["dormant_animations"]["container"]["main"]
        assert dormant["animation"]["entry"]["duration_ms"] == 350
        assert dormant["blocks"]["text"]["animation"]["entry"]["duration_ms"] \
            == 400
        resolved, _report = _round_trip(theme)
        assert resolved["animation_scope"] == "slide"
        assert "slide_animation" in resolved

        # Save/reload the resolved document, then switch back via a fresh
        # Designer panel reading the saved document.
        reloaded = json.loads(json.dumps(resolved))
        panel2 = _shown_panel(qapp, reloaded)
        try:
            _click_scope(qapp, panel2, "container")
            back = panel2.theme()
            assert back["animation_scope"] == "container"
            assert back["containers"][0]["animation"]["entry"]["duration_ms"] \
                == 350
            assert back["containers"][0]["blocks"]["text"]["animation"][
                "entry"]["duration_ms"] == 400
            assert "dormant_animations" not in back
            _round_trip(back)
        finally:
            _close_panel(qapp, panel2)
    finally:
        _close_panel(qapp, panel)


def test_scope_switch_round_trips_slide_data_both_directions(qapp):
    from ui.widgets.theme_designer.animation_panel import AnimationPanel

    panel = _shown_panel(qapp, _theme())
    try:
        _click_scope(qapp, panel, "slide")
        # Give slide scope its own data through the real card selector.
        card = panel.card("entry")
        card.set_expanded(True)
        qapp.processEvents()
        card.selector.set_value(("inline", "fade_in"), emit=True)
        qapp.processEvents()
        slide = copy.deepcopy(panel.theme()["slide_animation"])
        assert slide["entry"]["type"] == "fade_in"

        _click_scope(qapp, panel, "container")
        theme = panel.theme()
        assert theme["animation_scope"] == "container"
        assert "slide_animation" not in theme
        assert theme["dormant_animations"]["slide"] == slide
        assert theme["containers"][0]["blocks"]["text"]["animation"][
            "out"]["duration_ms"] == 250

        _click_scope(qapp, panel, "slide")
        again = panel.theme()
        assert again["animation_scope"] == "slide"
        assert again["slide_animation"] == slide
        assert "animation" not in again["containers"][0]
        assert again["dormant_animations"]["container"]["main"][
            "blocks"]["text"]["animation"]["out"]["duration_ms"] == 250
    finally:
        _close_panel(qapp, panel)
