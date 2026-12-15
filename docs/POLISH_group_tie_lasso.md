# POLISH: Lasso between a tied group and its target (group-tie-lasso)

Branch: `polish/group-tie-lasso` from `polish/verse-num-styling` (`cf6e5ca`).
Operator report: "The lasso doesn't appear when I tie a group to a container,
and neither is the boundary for the new group shown. Container-container ties
work perfectly." Scope: the lasso (tie rope) and the group box in the Stage.
No push. No stash. No em dash in added text. `SCHEMA_VERSION=2`.

Renderer files untouched:
`git diff --stat cf6e5ca..HEAD -- display/display.js ui/widgets/display_view.py`
is empty (printed in the session). The lasso is a Stage editing aid only;
`tests/test_theme_designer_stage.py` asserts it never enters the renderer.

## Checklist

- [x] Phase 0 setup (branch, progress file)
- [x] Phase 1 inventory
- [x] Phase 2 characterization and new-behavior tests
- [x] Phase 3 measurements (counts and one timing probe)
- [x] Phase 4 root cause (a missing code path, not a slow one)
- [x] Phase 5 two one-change commits
- [x] Phase 6 stress and determinism
- [x] Phase 7 verify (tests, regressions, audit)
- [x] Report

## Behavior inventory

| # | Operator-visible behavior | Where | Evidence | Class |
|---|---|---|---|---|
| 1 | A container tie draws a rope from its anchor to the target point; a canvas tie draws to the canvas point. | `stage_view.py:_build_ropes` (container branch) | `docs/theme_designer_spec.md` "Tie ropes"; `tests/test_theme_designer_stage.py::test_every_tie_and_canvas_tie_has_a_rope` | FEATURE |
| 2 | A container tie to a group target ends at a nine-point point of the target group's **padded** box. | `stage_view.py:_tie_end` (`_group_box_for` fallback) | `docs/theme_file_reference.md` "position.edge.targetKind"; commit `084a35d` (D3) | FEATURE (endpoint was unpadded: BUG, see #8) |
| 3 | A group's own position (`groups.<trunk>.position` with `positionDriver: group`) places the whole group box and its members. | `container_geometry.resolved_group_position`, `display.js groupOrigin` | `docs/theme_file_reference.md` "Group position + positionDriver"; `tests/test_theme_designer_group_align.py::test_a_group_ties_to_a_container_outside_its_tree` | FEATURE |
| 4 | The Stage draws a dashed boundary for every derived group with more than one member. | `container_workspace._group_scene`, `stage_view._paint_groups` | `tests/test_s10_group_growth.py::test_overlay_group_frame_uses_the_rendered_member_height` | FEATURE |
| 5 | The Stage draws **no rope** for a group's own tie, so a group tied to a container moves with no lasso. | `stage_view.py:_build_ropes` (only iterates container positions) | measured: 0 ropes for group -> container, group -> group, group -> canvas before this branch | BUG (contradicts #1's pattern; operator report) |
| 6 | A stored group position is ignored while the trunk drives; the panel shows it but locks it. | `container_geometry.resolved_group_position` caller in `_group_scene`; `_apply_position_locks` | `docs/theme_file_reference.md` "positionDriver" | FEATURE (kept: no rope when not in force) |
| 7 | The group boundary is the union of the group's members only; a group's own tie target is not a member. | `container_geometry._group_roots`, `nested_groups` | `docs/theme_file_reference.md` line 575: a tie joins its target's group, group own position is separate; test #3 | UNSURE from the operator's view -> KOSHER DECIDES 1 |
| 8 | `_group_box_for` passes the Stage's group scene entries as `styles`, so group padding is lost at that endpoint. | `stage_view.py:_group_box_for` | `group_padding` reads `style["padding"]`; a scene entry has no `padding` | BUG (fixed by using the drawn box first) |
| 9 | A container tie that stores X/Y (no `d`) labels as `x · d 0 px`. | `stage_view.py:_build_ropes` container branch | Prompt P writes X/Y; `_distance_text` falls back to 0 | UNSURE -> KOSHER DECIDES 2 |
| 10 | `StageRope.group` and its sag knot existed but no code ever set the flag. | `stage_view.py:StageRope`, `_paint_ropes` | grep: zero assignments before this branch | dead code; now set for group-owned ropes |

## KOSHER DECIDES

1. **A group's own tie does not merge groups, so no single boundary encloses
   the group and its target.** What: `groups.<trunk>.position` places the group
   box but the target stays in its own group; the boundary of the group does not
   grow to include it. Where: `container_geometry.py:_group_roots` (walks
   container ties only), `resolved_group_position`; mirrored in
   `display/display.js` `_resolveScene` group building. Why it might be
   intended: `docs/theme_file_reference.md` describes a group position tied to
   a container "outside the group's own tree" as placement, and
   `test_a_group_ties_to_a_container_outside_its_tree` pins exactly that;
   merging would move the target and change every stored file's layout. Why it
   might be a bug: from the Stage it looks inconsistent with container-container
   ties, where the new group boundary appears. One-line change: none; it needs
   `_group_roots` to follow group-own ties too, in the Python resolver and both
   JS renderers. Proposed prompt: "Make a group's own tie join the target's
   group so one boundary encloses both". Left untouched.
2. **Container tie hover label lies for X/Y ties.** What: a tie edited through
   the X/Y fields stores no `d`, so its label reads `x · d 0 px`. Where:
   `stage_view.py:_build_ropes` container branch. Why it might be intended: the
   spec fixes the label format `x · d 24 px`. Why it might be a bug: the stored
   value is X/Y, not a zero distance. One-line change: use `_tie_label(tied)`
   for container ties too (the group rope already does). Left untouched: it
   changes visible text of existing ropes.
3. **The sag knot is only on group-owned ropes.** What: `StageRope.group` was
   never set, so the knot never painted; this branch sets it for group-owned
   ropes only. Where: `stage_view.py:_paint_ropes`. Why it might be intended:
   no evidence either way which tie kind the knot was for. One-line change: set
   `group=True` for container ties whose `targetKind` is `"group"`. Left
   untouched: a visual change nobody asked for.
4. **`_group_box_for` still receives the wrong styles when used directly.**
   What: callers pass no theme group styles, so padding is 0 there. Where:
   `stage_view.py:_group_box_for`. Why it might be intended: none found. One-line
   change: add a `group_styles` argument to `set_scene` and read it here. Left
   untouched: the rope now prefers the drawn box, and existing tests call the
   helper directly with padding-free groups.

## Root cause

`_build_ropes` (`stage_view.py`) built ropes only from `containers[*].position`.
A group's own tie lives in `groups.<trunk>.position`, so it was never visited:
no rope, no hover, no knot. The boundary was not missing in the reproduced
flow (the group box is in `_group_scene` and painted before and after); see
KOSHER DECIDES 1 for the boundary the operator likely expected.

## Feature map

| Function | File:line | WHAT |
|---|---|---|
| `_tie_label` | `stage_view.py:133` | Hover text for a group-owned tie: stored `d`, or stored X/Y. |
| `StageRope` | `stage_view.py:81` | Rope data; `group` marks a group-owned rope and its knot. |
| `_tie_end` | `stage_view.py:345` | One endpoint rule for container, group-box and canvas targets. |
| `_build_ropes` | `stage_view.py:372` | Container ropes (unchanged), canvas ropes, plus group-owned ropes. |
| `_paint_ropes` | `stage_view.py:626` | Rope colours; a selected group brightens its own rope. |
| `ContainerWorkspace._group_scene` | `container_workspace.py:283` | Group boxes for the Stage; now carries the group's own `tie`. |

## Measurements and counts

| Metric | Before | After |
|---|---|---|
| Ropes for group tied to a container | 0 | 1 (`a` -> `c`) |
| Ropes for group tied to a group | 0 | 1 (`a` -> `d`, ends on the target box) |
| Ropes for group tied to the canvas | 0 | 1 |
| Group boundary for the same theme | present (`100,100,640x200`) | present (same rect) |
| Container-to-group rope end, target group padding 20 | 1540 px | 1560 px (the drawn box) |
| `_group_scene`, 10 groups, 200 runs | median 1.200 ms, p95 2.171 ms | median 1.146 ms, p95 1.888 ms |
| Determinism, 50 runs, random 0-30 ms waits | n/a | 50/50 identical |

The timing probe is the offscreen Qt harness; the difference is within noise
(one dict lookup and one dict copy per group). No timer, cache or per-frame
work was added: the group loop runs inside the existing `set_scene`.

## Commits

- `2797d3b` fix(group-tie-lasso): draw a rope for a group's own tie
- `b5bcf28` fix(group-tie-lasso): end the rope on the drawn group box
- docs commit (this file)

## Regressions (one file at a time)

| File | Result |
|---|---|
| `tests/test_polish_group_tie_lasso.py` | 7 passed, 3 of 3 runs |
| `tests/test_theme_designer_stage.py` | 24 passed, 3 failed identical at base `cf6e5ca` |
| `tests/test_theme_designer_prompt_q2.py` | 6 passed |
| `tests/test_theme_designer_group_align.py` | 38 passed, 1 failed identical at base |
| `tests/test_s10_group_growth.py -k 'overlay or group_box_points'` | 2 passed |
| `tests/test_theme_designer_prompt_q7b1.py`, `q7b2`, `q7b1_pin`, `test_phase_a_group_box.py` | 19 passed |

The base failures were re-run in a detached worktree at `cf6e5ca`:
`test_resize_respects_min_and_max`,
`test_body_fields_are_under_the_text_panel`,
`test_the_sidebar_offers_canvas_container_and_group`,
`test_editing_one_group_style_field_is_one_revision`. Unrelated, untouched.

## Stress and verify

- Repeated container switching and 50 scene syncs with random waits: final
  ropes identical every run (determinism proof above).
- No cache or stored state was added, so there is nothing to leak; the Stage
  rebuilds its rope list from the scene on every sync.
- Extreme values are the schema's clamps (unchanged). A dangling group target
  collapses the rope to its start, like a container rope.
- Not confirmed visually: no screenshot is on disk and the model has no image
  input. The rope list, endpoints and group box are asserted instead.
- Not confirmed on the real window: the offscreen Qt harness was used.

## Report

Per phase: 0 DONE, 1 DONE, 2 DONE, 3 DONE (counts plus one probe), 4 DONE,
5 DONE (2 commits), 6 DONE, 7 DONE except visual items.

Acceptance: inventory printed; new tests green 3 of 3; no existing test was
edited; two one-change commits with before/after numbers; determinism 50 of 50;
no leak (no state added); frame strips not applicable (no animation and no
renderer change); renderers not edited, so the byte-identical check is the
empty diff; feature map above; every INTENDED behavior kept. Branch
`polish/group-tie-lasso`, local only, clean status except the operator's
`themes/template.json`.
