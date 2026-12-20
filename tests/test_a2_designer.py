"""A2: the Theme Designer never offers a type that does nothing.

The pills are the registry, the preview sample for each type comes from the
registry, and an old theme naming a type that no longer exists degrades to
None instead of crashing.
"""
from __future__ import annotations

import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from core import content_types


@pytest.fixture(scope="module")
def qapp():
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication(["test"])


def _theme(container_type):
    return {
        "schema_version": 2,
        "name": "designer-probe",
        "label": "Designer probe",
        "canvas": {"width": 1920, "height": 1080,
                   "background": "transparent"},
        "containers": [{
            "id": "probe", "label": "Probe", "type": container_type,
            "visible": True, "layer": 0,
            "position": {"mode": "canvas", "anchor": "top_left",
                         "canvas": {"aligned": None, "anchor": "top_left",
                                    "x": 100, "y": 100}},
            "width": 600, "height": 200,
            "blocks": {"text": {"size": 40, "color": "#ffffff"},
                       "body": {"valign": "center", "padding": 0}},
        }],
    }


def _editor(theme):
    from ui.widgets.theme_designer import ThemePropertyEditor
    from ui.widgets.theme_designer.document import ThemeDocument
    document = ThemeDocument(theme)
    editor = ThemePropertyEditor()
    editor.resize(260, 800)
    editor.bind_document(document, "probe")
    editor.show()
    editor._pages.set_value("container", emit=True)
    return editor, document


def _pills(editor):
    from ui.theme_kit import ChipSelect
    for chips in editor.findChildren(ChipSelect):
        if chips.accessibleName() == "Container type":
            return chips
    return None


def test_the_pills_are_the_registry_in_order_including_deck_title(qapp):
    editor, _ = _editor(_theme("verse"))
    pills = _pills(editor)
    assert [option.value for option in pills.options()] == list(
        content_types.ids())
    assert "deck_title" in [option.value for option in pills.options()]
    assert [option.label for option in pills.options()][
        content_types.ids().index("deck_title")] == "Deck title"
    editor.close()


def test_an_old_theme_with_an_unknown_type_opens_as_none(qapp):
    """The raw document keeps the operator's old value; the designer and the
    renderer both see None, and normalizing warns instead of crashing."""
    from core.theme_schema import normalize_theme

    editor, document = _editor(_theme("image"))
    assert _pills(editor).value() == "none"
    resolved, report = normalize_theme(document.snapshot(), name="probe")
    assert resolved["containers"][0]["type"] == "none"
    assert any("type" in warning for warning in report.warnings)
    editor.close()


def test_a_deck_title_container_shows_its_registry_sample(qapp):
    """The preview payload carries every type's sample, so a Deck title
    container is not a blank box while designing."""
    from tests.test_display_js import run
    from tests.test_a2_content_routing import _render_sequence

    parts = {"text": "Jesus wept.", "reference": "JOHN 11:35",
             "translation": "KJV",
             "slots": {"custom": "Custom sample", "custom_2": "Second"},
             "deck_title": "Sunday Morning \u00b7 Verse 1"}
    fields = content_types.sample_fields(parts)
    assert fields["deck_title"] == "Sunday Morning \u00b7 Verse 1"
    assert fields["slots"] == {"custom": "Custom sample", "custom_2": "Second"}
    for spec in content_types.all_types():
        if not spec.box_only:
            assert spec.field in fields, spec.id
    out = _render_sequence([{
        "action": "display", "kind": "scripture",
        **fields, "content_types": content_types.renderer_registry(),
    }])["display/display.js"][0]
    assert out["deck_title"]["text"] == "Sunday Morning \u00b7 Verse 1"
    assert out["custom"]["text"] == "Custom sample"
