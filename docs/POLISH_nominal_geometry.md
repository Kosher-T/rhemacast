# Nominal geometry: a move never writes width or height

Branch: `fix/nominal-geometry` from `polish/group-tie-lasso` (`efa6453`).
No push. No stash. No em dash. `SCHEMA_VERSION` stays 2. The Effects section
was not touched. Both renderer copies were not edited (empty diff).

Rule enforced: a container's nominal W/H may change ONLY from the Size number
boxes or from dragging one of the eight boundary handles.

## Checklist

- [x] ITEM 0 Visual check harness (`tools/visual_check.py`)
- [x] ITEM 1 Every writer of container W/H, plus both bug reproductions
- [x] ITEM 2 Fix and enforce (position-only commit, canvas clamp, guard test)
- [x] ITEM 3 Tests written first, confirmed failing at HEAD
- [x] ITEM 4 Visual check (numbers, strips, panel shots, idle, tools)
- [x] Report and KOSHER DECIDES

## ITEM 0: visual check harness

`tools/visual_check.py` turns a render into numbers because an agent cannot
view an image:

| Helper | What it does |
|---|---|
| `platform_report` | xvfb / real window / Qt platform actually in use |
| `capture` / `grab`, `canvas_and_overlay` | widget or Stage pixels as a `QImage` |
| `bbox_of_color`, `bbox_non_background` | bounding box of a colour or of non-background pixels (numpy) |
| `compare_rect`, `measure_frame` | expected rectangle against measured, 1 px tolerance |
| `write_measurements` | one JSON of every check with passed/failed counts |
| `labeled_strip` | tiled frames with labels, every one tagged `agent_viewed: false` (PNG label + JSON sidecar) |
| `mouse_drag`, `drag_strips` | real QTest press/move/release at widget coordinates; frames 0 to 9 and 30 at 60 and 30 Hz |

Platform result on this machine: `xvfb` false (no `xvfb-run` / `Xvfb`),
`real_window` true (`DISPLAY=:1`, `WAYLAND_DISPLAY=wayland-1`), Qt platform
`wayland`. A real window was available and the ITEM 4 run used it; the harness
falls back to a shown offscreen window only when no display exists.

Harness self-test (`python tools/visual_check.py --self-test`): a known
80x40 rectangle painted at (20,30) is measured back as (20,30,80,40) by both
the colour and the non-background probe, delta (0,0,0,0), tolerance 1 px.
The self-test strip is written and its sidecar says `agent_viewed: false`.
PASS.

## ITEM 1: every writer of container width and height

Reproduced first with real QTest mouse events on the Stage overlay (real
renderer, real document). Two independent triggers, one mechanism.

| # | Path | What it writes | May write W/H? |
|---|---|---|---|
| 1 | `StageSurface._update_drag` move -> `preview` / `changed` (before) | full live rect including W/H | **No, but did** |
| 1b | same path after this branch: `move_preview` / `moved` | two floats `dx, dy` | No (signature) |
| 2 | `StageSurface._clamp_rect` in move, group and keyboard paths (before) | clamped rect, size clamped to canvas | **No, but did** |
| 2b | `_clamp_position` (after) | x, y only | No |
| 3 | `StageSurface._update_drag` resize -> `preview` / `changed` | full rect | Yes (handle) |
| 4 | `StageSurface._update_drag` group -> `group_preview` / `group_changed` | group rect | No size write in the workspace |
| 5 | `StageSurface.keyPressEvent` container -> `changed` (before) | full rect | **No, but did** |
| 5b | same, after: `moved(dx, dy)` | position delta | No |
| 6 | `StageSurface.keyPressEvent` group -> `group_changed` | group rect | No size write |
| 7 | `ContainerWorkspace._on_canvas_preview` -> `_apply_canvas` -> `geometry.apply_rect` | read-model rect | Yes for a handle resize |
| 8 | `ContainerWorkspace._on_canvas_changed` -> `ThemeDocument.set_container_rect` | document rect | Yes (handle resize) |
| 9 | `ContainerWorkspace._on_group_canvas_preview` -> `translate_trunk` -> `apply_rect` (before) | read-model rect | **No, but did** |
| 9b | same, after: `translate_trunk` -> `apply_position` | read-model position | No |
| 10 | `ContainerWorkspace._on_group_canvas_changed` trunk branch -> `set_container_rect` (before) | document rect | **No, but did** |
| 10b | same, after: `ThemeDocument.move_container` | document position | No |
| 11 | `ContainerWorkspace._write_model_position` (Position X/Y field) -> `set_container_rect` (before) | document rect | **No, but did** |
| 11b | same, after: `move_container` with a delta | document position | No |
| 12 | `ContainerWorkspace._write` for `width` / `height` | document size | Yes (number box) |
| 13 | `ThemeDocument.set_group_rect` -> `apply_rect` (before) | document rect | **No, but did** |
| 13b | same, after: `apply_position` | document position | No |
| 14 | `ThemeDocument.clear_group_position` -> `apply_rect` (before) | document rect | **No, but did** |
| 14b | same, after: `apply_position` | document position | No |
| 15 | `ThemeDocument.duplicate_container` -> `apply_rect` | new container geometry | Yes (creation, not an edit) |
| 16 | `_on_grown_rects` -> `_painted_rects` | overlay only | No document write |
| 17 | `normalize_theme` on load | clamps W/H on load | not an edit path |

Unit conversion, normalize and rounding were checked: `apply_rect` uses
`_EPS = 0.51` on the resolved rect, and `_clean` rounds to 2 decimals, so a
sub-pixel rounding difference alone does not write. The writes came from a
painted rect that genuinely differed from nominal.

### Root cause A: the move commit carried the displayed (inset) size

The drag origin is the overlay box, and the overlay box is the renderer's
painted rect (`_painted_rects`), which is the container rect inset by the text
block margins (`_boxInsets` / `_insetRect` in `display_view.py`). The release
commit passed that whole rect to `apply_rect`, which saw a width/height change
and wrote it into the document. Every drag repeated the subtraction.

Evidence, real drags, container autosize off, nominal 400x200, text margin 10:

| Drag | Stored W/H | Overlay box |
|---|---|---|
| start | 400x200 | 380x180 |
| 1 | 380x180 | 360x160 |
| 2 | 360x160 | 340x140 |
| 3 | 340x140 | 320x120 |

With margin 0 the same drags left 400x200 unchanged, so the margin inset is
the difference that did it. A max clamp smaller than the nominal size is the
same mechanism (painted = max).

### Root cause B: the move commit carried the grown size

With container autosize on, `_painted_rects` holds the grown rect (up to
max_width / max_height). The same commit wrote it back.

Evidence, real drags, autosize on, nominal 400x150, max 600x400, long text,
text autosize off:

| Drag | Stored W/H |
|---|---|
| start | 400x150 (painted 600x400) |
| 1 | 600x400 |
| 2 | 600x400 |

The first drag made W/H equal to max, exactly as reported.

A third observation (not confirmed as either reported bug): a container that
is under about 16 screen px tall cannot be moved by its center, because the
8 px handle hit squares cover the whole height, so a press starts a resize.
The template's reference/translation containers are that small at Fit zoom.
See KOSHER DECIDES 3.

## ITEM 2: fix and enforce

One channel for moves, typed so it cannot carry a size:

- `StageSurface.move_preview(str, float, float)` and `moved(str, float, float)`
  carry `dx, dy` in design pixels. A move payload is two floats; there is no
  place for a width or height.
- `ThemeDocument.move_container(container_id, dx, dy)` has no size parameter.
  It applies the delta to the container's own resolved rect, so the pin/tie
  arithmetic stays exact even when the Stage shows a grown or inset box. One
  revision per drag end, as before.
- `container_geometry.apply_position(container, x, y, ...)` is the position-only
  writer. `apply_rect` is now `_apply_rect(..., write_size=True)`; the private
  size writes are gated and only the resize/number-box path reaches them.
- `_clamp_position` replaces `_clamp_rect` on every move path: it may change x
  and y, never size.
- `translate_trunk`, `set_group_rect`, `clear_group_position` and the Position
  X/Y field all use position-only writes now.
- Handles and Size number boxes are unchanged: the resize path still emits a
  full rect through `changed` / `preview` and `set_container_rect`.

Commits: `33168f3` tests, `ea3ca06` fix.

## ITEM 3: tests

`tests/test_nominal_geometry.py`, every drag a real QTest press/move/release on
the overlay, painted rect fed exactly as the live preview feeds it.

At HEAD (before the fix): 8 failed, 5 passed.
After: 14 passed (13 plus the timing budget test).

| Test | Covers |
|---|---|
| `test_autosize_off_50_drags_keep_width_and_height` | 50 random-direction drags, first four against all four canvas edges; W/H byte-identical after each |
| `test_autosize_on_grown_50_drags_keep_width_and_height[True/False]` | grown to max, text autosize on and off; 50 drags; never equals max unless set to max |
| `test_a_size_already_at_max_is_untouched_by_a_drag` | nominal already at max |
| `test_dragging_one_group_member_keeps_every_size` | group member drag |
| `test_dragging_the_whole_group_keeps_every_size` | whole group drag |
| `test_keyboard_nudge_keeps_size` | four arrow keys |
| `test_save_and_load_roundtrip_keeps_size` | JSON roundtrip then load |
| `test_external_edit_then_drag_keeps_size` | external `document.set` then drag |
| `test_eight_handles_still_change_size` | all eight handles still resize |
| `test_the_size_number_boxes_still_change_size` | live Size field writes 450 |
| `test_the_grown_frame_still_renders_at_the_grown_size` | overlay shows 600x400 |
| `test_the_move_commit_stays_under_a_generous_budget` | 200 commits, budget 1000 ms |
| `test_only_number_boxes_and_handles_change_size` | document-level guard: scans move, edge move, nudge, Position X field, anchor grid, tie target, clear group position; no W/H change from any of them |

## ITEM 4: visual check

`tools/nominal_geometry_check.py` (harness above, real QtWebEngine preview,
real window on Wayland), three themes (one container, two containers,
verse+reference), two scenarios each. Ten real drags per scenario.

Acceptance is the overlay frame against the box the Stage draws, edges within
1 px. With autosize off the stored nominal is 600x300 and the drawn box is
580x280 (the margin inset); with autosize on the drawn box is 662x672 (grown,
strictly between nominal 600x300 and max 1000x700).

| Scenario | Stored W/H before -> after | Drawn box before -> after | Frame edge delta | Size fields | Text bbox delta vs drag | Idle 60 frames |
|---|---|---|---|---|---|---|
| one, autosize off | 600x300 -> 600x300 | 580x280 -> 580x280 | (-0.32,-0.52,0.42,0.26) / (-0.32,-0.51,0.42,0.26) | 600/300 unchanged | (8,18) vs (8,18) | 0 paint, 0 overlay |
| one, autosize on | 600x300 -> 600x300 | 662x672 -> 662x672 | (-0.42,-0.61,0.73,0.64) / same | 600/300 unchanged | (8,18) vs (8,18) | 0 / 0 |
| two, autosize off | 600x300 -> 600x300 | 580x280 -> 580x280 | (-0.32,-0.52,0.42,0.26) / (-0.32,-0.51,0.42,0.26) | unchanged | (8,18) vs (8,18) | 0 / 0 |
| two, autosize on | 600x300 -> 600x300 | 662x672 -> 662x672 | (-0.42,-0.61,0.73,0.64) / same | unchanged | (8,18) vs (8,18) | 0 / 0 |
| verse+reference, autosize off | 600x300 -> 600x300 | 580x280 -> 580x280 | (-0.32,-0.52,0.42,0.26) / (-0.32,-0.51,0.42,0.26) | unchanged | (8,18) vs (8,18) | 0 / 0 |
| verse+reference, autosize on | 600x300 -> 600x300 | 662x672 -> 662x672 | (-0.42,-0.61,0.73,0.64) / same | unchanged | (8,18) vs (8,18) | 0 / 0 |

Before the fix the same run failed all six scenarios: `stored_unchanged`
false, the Size fields changed to the painted values, the frame after the
drags no longer matched in three of six, and the per-frame strip check found
size flicker in two of six (the box shrank mid-drag).

Frames 0 to 9 and 30 around drag start and drag end, at 60 and 30 Hz: every
measured frame kept the same width and height in all six scenarios (no
flicker). One strip pair per scenario and rate:

```
docs/screenshots/nominal_geometry/one_autosize_off_{start,end}_{60,30}hz_strip.png
docs/screenshots/nominal_geometry/one_autosize_on_{start,end}_{60,30}hz_strip.png
docs/screenshots/nominal_geometry/two_autosize_off_{start,end}_{60,30}hz_strip.png
docs/screenshots/nominal_geometry/two_autosize_on_{start,end}_{60,30}hz_strip.png
docs/screenshots/nominal_geometry/verse_reference_autosize_off_{start,end}_{60,30}hz_strip.png
docs/screenshots/nominal_geometry/verse_reference_autosize_on_{start,end}_{60,30}hz_strip.png
```

Each PNG has a JSON sidecar with its frame labels and `agent_viewed: false`.
Panel screenshots: `docs/screenshots/nominal_geometry/<scenario>_panel.png`.
Full numbers: `docs/screenshots/nominal_geometry/measurements.json`
(6 passed, 0 failed).

The two unchanged tools:

- `tools/s8_handtest.py`: 9 PASS, 1 FAIL. The fail is `Ctrl+Z after growth`
  ("no document undo exists"), identical at the base commit `efa6453`.
  Handle drag, autosize on/off/on, order, Size edit and the 10-frame
  DOM/overlay agreement all pass.
- `tools/autosize_table.py`: `ORDER ASSERTS PASS`. Nominal height 150 grows
  216 / 288 / 300 at lengths 40 / 60 / 100 with max_height 300, for both
  orders; timing printed (font-first first 16.8 ms, p95 5.5; container-first
  first 30.7 ms, p95 13.0).

## KOSHER DECIDES

1. **Resizing a grown container with a handle still starts from the grown
   box.** What: press a handle on an autosized container and the resize is
   computed from the painted (grown) rect, so the new stored W/H can be the
   grown size. Where: `StageSurface._begin_drag` (origin is the painted box)
   and `resize_with_pin`. Why it might be intended: the operator grabs the
   frame they see. Why it might be a bug: the same rule says only handles may
   write W/H, so this is allowed, but it silently bakes the grown size in.
   Kept as is, per the prompt. One-line change: none simple; it needs the
   nominal rect as the resize origin. Proposed prompt: "Resize a grown
   container from its nominal box, not its grown one".
2. **The overlay frame is the margin-inset painted box, not the stored
   nominal.** What: with text margins the Stage draws and drags the inset box
   (580x280 for a 600x300 nominal at margin 10), so "nominal x scale" does not
   hold even though the frame matches what OBS paints. Where:
   `display_view.py` `_boxInsets` / `_insetRect`, `container_workspace._boxes`.
   Why it might be intended: S8 says the overlay shows the rendered box.
   Why it might be a bug: the container's outer frame is the nominal box; the
   margins are inside it. One-line change: none; it needs a separate painted
   rect for the outer box. Proposed prompt: "Draw and drag the container's
   outer box, keep the margin inset only for the text".
3. **A short box cannot be moved by its center.** What: the eight handle hit
   squares (8 px radius) cover a box under about 16 screen px tall, so a
   press at the center starts a resize. Where: `StageSurface.mousePressEvent`
   handle loop. Why it might be intended: handles need a big hit target.
   Why it might be a bug: it looks like "dragging" while the size changes.
   Not confirmed as the operator's bug. One-line change: check the center
   grip before the handles. Proposed prompt: "Center grip wins over handles
   on small boxes".
4. **Group drag delta is measured on the painted group box but committed on
   the nominal one.** What: `_on_group_canvas_changed` derives dx/dy from the
   painted scene in the Stage but re-resolves the nominal scene in the
   document, so a grown member can make a group drag jump. No size is written
   now. Where: `container_workspace._on_group_canvas_changed`. Not confirmed
   by a measurement in this run; left untouched.

## Regressions (one file at a time)

| File | Result |
|---|---|
| `tests/test_nominal_geometry.py` | 14 passed |
| `tests/test_theme_designer_stage.py` | 24 passed, 3 failed (identical at base) |
| `tests/test_theme_designer_prompt_o.py` | 14 passed, 1 failed (identical at base) |
| `tests/test_theme_designer_prompt_p.py` | 7 passed |
| `tests/test_theme_designer_position.py` | 62 passed, 1 failed (identical at base) |
| `tests/test_theme_designer_group_align.py` | 38 passed, 1 failed (identical at base) |
| `tests/test_theme_designer_prompt_q2.py` | 6 passed |
| `tests/test_s7a_growth_overlay.py` | 4 passed |
| `tests/test_s10_group_growth.py` | 10 passed |
| `tests/test_theme_kit_container_selection_ring.py` | 8 passed |
| `tests/test_polish_group_tie_lasso.py` | 7 passed |
| `tests/test_theme_designer_stage4.py` | 26 passed, 4 failed (identical at base) |
| `tests/test_theme_designer_prompt_q7b1.py`, `q7b2`, `q7b1_pin`, `test_phase_a_group_box.py` | 19 passed |
| `tests/test_theme_designer_prompt_q3.py` | 2 passed |
| `tests/test_theme_designer_prompt_q1.py` | 5 passed |
| `tests/test_theme_designer_prompt_q5.py` | 3 passed, 2 failed (identical at base) |

The base failures were re-run in a detached worktree at `efa6453` and are
the same there. Renderers untouched: `git diff efa6453..HEAD -- display/display.js
ui/widgets/display_view.py` is empty. `node --check display/display.js` OK, and
the JS extracted from `ui/widgets/display_view.py` also passes `node --check`.

## Report

| Item | Result |
|---|---|
| 0 Visual harness | PASS (self-test 1 px; platform reported: no xvfb, real window present, used) |
| 1 Writer inventory + reproductions | PASS (17 paths, table above; A and B reproduced with real events) |
| 2 Fix and enforce | PASS (position-only channel and document API, clamp, guard test) |
| 3 Tests | PASS (8 failed at HEAD, 14 passed after) |
| 4 Visual check | PASS numerically (6 of 6 scenarios); strips and panel shots are measured, not viewed |

### Visuals that were only measured, never viewed

Every strip and panel image, all tagged `agent_viewed: false`:

- the 24 drag strips (6 scenarios x start/end x 60/30 Hz) under
  `docs/screenshots/nominal_geometry/`, listed in the ITEM 4 section;
- 6 panel screenshots (`one_autosize_off_panel.png`,
  `one_autosize_on_panel.png`, `two_autosize_off_panel.png`,
  `two_autosize_on_panel.png`, `verse_reference_autosize_off_panel.png`,
  `verse_reference_autosize_on_panel.png`);
- the two autosize-table screenshots written by the unchanged tool
  (`docs/screenshots/s4a1/font_first_400.png`, `container_first_400.png`).

A human still has to look at them; the numbers in `measurements.json` are what
this run can prove on its own.
