# KOSHER DECIDES

Open decisions the agent surfaced for Kosher to rule on, kept in one file so
they can be found and revisited later.

Rules:

- Append, never rewrite history. When Kosher rules, add the ruling under the
  item (date and what was decided) instead of deleting the question.
- Every item names its context: the feature, file or place it refers to, so it
  can be understood without the report it came from.
- Keep the agent's recommendation and why, so the decision can be
  re-evaluated later.
- This file starts with the next task. Earlier items stay in their reports.

Each item uses this shape (an indented block, so it stays readable as text):

    ### Short title

    - Where: feature / file / panel it refers to
    - Question: what needs deciding
    - Recommendation: what the agent suggests, and why
    - Ruled: open, or the date and what Kosher decided

## Open items

### Duration minimum of 50 ms once an animation is chosen

- Where: Theme Designer, Animations tab, the Duration box on every phase card
  (`ui/theme_kit/animation_phase.py`, constants in `core/constants.py`).
- Question: may the operator set 0 ms?
- Recommendation: 0 only while the phase is off. With an animation, the
  minimum is 50 ms because 0 ms is the same as None (the renderer plays
  nothing for duration <= 0), so a 0 would be a control with no effect.
- Ruled: open

### Typewriter cursor controls appear twice

- Where: Animations tab, Typewriter card (`ui/theme_kit/animation_phase.py`)
  and the embedded `ParamForm` built from `core/animation_registry.py`.
- Question: which cursor copy should stay?
- Recommendation: keep the registry-driven Cursor section (toggle plus
  Character, Color, Blink, Hide) and remove the card's Cursor chip
  (Default / None / Custom) and its Char, Color, Blink and Hide rows. The
  registry is the single source and the chip only adds a mode switch. AN3
  removed only the duplicate Reveal, as instructed.
- AN12 confirmation (2026-12-28): still duplicated, both copies live in
  the same card. Card copy: `ui/theme_kit/animation_phase.py:357`
  (build), `:1006` (sync), `:1044` (writes). ParamForm copy:
  `ui/widgets/theme_designer/animation_panel.py:1166` excludes only
  duration/easing/keyframes (`:81`), so `ui/widgets/theme_designer/`
  `param_form.py` renders the Cursor section under the card. Both write
  the same slot `cursor` dict. The card Hide field also steps by 100
  against the definition's 50. Neither copy removed in AN12; full
  evidence in `docs/AN12_typewriter_audit.md`.
- Ruled: open
- Update (typewriter-fade, 2026-12-29): Kosher ordered the cursor
  removed entirely ("Remove the cursor and all its controls"), which
  supersedes the keep-one-copy recommendation above. Both copies are
  gone for the built-in typewriter: the definition carries no cursor
  parameters or cursor part, the card's cursor host stays hidden
  (its spec has no cursor part), and the renderer ignores a stored
  cursor. The generic cursor-part machinery remains for user-defined
  definitions that declare one, and the renderer now ignores those
  too, so a user copy's cursor controls would show in the card yet do
  nothing. Question for Kosher: delete the generic cursor part (card
  host, schema validation, definition field) as well, or keep it for a
  future reveal-style primitive that uses it?
- Ruled: open (removal of the built-in cursor was ordered in the
  typewriter-fade prompt; the generic machinery question is new)

### Sustain has no animation to offer

- Where: Animations tab, the Sustain phase card, and
  `core/animation_registry.py` (`AnimationSpec.role`).
- Question: what should Sustain offer now that every animation is declared IN
  or OUT?
- Recommendation: add one deliberate SUSTAIN animation (a pulse or breathe
  that starts and ends in the same state) when the operator needs it. Do not
  reuse an IN animation: a looping Fade Out would hide the content, and a
  looping Fade In is a pulse only by accident. The card stays with no type
  until then.
- Ruled: open

### Custom's role is read from its default frames

- Where: `core/animation_registry.py` (`custom` is declared IN) and every
  phase card.
- Question: may a custom animation with OUT frames be chosen for Exit?
- Recommendation: derive a custom definition's role from its first and last
  keyframe when offering it, so an authored OUT custom appears in Exit while
  the registry declaration still describes the default. Today only the
  declared IN role is used.
- Ruled: open

### The shared animations file stays as migration input

- Where: `themes/_shared/animations.json`, `core/theme_shared.py`,
  `core/theme_schema.inline_animation_references`.
- Question: when can the shared animation family be deleted?
- Recommendation: it is no longer offered anywhere (no group in the
  dropdown, no library in the card), but old themes may still name its
  entries, and item 5 requires converting those instead of dropping them.
  Keep the file until no old theme can reference it, then remove the family.
- Ruled: 2026-12-22: a scan of every JSON in themes/ and
  windows_update/themes/ found no reference, so the file, its docs example
  and the family code were deleted; the two_container example now stores its
  definitions inline.

### Border draw has no Speed control

- Where: Animations tab, Border draw track
  (`ui/widgets/theme_designer/animation_panel.py`).
- Question: is losing pixels-per-second acceptable?
- Recommendation: yes. Speed silently overrode Duration, which contradicts
  Duration being the true run time. The track now has one timing value.
- Ruled: open

### Typewriter has no OUT counterpart

- Where: `core/animation_registry.py` (typewriter is IN) and the Exit and
  Transition out phase cards.
- Question: should Exit offer a reverse typewriter?
- Recommendation: not now. Erasing text would be a separate OUT type with its
  own renderer path; the prompt's own example of a role gap. The Exit card
  simply does not offer typewriter, which is the honest state.
- Ruled: open

### Timing modes have data but no UI yet

- Where: Animations tab phase cards (`ui/theme_kit/animation_phase.py`), the
  `timing` field in `core/animation_definitions.py`, and the Typewriter
  definition.
- Question: where does the derived readout get its unit count before playback?
- Recommendation: the panel needs the current preview sample's text to count
  units (letters, words or lines) and show an exact derived Duration. Until
  that content is wired in, no mode chip is shown, because a speed field with
  a guessed duration would be a control that lies. The format and the parser
  already accept the modes and the guide documents them.
- Ruled: open

### The custom animation keeps a dedicated timeline editor

- Where: `ui/theme_kit/animation_phase.py` and
  `ui/widgets/theme_designer/animation_panel.py`.
- Question: is a name-based special case for `custom` acceptable?
- Recommendation: yes for now. Its keyframe editor is a general widget driven
  by a `keyframes` parameter, but the card still asks for it by type. A future
  pass can key it off "this definition has a keyframes parameter" alone.
- Ruled: open

### Property tracks are not user definitions

- Where: `PROPERTY_ANIMATORS` in both renderer copies and the Border draw
  section.
- Question: can a user add a new property track (for example a colour sweep)?
- Recommendation: not by a data file. A property track is a new primitive, and
  new primitives are app development by design: one renderer function and one
  validator line. The guide says so. Revisit if users need composition without
  a code change.
- Ruled: open

### A theme stores a user animation inside the slot

- Where: `core/theme_schema.validate_animation_definition` and
  `Definition.stored_data`.
- Question: store the definition in the theme, or reference the file?
- Recommendation: store it inline. A file on one computer is not part of the
  theme, and the theme must open and play on another computer. The cost is a
  larger slot, paid only by user animations, never by built-ins.
- Ruled: open

### A user file may replace a built-in by id

- Where: `core/animation_definitions.load_definitions`.
- Question: may a user file override `fade_up`?
- Recommendation: yes, the user file wins, with a log line. It is the only way
  to tune a built-in without a second id, and the file is easy to delete.
- Ruled: 2026-12-22: no. A built-in is referenced by type only, so a replacement
  would change every theme using it and make the same theme look different on
  another computer. The file is refused with a message asking for another id.

### A per-line reveal does not regroup after a rewrap

- Where: the reveal primitive, `_revealGroups` in both renderer copies.
- Question: should a width change while a per-line reveal runs regroup the
  lines?
- Recommendation: no for now. The groups are fixed when the animation starts;
  a rewrap reflows the spans but the reveal keeps its original order and still
  completes at Duration. Regrouping mid-run would make visible text jump
  backwards. Reported by the AN5 line test.
- Ruled: open

### The derived line count is an estimate

- Where: the Timing readout, `_sample_units` in
  `ui/theme_kit/animation_phase.py`.
- Question: how exact must "about 1.4 s for the sample text" be for line units?
- Recommendation: the sample is measured without layout, so lines are counted
  from explicit breaks plus a 48 character wrap estimate. Letter and word
  counts are exact. The "about" wording and the quiet note that the real time
  follows the slide cover the difference.
- Ruled: open

### Speed mode keeps a sample Duration in the slot

- Where: a slot with `timing_mode: "speed"`, `speed` and `duration_ms`.
- Question: why store a Duration at all in speed mode?
- Recommendation: the stored Duration is the last sample-derived value, used
  by the readout, by switching back to Duration and by previews that cannot
  measure the text. Playback always recomputes from the real text and speed,
  so it is never the source of truth.
- AN12 confirmation (2026-12-28): behaviour verified in code, not changed.
  `_speed_fields()` (`ui/theme_kit/animation_phase.py:738`) writes the
  sample-derived `duration_ms` on every speed edit, snapped and clamped
  at 3000 ms (`core/constants.py:259`); `_revealTotal`
  (`display/display.js:3309`) ignores it in speed mode. The open question
  stands: whether switching back to Duration mode should adopt this
  sample-derived value or a duration measured from real text. Evidence in
  `docs/AN12_typewriter_audit.md`.
- Ruled: open

### Switching container stops a queued replay, not a playing one

- Where: Theme Designer, Animations tab preview
  (`ui/theme_kit/preview_manager.py` `cancel_replay`, called from
  `ThemeDesignerTab._on_container_selected` and `_on_group_selected`).
- Question: when the operator picks another container in the middle pane
  while a phase preview is queued or looping, should the page-side play
  already started be interrupted too?
- Recommendation: no for now. The queued replay (300 ms debounce) and the
  focus loop are cancelled and cleared, so nothing replays for the old
  container against the new selection; a single play already handed to
  the page finishes within its Duration, the same as focus leaving the
  Animations tab today. The Font/Size sections likewise rebind without
  touching the page. AN6 chose this and covers it with a real click test.
- Ruled: open

### An empty-canvas deselect leaves the Animations tab on its last container

- Where: Theme Designer, empty Stage click
  (`theme_designer_tab.py` `_on_container_selected("")`) and
  `AnimationPanel._container_id`.
- Question: when the operator clicks empty canvas, the properties panels
  show empty, but the Animations tab keeps the last container's heading
  and values. Should it show an empty state too?
- Recommendation: decide before changing it. This predates AN6 and is not
  one of its listed cases (picking a container in the middle list always
  updates the Animations tab with no extra click). An empty Animations
  state would need its own heading and write guards, because
  `set_container("")` today falls back to the first container.
- Ruled: open

### Rapid In/out toggles act immediately, with no queue

- Where: the Out/In toggle pair behind Cloak and on the live screens
  (`core/motion_state.py` `out()`/`enter()`/`set_out()`/`set_in()`, and
  the renderer mirror in `display/display.js` `handlePayload`).
- Question: under `motion.in_out` sequential, should a rapid second
  toggle (In pressed while Entry is still playing, or Out while In is
  replaying) wait for the running phase to finish, as a strict
  sequential reading would suggest?
- Recommendation: keep current behaviour (decided in AN7 Part B's
  canonical sequence document): a toggle command acts immediately and
  cuts the running phase; `in_out` ordering applies to OUT/IN pair
  actions from content replacement, not to toggle interruptions.
  Queuing sequential toggles would be a behaviour change in both
  mirrors and needs an explicit ruling.
- Ruled: open

### Sustain starts after Entry in the renderer, underneath in the proposal

- Where: real playback sustain scheduling (`_scheduleSustain` in both
  renderer copies) versus the AN7 canonical sequence model.
- Question: should Sustain begin underneath Entry/Exit (started first,
  governed by the entry/exit animation while it plays) in real
  playback, instead of starting when the entry total completes?
- Recommendation: the visible result is the same either way once the
  governing animation ends; keep the renderer as is unless a case
  appears where the gap shows. The Play All sandbox starts Sustain
  underneath first to match the described model.
- Ruled: open

### Play All pair kind follows slots in the sandbox, content kind in real playback

- Where: AN7 Part B Play All (`previewPlayAll` in both renderer
  copies) versus the real pairing rule (`MotionState._pair_actions`).
- Question: is choosing the transition pair versus the OUT/IN pair by
  which slots exist (sandbox) acceptable as the demonstration, given
  real playback chooses by content kind (scripture versus other)?
- Recommendation: yes for the sandbox only. Before any Display wiring,
  the pair choice must follow the real kind-based rule, not slot
  presence.
- Ruled: open

### A border track plays independently of its phase slot

- Where: Theme Designer Animations tab, Border element
  (`ui/widgets/theme_designer/animation_panel.py` property-track
  section) and the renderer property-track channel.
- Question: should a `border.draw` track play on its named phase even
  when that phase's slot is None, or should switching the slot off
  also silence the track?
- Recommendation: keep them independent (a track-only border effect
  is a legitimate design), but surface the track wherever it is easy
  to miss. AN8 added a quiet note under the Animations heading naming
  other-element playing data ("Border also plays: border.draw on
  Entry") because the reported regression was a stored track playing
  on entry while every Text phase showed None. Removing the track is
  the existing Remove track button under the Border element; no
  silent data repair is proposed.
- Ruled: 2026-12-24 (AN9): a track must respect its phase being off.
  AN9 folded border draw into the per-phase Animation slot
  (`border_draw_in`/`border_draw_out` definitions) and deleted the
  independent property-track system, so None now genuinely stops it.
  Stored tracks convert on load; the AN8 panel note remains as the
  cross-element surfacing for Border slot data seen from Text.

### Deck steps setting: instant cut retired by AN10 rule 4

- Where: `motion.deck_steps` (`core/motion_state.py`, renderer
  mirror in `handlePayload`) and same-deck Prev/Next.
- Question: AN10 rule 4 wires same-deck stepping to Transition out
  then Transition in, replacing the instant cut. Should a theme with
  `deck_steps: instant` still cut same-deck steps instantly?
- Recommendation: no. Rule 4 is unconditional, and a cut is already
  expressible by setting the Transition phases to None. AN10
  implements the Transition pair for same-deck steps regardless of
  the setting; the setting keeps no same-deck effect.
- Ruled: open (implemented per rule 4 wording; confirm retirement)

### Triggers AN10 lists but does not wire

- Where: cross-deck Next, Scripture stepping, schedule and search
  double-click pushes, theme-switch rebroadcast, preview
  double-click push, section hops, Clear/Recall, output theme
  double-click and resync (see `docs/AN10_display_wiring.md` item 0
  section 5).
- Question: which phase (Entry, Transition pair, OUT/IN pair, or
  silence) should each of these play? AN10's five rules name only
  publish, In, deck Prev/Next within one deck, and Out.
- Recommendation: rule on cross-deck Next and Scripture stepping
  first (they are the same gesture family as rule 4), then the
  publish-family gestures (schedule/search/preview double-click,
  theme switch) before the next wiring task extends Entry.
- Ruled: open

### Overlap ordering for deck steps

- Where: `motion.transition: overlap` applied to a same-deck
  Transition pair.
- Question: rule 2 says Transition out plays first, then Transition
  in. May a deck step overlap the pair (in starts after the offset
  while out still runs), as a scripture pair may?
- Recommendation: keep deck steps sequential in AN10 (the rule as
  worded); overlap can be ruled in later without changing triggers.
- Ruled: open

### STT1: does Faster Whisper stay as a permanent fallback

- Where: `core/model_manager.py` STT loading, selected by the
  `stt_primary` config value.
- Question: STT1 keeps the Faster Whisper path behind the config
  switch so Parakeet can be compared or reverted easily. Should
  Faster Whisper remain a permanent, supported fallback, or is it
  removed once Parakeet has proven itself on live services?
- Recommendation: keep it for STT1 (compare/revert safety), then
  remove it in a later task once a service or two of live Parakeet
  operation has passed without falling back.
- Ruled: open

### Canvas restore: painted overlay moves boxes when content grows

- Where: Theme Designer canvas overlay
  (`ui/widgets/theme_designer/container_workspace.py` `_boxes`,
  S8 `9bd782e` and S10 `bbef99c`, both pre-AN12), filed during the
  canvas restore from AN12; evidence in `docs/CANVAS_RESTORE.md`.
- Question: the overlay paints the renderer's grown (painted) rects,
  so on the canvas a container's box moves and grows when its content
  grows, and tied branches follow the grown target points. Stored
  positions never change. AN12 already behaved this way; the AN14
  sample library made it far more visible by giving reference and
  translation long sample texts. Should the canvas keep painting
  grown rects (S8 intent: the Designer frame matches what OBS shows,
  and the in-app panes agree), or should the canvas paint nominal
  stored rects only, so content changes never move a box on canvas
  even when the live render grows it?
- Recommendation: keep painted rects. Removing them breaks the
  Designer/external rect parity and the S8/S10 growth tests, and the
  tie arithmetic already preserves branch offsets on painted rects;
  the AN14 regression was the sample texts, now restored to AN12
  values. If Kosher wants nominal-only canvas boxes, that is a
  deliberate S8 reversal to schedule separately, not part of this
  restore.
- Ruled: open

### 3B audit: while-cloaked Play All coverage deleted in AN14

- Where: `5eeb39b` deleted
  `test_play_all_sequences_for_all_eight_combinations` from
  `tests/test_an7_live_preview.py`; replacement coverage in
  `tests/test_an14_play_all.py`. Audit in
  `docs/CANVAS_RESTORE_3B_AUDIT.md`.
- Question: the deleted test pinned the while-cloaked Play All
  dimension (identical visible sequence under run/pause, with only
  the echoed `sustain_when_cloaked` setting differing). The AN14
  exact-sequence test covers sequential/overlap/none/slide/restore
  but no while-cloaked case was found. Should that dimension be
  restored as a test, or is it moot under the AN14 sequencer?
- Recommendation: restore one while-cloaked case in
  `test_an14_play_all.py` (run vs pause, same visible sequence) in a
  later test-only change, unless the sequencer's cloak beats make
  the old expectation wrong, in which case record the new expected
  difference instead.
- Ruled: open

### 3B audit: CAT15 simplify narrowed setting and item-type derivation

- Where: `82f6d17` in `core/gateways.py`
  (`content_aware_transition_enabled` now only accepts "1") and
  both renderer copies (`handlePayload` derives item type from
  `payload.content` verse/slide only; the kind scripture/freeform
  mapping and payload item_type field are gone).
- Question: the simplify commit presents both as redundancy removal.
  The app's own writer only writes "1"/"0" and
  `build_display_payload` sets content, so app-written values are
  unaffected. Not proven: a stored setting value of true/yes/on
  (manual DB edit) no longer enables the toggle, and a payload that
  arrives with kind scripture/freeform but no content verse/slide
  (for example a restored snapshot saved before CAT15) no longer
  forces overlap when types match. Are those losses acceptable, or
  should the old derivations be restored?
- Recommendation: accept for app-written values; restore the kind
  mapping only if a kind-only publish path is shown to exist.
  Leave as-is until Kosher rules; no code changed in 3B.
- Ruled: open

### Ties: next-content cycles by type, containers of a type share a field

- Where: Theme Designer preview payloads
  (`ui/widgets/theme_preview.py` `_payload`, Item 4 Next content),
  filed during ties-and-samples.
- Question: the preview payload is field-based per content type
  (one text, one reference, one translation), so two containers of
  the same type on one slide always show the same sample text, and
  cycling one cycles both in the preview. The live renderer has the
  same field shape, so per-container differing content for one type
  cannot be previewed at all today. Should the preview gain
  per-container content overrides, or is same-type-same-content the
  accepted preview model (matching how a real payload fills every
  container of a type)?
- Recommendation: accept same-type-same-content (it matches the live
  payload shape); revisit only if a theme ever needs two different
  texts in two containers of one type on one slide.
- Ruled: open

### AN12: does the slide scope need a schema version bump

- Where: animation definitions (`core/animation_definitions.py`,
  `FORMAT_VERSION` 1) and theme persistence
  (`core/theme_schema.py`, `SCHEMA_VERSION` 2), for the slide-wide
  scope proposed in `docs/SLIDE_WIDE_ANIMATIONS.md`.
- Question: AN12 item 2 adds an optional `scope` field (default
  container) and changes neither version. When slide slots become
  persisted theme data (`slide_animation`) in a later wiring prompt,
  should the theme schema version bump to 3 with a migration that
  defaults absent slide slots to None, or stay at 2 with older builds
  ignoring or dropping the new key?
- Recommendation: decide at wiring time. Lean bump to 3 if
  `slide_animation` persists in themes: an older build refusing a new
  slide theme out loud beats silently dropping its slide slots on
  another computer. The `scope` field alone does not need a bump
  inside one build (built-ins ship with the code; absent scope keeps
  its old meaning), with the known exposure that a user definition
  stored inside a theme and written with `scope` present is refused
  by an older build's parser (unknown top-level key) and its slot
  dropped.
- Ruled: 2026-12-28 (AN13): theme SCHEMA_VERSION is bumped from 2 to 3. Every version-2 theme migrates additively to animation_scope "container" with slide_animation absent; no existing data is reinterpreted.
- Ruled: 2026-12-29 (Kosher): confirmed; theme SCHEMA_VERSION is 3 with the additive version-2 migration.

### AN12: stacking rule when slide and container animations share a phase

- Where: the renderer phase collectors (`display/display.js`
  `_animationTargets`, `_collectExit`, `_collectTransitionOut`,
  `_runAnimation`, `_sustainTargets`) once slide scope is wired;
  design in `docs/SLIDE_WIDE_ANIMATIONS.md`.
- Question: when a slide-wide animation and per-container animations
  are assigned to the same phase, what runs? Options: concurrent
  (slide on the stage element first, containers over it, phase ends
  at the longest), slide replaces containers for that phase, or
  containers replace the slide.
- Recommendation: concurrent, slide first. The scopes animate
  different DOM nodes (stage vs container elements), WAAPI composes
  ancestor and descendant animations, each slot keeps the meaning it
  has alone, and None-means-off stays a complete description of a
  phase. Replacement rules need suppression state and make one
  scope's slots depend on the other's. The overlap pair needs
  per-layer slide roots either way (outgoing layer for Transition
  out, incoming layer for Transition in), or slide animations are
  skipped during overlap pairs; that sub-choice rides with this
  ruling.
- Ruled: 2026-12-28 (AN13): moot. A theme uses either slide-wide or per-container animations, never both. The schema rejects a theme that carries both, so no stacking or compositing logic is built.
- Ruled: 2026-12-29 (Kosher): stacking is superseded: the scopes are mutually exclusive. A theme uses either slide-wide or per-container animations, never both.

### AN12: do AN4 units translate to slide scope

- Where: `core/animation_definitions.py` `UNITS` (whole, line, word,
  letter) and the reveal player's splitting
  (`display/display.js` `_splitReveal`, `_revealGroups`), for
  slide-scope definitions in `docs/SLIDE_WIDE_ANIMATIONS.md`.
- Question: may a slide-scope definition declare unit line, word or
  letter, or must slide scope be restricted to whole? Letter/word/
  line are defined over one text element's content; a slide has no
  text node of its own, so a slide unit would need a scene order
  across containers that does not exist today.
- Recommendation: restrict slide scope to whole in the parser (the
  stage element is the one box; a param-mapped unit is rejected for
  slide too) and treat a scene-ordered split reveal as a separate
  later proposal. Allowing the units and ignoring them would play
  the wrong motion silently.
- Ruled: 2026-12-28 (AN13): slide scope is restricted to unit whole. A slide-scope definition with any other unit is rejected by the parser, and a slide_animation slot whose resolved definition does not use unit whole is rejected by the schema.
- Ruled: 2026-12-29 (Kosher): confirmed; slide scope is restricted to unit whole.

### AN12: where slide slots live and how the Designer offers them

- Where: theme schema (a new top-level `slide_animation` object
  proposed in `docs/SLIDE_WIDE_ANIMATIONS.md`) and the Animations
  panel element chips (`ui/widgets/theme_designer/`
  `animation_panel.py`, `_element_chips`).
- Question: should slide slots live once per theme (top-level
  `slide_animation` with entry/sustain/out/transition, mirroring a
  container's `animation`) or copied per container? And in the
  Designer, a third "Slide" chip beside Text and Border in the
  existing Animate row, or a separate picker?
- Recommendation: once per theme, authored through a third Slide
  chip in the existing row. The subject is the slide, which a theme
  renders one at a time, so per-container copies could disagree
  about the same stage; the chip row already means "which part
  animates". Neither is built in AN12 beyond the sandbox demo.
- Ruled: 2026-12-28 (AN13): one theme-level slide_animation object using the same slot grammar as a container animation (entry, sustain, out, transition.in, transition.out). The Designer places a theme-level Container/Slide scope toggle above the phase cards; Slide replaces the Text/Border chips with one Slide Animation panel using the same phase rows.
- Ruled: 2026-12-29 (Kosher): confirmed; one theme-level slide_animation object and the Container/Slide scope toggle above the phase cards.

### AN13: ITEM 1 mutual exclusivity conflicts with ITEM 3 preserving dormant data

- Where: `core/theme_schema.py` slide-scope validation and
  `ui/widgets/theme_designer/animation_panel.py` `_on_scope_changed`.
- Question: ITEM 1 requires the schema to reject a slide-scope theme that
  still carries per-container animation data, while ITEM 3 requires the
  Designer scope switch to keep existing per-container animation data dormant
  instead of deleting it. The two requirements conflict on the same file.
- Recommendation: choose one rule at save/validation time. One clean option
  is a schema-owned dormant store (for example moving the old slots under a
  versioned dormant key when the scope switches) so the active tree stays
  mutually exclusive while the data survives a round trip. Until ruled, AN13
  leaves the data in place in the container tree and rejects such a theme at
  validation. Switching slide back to container also leaves slide_animation
  in place, which the container-scope validation likewise rejects. No data is
  deleted silently. Designers must not resolve this conflict by dropping a
  scope's slots on save.
- Ruled: 2026-12-28 (AN14): the schema owns a top-level
  `dormant_animations` store. Switching scope moves the inactive scope's
  data there, validates it with the same grammar, never renders it, and
  restores it on the next switch. The active tree stays mutually exclusive,
  so the ITEM 1 error remains for hand-written themes that put both in active
  locations.
- Ruled: 2026-12-29 (Kosher): confirmed; the schema-owned `dormant_animations` store resolves the conflict. The active scope tree stays mutually exclusive and the inactive scope is validated but never rendered.

### AN13: slide slot grammar names

- Where: `core/theme_schema.py` `slide_animation`, prompt wording versus the
  existing container animation grammar.
- Question: the AN13 prompt lists `entry`, `transition_in`, `transition_out`,
  `sustain`, `exit` slots, while a container animation block uses
  `entry`, `sustain`, `out`, `transition.in`, `transition.out` (AN9/AN10).
- Recommendation: AN13 reuses the existing container grammar verbatim
  (`out` for Exit, `transition.in` and `transition.out` for the pair) so the
  same normalizer, ParamSpec machinery, phase cards and renderer collectors
  apply unchanged. If a flat `exit`/`transition_in`/`transition_out` spelling
  is wanted instead, it should be an explicit migration input rather than a
  second grammar.
- Ruled: open

### AN13: slide_eligible on container-scoped built-ins

- Where: `core/animation_builtins.py` and `core/animation_elements.py`.
- Question: AN12 gave definitions a `scope` field and required scope `slide`
  definitions to declare no elements, while AN13 asks for a `slide_eligible`
  flag on definitions and says to mark fade/scale built-ins true. Existing
  fade/scale built-ins are container-scoped because container themes already
  use them.
- Recommendation: keep the built-ins container-scoped and mark fade_in,
  fade_out, scale_up and scale_down `slide_eligible: true`. The eligibility
  flag is the real slide picker and schema gate; `scope` remains the AN12
  definition-origin field. A slide slot therefore accepts a container-scoped
  built-in only because it opted in and uses unit whole. Mark fade_up,
  fade_down, slide_up and slide_down false because they are text-directed
  motion, and mark typewriter, custom and border_draw_in/out false because
  they are reveal, author-keyframe or border primitives.
- Ruled: open

### AN13: slide sustain has no built-in slide-eligible definition

- Where: Slide Animation panel Sustain card and `core/animation_builtins.py`.
- Question: no built-in declares role sustain, so the slide Sustain picker is
  empty today.
- Recommendation: keep the existing "Sustain has no animation to offer" item
  open for both scopes; a user definition with role sustain, slide scope,
  slide_eligible true and unit whole already validates and plays as the
  renderer test proves.
- Ruled: open

### AN14: deck_steps and cross-deck Next/Previous pairing

- Where: `display/display.js` and `ui/widgets/display_view.py`
  `handlePayload`, `theme_file_reference.md` §3.4, and
  `tests/test_display_js.py::test_theme_deck_steps_play_transition_pair_inside_one_deck`.
- Question: AN10 kept cross-deck jumps on the OUT/IN pair and treated
  `motion.deck_steps: instant` as a same-deck cut, while AN14 ITEM 2 says Next
  and Previous play Transition out and in for Decks including crossing from
  one deck to the next.
- Recommendation: keep the schema key `deck_steps` for existing files, but
  play the transition pair for every deck replacement, inside one deck or
  crossing decks. A theme that wants a cut sets both transition slots to None.
- Ruled: 2026-12-28 (AN14): all deck replacements (same or cross-deck) play
  Transition out then Transition in, sequential or overlap per
  `motion.transition`. `deck_steps` no longer changes the order or existence
  of phases. The AN10 test expectation for cross-deck was updated to the
  AN14 contract.
- Ruled: 2026-12-29 (Kosher): confirmed for AN14. The AN14 deck_steps ruling
  is replaced by CAT15 ITEM 2: the Theme Designer Deck steps control is
  removed, old themes carrying deck_steps still load, and deck_steps has no
  renderer effect.


### AN14: Play all scope and the AN7 share-nothing guard

- Where: `display/display.js` Play All section, `ui/widgets/theme_preview.py`,
  `ui/theme_kit/preview_manager.py`, `ui/tabs/theme_designer_tab.py`, and
  `tests/test_an7_live_preview.py`.
- Question: AN7 kept Play all as a separate sandbox with its own seven-event
  sequence and a guard test, while AN14 ITEM 4 requires the exact eight-step
  sequence, both animation scopes, sample-pool content B/C/D, and "same
  sequencing logic as ITEM 2 but its own instance with no access to Display
  state".
- Recommendation: keep the one-way separation but prove it at the sequencer
  instance level. Play all uses `_makeSequencer("playAll")` and
  `_runSequencerSteps` from the shared factory and step runner; it never
  reads or writes the Display sequencer, payload handler, or motion state.
  The AN7 guard is replaced by a static forbidden-symbol check plus a runtime
  check that the Display sequencer token and run do not change during Play
  all.
- Ruled: 2026-12-28 (AN14): Play all lives in the Animations pane, uses its
  own `playAll` sequencer instance, and reads content from the Theme
  Designer sample library only. The old AN7 seven-event sandbox and its
  center button are removed.
- Ruled: 2026-12-29 (Kosher): confirmed.

### AN14 ITEM 5: resting opacity while a Sustain base layer runs

- Where: `display/display.js` and `ui/widgets/display_view.py`
  `_restingOpacity`, used by keyframes that end at `opacity: "base"`.
- Question: Play all starts Sustain at the same moment as Entry. Entry
  `fade_up` resolved `base` with `getComputedStyle(el).opacity`, which read the
  running Sustain animation sample (0.6) instead of the element's resting
  opacity (1). Entry then ended at 0.6 and later phases inherited the wrong
  value.
- Recommendation: read the element's inline opacity first, ignore a running
  Sustain base layer when resolving `base`, then fall back to computed style.
- Ruled: 2026-12-28 (AN14 ITEM 5): fixed in both renderer copies. The manifest
  keeps its computed base value of 1; it was not changed to match the capture.
- Ruled: 2026-12-29 (Kosher): confirmed.

### AN14 ITEM 5: Slide scope stage layout transform in the manifest

- Where: `tests/harness/an14_timing.py` and `tests/test_an14_timing_proof.py`.
- Question: Slide animations target `#stage`, whose computed transform
  includes the viewport fit scale, not an animation transform.
- Recommendation: the manifest marks Slide `#stage` transform expectations as
  `layout-unchanged`; the test compares against the same stage layout
  transform measured before the phase frames. Opacity remains the value
  computed from duration and easing.
- Ruled: 2026-12-28 (AN14 ITEM 5): manifest records `layout-unchanged`, and
  the test fails if the layout transform changes during Play all.
- Ruled: 2026-12-29 (Kosher): confirmed.

### AN14 ITEM 5: reveal pixel expectation

- Where: `tests/harness/an14_timing.py` container reveal scenario.
- Question: A reveal changes character visibility, not element opacity.
  Brightest pixel depends on glyph coverage; the first character alone can
  peak below full white.
- Recommendation: manifest sets `pixel_opacity: null` for reveal frames and
  proves reveal with computed visibility count plus ink-growth ratio against
  the full frame. Element opacity stays 1 from the manifest.
- Ruled: 2026-12-28 (AN14 ITEM 5): reveal proof uses visibility count and
  ink growth; all non-reveal frames compare brightest pixel to manifest
  `pixel_opacity`.
- Ruled: 2026-12-29 (Kosher): confirmed.

### AN14 ITEM 5: Slide overlap pixel expectation under Sustain

- Where: Slide scope overlap transition in Play all.
- Question: The outgoing overlap layer sits inside `#stage`. Before incoming
  starts, the new Sustain base animation is the stage opacity under that
  layer; the incoming phase then replaces stage opacity.
- Recommendation: compute Slide overlap pixel expectation as
  `out_layer_opacity * sustain_opacity(t - pair_start)` before incoming starts,
  and as the incoming easing value from incoming start onward. Container
  overlap keeps `max(out, in)` because its two text layers are separate.
- Ruled: 2026-12-28 (AN14 ITEM 5): manifest uses the Slide-specific formula
  and the test compares measured brightest pixel within the stated overlap
  tolerance.
- Ruled: 2026-12-29 (Kosher): confirmed.

### AN14 ITEM 6: remove the AN12 Slide fade button and sandbox

- Where: `ui/tabs/theme_designer_tab.py`, `ui/theme_kit/preview_manager.py`,
  `ui/widgets/theme_preview.py`, `ui/widgets/display_view.py`,
  `display/display.js`, and `tests/test_an12_typewriter_slide.py`.
- Question: AN12 item 3 added a temporary Designer-only Slide fade
  demonstration (`_slide_demo_button`, `play_slide_demo`, `_rcSlideDemo`,
  `previewSlideDemo`). AN13 wired real slide_animation playback, and AN14
  item 6 removes the demonstration.
- Recommendation: delete the button, its handler, the PreviewManager
  state and methods, the preview bridge methods, the renderer sandbox
  functions and exports from both copies, and the AN12 item 3 tests and
  stubs. Do not keep compatibility aliases.
- Ruled: 2026-12-28 (AN14 ITEM 6): removed all Slide fade button, sandbox
  code, bridge methods, and tests. Real Slide Animation cards and
  `slide_animation` playback remain from AN13.
- Ruled: 2026-12-29 (Kosher): confirmed.

### FIX14: previous gateway on screen when stepping deck <-> scripture

- Where: `ui/tabs/presentation_tab.py` and `ui/tabs/slides_tab.py`
  `_step_schedule`, `_on_schedule_double_click`, and `_broadcast_to_ws`;
  `core/output_router.py` `broadcast_tab_payload`.
- Question: when stepping from a deck item to a scripture item or back, should
  the gateway that was showing keep its content on screen or be cleared?
- Current behavior: in prioritized shared display mode, publishing the new
  item calls `broadcast_tab_payload` for the item's gateway, which calls
  `cloak_other_tabs` and clears the other gateway's active outputs. The
  previous gateway is cleared and stays blank. In simultaneous display mode,
  each gateway has its own output set and `broadcast_tab_payload` does not
  cloak the other set. The previous gateway keeps its last content on screen
  until something else publishes to it or the operator clears or cloaks it.
- Recommendation: keep the mode-based behavior and make it explicit. In
  shared display mode only one gateway can own the screen, so clearing the
  previous gateway is correct and avoids a stale deck or verse appearing
  under the new content. In simultaneous mode the two gateways are separate
  screens, so stepping a mixed Schedule should not blank the other gateway;
  operators can have a deck and a scripture visible at once. If the product
  chooses one rule for both modes, prefer clearing the previous gateway on a
  cross-type step, because a stale item left on a live screen is a higher risk
  than an extra blank screen.
- Ruled: open

### SYNTAX16: tag name matching order and shared slots

- Where: `core/gateways.py` `resolve_slide_targets`, filed during
  SYNTAX16 Item 2.
- Question: the spec says names match "the theme's container
  names", but a container has three names (label, id, slot).
  Implemented: label first, then id, then slot, ignoring case and
  outer spaces. Also, two Custom containers sharing one slot key
  cannot be told apart by the payload model: a tag matching one of
  them by label fills the shared slot, so both show the text.
- Recommendation: keep label-first matching (labels are the
  operator-visible names); accept shared-slot twins showing the
  same text (they already share a slot today). Revisit only if a
  theme needs two different texts in two containers sharing a slot.
- Ruled: open

### SYNTAX16: divider directly before a section line

- Where: `core/slide_parser.py` `_divider_indices`, filed during
  SYNTAX16 Item 1.
- Question: v2 required blank padding after a `---` divider. The
  SYNTAX16 example puts a section line directly after `---`, so a
  section, tag, or title line also counts as padding on the after
  side. A `---` content line directly before such a line in an old
  file would now split where it used to stay text. A leading `---`
  at file start still makes the header-only first segment a slide
  (exact v2 parse, pinned by existing tests), so files should put
  the first slide before the first divider, as v2 decks do.
- Recommendation: accept both; the sample file
  `samples/syntax16_tagged_example.rcmd` uses canonical padding.
- Ruled: open

### Animation triggers: Clear is instant; deck identity fallback

- Where: `display/display.js` `_displayStartClear` and
  `_animationTrigger`, filed during animation-triggers.
- Question: the final rule lists Clear under NOTHING, so Clear now
  hides instantly instead of playing the theme's Exit slot first
  (the Out button still plays Exit, and In replays Entry). Also,
  when a slide payload arrives without `deck_id` on one side, the
  renderer falls back to deck_title equality to recognise the same
  deck; two different decks sharing a title would then read as one
  source. All current tab senders and the retheme path carry
  `deck_id`, so the fallback only covers foreign/legacy senders.
- Recommendation: accept instant Clear (matches the table as
  written); keep the title fallback until a sender without ids is
  shown to matter, then require ids at the sender boundary instead.
- Ruled: open
- Update (deck-id fix): Kosher ruled the title fallback not
  acceptable (decks can share a title). Removed: same-deck now
  requires equal deck_id on both payloads, a deck payload without
  an id logs a console error and is treated as a different deck,
  and the remaining senders that omitted the id (legacy schedule
  items without the field, resolved by exact title+content match;
  the Lite Designer preview payload) now send it. Lite previews of
  unsaved new decks still have no id to send and will log the error
  per render until saved; accept or silence that path at ruling.

### Typewriter fade: the verse number fades with the text

- Where: verse containers with verse numbers shown
  (`display/display.js` `_splitReveal`; the number is a
  `.verse-num` span inside the same text element), filed during
  typewriter-fade.
- Question: with a typewriter fade on a verse container, the verse
  number is split into units and fades in exactly like the first
  letters (pre-existing behavior, kept unchanged by the fade
  rework). Should the number stay outside the units, for example
  always visible, fading with the first unit as one piece, or
  keeping its own fade treatment?
- Recommendation: exclude the verse number from the units and let it
  fade with the first unit (it is chrome around the text, not text).
  Left as-is until Kosher rules; no code changed for this.
- Ruled: open
