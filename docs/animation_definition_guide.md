# Animation definition guide

Anyone can add an animation. It is a small text file, not code: you describe
what should move, from and to, and the app does the moving. Nothing in a file
can run a program, so a theme you share can never run code on someone else's
computer.

The same format describes the animations that ship with RhemaCast and the ones
you write. If you can write Typewriter yourself, the format is complete.

## Where the file goes

Put `*.json` files in a folder named `animations` beside the `themes` folder
(the app's data directory). Every file is read at startup. A portable install
can point somewhere else with the `RHEMACAST_ANIMATIONS_DIR` environment
variable.

Name the file after the animation: `my_fade.json` holds the animation whose
`id` is `my_fade`. A user id may not be a built-in id: `fade_up` belongs to the
app, and replacing it would silently change every theme that uses it. Prefix
with your name or your theme's name instead (`kosher_fade`, `sunday_rise`).
If two of your files use the same id, both are skipped and the message names
both files.

A file with a mistake is skipped, and the app keeps running with the other
animations. The reason is written in the log with the file name, the field and
what is wrong, for example:

```
animations/my_fade.json: tracks[0].opacity: must be at most 1, got 2
```

## A first animation

```json
{
  "format": 1,
  "id": "fade_up",
  "label": "Fade Up",
  "help": "Fades in while rising a little into place.",
  "role": "in",
  "elements": ["text"],
  "unit": "whole",
  "params": {
    "duration_ms": {"default": 600},
    "easing": {"default": "ease-out"}
  },
  "tracks": [
    {"at": 0, "opacity": 0, "translate_y": 20},
    {"at": 100, "opacity": "base", "translate_y": 0}
  ]
}
```

`at` is a percentage of the animation: 0 is the start, 100 is the end. The
animation fades from invisible to the element's normal opacity while moving
up 20 pixels into place. `"base"` means "whatever the element's normal value
is".

## Every field

| Field | Required | What it is |
|---|---|---|
| `format` | yes | Always `1` for now. A file from a newer app version is refused, not half-read. |
| `id` | yes | Lowercase letters, digits, `_` and `-`, starting with a letter. It is the name the dropdown uses internally and the file name. |
| `label` | yes | The name people see, for example `Fade Up`. |
| `help` | yes | One plain sentence describing the animation. It becomes the tooltip. |
| `role` | yes | `in` (content arrives), `out` (content leaves) or `sustain` (content stays and loops). Entry and Transition in offer `in`, Exit and Transition out offer `out`, Sustain offers `sustain`. |
| `scope` | no | `container` (default; the animation acts on one container element) or `slide` (the whole slide; see `docs/SLIDE_WIDE_ANIMATIONS.md`). Files written before this field mean `container`. |
| `elements` | yes for container scope | A list with `text`, `border` or both. Text is the words; Border is the box around them. A `slide` definition declares no elements (absent or empty) and its `unit` must be `whole`. |
| `unit` | no | What is animated: `whole` (default), `line`, `word` or `letter`. You may let a parameter choose: `{"param": "reveal", "map": {"char": "letter", "word": "word"}}`. |
| `order` | no | `forward` (default) or `reverse`: which unit goes first. |
| `stagger_ms` | no | A gap between units, 0 to 2000. The whole animation still fits its Duration. |
| `params` | no | Overrides for the common parameters `duration_ms` and `easing`: `default`, `min`, `max`, `step`, `label`. |
| `custom` | no | Your own parameters (below). |
| `timing` | no | Alternative timing modes (below). |
| `tracks` | yes | What happens over time (below). At least two moments, the first at 0 and the last at 100. |
| `cursor` | no | A cursor part your animation can show (below). |

## Tracks and the primitives

A track is a list of moments. Each moment has `at` and any of these:

| Primitive | Value | What it does |
|---|---|---|
| `opacity` | 0 to 1, or `base` | Fades the element |
| `translate_x`, `translate_y` | a number (pixels) or `"50%"` | Moves it |
| `scale` | 0.01 to 4 | Grows or shrinks it from the centre |
| `rotate` | -1080 to 1080 | Turns it, in degrees |
| `blur` | 0 to 60, or `base` | Blurs it, in pixels |
| `reveal` | 0 to 1 | Reveals the content unit by unit (see `unit`) |
| `border` | 0 to 1 | Draws the border |

A moment needs no primitive: `{"at": 50}` is a pause that holds the values
around it. Moments must increase and the list must start at 0 and end at 100.

`reveal` is what makes a typewriter: the content is split into the declared
unit (letter, word, line) and each unit appears in turn as the progress goes
from 0 to 1. A cursor, if declared, follows the last revealed unit.

The units are `whole` (no split), `line`, `word` and `letter`. For `line`, the
spans are grouped by the line they actually land on after layout, and the lines
reveal in order. A rewrap in the middle of a run reflows the text but does not
regroup an animation already running: the groups are fixed when it starts.

## Your own parameters

`custom` is a list of parameters. Each one becomes a control in the Designer,
in the section you name.

```json
{
  "id": "reveal",
  "label": "Reveal",
  "type": "enum",
  "section": "Typewriter",
  "control": "chips",
  "default": "char",
  "options": [{"value": "char", "label": "Character"},
              {"value": "word", "label": "Word"}],
  "help": "Reveal one character or one word at a time."
}
```

| Key | Meaning |
|---|---|
| `id` | The stored name. Use `a.b` for a nested value such as `cursor.char`. |
| `label` | The row label. |
| `type` | `number`, `enum`, `bool`, `color`, `text`, `easing` or `keyframes`. |
| `default` | What a new animation starts with. |
| `min`, `max`, `step`, `unit` | For numbers: the range, the increment and the suffix. |
| `options` | For `enum`: `[{"value": ..., "label": ...}]`. |
| `max_length` | For text: the longest value. |
| `section` | The heading the row goes under, for example `Cursor`. |
| `control` | `chips`, `dropdown`, `number`, `toggle`, `color`, `text` or `timeline`. |
| `help` | One plain sentence, shown as the tooltip. |
| `visible_if` | Show only when another parameter matches: `{"param": "cursor.enabled", "equals": true}` or `{"param": "mode", "in": ["a", "b"]}`. |
| `advanced` | Hide behind the Advanced switch. |

A `keyframes` parameter is edited on the timeline instead of a row.

Colors may be a literal (`#ffd166`, `currentColor`) or an `@token` that names
a theme color from the shared palette. A token is resolved before the theme is
validated, so a cursor colour or a colour track follows the palette; an
unknown token keeps its name with a warning and then falls back to the
parameter's default.

## Timing modes

Some animations can be timed two ways. Declare them:

```json
"timing": [
  {"id": "duration", "label": "By duration"},
  {"id": "speed", "label": "By speed", "unit": "items/s",
   "param": "speed", "count": "units"}
]
```

`param` is the number the speed mode edits and `count` is what is counted
(`units`). `min`, `max`, `step` and `default` describe that number (the
Typewriter uses 1 to 200 items/s in steps of 1). You do not need to declare it
in `custom`: the Timing row owns it.

In the Designer, a definition with more than one mode gets a Timing chip row.
Duration mode edits the Duration and shows the speed as a derived value; Speed
mode edits the speed and shows the Duration as a derived value. Both derived
values are for the sample text of the selected container's content type and say
so ("about 1.4 s for the sample text"), with one quiet line that the real time
follows the slide's text length. Only one mode is ever the input, so the two
can never disagree. Switching mode keeps the sample time; switching Reveal in
speed mode recomputes the speed to keep it.

At play time, speed mode counts the units of the real text: total time is
units divided by speed. It is not capped by the 3000 ms Duration range.

## The cursor part

An animation that types can show a caret. Declare it with the parameters that
style it:

```json
"cursor": {"enabled_param": "cursor.enabled",
           "char_param": "cursor.char",
           "color_param": "cursor.color",
           "blink_param": "cursor.blink_ms",
           "hide_param": "cursor.hide_after_ms"}
```

The parameters themselves are normal `custom` entries (`cursor.enabled` as a
`bool`, `cursor.char` as `text`, and so on). A stored `cursor` value is either
`"none"`, a `"default"` marker, or an object with `char`, `color`, `blink_ms`
and `hide_after_ms`. The cursor is drawn after the last revealed unit and
blinks while it waits; `hide_after_ms` keeps it readable after the reveal ends.

## A typewriter, from scratch

```json
{
  "format": 1,
  "id": "typewriter",
  "label": "Typewriter",
  "help": "Reveal the text character by character, with an optional caret.",
  "role": "in",
  "elements": ["text"],
  "unit": {"param": "reveal", "map": {"char": "letter", "word": "word"}},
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
     "max_length": 2, "visible_if": {"param": "cursor.enabled", "equals": true},
     "help": "Glyph used as the caret."},
    {"id": "cursor.color", "label": "Color", "type": "color",
     "section": "Cursor", "control": "color", "default": "currentColor",
     "visible_if": {"param": "cursor.enabled", "equals": true},
     "help": "Caret colour; currentColor follows the text."},
    {"id": "cursor.blink_ms", "label": "Blink", "type": "number",
     "section": "Cursor", "control": "number", "default": 500,
     "min": 0, "max": 2000, "step": 50, "unit": "ms",
     "visible_if": {"param": "cursor.enabled", "equals": true},
     "help": "Blink period; 0 = steady."},
    {"id": "cursor.hide_after_ms", "label": "Hide after", "type": "number",
     "section": "Cursor", "control": "number", "default": 600,
     "min": 0, "max": 5000, "step": 50, "unit": "ms",
     "visible_if": {"param": "cursor.enabled", "equals": true},
     "help": "Keep the caret visible after typing ends."}
  ],
  "timing": [
    {"id": "duration", "label": "By duration"},
    {"id": "speed", "label": "By speed", "unit": "items/s",
     "param": "speed", "count": "units"}
  ],
  "cursor": {"enabled_param": "cursor.enabled",
             "char_param": "cursor.char",
             "color_param": "cursor.color",
             "blink_param": "cursor.blink_ms",
             "hide_param": "cursor.hide_after_ms"},
  "tracks": [{"at": 0, "reveal": 0}, {"at": 100, "reveal": 1}]
}
```

## A per-line reveal

```json
{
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
    "easing": {"default": "ease-out"}
  },
  "tracks": [
    {"at": 0, "opacity": 0, "translate_y": 12, "reveal": 0},
    {"at": 100, "opacity": "base", "translate_y": 0, "reveal": 1}
  ]
}
```

## Common mistakes

- `format` missing or not `1`: the file is refused.
- A track that starts at 10 or ends at 90: it must cover 0 to 100.
- Two moments with the same `at`, or a later one smaller: they must increase.
- `"opacity": "fade"`: only a number or `base`.
- A quoted expression such as `"alert(1)"` where a number belongs: it is
  rejected. There is no field that runs code.
- An enum `default` that is not one of its `options`.
- `min` bigger than `max`.
- A cursor parameter that is not declared in `custom`.
