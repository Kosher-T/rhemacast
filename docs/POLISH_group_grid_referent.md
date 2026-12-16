# Group grid referent: the grid is a placement control

Branch: `fix/group-grid-referent` from `fix/container-grid-position`
(`fa7b200`). No push. No stash. No em dash. `SCHEMA_VERSION` stays 2. Effects
untouched. Both renderer copies byte-identical. `tools/visual_check.py` exists.

Handovers 3, 4 and 5 and the P1, P2, P3 and P3b reports were named in the
prompt but are not in the working tree; this report reads the repository docs
and the P3b report (`docs/POLISH_container_grid_position.md`).

## ITEM 0: Audit of P3b and the oracle

### Every hunk of `git diff fix/group-ties..fix/container-grid-position`

| File | Function | Changed | Containers / groups / both | Comment | Class |
|---|---|---|---|---|---|
| `ui/widgets/theme_designer/property_editor.py` | `_sync_position` | Grid value falls back to `canvas.anchor` when no aligned point is stored | containers (the group override has its own path) | added: "The grid always shows the point X/Y name..." | C (unclear: it changes the free-pin display from the oracle's empty cell) |
| `ui/widgets/theme_designer/property_editor.py` | `_on_position_align` | Grid click now calls `_write_position(preserve=True)` instead of placing the box | containers | edited: the P2-rule comment replaces "Offsets start at zero..." | B (wrong premise: a placement grid is not a reinterpretation control) |
| `tests/test_theme_designer_position.py` | `_scene` helper | New helper | containers | none | B (supports the wrong premise) |
| `tests/test_theme_designer_position.py` | `test_editing_x_keeps_the_anchor_and_a_grid_click_keeps_the_rect` | Renamed and asserts the rect is kept and offsets are not zeroed | containers | added: "P3b: the grid changes which point X/Y name..." | B |
| `tests/test_theme_designer_position.py` | `test_the_grid_names_both_points_and_keeps_the_rect` | Rewritten from the Point control to the grid | containers | edited | B |

No hunk touched groups or both. The rest of the diff is new files only:
`docs/POLISH_container_grid_position.md`, `tools/container_grid_check.py`,
`tests/test_container_grid_position.py` and their screenshots, with no change
to running code.

### Oracle

`fix/group-ties` in the worktree `/tmp/opencode/oracle`, then the P3b tip.
Real `QTest` clicks on the nine cells, 81 transitions on one free 300x200
container at (400,300), recording the highlighted cell, the stored referent
(`canvas.aligned`/`anchor`), the rect and the X/Y fields.

| Reading across the 81 transitions | Oracle | P3b tip |
|---|---|---|
| Highlighted cell | clicked cell | identical |
| Stored referent | clicked cell | identical |
| Container rect | placed at the cell | unchanged from (400,300) in all 81 |
| X and Y | 0 offsets | solved offsets (e.g. -410, 300) |

81 of 81 rows differ in rect, x, y and the fields. Nothing else differs.

### REGRESSION (listed, not fixed in ITEM 0)

1. **The container grid no longer places the container.** `_on_position_align`
   preserves the rect instead of putting the box point on the clicked cell.
   Kosher called container behavior perfect. Restored in ITEM 3.
2. **A free pin now shows a highlighted cell.** `_sync_position` falls back to
   `canvas.anchor`; the oracle shows no cell. Restored in ITEM 3.

### Duplication found

- `_on_position_align` has two sinks: the container branch calls
  `_write_position`; the group branch calls `_write_group_box`, which repeats
  the canvas-to-origin arithmetic (`resolve_origin`) that the container path
  gets from the resolver.
- `_group_box_state` repeats the canvas derivation `_sync_position` does for
  containers (aligned detection, pin offsets), on a different subject.
- `_sync_position` has a group override after the container code, so the two
  subjects are handled in two places in one function.

The fix makes one grid handler build one canvas payload for either subject and
one placement sink, with the group's extra step (move its trunk) the only
difference.

## ITEM 1: Marked, not reverted

Commit `46c5aae`, comment only. The marked blocks are listed in
`docs/UNINTENDED_P3b.md`: `_on_position_align` (grid preserves), `_sync_position`
(free-pin highlight) and the two P3b test functions. Proof of no behavior
change: the diff against the P3b tip with comment lines removed is empty
(`git diff fa7b200 HEAD -- <files> | grep '^[+-]' | grep -v '^[+-][+-]' | grep -v '^[+-][[:space:]]*#'`),
and `tests/test_theme_designer_position.py` keeps its one pre-existing failure.

## ITEM 2: Reproduce and root cause

The group referent was **derived from the painted group box**
(`_group_box_state`), which the renderer reports one paint later. A click moved
the group immediately but the next sync still read the old painted box, so the
derived cell, and X/Y computed from it, described the previous click. When the
box did not land exactly on a cell (grown members), the derivation fell back to
a pin and X/Y showed the box origin instead of offsets.

Evidence: the sequence table below (real clicks) before the fix showed
`clicked top -> highlighted top_left`, `clicked right -> highlighted top`; the
81-transition table matched the cell one click late. Of the suspects: write
order is not it (one `set_many`), separate revisions is not it, a different
function is part of it (`_write_group_box` instead of the container path), and
the stale state is the painted box, not the panel.

## ITEM 3: Fix

Commit `b790b7d`. One grid handler for both subjects: it builds the same
referent payload (`aligned = anchor = cell`, `offsets`, `x = y = 0`) and then
places it. A container writes `position.canvas` (the P3b preserve premise is
removed; the fix wins over the marked block, and the comments are updated). A
group stores the referent at `groups.<trunk>.canvas` (a new schema-allowed key)
and moves its trunk by the delta, both in the same revision, so the group box
lands on the cell and members follow their ties. The painted-rect cache is
shifted optimistically by the move so the stored referent validates at once.
A legacy group position's canvas is carried over on migration.

For a tied group the Position section stays in Edge mode, so the grid is
hidden and X/Y are the tie offsets (current behavior preserved); if the grid is
invoked, the group box moves and the tie target is unchanged.

## ITEM 4: Tests

`tests/test_group_grid_referent.py`, 12 tests: the click sequence, the
container twin with identical bounds, 81 transitions for 2/3/4 members and a
partly off-canvas group, 100 cycles, W/H, save/load, one revision, the tied
group, and the container oracle guard. 7 failed at HEAD; 12 pass now.
`tests/test_container_grid_position.py` was rewritten to the oracle semantics
(12 passed) and `tests/test_theme_designer_position.py` back to placement
(62 passed, 1 pre-existing).

## ITEM 5: Visual check

`tools/group_grid_referent_check.py`, built on `tools/visual_check.py`, real
Theme Designer and QtWebEngine, real Wayland window (`qt_platform: wayland`).

Sequence a, b, c, group and container side by side (pixels):

| Subject | Clicked | Drawn highlight | Referent | Boundary (x, y, w, h) | Referent px | Cell px | X, Y |
|---|---|---|---|---|---|---|---|
| group | top_left | top_left | top_left | (-0.75, -0.75, 106.5, 30.5) | (-0.75, -0.75) | (0, 0) | 0, 0 |
| group | top | top | top | (129.25, -0.75, 105.94, 30.5) | (182.22, -0.75) | (182.5, 0) | 0, 0 |
| group | right | right | right | (258.25, 87.25, 106.5, 30.5) | (364.75, 102.5) | (365, 102.66) | 0, 0 |
| container | top_left | top_left | top_left | (0.75, 0.75, 98.5, 51.5) | (0.75, 0.75) | (0, 0) | 0, 0 |
| container | top | top | top | (130.75, 0.75, 103.5, 51.5) | (182.5, 0.75) | (182.5, 0) | 0, 0 |
| container | right | right | right | (265.75, 74.75, 98.5, 56.5) | (364.25, 103.0) | (365, 102.66) | 0, 0 |

- 81 transitions: every destination referent equals the clicked cell and the
  boundary's referent point is on the cell within 1 px.
- Cell rectangles: 9 of 9 measured equal the drawn rects, and a click at each
  centre selects it.
- Live click at 60/30 Hz: highlight and referent are the clicked cell on the
  next paint (`live_click_60hz_strip.png`, `live_click_30hz_strip.png`).
- Strips: `sequence_group.png`, `sequence_container.png`. Panel after each
  click: `panel_group_{top_left,top,right}.png`,
  `panel_container_{top_left,top,right}.png`.
- Idle 60 frames: paint 0, revision 0, overlay 0. `tools/s8_handtest.py`
  unchanged: 9 PASS and the pre-existing `Ctrl+Z after growth` FAIL.
  `tools/autosize_table.py` unchanged: `ORDER ASSERTS PASS`.
- Measurements: `docs/screenshots/group_grid_referent/measurements.json`
  (99 checks, 99 passed, `agent_viewed: false`).

## KOSHER DECIDES

1. **The group referent is stored at `groups.<trunk>.canvas`.** What: a new
   schema-allowed key beside the group style, not a position (the group is
   still placed by its trunk). Why it might be intended: a derived box has no
   other place to keep which virtual point X/Y name. Why it might be a bug:
   it is group state again. One-line change: derive it every time and drop the
   key. Left as is.
2. **A tied group keeps the Edge panel.** What: the grid is hidden and X/Y are
   the tie offsets, as before. Why it might be intended: the tie owns the
   placement. Why it might be a bug: the group box can still be aligned. One-
   line change: show the grid in Edge mode too. Left unchanged.
3. **The container grid places, it never preserves.** The P3b preserve premise
   is removed; the marked tests now pin placement again.

## Report

| Item | Result |
|---|---|
| 0 Audit | PASS (hunk table, classifications, oracle, REGRESSION, duplication) |
| 1 Marks | PASS (`46c5aae`, comment only, proven) |
| 2 Reproduce | PASS (root cause with the sequence evidence) |
| 3 Fix | PASS (`b790b7d`) |
| 4 Tests | PASS (7 failed at HEAD, 12 passed) |
| 5 Visual | PASS (99 of 99 checks, real Wayland window) |

### Visuals only measured, never viewed (`agent_viewed: false`)

`sequence_group.png`, `sequence_container.png`, `live_click_60hz_strip.png`,
`live_click_30hz_strip.png`, the six panel screenshots, and the two autosize
table screenshots written by the unchanged tool.
