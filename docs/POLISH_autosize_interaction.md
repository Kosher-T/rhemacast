# Polish: font autosize interaction with container autosize

Branch `polish/autosize-interaction` from `s12/one-theme`. No push. No stash.
No backward compatibility. No em dashes. Shared renderer files byte-identical.
Feature: autosize parameters and subparameters in Theme Designer.

## Checklist

- [x] Phase 0 setup: branch, progress file, baseline placeholder.
- [x] Phase 1 behavior inventory printed; commit.
- [ ] Phase 1 intent comments; comment-only commit; diff check.
- [ ] Phase 2 characterization tests; 3 of 3 runs; commit tests alone.
- [ ] Phase 3 baseline measurements (time, throttle, work, memory, determinism).
- [ ] Phase 4 root causes with file and line.
- [ ] Phase 5 one optimization per commit, or no-gain reverts.
- [ ] Phase 6 stress and failure cases.
- [ ] Phase 7 verify like Kosher; frame tables, strips, operator flow, audit.
- [ ] Final report in this file.

## Decisions

- Do not change behavior. Polish changes cost only. The user's requested
  "autosize off means no autosizing at all" is a behavior change. It goes to
  KOSHER DECIDES and stays untouched.
- Font autosize and container autosize are two independent switches. Turning
  off one does not turn off the other. Evidence: S7a test and docs below.
- Preserve every default, control, step, clamp, and hidden quirk.

## KOSHER DECIDES

1. Make the Text panel "Autosize" switch also switch off container growth.
   What it does: text autosize off leaves the font at nominal, but if container
   autosize is on the box still grows. Where: display.js `_fitPanelText`
   1980-1985, `_fitPanelTextGrowCompute` 1930. Why intended: S7a test docstring
   "container growth ignores text Autosize; font stays nominal" and docs
   theme_file_reference.md:1118,1140-1148; two independent switches. Why bug:
   operator may read one Autosize as a master switch and see reflow. One-line
   change that would alter it: in `_fitPanelText`, replace
   `if (t.max_lines == null && _containerAutosizeOn(c))` with
   `if (t.max_lines == null && t.autosize !== false && _containerAutosizeOn(c))`.
   Left untouched.

2. Clamp `size` to `min_size` even when text autosize is off.
   What it does: with autosize off, a size edit below min_size is kept verbatim.
   Where: property_editor.py 3574-3589; test_s7b_min_model.py::test_autosize_off_ignores_min_size.
   Why intended: test asserts it and theme_schema normalizes the same way.
   Why bug: user may expect min_size to be a hard floor always. One-line change:
   drop the `autosize` condition at property_editor.py:3576. Left untouched.

3. Switching text autosize on rewrites `min_size` to the current `size`.
   What it does: one revision writes both keys. Where: property_editor.py
   3591-3599; test_s7b_min_model.py::test_switch_on_sets_min_to_size_in_one_revision.
   Why intended: the test pins it as one undo step; keeps nominal >= floor.
   Why bug: looks like a hidden side effect on a different parameter. One-line
   change: remove the `set_many` block and call `self._write(path, value)`.
   Left untouched.

4. Keep-ratio cannot grow when `max_width == width`.
   What it does: `s` is limited by `min(maxW/W, maxH/H)`; with equal width and
   max width the limit is 1, so no growth even with long text. Where:
   display.js `_growBox` 1852-1873; docs theme_file_reference.md:1136-1138.
   Why intended: documented formula and probe confirms it. Why bug: operator
   may expect keep-ratio to grow taller at fixed width. One-line change: drop
   `byW` from the `limit` at line 1856. Left untouched.

## Baseline numbers

Filled in Phase 3. Placeholder until measured.

## Feature map

Filled in after the comment pass. Each row: function, file and line, one-line WHAT.

## Behavior inventory (Phase 1)

Numbers are current file lines on this branch. All entries are FEATURE unless
marked UNSURE. A FEATURE has at least one piece of evidence: a doc, a test, or
a commit document.

### Font autosize parameters

1. `blocks.text.autosize`, bool, default true. FEATURE.
   WHAT: font shrinks from nominal `size` to `min_size` only when the text does
   not fit the panel. False means nominal verbatim, no shrink, no clamp.
   WHERE: display.js `_fitPanelText` 1942-1997, early return at 1986.
   EVIDENCE: docs/theme_file_reference.md:908; test_s7b_min_model.py::
   test_autosize_off_ignores_min_size; test_s4a1_height_growth.py docstring.

2. `blocks.text.min_size`, length px, default 4, range 1-400. FEATURE.
   WHAT: shrink floor. Ignored while autosize is off. Row hidden when off.
   WHERE: display.js 1954, 1982; property_editor.py 3218-3270, 3574-3589.
   EVIDENCE: docs/theme_file_reference.md:892,912;
   test_s7b_min_model.py::test_autosize_off_ignores_min_size and
   ::test_on_clamps_only_while_on; test_s8_live_state.py::test_t11_text_autosize_rows.

3. `blocks.text.autosize_order`, enum `font-first` (default) / `container-first`. FEATURE.
   WHAT: font-first shrinks the font at the nominal box then grows the box.
   container-first grows the box at nominal font then shrinks the font. The
   font never grows back up.
   WHERE: display.js 1799-1800, 1931-1939; property_editor.py 3235-3237.
   EVIDENCE: docs/theme_file_reference.md:1140-1143;
   docs/PANEL_ORGANIZATION.md:623-625; test_s4a1_height_growth.py.

4. `blocks.text.max_lines`, int or null, default null, range 1-20. FEATURE.
   WHAT: renderer clamp after autosize. When set, the container growth branch
   is skipped and the font is capped at the authored size.
   WHERE: display.js 1962-1965, 1980; property_editor.py 531.
   EVIDENCE: docs/theme_file_reference.md:904;
   docs/theme_schema_v2.md:614 ("Implemented with -webkit-line-clamp after autosize").

5. Switching text autosize on writes `min_size = size` in one revision. FEATURE.
   WHERE: property_editor.py 3591-3599.
   EVIDENCE: test_s7b_min_model.py::test_switch_on_sets_min_to_size_in_one_revision.

6. `size` is clamped to `min_size` only while autosize is on. FEATURE.
   WHERE: property_editor.py 3574-3589; core/theme_schema.py 1862-1863.
   EVIDENCE: test_s7b_min_model.py::test_on_clamps_only_while_on and
   ::test_schema_clamps_only_when_autosize_on.

### Container autosize parameters

7. `containers.*.autosize`, bool, absent = off. FEATURE.
   WHAT: independent growth switch. Off means no growth on any axis. On lets
   the box grow. It works when text autosize is off; the font stays nominal.
   WHERE: display.js `_containerAutosizeOn` 1695-1704, `_fitPanelText` 1980-1985.
   EVIDENCE: docs/theme_file_reference.md:1118; test_s7a_growth_overlay.py
   docstring and tests; test_s8_live_state.py::test_t10 (rows hidden when off).

8. `containers.*.grow_order`, enum height-first (default) / width-first /
   keep-ratio. FEATURE.
   WHAT: growth shape at the font size left by the text order. keep-ratio is
   limited by min(maxW/W, maxH/H).
   WHERE: display.js `_containerGrowOrder` 1730-1734, `_growBox` 1842-1881.
   EVIDENCE: docs/theme_file_reference.md:1119,1125-1138;
   test_s9_container_keys.py::test_grow_order_round_trips_and_defaults.

9. `max_width` and `max_height`, length or null, unset = canvas. FEATURE.
   WHAT: growth limits. Shown under container Autosize. Unset max means the
   canvas is the bound.
   WHERE: display.js `_containerGrowLimits` 1721-1728; property_editor.py 3218-3270.
   EVIDENCE: docs/theme_file_reference.md:1117; test_s8_live_state.py::test_t10.

10. Growth never rewrites stored width or height. FEATURE.
    WHAT: only the painted rect grows; the overlay reads the painted rect.
    WHERE: display.js `_repositionAfterSize` 1741-1776, `_grownSizes`.
    EVIDENCE: docs/theme_file_reference.md:595,1125; test_s4a2_pin_invariance.py.

11. Absent container `autosize` means off in the current renderer. FEATURE.
    WHERE: display.js `_containerAutosizeOn` 1699. EVIDENCE: probe below
    (`ca=None` rows), docs/theme_file_reference.md:1118. Older S3 text at
    docs/theme_file_reference.md:1174-1176 described effective-from-max and is
    superseded by S6b (display.js comment at 1696-1697).

### Cross-cutting behavior and performance contracts

12. Fit cache keyed on text, nominal box, limits, nominal font, min size, text
    order, grow order, text transform, underline. Cleared on theme identity
    change. FEATURE (PERF).
    WHERE: display.js 1012-1015, 1324, 1804-1824.
    EVIDENCE: display.js comments; test_s4a2_fit_cache.py.

13. Panel rows for a subparameter are built lazily on first switch-on and
    hidden, not deleted, when the switch is off. FEATURE (PERF).
    WHERE: property_editor.py 3218-3270.
    EVIDENCE: docs/PANEL_ORGANIZATION.md:623-625;
    test_s3b_autosize_order.py; test_s8_live_state.py::test_t11_text_autosize_rows.

14. Container growth and font shrink are bounded searches, 12 probes per axis.
    FEATURE (PERF).
    WHERE: display.js `_fitFontDown` 1706-1719, `_smallestWidth` 1827-1840.
    EVIDENCE: display.js comments; docs/theme_file_reference.md:1146-1148.

### Empirical probe (Phase 1, real Chrome, current code)

Probe script `/tmp/opencode/probe_autosize.py`, harness
`tests.test_theme_v2_animation_runtime._build_page` plus
`tests.harness.webengine.run_chrome`. One container c1, nominal font 60,
min font 20, nominal box 600x150, text lengths 10/200/400. Saved output
`docs/screenshots/polish_autosize_interaction/probe_autosize_off.txt`.

Result (font px / height px at lengths 10/200/400):

- text autosize off, container autosize on, max_height 300: font 60/60/60,
  height 150/300/300. The font never shrinks. The box grows.
- text autosize off, container autosize off: font 60/60/60, height 150/150/150.
  No growth, no shrink.
- text autosize on, container autosize off: font 60/25/20, height 150/150/150.
  The font shrinks, the box does not grow.
- text autosize on, container autosize on: font 60/25/20, height 150/150/168.
  Font shrinks first, box grows after the floor is reached.
- keep-ratio with max_width equal to width: height stays 150 (KOSHER DECIDES 4).

Conclusion: the user's premise "even when font autosize is off, text autosizes"
is not confirmed for the font. Font autosize off keeps the font at nominal in
every probed case. What grows is the container box, and only when container
autosize is on. That is an intended independent switch (entry 7, S7a test).
Changing it is a behavior change, so it is in KOSHER DECIDES 1 and untouched.
