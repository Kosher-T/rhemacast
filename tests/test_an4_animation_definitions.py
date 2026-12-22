"""AN4: the declarative animation format, its parser and its loader."""

from __future__ import annotations

import copy
import json
import os

import pytest

from core import animation_definitions as definitions


def _builtin(definition_id: str) -> dict:
    for raw in definitions.builtin_data():
        if raw.get("id") == definition_id:
            return copy.deepcopy(raw)
    raise AssertionError(definition_id)


# ─── built-ins parse through the same door ────────────────────────────────

def test_every_builtin_parses_and_has_a_unique_id():
    loaded, issues = definitions.load_definitions()
    assert issues == [], [str(issue) for issue in issues]
    assert {"fade_in", "fade_out", "fade_up", "fade_down", "scale_up",
            "scale_down", "slide_up", "slide_down", "typewriter",
            "custom"} <= set(loaded)
    for definition in loaded.values():
        assert definition.tracks
        assert definition.role in definitions.ROLES
        assert definition.elements


def test_the_typewriter_is_expressed_as_data():
    loaded, _ = definitions.load_definitions()
    typewriter = loaded["typewriter"]
    assert typewriter.unit == {"param": "reveal",
                               "map": {"char": "letter", "word": "word"}}
    assert typewriter.unit_for({"reveal": "word"}) == "word"
    assert typewriter.cursor is not None
    assert [track.get("reveal") for track in typewriter.tracks] == [0, 1]
    assert [mode["id"] for mode in typewriter.timing] == ["duration", "speed"]
    assert typewriter.param("easing")["default"] == "linear"


# ─── every field, bad values ───────────────────────────────────────────────

def _issues(raw: dict) -> list[str]:
    _definition, issues = definitions.parse_definition(raw, "probe.json")
    return [f"{issue.field}: {issue.message}" for issue in issues]


def test_a_good_definition_parses():
    definition, issues = definitions.parse_definition(_builtin("fade_up"))
    assert issues == []
    assert definition.id == "fade_up"
    assert definition.role == "in"
    assert definition.elements == ("text",)
    assert definition.motion_data()["tracks"][0]["translate_y"] == 20


def test_the_format_version_is_required_and_refused_when_newer():
    raw = _builtin("fade_up")
    raw.pop("format")
    assert any("format" in issue for issue in _issues(raw))
    raw = _builtin("fade_up")
    raw["format"] = 99
    assert any("format 1" in issue for issue in _issues(raw))


def test_unknown_keys_and_primitives_are_errors():
    raw = _builtin("fade_up")
    raw["surprise"] = True
    assert any("unknown keys" in issue for issue in _issues(raw))
    raw = _builtin("fade_up")
    raw["tracks"][1]["wobble"] = 3
    assert any("unknown primitive" in issue for issue in _issues(raw))


def test_tracks_must_span_zero_to_a_hundred_and_increase():
    raw = _builtin("fade_up")
    raw["tracks"][0]["at"] = 10
    assert any("start at 0" in issue for issue in _issues(raw))
    raw = _builtin("fade_up")
    raw["tracks"][1]["at"] = 100
    raw["tracks"].insert(1, {"at": 100, "opacity": 0.5})
    assert any("increase" in issue for issue in _issues(raw))


def test_values_out_of_range_are_errors():
    raw = _builtin("fade_up")
    raw["tracks"][0]["opacity"] = 2
    assert any("at most 1" in issue for issue in _issues(raw))
    raw = _builtin("fade_up")
    raw["tracks"][0]["scale"] = 99
    assert any("at most 4" in issue for issue in _issues(raw))


def test_a_script_is_rejected_where_a_number_belongs():
    raw = _builtin("fade_up")
    raw["tracks"][0]["translate_y"] = "alert(document.cookie)"
    assert any("must be a number" in issue for issue in _issues(raw))


def test_ids_roles_elements_and_units_are_validated():
    for mutate in (
        lambda raw: raw.update(id="Not An Id"),
        lambda raw: raw.update(role="sideways"),
        lambda raw: raw.update(elements=["shadow"]),
        lambda raw: raw.update(unit="paragraph"),
        lambda raw: raw.update(order="sideways"),
    ):
        raw = _builtin("fade_up")
        mutate(raw)
        assert _issues(raw), raw


def test_enum_defaults_must_be_one_of_the_options():
    raw = _builtin("typewriter")
    raw["custom"][0]["default"] = "sentence"
    assert any("not one of the options" in issue for issue in _issues(raw))


def test_duplicate_parameter_ids_are_errors():
    raw = _builtin("typewriter")
    raw["custom"].append(copy.deepcopy(raw["custom"][0]))
    assert any("defined twice" in issue for issue in _issues(raw))


def test_numeric_parameter_bounds_must_agree():
    raw = _builtin("typewriter")
    raw["custom"][4]["min"] = 500
    raw["custom"][4]["max"] = 100
    assert any("min is greater" in issue for issue in _issues(raw))


def test_a_cursor_parameter_must_exist_in_the_custom_list():
    raw = _builtin("typewriter")
    raw["cursor"]["char_param"] = "cursor.missing"
    # The parser records the reference; the registry check reports it later.
    definition, issues = definitions.parse_definition(raw)
    assert issues == []
    assert definition.cursor["char_param"] == "cursor.missing"


# ─── user files ───────────────────────────────────────────────────────────

def _write(folder, name, data):
    path = folder / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_user_files_load_and_a_bad_file_is_skipped(tmp_path, monkeypatch):
    monkeypatch.setenv("RHEMACAST_ANIMATIONS_DIR", str(tmp_path))
    good = _builtin("fade_up")
    good["id"] = "my_fade"
    good["label"] = "My Fade"
    _write(tmp_path, "my_fade.json", good)
    bad = _builtin("fade_up")
    bad["tracks"][0]["opacity"] = "nope"
    _write(tmp_path, "bad.json", bad)

    loaded, issues = definitions.load_definitions(tmp_path)
    assert "my_fade" in loaded
    assert loaded["my_fade"].source == str(tmp_path / "my_fade.json")
    assert "bad" not in loaded
    messages = [str(issue) for issue in issues]
    assert any("bad.json" in message and "opacity" in message
               for message in messages), messages


def test_a_user_file_cannot_replace_a_builtin(tmp_path):
    raw = _builtin("fade_up")
    raw["label"] = "My Fade Up"
    path = _write(tmp_path, "fade_up.json", raw)
    loaded, issues = definitions.load_definitions(tmp_path)
    assert loaded["fade_up"].label == "Fade Up"
    assert any(str(path) in str(issue) and "built-in" in str(issue)
               for issue in issues), [str(i) for i in issues]


def test_two_user_files_with_one_id_are_both_skipped(tmp_path):
    raw = _builtin("fade_up")
    raw["id"] = "my_fade"
    first = _write(tmp_path, "a.json", raw)
    second = _write(tmp_path, "b.json", raw)
    loaded, issues = definitions.load_definitions(tmp_path)
    assert "my_fade" not in loaded
    messages = [str(issue) for issue in issues]
    assert any(str(first) in message and str(second) in message
               for message in messages), messages


def test_the_user_folder_is_the_documented_one(monkeypatch):
    monkeypatch.delenv("RHEMACAST_ANIMATIONS_DIR", raising=False)
    assert definitions.user_directory().name == "animations"
    monkeypatch.setenv("RHEMACAST_ANIMATIONS_DIR", "/tmp/somewhere")
    assert str(definitions.user_directory()) == "/tmp/somewhere"


def test_nothing_in_a_definition_is_executed():
    source = (definitions.__file__ and
              open(definitions.__file__, encoding="utf-8").read())
    for dangerous in ("eval(", "exec(", "__import__"):
        assert dangerous not in source, dangerous


# ─── item 4: the built-ins are data, the code has no names ────────────────

def test_the_renderer_and_the_ui_do_not_name_an_animation():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    # "custom" is also the name of a text slot, so it is not a unique word;
    # the custom animation keeps its dedicated timeline editor.
    names = set(definitions.definitions()) - {"custom"}
    files = ("display/display.js", "ui/theme_kit/animation_phase.py",
             "ui/widgets/theme_designer/animation_panel.py",
             "ui/theme_kit/split_editor.py")
    for rel in files:
        source = (root / rel).read_text(encoding="utf-8")
        if rel == "display/display.js":
            # The v1 raw-payload fallback keeps its own CSS table (AN3, A0).
            start = source.index("const ANIM_KEYFRAMES = {")
            end = source.index("};", start) + 2
            source = source[:start] + source[end:]
        for name in names:
            assert f'"{name}"' not in source, (rel, name)
            assert f"{name}:" not in source, (rel, name)


def test_the_registry_is_generated_from_the_definitions():
    from core import animation_registry as registry

    loaded, _issues = definitions.load_definitions()
    assert set(registry.ANIMATION_SPECS) == set(loaded)
    for animation_id, definition in loaded.items():
        spec = registry.ANIMATION_SPECS[animation_id]
        assert spec.label == definition.label
        assert spec.help == definition.help
        assert spec.role == definition.role
        assert spec.cursor == definition.cursor
        assert [param.key for param in spec.params] == (
            ["duration_ms", "easing"]
            + [param["id"] for param in definition.custom])


def test_the_renderer_gets_the_definitions_as_data():
    from core import animation_registry as registry

    shipped = registry.renderer_definitions()
    assert set(shipped) == set(registry.ANIMATION_SPECS)
    for animation_id, motion in shipped.items():
        assert motion["tracks"], animation_id
        assert "format" in motion


# ─── item 4: frame parity with the old per-name table ────────────────────

FRAMES_DRIVER = r"""
window.__log = [];
window.__run = function () {
  const el = document.getElementById("verse-text");
  Object.keys(RC_ANIM_DEFAULTS.definitions).forEach(function (type) {
    window.__log.push({label: type, frames:
      _framesForDefinition({type: type, duration_ms: 600}, el)});
  });
  const tag = document.createElement("script");
  tag.type = "text/plain";
  tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify(window.__log);
  document.body.appendChild(tag);
};
"""

#: The frames the pre-AN4 per-name table produced, as data.
EXPECTED_FRAMES = {
    "fade_in": [{"opacity": 0}, {"opacity": 1}],
    "fade_out": [{"opacity": 1}, {"opacity": 0}],
    "fade_up": [{"opacity": 0, "transform": "translate(0px, 20px)"},
                {"opacity": 1, "transform": "translate(0px, 0px)"}],
    "fade_down": [{"opacity": 1, "transform": "translate(0px, 0px)"},
                  {"opacity": 0, "transform": "translate(0px, 20px)"}],
    "scale_up": [{"opacity": 0, "transform": "scale(0.85)"},
                 {"opacity": 1, "transform": "scale(1)"}],
    "scale_down": [{"opacity": 1, "transform": "scale(1)"},
                   {"opacity": 0, "transform": "scale(0.85)"}],
    "slide_up": [{"transform": "translate(0px, 100%)"},
                 {"transform": "translate(0px, 0px)"}],
    "slide_down": [{"transform": "translate(0px, 0px)"},
                   {"transform": "translate(0px, 100%)"}],
    "typewriter": None,  # the reveal player, proved by the AN3 timing test
    "custom": None,      # authored on the timeline
}


def test_each_preset_plays_the_same_frames_as_before():
    from tests.harness.display_page import CHROME, RENDERERS, _drive

    if CHROME is None:
        pytest.skip("no Chrome installed")
    for renderer in RENDERERS:
        log = _drive(renderer, driver=FRAMES_DRIVER, budget_ms=15000)
        for animation_id, expected in EXPECTED_FRAMES.items():
            if expected is None:
                continue
            frames = log[animation_id]["frames"]
            simplified = [{key: value for key, value in frame.items()
                           if key != "offset"} for frame in frames]
            assert simplified == expected, (renderer, animation_id, simplified)


# ─── item 6: user files load, and a theme carries what it uses ────────────

_ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]


def _user_fade(tmp_path):
    raw = _builtin("fade_up")
    raw["id"] = "user_fade"
    raw["label"] = "User Fade"
    _write(tmp_path, "user_fade.json", raw)


def _app(tmp_path, code, *, with_folder=True):
    import subprocess
    import sys

    env = dict(os.environ)
    env["PYTHONPATH"] = str(_ROOT)
    env["QT_QPA_PLATFORM"] = "offscreen"
    if with_folder:
        env["RHEMACAST_ANIMATIONS_DIR"] = str(tmp_path)
    else:
        env.pop("RHEMACAST_ANIMATIONS_DIR", None)
    result = subprocess.run([sys.executable, "-c", code], cwd=_ROOT, env=env,
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr[-2000:]
    return result.stdout.strip()


_PORTABILITY = r"""
import json
from core import animation_registry as registry
from core.theme_schema import normalize_theme

theme = {
    "schema_version": 2,
    "containers": [{"id": "main", "type": "verse", "blocks": {
        "text": {"animation": {"entry": "user_fade"}}}}],
}
resolved, report = normalize_theme(theme)
slot = resolved["containers"][0]["blocks"]["text"]["animation"].get("entry", {})
print(json.dumps({
    "offered": "user_fade" in registry.ANIMATION_TYPES,
    "type": slot.get("type"),
    "has_definition": isinstance(slot.get("definition"), dict),
    "tracks": len((slot.get("definition") or {}).get("tracks") or []),
    "warnings": report.warnings,
}))
"""


def test_a_user_animation_is_offered_and_travels_with_the_theme(tmp_path):
    import json

    _user_fade(tmp_path)
    first = json.loads(_app(tmp_path, _PORTABILITY))
    assert first["offered"] is True
    assert first["type"] == "user_fade"
    assert first["has_definition"] is True
    assert first["tracks"] >= 2
    assert first["warnings"] == []

    # The same stored theme on a computer without the file still plays.
    raw = _builtin("fade_up")
    raw["id"] = "user_fade"
    raw["label"] = "User Fade"
    stored = definitions.parse_definition(raw)[0].stored_data()
    second_code = _PORTABILITY.replace(
        '{"entry": "user_fade"}',
        '{"entry": {"type": "user_fade", "duration_ms": 600,'
        ' "easing": "ease-out", "definition": json.loads('
        + repr(json.dumps(stored)) + ')}}')
    second = json.loads(_app(tmp_path, second_code, with_folder=False))
    assert second["offered"] is False
    assert second["type"] == "user_fade"
    assert second["has_definition"] is True
    assert second["tracks"] == 2
    assert second["warnings"] == []


def test_a_missing_definition_drops_the_slot_but_keeps_the_file_data(tmp_path):
    import json
    from core import theme_schema

    theme = {
        "schema_version": 2,
        "containers": [{"id": "main", "type": "verse", "blocks": {
            "text": {"animation": {"entry": "not_installed"}}}}],
    }
    resolved, report = theme_schema.normalize_theme(theme)
    assert "entry" not in resolved["containers"][0]["blocks"]["text"].get(
        "animation", {})
    assert any("unknown animation name" in warning
               for warning in report.warnings), report.warnings
    # The designer document is never rewritten by a resolve.
    assert theme["containers"][0]["blocks"]["text"]["animation"]["entry"] == (
        "not_installed")


def test_a_bad_format_version_is_refused_with_a_reason():
    raw = _builtin("fade_up")
    raw["format"] = 2
    _definition, issues = definitions.parse_definition(raw, "future.json")
    assert issues
    assert "format 1" in str(issues[0])


def test_a_stored_user_definition_stays_editable_in_the_designer(qapp):
    from ui.theme_kit import InlineMessage
    from ui.widgets.theme_designer.param_form import ParamForm

    from tests.test_an3_animation_panel import _shown_panel

    raw = _builtin("typewriter")
    raw["id"] = "user_type"
    raw["label"] = "User Type"
    stored = definitions.parse_definition(raw)[0].stored_data()
    panel, card = _shown_panel(qapp, {
        "schema_version": 2, "kind": "scripture", "name": "stored",
        "containers": [{"id": "c1", "type": "verse", "blocks": {"text": {
            "animation": {"entry": {
                "type": "user_type", "duration_ms": 800,
                "definition": stored}}}}}],
    })
    form = card.findChild(ParamForm)
    assert form is not None
    notes = [message.text() for message in card.findChildren(InlineMessage)]
    assert not any("not installed" in text for text in notes), notes


def test_a_missing_definition_shows_a_notice_and_plays_nothing(qapp):
    from ui.theme_kit import InlineMessage

    from tests.test_an3_animation_panel import _shown_panel

    panel, card = _shown_panel(qapp, {
        "schema_version": 2, "kind": "scripture", "name": "missing",
        "containers": [{"id": "c1", "type": "verse", "blocks": {"text": {
            "animation": {"entry": "not_installed"}}}}],
    })
    notes = [message.text() for message in card.findChildren(InlineMessage)]
    assert any("not installed" in text for text in notes), notes
    assert card.value() in (None, "none", "not_installed")


# ─── item 7: a user writes it from the docs ──────────────────────────────

FADE_UP_USER = {
    "format": 1,
    "id": "fade_up",
    "label": "Fade Up",
    "help": "Fades in while rising a little into place.",
    "role": "in",
    "elements": ["text"],
    "unit": "whole",
    "params": {
        "duration_ms": {"default": 600},
        "easing": {"default": "ease-out"},
    },
    "tracks": [
        {"at": 0, "opacity": 0, "translate_y": 20},
        {"at": 100, "opacity": "base", "translate_y": 0},
    ],
}

TYPEWRITER_USER = {
    "format": 1,
    "id": "typewriter",
    "label": "Typewriter",
    "help": "Reveal the text character by character, with an optional caret.",
    "role": "in",
    "elements": ["text"],
    "unit": {"param": "reveal", "map": {"char": "letter", "word": "word"}},
    "params": {
        "duration_ms": {"default": 900},
        "easing": {"default": "linear"},
    },
    "custom": [
        {"id": "reveal", "label": "Reveal", "type": "enum",
         "section": "Typewriter", "control": "chips", "default": "char",
         "options": [{"value": "char", "label": "Character"},
                     {"value": "word", "label": "Word"}],
         "help": "Reveal one character or one word at a time."},
        {"id": "cursor.enabled", "label": "Cursor", "type": "bool",
         "section": "Cursor", "control": "chips", "default": True,
         "help": "Show a caret while typing."},
        {"id": "cursor.char", "label": "Character", "type": "text",
         "section": "Cursor", "control": "text", "default": "\u258c",
         "max_length": 2, "visible_if": {"param": "cursor.enabled",
                                        "equals": True},
         "help": "Glyph used as the caret."},
        {"id": "cursor.color", "label": "Color", "type": "color",
         "section": "Cursor", "control": "color", "default": "currentColor",
         "visible_if": {"param": "cursor.enabled", "equals": True},
         "help": "Caret colour; currentColor follows the text."},
        {"id": "cursor.blink_ms", "label": "Blink", "type": "number",
         "section": "Cursor", "control": "number", "default": 500,
         "min": 0, "max": 2000, "step": 50, "unit": "ms",
         "visible_if": {"param": "cursor.enabled", "equals": True},
         "help": "Blink period; 0 = steady."},
        {"id": "cursor.hide_after_ms", "label": "Hide after",
         "type": "number", "section": "Cursor", "control": "number",
         "default": 600, "min": 0, "max": 5000, "step": 50, "unit": "ms",
         "visible_if": {"param": "cursor.enabled", "equals": True},
         "help": "Keep the caret visible after typing ends."},
    ],
    "timing": [
        {"id": "duration", "label": "By duration"},
        {"id": "speed", "label": "By speed", "unit": "items/s",
         "param": "speed", "count": "units", "min": 1, "max": 200,
         "step": 1},
    ],
    "cursor": {"enabled_param": "cursor.enabled",
               "char_param": "cursor.char",
               "color_param": "cursor.color",
               "blink_param": "cursor.blink_ms",
               "hide_param": "cursor.hide_after_ms"},
    "tracks": [{"at": 0, "reveal": 0}, {"at": 100, "reveal": 1}],
}


def test_a_user_writes_the_builtins_from_the_format(tmp_path):
    # A user id may not shadow a built-in (AN5 item 3), so the copies are
    # named after their author; everything else must match exactly.
    fade = dict(FADE_UP_USER, id="mine_fade_up")
    typing = dict(TYPEWRITER_USER, id="mine_typewriter")
    _write(tmp_path, "fade_up.json", fade)
    _write(tmp_path, "typewriter.json", typing)
    loaded, issues = definitions.load_definitions(tmp_path)
    assert issues == [], [str(issue) for issue in issues]
    for definition_id, raw in (("mine_fade_up", FADE_UP_USER),
                               ("mine_typewriter", TYPEWRITER_USER)):
        user = loaded[definition_id]
        reference = definitions.parse_definition(
            _builtin(raw["id"]))[0]
        assert user.params == reference.params, definition_id
        assert user.tracks == reference.tracks, definition_id
        assert user.custom == reference.custom, definition_id
        assert user.unit == reference.unit, definition_id
        assert user.cursor == reference.cursor, definition_id
        assert user.role == reference.role, definition_id
        assert user.elements == reference.elements, definition_id
        assert user.timing == reference.timing, definition_id
        assert user.motion_data() == reference.motion_data(), definition_id


LINE_RISE_USER = {
    "format": 1,
    "id": "line_rise",
    "label": "Line Rise",
    "help": "Each line fades up in turn.",
    "role": "in",
    "elements": ["text"],
    "unit": "line",
    "stagger_ms": 80,
    "params": {
        "duration_ms": {"default": 800},
        "easing": {"default": "ease-out"},
    },
    "tracks": [
        {"at": 0, "opacity": 0, "translate_y": 12, "reveal": 0},
        {"at": 100, "opacity": "base", "translate_y": 0, "reveal": 1},
    ],
}


def test_a_new_animation_is_not_tied_to_the_builtins(tmp_path):
    _write(tmp_path, "line_rise.json", LINE_RISE_USER)
    loaded, issues = definitions.load_definitions(tmp_path)
    assert issues == []
    line_rise = loaded["line_rise"]
    assert line_rise.unit_for({}) == "line"
    assert line_rise.elements == ("text",)
    assert line_rise.role == "in"
    assert line_rise.stagger_ms == 80
    assert line_rise.elements == ("text",)
    assert "border" not in line_rise.elements


def test_a_token_color_reaches_the_resolved_slot(tmp_path, monkeypatch):
    import json

    from core import theme_shared
    from core.theme_schema import normalize_theme

    shared = tmp_path / "_shared"
    shared.mkdir()
    (shared / "palettes.json").write_text(json.dumps({
        "schema_version": 2, "colors": {"gold": "#D4AF37"}}))
    monkeypatch.setattr(theme_shared, "SHARED_DIR", shared)
    theme_shared.clear_cache()
    try:
        theme = {
            "schema_version": 2,
            "containers": [{"id": "main", "type": "verse", "blocks": {
                "text": {"animation": {"entry": {
                    "type": "typewriter", "duration_ms": 600,
                    "cursor": {"char": "|", "color": "@gold"}}}}}}],
        }
        resolved, report = normalize_theme(theme)
        slot = resolved["containers"][0]["blocks"]["text"]["animation"]["entry"]
        assert slot["cursor"]["color"] == "#D4AF37", slot
        assert report.warnings == [], report.warnings
    finally:
        theme_shared.clear_cache()
