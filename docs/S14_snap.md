# S14: Snap to canvas, containers and groups

Branch `s14/snap`. There are no registers here, so this doc is the spec and
the audit the prompt asks for. No push. No em dash. `SCHEMA_VERSION` stays 2.
Effects untouched. `themes/template.json` untouched.

## ITEM 0: Audit, the drag path and where snap plugs in

### The path a drag takes

| Step | Code | What happens |
|---|---|---|
| Press | `StageSurface.mousePressEvent` (`stage_view.py`) | Picks the target: a handle -> `_begin_drag(box, "resize", handle, pos)`; the selected container -> `_begin_drag(box, "move", "", pos)`; a group -> `_begin_group_drag(trunk, pos)`. The press-time rect is stored in `drag["rect"]`. |
| Move | `mouseMoveEvent` -> `_pending_pos` + `_schedule_frame` | One frame timer at the screen refresh rate coalesces every mouse event to the latest position. |
| Frame | `_flush_drag` -> `_update_drag(position)` | Design-space delta from the press. `move`: rect = origin + delta, clamped, `drag["delta"]`, `move_preview.emit(id, dx, dy)`. `group`: rect = group origin + delta, `group_preview.emit(id, {dx, dy})`. `resize`: `geometry.resize_with_pin(...)` (the pin rules), `preview.emit(id, {x, y, w, h})`. |
| Release | `mouseReleaseEvent` | Flushes the last position, then commits once: `moved.emit(id, dx, dy)` for a move, `group_changed.emit(id, {dx, dy})` for a group, `changed.emit(id, rect)` for a resize. |
| Workspace | `ContainerWorkspace._on_canvas_move_preview/_on_canvas_moved` (`container_workspace.py`) | Previews apply the pointer delta to a document snapshot (`_apply_canvas_move`) and never write. The commit calls `ThemeDocument.move_container(id, dx, dy)`. |
| Workspace, group | `_on_group_canvas_preview/_on_group_canvas_changed` | Preview `_apply_translate` (trunk only); commit `move_container(trunk, dx, dy)`. |
| Workspace, resize | `_on_canvas_changed` | `ThemeDocument.set_container_rect(id, rect)`; the only path allowed to change nominal W/H, because it starts from a boundary handle. |
| Document | `ThemeDocument.move_container` / `set_container_rect` (`document.py`) | One revision, one undo entry. `move_container` resolves the container's own rect (`geometry.container_rect`) and places it at `rect + delta` through `geometry.apply_position`, so ties, group trunks and grown/margin boxes all go through the same arithmetic. Its signature has no W/H. |
| Render | `_sync_canvas` -> `StageView.set_scene` | The overlay and the boxes are rebuilt from the document snapshot plus the renderer's painted rects. |

### Grown containers

`ContainerWorkspace._boxes` prefers the renderer's painted rect
(`_painted_rects`, fed by `_on_grown_rects`). A drag therefore starts from the
rect the operator sees, but the commit is a delta through
`move_container`, which adds it to the stored resolved rect. The overlay's
frame and the stored geometry stay consistent because the growth is a render
fact, not a stored one.

### Groups

`StageSurface._groups` is the group scene from `ContainerWorkspace._group_scene`:
trunk -> members, padded rect, anchor, axis. A group drag carries the delta
from the press-time group rect, and the workspace translates the trunk by it.
Members follow their ties.

### Where snapping plugs in

One place per drag kind, all inside `_update_drag`, before the preview and the
stored live rect:

- move: snap the translated rect (x and y independently), then clamp.
- group: snap the translated group rect, then clamp.
- resize: snap the moving edge(s) by adjusting `move_x`/`move_y` before
  `resize_with_pin`, so the pin rules still decide the final rect.

Candidates are collected once, in `_begin_drag`/`_begin_group_drag`, from the
rects already on the surface (`_boxes` painted rects, `_groups` padded boxes,
the canvas). No second code path, and the document commit is unchanged: it
receives the snapped delta or rect.

### Exclusions

- The dragged object itself.
- Containers that are not visible.
- When dragging a group: that group's members and its own boundary.
- A container may snap to the boundary of the group it belongs to.

### Multi-selection

There is none in the Theme Designer Stage: `StageSurface` holds one
`_selected` container and one `_selected_group`. Nothing to combine, so the
combined-rect rule is not implemented (NOT DONE, no such feature exists).

## ITEM 1: Snap engine (PASS)

`ui/widgets/theme_designer/snapping.py`: `SnapLine`, `SnapMatch`,
`SnapResult`, `lines_for_rect`, `snap_rect`, `normalize_options`. Pure: no
widget, no document, no settings. Per axis it takes the nearest enabled line
within the threshold; X and Y are solved separately. Ties break by target
order, then line order, then dragged-line order, so an equal tie is stable
and never flickers.

`tests/test_snapping.py` 28 passed: the 18 options (below), a target option
does not enable another target, nearer wins, equal picks the stable order
(not list order), equal across targets prefers canvas, nothing in range, the
threshold is inclusive and zero disables, axes independent, all three dragged
lines can meet one target line, the six lines of a rect, options normalize.

## ITEM 2: Settings (PASS)

`SnapSettings` in `snapping.py` persists the master switch, the threshold
(clamped 1..30, default 8) and the 18 flags in the app settings store
(`core.database` settings table, keys `designer.snap.*`), never in a theme.
The Snap bar sits under the Stage footer (the "Snap" button toggles it): one
master Switch, a px threshold field, and three `ChipSelect(multi=True)` rows
(Canvas, Containers, Groups) with six chips each (Left, Right, H center, Top,
Bottom, V center), the same chips the rest of the designer uses.

**Defaults:** all 18 options on, master on, threshold 8 px. With an 8 screen
px magnet that is useful on first run and still easy to escape (Alt, or a
chip). The prompt suggested canvas centers and sides, container sides and
centers, groups on: that is all 18.

`tests/test_snap_settings.py` 6 passed: a dict store round trip, threshold
clamping, the real settings store round trip, the bar opens and closes from
the footer button, a chip click toggles one option and persists it while the
theme JSON stays byte identical and the revision and undo stack do not move,
and the threshold box persists. The 18 flags are application settings, so a
theme file never changes when someone changes their magnets.

## ITEM 3: Drag behavior (PASS)

In `StageSurface`:

- `_snap_lines(...)` is called once at press (`_begin_drag`,
  `_begin_group_drag`) and stored on the drag: `PERF` one pass, never per
  mouse move. Targets are the canvas, every visible container from the drawn
  boxes, and every visible group from the drawn padded box.
- Excluded: the dragged object, invisible containers, and for a group drag
  that group's members and its own boundary. A container can snap to its own
  group's boundary (tested).
- `_apply_snap(rect, drag)` adjusts the origin only, never W/H, and only for
  the axis that matched. `_clamp_position` runs after it, and a guide that the
  clamp invalidated is dropped (`_matches_still_true`).
- Alt: `_alt_held` comes from the key event and the mouse modifiers;
  `keyPressEvent`/`keyReleaseEvent` re-solve the last position at once, so
  pressing Alt mid-drag releases without waiting for a mouse move.
- The commit path is untouched: release still emits the same delta/rect, and
  the workspace still writes one document entry.

`tests/test_snap_drag.py` (move part): a drag near a container edge lands
exactly on it, a drag far from every line does not, Alt mid-drag releases,
the number boxes show the snapped X/Y, a canvas center snap works, a
container snaps to its group boundary, a group drag ignores its own members
and boundary, and the magnet holds until the pointer leaves the threshold.
All driven by real QTest mouse and key events.

Multi-selection: the Stage has none (one container, one group), so the
combined-rect rule is not implemented; see KOSHER DECIDES.

## ITEM 4: Guides (PASS)

`_paint_snap_guides` draws a 1 px cosmetic line per active match along the
target line, spanning the union of the dragged box and the target box. It is
painted on the editing overlay only: nothing reaches the renderer, the
preview render, the exported output or the theme. It disappears the instant
Alt or the drag ends because it reads the drag's own match list.

`tests/test_snap_drag.py::test_a_guide_is_painted_only_while_the_snap_holds`
counts guide-coloured pixels on the rendered overlay: zero before, more than
zero while snapped, zero under Alt, more than zero after Alt is released, zero
after release.

## ITEM 5: Resize handles (PASS)

While one of the eight boundary handles moves, only the moving edge (one per
axis, two for a corner) snaps. `_snap_edge_move` corrects `move_x`/`move_y`
before `resize_with_pin`, so the pin rules and the min/max size clamp stay
authoritative; the opposite edges behave exactly as they did. Nominal W/H
change here, which is allowed: a boundary handle is one of the two legitimate
size sources. Alt disables it.

There is no keep-ratio parameter in `resize_with_pin`, so there is no
keep-ratio behavior to disturb. Autosize is untouched by the snap itself (the
snap only shifts the pointer delta); `tests/test_polish_autosize_characterization.py`
12 passed as a regression.

`tests/test_snap_drag.py`: the west handle meets a container edge while the
east edge stays and the width follows; Alt mid-resize releases the edge.

## ITEM 6: Undo and history (PASS)

A snapped drag is still one commit, so one history entry with the final
snapped position. `tests/test_snap_drag.py::test_a_snapped_drag_is_one_undo_step`
drives the drag, then real Ctrl+Z and Ctrl+Shift+Z: the pre-drag position is
restored, then the snapped one, and exactly one entry was added. Snap setting
changes add none (tested in `test_snap_settings.py`).

## ITEM 7: Visual check (numeric PASS, strips not viewed)

`tools/snap_visual_check.py` drives the real Stage at zoom 0.5 with QTest
events and measures the rendered overlay. Strips are in
`docs/screenshots/snap_check/` with `agent_viewed: false` sidecars: this
deployment cannot report image content, so I did not view them.

| Scenario | Guide bbox x | Target line px | Delta | Ring centre vs box | Stored vs target |
|---|---|---|---|---|---|
| Canvas center | 479 | 480.0 | -1 | 480.0 vs 480.0 | 885 vs 885 |
| Container left | 449 | 450.0 | -1 | 487.5 vs 487.5 | 900 vs 900 |
| Group left | 299 | 300.0 | -1 | 337.5 vs 337.5 | 600 vs 600 |
| Alt held | 449 (before Alt) | 450.0 | -1 | 482.5 vs 482.5 (released) | 890 vs 900 (released) |

16 of 16 checks pass. The guide measures 1 px left of the exact coordinate
because a 1 px cosmetic pen is centred on it and the bbox takes the left
column; that is within the 1 px tolerance. The guide is present during each
snapped drag and absent after release, and Alt removes it before release.
The ring bbox includes the 8 px handles; its centre is the box centre, which
is why the ring row compares centres.

## Commits

Branch `s14/snap`, never pushed.

| Commit | Item |
|---|---|
| `d9abd35` | 1: the pure snap engine + tests |
| `3e57078` | 2: settings, defaults and the Snap bar + tests |
| `092f501` | 3: drag integration + tests |
| `b60cd83` | 4: guides + test |
| `63b0d57` | 5: boundary handle snapping + tests |
| `7d07664` | 6: snapped drag is one undo step |
| (this one) | 0/7: audit, tool, strips, measurements, report |

## 18-option table

Every row is one parametrized case of
`tests/test_snapping.py::test_each_option_alone_snaps_only_its_own_line`:
with only that option on, the dragged rect snaps to that line; with the
target off, it stays.

| Target | Line | On | Off |
|---|---|---|---|
| Canvas | left | PASS | PASS |
| Canvas | right | PASS | PASS |
| Canvas | horizontal center | PASS | PASS |
| Canvas | top | PASS | PASS |
| Canvas | bottom | PASS | PASS |
| Canvas | vertical center | PASS | PASS |
| Containers | left | PASS | PASS |
| Containers | right | PASS | PASS |
| Containers | horizontal center | PASS | PASS |
| Containers | top | PASS | PASS |
| Containers | bottom | PASS | PASS |
| Containers | vertical center | PASS | PASS |
| Groups | left | PASS | PASS |
| Groups | right | PASS | PASS |
| Groups | horizontal center | PASS | PASS |
| Groups | top | PASS | PASS |
| Groups | bottom | PASS | PASS |
| Groups | vertical center | PASS | PASS |

## Test results per file

Run one file at a time (`QT_QPA_PLATFORM=offscreen`).

| File | Result |
|---|---|
| `tests/test_snapping.py` | 28 passed |
| `tests/test_snap_settings.py` | 6 passed |
| `tests/test_snap_drag.py` | 12 passed |
| `tests/test_group_branch_drag.py` | 5 passed (its setup now turns snap off: it measures the raw pointer delta) |
| `tests/test_undo_gestures.py` | 15 passed |
| `tests/test_s10_group_growth.py` | 10 passed |
| `tests/test_group_ties.py` | 30 passed |
| `tests/test_group_tie_anchors.py` | 7 passed |
| `tests/test_polish_group_tie_lasso.py` | 7 passed |
| `tests/test_relative_position.py` | 15 passed |
| `tests/test_nominal_geometry.py` | 14 passed |
| `tests/test_polish_autosize_characterization.py` | 12 passed |
| `tests/test_theme_designer_group_align.py` | 38 passed, 1 known pre-existing failure |
| `tests/test_theme_designer_position.py` | 62 passed, 1 known pre-existing failure |
| `tests/test_theme_designer_stage.py` | 24 passed, 3 known pre-existing failures |

## Performance

`_update_drag` on a 12-line candidate set, 300 calls, median: 0.686 ms with
snap off, 0.677 ms with snap on. No measurable cost; candidates are collected
once at press. Recorded in `docs/PERF_LOG.md`.

## KOSHER DECIDES

1. **Branch base.** The prompt says "from the tip of the accepted s13/undo".
   I branched from the tip of the accepted lineage instead:
   `polish/group-tie-anchors`, which contains `s13/undo` plus the accepted
   `group-branch-drag` and `group-tie-anchors` polish. Branching at
   `07aee01` would have dropped the accepted group-drag delta fix that the
   snap press path plugs into. If a clean `s13/undo` base is wanted, the
   branch can be rebased.
2. **Multi-selection does not exist** in the Stage, so "snap the combined
   rect of the selection" is not implemented. If multi-selection lands
   later, the call site is `_snap_lines` plus the drag rect.
3. **Full-canvas fill boxes are not snap targets.** Their lines coincide
   with the canvas lines, so they would only duplicate them. Hidden
   containers and hidden groups are excluded as the prompt says.
4. **Hysteresis is the nearest-within-threshold rule itself**, with no extra
   state: while the raw position is within the threshold the line keeps
   winning; past it, the pointer is free. Tested in
   `test_the_snap_holds_until_the_pointer_leaves_the_threshold`.
5. **`tests/test_group_branch_drag.py` now turns snap off in its setup.**
   It measures the raw pointer delta, and the offscreen Stage zoom is tiny,
   so the 8 screen px magnet covers a large design distance. The snap
   behavior has its own tests.
6. **The guide is 1 px left of the exact line coordinate** by pen geometry
   (see the visual table); within tolerance, not moved.

## NOT DONE

- The strips were not viewed: this deployment cannot report image content.
  All strip sidecars say `agent_viewed: false`; the numeric table is the
  evidence.
- A real Wayland window: the harness is offscreen Qt.
- Multi-selection snapping: no multi-selection exists.
