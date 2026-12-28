"""Animation parameter registry, generated from declarative definitions.

Every animation is a definition in ``core/animation_definitions.py`` (the
built-ins live in ``core/animation_builtins.py``, user files in
``animations/``). This module turns each definition into the :class:`ParamSpec`
records that ``core.theme_schema`` validates with and the Theme Designer's
``ParamForm`` builds its controls from, so adding an animation is a data file
change, never a branch here.

The Display renderer gets its fallback defaults and the definition motion data
from :func:`runtime_defaults`; ``display/animation_defaults.js`` is generated
from it and a test fails if the checked-in file drifts.
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from typing import Any, Optional

from core import animation_definitions as _definitions
from core.animation_definitions import (
    FORMAT_VERSION,
    PRIMITIVES,
    UNITS,
)
from core.constants import (
    ANIMATION_DURATION_MAX_MS,
    ANIMATION_DURATION_MIN_MS,
    ANIMATION_DURATION_STEP_MS,
    OVERLAP_IN_OFFSET_MS,
)

__all__ = [
    "ANIMATION_EASINGS", "ANIMATION_SPECS", "ANIMATION_TYPES",
    "AnimationSpec", "FORMAT_VERSION", "PRIMITIVES", "ParamOption",
    "ParamSpec", "ROLE_IN", "ROLE_OUT", "ROLE_SUSTAIN", "SLOT_PARAMS",
    "UNITS", "cursor_defaults", "default_definition", "default_definitions",
    "definition_for", "js_constants", "param_for", "renderer_definitions",
    "scope_for", "spec_from_definition",
    "role_fits", "role_for", "runtime_defaults", "runtime_defaults_js",
    "spec_for",
]


# ─── value types ────────────────────────────────────────────────────────────

PARAM_TYPES = (
    "number", "enum", "bool", "color", "easing", "angle", "length",
    "text", "keyframes",
)


@dataclass(frozen=True)
class ParamOption:
    value: str
    label: str


@dataclass(frozen=True)
class ParamSpec:
    key: str
    label: str
    type: str
    default: Any = None
    minimum: Optional[float] = None
    maximum: Optional[float] = None
    step: Optional[float] = None
    unit: str = ""
    options: tuple[ParamOption, ...] = ()
    help: str = ""
    visible_if: Optional[dict] = None
    group: str = ""
    advanced: bool = False
    max_length: Optional[int] = None

    def __post_init__(self) -> None:
        if self.type not in PARAM_TYPES:
            raise ValueError(f"param {self.key}: unknown type {self.type!r}")
        if self.type == "enum" and not self.options:
            raise ValueError(f"param {self.key}: enum needs options")
        if self.type in ("number", "angle", "length"):
            if self.minimum is not None and self.maximum is not None:
                if self.minimum > self.maximum:
                    raise ValueError(
                        f"param {self.key}: min {self.minimum} > max {self.maximum}")
            if self.default is not None and self.minimum is not None:
                if float(self.default) < float(self.minimum):
                    raise ValueError(f"param {self.key}: default below min")
            if self.default is not None and self.maximum is not None:
                if float(self.default) > float(self.maximum):
                    raise ValueError(f"param {self.key}: default above max")

    @property
    def option_values(self) -> tuple[str, ...]:
        return tuple(option.value for option in self.options)


@dataclass(frozen=True)
class AnimationSpec:
    type: str
    label: str
    help: str
    params: tuple[ParamSpec, ...]
    keyframes: tuple[dict, ...] = ()
    #: ``in``, ``out`` or ``sustain``: what it does to the content.
    role: str = "in"
    #: ``container`` (one element box) or ``slide`` (whole slide).
    scope: str = "container"
    slide_eligible: bool = False
    #: The cursor part this definition can use, or None.
    cursor: Optional[dict] = None
    #: Alternative timing modes (duration, speed), or ().
    timing: tuple[dict, ...] = ()
    #: The declarative definition behind it (unit, parameters, timing).
    definition: Optional[Any] = None

    def param(self, key: str) -> ParamSpec:
        for spec in self.params:
            if spec.key == key:
                return spec
        raise KeyError(f"animation {self.type!r} has no parameter {key!r}")

    def params_in_group(self, group: str) -> tuple[ParamSpec, ...]:
        return tuple(p for p in self.params if p.group == group)


# ─── shared enums ───────────────────────────────────────────────────────────

ANIMATION_EASINGS = (
    "ease-out", "ease-in", "ease-in-out", "linear", "spring", "smooth",
)

ROLE_IN = "in"
ROLE_OUT = "out"
ROLE_SUSTAIN = "sustain"


def _easing_options() -> tuple[ParamOption, ...]:
    return tuple(ParamOption(value, value.replace("-", " ").title())
                 for value in ANIMATION_EASINGS)


# ─── definitions -> parameter specs ─────────────────────────────────────────

def _visible(raw: Optional[dict]) -> Optional[dict]:
    if not raw:
        return None
    out = {"key": raw.get("param", "")}
    if "equals" in raw:
        out["equals"] = raw["equals"]
    elif "in" in raw:
        out["in"] = list(raw["in"])
    return out


def _custom_spec(raw: dict) -> ParamSpec:
    kind = raw["type"]
    options = tuple(ParamOption(option["value"], option["label"])
                    for option in raw.get("options", ()))
    if kind == "easing" and not options:
        options = _easing_options()
    return ParamSpec(
        raw["id"], raw["label"], kind, raw.get("default"),
        raw.get("min"), raw.get("max"), raw.get("step"), raw.get("unit", ""),
        options, raw.get("help", ""), _visible(raw.get("visible_if")),
        raw.get("section", ""), bool(raw.get("advanced")),
        raw.get("max_length"))


def _common_spec(key: str, definition: _definitions.Definition) -> ParamSpec:
    tuned = definition.param(key)
    if key == "duration_ms":
        default = int(tuned.get("default", 600))
        low = int(tuned.get("min", 0))
        high = int(tuned.get("max", ANIMATION_DURATION_MAX_MS))
        step = int(tuned.get("step", ANIMATION_DURATION_STEP_MS))
        return ParamSpec(
            "duration_ms", tuned.get("label", "Duration"), "number",
            default, low, high, step, "ms",
            help="How long the animation runs, from its first change to its "
                 "last.")
    return ParamSpec(
        "easing", tuned.get("label", "Easing"), "easing",
        tuned.get("default", "ease-out"), options=_easing_options(),
        help="Curve of the motion.")


def _animation_spec(definition: _definitions.Definition) -> AnimationSpec:
    params = [_common_spec("duration_ms", definition),
              _common_spec("easing", definition)]
    params.extend(_custom_spec(raw) for raw in definition.custom)
    return AnimationSpec(
        type=definition.id, label=definition.label, help=definition.help,
        params=tuple(params), keyframes=tuple(definition.tracks),
        role=definition.role, scope=definition.scope,
        slide_eligible=definition.slide_eligible,
        cursor=definition.cursor,
        timing=tuple(definition.timing), definition=definition)


ANIMATION_SPECS: dict[str, AnimationSpec] = {
    definition.id: _animation_spec(definition)
    for definition in _definitions.definitions().values()
}
ANIMATION_TYPES = tuple(ANIMATION_SPECS)

#: The common overrides a slot may carry on top of its definition.
SLOT_PARAMS = {
    "duration_ms": ParamSpec(
        "duration_ms", "Duration", "number", 600, 0,
        ANIMATION_DURATION_MAX_MS, ANIMATION_DURATION_STEP_MS, "ms",
        help="How long the animation runs, from its first change to its "
             "last."),
    "easing": ParamSpec(
        "easing", "Easing", "easing", "ease-out", options=_easing_options(),
        help="Curve of the motion."),
}


def definition_for(animation_id: str) -> Optional[_definitions.Definition]:
    return _definitions.definition_for(animation_id)


def spec_from_definition(definition: Any) -> AnimationSpec:
    """The ParamSpec view of one definition object (user or stored)."""
    if not isinstance(definition, _definitions.Definition):
        parsed, issues = _definitions.parse_definition(
            definition, "definition")
        if parsed is None:
            raise ValueError(str(issues[0]) if issues else
                             "invalid animation definition")
        definition = parsed
    return _animation_spec(definition)


def spec_for(animation_type: str) -> AnimationSpec:
    try:
        return ANIMATION_SPECS[str(animation_type)]
    except KeyError as exc:
        raise KeyError(f"unknown animation type {animation_type!r}") from exc


def param_for(animation_type: str, key: str) -> ParamSpec:
    return spec_for(animation_type).param(key)


def role_for(animation_type: str) -> str:
    """The declared role of one animation, or "" for an unknown type."""
    spec = ANIMATION_SPECS.get(str(animation_type))
    return spec.role if spec is not None else ""


def scope_for(animation_type: str) -> str:
    """The declared scope of one animation, or "" for an unknown type."""
    spec = ANIMATION_SPECS.get(str(animation_type))
    return spec.scope if spec is not None else ""


def role_fits(role: str, phase: str) -> bool:
    """Whether a role belongs in one phase (entry/in, sustain, out)."""
    if str(phase) == "sustain":
        return role == ROLE_SUSTAIN
    if str(phase) in ("out", "transition_out"):
        return role == ROLE_OUT
    return role == ROLE_IN


# ─── defaults ──────────────────────────────────────────────────────────────

def _cursor_defaults() -> dict:
    for spec in ANIMATION_SPECS.values():
        if not any(param.key.startswith("cursor.") for param in spec.params):
            continue
        out = {}
        for param in spec.params:
            if not param.key.startswith("cursor.") or param.key == "cursor.enabled":
                continue
            out[param.key.split(".", 1)[1]] = copy.deepcopy(param.default)
        return out
    return {}


def cursor_defaults() -> dict:
    return _cursor_defaults()


def _set_nested(target: dict, key: str, value: Any) -> None:
    if "." not in key:
        target[key] = value
        return
    root, leaf = key.split(".", 1)
    current = target.get(root)
    if not isinstance(current, dict):
        current = {}
        target[root] = current
    current[leaf] = value


def default_definition(animation_type: str) -> dict:
    """The definition a dropdown choice stores: every parameter's default."""
    spec = spec_for(animation_type)
    out: dict = {"type": spec.type, "label": spec.label}
    for param in spec.params:
        if param.key == "keyframes":
            out["keyframes"] = copy.deepcopy(list(spec.keyframes))
            continue
        if param.key == "cursor.enabled":
            if param.default:
                out["cursor"] = cursor_defaults()
            continue
        if param.key.startswith("cursor."):
            continue
        _set_nested(out, param.key, copy.deepcopy(param.default))
    return out


def default_definitions() -> dict:
    """Every definition as a stored default, for legacy name resolution."""
    return {name: default_definition(name) for name in ANIMATION_SPECS}


def renderer_definitions() -> dict:
    """What the Display needs per animation: its declarative motion."""
    return {definition.id: definition.motion_data()
            for definition in _definitions.definitions().values()}


# ─── runtime (Display renderer) ─────────────────────────────────────────────

def _reveal_default() -> int:
    for definition in _definitions.definitions().values():
        if any("reveal" in track for track in definition.tracks):
            value = definition.param("duration_ms").get("default")
            return int(value if value is not None else 900)
    return 900


def runtime_defaults() -> dict:
    """Fallback values the Display uses when a field is missing."""
    return {
        "duration_ms": SLOT_PARAMS["duration_ms"].default,
        "reveal_duration_ms": _reveal_default(),
        "overlap_in_offset_ms": OVERLAP_IN_OFFSET_MS,
        "easing": "ease-out",
        "reveal_easing": "linear",
        "cursor": cursor_defaults(),
        "easings": list(ANIMATION_EASINGS),
        "types": list(ANIMATION_TYPES),
        "roles": {name: spec.role for name, spec in ANIMATION_SPECS.items()},
        "definitions": renderer_definitions(),
    }


def _js_json() -> str:
    return json.dumps(runtime_defaults(), ensure_ascii=False,
                      separators=(",", ":"))


def js_constants() -> str:
    """The generated `animation_defaults.js` body."""
    return (
        "// GENERATED by core/animation_registry.py. Do not edit by hand.\n"
        "// Regenerate with: python -c \"from core.animation_registry import "
        "js_constants; open('display/animation_defaults.js','w').write("
        "js_constants())\"\n"
        f"const RC_ANIM_DEFAULTS = {_js_json()};\n"
        f"const RC_ANIM_ELEMENTS = {_elements_json()};\n"
    )


def _elements_json() -> str:
    # Lazy import: core.animation_elements reads ANIMATION_SPECS from here.
    from core.animation_elements import renderer_registry
    return json.dumps(renderer_registry(), ensure_ascii=False,
                      separators=(",", ":"))


def runtime_defaults_js() -> str:
    """A script body that defines the same objects on `window`."""
    return (f"window.RC_ANIM_DEFAULTS = {_js_json()};\n"
            f"window.RC_ANIM_ELEMENTS = {_elements_json()};")
