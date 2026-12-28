# AN12 item 0: Typewriter special-casing audit

Research only. No code changed. Line numbers are for the tree at the start
of AN12 (`stt1/parakeet-switch` tip plus the AN10 base). Renderer line
numbers cite `display/display.js`; the embedded copy in
`ui/widgets/display_view.py` carries the same code at higher offsets.

## How Typewriter loads today

- The definition is data: `_TYPEWRITER` in `core/animation_builtins.py:68`
  to `:121` (id, label, role `in`, elements `["text"]`, unit map
  `char -> letter`, `word -> word`, params `duration_ms` 900 and easing
  `linear`, six custom params, two timing entries, a cursor part naming
  five params, tracks `reveal 0` at 0 and `reveal 1` at 100).
- `core/animation_definitions.py` parses built-ins and user files with the
  one parser: `builtin_data()` at `:167`, `parse_definition()` at `:493`,
  user files from `animations/` beside `themes/` (`user_directory()`
  `:159`, `load_definitions()` `:201`). A user file may not reuse a
  built-in id (`load_definitions()` `:233`).
- `core/animation_registry.py` turns the definition into ParamSpecs
  (`_animation_spec()` `:187`) and the renderer motion data
  (`renderer_definitions()` `:313`, `Definition.motion_data()` in
  `core/animation_definitions.py:131`). `display/animation_defaults.js`
  is generated from that (`js_constants()` `:350`).
- Role filtering is generic: `role_fits()` (`animation_registry.py:250`)
  and the renderer check in `_playElementAnimation`
  (`display.js:3479`). Element offers come from
  `core/animation_elements.py` (`slot_animations_for()` `:130`,
  `supports()` `:142`, which falls back to `definition.elements` for ids
  not in the static table).
- Theme slots validate through `spec.cursor` / `spec.timing` in
  `core/theme_schema.py:1223` and `:1227`, never through the type name.

## Verdict on type-name branches

There is no production branch keyed on the type name. A grep for the
literal type id across `core/`, `ui/` and `display/` outside the
definition itself finds only:

| Place | What it is |
|---|---|
| `core/animation_elements.py:102` | One row of the static `ANIMATION_ELEMENTS` table (`"typewriter": (TEXT,)`), plus its row in the table comment at `:18`. Every built-in has such a row; the definition's own `elements` already say the same thing, and `supports()` already falls back to the definition for ids missing from the table. |
| `ui/theme_kit/parameter_help.py:279` to `:292` | Six `HELP` entries for its params. `lookup()` (`:469`) asks the registry first, so these entries are shadowed by the ParamSpec help carried in the definition and never shown. |
| `ui/theme_kit/parameter_help.py:355` | Option lines for the `reveal` chips (char/word). These are read by `options()` and do show. |
| `display/animation_defaults.js:3` | Generated data (id in `types`, `roles`, `definitions`). Not code. |
| `core/theme_catalog.py:8`, `:80` | Docstring examples about theme file ids (`default_typewriter`). Unrelated to animation playback. |

Tests, `tools/` and `dev/` mention the id often; they are not production
paths and are not counted here.

## Fixed vocabulary a user definition must match

These are not branches on the type name, but they are places where the
format only works if a definition uses exact names. A renamed copy of the
definition with a different id plays identically today only when it keeps
all of them:

1. The `reveal` primitive. `_playElementAnimation` dispatches on
   `_definitionHas(definition, "reveal")` (`display.js:3486`) and refuses
   the `out` phase and outlined text there. `_splitBlocked` (`:2524`)
   also blocks split text when a slot reveals.
2. The reveal player itself (`_playReveal`, `:3346`): char/word
   segmentation in `_revealSegments` (`:3205`, whitespace rides with the
   previous segment), line grouping by `offsetTop` in `_revealGroups`
   (`:3321`), reverse order support, and the cursor placed after the
   last shown span. The `line` unit is reachable only when a definition
   maps a param value to `line` (the built-in map has no `line` entry;
   AN5 drove it with an embedded slot definition, `unit: "line"`).
3. Speed timing by literal mode id. `_revealTotal` (`:3309`) checks
   `def.timing_mode === "speed"` and reads `def.speed`. The mode id and
   the slot key are strings a definition chooses in its `timing` list,
   and the Python side writes them too: schema
   (`theme_schema.py:1227` always writes the key `speed`), phase card
   (`_stored_speed()` / `_speed_fields()` in
   `ui/theme_kit/animation_phase.py:654` and `:738` read and write
   `speed`). A definition whose timing entry id is not `speed`, or whose
   param is not named `speed`, gets no speed timing anywhere. The card
   side is generic over the entry that has a `param`
   (`_speed_entry()`, `:690`); the renderer and schema are not.
4. Cursor leaf names. The renderer reads slot cursor keys `char`,
   `color`, `blink_ms`, `hide_after_ms` directly (`_revealCursor`,
   `:3294`; blink at `:3426`; hide at `:3408`). The schema builds that
   dict from params named `cursor.<leaf>` (`_validate_cursor`,
   `theme_schema.py:1102`), so a definition must name its params
   `cursor.char` etc. The definition's own `cursor` block
   (`animation_builtins.py:115`) naming the params is not consumed by
   the renderer or the schema; the card only tests `spec.cursor` for
   truthiness (`animation_phase.py:1013`).
5. One global cursor default set. `cursor_defaults()`
   (`animation_registry.py:261`) returns the cursor params of the first
   spec that declares any, and `default_definition()` (`:298`) uses that
   global set for every definition with a cursor part. With one cursor
   definition this is invisible; a second user cursor definition with
   different defaults would silently inherit the first one's.
6. Reveal fallbacks. `runtime_defaults()` carries `reveal_duration_ms`
   (from `_reveal_default()`, `:321`, the first definition whose tracks
   use `reveal`) and a fixed `reveal_easing` of `linear`. Fallback data,
   not a playback branch.

Conclusion for item 2: the playback path is already definition-driven.
What remains typewriter-specific outside the definition data is the
static elements row and the help catalog entries, plus the literal
`speed` mode coupling in (3), which item 2 removes. Item (5) is a latent
format limitation recorded here, not changed in AN12.

## Cursor controls: duplication confirmed

The AN3 flag is correct. Both copies are on screen at once for an inline
Typewriter slot, below the same card:

- Copy A, the card chip row and fields, built in
  `ui/theme_kit/animation_phase.py:357` to `:415`: a `Cursor`
  ChipSelect (Default / None / Custom, `:363`), then Char, Color, Blink
  and Hide rows shown only in Custom mode. Synced by
  `_sync_cursor_part()` (`:1006`), written by `_on_cursor_changed()`
  (`:1044`) and `_set_cursor_field()` (`:1054`). Visible when the spec
  declares a cursor part and `cursor_part` is on (`:1015`); the panel
  passes the default True.
- Copy B, the ParamForm CURSOR section: the panel attaches a ParamForm
  under the card (`ui/widgets/theme_designer/animation_panel.py:1166`)
  excluding only `CARD_OWNED_PARAMS` (`:81`, duration/easing/keyframes),
  so the form renders `cursor.enabled`, `cursor.char`, `cursor.color`,
  `cursor.blink_ms` and `cursor.hide_after_ms` under the definition's
  `Cursor` section heading (`ui/widgets/theme_designer/param_form.py:89`
  writes, `:236` cursor handling). Both edit the same slot `cursor`
  dict, through different shapes: the card writes `"none"`, absent, or a
  dict; the form's enabled switch maps false to `"none"` and true to a
  dict of registry defaults.

One inconsistency found while confirming: the card's Hide field steps by
100 (`animation_phase.py:407`) while the definition declares step 50
(`animation_builtins.py:105`). The card's Blink and the definition agree
on 50.

The Reveal param (section Typewriter) exists only in copy B now; the
card shows the animation label as a title (`animation_phase.py:1014`)
but has no reveal row. AN3's older wording about a duplicated Reveal row
no longer applies.

Neither copy is removed by AN12. The existing KOSHER item "Typewriter
cursor controls appear twice" (`docs/KOSHER_DECIDES.md:37`) stays open,
with an AN12 confirmation line added.

## Sample Duration persistence (AN5 flag)

Where the stored Duration in a speed-timed slot comes from:

- Read: the card shows `duration_ms` if stored, else the spec default
  (`_duration_shown()`, `animation_phase.py:641`). The schema always
  stores both `duration_ms` (required, coerced)
  (`theme_schema.py:1180`) and `speed` (`:1227`).
- Written: editing Speed writes `speed` plus a sample-derived
  `duration_ms` (`_speed_fields()`, `:738`); switching mode writes the
  converted pair (`_on_timing_mode_changed()`, `:716`). The sample unit
  count comes from `_sample_units()` (`:668`): the container type's
  sample text (`animation_panel.py:868`, `:908`), counted per the
  current unit (exact for letter/word/whole, an estimate for line).
  `_snap_duration()` (`:841`) clamps to
  `ANIMATION_DURATION_MAX_MS` = 3000 (`core/constants.py:259`), so the
  stored sample Duration saturates at the cap while real playback does
  not.
- Used: in speed mode the card disables the Duration row and shows the
  derived value with an "about N s for the sample text" readout
  (`_sync_timing()`, `:791`). The renderer ignores `duration_ms` in
  speed mode and recomputes from the real text (`_revealTotal`,
  `display.js:3309`), past the 3000 ms cap when the text is long. In
  duration mode the stored Duration is the playback time, so the
  sample-derived value becomes real again on switching back, which is
  the conversion the mode switch performs on purpose.
- Renderer previews that cannot measure (the AN7 sandbox steps) read
  `_phaseDuration`, which honours a played total when present
  (`display.js:3531`).

So the stored Duration in speed mode is a sample-derived snapshot: shown
while editing, ignored by playback, and adopted when the operator
switches back to duration mode. Whether switching back should adopt the
sample-derived value or the last real-text duration is the open AN5
question, already filed as "Speed mode keeps a sample Duration in the
slot" (`docs/KOSHER_DECIDES.md:182`, recommendation recorded, ruled
open). AN12 does not change the behaviour; a confirmation line is added
to that item.
