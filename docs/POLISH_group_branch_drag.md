# POLISH: tied-group canvas dragging (group is the branch)

Branch `polish/group-branch-drag`, from `s13/undo` (`07aee01`). Never pushed.
`themes/template.json` is operator-owned and untouched.

## Problem

With a container-group tie where the group is the branch and a container is
the trunk, the first drag frame teleports the group down and to the left, and
the drag continues from there. Container as branch is correct.

## Behavior inventory

| # | Observable behavior | Evidence | Class |
|---|---|---|---|
| 1 | Pressing and dragging a selected group moves the whole group by the pointer delta in design px, from the first frame | `ui/widgets/theme_designer/stage_view.py:900` `_begin_group_drag`, `:1046` `_update_drag`; `ui/widgets/theme_designer/container_geometry.py:1475` `translate_trunk` "translate ONLY the trunk's own box" | BUG when the group is a branch |
| 2 | The group frame drawn on the Stage is the union of the members' painted rects (the renderer wins over stored geometry) | `ui/widgets/theme_designer/container_workspace.py:285` `_group_scene` (S10 B4), `:300` painted override, `group_rect_from_scene(use_scene=True)` | FEATURE (documented in the docstring) |
| 3 | A container drag (a container selected, not a group) uses the container's own box | `stage_view.py:930` `_begin_drag` takes `box.x/y/w/h` from `_boxes()` | FEATURE (operator: perfect) |
| 4 | The group drag's start rect is the painted group rect | `stage_view.py:473` `_group_design_rect` reads `_groups[trunk]["rect"]`, which `_sync_canvas` fills from `_group_scene()` | FEATURE (same as 2) |

## Root cause

`_apply_translate` (`container_workspace.py:508`) and the group commit
(`_on_group_canvas_changed`, `:535`) compute the reference origin from the
**nominal** group box:

    group = geometry.group_rect_from_scene(scene, layout, trunk_id)

with no `use_scene`, so `gx/gy` is the stored layout box. The drag rect comes
from the painted group box. When a painted member differs from its nominal
rect, the first frame applies `dx = pointer_delta + (painted - nominal)`, a
constant jump. Measured with a painted `a` at `(890, 610, 280, 180)` against
nominal `(900, 600, 300, 200)`: an 8 px pointer move (57.96 design px) wrote
edge x `47.96` and y `67.96` instead of `57.96` and `57.96`, a 10 px jump left
and down. That is exactly the reported direction and mechanism.

## Second report: the group jumps while dragging

After the first fix the group no longer teleported once, but it jittered by up
to a member's growth while the pointer moved. Cause: the reference was
recomputed every frame from `_group_scene()`, and the painted rects are
updated by the renderer from the very preview the drag is painting. Each frame
measured against the previous frame's painted position, so the delta chased
itself instead of accumulating.

Final design: the drag owns the delta. `StageSurface` emits `dx/dy` measured
from the press-time group rect (`drag["rect"]`), already clamped. The
workspace translates the trunk by that delta and commits the same delta. No
origin is re-derived during the drag, so painted rect updates cannot feed
back. Container drags are untouched.

## KOSHER DECIDES

1. The painted group box is the drag reference, not the nominal layout box.
   The alternative (use the nominal box for both the press and the delta)
   would change what the operator sees the group frame around, which S10 B4
   documents as the renderer's painted rects. One-line change to alter it:
   in `_apply_translate`, pass `use_scene=False` and use the nominal rect for
   the press as well (`_group_design_rect` would read the nominal box).

## Checklist

- [x] Branch created
- [x] Inventory
- [x] Characterization test (red: 2 failed, 2 passed)
- [x] Fix
- [x] Regression run
- [x] Report

## Feature map

| Function | File:line | WHAT |
|---|---|---|
| `_apply_translate` | `container_workspace.py:507` | a group drag frame translates the trunk by the pointer delta |
| `_on_group_canvas_changed` | `container_workspace.py:542` | the group drag commit moves the trunk by the same delta |
| `_update_drag` (group branch) | `stage_view.py:1074` | emits the clamped pointer delta from the press-time rect |

## Frame table (60 Hz, 2 px per frame, painted box 10 px up-left)

| frame | stored edge x | stored edge y | expected | live x | live y |
|---|---|---|---|---|---|
| 1 | 0.00 | 0.00 | 14.49 | 890.00 | 610.00 |
| 2 | 28.98 | 28.98 | 28.98 | 918.98 | 638.98 |
| 4 | 57.96 | 57.96 | 57.96 | 947.96 | 667.96 |
| 6 | 86.94 | 80.00 | 86.94 | 976.94 | 690.00 |
| 8 | 115.92 | 80.00 | 115.92 | 1005.92 | 690.00 |
| 10 | 144.91 | 80.00 | 144.91 | 1034.91 | 690.00 |

Frame 1 is under the drag threshold. Odd frames are skipped because the frame
timer coalesces to the latest pointer position. Stored x equals the expected
pointer delta at every applied frame: no constant offset. Y stops at 80
because the group's bottom reaches the canvas edge and `_clamp_position`
clamps it (existing behavior, not this bug).

## Report

| Phase | Result |
|---|---|
| 0 Setup | DONE (branch, progress file) |
| 1 Inventory | DONE (4 behaviors: 3 FEATURE, 1 BUG) |
| 2 Characterization | DONE (2 red, 2 controls green; now 4 passed) |
| 3 Baseline | DONE for this bug: measured jump of 10 px for an 8 px move |
| 4 Root cause | DONE (`_apply_translate` and `_on_group_canvas_changed` used the nominal box) |
| 5 Optimize | DONE (two fixes: the drawn-box reference, then the delta payload; `_drawn_group_rect` was removed as it became dead code) |
| 6 Stress | PARTIAL: pointer moves clamped at the canvas edge behave as before; no rapid-input or reopen run for this narrow fix |
| 7 Verify | DONE numerically; strips NOT DONE because I cannot view images |

Tests after the fixes, one file at a time: `test_group_branch_drag.py` 5 passed;
`test_group_ties.py` 30 passed; `test_s10_group_growth.py` 10 passed;
`test_polish_group_tie_lasso.py` 7 passed; `test_nominal_geometry.py` 14
passed; `test_undo_gestures.py` 15 passed; `test_theme_designer_group_align.py`
38 passed and 1 pre-existing failure (`test_editing_one_group_style_field_is_one_revision`),
untouched.

Not confirmed: a real Wayland window (the harness is offscreen Qt), and the
visual contact sheet (cannot view images). Renderers not edited:
`git diff --stat` for `display/display.js` and `ui/widgets/display_view.py` is
empty.

## KOSHER DECIDES (unchanged from above)

1. The painted group box is the drag reference. One-line change to alter it:
   use the nominal box for the press as well (`_group_design_rect` would read
   the nominal rect).
