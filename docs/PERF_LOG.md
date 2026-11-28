# Performance log

Measurements are offscreen Qt 6 runs of a real `ThemeDesignerTab` with the real
QtWebEngine preview, timed through the Qt event loop with `QTest.mouseClick` on
the Containers-list row. "Settled" is the last `QEvent.Paint` on a widget
inside the tab. Unless a row says otherwise, one warm-up run is discarded.

## Measurements

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-11-24 | Container tab → Containers list: click Translation while Verse is selected, to last panel repaint (baseline) | `9531508` + uncommitted working tree | Offscreen Qt 6, real tab + QtWebEngine; `QTest.mouseClick` on `_StripRow`; 10 runs after 1 warm-up; 300 ms event drain; last tab `Paint` | — | 1052.6 (min 1019.5, max 1175.1); handler 814.8 | accepted |
| 2026-11-24 | Step 2a: lazy Split body + Stage text-panel rebind (same click/harness) | working tree | Same harness; 10 runs after 1 warm-up; 300 ms drain | 1052.6 | 429.2 (min 414.8, max 519.1); handler 274.1 | accepted |
| 2026-11-24 | Step 2b: lazy animation-card bodies + AnimationPanel rebind (same click/harness) | working tree | Same harness; 10 runs after 1 warm-up; 300 ms drain | 429.2 | 149.3 (min 147.2, max 175.4); handler 76.3 | accepted |
| 2026-11-24 | Step 2c attempt 1: container-page rebind, group-root rows still conditional | working tree | Same harness; 10 runs after 1 warm-up; 300 ms drain | 149.3 | 156.0 (min 154.3, max 182.9); handler 80.3 — verse was a group root, so its structure still forced a rebuild | accepted |
| 2026-11-24 | Step 2c final: uniform hidden group rows + container-page rebind (same click/harness) | working tree | Same harness; 10 runs after 1 warm-up; 300 ms drain | 156.0 | **38.6** (min 37.1, max 48.9); handler 8.6; 502 paints | accepted |

Harness fidelity: this is not the real app window. Offscreen software painting
left a 390-event repaint backlog; real GPU compositing may settle sooner, while
the owner's stopwatch reading is over 2 s. The preview pipeline itself was not
touched by this action (0 load/update/sample calls, 0 document revision change).

## Root causes

| Action | What it was doing wrong | How it was fixed | Before (ms) | After (ms) |
|---|---|---|---|---|
| Select a container | `ThemePropertyEditor` rebuilt the Stage text page: 82 rows (25 visible), a `SplitEditor` (178 ms) and per-type rows, even though only the values changed | Text page is built once with a mutable container prefix; selection updates each bound widget with `set_value(..., emit=False)`, and the Split editor is built on first expand | 507 | ~2 (rebind) |
| Select a container | `AnimationPanel._rebuild` destroyed and recreated five cards; every card built its full body (225 ms across cards) and an eager Split editor, including four closed cards | Cards and the panel Split editor are lazy; selection reuses the cards, updates each slot, and rebuilds only an editor whose body is open | 198 + 225 | ~3 |
| Select a container | The container page rebuilt 31 rows (64–76 ms); Verse was a group root, so conditional group-background rows made its structure differ from Translation and forced the rebuild | Type variants and group-background rows are built once (hidden when inactive); selection repoints mutable paths and re-syncs Position, size markers, shadow state and identity | 76 | ~7 |

All rows above are `accepted = accepted` by the owner.
Remaining cost after the final measurement: container Position re-sync (~5 ms, mostly `setVisible`), AnimationPanel slot rebind (~3 ms), Stage text rebind (~2 ms); the settled time is then dominated by offscreen repaint/compositing (~30 ms).

## Groups: select, edit, drag, drill, driver switch (2026-11-28)

Harness: offscreen Qt 6, real `ThemeDesignerTab` with a stubbed preview, real
`QTest` mouse sequences on the Stage. "Settled" is the last `QEvent.Paint` on a
widget inside the tab after a 25 ms quiet window; 1 warm-up + 6 runs. Preview
latency is the time to the `PreviewManager` publish (the page itself is stubbed;
headless QtWebEngine aborts). The same harness selects a plain container in
**156.5 ms** and drags a container at ~5 ms/frame, so the settled numbers below
include a large offscreen software-repaint cost that is not group-specific.

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-11-28 | Select a group (single click inside its box) | working tree | Real tab + Stage; paint-quiet settle, 6 runs | — | 154.8 (min 146.2, max 176.6); plain container in same harness 156.5 | pending |
| 2026-11-28 | Edit the group's position field | working tree | Same harness; `set_value(..., emit=True)` | — | 223.2 (min 205.9, max 236.2) | pending |
| 2026-11-28 | Drag a group, per frame | working tree | 5 `QTest.mouseMove` + `processEvents` steps, median | — | 5.1 (min 4.6, max 6.2) | pending |
| 2026-11-28 | Double-click to drill into a container | working tree | Same harness; `QTest.mouseDClick` | — | 33.5 (min 32.2, max 43.7) | pending |
| 2026-11-28 | Driver switch (edit trunk after the group drove) | working tree | Same harness; trunk X field, group → trunk | — | 198.7 (min 190.5, max 231.8) | pending |

Notes: per-frame drag and drill-down are inside the 50 ms target. The three
settled numbers above are not; none has been optimized yet, and root causes are
deliberately left unrecorded until the owner accepts or rejects a fix. The
equivalent plain-container actions in this harness cost about the same, so no
group-specific rebuild has been identified by measurement.

## Prompt K: create / select / group edit / container edit (2026-11-28)

Harness: offscreen Qt 6, real `ThemeDesignerTab` with a stubbed preview, real
`QTest`-driven signals. "Settled" is the last `QEvent.Paint` inside the tab after
a 25 ms quiet window; 1 warm-up + 6 runs. The page itself is stubbed (headless
QtWebEngine aborts), so preview publish latency is not separately timed here.
One optimization was applied between the two runs (selection no longer rebuilds
the Group page); no root causes are recorded pending owner acceptance.

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-11-28 | Create a group by adding a tie | uncommitted working tree | Real tab; paint-quiet settle, 6 runs | 249.0 | 247.2 | pending |
| 2026-11-28 | Select a group from the Groups list | uncommitted working tree | Same harness; `setCurrentRow` after clearing | 180.6 | **18.9** | pending |
| 2026-11-28 | Edit one group property (opacity) | uncommitted working tree | Same harness; bound NumberField commit | 232.3 | 231.9 | pending |
| 2026-11-28 | Edit one container property (Position X) | uncommitted working tree | Same harness; bound NumberField commit | 248.7 | 256.9 | pending |

Notes: selection is inside the 50 ms target after the change; the other three
are not. Group property edits update the bound row in place and do not rebuild
a panel. A tie edit still rebuilds the container page and the Stage scene, and
a container edit still rebuilds the container page; those are the edits the
owner asked to be reported. No root-cause entries are added until acceptance.
