# Performance log

Measurements are offscreen Qt 6 runs of a real `ThemeDesignerTab` with the real
QtWebEngine preview, timed through the Qt event loop with `QTest.mouseClick` on
the Containers-list row. "Settled" is the last `QEvent.Paint` on a widget
inside the tab. Unless a row says otherwise, one warm-up run is discarded.

## Measurements

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-11-24 | Container tab → Containers list: click Translation while Verse is selected, to last panel repaint (baseline) | `9531508` + uncommitted working tree | Offscreen Qt 6, real tab + QtWebEngine; `QTest.mouseClick` on `_StripRow`; 10 runs after 1 warm-up; 300 ms event drain; last tab `Paint` | — | 1052.6 (min 1019.5, max 1175.1); handler 814.8 | pending |
| 2026-11-24 | Step 2a: lazy Split body + Stage text-panel rebind (same click/harness) | working tree | Same harness; 10 runs after 1 warm-up; 300 ms drain | 1052.6 | 429.2 (min 414.8, max 519.1); handler 274.1 | pending |
| 2026-11-24 | Step 2b: lazy animation-card bodies + AnimationPanel rebind (same click/harness) | working tree | Same harness; 10 runs after 1 warm-up; 300 ms drain | 429.2 | 149.3 (min 147.2, max 175.4); handler 76.3 | pending |
| 2026-11-24 | Step 2c attempt 1: container-page rebind, group-root rows still conditional | working tree | Same harness; 10 runs after 1 warm-up; 300 ms drain | 149.3 | 156.0 (min 154.3, max 182.9); handler 80.3 — verse was a group root, so its structure still forced a rebuild | pending |
| 2026-11-24 | Step 2c final: uniform hidden group rows + container-page rebind (same click/harness) | working tree | Same harness; 10 runs after 1 warm-up; 300 ms drain | 156.0 | **38.6** (min 37.1, max 48.9); handler 8.6; 502 paints | pending |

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

No optimization has been accepted by the owner yet; all rows above are `accepted = pending`.
Remaining cost after the final measurement: container Position re-sync (~5 ms, mostly `setVisible`), AnimationPanel slot rebind (~3 ms), Stage text rebind (~2 ms); the settled time is then dominated by offscreen repaint/compositing (~30 ms).
