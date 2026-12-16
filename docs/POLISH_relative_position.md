# Relative position: X/Y keep the container where it is

Branch: `fix/relative-position` from `fix/nominal-geometry` (`ce7486e`).
No push. No stash. No em dash. `SCHEMA_VERSION` stays 2. The Effects section
was not touched. Both renderer copies were not edited:
`git diff ce7486e..HEAD -- display/display.js ui/widgets/display_view.py` is
empty, so `node --check` still passes on both (the extracted copy included).

The rule: no control that changes what the position numbers mean may move the
container. The P1 invariant still holds: nothing here writes nominal width or
height.

## Checklist

- [x] ITEM 0 Audit of every control that reinterprets position numbers
- [x] ITEM 1 Preserve the canvas position on every such change, one revision
- [x] ITEM 2 Live X/Y reflection during drags
- [x] ITEM 3 Tests written first, confirmed failing at HEAD
- [x] ITEM 4 Visual check (81 rows, strips, panel shots, idle, tools)
- [x] Report and KOSHER DECIDES

## ITEM 0: audit

| Control | What it reinterprets | Before | After | Code path |
|---|---|---|---|---|
| My point | `edge.anchor` while tied | moves | stays | `_on_position_point` -> `_write_position(preserve=True)` |
| My point, canvas target | `edge.anchor` in Edge to canvas | moves | stays | same |
| Tie to | `edge.targetPoint` | moves | stays | `_on_position_target_point` |
| Tie target container | `edge.target` (+ kind) | seeds X only, Y can move | stays | `_on_position_tie` |
| Untie | target -> canvas | moves (old X/Y reused as canvas offsets) | stays | `_on_position_tie` |
| Retie | canvas -> container | stays (seeded from the pin) | stays | `_on_position_tie` |
| Position mode | `position.mode` canvas <-> edge | stays (seeded from the pin) | stays | `_on_position_mode` |
| Canvas point | `edge.canvasPoint` | moves | stays | `_on_position_canvas_point` |
| Legacy edge | `edge.edge` | moves | stays | `_on_position_edge` |
| Position unit | `edge.unit` | no widget; numeric X/Y read as px by every mirror, legacy `d` honours percent | same reading; the writers now store X/Y in px | `_tie_len` / `_tieLen`, `tie_offsets` |
| Align grid | `canvas.aligned` + `canvas.anchor` | moves (placement) | moves (kept) | `_on_position_align` -> KOSHER DECIDES 1 |
| Box point in Canvas mode | `canvas.anchor` | not shown in the UI (the grid is) | unchanged | `_on_position_point` canvas branch |
| X / Y fields | explicit offset edit | moves (that is the edit) | moves | `_on_position_xy` |
| Stage drag | offset or pin | moves (that is the edit) | moves | `move_preview` / `moved` (P1) |

Also found: after a group interaction the panel's single `_position` pointer
can still address the Group section while the Container page is shown (noted
in KOSHER DECIDES 5). No group position control reinterprets a container's
numbers.

Single resolver: `container_geometry._tie_rect` turns tie data into a
position (`left = target point - my point * size + X/Y`). It is mirrored
byte-identically by `_tiePosition` in `display/display.js` and
`ui/widgets/display_view.py`. The recalculation reuses
`geometry.position_from_rect`, the inverse already in the file (used by group
freezing), not a new formula.

Which rect: the **painted** rect the renderer reports when the tab has fed it
(the grown or margin-inset box), otherwise the nominal resolver rect. Painted
is the box the operator sees, so preserving it preserves the render exactly,
including a grown trunk and a branch partly off canvas. Feeding it is new:
`ThemePropertyEditor.set_painted_rects`.

## ITEM 1: preserve on change

`_write_position` gained `preserve`. A control builds the changed payload as
before, then preservation runs:

1. `state = _position_state()` captures the current rect and scene.
2. The control mutates the payload (anchor, targetPoint, target, mode,
   canvasPoint, edge).
3. `geometry.position_from_rect(payload, preserved_rect, canvas,
   target_rect=target)` solves the X/Y that reproduce the rect under the new
   meaning. The target rect is the container's, or the padded group box, from
   the painted scene when known.
4. `_write_position` writes the whole position object once (`set_many`, plus
   the `positionDriver` flip when a group hands over), so it is one revision
   and no intermediate frame.

No canvas clamp is applied on this path: a branch already partly outside
stays there (asserted in the grown test, rect x negative).

Commits: `8f4576b` tests, `d86f59e` preserve + live reflection, `4a019fc` one-revision test, `97b70fd` Align grid kept, `e4a369b` this report.

## ITEM 2: live reflection

- `ThemePropertyEditor.preview_snapshot(theme)` sets `_doc` to the Stage's
  preview snapshot and re-syncs the Position rows with `_loading` on, so the
  X/Y number boxes update in place, `emit=False`, no rebuild.
- `ThemeDesignerTab._on_workspace_preview` calls it on every preview frame,
  next to the existing preview update.
- Dragging the branch changes X/Y live. Dragging the trunk moves the branch
  while its relative X/Y stay the same. Growth changes the resolved rect but
  not the relative offset, so the boxes keep showing the true offset.
- Idle: no preview signal, no panel call. Measured 0 paint, 0 revision, 0
  overlay updates over 60 frames.

## ITEM 3: tests

`tests/test_relative_position.py`, real dropdown clicks, real grid clicks,
real mode-toggle clicks and real Stage drags.

At HEAD (`ce7486e`): 8 failed, 6 passed (the first version, before the final
test refinements). After: 15 passed.

| Test | Covers |
|---|---|
| `test_81_point_combinations_keep_the_rendered_rect` | 9x9 My point / Tie to, rect and stored X/Y |
| `test_81_point_combinations_with_a_grown_trunk_and_offcanvas_branch` | same with a grown trunk and a branch partly off canvas |
| `test_tie_target_change_untie_and_retie_keep_the_rect` | target, untie, retie |
| `test_free_container_edge_anchor_change_keeps_the_rect` | free container, Edge mode, 9 anchors |
| `test_canvas_point_change_keeps_the_rect` | 9 canvas points |
| `test_mode_change_keeps_the_rect` | canvas/edge twice |
| `test_percent_unit_payload_keeps_the_rect` | percent payload through a point change |
| `test_branch_width_and_height_are_byte_identical` | W/H through point/mode changes |
| `test_100_cycles_do_not_drift` | 100 cycles, stored X/Y and points identical |
| `test_save_and_load_roundtrip_keeps_the_rect` | JSON save, reload, resolve |
| `test_each_reinterpretation_is_one_revision` | one revision per control |
| `test_x_y_fields_follow_a_branch_drag` | live X/Y per frame during a branch drag |
| `test_x_y_fields_stay_while_the_trunk_drags` | branch payload constant per preview frame, branch moves |
| `test_x_y_fields_stay_when_the_trunk_grows` | growth leaves X/Y alone |
| `test_idle_60_frames_do_no_work` | 60 idle frames |

## ITEM 4: visual check

`tools/relative_position_check.py` (uses `tools/visual_check.py`), real
Theme Designer and QtWebEngine, verse + reference + translation, branch
`translation` tied to trunk `reference`. The recorded run is a shown offscreen
window: the same run on the real Wayland window passed twice, then the popup
grab crashed the Wayland connection (platform, not the app), so the final JSON
was regenerated offscreen.

1. 81 rows: the branch frame (overlay, from the white handle centres) and the
   branch text bounding box (canvas) are identical before and after every
   pair, within 1 px. All 81 PASS; the table is below.
2. Pixel-derived offset: branch point pixel minus trunk point pixel, divided
   by the Stage scale, against the X/Y read from the live number boxes. The
   comparison is brought back to screen pixels because a handle centre is
   quantised to 0.5 px, which is 2.6 canvas units at this zoom. All 81 within
   1 px (largest 0.4 px).
3. Live frames: 60 and 30 Hz, branch drag and trunk drag, frames 0 to 9 and
   30. Ring lag 1 frame, text lag 1 frame. Strips:
   `live_translation_60hz`, `live_reference_60hz`, `live_translation_30hz`,
   `live_reference_30hz` (all under `docs/screenshots/relative_position/`).
4. Position panel before/after one sample:
   `panel_center_before.png`, `panel_top_left_after.png`.
5. Idle 60 frames: paint delta 0, revision delta 0, overlay delta 0.
   `tools/s8_handtest.py` (unchanged, offscreen as the tool intends): 9 PASS,
   1 FAIL `Ctrl+Z after growth` (no document undo exists), identical at
   `ce7486e`. On the real Wayland window the tool cannot grab its dropdown
   popup (platform), so it was run offscreen. `tools/autosize_table.py`
   (unchanged): `ORDER ASSERTS PASS`.

Measurements JSON: `docs/screenshots/relative_position/measurements.json`.

### The 81 rows

| My point | Tie to | Frame before -> after | Text before -> after | Derived X/Y (canvas) | Widget X/Y (canvas) | Delta (screen px) | Result |
|---|---|---|---|---|---|---|---|
| top_left | top_left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (310.36, -13.15) | (310.00, -15.00) | (0.07, 0.35) | PASS |
| top_left | top | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (101.26, -13.15) | (100.00, -15.00) | (0.24, 0.35) | PASS |
| top_left | top_right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (-107.84, -13.15) | (-110.00, -15.00) | (0.41, 0.35) | PASS |
| top_left | left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (310.36, -73.64) | (310.00, -75.00) | (0.07, 0.26) | PASS |
| top_left | center | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (101.26, -73.64) | (100.00, -75.00) | (0.24, 0.26) | PASS |
| top_left | right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (-107.84, -73.64) | (-110.00, -75.00) | (0.41, 0.26) | PASS |
| top_left | bottom_left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (310.36, -134.14) | (310.00, -135.00) | (0.07, 0.16) | PASS |
| top_left | bottom | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (101.26, -134.14) | (100.00, -135.00) | (0.24, 0.16) | PASS |
| top_left | bottom_right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (-107.84, -134.14) | (-110.00, -135.00) | (0.41, 0.16) | PASS |
| top | top_left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (469.48, -13.15) | (470.00, -15.00) | (-0.10, 0.35) | PASS |
| top | top | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (260.38, -13.15) | (260.00, -15.00) | (0.07, 0.35) | PASS |
| top | top_right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (51.29, -13.15) | (50.00, -15.00) | (0.24, 0.35) | PASS |
| top | left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (469.48, -73.64) | (470.00, -75.00) | (-0.10, 0.26) | PASS |
| top | center | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (260.38, -73.64) | (260.00, -75.00) | (0.07, 0.26) | PASS |
| top | right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (51.29, -73.64) | (50.00, -75.00) | (0.24, 0.26) | PASS |
| top | bottom_left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (469.48, -134.14) | (470.00, -135.00) | (-0.10, 0.16) | PASS |
| top | bottom | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (260.38, -134.14) | (260.00, -135.00) | (0.07, 0.16) | PASS |
| top | bottom_right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (51.29, -134.14) | (50.00, -135.00) | (0.24, 0.16) | PASS |
| top_right | top_left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (628.60, -13.15) | (630.00, -15.00) | (-0.27, 0.35) | PASS |
| top_right | top | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (419.51, -13.15) | (420.00, -15.00) | (-0.09, 0.35) | PASS |
| top_right | top_right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (210.41, -13.15) | (210.00, -15.00) | (0.08, 0.35) | PASS |
| top_right | left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (628.60, -73.64) | (630.00, -75.00) | (-0.27, 0.26) | PASS |
| top_right | center | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (419.51, -73.64) | (420.00, -75.00) | (-0.09, 0.26) | PASS |
| top_right | right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (210.41, -73.64) | (210.00, -75.00) | (0.08, 0.26) | PASS |
| top_right | bottom_left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (628.60, -134.14) | (630.00, -135.00) | (-0.27, 0.16) | PASS |
| top_right | bottom | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (419.51, -134.14) | (420.00, -135.00) | (-0.09, 0.16) | PASS |
| top_right | bottom_right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (210.41, -134.14) | (210.00, -135.00) | (0.08, 0.16) | PASS |
| left | top_left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (310.36, 31.56) | (310.00, 30.00) | (0.07, 0.30) | PASS |
| left | top | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (101.26, 31.56) | (100.00, 30.00) | (0.24, 0.30) | PASS |
| left | top_right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (-107.84, 31.56) | (-110.00, 30.00) | (0.41, 0.30) | PASS |
| left | left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (310.36, -28.93) | (310.00, -30.00) | (0.07, 0.20) | PASS |
| left | center | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (101.26, -28.93) | (100.00, -30.00) | (0.24, 0.20) | PASS |
| left | right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (-107.84, -28.93) | (-110.00, -30.00) | (0.41, 0.20) | PASS |
| left | bottom_left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (310.36, -89.42) | (310.00, -90.00) | (0.07, 0.11) | PASS |
| left | bottom | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (101.26, -89.42) | (100.00, -90.00) | (0.24, 0.11) | PASS |
| left | bottom_right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (-107.84, -89.42) | (-110.00, -90.00) | (0.41, 0.11) | PASS |
| center | top_left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (469.48, 31.56) | (470.00, 30.00) | (-0.10, 0.30) | PASS |
| center | top | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (260.38, 31.56) | (260.00, 30.00) | (0.07, 0.30) | PASS |
| center | top_right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (51.29, 31.56) | (50.00, 30.00) | (0.24, 0.30) | PASS |
| center | left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (469.48, -28.93) | (470.00, -30.00) | (-0.10, 0.20) | PASS |
| center | center | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (260.38, -28.93) | (260.00, -30.00) | (0.07, 0.20) | PASS |
| center | right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (51.29, -28.93) | (50.00, -30.00) | (0.24, 0.20) | PASS |
| center | bottom_left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (469.48, -89.42) | (470.00, -90.00) | (-0.10, 0.11) | PASS |
| center | bottom | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (260.38, -89.42) | (260.00, -90.00) | (0.07, 0.11) | PASS |
| center | bottom_right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (51.29, -89.42) | (50.00, -90.00) | (0.24, 0.11) | PASS |
| right | top_left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (628.60, 31.56) | (630.00, 30.00) | (-0.27, 0.30) | PASS |
| right | top | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (419.51, 31.56) | (420.00, 30.00) | (-0.09, 0.30) | PASS |
| right | top_right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (210.41, 31.56) | (210.00, 30.00) | (0.08, 0.30) | PASS |
| right | left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (628.60, -28.93) | (630.00, -30.00) | (-0.27, 0.20) | PASS |
| right | center | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (419.51, -28.93) | (420.00, -30.00) | (-0.09, 0.20) | PASS |
| right | right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (210.41, -28.93) | (210.00, -30.00) | (0.08, 0.20) | PASS |
| right | bottom_left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (628.60, -89.42) | (630.00, -90.00) | (-0.27, 0.11) | PASS |
| right | bottom | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (419.51, -89.42) | (420.00, -90.00) | (-0.09, 0.11) | PASS |
| right | bottom_right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (210.41, -89.42) | (210.00, -90.00) | (0.08, 0.11) | PASS |
| bottom_left | top_left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (310.36, 76.27) | (310.00, 75.00) | (0.07, 0.24) | PASS |
| bottom_left | top | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (101.26, 76.27) | (100.00, 75.00) | (0.24, 0.24) | PASS |
| bottom_left | top_right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (-107.84, 76.27) | (-110.00, 75.00) | (0.41, 0.24) | PASS |
| bottom_left | left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (310.36, 15.78) | (310.00, 15.00) | (0.07, 0.15) | PASS |
| bottom_left | center | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (101.26, 15.78) | (100.00, 15.00) | (0.24, 0.15) | PASS |
| bottom_left | right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (-107.84, 15.78) | (-110.00, 15.00) | (0.41, 0.15) | PASS |
| bottom_left | bottom_left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (310.36, -44.71) | (310.00, -45.00) | (0.07, 0.05) | PASS |
| bottom_left | bottom | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (101.26, -44.71) | (100.00, -45.00) | (0.24, 0.05) | PASS |
| bottom_left | bottom_right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (-107.84, -44.71) | (-110.00, -45.00) | (0.41, 0.05) | PASS |
| bottom | top_left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (469.48, 76.27) | (470.00, 75.00) | (-0.10, 0.24) | PASS |
| bottom | top | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (260.38, 76.27) | (260.00, 75.00) | (0.07, 0.24) | PASS |
| bottom | top_right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (51.29, 76.27) | (50.00, 75.00) | (0.24, 0.24) | PASS |
| bottom | left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (469.48, 15.78) | (470.00, 15.00) | (-0.10, 0.15) | PASS |
| bottom | center | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (260.38, 15.78) | (260.00, 15.00) | (0.07, 0.15) | PASS |
| bottom | right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (51.29, 15.78) | (50.00, 15.00) | (0.24, 0.15) | PASS |
| bottom | bottom_left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (469.48, -44.71) | (470.00, -45.00) | (-0.10, 0.05) | PASS |
| bottom | bottom | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (260.38, -44.71) | (260.00, -45.00) | (0.07, 0.05) | PASS |
| bottom | bottom_right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (51.29, -44.71) | (50.00, -45.00) | (0.24, 0.05) | PASS |
| bottom_right | top_left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (628.60, 76.27) | (630.00, 75.00) | (-0.27, 0.24) | PASS |
| bottom_right | top | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (419.51, 76.27) | (420.00, 75.00) | (-0.09, 0.24) | PASS |
| bottom_right | top_right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (210.41, 76.27) | (210.00, 75.00) | (0.08, 0.24) | PASS |
| bottom_right | left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (628.60, 15.78) | (630.00, 15.00) | (-0.27, 0.15) | PASS |
| bottom_right | center | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (419.51, 15.78) | (420.00, 15.00) | (-0.09, 0.15) | PASS |
| bottom_right | right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (210.41, 15.78) | (210.00, 15.00) | (0.08, 0.15) | PASS |
| bottom_right | bottom_left | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (628.60, -44.71) | (630.00, -45.00) | (-0.27, 0.05) | PASS |
| bottom_right | bottom | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (419.51, -44.71) | (420.00, -45.00) | (-0.09, 0.05) | PASS |
| bottom_right | bottom_right | (100.5,88.0,60.5,17.0) -> (100.5,88.0,60.5,17.0) | (126,95,11,7) -> (126,95,11,7) | (210.41, -44.71) | (210.00, -45.00) | (0.08, 0.05) | PASS |

## KOSHER DECIDES

1. **Align grid still places the box.** What: clicking a 3x3 cell sets the
   canvas point and the matching box point and zeroes the offsets, so the box
   moves there. Where: `_on_position_align` -> `_write_position` (no
   preserve). Why it might be intended: the control is a placement grid;
   preserving would make it a visual no-op, and existing tests pin the snap.
   Why it might be a bug: it changes what X/Y mean. One-line change: add
   `preserve=True` (then `tests/test_theme_designer_position.py` expects
   `(0, 0)` and needs updating). Proposed prompt: "Make the Align grid keep
   the container in place". Left unchanged.
2. **Unit percent on numeric X/Y is ignored by every resolver.** What:
   `_tie_len` reads a number as px whatever `unit` says; only legacy `d`
   honours percent. Preservation now writes X/Y in px instead of percent
   numbers the resolver would misread. Where: `tie_offsets`, `_apply_rect`,
   `position_from_rect`; both JS mirrors agree. Why it might be intended:
   the docs say percent is of the tied axis. Why it might be a bug: no
   renderer honours that for X/Y. One-line change: multiply by extent when
   percent in all three `_tie_len` copies. Left unchanged (renderer edit).
3. **The box point in Canvas mode is not reachable.** The grid names it. No
   behavior change.
4. **Growth moves the resolved box but not X/Y.** The boxes show the stored
   relative offset, which is invariant under growth; absolute coordinates
   would be a different control.
5. **The panel's `_position` pointer follows the last built section.** After a
   group drag the Group Position section can own it while the Container page
   is shown; observed while testing the trunk drag, pre-existing, not
   changed.

## Regressions (one file at a time)

| File | Result |
|---|---|
| `tests/test_relative_position.py` | 15 passed |
| `tests/test_theme_designer_position.py` | 62 passed, 1 failed (identical at base) |
| `tests/test_theme_designer_prompt_o.py` | 14 passed, 1 failed (identical at base) |
| `tests/test_theme_designer_prompt_p.py` | 7 passed |
| `tests/test_theme_designer_prompt_q2.py` | 6 passed |
| `tests/test_theme_designer_prompt_q4.py` | 1 passed |
| `tests/test_theme_designer_prompt_q5.py` | 3 passed, 2 failed (identical at base) |
| `tests/test_theme_designer_group_align.py` | 38 passed, 1 failed (identical at base) |
| `tests/test_theme_designer_stage.py` | 24 passed, 3 failed (identical at base) |
| `tests/test_nominal_geometry.py` | 14 passed |
| `tests/test_polish_group_tie_lasso.py` | 7 passed |
| `tests/test_s7a_growth_overlay.py` | 4 passed |
| `tests/test_s10_group_growth.py` | 10 passed |
| `tests/test_phase_b_renderer_parity.py` | 4 passed |
| `tests/test_theme_designer_prompt_q1.py` | 5 passed |
| `tests/test_theme_designer_prompt_q3.py` | 2 passed |
| `tests/test_theme_designer_stage4.py` | 26 passed, 4 failed (identical at base) |

The base failures are the same ones recorded in the P1 report at `ce7486e`.

## Report

| Item | Result |
|---|---|
| 0 Audit | PASS (audit table above; one resolver named; painted rect reported) |
| 1 Preserve on change | PASS (7 controls preserve, one revision each; grid kept with reason) |
| 2 Live reflection | PASS (X/Y per frame, ring lag 1, text lag 0-1, idle zero) |
| 3 Tests | PASS (8 failed at HEAD, 15 passed after) |
| 4 Visual check | PASS numerically (81 of 81, lags within 1 frame); strips measured, not viewed |

### Visuals that were only measured, never viewed

All tagged `agent_viewed: false`:

- the 4 live strips (`live_translation_60hz_strip.png`,
  `live_reference_60hz_strip.png`, `live_translation_30hz_strip.png`,
  `live_reference_30hz_strip.png`);
- the 2 Position panel screenshots (`panel_center_before.png`,
  `panel_top_left_after.png`);
- the 2 autosize-table screenshots written by the unchanged tool
  (`docs/screenshots/s4a1/font_first_400.png`, `container_first_400.png`).

The 81-row check is numeric only (frames and text boxes), so it has no image
to view; its numbers are in `measurements.json`.
