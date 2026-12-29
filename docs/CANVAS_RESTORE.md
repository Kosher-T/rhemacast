# Canvas restore: Phase 1 reproduction and location

Branch: `fix/canvas-restore` from `cat15/content-aware-transition`
(82f6d17). AN12 good tip used for comparison: `3916d99`
(`an12/typewriter-slide-wide`). All probes ran on copies of the
operator template (`verse` trunk, `reference` tied to `verse`,
`translation` tied to `reference`); `themes/template.json` was never
edited. Probes live outside the tree; old versions ran in git
worktrees, never stash or reset.

## Symptoms reproduced

Designer (real tab, real preview), template copy, sample switch
medium -> longest, canvas box rects:

| Version | verse painted | reference painted | translation painted |
|---|---|---|---|
| AN12 tip 3916d99 | 1800x850 at (60, 166.79) | 223x65 at (1510.87, 63.21) | 90.22x53 at (1769.78, 69.21) |
| AN13 schema e76b857 | identical to AN12 | identical | identical |
| AN14 dormant 339179a | identical to AN12 | identical | identical |
| AN14 sample lib 4629a2b | 1800x664 at (60, 259.79) | 750x70 at (983.87, 151.21) | 400x53 at (1769.78, 159.71) |
| HEAD 82f6d17 | identical to 4629a2b | identical | identical |

Stored positions never change on a sample switch at any version.
Nominal scene rects are identical at every version. External renderer
rects (short vs long scripture) are identical at every version and do
not move between contents. Trunk drag by (+120, +60) screen px at
zoom 0.5 writes the same stored pin delta (+240, +120) and no size
write at AN12 and HEAD; branch stored data is untouched by drags at
both. Reload reproduces nominal rects exactly at both.

## First bad commit (bisect on the Designer symptom)

`4629a2b` "feat(AN14): add Theme Designer sample content library".
It is the first commit where the painted boxes diverge from AN12;
the commit before it (339179a, AN14 dormant store) matches AN12
exactly, and HEAD still matches 4629a2b. AN13 commits (e76b857
schema v3, 9001ea7, 1914b03, f149783) show no divergence.

Root cause: `ui/theme_kit/sample_content.json` per-pool sample texts
plus `ui/widgets/theme_preview.py` `payload_fields()` use. At AN12
the Designer samples were `SAMPLE_VERSES` in `theme_preview.py`:
reference texts were short in every selection (JOHN 11:35 /
MATTHEW 3:11 / ESTHER 8:9) and translation was always "KJV". The
library's medium/long texts ("1 CORINTHIANS 13:4-7" painted 459 wide
at the default medium selection, "THE EPISTLE OF PAUL THE APOSTLE TO
THE ROMANS 8:38-39" hitting the 750 max width, "KING JAMES VERSION"
hitting the 400 max width) grow the painted reference and translation
boxes, and their tied neighbours follow the grown target points. The
tie arithmetic itself is unchanged and correct in both versions:
branch offsets from the trunk target point are preserved on the
painted rects at every version probed.

## The older mechanism (AN12 also "fails" the strict reading)

AN12 also moves painted boxes on content change: the AN12 longest
sample already paints verse at its 1800x850 max clamps. That is the
S8 painted-overlay design (`9bd782e` "S8: painted rects reach the
overlay after the paint", with `bbef99c` S10 group frames), present
in AN12 and kept at HEAD: the Designer overlay paints the renderer's
grown rects so the canvas matches OBS, while stored values are never
written from them (`container_workspace.py` `_boxes`/`_on_grown_rects`).
Per the restore prompt's instruction this is recorded plainly: the
strict "content change moves nothing on canvas" behaviour last held
before 9bd782e, and restoring that would remove the S8/S10 painted
overlay and break the Designer/external rect parity Phase 4
requires. Not restored here; filed as a KOSHER-DECIDES item.

## Changes since AN12 touching geometry, ties, groups, drag, resize,
## growth, overlay or schema

Full range is 17 commits (`3916d99..HEAD`):

- `e76b857` AN13 schema v3 (`core/theme_schema.py`,
  `core/theme_migrate.py`): `migrate_v2_to_v3` is additive
  (deepcopy, `schema_version` 3, `animation_scope` default
  container). Verified: normalize output positions identical to AN12.
- `9001ea7` AN13 slide wiring: `display/display.js` animation
  targets only (slide target collection). No scene/tie change.
- `1914b03` AN13 Designer scope toggle: animation panel only.
- `f149783` AN13 tests/docs.
- `339179a` AN14 dormant store (`core/theme_schema.py`): inactive
  scope animations move to a dormant store. Verified: positions
  identical to AN12.
- `e411e16` AN14 sequencer: display.js animation sequencing;
  `_paintDisplay` split out of `_renderDisplay` (no geometry change
  in diff; probe-verified identical).
- `4629a2b` AN14 sample library: `sample_content.json/.py`,
  `theme_preview.py` payload fields. FIRST BAD (see above).
- `5eeb39b`, `0d26a1c`, `1b0414e` AN14 Play All rebuild/proof and
  slide-fade removal: preview animation paths only.
- `54bc79a`, `e0f4703` FIX14 gateways: `core/gateways.py` routing;
  no geometry.
- `95a5a58`, `55f9b91`, `4ce7e54`, `4bae63b`, `82f6d17` CAT15:
  content-aware transition setting, Deck steps removal; display.js
  animation hunks only.
- HOTKEY (`929cb3e`, `2a40ee4` on `hotkey/out-in-toggle`): not an
  ancestor of HEAD or of the AN12 tip. Not confirmed in this line.
- Untouched AN12..HEAD: `container_geometry.py`, `stage_view.py`,
  `container_workspace.py`, `document.py`, `container_canvas.py`,
  `snapping.py` (zero diff). Renderer scene/tie/growth code also
  shows no diff hunks in `display/display.js` or its mirror.

Earlier fix branches merged before AN12 (fix/nominal-geometry,
fix/relative-position, fix/group-ties, fix/refresh-and-keep-ratio)
are ancestors of both tips and were not modified.

## Theme data damage check

- Normalize (AN12 and HEAD) on copies of the operator template and
  `scripture_comm.json`: stored widths/heights never change; the
  only position diffs are added default keys (`anchor`, legacy `d`)
  with every authored value preserved. No warnings.
- Schema v3 migration: additive only (see e76b857 above). Saved
  themes keep schema_version 2 on disk until a save writes v3;
  positions survive that save (normalize-verified).
- The working-tree `themes/template.json` differs from the committed
  one because it is the operator's own working theme (verse /
  reference / translation tie chain), not committed code output.
  Its stored positions are internally consistent and survive
  normalize, drag and reload unchanged in probes.
- Damaged theme files: none confirmed. Nothing was repaired.

## Phase 2 locks

`tests/test_canvas_restore_geometry.py` (fixture
`tests/fixtures/canvas_restore_theme.json`, a copy of the operator
containers): at HEAD the sample-text pins and the painted golden pin
fail, the stored-geometry, drag, resize and reload locks pass. On
the AN12 worktree the painted golden pin and locks pass; the sample
tests cannot run there (the library module does not exist yet),
which is the expected pre-library state.
