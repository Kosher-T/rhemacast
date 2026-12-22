# AN3: Animation panel research

Branch `an3/animation-panel` from `an2/parameter-help` (`57eeb53`), the latest
accepted branch. Read-only item. No code change. No push.

Line numbers are the files at this branch tip. The two renderer copies are
byte-identical in the shared block; `display/display.js` numbers are used and
the embedded copy in `ui/widgets/display_view.py` is the same code shifted by
its preload block.

The three screenshots were not delivered in this session, so no image was
opened (`agent_viewed` is false everywhere) and the questions below are
answered from the code and from the written description.

## 1. The purple bar beside the phase name

`ui/theme_kit/animation_phase.py:131` (`_PhaseHeader`) is the collapsed phase
line. Its `paintEvent` (171-250) draws the chevron, the phase name, the type
chip and then a timing track (226-246):

- the track is the full remaining width;
- the delay part is painted `TEXT_MUTED` and the duration part `ACCENT` (the
  purple), proportionally to `delay + duration`;
- it appears only when the phase is active and `delay` or `duration` is
  non-zero.

The values come from `set_summary` (`animation_phase.py:153`), fed by
`_sync` (`animation_phase.py:752-756`) from the *effective* definition. So it
is a picture of Delay + Duration, not of what plays: it includes Delay (being
removed), it goes blank when the Duration box shows 0 even though the renderer
plays the type's default, and it ignores the real per-unit sequencing (split,
overlap offset). It is a decorative second reading of two numbers that the
rows below it already show, and it is wrong whenever they are.

## 2. Duration per animation

| Animation | Driver | Where Duration is applied | Does it mean start to finish? |
|---|---|---|---|
| presets and custom | WAAPI | `_playElementAnimation`, `display.js:3409-3431`: `duration` is the WAAPI duration, `delay` is a separate WAAPI delay, `fill: both` | No: the visible run is `delay + duration` (the delay holds the first frame) |
| typewriter | rAF + timers | `_playTypewriter`, `display.js:3265-3389`: reveal count is `elapsed / total` (3273, 3337), a `finishTimer` at `delay + total + 50` (3374), cursor blink interval and `hide_after` after the reveal | The reveal is spread over Duration, but it starts after Delay and the hard finish is 50 ms late |
| border.draw | SVG path WAAPI + timer | `_borderDrawTiming`, `display.js:3575-3593`: `duration` from the track, then **overwritten by `perimeter / speed * 1000` when Speed > 0**; `delay` added (3587-3592) | No: Speed overrides Duration, and Delay adds to it |
| sustain | WAAPI, infinite iterations | `_startSustain`, `display.js:5389-5405`, `iterations: Infinity` | One cycle equals Duration; the phase never ends (that is what sustain means) |
| split | WAAPI per unit | `_runSplitAnimation`, `display.js:2602-2630`: each unit gets `delay = def.delay + index * stagger` and the full Duration | No: the last unit ends at `(units-1) * stagger + duration` |
| phase sequencing | `setTimeout` | `_phaseDuration`, `display.js:3434-3438` = `delay + duration`; used by `_runAnimation` (3923), `_playOutPlan` (4060), `_runExitAnimation` (4156), `handlePayload` (5476, 5624), preview (5698, 5709) | No: Delay is part of the phase length |
| overlap | timers | `_runOverlapPair`, `display.js:4074-4137`: the offset is `motion.overlap_in_offset_ms`, separate from each phase's Duration | Yes for each phase; the offset is a separate motion setting |

Why the box "does nothing":

1. An inline animation starts with `{"type": ...}` and no duration, so the
   card shows the NumberField default 0 (`animation_phase.py:762`,
   `_value` at 674-692), while the renderer falls back to
   `RC_ANIM_DEFAULTS.duration_ms` (600) or `typewriter_duration_ms` (900)
   (`display.js:3409`, `3273`).
2. For border.draw, Speed wins over Duration (`display.js:3581-3585`).
3. Delay adds to the visible run, so the total is not the Duration.
4. For split, the stagger adds to the last unit's end.
5. Scrub previews are emitted by the card but the panel never connects
   `card.preview` (`animation_panel.py:659-663` connects only `changed` and
   `replay`), so a drag does not refresh the preview until release.

WAAPI animations: every preset and custom slot, every sustain cycle and every
split unit, plus border.draw's SVG path. JS-timer animations: typewriter
(rAF + `setTimeout`/`setInterval`), the phase gate, overlap timers, the exit
hide timer.

## 3. Delay and Origin

Delay:

- UI: the card's Delay row (`animation_phase.py:408-418`), card-owned so
  ParamForm excludes it (`CARD_OWNED_PARAMS`, `animation_panel.py:80`); the
  border.draw Delay field (`animation_panel.py:777-785`).
- Registry: `_delay()` (`core/animation_registry.py:137-140`), in every
  preset, typewriter and custom spec, and `SLOT_PARAMS` (282-286).
- Schema: definition validation (`theme_schema.py:1081-1086`), slot override
  (`_normalize_slot`, `theme_schema.py:1219-1228`), `_SLOT_DELAY`
  (`theme_schema.py` near 979), border.draw track.
- Normalizer: the same `_normalize_slot`; `_resolve_animation_refs` keeps it
  through `use` slots.
- Renderer: WAAPI delay (`display.js:3410-3411, 3421`), typewriter
  (`3274, 3332, 3374, 3379-3383`), border.draw (`3578, 3587-3592`), split
  (`2616-2620`), `_phaseDuration` (`3436-3437`), `_runSplitAnimation`.
- Designer: `_definition` (`animation_panel.py:174`), the card row, the
  border draw field.
- Shared/bundled data: all 12 entries in `themes/_shared/animations.json`
  carry `delay_ms`; `docs/theme_schema_examples/shared/animations.json` too;
  `themes/template.json` has one `delay_ms` on its border.draw track
  (operator-owned, left alone).
- Tests: `tests/test_animation_registry.py`, `test_theme_v2_property_tracks.py`,
  `test_theme_designer_stage3.py`, `test_an1_renderer_elements.py`,
  `test_display_js.py`, `test_motion_state.py`, the harness theme.

Origin:

- UI: the card's Origin chip row (`animation_phase.py:430-446`), card-owned.
- Registry: `_origin()` (`animation_registry.py:149-152`), on every preset and
  custom spec, `ORIGIN_VALUES` (114-117).
- Schema: definition validation for custom (1110-1114) and preset (1150-1154);
  not part of a `use` override (`_normalize_slot` drops it, 1218-1232).
- Renderer: `el.style.transformOrigin = def.origin` (`display.js:3429`).
- Designer: `_definition` (`animation_panel.py:176`), chips.
- Data: 12 shared animation entries, 2 example entries. Template has none.
- Tests: `test_animation_registry.py`, `test_theme_designer_stage3.py`
  (`entry._origin_options`), schema tests.
- Because the schema drops an Origin override written by the card, a chip
  change on a named animation was written to the slot and then lost on
  load: a control that did not survive its own save.

## 4. Built-in / shared / inline

- Inline: the slot itself holds a definition with `type`
  (`{"type": "typewriter", ...}`), under
  `containers[i].animation.<phase>` or `blocks.text.animation.<phase>`.
- Theme library: `theme["animations"]` holds named definitions; a slot
  references one as `"name"` or `{"use": "name", ...}`.
- Shared library: `themes/_shared/animations.json`, loaded by
  `core/theme_shared.load_family` and passed to the normalizer; it is never
  written into the theme.
- Built-ins: `registry.default_definitions()` (`animation_registry.py:330`),
  generated from the registry, offered by the Designer without being stored.
- The Designer merges all three in `definitions_for`
  (`animation_panel.py:42-67`). `_selector_options`
  (`animation_phase.py:694-725`) groups them as Theme / Shared / Built-in /
  Inline custom.
- "Copy into theme" (`animation_panel.py:1176-1211`) copies the definition
  into `theme["animations"]` under a unique name and repoints the slot to it
  (keeping `duration_ms`/`easing` overrides).
- How many tracked themes reference a built-in or shared animation now:
  `themes/` has none (`template.json` has no `use`); one docs example
  (`docs/theme_schema_examples/two_container_scripture.json`, 2 slots) does;
  `windows_update/themes/` has none. Nine test files build such references.
- The v1 fallback (`_applyAnimation`, `_injectAnimStyle`,
  `ANIM_KEYFRAMES`, `display.js:2825-2886`) still exists for raw v1 payloads
  and stays.

## 5. What each animation actually does

From `_PRESET_KEYFRAMES` (`animation_registry.py:157-182`), the typewriter
reveal (`display.js:3265-3389`), custom frames, and border.draw
(`display.js:3595-3705`):

| Animation | First state | Last state | Role |
|---|---|---|---|
| fade_in | opacity 0 | opacity base | IN |
| fade_out | opacity base | opacity 0 | OUT |
| fade_up | opacity 0, y +20 | opacity base, y 0 | IN |
| fade_down | opacity base, y 0 | opacity 0, y +20 | OUT |
| scale_up | opacity 0, scale .85 | opacity base, scale 1 | IN |
| scale_down | opacity base, scale 1 | opacity 0, scale .85 | OUT |
| slide_up | y 100% | y 0 | IN |
| slide_down | y 0 | y 100% | OUT |
| typewriter | spans hidden | all spans visible | IN |
| custom | authored first frame | authored last frame | depends on the frames (default 0 -> base is IN) |
| border.draw | stroke offset `1-from` | stroke offset `1-to` | IN when from < to, OUT when from > to |

No current animation loops by itself, so no type is a SUSTAIN today; sustain
works by repeating any type with infinite iterations.

## 6. Container selection in the middle pane

The middle pane is `ContainerWorkspace`
(`ui/widgets/theme_designer/container_workspace.py:58`). It owns the only
selection state, `_selected_id` (set in `_refresh_from_document`, 155-165 and
`_select`, 355-372).

- The picker is `ContainerStrip`
  (`ui/theme_kit/container_canvas.py:993`), the "Containers" list on the Stage's
  right bar: one row per container with select, visibility, reorder, add,
  duplicate and delete.
- The Stage (`StageView`) selects the same container by click, and the
  container text parameters (`ThemePropertyEditor(text_only=True)`) follow.
- `_select` sets the Stage, the strip and the text panel, then emits
  `container_selected`; `ThemeDesignerTab._on_container_selected`
  (`ui/tabs/theme_designer_tab.py:1000-1017`) forwards it to
  `AnimationPanel.set_container`.
- A group selection (`select_group`, 384-395) uses the same id but hides the
  content parameters; the animations panel is told the group id too
  (`theme_designer_tab.py:1054`).

So the reusable picker is `ContainerStrip` and the state to share is the
tab's `_selected_container_id` / the workspace's `_selected_id`.

## 7. The Duration box

The control is `NumberField` (`ui/theme_kit/number_field.py:131`), built in
`animation_phase.py:395-406`: `minimum`/`maximum` from the registry (0/5000),
`step=50`, `coarse_step=500`, `integer=True`, `suffix="ms"`.

| Way in | Code | Behaviour today |
|---|---|---|
| typing | double-click `_begin_typing` (583), Enter/focus-out `_commit_typing` (604) | parses, rounds to int, clamps; **never snaps to the step** |
| arrows | `_key_step` (673), `_step_by` (651) | one step (50), Shift 500, Alt/Ctrl 5; clamps |
| wheel | `_wheel` (830) | only when the field or unit has focus; one step per notch |
| drag | `_scrub_press/move/release` (706-828) | previews while dragging, commits on release |
| hold | repeated arrows/wheel | each step is a `changed`; `ThemeDocument` merges the burst into one undo entry (`document.py:332-355`, 600 ms) |
| unit | fixed `ms` suffix, no unit selector | not editable |
| undo | `ThemeDocument` patches | one entry per typing commit; burst merged |
| preview | `duration.preview` -> card `preview` | card emits, panel ignores it |

Reproduced with real QTest events on a shown panel (Inline Typewriter):

- the box shows `0` while the slot is `{"type": "typewriter"}` and the
  renderer plays 900 ms;
- typing `637` and Enter leaves `637` (no snap; the document stores 637);
- Up from 637 gives `687` (step applied to an off-grid value);
- the scrub emits `preview` with 1187 but the document stays at 687: the
  preview write calls `_sync`, which resets the field's scrub state, so the
  release is ignored and the box and the document disagree;
- wheel without focus does nothing.

What is not buggy: clamping to 0..5000 works, empty/invalid text reverts,
Escape reverts, and the burst merge already follows the S13 rule.

## 8. Stray captions in the panel

| Caption | Where | Why it is there / what it means |
|---|---|---|
| "This container shows no text." | `animation_elements.py` `empty_note`, shown by `animation_panel.py:595-597` | the selected element paints nothing |
| "This container draws no border." | same | same |
| "`<Block>` has no animation element." | `animation_panel.py:587-590` | a left-panel block (Body) has no element |
| "This theme has no v2 container; animations are read-only." | `animation_panel.py:605-609` | no v2 container |
| "Speed overrides duration; 0 uses the duration above." | `animation_panel.py:798-799` | border.draw timing |
| "This track is saved here; check the renderer note." | `animation_panel.py:800-801` | unknown property track |
| "Typewriter" | `animation_phase.py:452` | section title over the card's own typewriter rows |
| "Defined by the animation. Edit as inline to change it." | `animation_phase.py:935-936` | card cursor rows when the slot is not inline |
| "Edit as inline" | `animation_phase.py:527-532` | button converting the slot |
| "Built-in or shared animation - copy it into the theme to edit." | `animation_panel.py:1108` | the read-only reason |
| "Copy into theme" | `animation_panel.py:1139-1146` | copies the definition |
| "Stored in theme animations; the rows above edit this slot." | `animation_panel.py:1163-1165` | a definition with no extra params |
| the Motion overlap line | `animation_panel.py:1046-1063` | explains the overlap offset |

The first two are honest empty notes; the built-in/shared ones disappear with
item 5; the "Typewriter" title and the card's own Reveal/Cursor rows duplicate
the ParamForm section (item 10).

## Answers in one line each

- Purple bar: `_PhaseHeader` paints Delay (muted) + Duration (accent), a false
  picture that includes Delay and ignores the real playback.
- Duration: WAAPI duration for presets/custom/split/sustain and border.draw;
  rAF spread for typewriter; phase length is `delay + duration`; Speed
  overrides border.draw; inline slots default to 0.
- Delay: card row, border.draw row, registry param, schema override and
  definition, renderer WAAPI/typewriter/border/split/phase length, shared data.
- Origin: card chips, registry param, definition validation, renderer
  transformOrigin; dropped from `use` overrides by the schema.
- Built-in/shared/inline: named library definitions from the theme, the shared
  file or the registry versus a definition stored in the slot; Copy into theme
  moves a named one into `theme["animations"]`.
- Behaviour: eight presets split 4 IN and 4 OUT, typewriter IN, custom depends
  on its frames, border.draw depends on from/to.
- Middle pane: `ContainerWorkspace._selected_id`, picked by `ContainerStrip`
  (and the Stage), shared through the tab with the animations panel.
- Duration box: `NumberField`; no step snap, 0 shown for an unset inline
  duration, preview not connected, Speed override elsewhere; clamp and revert
  work.
- Stray captions: the table in section 8.
