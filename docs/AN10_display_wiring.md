# AN10: wiring Entry, Transition out/in and Exit to real display actions (item 0)

Branch `an10/display-wiring` from the AN9 tip (`e0ad77a`). Read-only
audit against that tip, before AN10 changes. Renderer line numbers are
`display/display.js`; the embedded copy in
`ui/widgets/display_view.py` carries the same code.

## 1. What plays today, and where the decision is made

Phases already play on real actions. The wiring that exists is the
renderer mirror in `handlePayload` (`display.js:5477`): the renderer
derives the phase from the payload itself (previous payload, kinds,
deck ids, motion state) and plays entry, pairs, exit and sustain
through the same collectors the Designer preview uses
(`_runAnimation` 3946, `_collectTransitionOut` 3908, `_collectExit`
3926, `_scheduleSustain` 5459).

The Python `MotionState` (`core/motion_state.py`) computes the same
actions (`push` 223, `_pair_actions` 260, `out` 279, `enter` 290,
`phase_finished` 325), but on the live path its display-push actions
are discarded: `DisplayState.publish_live` calls `motion.push(...)`
and immediately `phase_finished()` to settle the model
(`core/display_state.py:294-302`), and the payload sent to screens
carries no action list. So the four Motion settings are live in both
implementations, and they drive real playback in the renderer:

- `motion.transition` orders the scripture pair
  (`display.js:5648-5657`); `motion.in_out` orders the OUT/IN pair.
- `motion.deck_steps` is renderer-only, as its Python docstring says
  (`motion_state.py:43-45`); the renderer reads it at
  `display.js:5630-5640`.
- `motion.sustain_when_cloaked` gates sustain behind the cloak in
  both (`_sustainAllowed` 5435-5440; `sustain_active` 203-213).

Evidence that playback is real today, not computed-and-dropped:
`tests/test_display_js.py` motion pairing, deck-steps and sustain
tests (14 passed on this tip for the cloak/motion/sustain selection),
AN8's positive controls (a lone entry slot fades on display,
`docs/AN8_no_motion_regression.md` item 0), and AN7's CDP probes of
`handlePayload`. This task therefore connects no new trigger plumbing
for publish, In/Out or cloak: it changes which phases deck stepping
plays, and how Sustain lives underneath them.

### Trigger map today

| Real action | Payload path | Phase(s) played today |
|---|---|---|
| First content to a live screen | `display` payload, no previous | Entry (`_renderDisplay` 5274, phase entry at 5701-5709), Sustain scheduled after the entry total (5296) |
| Scripture verse change | `display`, scripture to scripture | Transition out, then Transition in (or overlap pair) |
| New deck/slide published over other content | `display`, non-scripture pair | Out (exit slot), then Entry (entry slot) |
| Deck Prev/Next inside one deck | `display`, same `deck_id` | Out then Entry pair, unless `deck_steps: instant`, in which case an instant cut (below) |
| Out button | `{action: out}` | Exit slot (`handlePayload` 5517); Sustain stopped at Out start (5521) |
| In button after Out | `{action: in}` | Entry slot replay (5547); Sustain scheduled after the entry total |
| Cloak / decloak | `{action: cloak/uncloak}` | Instant blank/reveal, no phase animation (5478, 5496); Sustain pause/run per setting |

### Where the handlers live

- Publish a deck to live: `SlidesTab._show_slide`
  (`ui/tabs/slides_tab.py:665`) builds the payload and calls
  `DisplayState.publish_live`; "go live" entry point
  `_on_deck_go_live` (829). The snapshot half of the A6 path is
  `publish_live_snapshot` (`core/display_state.py:271`), the only
  writer of `live_snapshot`.
- In/Out button: `SlidesTab._on_motion_toggle` (1138); Scripture twin
  `PresentationTab._on_motion_toggle` (`ui/tabs/presentation_tab.py:1155`).
  Both send through `MotionState.set_out/set_in`, suppressed while
  cloaked (A1).
- Deck Previous/Next: `SlidesTab._on_prev/_on_next` (1208, 1219)
  route through `dispatch_step` to the owning tab, else
  `_step_live` (1232), which steps **within the displayed deck only**
  (snapshot clamp, never into the schedule). Cross-deck prev/next is
  the separate schedule stepper `_step_schedule` (1253, Alt+arrows).
- Scripture stepping: `PresentationTab._step_verse` (1370); not
  deck stepping, out of AN10 scope.

## 2. The deck-steps gap (rule 4)

Confirmed: with `deck_steps: instant`, a same-deck Prev/Next is an
instant cut. Evidence: `tests/test_display_js.py`
`test_theme_deck_steps_can_skip_out_in_inside_one_deck` asserts the
in-deck plan is empty and zero animations run, while the cross-deck
plan stays `["out", "in"]` (passes on this tip). The mechanism is
`display.js:5628-5640`: same `deck_id`, neither side scripture, and
the setting is `instant`, so animations are cancelled and the new
slide renders with no phase.

Two further gaps against Kosher's rules, even with `out_in` (the
default): a same-deck step plays the **Out/Entry pair** (exit and
entry slots, `display.js:5649-5651`), not Transition out/Transition
in; and Sustain is cancelled at the pair start
(`_cancelAllAnimations`, 5646) and only rescheduled after the
incoming phase completes (5688), so it is not continuous underneath.

## 3. Sustain timing decision for items 2 to 5

AN7's canonical sequence (lines 41-48) already records the choice:
the real renderer schedules Sustain after the entry total
(`_scheduleSustain(total)`, 5296, 5459), and the sandbox's
underneath-first start is visibly the same once Entry ends. AN10
keeps the renderer's existing mechanism where the slide lifecycle
itself forces it, and changes only where Kosher's rules say Sustain
must not be interrupted:

- **Start**: after Entry (and after a pair's incoming phase)
  completes, as today. A slide change is a fresh Sustain lifecycle
  in the renderer (the incoming slide's elements are new nodes;
  `docs/AN7_canonical_sequence.md` lines 41-48), so "continues
  underneath" is implemented as: still running on the outgoing slide
  during Transition out, and a fresh run starting when the incoming
  slide settles. It does not restart between the outgoing and
  incoming halves of one step beyond that render boundary.
- **Under Exit**: new. Today Out stops Sustain before the exit
  plays (5521) and `_playElementAnimation` cancels whatever ran
  before on the element (3486). AN10 keeps the sustain animation
  running under the exit and stops it when the exit completes
  (the hide timer at 5538), per rule 3 and item 5.
- **Under Transition out**: new, same mechanism: the pair start
  keeps sustain animations instead of cancelling them; the incoming
  render (`_renderDisplay` 5275) ends the outgoing lifecycle.
- **Cloak**: unchanged. Pause stops sustain behind the cloak and
  uncloak restarts it when the covered state is shown; `run` keeps
  it alive (`_sustainAllowed` 5435). AN10 does not touch this.

## 4. Cloak confirmation (untouched)

Cloak and decloak play no animation in either direction (A1):
`handlePayload` cloak (5478) cancels animations, hides containers
and page, and returns; uncloak (5496) reveals the covered state
instantly. A display payload while cloaked renders silently into
the covered state (5605-5616), and Out/In behind the cloak only move
the covered state in the Python model (`set_out/set_in`,
`motion_state.py:301-323`; the tabs send nothing while cloaked,
`slides_tab.py:1150-1157`). AN10 items 2 to 5 add no cloak-adjacent
trigger: Entry under the cloak stays the silent render, Exit under
the cloak stays a covered-state decision.

## 5. Triggers Kosher has not specified (listed, not implemented)

Each of these reaches `handlePayload` today and would need a rule
before AN10's five are extended to it. None is wired by this task:

- **Cross-deck Next/Previous** (schedule stepper `_step_schedule`,
  and publishing a different deck over the current one): today the
  OUT/IN pair. Rule 4 covers within-deck stepping only, and
  `_step_live` has no cross-deck case to distinguish yet.
- **Scripture Prev/Next stepping** (`_step_verse`): today the
  Transition pair by kind. Not named in the five rules.
- **Schedule double-click and search/browse double-click pushes**
  (Scripture queue double-click, verse double-click to live):
  publish paths that replay entry or pair by kind today.
- **Theme switch**: the tab re-broadcasts the current verse with the
  new theme, which re-enters or pairs by kind today.
- **Preview double-click push** (screen or strip): the A6 replay
  path; entry behaviour varies by covered state (A1).
- **Ctrl+Left/Right section hop**: steps live on release; same-deck
  detection in the renderer cannot tell it from Prev/Next.
- **Clear/Recall (Esc)**: `{action: clear}` plays the exit through
  `_runExitAnimation` (5578), a different path from the Out button.
- **Output theme double-click, tab resync, translation rename**:
  silent or re-entering rebroadcasts today.
- **Rapid In/Out toggling**: already open from AN7 (immediate
  action, no queue). AN10 does not implement interrupt semantics.
- **Overlap ordering for deck steps**: rule 2 says out first, then
  in. Whether `motion.transition: overlap` may overlap a deck step
  the way it overlaps a scripture pair is not stated; AN10 keeps
  the pair sequential for deck steps unless Kosher rules otherwise.
- **`deck_steps: instant`**: rule 4 replaces the instant cut for
  same-deck steps with the Transition pair. The setting then has no
  same-deck effect left; a theme that wants a cut sets the
  Transition phases to None (AN8/AN9 guarantee). Recorded in
  `docs/KOSHER_DECIDES.md` for confirmation.

## 6. What AN10 therefore changes

1. Phase list order in the Designer (Transition out above
   Transition in), UI only.
2. Sustain runs underneath Transition out and Exit, stops when Exit
   completes; start timing after Entry/incoming as today.
3. Same-deck Prev/Next (and any same-deck replacement payload,
   which the renderer cannot tell apart) plays Transition out then
   Transition in, sequential, whatever `deck_steps` says. Cross-deck
   and scripture pairings unchanged.
4. Entry on publish and on In, and Exit on Out, are confirmed wired
   by the audit above and covered by AN10 tests through the real
   tab buttons plus the captured wire payloads in the renderer.
