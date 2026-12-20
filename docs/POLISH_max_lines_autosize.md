# POLISH: max lines and autosize

Branch `polish/max-lines-autosize`, from `a4/autosize-all-types`. Never
pushed, never stashed. No em dash.

## Target

`blocks.text.max_lines` and autosize interact badly: once Max lines is set,
the container stays at its nominal size and the font at its biggest, so the
clamped lines are cramped and the content is cropped even though the box
could grow or the font could shrink first. The operator wants autosize to
run first (grow the container, shrink the font), and Max lines to crop only
at the end.

Out of scope: the autosize parameters themselves.

## Behavior inventory

| # | Behavior | Evidence | Class |
|---|---|---|---|
| 1 | `max_lines` is an int 1 to 20 or null on `blocks.text`, editable in the Designer | `core/theme_schema.py:127`, `:1935-1943`; `ui/widgets/theme_designer/property_editor.py:605` | FEATURE |
| 2 | Rendering clamps to N lines with `-webkit-box`, `-webkit-line-clamp`, `overflow: hidden` | `display/display.js:1515-1521` (mirror in `ui/widgets/display_view.py`) | FEATURE |
| 3 | With `max_lines` set, the fit caps the font at the authored size | `display/display.js:2235-2239` | FEATURE, documented |
| 4 | With `max_lines` set, container growth is skipped | `display/display.js:2264` | FEATURE, documented |
| 5 | Docs: "max_lines disables growth" | `docs/theme_file_reference.md:909`, `:1223` | FEATURE |
| 6 | A characterization test pins font 60, height 150 for max_lines=2 with 400 chars | `tests/test_polish_autosize_characterization.py:196-201` | FEATURE |
| 7 | The operator now wants 3 and 4 reversed: autosize first, crop last | this prompt's TARGET | CHANGE REQUESTED |

No BUG is claimed. The current behavior is a documented FEATURE that the
operator has asked to change. The change is limited to the ordering: the
autosize parameters (min, max, orders, keep ratio) are untouched.

## Plan

- [x] Phase 0 branch + this file
- [x] Phase 1 inventory (in this file)
- [x] Phase 2 new characterization and desired-behavior tests
- [x] Phase 3 baseline numbers
- [x] Phase 4 root cause
- [x] Phase 5 fix, one commit
- [x] Phase 6 stress (determinism 3 of 3, RSS)
- [x] Phase 7 verify (partial, see report)

## Baseline and after (600 x 150 box, max 600 x 300, size 60, min 20, 400 chars, max_lines 2)

| Case | Before (font, height) | After (font, height) |
|---|---|---|
| font-first | 60, 150 | 20, 168 |
| container-first | 60, 150 | 26, 300 |
| max height 120 | 60, 150 | 20, 120 |
| max_lines 1 | 60, 150 | 20, 168 |

The clamp is still 2 (or 1), and the visible clamped height is 2 lines at
the final font (48 px at font 20). Nominal W/H never move (600, 150).

## Root cause

`_fitPanelText` (`display/display.js:2235-2239` before the fix) capped the
font at the authored size when `max_lines` was set, and `:2264` skipped the
container growth path. The `-webkit-line-clamp` applied in `_makeContentEl`
(`:1515-1521`) caps the measured height, so the remaining font-only path
always saw a fitting block. The clamp was an input to the fit instead of its
output.

## The change

Lift the four clamp styles while fitting (`_liftLinesClamp`), run the
unchanged autosize path (growth and font shrink, both orders, keep ratio),
then restore them (`_restoreLinesClamp`). No autosize parameter changed.

## Feature map

| Function | File:line | WHAT |
|---|---|---|
| `_liftLinesClamp` | `display/display.js:1709` | Remove the max lines crop for the duration of a fit |
| `_restoreLinesClamp` | `display/display.js:1728` | Put the crop back exactly as it was |
| `_fitPanelText` | `display/display.js:2252` | Fit the whole text, then let max lines crop |

The embedded copy in `ui/widgets/display_view.py` carries the same
functions and comments.

## Verify

- `tests/test_polish_max_lines_autosize.py` 10 passed, 3 of 3 runs.
- `tests/test_a4_autosize_types.py` 12 passed.
- `tests/test_display_js.py` 103 passed, 2 pre-existing.
- `tests/test_s4a1_height_growth.py` 1 passed, 6 pre-existing (same at base).
- `tests/test_polish_autosize_characterization.py` 6 passed, 6 pre-existing
  (the same 6 fail at base; its max-lines row reads font None since A2, so it
  cannot disagree with the new numbers).
- Peak RSS of the max-lines test run: 206856 KiB.
- Frame tables and strips: not done. This deployment cannot report image
  content, and the visual frames are not viewable. Marked not confirmed
  visually.

## KOSHER DECIDES

1. What Max lines means once autosize runs first: the clamp still hides lines
   beyond N after the box has grown for all of them, so a box may be big for
   content the operator never sees. One-line change to alter it: clamp the
   measurement to N lines again (the old `max_lines == null` guard).
2. The characterization test `test_char_max_lines_and_keep_ratio_limits`
   pins the old numbers and must change. Justification: the TARGET asks for
   the opposite behavior; it is updated with the new numbers and a pointer to
   this file.
