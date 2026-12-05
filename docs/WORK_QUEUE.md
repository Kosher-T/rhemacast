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
