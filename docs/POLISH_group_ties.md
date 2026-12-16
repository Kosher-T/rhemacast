# Group ties: one group-creation path for every combination

Branch: `fix/group-ties` from `fix/relative-position` (`c873f81`). No push. No
stash. No em dash in added text. `SCHEMA_VERSION` stays 2. The Effects section
was not touched. Both renderer copies were not edited:
`git diff --stat c873f81..HEAD -- display/display.js ui/widgets/display_view.py`
is empty, so `node --check` still passes on both (the extracted copy included).

Handovers 3, 4 and 5 and the P1/P2 reports were named in the prompt but are not
present in the working tree; this report reads the repository docs instead
(`docs/POLISH_group_tie_lasso.md`, `docs/POLISH_nominal_geometry.md`,
`docs/POLISH_relative_position.md`, `docs/theme_designer_spec.md`).

`tools/visual_check.py` was present (P1), so the visual check ran.

## Checklist

- [x] ITEM 0 Audit of all four combinations
- [x] ITEM 1 Model and list: one group per tie
- [x] ITEM 2 Boundary: recursive union of rendered member rects
- [x] ITEM 3 Content parameters hidden for groups
- [x] ITEM 4 Tests written first, confirmed failing at HEAD
- [x] ITEM 5 Visual check (numbers, strips, panels, idle, tools)
- [x] Report and KOSHER DECIDES

## ITEM 0: Audit

### How a container-container tie creates its group

1. **Model change.** The tie is written on the container itself:
   `containers[i].position = {mode: "edge", edge: {target, targetPoint,
   anchor, x, y}}`. `ThemePropertyEditor._write_position` writes the whole
   object in one `document.set_many`.
2. **Membership.** `container_geometry.group_tree` walks
   `containers[*].position` (`tie_edge`) and `_group_roots` makes every valid
   tie join its target's group. A trunk is the one container in the tree with
   no tie.
3. **List entry.** `ThemeDocument.group_ids` calls `geometry.nested_groups`
   and keeps trunks with more than one member. The Group page's selector
   (`_sync_group_selector`) lists each one, named after its trunk.
4. **Boundary.** `ContainerWorkspace._group_scene` iterates the same
   `nested_groups` and calls `geometry.any_group_layout` plus
   `group_rect_from_scene(use_scene=True)`: the union of the members' painted
   rects (S10 grown rects included) grown by the trunk's group padding.
5. **Lasso.** `StageSurface._build_ropes` walks the same container positions
   and draws one rope per tie, from the container's anchor to the target's
   chosen point (or the target group's padded box for `targetKind: group`).

### The container-group path and where it diverges

A group tie is stored on `groups.<trunk>.position` with
`positionDriver: "group"` (`_write_position` group subject at HEAD). It is
resolved by a **second placement path**, `resolve_scene.group_origin`, and it
is not part of the tie tree that steps 2 to 5 read. So:

- the lasso was drawn because the P2 work had taught `_build_ropes` to read
  `groups.<trunk>.tie` (the only consumer of the tie record);
- no boundary enclosed the new group because `nested_groups` never saw the
  tie;
- no list entry appeared because `group_ids` is `nested_groups` too.

**In the container-group case a group is not created: only a tie record
exists** on the group style (plus the driver). The target container stays in
its own group. The container-container case creates the group.

### All four combinations at HEAD

| Combination | Group created | Boundary | Listed | Params hidden on selection |
|---|---|---|---|---|
| container (branch) -> container (trunk) | yes | yes | yes | no |
| group -> container | no (tie record only) | no (only the source group's own frame) | no (no new entry) | no |
| container -> group | yes | yes | yes | no |
| group -> group | no (tie record only) | no (only each source group's own frame) | no (no new entry) | no |

Measured with `geometry.nested_groups` and `ContainerWorkspace._group_scene` on
each payload before the fix; "params hidden" from the Stage text panel.

After the fix:

| Combination | Group created | Boundary | Listed | Params hidden on selection |
|---|---|---|---|---|
| container -> container | yes | yes | yes | yes |
| group -> container | yes | yes | yes | yes |
| container -> group | yes | yes | yes | yes |
| group -> group | yes | yes | yes | yes |

## ITEM 1: Model and list

**Root cause.** Two notions of group: membership from container ties
(`group_tree`) and a separate group-own position on `groups.<trunk>`
(`group_origin`, `positionDriver`). The Group page wrote the second.

**What changed.**
- The Group page's Position section now edits its trunk container:
  `_position_container_id`, `_pos_prefix`, `_position_payload`,
  `_position_state` and `_write_position` have one path, for containers and
  groups alike (`_position_subject` only names the trunk).
- `_target_repin` keeps the tie target where it renders when the tie changes
  its placement, in the same revision. A lone container with group padding is
  placed by its padded mat; once it has a branch it is a trunk placed by its
  own box. Re-pinning keeps the rendered rect. This is what makes "a tie moves
  no container" hold with padding (measured 0 px, see ITEM 5).
- Deleted: `ThemeDocument.clear_group_position`, the legacy branch of
  `set_group_rect`, `_freeze_group_ties`, `_group_tie_loop`; in geometry
  `group_tie_reason`, `resolved_group_position`,
  `resolved_container_position`, `nested_position_conflict`,
  `nested_position_locked`, `_own_position`; in the panel
  `_add_group_position_rows`, `_write_group_position`, `_sync_group_position`,
  `_on_group_align`, `_on_group_xy`, `_preview_group_position`,
  `_group_position_state`, `_on_clear_group_position`, `_active_group`,
  `_is_group_trunk`; in the Stage the group-owned rope path and `StageRope.group`
  (the P2 knot). `ContainerWorkspace._drag_group_position` and
  `_apply_group_rect` are gone.
- The tie record's only remaining reader is `resolve_scene.group_origin`, kept
  for parity with the frozen renderers (KOSHER DECIDES 1). No UI writes it.

**List conventions (reported).** The Group selector lists every trunk with at
least one branch, named "<trunk> group". A nested group is a separate entry,
not indented: a chain verse <- reference <- translation lists the verse group
and the reference group. Selecting an entry selects that group on the Stage
(`select_group`). Deleting a parent freezes its tied children where they stand
(one revision), so the child group stays intact.

**Commit:** `efe664c`.

**Tests:** `tests/test_group_ties.py`: the four combinations, one revision,
the list entry in the same revision, three levels, untie, delete, retie,
save/load, external edit, tie moves nothing (with a grown trunk).

**Result: PASS.**

## ITEM 2: Boundary

**Root cause.** The same second path: `_group_scene` only had entries for
`nested_groups`, so a group tied to a container had no parent entry.

**What changed.** No second formula: the boundary is
`_group_scene` -> `any_group_layout` -> `group_rect_from_scene(use_scene=True)`
for every entry of the one `nested_groups`. The rect source is the painted
member rects the renderer reports (S10 grown containers), unioned recursively
over the subtree, then grown by the trunk's group padding with the existing
style. A nested group keeps its own entry and frame; the parent's union
contains its members, so the parent encloses it.

Which boundaries show: unchanged. Every group frame paints; the selected group
is highlighted. Selecting a parent does not hide the child frames.

**Commit:** `efe664c` (same one-tree change; no second code path was added).

**Tests:** boundary equals member union plus padding; nested parent encloses
child; boundary follows a member's painted growth; the renderer DOM frame
equals the member union plus padding for both the working and the new case.

**Result: PASS.**

## ITEM 3: Content parameters hidden for groups

**Root cause.** `ContainerWorkspace._on_group_selected` calls `_select(trunk)`,
which feeds the trunk to the Stage's text panel, so the trunk's payload, text
and font rows stayed visible for a group selection. Switching back to a
container also left the Group page's rows mounted under the Container label,
because `set_value` does not emit and the rebuild was skipped when `_position`
was already built.

**What changed.**
- `ThemePropertyEditor.set_content_hidden(hidden)` hides the content scroll
  area by visibility. Rows, values and bindings are untouched, so restoring is
  exact, no rebuild.
- `ContainerWorkspace.select_group` sets the canvas group selection and hides
  the content panel. `_on_selected` shows it again.
- The tab calls `select_group` for the list path too, and rebuilds the
  Container page when switching back from Group.

**Commit:** `69ea395`.

**Tests:** group selected from canvas, from the list and from the keyboard
hides the content panel (visible content list empty); a container selection
after a group restores the Container page rows.

**Result: PASS.**

## ITEM 4: Tests

`tests/test_group_ties.py` (21 tests), through real mouse clicks on the tie
dropdowns, real page toggle clicks, real canvas group selection and real Stage
drags, with `ThemeDesignerTab` on the real widgets (`ThemePreview` stubbed, as
the other headless tests do).

At HEAD (`c873f81`, before the fix): 13 failed, 8 passed. After: 21 passed.

| Test | Covers |
|---|---|
| `test_container_to_container_creates_the_group` | reference case: model, list, boundary, lasso |
| `test_group_to_container_creates_the_group` | Kosher's example |
| `test_container_to_group_creates_the_group` | container -> group target |
| `test_group_to_group_creates_the_group` | group -> group |
| `test_one_tie_is_one_revision` | one revision per tie |
| `test_the_list_gets_the_new_entry_in_the_same_revision` | list follows the tie |
| `test_three_levels_are_visible_in_the_list_and_the_scene` | nesting, boundaries |
| `test_untie_removes_the_parent_entry_and_keeps_the_child` | untie |
| `test_delete_target_keeps_the_child_group` | delete target |
| `test_retie_after_untie_creates_the_group_again` | retie |
| `test_save_and_load_roundtrip_keeps_the_group` | save/load |
| `test_external_edit_is_followed` | external edit |
| `test_tie_creation_does_not_move_any_container` | rendered rects within 1 px |
| `test_tie_creation_with_a_grown_trunk_keeps_the_painted_rect` | grown trunk |
| `test_boundary_is_the_member_union_plus_padding` | boundary formula |
| `test_nested_boundaries_both_show_and_the_parent_encloses_the_child` | nesting |
| `test_boundary_follows_a_member_drag_and_growth` | live union |
| `test_selecting_a_group_hides_the_content_panel` | canvas selection |
| `test_group_selection_from_the_list_hides_the_content_panel` | list |
| `test_group_selection_from_the_keyboard_hides_the_content_panel` | keyboard |
| `test_container_after_group_restores_the_left_panel_content` | restore |

## ITEM 5: Visual check

`tools/group_ties_check.py`, built on `tools/visual_check.py`. Real Theme
Designer, real QtWebEngine, real dropdown clicks. The first full run used the
real Wayland window (`qt_platform: wayland`) and passed 21 of 21 checks; the
Wayland popup grab is intermittent (the same run later failed to open the tie
popup), so the committed `measurements.json` is from the same tool run with
`QT_QPA_PLATFORM=offscreen`, which passed 21 of 21. Verse, reference and
translation plus a fourth container `sub`; the group styles carry padding 12
and a 4% fill so the renderer creates its group frame element.

Kosher's steps: tie translation to reference (container-container), then tie
that group to verse (group-container), through the panel each time.

1. Before/after boundary captured in every row below.
2. Overlay boundary against the measured member union plus padding,
   container-container and group-container side by side:
   - container-container: boundary (37.43, 103.25, 169.32, 30.50) vs
     (37.22, 103.72, 169.56, 29.56), delta (0.22, -0.47, -0.25, 0.94) PASS;
   - group-container: (22.25, 22.25, 184.50, 111.50) vs
     (22.22, 22.22, 184.56, 111.06), delta (0.03, 0.03, -0.06, 0.44) PASS;
   - nested group keeps its own frame: delta (0.21, -0.47, -0.24, 0.94) PASS;
   - parent encloses the nested frame: PASS.
   Padding measured from the working case: **12 px** (2.28 px at the Stage
   zoom of 0.1901).
3. Renderer DOM frames (the ground truth OBS paints), same session:
   - container-container delta (0.03, 0.03, -0.05, -0.05);
   - group-container delta (0.03, 0.03, -0.05, -0.05).
   Both equal their member union plus the same 12 px padding: identical
   construction.
4. Lasso: the rope's model endpoints sit on the measured tied points
   (delta (0.80, 0.24) and (0.59, 0.59) px). The drawn rope's pixel bbox
   touches the free end within 0.31 px; the start dot is overpainted by the
   container outline, so its pixel centre is 5.5 px short (reported). Tying
   moved no container: delta (0, 0, 0, 0) for verse, reference and translation.
5. Live frames, frames 0 to 9 and 30 at 60 and 30 Hz, boundary vs member union:
   trunk drag, member drag and forced growth, worst delta **0.0 px** in all six
   runs. Strips:
   `docs/screenshots/group_ties/live_verse_60hz_strip.png`,
   `live_verse_30hz_strip.png`, `live_translation_60hz_strip.png`,
   `live_translation_30hz_strip.png`, `growth_60hz_strip.png`,
   `growth_30hz_strip.png`.
6. Middle pane: with a group selected the visible content widget list is
   **empty**; with a container selected it is Font, Size, Autosize, Min size,
   px, Resize order, Font shrinks first., Weight, Style, Color, Line height,
   Letter space, Word space, Max lines, Transform, Align, Decoration,
   Direction, Shadow, Outline, Margins, T, R, B, L, Padding, T, px, R, px, B,
   px, L, px. Screenshots `panel_group_selected.png`,
   `panel_container_selected.png`.
7. Groups list: `groups_list.png` (selector showing the entries) and
   `groups_list_open.png` (the open popup with the nested entries).
8. Idle 60 frames: paint delta 0, revision delta 0, overlay delta 0.
   `tools/s8_handtest.py` unchanged: 9 PASS, 1 FAIL `Ctrl+Z after growth` (no
   document undo exists; identical at base). It was run offscreen, the platform
   the tool intends. `tools/autosize_table.py` unchanged: `ORDER ASSERTS PASS`
   (font-first first 9.7 ms, p95 3.1 ms; container-first first 16.0 ms, p95
   7.1 ms).

Measurements JSON: `docs/screenshots/group_ties/measurements.json`
(21 checks, 21 passed, 0 failed, `agent_viewed: false`).

The four-container repetition records each nested level's frame against its
own member union (verse, reference, translation groups): all four edges present
on every level.

## Follow-up: why the app showed fewer boundaries than the harness

Operator report after the items above: "Reference group is tied to verse
container, however I still don't see the boundary around the verse group",
while the harness showed a boundary for every group.

**Investigation.** `themes/template.json` (the operator's own saved theme)
still stored the tie the old way:

```json
"groups": {"reference": {"positionDriver": "group",
                         "position": {"mode": "edge", "edge": {
                             "target": "verse", "targetPoint": "bottom"}}}}
```

The harness builds a fresh tie through the new panel, so it writes
`containers[reference].position.edge.target = verse` and the one tree derives
both groups. The app loaded the stored group payload: `resolve_scene` still
reads it (renderer parity), but `nested_groups` does not, so only the reference
group existed and only its boundary painted. Same code, different data shape.

**Measured on `themes/template.json`, before -> after the fix:**

| Reading | Before | After |
|---|---|---|
| `nested_groups` | `{reference: [reference, translation]}` | `{verse: [verse, reference, translation], reference: [reference, translation]}` |
| `group_ids` (the list) | `[reference]` | `[verse, reference]` |
| reference tie target | none | `verse` |
| group style keys | `[position, positionDriver]` | `[]` |
| scene verse | `(506.2, 317.2, 920.8, 379.5)` | identical |
| scene reference | `(809.6, 726.8, 180.0, 65.0)` | identical |
| scene translation | `(1020.6, 734.6, 103.1, 53.3)` | identical |

The file on disk was not modified (the operator's working copy stays as it is
until they save).

**What changed.** `ThemeDocument._migrate_group_positions` runs on
construction and on `replace`: a stored `positionDriver: "group"` payload moves
to its trunk container (same target and points, X/Y solved through
`position_from_rect` so every rendered rect stays), and the group payload and
driver are removed. A final correction pass re-pins any residual drift. A
second fix: selecting another group in the Group dropdown now repoints
`_position_group_trunk`, so the Position section cannot edit the previous
trunk.

**Tests:** `test_group_ties.py` adds four migration tests (tie, canvas pin, two
group positions, replace) and the group-switch rebind test; all five failed at
HEAD and pass now.

## Follow-up: group alignment on canvas uses the virtual group points

Operator report: "Group alignment on canvas should use the eight or nine
virtual group equivalents of a container's nine points to position on canvas."

**Root cause.** After the one-path change the Group page's Align grid edited
the trunk container's nine points. The trunk is only one member: a group box
extends past it, so clicking `center` centred the trunk and left the group box
off centre (and `bottom_right` could leave most of the group off canvas).

**What changed.** For a group subject in Canvas mode the grid and the X/Y
fields now describe the **group's virtual box**, derived from the resolved
(and painted, when known) group rect: the cell whose point coincides with the
matching canvas point, else a top-left pin. A grid click or an offset edit
computes the target box origin and translates the trunk by the delta
(`ThemeDocument.move_container`, position only, one revision); every member
follows its tie. Tie controls (Tie to, My point, Target point) still write the
trunk container, unchanged.

**Measured.** Group Align grid click, 40 clicks offscreen: first 16.23 ms,
median 4.14 ms, p95 8.20 ms (under the 150 ms floor, no optimization). The
group ties visual check still passes 21 of 21 with idle 0/0/0.

**Tests.** Four new tests in `test_group_ties.py`: a grid click puts the group
box's virtual point on the canvas point (this one failed at HEAD), the cell is
shown after placement, the offset field moves the group box, and the tie row
still writes the trunk. `test_group_ties.py` 30 passed.

**Commit:** the `fix(group-ties): align a group on canvas` commit, with the
perf row in `docs/PERF_LOG.md`.

## KOSHER DECIDES

1. **A stored `groups.<trunk>.position` is still read by the resolver but no
   longer written or edited.** What: `resolve_scene.group_origin` honors
   `positionDriver: "group"` for old files, because both renderer copies do and
   they must stay byte-identical; the designer has no control for it any more.
   Why it might be intended: frozen renderers keep old files rendering the
   same. Why it might be a bug: the designer shows the trunk's placement while
   OBS shows the stored group placement, and a group tie stored that way still
   does not merge groups. One-line change: none (renderer edit needed).
   Proposed prompt: "Remove the group position driver from both renderers".
   Left unchanged. No bundled theme or `themes/template.json` stores one.

2. **A lone container with group padding is placed by its padded mat.** What:
   `resolve_scene.place` and both renderers compute the container inside its
   padded box when it has no branch; with a branch the trunk's own box is
   placed. Why it might be intended: the shared mat is what gets aligned.
   Why it might be a bug: the same payload means two things depending on
   whether a branch exists. A tie action now re-pins the target so it never
   moves, but a plain file load keeps the old convention. One-line change:
   drop the lone-container padding branch in the resolver (and the renderers).
   Left unchanged.

3. **The Group page's Position section edits the trunk, so the lasso starts
   at the trunk's anchor, not the padded group box.** What: the P2 group-box
   rope and its knot are deleted with the second path. Why it might be
   intended: one tie path, and the trunk is the group's handle. Why it might
   be a bug: the operator sees the group frame, not the trunk, when tying.
   One-line change: none. Proposed prompt: "Draw a group tie from the group
   box instead of the trunk". Left as is.

4. **The Stage text panel is hidden as a whole** (its scroll content) for a
   group selection instead of hiding each row. What: `set_content_hidden`.
   Why it might be intended: a group has no content parameters at all, so
   there is nothing to keep visible; no rebuild keeps the rows exact.
   Why it might be a bug: a future group-level control in that pane would be
   hidden too. One-line change: hide rows individually. Left as is.

5. **The renderer paints a group frame only when the group style has paint.**
   What: `_hasGroupPaint` in both renderers; a group with padding only gets no
   `rc-group-frame` element. The visual check gives the groups a 4% fill to
   measure the DOM frame. Why it might be intended: an unpainted frame is
   invisible. Why it might be a bug: the frame is a real box even without
   paint. One-line change: none (renderer edit). Left unchanged.

## Regressions (one file at a time)

| File | Result |
|---|---|
| `tests/test_group_ties.py` | 21 passed |
| `tests/test_relative_position.py` | 15 passed |
| `tests/test_nominal_geometry.py` | 14 passed |
| `tests/test_theme_designer_position.py` | 62 passed, 1 failed (identical at base) |
| `tests/test_theme_designer_group_align.py` | 38 passed, 1 failed (identical at base) |
| `tests/test_polish_group_tie_lasso.py` | 7 passed |
| `tests/test_theme_designer_prompt_o.py` | 15 passed |
| `tests/test_phase_c_group_panel.py` | 6 passed |
| `tests/test_phase_a_group_box.py` | 7 passed |
| `tests/test_phase_b_renderer_parity.py` | 4 passed |
| `tests/test_theme_designer_q7b1_pin.py` | 3 passed |
| `tests/test_theme_designer_q7b2.py` | 6 passed |
| `tests/test_s9_container_keys.py` | 4 passed |
| `tests/test_theme_designer_prompt_q5.py` | 3 passed, 2 failed (identical at base) |
| `tests/test_theme_designer_stage.py` | 24 passed, 3 failed (identical at base) |
| `tests/test_theme_designer_prompt_q7b1.py` | 3 passed |
| `tests/test_s10_group_growth.py` | 10 passed |
| `tests/test_s7a_growth_overlay.py` | 4 passed |

The base failures are the ones already recorded in the P1 and P2 reports.

## Report

| Item | Result |
|---|---|
| 0 Audit | PASS (four-combination table; divergence named) |
| 1 Model and list | PASS (`efe664c`; one tree, target re-pinned) |
| 2 Boundary | PASS (`efe664c`; recursive painted union, same padding) |
| 3 Content parameters | PASS (`69ea395`; visibility only, no rebuild) |
| 4 Tests | PASS (13 failed at HEAD, 21 passed after) |
| 5 Visual check | PASS (21 of 21 on the real Wayland window, 21 of 21 in the committed offscreen run; strips unviewed) |

Commits: `a482bb4` tests, `efe664c` one tie tree, `69ea395` content parameters,
this docs commit.

### Visuals only measured, never viewed (`agent_viewed: false`)

- the 6 live strips: `live_verse_60hz_strip.png`, `live_verse_30hz_strip.png`,
  `live_translation_60hz_strip.png`, `live_translation_30hz_strip.png`,
  `growth_60hz_strip.png`, `growth_30hz_strip.png`;
- `panel_group_selected.png`, `panel_container_selected.png`;
- `groups_list.png`, `groups_list_open.png`;
- the two autosize-table screenshots written by the unchanged tool
  (`docs/screenshots/s4a1/font_first_400.png`,
  `container_first_400.png`).

The boundary, lasso, live, content and idle claims above are numeric, not
viewed: each strip has a JSON sidecar repeating the tag.
