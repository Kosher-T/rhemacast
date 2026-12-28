"""The built-in animations, written as data in the same format users get.

Loaded by ``core.animation_definitions`` through the same parser as a file in
``animations/``. The registry, the renderer and the UI read the result; there
is no per-animation Python branch here.

Keep this file in sync with docs/animation_definition_guide.md. A test parses
every entry and checks the round trip.
"""

from __future__ import annotations

__all__ = ["BUILTIN_DEFINITIONS"]


def _preset(animation_id: str, label: str, help_text: str, role: str,
            elements: list[str], tracks: list[dict],
            slide_eligible: bool = False) -> dict:
    return {
        "format": 1,
        "id": animation_id,
        "label": label,
        "help": help_text,
        "role": role,
        "scope": "container",
        "slide_eligible": slide_eligible,
        "elements": elements,
        "unit": "whole",
        "params": {
            "duration_ms": {"default": 600},
            "easing": {"default": "ease-out"},
        },
        "tracks": tracks,
    }


_PRESETS = [
    _preset("fade_in", "Fade In", "Fades in from invisible to fully visible.",
            "in", ["text", "border"],
            [{"at": 0, "opacity": 0}, {"at": 100, "opacity": "base"}],
            slide_eligible=True),
    _preset("fade_out", "Fade Out", "Fades out from visible to invisible.",
            "out", ["text", "border"],
            [{"at": 0, "opacity": "base"}, {"at": 100, "opacity": 0}],
            slide_eligible=True),
    _preset("fade_up", "Fade Up", "Fades in while rising a little into place.",
            "in", ["text"],
            [{"at": 0, "opacity": 0, "translate_y": 20},
             {"at": 100, "opacity": "base", "translate_y": 0}]),
    _preset("fade_down", "Fade Down",
            "Fades out while dropping a little away.", "out", ["text"],
            [{"at": 0, "opacity": "base", "translate_y": 0},
             {"at": 100, "opacity": 0, "translate_y": 20}]),
    _preset("scale_up", "Scale Up",
            "Fades in while growing from the centre.", "in",
            ["text", "border"],
            [{"at": 0, "opacity": 0, "scale": 0.85},
             {"at": 100, "opacity": "base", "scale": 1}],
            slide_eligible=True),
    _preset("scale_down", "Scale Down",
            "Fades out while shrinking to the centre.", "out",
            ["text", "border"],
            [{"at": 0, "opacity": "base", "scale": 1},
             {"at": 100, "opacity": 0, "scale": 0.85}],
            slide_eligible=True),
    _preset("slide_up", "Slide Up", "Slides up into place.", "in", ["text"],
            [{"at": 0, "translate_y": "100%"},
             {"at": 100, "translate_y": 0}]),
    _preset("slide_down", "Slide Down", "Slides down out of place.", "out",
            ["text"],
            [{"at": 0, "translate_y": 0},
             {"at": 100, "translate_y": "100%"}]),
]

_TYPEWRITER = {
    "format": 1,
    "id": "typewriter",
    "label": "Typewriter",
    "help": "Reveal the text character by character, with an optional caret.",
    "role": "in",
    "scope": "container",
    "slide_eligible": False,
    "elements": ["text"],
    "unit": {"param": "reveal", "map": {"char": "letter", "word": "word"}},
    "order": "forward",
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
         "max_length": 2, "visible_if": {"param": "cursor.enabled", "equals": True},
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

_CUSTOM = {
    "format": 1,
    "id": "custom",
    "label": "Custom",
    "help": "You set your own start, middle and end steps on the timeline.",
    "role": "in",
    "scope": "container",
    "slide_eligible": False,
    "elements": ["text", "border"],
    "unit": "whole",
    "params": {
        "duration_ms": {"default": 600},
        "easing": {"default": "ease-out"},
    },
    "custom": [
        {"id": "keyframes", "label": "Keyframes", "type": "keyframes",
         "control": "timeline", "advanced": True,
         "help": "The start, middle and end steps, edited on the timeline "
                 "below."},
    ],
    "tracks": [{"at": 0, "opacity": 0}, {"at": 100, "opacity": "base"}],
}

#: Direction values the old border.draw track validated, kept verbatim:
#: the conversions and the renderer parser already speak this dialect.
_BORDER_DIRECTIONS = [
    {"value": "clockwise", "label": "Clockwise"},
    {"value": "counterclockwise", "label": "Counterclockwise"},
    {"value": "start:top", "label": "Start top"},
    {"value": "start:right", "label": "Start right"},
    {"value": "start:bottom", "label": "Start bottom"},
    {"value": "start:left", "label": "Start left"},
    {"value": "start:top counterclockwise",
     "label": "Start top, counterclockwise"},
    {"value": "start:right counterclockwise",
     "label": "Start right, counterclockwise"},
    {"value": "start:bottom counterclockwise",
     "label": "Start bottom, counterclockwise"},
    {"value": "start:left counterclockwise",
     "label": "Start left, counterclockwise"},
]


def _border_draw(animation_id: str, label: str, help_text: str, role: str,
                 border_from: float, border_to: float) -> dict:
    """Border draw as a definition: the AN4 form of the old track.

    Role is structural (see docs/AN9_border_unify.md item 0): the IN
    definition draws from nothing to the full ring, the OUT definition
    erases it. From/To stay parameters so converted tracks carry their
    exact values.
    """
    return {
        "format": 1,
        "id": animation_id,
        "label": label,
        "help": help_text,
        "role": role,
        "scope": "container",
        "slide_eligible": False,
        "elements": ["border"],
        "unit": "whole",
        "params": {
            "duration_ms": {"default": 600},
            "easing": {"default": "ease-out"},
        },
        "custom": [
            {"id": "direction", "label": "Direction", "type": "enum",
             "default": "clockwise", "options": _BORDER_DIRECTIONS,
             "help": "Where the drawn line starts and which way it "
                     "goes around the box."},
            {"id": "from", "label": "From", "type": "number",
             "default": border_from, "min": 0, "max": 1, "step": 0.05,
             "help": "How much of the border is drawn when it starts. "
                     "0 is nothing drawn."},
            {"id": "to", "label": "To", "type": "number",
             "default": border_to, "min": 0, "max": 1, "step": 0.05,
             "help": "How much is drawn when it ends. Below 1 leaves "
                     "part of the border undrawn."},
        ],
        "tracks": [{"at": 0, "border": border_from},
                   {"at": 100, "border": border_to}],
    }


_BORDER_DRAW_IN = _border_draw(
    "border_draw_in", "Border Draw In",
    "Draws the border around the box from nothing to the full ring.",
    "in", 0, 1)
_BORDER_DRAW_OUT = _border_draw(
    "border_draw_out", "Border Draw Out",
    "Erases the border around the box from the full ring to nothing.",
    "out", 1, 0)

BUILTIN_DEFINITIONS = tuple(_PRESETS) + (_TYPEWRITER, _CUSTOM,
                                         _BORDER_DRAW_IN, _BORDER_DRAW_OUT)
