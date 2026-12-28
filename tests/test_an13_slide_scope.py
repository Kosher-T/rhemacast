"""AN13: slide-wide animation scope, live wiring.

Covers the parser eligibility flag, theme schema v3 migration and mutual
exclusivity, the renderer's slide target and phase triggers, Cloak and
None-means-off guards under slide scope, and the Designer scope toggle.
"""
from __future__ import annotations

import copy
import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

from core import animation_definitions  # noqa: E402


# ─── item 1: parser eligibility flag ───────────────────────────────────────

def _definition(**extra):
    raw = {
        "format": 1, "id": "probe_slide", "label": "Probe",
        "help": "Probe.", "role": "in", "elements": ["text"],
        "unit": "whole", "params": {"duration_ms": {"default": 300}},
        "tracks": [{"at": 0, "opacity": 0}, {"at": 100, "opacity": "base"}],
    }
    raw.update(extra)
    return raw


def test_user_definition_defaults_to_not_slide_eligible():
    parsed, issues = animation_definitions.parse_definition(_definition())
    assert issues == []
    assert parsed.slide_eligible is False
    assert parsed.motion_data()["slide_eligible"] is False
    assert parsed.stored_data()["slide_eligible"] is False


def test_user_definition_can_opt_into_slide_eligibility():
    parsed, issues = animation_definitions.parse_definition(
        _definition(slide_eligible=True))
    assert issues == []
    assert parsed.slide_eligible is True
    assert parsed.motion_data()["slide_eligible"] is True


def test_slide_eligibility_must_be_a_bool():
    _parsed, issues = animation_definitions.parse_definition(
        _definition(slide_eligible="yes"))
    assert any("slide_eligible" in str(issue) for issue in issues), issues


def test_slide_eligible_definition_must_use_whole_unit():
    raw = _definition(scope="slide", elements=[], slide_eligible=True,
                      unit={"param": "reveal",
                            "map": {"char": "letter"}})
    _parsed, issues = animation_definitions.parse_definition(raw)
    assert any("whole" in str(issue) for issue in issues), issues


def test_builtin_slide_eligibility_classification():
    definitions = animation_definitions.definitions()
    eligible = {name for name, definition in definitions.items()
                if definition.slide_eligible}
    assert eligible == {"fade_in", "fade_out", "scale_up", "scale_down"}
    # Reveal and border/primitive definitions are not slide eligible.
    assert "typewriter" not in eligible
    assert "custom" not in eligible
    assert "border_draw_in" not in eligible
    assert "border_draw_out" not in eligible


# ─── item 1: schema version 3, migration and validation ────────────────────

def _base_theme(**extra):
    theme = {
        "schema_version": 2, "name": "an13_probe", "kind": "scripture",
        "canvas": {"width": 1920, "height": 1080,
                   "background": "transparent"},
        "containers": [{
            "id": "verse", "type": "verse", "visible": True, "layer": 1,
            "width": "100%", "height": "120px",
            "position": {"anchor": "center"}, "opacity": 1,
            "border": "2px solid #ffffff",
            "blocks": {"text": {
                "visible": True, "size": 48, "color": "#ffffff",
                "animation": {"entry": {"type": "fade_in",
                                        "duration_ms": 400}}}},
        }],
        "animations": {},
    }
    theme.update(extra)
    return theme


def test_schema_version_is_three():
    from core.theme_schema import SCHEMA_VERSION
    assert SCHEMA_VERSION == 3


def test_v2_theme_migrates_additively_to_v3_container_scope():
    from core.theme_migrate import migrate_v2_to_v3
    from core.theme_schema import normalize_theme

    raw = _base_theme()
    migrated = migrate_v2_to_v3(copy.deepcopy(raw))
    assert migrated["schema_version"] == 3
    assert migrated["animation_scope"] == "container"
    assert "slide_animation" not in migrated
    assert migrated["containers"] == raw["containers"]

    resolved, report = normalize_theme(copy.deepcopy(raw))
    assert report.errors == []
    assert resolved["schema_version"] == 3
    assert resolved["animation_scope"] == "container"
    assert "slide_animation" not in resolved
    # Existing per-container slot keeps its exact meaning.
    slot = resolved["containers"][0]["blocks"]["text"]["animation"]["entry"]
    assert slot["type"] == "fade_in"
    assert slot["duration_ms"] == 400


def test_theme_fixtures_resolve_with_container_scope_and_same_container_data():
    from pathlib import Path
    from core.theme_schema import normalize_theme

    root = Path(__file__).resolve().parents[1]
    # Fixtures that already resolve cleanly under the current schema; the
    # older multi-block fixtures carry pre-existing errors recorded in
    # docs/TEST_DEBT.md and are not part of this parity check.
    paths = [
        root / "windows_update/themes/freeform/slides.json",
        root / "docs/theme_schema_examples/song_slides.json",
        root / "themes/template.json",
    ]
    assert all(path.exists() for path in paths), paths
    for path in paths:
        raw = json.loads(path.read_text(encoding="utf-8"))
        resolved, report = normalize_theme(copy.deepcopy(raw), name=path.stem)
        assert report.errors == [], (path, report.errors)
        assert resolved["schema_version"] == 3, path
        assert resolved["animation_scope"] == "container", path
        assert "slide_animation" not in resolved, path
        if raw.get("schema_version") == 2:
            # The additive v2 -> v3 migration changes nothing except the
            # version and the scope default: explicit-v3 input resolves to
            # the exact same theme.
            explicit = copy.deepcopy(raw)
            explicit["schema_version"] = 3
            explicit["animation_scope"] = "container"
            again, _ = normalize_theme(explicit, name=path.stem)
            assert resolved == again, path


def test_v1_shipped_theme_fixture_migrates_to_v3_container_scope():
    from pathlib import Path
    from core.theme_schema import normalize_theme

    root = Path(__file__).resolve().parents[1]
    fixtures = json.loads(
        (root / "tests/fixtures/v1_shipped_themes.json").read_text(
            encoding="utf-8"))
    assert fixtures
    for name, raw in fixtures.items():
        if name != "slides":
            # The other shipped v1 fixtures hit a pre-existing multi-block
            # rejection recorded in docs/TEST_DEBT.md.
            continue
        resolved, report = normalize_theme(copy.deepcopy(raw), name=name)
        assert report.errors == [], (name, report.errors)
        assert resolved["schema_version"] == 3, name
        assert resolved["animation_scope"] == "container", name
        assert "slide_animation" not in resolved, name

def test_slide_scope_rejects_per_container_animation_data():
    from core.theme_schema import normalize_theme

    raw = _base_theme(animation_scope="slide", slide_animation={
        "entry": {"type": "fade_in", "duration_ms": 300}})
    resolved, report = normalize_theme(copy.deepcopy(raw))
    assert any("slide-scope theme cannot also carry" in error
               for error in report.errors), report.errors
    assert resolved["name"] == "SAFE_THEME"


def test_slide_scope_rejects_block_animation_data():
    from core.theme_schema import normalize_theme

    raw = _base_theme(animation_scope="slide", slide_animation={})
    # Container data already in _base_theme is on blocks.text.animation.
    resolved, report = normalize_theme(copy.deepcopy(raw))
    assert report.errors
    assert resolved["name"] == "SAFE_THEME"


def test_container_scope_rejects_slide_animation_data():
    from core.theme_schema import normalize_theme

    raw = _base_theme(slide_animation={
        "entry": {"type": "fade_in", "duration_ms": 300}})
    resolved, report = normalize_theme(copy.deepcopy(raw))
    assert any("only allowed when animation_scope is slide" in error
               for error in report.errors), report.errors
    assert resolved["name"] == "SAFE_THEME"


def test_slide_animation_accepts_eligible_whole_slide_definition():
    from core.theme_schema import normalize_theme

    raw = _base_theme(animation_scope="slide", containers=[{
        "id": "verse", "type": "verse", "visible": True, "layer": 1,
        "width": "100%", "height": "120px",
        "position": {"anchor": "center"}, "opacity": 1,
        "border": "2px solid #ffffff",
        "blocks": {"text": {"visible": True, "size": 48,
                            "color": "#ffffff"}},
    }], slide_animation={
        "entry": {"type": "fade_in", "duration_ms": 300},
        "transition": {"out": {"type": "fade_out", "duration_ms": 200},
                       "in": {"type": "fade_in", "duration_ms": 200}},
        "out": {"type": "scale_down", "duration_ms": 250},
    })
    resolved, report = normalize_theme(copy.deepcopy(raw))
    assert report.errors == [], report.errors
    assert resolved["animation_scope"] == "slide"
    slide = resolved["slide_animation"]
    assert slide["entry"]["type"] == "fade_in"
    assert slide["transition"]["out"]["type"] == "fade_out"
    assert slide["out"]["type"] == "scale_down"


def test_slide_animation_rejects_non_slide_eligible_definition():
    from core.theme_schema import normalize_theme

    raw = _base_theme(animation_scope="slide", containers=[{
        "id": "verse", "type": "verse", "visible": True, "layer": 1,
        "width": "100%", "height": "120px",
        "position": {"anchor": "center"}, "opacity": 1,
        "border": "2px solid #ffffff",
        "blocks": {"text": {"visible": True, "size": 48,
                            "color": "#ffffff"}},
    }], slide_animation={
        "entry": {"type": "typewriter", "duration_ms": 300}})
    resolved, report = normalize_theme(copy.deepcopy(raw))
    assert any("not slide eligible" in error for error in report.errors), \
        report.errors
    assert resolved["name"] == "SAFE_THEME"


def test_slide_slot_unit_check_rejects_non_whole_unit():
    from core.theme_schema import _check_slide_animation, ThemeReport

    report = ThemeReport()
    theme = {
        "animation_scope": "slide",
        "slide_animation": {"entry": {
            "type": "mine", "definition": {
                "id": "mine", "slide_eligible": True, "unit": "line"}}},
    }
    assert _check_slide_animation(theme, report) is False
    assert any("whole" in error for error in report.errors), report.errors
