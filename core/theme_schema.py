"""
core/theme_schema.py

Theme schema v2: validation, defaults, sanitisation, animation registry and
the safe fallback theme.

This module is the single authoritative gate for theme data that reaches the
display renderer. It never writes to disk and never mutates its input.

Public API:
    SCHEMA_VERSION
    ThemeReport
    SAFE_THEME
    BUILTIN_ANIMATIONS
    normalize_theme(raw, name=None) -> (resolved, report)

The resolved dict is complete: every documented default is filled, shared
references are expanded, v1 themes are migrated, and every value is safe to
hand to CSS. Unknown keys are dropped with a warning; the raw theme keeps
them for the designer round trip.
"""

from __future__ import annotations

import copy
import logging
import math
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Optional

logger = logging.getLogger(__name__)

from core import animation_elements
from core import content_types
from core.animation_registry import (
    ANIMATION_SPECS,
    ANIMATION_TYPES,
    ANIMATION_EASINGS as EASINGS,
    SLOT_PARAMS,
    cursor_defaults,
    default_definitions,
    role_fits,
    role_for,
)

SCHEMA_VERSION = 3
ANIMATION_SCOPES = ("container", "slide")

OVERFLOWS = ("hidden", "visible")
VALIGNS = ("top", "center", "bottom")
TEXT_ALIGNS = ("left", "center", "right", "justify")
TEXT_TRANSFORMS = ("upper", "lower", "title", "sentence", "original")
FONT_STYLES = ("normal", "italic")
TEXT_DECORATIONS = ("none", "underline", "line-through")
DIRECTIONS = ("ltr", "rtl")
VERTICAL_ALIGNS = ("top", "middle", "baseline", "bottom")
REFERENCE_POSITIONS = ("above_verse", "below_verse")
TRANSLATION_POSITIONS = (
    "above_verse", "below_verse", "above_reference", "below_reference",
    "left_of_reference", "right_of_reference",
)
VERSE_MODES = ("inline", "block")
#: What rides in a container. The registry is the one definition; this is a
#: snapshot for readers, while the validator asks the registry live so a new
#: registration validates without a restart.
CONTENT_TYPES = content_types.ids()
CONTENT_TYPE_DEFAULT = content_types.NONE
#: Custom containers name the operator text slot they show.
SLOT_DEFAULT = content_types.SLOT_DEFAULT
SLOT_MAX_LENGTH = 32
#: Shared group background: off by default, padding starts at 24 px.
GROUP_PADDING_DEFAULT = 24
SCRIPTURE = "scripture"

ANCHORS = (
    "top_left", "top_right", "bottom_left", "bottom_right",
    "center", "left", "right", "top", "bottom", "fill",
)

#: The nine pin points, row-major. A container can anchor any of these points
#: of its own box to a point of the canvas (docs/theme_file_reference.md §5.3).
#: They are the legacy anchor names minus ``fill``, which stretches instead.
POSITION_POINTS = (
    "top_left", "top", "top_right",
    "left", "center", "right",
    "bottom_left", "bottom", "bottom_right",
)
POSITION_MODES = ("canvas", "edge")
POSITION_EDGES = ("top", "bottom", "left", "right")
POSITION_UNITS = ("px", "percent")
POSITION_TARGET_DEFAULT = "canvas"
#: Who owns a group's placement: the trunk's own position (the default, which
#: reproduces every pre-Prompt-L file) or the group's stored position.
POSITION_DRIVERS = ("trunk", "group")
POSITION_DRIVER_DEFAULT = "trunk"
#: Hard limits the Designer fields must use; the validator below reads them too.
MAX_CONTAINERS = 16
POSITION_LIMITS = (-10000.0, 10000.0)
CONTAINER_MAX_WIDTH = 7680.0
CONTAINER_MAX_HEIGHT = 4320.0

#: One unit's ``(minimum, maximum, step)``. ``None`` means unbounded.
FieldLimit = tuple[Optional[float], Optional[float], float]

#: Canvas-independent ranges for numeric Designer fields, keyed by the spec's
#: leaf name. The fields and the validator are meant to share these numbers;
#: a widget never invents a range of its own. Canvas-dependent lengths come
#: from :func:`size_limits` / :func:`offset_limits` instead.
FIELD_LIMITS: dict[str, dict[str, FieldLimit]] = {
    # canvas / container page
    "width": {"": (320, 7680, 10), "px": (0, 7680, 1.0),
              "%": (0.0, 100.0, 1.0)},
    "height": {"": (240, 4320, 10), "px": (0, 4320, 1.0),
               "%": (0.0, 100.0, 1.0)},
    "padding": {"px": (0, 400, 1)},
    "layer": {"": (0, 100, 1)},
    "border_radius": {"px": (0, 400, 1)},
    "border_padding": {"px": (0, 400, 1)},
    "opacity": {"": (0.0, 1.0, 0.05)},
    # block pages
    "size": {"px": (5, 400, 1), "em": (0, 400, 0.1)},
    "min_size": {"px": (1, 400, 1)},
    "weight": {"": (100, 900, 100)},
    "line_height": {"": (0.5, 3.0, 0.05)},
    "letter_spacing": {"px": (-20, 40, 1), "em": (-20, 40, 0.1)},
    "word_spacing": {"px": (-20, 40, 1), "em": (-20, 40, 0.1)},
    "max_lines": {"": (1, 20, 1)},
    "gap": {"px": (0, 200, 1)},
    "margin_left": {"px": (-400, 400, 1), "em": (-400, 400, 0.1)},
    "margin_right": {"px": (0, 40, 1), "em": (0, 40, 0.1)},
    # nested numeric editors (border/shadow), same numbers as the validator
    "border_width": {"": (0, 40, 1)},
    "shadow_x": {"": (-500, 500, 1)},
    "shadow_y": {"": (-500, 500, 1)},
    "shadow_blur": {"": (0, 500, 1)},
    "shadow_spread": {"": (-500, 500, 1)},
}
#: Padding/margin *side* fields (``FourSideField``) carry their bounds in the
#: spec that declares them, so they are not repeated here.


def canvas_axis(theme: Any, axis: str) -> float:
    """Live canvas width/height for *axis*, with the 1920×1080 fallback."""
    fallback = 1920.0 if axis == "width" else 1080.0
    canvas = theme.get("canvas") if isinstance(theme, dict) else None
    if not isinstance(canvas, dict):
        return fallback
    try:
        value = float(canvas.get(axis))
    except (TypeError, ValueError):
        return fallback
    return value if value > 0 else fallback


def size_limits(axis_total: float) -> dict[str, FieldLimit]:
    """Container width/height: px up to the live canvas, percent 0–100."""
    total = float(axis_total) if axis_total else 0.0
    return {"px": (0.0, total, 1.0), "%": (0.0, 100.0, 1.0)}


def offset_limits(axis_total: float) -> dict[str, FieldLimit]:
    """X/Y offsets: schema pixels, or −100…100 percent of the canvas."""
    return {"px": (POSITION_LIMITS[0], POSITION_LIMITS[1], 1.0),
            "%": (-100.0, 100.0, 1.0)}


#: CSS root/stage font size. `font-size: 2em` resolves against the parent
#: element; the Designer preview stage has no authored font size, so one em
#: is 16 px there. Every other em field resolves against its own font size.
EM_PARENT_PX = 16.0
EM_FONT_FIELDS = ("size",)
EM_OWN_FONT_FIELDS = (
    "letter_spacing", "word_spacing", "margin_left", "margin_right",
    "padding", "padding_top", "padding_right", "padding_bottom",
    "padding_left", "margin_top", "margin_bottom",
)


def em_reference(theme: Any, path: tuple | list) -> float:
    """px per em for a Designer field, matching the renderer's CSS basis.

    `size` resolves against the parent font (16 px on the preview stage).
    Spacing and side fields resolve against the element's own font size,
    which is the block's authored Size; an absent Size uses the CSS default
    of 2.5rem (40 px). Padding is px-only in the renderer, but a stored em
    value still resolves against the same own-font reference.
    """
    parts = [str(part) for part in (path or ())]
    leaf = parts[-1] if parts else ""
    if leaf in EM_FONT_FIELDS:
        return EM_PARENT_PX
    if leaf not in EM_OWN_FONT_FIELDS:
        return 0.0
    theme = theme if isinstance(theme, dict) else {}
    size = None
    if "blocks" in parts:
        at = parts.index("blocks")
        container = None
        if len(parts) >= 2 and parts[0] == "containers" and parts[1].isdigit():
            index = int(parts[1])
            containers = theme.get("containers") or []
            if 0 <= index < len(containers):
                container = containers[index]
        if at + 1 < len(parts):
            size = _block_font_size(container, parts[at + 1])
    if size is None:
        size = 40.0
    return max(1.0, float(size))


def _block_font_size(container: Any, block_name: str) -> Optional[float]:
    """The authored font size of one block of the selected container."""
    if not isinstance(container, dict):
        return None
    blocks = container.get("blocks")
    if not isinstance(blocks, dict):
        return None
    block = blocks.get(block_name)
    if not isinstance(block, dict):
        return None
    return _length_px(block.get("size"), 40.0)


def _length_px(value: Any, fallback: float) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    text = str(value or "").strip()
    if text.endswith("em"):
        try:
            return float(text[:-2]) * EM_PARENT_PX
        except ValueError:
            return fallback
    if text.endswith("px"):
        try:
            return float(text[:-2])
        except ValueError:
            return fallback
    return fallback


def convert_length(value: float, old_unit: str, new_unit: str,
                   axis_total: float, *, em_ref: float = 0.0
                   ) -> Optional[float]:
    """Convert px ↔ % against the canvas, and px ↔ em against the font ref.

    Unrelated pairs keep the number. ``em_ref`` is px per em: 16 for font
    Size, the block's own font size for spacing and side fields (see
    :func:`em_reference`). Without it an em switch keeps the number, which
    does not preserve the rendered size.
    """
    if old_unit == new_unit:
        return float(value)
    total = float(axis_total or 0.0)
    if old_unit == "px" and new_unit == "%":
        return float(value) / total * 100.0 if total > 0 else None
    if old_unit == "%" and new_unit == "px":
        return float(value) / 100.0 * total
    ref = float(em_ref or 0.0)
    if ref > 0 and old_unit == "px" and new_unit == "em":
        return float(value) / ref
    if ref > 0 and old_unit == "em" and new_unit == "px":
        return float(value) * ref
    return float(value)


def limits_for(name: str) -> Optional[dict[str, FieldLimit]]:
    """Ranges for a canvas-independent field, or ``None`` when it has none."""
    return FIELD_LIMITS.get(str(name))


#: Blocks whose animation may carry `split` (see theme_file_reference §4.1).
SPLIT_BLOCKS = ("text", "reference", "title", "translation")
CORNER_KEYS = ("top_left", "top_right", "bottom_left", "bottom_right")
BORDER_STYLES = (
    "none", "solid", "dashed", "dotted", "double",
    "groove", "ridge", "inset", "outset",
)
FILTER_FUNCS = {
    "blur": (0, 60), "brightness": (0, 4), "contrast": (0, 4),
    "saturate": (0, 8), "grayscale": (0, 1), "sepia": (0, 1),
    "hue-rotate": (-1080, 1080), "opacity": (0, 1),
}

#: One text block plus the container's layout block. Content types replaced
#: the old per-content blocks (reference/translation/verse_num/title): what a
#: container shows is its `type`, never its id.
BLOCK_IDS = ("body", "text")
BLOCK_ALIASES: dict = {}
#: Blocks the old multi-block container schema used. A file that carries one
#: is old-format: it is rejected with a clear message, never migrated.
LEGACY_BLOCKS = ("reference", "translation", "verse_num", "title")

INHERITABLE_TRANSLATION_FIELDS = (
    "font_family", "size", "weight", "line_height", "letter_spacing",
    "text_transform", "font_style",
)

_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.\-]{0,63}$")
_ID_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
#: Longest container id. The id doubles as the renderer's DOM id, so the
#: pattern stays CSS-selector safe; the Designer validates against it before
#: it writes, or ``normalize_theme`` would silently rewrite the id at render.
CONTAINER_ID_MAX_LENGTH = 32
_ANIM_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]{0,63}$")
_NUM_RE = re.compile(r"^-?\d+(?:\.\d+)?$")
_PX_RE = re.compile(r"^(-?\d+(?:\.\d+)?)px$", re.I)
_PCT_RE = re.compile(r"^(-?\d+(?:\.\d+)?)%$")
_EM_RE = re.compile(r"^(-?\d+(?:\.\d+)?)em$", re.I)
_CUBIC_RE = re.compile(
    r"^cubic-bezier\(\s*(-?\d*\.?\d+)\s*,\s*(-?\d*\.?\d+)\s*,"
    r"\s*(-?\d*\.?\d+)\s*,\s*(-?\d*\.?\d+)\s*\)$")
_HEX_RE = re.compile(r"^#([0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
_FUNC_COLOR_RE = re.compile(
    r"^(rgba?|hsla?)\(\s*[0-9.%\s,/+-]+\)$", re.I)
_GRADIENT_RE = re.compile(r"^(linear|radial)-gradient\((.+)\)$", re.I)
_FAMILY_RE = re.compile(r"^[A-Za-z0-9 ,'\"._\-]+$")
_BAD_CSS = ("url(", "expression", "javascript:", "@import", "var(", ";", "{", "}",
            "</", "<!--", "\\")

NAMED_COLORS = {
    "transparent", "currentcolor", "inherit", "initial", "unset",
    "black", "white", "red", "green", "blue", "yellow", "orange", "purple",
    "pink", "gray", "grey", "silver", "gold", "lime", "navy", "teal",
    "aqua", "cyan", "magenta", "fuchsia", "maroon", "olive", "brown",
}


@dataclass
class ThemeReport:
    """Warnings, errors, and notes produced while normalising one theme."""

    theme: str = ""
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def warn(self, path: str, message: str, value: Any = None,
             fallback: Any = None) -> None:
        entry = f"theme={self.theme or '?'} path={path} {message}"
        if value is not None:
            entry += f" value={value!r}"
        if fallback is not None:
            entry += f" fallback={fallback!r}"
        self.warnings.append(entry)
        logger.warning(entry)

    def error(self, path: str, message: str, value: Any = None) -> None:
        entry = f"theme={self.theme or '?'} path={path} {message}"
        if value is not None:
            entry += f" value={value!r}"
        self.errors.append(entry)
        logger.error(entry)

    def note(self, path: str, message: str, value: Any = None) -> None:
        """Report an expected, harmless repair (unknown key) at DEBUG.

        Spec §6.2: unknown keys are ignored and reported once per path at
        DEBUG, because hand-written themes routinely carry designer-only or
        future fields and must not spam the log.
        """
        entry = f"theme={self.theme or '?'} path={path} {message}"
        if value is not None:
            entry += f" value={value!r}"
        self.notes.append(entry)
        logger.debug(entry)

    @property
    def ok(self) -> bool:
        return not self.errors


# ─── Primitive coercers ──────────────────────────────────────────────────────


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def parse_number(value: Any) -> Optional[float]:
    """JSON number or numeric string ("42", "42px"). No percentages."""
    if _is_number(value):
        return float(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text.endswith("px"):
            text = text[:-2].strip()
        if _NUM_RE.match(text):
            try:
                return float(text)
            except ValueError:
                return None
    return None


def _fmt_number(value: float) -> Any:
    return int(value) if float(value).is_integer() else value


def coerce_number(value: Any, default: float, lo: float, hi: float, *,
                  path: str, report: ThemeReport, integer: bool = False,
                  label: str = "") -> Any:
    number = parse_number(value)
    if number is None:
        report.warn(path, f"{label or 'value'} is not numeric", value, default)
        return default
    clamped = min(hi, max(lo, number))
    if clamped != number:
        report.warn(path, f"{label or 'value'} out of range {lo}..{hi}",
                    value, _fmt_number(clamped))
    if integer:
        return int(round(clamped))
    return _fmt_number(clamped)


def parse_length(value: Any, *, percent: bool = False, em: bool = False,
                 auto: bool = False, inherit: bool = False) -> Optional[Any]:
    """Length -> number (px), "N%" / "Nem" string, or "auto"/"inherit"."""
    if value is None:
        return None
    if _is_number(value):
        return _fmt_number(float(value))
    if not isinstance(value, str):
        return None
    text = value.strip()
    low = text.lower()
    if px := _PX_RE.match(text):
        return _fmt_number(float(px.group(1)))
    if _NUM_RE.match(text):
        return _fmt_number(float(text))
    if percent and (m := _PCT_RE.match(text)):
        return f"{_fmt_number(float(m.group(1)))}%"
    if em and (m := _EM_RE.match(text)):
        return f"{_fmt_number(float(m.group(1)))}em"
    if auto and low == "auto":
        return "auto"
    if inherit and low == "inherit":
        return "inherit"
    return None


def coerce_length(value: Any, default: Any, *, path: str, report: ThemeReport,
                  minimum: float = -400, maximum: float = 4000,
                  percent: bool = False, em: bool = False,
                  auto: bool = False, inherit: bool = False,
                  integer: bool = False, label: str = "") -> Any:
    parsed = parse_length(value, percent=percent, em=em, auto=auto,
                          inherit=inherit)
    if parsed is None:
        report.warn(path, f"{label or 'length'} is invalid", value, default)
        return default
    if isinstance(parsed, str):
        return parsed
    clamped = min(maximum, max(minimum, float(parsed)))
    if clamped != float(parsed):
        report.warn(path, f"{label or 'length'} out of range",
                    value, _fmt_number(clamped))
    return int(round(clamped)) if integer else _fmt_number(clamped)


def coerce_bool(value: Any, default: bool, *, path: str,
                report: ThemeReport) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lower() in ("true", "false"):
        report.warn(path, "boolean written as a string", value, default)
        return value.strip().lower() == "true"
    report.warn(path, "not a boolean", value, default)
    return default


def coerce_enum(value: Any, allowed: tuple, default: str, *, path: str,
                report: ThemeReport) -> str:
    # Absent (or explicit null) means "take the documented default"; only a
    # present-but-invalid value is worth a warning.
    if value is None:
        return default
    if isinstance(value, str) and value in allowed:
        return value
    report.warn(path, "invalid enum value", value, default)
    return default


def clean_text(value: Any, limit: int, *, path: str, report: ThemeReport,
               default: str = "") -> str:
    if value is None:
        return default
    if not isinstance(value, str):
        report.warn(path, "not a string", value, default)
        return default
    kept: list[str] = []
    for char in value:
        category = unicodedata.category(char)
        if category in ("Cf", "Cs", "Co", "Cn"):
            continue                    # bidi/format, surrogates, private use
        if category == "Cc" and char not in "\t\n":
            continue                    # NUL, ESC, DEL, ...
        kept.append(char)
    text = "".join(kept).strip()
    if len(text) > limit:
        report.warn(path, f"string longer than {limit}", len(text), limit)
        text = text[:limit]
    return text


def _has_bad_css(text: str) -> bool:
    low = text.lower()
    return any(token in low for token in _BAD_CSS)


def sanitize_color(value: Any) -> Optional[str]:
    if not isinstance(value, str):
        return None
    text = value.strip()
    low = text.lower()
    if low in NAMED_COLORS:
        return low if low in ("transparent", "currentcolor", "inherit") else text
    if _HEX_RE.match(text):
        return text
    if _FUNC_COLOR_RE.match(text) and not _has_bad_css(text):
        return text
    return None


def sanitize_font_family(value: Any) -> Optional[str]:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text or _has_bad_css(text) or not _FAMILY_RE.match(text):
        return None
    return text


def sanitize_outline(value: Any) -> Optional[Any]:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if text.lower() in ("none", "off"):
        return "none"
    m = re.match(r"^(\d+)px\s+(#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?)$", text)
    if not m:
        return None
    width = max(1, min(12, int(m.group(1))))
    raw_color = m.group(2)
    digits = raw_color[1:]
    if len(digits) == 3:
        digits = "".join(ch + ch for ch in digits)
    return f"{width}px {('#' + digits).lower()}"


def _split_css_tokens(text: str) -> list[str]:
    """Split on whitespace that is outside parentheses.

    `rgba(0, 0, 0, 0.6)` is one token; naive `str.split()` would shred it.
    """
    tokens: list[str] = []
    current: list[str] = []
    depth = 0
    for char in text:
        if char == "(":
            depth += 1
            current.append(char)
        elif char == ")":
            depth = max(0, depth - 1)
            current.append(char)
        elif char.isspace() and depth == 0:
            if current:
                tokens.append("".join(current))
                current = []
        else:
            current.append(char)
    if current:
        tokens.append("".join(current))
    return tokens


def sanitize_shadow(value: Any) -> Optional[str]:
    """Validate a CSS box/text shadow (1-12 comma-separated shadows).

    Each shadow is 2-4 lengths (x, y, optional blur/spread), at most one
    `inset`, and one color. Rejecting a color-only or length-less part keeps
    values that browsers silently ignore out of the resolved theme. The upper
    bound is 12 because a v1 hard ring is eight offset copies plus the soft
    drop shadow it shipped with; such a mixed value must survive verbatim.
    """
    if not isinstance(value, str):
        return None
    text = value.strip()
    if text.lower() in ("none", "off"):
        return "none"
    if _has_bad_css(text):
        return None
    parts = [p.strip() for p in re.split(r",(?![^()]*\))", text) if p.strip()]
    if not 1 <= len(parts) <= 12:
        return None
    length_re = re.compile(r"^-?\d+(?:\.\d+)?(?:px)?$", re.I)
    for part in parts:
        tokens = _split_css_tokens(part)
        if not 2 <= len(tokens) <= 6:
            return None
        lengths = insets = colors = 0
        for token in tokens:
            if token.lower() == "inset":
                insets += 1
            elif length_re.match(token):
                lengths += 1
            elif sanitize_color(token) is not None:
                colors += 1
            else:
                return None
        if not 2 <= lengths <= 4 or insets > 1 or colors != 1:
            return None
    return text


def sanitize_backdrop_filter(value: Any) -> Optional[str]:
    """Validate a `backdrop-filter` list: allowlisted functions only.

    `%` is normalized for the multiplier functions (`brightness`, `contrast`,
    `saturate`, `grayscale`, `sepia`, `opacity`), where `100%` == `1`, so both
    `saturate(1.15)` and `saturate(115%)` are accepted and range-checked the
    same way. `blur` takes px, `hue-rotate` takes deg.
    """
    if not isinstance(value, str):
        return None
    text = value.strip()
    if text.lower() in ("none", "off"):
        return "none"
    if _has_bad_css(text):
        return None
    if not re.fullmatch(r"(?:\s*[a-z-]+\([^()]*\))+\s*", text, re.I):
        return None
    for match in re.finditer(r"([a-z-]+)\(([^)]*)\)", text, re.I):
        fn = match.group(1).lower()
        if fn not in FILTER_FUNCS:
            return None
        args = match.group(2).strip()
        number = args
        unit = ""
        for suffix in ("deg", "px", "%"):
            if number.lower().endswith(suffix):
                number, unit = number[:-len(suffix)].strip(), suffix
                break
        if not _NUM_RE.match(number):
            return None
        allowed_units = {
            "blur": ("", "px"),
            "hue-rotate": ("", "deg"),
        }.get(fn, ("", "%"))
        if unit.lower() not in allowed_units:
            return None
        # A unitless multiplier is already a factor; a percentage is /100.
        numeric = float(number) / (100.0 if unit == "%" else 1.0)
        lo, hi = FILTER_FUNCS[fn]
        if not lo <= numeric <= hi:
            return None
    return text


def sanitize_border_string(value: Any) -> Optional[str]:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if text.lower() in ("none", "off"):
        return "none"
    if _has_bad_css(text):
        return None
    # width style color, any order; color optional
    tokens = _split_css_tokens(text)
    if not 2 <= len(tokens) <= 4:
        return None
    width = None
    style = None
    color = None
    for token in tokens:
        low = token.lower()
        if low in BORDER_STYLES:
            style = low
        elif width is None and re.match(r"^\d+(?:\.\d+)?(px)?$", low):
            width = low
        else:
            parsed = sanitize_color(token)
            if parsed is None:
                return None
            color = parsed
    if width is None or style is None:
        return None
    return text


def sanitize_gradient(value: str) -> Optional[str]:
    match = _GRADIENT_RE.match(value.strip())
    if not match:
        return None
    body = match.group(2)
    if _has_bad_css(body):
        return None
    if not re.fullmatch(r"[\sa-z0-9().,#%+-]+", body, re.I):
        return None
    return value.strip()


def _coerce_color(value: Any, default: Any, *, path: str,
                  report: ThemeReport) -> Any:
    if value is None:
        return default
    if isinstance(value, str) and value.strip().lower() == "inherit":
        return "inherit"
    color = sanitize_color(value)
    if color is None:
        report.warn(path, "invalid color", value, default)
        return default
    return color


def _coerce_paint(value: Any, default: Any, *, path: str,
                  report: ThemeReport) -> Any:
    if value is None:
        return default
    if isinstance(value, str):
        text = value.strip()
        low = text.lower()
        if low in ("transparent", "none"):
            return low
        color = sanitize_color(text)
        if color:
            return color
        gradient = sanitize_gradient(text)
        if gradient:
            return gradient
    report.warn(path, "invalid paint", value, default)
    return default


def _coerce_family(value: Any, default: Any, *, path: str,
                   report: ThemeReport) -> Any:
    if value is None:
        return default
    if isinstance(value, str) and value.strip().lower() == "inherit":
        return "inherit"
    family = sanitize_font_family(value)
    if family is None:
        report.warn(path, "invalid font family", value, default)
        return default
    return family


def _coerce_shared_ref(value: Any, default: Any, *, path: str,
                       report: ThemeReport) -> Any:
    """Return a validated `{"shared": name}` reference or `default`.

    Anything that is not a shared reference returns `default`, so the caller
    falls through to its own string/dict handling. Returning the value
    unchanged here would let a plain CSS string skip validation entirely.
    """
    if isinstance(value, dict) and set(value) == {"shared"}:
        name = value.get("shared")
        if isinstance(name, str) and _ANIM_NAME_RE.match(name):
            return {"shared": name}
        report.warn(path, "invalid shared reference", name, default)
        return default
    return default


def _coerce_border(value: Any, default: Any, *, path: str,
                   report: ThemeReport) -> Any:
    ref = _coerce_shared_ref(value, None, path=path, report=report)
    if ref is not None:
        return ref
    if isinstance(value, str):
        parsed = sanitize_border_string(value)
        if parsed is not None:
            return parsed
        report.warn(path, "invalid border", value, default)
        return default
    if isinstance(value, dict):
        out: dict = {}
        if "width" in value:
            out["width"] = coerce_number(value["width"], 0, 0, 40, path=f"{path}.width",
                                         report=report, label="width")
        out["style"] = coerce_enum(value.get("style", "solid"), BORDER_STYLES,
                                   "solid", path=f"{path}.style", report=report)
        if "color" in value:
            out["color"] = _coerce_color(value["color"], "currentColor",
                                         path=f"{path}.color", report=report)
        if "radius" in value:
            out["radius"] = coerce_length(value["radius"], 0, path=f"{path}.radius",
                                          report=report, minimum=0, maximum=400)
        sides = value.get("sides")
        if isinstance(sides, dict):
            clean_sides = {}
            for side in ("top", "right", "bottom", "left"):
                raw_side = sides.get(side)
                if not isinstance(raw_side, dict):
                    continue
                side_out = {}
                if "width" in raw_side:
                    side_out["width"] = coerce_number(
                        raw_side["width"], 0, 0, 40, path=f"{path}.sides.{side}.width",
                        report=report, label="width")
                if "style" in raw_side:
                    side_out["style"] = coerce_enum(
                        raw_side["style"], BORDER_STYLES, "solid",
                        path=f"{path}.sides.{side}.style", report=report)
                if "color" in raw_side:
                    side_out["color"] = _coerce_color(
                        raw_side["color"], "currentColor",
                        path=f"{path}.sides.{side}.color", report=report)
                if "radius" in raw_side:
                    side_out["radius"] = coerce_length(
                        raw_side["radius"], 0, path=f"{path}.sides.{side}.radius",
                        report=report, minimum=0, maximum=400)
                clean_sides[side] = side_out
            if clean_sides:
                out["sides"] = clean_sides
        return out
    report.warn(path, "invalid border", value, default)
    return default


def _coerce_shadow(value: Any, default: Any, *, path: str,
                   report: ThemeReport) -> Any:
    ref = _coerce_shared_ref(value, None, path=path, report=report)
    if ref is not None:
        return ref
    if isinstance(value, str):
        parsed = sanitize_shadow(value)
        if parsed is not None:
            return parsed
        report.warn(path, "invalid shadow", value, default)
        return default
    if isinstance(value, dict):
        out = {
            "x": coerce_number(value.get("x", 0), 0, -500, 500,
                               path=f"{path}.x", report=report),
            "y": coerce_number(value.get("y", 0), 0, -500, 500,
                               path=f"{path}.y", report=report),
            "blur": coerce_number(value.get("blur", 0), 0, 0, 500,
                                  path=f"{path}.blur", report=report),
            "spread": coerce_number(value.get("spread", 0), 0, -500, 500,
                                    path=f"{path}.spread", report=report),
            "color": _coerce_color(value.get("color", "rgba(0,0,0,0.5)"),
                                   "rgba(0,0,0,0.5)", path=f"{path}.color",
                                   report=report),
            "inset": coerce_bool(value.get("inset", False), False,
                                 path=f"{path}.inset", report=report),
        }
        return out
    report.warn(path, "invalid shadow", value, default)
    return default


def _coerce_filter(value: Any, default: Any, *, path: str,
                   report: ThemeReport) -> Any:
    if value is None:
        return default
    parsed = sanitize_backdrop_filter(value)
    if parsed is None:
        report.warn(path, "invalid filter", value, default)
        return default
    return parsed


# ─── Block defaults ──────────────────────────────────────────────────────────


def _shared_block_defaults() -> dict:
    return {
        "visible": True,
        "color": "#f8fafc",
        "font_family": "'Nunito', sans-serif",
        "size": 40,
        "min_size": 4,
        "weight": 700,
        "line_height": 1.2,
        "letter_spacing": "-0.01em",
        "word_spacing": 0,
        "text_shadow": "none",
        "text_outline": "none",
        "text_transform": "original",
        "text_align": "center",
        "font_style": "normal",
        "text_decoration": "none",
        "opacity": 1.0,
        "max_lines": None,
        "direction": "ltr",
        "margin_top": 0,
        "margin_right": 0,
        "margin_bottom": 0,
        "margin_left": 0,
        "padding": 0,
        "padding_top": 0,
        "padding_right": 0,
        "padding_bottom": 0,
        "padding_left": 0,
    }


def _text_defaults() -> dict:
    out = _shared_block_defaults()
    out.update({
        "size": 40,
        "letter_spacing": "-0.01em",
        "margin_bottom": 0,
        "text_shadow": "0 4px 12px rgba(0,0,0,0.4)",
        "autosize": True,
    })
    return out


def _reference_defaults() -> dict:
    out = _shared_block_defaults()
    out.update({
        "position": "below_verse",
        "color": "#94a3b8",
        "font_family": "'DM Sans', sans-serif",
        "size": 24,
        "weight": 500,
        "letter_spacing": "0.1em",
        "text_transform": "uppercase",
    })
    return out


def _translation_defaults() -> dict:
    out = _shared_block_defaults()
    out.update({
        "position": "right_of_reference",
        "color": "#64748b",
        "margin_left": 8,
    })
    return out


def _verse_num_defaults() -> dict:
    out = _shared_block_defaults()
    out.update({
        "mode": "inline",
        "position": "above_verse",
        "vertical_align": "top",
        "margin_right": "0.15em",
        "size": "0.6em",
        "weight": 700,
        "opacity": 0.7,
        "line_height": 1,
        "color": "inherit",
        "font_family": "inherit",
    })
    return out


def _body_defaults() -> dict:
    return {
        "visible": True,
        "valign": "center",
        "gap": 0,
    }


def block_defaults(block_id: str) -> dict:
    if block_id == "text":
        return _text_defaults()
    if block_id in ("reference", "title"):
        return _reference_defaults()
    if block_id == "translation":
        return _translation_defaults()
    if block_id == "verse_num":
        return _verse_num_defaults()
    return _body_defaults()


# ─── Animations ──────────────────────────────────────────────────────────────


_SLOT_DURATION = SLOT_PARAMS["duration_ms"]
_SLOT_EASING = SLOT_PARAMS["easing"]

BUILTIN_ANIMATIONS = default_definitions()


def _coerce_easing(value: Any, default: str, *, path: str,
                   report: ThemeReport) -> str:
    if isinstance(value, str):
        text = value.strip()
        if text in EASINGS:
            return text
        if _CUBIC_RE.match(text):
            return text
    report.warn(path, "invalid easing", value, default)
    return default


def _validate_keyframes(raw: Any, *, path: str,
                        report: ThemeReport) -> Optional[list]:
    if not isinstance(raw, list) or not 2 <= len(raw) <= 8:
        report.warn(path, "keyframes must be an array of 2-8 frames", type(raw).__name__)
        return None
    frames = []
    last_at = -1.0
    for index, frame in enumerate(raw):
        fpath = f"{path}[{index}]"
        if not isinstance(frame, dict):
            report.warn(fpath, "keyframe is not an object", type(frame).__name__)
            return None
        at = parse_number(frame.get("at"))
        if at is None or not 0 <= at <= 100 or at <= last_at:
            report.warn(fpath, "keyframe `at` must increase within 0..100",
                        frame.get("at"))
            return None
        last_at = at
        out: dict = {"at": _fmt_number(at)}
        if "opacity" in frame:
            if frame["opacity"] == "base":
                out["opacity"] = "base"
            else:
                out["opacity"] = coerce_number(frame["opacity"], 1.0, 0, 1,
                                               path=f"{fpath}.opacity",
                                               report=report, label="opacity")
        for key in ("translate_x", "translate_y"):
            if key in frame:
                parsed = parse_length(frame[key], percent=True)
                if parsed is None:
                    report.warn(f"{fpath}.{key}", "invalid translate", frame[key], 0)
                    parsed = 0
                if not isinstance(parsed, str):
                    parsed = min(2000, max(-2000, float(parsed)))
                    parsed = _fmt_number(parsed)
                out[key] = parsed
        if "scale" in frame:
            out["scale"] = coerce_number(frame["scale"], 1, 0.01, 4,
                                         path=f"{fpath}.scale", report=report,
                                         label="scale")
        if "rotate" in frame:
            out["rotate"] = coerce_number(frame["rotate"], 0, -1080, 1080,
                                          path=f"{fpath}.rotate", report=report,
                                          label="rotate")
        if "blur" in frame:
            if frame["blur"] == "base":
                out["blur"] = "base"
            else:
                out["blur"] = coerce_length(frame["blur"], 0, path=f"{fpath}.blur",
                                            report=report, minimum=0, maximum=60)
        frames.append(out)
    if frames[0]["at"] != 0 or frames[-1]["at"] != 100:
        report.warn(path, "keyframes must start at 0 and end at 100",
                    (frames[0]["at"], frames[-1]["at"]))
        return None
    return frames


def _nested_get(raw: dict, key: str) -> Any:
    node: Any = raw
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def _nested_set(target: dict, key: str, value: Any) -> None:
    parts = key.split(".")
    node = target
    for part in parts[:-1]:
        child = node.get(part)
        if not isinstance(child, dict):
            child = {}
            node[part] = child
        node = child
    node[parts[-1]] = value


def _validate_param(raw_value: Any, param, path: str,
                    report: ThemeReport) -> Any:
    """One custom parameter, by its declared type and bounds."""
    if param.type == "enum":
        return coerce_enum(raw_value, param.option_values, param.default,
                           path=path, report=report)
    if param.type in ("number", "angle", "length"):
        integer = bool(param.step and float(param.step).is_integer())
        return coerce_number(raw_value, param.default, param.minimum,
                             param.maximum, path=path, report=report,
                             integer=integer, label=param.key)
    if param.type == "bool":
        return coerce_bool(raw_value, bool(param.default), path=path,
                           report=report)
    if param.type == "color":
        if raw_value == "currentColor":
            return "currentColor"
        color = sanitize_color(raw_value)
        if color is None:
            report.warn(path, "invalid color", raw_value,
                        param.default or "currentColor")
            return param.default or "currentColor"
        return color
    if param.type == "easing":
        return _coerce_easing(raw_value, param.default or "ease-out",
                              path=path, report=report)
    return clean_text(raw_value, param.max_length or 200, path=path,
                      report=report, default=param.default or "")


def _validate_cursor(raw_cursor: Any, spec, path: str,
                     report: ThemeReport) -> Any:
    defaults = {param.key.split(".", 1)[1]: param.default
                for param in spec.params
                if param.key.startswith("cursor.")
                and param.key != "cursor.enabled"}
    if raw_cursor == "none":
        return "none"
    if raw_cursor in ("default", None):
        return dict(defaults)
    if not isinstance(raw_cursor, dict):
        report.warn(f"{path}.cursor", "invalid cursor", raw_cursor, "default")
        return dict(defaults)
    out = {}
    for key, default in defaults.items():
        param = spec.param(f"cursor.{key}")
        value = raw_cursor.get(key, default)
        if param.type == "number":
            out[key] = coerce_number(
                value, default, param.minimum, param.maximum,
                path=f"{path}.cursor.{key}", report=report, integer=True,
                label=key)
        elif param.type == "color":
            if value == "currentColor":
                out[key] = "currentColor"
            else:
                color = sanitize_color(value)
                if color is None:
                    report.warn(f"{path}.cursor.{key}", "invalid color",
                                value, "currentColor")
                    color = "currentColor"
                out[key] = color
        else:
            out[key] = (clean_text(value, param.max_length or 2,
                                   path=f"{path}.cursor.{key}",
                                   report=report, default=default)
                        or default)
    return out


def validate_animation_definition(raw: Any, name: str, *, path: str,
                                  report: ThemeReport) -> Optional[dict]:
    """Validate one animation definition; None if it must be dropped.

    The motion is data: a slot either names a definition this build has, or
    carries one inline (``definition``) so a theme with a user animation still
    opens on a computer without the file.
    """
    if not isinstance(raw, dict):
        report.warn(path, "animation definition is not an object",
                    type(raw).__name__)
        return None
    from core.animation_registry import definition_for, spec_from_definition

    typ = raw.get("type")
    portable = raw.get("definition") if isinstance(raw.get("definition"),
                                                   dict) else None
    spec = ANIMATION_SPECS.get(typ)
    definition = None
    if spec is None and portable is not None:
        from core.animation_definitions import parse_definition
        parsed, issues = parse_definition(portable, "stored animation")
        if parsed is None:
            reason = str(issues[0]) if issues else "invalid definition"
            report.warn(f"{path}.definition", "invalid stored animation",
                        reason)
            return None
        definition = parsed
        spec = spec_from_definition(parsed)
    elif spec is None:
        report.warn(f"{path}.type", "unknown animation type", typ)
        return None
    else:
        definition = definition_for(str(typ))

    out: dict = {"type": typ}
    out["label"] = clean_text(raw.get("label"), 80, path=f"{path}.label",
                              report=report, default=name)
    duration_spec = spec.param("duration_ms")
    duration = raw.get("duration_ms")
    if duration is None:
        report.warn(f"{path}.duration_ms", "duration is required", None,
                    duration_spec.default)
        out["duration_ms"] = duration_spec.default
    else:
        out["duration_ms"] = coerce_number(
            duration, duration_spec.default, duration_spec.minimum,
            duration_spec.maximum, path=f"{path}.duration_ms",
            report=report, integer=True, label="duration_ms")
    easing_spec = spec.param("easing")
    out["easing"] = _coerce_easing(
        raw.get("easing", easing_spec.default), easing_spec.default,
        path=f"{path}.easing", report=report)

    keyframe_param = next(
        (param for param in spec.params if param.type == "keyframes"), None)
    if keyframe_param is not None:
        frames = _validate_keyframes(raw.get("keyframes"),
                                     path=f"{path}.keyframes",
                                     report=report)
        if frames is None:
            return None
        out["keyframes"] = frames
    elif "keyframes" in raw:
        # The definition owns the frames; an old stored copy is not used.
        report.note(f"{path}.keyframes",
                    "the definition decides the frames; stored keyframes "
                    "ignored")

    for param in spec.params:
        if param.key in ("duration_ms", "easing", "keyframes"):
            continue
        if param.key.startswith("cursor."):
            continue
        value = _nested_get(raw, param.key)
        if value is None:
            value = param.default
        _nested_set(out, param.key,
                    _validate_param(value, param, f"{path}.{param.key}",
                                    report))

    if spec.cursor:
        out["cursor"] = _validate_cursor(
            raw.get("cursor", "default"), spec, path, report)

    if spec.timing:
        modes = tuple(entry["id"] for entry in spec.timing)
        out["timing_mode"] = coerce_enum(
            raw.get("timing_mode", modes[0]), modes, modes[0],
            path=f"{path}.timing_mode", report=report)
        speed_entry = next(
            (entry for entry in spec.timing if entry.get("param")), None)
        if speed_entry is not None:
            low = speed_entry.get("min", 1)
            high = speed_entry.get("max", 200)
            step = speed_entry.get("step", 1)
            default = speed_entry.get("default", low)
            # The slot key is the definition's own timing param name
            # (AN12); a legacy "speed" key still reads on load.
            param_key = str(speed_entry.get("param") or "speed")
            raw_speed = raw.get(param_key, raw.get("speed", default))
            out[param_key] = coerce_number(
                raw_speed, default, low, high,
                path=f"{path}.{param_key}", report=report,
                integer=float(step).is_integer(), label="speed")

    if definition is not None and portable is None \
            and definition.source != "built-in":
        # A user animation travels with the theme: the file may not exist on
        # the next computer.
        out["definition"] = definition.stored_data()
    elif portable is not None:
        out["definition"] = copy.deepcopy(portable)
    return out


def _validate_animation_library(raw: Any, *, path: str,
                                report: ThemeReport) -> dict:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        report.warn(path, "animations must be an object", type(raw).__name__)
        return {}
    out = {}
    for name, definition in raw.items():
        if not isinstance(name, str) or not _ANIM_NAME_RE.match(name):
            report.warn(f"{path}.{name}", "invalid animation name", name)
            continue
        validated = validate_animation_definition(
            definition, name, path=f"{path}.{name}", report=report)
        if validated is not None:
            out[name] = validated
    return out


def _normalize_slot(raw: Any, *, path: str, phase: str,
                    report: ThemeReport) -> Optional[dict]:
    """One phase value -> None, {"use": name, ...}, or an inline definition.

    Absent, blank, null and unknown slots mean no animation. A warning may be
    reported, but the normalizer never invents a fade to fill the slot.
    """
    if raw is None:
        return None
    if isinstance(raw, str):
        text = raw.strip()
        if not text or text.lower() == "none":
            return None
        if _ANIM_NAME_RE.match(text):
            return {"use": text}
        report.warn(path, "invalid animation name", raw)
        return None
    if not isinstance(raw, dict):
        report.warn(path, "invalid animation slot", type(raw).__name__)
        return None
    if not raw:
        return None
    if "use" in raw:
        name = raw.get("use")
        if not isinstance(name, str) or not _ANIM_NAME_RE.match(name.strip()):
            report.warn(f"{path}.use", "invalid animation name", name)
            return None
        out = {"use": name.strip()}
        if "duration_ms" in raw:
            out["duration_ms"] = coerce_number(
                raw["duration_ms"], _SLOT_DURATION.default,
                _SLOT_DURATION.minimum, _SLOT_DURATION.maximum,
                path=f"{path}.duration_ms", report=report, integer=True,
                label="duration_ms")
        if "easing" in raw:
            out["easing"] = _coerce_easing(
                raw["easing"], _SLOT_EASING.default,
                path=f"{path}.easing", report=report)
        extra = set(raw) - {"use", "duration_ms", "easing"}
        if extra:
            report.note(path, "ignoring unknown slot keys", sorted(extra))
        return out
    # Inline definition. An unknown type drops the slot instead of replacing
    # it with a fade.
    return validate_animation_definition(raw, "inline", path=path,
                                         report=report)


def _normalize_unit_look(raw: Any, *, path: str,
                          report: ThemeReport) -> dict:
    """Per-unit look overrides for a line/word split (§4.9.7)."""
    if not isinstance(raw, dict):
        report.warn(path, "look part must be an object", type(raw).__name__)
        return {}
    out: dict = {}
    if "color" in raw:
        out["color"] = _coerce_color(raw["color"], "#ffffff",
                                     path=f"{path}.color", report=report)
    if "weight" in raw:
        out["weight"] = coerce_number(raw["weight"], 400, 100, 900,
                                      path=f"{path}.weight", report=report,
                                      integer=True, label="weight")
    if "font_style" in raw:
        out["font_style"] = coerce_enum(raw["font_style"],
                                        FONT_STYLES, "normal",
                                        path=f"{path}.font_style",
                                        report=report)
    if "underline" in raw:
        out["underline"] = coerce_bool(raw["underline"], False,
                                       path=f"{path}.underline", report=report)
    if "text_decoration" in raw:
        out["text_decoration"] = coerce_enum(
            raw["text_decoration"], TEXT_DECORATIONS,
            "none", path=f"{path}.text_decoration", report=report)
    if "opacity" in raw:
        out["opacity"] = coerce_number(raw["opacity"], 1, 0, 1,
                                       path=f"{path}.opacity", report=report,
                                       label="opacity")
    if "letter_spacing" in raw:
        out["letter_spacing"] = coerce_length(
            raw["letter_spacing"], 0, path=f"{path}.letter_spacing",
            report=report, minimum=-20, maximum=40, em=True,
            label="letter_spacing")
    extra = set(raw) - {"color", "weight", "font_style", "text_decoration",
                        "opacity", "letter_spacing"}
    if extra:
        report.note(path, "ignoring unknown look keys", sorted(extra))
    return out


def split_defaults() -> dict[str, Any]:
    """Schema defaults for a newly created split assignment."""
    return {"by": "line", "stagger_ms": 70}


def _normalize_split(raw: Any, *, path: str, report: ThemeReport,
                     element: Optional[str] = None) -> Optional[dict]:
    """`animation.split`: render-time line/word units with staggered phases."""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        report.warn(path, "split must be an object", type(raw).__name__)
        return None
    defaults = split_defaults()
    out: dict = {}
    out["by"] = coerce_enum(raw.get("by", defaults["by"]), ("line", "word"),
                            defaults["by"], path=f"{path}.by", report=report)
    out["stagger_ms"] = coerce_number(
        raw.get("stagger_ms", defaults["stagger_ms"]),
        defaults["stagger_ms"], 0, 2000,
        path=f"{path}.stagger_ms", report=report, integer=True,
        label="stagger_ms")
    for part in ("first", "rest"):
        if part in raw and raw[part] is not None:
            sub = normalize_animation_assignment(
                raw[part], path=f"{path}.{part}", report=report,
                allow_split=False, element=element)
            if sub:
                out[part] = sub
    look = raw.get("look")
    if look is not None:
        if not isinstance(look, dict):
            report.warn(f"{path}.look", "look must be an object",
                        type(look).__name__)
        else:
            looks: dict = {}
            for part in ("first", "rest"):
                if part in look:
                    value = _normalize_unit_look(
                        look[part], path=f"{path}.look.{part}", report=report)
                    if value:
                        looks[part] = value
            extra = set(look) - {"first", "rest"}
            if extra:
                report.note(f"{path}.look", "ignoring unknown look keys",
                            sorted(extra))
            if looks:
                out["look"] = looks
    extra = set(raw) - {"by", "stagger_ms", "first", "rest", "look"}
    if extra:
        report.note(path, "ignoring unknown split keys", sorted(extra))
    return out


PROPERTY_TRACK_PHASES = (
    "entry", "sustain", "transition_in", "transition_out", "out",
)
_BORDER_DRAW_RE = re.compile(
    r"^(?:clockwise|counterclockwise|counter-clockwise"
    r"|start:(?:top|right|bottom|left)"
    r"(?:\s+(?:clockwise|counterclockwise|counter-clockwise))?)$")


def _border_track_slot(raw_track: Any, *, path: str,
                       report: ThemeReport):
    """One stored border.draw track -> (phase, slot) or None (AN9).

    The track's phase, duration, easing, direction and from/to carry
    over verbatim; only the legacy speed/delay keys die here (the
    renderer already ignored both). Definition choice follows the
    dashoffset evidence: from < to arrives (IN), from > to leaves
    (OUT), equal values keep their exact static state on whichever
    side of the midpoint they sit.
    """
    if not isinstance(raw_track, dict):
        report.warn(path, "property track must be an object",
                    type(raw_track).__name__)
        return None
    phase = raw_track.get("phase")
    if phase not in PROPERTY_TRACK_PHASES:
        report.warn(f"{path}.phase", "property track needs a valid phase",
                    phase, "entry")
        return None
    duration = coerce_number(
        raw_track.get("duration_ms", _SLOT_DURATION.default),
        _SLOT_DURATION.default, _SLOT_DURATION.minimum,
        _SLOT_DURATION.maximum,
        path=f"{path}.duration_ms", report=report, integer=True,
        label="duration_ms")
    easing = coerce_enum(
        raw_track.get("easing"), EASINGS, "ease-out",
        path=f"{path}.easing", report=report)
    direction = str(raw_track.get("direction", "clockwise")).strip().lower()
    direction = direction.replace("counter-clockwise", "counterclockwise")
    if not _BORDER_DRAW_RE.match(direction):
        report.warn(f"{path}.direction", "invalid border draw direction",
                    raw_track.get("direction"), "clockwise")
        direction = "clockwise"
    from_v = coerce_number(
        raw_track.get("from", 0), 0, 0, 1,
        path=f"{path}.from", report=report, label="from")
    to_v = coerce_number(
        raw_track.get("to", 1), 1, 0, 1,
        path=f"{path}.to", report=report, label="to")
    if from_v < to_v:
        definition_id = "border_draw_in"
    elif from_v > to_v:
        definition_id = "border_draw_out"
    else:
        definition_id = "border_draw_in" if to_v >= 0.5 else "border_draw_out"
    slot = {"type": definition_id, "duration_ms": duration,
            "easing": easing, "direction": direction,
            "from": from_v, "to": to_v}
    return phase, slot


def _apply_border_slot(out: dict, phase: str, slot: dict, *, path: str,
                       report: ThemeReport, normalize: bool = True) -> bool:
    """Place a converted border slot unless the phase already has one."""
    def occupied(value: Any) -> bool:
        return value not in (None, "", "none", {})

    if phase in ("transition_in", "transition_out"):
        key = "in" if phase == "transition_in" else "out"
        trans = out.get("transition")
        trans = trans if isinstance(trans, dict) else {}
        if occupied(trans.get(key)):
            report.note(f"{path}.properties.border.draw",
                        "border draw track dropped: the phase already "
                        "has an animation")
            return False
        if normalize:
            slot = _normalize_slot(
                slot, path=f"{path}.transition.{key}", phase=key,
                report=report)
            if slot is None:
                return False
        trans[key] = slot
        out["transition"] = trans
        return True
    if occupied(out.get(phase)):
        report.note(f"{path}.properties.border.draw",
                    "border draw track dropped: the phase already "
                    "has an animation")
        return False
    if normalize:
        slot = _normalize_slot(
            slot, path=f"{path}.{phase}", phase=phase, report=report)
        if slot is None:
            return False
    out[phase] = slot
    return True

def normalize_animation_assignment(raw: Any, *, path: str,
                                   report: ThemeReport,
                                   allow_split: bool = True,
                                   element: Optional[str] = None) -> dict:
    """One ``animation`` assignment, filtered to what an element can run.

    ``element`` is an id from :mod:`core.animation_elements`. Slot values
    whose animation the element does not support are treated as none (a note
    is reported), ``split`` is kept only for a splittable element, and a
    stored ``border.draw`` property track converts into its phase slot
    (AN9) instead of living in ``properties``. Without ``element`` the old
    grammar is unchanged (v1 migration and nested data).
    """
    if raw is None:
        return {}
    if isinstance(raw, str) and raw.strip().lower() == "none":
        return {}
    if not isinstance(raw, dict):
        report.warn(path, "animation assignment must be an object",
                    type(raw).__name__)
        return {}
    out: dict = {}
    if "split" in raw:
        if allow_split and (element is None
                            or animation_elements.supports_split(element)):
            split = _normalize_split(raw["split"], path=f"{path}.split",
                                     report=report, element=element)
            if split:
                out["split"] = split
        else:
            report.note(f"{path}.split", "split is not allowed here")
    if "entry" in raw:
        slot = _normalize_slot(raw["entry"], path=f"{path}.entry", phase="entry",
                               report=report)
        if slot is not None:
            out["entry"] = slot
    if "sustain" in raw:
        slot = _normalize_slot(raw["sustain"], path=f"{path}.sustain",
                               phase="sustain", report=report)
        if slot is not None:
            out["sustain"] = slot
    if "out" in raw:
        slot = _normalize_slot(raw["out"], path=f"{path}.out", phase="out",
                               report=report)
        if slot is not None:
            out["out"] = slot
    if "transition" in raw:
        value = raw["transition"]
        if isinstance(value, dict) and ("out" in value or "in" in value):
            trans: dict = {k: copy.deepcopy(v) for k, v in value.items()
                           if k not in ("out", "in")}
            if "out" in value:
                slot = _normalize_slot(value["out"], path=f"{path}.transition.out",
                                       phase="out", report=report)
                if slot is not None:
                    trans["out"] = slot
            if "in" in value:
                slot = _normalize_slot(value["in"], path=f"{path}.transition.in",
                                       phase="in", report=report)
                if slot is not None:
                    trans["in"] = slot
            if trans:
                out["transition"] = trans
        else:
            slot = _normalize_slot(value, path=f"{path}.transition", phase="in",
                                   report=report)
            if slot is not None:
                out["transition"] = {"in": slot}
    # AN9: a stored border.draw track converts into its phase slot
    # (see _border_track_slot); the properties field itself is gone.
    # Border assignments convert, Text assignments drop the track with
    # the same note the element filter used to give.
    if "properties" in raw:
        properties = raw["properties"]
        if not isinstance(properties, dict):
            report.warn(f"{path}.properties", "properties must be an object",
                        type(properties).__name__)
        else:
            if "border.draw" in properties:
                if element is not None and element != animation_elements.BORDER:
                    report.note(
                        f"{path}.properties.border.draw",
                        f"the {element} element has no border draw animation")
                else:
                    converted = _border_track_slot(
                        properties["border.draw"],
                        path=f"{path}.properties.border.draw",
                        report=report)
                    if converted is not None:
                        phase, slot = converted
                        _apply_border_slot(out, phase, slot, path=path,
                                           report=report)
            for track_id in sorted(properties):
                if track_id != "border.draw":
                    report.note(f"{path}.properties.{track_id}",
                                "property tracks are gone; track dropped")
    extra = set(raw) - {"entry", "sustain", "out", "transition",
                        "properties", "split"}
    for key in sorted(extra):
        out[key] = copy.deepcopy(raw[key])
    if extra:
        report.note(path, "preserving unknown animation keys", sorted(extra))
    if element is not None:
        for key in ("entry", "sustain", "out"):
            if key in out and not _slot_supported(
                    out[key], element, report, f"{path}.{key}"):
                out.pop(key)
        transition = out.get("transition")
        if isinstance(transition, dict):
            for key in ("in", "out"):
                if key in transition and not _slot_supported(
                        transition[key], element, report,
                        f"{path}.transition.{key}"):
                    transition.pop(key)
            if not transition:
                out.pop("transition")
    return out


def _slot_supported(slot: Any, element: str, report: ThemeReport,
                    path: str) -> bool:
    """Whether a normalized slot's known type can run on ``element``.

    A ``use`` reference is checked later, once the library is known
    (:func:`_resolve_animation_refs`); here it passes.
    """
    typ = slot.get("type") if isinstance(slot, dict) else None
    if not typ:
        return True
    if animation_elements.supports(str(typ), element):
        return True
    stored = slot.get("definition") if isinstance(slot, dict) else None
    if isinstance(stored, dict) and element in (stored.get("elements") or []):
        return True
    report.note(path, f"the {element} element cannot run {typ!r}; ignored")
    return False


# ─── Canvas, containers, blocks ─────────────────────────────────────────────


def _validate_canvas(raw: Any, *, report: ThemeReport) -> dict:
    path = "canvas"
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        report.warn(path, "canvas must be an object", type(raw).__name__)
        raw = {}
    return {
        "width": coerce_number(raw.get("width", 1920), 1920, 320, 7680,
                               path=f"{path}.width", report=report,
                               integer=True, label="width"),
        "height": coerce_number(raw.get("height", 1080), 1080, 240, 4320,
                                path=f"{path}.height", report=report,
                                integer=True, label="height"),
        "background": _coerce_paint(raw.get("background", "transparent"),
                                    "transparent", path=f"{path}.background",
                                    report=report),
    }


def _validate_canvas_position(raw: Any, *, path: str,
                              report: ThemeReport) -> dict:
    """The ``canvas`` mode payload: a pin point plus where the pin goes."""
    if not isinstance(raw, dict):
        report.warn(path, "canvas position must be an object",
                    type(raw).__name__)
        raw = {}
    aligned = raw.get("aligned")
    if aligned is not None and aligned not in POSITION_POINTS:
        report.warn(f"{path}.aligned", "unknown align point", aligned,
                    "ignored")
        aligned = None
    out: dict = {
        "aligned": aligned,
        "anchor": coerce_enum(raw.get("anchor", "top_left"), POSITION_POINTS,
                              "top_left", path=f"{path}.anchor",
                              report=report),
    }
    for axis in ("x", "y"):
        out[axis] = coerce_number(
            raw.get(axis, 0), 0, POSITION_LIMITS[0], POSITION_LIMITS[1],
            path=f"{path}.{axis}", report=report, label=axis)
    if raw.get("offsets"):
        # Prompt N: x/y are signed offsets from `aligned`; absent keeps the
        # pre-Prompt-N meaning so every older payload stays valid.
        out["offsets"] = True
    extra = set(raw) - {"aligned", "anchor", "x", "y", "offsets"}
    if extra:
        report.note(path, "ignoring unknown canvas position keys",
                    sorted(extra))
    return out


def _validate_edge_position(raw: Any, *, path: str,
                            report: ThemeReport) -> dict:
    """The ``edge`` mode payload.

    A canvas target stores ``canvasPoint`` plus signed offsets ``x``/``y``
    (Prompt O), the same arithmetic as Canvas mode. Older files store one of
    four ``edge`` names plus a distance ``d``; both shapes stay valid and the
    resolver maps the old one to an identical rectangle. ``target`` is the
    canvas (``canvas``) or another container's id (the tie, round 5);
    ``targetPoint``/``axis`` belong to the tie. The old round-6 ``groupAlign``
    switch is gone (Prompt L): a file that still carries it loads without error
    and the key is ignored.
    """
    if not isinstance(raw, dict):
        report.warn(path, "edge position must be an object",
                    type(raw).__name__)
        raw = {}
    out: dict = {
        "anchor": coerce_enum(raw.get("anchor", "top_left"), POSITION_POINTS,
                              "top_left", path=f"{path}.anchor",
                              report=report),
        "edge": coerce_enum(raw.get("edge", "left"), POSITION_EDGES, "left",
                            path=f"{path}.edge", report=report),
        "d": coerce_number(raw.get("d", 0), 0, POSITION_LIMITS[0],
                           POSITION_LIMITS[1], path=f"{path}.d",
                           report=report, label="d"),
        "unit": coerce_enum(raw.get("unit", "px"), POSITION_UNITS, "px",
                            path=f"{path}.unit", report=report),
        "target": clean_text(raw.get("target"), 64, path=f"{path}.target",
                             report=report,
                             default=POSITION_TARGET_DEFAULT),
    }
    # Both tie fields are only written when a container is the target, so a
    # canvas-targeted edge keeps the exact payload it always had (round 5).
    if raw.get("targetPoint") is not None:
        out["targetPoint"] = coerce_enum(
            raw.get("targetPoint"), POSITION_POINTS, "top_left",
            path=f"{path}.targetPoint", report=report)
    if raw.get("axis") is not None:
        out["axis"] = coerce_enum(raw.get("axis"), ("x", "y"), "x",
                                  path=f"{path}.axis", report=report)
    # Prompt O: a canvas-targeted edge names a nine-point canvas point and two
    # signed offsets, so Canvas mode and Edge mode share one resolver path.
    if raw.get("canvasPoint") is not None:
        out["canvasPoint"] = coerce_enum(
            raw.get("canvasPoint"), POSITION_POINTS, "top_left",
            path=f"{path}.canvasPoint", report=report)
    for axis in ("x", "y"):
        if raw.get(axis) is not None:
            out[axis] = coerce_number(
                raw.get(axis, 0), 0, POSITION_LIMITS[0], POSITION_LIMITS[1],
                path=f"{path}.{axis}", report=report, label=axis)
    # `groupAlign` is the retired round-6 switch. It is accepted (a file that
    # still has it must load) but never written back: the group-position model
    # replaces it, so the key is ignored rather than preserved.
    # Q7: a tie target that is a group box stores the group's trunk ID in
    # `target` plus `targetKind: "group"`. Absent/"container" = container;
    # old files unchanged. Additive optional key; no schema_version bump.
    if raw.get("targetKind") is not None:
        out["targetKind"] = coerce_enum(
            raw.get("targetKind"), ("container", "group"), "container",
            path=f"{path}.targetKind", report=report)
    extra = set(raw) - {"anchor", "edge", "d", "unit", "target",
                        "targetPoint", "axis", "groupAlign",
                        "canvasPoint", "x", "y", "targetKind"}
    if extra:
        report.note(path, "ignoring unknown edge position keys",
                    sorted(extra))
    return out


def _validate_position(raw: Any, *, path: str, report: ThemeReport) -> dict:
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        report.warn(path, "position must be an object", type(raw).__name__)
        raw = {}
    anchor = raw.get("anchor")
    if anchor is None:
        corners = [key for key in CORNER_KEYS if raw.get(key) is True]
        if corners:
            anchor = corners[0]
            report.warn(path, "corner boolean position is legacy", anchor, anchor)
            # §4.3: the fixed corner order picks the winner; extras are ignored
            # loudly so a file with two corners is not silently misread.
            for extra_corner in corners[1:]:
                report.warn(path, "extra corner key ignored", extra_corner, anchor)
    else:
        for key in CORNER_KEYS:
            if raw.get(key) is True:
                report.note(path, f"corner key ignored because anchor is set: {key}")
    anchor = coerce_enum(anchor, ANCHORS, "center", path=f"{path}.anchor",
                         report=report)
    out: dict = {"anchor": anchor}
    for axis in ("x", "y"):
        if axis in raw and raw[axis] is not None:
            out[axis] = coerce_length(
                raw[axis], 0, path=f"{path}.{axis}", report=report,
                minimum=POSITION_LIMITS[0], maximum=POSITION_LIMITS[1],
                percent=True, label=axis)
    # The pin model is additive: a file that never used it keeps rendering from
    # the legacy anchor/offset keys above, untouched (round 4).
    canvas_raw = raw.get("canvas")
    edge_raw = raw.get("edge")
    if isinstance(canvas_raw, dict) or isinstance(edge_raw, dict) \
            or "mode" in raw:
        out["mode"] = coerce_enum(raw.get("mode", "canvas"), POSITION_MODES,
                                  "canvas", path=f"{path}.mode",
                                  report=report)
        if isinstance(canvas_raw, dict):
            out["canvas"] = _validate_canvas_position(
                canvas_raw, path=f"{path}.canvas", report=report)
        elif canvas_raw is not None:
            report.warn(f"{path}.canvas", "canvas position must be an object",
                        type(canvas_raw).__name__, "ignored")
        if isinstance(edge_raw, dict):
            out["edge"] = _validate_edge_position(
                edge_raw, path=f"{path}.edge", report=report)
        elif edge_raw is not None:
            report.warn(f"{path}.edge", "edge position must be an object",
                        type(edge_raw).__name__, "ignored")
    extra = set(raw) - {"anchor", "x", "y", "mode", "canvas", "edge"} \
        - set(CORNER_KEYS)
    if extra:
        report.note(path, "ignoring unknown position keys", sorted(extra))
    return out


def _validate_group_style(raw: Any, *, trunk: str, default_layer: int,
                          report: ThemeReport) -> dict:
    """One group's stored style, keyed by its trunk container id.

    Groups themselves are derived from the tie tree and never stored as
    geometry. Only the parts the tree cannot derive live here: the name, the
    paint switch, the layer and the independent position (Prompt L).
    """
    path = f"groups.{trunk}"
    if not isinstance(raw, dict):
        report.warn(path, "group style must be an object", type(raw).__name__)
        return {}
    out: dict = {
        "name": clean_text(raw.get("name"), 80, path=f"{path}.name",
                           report=report, default=trunk),
        "visible": coerce_bool(raw.get("visible", True), True,
                               path=f"{path}.visible", report=report),
        "layer": coerce_number(raw.get("layer", default_layer), default_layer,
                               0, 100, path=f"{path}.layer", report=report,
                               integer=True, label="layer"),
        "opacity": coerce_number(raw.get("opacity", 1.0), 1.0, 0, 1,
                                 path=f"{path}.opacity", report=report,
                                 label="opacity"),
        "positionDriver": coerce_enum(
            raw.get("positionDriver", POSITION_DRIVER_DEFAULT),
            POSITION_DRIVERS, POSITION_DRIVER_DEFAULT,
            path=f"{path}.positionDriver", report=report),
    }
    # Group paint is written only when authored, so a style carrying just a
    # driver stays small. The shared-background toggle on the trunk keeps its
    # old meaning when there is no group fill (docs §5.6/§5.7).
    if "fill" in raw:
        out["fill"] = _coerce_paint(raw["fill"], "transparent",
                                    path=f"{path}.fill", report=report)
    if "border" in raw:
        out["border"] = _coerce_border(raw["border"], "none",
                                       path=f"{path}.border", report=report)
    if "shadow" in raw:
        out["shadow"] = _coerce_shadow(raw["shadow"], "none",
                                       path=f"{path}.shadow", report=report)
    if "backdrop" in raw:
        out["backdrop"] = _coerce_filter(raw["backdrop"], "none",
                                         path=f"{path}.backdrop",
                                         report=report)
    if "canvas" in raw:
        # The group's grid referent: which virtual point of the group box X/Y
        # name. It is not a position: the group is placed by its trunk.
        out["canvas"] = _validate_canvas_position(
            raw["canvas"], path=f"{path}.canvas", report=report)
    if "padding" in raw:
        out["padding"] = coerce_length(
            raw["padding"], 0, path=f"{path}.padding", report=report,
            minimum=0, maximum=200, label="group padding")
    position = raw.get("position")
    if isinstance(position, dict):
        out["position"] = _validate_position(
            position, path=f"{path}.position", report=report)
    elif position is not None:
        report.warn(f"{path}.position", "group position must be an object",
                    type(position).__name__, "ignored")
    extra = set(raw) - {"name", "visible", "layer", "opacity", "fill",
                        "border", "shadow", "backdrop", "padding",
                        "position", "positionDriver"}
    if extra:
        report.note(path, "ignoring unknown group keys", sorted(extra))
    return out


def _validate_verse_num_style(raw: Any, *, path: str,
                              report: ThemeReport) -> dict:
    """The verse display's sub-style on the verse container's text block.

    Stored partial: only the keys an author sets are written, so a verse
    container does not carry a second full typography block. The renderer
    fills the rest from its own defaults.
    """
    if not isinstance(raw, dict):
        report.warn(path, "verse_num must be an object", type(raw).__name__)
        raw = {}
    out: dict = {}
    if "visible" in raw:
        out["visible"] = coerce_bool(raw["visible"], True,
                                     path=f"{path}.visible", report=report)
    if "mode" in raw:
        out["mode"] = coerce_enum(raw["mode"], VERSE_MODES, "inline",
                                  path=f"{path}.mode", report=report)
    if "size" in raw:
        out["size"] = coerce_length(raw["size"], "0.6em",
                                    path=f"{path}.size", report=report,
                                    minimum=1, maximum=400, em=True,
                                    label="size")
    if "weight" in raw:
        out["weight"] = coerce_number(raw["weight"], 700, 100, 900,
                                      path=f"{path}.weight", report=report,
                                      integer=True, label="weight")
    if "opacity" in raw:
        out["opacity"] = coerce_number(raw["opacity"], 0.7, 0, 1,
                                       path=f"{path}.opacity",
                                       report=report, label="opacity")
    if "line_height" in raw:
        out["line_height"] = coerce_number(
            raw["line_height"], 1, 0.5, 3,
            path=f"{path}.line_height", report=report, label="line_height")
    if "color" in raw:
        out["color"] = _coerce_color(raw["color"], "inherit",
                                     path=f"{path}.color", report=report)
    if "font_family" in raw:
        out["font_family"] = _coerce_family(
            raw["font_family"], "inherit", path=f"{path}.font_family",
            report=report)
    if "vertical_align" in raw:
        out["vertical_align"] = coerce_enum(
            raw["vertical_align"], VERTICAL_ALIGNS, "top",
            path=f"{path}.vertical_align", report=report)
    if "margin_right" in raw:
        out["margin_right"] = coerce_length(
            raw["margin_right"], "0.15em",
            path=f"{path}.margin_right", report=report,
            minimum=0, maximum=40, em=True, label="margin_right")
    extra = set(raw) - {"visible", "mode", "size", "weight", "opacity",
                        "line_height", "color", "font_family",
                        "vertical_align", "margin_right"}
    if extra:
        report.note(path, "ignoring unknown verse number keys", sorted(extra))
    return out



def _clamp_em_margin(value: Any, *, path: str, report: ThemeReport,
                     em_ref_px: float, max_px: float = 200.0) -> Any:
    """Clamp an em length whose resolved px value must stay in bounds."""
    text = str(value or "").strip()
    match = _EM_RE.match(text)
    if not match:
        return value
    number = float(match.group(1))
    em_ref = max(1.0, float(em_ref_px or 1.0))
    clamped_em = min(max_px / em_ref, max(0.0, number))
    formatted = (str(int(clamped_em)) if float(clamped_em).is_integer()
                 else str(clamped_em)) + "em"
    if clamped_em != number:
        report.warn(path, "length out of range", value, formatted)
    return formatted


def _validate_block(block_id: str, raw: Any, *, path: str,
                    report: ThemeReport, inherit_from: Optional[dict] = None) -> dict:
    if block_id == "body":
        if not isinstance(raw, dict):
            report.warn(path, "body must be an object", type(raw).__name__)
            raw = {}
        out = _body_defaults()
        for key in ("visible",):
            if key in raw:
                out[key] = coerce_bool(raw[key], out[key],
                                       path=f"{path}.{key}", report=report)
        out["valign"] = coerce_enum(raw.get("valign", "center"),
                                    VALIGNS, "center",
                                    path=f"{path}.valign", report=report)
        out["gap"] = coerce_length(raw.get("gap", 0), 0, path=f"{path}.gap",
                                   report=report, minimum=0, maximum=200)

        if "animation" in raw:
            # Body is a layout block, not an element: nothing can select or
            # show its animation any more, so it does not become live data.
            report.note(f"{path}.animation",
                        "the body element was removed; animation ignored")
        inert = set(raw) - {"visible", "valign", "gap", "animation"}
        if inert:
            report.warn(path, "body typography/layout keys are inert",
                        sorted(inert))
        return out

    if not isinstance(raw, dict):
        report.warn(path, "block must be an object", type(raw).__name__)
        raw = {}
    defaults = block_defaults(block_id)
    out = copy.deepcopy(defaults)

    # Translation typography inherits from its anchor unless set explicitly.
    if block_id == "translation" and inherit_from:
        for key in INHERITABLE_TRANSLATION_FIELDS:
            if key not in raw and key in inherit_from:
                out[key] = copy.deepcopy(inherit_from[key])

    def put(key, value):
        out[key] = value

    if "visible" in raw:
        put("visible", coerce_bool(raw["visible"], True,
                                   path=f"{path}.visible", report=report))
    if "color" in raw:
        put("color", _coerce_color(raw["color"], out["color"],
                                   path=f"{path}.color", report=report))
    if "font_family" in raw:
        put("font_family", _coerce_family(raw["font_family"], out["font_family"],
                                          path=f"{path}.font_family",
                                          report=report))
    if "size" in raw:
        put("size", coerce_length(raw["size"], out["size"],
                                  path=f"{path}.size", report=report,
                                  minimum=1, maximum=400, em=True,
                                  inherit=True, label="size"))
    if "min_size" in raw:
        put("min_size", coerce_length(raw["min_size"], out["min_size"],
                                      path=f"{path}.min_size", report=report,
                                      minimum=1, maximum=400, label="min_size"))
    # WHAT: keep nominal size at or above the shrink floor while text autosize
    #       is on.
    # WHY: S6a A2. Nominal is the maximum and min_size is the floor.
    # RULES: applies only when autosize is explicitly true; the file is not
    #        rewritten, only the normalized value changes.
    # INVARIANT: size is untouched when autosize is off or absent.
    # SEE: tests/test_s7b_min_model.py::test_schema_clamps_only_when_autosize_on;
    #       tests/test_polish_autosize_characterization.py::test_char_schema_defaults_and_clamp.
    _size_px = parse_length(out.get("size"))
    _min_px = parse_length(out.get("min_size"))
    _autosize_on = raw.get("autosize", out.get("autosize"))
    if (_autosize_on is True
            and isinstance(_size_px, (int, float))
            and isinstance(_min_px, (int, float))
            and float(_size_px) < float(_min_px)):
        out["size"] = _min_px
    if "weight" in raw:
        put("weight", coerce_number(raw["weight"], out["weight"], 100, 900,
                                    path=f"{path}.weight", report=report,
                                    integer=True, label="weight"))
    if "line_height" in raw:
        put("line_height", coerce_number(raw["line_height"], out["line_height"],
                                         0.5, 3, path=f"{path}.line_height",
                                         report=report, label="line_height"))
    if "letter_spacing" in raw:
        put("letter_spacing", coerce_length(
            raw["letter_spacing"], out["letter_spacing"],
            path=f"{path}.letter_spacing", report=report,
            minimum=-20, maximum=40, em=True, label="letter_spacing"))
    if "word_spacing" in raw:
        put("word_spacing", coerce_length(
            raw["word_spacing"], out.get("word_spacing", 0),
            path=f"{path}.word_spacing", report=report,
            minimum=-20, maximum=40, em=True, label="word_spacing"))
    if "text_shadow" in raw:
        put("text_shadow", _coerce_shadow(raw["text_shadow"], out["text_shadow"],
                                          path=f"{path}.text_shadow",
                                          report=report))
    if "text_outline" in raw:
        value = raw["text_outline"]
        if isinstance(value, str) and value.strip().lower() in ("none", "off"):
            put("text_outline", "none")
        else:
            parsed = sanitize_outline(value)
            if parsed is None:
                report.warn(f"{path}.text_outline", "invalid outline", value,
                            "none")
                parsed = "none"
            put("text_outline", parsed)
    if "text_transform" in raw:
        put("text_transform", coerce_enum(
            raw["text_transform"],
            TEXT_TRANSFORMS,
            out["text_transform"], path=f"{path}.text_transform",
            report=report))
    if "text_align" in raw:
        put("text_align", coerce_enum(
            raw["text_align"], TEXT_ALIGNS,
            out["text_align"], path=f"{path}.text_align", report=report))
    if "font_style" in raw:
        put("font_style", coerce_enum(raw["font_style"], FONT_STYLES,
                                      out["font_style"],
                                      path=f"{path}.font_style", report=report))
    if "text_decoration" in raw:
        put("text_decoration", coerce_enum(
            raw["text_decoration"], TEXT_DECORATIONS,
            out["text_decoration"], path=f"{path}.text_decoration",
            report=report))
    if "opacity" in raw:
        put("opacity", coerce_number(raw["opacity"], out["opacity"], 0, 1,
                                     path=f"{path}.opacity", report=report,
                                     label="opacity"))
    if "max_lines" in raw:
        value = raw["max_lines"]
        if value is None:
            put("max_lines", None)
        else:
            put("max_lines", coerce_number(value, 1, 1, 20,
                                           path=f"{path}.max_lines",
                                           report=report, integer=True,
                                           label="max_lines"))
    if "direction" in raw:
        put("direction", coerce_enum(raw["direction"], DIRECTIONS,
                                     out["direction"], path=f"{path}.direction",
                                     report=report))
    box_text = block_id == "text"
    margin_min = 0 if box_text else -400
    margin_max = 200 if box_text else 400
    pad_max = 200 if box_text else 400
    # Box margins accept px or em; rendered inset clamps to 0..200 px.
    em_ref_px = max(1.0, _length_px(raw.get("size", 40), 40.0))
    for side in ("top", "right", "bottom", "left"):
        key = f"margin_{side}"
        source = raw.get(key, out.get(key, 0))
        if key in raw or source != out.get(key, 0):
            value = coerce_length(source, out[key], path=f"{path}.{key}",
                                  report=report, minimum=margin_min,
                                  maximum=margin_max, em=True)
            if box_text and isinstance(value, str) and value.lower().endswith("em"):
                value = _clamp_em_margin(
                    value, path=f"{path}.{key}", report=report,
                    em_ref_px=em_ref_px, max_px=margin_max)
            put(key, value)
    base_pad = coerce_length(raw.get("padding", 0), 0, path=f"{path}.padding",
                             report=report, minimum=0, maximum=pad_max)
    put("padding", base_pad)
    for side in ("top", "right", "bottom", "left"):
        key = f"padding_{side}"
        put(key, coerce_length(raw.get(key, base_pad), base_pad,
                               path=f"{path}.{key}", report=report,
                               minimum=0, maximum=pad_max))

    # WHAT: normalize the text autosize switch and its resize order.
    # WHY: font-first matches the existing fit path; container-first is opt-in.
    # RULES: autosize defaults true, order defaults font-first, unknown orders
    #        fall back to font-first.
    # INVARIANT: absent keys stay absent; no default is written back to the file.
    # SEE: docs/theme_file_reference.md:908,1140-1143.
    if block_id == "text":
        if "autosize" in raw:
            put("autosize", coerce_bool(raw["autosize"], True,
                                        path=f"{path}.autosize", report=report))
        # S3 item2: resize order; default font-first (matches _fitPanelText);
        if "autosize_order" in raw:
            put("autosize_order", coerce_enum(
                raw["autosize_order"], ("font-first", "container-first"),
                "font-first", path=f"{path}.autosize_order", report=report))
        # Verse numbers are a sub-style of the verse text, not a block of
        # their own (docs/theme_file_reference.md §4.2).
        if "verse_num" in raw:
            put("verse_num", _validate_verse_num_style(
                raw["verse_num"], path=f"{path}.verse_num", report=report))
    if block_id in ("reference", "title"):
        if "position" in raw:
            put("position", coerce_enum(
                raw["position"], REFERENCE_POSITIONS, "below_verse",
                path=f"{path}.position", report=report))
    if block_id == "translation":
        if "position" in raw:
            put("position", coerce_enum(
                raw["position"],
                TRANSLATION_POSITIONS,
                "right_of_reference", path=f"{path}.position", report=report))
    if block_id == "verse_num":
        if "mode" in raw:
            put("mode", coerce_enum(raw["mode"], VERSE_MODES, "inline",
                                    path=f"{path}.mode", report=report))
        if "position" in raw:
            put("position", coerce_enum(
                raw["position"], REFERENCE_POSITIONS, "above_verse",
                path=f"{path}.position", report=report))
        if "vertical_align" in raw:
            put("vertical_align", coerce_enum(
                raw["vertical_align"],
                VERTICAL_ALIGNS, "top",
                path=f"{path}.vertical_align", report=report))
        if "margin_right" in raw:
            put("margin_right", coerce_length(
                raw["margin_right"], out["margin_right"],
                path=f"{path}.margin_right", report=report,
                minimum=0, maximum=40, em=True, label="margin_right"))

    if "animation" in raw:
        anim = normalize_animation_assignment(
            raw["animation"], path=f"{path}.animation", report=report,
            element=animation_elements.TEXT)
        if anim:
            put("animation", anim)

    known = set(out)
    extra = set(raw) - known
    if extra:
        report.note(path, "ignoring unknown block keys", sorted(extra))
    return out


def _block_order(block_id: str) -> int:
    return {
        "verse_num": 0, "title": 1, "reference": 2, "translation": 3,
        "text": 4, "body": 5,
    }.get(block_id, 9)


def valid_container_id(value: Any) -> bool:
    """Whether ``value`` is a container id the renderer can safely use.

    Container ids become DOM ids (``rc-cont-<id>``), so they stay lowercase,
    selector-safe and no longer than :data:`CONTAINER_ID_MAX_LENGTH`.
    """
    return isinstance(value, str) and bool(_ID_RE.match(value))


def _validate_container(raw: Any, index: int, *, theme_kind: str,
                        report: ThemeReport) -> Optional[dict]:
    path = f"containers[{index}]"
    if not isinstance(raw, dict):
        report.warn(path, "container is not an object", type(raw).__name__)
        return None
    cid = raw.get("id")
    if not valid_container_id(cid):
        cid = f"container{index}"
        report.warn(f"{path}.id", "invalid container id", raw.get("id"), cid)
    out: dict = {
        "id": cid,
        "label": clean_text(raw.get("label"), 80, path=f"{path}.label",
                            report=report, default=cid),
        "layer": coerce_number(raw.get("layer", index * 10), index * 10, 0, 100,
                               path=f"{path}.layer", report=report,
                               integer=True, label="layer"),
        "visible": coerce_bool(raw.get("visible", True), True,
                               path=f"{path}.visible", report=report),
        "position": _validate_position(raw.get("position"),
                                       path=f"{path}.position", report=report),
        "width": coerce_length(raw.get("width", "auto"), "auto",
                               path=f"{path}.width", report=report, percent=True,
                               auto=True, label="width"),
        "height": coerce_length(raw.get("height", "auto"), "auto",
                                path=f"{path}.height", report=report, percent=True,
                                auto=True, label="height"),
        "max_width": (None if raw.get("max_width") is None else
                      coerce_length(raw.get("max_width"), None,
                                    path=f"{path}.max_width", report=report,
                                    minimum=0, maximum=CONTAINER_MAX_WIDTH,
                                    percent=True, label="max_width")),
        "max_height": (None if raw.get("max_height") is None else
                       coerce_length(raw.get("max_height"), None,
                                     path=f"{path}.max_height", report=report,
                                     minimum=0, maximum=CONTAINER_MAX_HEIGHT,
                                     percent=True, label="max_height")),
        "container_background": _coerce_paint(
            raw.get("container_background", "transparent"), "transparent",
            path=f"{path}.container_background", report=report),
        "background": _coerce_paint(raw.get("background", "transparent"),
                                    "transparent", path=f"{path}.background",
                                    report=report),
        "border": _coerce_border(raw.get("border", "none"), "none",
                                 path=f"{path}.border", report=report),
        "border_padding": coerce_length(
            raw.get("border_padding", 0), 0,
            path=f"{path}.border_padding", report=report,
            minimum=0, maximum=400, label="border_padding"),
        "border_radius": (None if raw.get("border_radius") is None else
                          coerce_length(raw.get("border_radius"), 0,
                                        path=f"{path}.border_radius",
                                        report=report, minimum=0, maximum=400,
                                        percent=True, label="border_radius")),
        "box_shadow": _coerce_shadow(raw.get("box_shadow", "none"), "none",
                                     path=f"{path}.box_shadow", report=report),
        "border_shadow": _coerce_shadow(raw.get("border_shadow", "none"),
                                        "none",
                                        path=f"{path}.border_shadow",
                                        report=report),
        "backdrop_filter": _coerce_filter(raw.get("backdrop_filter", "none"),
                                          "none", path=f"{path}.backdrop_filter",
                                          report=report),
        "opacity": coerce_number(raw.get("opacity", 1.0), 1.0, 0, 1,
                                 path=f"{path}.opacity", report=report,
                                 label="opacity"),
        "overflow": coerce_enum(raw.get("overflow", "hidden"),
                                OVERFLOWS, "hidden",
                                path=f"{path}.overflow", report=report),
        # What rides in the container; rendering never looks at the id.
        "type": coerce_enum(raw.get("type", CONTENT_TYPE_DEFAULT),
                            content_types.ids(), CONTENT_TYPE_DEFAULT,
                            path=f"{path}.type", report=report),
        "slot": clean_text(raw.get("slot", SLOT_DEFAULT), SLOT_MAX_LENGTH,
                           path=f"{path}.slot", report=report,
                           default=SLOT_DEFAULT),
        "show_verse_numbers": coerce_bool(
            raw.get("show_verse_numbers", True), True,
            path=f"{path}.show_verse_numbers", report=report),
        # Shared group background (docs/theme_file_reference.md §5.1.3).
        # Stored even while off, so the operator's choices survive a toggle.
        "group_background": coerce_bool(
            raw.get("group_background", False), False,
            path=f"{path}.group_background", report=report),
        "group_padding": coerce_bool(
            raw.get("group_padding", False), False,
            path=f"{path}.group_padding", report=report),
        "group_padding_px": coerce_length(
            raw.get("group_padding_px", GROUP_PADDING_DEFAULT),
            GROUP_PADDING_DEFAULT, path=f"{path}.group_padding_px",
            report=report, minimum=0, maximum=400,
            label="group_padding_px"),
    }
    if "animation" in raw:
        anim = normalize_animation_assignment(
            raw["animation"], path=f"{path}.animation", report=report,
            element=animation_elements.BORDER)
        if anim:
            out["animation"] = anim
    if out["position"]["anchor"] == "fill":
        # §4.3: `fill` is the only keyword that overrides explicit size, so
        # anything that claims to change the box is ignored with a warning.
        ignored = [key for key in ("width", "height") if raw.get(key) is not None]
        ignored += [axis for axis in ("x", "y")
                    if out["position"].get(axis) is not None]
        if ignored:
            report.warn(path, "fill ignores size and offset", sorted(ignored),
                        "canvas size at 0,0")
    if any(key.startswith("padding") for key in raw):
        report.warn(path, "container padding is not a v2 parameter",
                    sorted(k for k in raw if k.startswith("padding")))
    for key in ("display", "flex_direction", "justify_content", "align_items"):
        if key in raw:
            report.warn(f"{path}.{key}", "legacy flex key is ignored", raw[key])
    known = {
        "id", "label", "layer", "visible", "position", "width",
        "height", "max_width", "max_height",
        "container_background", "background", "border", "border_padding",
        "border_radius", "box_shadow", "border_shadow",
        "backdrop_filter", "opacity", "overflow", "animation", "blocks",
        "type", "slot", "show_verse_numbers", "group_background",
        "group_padding", "group_padding_px",
        "display", "flex_direction", "justify_content", "align_items",
        # S9 container autosize growth order (replaces the R3 aspect keys).
        "grow_order",
        # S3 item2: container autosize (reuses max_width/max_height).
        "autosize",
    }
    unknown = {key for key in raw
               if key not in known and not key.startswith("padding")}
    if unknown:
        report.note(path, "ignoring unknown container keys", sorted(unknown))

    # Blocks
    raw_blocks = raw.get("blocks")
    if raw_blocks is None:
        raw_blocks = {}
    if not isinstance(raw_blocks, dict):
        report.warn(f"{path}.blocks", "blocks must be an object",
                    type(raw_blocks).__name__)
        raw_blocks = {}
    legacy = sorted(set(raw_blocks) & set(LEGACY_BLOCKS))
    if legacy:
        # No migration: one container per content type replaced the blocks.
        # Failing the container (not the process) leaves the loader's safe
        # fallback in place and puts the reason in the report.
        report.error(
            f"{path}.blocks",
            "old multi-block container format is not supported; give each "
            "container one type instead", legacy)
        return None
    allowed = BLOCK_IDS
    aliases = BLOCK_ALIASES
    blocks: dict = {}
    for block_id, block_raw in raw_blocks.items():
        canonical = aliases.get(block_id, block_id)
        if canonical not in allowed:
            report.warn(f"{path}.blocks.{block_id}", "unknown block for this kind",
                        block_id, "ignored")
            continue
        if canonical in blocks:
            report.warn(f"{path}.blocks.{block_id}",
                        "duplicate block; first occurrence wins", block_id)
            continue
        blocks[canonical] = (block_raw, block_id)
    out_blocks: dict = {}
    # Validate in render order so translation inheritance sees its anchor.
    ordered = sorted(blocks, key=_block_order)
    for block_id in ordered:
        block_raw, original_key = blocks[block_id]
        inherit = None
        if block_id == "translation":
            pos = block_raw.get("position", "right_of_reference") if isinstance(block_raw, dict) else "right_of_reference"
            if pos in ("above_reference", "below_reference", "left_of_reference",
                       "right_of_reference"):
                inherit = out_blocks.get("reference") or out_blocks.get("title")
            else:
                inherit = out_blocks.get("text")
        out_blocks[block_id] = _validate_block(
            block_id, block_raw, path=f"{path}.blocks.{original_key}",
            report=report, inherit_from=inherit)
    if "body" not in out_blocks:
        out_blocks["body"] = _body_defaults()
    if "text" not in out_blocks:
        # Always present: the style stays in the file while the type is none,
        # so switching back restores it.
        out_blocks["text"] = _text_defaults()
    out["blocks"] = out_blocks
    # WHAT: normalize the container autosize switch and its growth order.
    # WHY: growth is opt-in and independent of font autosize (S6b, S9).
    # RULES: an explicit key wins; absent means off; grow_order defaults to
    #        height-first and unknown values fall back to it.
    # INVARIANT: the stored file is not rewritten to add defaults.
    # SEE: tests/test_s9_container_keys.py; docs/theme_file_reference.md:1118-1119.
    if "autosize" in raw:
        out["autosize"] = coerce_bool(raw["autosize"], True,
                                      path=f"{path}.autosize", report=report)
    # S9: container autosize growth order. One key, three values; keep-ratio
    # derives its ratio from the nominal W/H, so nothing else is stored.
    out["grow_order"] = coerce_enum(raw.get("grow_order", "height-first"),
        ("height-first", "width-first", "keep-ratio"), "height-first",
        path=f"{path}.grow_order", report=report)
    return out


def _portable_definition(name: Any) -> Optional[dict]:
    """A user definition's motion, inlined so the theme travels without it."""
    from core.animation_registry import definition_for

    definition = definition_for(str(name))
    if definition is None or definition.source == "built-in":
        return None
    return definition.stored_data()


def inline_animation_references(raw: Any, *, local: Optional[dict] = None,
                                report: Optional[ThemeReport] = None,
                                drop_unknown: bool = False
                                ) -> tuple[dict, int]:
    """Replace every stored animation reference with its definition.

    A slot that names an animation (``"fade_up"`` or ``{"use": ...}``) is
    rewritten to the equivalent inline definition, keeping its
    ``duration_ms``/``easing`` overrides. The ``animations`` library is then
    removed: nothing references it any more, and the built-in/shared/inline
    split is gone. Unknown names are left as they are so the validator can
    report them. Returns the converted copy and how many slots changed.
    """
    data = copy.deepcopy(raw) if isinstance(raw, dict) else {}
    if local is None:
        local = data.get("animations")
    local = local if isinstance(local, dict) else {}
    available: dict = {}
    available.update(BUILTIN_ANIMATIONS)
    available.update(local)
    converted = 0

    def convert(slot: Any, path: str = "", phase: str = "") -> Any:
        nonlocal converted
        out = slot
        if isinstance(slot, str):
            name = slot.strip()
            if not name or name.lower() == "none":
                return slot
            base = available.get(name)
            if not isinstance(base, dict):
                if drop_unknown:
                    if report is not None:
                        report.warn(path, "unknown animation name", name)
                    return None
                return slot
            converted += 1
            out = copy.deepcopy(base)
            stored = _portable_definition(name)
            if stored is not None:
                out["definition"] = stored
        elif isinstance(slot, dict) and "use" in slot:
            name = slot.get("use")
            base = available.get(name)
            if not isinstance(base, dict):
                if drop_unknown:
                    if report is not None:
                        report.warn(path, "unknown animation name", name)
                    return None
                return slot
            out = copy.deepcopy(base)
            for key in ("duration_ms", "easing"):
                if key in slot:
                    out[key] = slot[key]
            stored = _portable_definition(str(name))
            if stored is not None:
                out["definition"] = stored
            converted += 1
        if drop_unknown and phase and isinstance(out, dict):
            typ = out.get("type")
            role = role_for(str(typ)) if typ else ""
            if role and not role_fits(role, phase):
                if report is not None:
                    report.note(
                        path, f"{role} animation does not belong in this phase")
                return None
        return out

    def walk(anim: Any, path: str = "") -> None:
        if not isinstance(anim, dict):
            return
        for key, phase in (("entry", "entry"), ("sustain", "sustain"),
                           ("out", "out")):
            if key in anim:
                value = convert(anim[key], f"{path}.{key}", phase)
                if value is None:
                    anim.pop(key)
                else:
                    anim[key] = value
        trans = anim.get("transition")
        if isinstance(trans, dict):
            for key, phase in (("in", "in"), ("out", "out")):
                if key in trans:
                    value = convert(trans[key], f"{path}.transition.{key}",
                                    phase)
                    if value is None:
                        trans.pop(key)
                    else:
                        trans[key] = value
            if not trans and "transition" in anim:
                anim.pop("transition")
        split = anim.get("split")
        if isinstance(split, dict):
            for part in ("first", "rest"):
                if isinstance(split.get(part), dict):
                    walk(split[part], f"{path}.split.{part}")
        # AN9: a stored border.draw track becomes its phase slot here,
        # in the Designer document as well as in the renderer gate. Any
        # other property track has no home any more and is dropped.
        properties = anim.get("properties")
        if isinstance(properties, dict):
            track = properties.pop("border.draw", None)
            if track is not None:
                converted = _border_track_slot(
                    track, path=f"{path}.properties.border.draw",
                    report=report if report is not None else ThemeReport())
                if converted is not None:
                    phase, slot = converted
                    _apply_border_slot(
                        anim, phase, slot, path=path,
                        report=report if report is not None else ThemeReport(),
                        normalize=False)
            anim.pop("properties", None)
        elif "properties" in anim:
            anim.pop("properties", None)

    containers = data.get("containers")
    if isinstance(containers, list):
        for index, container in enumerate(containers):
            if not isinstance(container, dict):
                continue
            walk(container.get("animation"), f"containers[{index}]")
            blocks = container.get("blocks")
            if isinstance(blocks, dict):
                for block in blocks.values():
                    if isinstance(block, dict):
                        walk(block.get("animation"))
    legacy = data.get("container")
    if isinstance(legacy, dict):
        walk(legacy.get("animation"), "container")
    # AN13: slide-wide slots use the same slot grammar and reference form.
    if isinstance(data.get("slide_animation"), dict):
        walk(data["slide_animation"], "slide_animation")
    # AN14: the inactive scope's store uses the same slot grammar and
    # references, so it resolves and validates exactly like active data.
    dormant = data.get("dormant_animations")
    if isinstance(dormant, dict):
        if isinstance(dormant.get("slide"), dict):
            walk(dormant["slide"], "dormant_animations.slide")
        stored = dormant.get("container")
        if isinstance(stored, dict):
            for cid, entry in stored.items():
                if not isinstance(entry, dict):
                    continue
                walk(entry.get("animation"),
                     f"dormant_animations.container.{cid}.animation")
                blocks = entry.get("blocks")
                if isinstance(blocks, dict):
                    for block_id, block in blocks.items():
                        if isinstance(block, dict):
                            walk(block.get("animation"),
                                 f"dormant_animations.container.{cid}."
                                 f"blocks.{block_id}.animation")
    if isinstance(data.get("animations"), dict) and converted:
        data.pop("animations", None)
    return data, converted


def border_paints(value: Any) -> bool:
    """Whether a theme border value can paint anything.

    Shared by the normalizer (a container with no border has no Border element
    to animate) and the Designer (hide the chip). A shared reference is assumed
    to paint until it resolves.
    """
    if value is None:
        return False
    if isinstance(value, dict):
        if "shared" in value:
            return True
        widths = []
        for raw in [value.get("width")] + [
                (value.get(side) or {}).get("width")
                for side in ("top", "right", "bottom", "left")
                if isinstance(value.get(side), dict)]:
            if isinstance(raw, (int, float)) and not isinstance(raw, bool):
                widths.append(float(raw))
        return any(width > 0 for width in widths)
    text = str(value).strip().lower()
    if not text or text in ("none", "off"):
        return False
    first = text.split()[0]
    try:
        return float(first.replace("px", "")) > 0
    except ValueError:
        return True


def _filter_animation_elements(theme: dict, report: ThemeReport) -> None:
    """Drop a converted slot whose type the element cannot run."""
    def filter_slot(anim: dict, key: str, path: str,
                    element: str) -> None:
        slot = anim.get(key)
        if isinstance(slot, dict) and not _slot_supported(
                slot, element, report, path):
            anim.pop(key)

    def walk(anim: Any, path: str, element: Optional[str] = None) -> None:
        if not isinstance(anim, dict):
            return
        for key in ("entry", "sustain", "out"):
            if key in anim and element is not None:
                filter_slot(anim, key, f"{path}.animation.{key}", element)
        trans = anim.get("transition")
        if isinstance(trans, dict):
            for key in ("in", "out"):
                if key in trans and element is not None:
                    filter_slot(trans, key,
                                f"{path}.animation.transition.{key}", element)
        split = anim.get("split")
        if isinstance(split, dict):
            for part in ("first", "rest"):
                if isinstance(split.get(part), dict):
                    walk(split[part], f"{path}.animation.split.{part}",
                         element)

    containers = theme.get("containers")
    if isinstance(containers, list):
        for index, container in enumerate(containers):
            if not isinstance(container, dict):
                continue
            walk(container.get("animation"), f"containers[{index}]",
                 animation_elements.BORDER)
            blocks = container.get("blocks")
            if isinstance(blocks, dict):
                for block_id, block in blocks.items():
                    if not isinstance(block, dict):
                        continue
                    element = (animation_elements.TEXT
                               if block_id == "text" else None)
                    walk(block.get("animation"),
                         f"containers[{index}].blocks.{block_id}", element)


def _filter_absent_elements(theme: dict, report: ThemeReport) -> None:
    """Drop animations of an element the container does not paint.

    Stored settings stay in the raw file; the resolved theme (what the
    renderer plays) never carries them. Turning the border on or the text back
    brings them back on the next resolve.
    """
    from core import content_types

    containers = theme.get("containers")
    if not isinstance(containers, list):
        return
    for index, container in enumerate(containers):
        if not isinstance(container, dict):
            continue
        if not border_paints(container.get("border")):
            if container.pop("animation", None) is not None:
                report.note(
                    f"containers[{index}].animation",
                    "the container draws no border; animation not played")
        blocks = container.get("blocks")
        text = blocks.get("text") if isinstance(blocks, dict) else None
        if not isinstance(text, dict):
            continue
        type_value = container.get("type")
        absent = (content_types.get(type_value) is None
                  or str(type_value) == content_types.NONE
                  or text.get("visible") is False)
        if absent and text.pop("animation", None) is not None:
            report.note(
                f"containers[{index}].blocks.text.animation",
                "the container shows no text; animation not played")


def _resolve_animation_refs(theme: dict, local: dict,
                            report: ThemeReport) -> None:
    """Inline every reference, then drop what an element cannot run."""
    converted, _count = inline_animation_references(
        theme, local=local, report=report, drop_unknown=True)
    theme.clear()
    theme.update(converted)
    _filter_animation_elements(theme, report)
    _filter_absent_elements(theme, report)
    theme["animations"] = {}


def _validate_motion(raw: Any, *, report: ThemeReport) -> dict:
    """Validate the theme's ``motion`` object (§ motion settings).

    Defaults reproduce the pre-setting behavior: out then in, old content
    out then new content in, sustain paused while cloaked.
    """
    from core.constants import (
        OVERLAP_IN_OFFSET_MAX_MS,
        OVERLAP_IN_OFFSET_MIN_MS,
        OVERLAP_IN_OFFSET_MS,
    )
    defaults = {
        "in_out": "sequential",
        "transition": "sequential",
        "overlap_in_offset_ms": OVERLAP_IN_OFFSET_MS,
        "sustain_when_cloaked": "pause",
        "deck_steps": "out_in",
    }
    if not isinstance(raw, dict):
        if raw is not None:
            report.warn("motion", "motion must be an object",
                        type(raw).__name__, "default")
        return dict(defaults)
    out = dict(defaults)
    try:
        from core.motion_state import (DECK_STEP_VALUES, IN_OUT_VALUES,
                                       SUSTAIN_VALUES, TRANSITION_VALUES)
    except Exception:  # pragma: no cover - import cycle guard
        IN_OUT_VALUES = ("sequential", "overlap")
        TRANSITION_VALUES = ("sequential", "overlap")
        SUSTAIN_VALUES = ("pause", "run")
        DECK_STEP_VALUES = ("out_in", "instant")
    out["in_out"] = coerce_enum(
        raw.get("in_out", defaults["in_out"]), IN_OUT_VALUES,
        defaults["in_out"], path="motion.in_out", report=report)
    out["transition"] = coerce_enum(
        raw.get("transition", defaults["transition"]), TRANSITION_VALUES,
        defaults["transition"], path="motion.transition", report=report)
    out["overlap_in_offset_ms"] = coerce_number(
        raw.get("overlap_in_offset_ms", defaults["overlap_in_offset_ms"]),
        defaults["overlap_in_offset_ms"],
        OVERLAP_IN_OFFSET_MIN_MS, OVERLAP_IN_OFFSET_MAX_MS,
        path="motion.overlap_in_offset_ms", report=report, integer=True,
        label="overlap_in_offset_ms")
    out["sustain_when_cloaked"] = coerce_enum(
        raw.get("sustain_when_cloaked", defaults["sustain_when_cloaked"]),
        SUSTAIN_VALUES, defaults["sustain_when_cloaked"],
        path="motion.sustain_when_cloaked", report=report)
    out["deck_steps"] = coerce_enum(
        raw.get("deck_steps", defaults["deck_steps"]), DECK_STEP_VALUES,
        defaults["deck_steps"], path="motion.deck_steps", report=report)
    extra = set(raw) - set(defaults)
    if extra:
        report.note("motion", "ignoring unknown motion keys", sorted(extra))
    return out


def _validate_top(raw: dict, *, kind: str, name: str,
                  report: ThemeReport) -> dict:
    out: dict = {"schema_version": SCHEMA_VERSION}
    out["name"] = clean_text(raw.get("name"), 64, path="name", report=report,
                             default=name)
    if not _NAME_RE.match(out["name"]):
        report.warn("name", "invalid theme name", out["name"], name)
        out["name"] = name if _NAME_RE.match(name or "") else "theme"
    out["label"] = clean_text(raw.get("label"), 120, path="label",
                              report=report, default=out["name"])
    out["description"] = clean_text(raw.get("description"), 500,
                                    path="description", report=report)
    out["author"] = clean_text(raw.get("author"), 120, path="author",
                               report=report)
    out["canvas"] = _validate_canvas(raw.get("canvas"), report=report)
    out["motion"] = _validate_motion(raw.get("motion"), report=report)

    raw_containers = raw.get("containers")
    if isinstance(raw_containers, dict):
        report.warn("containers", "v2 containers must be an array; repaired",
                    "object", "array")
        raw_containers = [dict(value, id=key) for key, value in raw_containers.items()
                          if isinstance(value, dict)]
    if not isinstance(raw_containers, list) or not raw_containers:
        report.warn("containers", "no containers; generating `main`",
                    None, "main")
        raw_containers = [{"id": "main"}]
    if len(raw_containers) > MAX_CONTAINERS:
        report.warn("containers", "more than 16 containers; excess dropped",
                    len(raw_containers), MAX_CONTAINERS)
        raw_containers = raw_containers[:MAX_CONTAINERS]

    containers = []
    seen_ids = set()
    for index, raw_container in enumerate(raw_containers):
        validated = _validate_container(raw_container, index, theme_kind=kind,
                                        report=report)
        if validated is None:
            continue
        if validated["id"] in seen_ids:
            new_id = f"{validated['id']}_{index}"
            report.warn(f"containers[{index}].id", "duplicate container id",
                        validated["id"], new_id)
            validated["id"] = new_id
        seen_ids.add(validated["id"])
        containers.append(validated)
    if not containers:
        report.error("containers", "no valid container survives")
        return {}
    out["containers"] = containers

    # Group styles (Prompt L): derived groups, stored style only. A key that
    # names no container cannot describe a group, so it is dropped with a note
    # rather than carried forever.
    raw_groups = raw.get("groups")
    if raw_groups is not None:
        if not isinstance(raw_groups, dict):
            report.warn("groups", "groups must be an object",
                        type(raw_groups).__name__, "ignored")
        else:
            layers = {str(c.get("id", "")): int(c.get("layer") or 0)
                      for c in containers}
            groups: dict = {}
            for trunk, style in raw_groups.items():
                key = str(trunk)
                if key not in seen_ids:
                    report.note("groups", "group has no container; dropped",
                                key)
                    continue
                validated = _validate_group_style(
                    style, trunk=key, default_layer=layers.get(key, 0),
                    report=report)
                if validated:
                    groups[key] = validated
            if groups:
                # Q7b-2 nested rule: own position on a group valid only if
                # no ancestor group and no descendant group has one. On
                # violation ignore the inner one (trunk driven) + soft warn;
                # file not rewritten.
                _apply_nested_position_rule(groups, containers, report)
                out["groups"] = groups

    for index, container in enumerate(containers):
        anim = container.get("animation")
        if isinstance(anim, dict) and anim.pop("split", None) is not None:
            report.note(f"containers[{index}].animation.split",
                        "split applies to text blocks only")
        body = container.get("blocks", {}).get("body")
        banim = body.get("animation") if isinstance(body, dict) else None
        if isinstance(banim, dict) and banim.pop("split", None) is not None:
            report.note(
                f"containers[{index}].blocks.body.animation.split",
                "split applies to text blocks only")

    # Freeform themes may place several containers (a heading and a line, a
    # shared mat behind both); nothing here limits a theme to one.

    local_animations = _validate_animation_library(
        raw.get("animations"), path="animations", report=report)
    out["_local_animations"] = local_animations  # stripped after resolution

    slide = raw.get("slide")
    if isinstance(slide, dict):
        out["slide"] = {
            "show_title": coerce_bool(slide.get("show_title", True), True,
                                      path="slide.show_title", report=report)
        }

    # AN13: the theme chooses one animation scope for all of its phases.
    # Container is the default so every pre-AN13 theme keeps its meaning.
    scope = coerce_enum(raw.get("animation_scope", "container"),
                        ANIMATION_SCOPES, "container",
                        path="animation_scope", report=report)
    out["animation_scope"] = scope
    raw_slide_animation = raw.get("slide_animation")
    if scope == "slide":
        if raw_slide_animation is None:
            raw_slide_animation = {}
        if not isinstance(raw_slide_animation, dict):
            report.error("slide_animation", "slide_animation must be an object",
                         type(raw_slide_animation).__name__)
            return {}
        normalized_slide = normalize_animation_assignment(
            raw_slide_animation, path="slide_animation", report=report,
            allow_split=False, element=None)
        out["slide_animation"] = normalized_slide
        # Mutual exclusivity is a validation error, not a UI preference: a
        # slide-scope theme may not also carry per-container animation data.
        for index, container in enumerate(containers):
            if not isinstance(container, dict):
                continue
            anim = container.get("animation")
            if isinstance(anim, dict) and anim:
                report.error(
                    "animation_scope",
                    "a slide-scope theme cannot also carry per-container "
                    f"animation data (containers[{index}].animation)")
                return {}
            blocks = container.get("blocks")
            if isinstance(blocks, dict):
                for block_id, block in blocks.items():
                    if not isinstance(block, dict):
                        continue
                    banim = block.get("animation")
                    if isinstance(banim, dict) and banim:
                        report.error(
                            "animation_scope",
                            "a slide-scope theme cannot also carry "
                            "per-container animation data "
                            f"(containers[{index}].blocks.{block_id}.animation)")
                        return {}
    else:
        # A container-scope theme must not carry slide animation data. None
        # and an empty object are treated as absent (migration default).
        if raw_slide_animation not in (None, {}) and raw_slide_animation != "none":
            report.error(
                "slide_animation",
                "slide_animation is only allowed when animation_scope is "
                "slide")
            return {}

    # AN14: the inactive scope's animation data lives in one schema-owned
    # store. It is validated with the same grammar, never rendered, and the
    # active scope's data is not allowed to duplicate inside it.
    dormant = _validate_dormant_animations(
        raw.get("dormant_animations"), scope, report=report)
    if dormant:
        out["dormant_animations"] = dormant

    unknown = set(raw) - {
        "schema_version", "name", "label", "description", "author",
        "canvas", "motion", "containers", "groups", "animations", "slide",
        "animation_scope", "slide_animation", "dormant_animations",
    }
    if unknown:
        report.note("", "ignoring unknown top-level keys", sorted(unknown))
    return out


def _apply_nested_position_rule(groups: dict, containers: list,
                                report: "ThemeReport") -> None:
    """Q7b-2: no ancestor/descendant pair both with `positionDriver=="group"`."""
    try:
        from ui.widgets.theme_designer.container_geometry import group_tree
        _b, _t, _r, _roots, gtree = group_tree(containers)
    except Exception:
        return
    positioned = {k for k, v in groups.items()
                  if isinstance(v, dict)
                  and str(v.get("positionDriver") or "trunk") == "group"}
    members = {k: set(v or []) for k, v in gtree.items()}

    def ancestors_of(trunk):
        out = set()
        for g, mem in members.items():
            if g != trunk and trunk in mem:
                out.add(g)
        return out

    def descendants_of(trunk):
        out = set(members.get(trunk, set()))
        return {m for m in out if m in members and m != trunk}

    for trunk in sorted(positioned):
        anc = ancestors_of(trunk)
        desc = descendants_of(trunk)
        clash = (anc | desc) & positioned
        if clash:
            groups[trunk]["positionDriver"] = "trunk"
            report.warn(f"groups.{trunk}.positionDriver",
                        "nested own-position group; inner ignored",
                        "group", "trunk")


def normalize_theme(raw: Any, kind: Optional[str] = None,
                    name: Optional[str] = None) -> tuple[dict, ThemeReport]:
    """Migrate/validate any theme document into a complete v2 dict.

    Never mutates `raw` and never writes to disk. Returns (resolved, report);
    on a fatal error the resolved dict is a deep copy of SAFE_THEME.
    """
    report = ThemeReport()
    if not isinstance(raw, dict):
        report.theme = name or "?"
        report.error("", "theme root is not an object", type(raw).__name__)
        return _safe_copy(), report

    theme_name = name or raw.get("name") or "theme"
    report.theme = str(theme_name)
    version = raw.get("schema_version", 1)
    if isinstance(version, str) and _NUM_RE.match(version.strip()):
        version = int(float(version))
    if not isinstance(version, int) or isinstance(version, bool):
        report.warn("schema_version", "invalid schema version", version, 1)
        version = 1
    if version > SCHEMA_VERSION:
        report.error("schema_version", "future schema version", version)
        return _safe_copy(), report

    data = copy.deepcopy(raw)
    if version <= 1:
        from core.theme_migrate import migrate_v1_to_v2
        data = migrate_v1_to_v2(data, kind=kind, report=report)
    if version <= 2:
        from core.theme_migrate import migrate_v2_to_v3
        data = migrate_v2_to_v3(data, report=report)

    try:
        from core.theme_shared import resolve_shared
        resolve_shared(data, report=report)
    except Exception as exc:  # shared files must never break a theme
        logger.error("Shared theme resolution failed: %s", exc)
        report.warn("_shared", "shared file resolution failed", str(exc), "none")

    resolved = _validate_top(data, kind=kind, name=report.theme,
                             report=report)
    if not resolved:
        return _safe_copy(), report
    local = resolved.pop("_local_animations", {})
    _resolve_animation_refs(resolved, local, report)
    if not _check_slide_animation(resolved, report):
        return _safe_copy(), report
    return resolved, report


def _validate_dormant_animations(raw: Any, scope: str, *,
                                 report: ThemeReport) -> dict:
    """Validate the inactive scope's store (AN14).

    Only the inactive scope may be present: container scope may hold
    ``slide`` data, slide scope may hold ``container`` data keyed by
    container id. Storing active-scope data here is an error, so a theme can
    never carry the same phase in both places.
    """
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        report.error("dormant_animations",
                     "dormant_animations must be an object",
                     type(raw).__name__)
        return {}
    out: dict = {}
    extra = set(raw) - {"slide", "container"}
    if extra:
        report.note("dormant_animations",
                    "ignoring unknown dormant keys", sorted(extra))
    raw_slide = raw.get("slide")
    raw_container = raw.get("container")
    if scope == "slide":
        if raw_slide not in (None, {}, "none"):
            report.error(
                "dormant_animations.slide",
                "active scope data cannot be stored in dormant_animations")
        if raw_container is not None:
            if not isinstance(raw_container, dict):
                report.error("dormant_animations.container",
                             "dormant container animations must be an object",
                             type(raw_container).__name__)
            else:
                stored: dict = {}
                for cid, entry in raw_container.items():
                    path = f"dormant_animations.container.{cid}"
                    if not isinstance(entry, dict):
                        report.warn(path, "dormant container entry must be an "
                                    "object", type(entry).__name__, "ignored")
                        continue
                    item: dict = {}
                    if "animation" in entry:
                        anim = normalize_animation_assignment(
                            entry.get("animation"), path=f"{path}.animation",
                            report=report,
                            element=animation_elements.BORDER)
                        if anim:
                            item["animation"] = anim
                    blocks = entry.get("blocks")
                    if isinstance(blocks, dict):
                        text = blocks.get("text")
                        block = text.get("animation") \
                            if isinstance(text, dict) else None
                        if block is not None:
                            banim = normalize_animation_assignment(
                                block,
                                path=f"{path}.blocks.text.animation",
                                report=report,
                                element=animation_elements.TEXT)
                            if banim:
                                item["blocks"] = {
                                    "text": {"animation": banim}}
                    extra_entry = set(entry) - {"animation", "blocks"}
                    if extra_entry:
                        report.note(path, "ignoring unknown dormant "
                                    "container keys", sorted(extra_entry))
                    if item:
                        stored[str(cid)] = item
                if stored:
                    out["container"] = stored
    else:
        if raw_container not in (None, {}, "none"):
            report.error(
                "dormant_animations.container",
                "active scope data cannot be stored in dormant_animations")
        if raw_slide is not None:
            if not isinstance(raw_slide, dict):
                report.error("dormant_animations.slide",
                             "dormant slide animation must be an object",
                             type(raw_slide).__name__)
            else:
                normalized = normalize_animation_assignment(
                    raw_slide, path="dormant_animations.slide",
                    report=report, allow_split=False, element=None)
                if normalized:
                    out["slide"] = normalized
    return out


def animation_scope_edits(theme: dict, scope: str) -> list[tuple[tuple, Any]]:
    """Path edits that switch ``theme`` to ``scope`` with nothing lost.

    The active scope's data moves to ``dormant_animations`` and the inactive
    scope's data moves back into its active location. Returns edits for
    :meth:`ThemeDocument.set_many`, so a scope switch is one undo step.
    """
    if not isinstance(theme, dict):
        return []
    scope = "slide" if str(scope) == "slide" else "container"
    current = "slide" if str(theme.get("animation_scope")) == "slide" \
        else "container"
    if scope == current:
        return []
    containers = theme.get("containers")
    containers = containers if isinstance(containers, list) else []
    dormant = theme.get("dormant_animations")
    dormant = dormant if isinstance(dormant, dict) else {}
    edits: list[tuple[tuple, Any]] = []
    if scope == "slide":
        stored: dict = {}
        for index, container in enumerate(containers):
            if not isinstance(container, dict):
                continue
            cid = str(container.get("id", ""))
            item: dict = {}
            anim = container.get("animation")
            if isinstance(anim, dict) and anim:
                item["animation"] = copy.deepcopy(anim)
                edits.append((("containers", index, "animation"), None))
            blocks = container.get("blocks")
            block = blocks.get("text") if isinstance(blocks, dict) else None
            banim = block.get("animation") if isinstance(block, dict) else None
            if isinstance(banim, dict) and banim:
                item["blocks"] = {"text": {
                    "animation": copy.deepcopy(banim)}}
                edits.append((("containers", index, "blocks", "text",
                               "animation"), None))
            if item:
                stored[cid] = item
        edits.append((("dormant_animations",),
                      {"container": stored} if stored else None))
        slide = dormant.get("slide")
        if isinstance(slide, dict) and slide:
            edits.append((("slide_animation",), copy.deepcopy(slide)))
        else:
            edits.append((("slide_animation",), None))
        edits.append((("animation_scope",), "slide"))
    else:
        slide = theme.get("slide_animation")
        new_dormant = {"slide": copy.deepcopy(slide)} \
            if isinstance(slide, dict) and slide else None
        edits.append((("slide_animation",), None))
        stored = dormant.get("container")
        if isinstance(stored, dict):
            for index, container in enumerate(containers):
                if not isinstance(container, dict):
                    continue
                item = stored.get(str(container.get("id", "")))
                if not isinstance(item, dict):
                    continue
                anim = item.get("animation")
                if isinstance(anim, dict) and anim:
                    edits.append((("containers", index, "animation"),
                                  copy.deepcopy(anim)))
                blocks = item.get("blocks")
                block = blocks.get("text") if isinstance(blocks, dict) else None
                banim = block.get("animation") if isinstance(block, dict) \
                    else None
                if isinstance(banim, dict) and banim:
                    edits.append((("containers", index, "blocks", "text",
                                   "animation"), copy.deepcopy(banim)))
        edits.append((("dormant_animations",), new_dormant))
        edits.append((("animation_scope",), "container"))
    return edits


def _slide_slot_definitions(slot: Any):
    """Definition data behind one resolved slide slot, or None."""
    if not isinstance(slot, dict):
        return None
    stored = slot.get("definition")
    if isinstance(stored, dict):
        return stored
    typ = slot.get("type")
    if not typ:
        return None
    from core.animation_registry import definition_for
    definition = definition_for(str(typ))
    return definition


def _check_slide_animation(theme: dict, report: ThemeReport) -> bool:
    """Validate resolved slide slots (AN13) and dormant slide data (AN14).

    A slide slot must resolve to a definition that declares slide_eligible
    and uses unit whole. Anything else is a validation error, never a silent
    drop or a retargeted animation.
    """
    def check_assignment(slide: Any, path: str) -> bool:
        if not isinstance(slide, dict):
            return True
        for key in ("entry", "sustain", "out"):
            if key in slide and not check(slide.get(key),
                                          f"{path}.{key}"):
                return False
        transition = slide.get("transition")
        if isinstance(transition, dict):
            for key in ("in", "out"):
                if key in transition and not check(
                        transition.get(key), f"{path}.transition.{key}"):
                    return False
        return True

    def check(slot: Any, path: str) -> bool:
        if slot in (None, "", "none"):
            return True
        if not isinstance(slot, dict):
            report.error(path, "slide animation slot must be an object")
            return False
        definition = _slide_slot_definitions(slot)
        if definition is None:
            report.error(path, "slide animation is unknown", slot.get("type"))
            return False
        if isinstance(definition, dict):
            eligible = definition.get("slide_eligible") is True
            unit = definition.get("unit", "whole")
            typ = definition.get("id") or slot.get("type")
        else:
            eligible = bool(getattr(definition, "slide_eligible", False))
            unit = getattr(definition, "unit", "whole")
            typ = getattr(definition, "id", slot.get("type"))
        if not eligible:
            report.error(path, f"{typ} is not slide eligible")
            return False
        if unit != "whole":
            report.error(path, f"{typ} must use unit whole for slide scope",
                         unit)
            return False
        return True

    if theme.get("animation_scope") == "slide" \
            and not check_assignment(theme.get("slide_animation"),
                                     "slide_animation"):
        return False
    dormant = theme.get("dormant_animations")
    if isinstance(dormant, dict) and not check_assignment(
            dormant.get("slide"), "dormant_animations.slide"):
        return False
    return True


def _safe_copy() -> dict:
    return copy.deepcopy(SAFE_THEME)


# ─── Safe fallback (current fullscreen.json look) ───────────────────────────


def _safe_theme() -> dict:
    text = _text_defaults()
    text.update({
        "color": "#ffffff",
        "font_family": "'Nunito', sans-serif",
        "size": 80,
        "min_size": 60,
        "weight": 700,
        "line_height": 1.08,
        "letter_spacing": "-0.02em",
        "text_shadow": "none",
        "text_outline": "none",
        "text_transform": "original",
        "text_align": "center",
        "margin_bottom": 24,
        "verse_num": {
            "mode": "inline",
            "size": "0.6em",
            "weight": 700,
            "opacity": 0.7,
            "vertical_align": "top",
            "margin_right": "0.15em",
            "line_height": 1,
            "color": "#D4AF37",
            "font_family": "'Nunito', sans-serif",
        },
    })
    body = _body_defaults()
    return {
        "schema_version": SCHEMA_VERSION,
        "animation_scope": "container",
        "name": "SAFE_THEME",
        "label": "Safe fallback",
        "description": "Built-in fallback matching the shipped fullscreen theme.",
        "author": "RhemaCast",
        "canvas": {"width": 1920, "height": 1080,
                   "background": "transparent"},
        "motion": {"in_out": "sequential", "transition": "sequential",
                   "overlap_in_offset_ms": 200,
                   "sustain_when_cloaked": "pause"},
        "containers": [{
            "id": "main",
            "label": "Verse",
            "type": "verse",
            "slot": SLOT_DEFAULT,
            "show_verse_numbers": True,
            "layer": 10,
            "visible": True,
            "position": {"anchor": "top_left", "x": 60, "y": 40},
            "width": 1800,
            "height": 1000,
            "max_width": 1800,
            "max_height": None,
            "container_background": "transparent",
            "background": "transparent",
            "border": "none",
            "border_padding": 0,
            "border_radius": 0,
            "box_shadow": "none",
            "border_shadow": "none",
            "backdrop_filter": "none",
            "group_background": False,
            "group_padding": False,
            "group_padding_px": GROUP_PADDING_DEFAULT,
            "opacity": 1.0,
            "overflow": "hidden",
            "blocks": {
                "body": body,
                "text": text,
            },
        }],
        "animations": {},
    }


SAFE_THEME = _safe_theme()


def effective_visible(obj: Any) -> bool:
    """Effective visibility: absent/missing key means visible. Single shared
    truth for panels and the resolver. Accepts a container/block/group dict
    (reads its `visible`), or a raw `visible` scalar. A stored false (or
    0/"false"/"no") hides; anything else, incl. missing, shows."""
    if obj is None:
        return True
    if isinstance(obj, bool):
        return obj
    if isinstance(obj, dict):
        if "visible" not in obj:
            return True
        obj = obj.get("visible")
        if obj is None:
            return True
    if isinstance(obj, bool):
        return obj
    if isinstance(obj, str) and obj.strip().lower() in ("true", "false"):
        return obj.strip().lower() == "true"
    if isinstance(obj, (int, float)) and not isinstance(obj, bool):
        return obj != 0
    return True


def effective_opacity(obj: Any) -> float:
    """Effective opacity 0.0..1.0: absent key means 1.0; non-numeric means
    1.0; clamped. Shared by panels + resolver. Accepts a container/block/
    group dict (reads `opacity`) or a raw `opacity` scalar."""
    if obj is None:
        return 1.0
    if isinstance(obj, dict):
        if "opacity" not in obj or obj.get("opacity") is None:
            return 1.0
        obj = obj.get("opacity")
    if isinstance(obj, bool):
        return 1.0
    try:
        value = float(obj)
    except (TypeError, ValueError):
        return 1.0
    if value != value:  # NaN
        return 1.0
    return max(0.0, min(1.0, value))
