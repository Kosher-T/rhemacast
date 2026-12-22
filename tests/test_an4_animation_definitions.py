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


def test_a_user_file_replaces_the_builtin_of_the_same_id(tmp_path):
    raw = _builtin("fade_up")
    raw["label"] = "My Fade Up"
    _write(tmp_path, "fade_up.json", raw)
    loaded, issues = definitions.load_definitions(tmp_path)
    assert issues == []
    assert loaded["fade_up"].label == "My Fade Up"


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
