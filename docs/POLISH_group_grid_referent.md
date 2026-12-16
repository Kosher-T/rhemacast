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
