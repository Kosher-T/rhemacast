# AN7: live preview research (item 0)

Branch `an7/live-preview-loop` from the PERF0 tip. Read-only item. Line
numbers are the files at this branch tip, before AN7 Part A changes. The
two renderer copies carry the same JS (`display/display.js` numbers; the
embedded copy in `ui/widgets/display_view.py` is the same code shifted by
its preload block).

## 1. What the preview pane shows today, and how one phase previews

The Theme Designer centre is `ContainerWorkspace` beside the Stage
(`ui/widgets/theme_designer/container_workspace.py:58`); the preview pane
itself is `ThemePreview` (`ui/widgets/theme_preview.py:62`), a
`DisplayView(live_mode=False)` (line 110) rendering the real display page
for the selected sample verse (`SAMPLE_VERSES`, `theme_preview.py:16-59`).
Left and right panels edit one shared `ThemeDocument`; the tab applies
commits to this preview through `PreviewManager`
(`ui/theme_kit/preview_manager.py:124`).

Per-phase preview today is two small controls on every phase card header
(`ui/theme_kit/animation_phase.py:265-283`):

- The **play button** (glyph `play`, tooltip "Replay this phase",
  lines 273-278) calls `_on_replay` (lines 982-984), which emits the card's
  `replay` signal only when the phase is not off. The panel turns that
  into `replay_requested(phase, element, container)`
  (`ui/widgets/theme_designer/animation_panel.py`, `_build_phase_cards`),
  and the tab connects it to `PreviewManager.request_replay`
  (`ui/tabs/theme_designer_tab.py:443-444`).
- The **toggle pill** beside it is the card's enable `Switch` (lines
  279-282, `_on_switch`): on/off for the slot itself (None versus the last
  animation), not a loop toggle.

`PreviewManager.request_replay` (lines 228-248) debounces 300 ms
(`THEME_PREVIEW_REPLAY_DEBOUNCE_MS`, `core/constants.py`), then
`_play_pending` calls `preview.replay_phase(phase, element, container)`.
`ThemePreview.replay_phase` (`theme_preview.py:212-223`) builds two sample
payloads (current sample and an alternate sample) and calls
`DisplayView.replay_preview` (`ui/widgets/display_view.py:6462-6471`),
which runs the page's `previewReplay(phase, current, alternate, element,
containerId)` (`display.js:5850`).

`previewReplay` is one-shot per branch, and already shapes each phase the
way a loop iteration needs:

- `entry` (5867-5884): renders the current payload, plays entry, and the
  end state is the content visible.
- `out` (5967-5978): renders current, plays exit via `_previewPlan`, then
  a timer re-renders current, so it ends back on content (the snap-back a
  loop needs).
- `transition_in` (5886-5912): sequential renders current and plays only
  the incoming animation; when `motion.transition` is `overlap` and both
  themes support it, it renders the alternate and runs the overlap pair
  (`_runOverlapPair`, line 5893).
- `transition_out` (5914-5948): sequential plays only the outgoing
  animation, then renders alternate and current again (snap back to
  content 1); overlap runs the pair.
- `sustain` (5950-5965): renders current and plays one sustain cycle
  (the preview path passes no `iterations`, so `_playElementAnimation`
  defaults to 1 at `display.js:3493`; the real sustain path passes
  `Infinity` at line 5491).

There is also an implicit loop today, and it is not duration-aware:
`_play_pending` records `_last_phase` (preview_manager.py:329-332), and
while Qt focus stays inside the Animations panel a 3000 ms timer
(`THEME_PREVIEW_REPLAY_LOOP_MS`) replays that last phase
(`_can_loop`/`_refresh_loop`/`_loop_tick`, lines 291-343). Focus leaving
the panel clears it (lines 283-306). Document edits replay by a different
route: `update_theme` maps changed paths to a phase
(`phase_for_paths`, lines 90-121) and debounces one replay; style edits
replay nothing. AN6 added `cancel_replay` (lines 250-262): a container or
group switch drops the queued and looping replay entirely.

**Chosen approach for Part A:** keep the play button, the switch and
`previewReplay` exactly as they are, and add a page-side loop
(`previewLoop` / `previewLoopStop` / `previewLoopTheme` in the preview
section of both renderer copies) that repeatedly calls the existing
one-shot branches (plus a sequential transition-pair step, see section 4)
with the branch's own computed total as the period. `PreviewManager`
gains a focused-loop state: it starts/stops/refreshes the page loop,
suppresses its old debounce and 3000 ms timer replays while a page loop
is active (the loop picks edits up at its next iteration, which is item
2's reload-at-boundary rule), and a play-button click for the looping
phase restarts the loop from its first frame. Rejected alternative: a
Qt-side timer loop calling `replay_phase` every iteration. It would need
the period computed in Python, duplicating the page's duration logic,
including speed-mode reveal totals that only the page can count from the
real text (AN5). The page loop also snaps in the same JS task as the
previous iteration's finish timer, so no painted frame of the wrong
state intervenes.

## 2. Focus: is there a "phase being edited" concept today?

No. Nothing in `AnimationPanel` or `AnimationPhaseCard` tracks which
phase the operator is working on. The signals that exist are per-card:

- Header expand/collapse: `_PhaseHeader.toggled` (a `QAbstractButton`,
  `animation_phase.py:93`) connected to `_on_header_toggled`
  (lines 978-980); `set_expanded`/`is_expanded` at lines 484-491. The
  entry card starts expanded (`animation_panel.py` `_build_phase_cards`
  passes `expanded=(phase == "entry")`).
- Edits: card `changed` on commit and `preview` while a continuous
  control drags (lines 189-191; duration scrub previews are connected to
  the panel's `_preview_slot`).
- Qt focus: `PreviewManager` already listens to
  `QApplication.focusChanged` to know when focus is inside the whole
  Animations root (preview_manager.py:160-162, 302-306), which proves
  focus events reach the panel reliably in this app.

**Proposal (chosen):** the panel itself tracks the most recently
interacted-with phase, from three existing signals combined:

1. `QApplication.focusChanged`: the phase whose card (or, for Border, the
   property-track section) contains the newly focused widget. Typing in
   a Duration field, clicking a selector, a chip or the switch all move
   Qt focus into that card, including while typing.
2. Card header toggled to expanded: expanding a phase is the clearest
   statement of intent even before any field takes focus.
3. Card `changed`/`preview` as a backup for programmatic edits that do
   not move focus.

The phase is sticky (collapsing its card does not clear it) and clears
only when focus leaves the Animations panel entirely, which emits a
"no focused phase" event the manager turns into a loop stop. This needs
no per-widget instrumentation: the ancestor walk over the card widgets
the panel already owns covers every control added later, including
ParamForm editors built lazily inside a card. It is exposed as a new
`AnimationPanel.focused_phase_changed(phase, element, container)`
signal, with `phase is None` meaning focus left the panel.

## 3. Border: slot cards and the property track are two systems

Border is affected by both, and Part A must cover both:

- **Slot phase cards apply to Border the same way as to Text.** The
  Border element spec has `slot_phases=True`
  (`core/animation_elements.py:87-94`), so the panel builds the same five
  phase cards for Border, backed by `containers[i].animation.*` slots.
  Which types are offered is filtered by role and by
  `ANIMATION_ELEMENTS` (fade_in, fade_out, scale_up, scale_down support
  Border; fade_up/down, slide_up/down, typewriter and custom do not, per
  `docs/AN1_animation_elements.md` compatibility table).
- **The border.draw property track is separate.** When Border is the
  selected element, the panel also builds the property-track section
  (`animation_panel.py` `_build_property_section`, shown when the spec
  has `property_tracks`): Phase dropdown, Direction, From, To, Duration,
  Easing, Remove track. The track lives at
  `containers[i].animation.properties["border.draw"]` with a single
  `phase` field (`_track_phase`, default `entry`); one track serves
  exactly one phase, chosen by that dropdown. AN3 removed its separate
  Speed control (Speed silently overrode Duration).
- **Renderer side:** `_playPropertyTracks(el, anim, phase, kind)` plays
  the track only when the requested phase equals `track.phase`
  (`display.js`, property track section), and the preview branches
  include property tracks per phase through `_hasPropertyTracks` and
  `_propertyPhaseDuration`. So `previewReplay(phase, element="border")`
  already demonstrates, for the focused phase: the Border slot animation
  for that phase, plus border.draw if and only if the track's Phase
  dropdown names that same phase.

Loop consequence: focusing any control inside the property-track section
sets the focused phase to the track's current `phase`, and changing the
track's Phase dropdown moves the loop to the new phase. Focusing a phase
card loops that phase's slot animation (and the draw track too when the
phases coincide). Both are the same `previewLoop(phase, "border", ...)`
call; no Border-specific loop code is needed.

## 4. Transition in/out and the role system

Kosher's assumption holds for every built-in, with one stated caveat.

- The panel offers each phase only animations whose declared role fits:
  `PHASE_ROLES` (`animation_panel.py:68-74`) maps entry and
  transition_in to IN, sustain to SUSTAIN, transition_out and out to OUT,
  and `_slot` (lines 526-527) reads a mismatching stored slot as `"none"`.
- The renderer enforces the same rule at play time:
  `_playElementAnimation` computes the wanted role from the phase
  (`display.js:3463-3465`) and returns null on a mismatch, so even a
  hand-edited theme file cannot play an OUT animation as transition_in.
- The AN3 role table (`docs/AN3_animation_panel.md` section 5) lists the
  first and last state of every preset: every IN preset (fade_in,
  fade_up, scale_up, slide_up, typewriter) starts at or near blank
  (opacity 0, spans hidden, or offset by a full height) and ends on the
  content; every OUT preset (fade_out, fade_down, scale_down,
  slide_down) starts on the content and ends blank or off-box. So
  transition_in always arrives blank-to-content and transition_out
  always leaves content-to-blank for built-ins.
- Caveat: role is a declaration in the definition
  (`core/animation_definitions.py`, `role` field; AN4). A user definition
  declared `in` with keyframes that never leave opacity 1 would play
  exactly that; the systems trust the declaration. That is the design,
  not an exception that breaks the transition rule for built-ins.

One gap Part A must close: today's sequential `previewReplay` previews
only one side of a transition (in alone, or out alone with a snap back).
Item 1 asks the focused transition loop to play the pair (out then in,
or overlapped). The loop therefore needs its own sequential pair step:
play the outgoing plan on content 1, then render content 2 and play the
incoming plan, then snap back to content 1 for the next iteration. The
overlap case already exists as `_runOverlapPair` behind
`previewReplay("transition_in")` and is reused as-is.

## 5. What In/out, Transition, Deck steps and While cloaked drive today

All four are live settings with real consumers, not inert placeholders.
They are theme-level (`theme["motion"]`), edited in the Animations tab's
Motion section, validated against `core/motion_state.py` value lists
(`theme_schema.py:2665-2690`), and implemented twice in mirror: the
Python `MotionState` and the renderer's `handlePayload` motion block
(comment at `display.js:5623`: "Mirrors core/motion_state.py").

- **`motion.transition`** (sequential or overlap): orders the
  scripture-to-scripture pair. Python: `_pair_actions`
  (`motion_state.py:268-277`) returns transition_out then
  transition_in, or one overlap pair action with `offset_ms`. Renderer:
  `handlePayload` pairing block (`display.js:5687-5698`) picks
  `motion.transition` for scripture pairs and runs `_runOverlapPair`
  when overlap is supported.
- **`motion.in_out`** (sequential or overlap): orders the OUT/IN pair
  for every non-scripture pairing (freeform, deck, image, other), in the
  same `_pair_actions` (line 272) and renderer line 5692. It also names
  the manual toggle pair: the Out/In buttons act through
  `MotionState.out()`/`enter()`/`set_out()`/`set_in()`
  (motion_state.py:279-323), which is the A1 cloak-adjacent behaviour:
  Out plays the exit, In replays entry from the held exit frame, and
  both are remembered (not rendered) while cloaked. Note what the
  research could not find: no queue. A rapid Out-after-In acts
  immediately in the state machine (`out()` from ENTERING returns the
  out action), and `in_out` ordering applies to pair actions from
  `push()`, not to toggle interruptions. Item 4 reasons this out and
  flags it as proposal, not confirmed fact.
- **`motion.deck_steps`** (out_in or instant): only the renderer acts on
  it (`display.js:5670-5682`): when Prev/Next stays inside one deck
  (same `deck_id`, neither side scripture) and the value is `instant`,
  the OUT/IN pair is skipped and the new slide cuts in with animations
  cancelled. The Python state machine deliberately does not execute it
  (motion_state.py:43-45). S12b deck stepping reaches it through normal
  Prev/Next payloads carrying `deck_id`.
- **`motion.sustain_when_cloaked`** (pause or run): sustain behaviour
  while cloaked. Renderer: `_sustainAllowed`/cloak handling
  (`display.js:5475-5529`) stops sustain on cloak unless the value is
  `run`; Python mirror: `sustain_active` (motion_state.py:203-213) and
  `phase_finished` (325-332). Cloak itself is A1:
  `DisplayState.set_cloaked` (`core/display_state.py:123-137`) drives
  `motion.cloak()`/`uncloak()`, blanking instantly and remembering the
  covered state.

So Part B does not need to invent semantics for these settings; it needs
to re-derive, in a Designer-only sandbox, the sequence these consumers
already produce, and to flag the one place (rapid-toggle interruption
under `in_out`) where the code shows immediate action rather than the
queued reading Kosher described. Nothing in Part B calls
`MotionState`, `DisplayState`, the Display tabs, or `handlePayload`
motion actions; it reads the same `theme["motion"]` values and drives
the preview primitives directly.
