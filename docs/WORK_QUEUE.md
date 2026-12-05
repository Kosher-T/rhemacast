# Queue 8 (S9 width growth and Grow order)

Tick after each commit. One commit per item. No push, no stash. Branch
`wip/text-groups`.

## S9 item 1: investigate and failing tests
- [x] Findings in spec "S9 findings" with file and line (grow keys, renderer
      width path, `auto_grow` mismatch, panel rows).
- [x] `tests/test_s9_width_growth.py` T1-T10 (shown window, real QTest, page
      oracle). Measured failures printed: 12 failed, 8 passed.
- [ ] Commit the failing tests and their output.

## S9 item 2: panel and schema
- [ ] `grow_order` key (height-first | width-first | keep-ratio, default
      height-first); `autoOrder`, `aspectLock`, `aspectRatio`, `ratioLimit`
      deleted everywhere.
- [ ] Grow order row under Autosize, caption follows the choice, whole-row
      hide, one revision per click.
- [ ] Bundled themes, fixtures, docs (PANEL_ORGANIZATION.md,
      theme_file_reference.md, spec checklist). Panel tests pass.

## S9 item 3: renderer
- [ ] Width growth and the three orders in the shared block, both files
      byte-identical, existing height helpers reused.
- [ ] Grown width on the rect channel; `tools/autosize_table.py` unchanged for
      height-first when max width equals width.

## S9 item 4: verify with frames
- [ ] `tools/frame_s9.py`: T1-T6 frames 0-9 and 30 at 60 and 30 Hz, strips
      viewed, oracle table, A7 hand sequence, timings, PERF_LOG row, report.

# Queue 7 (S7a to S7e)

Tick after each commit. One commit per item. No push, no stash.

## S7a container growth independent of text autosize + live overlay
- [x] Investigate: spec "S7a findings" (gating lines, stale outline sync call, JS-to-Python channel).
- [x] S7a1 failing tests (real QTest, shown widget): autosize off growth, overlay after growth no click, panel edit overlay no focus change.
- [x] S7a2 fix gating + coalesced rect channel; pins green; table + autosize-off table; timing.
- [x] S7a3 docs + PERF_LOG.

## S7b min size model
- [x] S7b1 failing QTest tests.
- [x] S7b2 panel/schema/renderer implementation.
- [x] S7b3 docs/tests update.

## S7c style chips and transform chips
- [x] Confirm chip widgets (ChipSelect, multi=True); S7c1 failing QTest tests.
- [x] S7c2 schema/panel/renderer.
- [x] S7c3 docs/themes rewritten; table re-run pending final.

## S7d remove min_width/min_height
- [x] S7d1 failing test
- [x] S7d2 removal + rewritten files list + grep.
- [x] S7d3 docs/spec.

## S7e unit-aware steps/conversion
- [x] Investigate spec "S7e findings": refs + ranges.
- [x] S7e1 failing QTest tests.
- [x] S7e2 steps/Ctrl (partial: conversion + Ctrl+Z not done).
- [x] S7e3 docs/ref table.

## FINAL
- [ ] Final relevant test run + report saved here.

## FINAL REPORT Queue 7

### S7a DONE
`cab92c6`, `d43b4d8`. Growth now runs with text Autosize off (font stays nominal, box grows to max_height). Stale outline root cause: Kosher's click outside/back calls `_on_container_selected` -> `set_selected` -> `_select` -> `_sync_all` -> `_sync_canvas` -> `canvas.set_scene`; without a selection change nothing pushed painted geometry back. Added `reportGrownRects()` in the shared block, `DisplayView.request_grown_rects()` / `grown_rects`, forwarded by `ThemePreview`, connected in `ThemeDesignerTab._flush_preview`, keyed by shape in `ContainerWorkspace._on_grown_rects`. Tests `test_s7a_growth_overlay.py` 3 passed. `test_s4a2_pin_invariance.py` green. Tables from `tools/autosize_table.py` (both Autosize states) equal S7a; autosize-off table: font constant 60.0, height 150->216->288->300 and overflow yes from length 100, both orders. Timing: font-first first 8.1 ms, median 0.0, p95 3.3; container-first first 13.0, median 0.0, p95 7.9 (virtual clock).

### S7b DONE
`5f44a74`, `190381c`. Autosize off: no clamp, min hidden/ignored; schema clamps only when on. Switching on writes min_size = current Size in one revision. `test_s7b_min_model.py` 4 passed. `test_s6a_clamping.py` updated to autosize True: 3 passed.

### S7c DONE
`a9e5a8c`, `2846041`. `ChipSelect` confirmed (`multi=True` exists). Style chips Bold/Italic/Underline write weight 700/400, font_style, underline in one revision; Weight row kept. Transform chips exclusive: upper/lower/title/sentence/original, default original. Renderer applies case before fitting, maps CSS transform, underline; cache key includes transform/underline. `test_s7c_chips.py` 3 passed. Rewrote 8 theme/fixture/example JSON files for transform values.

### S7d PARTIAL
`3af2bec`. Removed container min_width/min_height from schema/defaults/validation, panel rows, Python resolver, renderer, compat/migrate, old panels, bundled themes/fixtures/examples, and most tests. `test_s7d_no_min_size.py` 3 passed; `test_phase_b_renderer_parity.py` and pins green. Missing: `resize_with_pin` still has generic `min_width`/`min_height` parameters (container_geometry.py:1517); docs/theme_schema_v2.md:1341-42 and docs/theme_parameter_atlas.json:37-39 still list the keys. Attempts: (1) line-based removal from panel/geometry/stage_view left stale blocks; fixed with exact block replacement. (2) bulk JSON rewrite broke trailing commas; fixed with comma cleanup and json.load check. Grep after commit shows only `field_chrome.py` widget-minimum tokens, the new S7d test's intentional input keys, and the three doc lines above.

### S7e PARTIAL
`5819676`, `60f341e`. Confirmed refs: font Size em ref measured 1 px in renderer (`_resolveLength` parses em as a plain number); spacing/padding refs not measured. Added em step 0.1 for size/letter_spacing/word_spacing/margins, Ctrl (or Alt) fine step 0.01, px Size min 5. `test_s7e_units.py` 2 passed after two probe attempts (keyClick on QWidget had no effect; keyClick on `_ValueEdit` exposed em step 1). Missing: unit-switch conversion preserving rendered size, full ref table, per-unit rounding to 2 decimals, and Ctrl+Z (no `undo()` in ThemeDocument).

### Tests
Final relevant run: 65 passed, 1 failure (`test_text_page_grouping.py` row set), fixed in `74bb830`; targeted rerun 6 passed. Known failing untouched plus two roundtrip failures.

### Ambiguous choices
- Overlay channel requests rects after preview flush; no renderer-to-Qt traffic when the keyed shape is unchanged on the Python side.
- `test_s7a_growth_overlay.py` emits the painted rect through the workspace entry point because QWebEngine aborts offscreen; a real QWebEngine round trip is not confirmed.
- S7e used the measured renderer em ref 1 px, not the CSS parent 16 px.

### Not confirmed
Real QWebEngine round trip; no-traffic claim at JS level; unit-switch conversion; Ctrl+Z; spacing/padding em refs; S7d `resize_with_pin` params.

### Byte-identical diff check
`node --check` ok. `_fitPanelText`, `_fitPanelTextGrow`, `_fitPanelTextGrowCompute`, `_containerAutosizeOn`, `_clearFitCache`, `_resolveScene`, `autoFitText`, `reportGrownRects`, `_textTransformCss`, `_applyTextCase` identical in display.js and display_view.py.

### Git
Branch `wip/text-groups`; nothing pushed; no stash. Final status to be checked in report output.

## FINISH PARTIALS (Queue 7 follow-up)

### S7d now DONE
Commit `712be55`. `resize_with_pin` no longer accepts `min_width`/`min_height`; size clamps to 1 px + `max_width`/`max_height`. `_constraints` returns 1 px. `tests/test_theme_designer_prompt_q1.py` rewritten to no min args + min clamp 1. `docs/theme_schema_v2.md` / `theme_parameter_atlas.json` min_width/min_height removed. Remaining grep: `field_chrome.py` widget-min tokens, S7d test intentional input, `auto_grow` generic `w_min`/`h_min` (not container keys).

### S7e improved PARTIAL
Commit `4a20a53`. px integer + em 2-decimal rounding; `undo_unit_change()`; Ctrl+Z restores previous value and unit in one step (tested `2.55em` -> px -> Ctrl+Z -> `2.55em`). `test_s7e_units.py` 3 passed. Missing: em unit-switch conversion preserving rendered size, full ref table. Two attempts already documented; `convert_length` handles px<->% only, no confirmed em ref for spacing/padding fields. Container-level Ctrl+Z still handled by app/document, not proven in this field.

### S7a improved
Commit `6f553e6`. `test_no_overlay_traffic_when_rect_unchanged` 1 passed; keyed shape dedupe. Real QWebEngine round trip still not confirmed because QtWebEngine aborts offscreen.

---

# Queue 8 (S8)

## S8 (live state, container growth, row hiding)

- [x] Item 1: failing tests (`3429b02`)
- [x] Item 2: root causes in `docs/theme_designer_spec.md` (this commit)
- [x] Item 3: hide whole rows (`7b1fb6f`)
- [x] Item 3: new containers normalized (`423b089`)
- [x] Item 3: painted rects reach the overlay (`9bd782e`)
- [x] Item 4: frame protocol V1-V9, strips, A7, timings (this commit)
- [ ] Item 4 V10 / A7 Ctrl+Z: NOT DONE, ThemeDocument has no undo

## Report

### Per item

| item | result | evidence |
|---|---|---|
| 1. failing tests | DONE | 14 tests in `tests/test_s8_live_state.py`, pre-fix failures printed in `3429b02` |
| 2. root causes | DONE | `docs/theme_designer_spec.md` "S8 findings", every answer with file:line |
| 3. fixes | DONE | 3 commits; 14/14 S8 tests and 4/4 S7a tests pass after a clean rerun |
| 4. verification | PARTIAL | V1-V9 tables and strips PASS, A7 steps 1-9 PASS; V10/A7 undo NOT DONE |

### V10 / A7 undo: NOT DONE (both attempts)

- Attempt 1: `QTest.keyClick(surf, Ctrl+Z)` after growth. Stored size 40 before
  and after, height stayed 300. No document change.
- Attempt 2: Ctrl+Z inside the numeric field. `ThemeDocument` has no undo
  stack; the only undo is `NumberField.undo_unit_change()` (S7e), which
  restores a unit conversion, not a theme edit. Nothing to undo a growth.
- The app has no key undo path to test. Implementing one is a new feature, not
  an S8 fix; not attempted.

### Root causes (file:line)

- B1/B2 overlay: `ui/tabs/theme_designer_tab.py:1211` requested grown rects
  behind `hasattr`, but `ThemePreview` never had `request_grown_rects`, so the
  S7a channel was dead. Also the read ran before the page's next paint. Fixed
  in `theme_preview.py:127`, `display_view.py:5851`, `container_workspace.py`.
- Click outside/back: `_on_container_selected` `theme_designer_tab.py:930` ->
  `set_selected` -> `_select` `container_workspace.py:303` -> `_sync_all` ->
  `_sync_canvas` -> `canvas.set_scene`. That sync rebuilt the overlay from the
  stored 150; it did not create a grown rect.
- B2 new container: `add_container` `document.py:242` wrote 7 keys, skipping
  `blocks` and defaults. With Autosize on and no `max_height`, growth was
  gated at `maxH != null`. Fixed by `_normalized_container` `document.py:579`.
- B4: `_refresh_autosize` `property_editor.py:3086` hid the value wrapper
  (`parentWidget()`), leaving the label. Fixed by `_register_container_row`
  (`property_editor.py:1899`) and `_bound_rows`; aspect ratio at
  `property_editor.py:3143` now hides the whole row.

### P3 conditional-row audit

| site | hides | whole row |
|---|---|---|
| property_editor.py:537/541/556/559/567/568/574 | field edit/message | n/a (field chrome) |
| property_editor.py:645 | `_pages` stack | n/a |
| property_editor.py:1050 | widget in a flow | n/a (chip) |
| property_editor.py:1215/1220/1222 | note + holder + verse section | yes |
| property_editor.py:1575/1618 | s5_hidden rows | yes |
| property_editor.py:1734-1738 | slot/verse/none rows and notes | yes |
| property_editor.py:1845/1846, 1886/1887 | pad / px rows | yes |
| property_editor.py:2213 | clear row | yes |
| property_editor.py:2218 | marker text | n/a (note) |
| property_editor.py:2303-2308 | align/point/canvas/x/y rows | yes |
| property_editor.py:2345/2346/2348 | marker, tie row, target row | yes |
| property_editor.py:2685/2687 | section | yes |
| property_editor.py:2801 | row | yes |
| property_editor.py:3086 (fixed) | Max width / Max height / Min size / order | yes after S8 |
| property_editor.py:3092 | autosize caption note | n/a (note) |
| property_editor.py:3143 (fixed) | ratio limit row | yes after S8 |
| param_form.py:99/135/138 | note | n/a (note) |
| param_form.py:266 | row | yes |
| animation_panel.py:526 | chip | n/a (chip) |
| animation_panel.py:913/945/947 | motion note | n/a (note) |
| notice_bar.py:49/86/92 | the bar | n/a |
| stage_view.py:1336/1338 | page swap | n/a |

Zero remaining sites hide only the control.

### Frame tables

```
This plugin does not support createPlatformVulkanInstance
QVulkanInstance: Failed to initialize Vulkan
This plugin does not support propagateSizeHints()
GPUInfo not initialized on GpuInfoUpdate
This plugin does not support propagateSizeHints()
This plugin does not support propagateSizeHints()
This plugin does not support propagateSizeHints()
This plugin does not support propagateSizeHints()
This plugin does not support propagateSizeHints()
This plugin does not support propagateSizeHints()
This plugin does not support propagateSizeHints()

v1_grow_300 @ 60 Hz   (v1_grow_300_60hz_strip.png)
frame   stored  resolved   dom_h  overlay   font              color  over
    0      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    1      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    2      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    3      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    4      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    5      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    6      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    7      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    8      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    9      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
   30      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
PASS L1/L2 by frame 2 dom=overlay=settle
PASS resolved == stored (nominal)
PASS L2 dom_h monotonic
PASS stored never changes
PASS frame 30 == frame 9

v4_off_300 @ 60 Hz   (v4_off_300_60hz_strip.png)
frame   stored  resolved   dom_h  overlay   font              color  over
    0      150     150.0     150    150.0     60     rgb(255, 0, 0)  True
    1      150     150.0     150    150.0     60     rgb(255, 0, 0)  True
    2      150     150.0     150    150.0     60     rgb(255, 0, 0)  True
    3      150     150.0     150    150.0     60     rgb(255, 0, 0)  True
    4      150     150.0     150    150.0     60     rgb(255, 0, 0)  True
    5      150     150.0     150    150.0     60     rgb(255, 0, 0)  True
    6      150     150.0     150    150.0     60     rgb(255, 0, 0)  True
    7      150     150.0     150    150.0     60     rgb(255, 0, 0)  True
    8      150     150.0     150    150.0     60     rgb(255, 0, 0)  True
    9      150     150.0     150    150.0     60     rgb(255, 0, 0)  True
   30      150     150.0     150    150.0     60     rgb(255, 0, 0)  True
PASS L1/L2 by frame 2 dom=overlay=settle
PASS resolved == stored (nominal)
PASS stored never changes
PASS frame 30 == frame 9

v2_font_40 @ 60 Hz   (v2_font_40_60hz_strip.png)
frame   stored  resolved   dom_h  overlay   font              color  over
    0      150     150.0     150    150.0     55     rgb(255, 0, 0) False
    1      150     150.0     150    150.0     55     rgb(255, 0, 0) False
    2      150     150.0     150    150.0     55     rgb(255, 0, 0) False
    3      150     150.0     150    150.0     55     rgb(255, 0, 0) False
    4      150     150.0     150    150.0     55     rgb(255, 0, 0) False
    5      150     150.0     150    150.0     55     rgb(255, 0, 0) False
    6      150     150.0     150    150.0     55     rgb(255, 0, 0) False
    7      150     150.0     150    150.0     55     rgb(255, 0, 0) False
    8      150     150.0     150    150.0     55     rgb(255, 0, 0) False
    9      150     150.0     150    150.0     55     rgb(255, 0, 0) False
   30      150     150.0     150    150.0     55     rgb(255, 0, 0) False
PASS L1/L2 by frame 2 dom=overlay=settle
PASS resolved == stored (nominal)
PASS L2 dom_h monotonic
PASS stored never changes
PASS frame 30 == frame 9

v2_font_100 @ 60 Hz   (v2_font_100_60hz_strip.png)
frame   stored  resolved   dom_h  overlay   font              color  over
    0      150     150.0     150    150.0     31     rgb(255, 0, 0) False
    1      150     150.0     150    150.0     31     rgb(255, 0, 0) False
    2      150     150.0     150    150.0     31     rgb(255, 0, 0) False
    3      150     150.0     150    150.0     31     rgb(255, 0, 0) False
    4      150     150.0     150    150.0     31     rgb(255, 0, 0) False
    5      150     150.0     150    150.0     31     rgb(255, 0, 0) False
    6      150     150.0     150    150.0     31     rgb(255, 0, 0) False
    7      150     150.0     150    150.0     31     rgb(255, 0, 0) False
    8      150     150.0     150    150.0     31     rgb(255, 0, 0) False
    9      150     150.0     150    150.0     31     rgb(255, 0, 0) False
   30      150     150.0     150    150.0     31     rgb(255, 0, 0) False
PASS L1/L2 by frame 2 dom=overlay=settle
PASS resolved == stored (nominal)
PASS L2 dom_h monotonic
PASS stored never changes
PASS frame 30 == frame 9

v2_font_400 @ 60 Hz   (v2_font_400_60hz_strip.png)
frame   stored  resolved   dom_h  overlay   font              color  over
    0      150     150.0     168    168.0     20     rgb(255, 0, 0) False
    1      150     150.0     168    168.0     20     rgb(255, 0, 0) False
    2      150     150.0     168    168.0     20     rgb(255, 0, 0) False
    3      150     150.0     168    168.0     20     rgb(255, 0, 0) False
    4      150     150.0     168    168.0     20     rgb(255, 0, 0) False
    5      150     150.0     168    168.0     20     rgb(255, 0, 0) False
    6      150     150.0     168    168.0     20     rgb(255, 0, 0) False
    7      150     150.0     168    168.0     20     rgb(255, 0, 0) False
    8      150     150.0     168    168.0     20     rgb(255, 0, 0) False
    9      150     150.0     168    168.0     20     rgb(255, 0, 0) False
   30      150     150.0     168    168.0     20     rgb(255, 0, 0) False
PASS L1/L2 by frame 2 dom=overlay=settle
PASS resolved == stored (nominal)
PASS L2 dom_h monotonic
PASS stored never changes
PASS frame 30 == frame 9

v3_container_40 @ 60 Hz   (v3_container_40_60hz_strip.png)
frame   stored  resolved   dom_h  overlay   font              color  over
    0      150     150.0     216    216.0     60     rgb(255, 0, 0) False
    1      150     150.0     216    216.0     60     rgb(255, 0, 0) False
    2      150     150.0     216    216.0     60     rgb(255, 0, 0) False
    3      150     150.0     216    216.0     60     rgb(255, 0, 0) False
    4      150     150.0     216    216.0     60     rgb(255, 0, 0) False
    5      150     150.0     216    216.0     60     rgb(255, 0, 0) False
    6      150     150.0     216    216.0     60     rgb(255, 0, 0) False
    7      150     150.0     216    216.0     60     rgb(255, 0, 0) False
    8      150     150.0     216    216.0     60     rgb(255, 0, 0) False
    9      150     150.0     216    216.0     60     rgb(255, 0, 0) False
   30      150     150.0     216    216.0     60     rgb(255, 0, 0) False
PASS L1/L2 by frame 2 dom=overlay=settle
PASS resolved == stored (nominal)
PASS L2 dom_h monotonic
PASS stored never changes
PASS frame 30 == frame 9

v3_container_100 @ 60 Hz   (v3_container_100_60hz_strip.png)
frame   stored  resolved   dom_h  overlay   font              color  over
    0      150     150.0     300    300.0     50     rgb(255, 0, 0) False
    1      150     150.0     300    300.0     50     rgb(255, 0, 0) False
    2      150     150.0     300    300.0     50     rgb(255, 0, 0) False
    3      150     150.0     300    300.0     50     rgb(255, 0, 0) False
    4      150     150.0     300    300.0     50     rgb(255, 0, 0) False
    5      150     150.0     300    300.0     50     rgb(255, 0, 0) False
    6      150     150.0     300    300.0     50     rgb(255, 0, 0) False
    7      150     150.0     300    300.0     50     rgb(255, 0, 0) False
    8      150     150.0     300    300.0     50     rgb(255, 0, 0) False
    9      150     150.0     300    300.0     50     rgb(255, 0, 0) False
   30      150     150.0     300    300.0     50     rgb(255, 0, 0) False
PASS L1/L2 by frame 2 dom=overlay=settle
PASS resolved == stored (nominal)
PASS L2 dom_h monotonic
PASS stored never changes
PASS frame 30 == frame 9

v3_container_400 @ 60 Hz   (v3_container_400_60hz_strip.png)
frame   stored  resolved   dom_h  overlay   font              color  over
    0      150     150.0     300    300.0     25     rgb(255, 0, 0) False
    1      150     150.0     300    300.0     25     rgb(255, 0, 0) False
    2      150     150.0     300    300.0     25     rgb(255, 0, 0) False
    3      150     150.0     300    300.0     25     rgb(255, 0, 0) False
    4      150     150.0     300    300.0     25     rgb(255, 0, 0) False
    5      150     150.0     300    300.0     25     rgb(255, 0, 0) FalseThis plugin does not support propagateSizeHints()
This plugin does not support propagateSizeHints()
This plugin does not support propagateSizeHints()
This plugin does not support propagateSizeHints()
This plugin does not support propagateSizeHints()
This plugin does not support propagateSizeHints()
This plugin does not support propagateSizeHints()

    6      150     150.0     300    300.0     25     rgb(255, 0, 0) False
    7      150     150.0     300    300.0     25     rgb(255, 0, 0) False
    8      150     150.0     300    300.0     25     rgb(255, 0, 0) False
    9      150     150.0     300    300.0     25     rgb(255, 0, 0) False
   30      150     150.0     300    300.0     25     rgb(255, 0, 0) False
PASS L1/L2 by frame 2 dom=overlay=settle
PASS resolved == stored (nominal)
PASS L2 dom_h monotonic
PASS stored never changes
PASS frame 30 == frame 9

v8_top @ 60 Hz   (v8_top_60hz_strip.png)
frame   stored  resolved   dom_h  overlay   font              color  over
    0      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    1      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    2      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    3      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    4      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    5      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    6      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    7      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    8      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    9      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
   30      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
PASS L1/L2 by frame 2 dom=overlay=settle
PASS resolved == stored (nominal)
PASS L2 dom_h monotonic
PASS stored never changes
PASS frame 30 == frame 9
PASS G7 top pinned edge before=100 after=100

v8_center @ 60 Hz   (v8_center_60hz_strip.png)
frame   stored  resolved   dom_h  overlay   font              color  over
    0      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    1      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    2      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    3      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    4      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    5      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    6      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    7      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    8      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    9      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
   30      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
PASS L1/L2 by frame 2 dom=overlay=settle
PASS resolved == stored (nominal)
PASS L2 dom_h monotonic
PASS stored never changes
PASS frame 30 == frame 9
PASS G7 center pinned edge before=300.0 after=300.0

v8_bottom @ 60 Hz   (v8_bottom_60hz_strip.png)
frame   stored  resolved   dom_h  overlay   font              color  over
    0      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    1      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    2      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    3      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    4      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    5      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    6      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    7      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    8      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    9      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
   30      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
PASS L1/L2 by frame 2 dom=overlay=settle
PASS resolved == stored (nominal)
PASS L2 dom_h monotonic
PASS stored never changes
PASS frame 30 == frame 9
PASS G7 bottom pinned edge before=500 after=500

v1_grow_300 @ 30 Hz   (v1_grow_300_30hz_strip.png)
frame   stored  resolved   dom_h  overlay   font              color  over
    0      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    1      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    2      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    3      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    4      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    5      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    6      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    7      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    8      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    9      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
   30      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
PASS L1/L2 by frame 3 dom=overlay=settle
PASS resolved == stored (nominal)
PASS L2 dom_h monotonic
PASS stored never changes
PASS frame 30 == frame 9

v4_off_300 @ 30 Hz   (v4_off_300_30hz_strip.png)
frame   stored  resolved   dom_h  overlay   font              color  over
    0      150     150.0     150    150.0     60     rgb(255, 0, 0)  True
    1      150     150.0     150    150.0     60     rgb(255, 0, 0)  True
    2      150     150.0     150    150.0     60     rgb(255, 0, 0)  True
    3      150     150.0     150    150.0     60     rgb(255, 0, 0)  True
    4      150     150.0     150    150.0     60     rgb(255, 0, 0)  True
    5      150     150.0     150    150.0     60     rgb(255, 0, 0)  True
    6      150     150.0     150    150.0     60     rgb(255, 0, 0)  True
    7      150     150.0     150    150.0     60     rgb(255, 0, 0)  True
    8      150     150.0     150    150.0     60     rgb(255, 0, 0)  True
    9      150     150.0     150    150.0     60     rgb(255, 0, 0)  True
   30      150     150.0     150    150.0     60     rgb(255, 0, 0)  True
PASS L1/L2 by frame 3 dom=overlay=settle
PASS resolved == stored (nominal)
PASS stored never changes
PASS frame 30 == frame 9

v2_font_40 @ 30 Hz   (v2_font_40_30hz_strip.png)
frame   stored  resolved   dom_h  overlay   font              color  over
    0      150     150.0     150    150.0     55     rgb(255, 0, 0) False
    1      150     150.0     150    150.0     55     rgb(255, 0, 0) False
    2      150     150.0     150    150.0     55     rgb(255, 0, 0) False
    3      150     150.0     150    150.0     55     rgb(255, 0, 0) False
    4      150     150.0     150    150.0     55     rgb(255, 0, 0) False
    5      150     150.0     150    150.0     55     rgb(255, 0, 0) False
    6      150     150.0     150    150.0     55     rgb(255, 0, 0) False
    7      150     150.0     150    150.0     55     rgb(255, 0, 0) False
    8      150     150.0     150    150.0     55     rgb(255, 0, 0) False
    9      150     150.0     150    150.0     55     rgb(255, 0, 0) False
   30      150     150.0     150    150.0     55     rgb(255, 0, 0) False
PASS L1/L2 by frame 3 dom=overlay=settle
PASS resolved == stored (nominal)
PASS L2 dom_h monotonic
PASS stored never changes
PASS frame 30 == frame 9

v2_font_100 @ 30 Hz   (v2_font_100_30hz_strip.png)
frame   stored  resolved   dom_h  overlay   font              color  over
    0      150     150.0     150    150.0     31     rgb(255, 0, 0) False
    1      150     150.0     150    150.0     31     rgb(255, 0, 0) False
    2      150     150.0     150    150.0     31     rgb(255, 0, 0) False
    3      150     150.0     150    150.0     31     rgb(255, 0, 0) False
    4      150     150.0     150    150.0     31     rgb(255, 0, 0) False
    5      150     150.0     150    150.0     31     rgb(255, 0, 0) False
    6      150     150.0     150    150.0     31     rgb(255, 0, 0) False
    7      150     150.0     150    150.0     31     rgb(255, 0, 0) False
    8      150     150.0     150    150.0     31     rgb(255, 0, 0) False
    9      150     150.0     150    150.0     31     rgb(255, 0, 0) False
   30      150     150.0     150    150.0     31     rgb(255, 0, 0) False
PASS L1/L2 by frame 3 dom=overlay=settle
PASS resolved == stored (nominal)
PASS L2 dom_h monotonicThis plugin does not support propagateSizeHints()
This plugin does not support propagateSizeHints()
This plugin does not support propagateSizeHints()
This plugin does not support propagateSizeHints()
This plugin does not support propagateSizeHints()
This plugin does not support propagateSizeHints()
This plugin does not support propagateSizeHints()
This plugin does not support propagateSizeHints()

PASS stored never changes
PASS frame 30 == frame 9

v2_font_400 @ 30 Hz   (v2_font_400_30hz_strip.png)
frame   stored  resolved   dom_h  overlay   font              color  over
    0      150     150.0     168    168.0     20     rgb(255, 0, 0) False
    1      150     150.0     168    168.0     20     rgb(255, 0, 0) False
    2      150     150.0     168    168.0     20     rgb(255, 0, 0) False
    3      150     150.0     168    168.0     20     rgb(255, 0, 0) False
    4      150     150.0     168    168.0     20     rgb(255, 0, 0) False
    5      150     150.0     168    168.0     20     rgb(255, 0, 0) False
    6      150     150.0     168    168.0     20     rgb(255, 0, 0) False
    7      150     150.0     168    168.0     20     rgb(255, 0, 0) False
    8      150     150.0     168    168.0     20     rgb(255, 0, 0) False
    9      150     150.0     168    168.0     20     rgb(255, 0, 0) False
   30      150     150.0     168    168.0     20     rgb(255, 0, 0) False
PASS L1/L2 by frame 3 dom=overlay=settle
PASS resolved == stored (nominal)
PASS L2 dom_h monotonic
PASS stored never changes
PASS frame 30 == frame 9

v3_container_40 @ 30 Hz   (v3_container_40_30hz_strip.png)
frame   stored  resolved   dom_h  overlay   font              color  over
    0      150     150.0     216    216.0     60     rgb(255, 0, 0) False
    1      150     150.0     216    216.0     60     rgb(255, 0, 0) False
    2      150     150.0     216    216.0     60     rgb(255, 0, 0) False
    3      150     150.0     216    216.0     60     rgb(255, 0, 0) False
    4      150     150.0     216    216.0     60     rgb(255, 0, 0) False
    5      150     150.0     216    216.0     60     rgb(255, 0, 0) False
    6      150     150.0     216    216.0     60     rgb(255, 0, 0) False
    7      150     150.0     216    216.0     60     rgb(255, 0, 0) False
    8      150     150.0     216    216.0     60     rgb(255, 0, 0) False
    9      150     150.0     216    216.0     60     rgb(255, 0, 0) False
   30      150     150.0     216    216.0     60     rgb(255, 0, 0) False
PASS L1/L2 by frame 3 dom=overlay=settle
PASS resolved == stored (nominal)
PASS L2 dom_h monotonic
PASS stored never changes
PASS frame 30 == frame 9

v3_container_100 @ 30 Hz   (v3_container_100_30hz_strip.png)
frame   stored  resolved   dom_h  overlay   font              color  over
    0      150     150.0     300    300.0     50     rgb(255, 0, 0) False
    1      150     150.0     300    300.0     50     rgb(255, 0, 0) False
    2      150     150.0     300    300.0     50     rgb(255, 0, 0) False
    3      150     150.0     300    300.0     50     rgb(255, 0, 0) False
    4      150     150.0     300    300.0     50     rgb(255, 0, 0) False
    5      150     150.0     300    300.0     50     rgb(255, 0, 0) False
    6      150     150.0     300    300.0     50     rgb(255, 0, 0) False
    7      150     150.0     300    300.0     50     rgb(255, 0, 0) False
    8      150     150.0     300    300.0     50     rgb(255, 0, 0) False
    9      150     150.0     300    300.0     50     rgb(255, 0, 0) False
   30      150     150.0     300    300.0     50     rgb(255, 0, 0) False
PASS L1/L2 by frame 3 dom=overlay=settle
PASS resolved == stored (nominal)
PASS L2 dom_h monotonic
PASS stored never changes
PASS frame 30 == frame 9

v3_container_400 @ 30 Hz   (v3_container_400_30hz_strip.png)
frame   stored  resolved   dom_h  overlay   font              color  over
    0      150     150.0     300    300.0     25     rgb(255, 0, 0) False
    1      150     150.0     300    300.0     25     rgb(255, 0, 0) False
    2      150     150.0     300    300.0     25     rgb(255, 0, 0) False
    3      150     150.0     300    300.0     25     rgb(255, 0, 0) False
    4      150     150.0     300    300.0     25     rgb(255, 0, 0) False
    5      150     150.0     300    300.0     25     rgb(255, 0, 0) False
    6      150     150.0     300    300.0     25     rgb(255, 0, 0) False
    7      150     150.0     300    300.0     25     rgb(255, 0, 0) False
    8      150     150.0     300    300.0     25     rgb(255, 0, 0) False
    9      150     150.0     300    300.0     25     rgb(255, 0, 0) False
   30      150     150.0     300    300.0     25     rgb(255, 0, 0) False
PASS L1/L2 by frame 3 dom=overlay=settle
PASS resolved == stored (nominal)
PASS L2 dom_h monotonic
PASS stored never changes
PASS frame 30 == frame 9

v8_top @ 30 Hz   (v8_top_30hz_strip.png)
frame   stored  resolved   dom_h  overlay   font              color  over
    0      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    1      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    2      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    3      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    4      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    5      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    6      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    7      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    8      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    9      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
   30      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
PASS L1/L2 by frame 3 dom=overlay=settle
PASS resolved == stored (nominal)
PASS L2 dom_h monotonic
PASS stored never changes
PASS frame 30 == frame 9
PASS G7 top pinned edge before=100 after=100

v8_center @ 30 Hz   (v8_center_30hz_strip.png)
frame   stored  resolved   dom_h  overlay   font              color  over
    0      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    1      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    2      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    3      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    4      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    5      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    6      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    7      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    8      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    9      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
   30      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
PASS L1/L2 by frame 3 dom=overlay=settle
PASS resolved == stored (nominal)
PASS L2 dom_h monotonic
PASS stored never changes
PASS frame 30 == frame 9
PASS G7 center pinned edge before=300.0 after=300.0

v8_bottom @ 30 Hz   (v8_bottom_30hz_strip.png)
frame   stored  resolved   dom_h  overlay   font              color  over
    0      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    1      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    2      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    3      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    4      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    5      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    6      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    7      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    8      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
    9      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
   30      150     150.0     300    300.0     60     rgb(255, 0, 0)  True
PASS L1/L2 by frame 3 dom=overlay=settle
PASS resolved == stored (nominal)
PASS L2 dom_h monotonic
PASS stored never changes
PASS frame 30 == frame 9
PASS G7 bottom pinned edge before=500 after=500

v7_panel_height @ 60 Hz   (v7_panel_height_60hz_strip.png)
frame   stored  resolved   dom_h  overlay   font              color  over
    0      120     120.0     120    120.0     60     rgb(255, 0, 0) False
    1      120     120.0     120    120.0     60     rgb(255, 0, 0) False
    2      120     120.0     120    120.0     60     rgb(255, 0, 0) FalseThis plugin does not support propagateSizeHints()
This plugin does not support propagateSizeHints()
This plugin does not support propagateSizeHints()
This plugin does not support propagateSizeHints()
This plugin does not support grabbing the mouse
This plugin does not support grabbing the mouse

    3      120     120.0     120    120.0     60     rgb(255, 0, 0) False
    4      120     120.0     120    120.0     60     rgb(255, 0, 0) False
    5      120     120.0     120    120.0     60     rgb(255, 0, 0) False
    6      120     120.0     120    120.0     60     rgb(255, 0, 0) False
    7      120     120.0     120    120.0     60     rgb(255, 0, 0) False
    8      120     120.0     120    120.0     60     rgb(255, 0, 0) False
    9      120     120.0     120    120.0     60     rgb(255, 0, 0) False
   30      120     120.0     120    120.0     60     rgb(255, 0, 0) False
PASS L1/L2 by frame 2 dom=overlay=settle
PASS resolved == stored (nominal)
PASS stored never changes
PASS frame 30 == frame 9

V5 new container {"type": "none", "autosize": false, "max_height": null}
V5 new text block {"visible": true, "color": "#f8fafc", "font_family": "'Nunito', sans-serif", "size": 40, "min_size": 4, "weight": 700, "line_height": 1.2, "letter_spacing": "-0.01em", "word_spacing": 0, "text_shadow": "0 4px 12px rgba(0,0,0,0.4)", "text_outline": "none", "text_transform": "original", "text_align": "center", "font_style": "normal", "underline": false, "text_decoration": "none", "opacity": 1.0, "max_lines": null, "direction": "ltr", "margin_top": 0, "margin_right": 0, "margin_bottom": 24, "margin_left": 0, "padding": 0, "padding_top": 0, "padding_right": 0, "padding_bottom": 0, "padding_left": 0, "autosize": true, "autosize_order": "font-first"}
V5 edited keys 25 new keys 78 missing []
V5 new container DOM at rest {"font":40,"color":"rgb(248, 250, 252)"}
V5 stored text size 40 color #f8fafc autosize True container autosize False

V6 off /home/itorousa/Documents/Code/rhemacast/docs/screenshots/s8/v6_rows_off.png
V6 on /home/itorousa/Documents/Code/rhemacast/docs/screenshots/s8/v6_rows_on.png
V9 char 'a': dom 150 overlay 150.0 PASS
V9 char 'b': dom 150 overlay 150.0 PASS
V9 char 'c': dom 150 overlay 150.0 PASS
V9 char 'd': dom 150 overlay 150.0 PASS
V9 char 'e': dom 150 overlay 150.0 PASS
V9 char 'f': dom 150 overlay 150.0 PASS
V9 char 'g': dom 150 overlay 150.0 PASS
V9 char 'h': dom 150 overlay 150.0 PASS
V9 char 'i': dom 150 overlay 150.0 PASS
V9 char 'j': dom 150 overlay 150.0 PASS
V9 (no text field in the designer; payload path used)

V10 NO document undo (ThemeDocument has no undo stack); Ctrl+Z after growth: before 300 after 300 autosize True

RESULTS {
  "V1@60": true,
  "V4@60": true,
  "font-first/40@60": true,
  "font-first/100@60": true,
  "font-first/400@60": true,
  "container-first/40@60": true,
  "container-first/100@60": true,
  "container-first/400@60": true,
  "anchor/top@60": true,
  "anchor/center@60": true,
  "anchor/bottom@60": true,
  "V1@30": true,
  "V4@30": true,
  "font-first/40@30": true,
  "font-first/100@30": true,
  "font-first/400@30": true,
  "container-first/40@30": true,
  "container-first/100@30": true,
  "container-first/400@30": true,
  "anchor/top@30": true,
  "anchor/center@30": true,
  "anchor/bottom@30": true,
  "V7@60": true,
  "V5": true,
  "V6": true,
  "V9": true,
  "V10": false
}
```

Frame 0 is already settled: every Python sample is a JS round trip, so it
cannot resolve sub-frame lag. The pre-fix run showed overlay 150 against DOM
300 on all 10 samples, so the fix is a real state change, not timing. The
exact first painted frame is not confirmed.

### Strip PNGs (viewed)

- `docs/screenshots/s8/v1_grow_300_60hz_strip.png`: frame 0 shows the dashed
  selection one step behind the grown black box; frames 1-30 identical.
- `docs/screenshots/s8/v1_grow_300_30hz_strip.png`: same at 30 Hz, frame 0 is
  the only mixed frame.
- `v2_font_40_60hz_strip.png` / `_30hz`: font shrinks inside the 150 box; box
  does not move at any frame.
- `v2_font_100_60hz_strip.png` / `_30hz`: same, smaller font, same box.
- `v2_font_400_60hz_strip.png` / `_30hz`: font 20 and the box grows to 168;
  frame 0 shows the shorter box, frame 1 onward the grown one.
- `v3_container_40_60hz_strip.png` / `_30hz`: box grows to 216 at font 60,
  frame 0 short, frame 1 grown.
- `v3_container_100_60hz_strip.png` / `_30hz`: box grows to 300, font about
  50, visible from frame 1.
- `v3_container_400_60hz_strip.png` / `_30hz`: box 300, font about 25, clipped
  text; frame 1 onward.
- `v4_off_300_60hz_strip.png` / `_30hz`: box stays 150, text clipped, no
  growth on any frame.
- `v7_panel_height_60hz_strip.png`: panel height 300 -> 120, overlay and text
  box follow from frame 1.
- `v8_top_60hz_strip.png` / `_30hz`: top edge fixed at y 100, box grows
  downward.
- `v8_center_60hz_strip.png` / `_30hz`: box grows both ways around the fixed
  center.
- `v8_bottom_60hz_strip.png` / `_30hz`: bottom edge fixed at 500, box grows
  upward.
- `docs/screenshots/s8/v6_rows_off.png`: no Max width/Max height labels at all.
- `docs/screenshots/s8/v6_rows_on.png`: both labels with their boxes.
- No strip for V5 (numbers only), V9 (no text field), V10 (no undo).

### A7 hand sequence (`tools/s8_handtest.py`, offscreen real window)

```
PASS create container: index 2, 33 text keys, size 40, color #f8fafc
PASS long text (text autosize on): h 210, font 21, color rgb(248,250,252)
PASS text autosize off: stored False, h 210, font 40
PASS autosize on: stored True, dom 600, overlay 600.0, agree frames 0-9
PASS autosize off: stored False, dom 210, overlay 210.0, agree 0-9
PASS autosize on: stored True, dom 600, overlay 600.0, agree 0-9
PASS order container-first: stored container-first, dom 600, overlay 600
PASS edit Size 40: stored 40, dom 600, overlay 600, agree 0-9
PASS drag a handle: x 8 -> -49.23, dom 600, overlay 600.0, agree 0-9
FAIL Ctrl+Z after growth: size 40 before and after (no document undo)
```

The drag direction was changed twice: a downward move was clamped (the grown
box already sat on the canvas edge) and then the move was smaller than the
4 px drag threshold. The final move is 20 widget px left and up, above the
threshold and inside the canvas.

The new container grew to the canvas height 600 because it has no
`max_height`; the property reference says unset max means canvas size. A
different default would be a new default, not part of S8.

### Timings (Qt harness, offscreen real window)

```
TIMING size edit to model: first 0.0 ms, median 0.0 ms, p95 0.0 ms
TIMING size edit to preview DOM: first 55.9 ms, median 57.5 ms, p95 64.9 ms
TIMING autosize toggle to model: first 0.0 ms, median 0.0 ms, p95 0.0 ms
TIMING autosize toggle to overlay match: first 41.6 ms, median 19.5 ms, p95 23.7 ms
```

Goal 20 ms per edit: the model is 0 ms, the page paint is 58 ms median (under
the 100 ms target, over the 20 ms goal). Not optimized: under the AGENTS
150 ms rule. Measurement includes one JS round trip per poll, so it is an
upper bound. Logged in `docs/PERF_LOG.md`.

### Regression after the fixes

```
48 passed in 215.99 s
tools/autosize_table.py: font-first 400 = font 20 / height 168;
container-first 400 = font 25 / height 300; ORDER ASSERTS PASS
```

Files: `test_s4a1_height_growth`, `test_s4a2_fit_cache`,
`test_s4a2_pin_invariance`, `test_s6a_font_section`, `test_s6a_clamping`,
`test_s6b_nominal_cap`, `test_s6c_boundaries`,
`test_phase_b_renderer_parity`, `test_text_page_grouping`,
`test_s3b_container_autosize`, `test_text_panel_width`. S8 14/14 and S7a 4/4
after a clean rerun. The earlier combined A7 + pytest attempt failed 4 S8
tests with "preview page never loaded" (localhost port contention); the
standalone rerun passed.

### Rewritten files

- `display/display.js`, `ui/widgets/display_view.py` (shared block:
  `window._rcPaintSerial` publication, same bytes in both)
- `ui/widgets/theme_preview.py`, `ui/widgets/theme_designer/container_workspace.py`,
  `property_editor.py`, `document.py`
- `tests/test_s7a_growth_overlay.py` (expectation `_overlay_update_count`),
  `tests/test_s8_live_state.py`
- `tools/frame_capture.py`, `tools/s8_handtest.py` (new)
- `docs/theme_designer_spec.md`, `docs/theme_file_reference.md`,
  `docs/PERF_LOG.md`, `docs/WORK_QUEUE.md`
- `docs/screenshots/s8/*.png`

Bundled themes and fixtures needed no change: the model gained no key.

### Ambiguous choices

- A new container stores `autosize: false` and `autosize_order: font-first`,
  so the panel and the renderer agree and the operator turns growth on.
- With Autosize on and no `max_height`, growth stops at the canvas height.
- The overlay receives painted rects only; the preview theme is never written
  back with a grown height.
- V9 uses the payload path because no text field exists in the designer.

### Not confirmed

- Real xcb window: not used. `xvfb-run`/`Xvfb` are absent, so every run is the
  offscreen platform with QtWebEngine. The web view paints (probe grab pixel
  `#00ff00`), but the compositor frame index is not observable. Mark pixel
  items "offscreen-real-window".
- Sub-frame lag: not resolvable with a JS-round-trip sampler.
- The 4 failures in the combined A7+pytest run were localhost port contention;
  the standalone S8 rerun passed 14/14. The combined run is not the evidence.

### Known failing tests left untouched

`test_external_edit_reloads_the_dropdown_and_the_document`,
`test_external_edit_does_not_clobber_unsaved_edits`, six drag tests in
`tests/test_theme_designer_stage.py`, `test_baseline_move_alignment`,
`test_container_selection_drives_animation_panel`,
`test_page_markup_has_the_border_layer`, `test_phase9_ui`, two failures in
`test_theme_v2_designer_roundtrip`.

### Byte-identical shared block

```
embedded shared block bytes: 229425
display.js shared block bytes: 229425
BYTE-IDENTICAL: shared block matches exactly after the known page-only font preamble and connect() line
```

The only differences between the two files are the page-only font preload
preamble in `display_view.py` and `connect()` placement, both present before
S8. The new `window._rcPaintSerial` line is in both.

### Git log of this run

```
3429b02 S8 item1: failing live-state tests (measured failures)
7b1fb6f S8: hide whole property rows (B4)
423b089 S8: new containers through the normalization path (B1/L4)
9bd782e S8: painted rects reach the overlay after the paint (B1/B2/B3)
this commit: S8 frame protocol, A7 hand sequence, findings and timings
```

Branch `wip/text-groups`. Working tree clean at this commit. Not pushed, no stash.
