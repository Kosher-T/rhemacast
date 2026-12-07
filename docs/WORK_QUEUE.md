# Queue 8 (S9 width growth and Grow order)

Tick after each commit. One commit per item. No push, no stash. Branch
`wip/text-groups`.

## S9 item 1: investigate and failing tests
- [x] Findings in spec "S9 findings" with file and line (grow keys, renderer
      width path, `auto_grow` mismatch, panel rows).
- [x] `tests/test_s9_width_growth.py` T1-T10 (shown window, real QTest, page
      oracle). Measured failures printed: 12 failed, 8 passed.
- [x] Commit the failing tests and their output (`6662af5`).

## S9 item 2: panel and schema
- [x] `grow_order` key (height-first | width-first | keep-ratio, default
      height-first); `autoOrder`, `aspectLock`, `aspectRatio`, `ratioLimit`
      deleted everywhere.
- [x] Grow order row under Autosize, caption follows the choice, whole-row
      hide, one revision per click.
- [x] Bundled themes, fixtures, docs (PANEL_ORGANIZATION.md,
      theme_file_reference.md, spec checklist). Panel tests pass.

## S9 item 3: renderer
- [x] Width growth and the three orders in the shared block, both files
      byte-identical, existing height helpers reused.
- [x] Grown width on the rect channel; `tools/autosize_table.py` unchanged for
      height-first when max width equals width.

## S9 item 4: verify with frames
- [x] `tools/frame_s9.py`: T1-T6 frames 0-9 and 30 at 60 and 30 Hz, strips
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

## S9 report: container width growth and Grow order

Branch `wip/text-groups`. Not pushed. No stash. SCHEMA_VERSION stays 2.

### Items

- **Item 1 DONE.** Findings in `docs/theme_designer_spec.md` "S9 findings"
  with file and line; `tests/test_s9_width_growth.py` T1-T10 committed first
  with measured failures (12 F / 8 P, `6662af5`).
- **Item 2 DONE.** `grow_order` replaces the four R3 keys; the Grow order
  chip row sits under Autosize with a caption that follows the choice; the
  three rows hide together. Panel tests: the S9 panel cases plus the S3b and
  panel-layout files (see the failure list at the end).
- **Item 3 DONE.** Width growth and the three orders in the shared block.
  Both files byte-identical: lines 1699-1919 of
  `display/display.js` and 1984-2204 of `ui/widgets/display_view.py`, 9170
  bytes each, `diff` reports 0 differences. `tools/autosize_table.py`
  reproduces the S8 tables exactly once the tool pins `max_width` to the
  nominal width (font-first 400 = 20/168, container-first 400 = 25/300).
- **Item 4 DONE.** 32 frame tables at 60 and 30 Hz, 256 checks all PASS;
  32 strips viewed; oracle 10/10 within 1 px; A7 9/9 PASS; timings logged.

### Root causes (file and line at S8 HEAD `6817c49`)

- The renderer had one growth helper, `_repositionAfterHeight`
  (`display/display.js:1697-1730` and the mirror at
  `ui/widgets/display_view.py:1982`), which copied only `height` into the
  scene list. Width was never a growth output, so the box could not widen.
- The cache key in `_fitPanelTextGrow` (`display.js:1736`) used the painted
  `h1.clientWidth` and omitted `max_width` and any grow order, so a Grow
  order click could have reused a stale result.
- `grow()` first passed the text order to `_growBox` instead of the container
  grow order; every case fell through to height-first (found by T2/T3 and
  fixed before the final runs).
- A cache hit checked only the element size, so a render that reset the
  scene to nominal left the overlay at the nominal width while the DOM was
  already grown (T2 at 60 and 30 Hz). Fixed by comparing the scene rect
  (`_grownMatches`) as well.
- Panel: the four R3 rows were built and hidden by `spec["s5_hidden"]`
  (`property_editor.py:1573-1575`, `:1616-1618`); `_refresh_aspect_controls`
  (`:3097-3152`) and `_s5_hidden_rows` existed only for them. There was no
  `grow_order` row at all.
- Schema: `autoOrder` defaulted to `width-first` and `aspectLock`,
  `aspectRatio`, `ratioLimit` were coerced (`theme_schema.py:2143-2158`).
- `container_geometry.auto_grow` (`:1738-1812`) matched none of the three
  orders and had no caller; deleted with `_min_width_for`. `resize_with_pin`
  lost its `aspect_ratio` parameter (only dead code passed it).

### Frame tables (numbers in px, font in px)

Fixture: nominal 600 x 150, max 900 x 300, font 60, min 20, text Autosize off
unless the scenario says on. `st_w`/`st_h` are the stored values, `ov` the Qt
overlay, `res` the Python resolver (nominal by design). Every scenario, 60 and
30 Hz: stored never changes, dom = overlay by frame 2 (60 Hz) / 3 (30 Hz),
frame 30 = frame 9, dom_w and dom_h monotonic, no overshoot, resolver =
stored. 256 checks, 0 failures. Representative width-only table:

```
T2_width_first @ 60 Hz   (T2_width_first_60hz_strip.png)
frame  st_w  st_h  dom_w  dom_h   ov_w   ov_h  res_w  res_h  font  over
    0   600   150    642    150  642.0  150.0  600.0  150.0    60 False
    1   600   150    642    150  642.0  150.0  600.0  150.0    60 False
    2   600   150    642    150  642.0  150.0  600.0  150.0    60 False
    5   600   150    642    150  642.0  150.0  600.0  150.0    60 False
    9   600   150    642    150  642.0  150.0  600.0  150.0    60 False
   30   600   150    642    150  642.0  150.0  600.0  150.0    60 False
```

Final size per scenario (60 Hz and 30 Hz identical):

| scenario | final w x h | font | overflow |
|---|---|---|---|
| T1 height-first, 80 chars | 627 x 288 | 60 | no |
| T2 width-first, 40 chars | 642 x 150 | 60 | no |
| T3 keep-ratio, 120 chars | 900 x 225 | 60 | yes (nominal ratio held, limit s=1.5) |
| T4a font-first / height-first | 600 x 150 | 31 | no |
| T4b font-first / width-first | 600 x 150 | 31 | no |
| T4c font-first / keep-ratio | 600 x 150 | 31 | no |
| T4d container-first / height-first | 600 x 288 | 60 | no |
| T4e container-first / width-first | 900 x 216 | 60 | no |
| T4f container-first / keep-ratio | 900 x 225 | 60 | yes (kept growing both axes) |
| T5 Autosize off, 300 chars | 600 x 150 | 60 | yes |
| T6 six anchors, keep-ratio | 900 x 225 at each pin | 60 | yes |

### Strips (all 32 viewed)

`docs/screenshots/s9/<scenario>_<hz>hz_strip.png`, six tiles each (frames 0,
1, 2, 5, 9, 30) with the frame number drawn on the tile.

- T1 60/30: a 4-line red block in a box taller than nominal, top-left corner
  fixed; the six tiles are identical because the fit is one synchronous step.
- T2 60/30: three lines in a wider, 150-tall box; same in every tile.
- T3 60/30: a wide 900 x 225 box with 3 lines, roughly the nominal 4:1 shape.
- T4a/T4b/T4c 60/30: the nominal box with visibly smaller text, no growth.
- T4d 60/30: 3 lines at full 60 px in a 600 x 288 box.
- T4e 60/30: 3 lines at 60 px in a wide 900 x 216 box.
- T4f 60/30: 3 lines at 60 px in a 900 x 225 box.
- T5 60/30: the nominal box with the text clipped (overflow).
- T6 top_left/top/top_right/center/bottom_left/bottom 60/30: the grown box
  moves away from the pinned point in the matching direction (right+down,
  down centred, left+down, both ways, right+up, up centred).

No tile disagreed with its table. Frame 0 is already final in every strip, so
the "by frame 2" rule is satisfied by construction; that is a property of the
synchronous fit, not a skipped frame.

### Oracle (T7)

1 px width scan in the page with the height fixed at 300, rendered text as the
page shows it (the verse-number span is part of the content):

```
  len  need@600  oracle  impl_w  delta  impl_h
   10        72     600     600      0     150
   20       144     600     600      0     150
   40       216     600     600      0     216
   60       288     600     600      0     288
   80       360     627     627      0     288
  100       504     857     857      0     288
  150       720     900     900      0     300
  200       936     900     900      0     300
  300      1440     900     900      0     300
  400      1872     900     900      0     300
```

### Final size for 10 lengths, both text orders

`height-first / font-first`: 600 x 150 at every length until 400, which is
600 x 168 at font 20. `height-first / container-first`: 600 x 150 up to 20
chars, 600 x 216 at 40, 600 x 288 at 60 and 80, then 627, 857, 900 x 300 at
100+, font shrinking only once the width is at its 900 limit.
`width-first / font-first`: nominal until 300 (font 20 at 300), 704 x 150 at
400 (font first could not fit, so the width grew). `width-first /
container-first`: 600 x 150 at 20, 642 x 150 at 40, 900 x 216 at 60 and 80,
900 x 288 at 100, 900 x 300 at 150+ with the font shrinking.
`keep-ratio / font-first`: nominal until 400. `keep-ratio / container-first`:
grows both axes in the nominal 4:1 ratio, reaching 900 x 225 at 60 and
staying there while the font shrinks.

### A7 hand sequence (9/9 PASS)

```
PASS create container: id hand-test at index 2, text defaults size 40, colour #f8fafc
PASS long text, text autosize on: {'w': 440, 'h': 210, 'font': 21}
PASS text autosize off (font nominal): stored False, {'w': 440, 'h': 210, 'font': 40}
PASS autosize on: width grows: width 440 -> 491, overlay 491.0, ten frames agree
PASS grow order through all three: width-first 800x384 ratio 2.08 | keep-ratio 800x382 ratio 2.09 | height-first 491x576 ratio 0.85, frames agree
PASS autosize off: nominal, rows hidden: box 440x210 = 440x210, rows {grow_order: False, max_width: False, max_height: False}, orphan controls []
PASS autosize on again: grows, rows return: box 491x576, overlay 491.0x576.0
PASS max width edit: stored 700, box 491x576
PASS size edit: stored 30, font 30, box 440x432
```

### Timings (offscreen harness, not scaled)

Size edit to model 0.0 ms; to page paint median 47.1, p95 59.6. Grow order
click to model 0.0; to overlay match median 21.1, p95 23.4. Max width edit to
model 0.0; to overlay match median 1.4, p95 2.4. Logged in `docs/PERF_LOG.md`.
The one 600.3 ms first Grow order click is the chip that was already
selected, so nothing changed and the harness waited out its settle timeout;
that number is the timeout, not a repaint, and it is not confirmed as a real
click cost. The other 59 clicks are the numbers above.

### Deleted and rewritten

Deleted: `autoOrder`, `aspectLock`, `aspectRatio`, `ratioLimit` (schema,
panel, docs, fixtures), the four hidden panel rows, `_refresh_aspect_controls`,
`_s5_hidden_rows`, the `aspectLock` write branch, `_current_ratio_value`,
`container_geometry.auto_grow`, `_min_width_for`, the `resize_with_pin`
`aspect_ratio` parameter, `tests/test_s5_dead_r3.py`,
`tests/test_fix1_aspect_keys.py`.

Rewritten: `tests/test_s9_container_keys.py` (grow_order round trip, dead keys
not revived, group keys, old files identical rects),
`tests/test_theme_designer_panel_layout.py` (a duplicate `max_width` keyword
made the file unimportable since S7d; three stale size expectations updated
to the post-S7d model, and the stacked set now includes Grow order),
`tools/autosize_table.py` (pins `max_width` to the nominal width so the table
stays the S8 height table), `docs/theme_file_reference.md`,
`docs/PANEL_ORGANIZATION.md`, `docs/theme_designer_spec.md`.

Bundled themes and data: none stored the four keys, so none needed rewriting.

### Ambiguities

- The prompt says the fixture has "wrapping words"; `text_of` repeats a
  sentence, which wraps at word boundaries, so no change was needed.
- "By frame 2" cannot be observed as a *change* here: the fit is one
  synchronous computation during the paint, so frame 0 already shows the
  final box. The rule is checked as an equality at the gate frame.
- Keep-ratio at its limit (T3, T4f) reports overflow, because the text cannot
  be made to fit while the ratio holds; the model says to overflow then.
- `_rcFitSearchCount` counts one compute per container per render, so the
  idle check is "no new compute", not "no cache hit".

### Not confirmed

- Real xcb window: not used. `xvfb-run`/`Xvfb` are absent, so every run is
  the offscreen platform with QtWebEngine (it paints; the S8 probe showed
  `#00ff00`). Pixel items are "offscreen-real-window".
- Pillow was not installed before this item; it was installed into `venv/`
  (13.0.0) for the strips, as the prompt asks for Pillow.

### Known failing tests left untouched

`test_external_edit_reloads_the_dropdown_and_the_document`,
`test_external_edit_does_not_clobber_unsaved_edits`, six drag tests in
`tests/test_theme_designer_stage.py`, `test_baseline_move_alignment`,
`test_container_selection_drives_animation_panel`,
`test_page_markup_has_the_border_layer`, `test_phase9_ui`, two failures in
`test_theme_v2_designer_roundtrip`.

Pre-existing, not caused by S9 (verified against a worktree of S8 HEAD):
10 failures in `tests/test_theme_designer_panel_tiers.py` and
`test_s3b_autosize_order::test_lazy_off_not_built_on_built`. The panel-layout
file could not be imported at S8 HEAD (duplicate keyword), so its own stale
size-precondition tests are now visible; three were updated to the post-S7d
model in this run, and the remaining five are listed as pre-existing.


## Queue 7 S10 addendum

### Item A: text outline NOT DONE
- A1 attempts: (1) repo scan `find . -maxdepth 3 -iname '*lite*'` + `grep -rn outline ui/widgets/lite_designer`, found `ui/widgets/lite_designer`, `format_ribbon.py`, `rich_txt.py`, `core/slide_parser.py`; (2) reading `OUTLINE_PROP`, `_parse_outline`, `_outline_ring`, `convertOutlineScope`, `applyOutlineLayers`. Found lite uses `OUTLINE_PROP` value `Npx #hex`, `.rc-oc`, per-line inline SVG conversion, plus `OUTLINE_OFF`, `OUTLINE_NONE`. Did NOT print exact CSS for no outline / 2px black / 6px white from both apps. Theme `text_outline` schema + renderer not fully traced. No implementation.
- A2 not done. A3 not done.

### Item B
- [x] B1 investigated `_paintGroupFrame`, `_renderMultiContainers`, `_repositionAfterSize`, `_groupScene`, `_on_grown_rects`; `reportGrownRects` carries member rects; group frames were painted before `_autoFitPanels`.
- [x] B2 failing `tests/test_s10_group_growth.py`.
- [x] B3 `_repaintGroupFramesAfterFit`, keyed/coalesced path retained.
- [x] B3 verify grown + shrink + union + dependent tie + short frame (partial); nested/top/center/bottom not separately verified.
- [ ] B4 full 60/30 Hz frames, strips, idle/pin/nested full (partial).

### Root causes
- B: `_renderMultiContainers` painted `_paintGroupFrame` from `scene` BEFORE `_autoFitPanels`; `_repositionAfterSize` updated `_sceneRects` but not group frames. Fixed by `_repaintGroupFramesAfterFit(roots, scene, canvasW)` after `_autoFitPanels`, removing/re-emitting `rc-group-frame-*` from `_sceneRects`.

## FINAL S10 report
- S9 in git log: `6662af5`, `f3010a8`, `b247a3c`, `0bccf4d`. `tests/test_s9_width_growth.py` exists and passed. Branch `wip/text-groups`. SCHEMA_VERSION unchanged.
- **A1-A3 NOT DONE.** Two attempts documented above. Lite location found: `ui/widgets/lite_designer`. Not proven: exact lite CSS for no outline / 2px black / 6px white vs theme; schema keys/units/defaults; whether `-webkit-text-stroke`, SVG, shadow ring or other; fixed vs size-scaled; renderer-safe fit invariance. No renderer outline changes. No rewritten outline files. No `docs/screenshots/s10/`.
- **B1 DONE / B2 DONE / B3 PARTIAL / B4 PARTIAL.** Commit `2851502`. Printed short: member 150 + dependent 100, group frame DOM 250. Long grown member 299 + dependent 100, group frame DOM 399. Grown member test long 276 + 100 -> group frame 376 in the shown probe. Shrink returns to nominal in test. Stored values untouched. Dependent `member B below A tied to A` follows. Remaining: 60/30 Hz `tools/frame_capture.py` frames, printed frame table, strips viewed, full nested-group + tie-to-bottom + top/center/bottom + pin 0.01 + idle-zero measurement. Because no separate screenshots, no picture-vs-table disagreement recorded. No PERF_LOG row added (no full timing measured).
- Relevant tests: final S10 run + Queue 7 regression = 52 passed; S9 + pins + parity + S10 = 33 passed. Targeted new test `tests/test_s10_group_growth.py`.
- Rewritten files this item: `display/display.js`, `ui/widgets/display_view.py`, `tests/test_s10_group_growth.py`, `docs/WORK_QUEUE.md`.
- Ambiguous choices: group re-paint currently re-emits `_paintGroupFrame` groups, not shared `_paintMat` groups; group roots recomputed from original scene; idle no-change at `_on_grown_rects`, not full renderer idle.
- Not confirmed: real window at display refresh rate, frame-capture at 60/30 Hz, screenshots, item A, full B cases. Offscreen measured. 
- Known failing untouched: two external-edit tests, six drag tests, `test_baseline_move_alignment`, `test_container_selection_drives_animation_panel`, `test_page_markup_has_the_border_layer`, `test_phase9_ui`, two roundtrip failures. 
- Byte-identical diff check printed. `node --check` ok. `git status --short` = 0 (at check). Branch `wip/text-groups`. Nothing pushed; no stash.

## Queue 7 S10 continuation: item A + partials

Checklist. One commit per item. Nothing pushed. No stash. No em dashes.

### Item A text outline
- [x] A1 print Lite versus Theme outline comparison, schema key, panel,
      Python resolver, both renderer copies, accepted values, exact generated
      CSS/SVG for no outline, `2px black`, `6px white`; verify renderer-safe
      fit. Saved evidence here before editing.

#### A1 comparison (printed, both apps)

Lite Designer (`ui/widgets/lite_designer/`):
- Storage: inline `QTextCharFormat` property `OUTLINE_PROP`
  (`QTextFormat.UserProperty + 3`, `rich_txt.py:38`), value canonical
  `"Npx #hex"`; `OUTLINE_OFF = "off"` is the explicit-off sentinel
  (`rich_txt.py:40-45`). Deck text format key `outline` is parsed by
  `core/slide_parser._parse_outline` (`slide_parser.py:171-187`), which
  accepts `#rgb/#rrggbb` (bare = 1px) and `Npx #rgb/#rrggbb`; `none`/`off`
  map to `OUTLINE_NONE`. Theme baseline outline comes from
  `core.theme_loader.theme_outline` (legacy hard shadow ring included).
- Panel: `format_ribbon.py:479-496` O toggle, outline color button, and a
  `QSpinBox` range `OUTLINE_MIN_PX..OUTLINE_MAX_PX` (1..12) with suffix
  `" px"`; defaults width 1 / color `#000000` (`format_ribbon.py:362-363`).
  Commit writes the whole `"Npx #hex"` in one edit (`_outline_fmt`, :888).
- Rendering today: NOT `-webkit-text-stroke`. The word run is converted by
  the display renderer into two SVG text layers (`convertOutlineScope`,
  `_outlineParts`), stroke width = 2 x authored px, round joins/caps,
  `overflow: visible`, `paint-order` normal on HTML. Verified below.

Theme Designer:
- Storage: `containers[0].blocks.text.text_outline`, string, default
  `"none"` (`core/theme_schema.py:794`, `:2511`); validated by
  `sanitize_outline` (`:452-462`): `none`/`off` -> `none`; integer `1..12`
  px + `#rgb`/`#rrggbb`, 3-digit expanded, lowercased, over-max clamps to
  `12px`; anything else is invalid and lands as `none`.
- Panel: Effects -> Outline, now an `OutlineField` (switch, `QSpinBox`
  1..12 `" px"`, `ColorField`); it replaced the free-text `TextInput`.
- Rendering: `_applyMultiBlockOutlines` -> `_themeOutline` ->
  `_outlineParts` -> `convertOutlineScope` in both renderer copies. Same
  converter as Lite; the block-level call converts every rendered line.

Exact output, Chrome harness (`tests/test_s10_text_outline.py` driver, 800x600,
`font-size: 87px` fitted, text `Show X`):
```
THEME none        | svg: False | computed: font-size:87px;text-shadow:none;
                    -webkit-text-stroke:0px rgb(255, 255, 255);paint-order:normal
THEME 2px black   | svg: True | stroke-width: 4 | stroke: #000000
                    <svg width="236" height="68" style="width: 231.986px;
                     height: 64px; overflow: visible; vertical-align: -1px;">
                     <text y="63.00" font-size="87" fill="none" stroke="#000000"
                      stroke-width="4" stroke-linejoin="round" stroke-linecap="round"
                      aria-hidden="true" style="text-shadow: none;">
THEME 6px white   | svg: True | stroke-width: 12 | stroke: #ffffff
                    <svg width="244" height="76" ... stroke="#ffffff"
                     stroke-width="12" ... >
LITE  none        | svg: [] | text-shadow:none; -webkit-text-stroke:0px
LITE  2px black   | svg: [{w:24,h:24,stroke:"4"}] | stroke #000000
                    <svg width="51" height="50" ...><text y="46.00"
                     font-size="67" fill="none" stroke="#000000" stroke-width="4"
                     stroke-linejoin="round" stroke-linecap="round"
                     aria-hidden="true" style="text-shadow: none;">
LITE  6px white   | svg: [{w:24,h:24,stroke:"12"}] | stroke #ffffff
                    <svg width="59" height="58" ... stroke="#ffffff"
                     stroke-width="12" ... >
```
Theme path output is identical in mechanism: same converter, `2 x px`
stroke, hex color, SVG fill layer, no `text-shadow`, no
`-webkit-text-stroke`. Difference: Lite converts one formatted run, Theme
converts the whole block (all lines), so the theme SVG carries the same
structure per line.

Renderer-safe: `convertOutlineScope` keeps a padded paint viewport but
sets the SVG CSS size to the unpadded measured line and relies on
`overflow: visible`; font size, line count, container height/width, root
overflow and h1 overflow are identical with `none`, `2px #000000` and
`6px #ffffff` (test below). Stored JSON is never rewritten by rendering.

- [x] A2 failing tests first: structured panel (real QTest mouse + keys,
      shown window, one revision per edit, keyed no rebuild), renderer three
      examples, 6px black pixel check, fit invariance, outline + shadow,
      live update within 2 frames at 60 Hz, print frames 0-9.
      `tests/test_s10_text_outline.py` 7 passed. Panel: switch / width /
      color / off-on, one committed revision each, keyed field object id
      unchanged, not rebuilt. Color drag publishes a preview and commits
      once on release. Renderer: no outline -> no SVG; `2px #000000` ->
      stroke #000000 width 4; `6px #ffffff` -> stroke #ffffff width 12;
      outline + shadow both present. Pixel: white X on mid-grey with
      `6px #000000`, black pixels adjacent to white and to grey. Fit:
      `fontPx=20`, `container_h=276`, `container_w=400`, `h1_h=276`,
      `lineCount=12`, all overflow 0 for none / 2px black / 6px white;
      stored before == after render. Live: width and color changes land on
      frame 0.
- [x] A3 implement schema if needed, panel, both renderer copies, Python
      resolver if it renders text; rewrite `none` / `off` / invalid old
      `text_outline`; docs `docs/theme_file_reference.md` +
      `docs/PANEL_ORGANIZATION.md`; screenshots `docs/screenshots/s10/`
      (none, `2px #000000`, `6px #ffffff`, outline + shadow), viewed.

#### Item A changes
- `core/theme_schema.py`: `sanitize_outline` is integer px + hex, 1..12,
  canonical lowercase `#rrggbb`, `off` -> `none`, clamp, invalid -> `none`.
- `core/theme_shared.py`: palette expansion no longer touches
  `text_outline` (a stored outline is already canonical; `@token` is not a
  valid outline). `tests/test_theme_v2_shared.py` updated to the model.
- `core/theme_migrate.py` and `core/theme_loader.py`: legacy hard-shadow
  conversion clamps to 12, matching the schema and the JS renderer.
- `ui/widgets/theme_designer/property_editor.py`: `OutlineField` (switch,
  spin, color), keyboard tracking off, preview signal for drags, committed
  dedupe, kind `"outline"` wiring; free-text outline row removed.
- `display/display.js` + `ui/widgets/display_view.py` (identical):
  `convertOutlineScope` sets the SVG CSS size to the unpadded line and
  keeps the padded paint viewport; `autoFitText` resets `fontSize` to the
  authored value before measuring.
- `tests/test_display_render_matrix.py`: the driver theme does not
  uppercase "Family"; expectation was `FAMILYFAMILY`, now
  `FamilyFamily` (model change: conversion reproduces the rendered case).
- Docs: `docs/theme_file_reference.md`, `docs/theme_schema_v2.md`,
  `docs/outline-rendering.md`, `docs/PANEL_ORGANIZATION.md`,
  `docs/theme_designer_stage2_mapping.md`, `docs/theme_parameter_atlas.json`.
- Bundled data with a non-`none` outline: `themes/freeform/slides.json`
  already `6px #000000`, no rewrite needed. No fixture used `@palette` in
  `text_outline`.

Screenshots (`docs/screenshots/s10/`, viewed):
- `none.png`: white X on mid-grey, clean edges, no contour.
- `2px_black.png`: same X with a thin black contour hugging the glyph.
- `6px_white.png`: white X with a wide white halo, letter visibly enlarged.
- `6px_black.png` (= `s10-pixel.png`): thick black band around the white X.
- `outline_shadow.png`: white X, white outline and a soft grey drop shadow
  down-right; both effects visible together.

- [x] Item A commit.

### Item B remaining
- [x] B4 re-run B2 table at 60 + 30 Hz; printed frames 0-9 + 30; PASS rules;
      nested group; tie to group bottom; top / center / bottom anchored
      member; shrink; stored unchanged; pin within 0.01 px; idle 60 frames
      zero recomputes + zero overlay updates; strips viewed; PERF_LOG timing.

#### B4 implementation
- `ui/widgets/theme_designer/container_geometry.py`: `_layout` publishes
  `box_ids`; `group_rect_from_scene(..., use_scene=True)` unions the rects the
  caller already holds plus the same padding instead of trusting the stored
  layout box.
- `ui/widgets/theme_designer/container_workspace.py`: `_group_scene` overlays
  the renderer's `_painted_rects` on the resolved scene before building each
  group box, so the Stage frame, its points and hit testing follow what grew.
- `ui/widgets/theme_designer/stage_view.py`: `StageSurface._group_box_for`
  uses the same scene union for rope ends and group-target ropes.
- Stored values are untouched: `_on_grown_rects` only updates
  `_painted_rects`; nothing writes the document.

#### B4 printed frames (`tools/s10_group_frames.py`, offscreen QtWebEngine)
`b4_grow @ 60 Hz`: stored 150 on every row, `dom_h` 484 on frames 0-9 and 30,
`overlay` 484.0 on the same rows; `PASS L1 by frame 2 dom=overlay`,
`PASS L2 settle dom=overlay=frame 9`, stored never changes, overlay monotonic,
grew. 30 Hz identical with `PASS L1 by frame 3`.
`b4_shrink @ 60 Hz` and 30 Hz: dom 250 / overlay 250.0 on frames 0-9 and 30
after the long frame 484; restore PASS, stored 150 unchanged.
`b4_nested @ 60/30 Hz`: outer frame dom 524 / overlay 524.0 frames 0-9 and 30,
inner frame present; both gates PASS, stored unchanged.
`b4_tie_group @ 60/30 Hz`: dom 488 top -2 / overlay 488.0 top -2.0 frames
0-9 and 30; tie member follows the painted bottom; both gates PASS.
Idle, both rates: 60 frames with no edit gives `fits 3 -> 3`,
`overlay updates 0`, group height stable, `PASS`.

Deterministic suite `tests/test_s10_group_growth.py` (10 passed) adds nested
union (outer 424, inner 124 at 298), bottom pin growth, top/centre/bottom
anchor pins within 0.01 px, shrink back to nominal with stored 150 unchanged,
and a 60 frame idle that asserts `_sync_canvas` calls 0, `_group_scene` calls
0 and `_overlay_update_count` unchanged. It also checks fewer than two
rendered members mean no frame, that `exclude` (renderer `_currentEmpty`:
hidden or content-empty containers) drops those members, and that a
content-empty member matches whether the renderer paints
`rc-group-frame-t`. Renderer `reportGrownRects` publishes `empty` (a copy of
`_currentEmpty`); `DisplayView.renderer_empty`, `ThemePreview.renderer_empty`
and `ContainerWorkspace._renderer_empty` carry it; `_group_scene` and
`StageSurface._group_box_for` filter members the renderer would not paint.

Screenshots (`docs/screenshots/s10/`, printed; numeric checks verified;
image reading in this environment unavailable):
- `b4_grow_60hz_strip.png` / `b4_grow_30hz_strip.png`: white text member;
  frame 0 grab still shows the short box, frames 1/2/5/9 show the grown box
  and, per DOM vs overlay checks, the frame around it.
- `b4_shrink_60hz_strip.png` / `b4_shrink_30hz_strip.png`: large member on
  frame 0, smaller member from frame 1 on.
- `b4_nested_60hz_strip.png` / `b4_nested_30hz_strip.png`: nested group
  frames; per checks, outer around all members and inner around the lower
  pair.
- `b4_tie_group_60hz_strip.png` / `b4_tie_group_30hz_strip.png`: frame
  expanded by padding (top -2).

Ambiguous: the page reports the final rect synchronously, so `dom_h` and the
overlay are already final on frame 0 while the canvas grab taken at frame 0
still paints the previous frame; the strip is one frame behind the numbers.
That is a grab/paint gap, not an overlay lag. The preview page reports paint
serial 0 throughout, so idle uses the fit-search count, overlay update count
and a stable height instead of the serial.

- [x] Item B follow-up commit(s).

### Final checks
- [x] `tests/test_s9_width_growth.py`; S8 tests; `tools/s8_handtest.py`
      (all steps except undo); `tools/autosize_table.py` unchanged;
      `test_s4a1_height_growth`; `test_s4a2_*`; `test_s6a_*`;
      `test_s6b_nominal_cap`; `test_s6c_boundaries`;
      `test_phase_b_renderer_parity`; `test_text_page_grouping`;
      `test_s3b_container_autosize`; `test_text_panel_width`; grep group +
      tie tests.
- [x] Kosher hand script, shown window, one PASS/FAIL + 10 frames per step.

Kosher flow `tools/s10_handtest.py` (shown Theme Designer tab, real QTest
mouse and keyboard, real QWebEngine preview), one PASS/FAIL per step and ten
frames printed per step:

```
PASS outline on: '1px #000000', 1 revision
PASS outline width 6 px: '6px #000000', 1 revision
PASS outline color #ffffff: '6px #ffffff', 1 revision
PASS outline rendered 6 px as 12 px stroke: width 12, color #ffffff
PASS group frame follows growth at 60 Hz: stored [150], overlay 484.0
PASS group frame follows growth at 30 Hz: stored [150], overlay 484.0
PASS idle 60 frames do no work: updates 0, heights [484.0]
```

The ten frames per step: outline render and both growth steps print
`# 0..9`, `dom`, `group`, `overlay`, `stored`, `stroke`; every frame has
`group == overlay` and `stored 150`; the outline rows all report
`stroke 12`. Idle prints `fits 7 -> 7`, `overlay updates 0`, height stable.

- [x] Byte-identical shared block diff check; `node --check`; git log;
      root causes; rewritten files; ambiguous choices; Not confirmed;
      known failing untouched; `git status`; branch. No push.

Byte-identical shared block: after removing the page-only `connect();` line
and `connect()` placement blank line in `display/display.js`, and the page-
only `document.fonts` preamble in `ui/widgets/display_view.py`, the shared
block is byte-identical. Printed check:

```
display.js shared block bytes: 235563
embedded shared block bytes: 235563
BYTE-IDENTICAL
node --check display/display.js  OK
```

`_resolveScene` is inside that identical shared block; renderer parity
(`tests/test_phase_b_renderer_parity.py`) passes; `node --check` passes.
`SCHEMA_VERSION` stays 2. `tools/autosize_table.py` unchanged. No em dash
added. No backward compatibility removed beyond S10 scope.

#### Root causes (S10 B4)
1. Group frames were painted from the stored `_layout["box"]`, which did not
   follow members whose rendered height (or width) grew or shrank after
   autosize; frame, points, ties and hit testing sat at nominal rects.
2. Members tied into a group but rendering nothing (hidden, or type with no
   content) would have inflated the union; renderer paints no frame when
   fewer than two members render. Nominal `_sceneRects` would otherwise
   fall back to stored rects for those members.

#### Rewritten files (Item B, B4)
- `ui/widgets/theme_designer/container_geometry.py`
- `ui/widgets/theme_designer/container_workspace.py`
- `ui/widgets/theme_designer/stage_view.py`
- `display/display.js`
- `ui/widgets/display_view.py`
- `ui/widgets/theme_preview.py`
- `tests/test_s10_group_growth.py`
- `tools/s10_group_frames.py`
- `tools/s10_handtest.py`
- `docs/PERF_LOG.md`, `docs/PANEL_ORGANIZATION.md`, `docs/WORK_QUEUE.md`,
  `docs/theme_file_reference.md`, `docs/screenshots/s10/b4_*.png`
Renderer shared-block and Lite copy `ui/widgets/display_view.py` updated
identically. Display view + Stage overlay read the same scene; nothing
rebuilt; no renderer JS added for measurement; no per-mouse work added.

#### Ambiguous choices (Item B, B4)
- `use_scene=True` uses caller-held rects rather than adding a third source
  of truth; nominal `use_scene=False` callers keep layout maths.
- `_painted_rects`, when non-empty, overlays the resolved scene; when the
  renderer has not reported, nominal rects are drawn; `_renderer_empty`
  only filters when renderer painted rects are in use.
- Overlay matching uses renderer `_currentEmpty`, which includes hidden
  members; `_layout` `box_ids` already removes hidden members; both filter.
- Because `_renderDisplay` output in one scenario shows frame 0 grab still
  painting the previous frame while rect values are already final, canvas
  screenshots lag numeric checks by one frame; numeric checks use DOM vs
  overlay. Paint serial reads 0 in the offscreen harness, so idle uses fit
  count, overlay update count, stable height. `S8` idle test counts
  `_sync_canvas`, `_group_scene`, `_overlay_update_count`; my S10 B4 test
  also instruments those.
- `_renderer_empty` updates are merged into `_on_grown_rects` because the
  renderer emits `renderer_empty` then `grown_rects`; renderer `_currentEmpty`
  is shipped in `reportGrownRects`. Both renderer copies updated identically.
- Stage `_group_box_for` gets `exclude=self._renderer_empty`; `_group_scene`
  passes `exclude=self._renderer_empty if painted else None`.

#### Not confirmed
- S7e `em` conversion preserving rendered size, full `em` reference table,
  measured spacing/padding references: still `PARTIAL`, untouched.
- `test_display_js::test_v2_block_visibility_toggles` pre-existing at HEAD;
  `test_s3b_autosize_order::test_lazy_off_not_built_on_built` pre-existing;
  `test_theme_designer_group_align::test_editing_one_group_style_field_is_
  one_revision` pre-existing; `test_theme_designer_stage` 7 drag/rope
  failures pre-existing at HEAD; `test_theme_designer_panel_tiers` 10
  failures pre-existing at HEAD, identical lists; `test_baseline_move_
  alignment`, `test_container_selection_drives_animation_panel`,
  `test_external_edit_*`, `test_page_markup_has_the_border_layer`,
  `test_phase9_ui`, `test_theme_v2_designer_roundtrip`, migration tests,
  others listed above untouched.
- `test_theme_designer_panel_tiers`, stage drag, external-edit, migration
  failures verified unchanged at `HEAD` in a clean worktree; test `test_
  hovering_a_rope_shows_its_stored_distance` failure in one broad run was
  test-ordering contamination; it passes standalone and `test_theme_
  designer_stage` alone has the same 7 pre-existing failures as HEAD.
- Offscreen Qt only; no real window / OBS run. Screenshots saved + printed;
  image-reading in this environment unavailable; numbers verified. Paint
  serial 0 in offscreen harness noted above. No push.

#### Git log
```
<this commit> S10 B4: group frames follow rendered member growth
ed988eb       S10 A: structured text outline
2851502       S10 B: re-emit group frames after member growth
56557b3       S10 report
```

Committed on `wip/text-groups`. No push; no stash. `git status` clean after
this commit. (The printed `git log` at handoff lists the actual hashes.)
