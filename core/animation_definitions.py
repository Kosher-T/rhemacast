"""Declarative animation definitions: data, never code.

An animation is one JSON object (see docs/animation_definition_guide.md and
docs/AN4_animation_definitions.md). The same parser reads the built-ins in
``core/animation_builtins.py`` and the user files in ``animations/`` beside the
theme folder (``RHEMACAST_ANIMATIONS_DIR`` overrides it).

Nothing here executes a definition. Every field is a number, a bounded string,
an enum or a reference to a primitive the renderer already knows.

Public API:
    Definition            one validated animation
    Issue                 file, field and reason for one problem
    FORMAT_VERSION
    PRIMITIVES
    UNITS
    load_definitions()    built-ins plus user files -> (definitions, issues)
    definition_for(id)
    parse_definition(raw, source)
    user_directory()
"""

from __future__ import annotations

import copy
import json
import logging
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Optional

logger = logging.getLogger(__name__)

__all__ = [
    "Definition", "Issue", "FORMAT_VERSION", "PRIMITIVES", "SCOPES", "UNITS",
    "builtin_data", "definition_for", "definitions", "load_definitions",
    "parse_definition", "reload_definitions", "user_directory",
]

FORMAT_VERSION = 1

#: The fixed motion vocabulary. A definition combines these; it cannot add one.
PRIMITIVES = (
    "opacity", "translate_x", "translate_y", "scale", "rotate", "blur",
    "reveal", "border",
)

#: What a definition may split the content into.
UNITS = ("whole", "line", "word", "letter")

ROLES = ("in", "out", "sustain")
ELEMENTS = ("text", "border")
#: What the animation acts on: one container's element box, or the
#: whole slide. Absent in older files means "container" (AN12).
SCOPES = ("container", "slide")
ORDER = ("forward", "reverse")
PARAM_TYPES = ("number", "enum", "bool", "color", "text", "easing",
               "keyframes")
CONTROLS = ("chips", "dropdown", "number", "toggle", "color", "text",
            "timeline")

_ID_RE = re.compile(r"^[a-z][a-z0-9_-]{0,47}$")
_PARAM_RE = re.compile(r"^[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*$")

_TOP_KEYS = {
    "format", "id", "label", "help", "role", "scope", "slide_eligible",
    "elements", "unit",
    "order", "stagger_ms", "params", "custom", "timing", "tracks", "cursor",
}
_PARAM_KEYS = {
    "id", "label", "type", "default", "min", "max", "step", "unit", "options",
    "max_length", "section", "control", "help", "visible_if", "advanced",
}
_COMMON_KEYS = {"default", "min", "max", "step", "label"}
_TIMING_KEYS = {"id", "label", "param", "count", "unit", "min", "max",
                "step", "default"}
#: Fixed order so a generated file is byte-identical between runs.
_CURSOR_KEYS = ("enabled_param", "char_param", "color_param", "blink_param",
                "hide_param")


@dataclass(frozen=True)
class Issue:
    """One reason a definition file was refused."""

    file: str
    field: str
    message: str

    def __str__(self) -> str:
        where = f"{self.file}: {self.field}" if self.field else self.file
        return f"{where}: {self.message}"


@dataclass(frozen=True)
class Definition:
    """One validated animation, built-in or user made."""

    id: str
    label: str
    help: str
    role: str
    elements: tuple[str, ...]
    tracks: tuple[dict, ...]
    #: "container" (acts on one element box) or "slide" (the whole
    #: slide; elements is then empty). AN12, docs/SLIDE_WIDE_ANIMATIONS.md.
    scope: str = "container"
    #: May this definition play on the whole slide? Built-in fade/scale
    #: presets and user definitions that opt in. AN13.
    slide_eligible: bool = False
    unit: Any = "whole"
    order: str = "forward"
    stagger_ms: int = 0
    params: dict = field(default_factory=dict)
    custom: tuple[dict, ...] = ()
    timing: tuple[dict, ...] = ()
    cursor: Optional[dict] = None
    source: str = "builtin"
    path: str = ""
    #: The parsed file, so a theme can store the whole definition.
    raw: dict = field(default_factory=dict)

    def param(self, key: str) -> dict:
        return dict(self.params.get(key, {}))

    def custom_param(self, key: str) -> Optional[dict]:
        for raw in self.custom:
            if raw["id"] == key:
                return dict(raw)
        return None

    def unit_for(self, values: dict) -> str:
        """The concrete unit for one set of parameter values."""
        if isinstance(self.unit, str):
            return self.unit
        chosen = values.get(self.unit.get("param", ""))
        return str(self.unit.get("map", {}).get(chosen, "whole"))

    def motion_data(self) -> dict:
        """What a slot must carry to play this definition anywhere."""
        return {
            "format": FORMAT_VERSION,
            "scope": self.scope,
            "slide_eligible": self.slide_eligible,
            "elements": list(self.elements),
            "unit": copy.deepcopy(self.unit),
            "order": self.order,
            "stagger_ms": self.stagger_ms,
            "timing": [dict(entry) for entry in self.timing],
            "tracks": [dict(track) for track in self.tracks],
            "cursor": dict(self.cursor) if self.cursor else None,
        }

    def stored_data(self) -> dict:
        """The whole definition, so a theme carries it and can edit it."""
        data = copy.deepcopy(self.raw) if self.raw else {}
        data.update({
            "format": FORMAT_VERSION,
            "id": self.id,
            "label": self.label,
            "help": self.help,
            "role": self.role,
            "scope": self.scope,
            "slide_eligible": self.slide_eligible,
            "elements": list(self.elements),
        })
        return data


# ─── reading ───────────────────────────────────────────────────────────────

def user_directory() -> Path:
    """Where user definitions live: ``animations/`` beside ``themes/``."""
    override = os.environ.get("RHEMACAST_ANIMATIONS_DIR")
    if override:
        return Path(override)
    return Path(__file__).resolve().parent.parent / "animations"


def builtin_data() -> tuple[dict, ...]:
    from core.animation_builtins import BUILTIN_DEFINITIONS
    return BUILTIN_DEFINITIONS


_DEFINITIONS: dict[str, Definition] = {}
_ISSUES: list[Issue] = []


def definitions() -> dict[str, Definition]:
    """The loaded definitions (built-ins plus user files)."""
    if not _DEFINITIONS:
        reload_definitions()
    return dict(_DEFINITIONS)


def definition_for(definition_id: str) -> Optional[Definition]:
    return definitions().get(str(definition_id))


def issues() -> list[Issue]:
    definitions()
    return list(_ISSUES)


def reload_definitions() -> tuple[dict[str, Definition], list[Issue]]:
    """Re-read built-ins and user files. Tests and Settings use this."""
    loaded, found = load_definitions()
    _DEFINITIONS.clear()
    _DEFINITIONS.update(loaded)
    _ISSUES[:] = found
    return dict(_DEFINITIONS), list(found)


def load_definitions(directory: Optional[Path] = None
                     ) -> tuple[dict[str, Definition], list[Issue]]:
    """Parse built-ins and every user file; a bad file is skipped, not fatal."""
    loaded: dict[str, Definition] = {}
    found: list[Issue] = []
    for raw in builtin_data():
        parsed, problems = parse_definition(raw, "built-in")
        found.extend(problems)
        if parsed is not None:
            loaded[parsed.id] = parsed
    root = Path(directory) if directory is not None else user_directory()
    try:
        files = sorted(root.glob("*.json"))
    except OSError:
        files = []
    builtin_ids = set(loaded)
    parsed_files: list[tuple[Path, Definition]] = []
    for path in files:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            found.append(Issue(str(path), "", f"not readable JSON: {exc}"))
            continue
        parsed, problems = parse_definition(raw, str(path))
        found.extend(problems)
        if parsed is not None:
            parsed_files.append((path, parsed))

    by_id: dict[str, list[tuple[Path, Definition]]] = {}
    for path, parsed in parsed_files:
        by_id.setdefault(parsed.id, []).append((path, parsed))
    for definition_id, entries in by_id.items():
        if definition_id in builtin_ids:
            # Built-ins are referenced by type, so replacing one would change
            # every theme using it and make the same theme look different on
            # another computer.
            for path, _parsed in entries:
                found.append(Issue(
                    str(path), "id",
                    f"{definition_id} belongs to a built-in, choose another "
                    "id (for example yourname_" + definition_id + ")"))
            continue
        if len(entries) > 1:
            names = ", ".join(str(path) for path, _parsed in entries)
            for path, _parsed in entries:
                found.append(Issue(
                    str(path), "id",
                    f"{definition_id} is defined by more than one file: "
                    f"{names}"))
            continue
        loaded[definition_id] = entries[0][1]
    return loaded, found


# ─── parsing ───────────────────────────────────────────────────────────────

class _Problems:
    def __init__(self, source: str):
        self.source = source
        self.items: list[Issue] = []

    def add(self, field_name: str, message: str) -> None:
        self.items.append(Issue(self.source, field_name, message))

    def __bool__(self) -> bool:
        return bool(self.items)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _number(problems: _Problems, raw: Any, key: str, *,
            minimum: Optional[float] = None,
            maximum: Optional[float] = None) -> Optional[float]:
    value = raw
    if not _is_number(value):
        problems.add(key, f"must be a number, got {type(value).__name__}")
        return None
    value = float(value)
    if minimum is not None and value < minimum:
        problems.add(key, f"must be at least {minimum}, got {value}")
        return None
    if maximum is not None and value > maximum:
        problems.add(key, f"must be at most {maximum}, got {value}")
        return None
    return value


def _text(problems: _Problems, raw: Any, key: str, *, max_length: int,
          required: bool = True) -> str:
    if raw is None and not required:
        return ""
    if not isinstance(raw, str):
        problems.add(key, f"must be text, got {type(raw).__name__}")
        return ""
    value = raw.strip()
    if required and not value:
        problems.add(key, "is required")
    if len(value) > max_length:
        problems.add(key, f"is longer than {max_length} characters")
        return ""
    return value


def _choice(problems: _Problems, raw: Any, key: str,
            values: Iterable[str]) -> str:
    allowed = tuple(values)
    if raw not in allowed:
        problems.add(key, f"must be one of {', '.join(allowed)}, got {raw!r}")
        return ""
    return str(raw)


def _token_or_color(problems: _Problems, raw: Any, key: str) -> str:
    """A color literal or an @token; the renderer resolves tokens later."""
    if not isinstance(raw, str) or not raw.strip():
        problems.add(key, "must be a color or an @token")
        return ""
    value = raw.strip()
    if value.startswith("@"):
        if not re.match(r"^@[A-Za-z_][A-Za-z0-9_-]{0,63}$", value):
            problems.add(key, f"invalid token reference {value!r}")
            return ""
        return value
    if re.match(r"^[#][0-9a-fA-F]{3,8}$", value) or value in (
            "currentColor", "transparent") or value.startswith(("rgb(", "hsl(")):
        return value
    problems.add(key, f"invalid color {value!r}")
    return ""


def _track(problems: _Problems, raw: Any, index: int) -> Optional[dict]:
    where = f"tracks[{index}]"
    if not isinstance(raw, dict):
        problems.add(where, "must be an object")
        return None
    out: dict = {}
    at = raw.get("at")
    if not _is_number(at) or not 0 <= float(at) <= 100:
        problems.add(f"{where}.at", "must be a number from 0 to 100")
        return None
    out["at"] = int(at) if float(at).is_integer() else float(at)
    for key, value in raw.items():
        if key == "at":
            continue
        if key not in PRIMITIVES:
            problems.add(f"{where}.{key}", f"unknown primitive {key!r}")
            continue
        if key == "opacity":
            if value == "base":
                out[key] = value
            else:
                out[key] = _number(problems, value, f"{where}.{key}", minimum=0,
                                   maximum=1)
        elif key in ("translate_x", "translate_y"):
            if isinstance(value, str) and re.match(r"^-?[\d.]+%$", value.strip()):
                out[key] = value.strip()
            else:
                out[key] = _number(problems, value, f"{where}.{key}",
                                   minimum=-2000, maximum=2000)
        elif key == "scale":
            out[key] = _number(problems, value, f"{where}.{key}", minimum=0.01,
                               maximum=4)
        elif key == "rotate":
            out[key] = _number(problems, value, f"{where}.{key}",
                               minimum=-1080, maximum=1080)
        elif key == "blur":
            if value == "base":
                out[key] = value
            else:
                out[key] = _number(problems, value, f"{where}.{key}",
                                   minimum=0, maximum=60)
        elif key == "reveal":
            out[key] = _number(problems, value, f"{where}.{key}", minimum=0,
                               maximum=1)
        elif key == "border":
            out[key] = _number(problems, value, f"{where}.{key}", minimum=0,
                               maximum=1)
    return out


def _custom_param(problems: _Problems, raw: Any, index: int) -> Optional[dict]:
    where = f"custom[{index}]"
    if not isinstance(raw, dict):
        problems.add(where, "must be an object")
        return None
    unknown = set(raw) - _PARAM_KEYS
    if unknown:
        problems.add(where, f"unknown keys: {', '.join(sorted(unknown))}")
    param_id = _text(problems, raw.get("id"), f"{where}.id", max_length=64)
    if param_id and not _PARAM_RE.match(param_id):
        problems.add(f"{where}.id", f"invalid parameter id {param_id!r}")
    label = _text(problems, raw.get("label"), f"{where}.label", max_length=60)
    kind = _choice(problems, raw.get("type"), f"{where}.type", PARAM_TYPES)
    out: dict = {"id": param_id, "label": label, "type": kind}
    control = raw.get("control")
    if control is not None:
        out["control"] = _choice(problems, control, f"{where}.control",
                                CONTROLS)
    section = raw.get("section")
    if section is not None:
        out["section"] = _text(problems, section, f"{where}.section",
                               max_length=40)
    help_text = _text(problems, raw.get("help"), f"{where}.help",
                      max_length=400)
    if help_text:
        out["help"] = help_text
    if raw.get("advanced") is not None:
        out["advanced"] = bool(raw.get("advanced"))
    if kind in ("number",):
        for key, low, high in (("min", -100000, 100000),
                              ("max", -100000, 100000),
                              ("step", 0.0001, 10000)):
            if key in raw:
                out[key] = _number(problems, raw[key], f"{where}.{key}",
                                   minimum=low, maximum=high)
        if "min" in out and "max" in out and out["min"] is not None \
                and out["max"] is not None and out["min"] > out["max"]:
            problems.add(where, "min is greater than max")
        if "default" in raw:
            out["default"] = _number(problems, raw["default"],
                                     f"{where}.default")
    elif kind == "enum":
        options = raw.get("options")
        if not isinstance(options, list) or not options:
            problems.add(f"{where}.options", "an enum needs a list of options")
        else:
            cleaned = []
            for option_index, option in enumerate(options):
                if isinstance(option, str):
                    cleaned.append({"value": option, "label": option.title()})
                elif isinstance(option, dict) and "value" in option:
                    value = _text(problems, option.get("value"),
                                  f"{where}.options[{option_index}].value",
                                  max_length=40)
                    label_text = _text(
                        problems, option.get("label", value),
                        f"{where}.options[{option_index}].label",
                        max_length=60)
                    cleaned.append({"value": value, "label": label_text})
                else:
                    problems.add(f"{where}.options[{option_index}]",
                                 "must be a value or {value, label}")
            out["options"] = cleaned
            if "default" in raw:
                out["default"] = _text(problems, raw["default"],
                                       f"{where}.default", max_length=40)
                if out["default"] not in [o["value"] for o in cleaned]:
                    problems.add(f"{where}.default",
                                 "is not one of the options")
    elif kind == "bool":
        out["default"] = bool(raw.get("default", False))
    elif kind == "color":
        if "default" in raw:
            out["default"] = _token_or_color(
                problems, raw["default"], f"{where}.default")
    elif kind == "text":
        if "default" in raw:
            out["default"] = _text(problems, raw["default"],
                                   f"{where}.default", max_length=200,
                                   required=False)
        if raw.get("max_length") is not None:
            out["max_length"] = int(_number(
                problems, raw["max_length"], f"{where}.max_length",
                minimum=1, maximum=200) or 0)
    elif kind == "easing":
        if "default" in raw:
            out["default"] = _text(problems, raw["default"],
                                   f"{where}.default", max_length=80)
    elif kind == "keyframes":
        out["control"] = "timeline"
    if raw.get("unit") is not None:
        out["unit"] = _text(problems, raw["unit"], f"{where}.unit",
                            max_length=12)
    condition = raw.get("visible_if")
    if condition is not None:
        if not isinstance(condition, dict) or "param" not in condition:
            problems.add(f"{where}.visible_if", "must be {param, equals}")
        else:
            cleaned = {"param": str(condition.get("param", ""))}
            if "equals" in condition:
                cleaned["equals"] = condition["equals"]
            elif "in" in condition and isinstance(condition["in"], list):
                cleaned["in"] = list(condition["in"])
            else:
                problems.add(f"{where}.visible_if",
                             "needs equals or in")
            out["visible_if"] = cleaned
    return out


def parse_definition(raw: Any, source: str = "definition"
                     ) -> tuple[Optional[Definition], list[Issue]]:
    """Validate one definition object. Returns (definition, issues)."""
    problems = _Problems(source)
    if not isinstance(raw, dict):
        problems.add("", "the definition must be a JSON object")
        return None, problems.items
    unknown = set(raw) - _TOP_KEYS
    if unknown:
        problems.add("", f"unknown keys: {', '.join(sorted(unknown))}")
    fmt = raw.get("format")
    if fmt != FORMAT_VERSION:
        problems.add("format", f"this app reads format {FORMAT_VERSION}, "
                               f"got {fmt!r}")
        return None, problems.items
    definition_id = _text(problems, raw.get("id"), "id", max_length=48)
    if definition_id and not _ID_RE.match(definition_id):
        problems.add("id", f"invalid id {definition_id!r}: lowercase letters, "
                           "digits, _ and - only, starting with a letter")
    label = _text(problems, raw.get("label"), "label", max_length=60)
    help_text = _text(problems, raw.get("help"), "help", max_length=400)
    role = _choice(problems, raw.get("role"), "role", ROLES)
    scope = _choice(problems, raw.get("scope", "container"), "scope", SCOPES)
    elements = raw.get("elements")
    if scope == "slide":
        # A slide animation is not attached to a container, so it
        # declares no element (AN12 design, docs/SLIDE_WIDE_ANIMATIONS.md).
        if elements not in (None, []):
            problems.add("elements",
                         "a slide definition declares no element")
        elements = []
    elif not isinstance(elements, list) or not elements:
        problems.add("elements", "needs at least one of text, border")
        elements = []
    else:
        elements = [_choice(problems, value, "elements", ELEMENTS)
                    for value in elements]
        elements = [value for value in elements if value]
    unit = raw.get("unit", "whole")
    if isinstance(unit, dict):
        unknown = set(unit) - {"param", "map"}
        if unknown:
            problems.add("unit", f"unknown keys: {', '.join(sorted(unknown))}")
        param = _text(problems, unit.get("param"), "unit.param", max_length=64)
        mapping = unit.get("map")
        if not isinstance(mapping, dict) or not mapping:
            problems.add("unit.map", "needs a value per parameter choice")
        else:
            for key, value in mapping.items():
                _choice(problems, value, f"unit.map.{key}", UNITS)
        unit = {"param": param, "map": dict(mapping or {})}
    else:
        unit = _choice(problems, unit, "unit", UNITS)
    slide_eligible = raw.get("slide_eligible", False)
    if not isinstance(slide_eligible, bool):
        problems.add("slide_eligible", "must be true or false")
        slide_eligible = False
    if scope == "slide" and unit != "whole":
        # Letter/word/line split one text element's content; the slide
        # has no text of its own, so slide scope plays the whole stage
        # as one box (AN12 design docs/SLIDE_WIDE_ANIMATIONS.md).
        problems.add("unit", "a slide definition plays the whole slide "
                             "as one box; unit must be whole")
    elif slide_eligible and unit != "whole":
        problems.add("unit", "a slide-eligible definition must use unit whole")
    order = _choice(problems, raw.get("order", "forward"), "order", ORDER)
    stagger = 0
    if "stagger_ms" in raw:
        stagger = int(_number(problems, raw["stagger_ms"], "stagger_ms",
                              minimum=0, maximum=2000) or 0)

    params: dict = {}
    raw_params = raw.get("params", {})
    if not isinstance(raw_params, dict):
        problems.add("params", "must be an object")
        raw_params = {}
    for key, value in raw_params.items():
        if key not in ("duration_ms", "easing"):
            problems.add(f"params.{key}",
                         "only duration_ms and easing can be tuned")
            continue
        if not isinstance(value, dict):
            problems.add(f"params.{key}", "must be an object")
            continue
        unknown = set(value) - _COMMON_KEYS
        if unknown:
            problems.add(f"params.{key}",
                         f"unknown keys: {', '.join(sorted(unknown))}")
        cleaned = {}
        if "default" in value:
            cleaned["default"] = (
                _number(problems, value["default"], f"params.{key}.default")
                if key == "duration_ms"
                else _text(problems, value["default"],
                           f"params.{key}.default", max_length=80))
        for bound in ("min", "max", "step"):
            if bound in value:
                cleaned[bound] = _number(
                    problems, value[bound], f"params.{key}.{bound}")
        if "label" in value:
            cleaned["label"] = _text(problems, value["label"],
                                     f"params.{key}.label", max_length=40)
        params[key] = cleaned

    custom = []
    raw_custom = raw.get("custom", [])
    if not isinstance(raw_custom, list):
        problems.add("custom", "must be a list")
        raw_custom = []
    seen = set()
    for index, item in enumerate(raw_custom):
        parsed = _custom_param(problems, item, index)
        if parsed is None:
            continue
        if parsed["id"] in seen:
            problems.add(f"custom[{index}].id",
                         f"{parsed['id']} is defined twice")
        seen.add(parsed["id"])
        custom.append(parsed)

    timing = []
    raw_timing = raw.get("timing", [])
    if not isinstance(raw_timing, list):
        problems.add("timing", "must be a list")
        raw_timing = []
    for index, item in enumerate(raw_timing):
        where = f"timing[{index}]"
        if not isinstance(item, dict):
            problems.add(where, "must be an object")
            continue
        unknown = set(item) - _TIMING_KEYS
        if unknown:
            problems.add(where, f"unknown keys: {', '.join(sorted(unknown))}")
        cleaned = {
            "id": _text(problems, item.get("id"), f"{where}.id", max_length=24),
            "label": _text(problems, item.get("label"), f"{where}.label",
                           max_length=40),
        }
        if item.get("param") is not None:
            cleaned["param"] = _text(problems, item["param"],
                                     f"{where}.param", max_length=64)
        if item.get("count") is not None:
            cleaned["count"] = _choice(problems, item["count"],
                                       f"{where}.count", ("units",))
        if item.get("unit") is not None:
            cleaned["unit"] = _text(problems, item["unit"], f"{where}.unit",
                                    max_length=12)
        for bound in ("min", "max", "step", "default"):
            if item.get(bound) is not None:
                cleaned[bound] = _number(problems, item[bound],
                                         f"{where}.{bound}")
        if (cleaned.get("min") is not None
                and cleaned.get("max") is not None
                and cleaned["min"] > cleaned["max"]):
            problems.add(where, "min is greater than max")
        timing.append(cleaned)
    if timing and len({item["id"] for item in timing}) != len(timing):
        problems.add("timing", "two modes share an id")

    tracks = []
    raw_tracks = raw.get("tracks")
    if not isinstance(raw_tracks, list) or len(raw_tracks) < 2:
        problems.add("tracks", "needs at least two moments")
        raw_tracks = raw_tracks if isinstance(raw_tracks, list) else []
    for index, item in enumerate(raw_tracks):
        track = _track(problems, item, index)
        if track is not None:
            tracks.append(track)
    if tracks:
        if tracks[0]["at"] != 0 or tracks[-1]["at"] != 100:
            problems.add("tracks", "must start at 0 and end at 100")
        elif any(b["at"] <= a["at"] for a, b in zip(tracks, tracks[1:])):
            problems.add("tracks", "moments must increase")

    cursor = None
    if raw.get("cursor") is not None:
        item = raw["cursor"]
        if not isinstance(item, dict):
            problems.add("cursor", "must be an object")
        else:
            unknown = set(item) - set(_CURSOR_KEYS)
            if unknown:
                problems.add("cursor",
                             f"unknown keys: {', '.join(sorted(unknown))}")
            cursor = {}
            for key in _CURSOR_KEYS:
                if key in item:
                    cursor[key] = _text(problems, item[key], f"cursor.{key}",
                                        max_length=64)

    if problems:
        return None, problems.items
    return Definition(
        id=definition_id, label=label, help=help_text, role=role,
        elements=tuple(elements), tracks=tuple(tracks), scope=scope,
        slide_eligible=slide_eligible, unit=unit, order=order,
        stagger_ms=stagger, params=params, custom=tuple(custom),
        timing=tuple(timing), cursor=cursor, source=source,
        path=source if source.endswith(".json") else "",
        raw=copy.deepcopy(raw),
    ), []
