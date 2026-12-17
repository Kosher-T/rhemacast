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

## Decision

The drag reference must be the same box the Stage draws and the press
captured: the group rect from `_group_scene()` (painted rects, renderer-empty
members excluded). Both the preview and the commit use it. Container drags
are untouched.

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
- [ ] Characterization test (red)
- [ ] Fix
- [ ] Regression run
- [ ] Report

## Feature map

| Function | File:line | WHAT |
|---|---|---|
| `_drawn_group_rect` | `container_workspace.py` | one reference: the group box the Stage draws |
| `_apply_translate` | `container_workspace.py` | a group drag frame translates the trunk by the pointer delta from the drawn box |
| `_on_group_canvas_changed` | `container_workspace.py` | the group drag commit moves the trunk by the same delta |

## Report

NOT DONE yet.
