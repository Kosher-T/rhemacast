"""Animation registry gate: one source for defaults, ranges and enums."""

import copy
import json
import os
import re
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import pytest
from PyQt6.QtWidgets import QApplication

from core import animation_registry as reg
from core.theme_schema import BUILTIN_ANIMATIONS, normalize_theme

ROOT = Path(__file__).resolve().parents[1]
_FORMS = []


_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    if _QAPP is None:
        _QAPP = QApplication.instance() or QApplication(["test"])
    return _QAPP


@pytest.fixture(autouse=True)
def _cleanup():
    yield
    for form in _FORMS:
        try:
            form.deleteLater()
        except RuntimeError:
            pass
    _FORMS.clear()


def _phase(type_name):
    """The phase a type belongs in: an OUT animation is tested as an exit."""
    return "out" if reg.role_for(type_name) == reg.ROLE_OUT else "entry"


def _resolve(definition, *, type_name):
    # Border-only definitions embed on the container assignment (the
    # Border element's home), everything else on the text block.
    spec = reg.ANIMATION_SPECS[type_name]
    elements = spec.definition.elements if spec.definition else ()
    if elements and "text" not in elements:
        container = {"id": "main", "type": "verse", "border": "2px solid #fff",
                     "blocks": {"text": {}},
                     "animation": {_phase(type_name): type_name}}
    else:
        container = {"id": "main", "type": "verse", "blocks": {
            "text": {"animation": {_phase(type_name): type_name}}}}
    raw = {
        "schema_version": 2,
        "animations": {type_name: definition},
        "containers": [container],
    }
    return normalize_theme(copy.deepcopy(raw))


def _embedded(definition, *, type_name):
    resolved, report = _resolve(definition, type_name=type_name)
    container = resolved["containers"][0]
    animation = (container.get("animation")
                 or container["blocks"]["text"].get("animation") or {})
    return animation.get(_phase(type_name)), report


def _form(name):
    from ui.widgets.theme_designer.param_form import ParamForm

    form = ParamForm(name, reg.default_definition(name))
    _FORMS.append(form)
    return form


# ─── registry shape ─────────────────────────────────────────────────────────

def test_registry_covers_every_definition():
    from core import animation_definitions

    assert set(reg.ANIMATION_TYPES) == set(animation_definitions.definitions())
    assert len(reg.ANIMATION_TYPES) == 12


def test_every_parameter_is_well_formed():
    for name, spec in reg.ANIMATION_SPECS.items():
        keys = [p.key for p in spec.params]
        assert len(keys) == len(set(keys)), name
        for param in spec.params:
            assert param.label, (name, param.key)
            assert param.type in reg.PARAM_TYPES
            if param.type == "enum":
                assert param.options, (name, param.key)
                assert param.default in param.option_values, (name, param.key)
            if param.type in ("number", "angle", "length"):
                assert param.default is not None, (name, param.key)
                if param.minimum is not None:
                    assert param.default >= param.minimum
                if param.maximum is not None:
                    assert param.default <= param.maximum


def test_default_definitions_match_the_builtin_library():
    assert BUILTIN_ANIMATIONS == reg.default_definitions()


@pytest.mark.parametrize("name", sorted(reg.ANIMATION_SPECS))
def test_every_default_passes_validation(name):
    definition = reg.default_definition(name)
    resolved, report = _embedded(definition, type_name=name)
    assert report.warnings == [], (name, report.warnings)
    spec = reg.ANIMATION_SPECS[name]
    expected = dict(definition)
    # The definition owns the frames now; validation does not copy them into
    # every slot.
    assert "keyframes" not in resolved or "keyframes" in expected, name
    for key, value in expected.items():
        assert resolved.get(key) == value, (name, key)
    assert set(resolved) - set(expected) <= {
        "cursor", "reveal", "speed", "timing_mode"}, name


# ─── ranges ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("name", ["fade_in", "typewriter", "custom"])
def test_duration_bounds_come_from_the_registry(name):
    param = reg.param_for(name, "duration_ms")
    base = reg.default_definition(name)
    low, _ = _embedded({**base, "duration_ms": param.minimum - 10},
                       type_name=name)
    high, _ = _embedded({**base, "duration_ms": param.maximum + 10},
                        type_name=name)
    assert low["duration_ms"] == param.minimum
    assert high["duration_ms"] == param.maximum


def test_fade_time_bounds_come_from_the_registry():
    base = reg.default_definition("typewriter")
    fade = reg.param_for("typewriter", "fade_ms")

    out, _ = _embedded({**base, "fade_ms": fade.maximum + 99},
                       type_name="typewriter")
    assert out["fade_ms"] == fade.maximum
    out, _ = _embedded({**base, "fade_ms": fade.minimum - 1},
                       type_name="typewriter")
    assert out["fade_ms"] == fade.minimum


def test_typewriter_has_no_cursor_anywhere():
    spec = reg.ANIMATION_SPECS["typewriter"]
    assert spec.cursor is None
    assert not [p for p in spec.params if p.key.startswith("cursor.")]
    assert "cursor" not in reg.default_definition("typewriter")


# ─── enums ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("value", list(reg.param_for("typewriter", "reveal").option_values))
def test_every_reveal_option_is_accepted(value):
    base = reg.default_definition("typewriter")
    out, _ = _embedded({**base, "reveal": value}, type_name="typewriter")
    assert out["reveal"] == value


def test_invalid_enums_fall_back_to_registry_defaults():
    reveal = reg.param_for("typewriter", "reveal")
    base = reg.default_definition("typewriter")
    out, _ = _embedded({**base, "reveal": "line"}, type_name="typewriter")
    assert out["reveal"] == reveal.default

    preset = reg.default_definition("fade_in")
    out, _ = _embedded({**preset, "easing": "wobble"}, type_name="fade_in")
    assert out["easing"] == reg.param_for("fade_in", "easing").default
    out, _ = _embedded({**base, "easing": "wobble"}, type_name="typewriter")
    assert out["easing"] == reg.param_for("typewriter", "easing").default


def test_slot_overrides_use_the_slot_parameter_bounds():
    duration = reg.SLOT_PARAMS["duration_ms"]
    raw = {
        "schema_version": 2,
        "containers": [{"id": "main", "type": "verse",
                        "blocks": {"text": {
            "animation": {"entry": {"use": "fade_in",
                                    "duration_ms": 99999}}}}}],
    }
    resolved, _ = normalize_theme(copy.deepcopy(raw))
    assert resolved["containers"][0]["blocks"]["text"]["animation"][
        "entry"]["duration_ms"] == duration.maximum


# ─── ParamForm ──────────────────────────────────────────────────────────────

def test_form_builds_every_registered_parameter(qapp):
    for name, spec in reg.ANIMATION_SPECS.items():
        form = _form(name)
        for param in spec.params:
            assert form.row_for(param.key) is not None, (name, param.key)
            assert form.control_for(param.key) is not None, (name, param.key)


def test_form_uses_chips_under_eight_options_and_dropdown_above(qapp):
    from ui.theme_kit import ChipSelect

    form = _form("typewriter")
    assert isinstance(form.control_for("reveal"), ChipSelect)
    assert form.control_for("fade_ms") is not None
    assert form.control_for("cursor.enabled") is None


def test_form_bounds_are_the_registry_bounds(qapp):
    form = _form("typewriter")
    for key in ("duration_ms", "fade_ms"):
        param = form.param(key)
        assert (param.minimum, param.maximum) == (
            reg.param_for("typewriter", key).minimum,
            reg.param_for("typewriter", key).maximum)


def test_form_honours_visible_if(qapp):
    # A throwaway definition with a conditional parameter (the generic
    # machinery, independent of any built-in's own parameter list).
    from core import animation_definitions

    raw = {
        "format": 1, "id": "probe_visible", "label": "Probe",
        "help": "A probe.", "role": "in", "elements": ["text"],
        "unit": "whole",
        "params": {"duration_ms": {"default": 500},
                   "easing": {"default": "linear"}},
        "custom": [
            {"id": "enabled", "label": "Enabled", "type": "bool",
             "control": "chips", "default": True, "help": "On."},
            {"id": "level", "label": "Level", "type": "number",
             "control": "number", "default": 5, "min": 0, "max": 10,
             "visible_if": {"param": "enabled", "equals": True},
             "help": "Only when enabled."},
        ],
        "tracks": [{"at": 0, "opacity": 0}, {"at": 100, "opacity": 1}],
    }
    definition, issues = animation_definitions.parse_definition(raw)
    assert issues == []
    from ui.widgets.theme_designer.param_form import ParamForm

    form = ParamForm(reg.spec_from_definition(definition))
    _FORMS.append(form)
    assert not form.row_for("level").isHidden()
    form.set_value("enabled", False)
    assert form.row_for("level").isHidden()
    form.set_value("enabled", True)
    assert not form.row_for("level").isHidden()


def test_form_preserves_unknown_keys(qapp):
    form = _FORMS.pop() if False else None  # keep fixture shape explicit
    from ui.widgets.theme_designer.param_form import ParamForm

    form = ParamForm("fade_in", {"type": "fade_in", "studio_note": "keep"})
    _FORMS.append(form)
    form.set_value("duration_ms", 750)
    values = form.values()
    assert values["duration_ms"] == 750
    assert values["studio_note"] == "keep"
    assert values["type"] == "fade_in"


def test_advanced_parameters_start_hidden(qapp):
    form = _form("custom")
    assert form.row_for("keyframes").isHidden()
    form._on_advanced(True)
    assert not form.row_for("keyframes").isHidden()


def test_form_keeps_cursor_none(qapp):
    form = _form("typewriter")
    form.set_value("cursor.enabled", False)
    assert form.values()["cursor"] == "none"
    form.set_value("cursor.enabled", True)
    assert isinstance(form.values()["cursor"], dict)


# ─── generated renderer defaults ────────────────────────────────────────────

def test_generated_js_matches_the_registry():
    generated = (ROOT / "display" / "animation_defaults.js").read_text()
    assert generated == reg.js_constants()


def test_display_loads_generated_defaults_before_the_engine():
    html = (ROOT / "display" / "display.html").read_text()
    defaults = html.index("animation_defaults.js")
    engine = html.index("display.js")
    assert defaults < engine


def test_renderers_use_the_registry_defaults():
    for path in ("display/display.js", "ui/widgets/display_view.py"):
        source = (ROOT / path).read_text()
        assert "RC_ANIM_DEFAULTS.reveal_duration_ms" in source, path
        assert re.search(r"def\.duration_ms : 900", source) is None, path
        assert re.search(r"durationMs \|\| 600", source) is None, path


def test_schema_no_longer_owns_animation_defaults():
    source = (ROOT / "core" / "theme_schema.py").read_text()
    assert "_preset_keyframes" not in source
    assert "600, 0, 5000" not in source
    assert "ANIMATION_SPECS" in source
