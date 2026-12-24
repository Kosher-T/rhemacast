# AN9: border draw stops being a separate system (item 0)

Research against the AN8 tip. Line numbers are current files before AN9
changes. Renderer numbers are `display/display.js`; the embedded copy in
`ui/widgets/display_view.py` carries the same code.

## 1. Every place the independent border-draw track lives

**Schema.** An animation assignment may carry
`properties: {"border.draw": {...}}`
(`core/theme_schema.normalize_animation_assignment`,
`core/theme_schema.py:1505-1520`). `_normalize_property_tracks`
(line 1427) requires a valid `phase` (entry, transition_in, sustain,
transition_out, out; `PROPERTY_TRACK_PHASES`, line 1417), coerces
`duration_ms` (default 600, range from `_SLOT_DURATION`) and `easing`
(default ease-out), and for `border.draw` validates `direction`
(regex `_BORDER_DRAW_RE`, line 1421), `from` (default 0) and `to`
(default 1), and drops the legacy `speed` key (line 1474). Unknown
track ids are preserved verbatim (line 1476-1477). The element filter
keeps only tracks the element declares
(`animation_elements.PROPERTY_ANIMATIONS`, `core/animation_elements.py:113`:
`border.draw` on Border, `shadow.bloom` on nothing).

**Panel UI.** When the Border element is selected and its spec declares
property tracks, `_rebuild` builds the standalone section
(`animation_panel.py:898` calls `_build_property_section`, line 1019):
Phase dropdown, Direction dropdown, From/To number fields, Duration,
Easing, Remove track button. Backing code: `_property_track_id`
(line 983), `_property_track` (991), `_track_defaults` (999),
`_on_track_changed` (1110s), `_write_track`, `_remove_track`,
`_sync_property_section`, plus `_property_section`/
`_property_controls` state (lines 170-171, reset at 856-857). The
panel's AN8 focus tracking also has a property-section branch
(lines 458-459) and `_phase_has_loop_content` checks the track
(lines 494-500). Help keys `border.draw.*` live in
`ui/theme_kit/parameter_help.py:266-275, 368-375`.

**Renderer.** The property-track system in `display/display.js`:

- `PROPERTY_ANIMATORS` (line 3777): the single animator
  `"border.draw" -> {play: _playBorderDraw, duration: _borderDrawDuration}`.
- `_playBorderDraw` (line 3661) and `_applyBorderDrawOverlay`
  (line 3677): measure the border layer (`_borderDrawMetrics`,
  line 3612), build the rounded-rect SVG path (`_roundedRectPathData`),
  hide the static border, animate `stroke-dashoffset` from
  `1 - from` to `1 - to` with the track easing, register cleanup in
  `_propertyCleanups` (lines 3518-3545 region), and restore the static
  border when it finishes at `to >= 1` or when cancelled.
- `_borderDrawTiming` (line 3647): duration clamped 0..5000 (default
  600 when not finite), from/to clamped 0..1. **No Speed override
  remains** (AN3 removed the control; the timing reads duration only,
  though the cleanup fallback still references a `timing.delay` that
  the timing object no longer carries).
- Dispatch helpers `_hasPropertyTracks` (line 3782),
  `_playPropertyTracks` (line 3792), `_propertyPhaseDuration`
  (line 3806): a track plays only when `track.phase` equals the phase
  being played, for elements that support it, regardless of that
  phase's slot.
- Call sites: `_runAnimation` (line 4007, tracks play even when the
  slot is empty), `_collectTransitionOut` (3942), `_collectExit`
  (3965), `_playOutPlan` path (4154), exit path (4249), sustain
  targets and start (5454, 5494), the pair finish in `handlePayload`
  (5717), and the Designer preview (`_previewPlan` 5792,
  `_previewDuration` 5802, collectors 5839, entry plan 5871, sustain
  preview 5963).
- AN7 additions: `previewLoop`/`previewPlayAll` include property
  tracks per phase the same way (`_playPropertyTracks(... "sustain")`
  in `_playAllSustainUnder`, `_propertyPhaseDuration` in the shown
  dwell), reported in AN7 research as "previewReplay already covers
  both per phase".

**Normalize and conversion.** `normalize_theme` reaches the track
through `normalize_animation_assignment` above (container assignments
are normalized as the Border element, text blocks as Text, whose
tracks are dropped with a note). No conversion to slots exists today:
`inline_animation_references` (`theme_schema.py:2402`) walks slots and
split parts but never touches `properties`.

## 2. Can border draw be an AN4 definition? Role evidence first

AN4's primitive vocabulary already includes `border`
(`core/animation_definitions.py:45-48`, validated 0..1 at line 377;
guide `docs/animation_definition_guide.md:91`), described as "border
draw progress" played by WAAPI. In the current renderer that claim is
not true: `_framesForDefinition`/`_keyframeFrames`
(`display.js:3118-3148`) map only opacity, translate, rotate, scale
and blur into WAAPI frames, so a definition track key `border` today
produces progress-free frames and draws nothing. The reveal primitive
shows the intended pattern: definitions carrying `reveal` dispatch to
their own player in `_playElementAnimation` (line 3469-3475) instead
of WAAPI. A `border` primitive needs the same dispatch to the existing
overlay player, with parameters read from the slot (direction, from,
to, duration, easing). That is primitive dispatch, the same shape as
reveal, not a border-specific branch in selection, validation or UI.

Role classification, from evidence not assumption:

- `_applyBorderDrawOverlay` animates `stroke-dashoffset` from
  `1 - from` to `1 - to` (display.js, overlay creation and animate
  call). With pathLength 1, offset 1 draws nothing and offset 0 draws
  the full ring. So `from 0 -> to 1` starts with no border drawn and
  ends with the full border: content arrives. `from 1 -> to 0` starts
  full and erases to nothing: content leaves.
- AN3's role table already records exactly this
  (`docs/AN3_animation_panel.md:154`: border.draw stroke offset
  `1-from` to `1-to`, "IN when from < to, OUT when from > to"), and
  the AN3 pattern classifies Fade In/Fade Out the same way
  (first state blank, last state content = IN; reverse = OUT).
- `from == to` produces no animation in the current player
  (`animate` is false when `from === to`, line 3669): a static partial
  overlay when `to < 1`, nothing visible when `to == 1`. That is a
  static state, not a motion role.

**Chosen shape: two definitions**, mirroring Fade In/Fade Out rather
than one definition with free From/To parameters. A definition's role
is fixed at declaration (`core/animation_definitions.py` ROLES), and
the phase cards filter by it; a single definition whose From/To
parameters could flip the sign per slot would let an IN-role choice
undraw during Entry, breaking the role guarantee AN3 built. Two
definitions keep the guarantee structural:

- `border_draw_in` (label "Border Draw In", role `in`, elements
  `[border]`): tracks `border 0 -> 1`, custom params Direction
  (enum, the same ten direction values the track validated), From
  (default 0), To (default 1). The From/To defaults encode the role;
  the parameters still carry converted values verbatim.
- `border_draw_out` (label "Border Draw Out", role `out`): tracks
  `border 1 -> 0`, same params with defaults From 1, To 0.

Common params Duration (default 600) and Easing (default ease-out)
sit in `params` exactly like every preset, so the AN3 card owns
Duration (0 to 3000 through the card range, 50 ms minimum once
chosen) and Easing. No sustain-role border definition: Sustain offers
no built-in today (AN3 gap, still open); a track whose old phase was
sustain converts to... see item 3 note below.

## 3. The Border chip already hosts everything needed

Confirmed, no panel invention required:

- Element chips Text/Border come from `core/animation_elements.py`
  (`ELEMENTS`, Text at line 80, Border at 87 with `slot_phases=True`
  and `property_tracks=True` today). After the change Border simply
  has `property_tracks=False` (or the flag goes away with its last
  user), and the same five phase cards build for Border as for Text.
- `_build_phase_cards` (`animation_panel.py:763`) already filters
  offered types by element support and by `PHASE_ROLES`
  (entry/transition_in = IN, sustain = SUSTAIN, transition_out/out =
  OUT, lines 68-74). A border definition with elements `[border]`
  and role in/out appears in exactly the right dropdowns.
- The card's ParamForm is generated from the definition
  (`registry.spec_from_definition`, `core/animation_registry.py:221`;
  `ParamForm` at `ui/widgets/theme_designer/param_form.py:50`), driven
  by the definition's `custom` params, the same generator AN4 uses
  for typewriter cursor params (enum chips/dropdown, number fields
  with min/max/step). Direction as an enum with the ten legacy values
  and From/To as numbers with min 0, max 1, step 0.05 fit it directly.
- Renderer dispatch by element already exists: Border targets resolve
  to `.rc-border-layer` (`_animationTargets`, display.js:3868), and
  `_playBorderDraw` already measures that layer. The slot player
  gains one primitive dispatch beside the reveal dispatch; slot
  resolution, role guard (`_playElementAnimation` lines 3462-3465),
  duration totals (`_phaseDuration` with a played handle's `total`,
  the AN5 reveal pattern) and preview branches need no Border inputs.

## 4. What stored themes actually contain today

Scanned every JSON under `themes/`, `docs/theme_schema_examples/` and
`windows_update/themes/`, plus Python test fixtures:

- `themes/template.json` (working tree, operator-owned; the committed
  HEAD version has no track and no motion block): container 0
  (`verse`, painting 6px dotted border) carries
  `animation.properties["border.draw"] = {phase: "entry",
  duration_ms: 1000, delay_ms: 0, easing: "spring",
  direction: "counterclockwise", from: 0, to: 1, speed: 600.0}`.
  All phase slots on all three containers are absent. This is the
  track AN8 reproduced.
- No other tracked theme file stores a border.draw track.
- Test fixtures: `tests/test_theme_v2_border_draw.py` (track-driven
  Chrome coverage), `tests/test_theme_v2_property_tracks.py`
  (normalize behaviour for tracks), `tests/test_theme_designer_stage3.py`
  (a stage3 theme with a border.draw track), AN1/AN2/AN3 tests hitting
  track ids and help keys, and the AN7/AN8 suites' fixtures built in
  this branch series. These encode the old system and are updated to
  the slot model as part of items 1-3, preserving their assertions'
  intent (same drawn behaviour, new storage).

Conversion rule that follows (item 3 implements it): on load
(`inline_animation_references` for the Designer document and
`normalize_animation_assignment` for the renderer/tabs gate, sharing
one helper), a `border.draw` track becomes the slot for its phase:
`from < to` picks `border_draw_in`, `from > to` picks
`border_draw_out`, `from == to` picks the IN definition when
`to >= 0.5` else OUT (the carried From/To parameters preserve the
exact static state either way). Direction, from, to, duration_ms and
easing carry over verbatim; legacy `speed`/`delay_ms` keys are
dropped (the renderer already ignores both today). If the target
slot is already occupied, the slot wins and the track is dropped with
a report note: the unified model has one choice per phase, and the
slot is the choice the operator sees. A sustain-phase track has no
sustain-role definition to convert into; it converts to the IN or OUT
definition by sign and would then be role-dropped by the normalizer
for the sustain phase with its note, which is announced in the
conversion report rather than silently kept. (No shipped or fixture
theme stores a sustain-phase track; the template's is entry.)
