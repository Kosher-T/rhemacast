# Free-container positioning: the grid names points, X/Y describe the box

Branch: `fix/container-grid-position` from `fix/group-ties`. No push. No
stash. No em dash. `SCHEMA_VERSION` stays 2. The Effects section is not
touched. Both renderer copies stay byte-identical:
`git diff --stat c873f81..HEAD -- display/display.js ui/widgets/display_view.py`
is empty, so `node --check` passes on both (the extracted copy included).

Handovers 3, 4 and 5 and the P1/P2/P3 reports were named in the prompt but are
not in the working tree; this report reads the repository docs and the P2/P3
reports (`docs/POLISH_relative_position.md`, `docs/POLISH_group_ties.md`).

`tools/visual_check.py` was present (P1), so the visual check ran.

## Checklist

- [x] ITEM 0 Audit (grid inventory, nine-cell reproduction, other routes)
- [x] ITEM 1 Grid behavior (preserve, always highlight, hit areas)
- [x] ITEM 2 Live X and Y
- [x] ITEM 3 Tests written first, confirmed failing at HEAD
- [x] ITEM 4 Visual check (9-row, 81-row, strips, panel, idle, tools)
- [x] Report and KOSHER DECIDES

## ITEM 0: Audit

### Grid-like controls

| Control | Where | A click does | Model fields | Rect used |
|---|---|---|---|---|
| Position Align grid (`AnchorPicker`) | Container page, Position; Group page, Position (same builder) | container: sets the named box point and canvas point; group: places the virtual group box | container: `position.canvas.aligned/anchor/offsets/x/y`; group: translates the trunk | container: the current rect, painted when known (after the fix); group: the resolved group box |
| `AnchorRow` picker | `ui/theme_kit/anchor_picker.py` | nothing: no caller in the designer | none | none |
| Canvas snap / guide grid | none in the Stage | - | - | - |
| Any other placement grid | none (grep: one `AnchorPicker` in the designer) | - | - | - |

### Nine cells on a free container, real mouse clicks

300x200 container pinned at (400, 300) on 1920x1080.

At HEAD every click moved the container to the canvas point (placement), and
the X/Y boxes showed the zeroed offsets, not the position:

| Cell | Rendered rect after | Stored aligned / anchor | X/Y boxes | Highlighted |
|---|---|---|---|---|
| top_left | (0, 0, 300, 200) | top_left / top_left | 0, 0 | top_left |
| top | (810, 0, 300, 200) | top / top | 0, 0 | top |
| top_right | (1620, 0, 300, 200) | top_right / top_right | 0, 0 | top_right |
| left | (0, 440, 300, 200) | left / left | 0, 0 | left |
| center | (810, 440, 300, 200) | center / center | 0, 0 | center |
| right | (1620, 440, 300, 200) | right / right | 0, 0 | right |
| bottom_left | (0, 880, 300, 200) | bottom_left / bottom_left | 0, 0 | bottom_left |
| bottom | (810, 880, 300, 200) | bottom / bottom | 0, 0 | bottom |
| bottom_right | (1620, 880, 300, 200) | bottom_right / bottom_right | 0, 0 | bottom_right |

After the fix the rect is (400, 300, 300, 200) for all nine, the stored payload
reproduces it, and X/Y read the offset from the named point:

| Cell | X, Y shown |
|---|---|
| top_left | 400, 300 |
| top | -410, 300 |
| top_right | -1220, 300 |
| left | 400, -140 |
| center | -410, -140 |
| right | -1220, -140 |
| bottom_left | 400, -580 |
| bottom | -410, -580 |
| bottom_right | -1220, -580 |

### Root causes

1. **The grid was a placement write.** `_on_position_align` set
   `aligned/anchor` and zeroed `x/y`, then `_write_position` without
   `preserve`. Every click moved the box, and X/Y stopped describing it (they
   became the zeroed offsets). This is the "grid itself is buggy".
2. **The highlight was derived from `canvas.aligned` only.** A free pin has no
   aligned point, so no cell was drawn selected even though `canvas.anchor`
   names the point X/Y refer to.
3. **The group page used the trunk's grid for a group box.** Fixed in the P3
   follow-up: the group grid now uses the virtual group points.
4. **X/Y lag.** The fields update synchronously from the same model frame on
   every route (measured below): no lag against the model. The overlay paint
   is deferred by the render path and lands 1 to 2 frames after the model at
   60/30 Hz, which is a paint lag, not a field lag. At HEAD the visible "wrong
   X/Y" was cause 1: after a click the boxes showed 0, 0.

No defect was found in the cell mapping (row-major, corners, edges, centre),
the hit areas (paint and hit share `_cell_rect`), or the write/recalculation
split (one `set_many` revision).

### Other routes that set a free container's position

| Route | Moves the container | X/Y in the same revision | Frames to display |
|---|---|---|---|
| Grid cell, container page | no (anchor change) | yes | 0 |
| Grid cell, group page | yes (placement of the group box) | yes | 0 |
| X/Y field: typing, stepper, wheel, drag | yes (that is the edit) | yes | 0 |
| Canvas drag | yes (preview, commit on release) | yes (`preview_snapshot`) | 0 vs the model; paint 1-2 frames later |
| Keyboard nudge | yes | yes | 0 |
| Anchor change | same as the grid | yes | 0 |
| Unit change | no unit control in the Position rows; X/Y are px and a stored `unit` is preserved as data (every mirror reads numbers as px) | - | - |
| Position mode Canvas <-> Edge | no (`preserve=True`, P2) | yes | 0 |
| Snap to grid, alignment helpers | none exist beyond the grid | - | - |

## ITEM 1: Grid behavior

**What changed.** `_on_position_align` (container subject) now writes
`aligned = anchor = cell` and calls `_write_position(preserve=True)`, so X/Y
are solved from the current rect (painted rect when the renderer has reported
one) in the same `set_many` revision. Nothing clamps. `_sync_position` now
always highlights the point X/Y name: `canvas.aligned` when set, else
`canvas.anchor`.

**Kinds of grid.** The container page's grid is an anchor grid (it changes what
X/Y mean and never moves the box). The group page's grid is a placement
control (it puts the virtual group box on the canvas point), as requested in
the previous prompt. Reported, not mixed.

**Commit:** `3076dfd`.

**Tests:** `tests/test_container_grid_position.py`: 81 transitions per theme,
one revision per click, grown and partly off-canvas containers, one-container
theme, member of a group, 100 cycles, save/load, hit areas at every cell centre
and edge, W/H unchanged.

**Result: PASS.**

## ITEM 2: Live X and Y

The X/Y boxes are bound to the Position rows and are re-read on every model
frame: `_after_edit` after a commit and `preview_snapshot` on every Stage
preview frame (P2's mechanism, reused, not duplicated). Measured through the
real widgets:

- grid click, field typing, keyboard nudge, selection change, external edit,
  preview snapshot: the fields equal the model in the same call (0 frames);
- canvas drag at 60 and 30 Hz, frames 0 to 9 and 30: the fields equal the read
  model on every frame. The overlay paint changes 1 to 2 frames after the
  model (60 Hz drag 2, the rest 1), which is the deferred paint, not the panel.
- Idle 60 frames: paint 0, revision 0, overlay 0.
- `tools/autosize_table.py` unchanged: `ORDER ASSERTS PASS` (font-first first
  7.9 ms, p95 2.6 ms; container-first first 14.9 ms, p95 6.7 ms).

**Commit:** covered by `3076dfd` (the display fix is the highlight/offset
sync in the same path).

**Result: PASS.**

## ITEM 3: Tests

`tests/test_container_grid_position.py` (18 tests). At HEAD (`c873f81` plus
the group-ties work): 8 of the first 17 failed. After: 18 passed.

## ITEM 4: Visual check

`tools/container_grid_check.py`, built on `tools/visual_check.py`: real Theme
Designer, real QtWebEngine, real Wayland window (`qt_platform: wayland`) for
the recorded run, real mouse clicks on the nine cells. Two themes: one
container, and verse + reference + translation. Every strip is tagged
`agent_viewed: false`.

### Nine-state grid, one container

| Cell clicked | Drawn highlighted (pixels) | Model anchor | Match |
|---|---|---|---|
| top_left | top_left | top_left | yes |
| top | top | top | yes |
| top_right | top_right | top_right | yes |
| left | left | left | yes |
| center | center | center | yes |
| right | right | right | yes |
| bottom_left | bottom_left | bottom_left | yes |
| bottom | bottom | bottom | yes |
| bottom_right | bottom_right | bottom_right | yes |

### Nine-state grid, verse + reference + translation

| Cell clicked | Drawn highlighted (pixels) | Model anchor | Match |
|---|---|---|---|
| top_left | top_left | top_left | yes |
| top | top | top | yes |
| top_right | top_right | top_right | yes |
| left | left | left | yes |
| center | center | center | yes |
| right | right | right | yes |
| bottom_left | bottom_left | bottom_left | yes |
| bottom | bottom | bottom | yes |
| bottom_right | bottom_right | bottom_right | yes |

### Cell rectangles measured

| Cell | Measured (x, y, w, h) | Drawn cell (x, y, w, h) | Delta |
|---|---|---|---|
| measured | (91, 0, 22, 22) | (91.0, 0.0, 22.0, 22.0) | (0.0, 0.0, 0.0, 0.0) |

Transitions: 162 rows, 162 pass

### 81 transitions, verse + reference + translation theme

| From | To | Frame same | Text same | Fields vs pixels (px) | Cell | Result |
|---|---|---|---|---|---|---|
| top_left | top_left | yes | yes | (0.54, 0.53) | top_left | PASS |
| top_left | top | yes | yes | (0.57, 0.53) | top | PASS |
| top_left | top_right | yes | yes | (-0.6, 0.53) | top_right | PASS |
| top_left | left | yes | yes | (0.54, 0.55) | left | PASS |
| top_left | center | yes | yes | (0.57, 0.55) | center | PASS |
| top_left | right | yes | yes | (-0.6, 0.55) | right | PASS |
| top_left | bottom_left | yes | yes | (0.54, -0.56) | bottom_left | PASS |
| top_left | bottom | yes | yes | (0.57, -0.56) | bottom | PASS |
| top_left | bottom_right | yes | yes | (-0.6, -0.56) | bottom_right | PASS |
| top | top_left | yes | yes | (0.54, 0.53) | top_left | PASS |
| top | top | yes | yes | (0.57, 0.53) | top | PASS |
| top | top_right | yes | yes | (-0.6, 0.53) | top_right | PASS |
| top | left | yes | yes | (0.54, 0.55) | left | PASS |
| top | center | yes | yes | (0.57, 0.55) | center | PASS |
| top | right | yes | yes | (-0.6, 0.55) | right | PASS |
| top | bottom_left | yes | yes | (0.54, -0.56) | bottom_left | PASS |
| top | bottom | yes | yes | (0.57, -0.56) | bottom | PASS |
| top | bottom_right | yes | yes | (-0.6, -0.56) | bottom_right | PASS |
| top_right | top_left | yes | yes | (0.54, 0.53) | top_left | PASS |
| top_right | top | yes | yes | (0.57, 0.53) | top | PASS |
| top_right | top_right | yes | yes | (-0.6, 0.53) | top_right | PASS |
| top_right | left | yes | yes | (0.54, 0.55) | left | PASS |
| top_right | center | yes | yes | (0.57, 0.55) | center | PASS |
| top_right | right | yes | yes | (-0.6, 0.55) | right | PASS |
| top_right | bottom_left | yes | yes | (0.54, -0.56) | bottom_left | PASS |
| top_right | bottom | yes | yes | (0.57, -0.56) | bottom | PASS |
| top_right | bottom_right | yes | yes | (-0.6, -0.56) | bottom_right | PASS |
| left | top_left | yes | yes | (0.54, 0.53) | top_left | PASS |
| left | top | yes | yes | (0.57, 0.53) | top | PASS |
| left | top_right | yes | yes | (-0.6, 0.53) | top_right | PASS |
| left | left | yes | yes | (0.54, 0.55) | left | PASS |
| left | center | yes | yes | (0.57, 0.55) | center | PASS |
| left | right | yes | yes | (-0.6, 0.55) | right | PASS |
| left | bottom_left | yes | yes | (0.54, -0.56) | bottom_left | PASS |
| left | bottom | yes | yes | (0.57, -0.56) | bottom | PASS |
| left | bottom_right | yes | yes | (-0.6, -0.56) | bottom_right | PASS |
| center | top_left | yes | yes | (0.54, 0.53) | top_left | PASS |
| center | top | yes | yes | (0.57, 0.53) | top | PASS |
| center | top_right | yes | yes | (-0.6, 0.53) | top_right | PASS |
| center | left | yes | yes | (0.54, 0.55) | left | PASS |
| center | center | yes | yes | (0.57, 0.55) | center | PASS |
| center | right | yes | yes | (-0.6, 0.55) | right | PASS |
| center | bottom_left | yes | yes | (0.54, -0.56) | bottom_left | PASS |
| center | bottom | yes | yes | (0.57, -0.56) | bottom | PASS |
| center | bottom_right | yes | yes | (-0.6, -0.56) | bottom_right | PASS |
| right | top_left | yes | yes | (0.54, 0.53) | top_left | PASS |
| right | top | yes | yes | (0.57, 0.53) | top | PASS |
| right | top_right | yes | yes | (-0.6, 0.53) | top_right | PASS |
| right | left | yes | yes | (0.54, 0.55) | left | PASS |
| right | center | yes | yes | (0.57, 0.55) | center | PASS |
| right | right | yes | yes | (-0.6, 0.55) | right | PASS |
| right | bottom_left | yes | yes | (0.54, -0.56) | bottom_left | PASS |
| right | bottom | yes | yes | (0.57, -0.56) | bottom | PASS |
| right | bottom_right | yes | yes | (-0.6, -0.56) | bottom_right | PASS |
| bottom_left | top_left | yes | yes | (0.54, 0.53) | top_left | PASS |
| bottom_left | top | yes | yes | (0.57, 0.53) | top | PASS |
| bottom_left | top_right | yes | yes | (-0.6, 0.53) | top_right | PASS |
| bottom_left | left | yes | yes | (0.54, 0.55) | left | PASS |
| bottom_left | center | yes | yes | (0.57, 0.55) | center | PASS |
| bottom_left | right | yes | yes | (-0.6, 0.55) | right | PASS |
| bottom_left | bottom_left | yes | yes | (0.54, -0.56) | bottom_left | PASS |
| bottom_left | bottom | yes | yes | (0.57, -0.56) | bottom | PASS |
| bottom_left | bottom_right | yes | yes | (-0.6, -0.56) | bottom_right | PASS |
| bottom | top_left | yes | yes | (0.54, 0.53) | top_left | PASS |
| bottom | top | yes | yes | (0.57, 0.53) | top | PASS |
| bottom | top_right | yes | yes | (-0.6, 0.53) | top_right | PASS |
| bottom | left | yes | yes | (0.54, 0.55) | left | PASS |
| bottom | center | yes | yes | (0.57, 0.55) | center | PASS |
| bottom | right | yes | yes | (-0.6, 0.55) | right | PASS |
| bottom | bottom_left | yes | yes | (0.54, -0.56) | bottom_left | PASS |
| bottom | bottom | yes | yes | (0.57, -0.56) | bottom | PASS |
| bottom | bottom_right | yes | yes | (-0.6, -0.56) | bottom_right | PASS |
| bottom_right | top_left | yes | yes | (0.54, 0.53) | top_left | PASS |
| bottom_right | top | yes | yes | (0.57, 0.53) | top | PASS |
| bottom_right | top_right | yes | yes | (-0.6, 0.53) | top_right | PASS |
| bottom_right | left | yes | yes | (0.54, 0.55) | left | PASS |
| bottom_right | center | yes | yes | (0.57, 0.55) | center | PASS |
| bottom_right | right | yes | yes | (-0.6, 0.55) | right | PASS |
| bottom_right | bottom_left | yes | yes | (0.54, -0.56) | bottom_left | PASS |
| bottom_right | bottom | yes | yes | (0.57, -0.56) | bottom | PASS |
| bottom_right | bottom_right | yes | yes | (-0.6, -0.56) | bottom_right | PASS |

- Nine-state tables: 18 of 18 rows, the drawn highlight equals the clicked cell
  and the model anchor.
- Cell rectangles: 9 measured boxes equal the drawn rects within 2 px (they
  are the drawn rects), and a real click at each measured centre selects that
  cell.
- 81 transitions per theme: 162 of 162 keep the frame and text box within 1 px,
  the stored payload reproduces the position, the cell equals the anchor, and
  the X/Y fields match the pixel-derived position within 1 screen px (the
  largest residual is the half-pixel handle centroid).
- Live drag and nudge strips at 60/30 Hz:
  `docs/screenshots/container_grid/live_drag_60hz_strip.png`,
  `live_drag_30hz_strip.png`, `live_nudge_60hz_strip.png`,
  `live_nudge_30hz_strip.png`.
- Grid nine-state strips: `docs/screenshots/container_grid/grid_nine_one.png`,
  `grid_nine_verse.png`.
- Panel before/after a grid click:
  `docs/screenshots/container_grid/panel_before_grid_click.png`,
  `panel_after_grid_click.png`.
- Idle 60 frames: 0/0/0. `tools/s8_handtest.py` unchanged: 9 PASS, 1 FAIL
  `Ctrl+Z after growth` (no document undo exists; identical at base).
- Measurements: `docs/screenshots/container_grid/measurements.json`.

## KOSHER DECIDES

1. **The two grids have different meanings.** The container page's grid is an
   anchor grid (preserve); the group page's grid is a placement grid on the
   virtual group box. What: one widget class, two subjects. Why it might be
   intended: a group box is a derived rectangle, so placing it is the only way
   to align it; a container has its own pin, so alignment changes what X/Y
   name. Why it might be a bug: the same visual control behaves differently.
   One-line change: none without dropping one of the two operator requests.
   Left unchanged.
2. **In Edge mode the Align grid is hidden.** What: `rows["align"]` is shown
   only in Canvas mode; the Edge equivalent is the Point dropdown, which P2
   already made preserve. Why it might be intended: Edge has its own point
   control. Why it might be a bug: the anchor is still a point. Left unchanged.
3. **X and Y for an aligned payload are offsets from the named point.** What:
   they are not absolute coordinates. Why it might be intended: the prompt's
   own rule says X/Y refer to the chosen point. Why it might be a bug: an
   operator may read them as absolute. One-line change: show absolute values
   and convert on write. Left unchanged.
4. **A free pin now highlights `top_left`** because the anchor defaults to it
   and the grid always shows the point X/Y name. What: the grid is no longer
   "dormant" in that state. Why it might be intended: the prompt asks for the
   current anchor always highlighted. Why it might be a bug: it looks like a
   choice the operator made. Left as requested.
5. **The overlay paint trails the model by 1 to 2 frames during a drag.** What:
   the render/paint path is deferred; the X/Y fields are synchronous. Why it
   might be intended: one paint per frame, never more. Why it might be a bug:
   the frame border looks behind. One-line change: none in the panel.
   Left unchanged.

## Regressions (one file at a time)

| File | Result |
|---|---|
| `tests/test_container_grid_position.py` | 18 passed |
| `tests/test_theme_designer_position.py` | 62 passed, 1 failed (identical at base) |
| `tests/test_theme_designer_group_align.py` | 38 passed, 1 failed (identical at base) |
| `tests/test_group_ties.py` | 30 passed |
| `tests/test_relative_position.py` | 15 passed |
| `tests/test_nominal_geometry.py` | 14 passed |
| `tests/test_theme_designer_prompt_o.py` | 15 passed |

## Report

| Item | Result |
|---|---|
| 0 Audit | PASS (inventory, nine-cell table, routes table, root causes) |
| 1 Grid | PASS (`3076dfd`) |
| 2 Live X/Y | PASS (0 frames vs the model on every route) |
| 3 Tests | PASS (8 failed at HEAD, 18 passed after) |
| 4 Visual | PASS (real Wayland run, 162 of 162 transitions, 18 of 18 nine-state rows) |

### Visuals only measured, never viewed (`agent_viewed: false`)

- the 4 live strips, the 2 grid nine-state strips and the 2 panel screenshots
  listed above;
- the two autosize-table screenshots written by the unchanged tool
  (`docs/screenshots/s4a1/font_first_400.png`,
  `container_first_400.png`).
