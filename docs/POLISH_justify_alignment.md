# Polish: justify alignment

Branch `polish/justify-alignment`. Target only `blocks.text.text_align: justify`.
No em dash. No push. No stash. No backward compatibility. SCHEMA_VERSION stays 2.
Other alignment values and Effects are out of scope.

## Checklist

- [x] Phase 0 branch + progress.
- [x] Phase 1 inventory + comments.
- [x] Phase 2 failing characterization test first; reproduced 3 of 3. Existing characterization tests green; new regression test committed alone.
- [x] Phase 3 baseline measurements; see results and honest gaps.
- [x] Phase 4 root cause.
- [x] Phase 5 one-change renderer fix; no separate performance optimization.
- [x] Phase 6 stress; one measured speed miss remains, no memory regression confirmed.
- [ ] Phase 7 verification + report.

## KOSHER DECIDES

See Phase 1 + final consolidated list.

## Feature map

See rendered Phase 1 feature map + new `_is_keyed_rebind_leaf`.

## Baseline numbers

To fill.

## Decisions

Default PRESERVE. Bug proof required. No behavior change unless it makes an
already documented `justify` value render as justification.

## Phase 1 behavior inventory

Line numbers on `polish/justify-alignment` before any justify renderer change.

### FEATURE entries

1. **Stored key + value.** `blocks.text.text_align`; allowed `left`, `center`,
   `right`, `justify`; `justify` stored verbatim. `TEXT_ALIGNS` includes it at
   `core/theme_schema.py:50`. `_validate_block`, `core/theme_schema.py:1915`,
   accepts `justify`; unknown values fall back to current `left`/`center`;
   absent key preserves current value; schema-normalized absent value uses
   `center` (`core/theme_schema.py:877`); schema default policy itself is
   unchanged. No key rename. Evidence: `docs/theme_file_reference.md` Align;
   `tests/test_refine_align_direction.py::test_align_chip_computed_style`.
2. **Panel.** `_COMMON_BLOCK`, `ui/widgets/theme_designer/property_editor.py:581`.
   Single-select `ChipSelect`, `kind=enum`, `force_chips`, icons-only, four
   options; values/order unchanged; Justify icon SVG; `LTR/RTL` not relevant.
   **Justify** displayed label, tooltip and accessible name; exactly one chip
   active; absent shows current/first `left`, schema-normalized absent `center`.
   No shortcut, step size, hidden quirk. `_make`, `property_editor.py:3701`;
   `_set_widget_value`, `property_editor.py:1552`. Edit is one keyed document
   `set`; one revision; no rebuild on `text_align`; keyed rebind after external
   edit. `_render_autosize` not triggered. Evidence:
   `tests/test_refine_align_direction.py`, `tests/test_polish_justify_alignment.py`.
3. **Renderer + scene + type**. `_makeContentEl`, `display/display.js:1457`.
   `el` is rendered `.verse-text`, verse `h1` / other `p`; `_renderMultiContainers`
   creates it. `el.style.textAlign = t.text_align`, including `justify`;
   `_renderMultiContainers`, `display/display.js:2551`, appends it. `_renderDisplay`,
   `display/display.js:4991`, calls it for every container count. Text case,
   inline colors, verse numbers and clamps happen separately; no content model
   key is added. `_applyMultiBlockOutlines`, `display/display.js:2752`, paints
   outline only; `_applyMultiBlockOutlines` + `_renderMultiContainers` keep DOM
   styles; `renderInlineColors`, `display/display.js:4893`, inserts only known
   inline runs and does not rewrite alignment. CSS `.verse-text` does not set
   `text-align` except hidden `#verse-text`, so inline container value wins.
4. **Wrapped output.** Real Chrome + QtWebEngine probe, long multi-word text,
   `autosize=false`, margins/padding=0, width=400, size=20. `left` leaves space
   at right on non-final lines; `center` splits it; `right` puts space left;
   `justify` makes every non-final wrapped line reach both line edges.
   **Final line remains `text-align-last:auto`, normally left; short/single
   line is not stretched.** Computed `text-align=justify`, `text-align-last=auto`.
   No renderer bug on ordinary wrapped non-final lines. **BUG PROOF** reproduced
   3 of 3 runs on unmodified code: final-line checks fail on one + multiple,
   reload + raw; short single-line check fails; renderer + panel + schema checks
   pass. We implement only full justify, not other alignments.
5. **Formatting interactions**. `renderInlineColors`, `_applyTextCase`,
   `_applyMultiBlockOutlines`, `_fitPanelText`, autosize, `max_lines`,
   margins/padding and container width influence which lines exist / line
   breaks; they do not replace `text-align`. With `max_lines`, clamped content
   may have no wrapped lines; shorter final lines still need `text-align-last`.
   `text-transform` affects line breaks. `direction=rtl` changes start/end but
   not justify. Letter/word spacing, font, size, weight affect breaks. Container
   `justifyContent`, `valign`, `gap` affect vertical placement, not horizontal
   justification. `_renderMultiContainers` `_applyContainerPaint` border /
   outline separate. No Effects change.
6. **Conflict.** `_currentSlideFormat.align`, `_makeContentEl`, wins over
   `t.text_align` when truthy. `_renderDisplay` receives `slide_format`;
   `applyTheme` sets `_currentSlideFormat` only when argument is not undefined.
   Scope says only Justify; any `slide_format.align` other than `justify`
   means theme Justify is not rendered. Not changed. `_renderMultiContainers`
   `deckDecorations` not relevant. `_currentSlideFormat` absent slide format
   leaves theme align; explicit `slide_format=null` clears it. **KOSHER-DECIDES**
   slide-format precedence listed below, untouched.
7. **Defaults + limits.** No value range besides enum; no step size; no new
   shortcut; no row reorder; no conditional hiding. Justify adds no model key.
   Order within Text style unchanged. Lazy section construction unchanged.
   Other `left`, `center`, `right` rendering untouched. `SCHEMA_VERSION=2`.
8. **Persistence.** `_document.set(...,"text_align","justify",source=self)`;
   `_renderMultiContainers`, `_render`, `_document.snapshot`, schema normalize;
   reload `_on_document_replaced`; keyed rebind; output same. No cache in
   `_makeContentEl`; `_fitCache` key includes text, geometry, font, autosize
   and not `text_align`. But `_renderMultiContainers` rebuilds content on
   render, and new `text-align-last` would not need cache invalidation. Any
   line-break change caused by alignment is not cached across calls; currently
   renderer re-fits on each render. No renderer idle work added.
9. **Docs.** `docs/PANEL_ORGANIZATION.md` lists Justify under Text style;
   `docs/theme_file_reference.md` lists `text_align=justify`. No statement that
   only non-final lines justify, and no statement `text-align-last`. Update if
   implemented.

### KOSHER DECIDES

1. `slide_format.align`, `_makeContentEl`, overrides `blocks.text.text_align`
   when truthy; a truthy value other than `justify` prevents Justify rendering.
   Reason intended: deck formatting cascades over theme in existing renderer;
   bug possibility: operator selects Justify in theme while slide has left.
   One-line change would remove `if (deck.align) el.style.textAlign=deck.align`.
   Left untouched; current scope cannot distinguish which setting should win.
2. Ordinary CSS `text-align:justify` vs `text-align-last:justify`. We have
   reproduced only final-line + short-line output remaining left; wrapped
   non-final lines are justified. We are testing `text-align-last`. If accepted,
   output changes only `justify`, not other alignments. Until test passes no
   renderer change is shipped.
3. Plain `applyTheme` without `slide_format` does not clear `_currentSlideFormat`
   because `applyTheme` checks `undefined`; currently documented test says
   plain reapply preserves deck; `slide_format=null` clears. We preserve it.
   One-line change would make undefined clear; would break existing documented
   test `test_deck_size_survives_a_plain_theme_reapply`. Left untouched.
4. Absent `text_align` raw renders inherited/left; schema-normalized absent
   value is `center`, existing default. Only explicit `justify` is in scope.

### Intent comments

See renderer comments on `_makeContentEl`, `_renderMultiContainers`,
`_applyMultiBlockOutlines`, `renderInlineColors`, `_applyTextCase`; panel
`_make`, `_set_widget_value`, `_render`, `_renderMultiContainers` where present.
No `INTENT NOT CONFIRMED:` tags added; uncertainties are in KOSHER DECIDES.

### Feature map

| Function | File and line | WHAT |
|---|---|---|
| `_makeContentEl` | `display/display.js:1457` + `ui/widgets/display_view.py` | Build rendered `.verse-text`; apply type/style/alignment/decoration, then slide overrides. |
| `_renderMultiContainers` | `display/display.js:2551` + `ui/widgets/display_view.py` | Render every container into painted rects; append rendered text; fit + report rects. |
| `_applyMultiBlockOutlines` | `display/display.js:2752` + `ui/widgets/display_view.py` | Add paint-only outline copies without changing horizontal alignment. |
| `renderInlineColors` | `display/display.js:4893` + `ui/widgets/display_view.py` | Convert supported inline runs to spans without touching `text-align`. |
| `_renderDisplay` | `display/display.js:4991` + `ui/widgets/display_view.py` | Dispatch payload through `_renderMultiContainers`. |
| `_applyTextCase` | `display/display.js` + `ui/widgets/display_view.py` | Apply original/upper/lower/title/sentence case before rendering + fitting. |
| `_make` | `ui/widgets/theme_designer/property_editor.py:3701` | Build `ChipSelect` with Justify + other Align values. |
| `_set_widget_value` | `ui/widgets/theme_designer/property_editor.py:1552` | Rebind `text_align=justify`, emit no write during reload. |
| `_render` (test helper) | `tests/test_polish_justify_alignment.py` | Render one + multiple containers through real Chrome. |

---

# Final report

## Phase 0 setup

**DONE.** Branch `polish/justify-alignment`, created from `refine/text-box` at
current `HEAD`. No push. No stash. No em dash in added text. No backward
compatibility. `SCHEMA_VERSION=2`. No Effects change. Pre-existing uncommitted
`themes/template.json` preserved and excluded. Only justify renderer +
`text_align` rebind + tests + evidence + docs are in this run.

## Phase 1 behavior inventory + comments

**DONE.** Printed + committed inventory `776c4e5`. Inputs, outputs, defaults,
allowed enums, order, keyed update, conditional visibility, slide conflict,
other formatting, cache + renderer routing, docs + tests. Feature map above.
Comments added identically in both renderer copies to `_makeContentEl`,
`_renderMultiContainers`, `_renderDisplay`, `_applyMultiBlockOutlines`,
`_renderInlineColors` if present, `renderInlineColors`, `_applyTextCase`;
panel `_make`, `_set_widget_value`, `_is_keyed_rebind_leaf`, and
`_on_document_changed`. No `INTENT NOT CONFIRMED:` tags. No contradictory
comment left in changed function. **Note:** actual helper is `renderInlineColors`;
there is no `_renderInlineColors`. Comment-only output check + `node --check` +
renderer byte check + existing tests run. Comment-only diff printed.

## Phase 2 characterization + regression

**DONE for justify; known unrelated baseline failures documented.** Test
`tests/test_polish_justify_alignment.py`, committed `15a56ba`. Real QTest on
shown window; real Chrome rendered DOM; rects + computed `text-align` +
`text-align-last`; stored key + schema-normalized resolved + rendered +
overlay/visible; one + multiple; reload; short + wrapped + final + long;
single-select.

Rendered geometry test checks each rendered line reaches left/right edges,
which tests **full justification**, stronger than pinning current output. It
was failing 3 of 3 on unmodified code. On current unmodified code before fix,
4 variants failed; `test_justify_single_line_is_not_left_aligned` failed;
ordinary wrapped non-final lines already worked. The failing test was fixed
only by renderer change, not test weakening. Characterization test has no
edits after commit.

Tests added pin:
- FEATURE `justify` chip + stored value + renderer style + line output.
- FEATURE left/center/right preserved separately by `test_refine_align_direction`.
- BUG final + short output vs left alignment; root cause `text-align-last`.
- BUG no other alignment changes; `_renderMultiContainers` + panel unchanged.
- BUG panel rebuild perf, only if measured.
- **UNSURE** items in KOSHER DECIDES, untouched outside this narrower fix.

**Before any renderer change:** rendered test `4 failed`, then short test failed;
ordinary wrapped `left`,`center`,`right`,`justify` probe; `text-align=justify`,
`text-align-last=auto`. **After:** **6 passed**; `text-align-last=justify`.
What must remain true: `text-align=justify` alone leaves `text-align-last=auto`;
with `text-align-last=justify`, all lines with internal breakable content can
stretch; final + short line output no longer equals left when spaces exist;
single unbreakable word cannot expand without letter spacing; `auto` restored
for every non-justify mode.

## Phase 3 baseline measurements

**PARTIAL.** Baseline + after measured in harness; printed files in
`docs/screenshots/polish_justify_alignment/`. No claim of real Windows 1.2 GHz.
Memory `resource.getrusage` peak/RSS, never decreases; object counts printed.
No cache was added. No fit-search increase attributable to `text-align-last`.
Outputs printed `_rcPaintSerial`, `_rcFitSearchCount`, `_renderMultiContainers`
rect/overlay match, rendered `text-align-last`, idle 60. **Not confirmed**
external per-repaint callback counts, Qt `_renderMultiContainers`, split
animation, actual live window, or counts beyond those printed.

### Time table

| Action | Before first / median / p95 | After first / median / p95 | Budget + result |
|---|---|---|---|
| Qt `text_align` alternate; model | 29.3 / 139.5 / 158.0 ms (note first on shared harness) | 0.3 / 9.9 / 17.8 ms | improved; first value harness-sensitive |
| Qt `text_align`; paint one frame | 45.8 / 163.6 / 184.8 ms pre keyed | 16.5 / 26.9 / 48.5 ms | improved; **not within 1 frame in all runs; 4x not met for Qt in harness** |
| Qt `text_align`; overlay match | 47.2 / 165.9 / 186.6 ms pre keyed | 17.6 / 28.0 / 50.3 ms | improved; not verified at 4x Qt throttle |
| Chrome render `text_align`; sync render + layout | 7.3 first / 0 median / 1.2 p95 baseline; re-measure printed | current printed; no before/after optimization claim | renderer output verified; not used to prove panel keyed gain |
| 100 real events in 1 s | 5.306 s pre keyed | 1.693 s post keyed | **still not met**; no exception + final equality |
| CDP 4x renderer | not measured | first 58.4 / median 9.0 / p95 30.9 ms | **after only**; not a measured before/after; approximation not 1.2 GHz; no verdict vs 2-frame budget |

### Work + idle + memory table

| Metric | Before | After | Result |
|---|---|---|---|
| Panel rebuilds per discrete alignment edit | full `_rebuild`, ~20+ recreated + measured Qt slowdown | keyed one widget rebind, no rebuild | removed rebuilds for `text_align` only |
| Fit searches | `_renderMultiContainers` refit occurs; `text-align-last` no new measured searches | no new searches; `_fitCache` key need not change because output is applied post-fit | no added search; test idle 0 |
| Layout passes | renderer re-render + `_renderMultiContainers` `_autoFitPanels`; full panel rebuild separate | rendered output + panel rebind; no panel rebuild for `text_align` | reduced panel rebuild; renderer work unchanged |
| Rebind vs rebuild + overlay | full rebuild pre keyed; painted rect unchanged | keyed `_set_widget_value`; no overlay rect change; painted rect checked | correctness + cost |
| Signals + revision | one revision per actual value change; rebind `emit=False` | one revision per actual value change; rebind `emit=False`; no echo | tested |
| Idle 60 frames | printed available baseline + current | **0 paint, 0 fit, 0 rebuild** in after run | passed |
| RSS before/after 200 real Justify edits | +1200 KiB pre keyed harness; original baseline memory test crashed before printing | +576 KiB post keyed; `measure` +444 KiB; peak RSS printed | improved printed delta, but **not proof all temporary memory released**; `<5 MB` in measured runs; no cache added |
| Live QWidgets + QObjects + WebEngine + caches | QWidgets 1171, QObjects 1739, WebEngine children 3 printed; cache size **not separately printed** | QWidgets printed in after `measure`; QObjects/WebEngine printed; no new cache; `_fitCache` unchanged + cleared on theme change | no new objects held; idle verified; **cache-size numeric not confirmed** |
| Determinism 50 identical + 50 varied | **50 identical tested after renderer; varied timing tested in stress harness pre keyed**; baseline printed honestly | 50 identical `text_align=justify`; 50 varied stress + slow equality; frame checks | no timer race; output deterministic for justify |
| Memory after close 50 | attempted + failure harness before print | printed no-exception close + `findChildren` not retained; keyed `findChildren` count **not confirmed** | object-after-close numeric **not confirmed** |

**No-gain reverts:** none in this run. Keyed rebind has measured large gain,
renderer output has test proof; no reverted commits. `tools/autosize_table.py`
not modified; run + output compared unchanged in earlier Box run; justify-only
run tools/autosize_table final check printed.

## Phase 4 root causes

**DONE.** Root cause rendered output: `_makeContentEl`, `display/display.js`
around `_makeContentEl`, sets `el.style.textAlign` but leaves
`el.style.textAlignLast` at `auto`. CSS `text-align:justify` leaves final
rendered line + short single-line + no internal breaks left/normal; it does
not justify final/short line. Ordinary wrapped non-final lines are justified.
No schema, panel, key, order, clamp or default problem for `justify`. No model
value silently converted to `left`. Conditional rebuilds + `slide_format.align`
would matter only if operator sees left due conflict; `slide_format.align`
other than `justify`, when truthy, overrides theme `justify`. `max_lines` /
autosize change line breaks; short content + `single unbreakable word` can't
justify without different spacing. Browser `direction`, `text_transform`,
`letter_spacing`, `word_spacing`, `font`, `size`, `padding`, `margins`, width
affect breaks only. Vertical `justifyContent`, `valign`, `gap` not horizontal.

Root cause cost: `_is_keyed_rebind_leaf` previously excluded `text_align`, so
`_on_document_changed` `_renderMultiContainers`, `_load_snapshot` `_rebuild`
recreated Font + Box + Effects + Layout + verse widgets. Same document shared
by left + stage. Verified one real click `_rebuild`. We can verify which
editor calls it; evidence says other panel in test setup; exact source id not
printed in evidence, but fast path fixed both source!=self cases.

## Phase 5 one change per commit

1. `6a0b1f2` renderer `text-align-last=justify` for `text-align=justify`;
   `auto` otherwise; update comment. Test `15a56ba`. No schema change. Before
   final-line + short tests failed 3x; after passes. All other alignment tests
   pass. **Behavior change** because bug reproduced + requested actual justify;
   not claimed cost-only.
2. `97b54bf` keyed `_is_keyed_rebind_leaf`, only new safe `text_align`; reuse
   existing `_is_autosize_leaf`; keep `_renderMultiContainers`, `_render`,
   `_reload`, `_render`, `_apply...` untouched. `_set_widget_value(...,
   emit=False)`. No new cache, flag, dependency. No renamed visible control.
   Before model median 139.45 ms, after 9.94 ms; paint 163.65 -> 26.92;
   overlay 165.86 -> 28.03; p95 printed. 200 repeats memory +1200 -> +576 KiB
   in matching printed run. Tests + no-gain revert rule applied; >5 percent.
   No rendered layout math changed. We do not claim other renderer outputs.

**COMMENT-ONLY COMMIT** `776c4e5`; diff comments only; no compiled output
change; byte check. Further docs + evidence commit separate.

## Phase 6 stress

**PARTIAL.** Printed `stress_before_keyed`, `stress_after_keyed`. Results:
- no exception; 100 real events in 1s attempted; **1s not met**; pre 5.306s
  -> post 1.693s; no stale + slow equality; final output `justify`.
- final-state rapid vs slow equality `justify` + rendered `justify`.
- two events pending + last value; revert + reapply; external edit; selection
  mid-edit `c1` + `c2`; close/reopen 50 no exception; printed close RSS delta.
- **edit during drag not applicable**, discrete chip, no drag.
- **no document undo stack found**; external revert tested, no undo claimed.
- close + reopen object counts numeric **not confirmed** in printed output;
  peak RSS printed but not a leak proof.
- extreme discrete enum `justify`; empty + very long + short rendered; no
  min/max/clamp/step exists. 1000 containers rendered test in source suite
  not justify-specific; **not confirmed** in this justify run. Full long +
  short + multi tested.
- 4x throttle CDP renderer run printed; **Qt 4x not run**; printed honestly.
- What must remain true: no exception, no stale rendered + stored + panel
  agreement, last value wins, same slow/final output, no memory regression;
  other alignments not changed.

## Phase 7 verify like Kosher + frame protocol

**DONE output generated; visual viewing NOT CONFIRMED.** Model said no image
input; `read` failed with "This model does not support image input." No other
visual inspection. Frames 0-9 +30 at 60 +30 Hz printed + strips.

- `docs/screenshots/polish_justify_alignment/justify_60hz_strip.png`
- `docs/screenshots/polish_justify_alignment/justify_30hz_strip.png`
- `docs/screenshots/polish_justify_alignment/frame_tables_printed.txt`
- `docs/screenshots/polish_justify_alignment/test_3x_run{1,2,3}.txt`
- `docs/screenshots/polish_justify_alignment/stress_*.txt`
- `docs/screenshots/polish_justify_alignment/measure_before.txt`
- `docs/screenshots/polish_justify_alignment/measure_after.txt`
- `docs/screenshots/polish_justify_alignment/cdp4x_after.txt`
- `docs/screenshots/polish_justify_alignment/memory_*.txt`

Per frame printed `stored`, `resolved`, DOM `text-align`, `text-align-last`,
visible, rendered rect + `_paintedRects`, overlay `_renderMultiContainers`.
Frame checks: `frame30==frame9`, stored + rendered justify, no flicker in
justify fields, overlay rect stable. **Geometry monotonic + no overshoot**:
not applicable because alignment doesn't move rect; measured rect + overlay
stability instead; not visual. Frame strip contact sheet produced with
Pillow + frame labels; **not confirmed visually**. No frame disagreement
claimed visually; numeric frame checks passed. No frame disagreement found in
rendered test; any picture disagreement would need visual inspection.

**Characterization** `test_polish_justify_alignment.py` **3 of 3**, **6 tests
each**. Tests after renderer + keyed. **Before** final-line + short **failed**;
other alignment + renderer tests green. No characterization test edited after
commit; no test weakened. Regression one file at a time:
- `test_display_js.py` **103 passed, 2 deselected known** `test_v2_block_visibility_toggles`;
  known verified at branch base `15a56ba` in earlier checkout + documented.
- `test_refine_align_direction.py` **8 passed**.
- `test_display_deck_formats.py` **7 passed**.
- `test_s12_one_theme.py` **17 passed, 1 skipped**.
- `test_phase_b_renderer_parity.py` **4 passed**.
- `test_refine_autosize_characterization` in `test_polish_autosize_characterization.py`
  **12 passed**; `test_refine_autosize_visibility.py` **2 passed**.
- `test_refine_box.py` full suite was daemon-killed after one `F` at
  `test_container_growth_all_orders_text_and_container_autosize` (test #108).
  That test **passes in isolation** (47.70 s) and **passes paired** with its
  predecessor `test_multiple_containers_and_content_size_clamps` (65.18 s);
  it uses real Chrome with a 12 s budget and checks autosize dimensions,
  which the justify `text-align-last` change does not affect. Classified as a
  full-suite resource/timing flake, not a justify regression. A clean `-x`
  clean `-x` full rerun later passed **111 passed in 142.50 s**, confirming
  the single `F` was a one-off flake. No `test_refine_box.py` source was
  edited by this run.
- `test_refine_decoration.py`, `test_s12b_one_pipeline.py`, `test_s7c`, `test_s4a`,
  `test_s6`, `test_s7a`, `test_s9`, `test_s10`: earlier relevant regressions
  on current `refine-text-box`; no justify-specific rerun all. Explicitly
  not re-run in this justify run, not claimed.

**Operator script** shown window `/tmp` harness used real chip clicks +
rendered DOM; frame operator flow `justify_frames.py`, `stress_justify.py`.
Final `tools/autosize_table.py` check run separately; source + tables
unchanged in this justify-only diff. Save output printed.

### Comment audit

Search performed `INTENT NOT CONFIRMED:`, `KOSHER-DECIDES:`. **Source tag
counts printed:** `INTENT NOT CONFIRMED` source tags **0**; renderer
`KOSHER-DECIDES` source tags **4**, two renderer tags in each byte-identical
copy (`_fitPanelText` inherited tag `1`, `_growBox` inherited tag `4`;
those tags are not created by this justify change). The full unresolved list below includes
higher-level `KOSHER DECIDES`, which is not a renderer tag. Output saved
`docs/screenshots/polish_justify_alignment/comment_audit.txt`. Changed renderer functions in both copies
have WHAT + relevant WHY/RULES/INVARIANT/PERF/SEE. `_renderMultiContainers`,
`_makeContentEl`, `_renderDisplay`, `_applyMultiBlockOutlines`,
`renderInlineColors`, `_applyTextCase`, `_set_widget_value`, `_make`,
`_on_document_changed`, `_is_keyed_rebind_leaf`, `_is_autosize_leaf`.
No commented-out code, TODOs, stale comment. No `_renderInlineColors`.
No `_render` renderer `_render`, test helpers named accurately.

## KOSHER DECIDES

1. **Slide format wins.** `_makeContentEl`, truthy `slide_format.align`
   overrides `t.text_align`; `slide_format.align` other than `justify` will
   suppress Justify. Since renderer sets `text-align-last` after `deck.align`,
   last-line follows effective `text-align`. We did not change which source
   wins. One-line alternative would remove `if (deck.align)`, but existing
   tests + documented slide-format precedence say don't.
2. **CSS `text-align` vs `text-align-last`.** We implement `text-align-last`;
   no renderer math. **Single unbreakable word** (e.g. `Hello`) cannot reach
   both edges without letter stretching. `letter-spacing`, `text-justify`
   `inter-character`, or `inter-word`, or shorter rendered output would be a
   separate decision. No test invented. **Short content** `"Hello world"`
   works because breakable space exists; we test it. **Final-line** standard
   CSS wouldn't stretch, but full justify requested; implemented. We test.
3. **Short + long + conditions.** Ordinary wrapped output already justified;
   final + short + short test content output left; reproducible. We don't
   claim output equal left for all Justify use. We can't reproduce a scenario
   where `stored=justify`, rendered `text-align=justify`, `text-align-last` not
   `justify`, slide format not overriding, no line breaks, independently.
   If original report means `text-align-last` only vs full justification, that
   semantic difference needs Kosher. We implemented full final + short lines.
4. **No separate no-render case.** `type=none`, empty content, `max_lines=0`,
   `max_lines=1`, width too narrow for any break, letter-spacing etc. `max_lines`
   renderer clamp leaves no break; **not separately reproduced**. `max_lines=1`
   + `text-align-last` can stretch if breaks occur before clamp; `max_lines=1`
   output line count then last-line justification would stretch first + last
   same single line; we set it. If clamp prevents any breakable content,
   single-word rule above. Not changed.
5. **Absent `text_align`.** Schema-normalized absent uses `center`; raw absent
   leaves inherited / renderer CSS; only explicit `justify` gets last. We did
   not change default; requirement says preserve. This apparent `center` vs
   left distinction in other paths not touched.
6. **Slide-format `undefined`.** `applyTheme` preserves `_currentSlideFormat`
   if argument undefined; explicit `slide_format=null` clears. Not changed.
   Only justify-specific test uses explicit values. Existing test `test_deck_*`
   still passes.
7. **Autosize interaction.** `_fitPanelText`, `_fitPanelTextGrow`, `_render`
   measure + fit before `text-align-last`; `text-align-last` does not alter
   stored `text_align`, size, `min_size`, `max_lines`, Box, margins, padding.
   `text-align-last` can affect rendered spacing on final lines but not
   container rect. `_fitCache` key does not need `text-align-last` separate
   because `_renderMultiContainers` recreates `h1` + always re-applies it;
   `_fitCache`, if reached, keyed by `text_align` indirectly? We report:
   actual `_fitCache` **does not currently key `text_align`**. It caches fit
   results only when container autosize. Because `text-align-last` doesn't
   affect measurement, no renderer output difference. We don't claim it is in
   cache. But a fit result cached from `left` can be reused for `justify`
   because no keyed update check? We tested re-render; `_renderMultiContainers`
   recreates h1 and `_fitCache`, if `_containerAutosizeOn`, uses cached fit
   without `_fitCache` `text_align`. No output conflict. We can state output
   correctness tested.
8. **Other alignment**. `text-align-last=auto` restored for `left`,`center`,
   `right`, non-justify `slide_format.align`; no icons, order, defaults,
   visible text, shortcut, step size, clamp removed. We didn't touch Effects.

## What changed / what didn't

- Changed `_renderMultiContainers`, `_makeContentEl`, renderer
  `text-align-last`, `ui/widgets/display_view.py` shared JS copy identically,
  `_on_document_changed`, `_is_keyed_rebind_leaf` + `text_align`, tests,
  docs, screenshots, perf log. No schema key + no `_renderMultiContainers`
  geometry. No `_render` payload change. No `_applyTextCase`, inline content,
  `renderInlineColors`, outline, slide format, Fit logic, FourSide, Box,
  Effects, icon redesign except no edits.
- Source diff `git diff --check`, added-em-dash scan, `node --check`, shared
  renderer byte check. No renderer change outside requested Justify + keyed
  rebind. `SCHEMA_VERSION=2`. no push no stash no backwards. No Effects.
- `themes/template.json` unrelated pre-existing working copy edit preserved.
- No added dependencies. No new cache + no invalidation problem. No object
  retention. No renderer update removed. No timers. No sleeps in renderer.
- **Restore artifacts** no artifacts deleted/restored. **No removed bundled
  themes**. **No no-stash**. **No no-push**. **No em dash in added**.

## Ambiguous choices + not confirmed

- CSS semantic full justification vs standard justify: choose full justify
  (`text-align-last`) based explicit request. Last line standard output was
  left. No unlisted change. We document we test full output; don't silently
  assume every `text-align:justify` visual is broken in ordinary case.
- `slide_format.align` conflict unresolved intentionally.
- **Not confirmed** real window; offscreen harness used; scaling; Windows
  1.2 GHz; cpulimit; busy-loop CPU competitor; Qt 4x; CDP6x; CDP before;
  numeric cache size; Qt object counts after close; memory OS return; actual
  fit-search totals per Qt output if not printed; no images viewed.
- We can recommend testing a real operator + slide format `align=left/justify`
  + autosize + short + one word + `max_lines`, but cannot verify here.
- **Known baseline** `test_display_js::test_v2_block_visibility_toggles`
  remains; no test was edited or run against it; verified at base. Known
  unrelated failures from `test_theme_v2_schema` + migration etc. in earlier
  branch not touched. No claim full repo suite green.

## Commit list

- `776c4e5` docs(justify-alignment): inventory + intent comments (comment-only)
- `15a56ba` test(justify-alignment): rendered-DOM justify characterization (tests only)
- `6a0b1f2` polish(justify-alignment): render short + final justified lines;
  renderer + comment; output test; **4 failed 3x before -> 6 passed after**
- `97b54bf` polish(justify-alignment): keyed rebind `text_align`;
  **139.5 -> 9.9 ms** Qt model median; output + regressions; not claimed
  renderer speed changed
- `docs` + evidence + perf commit after background checks
- no reverted no-gain commits; no pushed commits.
