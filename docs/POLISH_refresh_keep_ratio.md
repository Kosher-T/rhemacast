# Refresh on parameter change and keep-ratio growth

Branch: `fix/refresh-and-keep-ratio` from `fix/group-ties` (`b775472`). No
push. No stash. No em dash. `SCHEMA_VERSION` stays 2. The Effects section is
not touched. Both renderer copies were edited with the same text and stay
byte-identical (only the preview wrapper differs); `node --check` passes on
both. `tools/visual_check.py` was present.

Handovers 3, 4 and 5 and the P1/P2/P3 reports were named in the prompt but are
not in the working tree; this report reads the repository docs and reports.

## Checklist

- [x] PART A ITEM 0 Audit (autosize toggle reproduced, parameter table)
- [x] PART A ITEM 1 Fix (shared edit-to-render path, cache key)
- [x] PART B ITEM 2 Audit keep-ratio
- [x] PART B ITEM 3 Fix keep-ratio (consistent rounding)
- [x] PART C Tests written first
- [x] PART D Visual check
- [x] Report and KOSHER DECIDES

## PART A: instant refresh

**Reproduced with a real click on the Autosize switch** (real preview, long
text in a 300x80 box):

| Reading | At HEAD | After the fix |
|---|---|---|
| Paint serial after one frame | 0 -> 1 (one paint happened) | 0 -> 1 |
| Rendered font | 60px, unchanged | 16px |
| Rendered text height | 216.5, unchanged | 14.4 |
| Min size after the toggle | **60px** (rewritten from Size) | 10px (unchanged) |
| First frame with a changed render | never, until Min size is edited | 0 |

**Root cause.** The switch-on handler in `property_editor._add_specs` wrote
two leaves in one revision: `blocks.text.autosize = True` **and**
`blocks.text.min_size = size`. The renderer did repaint (the serial advanced),
but `_fitPanelText` searches the font between `min_size` and `size`, and both
were 60, so no search could change anything. Editing Min size afterwards was
the first time the floor moved. The fit cache key was not the cause (it already
carries `textAutosize`); it was missing other measured text styles, so it was
completed too.

**What changed.**
- The switch writes only `autosize`. Min size keeps its own value.
- The fit cache key now also carries `max_lines` and the computed font family,
  weight, style, line height, letter spacing, word spacing, direction, text
  align, white space and word break, so no measured text style can be missing
  from the key.

**Commit:** `f4cfaff`.

**Parameter audit** (real widget edits, real preview; frames until the painted
output changes; 0 means the first paint after the edit):

| Parameter | Kind | Frames | Result |
|---|---|---|---|
| text autosize on / off | Switch | 0 / 0 | PASS |
| font_family | Dropdown | 0 | PASS |
| size | Number box | 0 | PASS |
| weight | Number box | 0 | PASS |
| line_height | Number box | 0 | PASS |
| color | Color field | 0 | PASS |
| style chips | Chip group | 0 | PASS |
| text align | Chip group | 0 | PASS |
| transform | Chip group | 0 | PASS |
| direction | Dropdown | 0 | PASS |
| max_lines | Number box | 0 | PASS |
| width | Number box | 0 | PASS |
| height | Number box | 0 | PASS |
| opacity | Number box | 0 | PASS |
| visible | Switch | 0 | PASS |
| Position X / Y | Number boxes (not bound widgets) | 0 | audited in P3b |

Every edit goes through one path (`ThemeDocument.changed` -> one
`_apply_to_previews` -> one JS paint), so the mechanism is shared; the table
samples every kind of control. The remaining specs of the 45-parameter matrix
were not each measured individually.

**Tests:** `tests/test_parameter_refresh.py` (12 passed): the real toggle on
and off changes the render on the first paint and keeps Min size, and ten
sampled parameters repaint.

## PART B: keep-ratio

**Audit of `_growBox("keep-ratio", W, H, maxW, maxH, needAt)`**, real code from
both renderer copies, 5000 random cases plus the case table in
`tests/test_keep_ratio_growth.py`:

| Case | Result | Ratio | Max |
|---|---|---|---|
| max unset (canvas limits) | grows by s | exact | respected |
| max width equals width | no growth | exact | respected |
| max height equals height | no growth | exact | respected |
| max width below nominal | nominal | exact | exceeded (kept) |
| max height below nominal | nominal | exact | exceeded (kept) |
| width reached first | s = maxW/W, height stops | exact | respected |
| height reached first | s = maxH/H, width stops | exact | respected |
| both reached together | s = both | exact | respected |
| text never needs growth | no growth | exact | respected |
| overflows even at max | s = limit, both stop | exact | respected |

No deviation was found in the scale factor: `s` is derived once, both sides
use it, the first max reached stops both, and a max below nominal returns
nominal (current behavior, kept as asked). The one deviation was **rounding**:
returning two independent floats lets an integer consumer round each side
separately, which drifts past 1 px on extreme ratios (reported per case by the
tool). The fix derives `s` once, rounds one side and computes the other from
the exact ratio, flooring the limiting side so a max is never exceeded.

`height-first` and `width-first` are unchanged: for the same need they still
return (400, 210) and (901, 100). Both Resize orders with keep-ratio are
covered by `tests/test_polish_autosize_characterization.py` (12 passed).

`auto_grow` parity: **the function does not exist anywhere in the tree**
(grep over Python and JS). Nothing to delete or match.

**Commit:** `f8679ab`.

**Tests:** `tests/test_keep_ratio_growth.py` (8 passed, both renderer copies).

## PART C: Tests

`tests/test_parameter_refresh.py` (12) and `tests/test_keep_ratio_growth.py`
(8). The refresh tests were written first: the autosize-on case failed at HEAD
(the render did not change), the other eleven passed and stay as guards.

## PART D: Visual check

`tools/refresh_keep_ratio_check.py`, built on `tools/visual_check.py`, real
Theme Designer and QtWebEngine, real Wayland window (`qt_platform: wayland`)
for the recorded run.

1. Autosize toggle, 60 Hz frames 0 to 9 and 30: the first changed frame is
   frame 0 for both on and off; nothing changes later without another edit.
   Strips `toggle_on_strip.png`, `toggle_off_strip.png`.
2. Fourteen parameters, each changed by a real widget edit and measured in the
   same table: every one is visible on frame 0 (see the table above).
3. Keep-ratio growth, measured rendered box:

| Case | Step 1 | Step 2 | Step 3 | Limit | Both stop |
|---|---|---|---|---|---|
| 3:1 (300x100, max 600x400) | 600x200 | 600x200 | ... | width at step 1 | yes, height stays 200 of 400 |
| 1:1 (200x200, max 500x500) | 351x351 | 432x432 | 500x500 | both at step 3 | yes |
| max width equals width (300x100, max 300x400) | 300x100 | 300x100 | ... | already there | yes |

Strips `ratio_3_1_growth_strip.png`, `ratio_1_1_growth_strip.png`,
`max_width_equals_width_growth_strip.png`.
4. Max width equals width: the rendered box is 300x100 for every text length.
5. Overlay frame versus rendered box at every step: all equal within 1 px (the
   overlay reads the renderer's own rects, so the agreement is exact here).
6. Idle 60 frames: paint 0, revision 0, overlay 0. `tools/s8_handtest.py`
   unchanged: 9 PASS and the pre-existing `Ctrl+Z after growth` FAIL (no
   document undo exists). `tools/autosize_table.py` unchanged:
   `ORDER ASSERTS PASS`.

Measurements: `docs/screenshots/refresh_keep_ratio/measurements.json`
(46 checks, 46 passed, 0 failed, `agent_viewed: false`).

## KOSHER DECIDES

1. **Turning text Autosize on no longer rewrites Min size.** What: the floor
   stays where the operator put it; a Size below Min is not clamped by the
   toggle (the existing clamp applies to the next Size or Min edit). Why it
   might be intended: the toggle must be visible, which capturing Size as the
   floor prevented. Why it might be a bug: while on, Size can read below Min.
   One-line change: clamp Size up to Min in the same revision instead. Left as
   is.
2. **A max below nominal keeps nominal, so the box exceeds the max.** What:
   `_growBox` never shrinks and `limit = max(1, min(...))`. Kept as the prompt
   asks. One-line change: clamp to the max. Left unchanged.
3. **Position X/Y are not bound widgets.** The audit table lists them through
   the P3b report instead.

## Report

| Item | Result |
|---|---|
| A audit | PASS (toggle reproduced, root cause, parameter table) |
| A fix | PASS (`f4cfaff`) |
| B audit | PASS (no scale deviation; rounding reported) |
| B fix | PASS (`f8679ab`) |
| C tests | PASS (20 new tests) |
| D visual | PASS (46 of 46 checks, real Wayland window) |

### Visuals only measured, never viewed (`agent_viewed: false`)

- `toggle_on_strip.png`, `toggle_off_strip.png`;
- `ratio_3_1_growth_strip.png`, `ratio_1_1_growth_strip.png`,
  `max_width_equals_width_growth_strip.png`;
- the two autosize-table screenshots written by the unchanged tool
  (`docs/screenshots/s4a1/font_first_400.png`,
  `container_first_400.png`).
