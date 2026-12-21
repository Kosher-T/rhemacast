# A7: app-owned live state, lazy deck loading

Branch `a7/live-model-lazy-load`, from `a6/live-snapshot`. No em dash.

## PART A: where live state lives today

- One shared `DisplayState` scope for the live screen (`core/display_state.py`), reached per tab through `DisplayStateHandle`. It holds `live_payload`, `_live_data`, `live_snapshot`, `cloaked` and the shared `motion` machine (`:60-130`).
- Each tab exposes `_current_display` as a property over the shared `live_data` (`ui/tabs/slides_tab.py:167-173`, `ui/tabs/presentation_tab.py:73-79`). The Decks tab additionally keeps `live_grid.deck`, a widget copy.
- Next/Previous: the hotkey calls `DisplayStateHandle.dispatch_step` (`core/display_state.py:716`), which asks `dispatch_to_owner` (`:682`) for the tab named by `content_owner_key` (`:699`, from `live_data.item_type`). For a slide that is the SLIDES tab, whose `_step_displayed` calls `_step_live` (`ui/tabs/slides_tab.py:1232`).
- Section jump (`song_nav_step`) is wired in the Decks tab only, by decision. It does not work from Scripture and stays that way.
- Pushes: Schedule double click in Decks (`ui/tabs/slides_tab.py:964`), Schedule double click in Scripture through `_apply_slide_display` (`ui/tabs/presentation_tab.py:557`, `:1621`), and search to live (`:816`).

### Why a hidden tab drops the update

A6 made the live snapshot the source for deck navigation, but only `SlidesTab._show_slide(publish=True)` writes it. A slide pushed from Scripture updates the shared `live_data` and payload, not the snapshot. Next then routes to the SLIDES tab and `_step_live` steps the old snapshot. If the Decks tab was never built, no SLIDES stepper is registered at all, `dispatch_to_owner` returns False, and the Scripture tab steps locally (its own slide path handles that case).

### The live control and the buttons

Next/Previous exist as global hotkeys and as buttons in `LivePreviewPanel`. Both tabs have their own Cloak and In/Out buttons, but the state behind them is shared on `DisplayState` (`cloaked`, `motion`), pinned by `tests/test_slides_clear.py::test_cloak_persists_across_tabs` and `::test_presentation_toggle_uncloaks_everywhere`.

### Live source

There is no explicit source today. `live_data.item_type` is the only discriminator: a verse dispatches to SCRIPTURE's `_step_verse`, a slide to SLIDES. Pushing a Scripture verse and pressing Next steps the neighbouring verses through `_step_verse`. Scripture's behavior is unchanged by A7.

### Reproduction

`tests/test_a7_live_model.py::test_next_follows_the_last_push_from_another_tab`: deck A is pushed live from the Decks tab, then deck B is pushed from the Scripture tab, then the shared Next runs. Before the fix it steps deck A (the stale snapshot). Same mechanism as Kosher's six steps, without the three real decks.

## PART B pointer

The large deck loading numbers, top costs and leak check are in
`docs/A7_deck_load.md` (bench: `tools/deck_load_bench.py`).
