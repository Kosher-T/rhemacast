# AN1: Animation elements research

Branch `an1/animation-elements` from `a7/live-model-lazy-load` (`04db569`), the
latest accepted branch. Read-only item. No code change.

Line numbers are the files at this branch tip. The two renderer copies are
byte-identical in the shared block; `display/display.js` numbers are used and
the embedded copy in `ui/widgets/display_view.py` is the same code shifted by
its preload block.

## 1. Where the element list lives

| Place | File:line | What it declares |
|---|---|---|
| Designer "Edit" dropdown | `ui/widgets/theme_designer/animation_panel.py:468` (`_target_options`) | Container, then (only while a container exists and no block is selected) Border and Shadow, then every id in `schema.BLOCK_IDS` (Body, Text). |
| Dropdown row | `ui/widgets/theme_designer/animation_panel.py:217-220` | `PropertyRow("Edit", CompactDropdown(...))`. |
| Property targets | `ui/widgets/theme_designer/animation_panel.py:91-98` | `@border -> border.draw`, `@shadow -> shadow.bloom`, plus their labels. |
| Block labels | `ui/widgets/theme_designer/animation_panel.py:124-128` | Body, Text, Reference, Title, Translation, Verse number. |
| Blocks the renderer plays | `ui/widgets/theme_designer/animation_panel.py:86` (`RENDERED_BLOCKS`) | body, text, reference, translation. |
| Blocks that accept split | `ui/widgets/theme_designer/animation_panel.py:122` (`SPLIT_BLOCKS`) | text, reference, title, translation. |
| Schema block ids | `core/theme_schema.py:287` (`BLOCK_IDS`) | `("body", "text")`; `LEGACY_BLOCKS` at 291 rejects reference/translation/verse_num/title files. |
| Block validation | `core/theme_schema.py:1801` (`_validate_block`), animation at 2025 | Container animation at `core/theme_schema.py:2147` (`_validate_container`). |
| Assignment grammar | `core/theme_schema.py:1406` (`normalize_animation_assignment`) | entry, sustain, out, transition.in/out, split, properties. |
| Resolved library | `core/theme_schema.py:2258` (`_resolve_animation_refs`) | Resolves `use` names and emits only the referenced definitions. |
| Normalizer entry | `core/theme_schema.py:2544` (`normalize_theme`), called by the theme loader, the designer save path and the display resolver. |
| Renderer targets | `display/display.js:3790` (`_animationTargets`) | container (3800), body (3802), text/reference/translation (3805-3810). |
| Renderer element lookup | `display/display.js:3757` (`_bodyElement`), 3764 (`_blockElement`) | Body falls back to the whole container when there is no `#verse-content`; each block name maps to a DOM element. |
| Property renderer lookup | `display/display.js:3712` (`PROPERTY_ANIMATORS`) | `border.draw` only; `shadow.bloom` has no animator. |

### Where the settings are stored

- `containers[i].animation` with the keys `entry`, `sustain`, `out`,
  `transition.in`, `transition.out`, `split`, `properties.<track id>`.
- `containers[i].blocks.<block>.animation` with the same keys (`split` only on
  text-bearing blocks).
- `animations.<name>` is the theme's definition library; a slot references it
  by name (`"fade_up"` or `{"use": "fade_up", ...}`) or carries an inline
  definition (`{"type": "fade_in", ...}`).
- `motion` is theme-level, not per element: `in_out`, `transition`,
  `overlap_in_offset_ms`, `sustain_when_cloaked`, `deck_steps`.

## 2. Animation inventory

`core/animation_registry.py:247` (`ANIMATION_SPECS`) holds every slot animation.
Two property tracks are implemented on top (`display/display.js:3712`).

| Animation | Kind | Entry | Transition in | Sustain | Transition out | Exit |
|---|---|---|---|---|---|---|
| fade_in | slot preset | yes | yes | yes | yes | yes |
| fade_out | slot preset | yes | yes | yes | yes | yes |
| fade_up | slot preset | yes | yes | yes | yes | yes |
| fade_down | slot preset | yes | yes | yes | yes | yes |
| scale_up | slot preset | yes | yes | yes | yes | yes |
| scale_down | slot preset | yes | yes | yes | yes | yes |
| slide_up | slot preset | yes | yes | yes | yes | yes |
| slide_down | slot preset | yes | yes | yes | yes | yes |
| typewriter | slot | yes | yes | yes | no (disabled, `ui/theme_kit/animation_phase.py:54` `_OFF_PHASES` and `display/display.js:3398-3406`) | no |
| custom | slot (keyframes) | yes | yes | yes | yes | yes |
| border.draw | property track | yes | yes | yes | yes | yes (one `phase` field per track) |
| shadow.bloom | property track | never played: no animator in either renderer |

Total: 10 slot types plus 2 property track ids.

### What the renderer applies where today

| Element (`kind`) | DOM target | Slot animations | Property tracks |
|---|---|---|---|
| container | `#rc-cont-<id>` | all; typewriter returns null (kind is not text-bearing) | yes (border.draw works on the border layer) |
| body | `#verse-content`, or the container itself for non-main containers | all; typewriter returns null | yes |
| text | `.verse-text` | all, including typewriter and split | yes (border.draw finds no border width on the text block and draws nothing) |
| reference | `.verse-ref-text` / `.verse-ref` | all, including typewriter | yes |
| translation | `.verse-ref-translation` / `.verse-ref` | all, including typewriter | yes |

### What is empty or broken on a border or on text

- Border: `typewriter` finds no text spans and returns null
  (`_playTypewriter` -> `_splitTypewriter`); split never builds units
  (`_layoutSplitUnits` only accepts text/reference/translation, line 2566);
  `shadow.bloom` has no animator. Preset fades/scales do move the element they
  are attached to; slides move it away from its box.
- Text: `border.draw` measures a border width of 0 on the text block and draws
  nothing (`_borderDrawMetrics` returns null); `shadow.bloom` has no animator.
  Presets, typewriter, custom and split all work.

## 3. What else lives under "Edit"

`_rebuild` (`ui/widgets/theme_designer/animation_panel.py:517`) always adds the
Motion section first (542, built at 885), for every target. Then:

- Motion rows: In / out, Transition, Deck steps, While cloaked, In offset
  (`MOTION_ROWS`, 133-150; `_build_motion_section`, 885-912).
- The in/out explanation line (`_update_motion_note`, 926) appears only when
  In / out or Transition is `overlap`; it is about the theme, not an element.
- The Split section (807) shows the `SplitEditor` for `SPLIT_BLOCKS` and a note
  for every other target. The note at 809-811 reads "Split applies to text,
  reference and translation." for every non-split target, including containers
  and Border.
- Border/Shadow targets replace the phase cards with a property track editor
  (543-546); they still get Motion.
- The phase cards (five) and the editor for the selected slot follow for block
  targets.

Motion is container-level and does not depend on the target: the only way it
could become unreachable is if the whole panel stopped rebuilding, not if one
dropdown entry is removed. The in/out note is driven by `motion` values and the
split note by the target.

## 4. Hardcoded content type names in the tab

- `BLOCK_LABELS` (124): Body, Text, Reference, Title, Translation, Verse number.
- `RENDERED_BLOCKS` (86) and `SPLIT_BLOCKS` (122): block ids that are content
  names in the old model.
- The split caption at 811: "text, reference and translation".
- `ui/theme_kit/animation_phase.py:45` (`INLINE_TYPES`): a second copy of the
  animation type list, not the content type registry.
- `ui/theme_kit/preview_manager.py:55` walks container and every block by name.

The A2 content type registry (`core/content_types.py`) is the source for
content names; the Designer should read it (or the new element registry, which
names elements rather than content types) instead of these literals.

## 5. Bundled and fixture themes with animation on elements that will be removed

Scanned every theme-shaped JSON in `themes/`, `docs/theme_schema_examples/`
and `windows_update/themes/`:

| File | Data |
|---|---|
| `docs/theme_schema_examples/two_container_scripture.json` | container `animation.entry` and `animation.out` on both containers |
| `docs/theme_schema_examples/song_slides.json` | text block entry/out (kept element) |

`themes/_shared/animations.json` holds definitions only, no assignments.
`core/builtin_themes.py` ships no animations. `windows_update/themes/*` carry
no animation assignments. `themes/` in this worktree has only the
operator-owned `template.json` and `_shared`.

Test themes that assign animation to a removed element (container slots or the
body block): `tests/test_theme_designer_m1.py`, `test_theme_designer_stage3.py`,
`test_theme_designer_stage4.py`, `test_theme_designer_preview.py`,
`test_theme_v2_designer_roundtrip.py`, `test_theme_v2_schema.py` (body split),
`test_theme_v2_shared.py`, `test_theme_v2_security.py`, `test_motion_state.py`,
`test_animation_registry.py`. No tracked theme or fixture stores a
`shadow.bloom` track.

## Answers in one line each

- Element list: the dropdown at `animation_panel.py:468`, the schema blocks at
  `theme_schema.py:287`, the renderer targets at `display.js:3790`.
- Storage: `containers[i].animation.*` and `blocks.<block>.animation.*`.
- Animations: 10 slot types and 2 property tracks; typewriter is the only
  phase-restricted one (not on out phases); `shadow.bloom` never plays.
- Border makes sense for border.draw and box-level fades/scales; typing, split
  and shadow do not. Text makes sense for every slot type including typewriter
  and split; border.draw and shadow do not.
- Motion is always shown and belongs to the container/theme, not to an
  element; removing "Container" from the dropdown does not remove it.
- Content type names are hardcoded in `BLOCK_LABELS`, `RENDERED_BLOCKS`,
  `SPLIT_BLOCKS`, the split caption and `INLINE_TYPES`.
- Two tracked theme examples and many test themes carry animation for
  elements this task removes.

## The element registry

`core/animation_elements.py` is the one place an element or its animation list
is declared. It holds `ElementSpec` records (Text and Border), a slot
animation map (`ANIMATION_ELEMENTS`: animation id to the elements it can move),
a property track map (`PROPERTY_ANIMATIONS`) and the phase restrictions
(`PHASE_RESTRICTIONS`, the typewriter on out phases). The phase cards, the
schema normalizer and the renderer's element lookup read it.

### Compatibility table

| Animation | Text | Border | Why |
|---|---|---|---|
| fade_in | yes | yes | opacity works on any painted element |
| fade_out | yes | yes | same |
| scale_up | yes | yes | transform from an origin works on the border layer |
| scale_down | yes | yes | same |
| fade_up | yes | no | a border that drifts is not a border |
| fade_down | yes | no | same |
| slide_up | yes | no | moves the box away from its geometry |
| slide_down | yes | no | same |
| typewriter | yes | no | a border has no characters to reveal |
| custom | yes | no | KOSHER-DECIDES: arbitrary keyframes on a line are unpredictable |
| border.draw | no | yes | it draws the border path |
| shadow.bloom | no | no | no renderer animator, and the element is removed |

A border fade or scale is offered because it moves the border layer, not the
whole container. Border animations that would only make sense with a new
border-specific channel are listed under KOSHER DECIDES in the report.

### How to add an element

1. Add one `ElementSpec` to `ELEMENTS` in `core/animation_elements.py`
   (`id`, `label`, `target`, `empty_note`, and the `slot_phases`,
   `property_tracks` or `split` flags).
2. Add its target resolver to `_animationTargets` in both renderer copies
   (`display/display.js` and the embedded copy in `ui/widgets/display_view.py`);
   the registry ships the element list to the page, the resolver only finds the
   DOM node for a `target` strategy.
3. If it stores settings at a new path, teach `animation_panel.py` the path.
   The chips, the animation lists and the empty note come from the registry.

### How to add an animation

1. Add its `AnimationSpec` to `core/animation_registry.py` (parameters,
   keyframes, defaults).
2. Add one line to `ANIMATION_ELEMENTS` (or `PROPERTY_ANIMATIONS` for a
   property track) in `core/animation_elements.py` naming the elements it can
   move. The Designer lists it only for those elements and the normalizer
   treats it as none everywhere else.
3. If it needs a renderer path, implement it in `PROPERTY_ANIMATORS` or the
   keyframe player in both renderer copies. No UI list needs editing.

## What normalization does to old data

`normalize_theme` is the renderer's gate, so it drops what no element can run
(a note is reported, the raw file is not rewritten):

| Stored data | Result |
|---|---|
| `containers[].animation.entry/sustain/out/transition` of a type Border supports (fade, scale, custom) | kept; the renderer plays it on the border layer |
| `containers[].animation.*` of a text-only type (typewriter, fade up/down, slide) | dropped, inline at normalize or a named `use` after the library resolves |
| `containers[].animation.split` | dropped: Border is not splittable |
| `containers[].animation.properties["border.draw"]` | kept and played on the border layer |
| `containers[].animation.properties["shadow.bloom"]` | dropped: the Shadow element was removed |
| an unknown property track (`background.fade`) | kept: a newer theme may name it, and the renderer ignores what it cannot play |
| `blocks.text.animation.*` | kept for every slot type; split kept; property tracks dropped |
| `blocks.body.animation` | dropped with a note: the body element was removed |
| `reference` / `translation` blocks | already rejected as the old block format |

Recommendation, and what was done: drop the known removed settings on load.
The raw document keeps its keys until the operator saves, because the Designer
edits the raw file and the JSON tab shows it as written; the resolved theme
(what the renderer sees) never carries them.

Bundled and test themes that carried removed-element data are listed in
section 5 above. No tracked theme carries a `shadow.bloom` track.

The renderer no longer treats a whole container as an element: the Border
target is the container's border layer and the Text target is its text block.
The v1 raw-payload fallback still animates the legacy container, as A0 decided;
that path is not a v2 element.

The A0 motion guard and its allowlist name no elements, so they needed no
change (6 passed).

## Where Motion lives

Motion (In / out, Transition, Deck steps, While cloaked, In offset) is the
container's choreography, not an animation of an element. It stays the first
section of the panel, visible and editable for every container and every chip,
including a theme with no v2 container. The chips row is the panel's target
selector above it, like a tab bar; the in/out explanation line still appears
only when In / out or Transition is `overlap`.
