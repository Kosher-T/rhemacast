# Performance log

Measurements are offscreen Qt 6 runs of a real `ThemeDesignerTab` with the real
QtWebEngine preview, timed through the Qt event loop with `QTest.mouseClick` on
the Containers-list row. "Settled" is the last `QEvent.Paint` on a widget
inside the tab. Unless a row says otherwise, one warm-up run is discarded.

## Measurements

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-12-04 | S3b item2 select different container, text page visible, offscreen, median 10 after 2 warm-ups | wip/text-groups | set_selected_container, app.processEvents | ~2.05-7.68 (S2; harness-dependent) | ~2.58 (measured this run) | pending |
| 2026-12-03 | S2 ITEM3 full measure-first, no changes for item3: offscreen panel harness + QEvent.Paint event filter + `_rebuild` counter; 10 runs after 2 warm-ups; median/p95; counts QEvent.Paint per class; widgets repainted; rows/panels rebuilt; display reload not instrumented | wip/text-groups | `measure_s2.py`; standalone `ThemePropertyEditor(text_only=True)`, NOT full ThemeDesignerTab+QtWebEngine | table printed; rows rebuilt=0; paints change-Size 12 / Visible 9 / Opacity 11 / font 9 / select-container 46; select-container med 7.51-7.68 p95 7.74-8.84 | not applied; prompt-provided item3 received after earlier partial; full drag-60 + webengine not measured | pending |
| 2026-12-03 | S2 ITEM3 after (no item3 changes applied; keyed already; under 150ms so not optimized per AGENTS) | wip/text-groups | same harness as before row | before table row above | unchanged: re-measured change-Size 2.55/2.95/12/12/0; Visible 2.19/2.32/9/9/0; Opacity 2.19/2.74/11/11/0; font 2.27/3.23/9/9/0; select-container 7.68/8.84/46/46/0 | pending |
| 2026-12-03 | S2 ITEM3 measure-first (no changes for item 3): change Size; toggle Visible; change Opacity; text page, offscreen, real ThemePropertyEditor(text_only), sections open, `set_value`/`setChecked`, `app.processEvents`, median of 10 after 1 warm-up | wip/text-groups | offscreen Qt 6, `time.perf_counter`, harness does not include full QtWebEngine pixel render; prompt truncated after item 3.1 so no top-two fix applied | — | Size 5.43; Visible 3.59; Opacity 3.18 | pending |
| 2026-12-03 | S1: select a different container with the text page visible | wip/text-groups | Offscreen Qt 6, real `ThemePropertyEditor(text_only=True)`, `set_selected_container` to the other of two verse containers, `app.processEvents`, 10 runs after 2 warm-ups, `time.perf_counter`; before = wip/main-queue worktree, after = wip/text-groups; median | 4.16 (median; 4.33 earlier in-place baseline) | 2.05 (median) | pending |
| 2026-12-03 | Phase A-E verification runs (offscreen harness) | wip/main-queue | Offscreen Qt 6 real ThemeDesignerTab + QTest; Chrome `--headless=new` renderer_rects | — | test-only measurements; Phase D3 perf not measured in numbers (not confirmed); accepted as-is by owner | accepted |
| 2026-11-24 | Container tab → Containers list: click Translation while Verse is selected, to last panel repaint (baseline) | `9531508` + uncommitted working tree | Offscreen Qt 6, real tab + QtWebEngine; `QTest.mouseClick` on `_StripRow`; 10 runs after 1 warm-up; 300 ms event drain; last tab `Paint` | — | 1052.6 (min 1019.5, max 1175.1); handler 814.8 | accepted |
| 2026-11-24 | Step 2a: lazy Split body + Stage text-panel rebind (same click/harness) | working tree | Same harness; 10 runs after 1 warm-up; 300 ms drain | 1052.6 | 429.2 (min 414.8, max 519.1); handler 274.1 | accepted |
| 2026-11-24 | Step 2b: lazy animation-card bodies + AnimationPanel rebind (same click/harness) | working tree | Same harness; 10 runs after 1 warm-up; 300 ms drain | 429.2 | 149.3 (min 147.2, max 175.4); handler 76.3 | accepted |
| 2026-11-24 | Step 2c attempt 1: container-page rebind, group-root rows still conditional | working tree | Same harness; 10 runs after 1 warm-up; 300 ms drain | 149.3 | 156.0 (min 154.3, max 182.9); handler 80.3 — verse was a group root, so its structure still forced a rebuild | accepted |
| 2026-11-24 | Step 2c final: uniform hidden group rows + container-page rebind (same click/harness) | working tree | Same harness; 10 runs after 1 warm-up; 300 ms drain | 156.0 | **38.6** (min 37.1, max 48.9); handler 8.6; 502 paints | accepted |

| 2026-12-29 | Typewriter fade reveal, 900+ letter units, per-16 ms-frame handler cost (CDP controlled clock, Date.now around each virtual frame; derived 1.2 GHz value = measured x 3.4, never measured) | `feat/typewriter-fade` | `tests/test_typewriter_fade.py::test_perf_900_letters`, both renderer copies | old player not frame-measured (visibility steps) | median 0 ms, p95 1 ms per frame on this machine; derived at 1.2 GHz: median 0 ms, p95 3.4 ms | pending |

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

## Prompt M highlight baseline (2026-11-28, before overlay changes)

Harness: `tests/test_highlight_alignment.py`, real `ThemeDesignerTab` with QTest
mouse sequences; renderer rects from the real `display.js` page in headless
Chrome at the Qt host pixel size; DPR 1, zoom 0.4. Rect error is the largest
difference of the four screen-pixel edges.

| Date | Action | Build | Method | Before (ms / px) | After (ms / px) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-11-28 | Move container `verse`, 5 steps, first harness pass | `fc8033d` | 7 sampled frames, overlay vs DOM `getBoundingClientRect` | error 9.2–20.0 px, 0 at release; frame median 4.0 ms | — | pending |
| 2026-11-28 | Same action after harness fidelity fixes | `fc8033d` | renderer fed the live read-model theme and the same payload content; Chrome viewport padded to match the Qt host | error 0.0 px on all 7 frames | — | pending |

Evidence from the first pass: renderer viewport was 768×289 while the Qt host
was 768×432, so `_sizeStage` scaled by 0.268 instead of 0.4; the payload left
`translation` empty, so JS excluded it from the group box while Python's
`resolve_scene` included it; and the probe read `workspace.theme()` (document
snapshot) instead of the live read model. These are harness faults, not product
faults — no product code was changed to obtain the 0.0 px result. A genuine
resolver difference remains: JS excludes empty-content members from the group
box, Python does not (`resolve_scene`); reported, not changed (out of scope).

## Prompt M after fixes (2026-11-28)

| Date | Action | Build | Method | Before | After | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-11-28 | Alignment at rest and through move/resize (DPR 1 & 2, zoom 0.3 & 0.5) | uncommitted | 8-test Chrome/Qt harness; max edge error | 9.2–20.0 px (first harness pass) | **0.00 px** on every sampled frame | pending |
| 2026-11-28 | Move/resize frame cost (excluding release commit) | uncommitted | Same harness, 6 move frames | 4.0 ms median | 3.3 ms median, 11.2 ms p95 | pending |
| 2026-11-28 | Selection settle after one warm-up | uncommitted | QTest click, event drain | 64.7 ms | **8.8 ms**, zero panel rebuilds | pending |
| 2026-11-28 | Release commit after a drag | uncommitted | Same harness | — | 129.9 ms (one document revision + panel update) | pending |

Fixes applied: `StageView._apply` no longer clamps fit width/height independently
(it had letterboxed the renderer inside a non-16:9 host while the overlay
filled the host); the overlay now reads only the live resolved rect pushed by
`set_scene` and no longer paints mouse-derived drag rects; group frames and
mats set `display:block` (`display.html` hides `.rc-container` by default, so
they were invisible); highlight colours/sizes, hover, 3 px click threshold,
Escape restore and Min/no-flip clamp were implemented in `StageSurface`.
No root-cause entries are added until owner acceptance.

## Prompt N: canvas anchor + signed offsets (2026-11-30)

Harness: offscreen Qt 6, real `ThemeDesignerTab` with a stubbed preview and a
stubbed `ThemePreview`; 60 `QTest.mouseMove` steps + `processEvents` per drag,
1 selection warm-up. "Before" is `fc8033d` in a clean worktree using the same
harness; "after" is the Prompt N working tree. No Chrome sampling is done
during the move loop, so these are pure UI-frame numbers.

| Date | Action | Build | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-11-30 | Move container `verse`, 60 Stage frames | `fc8033d` → Prompt N | median / p95 of 60 move intervals | 3.26 / 4.47 | **3.11 / 4.05** | pending |
| 2026-11-30 | Release commit after that drag | `fc8033d` → Prompt N | one `processEvents` after release | 143.1 | 148.6 | pending |
| 2026-11-30 | Commit one position offset (`x_field.set_value(..., emit=True)`) | `fc8033d` → Prompt N | 8 edits, median / p95; `_rebuild` calls counted | 152.44 / 170.77; 8 rebuilds | **8.22 / 19.77; 0 rebuilds** | pending |

Notes: all 60 drag frames are under the Prompt M 16 ms p95 budget both before
and after; the offset-only change removes the whole-page rebuild that every
other bound editor performed on a position commit. The release commit is a few
milliseconds slower after the change (one document revision plus a panel
update); it is reported, not optimized. The offset-edit p95 of 19.77 ms is a
settled-edit number, not a drag frame, and remains above the 16 ms frame
budget; it is reported, not optimized. No root-cause rows are added because
the owner has not accepted the results yet.

Prompt O (all pending owner acceptance; keyed updates only, no panel rebuild):

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-12-01 | Group drag on a tied member, real mouse through Qt loop | Prompt O uncommitted | 8 frames after press; median / p95 per frame; `ContainerWorkspace` offscreen | 3.11 / 4.05 (Prompt N baseline) | **3.19 / 3.92** | pending |
| 2026-12-01 | Container/trunk no longer writes group position | Prompt O uncommitted | source check + `test_a_container_edit_writes_no_group_state` | wrote group path / flipped `positionDriver` | no group write; driver unchanged | pending |


Prompt P (pending owner acceptance; keyed updates only, no rebuild; diagonal no-lock drag):

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-12-01 | Diagonal tied-container drag, real mouse, 60 steps | Prompt P uncommitted | one `revision`; marker==text; `test_diagonal_drag...` | axis-locked; `d` rewrite | both axes; X/Y rewrite; one undo | pending |

Prompt Q1 (pending owner acceptance; no panel rebuild during drag; keyed updates; resize `resize_with_pin` + once-per-frame `QScreen.refreshRate` coalescing, no fixed 16ms/60Hz cap):

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-12-01 | 120-step resize drag, `_update_drag`, offscreen Qt, `_update_drag` instrumented | Q1 uncommitted on 26bbae8 | `QTest` 120 moves + `qWait(1)`; median/p95 of `_update_drag` | 120 calls; median 0.868; p95 1.244 | ~9 calls (coalesced/frame); median 0.938; p95 1.125 | pending |
| Q6b hover→repaint (offscreen Qt, 200 real `QTest.mouseMove`, `ContainerWorkspace`, keyed `_hover_item`, no scene rebuild/reload) | 0.86 ms | 0.98 ms | hover==click `hit_item`, `update()` only on change; zero marker pixels in viewing |

Prompt S4a1 (height growth; pending owner acceptance):

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-12-04 | First render with growth active, length 400 (Chrome headless, harness) | S4a1 `9436299` + item 3 | `tools/autosize_table.py` timing; `performance.now()` around one `handlePayload`, forced layout | not measured before | font-first 25.5; container-first 50.1 | pending |
| 2026-12-04 | 60 content edits with growth active | same | same | not measured | median 0.0, p95 4.5 (virtual clock does not tick during a task; not usable) | pending |

The 60-edit median is not a usable number: Chrome's `--virtual-time-budget`
freezes `performance.now()` inside a synchronous task, so only the first
render is a real wall-clock sample. No cache is added in S4a1; the cache and
a trustworthy 60-edit timing are S4a2.

Prompt S4a2 item3 (fit cache; pending owner acceptance):

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-12-04 | `_rcFitSearchCount`, 60 no-change `_autoFitPanels` | S4a2 `c2df82e` | Chrome `tests/test_s4a2_fit_cache.py` | n/a (no cache) | `{c0:1,c1:1,c2:2,c3:2,c4:3,c5:3}`; +0 over 60 | pending |
| 2026-12-04 | `tools/autosize_table.py` re-run after cache | same | printed table | S4a1 tables | identical | pending |

Prompt S6b (nominal is the cap; pending owner acceptance):

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-12-04 | 60 nominal-size edits (size 40..90px), no content change | S6b uncommitted | Chrome `tools/autosize_table.py`; `performance.now()`, forced layout | n/a | font-first p95 5.8; container-first p95 10.1; median 0.0 (virtual clock) | pending |

Prompt S7a (container-only growth + painted rect channel; pending owner acceptance):

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-12-05 | 60 nominal-size edits with text autosize on/off | S7a `cab92c6` | Chrome `tools/autosize_table.py`, virtual clock | n/a | font-first first 8.1, median 0.0, p95 3.3; container-first first 13.0, median 0.0, p95 7.9 | pending |
| 2026-12-05 | 60 Size edits and 60 container Autosize toggles on a shown Theme Designer tab | S8 `9bd782e` + tools | Qt harness, real QTest events on the offscreen QtWebEngine window; input to paint/overlay | n/a (first measurement) | Size edit: model first 0.0 ms, median 0.0, p95 0.0; page paint first 55.9, median 57.5, p95 64.9 (goal 20, target 100). Autosize toggle: model first 0.0, median 0.0, p95 0.0; overlay match first 41.6, median 19.5, p95 23.7 | pending |
| 2026-12-05 | 60 Size edits, 60 Grow order chip clicks and 60 Max width edits on a shown Theme Designer tab | S9 tools `tools/frame_s9.py` | Qt harness, real QTest events on the offscreen QtWebEngine window; input to model, page paint, overlay match | n/a (first measurement of the Grow order and Max width rows) | Size edit: model first 0.0 ms, median 0.0, p95 0.0; page paint first 60.2, median 47.1, p95 59.6. Grow order click: overlay match median 21.1, p95 23.4 (the run's first click was a no-op on the already-selected chip). Max width edit: overlay match median 1.4, p95 2.4 | pending |

Prompt S10 B4 (group frame follows rendered member growth; pending owner acceptance):

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-12-07 | Text change grows an autosized group member, 60 Hz and 30 Hz, shown Theme Designer tab with real QWebEngine | S10 A `ed988eb` + B4 | `tools/s10_group_frames.py`: rendered group frame vs overlay group box per frame, paint serial and fit-search count | n/a (first group-boundary measurement) | overlay group box equals rendered frame at frame 0; gate 2 (60 Hz) / 3 (30 Hz) PASS; 60 idle frames 0 overlay updates, fit count 3 -> 3, serial unchanged, group height stable | pending |

Prompt S7e (em conversion preserving rendered size; measured offscreen QtWebEngine, pending owner acceptance):

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-12-08 | `size: 2em` first paint, autosize on, shown tab, 5 runs | pending | `tools/s7e_em_timing.py`: input -> UI settled -> DOM font-size | median 22.7 UI / 24.5 preview, painted 2px | median 23.3 UI / 24.2 preview, painted 32px | pending |

Prompt outline toggle layout (switch on the Outline label line, reset above; pending owner acceptance):

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-12-08 | Click Outline toggle, `ThemePropertyEditor` shown, 10 runs | pending | `tools/outline_toggle_probe.py`: real QTest mouse -> UI settled | median 8.61 | median 12.61 | pending |
| 2026-12-08 | Click Outline toggle, full Theme Designer tab, 3 runs | pending | `tools/outline_toggle_preview_probe.py`: real QTest mouse -> UI settled -> DOM stroke | median 96.35 UI / 119.91 preview | median 97.17 UI / 122.81 preview | pending |

Geometry: before label y=553, switch y=581, reset y=552; after label y=571, switch y=571, reset y=548. All timings are below the 150 ms no-optimisation threshold, so no optimisation was attempted.

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-12-08 | S12b one-custom render; preview updated + UI settled | `/tmp/rc-s12b-base` HEAD `40a07c4` vs `s12/one-theme` uncommitted S12b; median 3 shown-window runs; offscreen harness numbers not scaled | Real `ThemeDesignerTab` + QtWebEngine + `Ride`; `_renderDisplay` custom-only payload; `QEvent.Paint` filter; preview checks legacy `#verse-text` before vs `#rc-cont-c1 .verse-text` after; `rendered_ms` + last `QEvent.Paint` after 50 ms quiet | rendered 1.79; settled 13.39 | rendered 1.84; settled 11.24 | pending |

S12b frame evidence, 60 Hz custom-only `Ride` + `frame_table`, frames 0-9 + 30:
growth/outline/transform/group/overlay printed; idle 60 printed separately in
`docs/screenshots/s12b/`; strips `s12b_custom_{growth,outline,transform,group,overlay}_60hz_strip.png`.

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-12-08 | S12b custom-only growth/outline/transform/group/overlay frames + idle 60 | `s12/one-theme` S12b | `tools.frame_capture.Ride`, `frame_table`, real shown QtWebEngine; 60 Hz; frames 0-9 + 30; printed per-frame `stored`, `resolved`, `dom`, `overlay`, `font`, `color`, `overflow`; idle 60 printed renderer + overlay deltas | not run on HEAD | printed in `docs/screenshots/s12b/`; idle 60 zero work | pending |

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-12-09 | `tools/autosize_table.py`, font-first, 60 nominal-size edits; tool file unchanged | `s12/one-theme` S12b | printed table + `TIMING`; first 7.6; per-edit median 0.0; p95 3.7; output `docs/screenshots/s12b/autosize_table_printed.txt`; `git diff --exit-code tools/autosize_table.py` clean | not measured in this S12b run | table printed; timing values above are not before/after deltas | pending |
| 2026-12-09 | Kosher shown-window handtest, 10 frames per step, one PASS/FAIL per step | current vs committed `HEAD` baseline | `tools/s8_handtest.py`; printed `docs/screenshots/s12b/kosher_flow_printed.txt`; 9 PASS + `Ctrl+Z after growth` FAIL `(no document undo exists)`; same FAIL at `HEAD`; pre-existing not S12b | baseline same known failure | same known failure; no new failure | pending |

Prompt refine-text-box Item 4 Box margins + padding (offscreen shown harness, 60 Hz; pending owner acceptance):

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-12-11 | Box Margins + Padding per-side renderer + panel correction; test file `tests/test_refine_box.py`, 110 cases; peak RSS printed | `refine/text-box`, Item 4 uncommitted | `/usr/bin/time -v` + pytest `-vv -s`; measured DOM rects; not before/after timing pair | baseline pre-Item4 `52 failed, 58 passed` in 81.44s; failed before output `docs/screenshots/refine_box/baseline_before_item4.txt` | `110 passed` in 80.78s; after output `docs/screenshots/refine_box/tests_after_item4.txt`; peak RSS `218816 KiB`; time/work values are not optimization claims | pending |
| 2026-12-11 | Margins frame strips at 0 / 40 / 200; Padding frame strips at 0 / 40 / 200 | `refine/text-box`, Item 4 uncommitted | `tools.frame_capture.Ride` + `frame_table`, shown window, real QWebEngine, 60 Hz; all four sides set per frame; strips + printed tables | baseline Box values did not move rendered output | `docs/screenshots/refine_box/refine_box_{margin,padding}_{0,40,200}_60hz_strip.png`; `frame_tables_printed.txt`; inner geometry checks passed, monotonic is not applicable to inset edits; not confirmed visually | pending |
| 2026-12-11 | Final `tests/test_refine_box.py`, 111 cases, verbose, after comment/docs only | `refine/text-box` Item 4 commit `0640626` + verification | `/usr/bin/time -v` + pytest `-vv -s`, one file; output `docs/screenshots/refine_box/tests_after_item4.txt` | `110 passed` in 80.78s, peak RSS 218816 KiB earlier row | `111 passed` in 88.63s, peak RSS `314784 KiB`; not an optimization claim | pending |

Prompt polish-justify-alignment, shown offscreen harness; rendered output change + keyed rebind; pending owner acceptance:

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-12-12 | `text_align` alternate left/justify, Qt real chip events; model median + paint + overlay; 60 repeats, keyed isolation | `polish/justify-alignment` pre `6a0b1f2`, pre-keyed `measure_justify_after`, after `97b54bf`, `measure_justify_after_keyed`; `taskset -c 0`; output `docs/screenshots/polish_justify_alignment/measure_*` | QTest shown window; model / one frame / `_rcPaintSerial`; overlay match; `_rcFitSearchCount`; idle60; `_render` | model 139.45 / paint 163.65 / overlay 165.86; p95 158.03 / 184.84 / 186.56; idle was known settled; no justify baseline perf claim for renderer alone | model 9.94 / paint 26.92 / overlay 28.03; p95 17.82 / 48.50 / 50.28; idle 0 / 0; output `text-align-last=justify`; final rendered output tested | pending |
| 2026-12-12 | Justify alignment 100 real events in 1s; keyed rebind comparison; stress + memory 200; idle 60 | `polish/justify-alignment` `97b54bf`; printed `docs/screenshots/polish_justify_alignment/stress_*`; `memory_*` | QTest real events; reacquire chip after rebuilds in pre-keyed harness; slow-run equality; varied pending; revert; selection; close 50; RSS; `taskset -c 0`; peak RSS printed | stress 100 in 5.306s; 200-edit RSS +1200 KiB; full rebuild profile per edit; no exception + slow equality already passed; idle was not reached in failed run | stress 100 in 1.693s; final + slow output equal; pending + selection + revert + reopen passed; idle 0 / 0; memory 200 +576 KiB; full `measure` leak test +444 KiB; RSS itself never decreases; **100 in 1s still not met**; printed peak RSS | pending |
| 2026-12-12 | Justify renderer + output; CDP 4x; frames 0-9 +30 at 60 +30 Hz; strips; characterization 3x; regressions | `polish/justify-alignment`; output `docs/screenshots/polish_justify_alignment/` | CDP `Emulation.setCPUThrottlingRate` rate=4, approximation not 1.2 GHz; CDP **before not measured**, after first/median/p95 printed; custom rendered `Range` frame tables + `make_strip`, Pillow; real shown QTest + Chrome | not measured CDP before; rendered-DOM regression before 4 failed on 3 runs; final-line + short output failed | CDP 4x first 58.4 / median 9.0 / p95 30.9, fit 0; regression 6 passed 3x; frame checks passed; output equality + idle + rect + overlay checks; visual viewing unsupported | pending |

Prompt polish-margin-padding-live-preview, shown offscreen harness via QTest real drags at the tab boundary (stub preview + recording manager); correctness fix, pending owner acceptance:

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-12-12 | Box margintop scrub step + burst publishes; 60 repeats, `taskset -c 0`; peak RSS printed | pre-fix `measure_margin_live`, post-fix `18eac96`; output `docs/screenshots/polish_margin_padding_live_preview/measure_*` | real QTest press/move/release on shown field; `_preview_timer` frame; recorder at `PreviewManager`; idle60 | step first/median/p95 0.26/0.147/0.266; **previewed emits 0**; 12-move burst publishes 0/0 before frame; only release flushed | step first/median/p95 0.26/0.272/0.405; previewed emits 61/61; burst 0 immediate, 1 after frame (coalesced), release flush 1; idle 0/0/0 | pending |
| 2026-12-12 | Margin drags 200 alternating; determinism 50; 100 edits in 1s; frames 0-9+30 at 60/30 Hz | `polish/margin-padding-live-preview` `18eac96`; printed `docs/screenshots/polish_margin_padding_live_preview/` | `taskset -c 0`; RSS via psutil + `ru_maxrss` peak; rapid vs slow equality; frame tables stored vs published | RSS 200 delta 1158880 KiB (grew in commit `changed` slots; cause not confirmed, out of scope); determinism True; idle 0 | RSS 200 delta 152 KiB (commit write dedupes after preview, so `changed` slots no longer fire per drag); determinism True; 100 edits 0.142 s; frames monotonic, stored==published, frame30==frame9 | pending |

Prompt polish-justify-narrow-width, block outline conversion fidelity fix; one-time cost, pending owner acceptance:

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-12-14 | `convertOutlineScope` on a fresh clone of an outlined justified verse, 59 samples x 3 runs | before `81d175c`, after `777946d`; Chrome harness `taskset -c 0` | `performance.now` around the conversion; median / p95 per run | median 2.7 / 2.6 / 3.1; p95 4.5 / 5.0 / 5.3 | median 2.5 / 2.6 / 2.7; p95 3.6 / 4.1 / 3.6 | pending |

Correctness context: before the fix the outlined SVG lines were 693.6 to 823.2 px wide against a 827.4 px content width; after, each line matches the HTML layout within 0.6 px for left, center, right and justify. No per-frame work added.

Prompt fix-nominal-geometry (move commits write position only), offscreen pytest harness on a bare `ThemeDocument`; correctness fix, pending owner acceptance:

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-12-15 | `ThemeDocument.move_container` 200x, alternating +1/-1 px | `fix/nominal-geometry` `ea3ca06` + timing test | offscreen pytest, bare document (no UI listeners), `time.perf_counter`; `tests/test_nominal_geometry.py::test_the_move_commit_stays_under_a_generous_budget` | not measured (the old path was `set_container_rect`, same single `changed` emit; no optimization claim) | 43.36 total, 0.22 per commit; budget 1000 | pending |
| 2026-12-15 | Idle 60 frames at 60 Hz, real Theme Designer + QtWebEngine, 6 scenarios | `fix/nominal-geometry` `ea3ca06` | `_rcPaintSerial` and `ContainerWorkspace._overlay_update_count` deltas over 60 frames | not measured | paint 0, overlay 0 in all 6 scenarios | pending |

Prompt P3 (group ties), offscreen harness; the main user action is the Group page Align grid click:

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-12-16 | Group Align grid click (40 clicks, offscreen) | `fix/group-ties` group align commit | offscreen pytest harness, shown `ThemePropertyEditor`, `time.perf_counter` from QTest click to events processed | not measured (same one `changed` emit; placement only) | first 16.23, median 4.14, p95 8.20 | pending |
| 2026-12-16 | Idle 60 frames at 60 Hz, real Theme Designer + QtWebEngine, group ties visual check | `fix/group-ties` | `_rcPaintSerial`, `_overlay_update_count` and document revision deltas | not measured | paint 0, overlay 0, revision 0 | pending |

Prompt P4 (refresh and keep-ratio), offscreen harness:

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-12-16 | Text Autosize switch on, real Theme Designer + QtWebEngine | `fix/refresh-and-keep-ratio` `f4cfaff` | one real click, paint serial and rendered font/height per frame | paint 1, font 60px, height 216.5 unchanged | paint 1, font 16px, height 14.4 on frame 0 | pending |
| 2026-12-16 | Idle 60 frames at 60 Hz after the keep-ratio growth run | `fix/refresh-and-keep-ratio` `f8679ab` | paint serial, document revision and overlay update count deltas | not measured | paint 0, revision 0, overlay 0 | pending |
| 2026-12-16 | autosize table, unchanged tool | `fix/refresh-and-keep-ratio` | `tools/autosize_table.py` | not measured | font-first first 7.9, p95 2.6; container-first first 14.9, p95 6.7 | pending |
| 2026-12-18 | Stage drag frame, snap on (12 candidate lines), 300 `_update_drag` calls | `s14/snap` `63b0d57` | offscreen ThemeDesignerTab + real QtWebEngine, `time.perf_counter`, median | 0.686 (snap off, same run) | 0.677 (snap on) | pending |

Prompt AN1 (animation element chips), offscreen harness; the main user action is switching the Animate chip:

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-12-21 | Animate chip switch (20 clicks, Text/Border alternating, 4 containers) | `an1/animation-elements` | offscreen pytest harness, shown `AnimationPanel`, `time.perf_counter` from QTest click to events processed | not measured (the old dropdown rebuilt the same panel; no optimization claim) | first 47.27, median 59.85, p95 67.68; derived at 1.2GHz (x3.4): median 203.5, p95 230.1 | pending |

Prompt AN6 (one container selection), offscreen harness; the main user action is clicking a container in the middle pane's list, measured to the Animations heading and cards showing that container:

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-12-24 | Middle pane container row click (20 alternating clicks, shown ContainerWorkspace + AnimationPanel on one document) | `an6/one-container-selection` | offscreen harness, `time.perf_counter` from QTest click to the Animations heading naming the new container; derived at 1.2GHz (measured x3.4) in the commit report | first 33.42, median 26.91, p95 33.42; derived median 91.48 | first 24.18, median 22.80, p95 26.70; derived median 77.54 | pending |

## PERF0 throttled runs

One row per throttled run from `tools/throttled_perf.py`.

| Date | Scenario | Mode | Target | Realized | Cores | Wall time | Peak memory | Top costs |
|---|---|---|---|---|---|---|---|---|
| 2026-12-24 | PERF0 proof: benchmark unthrottled 1/3 | none | n/a | none (unthrottled baseline) | 0 | 1.930 s | 19.3 MB | n/a |
| 2026-12-24 | PERF0 proof: benchmark 1GHz-quota 1/3 | quota | 1 GHz | cpu.max 50000 100000 (50% of 1 core(s)) | 0 | 3.803 s | 19.3 MB | n/a |
| 2026-12-24 | PERF0 proof: benchmark unthrottled 2/3 | none | n/a | none (unthrottled baseline) | 0 | 1.831 s | 19.3 MB | n/a |
| 2026-12-24 | PERF0 proof: benchmark 1GHz-quota 2/3 | quota | 1 GHz | cpu.max 50000 100000 (50% of 1 core(s)) | 0 | 4.012 s | 19.1 MB | n/a |
| 2026-12-24 | PERF0 proof: benchmark unthrottled 3/3 | none | n/a | none (unthrottled baseline) | 0 | 2.216 s | 19.4 MB | n/a |
| 2026-12-24 | PERF0 proof: benchmark 1GHz-quota 3/3 | quota | 1 GHz | cpu.max 50000 100000 (50% of 1 core(s)) | 0 | 4.014 s | 19.1 MB | n/a |

## AN14 timing proof measurements

Harness measurements from `tests/test_an14_timing_proof.py` (headless Chrome
via CDP; not a UI action, no before/after optimization claim):

| Date | Measurement | Build / commit | Method | Result |
|---|---|---|---|---|
| 2026-12-28 | Frame proof, `display/display.js`, 6 scenarios | `an14/deterministic-animations` | pytest with controlled clock and CDP screenshots | 32.09 s |
| 2026-12-28 | Frame proof, `ui/widgets/display_view.py`, 6 scenarios | `an14/deterministic-animations` | pytest with controlled clock and CDP screenshots | 32.97 s |
| 2026-12-28 | Real-time proof, one unpaused Play all, `display/display.js` | `an14/deterministic-animations` | pytest wall clock, manifest tolerance 160 ms | 13.57 s first run, 13.68 s with start/end logging |

## HOTKEY: In/Out Toggle

Offscreen harness measurement of the main user action, pressing the Out/In
hotkey (F8) on the SCRIPTURE tab with a live verse. 60 samples after one warmup,
timing QTest.keyClick through event processing until the button label changes
and the routed action is sent. Preview stayed unchanged (0 updates). The test
`tests/test_out_in_hotkey.py::test_out_in_hotkey_ui_settles_under_a_generous_budget`
guards the budget.

| Date | Action | Build / commit | Method | Before (ms) | After (ms) | Accepted by owner |
|---|---|---|---|---|---|---|
| 2026-12-29 | Out/In hotkey F8 on SCRIPTURE live verse, 60 samples | `hotkey/out-in-toggle` before `e0f4703`, after hotkey fix working tree | offscreen pytest harness, real QTest key event, button label fixed point | first 5.24 / median 0.58 / p95 7.12; derived 1.2GHz median 1.98 / p95 24.22; preview 0 updates | first 5.27 / median 1.10 / p95 7.51; derived 1.2GHz median 3.75 / p95 25.55; preview 0 updates | pending |

Correctness change only (text-field guard and auto-repeat guard); the extra
event filter checks add about 0.5 ms median, under the 150 ms no-optimize line.
Prompt S11 (QtWebEngine test memory and process hygiene; measured offscreen with `tools/proc_watch.py`, `RHEMACAST_PROC_WATCH=1`; pending owner acceptance):

| Date | File / run | Before peak RSS, children left | After peak RSS, children left | Why |
|---|---|---|---|---|
| 2026-12-08 | `test_s8_live_state.py` | 2317 MB, 14 | 529 MB, 0 | page teardown: close, deleteLater, flush |
| 2026-12-08 | `test_s9_width_growth.py` | 3165 MB, 20 | 559 MB, 0 | same |
| 2026-12-08 | `test_theme_switch.py` | 1379 MB, 4 | 637 MB, 0 | same |
| 2026-12-08 | `test_s10_group_growth.py` | 1424 MB, 1 | 1418 MB, 0 | renderer closed; the rest is Chrome's floor |
| 2026-12-08 | `test_s10_text_outline.py` | 1425 MB, 1 | 1450 MB, 0 | temp Chrome profile now removed |
| 2026-12-08 | all 34 WebEngine files, one pytest process | 1498 MB peak at 33 percent (crashed run) | 3741 MB peak, 7 children | not under the 3 GB target: 2257 MB is the Python heap, so run files one at a time |
| 2026-12-08 | `test_theme_designer_theme_selector.py` | not measured | 439 MB, 0 | target-file verification |
| 2026-12-08 | `test_theme_designer_stage.py` | not measured | 110 MB, 0 | target-file verification |
| 2026-12-08 | `test_theme_designer_m1_batch1.py` | not measured | 273 MB, 0 | target-file verification |
| 2026-12-08 | `test_theme_container_geometry.py` | not measured | 1399 MB peak (7 children), 0 left | one Chrome per page test |
| 2026-12-08 | `test_highlight_alignment.py` | not measured | 1527 MB peak (5 children), 0 left | one Chrome per page test |
| 2026-12-08 | `test_phase9_ui.py` | aborted (SIGABRT) | 2784 MB peak (2 children), 0 left | the full app boots now (torch/faiss dominate) |
| 2026-12-08 | `test_theme_v2_designer_roundtrip.py` | not measured | 125 MB, 0 | target-file verification |
