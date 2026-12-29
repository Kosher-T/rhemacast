"""AN14 item 3: Theme Designer-only sample content library."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from ui.theme_kit import sample_content


def test_library_file_has_five_separate_pools_and_fixed_order():
    raw = json.loads(sample_content.LIBRARY_FILE.read_text(encoding="utf-8"))
    assert raw["selection_order"] == list(sample_content.SELECTION_ORDER)
    assert raw["selection_order"] == ["short", "medium", "long"]
    assert set(raw["pools"]) == {
        "verse", "custom", "reference", "translation", "deck_title",
    }
    assert raw["pools"]["verse"]["applies_to"] == ["verse"]
    assert raw["pools"]["custom"]["applies_to"] == ["custom"]
    assert raw["pools"]["reference"]["applies_to"] == ["reference"]
    assert raw["pools"]["translation"]["applies_to"] == ["translation"]
    assert raw["pools"]["deck_title"]["applies_to"] == ["deck_title"]
    for name, pool in raw["pools"].items():
        assert pool["short"] and pool["medium"] and pool["long"], name
        # Ties-and-samples Item 5: edge-case entries are deleted.
        assert "edge_cases" not in pool, name
    # INTENDED (ties-and-samples Item 5): verse/reference/translation
    # triplets match by position (same passage), verse texts are the
    # bundled KJV wording, translation names are the short app names.
    verse = raw["pools"]["verse"]
    assert len(verse["short"]) < len(verse["medium"]) < len(verse["long"])
    assert verse["short"] == "Jesus wept."
    assert raw["pools"]["reference"]["short"] == "JOHN 11:35"
    assert raw["pools"]["reference"]["medium"] == "JOHN 11:25-26"
    assert raw["pools"]["reference"]["long"] == "SONG OF SOLOMON 2:10-12"
    assert raw["pools"]["translation"]["short"] == "KJV"
    assert raw["pools"]["translation"]["medium"] == "KJV"
    assert raw["pools"]["translation"]["long"] == "KJV"
    assert "public domain" in raw["license"].lower()


def test_verse_and_custom_have_separate_pools():
    verse = sample_content.pool_for_type_data("verse")
    custom = sample_content.pool_for_type_data("custom")
    assert sample_content.pool_for_type("verse") == "verse"
    assert sample_content.pool_for_type("custom") == "custom"
    assert custom is not verse
    # Custom pool: song line, announcement, one short paragraph.
    assert custom["short"] == "Amazing grace, how sweet the sound."
    assert "ten o'clock" in custom["medium"]
    assert len(custom["long"]) > len(custom["medium"])


@pytest.mark.parametrize("sample_id", ["shortest", "medium", "longest"])
def test_each_field_comes_from_its_own_pool(sample_id):
    fields = sample_content.payload_fields(sample_id)
    assert fields["text"] == sample_content.sample_text("verse", sample_id)
    assert fields["slots"]["custom"] == sample_content.sample_text(
        "custom", sample_id)
    assert fields["reference"] == sample_content.sample_text(
        "reference", sample_id)
    assert fields["translation"] == sample_content.sample_text(
        "translation", sample_id)
    assert fields["deck_title"] == sample_content.sample_text(
        "deck_title", sample_id)
    # The verse pool never becomes reference/translation/deck title content.
    assert fields["text"] not in (
        fields["reference"], fields["translation"], fields["deck_title"])
    assert fields["reference"] not in (
        fields["text"], fields["translation"], fields["deck_title"])


def test_selection_order_is_fixed_and_never_random():
    first = sample_content.ordered_samples_for_type("reference")
    second = sample_content.ordered_samples_for_type("reference")
    assert first == second
    assert [key for key, _value in first] == list(sample_content.SELECTION_ORDER)
    assert [sample_content.sample_text("reference", key)
            for key in sample_content.SELECTION_ORDER] == [
        value for _key, value in first]


def test_unknown_content_type_cannot_borrow_another_pool():
    with pytest.raises(KeyError):
        sample_content.sample_text("none", "medium")
    with pytest.raises(KeyError):
        sample_content.pool_for_type("image")


def test_preview_payload_uses_library_per_pool_not_sample_fields():
    from core import content_types
    from ui.widgets.theme_preview import ThemePreview

    fake = SimpleNamespace(_theme_data=None)
    payload = ThemePreview._payload(fake, "medium", None)
    fields = sample_content.payload_fields("medium")
    assert payload["text"] == fields["text"]
    assert payload["slots"] == fields["slots"]
    assert payload["reference"] == fields["reference"]
    assert payload["translation"] == fields["translation"]
    assert payload["deck_title"] == fields["deck_title"]
    assert payload["title"] == fields["deck_title"]
    # The preview must not route samples through the legacy all-fields API.
    source = Path("ui/widgets/theme_preview.py").read_text(encoding="utf-8")
    assert "sample_fields" not in source
    assert "SAMPLE_VERSES" not in source
    assert content_types.get("deck_title").sample != payload["deck_title"]


def test_library_never_reaches_display_or_display_tabs():
    for path in (
        "display/display.js",
        "display/display.html",
        "ui/widgets/display_view.py",
        "ui/tabs/presentation_tab.py",
        "ui/tabs/slides_tab.py",
        "ui/panels/live_preview_panel.py",
        "core/websocket_server.py",
    ):
        text = Path(path).read_text(encoding="utf-8")
        assert "sample_content" not in text, path
        assert "ui/theme_kit/sample_content" not in text, path


def test_anim_panel_sample_text_reads_the_library_pool():
    from ui.widgets.theme_designer.animation_panel import AnimationPanel

    panel = AnimationPanel.__new__(AnimationPanel)
    panel._is_slide_scope = lambda: False
    panel._container = lambda: {"type": "reference"}
    assert panel._sample_text() == sample_content.sample_text(
        "reference", "medium")
    panel._container = lambda: {"type": "custom"}
    assert panel._sample_text() == sample_content.sample_text(
        "custom", "medium")
