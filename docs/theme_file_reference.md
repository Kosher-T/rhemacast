# RhemaCast Theme File Property Reference

**Schema version:** 3
**Authoritative code:** `core/theme_schema.py`
**Shared-file resolver:** `core/theme_shared.py`
**Renderer:** `display/display.js` and `ui/widgets/display_view.py`

This is the exhaustive key-by-key catalog of a RhemaCast theme JSON. It covers
the top-level document, canvas, animation library, containers, every block, and
the `themes/_shared/` reference files. `docs/theme_schema_v2.md` explains the
design and rationale; this file is the lookup table for implementing Lite and
Theme Designer.

> **Maintenance contract.** Any change that adds, removes, renames, changes the
> default of, or changes the validation of a theme property must update this
> file in the same change. A property that exists in `core/theme_schema.py` but
> not here is a documentation bug.

## Notation

- `px` means a JSON number or a string such as `"24px"`.
- `%` means a string such as `"50%"`; percentages resolve against the design
  canvas unless a row says otherwise.
- `em` means a string such as `"0.15em"`.
- Colors accept a named CSS color from the schema allowlist, hex
  (`#rgb`, `#rgba`, `#rrggbb`, `#rrggbbaa`), `rgb()/rgba()`, `hsl()/hsla()`,
  and `inherit` where noted. `@name` is a palette token.
- A **paint** is a color, `transparent`, `none`, or a validated
  `linear-gradient(...)` / `radial-gradient(...)`. Gradient stops are stored
  in **ascending position order**: a stop listed before an earlier one is
  clamped to that earlier position by every renderer (CSS Images 3 §3.4.1), so
  a descending pair paints as a hard edge. Two stops may share a position —
  that is a deliberate hard stop, and the order they are listed in decides
  which colour wins on each side. The Designer's gradient editor emits stops
  sorted this way for that reason; hand-written files should follow.
- A **length** is a number (px) or a string with an allowed unit.
- Unknown keys are ignored and reported as notes; the resolved theme contains
  only documented properties.

## 1. Theme document top level

| Property | Type | Default | Rules |
|---|---|---|---|
| `schema_version` | integer | `1` when absent | Current version is `3`. Absent or `1` runs v1 migration; version `2` migrates additively to `3` with `animation_scope: "container"`. A value above `3` is fatal and returns `SAFE_THEME`. Numeric strings are accepted. |
| `name` | string | filename stem | Max 64. Must match `^[A-Za-z0-9][A-Za-z0-9 _.\-]{0,63}$`. Loader supplies the filename stem when the key is absent. |
| `label` | string | prettified filename stem | Max 120. Human-facing theme name — this is the text every picker shows, and the Theme Designer's editable name field. Editing it never renames the file. Empty or absent falls back to the filename stem with `_`/`-` split into words and each word capitalised (`default_typewriter` → `Default Typewriter`). Duplicate labels stay legal; pickers add the ID in muted text to disambiguate. |
| `description` | string | `""` | Max 500. Optional one-line blurb shown under the label in the Theme Designer's picker (truncated, never wrapped). |
| `author` | string | `""` | Max 120. |
| `canvas` | object | see §2 | Design surface and background. |
| `motion` | object | see §3.4 | Out/In ordering, transition ordering, overlap offset and sustain-while-cloaked policy. Unknown keys are noted and dropped. |
| `containers` | array | `[{"id":"main","type":"none"}]` | 1–16 containers. An object map is repaired to an array. More than 16 are truncated. Duplicate IDs get an `_index` suffix. |
| `animations` | object | `{}` | Named animation definition library; see §3. Definitions are validated here and referenced by name from slots. |
| `slide` | object | absent | Freeform presentation switches; see §1.2. |
| `animation_scope` | enum | `container` | `container` or `slide`. The theme uses one animation scope: `containers[].animation` and `containers[].blocks.text.animation` for container scope, or `slide_animation` for slide scope. A hand-written theme with active data for both scopes is rejected. |
| `slide_animation` | object | absent or `{}` | Slide-scope animation assignment (`entry`, `sustain`, `out`, `transition.in`, `transition.out`). Allowed only when `animation_scope` is `slide`. Every slot must resolve to a definition with `slide_eligible: true` and unit `whole`. |
| `dormant_animations` | object | absent | Inactive-scope animation data owned by the schema and Designer scope switch. Validated with the same animation grammar, never rendered. Under `container` scope it may hold `slide` (a slide animation assignment); under `slide` scope it may hold `container` (an object keyed by container id, each with optional `animation` and `blocks.text.animation`). Storing active-scope data here is an error. |
| `sort_order` | number | absent | Authoring-only ordering hint for pickers and the Theme Designer dropdown. Numeric strings are accepted; anything else is ignored. Lower values lead, and themes that define it sort ahead of themes that do not — those fall back to A→Z by resolved `label` (case-insensitive), then by ID. Read from the raw document and **not** part of the resolved theme, so it survives a designer save without affecting rendering. |

Any other top-level key is dropped from the resolved theme and reported as a
note. Save/round-trip the **raw** document if the designer must preserve
authoring-only metadata.

### 1.1 Identity, label and filename

- **ID** — the filename stem (`default_typewriter.json` → `default_typewriter`). It is permanent: it is the dropdown value, the settings key, and what every other module stores. Nothing in the app renames a theme file.
- **`name`** — the v2 document key that must match the stem; the loader supplies the stem when absent.
- **`label`** — display only. Editing it changes what the operator reads, never the ID or the path.

### 1.2 `slide`

| Property | Type | Default | Rules |
|---|---|---|---|
| `show_title` | boolean | `true` | Only meaningful for freeform themes. Read by `theme_show_title()`; scripture themes ignore it. The `title` block remains the data source. |

## 2. `canvas`

| Property | Type | Default | Rules |
|---|---|---|---|
| `width` | integer | `1920` | 320–7680. Design-space width — the target display's real resolution (e.g. `4270` for a wide LED wall). Positions, sizes and percentages resolve against it. |
| `height` | integer | `1080` | 240–4320. Design-space height — the target display's real resolution. |
| `background` | paint | `transparent` | Three stored shapes: `transparent` (or `none`) = no paint, a CSS colour (`#rrggbb`, `#rrggbbaa`, `rgb()`/`hsl()`), or a safe `linear-gradient(...)`/`radial-gradient(...)` string with optional stop percentages and 8-digit stop colours. One paint fills the whole canvas; both renderers resolve it through the same `resolveBackground()`, so the Designer preview and OBS output never diverge. `@palette` tokens expand here. |

## 3. Animation library (`animations`)

Parameter defaults, ranges and enums are defined only in
`core/animation_registry.py`; see `docs/animation_registry.md`. The
table below describes the stored shape, not a second source of values.

`animations` maps a definition name to a definition object. Names must match
`^[A-Za-z_][A-Za-z0-9_-]{0,63}$`. Names are resolved for slots in this order:
**local theme definitions → `themes/_shared/animations.json` → built-in
definitions**. Local wins.

### 3.1 Definition properties

| Property | Type | Default | Applies to | Rules |
|---|---|---|---|---|
| `type` | enum | required | all | `fade_in`, `fade_out`, `fade_up`, `fade_down`, `scale_up`, `scale_down`, `slide_up`, `slide_down`, `typewriter`, `custom`. Unknown types drop the definition. |
| `label` | string | definition name | all | Max 80. Designer-facing label. |
| `duration_ms` | integer | `600` | all | 0–5000. Required for authored definitions; omission warns and falls back to 600. Built-in typewriter is 900. |
| `easing` | enum / string | `ease-out` (`linear` for typewriter) | all | `ease-out`, `ease-in`, `ease-in-out`, `linear`, `spring`, `smooth`, or a `cubic-bezier(a,b,c,d)` string. |
| `keyframes` | array | preset frames | custom only | 2–8 frames. Required for `custom`; presets with keyframes are dropped; typewriter ignores and warns. |
| `reveal` | enum | `char` | typewriter | `char` or `word`. |
| `fade_ms` | integer | `120` | typewriter | 0–1000, step 10 (clamped). How long one letter or word takes to fade in; see §3.3. |

Built-in names: `fade_in`, `fade_out`, `fade_up`, `fade_down`, `scale_up`,
`scale_down`, `slide_up`, `slide_down`, `typewriter`. Presets generate their
own keyframes. Preset definitions cannot be overridden by authoring keyframes.

`typewriter` is only meaningful on text-bearing blocks, never for an `out`
phase, and the renderer falls back to a fade when the target is outlined or
otherwise incompatible.

### 3.2 Keyframe properties (`keyframes[]`, custom only)

| Property | Type | Default | Rules |
|---|---|---|---|
| `at` | number | required | 0–100, strictly increasing; first must be `0`, last must be `100`. |
| `opacity` | number / `"base"` | omitted | 0–1. `"base"` uses the element's resting opacity. |
| `translate_x` | length | `0` | px or `%`, clamped to ±2000. |
| `translate_y` | length | `0` | px or `%`, clamped to ±2000. |
| `scale` | number | `1` | 0.01–4. |
| `rotate` | number | `0` | Degrees, −1080–1080. |
| `blur` | length / `"base"` | `0` | 0–60 px. `"base"` uses the element's resting blur. |

### 3.3 Typewriter fade reveal

The whole slide is laid out with the full text in place at opacity 0
(autosize, line breaks and tie solving already settled), then units
fade in. Only opacity changes during the reveal: nothing moves or
resizes, and splitting by letter never breaks a word across lines
(each word sits in one unbreakable unit; a hyphen or slash keeps its
plain-text break point).

Units are letters or words, per the `reveal` setting. With N units,
Duration D and fade time F (`fade_ms`), unit i starts at
i x D / (N - 1) and fades for F, so the total run is D + F: an
intended exception to "Duration is the total run time". One unit
starts at 0 and is full at F. Speed timing sets D from the real unit
count as before, and the fade still adds on top. There is no cursor:
a stored `cursor` setting on an old theme loads and is ignored (the
resolved slot carries no `cursor` key).

### 3.4 `motion` — ordering and cloak policy

| Property | Type | Default | Rules |
|---|---|---|---|
| `in_out` | enum | `sequential` | `sequential` or `overlap`. Ordering of a paired Out then In. `overlap` plays the outgoing phase at t=0 and starts the incoming phase `motion.overlap_in_offset_ms` later, stacked above it. The Designer's Motion section edits the offset and names it in the note. |
| `transition` | enum | `sequential` | `sequential` or `overlap`. `sequential` plays old content out, then new content in. `overlap` uses the same t=0 outgoing start and `motion.overlap_in_offset_ms` for the transition pair. |
| `overlap_in_offset_ms` | integer | `200` | 0 to 2000 ms. Delay before the incoming phase starts while either ordering is `overlap`. `0` starts both phases together; values outside the range are clamped by `normalize_theme`. The incoming theme supplies the value; a theme without it falls back to `RC_ANIM_DEFAULTS.overlap_in_offset_ms` (200). It has no effect on sequential pairings. |
| `sustain_when_cloaked` | enum | `pause` | `pause` stops sustain while cloaked; `run` keeps it alive behind the cloak so uncloak can reveal a mid-sustain frame. |
| `deck_steps` | enum | `out_in` | Retained authoring key; CAT15 removed the Theme Designer control and old themes carrying it still load. AN14 makes every deck replacement play the transition pair, so both values have no renderer effect; set the transition phases to None for an instant cut. |

These defaults reproduce pre-setting behavior. Cloak is an instant blank and
is independent of `out`; clear keeps the existing animated exit.

**Pairing rule.** Replacing the live item plays `transition.out` on the old
content and `transition.in` on the new when both payloads are scripture, when
both carry a non-null `deck_id` (inside one deck or crossing decks), or when
the payload carries `motion_step` (Next/Previous). With the General
`Content-aware transition` setting on, matching incoming and visible content
types (`verse` or `slide`) also play the transition pair, forced to overlap
with the existing overlap offset regardless of either theme's ordering
setting. Every other pairing plays
`out` on the old and `entry` on the new. A missing phase switches instantly;
an exit or entry is never substituted for a transition, or the reverse. The
incoming content's theme supplies the ordering (`motion.transition` for the
transition pair, `motion.in_out` for the rest); each phase's animation comes
from the theme of the content that plays it. A display payload with no usable
`kind` is stamped `other` at the WebSocket boundary rather than rejected, so
legacy senders keep working and get the OUT/IN pairing.

**Deck stepping.** AN14 makes Prev/Next and every cross-deck replacement in a
deck play the transition pair. `motion.deck_steps` remains accepted by the
schema for existing files but the renderer no longer uses it for an instant
cut. The Python motion machine still settles to `shown` after publish.

**Sequencer.** The live Display owns one token-guarded sequencer. Every
Entry, Exit, Transition pair, Sustain, Out, In, Clear and Cloak route through
it. A new action cancels the running animation, applies its end state, then
starts the new action; no callback from the old action can run. Cloak is
instant and always overrides a running animation. A None slot starts no
animation and adds no wait.

**Overlap.** Both orderings accept `overlap`. The outgoing phase starts at
t=0 on a frozen copy of the previous content. The incoming phase starts
`motion.overlap_in_offset_ms` later (0 to 2000 ms, default 200 from
`core/constants.py`) and paints above that copy. The value is per theme; the
generated `RC_ANIM_DEFAULTS.overlap_in_offset_ms` is only the fallback for a
theme that does not set it.
The incoming content is rendered immediately but stays hidden until its
offset, so a missing incoming slot appears exactly at the offset. If the
theme declares no outgoing animation the incoming phase starts at 0, so the
stage never goes blank and no fallback animation is invented. Overlap applies
to v2 themes; a v1 theme keeps the sequential path. `prefers-reduced-motion:
reduce` still switches instantly and reports the plan as sequential.

## 4. Animation assignments

Container and block `animation` values use the same assignment grammar. One
registry (`core/animation_elements.py`) decides which animations each element
can run: Text is the text block, Border is the container's box (played on the
border layer). A known animation the element cannot run is treated as absent
with a note; an unknown one is kept for a newer renderer.

| Property | Type | Default | Rules |
|---|---|---|---|
| `animation` | object / `"none"` | absent | `"none"` or `{}` disables animation. A string other than `"none"` is invalid. |
| `entry` | slot | absent | Runs when the element first appears. |
| `sustain` | slot | absent | Loops while the element is visible and idle. Stops on exit, clear, a new transition, or cloak (unless `motion.sustain_when_cloaked` is `run`). |
| `transition` | object / slot | absent | `{"in": slot, "out": slot}`; a single slot is treated as `transition.in`. `{}` disables it. |
| `transition.in` | slot | absent | Runs when content changes while the element is visible. |
| `transition.out` | slot | absent | Runs before replacement content is shown, or concurrently with it under `motion.*: overlap`. |
| `out` | slot | absent | Runs when the element is cleared/hidden. |
| `properties` | object | absent | Removed in AN9: a stored `properties["border.draw"]` track converts on load into the slot for its phase; see §4.2. No other value is produced or kept. |

`transition` accepts the sub-keys `in` and `out`, both optional. A **slot** is one of:

1. A definition name string: `"fade_up"`.
2. An object `{ "use": "name", "duration_ms": ..., "easing": ... }`.
   Only those three keys are read; the two overrides are optional.
3. An inline definition object with a `type` and its definition properties.
4. `"none"`, `""`, `null`, `{}` or an unknown name to disable that phase.

An absent, empty, null, `"none"` or unknown slot is **no animation**. It is
dropped with a warning where the value is visibly wrong; nothing is substituted
and nothing changes what is painted. Unknown assignment keys are preserved on
round-trip and are never treated as animation. `split` is only valid on block
animations, not on a container or `body` animation; those are dropped with a
note.

The resolved theme's `animations` map contains **only definitions actually
referenced by slots** (and by split `first`/`rest` slots). It is not a copy of
the authored library. A Theme Designer round-trip must preserve the raw
document/library.

### 4.1 `split` — per-line and per-word units

`animation.split` recomputes units on every render, after autofit and wrapping.

| Property | Type | Default | Rules |
|---|---|---|---|
| `by` | enum | `line` | `line` groups the browser's rendered line boxes; `word` wraps whitespace tokens. |
| `stagger_ms` | integer | `70` | 0–2000. Unit *i* starts at the slot's delay + `i * stagger_ms`; total delay is capped at 5000 ms. |
| `first` | assignment | absent | Partial assignment for unit 0. Omitted phases inherit from the parent assignment. Nested `split` is rejected. |
| `rest` | assignment | absent | Partial assignment for units 1..n. Omitted phases inherit from the parent assignment. |
| `look` | object | absent | Resting per-unit style; see below. |
| `look.first` | object | absent | Look for unit 0. |
| `look.rest` | object | absent | Look for units 1..n. |

`look.first` / `look.rest` fields:

| Property | Type | Default | Rules |
|---|---|---|---|
| `color` | color | block color | `@palette` expands. |
| `weight` | integer | block weight | 100–900. |
| `font_style` | enum | `normal` | `normal` or `italic`. |
| `text_decoration` | enum | `none` | `none`, `underline`, `line-through`. |
| `opacity` | number | `1` | 0–1. This is the resting style; a running animation owns `opacity` until it finishes. |
| `letter_spacing` | length | `0` | px or `em`, −20–40. |

Split applies to the Text element (`blocks.text`). It is dropped from Border
(`containers[].animation`) and from `body`.
`entry` and `transition.in` run per unit; `out`/`transition.out` always run on
the whole block. Split is skipped, falling back to the whole-block assignment,
when the block has `text_outline`, `max_lines`, `<br>`/`<sup>`/`<sub>`, a
typewriter phase, or more than 160 units.

Line grouping uses the real rendered line boxes; the first rendered line is
always unit 0. Word units are whitespace tokens. The verse number is folded
into the first line rather than becoming its own unit.

### 4.2 Border draw is a slot animation (AN9)

Border draw used to live beside the slots in `animation.properties` as
an independent `border.draw` track with its own phase field, so a
phase row reading None said nothing about whether the border drew.
That storage and its renderer path are gone. Border draw is now two
ordinary definitions on the Border element, chosen per phase in the
Animation dropdown like every other animation:

| Type | Role | Meaning |
|---|---|---|
| `border_draw_in` | in (`entry`, `transition_in`) | Draws the border from nothing to the full ring. |
| `border_draw_out` | out (`transition_out`, `out`) | Erases the border from the full ring to nothing. |

Parameters (stored on the slot beside `type`, `duration_ms` and
`easing`): `direction` (enum, default `clockwise`; the ten legacy
values `clockwise`, `counterclockwise`, `start:top`, `start:right`,
`start:bottom`, `start:left`, each start optionally followed by
`counterclockwise`), `from` (number 0-1, default 0 for in and 1 for
out: draw progress at the start), `to` (number 0-1, default 1 for in
and 0 for out: draw progress at the end; below 1 leaves a partial
border). Duration and easing are the common slot parameters.

On load, a stored `animation.properties["border.draw"]` track
converts into the slot for its phase with direction, from/to,
duration and easing carried over (`from < to` picks the IN
definition, `from > to` the OUT one; legacy `speed`/`delay_ms` keys
are dropped, as the renderer already ignored them). If that phase
already has a slot, the slot wins and the track is dropped with a
report note. A sustain-phase track has no sustain definition to land
in and is dropped by the normal role check. No `properties` key is
ever written back out, and unknown track ids are dropped with a note
rather than preserved: there is no second channel left to hold them.

The drawing itself is unchanged: the container border is drawn as one
rounded SVG path on the border layer, revealed by animating
`stroke-dashoffset` from `1 - from` to `1 - to`. The static border is
hidden while the overlay owns the ring and restored when the draw
finishes or is cancelled. The stroke is a single colour from the
first opaque side, and dashed or dotted borders draw as a solid
sweep, then return to their authored style. Reduced motion leaves
the static border visible, and a container with no border width
skips the animation.

## 5. Containers (`containers[]`)

| Property | Type | Default | Rules |
|---|---|---|---|
| `id` | string | `container{index}` | `^[a-z][a-z0-9_-]{0,31}$` (`theme_schema.valid_container_id`, `CONTAINER_ID_MAX_LENGTH = 32`). Must be unique; on load duplicates get `_index` and an invalid id is repaired to `container{index}`. This is the only stored reference to a container: nothing else in the document names it. |
| `label` | string | `id` | Max 80. Designer-facing layer name; the canvas badge and its accessible name read it (`ContainerBox.title()`). |
| `type` | enum | `none` | What rides in the container: `verse`, `reference`, `translation`, `custom`, `deck_title`, `none`. Defined in the one registry, `core/content_types.py`; see §5.5. Easy to extend (image, video are reserved future values); never read the `id` to decide content. |
| `slot` | string | `custom` | Only for `type: "custom"`. Named operator text slot; `^[a-zA-Z0-9_-]{1,32}$`. Two custom containers with the same slot share text. See §5.5. |
| `show_verse_numbers` | boolean | `true` | Only for `type: "verse"`. The number itself is styled by `blocks.text.verse_num` (§6.4). |
| `layer` | integer | `index * 10` | 0–100. Paint/render order. The shared group mat paints just below the lowest member (`.5` under it). |
| `visible` | boolean | `true` | Hidden containers are not painted and are excluded from their group's box. Their type, text style and position stay in the file. |
| `position` | object | `{anchor:"center"}` | Anchor, offsets, and the optional pin model. See §5.1. |
| `width` | length | `"auto"` | px, `%`, or `"auto"`. |
| `height` | length | `"auto"` | px, `%`, or `"auto"`. |
| `min_width` | length | `0` | px or `%`, 0–7680. |
| `max_width` | length / null | `null` | px or `%`, 0–7680. |
| `min_height` | length | `0` | px or `%`, 0–4320. |
| `max_height` | length / null | `null` | px or `%`, 0–4320. |
| `container_background` | paint | `transparent` | Fills the whole assigned rectangle, square corners, painted first. Color, gradient, `transparent`, or `none`. `@palette` expands. |
| `background` | paint | `transparent` | The **border fill**: painted inside the border shape, following `border_radius` and inset by `border_padding`. Color, gradient, `transparent`, or `none`. `@palette` expands. |
| `border` | string / object / shared | `"none"` | See §5.2. |
| `border_padding` | length | `0` | px, 0–400. Gap between the container edge and the border's outer edge. Never changes the container's size. |
| `border_radius` | length | `null` | px or `%`, 0–400. When set, it wins over `border.radius`. |
| `box_shadow` | string / object / shared | `"none"` | The container's shadow. See §5.3. Painted only while `container_background` has a paint. |
| `border_shadow` | string / object / shared | `"none"` | Shadow of the **border layer's shape**: follows `border_padding` and `border_radius`, is inset like the layer, and paints on the canvas outside the container so `overflow: hidden` cannot clip it. Painted only while `container_background` has no paint. See §5.3. |
| `backdrop_filter` | string | `"none"` | `"none"`, `"off"`, or a validated function list; see §5.4. |
| `opacity` | number | `1` | 0–1 for the whole container. |

S2: `opacity` is stored as a number `0`-`1`, rounded to two decimals on
write; absent renders `1` (effective default `1`); displayed in the panel as
an integer percent `0`-`100` with `%`. `visible` absent means `true`
(effective default `true`, painted); panel reads effective value. Shared
`effective_opacity` / `effective_visible`. No schema change.
| `overflow` | enum | `hidden` | `hidden` or `visible`. |
| `animation` | assignment | absent | The Border element's phases, played on the border layer; see §4. A container split is dropped, and a slot whose animation Border cannot run is ignored. |
| `group_background` | boolean | `false` | Draw the whole group as one container: the root's own Container bg / Border / Shadow / Backdrop are painted once over the union box, beneath every member. See §5.6. |
| `group_padding` | boolean | `false` | Expand that union box by `group_padding_px` on all sides. The expanded box is what gets aligned. Stored even while off. |
| `group_padding_px` | length | `24` | 0–200 px. Only used when `group_padding` is on. |
| `blocks` | object | `{}` | Exactly one text block plus the body layout: `{"text": {...}, "body": {...}}`. See §6. Missing `body` and `text` are injected with defaults; any other block id is an old-format error. |

`type` is the only field that decides what a container shows. No container or
theme `kind`, `mode`, `slides`, `scripture`, or `freeform` type key is stored.

**Where the Designer edits these.** `blocks.text` is the Stage bar's text
panel (permanently beside the canvas, for the selected container).
`blocks.body` has no panel of its own: `valign` and `gap` appear under the
text panel's **Layout** heading and `padding` is the Layout four-side control.
The stored keys are unchanged — the Body block was folded into the text style
in the UI only, so no file migration exists or is needed. `blocks.*` is still
written exactly where the schema defines it, and the renderer still reads the
same paths.

Container `padding`, `display`, `flex_direction`, `justify_content`, and
`align_items` are not v2 parameters. Padding belongs on `blocks.body`; the
legacy flex keys are ignored with a warning. Content padding and
`border_padding` are independent: padding moves the content, border padding
moves the ring.

**Identity.** `id` is the container's one name. The Theme Designer edits it
through the **Rename** action beside the container selector — there is no
`id` row and no `label` row. Before writing, the Designer validates the typed
id against the pattern above (trimmed, non-empty, unique among containers) and
shows the reason inline on refusal, because `normalize_theme` otherwise
silently repairs an invalid id at render time and the file would be saved under
a different id than the one on screen. A rename rewrites `containers[i].id` and
every reference to the old id in one atomic document revision; `label` follows
only when it was empty or equal to the old id, so a custom label is preserved.
Adding a container asks for a name first and derives the id from it. `main` is
not reserved: only `SAFE_THEME`/migration defaults use it, and the renderer
falls back to the first container id, then `"main"`. See
`docs/PANEL_ORGANIZATION.md` §3, decision 4.

### 5.0 Geometry contract

`width` × `height` is absolute. The container is laid out with
`box-sizing: border-box` and `margin: 0`, so the assigned rectangle is exactly
the authored size at the anchor position — a `1920×1080` container at
`top_left` covers the whole canvas, and a `600×120` panel at `bottom_right`
with `x: 40, y: 40` occupies `x 1280–1880`, `y 920–1040` on a `1920×1080`
canvas. Neither the border nor the radius can change that rectangle:

- The **container background** (`container_background`) fills the rectangle
  with square corners and is painted first.
- The **border layer** draws the ring and the border fill (`background`).
  Its outer edge sits `border_padding` inside the container edge, and the
  border is drawn inward from there (`border-box`), so with `border_padding: 0`
  the ring's outer edge *is* the container edge and nothing is clipped.
  `border_radius` rounds only this outer edge; the container background still
  shows in the corner gaps.
- `backdrop_filter` stays on the container element itself; it blurs whatever
  paints behind that element.
- **Only one shadow paints, and it follows what is visible.**
  - `container_background` has a paint → `box_shadow` paints on the container
    element (its outline is the rectangle, so a radius leaves the shadow
    square) and `border_shadow` is not painted.
  - `container_background` has no paint → `border_shadow` paints and
    `box_shadow` is not painted. The border shadow is a *sibling* of the
    container on the stage, positioned at the border layer's rect (inset by
    `border_padding`, shaped by `border_radius`), so the shadow reaches the
    canvas and is never clipped by the container's `overflow` or bounds.
  - "No paint" is the Designer's **None** state: the key is absent, or the
    value is `none`, `transparent`, or a colour with alpha 0. The renderer and
    the editor use the same rule.
  - A shadow that is not painted keeps its stored value; it comes back
    unchanged when the container background is switched back.

### 5.1 `position`

| Property | Type | Default | Rules |
|---|---|---|---|
| `anchor` | enum | `center` | `top_left`, `top_right`, `bottom_left`, `bottom_right`, `center`, `left`, `right`, `top`, `bottom`, `fill`. |
| `x` | length | see table | px or `%`, −10000–10000. |
| `y` | length | see table | px or `%`, −10000–10000. |

For v1-style files, boolean corner keys (`top_left`, `top_right`,
`bottom_left`, `bottom_right`) are accepted; the first in that fixed order wins
when `anchor` is absent, and extras warn. `anchor` always wins over corner
booleans.

Anchor placement, with canvas `W×H` and container `w×h`:

| Anchor | Horizontal | Vertical |
|---|---|---|
| `top_left` | `left = x` (default 0) | `top = y` (default 0) |
| `top_right` | `right = x` (default 0) | `top = y` (default 0) |
| `bottom_left` | `left = x` (default 0) | `bottom = y` (default 0) |
| `bottom_right` | `right = x` (default 0) | `bottom = y` (default 0) |
| `center` | `left = (W - w)/2 + x` | `top = (H - h)/2 + y` |
| `left` | `left = x` (default 0) | `y` given → `top = y`; else centered |
| `right` | `right = x` (default 0) | `y` given → `top = y`; else centered |
| `top` | `x` given → `left = x`; else centered | `top = y` (default 0) |
| `bottom` | `x` given → `left = x`; else centered | `bottom = y` (default 0) |
| `fill` | `left = 0`, `width = W` | `top = 0`, `height = H` |

`fill` ignores `width`, `height`, `x`, and `y` with a warning. Percentages use
the design canvas (`canvas.width` / `canvas.height`). “Given” means the key is
present and not `null`; an explicit `0` counts.

#### 5.1.1 Pin model (round 4)

A second, additive model lives in the same object. A container picks **one of
nine points of its own box** (the pin) and says where on the canvas that pin
goes; resizing then grows the box around the pin. The nine points are
`top_left`, `top`, `top_right`, `left`, `center`, `right`, `bottom_left`,
`bottom`, `bottom_right` (`theme_schema.POSITION_POINTS`) with fractions
`(0|0.5|1, 0|0.5|1)`.

| Property | Type | Default | Rules |
|---|---|---|---|
| `mode` | enum | `canvas` | `canvas` or `edge`. Only the active mode's payload drives rendering. Present only once the model is used. |
| `canvas` | object | absent | `{aligned, anchor, x, y, offsets?}`. |
| `canvas.aligned` | point / null | `null` | One of the nine points: the **canvas anchor**, i.e. the point of the canvas the box is tied to. It follows a canvas resize. `null` means the pin is the absolute `x`/`y`. |
| `canvas.anchor` | point | `top_left` | Which point of the box is the pin. Independent of `aligned` in the file. **Prompt O: in the Designer's Canvas mode there is no separate Point dropdown; the Align grid sets `anchor` to the same point as `aligned`.** A file that has `anchor` different from `aligned` still renders exactly as before, until the user edits the Align grid. |
| `canvas.x` | number | `0` | px, −10000–10000. A signed offset from the canvas anchor when `offsets` is set and `aligned` is a point; otherwise the pin's absolute x. May be negative or beyond the canvas. |
| `canvas.y` | number | `0` | Same, vertically. |
| `canvas.offsets` | boolean | `false` | Prompt N marker. When true and `aligned` is a point, `x`/`y` are **offsets** from that canvas anchor rather than absolute coordinates. Absent preserves the round-4 meaning (pin exactly on the aligned point, `x`/`y` ignored), so old files render identically. |
| `edge` | object | absent | `{anchor, unit, target}` plus either `{canvasPoint, x, y}` (Prompt O canvas target) or `{edge, d}` (legacy canvas target), plus the tie keys `targetPoint` and `axis` when it targets a container. An old `groupAlign` key is ignored on load and dropped. |
| `edge.anchor` | point | `top_left` | Which point of the box is the pin; it decides the axis the distance does **not** govern. |
| `edge.edge` | enum | `left` | **Legacy.** `top`, `bottom`, `left`, `right`. Which canvas edge `d` is measured from, for a canvas target. Ignored by a tie (`target` = a container). Prompt O writes `canvasPoint` + `x`/`y` instead; an old file maps with no change in rendered rect (see below). |
| `edge.d` | number | `0` | **Legacy.** −10000–10000. Positive is inward from the edge, negative is outward (overlap allowed). In a tie it is a signed shift along `axis`. Prompt O writes `x`/`y`. Ties keep `d`. |
| `edge.unit` | enum | `px` | `px` or `percent`. A percent is of the tied axis: canvas **width** for `left`/`right`, canvas **height** for `top`/`bottom`; in a tie it is of the **target's** width or height. |
| `edge.canvasPoint` | point | `top_left` | **Prompt O canvas target.** One of the nine points of the canvas (order: `top_left`, `top`, `top_right`, `left`, `center`, `right`, `bottom_left`, `bottom`, `bottom_right`). The box's `anchor` sits on this point plus `x`/`y`. Replaces `edge.edge` + `edge.d`. The Designer labels it **Canvas point**. |
| `edge.x` | number | `0` | −10000–10000. Signed offset on the canvas point's own axis sign (`sx` below). Clamped on type/spin/drag/paste/load from `POSITION_LIMITS`, no popup. Replaces `edge.d`. |
| `edge.y` | number | `0` | −10000–10000. Same, vertically. Replaces `edge.d`. |
| `edge.target` | string | `canvas` | `canvas` or another container's id. A container id makes this a **tie** (§5.1.2). An unknown id renders the canvas fallback and is kept as written. |
| `edge.targetPoint` | point | = `anchor` | Tie only. Which point of the **target** the tie anchors to (the nine points). Written when the tie is created; absent on a canvas edge, where it is unused. |
| `edge.axis` | enum | `x` | Tie only. Which axis `d` is spent along: `x` or `y`. The other axis follows `anchor` exactly as an edge does. |

Resolution, in floats (rounded once at paint), with canvas `W×H`, the box's
rendered `w×h` **after Min/Max**, and the anchor's fractions `ax, ay`. These
rows are the canvas-targeted edge; a container target uses the tie rule in
§5.1.2 instead:

| State | Pin | Origin |
|---|---|---|
| `canvas`, `aligned` set, no `offsets` | `(aligned_x·W, aligned_y·H)` — x/y ignored | `pin − (ax·w, ay·h)` |
| `canvas`, `aligned` set, `offsets: true` | `(aligned_x·W + sx·x, aligned_y·H + sy·y)` | `pin − (ax·w, ay·h)` |
| `canvas`, `aligned` null | `(x, y)` | `pin − (ax·w, ay·h)` |
| `edge` `canvasPoint` + `x`/`y` | `(cx·W + sx·x, cy·H + sy·y)` | `pin − (ax·w, ay·h)` |
| legacy `edge` = `left` | `(d, ay·H)` | `pin − (ax·w, ay·h)` |
| legacy `edge` = `right` | `(W − d, ay·H)` | same |
| legacy `edge` = `top` | `(ax·W, d)` | same |
| legacy `edge` = `bottom` | `(ax·W, H − d)` | same |

**Prompt O old→new mapping (identical rendered rects, `schema_version` unchanged).**
Canvas mode is `anchor == aligned`. Edge-with-canvas-target is the same
arithmetic. An old four-edge payload maps onto `canvasPoint` + `x`/`y`:

| old `edge` | `canvasPoint` | `x` | `y` |
|---|---|---|---|
| `top` | `top` (Top center) | `(ax − 0.5)·W` | `d` |
| `bottom` | `bottom` (Bottom center) | `(ax − 0.5)·W` | `d` |
| `left` | `left` (Middle left) | `d` | `(ay − 0.5)·H` |
| `right` | `right` (Middle right) | `d` | `(ay − 0.5)·H` |

(the offset on the free axis is `0` whenever the old anchor was centred on it,
the common case). The resolver reads both shapes; `schema_version` is **not**
bumped (Prompt O adds only optional keys).

The offset signs are `sx = −1` when the canvas anchor's x fraction is 1
(`top_right`/`right`/`bottom_right`), otherwise `+1`; `sy = −1` when its y
fraction is 1 (`bottom_left`/`bottom`/`bottom_right`), otherwise `+1`.
A positive offset therefore points **inward** from an edge anchor and
**right/down** from a middle anchor. The container's own point (`anchor`) never
moves on a text/font/wrap/content-type/window/box resize — the box grows away
from it. A canvas resize moves the anchor point with the canvas and keeps the
same offset. Stage drags rewrite only `x`/`y`, preserving `aligned` and
`anchor`; the align grid sets `aligned` and zeroes both offsets; the Point
control changes `anchor` without clearing `aligned`.

Nothing is ever clamped in the resolver: a negative or off-canvas origin is a
valid position. The number boxes do clamp their **inputs** to the bounds in
§5.1.3; a loaded out-of-range value is clamped for display but the file is not
rewritten until the operator saves.
The resolver is `container_geometry.resolve_origin` in Python and
`_modelPosition` in `display/display.js` (and in the JS mirror embedded in
`ui/widgets/display_view.py`); the three are kept identical by
`tests/test_theme_designer_position.py`, which runs one case table through all
of them.

**Compatibility.** Both payloads are optional and the legacy `anchor`/`x`/`y`
keys are never removed, so no `schema_version` bump is needed: a file written
before round 4 is a file without the payload, and a renderer that predates it
falls back to the anchor table above. Loading never writes the model. The
Theme Designer derives the panel's starting state from the rectangle a legacy
container paints today (pin `top_left`, `aligned` null, `x`/`y` = that
rectangle's origin) and stores the model on the first position edit, so a
legacy container keeps its old anchor behaviour — including tracking a
container resize — until the operator places it.

#### 5.1.2 Ties and groups (rounds 5–6)

A container-targeted edge is a **tie**: the box keeps its own size but takes
its origin from another container's rendered rectangle.

With the tie's `anchor` fractions `ax, ay`, the target's `targetPoint` fractions
`tx, ty`, `d` as a signed shift, and the box's rendered `w×h` **after
Min/Max**:

```
point = (target.x + tx·target.width, target.y + ty·target.height)
origin = point − (ax·w, ay·h) + (X, Y)
```

**Prompt P:** a container tie stores `x` and `y`; **pin = target point +
(X, Y)**; positive X is right, positive Y is down; `d` and `axis` are not
written. Both axes are clamped −10000–10000 from the central bounds table.
**Old → new:** `axis: x` + `d = n` → `x = n, y = 0`; `axis: y` + `d = n` →
`x = 0, y = n`; identical rects; a percent `d` is that fraction of the tied
target axis; `axis` (Direction) is accepted on load and ignored, not rewritten.
`schema_version` is **not** bumped; no other migration. A percent is of the
target's width (x) or height (y), not of the canvas. The rule is
translation invariant — moving the target by `Δ` moves the tied box by the same
`Δ`, which is what makes a chain work.

A tie that cannot resolve renders the canvas fallback (the `edge` rows above,
with `d` as the left/top distance) and reports `missing target` or `tie loop`;
the document is never rewritten to repair it. The Designer shows the reason in
a note under the rows.

**Groups.** Every valid tie joins its target's group, so a group is a node
with at least one branch plus its whole subtree. The tree root's group encloses
every nested group. There is no per-tie grouping flag. Groups are derived from
the tie tree; only their style is stored (§5.7). Deleting a link can split a
chain into two. A tie always targets a container — to follow a group, tie to
its trunk; there is no "tie to group" option.

A group is resolved in two phases, once per container list:

1. **Local layout.** Each member is placed relative to the trunk alone, using
   the tie rule above with the trunk at `(0, 0)`; a member's offset therefore
   depends only on sizes, `targetPoint`, `axis` and `d`.
2. **Place the box.** The group's box is the union of every **visible** member's
   local rectangle, plus the trunk's padding when it is on. The position of the
   **driver** (the trunk by default, or the group itself) is applied to that box,
   and each member's final origin is `box origin + local offset`.

Consequences worth knowing:

- **Prompt O:** centring the root centres the **root's own rectangle**, not the pair. The group box is *derived*; a container's position places only its own box, and tied branches follow. Centring the **group** (Group tab, grid = centre) centres the union box.
- Gap and order survive a member resize; a negative `d` is legal and simply
  makes the union box smaller than the sum of the members.
- Min/Max are applied before the box is measured.
- Hidden members are not painted and do not grow the box. Zero-opacity members still count.
- **The Designer overlay follows the painted box.** The Stage draws a group frame, its points and its ropes from the renderer's painted member rects when they are available (an autosized member grew or shrank), and from the resolved box otherwise. Both are the same union plus the same padding; a member's rendered growth therefore moves the frame without ever writing the stored height. The OBS renderer uses `_sceneRects` for the same reason.
- Nothing is clamped, and floats are rounded once, at paint.
- The group's pin in the Group tab is a **virtual point of the derived box**; an offset edit translates the trunk and the members follow their ties.

The resolver is `container_geometry.resolve_scene` in Python, `_resolveScene` in
`display/display.js`, and the same function in the mirror in
`ui/widgets/display_view.py`.

**Compatibility and lifecycle.** There is no migration. A file still carrying
`groupAlign` loads without error: the key is dropped on validation and ignored
by both renderers. The default driver (`trunk`) reproduces every pre-Prompt-L
file exactly; a file authored with `groupAlign: true` renders differently
(the whole subtree is now one group whether or not the flag was set), which is
reported but not migrated. Renaming a container follows every reference,
including the `groups` key, and keeps `positionDriver`. Deleting a tie's target
converts that tie to the canvas at its last rendered position and keeps the
group's driver; deleting the trunk drops its group style and converts each
surviving member to the canvas at its last rendered position. Each of those is
one document revision.

**Prompt O.** The group box is derived; a container edit never writes group
position and never changes `positionDriver`. `positionDriver` is legacy-only:
a stored `"group"` still wins on load (identical render); the first group-tab
edit hands over to `"trunk"` in the same revision, writing the trunk where it
already renders so nothing jumps; old `position`, `mode`, `edge` inside a
group are read for compatibility and ignored. No extra migration. Dropping
`positionDriver` entirely needs user approval.

#### 5.1.3 Number-box bounds (Prompt N)

All Theme Designer number boxes share one central table in
`core/theme_schema.py` (`FIELD_LIMITS`, plus `size_limits` and
`offset_limits` for canvas-dependent lengths). A box never invents a range:
typing, spin, wheel, scrub/drag, paste-and-commit and loading all clamp to the
nearest bound; an empty or non-numeric required value reverts to the last
valid one. The validator remains the authority for the written file.

| Property path (leaf) | Unit | Range |
|---|---|---|
| `canvas.width` | px | 320–7680 |
| `canvas.height` | px | 240–4320 |
| `containers[i].width` / `height` / `min_*` / `max_*` | px | 0–live canvas axis |
| same | % | 0–100 |
| `containers[i].layer`, `groups.<id>.layer` | — | 0–100 |
| `containers[i].opacity`, `groups.<id>.opacity`, block `opacity` | — | 0–1 |
| `containers[i].border_radius` / `border_padding` | px | 0–400 |
| `groups.<id>.padding` | px | 0–400 |
| block `size` | px / em | 1–400 |
| block `min_size` | px | 1–400 |
| block `weight` | — | 100–900 |
| block `line_height` | — | 0.5–3 |
| block `letter_spacing` / `word_spacing` | px / em | −20–40 |
| block `max_lines` | — | 1–20 |
| block `gap` | px | 0–200 |
| block `margin_left` | px / em | −400–400 |
| block `margin_right` | px / em | 0–40 |
| block padding sides | px | 0–400 |
| block margin sides | px / em | −400–400 |
| border width / side width | px | 0–40 |
| shadow x / y / spread | px | −500–500 |
| shadow blur | px | 0–500 |
| `position.canvas.x` / `y` (free pin or offset) | px | −10000–10000 |
| same | % | −100–100 |
| `position.edge.d` | px | −10000–10000 |
| same | % | −100–100 |
| animation duration / offset ms | ms | 0–5000 (overlay offset 0–2000) |

### 5.2 `border`

Accepted forms:

1. `"none"` (or `"off"`).
2. A CSS-like string with 2–4 tokens: width, style, and optional color.
3. An object:

| Property | Type | Default | Rules |
|---|---|---|---|
| `width` | number | `1` | 0–40 px. Omitted base width paints `1px`; an explicit `0` disables the base while `sides` may still set their own. |
| `style` | enum | `solid` | `none`, `solid`, `dashed`, `dotted`, `double`, `groove`, `ridge`, `inset`, `outset`. |
| `color` | color | `currentColor` | Supports `@palette`. |
| `radius` | length | `0` | 0–400 px. No percent. |
| `sides` | object | absent | Per-side overrides; see below. |

4. A shared reference: `{ "shared": "gold_frame" }`.

`sides` may contain `top`, `right`, `bottom`, and `left`. Each is an object with
any subset of `width` (0–40), `style` (same enum), `color` (same rules), and
`radius` (0–400). Unspecified sides fall back to the base border.

### 5.3 `box_shadow`

Accepted forms: `"none"`, a CSS shadow string, a shared reference
`{ "shared": "soft" }`, or an object:

| Property | Type | Default | Rules |
|---|---|---|---|
| `x` | number | `0` | −500–500 px. |
| `y` | number | `0` | −500–500 px. |
| `blur` | number | `0` | 0–500 px. |
| `spread` | number | `0` | −500–500 px. |
| `color` | color | `rgba(0,0,0,0.5)` | Supports `@palette`. |
| `inset` | boolean | `false` | Inner shadow. |

A shadow string may contain 1–12 comma-separated shadows. Each needs 2–4
lengths, at most one `inset`, and exactly one color; invalid shadows are
rejected.

### 5.4 `backdrop_filter`

`"none"`, `"off"`, or a space-separated list of allowlisted functions. Only
these are accepted:

| Function | Argument | Range |
|---|---|---|
| `blur` | px | 0–60 |
| `brightness` | number or `%` | 0–4 |
| `contrast` | number or `%` | 0–4 |
| `saturate` | number or `%` | 0–8 |
| `grayscale` | number or `%` | 0–1 |
| `sepia` | number or `%` | 0–1 |
| `opacity` | number or `%` | 0–1 |
| `hue-rotate` | number or `deg` | −1080–1080 |

For percentage arguments on multiplier functions, `100%` equals `1`.

The Theme Designer edits this property as a **blur radius in px** (0–60, the
main control). Any other function already in the stored list is preserved
verbatim when the blur changes, so `blur(12px) saturate(1.2)` becomes
`blur(20px) saturate(1.2)` and never silently loses its saturation.

### 5.5 Content types and slots (round 7)

A container carries **one** passenger. `type` says which:

| `type` | Shows | Content source | Empty when |
|---|---|---|---|
| `verse` | the verse, with an optional leading verse number | payload `text` (+ number parsed from `reference`) | `text` is blank |
| `reference` | the citation line | payload `reference` | `reference` is blank |
| `translation` | the translation name/label | payload `translation` | `translation` is blank |
| `custom` | one named operator text slot | payload `slots[slot]`, falling back to `slots.custom` | that slot is blank |
| `deck_title` | the deck title line (`Title · Section`) | payload `deck_title` | `deck_title` is blank |
| `none` | nothing — a pad or a frame | — | never (it is intentional) |

The full list is the registry in `core/content_types.py`; the table above
documents the built-in entries. Each entry also says which payload sources
provide it (`scripture`, `decks`), which drives theme eligibility (see §5.5 and `theme_serves()`).

Rules:

- Content is chosen by `type`, **never** by `id`. Two containers may share a
  type and then show the same content; two `custom` containers with the same
  `slot` likewise.
- A type with no container in the theme simply does not appear. The Theme
  Designer warns (`"This theme has no container for Reference."`) for every
  type the Scripture payload provides; it never warns about `none`.
- **Empty content paints nothing at all** — no box, no ring, no stray padding —
  but it still resolves a rectangle so a tie to it holds, and it is excluded
  from its group's bounding box, so the group re-centres around what is
  visible. `type: "none"` is the opposite: intentional, painted, and counted
  in the group box.
- `type: "none"` keeps `blocks.text` in the file untouched; switching back
  restores the style. The Designer hides the text controls behind a note while
  the type is `none`.
- The stored resolution order is **container text style, then a per-content
  override layer** (user edits). The override layer is not built yet; the seam
  is `_contentFor()` → style lookup in the renderers, so adding it later cannot
  change a single container's file.
- The broadcast payload carries one content map:

  ```json
  {"text": "…", "reference": "PSALM 100:4", "translation": "KJV",
   "slots": {"custom": "…", "custom_2": "…"}}
  ```

  `PresentationTab._build_payload` and `SlidesTab._build_payload` fill `slots`;
  the slides/presentation UI did not change. `custom` doubles as the default
  slot, which is what keeps freeform themes that only send `text` working.

Resolution lives in one place per renderer: `_resolveScene` +
`_renderMultiContainers` in `display/display.js` and the byte-identical copy in
`ui/widgets/display_view.py`; `container_geometry.resolve_scene` mirrors the
geometry for the Designer.

### 5.6 Shared group background (round 7)

The mat keeps using the trunk's own `group_background`, `group_padding` and
`group_padding_px` fields, so files from round 7 need no migration.

A group (a trunk plus every member joined to it by a valid tie) can be drawn
as one container — a picture mat behind several photos.

- The switch is `group_background` on the **root**, default `false`, stored even
  when the root has no members. **Prompt O:** the control is labelled
  **Share background** and lives in the **Group tab** (not the container
  Position panel); the stored field and rendering are unchanged.
- When on, the root's own `container_background` / `background` / `border` /
  `border_padding` / `border_radius` / `box_shadow` / `border_shadow` /
  `backdrop_filter` are painted **once**, over the union box (the smallest
  rectangle covering every painted member, root included). Any fill type the
  paint path supports works, gradients included.
- Members keep their own paint in the file and paint none of it. The Designer
  shows `Background comes from <root>` instead of dead controls.
- `group_padding` (off by default) grows the union box by `group_padding_px` on
  every side. The **expanded** box is the one the root's position rule aligns,
  so the visible mat is what centres; members are inset by the same amount.
- Layering: the mat is inserted directly below its group at
  `min(member layers) − 0.5`, so it stays under every member and above anything
  layered before the group.
- The mat is rebuilt from scratch on every render. Deleting a member, deleting
  the root, or a tie falling back to the canvas therefore can never leave a
  stale mat behind; a lone root paints its own box.

### 5.7 Group style (`groups`)

Top-level map keyed by the trunk id. Only style is stored; geometry is always
derived from the tie tree. A group with no style at all is valid and uses every
default. Every node with a branch gets a group, including nested branches, so
the list can hold several groups for one tree. The key is rewritten on rename.
Adding a tie creates a group; removing the last branch leaves the stored style
in memory for a later return, but validation drops keys with no container, so
a save does not carry orphan styles. No `schema_version` bump is needed: the
map is additive and optional, old files still load, and no migration runs.

| Property | Type | Default | Rules |
|---|---|---|---|
| `groups.<id>.name` | string | trunk id | Group label. |
| `groups.<id>.visible` | boolean | `true` | Group visibility; members keep their own. |
| `groups.<id>.layer` | integer | trunk layer | Layer of the group box (editing aid). |
| `groups.<id>.positionDriver` | enum | `trunk` | **Legacy.** `trunk` or `group`. A stored `"group"` still wins on load; a group edit hands over to `trunk` in one revision; container edits never change it. Dropping it needs user approval (Prompt O). |
| `groups.<id>.opacity` | number | `1` | Group frame opacity, 0–1. |
| `groups.<id>.fill` | paint | `transparent` | Group frame fill. Written only when authored. |
| `groups.<id>.border` | border | `none` | Group frame border. |
| `groups.<id>.shadow` | shadow | `none` | Group frame shadow. |
| `groups.<id>.backdrop` | filter | `none` | Group frame backdrop. |
| `groups.<id>.padding` | length | `0` | Grows the union box on every side; the driver places the grown box. |
| `groups.<id>.position` | object | absent | **Legacy.** Same pin model as a container `position` (§5.1.1). Read for compatibility when `positionDriver` is `"group"`; never written by Prompt O. No Size. |

Paint order is outer group fill/border first, then nested group fill/border,
then each member's own fill, border and text. A group with its own paint
replaces the round-7 shared mat; without group paint the trunk's
`group_background` toggle keeps its old meaning, so old files render the same
(§5.6). Hidden members are excluded from the union box but keep their resolved
rectangles, so ties to them still hold.

Only the driver's payload is authoritative. When the trunk drives, the group's
shown position is derived from the resolved box; when the group drives, the
trunk's shown position is derived the same way. Editing a field on the
non-driver side flips `positionDriver` in the same revision and seeds the new
payload from the resolved box, so nothing jumps. The previous driver's payload
is retained but ignored until it becomes the driver again. A group tie to an
outside container keeps its `d`, unit and points; a loop or missing target
falls back to the canvas. Tie targets are always containers, never group boxes.

## 6. Blocks

A container has **exactly one text block**: `text`, plus the `body` layout
block. There is no multi-block container any more — reference, translation and
verse number are content **types** (§5.5), each with its own container.

| Block | Required | Notes |
|---|---|---|
| `text` | injected with defaults | The container's single text style. Used by every type; kept while `type: "none"`. |
| `body` | injected with defaults | Layout of the text inside the container: valign, gap, padding. |

Order is `text`, then `body`. `reference`, `translation`, `verse_num` and
`title` as block ids are the **old multi-block format** and are rejected:

```
report.error("old multi-block container format is not supported; "
             "give each container one type instead")
```

The container is dropped; if no container survives, the theme resolves to
`SAFE_THEME`. There is no migration and no `schema_version` bump — the
discriminator is per container, and bumping the version would invalidate every
valid v2 file. An unknown block id warns and is dropped from the resolved
theme.

### 6.1 `body`

| Property | Type | Default | Rules |
|---|---|---|---|
| `visible` | boolean | `true` |  |
| `valign` | enum | `center` | `top`, `center`, `bottom`. |
| `gap` | length | `0` | 0–200 px between body children. |
| `padding` | length | `0` | 0–400 px; all sides. |
| `padding_top` | length | inherits `padding` | 0–400 px. |
| `padding_right` | length | inherits `padding` | 0–400 px. |
| `padding_bottom` | length | inherits `padding` | 0–400 px. |
| `padding_left` | length | inherits `padding` | 0–400 px. |
| `animation` | assignment | absent | Ignored: the body element was removed. Only the layout keys above are read. |

Typography or layout keys on `body` are inert and warned.

### 6.2 `text` properties

| Property | Type | Default | Rules |
|---|---|---|---|
| `visible` | boolean | `true` |  |
| `color` | color | `#f8fafc` | Supports `inherit` and `@palette`. |
| `font_family` | string | `'Nunito', sans-serif` | Supports `inherit`; safe family list only. |
| `size` | length | `40` | 1–400; px, `em`, or `inherit`. |
| `min_size` | length | `4` | 1–400; px only. Autofit floor. |
| `weight` | integer | `700` | 100–900. |
| `line_height` | number | `1.2` | 0.5–3. Unitless multiplier. |
| `letter_spacing` | length | `-0.01em` | px or `em`, −20–40. |
| `word_spacing` | length | `0` | px or `em`, −20–40. |
| `text_shadow` | string / object | `0 4px 12px rgba(0,0,0,0.4)` | Same parser as box shadow. Shared references are not expanded on block text shadows; use a literal shadow. |
| `text_outline` | string | `none` | `"none"`, normalized `"off"`, or integer `1px`-`12px` followed by `#hex`. Hex is lowercase `#rrggbb` after normalization; `#rgb` is accepted on input. `off` means `none`. Over-max widths clamp to `12px`; invalid values fall back to `none`. Rendering is paint-only: text measurement, font size, line breaks, container geometry, fit results, and stored geometry do not change. Outline and shadow compose. |
| `text_transform` | enum | `none` | `none`, `uppercase`, `lowercase`, `capitalize`. |
| `text_align` | enum | `center` | `left`, `center`, `right`, `justify`. |
| `font_style` | enum | `normal` | `normal`, `italic`. |
| `text_decoration` | enum | `none` | `none`, `underline`, `line-through`. |
| `opacity` | number | `1` | 0–1. |
| `max_lines` | integer / null | `null` | 1–20. Final renderer crop, applied after autosize; split falls back to whole-block when set. |
| `direction` | enum | `ltr` | `ltr`, `rtl`. |
| `margin_top` / `_right` / `_bottom` / `_left` | length | `0` for every margin, else `0` | Box inset per side; px or `em`; rendered px clamps 0..200. |
| `padding*` | length | `0` | Box inside padding per side; px; value clamps 0..200; `padding` covers all sides. |
| `autosize` | boolean | `true` | Shrinks between nominal Size and `min_size`; container may then grow to `max_height`. |
| `verse_num` | object | absent | Verse-number sub-style; see §6.3. Only painted by `type: "verse"`. |
| `animation` | assignment | absent | The Text element's phases; accepts `split`; see §4.1. |

`min_size` is the floor autofit may not cross. A long verse still clips if the
container cannot fit that floor; size the container for the tested worst case.

### 6.3 `text.verse_num` (sub-style)

The verse number is a sub-style of the verse text, never its own container. It
is painted only when the container is `type: "verse"` and
`show_verse_numbers` is not `false`. A partial object is legal: every key it
omits keeps the default.

| Property | Type | Default | Rules |
|---|---|---|---|
| `mode` | enum | `inline` | `inline` or `block`. |
| `position` | enum | `above_verse` | `above_verse` or `below_verse`; meaningful for block mode. |
| `vertical_align` | enum | `top` | `top`, `middle`, `baseline`, `bottom`. |
| `margin_right` | length | `0.15em` | 0–40; px or `em`. |
| `size` | length | `0.6em` |  |
| `weight` | integer | `700` |  |
| `opacity` | number | `0.7` |  |
| `line_height` | number | `1` |  |
| `color` | color | `inherit` |  |
| `font_family` | string | `inherit` |  |
| `visible` | boolean | `true` | An extra off-switch beside `show_verse_numbers`. |

### 6.4 Default matrix

| Property | `text` | `text.verse_num` |
|---|---|---|
| `color` | `#f8fafc` | `inherit` |
| `font_family` | `'Nunito', sans-serif` | `inherit` |
| `size` | `40` | `0.6em` |
| `min_size` | `4` | — |
| `weight` | `700` | `700` |
| `line_height` | `1.2` | `1` |
| `letter_spacing` | `-0.01em` | `-0.01em` |
| `text_shadow` | `0 4px 12px rgba(0,0,0,0.4)` | `none` |
| `text_transform` | `none` | `none` |
| `text_align` | `center` | `center` |
| `opacity` | `1` | `0.7` |
| `margin_bottom` | `0` | `0` |
| `autosize` | `true` | — |
| `mode` | — | `inline` |
| `vertical_align` | — | `top` |
| `margin_right` | — | `0.15em` |

Only one bundled theme exists: `themes/template.json`, a minimal custom
container canvas. New themes are created by copying that template. Scripture
vs freeform is derived at runtime, not stored: a theme is listed in a tab when
at least one container `type` is provided by that tab's payload source
(`theme_serves()` in `core/theme_classify.py`). Scripture provides `verse`,
`reference` and `translation`; Decks provides `custom` and `deck_title`. A
theme can serve both, and a theme whose containers are all `none` serves
neither.

## 7. Shared files (`themes/_shared/`)

Shared files are never listed as themes. They use `schema_version: 2` and are
validated by the same rules as inline values.

| File | Entry key | Entry type | Referenced by |
|---|---|---|---|
| `borders.json` | `borders` | border value (object or CSS string) | `containers[].border` as `{ "shared": "name" }` |
| `shadows.json` | `shadows` | shadow value (object or CSS string) | `containers[].box_shadow` as `{ "shared": "name" }` |
| `palettes.json` | `colors` | color string or `@other` | `@name` in color/paint fields |
| `animations.json` | `animations` | animation definition | Slot names (`use` or a bare name string) |

Rules:

- Shared names use `^[A-Za-z_][A-Za-z0-9_-]{0,63}$`.
- A shared border/shadow cannot reference another shared entry of its own
  family; palette entries may chain, up to depth 4, with cycle detection.
- Border/shadow references search their own family first. If the name is not
  there, the other family is checked; a cross-family hit warns.
- Animation names have **no** cross-family fallback. Resolution order is local
  theme → shared animations → built-in.
- `@name` expands in block `color`, canvas/`container_background`/`background`
  (container) paints, `border.color`, `box_shadow.color`, the color component
  of `text_outline`. It is **not** expanded inside
  gradient strings or shadow strings.
- Missing/broken shared files are treated as empty; unresolved references fall
  back to the field default with a warning.
- Shared files are cached by mtime and invalidated by palette edits.

## 8. Validation and resolution

`normalize_theme(raw, name=None)` returns `(resolved, report)` and
never mutates the input.

1. If `schema_version` is absent or `1`, `core.theme_migrate.migrate_v1_to_v2`
   converts legacy shapes. Version `2` is validated as-is; a future version is
   fatal.
2. Shared references and palette tokens are expanded on a deep copy.
3. The top level, canvas, containers, blocks, and animation definitions are
   validated, defaulted, clamped, and sanitized.
4. Animation slot names are resolved; only referenced definitions remain in the
   resolved `animations` map.
5. The resolved dict is safe to hand to the renderer. On a fatal error the
   result is `SAFE_THEME`.

Coercion behavior:

- Numeric fields accept JSON numbers and numeric strings; values ending in
  `px` are accepted where a length is expected. Out-of-range values clamp and
  warn.
- Booleans written as `"true"`/`"false"` are accepted with a warning.
- Invalid enum values fall back to the documented default and warn.
- Strings are stripped, control/format characters removed, and truncated at
  their field limit.
- Colors and CSS values are allowlisted. `url(`, `var(`, `expression`,
  `javascript:`, `@import`, braces, semicolons, and HTML are rejected.
- Unknown keys are dropped from the resolved theme and reported as notes;
  unknown block/container/top-level shapes never reach the renderer.

Current limits: name 64, label 120, description 500, author 120, container
label 80, animation label 80, 16 containers, 2–8 keyframes, 12 shadows per
shadow value.

### 8.1 V1 files and the old multi-block format

A missing/`1` `schema_version` is migrated automatically. New themes must be
written in the v2 shape in §1–§7. The migration supports legacy flat
top-level/block shapes; see `docs/theme_schema_v2.md` §7 for the full v1
mapping. Do not add new code paths that write v1.

Round 7 changed the **container** shape inside v2: a container that still
carries `reference` / `translation` / `verse_num` / `title` blocks is not
supported and is rejected with the error in §6. There is no migration for it,
by design — every v2 file written before round 7 must be rewritten with one
typed container per content. `schema_version` stays `2`: the discriminator is
the container's `blocks`, so a version bump would invalidate every valid file
for no gain.

## 9. Lite and Theme Designer checklist

- Persist and round-trip the **raw** theme document. The resolved document
  drops unknown keys and unreferenced animation definitions.
- Write `schema_version: 2`; put the `*.json` file under `themes/` (not
  `themes/_shared/`); no `kind` key.
- Treat `core/theme_schema.py` as the validator. Do not reimplement defaults or
  ranges in the UI; call `normalize_theme` and display its `ThemeReport`
  warnings/notes.
- Keep animation libraries in the raw document. The resolved `animations` map
  only contains definitions used by slots.
- Offer `split` only on text-bearing block animations. Units are recomputed at
  render time, so line counts are content-dependent; design must not assume a
  fixed count.
- Use shared references for borders/shadows and `@palette` tokens for colors.
  Do not use `{ "shared": ... }` for block `text_shadow`; it is not expanded
  there.
- Give every container exactly one `type` and one `text` block. Do not
  reintroduce `reference` / `translation` / `verse_num` blocks; make another
  container instead. Freeform and scripture behave the same here — every
  visible container renders, whatever the theme kind.
- A content type with no container shows nothing: warn the author for `verse`,
  `reference` and `translation`, never for `none`, and never decide content
  from a container `id`.
- `slide.show_title` controls the freeform title toggle.
- Verify any new property against `display/display.js` **and**
  `ui/widgets/display_view.py`; both renderers must agree.

## Group box targets, group position, nested rule, auto size (Q7b/Q7c/C/D/E)

### `position.edge.targetKind`
A tie may name `targetKind`: `"container"` (default, a single target box) or
`"group"`. `"group"` stores the **trunk id**; the target point is then a
nine-point **box point** on the target group's padded box. A group is the
padded union of its visible members (`group_padding`); hidden members keep
their rect but do not grow the box. `_tie_rect` reads the resolved padded
group box. Container targets are unchanged. A tie that cannot be applied
(missing target, loop) falls back and the file is never rewritten.

### Nine box points
Both `edge.anchor` (My point) and `edge.targetPoint` are one of:
`top_left`, `top`, `top_right`, `left`, `center`, `right`, `bottom_left`,
`bottom`, `bottom_right`. Group ties use the same nine on the group box.
Canvas-mode `canvas.anchor` / `canvas.aligned` use the same nine.

### Group position + `positionDriver`
Group style is keyed by trunk id. `groups.<trunk>.positionDriver`:
`"trunk"` (default; trunk's own box places it, group box derived) or
`"group"` (group has own position; `groups.<trunk>.position` places the whole
box; trunk own position ignored while set). A group `position` uses the same
pin model as a container `position` (Canvas or Edge, nine points, X/Y offsets,
target + `targetKind`, bounds). **Clear** restores `"trunk"` and re-pins the
trunk so no rect changes > 0.01 px in one revision.

### Nested rule (A5/C5)
Own position on a group is valid only if **no ancestor or descendant group**
has one. On load, `core.theme_schema._apply_nested_position_rule` ignores the
**inner** one, sets `positionDriver` back to `"trunk"`, and emits a soft
validation warning; the file is **not rewritten**. The Group panel disables
nested positioning with caption "A group inside or around this one is already
positioned."

### Cycle rule (A4)
Single checker `tie_cycle_reason` (+`_tie_loop`/`_group_tie_loop`,
`legal_targets`). A `"group"` target depends on every member and on the
group's own position dependencies. Rejects member->own group box; A->B box
while a B member->A; group->containing group; any loop. Accepts plain convoy
and two independent convoys tied together. `legal_targets` lists legal
container + group targets and agrees with the checker.

### Auto size (E)
Per container, keys (all optional; `SCHEMA_VERSION` stays 2):

| key | type | default | notes |
|-----|------|---------|-------|
| `width` / `height` | length \| `auto` \| `%` | `auto` | unset/`auto` axis = canvas size unless max clamps; growth never rewrites them |
| `max_width` / `max_height` | length \| null | unset | **unset max means canvas size**; `null` clears; both are growth limits |
| `autosize` | bool | absent = off | container autosize switch; off means no growth on any axis |
| `grow_order` | `"height-first"` \| `"width-first"` \| `"keep-ratio"` | `"height-first"` | growth order at a given font size (see below) |

`min_width` / `min_height`, `autoOrder`, `aspectLock`, `aspectRatio` and
`ratioLimit` no longer exist: the size clamps to 1 px and the limits, and the
keep-ratio ratio is derived as nominal `width / height` (never stored).

**Growth (S9).** Nominal W and H are the stored width and height; growth
changes only the painted rect, never the file. `needed(w)` is the text height
at width `w`. With container Autosize off nothing grows. Otherwise, at the
font size the text order leaves in place:

- `height-first`: width stays W; `h = clamp(needed(W), H, maxH)`. If
  `needed(W) > maxH`, height is `maxH` and the width grows to the smallest `w`
  in `[W, maxW]` with `needed(w) <= maxH` (or `maxW`); then
  `h = clamp(needed(w), H, maxH)`.
- `width-first`: height stays H; `w` is the smallest width in `[W, maxW]` with
  `needed(w) <= H`; if none, `w = maxW` and `h = clamp(needed(maxW), H, maxH)`.
- `keep-ratio`: `w = W*s`, `h = H*s`, smallest `s >= 1` with
  `needed(w) <= h`, limited by `s <= min(maxW/W, maxH/H)`; at the limit the
  text overflows.

Text Autosize interacts by its own order (`blocks.text.autosize_order`):
font-first shrinks the font at the nominal box first and only then grows the
box at the minimum font; container-first grows the box at the nominal font
first and only then shrinks the font. The font never grows back up. Anchors
and pins are the placement rules of the resolved scene: the pinned edge or
point stays put, dependents follow. Shrinking text shrinks the box back to
nominal W and H, never below. The search is bounded (12 steps per axis, 1 px
width tolerance) and cached on text, W, H, maxW, maxH, nominal font, min size,
text order, grow order and text transform.

Auto size is measured in the browser. `_containerSize` is the container size
source; text autosize is `_fitPanelText`/`autoFitText`. Python `container_size`
previews the nominal box only; the grown width and height reach the Designer
overlay through `reportGrownRects()`, never through the theme file.


## S3: text visibility/opacity removed; autosize model; width

- **blocks.text.visible** and **blocks.text.opacity** are **ignored** by
  renderer, schema effects and resolver; not removed from stored files; no
  migration, no rewrite on load. Container `visible` + `opacity` control the
  content. Verse-number `visible`/`opacity` unchanged. Container `visible`
  still hides; (S2 `effective_visible`/`effective_opacity` for containers/
  groups unaffected). Text panel no longer shows a Visible/Opacity switch in
  a Visibility section.
  math change in S3** (S4); ignored by UI.
- **`blocks.text.autosize`** (boolean, default `true`): font shrinks to
  `min_size` vs container grows; **`blocks.text.autosize_order`**: enum
  `"font-first"` (default, matches current `_fitPanelText`) | `"container-
  first"`; panel-only in S3; stored; keyed; no renderer layout change (S4).
  Caption under Resize order: "Font shrinks first." / "Container grows
  first.". Min size + Resize order shown only when Autosize on.
- **Container `autosize`** (boolean, container Size): reuses existing
  `max_width`/`max_height`; shown when on; no such key existed before;
  absent key: `effective_container_autosize` on if `autosize` set, else on
  if `max_width` or `max_height` set, else off; not rewritten on load; no
  layout math change. Old files with max + no autosize render identically.
- **Text panel width** 1.5x default (256->384).

## S3b

Container **`autosize`**: standalone Max width/height; reuse `max_width`/
`max_height`; effective `effective_container_autosize`; absent key + max
set => on; not rewritten; no schema change; panels-only. Text **`autosize_
order`** `"font-first"`|`"container-first"`; min size + order shown only when
`autosize` on, lazy; caption. FIX1 `aspectLock`/`aspectRatio`/`ratioLimit`/
`autoOrder` survive; Lock ratio one revision.

## S5 (superseded by S9)
The four R3 keys and their hidden controls are deleted; `grow_order` replaces
them and the renderer implements it.

## Height growth (S4a1, height axis only)

Opt-in. Growth runs only when all three are true: `blocks.text.autosize` is
not `false`, the container is effectively autosizing, and `max_height` is
set. Effective container autosize: an explicit `container.autosize` wins;
when the key is absent, a set `max_width` or `max_height` turns it on; with
neither, it is off. The stored keys are read, never rewritten.

- `blocks.text.size` is the nominal font size; `blocks.text.min_size` is the
  floor. The font only shrinks inside that range in growth mode.
- `container.height` is the nominal box height; `container.max_height` is the
  ceiling. The box only grows up to it; unset means the canvas height (see the
  Size table above).
- `blocks.text.autosize_order` selects the order. Absent means
  `"font-first"`.
- `font-first`: shrink the font to `min_size` if needed. If the text still
  overflows, grow the box height up to `max_height`.
- `container-first`: at the nominal font, grow the box height up to
  `max_height`. If the text still overflows, shrink the font to `min_size`.
- Both limits reached: the text overflows and is clipped exactly as today.
- `blocks.text.autosize` false: the font stays nominal. Container `autosize`
  absent or false: the box never grows and the existing fit-to-panel path is
  unchanged.
- `blocks.text.max_lines` is the final crop: autosize runs first on the
  whole text (the box may grow, the font may shrink), then the clamp hides
  lines beyond N. A box can therefore be larger than the N lines it shows.
- The grown height is placed by the normal scene pass, so anchored and tied
  containers keep their pinned edge.
- The font search is bounded: at most 12 probes, 0.5 px tolerance.
- Width growth is not implemented in this change; `max_width` only enables
  effective container autosize, it does not grow the box.

## S6a A3: max_size removed
`blocks.text.max_size` is removed from schema, panel, bundled themes,
fixtures and examples. The renderer no longer reads it; nominal `size` is the
maximum font size. No migration. SCHEMA_VERSION stays 2.

## S7a: container growth without text autosize
With `container.autosize: true` and `max_height` set, the container grows in
height to contain the text up to `max_height` even when `blocks.text.autosize`
is false. In that case the font stays exactly nominal Size and only the box
grows; past `max_height` the text overflows as before. The stored container
height is never changed by growth. Painted scene rects are reported to the
Designer overlay through `reportGrownRects()` -> `grown_rects`, keyed so no
update is emitted when the rect is unchanged.

## S7b: Min size only while Autosize is on
When `blocks.text.autosize` is false, Size ranges from 5 px (0 em) up; `min_size`
is hidden and ignored, and schema load does not clamp Size against it. When
Autosize is switched on, the panel writes `min_size` equal to the current Size
in the same revision as the switch. While on, Size cannot go below Min size and
Min size cannot exceed Size. The renderer reads `min_size` only when text
autosize is on.

## S7c: Style and Transform chips
Font Style is a multiselect chip group: Bold writes `weight` 700 (or 400 off),
Italic writes `font_style: italic|normal`. Weight remains its own row.
Decoration is single-select: None, Underline, Strikethrough write
`text_decoration: none|underline|line-through`. Transform is single-select:
Upper, Lower, Title,
Sentence, Original stored as `text_transform: upper|lower|title|sentence|
original` (default `original`). Transform is applied before measuring and
fitting. Sentence uppercases the first letter after sentence boundaries.

## S7d: container min_width/min_height removed
Containers no longer have `min_width` or `min_height`. Schema validation,
defaults, panel Size rows, Python resolver, renderer, resize bounds, bundled
themes and fixtures were updated. `max_width` and `max_height` remain.

## S7e: unit-aware steps and the em reference table
Length fields with `em` use step 0.1; Ctrl+arrow (or Alt) uses 0.01. `px`
Size minimum is 5. Unit switching calls `schema.convert_length(value, old,
new, axis_total, em_ref=...)`; px <-> em uses the same reference the CSS
renderer resolves, so a switch does not change the painted size.

Measured with `tools/s7e_em_probe.py` against the shipped
`display/display.js` (headless Chrome, real `applyTheme` + `handlePayload`).
`ref` is computed px per authored em. `before` is the old fitter, which
read the em number as px; `after` is the shipped fitter.

| Field (path leaf) | CSS basis | ref (px) | before | after |
|---|---|---|---|---|
| `size` (any block) | parent font on the preview stage | 16 | `2em` painted 2 px (ref 1) | `2em` paints 32 px (ref 16) |
| `letter_spacing` (any block) | the element's own font size | authored Size (default 40) | 40 px per em | 40 px per em |
| `word_spacing` (any block) | the element's own font size | authored Size (default 40) | 40 px per em | 40 px per em |
| margin sides (`margin_left`, `margin_right`, `margin_top`, `margin_bottom`) | the element's own font size | authored Size (default 40) | CSS resolves, e.g. 40 px per em on a 40 px block | unchanged |
| `translation.margin_left` | translation's own font size | translation Size (16 default) | legacy block only; a v2 one-type container has no translation block, so it has no painted effect | unchanged |
| block `padding` / `padding_*` sides | CSS would use the element's own font size | n/a | px only: the renderer appends `px` to the authored number, so an em value is invalid and paints 0 | unchanged, panel exposes px only |
| `groups.<id>.padding` / `border_padding` | none | n/a | px only | px only |
| `width` / `height` and offsets | canvas axis for `%`, font size irrelevant | n/a | `%` is canvas width/height, not em | unchanged |

`em_reference(theme, path)` returns 16 for `size` and the selected block's
authored font size for spacing and margin sides; an absent font size uses
the stylesheet default 2.5rem = 40 px. Padding is px-only, so it is listed
for reference but never converted. The fitter stores the authored size on
the content element (`data-rc-authored-size`) and resolves it once with CSS
before writing a numeric px size, which is why autosized `em` now paints at
the authored size instead of the bare number.
