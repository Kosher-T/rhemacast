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

Measured in Phase 3, before optimization. Full output in
`docs/screenshots/polish_autosize_interaction/`.

| Action | Before | After | Budget |
|---|---|---|---|
| Chrome 60 size edits, text on + container on, first / median / p95 ms | 11.60 / 0.00 / 3.90 | unchanged (renderer not edited) | 1 frame at 60 Hz |
| Chrome 60 edits, text off + container on, first / median / p95 ms | 7.50 / 0.00 / 3.40 | unchanged | same |
| CDP 4x, first / median / p95 ms | 23.80 / 7.50 / 10.10 | unchanged | 2 frames at 4x |
| CDP 6x, first / median / p95 ms | 35.70 / 9.70 / 15.10 | unchanged | approximation only |
| Qt input to model, median / p95 ms | 86.08 / 158.36 | 9.69 / 12.85 | under 16.7 ms |
| Qt input to one 60 Hz frame, median / p95 ms | 102.83 / 174.97 | 26.38 / 29.82 | under 16.7 ms |
| Qt input to overlay match, median / p95 ms | 104.32 / 175.70 | 27.16 / 30.48 | under 16.7 ms |
| Qt RSS over 200 edits | +709248 KiB | +168 KiB | under 5 MB |
| Qt live widgets / QObjects / WebEngine children | 866 / 1282 / 3 | unchanged | bounded |
| Qt idle 60 frames paint / fit delta | 0 / 0 | 0 / 0 | zero |
| Determinism 50 identical and 50 varied 0-30 ms | 1 distinct / 1 distinct | 1 distinct / 1 distinct | identical |

Work counts (Chrome): fit searches 51 for container autosize on, 0 for off;
paint serial delta 0 in the synchronous harness (not confirmed as a real paint
count). Qt rebuilds per edit: 1 full page rebuild before, 0 after.

## Feature map

Line numbers are on this branch after the comment commits.

| Function | File and line | WHAT |
|---|---|---|
| `_clearFitCache` | display/display.js:1330 | Drop every cached fit result on theme change. |
| `_panelFitTarget` | display/display.js:1701 | Usable panel height excluding vertical padding. |
| `_containerAutosizeOn` | display/display.js:1714 | True only for an explicit, true container autosize key. |
| `_fitFontDown` | display/display.js:1731 | Shrink font just enough to fit, never below the floor. |
| `_containerGrowLimits` | display/display.js:1751 | Resolved max width and height that cap growth. |
| `_containerGrowOrder` | display/display.js:1765 | Growth order, default height-first. |
| `_nominalLength` | display/display.js:1775 | Authored length in px or the full extent when absent. |
| `_repositionAfterSize` | display/display.js:1788 | Apply a grown rect and re-resolve the scene. |
| `_grownMatches` | display/display.js:1829 | True when the painted rect already equals a cached grown size. |
| `_fitPanelTextGrow` | display/display.js:1846 | Cached grow and shrink under the text order. |
| `_smallestWidth` | display/display.js:1891 | Smallest fitting width in a bounded search. |
| `_growBox` | display/display.js:1916 | Grown rect for the container growth order. |
| `_fitPanelTextGrowCompute` | display/display.js:1965 | Actual grow or shrink from the nominal box. |
| `_fitPanelText` | display/display.js:2035 | Fit one text block and dispatch growth. |
| `_on_document_changed` | ui/widgets/theme_designer/property_editor.py:896 | Keyed refresh after a document edit. |
| `_is_autosize_leaf` | ui/widgets/theme_designer/property_editor.py:980 | Classify autosize leaf paths for the fast path. |
| `_set_widget_value` | ui/widgets/theme_designer/property_editor.py:1552 | Show one stored value without emitting a write. |
| `_add_autosize_caption` | ui/widgets/theme_designer/property_editor.py:3291 | Create the resize-order caption. |
| `_refresh_autosize` | ui/widgets/theme_designer/property_editor.py:3305 | Keyed visibility of autosize subparameters. |
| `_validate_block` autosize blocks | core/theme_schema.py:1858,1957 | Clamp size only while autosize is on; normalize switch and order. |
| `_validate_container` autosize block | core/theme_schema.py:2223 | Normalize container autosize and grow order. |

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

---

# Final report

## Phase status

- Phase 0 setup: **DONE**. Branch `polish/autosize-interaction` from
  `s12/one-theme`. Progress file created before any code change.
- Phase 1 behavior inventory: **DONE**. 14 entries printed and committed.
  Comment-only intent pass committed; diff is comments only and tests stayed
  green. No em dash in added text.
- Phase 2 characterization: **DONE**. 12 tests pin exact outputs. Passed 3 of 3
  before the optimization and 3 of 3 after. No test was edited after commit.
- Phase 3 baseline: **DONE** with one gap. Chrome, CDP 4x/6x, Qt, counts, RSS,
  idle and determinism measured. Chrome paint serial stayed 0 in the
  synchronous harness, so real paint count is **not confirmed**.
- Phase 4 root causes: **DONE**. Profile printed top costs and call counts.
- Phase 5 optimization: **DONE**. One change, one commit, clear gain. No no-gain
  commits, so no reverts.
- Phase 6 stress: **PARTIAL**. All inputs completed without exception and
  final state matched the slow run. Two limits: `edit during drag` is **not
  confirmed** because the harness has no primitive that holds a drag open;
  `undo path` is not applicable because the document has no undo stack. The
  100 rapid edits took 1.12 s, slightly over the 1 s stress label, and the
  50 editor reopen cycles grew RSS by 74 MB. That growth occurs on the
  construction path (`load_theme` -> `_on_document_replaced`), not on the
  autosize fast path, so it is **not confirmed** as a regression from this
  run and is out of the autosize scope.
- Phase 7 verification: **DONE** with one gap. Frame tables at 60 Hz and 30 Hz
  pass every gate; operator flow 7 of 7 PASS. Characterization 3 of 3 after,
  regression files one at a time, `tools/autosize_table.py` unchanged, byte
  diff clean, comment audit clean. Visual frame inspection is **not confirmed
  visually** because image viewing is unsupported here.

## Behavior inventory

Printed above with 14 entries. Keys:

- `blocks.text.autosize` off keeps the font at nominal; no shrink, no clamp.
- `blocks.text.min_size` is a floor only while text autosize is on.
- `blocks.text.autosize_order` chooses shrink-first or grow-first; font never
  grows back up.
- `blocks.text.max_lines` suppresses container growth and caps the font.
- `containers.*.autosize` is an independent switch; absent means off; it can
  grow the box while the font stays nominal.
- `grow_order` shapes growth; `max_width` and `max_height` cap it; keep-ratio
  uses `min(maxW/W, maxH/H)`.
- Switching autosize on writes `min_size = size` in one revision.
- Growth never rewrites stored geometry.

The user's premise that text autosizes with font autosize off is **not
confirmed**. The probe in `docs/screenshots/polish_autosize_interaction/`
shows the font stays at 60 px in every off case; only the container box grows,
and only when container autosize is on. That is the intended S7a behavior.

## KOSHER DECIDES

Four entries at the top of this file, each with what it does, where, why it
might be intended, why it might be a bug, and the one-line change. All four
were left untouched. The renderer comments carry `KOSHER-DECIDES:` pointers
for entries 1 and 4.

## ROOT CAUSES

Profile of 20 size edits (`cProfile`, cumulative):

| Cost | Calls | Cumulative ms | Where |
|---|---|---|---|
| `ThemePropertyEditor._rebuild` | 20 | 1646 | property_editor.py:1209 |
| `_build_text_page` | 20 | 1402 | property_editor.py:1283 |
| `QWidget.setVisible` | 4420 | 661 | Qt |
| `_sync_text_type_rows` | 20 | 642 | property_editor.py:1371 |
| `PropertyRow.sizeHint` | 1500 | 391 | property_row.py:643 |
| `QVBoxLayout.addWidget` | 3380 | 220 | Qt |
| `QWidget.setParent` | 1120 | 217 | Qt |
| `_after_edit` | 20 | 158 | property_editor.py:3709 |

Cause: the left panel and the stage text panel share one `ThemeDocument`. A
leaf edit emitted `changed`; the owning editor early-returned, but the other
editor fell through to `_load_snapshot` -> `_rebuild`. The rebuild recreated
about twenty widgets and called `setVisible` hundreds of times per edit. This
contradicts the AGENTS.md rule "No whole-panel or whole-scene rebuild for a
single property change" and the existing group and position fast paths in the
same method.

The fix adds `_is_autosize_leaf` and a keyed rebind branch in
`_on_document_changed`: one snapshot, one pass over bound widgets, conditional
row refresh, no new widgets. Structural edits still rebuild.

Secondary cost not fixed: `_after_edit` calls `schema.normalize_theme` on every
edit (about 8 ms). It is inside the autosize edit path but the measured gain
from the rebuild fix already brings model time under 10 ms, so this was left
alone as an unnecessary second change. No gain reverts.

## Commits

Behavior-preserving setup and tests:

- `d4cdb76` docs: phase 0 setup and behavior inventory
- `5c8a10a` docs: intent comments for autosize functions (comment only)
- `f052f72` test: characterization locks current behavior
- `ca03e57` docs: SEE pointers for characterization tests (comment only)

Optimization:

- `bd2d918` polish: keyed rebind autosize leaves | before 86 ms -> after 9.7 ms |
  behavior unchanged (tests: `test_polish_autosize_characterization.py`)

Comment-only follow-up:

- `f508aa7` docs: complete intent comment audit tags

No push. No stash. No em dash in added text.

## Tables

Chrome work counts: fit searches 51 with container autosize on, 0 with it off
in the 60-edit window. Paint serial delta 0 in the synchronous harness.

Qt before / after is in the baseline table above. The overlay agreed with the
DOM at 168 px in both runs. Idle remained 0 for both.

CDP 4x first / median / p95: 23.80 / 7.50 / 10.10 ms. CDP 6x:
35.70 / 9.70 / 15.10 ms. The CDP rate is an approximation of a 1.2 GHz target,
not a measurement on such a machine.

## Frame strips

- `docs/screenshots/s8/polish_autosize_growth_60hz_strip.png`
- `docs/screenshots/s8/polish_autosize_growth_30hz_strip.png`
- `docs/screenshots/s8/polish_autosize_shrink_60hz_strip.png`
- `docs/screenshots/s8/polish_autosize_shrink_30hz_strip.png`

Copies are in `docs/screenshots/polish_autosize_interaction/`. All four are
valid PNG, 1280 x 516. **Not confirmed visually**: image viewing is
unsupported in this environment. The printed tables in
`verify_frames_and_flow.txt` show agreement by frame 2 at 60 Hz and frame 3 at
30 Hz, with frame 30 equal to frame 9 and stored geometry unchanged. No table
disagreement was found; any picture disagreement is not confirmed.

## Ambiguous choices

- 100 rapid edits took 1.12 s, just over the 1 s label. No behavior change was
  made to chase it.
- The stage text panel rebuild was classified as a cost bug because the same
  method already has keyed fast paths for group and position edits, and
  AGENTS.md forbids whole-panel rebuilds for one property change.
- The 74 MB RSS growth on 50 editor reopens was left untouched: construction,
  not autosize.

## Not confirmed

- Real window numbers. Only the offscreen harness was used. AGENTS.md says the
  real window is about 2x slower; harness numbers are reported as measured.
- 1.2 GHz Windows behavior. CDP rates are an approximation.
- Chrome paint counts in the synchronous harness (serial delta 0).
- Visual inspection of the four frame strips.
- Edit during a drag.

## Known failing tests left untouched

Confirmed at branch base `40a07c4` earlier in this work and unchanged here:

- `test_s3b_autosize_order.py::test_lazy_off_not_built_on_built`
- `test_theme_designer_group_align.py::test_editing_one_group_style_field_is_one_revision`

Regression set one file at a time: `test_s7b_min_model.py` 4 passed,
`test_s4a2_fit_cache.py` 3 passed, `test_s9_container_keys.py` 4 passed,
`test_phase_b_renderer_parity.py` 4 passed, `test_display_deck_formats.py` 7
passed, `test_s12_one_theme.py` 17 passed 1 skipped, `test_s6a_clamping.py` 3
passed, `test_s6b_nominal_cap.py` 4 passed, `test_s6c_boundaries.py` 5 passed,
`test_display_js.py` 103 passed with 2 known baseline failures deselected.

## Comment audit

`comment_audit.txt`: 14 JS target functions and 5 Python target functions all
have WHAT. Counts: `INTENT NOT CONFIRMED:` 0, `KOSHER-DECIDES:` 4 (two renderer
tags in two byte-identical copies), `INTENDED:` 3 with evidence citations,
`INVARIANT:` 38, `PERF:` 19, `SEE:` 32.

`display/display.js` and `ui/widgets/display_view.py` shared block is
byte-identical after every comment commit. `node --check display/display.js`
passes. `tools/autosize_table.py` is unchanged and its tables print unchanged.

## Final state

Branch `polish/autosize-interaction`, seven commits above, nothing pushed, no
stash. Working tree has only the new measurement tools and evidence artifacts
listed in `docs/screenshots/polish_autosize_interaction/` plus the four frame
strips in `docs/screenshots/s8/`.
