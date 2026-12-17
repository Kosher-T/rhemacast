# POLISH: group tie anchors

Branch `polish/group-tie-anchors`, from `polish/group-branch-drag`. Never
pushed. `themes/template.json` untouched.

## Target

A group that is the branch of a container tie should be positioned by its
group boundary, not by its trunk container. The boundary gets the same nine
point names (not visible: a handle would suggest the group can be resized).
The lasso should start on the group boundary.

## Behavior inventory

| # | Observable behavior | Evidence | Class |
|---|---|---|---|
| 1 | A tie rope starts at the source's anchor point; for a group source that is the trunk container rect | `stage_view.py` `_build_ropes` (`start = _point(rect, ...)` where `rect` is the trunk) | BUG (operator report; contradicts 2) |
| 2 | The group frame the Stage draws is the union of the members' painted rects | `container_workspace.py` `_group_scene` (S10 B4) | FEATURE |
| 3 | The stored group tie lives on the trunk container; the renderer places the trunk | `container_geometry.resolve_scene`, `docs/POLISH_group_ties.md` | FEATURE (one tie tree) |
| 4 | A group tie's X/Y boxes show the trunk offset from the target point | `property_editor.py` `_sync_position` tied branch | BUG (operator: the group is what is positioned) |
| 5 | The Group page Align grid already uses the virtual group box | `property_editor.py` `_group_box_state`, `_write_group_box` (P3 follow-up) | FEATURE (consistent pattern: the group is the subject) |
| 6 | A group boundary has no resize handles | `stage_view.py` press routing: group drag only | FEATURE (keep) |

## Root cause

`_build_ropes` drew the rope start from the trunk rect for every tie, and the
X/Y boxes in tied mode read and wrote the stored trunk offsets directly. The
group frame was only used for target groups (`_tie_end`) and for the canvas
align grid. So a group branch was positioned and drawn as its trunk.

## Design

The stored payload stays a plain container tie, so both renderers are
untouched. The conversion is one delta:

    D(f) = group_point(f) - trunk_point(f)

- rope start: the group box point at the stored anchor
- X/Y display: stored offset + D
- X/Y edit and preview: stored offset = entered value - D
- the tie creation keeps its existing preserve behavior (the group does not
  move); only the displayed offsets become group relative

The delta uses the painted-when-known rects, the same inputs as
`_group_box_state`.

## KOSHER DECIDES

1. **Edge mode with a Canvas target still shows trunk offsets for a group
   subject.** What: `_sync_position` and `_on_position_mode` use the trunk pin
   when the target is the canvas, at `property_editor.py` `_sync_position`
   (`edge_canvas` branch). Why it might be intended: only the tie case was
   requested; a canvas edge has no target box to relate the group to. Why it
   might be a bug: the same page shows group offsets in Canvas mode and in a
   tie, so switching to a canvas edge changes the meaning of X/Y. One-line
   change: add `_group_pin_delta` to the `edge_canvas` display and writes.
   Left unchanged.

2. **The group box used for the delta includes every member, while the Stage
   frame excludes renderer-empty members.** What: `_group_box_state` calls
   `group_rect_from_scene(use_scene=True)` without an `exclude`; the Stage's
   `_group_scene` passes `_renderer_empty`. Why it might be intended: the
   panel has no renderer-empty map. Why it might be a bug: the rope start and
   the pin conversion could differ by a hidden member's extent. One-line
   change: forward the Stage's renderer-empty map to the panel. Left
   unchanged.

3. **The Position caption still says "Positions the group through its lead
   container."** What: `_apply_position_locks` text. Why it might be intended:
   it is visible text and polish never changes visible text. Why it might be a
   bug: the X/Y boxes now describe the group. One-line change: reword it. Left
   unchanged.

## Feature map

| Function | File:line | WHAT |
|---|---|---|
| `_group_pin_delta` | `property_editor.py:2844` | the group point minus the trunk point, the stored/displayed conversion |
| `_position_pin` | `property_editor.py:2872` | the trunk pin used for storage, with the group conversion named |
| `_build_ropes` | `stage_view.py:354` | a group tie rope starts on the group boundary |
| `_sync_position` (tied branch) | `property_editor.py:2776` | X/Y boxes show group offsets |
| `_on_position_xy` (tied branch) | `property_editor.py:3030` | an X/Y edit writes the group offset back as a trunk offset |
| `_preview_position` (tied branch) | `property_editor.py:3131` | a scrub previews the same conversion |

## Phase results

| Phase | Result |
|---|---|
| 0 Setup | DONE (branch, progress file) |
| 1 Inventory | DONE (6 behaviors: 4 FEATURE, 2 BUG) |
| 2 Characterization | DONE (3 tests red at HEAD, green after) |
| 3 Baseline | DONE: rope start 400,175 vs group 475,215; X box 0 vs 75 |
| 4 Root cause | DONE (trunk used for rope and offsets) |
| 5 Optimize | DONE (one fix commit, 55 insertions, 7 deletions) |
| 6 Stress | PARTIAL: the undo/redo round trip is asserted; no rapid-input or reopen loop for this narrow change |
| 7 Verify | DONE numerically; strips NOT DONE because I cannot view images |

## Tests

- `tests/test_group_tie_anchors.py` 4 passed: rope starts on the group
  boundary; X/Y boxes show group offsets; an X edit puts the group point at
  target + 50 (stored trunk offset -25) and undo/redo are exact; tying the
  group moves neither the group box nor the displayed offset meaning.
- Regressions, one file at a time: `test_group_ties.py` 30 passed;
  `test_relative_position.py` 15 passed; `test_group_branch_drag.py` 5 passed;
  `test_s10_group_growth.py` 10 passed; `test_theme_designer_position.py` 62
  passed + 1 known pre-existing failure;
  `test_theme_designer_group_align.py` 38 passed + 1 known pre-existing
  failure.
- Renderers not edited: empty `git diff --stat` for `display/display.js` and
  `ui/widgets/display_view.py` from the branch point.

## Not confirmed

- A real Wayland window (the harness is offscreen Qt).
- The visual strips: I cannot view images, so the visual items are not
  confirmed visually. The numeric tests are the evidence.
