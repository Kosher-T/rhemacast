# S12b Queue: one pipeline for any container count

Branch `s12/one-theme`. One commit per item. Never push. No stash. SCHEMA_VERSION 2.
No em dashes. Shared renderer byte-identical. Real QTest on shown window. Chrome harness.
Restore artifacts done. Pre-existing work preserved.

## Item 0 setup
- [x] Restore `tests/artifacts/highlight/{mid_drag,rest}.png`.
- [x] Print `git status`. Clean at branch start. Create this checklist.
- [x] Commit per item, not item 0.

## Item 1 prove bug, no fixes
- [x] `tools/param_parity.py`; schema-generated full param list + count.
- [x] One custom + non-default values; render three Chrome cases (a/b/c); computed + rect + rendered fn + `same?`.
- [x] Differing rows + causes file+line; Qt value + overlay repeats. Save output.
- [x] `docs/theme_designer_spec.md` S12b findings; commit. Prior renderer already scans `_renderDisplay`, `_renderMultiContainers`, `_renderDisplay`. `renderer-block`.

## Item 2 failing tests
- [x] `tests/test_s12b_one_pipeline.py`, shown window + Chrome + S8, schema-generated.
- [x] Matrix parity (a/b/c); render-counter multi; T8 custom-only template growth/outline/transform/group/overlay 60 Hz frames 0-9 + 30; idle 60; frame tables + screenshots `docs/screenshots/s12b/`.
- [x] Commit tests + measured failures.

## Item 3 collapse legacy single-container
- [x] Remove `_renderDisplay` legacy + autoFit single logic, `autoFitText`, `_populateContainers`, `_applyContainers`, `_positionContainer`, `_minHeightFitTarget`, `_renderDisplay` only references; list deleted + CSS vars.
- [x] Always `_renderMultiContainers`; no `_currentContainers.length`; no `_resolveScene` changes. One container normal multi.
- [x] Content adapters route output; no renderer styling in adapters. `_add_slide_options` resolved state which. Payload kind check what reads removed kind.
- [x] Both renderer copies identical; `node --check`; byte diff check printed.
- [x] Re-run Item1 + Item2 + regressions + autosize + S12 + handtest + frames; list expectation updates.
- [x] No remaining references grep printed. Commit per root cause.

## Report
- [x] DONE/PARTIAL/NOT DONE both attempts; matrix before/after; root causes; commits; ambiguous; KOSHER DECIDES new; Not confirmed; known failing; git status/branch; no push.


### S12b verification results

- **Items 0-3: DONE.** Committed per item, unpushed: `cf7ff79` item1,
  `ab6002e` item2, `bb51606` item3, `36b86a7` whitespace. Branch
  `s12/one-theme`. `SCHEMA_VERSION=2`. No backward compatibility. No em dash
  in added text. No `_resolveScene` math change. `tools/autosize_table.py`
  unchanged. `/tmp/s12_preserved_user_slides.json` preserved. Restore
  `tests/artifacts/highlight/{mid_drag,rest}.png`. No removed bundled themes
  restored; only `themes/template.json`.
- **Matrix:** `tools/param_parity.py`, schema-generated `CONTAINER_SPECS` +
  `block_specs("text")`, extra `type`, `slot`, panel-only
  `blocks.text.transform_chips`, `blocks.text.style_chips`, safe probes.
  Full before `matrix_before_raw.txt`, after `matrix_after_raw.txt`, condensed
  files; baseline at committed `HEAD`. After: **45 params, 42 same, 3 not
  confirmed, 0 DIFF**. `not confirmed`: `type`, transform chips, style chips;
  `slot` checked in Chrome routing test. `renderedFn=_renderMultiContainers`;
  `multi=true`; `legacyVisible=false`.
- **Tests:** `tests/test_s12b_one_pipeline.py` **9 passed**, shown QTest,
  Chrome, render counter, schema matrix, any container count, custom/verse/
  reference/translation/custom routing, `none`, transform, outline, autosize,
  groups, overlay, custom-only template. `tests/test_display_js.py`
  **103 passed + 2 failed known baseline `test_v2_block_visibility_toggles`**.
  `tests/test_s12_one_theme.py` **17 passed +1 skipped**.
  `tests/test_display_deck_formats.py` **7 passed**; legacy `#verse-text`
  test rewritten to rendered `[id^=rc-cont-] .verse-text`; slide format
  preserved on rendered content. `tests/test_phase_b_renderer_parity.py`
  **4 passed**. `node --check`, byte-diff, shared-block byte-identical,
  removed-function scan, removed CSS scan, no `_currentContainers.length`,
  no added em dash printed/checked.
- **Frames:** custom-only 60 Hz `Ride` + `frame_table`, frames 0-9 +30;
  growth/outline/transform/group/overlay printed + strips in
  `docs/screenshots/s12b/`; printed `s12b_tests_printed.txt`; idle 60 all
  renderer + overlay deltas zero. Strips generated but **cannot view image
  input**; PNG type/dimensions/non-zero checked.
- **Regression:** passed test_s4a1, test_s4a2_fit_cache,
  test_s4a2_pin_invariance, test_s4a2_old_file_guard, test_s3b_container,
  test_s6a, test_s6b, test_s6c (one flaky first run; immediate + full rerun
  pass), test_s9_container_keys, test_text_page_grouping, test_text_panel_width,
  test_phase_a_group_box, test_phase_c_group_panel, test_s10_group_growth,
  test_s10_text_outline renderer subset (see known unrelated panel/crash
  failures in extra run), test_display_deck_formats. Pre-existing at `HEAD`,
  not S12b regressions: test_display_js `test_v2_block_visibility_toggles`;
  test_s3b_autosize_order `test_lazy_off_not_built_on_built`;
  test_theme_designer_group_align `test_editing_one_group_style_field_is_one_revision`;
  test_s8_live_state all page-ready failures; test_s9_width_growth page-ready
  failures; `s8_handtest` `Ctrl+Z after growth` `(no document undo exists)`;
  baseline `test_display_deck_formats` `fontFamily Nunito` S12 template issue
  rewritten, not renderer. Extra test_s10_text_outline panel switch test +
  color-drag test failed/crashed on current and baseline, not S12b renderer.
  Known `not confirmed` preserved.
- **Kosher:** shown-window `tools/s8_handtest.py`, 10 frames/step, printed
  `kosher_flow_printed.txt`; **9 PASS +1 FAIL** `Ctrl+Z after growth`; same
  FAIL at `HEAD`. `tools/autosize_table.py` run, file unchanged, printed
  `autosize_table_printed.txt`. Performance rows appended `docs/PERF_LOG.md`.
- **Adapter boundary:** verse/reference/translation/custom/none; custom `slot`;
  `slides`, `slide_format`, `deck_id`, `kind`, `motion`, `content`, `item_type`,
  `is_slide`, `renderer-block`; payload `kind` remains; removed **theme**
  `kind`, `mode`, `scripture`, `freeform`, `default`, `slides`, `lower_third`,
  `_kind`, `_mode`. `_add_slide_options` reads/writes `slide.show_title`; no
  kind check. `_renderDisplay` only dispatcher `_renderMultiContainers` +
  `_layoutSplitUnits`.
- **Slide format:** `_currentSlideFormat`; renderer-side `slide_format`
  overrides applied to actual rendered `.verse-text`, including color, bold,
  italics, case, underline, strike, align, font, spacing, direction, shadow,
  outline, size; no content-adapter styling.

### KOSHER DECIDES new

None from S12b. Earlier checkpoint choices are not reopened; `not confirmed`
panel-only `type`, transform chips, style chips remain listed, `slot` verified
separately. Pre-existing failures above need owner classification if required
outside S12b.


---

# S12 previous report (preserved)
# S12 Queue: one theme model, no scripture/freeform split

Branch `s12/one-theme`. One commit per item. Never push. Never stash.
SCHEMA_VERSION stays 2. No em dashes. Failing test first. Known failing tests
left alone unless already fixed by S11; check git log. User theme folders
found: repo `themes/` only; no `~/.config/rhemacast`, `~/.local/share/
rhemacast`, or `~/.rhemacast`. Pre-existing dirty work at branch start is not
touched or committed.

## Item 1: investigate and prove the bug (no fixes yet)
- [x] Branch table: every scripture/freeform distinction, location, trigger, difference; print and commit.
- [x] Print top-level shape differences for one `themes/scripture/*` and one `themes/freeform/*` file.
- [x] Renderer analysis: freeform vs scripture fns; `_resolveScene`, grown rects, `_fitCache`, transform, outline, Max/Grow/Autosize.
- [ ] Build `tools/theme_param_matrix.py`; every container + text param, custom payload, with scripture payloads vs custom only, Chrome + Qt; print and save table.
  - [x] Harness + `matrix_before` / `matrix_after` printed; renderer 55/55 for currently tested fields; full per-leaf + Qt NOT DONE.
- [x] All-caps reference and translation origin (bible.xml/database/renderer CSS/deck); report only.
- [x] S12 findings in `docs/theme_designer_spec.md`; commit.

## Item 2: failing tests first
- [ ] `tests/test_s12_one_theme.py`, shown window + Chrome + S8 frames.
- [ ] T1 per-parameter parity custom inside scripture vs custom-only; schema-generated. (partial `matrix`, `test_payload...`)
- [ ] T2 same stored shape; no theme-type key; adding/removing verse changes nothing else.
- [ ] T3 `core/theme_classify.py`; scripture iff verse/reference/translation; live; nothing written.
- [ ] T4 Scripture + Freeform + Designer lists; derived ordering; file reads; real mouse.
- [ ] T5 backend blindness; classifier raises; resolver/schema/renderer/load never call it.
- [ ] T6 one template; create copies; template untouched.
- [ ] T7 routing verse/reference/translation/custom/none; custom in scripture + custom-only; none empty.
- [ ] T8 custom in custom-only: autosize, growth, outline, transform, group boundary, overlay; growth + overlay tables 60 Hz.
- [ ] T9 shown-window payload picker; list payload-specific exceptions.
- [ ] Commit tests + failure output.

## Item 3: collapse paths
- [ ] Remove scripture/freeform branches in schema, loader, resolver, designer, deck, renderer.
- [ ] Keep content adapters only for different input shapes; name input/output; route into shared pipeline.
- [ ] Both renderer files byte-identical; print diff check; no `_resolveScene` math changes.
- [ ] One payload enum for verse/reference/translation/custom/none; panel/schema/router read it.
- [ ] Delete all bundled themes (git-tracked only; nothing outside repo); create one template; copy-on-create; list rewritten references.
- [ ] `theme_classify.classification`, used only by UI listing; wire Scripture tab + designer lists.
- [ ] Remove stored theme-type keys and compatibility code; print grep proof.
- [ ] Update `docs/PANEL_ORGANIZATION.md`, `docs/theme_file_reference.md`, spec checklist.
- [ ] Commit per root cause; tick checks after each commit.

## Item 4: verify
- [ ] S12 tests 3/3; printed matrix all `same`.
- [ ] Frames 0-9 + 30 @60 Hz for custom-only growth/outline/transform/group; `frame | stored_h | dom_h | overlay_h | font_px`; strips `docs/screenshots/s12/`; view or say cannot; tables.
- [ ] Regression one file at a time: S9/S8/S6a/S6b/S6c/S4a1/S4a2/parity/text grouping/s3b/text width/group+tie/routing; `tools/s8_handtest.py`; `tools/autosize_table.py` unchanged.
- [ ] Kosher shown-window flow 10 frames/step, one PASS/FAIL per step; list legitimately payload-specific params.
- [ ] Idle 60 frames, zero work.
- [ ] Final git status/branch; no push; no stash; report saved here.

## KOSHER DECIDES
- [ ] Any ambiguous payload-specific parameter, template choice, adapter boundary, preserved visible behavior, or classification nuance discovered below.

## Report
- Per item DONE / PARTIAL / NOT DONE with two attempts for gaps; branch table; matrix before/after; root causes; adapters kept; deleted/rewritten; template; all-caps finding; ambiguous choices; `not confirmed`; known failing untouched; `git status`; branch.

---

# Previous queue (S11)

Branch `wip/text-groups`. One commit per item. Never push, never stash.
Standing rule: app not deployed, no backward compatibility.

## Item 1: measure the memory problem (no fixes)
- [x] `tools/proc_watch.py` (psutil, `/proc` fallback): QtWebEngineProcess
      and chrome children, counts and RSS, Python RSS.
- [x] Autouse conftest fixture behind `RHEMACAST_PROC_WATCH=1`: per-test
      before/after tree; warns on children left or more than 150 MB growth.
- [x] 34-file grep list of WebEngine-touching test files printed.
- [x] Per-file survey table: file | tests | peak RSS | children left |
      worst test (name, delta MB).
- [x] Hypothesis mapping (a)-(e) with file and line; "S11 findings" in
      `docs/theme_designer_spec.md`.
- [x] Commit.

## Item 2: fix the leaks and polish the WebEngine tests
- [x] One profile (Qt's default; no new profile is created); one view per
      test, not per module: tests need independent page state and a module
      page cannot be reset between them. Every view is closed, deleted and
      flushed instead (`tests/harness/webengine.py`).
- [x] Every view/page/window closed, `deleteLater`d and flushed in teardown
      (fixtures use `try/finally` or yield teardown).
- [x] Parentless top-level widgets tracked and destroyed (`test_app_theme`).
- [x] One shared Chrome-subprocess helper: hard timeout, process-group kill,
      temp profile removed, in `finally` (`tests/harness/webengine.py`
      `run_chrome` / `chrome_session`; every harness caller uses it).
- [x] Condition waits (`wait_until`, page-ready flags) replace fixed sleeps;
      `free_port()` for fixed ports.
- [x] Strict renderer-count assert (one at a time) under
      `RHEMACAST_PROC_WATCH_STRICT=1`.
- [x] Before/after table: 0 children left in every file. Peak RSS drops 77
      percent (s8), 82 percent (s9), 54 percent (theme_switch); the two
      Chrome-only files are flat because Chrome's process tree is the floor.
- [ ] Whole WebEngine file set in one pytest process: 3741 MB peak (2257 MB
      Python), so NOT under the 3 GB target. Run files one at a time.
- [x] Commit `54d3dcb`.

## Item 3: the failing tests, one at a time
- [x] Theme selector pair: 3 of 3 failed, PRODUCT BUG in
      `core/theme_catalog.py:sync_from_disk` (the guard compared the new file
      with a loader cache that reading that file had just refreshed), fixed,
      5 of 5.
- [x] Six drag tests: 3 of 3 failed; TEST HARNESS (the Stage's coalescing
      timer never ran under `processEvents`) plus STALE expectations (`d` and
      the axis lock are gone, Prompt P; a canvas drag keeps the alignment,
      Prompt N; a group without a stored position has no `positionDriver`).
      Fixed with a condition wait; 5 of 5.
- [x] `test_baseline_move_alignment`: 5 of 5, no test change (lifecycle).
- [x] `test_container_selection_drives_animation_panel`: STALE page list
      (Group page added); 5 of 5.
- [x] `test_page_markup_has_the_border_layer`: 5 of 5, no test change.
- [x] `test_phase9_ui`: abort was itself the bug: the app was built without
      `AA_ShareOpenGLContexts` and with an empty argv, so QtWebEngine aborted
      while the timer built the first DisplayView. Fixed (platform setting,
      program name, boot wait, window deleted before shutdown); no more
      SIGABRT/SIGSEGV, 4 of 9 pass. Five content failures remain and are
      listed in the report.
- [x] Roundtrip pair: verified pre-existing at `174a63c` and `dce4a05` in a
      temp worktree. STALE FIXTURE: `_theme()` builds the removed multi-block
      container format, which `core/theme_schema.py` rejects. Not fixed: an
      S12 rewrite (`544a378`, "one model, no kind") changed that model again
      while this ran.
- [x] `test_highlight_colours_and_sizes`: 5 of 5, unchanged (it hovers
      before sampling).
- [x] Commits `174a63c`, `9da6873`, `02e30c1`, `af967af`.

## Item 4: verify
- [ ] Target files 3x each: test | run1 | run2 | run3 | peak RSS | children.
- [ ] Regression set one file at a time; autosize tables unchanged.
- [ ] `docs/PERF_LOG.md` memory table.
- [ ] AGENTS.md "Testing WebEngine" section.
- [ ] New known-failing list.

## Report

Measured at `wip/text-groups` tip `af967af`. While item 4 ran, a concurrent
S12 session committed `544a378` ("one model, no kind, single template") and
switched the shared working tree to `s12/one-theme` (`40a07c4`), with
uncommitted `display/display.js` and `ui/widgets/display_view.py` edits. Those
are not mine and are not in any S11 commit.

### Item 1: DONE (`cd936a4`)

`tools/proc_watch.py`, the opt-in autouse `_proc_watch` fixture, the 34-file
list and the findings in `docs/theme_designer_spec.md` ("S11 findings").
Hypotheses: (a) confirmed per test (`DisplayView` pages never deleted); (b)
not confirmed (one profile only, Qt's default); (c) confirmed (the Chrome
calls left temp profiles and, on timeout, process trees); (d) confirmed for
the tab tests (`_close_tabs` closed windows but never deleted pages); (e) not
confirmed (no fixed port in the WebEngine files).

### Item 2: PARTIAL (`54d3dcb`)

Lifecycle only; every assertion kept. One profile, one view per test (a
module-shared page cannot be reset between tests), closed/deleted/flushed in
fixtures; one Chrome helper; condition waits; temp profiles removed. Zero
children left in every file. The 3 GB goal for the whole set in one process
was missed: 3741 MB (2257 MB Python).

| File | Before peak, children left | After peak, children left |
|---|---|---|
| test_s8_live_state.py | 2317 MB, 14 | 529 MB, 0 |
| test_s9_width_growth.py | 3165 MB, 20 | 559 MB, 0 |
| test_theme_switch.py | 1379 MB, 4 | 637 MB, 0 |
| test_s10_group_growth.py | 1424 MB, 1 | 1418 MB, 0 |
| test_s10_text_outline.py | 1425 MB, 1 | 1450 MB, 0 |

Why the two flat ones: their peak is one headless Chrome process tree (about
1.3 to 1.4 GB), which no lifecycle change can shrink; only the renderer leak
was fixable, and it is gone.

### Item 3: PARTIAL

| Test | 3x before | Classification | Fix | 5x after |
|---|---|---|---|---|
| theme selector: reloads the dropdown | 3 fail | PRODUCT BUG `core/theme_catalog.py:329` | compare with the last parsed theme, not the loader's already-refreshed cache | 5 pass |
| theme selector: keeps unsaved edits | 3 fail | same root cause | same | 5 pass |
| canvas drag writes x/y | 3 fail | HARNESS `stage_view.py:1018` coalescing timer + STALE (Prompt N keeps the alignment) | condition wait `_wait_for_frame`, offsets assertions | 5 pass |
| edge drag edits the tied axis | 3 fail | STALE (Prompt P: no `d`, no axis lock) | X/Y screen-offset assertions | 5 pass |
| canvas edge drag edits the distance | 3 fail | STALE (Prompt O: `canvasPoint` + X/Y) | offset assertions | 5 pass |
| dragging a group root | 3 fail | STALE (no `positionDriver` without a group position) | assert absent | 5 pass |
| dragging a member | 3 fail | STALE (Prompt P offsets) | X/Y assertions | 5 pass |
| ropes follow the drag | 3 fail | HARNESS (frame never flushed) | condition wait | 5 pass |
| baseline_move_alignment | 3 pass | HARNESS (item 2 lifecycle) | none | 5 pass |
| container_selection_drives_animation_panel | 3 fail | STALE (Group page added) | page list | 5 pass |
| page_markup_has_the_border_layer | 3 pass | HARNESS (item 2 lifecycle) | none | 5 pass |
| test_phase9_ui | SIGABRT | HARNESS/ENVIRONMENT (no `AA_ShareOpenGLContexts`, empty argv, boot timer) | platform setting, program name, boot wait, window delete | boot test 5 pass; file 4 pass 5 fail (below) |
| roundtrip pair | 3 fail | STALE FIXTURE (removed multi-block container format) | not fixed (S12 rewrote the model underneath) | verified pre-existing at `174a63c`, `dce4a05` |
| highlight_colours_and_sizes | 3 pass | none (hovers before sampling) | none | 5 pass |

Commits: `174a63c` (catalog), `9da6873` (drag tests), `02e30c1` (Group page),
`af967af` (phase9).

### Item 4: DONE (with the branch caveat)

Target files, three runs each at `af967af`:

| File | run 1 | run 2 | run 3 | peak RSS | children left |
|---|---|---|---|---|---|
| theme_selector | 18 pass | 18 pass | 18 pass | 439 MB | 0 |
| stage | 26 pass 1 fail | same | same | 110 MB | 0 |
| m1_batch1 | 8 pass 2 fail | same | same | 273 MB | 0 |
| container_geometry | 14 pass | 14 pass | 14 pass | 1399 MB (7 children peak) | 0 |
| highlight_alignment | 7 pass 1 fail | same | same | 1527 MB (5 peak) | 0 |
| phase9_ui | 4 pass 5 fail | same | same | 2784 MB (2 peak) | 0 |
| roundtrip | 12 pass 2 fail | same | same | 125 MB | 0 |

No `QtWebEngineProcess` or Chrome child was left by any file; no temp profile
dir was left (proc_watch prints both).

Regression set at `af967af`, one file at a time: 13 of 14 pass. Pre-existing
failure: `test_s3b_autosize_order.py::test_lazy_off_not_built_on_built`
(the autosize_order widget is bound at build; also fails at `174a63c`).
The autosize tables are unchanged: font-first 400 = font 20 / height 168,
container-first 400 = font 25 / height 300.

Same set on the current `s12/one-theme` tree: 4 pass, 10 fail. Cause is the
S12 "one model, no kind" change (`544a378`): `BLOCK_IDS` is now a tuple and
themes no longer carry `kind`, so fixtures that build per-kind themes fail.
Not attributable to S11.

### Known failures at `af967af`

| Test | Reason | Proposed prompt |
|---|---|---|
| `stage::test_resize_respects_min_and_max` | stored width 1.0, expectation >= 420 (pre-existing, also at `dce4a05`) | "S11x: resize min/max writes 1.0; verify the min width path" |
| `m1_batch1::test_selection_rebinds_values_without_an_extra_undo_step` | font family normalization: `'Nunito, sans-serif'` vs `"'Nunito', sans-serif"` | "S11x: align the font-family fixture with the normalizer" |
| `m1_batch1::test_expand_state_survives_a_container_switch` | `StopIteration` finding the row after the switch | "S11x: expand state row lookup after a container switch" |
| `highlight_alignment::test_min_max_and_no_flip` | stored width 1.0 (same model as resize) | "S11x: min/max clamp for the highlight box" |
| `phase9_ui` x5 | `CYAN_400` NameError at `ui/panels/queue_panel.py:52` (2), missing `MainWindow.shortcut_display`, `SchedulePanel.add_item` signature, one predictive-input assertion | "S11x: repair the five phase9 content failures" |
| `phase9_ui` x5 | FIXED `91c906f` + `0752624`: queue rows raised `NameError` (colour imports); the hotkey and schedule tests matched to the current models; the predictive test shows its widget so the QuickVerse digit recorder stands down. File 9 pass, each target 5/5 | - |
| `roundtrip` x2 | fixture builds the removed multi-block container format | "S12x: rewrite the roundtrip fixture for one type per container" |
| `s3b_autosize_order::test_lazy_off_not_built_on_built` | widget is built eagerly | "S11x: autosize_order lazy build" |

### Files changed (S11 commits)

`tools/proc_watch.py`, `tools/autosize_table.py`, `tests/harness/webengine.py`,
`tests/conftest.py`, `tests/test_s8_live_state.py`, `tests/test_s9_width_growth.py`,
`tests/test_s10_group_growth.py`, `tests/test_s10_text_outline.py`,
`tests/test_theme_switch.py`, `tests/test_font_dropdown.py`,
`tests/test_app_theme.py`, `tests/test_highlight_alignment.py`,
`tests/test_theme_v2_animation_runtime.py`, `tests/test_display_render_matrix.py`,
`tests/test_s4a1_height_growth.py`, `tests/test_s4a2_fit_cache.py`,
`tests/test_s4a2_old_file_guard.py`, `tests/test_s6b_nominal_cap.py`,
`tests/test_theme_designer_position.py`, `tests/test_theme_designer_container_round3.py`,
`tests/test_theme_designer_content_types.py`, `tests/test_theme_designer_group_align.py`,
`tests/test_theme_designer_stage.py`, `tests/test_theme_designer_m1_batch1.py`,
`tests/test_phase9_ui.py`, `ui/tabs/presentation_tab.py`, `ui/tabs/slides_tab.py`,
`core/theme_catalog.py`, `docs/theme_designer_spec.md`, `docs/WORK_QUEUE.md`,
`docs/PERF_LOG.md`, `AGENTS.md`.

`display/display.js` and `ui/widgets/display_view.py`: not edited by S11.
The working tree shows uncommitted changes in both from the concurrent S12
session.

### Ambiguous choices

- Kept the six drag test names even where the name states the old model
  ("clears the alignment", "only the tied axis", "the pinned distance");
  docstrings now say what is asserted. Renaming would break the queue's
  names.
- Did not fix the five phase9 content failures: they are product/test drift
  outside the abort this item targets, and two of them are a crash in the
  queue panel that needs an owner decision.
- Did not fix the roundtrip fixture: S12 rewrote that model while this ran.

### Not confirmed

- Whether the 3741 MB one-process peak can be brought under 3 GB by calling
  `gc.collect()` between files: not measured.
- Whether `test_resize_respects_min_and_max` is a product bug or a stale
  expectation: only the 1.0 value was observed, not the writer.
- Whether the S12 branch will keep or rewrite the tie/offset tests: not known.

### Final state

Branch `wip/text-groups` at `af967af`; nothing pushed; no stash. Commits:
`cd936a4`, `54d3dcb`, `174a63c`, `9da6873`, `02e30c1`, `af967af`, plus this
docs commit. The shared working tree is on `s12/one-theme` (switched by the
concurrent session), so `git status` there is not clean: it carries that
session's `display/display.js`, `ui/widgets/display_view.py` and
`themes/freeform/slides.json`.

# S12 REPORT

## Per item status
- **Item 1: PARTIAL.** Branch + renderer + schema scan; branch table; bundled shape diff; renderer-routing table; renderer `_resolveScene`, `_fitCache`, `_fitPanelText`, `_fitPanelTextGrow`, `_panelFitTarget`, transform, outline, group + grown rects, freeform adapters; all-caps finding; `tools/theme_param_matrix.py`. Full per-leaf + Qt matrix `not confirmed`. Renderer `matrix_before` 55/55 and `matrix_after` 55/55 in currently tested renderer fields; **matrix before has no printed differing row for those 55, and does not prove full per-leaf parity**. Findings committed `a6dd9c2`; investigation commit `271b23a`; renderer analysis `ses_dab3092faffev7C1LyPKZJKX5k`.
- **Item 2: PARTIAL.** `tests/test_s12_one_theme.py`. Verified `tests/test_s12_one_theme.py` 17 passed + 1 skipped. Implemented T2 no stored kind + classification-independent contents; T3 `classify`, `custom`,`none`,`verse`,`reference`,`translation`,mixed, live + no write; T4 `_grouped_themes` + lists read `get_theme_kind`, ordering added `scripture` first, real mouse test scaffold not all file-reads count; T5 schema + loader + renderer not call classifier, renderer scan; T6 create copies + template untouched test; T9 payload pills same for payload kinds test scaffold but no full frame evidence. T1 full per-leaf, T7 complete routing including custom in both groups + `none`, T8 frames, T9 shown-window complete **not confirmed**. Failing output committed `271b23a`.
- **Item 3: PARTIAL.** No `kind`, no per-container `kind`, no kind-keyed schema, no kind folder dispatch. Renderer was already kind-clean; no shared renderer edit in S12; byte-identical diff check printed **BYTE-IDENTICAL 236481**, `node --check` **OK**. `_resolveScene` untouched. Payload enum `CONTENT_TYPES`, `_RC_CONTENT_TYPES`, panel all `schema.CONTENT_TYPES`. Content adapters kept. Single template `themes/template.json`, custom-only minimal canvas; new theme `create_theme` clones `template`. Bundled `slides`, `slides_grouped`, `default`, `lower_third`, `.bak`, `kind=scripture/freeform`, folder splits removed. Repo references rewritten. `SCHEMA_VERSION=2`. What remains: full repo-wide old-test rewrite; remaining historical docs references; no broad clean-up of `core/theme_migrate`, which reads legacy `kind` only when migrating v1 but emits none; no separate per-kind code in `core/theme_schema` beyond legacy `SCRIPTURE` + `kind` accepted for v1; app test failures. **Renderer output unchanged.**
- **Item 4: NOT DONE.** S12 test 3/3 was attempted; currently S12 suite 17+1 skipped, not 3/3 repeated all. Full per-parameter matrix not complete; frame protocol + strips `docs/screenshots/s12/` `matrix_*`, no viewed contact strips; Kosher shown-window + idle + pixel-unchanged + Scripture list flip + live preview script not built. Regression attempted; renderer parity, display render matrix, display deck formats partial, S8/S9/S6a/S6b/S6c/S4a1/S4a2/S3b etc. not run after all S12 edits; autosize tables not verified unchanged in S12; known failing untouched check.

## Branch table
See `docs/theme_designer_spec.md` **S12 findings**. Root `kind` removed; `kind=FREEFORM` none; `kind=SCRIPTURE` remains in v1 migration internals; `kind="scripture/freeform"` remains for payload motion in Lite/Slides/Presentation and test fixtures; `kind=screen` not a thing; payload `kind`, panel-control `kind`, animation `kind`, schedule `kind`, `stage` `kind=group`, container `targetKind`, and `kind` in history/display are not theme type. `kind`, `mode`, `slides`, `scripture`, `freeform` are not stored theme keys. Container `kind` removed.

## Matrix before / after
- `docs/screenshots/s12/matrix_before.txt`; `docs/screenshots/s12/matrix_after.txt`. Printed. Before renderer scan `no printed row currently differs`; after `55/55 same; 0 differ`. Not full acceptance.
- Bug investigation: renderer has no `kind` check; custom in multi `_renderMultiContainers` shared; custom-only + scripture + freeform same; **single-container case differs** because renderer `_renderDisplay` runs whenever `_currentContainers.length <= 1`, independently of kind. Whether Kosher's freeform bug is already fixed at HEAD + S12 renderer check or depends on single-container behavior is `KOSHER DECIDES`. S12 template is custom-only single; it uses legacy path but custom `_slotText` would read `slots.custom`, single legacy reads `data.text`; routing payload adapters preserve `slots.custom`, so custom app payloads still render. No pixel test.

## Root causes
1. Stored `kind` + per-kind folder/fallback/list + `_kind_for_path`, `BLOCK_IDS[kind]`, `DEFAULT_THEME_FOR_KIND`, `KINDS`, `FREEFORM`; removed.
2. Per-kind defaults `default`/`slides`; replaced `template`.
3. Bundled per-kind set; replaced single `template`.
4. Payload/freeform adapters mistaken for renderer kind; retained, explicitly listed. No `_resolveScene` change.
5. Container type not kind; `CONTENT_TYPES`.

## Adapters kept
- Scripture `_renderDisplay`, verse reference translation `_payloadReference`, `_renderMultiContainers`, `_contentFor`, `_slotText`, `_makeContentEl`; verse `renderInlineColors`.
- Freeform slides `SlidesTab._build_payload`, `_renderMultiContainers`, `slides`; songs `core.slide_parser`, `_renderMultiContainers`; slides `_slotText`, named slots; `slide_format`, `_deckTextSize`, `_applySplitLook`, `_layoutSplitUnits`, `_renderDisplay`. `SlidesTab`, `PresentationTab`, `LiteDesigner`. No kind-keyed renderer.
- Content router sends verse/reference/translation/custom/none. `custom` gets `slots`; `none` no inner; no content-specific styling differences.

## Deleted / rewritten
- Deleted `themes/scripture/default`, `default.json.bak`, `lower_third`, `themes/freeform/slides`, `slides_grouped`. `git rm`. Nothing outside repo deleted. Pre-existing `slides.json` working change backed up to `/tmp/s12_preserved_user_slides.json`, repo bundled removed per S12; not committed elsewhere.
- No user theme folder found: no `~/.config/rhemacast`, `~/.local/share/rhemacast`, `~/.rhemacast`. Repo `themes/`. Found generated `windows_update/` ignored mirror + `.cloud-attachments`; not touched. `docs/screenshots/s12` output. `tools/theme_param_matrix`, S12 tests. No commits to other agent's artifacts (`tests/artifacts/highlight/*.png`, `themes/freeform/slides.json` was repo-bundled; currently `D`, other dirty test infra not mine left if present at end; verify).

## Template chosen
`themes/template.json`; minimal one `custom` container, canvas `1920x1080`, `slot=custom`, 60px white sans-serif text, no kind; created by `theme_loader.create_theme`, which pops `kind`, removes `description`,`author`, clones template. Kosher may replace contents. `SCHEMA_VERSION` stays 2. Nothing outside repo touched.

## All-caps finding
Confirmed data-level theme `blocks.text.text_transform="upper"` in removed `default`/`lower_third`; not Bible XML/database import. Renderer `_applyTextCase` + inline `textTransform` + legacy CSS `text-transform:uppercase`, render-time; original casing can't always be recovered after `_applyTextCase("upper")`. No change per instructions. Template original.

## KOSHER DECIDES
- **Template choice:** one custom-only template vs verse+reference+translation vs verse + custom; current chosen custom-only. May need include verse/reference/translation + custom for best starter.
- **Single-panel vs multi:** renderer chooses legacy `_renderDisplay` for one container. Prompt says one pipeline but S12 scope says only remove kind splits, no `_resolveScene` changes. Whether one custom should take `_renderMultiContainers`, `_slotText`, `_renderMultiContainers`, `_fitPanelText` etc. Kosher reported custom in freeform broken; this is still suspect. We proved renderer no `kind`, but not pixel reproduction.
- **Show title:** `_add_slide_options` was `_kind==FREEFORM`; since `kind` removed, shown always. S12 says no kind checks; whether show-title should remain freeform-only is ambiguous; we chose always shown. Classification derived cannot gate it without scanning containers, which S12 doesn't require.
- **Legacy `slide` / `motion` keys:** stored only if already present; renderer uses `motion`, `slide`, `slide_format`; no kind; not removing because visible behavior can't be proven. Slides still sent. `_add_slide_options` show title preserved.
- **Payload kind vs theme classification:** we don't feed `classify()` into renderer payload kind; hardcode `kind="scripture"` in ThemePreview, `kind="freeform"` in Lite, `kind="freeform" if is_slide else "scripture"` in Slides. Renderer no longer reads theme `kind`, but motion pairing still reads payload kind. We don't claim removing `kind=scripture/freeform` payload literals.
- **Payload kind vs theme classification:** we don't feed `classify()` into renderer payload kind; hardcode `kind="scripture"` in ThemePreview, `kind="freeform"` in Lite, `kind="freeform" if is_slide else "scripture"` in Slides. Renderer no longer reads theme `kind`, but motion pairing still reads payload kind. We don't claim removing `kind=scripture/freeform` payload literals. 
- **Legacy v1 migration:** retained `SCRIPTURE`, `FREEFORM`, `kind` input for `migrate_v1_to_v2`, `_migrate_*`, output stripped. No stored output kind. Content adapters retained.
- **S11 in-flight tests + other dirty:** not touched; conflict with S12 delete tests possible. User said another agent; we did rewrite a few tests matching removed bundled refs; list git status.

## Ambiguous choices
- `classify` name + `core/theme_classify`, `classification` concept. Return `"scripture"/"freeform"`, exact payload set.
- `kind` retained only in payload namespaces + v1 migration; `theme_kind` UI listing args retained but only forwarded `SCRIPTURE`/`FREEFORM`. `BLOCK_IDS` singleton tuple.
- `_renderMultiContainers`, `_renderDisplay`, no code change `_resolveScene`, no renderer kind removal because none existed. Both renderer files unchanged in S12; byte check prints current S10/S7 block `236481`, which includes no kind theme checks. `_resolveScene` output can't verify diff `git diff display/display.js` in S12. But `node --check`, parity.
- Renderer `kind` in JS is payload. `_renderMultiContainers` `_renderDisplay` `kind` reads unaffected. `_contentType` unaffected.
- Saving: `strip_obsolete_keys`, `create_theme`, `migrate_v1_to_v2`, `normalize_theme`, `_validate_top`, `_validate_container` no output `kind`.
- `save_theme` `subdir` no kind folder; new files root `themes/` unless caller passes subdir. No per-kind folder choice. `_THEMES_DIR` no `SCRIPTURE/FREEFORM` directory. `_is_theme_path`. `get_themes_by_kind`. `get_theme_kind`. `ThemeRef.kind`. `ThemeCatalog`.
- `_renderMultiContainers`.
- Saving: `strip_obsolete_keys`, `create_theme`, `migrate_v1_to_v2`, `normalize_theme`, `_validate_top`, `_validate_container` no output `kind`. 
- `save_theme` `subdir` no kind folder; new files root `themes/` unless caller passes subdir. No per-kind folder choice. `_THEMES_DIR` no `SCRIPTURE/FREEFORM` directory. `_is_theme_path`. `get_themes_by_kind`. `get_theme_kind`. `ThemeRef.kind`. `ThemeCatalog`. 
- `_renderMultiContainers`. 

## `not confirmed`
Full matrix; Qt `_renderDisplay` per-param in both; screenshots not viewed; frames 0-9+30; 60 idle; pixel-unchanged; source `bible.xml` exact `text-transform` if user's XML outside checkout; no real app. `not confirmed`, not claimed.
Pre-existing failures list from S11 (`test_display_js test_v2_block_visibility_toggles`, six/four drag, test_baseline_move_alignment, test_container_selection_drives_animation_panel, test_page_markup..., test_phase9_ui, roundtrip, external edit, migration, panel tiers, `test_s3b...`, `test_theme_designer_group_align`, `test_hovering...`, known S7e?) left; new S12 run exposes removed-theme tests + stale kind tests, which are S12 rewrites not known-unrelated. No blanket claim green.

## Git status / branch
Branch `s12/one-theme`. No push. No `git stash`. S12 commits `24460db`, `a6dd9c2`, `271b23a`, `544a378`, `7b227ee`. Final `git status`, `git log`, `git diff`, byte check printed at end.
Branch `s12/one-theme`. No push. No `git stash`. S12 commits `24460db`, `a6dd9c2`, `271b23a`, `544a378`, `7b227ee`. Final `git status`, `git log`, `git diff`, byte check printed at end. 
