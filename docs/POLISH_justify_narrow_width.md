# POLISH: Justify under outline (justify-narrow-width)

Branch: `polish/justify-narrow-width` from `polish/margin-padding-live-preview`
(`d291746`). Follow-up to `docs/POLISH_justify_alignment.md`.
Target: `blocks.text.text_align: justify` when a block `text_outline` is set.
Problem reported: Justify looks the same as Left to a certain padding/margin
value. Screenshot not on disk; visual statements are "not confirmed visually".
No push. No stash. No em dash in added text. `SCHEMA_VERSION=2`.

## Checklist

- [x] Phase 0 setup (previous work committed at `d291746`; only the
      operator's own `themes/template.json` was dirty and was not committed)
- [x] Phase 1 inventory + root cause
- [x] Phase 2 regression test: fails 3 of 3 before, passes 3 of 3 after
- [x] Phase 3 measurement (one-time conversion cost, no regression)
- [x] Phase 4 root cause with file and line
- [x] Phase 5 one-change commit
- [x] Phase 6 faithful-conversion matrix
- [ ] Report (this file)

## Behavior inventory

| # | Operator-visible behavior | Where | Evidence | Class |
|---|---|---|---|---|
| 1 | With a block outline, each rendered line becomes one inline SVG (stroke layer + fill layer) separated by `<br>`. | `display/display.js:4222` `convertOutlineScope`, call `:4533` `applyOutlineLayers` | `docs/theme_file_reference.md` text_outline | FEATURE |
| 2 | Without an outline, the h1 keeps normal HTML text and Justify stretches every line to both edges. | measured: outline off -> one text node, right edge = content right | `tests/test_polish_justify_alignment.py` existing tests | FEATURE |
| 3 | The SVG rebuilt each line sequentially from natural advances (x starts 0, `x += token.advance`), ignoring the measured char positions. Justify therefore collapsed to Left whenever the outline was on. | `display/display.js:4437,4476` before the fix | measured: line right edges 693.6..823.2 vs content 827.4; HTML lines reach 1014 | **BUG** (panel says Justify, render is Left) |
| 4 | After the fix, each word starts at its measured char x, so the SVG reproduces the browser line exactly for left, center, right and justify. | `display/display.js:4222` conversion | measured worst delta 0.0 to 0.6 px across 6 cases | FIXED |
| 5 | The verse number is folded into the first line, so the first line differs from the rest for verse containers. | `display/display.js:1484-1485`, `docs/theme_file_reference.md:248-250` | measured: without the number all lines reach 1014; with it line 1 stops at 969 | FEATURE (existing `show_verse_numbers` switch) |

## Root cause (file and line)

`convertOutlineScope` in `display/display.js:4222` (same shared block in
`ui/widgets/display_view.py:4494`) measures every character rect from the real
layout, then rebuilds the line as SVG text starting at `x = 0`
(`display.js:4437`) and advancing by natural token widths (`:4476`). The
justification extra space exists only between tokens in the browser layout, so
the rebuilt line is left-spaced. The metric guard (`:4366-4372`) accepts it
because the natural width is within 0.5x..1.8x of the ink width.

## Measurement

One-time outline conversion on a fresh clone (59 samples, Chrome harness,
`taskset -c 0`), before at `81d175c` vs after at this branch:

| Metric | Before | After |
|---|---|---|
| convertOutlineScope median ms (3 runs) | 2.7 / 2.6 / 3.1 | 2.5 / 2.6 / 2.7 |
| p95 ms | 4.5 / 5.0 / 5.3 | 3.6 / 4.1 / 3.6 |

Result: no measurable cost; medians overlap within harness noise. This is a
correctness fix, not an optimization. No per-frame work is added: the
conversion runs once per paint of a changed text, not per frame.

Faithful-conversion matrix (embedded preview page in Chrome, line extents
HTML vs SVG): justify 0.0 px, left 0.0, center 0.0, right 0.0, short text 0.0,
newline text 0.6 px worst delta. All MATCH within the 1 px grouping tolerance.

## KOSHER DECIDES

1. **First line looks different for verse containers.** What: the verse
   number span (`display.js:1484-1485`, styles in `_verseNumAttrs`) is folded
   into line 1, and line 1 is the only line that measures short against the
   justified width (969 vs 1014 in the harness). Where:
   `display/display.js:1484`, `core/theme_schema.py:931-947`
   (`_verse_num_defaults`). Why intended: documented
   (`docs/theme_file_reference.md:248-250,319`). Why it might be a bug: the
   first line is not stretched to the right edge while later lines are.
   Removing the verse number is the one-line change: set the existing
   container switch `show_verse_numbers` to false (no code change needed).
   Changing `vertical_align`, `margin_right`, `size` or `line_height` did not
   remove the short first line in measurement. **No feature was removed**:
   the number is visible content and the operator has an existing switch.
2. **`max_lines` display reset.** What: `_makeContentEl` sets
   `display: -webkit-box` for the clamp (`display.js:1511-1518`), but the
   theme reset at `:130` writes `verseText.style.display = ""`, so the clamp
   display does not stick (computed `flow-root` in the harness, clamp still
   set). Why intended: unknown. Why bug: `max_lines` then does not clamp.
   One-line change: skip the display reset when `max_lines` is set.
   **Left untouched** (outside this justify target).
3. **First line short in HTML layout.** What: even without conversion, the
   first text line after the verse number measures 969 vs 1014. Cause inside
   Chrome's inline layout **not confirmed**; no app code implicated beyond the
   verse-num span. **Left untouched.**
4. **Hard-broken lines.** With preserved newlines, Chrome stretches lines
   ending in a forced break when `text-align-last: justify` is set (measured
   1013.6 for all lines). No change needed.

## Feature map

| Function | File:line | WHAT |
|---|---|---|
| `convertOutlineScope` | `display/display.js:4222` | Rebuild one outlined scope as per-line SVGs, now at measured word x positions. |
| `applyOutlineLayers` | `display/display.js:4533` | Decide block vs run outline scope and trigger conversion. |
| `_ocTokens` | `display/display.js:4097` | Split a run into word/space tokens with natural advances (unchanged). |
| `_ocMeasure` | `display/display.js:4068` | Canvas advance and ascent/descent for one fragment (unchanged). |

Renderer comment added in `convertOutlineScope` (INTENDED, INVARIANT, SEE).
No other function changed.

## Commits

- `test(justify): outline interaction regression` (tests only, added to
  `tests/test_polish_justify_alignment.py`)
- `polish(justify-narrow-width): place outline words at measured x | before
  693.6..823.2 px line edges -> after within 0.6 px of HTML | no other alignment
  changed (tests: test_polish_justify_alignment.py 7 passed 3x)`
- `docs(justify-narrow-width): report` (this file)

## Regressions (one file at a time)

- `tests/test_polish_justify_alignment.py` 7 passed 3 of 3 after.
- `tests/test_display_js.py` 103 passed, 2 deselected known
  (`test_v2_block_visibility_toggles`).
- `tests/test_phase_b_renderer_parity.py` 4 passed.
- `tests/test_s10_text_outline.py` crashes headless (SIGABRT, core dump) at
  `test_outline_color_drag_previews_without_a_revision` after `F.....`; the
  same crash and pattern reproduce at the base commit `81d175c` in a clean
  worktree, so it is pre-existing and unrelated. Not claimed as passing.

## Not confirmed

Real window (offscreen/Chrome harness), Windows 1.2 GHz throttle, visual
inspection of the screenshot (not on disk), cause of the short first HTML
line, exact reason the operator's screenshot showed uneven first-line gaps
(best evidence: preserved whitespace or hard breaks; not confirmed).
