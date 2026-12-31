# Animation triggers: Item 0 findings

Measured with a CDP probe (controlled clock, distinct phase
durations: entry 310, exit 320, transition out 420, transition in
410) on `display/display.js`, before any fix.

## The section bug, reproduced

Same deck, section change (`Deck · Verse 1` to `Deck · Chorus`),
both payloads carrying `deck_id`: plan is
`transition_out+transition_in/sequential` — yet the theme's
transition-out fades the old slide to invisible before the incoming
slide paints, which reads as a blank moment. The same crossing with
`deck_id` missing on either payload (any send path that loses it)
degrades to `out+in` (Exit then Entry): a longer blank. Sections
building one by one (idle card slices in the strips) makes rapid
section-to-section sends common, and every interrupted sequential
pair settles through `_displayInterrupt` into the next Exit.

## Causes (file and line, pre-fix)

1. Deck identity is never compared. `display/display.js`
   `handlePayload` (`deckPair`, line ~6284 pre-fix) is true for ANY
   two non-scripture payloads that both carry a deck_id, so deck A
   to deck B plays Transition even with awareness OFF (measured:
   `transition_out+transition_in/sequential`). The final rule wants
   Exit then Entry there.
2. Deck identity depends entirely on `deck_id` being present on
   both payloads. When either side lacks it (measured:
   `out+in/sequential`), same-deck section crossings fall back to
   Exit then Entry. Senders in both tabs and `retheme_payload`
   carry `deck_id` today; the renderer nevertheless had no fallback
   identity (deck title), so any path that loses the id blanks.
3. The sequential pair paints the incoming slide only after the
   outgoing phase completes (`_displayStartPair`, schedule at
   `outTotal`). With an Exit phase that is a deliberate fade to
   empty; with Transition it is the theme's transition-out. The
   blank users see on section crossings is this sequencing under
   the wrong phase choice from cause 2 (and, with awareness ON for
   cross-deck, the overlap path already avoids it).

## Every path that can start Entry, Exit or Transition (pre-fix)

Live display (`handlePayload`, display/display.js):

- `action: "display"` pair branch: `_displayStartPair` with
  `["transition_out","transition_in"]` or `["out","in"]`, chosen by
  `contentAwarePair || scripturePair || deckPair || stepPair`
  (stepPair reads `motion_step`, which no sender sets any more).
- `action: "display"` first/out branch: `_displayStartEntry`.
- `action: "in"`: `_displayStartIn` (Entry replay).
- `action: "out"`: `_displayStartExit` (Exit).
- `action: "clear"`: `_displayStartClear` plays the Exit plan, then
  hides. The final rule lists Clear under NOTHING.
- Silent display (`silent=true` / refresh): paints, no phases.
- Cloak-staged display: paints behind the cloak, no phases.
- Uncloak: reveals staged content, no phases.

Designer-only paths (unchanged by the final rule, like Play all):
`previewReplay` and `previewPlayAll` call `_runAnimation` directly
for operator previews; they never touch the live sequencer.

Python senders of the above: both tabs' `_build_payload` /
`_payload_for_display`, `gateways.build_display_payload` and
`retheme_payload` (deck_id preserved), `websocket_server`
sanitize (passes deck_id through), actions cloak/uncloak/out/in/
clear via display_state motion ops.

## Fix shape (Item 1)

One `_animationTrigger(previous, data, changed)` decision in the
renderer used by every live branch above: sources are scripture vs
deck (deck identity = deck_id, falling back to deck_title equality
when an id is missing on a side); the table in
`tests/test_animation_triggers.py` is its contract. Clear becomes
instant (NOTHING). Overlap forcing keeps the CAT15 rule
(awareness-on cross-deck transitions overlap when supported).
