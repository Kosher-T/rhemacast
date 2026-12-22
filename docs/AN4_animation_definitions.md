# AN4: Animation definitions

Branch `an4/animation-definitions` from `an3/animation-panel` (`78aa66e`),
the latest accepted branch. Read first: `docs/AN3_animation_panel.md`,
`docs/AN1_animation_elements.md`, `docs/AN2_parameter_help.md`,
`ui/theme_kit/parameter_help.py`.

## The question: if a user implemented Typewriter themselves, what would they need?

Typewriter today is not data. `core/animation_registry.py` declares its
parameters, but the renderer has a `type === "typewriter"` branch
(`display/display.js:3402`) calling `_playTypewriter` (3265), and the UI has a
typewriter block with cursor rows (`ui/theme_kit/animation_phase.py`). A user
cannot add that.

| Need | Exists today? | Delivered by AN4 |
|---|---|---|
| Animate per letter, word, line or the whole content | The typewriter splits letters/words; the split feature splits lines/words, but it is separate from phase animations | Yes: a definition declares `unit` (whole, line, word, letter), fixed or chosen by a parameter |
| Declare elements and phases it suits | Yes: `core/animation_elements.py` compatibility map, `AnimationSpec.role` (AN3) | Yes: `elements` and `role` fields in a definition |
| Declare its own parameters and their UI control | Mostly: `ParamSpec` drives `ParamForm`; the card hardcodes the typewriter cursor block | Yes: `params` (common) and `custom` (id, label, help, type, range/options, default, unit, control, section, visible_if) |
| Override or tune common parameters | Partly: `duration_range` is passed by the panel; no per-definition default/step | Yes: `params.duration_ms` / `params.easing` may override default, min, max and step |
| Alternative timing (items per second) | No | Yes: `timing` modes with one source of truth and a derived readout |
| A cursor part it can show, hide and style | Only through the typewriter branch and its rows | Yes: a `cursor` part declared by the definition, with fields and defaults; the existing Typewriter controls stay |
| Plain-language help per parameter | Yes: `ParamSpec.help` feeds the AN2 catalog | Yes: `help` on the definition and every parameter |
| Clear errors when a definition is wrong | Only for the built-in registry (a duplicate type raises) | Yes: file, field and reason per issue; a bad file is skipped, never fatal |
| Stagger across units | Hardcoded in split (`stagger_ms`) | Yes: `stagger_ms` on a definition, applied first unit to last |
| Reference theme tokens | Colors are validated but not token-resolved in animations | Room only: a `@token` string is accepted where a color is, and resolved from the theme palette when the track is built; documented |
| Speed as a parameter | No | Yes: the Timing mode `speed` reads the unit count |
| Store a user animation portably in a theme | No | Yes: a user definition is inlined into the slot on save/normalize, so the theme travels without the file |

Also hit by a real author, and added: an id and format version (so a file can
be refused with a reason), a required label (the dropdown name), an optional
description, unit ordering, a per-definition stagger cap, and a "derived"
readout that is read-only.

## The format

One JSON object per animation, in a file named after its id
(`fade_up.json`). Small on purpose: a non-programmer edits a text file.

```json
{
  "format": 1,
  "id": "fade_up",
  "label": "Fade Up",
  "help": "Fades in while rising a little into place.",
  "role": "in",
  "elements": ["text"],
  "unit": "whole",
  "stagger_ms": 0,
  "params": {
    "duration_ms": {"default": 600, "min": 0, "max": 3000, "step": 50},
    "easing": {"default": "ease-out"}
  },
  "tracks": [
    {"at": 0, "opacity": 0, "translate_y": 20},
    {"at": 100, "opacity": "base", "translate_y": 0}
  ]
}
```

Typewriter, the reference:

```json
{
  "format": 1,
  "id": "typewriter",
  "label": "Typewriter",
  "help": "Reveal the text character by character, with an optional caret.",
  "role": "in",
  "elements": ["text"],
  "unit": {"param": "reveal", "map": {"char": "letter", "word": "word"}},
  "tracks": [
    {"at": 0, "reveal": 0},
    {"at": 100, "reveal": 1}
  ],
  "params": {
    "duration_ms": {"default": 900},
    "easing": {"default": "linear"}
  },
  "custom": [
    {"id": "reveal", "label": "Reveal", "type": "enum", "section": "Typewriter",
     "control": "chips", "default": "char",
     "options": [{"value": "char", "label": "Character"},
                {"value": "word", "label": "Word"}],
     "help": "Reveal one character or one word at a time."},
    {"id": "cursor.enabled", "label": "Cursor", "type": "bool",
     "section": "Cursor", "control": "chips", "default": true,
     "help": "Show a caret while typing."},
    {"id": "cursor.char", "label": "Character", "type": "text",
     "section": "Cursor", "control": "text", "default": "\u258c",
     "max_length": 2, "visible_if": {"param": "cursor.enabled"},
     "help": "Glyph used as the caret."},
    {"id": "cursor.color", "label": "Color", "type": "color",
     "section": "Cursor", "control": "color", "default": "currentColor",
     "visible_if": {"param": "cursor.enabled"},
     "help": "Caret colour; currentColor follows the text."},
    {"id": "cursor.blink_ms", "label": "Blink", "type": "number",
     "section": "Cursor", "control": "number", "default": 500,
     "min": 0, "max": 2000, "step": 50, "unit": "ms",
     "visible_if": {"param": "cursor.enabled"},
     "help": "Blink period; 0 = steady."},
    {"id": "cursor.hide_after_ms", "label": "Hide after", "type": "number",
     "section": "Cursor", "control": "number", "default": 600,
     "min": 0, "max": 5000, "step": 50, "unit": "ms",
     "visible_if": {"param": "cursor.enabled"},
     "help": "Keep the caret visible after typing ends."}
  ],
  "timing": [
    {"id": "duration", "label": "By duration"},
    {"id": "speed", "label": "By speed", "unit": "items/s",
     "param": "speed", "count": "units"}
  ],
  "cursor": {"enabled_param": "cursor.enabled", "char_param": "cursor.char",
             "color_param": "cursor.color", "blink_param": "cursor.blink_ms"}
}
```

### Fields

| Field | Required | Meaning |
|---|---|---|
| `format` | yes | Integer, currently 1. A newer file is refused with a message, never half-read. |
| `id` | yes | Lowercase letters, digits, `_`, `-`; the dropdown key and file name. |
| `label` | yes | The name in the dropdown. |
| `help` | yes | One plain sentence shown as the animation's tooltip. |
| `role` | yes | `in`, `out` or `sustain` (AN3). |
| `elements` | yes | Any of `text`, `border` (AN1). |
| `unit` | no | `whole` (default), `line`, `word`, `letter`, or `{param, map}` to let a parameter choose. |
| `order` | no | `forward` (default) or `reverse`: which unit is first. |
| `stagger_ms` | no | Gap between units, 0 to 2000. The whole run still fits Duration. |
| `params` | no | Overrides for the common parameters: `duration_ms` and `easing`, each with `default`, `min`, `max`, `step`, `label`. |
| `custom` | no | The animation's own parameters (below). |
| `timing` | no | Alternative timing modes (below). |
| `tracks` | yes | What the animation does over time (below). One track list, 0 to 100. |
| `cursor` | no | The cursor part (below). |

### Custom parameters

`id` (`a.b` for a nested value such as `cursor.char`), `label`, `type`
(`number`, `enum`, `bool`, `color`, `text`, `easing`), `default`, `min`, `max`,
`step`, `unit`, `options` (`[{value, label}]`), `max_length`, `section`,
`control` (`chips`, `dropdown`, `number`, `toggle`, `color`, `text`), `help`,
and `visible_if` (`{param, equals}` or `{param, in}`). Unknown keys are an
error, not silently kept.

### Timing modes

`timing` is a list of `{id, label}` plus, for a derived mode, `param` (the
number it edits), `count` (what is counted: `units`) and `unit` (the readout
unit, `items/s`). The first entry is the default source of truth. The other
readouts are computed and read-only: duration = units / speed in speed mode,
speed = units / duration in duration mode. Switching mode keeps the effective
timing.

### The primitive vocabulary

A track is a list of keyed moments from 0 to 100. A moment may carry:

| Primitive | Values | Meaning |
|---|---|---|
| `opacity` | 0 to 1, or `base` | the element's opacity |
| `translate_x`, `translate_y` | number (px), percent string | offset |
| `scale` | 0.01 to 4 | scale from the centre |
| `rotate` | -1080 to 1080 | degrees |
| `blur` | 0 to 60 px, or `base` | blur |
| `reveal` | 0 to 1 | progress of the unit reveal (letter, word or line) |
| `border` | 0 to 1 | border draw progress |

Property tracks (`opacity`, translate, scale, rotate, blur, border) are played
by WAAPI with the definition's easing. `reveal` is played by the reveal
primitive: the content is split into the declared unit and each unit becomes
visible at its share of the progress, in `order`. A cursor part, if declared,
follows the revealed unit.

Units: `whole` (no split), `line`, `word`, `letter`. The split feature
(`animation.split`, which may give the first and rest units different
animations) is a separate existing feature and keeps working.

### Validation

`core/animation_definitions.py` parses every file and returns
`(definitions, issues)`. An issue has `file`, `field` and `message`. A file
with any error is skipped as a whole. Unknown top-level keys, unknown
primitives, a track that does not start at 0 and end at 100, out-of-range
values, a script-like string where a number belongs, a wrong `format`, a
duplicate id (the user file wins and the built-in of that id is replaced, with a
note) and bad ids are all errors. Nothing is ever executed: there is no field
that takes code, and strings are validated as numbers, enums, colors or text.

### Where definitions live, and how a theme carries them

- Built-ins: `core/animation_builtins.py`, loaded by the same parser.
- User files: `animations/` beside `themes/` (the app's data directory),
  overridable with `RHEMACAST_ANIMATIONS_DIR` for tests and portable installs.
  Every `*.json` file is read.
- A theme that uses a built-in stores only its type. A theme that uses a user
  definition gets the definition inlined into the slot (under `definition`),
  because a file on one computer is not part of the theme and the theme must
  open on another. A missing or invalid definition leaves the slot unplayed,
  shows a notice and keeps the stored data.
- Format mismatch: the slot keeps `definition` but does not play; the designer
  says why.

## What AN4 builds now, and what it leaves room for

Built now: the format and parser in `core/animation_definitions.py`, the
built-in definitions, the registry generated from them, the user folder and its
error list, portability by inlining, the timing mode data, the cursor part
data, the generic reveal/unit primitive, generic track frames in both
renderers, the Typewriter card's cursor block driven by the cursor part, and
the author guide.

Left as room: theme design-token references in animation colors (the parser
accepts an `@token` string and the guide documents it, but the renderer
resolves only literal colors today), new primitive kinds (for example clip or
motion path) beyond the table above, and a definition editor UI. Adding a
primitive is app work: one entry in the renderer switch and one line in the
validator.
