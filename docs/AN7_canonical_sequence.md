# AN7 Part B: the canonical slide-lifecycle sequence (proposal)

> AN14 note: ITEM 4 replaced this sandbox with the Play all button in the
> Animations pane and the exact eight-step sequence described in
> `tests/test_an14_play_all.py`. The historical proposal below is kept for
> context only. The replacement uses its own `playAll` sequencer instance.

Designer-only proposal for Kosher's sign-off. Nothing here is wired into
real Display playback: no Display tab, cloak logic (A1) or deck-step
logic (S12b) calls this. The Theme Designer's Play All sandbox
demonstrates it with the same renderer primitives, not the same state
machine.

Evidence base: `docs/AN7_live_preview.md` item 0 (file and line
references for every consumer below), `core/motion_state.py`, and the
renderer's `handlePayload` motion block in `display.js`. Statements are
marked **[confirmed]** when code was found that does exactly this, and
**[proposal]** when reasoned from Kosher's description plus surrounding
code where the code does not quite say it.

## The lifecycle, in order

One container and its elements, one piece of content arriving, being
shown, being replaced, and leaving:

```
blank
  -> Entry                content arrives (IN role)
  -> Shown                Sustain running underneath; while Entry is
                          still playing its animation governs what is
                          seen, afterwards Sustain governs
  -> Replacement          the pair step (below)
  -> Exit                 content leaves (OUT role), Sustain still
                          running underneath, governed by Exit while
                          Exit plays
  -> blank
```

Step notes:

- **Blank** is a hard state, not a phase: the page is hidden
  (`_setPageHidden(true)`, the same instant blanking Cloak uses).
  **[confirmed mechanism]**
- **Entry** is the `entry` slot (IN role enforced in panel and renderer,
  AN7 item 0 section 4).
- **Shown/Sustain begins underneath Entry [proposal versus code]:**
  Kosher's model starts Sustain underneath Entry so there is no gap.
  The real renderer instead schedules Sustain after the entry total
  (`_scheduleSustain(inTotal)` in the pair finish path and entry path),
  which looks the same once Entry ends because a finished entry fill
  and a fresh sustain cycle both present the content. The sandbox
  follows Kosher's wording (Sustain started first, Entry played over
  it, Sustain restarted as Entry ends); the visible result matches.
- **Replacement** is a pair: the outgoing animation on content 1 and
  the incoming animation on content 2. Which pair, and in what order,
  is decided by the settings table below. With the same sample for
  both contents (the sandbox simplification), the pair is judged purely
  as motion.
- **Exit** is the `out` slot (OUT role). In the real renderer the exit
  runs from the currently applied theme (`_runExitAnimation`), and the
  screen ends in the held exit frame or blank depending on the next
  command.
- **None or 0 duration steps are skipped entirely** in all paths:
  collectors return empty plans, totals are 0, and the next step starts
  with no added gap. **[confirmed]** `MotionState` does the same at the
  action level ("Missing phases switch instantly",
  `motion_state.py:26-27`).

## How each setting reshapes the sequence

### Transition (scripture pair ordering) [confirmed]

For a scripture-to-scripture replacement the pair is
`transition_out` then `transition_in` (`MotionState._pair_actions`,
`motion_state.py:268-270`; renderer pairing block,
`display.js:5687-5698`).

- `sequential`: transition_out plays in full, then transition_in.
- `overlap`: transition_in starts `overlap_in_offset_ms` after
  transition_out starts (default 200 ms), stacked above the outgoing
  content (`_runOverlapPair`). This is the existing Animations caption
  wording, word for word.

### In/out (non-scripture pair ordering, and the toggle pair) [confirmed with one proposal]

For every other pairing (freeform, deck, image, other) the pair is OUT
then IN, the `out` slot followed by the `entry` slot
(`motion_state.py:271-277`). Ordering follows `motion.in_out` exactly
as `motion.transition` does above.

Kosher's note: this setting "comes into play when user presses button
to clear screen in rapid succession" (repeated Cloak/In-Out toggling,
A1). What the code actually does for rapid toggles **[confirmed]**:

- Out while entering/transitioning acts immediately: `out()` moves to
  OUT and returns the out action; there is no queue and no wait for the
  running phase to finish (`motion_state.py:279-288`).
- In is meaningful only from OUT (`enter()`, lines 290-299); a rapid
  In-In or Out-Out second press is ignored, never stacked.
- Behind the cloak, Out/In only move the covered state
  (`set_out`/`set_in`, lines 301-323); decloak then shows or blanks
  instantly.

**[proposal]** Kosher's description, read generously, matches this
code if "sequential versus overlap" for rapid toggling is understood
as: sequential keeps the pair model (finish one, then the other) as
the *pair* ordering for replacements, while a direct toggle command
always cuts in immediately. That is the reading this document proposes
for sign-off. If Kosher instead wants rapid toggles under `sequential`
to queue until the running phase finishes, that is a behaviour change
in `MotionState` (and its JS mirror) beyond this sandbox, and it should
be ruled on explicitly before any Display wiring. The Play All sandbox
does not demonstrate toggle interruption at all: its sequence is one
uninterrupted lifecycle.

### Deck steps (same-deck Prev/Next) [confirmed]

`motion.deck_steps` is executed only by the renderer
(`display.js:5670-5682`): when the previous and next payloads share a
`deck_id` and neither side is scripture, `instant` skips the OUT/IN
pair entirely (animations cancelled, new slide cut in);
`out_in` keeps the normal pair. Scripture pairs and cross-deck jumps
keep the pair rule either way. It therefore reorders nothing; it
removes the replacement pair for same-deck steps only.

### While cloaked (modifier during cloak, not a step) [confirmed]

While Cloak (A1) is active the screen is blank instantly and the
covered state is remembered (`motion.cloak()`, `motion_state.py:334-347`;
renderer cloak action, `display.js:5517-5534`).

- `pause` (default): Sustain stops behind the cloak and restarts on
  uncloak when the covered state is shown (`sustain_active`,
  motion_state.py:203-213; renderer lines 5526-5529).
- `run`: Sustain keeps running behind the cloak; uncloak reveals a
  mid-cycle frame.

Cloak is not a step in the lifecycle above, so this setting does not
reorder Play All. The sandbox reads and echoes it in its state, but
with no cloak beat in the sequence, pause and run produce the same
visible Play All. **[sandbox limitation, stated plainly]**

## The eight combinations

`In/out` x `Transition` x `Deck steps`, for the replacement step.
Entry, Shown, Exit and the two blanks are the same in every row.
"Scripture pair" means transition_out/transition_in ordered by
Transition; "OUT/IN pair" means out/entry ordered by In/out.

| # | In/out | Transition | Deck steps | Replacement step |
|---|---|---|---|---|
| 1 | sequential | sequential | out_in | Scripture: T-out finishes, then T-in. Other: Out finishes, then In. |
| 2 | sequential | sequential | instant | Same-deck other-content steps cut instantly (pair skipped); scripture pair sequential as row 1. |
| 3 | sequential | overlap | out_in | Scripture: T-in starts after the offset while T-out still runs. Other: Out finishes, then In. |
| 4 | sequential | overlap | instant | Same-deck other-content steps cut instantly; scripture pair overlaps as row 3. |
| 5 | overlap | sequential | out_in | Scripture: T-out finishes, then T-in. Other: In starts after the offset while Out still runs. |
| 6 | overlap | sequential | instant | Same-deck other-content steps cut instantly; scripture pair sequential as row 5. |
| 7 | overlap | overlap | out_in | Both pairs overlap at the offset. |
| 8 | overlap | overlap | instant | Same-deck other-content steps cut instantly; scripture pair overlaps as row 7. |

In the sandbox the pair kind is chosen by which slots exist on the
selected element (transition slots present means the scripture-style
pair, otherwise the OUT/IN pair), because the Designer sample payloads
are single-kind. That is a sandbox simplification of the real
kind-based rule and is called out here for sign-off.

## What needs Kosher's ruling before any real wiring

1. **Rapid-toggle interruption under In/out.** Confirmed code acts
   immediately with no queue; the proposal above reads Kosher's note
   that way. A queued sequential toggle would be a separate change.
2. **Sustain-underneath timing.** Confirmed renderer starts Sustain
   after Entry/Exit totals; the sandbox starts it underneath first.
   Visible result is the same; the mechanism differs.
3. **Sandbox pair-kind rule.** Real pairing is by content kind;
   the sandbox chooses by slot presence. Fine for a demonstration,
   not a production rule.

Everything else in the sequence (roles, pair ordering, overlap offset,
deck-instant scope, cloak sustain behaviour, None skipping) is
confirmed in both `core/motion_state.py` and its renderer mirror today.
