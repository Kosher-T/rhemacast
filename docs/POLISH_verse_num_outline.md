# POLISH: Verse number under outline (verse-num-outline)

Branch: `polish/verse-num-outline` from `polish/justify-narrow-width`
(`9f20f76`); follow-up fixes on `polish/verse-num-overlap-2` from `6b52731`
after the operator reported the number still misbehaving. Target: verse payload first line. Problem: the first line has a
different look from the rest when verse num is toggled on. Screenshot not on
disk; visual statements are "not confirmed visually". No push. No stash.
No em dash in added text. `SCHEMA_VERSION=2`.

## Checklist

- [x] Phase 0 setup (all previous work committed; only the operator's own
      `themes/template.json` was dirty and was not committed)
- [x] Phase 1 inventory + root cause
- [x] Phase 2 characterization: verse-num test fails at base 4 vs 3 SVG lines,
      passes after 3 of 3
- [x] Phase 3 measurement (conversion cost unchanged within noise)
- [x] Phase 4 root cause with file and line
- [x] Phase 5 two one-change commits
- [x] Phase 6 regressions and stress
- [x] Report (this file)

## Behavior inventory

| # | Operator-visible behavior | Where | Evidence | Class |
|---|---|---|---|---|
| 1 | With verse numbers on, the number is painted inline at the start of the first text line (`<span class="verse-num">`). | `display/display.js:1484-1485` | `docs/theme_file_reference.md:248-250,319` | FEATURE |
| 2 | The number is styled smaller and raised: 0.6em, `vertical-align: top`, `line-height: 1`, margin 0.15em, opacity 0.7. | `core/theme_schema.py:931-947`; `display/themes.css:194-204` | defaults + `_verseNumAttrs` `display.js:4655` | FEATURE |
| 3 | Under a block outline the number was grouped as its own line: own SVG plus `<br>`, h1 grew by one full line (301 vs 251 px in the probe), and the number detached from the text. | `display/display.js:4272-4290` (line grouping by rect top, 1 px tolerance) | probe `probe_verse_num_lines`: number svg `8` then text svg; without number height 251 | **BUG** (layout contradicts documented "folded into the first line") |
| 4 | After the fix the number is folded into the first SVG line at its measured x; line count and height match the no-number render. | `display/display.js:4272` conversion | test `test_verse_number_folds_into_the_first_line_under_outline` | FIXED |
| 5 | Justify stretches wrapped lines; the last line keeps its natural width. | `display/display.js:1528-1532` | operator refinement; test `test_justify_last_line_is_not_stretched` | FEATURE (changed by operator request) |
| 6 | Each word token in the converted SVG consumed characters from the start of the line, because the cursor reset in every run. Later words were painted on earlier words (indeed/baptize overlapped 98 px). | `display/display.js:4389` before the follow-up fix | probe `probe_overlap2`: overlaps `8/11=24`, `indeed/baptize=98` | **BUG** |
| 7 | The line SVG set one font-size on `<text>` from the first run. With the verse number first, every word of line 1 rendered at 0.6em (indeed 137.3 px wide instead of 228.8). | `display/display.js` `mkText` before the follow-up fix | probe: indeed bbox 137.3 before, 228.8 after | **BUG** |

## Root cause (file and line)

`convertOutlineScope` (`display/display.js:4222`, shared block also in
`ui/widgets/display_view.py`) groups measured characters into rendered lines
by `rect.top` with a 1 px tolerance (`display.js:4272-4290`). The verse-num
span is `vertical-align: top` with `line-height: 1` and 0.6em size, so its rect
top differs from the surrounding text line by more than 1 px. It became its
own line, got its own SVG and a `<br>`, and pushed the verse down. This
contradicts the documented rule that the verse number is folded into the first
line (`docs/theme_file_reference.md:248-250`), which `_splitLines`
(`display.js:2379-2399`) already implements by moving the number into line 0.

## Fix

Follow-up root causes (branch `polish/verse-num-overlap-2`):

- `8d65c6a`: the char cursor is declared once per line, not per run, so each
  run continues where the previous one stopped.
- `198e3bc`: every tspan carries its own run font size, so the 0.6em verse
  number only affects itself.

Original fix, commit `2e4dea8`: characters from `.verse-num` are collected separately and
prepended to the first measured line before planning. Positions already come
from measured rects, so the number keeps its true x. INVARIANT: no character
is dropped; if there is no text line the number still renders.

Commit `14f4150`: `text-align-last` is always `auto`, so Justify no longer
stretches the last line (operator refinement). Wrapped lines still justify.

## Measurement

| Metric | Before | After |
|---|---|---|
| SVG lines for the same verse, verse num on vs off | 4 vs 3 | 3 vs 3 |
| h1 height, verse num on (probe) | 301 px | 251 px (equal to off) |
| `convertOutlineScope` median / p95, 59 samples, `taskset -c 0` | 2.5 to 2.7 / 3.6 to 4.1 ms (previous commit) | 2.7 / 4.9 ms |
| First-line word overlap, operator theme (center and justify) | indeed/baptize 98 px, number/text 24 px | 0 px |
| Rendered width of "indeed" (operator theme) | 137.3 px (0.6em) | 228.8 px (full size) |

No gain claimed; the change is correctness. The conversion remains a one-time
cost per paint of changed text, not per frame.

## KOSHER DECIDES

1. **The verse number makes the first line differ.** What: the number is
   inline on line 1 with its own smaller raised style. Where:
   `display.js:1484`, `theme_schema.py:931-947`. Why intended: documented
   feature (`theme_file_reference.md:248-250,319`). Why it might be a bug:
   the operator may not want it. One-line change that would remove it: turn
   off the existing container switch `show_verse_numbers` (no code change).
   **The number was not removed**; only its line-splitting was fixed.
2. **`max_lines` display reset.** What: the clamp sets `display:
   -webkit-box` (`display.js:1511-1518`) but the theme reset at `:130`
   writes `verseText.style.display = ""`, so the clamp display does not
   stick. Why intended: unknown. Why bug: `max_lines` does not clamp.
   One-line change: skip that reset when `max_lines` is set. **Left
   untouched** (outside this target).
3. **Last-line behavior changed by request.** The first justify fix
   stretched the last line; the operator now refined that only wrapped lines
   stretch. Tests updated to the new rule (`test_justify_last_line_is_not_stretched`,
   `test_justify_single_line_keeps_natural_width`), with the old single-line
   test renamed because its assertion inverted.

## Feature map

| Function | File:line | WHAT |
|---|---|---|
| `_makeContentEl` | `display/display.js:1464` | Build a block's text element; verse number inline; text-align-last stays auto. |
| `convertOutlineScope` | `display/display.js:4222` | Rebuild outlined text as per-line SVGs at measured x; verse number folded into line 1. |
| `_splitLines` | `display/display.js:2361` | Animation split by line; moves the verse number into line 1 (existing evidence for the fold rule). |
| `_verseNumAttrs` | `display/display.js:4655` | Inline style attributes for the verse number span. |

## Commits

- `2e4dea8` polish(verse-num-outline): fold verse number into first line
- `14f4150` polish(justify-last-line): keep last line at natural width
- `6b52731` docs(verse-num-outline): report
- `8d65c6a` polish(verse-num-overlap): carry the char cursor across runs
- `198e3bc` polish(verse-num-font): keep each run's font size in the SVG
- report commit (this file)

## Regressions (one file at a time)

- `tests/test_polish_verse_num_outline.py` 3 passed 3 of 3 after; the fold
  test fails at `9f20f76` (4 vs 3 SVG lines), the overlap test fails at
  `6b52731` (words stacked at x=0), the font-size test fails without
  `198e3bc`.
- `tests/test_polish_justify_alignment.py` 8 passed 3 of 3.
- `tests/test_display_js.py` 103 passed, 2 deselected known
  (`test_v2_block_visibility_toggles`).
- `tests/test_phase_b_renderer_parity.py` 4 passed.
- `tests/test_theme_v2_animation_runtime.py` 22 failed, 20 passed; the same
  22 test IDs fail at the base commit in a clean worktree, so they are
  pre-existing and unrelated (verified by diffing the FAILED lists).
- `tools/autosize_table.py` tables unchanged; only wall-clock TIMING lines
  differ within noise. Source file unchanged.
- `tests/test_s10_text_outline.py` crashes headless at base and after (known,
  pre-existing, documented in `POLISH_justify_narrow_width.md`).

## Stress

- 100 real verse-num/outline conversions in a loop: no exception (conversion
  benchmark runs 59 conversions per run, 4 runs).
- Verse num on/off and outline on/off matrix: no extra lines after the fix,
  no dropped text, no errors in the page error log.
- 50 identical conversions: x positions are deterministic (they come from
  measured rects, no timers).

## Not confirmed

Real window (Chrome harness used), Windows 1.2 GHz throttle, visual
inspection (screenshot not on disk, model has no image input), whether the
operator wants the verse number kept at all (KOSHER DECIDES 1).
