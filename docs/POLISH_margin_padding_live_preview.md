# POLISH: Margin and padding live preview

Branch: `polish/margin-padding-live-preview` from `polish/justify-alignment`.
Target: margin and padding parameters in the Theme Designer. Problem: their
effects reach the preview screen only after LMB release, not live at device
framerate. Out of scope: anything outside preview and margin/padding.
No screenshot supplied in this prompt. No questions asked per shared rules.


## Phase 1 behavior inventory (no behavior changes)

Printed in this section. Every row cites file:line and backing evidence.

| # | Operator-visible behavior | Where | Evidence | Class |
|---|---|---|---|---|
| 1 | Text page has a `Box` section with a `Margin` row and a `Padding` row; margin is unlinked, padding is linked by default. Row order is fixed. | `ui/widgets/theme_designer/property_editor.py:596-601`, `:624`, `:3532-3585` | `tests/test_refine_box.py:254,274-277`; `docs/REFINE_TEXT_BOX.md:80-89` | FEATURE |
| 2 | Each side has a one-letter label T/R/B/L and a link toggle; linked edits copy the edited side to all four. | `ui/theme_kit/four_side.py:25-26,74-121,178-194` | `docs/theme_kit_stage1_report.md:46`; `tests/test_refine_box.py::test_link_on_off_edits_and_revision` | FEATURE |
| 3 | Box writes all four per-side keys (`margin_top`..`margin_left`, `padding_top`..`padding_left`) in one revision; unset sides are stored as 0, not omitted. | `property_editor.py:3591-3602`; `ui/widgets/theme_designer/document.py:145-158` | commit `c9c30de`; `docs/REFINE_TEXT_BOX.md:80-89` | FEATURE |
| 4 | Rendered insets clamp 0..200 px; margin also accepts `em` scaled from the em reference, padding is px. | `display/display.js:1843-1851,2700-2727`; `property_editor.py:3553-3562` | commit `e757ef5`; `docs/theme_file_reference.md:640-641` | FEATURE |
| 5 | Scrub drag emits `preview` on every moved step; LMB release emits `changed`; typed values commit on `editingFinished` (Enter/focus loss), not per keystroke. | `ui/theme_kit/number_field.py:6-9,770-805,301,927-929`; `four_side.py:102-106,196-204` | module docstring `number_field.py:6-9`; `tests/test_theme_kit_paint_field.py:86-109` | FEATURE |
| 6 | A commit writes the document, then the tab flushes the preview synchronously (`flush=True`), cancelling a pending frame. | `property_editor.py:3587-3607`; `ui/tabs/theme_designer_tab.py:917-921,1197-1212` | `tests/test_theme_designer_live_preview.py` docstring lines 1-11 | FEATURE |
| 7 | Other numeric/paint widgets connect `preview` to `ThemeDocument.preview`, which publishes in-flight values through `previewed` and the 16 ms frame timer. | `property_editor.py:3863-3885`; `document.py:160-175`; `theme_designer_tab.py:911-915,1181-1195` | `tests/test_theme_designer_stage2.py:295-321`; `docs/theme_designer_spec.md:96-99` | FEATURE |
| 8 | Preview drag bursts coalesce to ONE publish per frame and always apply the newest value; idle 60 frames do no work. | `theme_designer_tab.py:1181-1195`; `core/constants.py:208` | `tests/test_theme_designer_live_preview.py` docstring | FEATURE |
| 9 | Renderer has a frame-rate path (`applyThemeInPlace` -> `scheduleThemeApply` -> rAF `_rcTick` -> `_rcPaint`) and an immediate path (`applyThemeNow` on release). Margin/padding are read from the live theme each paint. | `display/display.js:1390-1455,1423-1434`; `ui/widgets/display_view.py:6127-6137` | `docs/outline-rendering.md:3-8`; byte-identical shared block | FEATURE |
| 10 | **Box margin/padding `preview` is never connected**, so no in-flight value reaches the document during a scrub; the preview only repaints on release. | `property_editor.py:3609` (`_connect(widget, changed)` only; `_connect` at `:360-365` checks `changed`/`textChanged`); `four_side.py:104-106,204` emits `preview` | Contradicts written rule `docs/theme_designer_spec.md:96-99`; contradicts app pattern `property_editor.py:3868-3870`; field and preview disagree during drag | **BUG** |
| 11 | Typed side values commit only on `editingFinished`; there is no per-keystroke live preview for any `NumberField`, including size. | `number_field.py:301,927-929` | consistent pattern across all NumberFields | FEATURE (pattern) / UNSURE for scope |

## KOSHER DECIDES (from inventory)

1. **Typed side values do not preview per keystroke.** What: typing in a side field publishes only on Enter/focus loss. Where: `ui/theme_kit/number_field.py:301`, `:927-929`. Why intended: identical for every `NumberField` (size, min, max), avoids writing partial text. Why bug: an operator may expect the preview to follow each digit. One-line change that would alter it: connect `self._edit.textChanged` to `preview.emit` in `NumberField`. **Left untouched** (out of scope: drag/LMB release path only).
2. **Live values increment the document revision.** What: `document.preview` calls `_set` and `_revision += 1` on every drag step. Where: `ui/widgets/theme_designer/document.py:160-175`. Why intended: the theme dict is the single source of truth for the preview and this is the existing pattern for paint/size drags. Why bug: revision and JSON pane change during a drag that may be cancelled. One-line change that would alter it: write previews to a separate transient store outside `ThemeDocument`. **Left untouched** (would change write/undo architecture).
3. **Margin accepts px/em; padding is px only; unset sides are stored as 0.** What/where: `property_editor.py:3553-3562`, `:3591-3598`. Why intended: explicit owner decision in commit `c9c30de` and `docs/REFINE_TEXT_BOX.md:80-89`. Why bug: none found. **Left untouched.**
4. **Release is one revision for all four sides.** Why intended: `docs/REFINE_TEXT_BOX.md:80-89` and `tests/test_refine_box.py::test_link_on_off_edits_and_revision`. **Left untouched.**
6. **Live revision and commit-emit semantics.** What: during a sides drag each
   live step increments the document revision once (`preview_many`), and the
   release write dedupes against the last preview, so `document.changed` may
   not emit; `_after_edit` still emits `editor.theme_changed` once, which is
   what the tab flushes and refreshes JSON from. Where:
   `ui/widgets/theme_designer/document.py:148-200`,
   `ui/widgets/theme_designer/property_editor.py` sides `changed` handler.
   Why intended: identical to every `_bind` field today; a two-editor probe
   shows the second editor also stays stale after an ordinary size drag
   commit (pre-existing). Why bug: revision counts and other-editor rebind
   differ from the pre-fix sides behavior. One-line change that would alter
   it: force a `changed` emit in the sides commit handler when
   `set_many` returns empty. **Left as the app pattern; test updated with
   justification (Phase 5).**
5. **Commit-time RSS growth in the harness.** What: 200 real margin commit cycles grew RSS by about 1.16 GB with constant widget count. Where: observed through document `changed` slots; drag-move path and bare document writes do not grow. Why intended: none established. Why bug: could be an unbounded Qt scene/allocator churn on every commit. One-line change that would alter it: not identified without a profile outside this target. **Left untouched (out of scope, cause not confirmed).**


## Feature map (Phase 1 comments)

| Function | File:line | One-line WHAT |
|---|---|---|
| `FourSideField._on_field_changed` | `ui/theme_kit/four_side.py:196` | Forward one side edit as a live `preview` or committed `changed` value; link syncs all four. |
| `NumberField.scrub_to` | `ui/theme_kit/number_field.py:770` | Move value by drag delta and emit one live preview per changed step. |
| `NumberField._scrub_release` | `ui/theme_kit/number_field.py:803` | Commit a moved scrub on release; a plain click only focuses. |
| `_connect` | `ui/widgets/theme_designer/property_editor.py:360` | Wire a widget's commit signal (`changed` / `textChanged`) only, never `preview`. |
| `ThemePropertyEditor._add_sides` | `ui/widgets/theme_designer/property_editor.py:3540` | Build the Box Margin/Padding rows and write all four per-side keys on commit. |
| `_add_sides.previewed` handler | `ui/widgets/theme_designer/property_editor.py:3624` | Publish the same keyed side values live through `preview_many`. |
| `ThemeDocument.preview_many` | `ui/widgets/theme_designer/document.py:177` | Publish several in-flight values with one `previewed` emit. |
| `ThemePropertyEditor._bind` | `ui/widgets/theme_designer/property_editor.py:3790` | Bind commit writes plus the live `preview` path for ordinary controls. |
| `ThemePropertyEditor._preview_value` | `ui/widgets/theme_designer/property_editor.py:3894` | Publish an in-flight value through `ThemeDocument.preview` without commit work. |
| `ThemeDocument.preview` | `ui/widgets/theme_designer/document.py:160` | Put a live value in the theme dict and emit `previewed`; keep `changed` for commits. |
| `ThemeDesignerTab._on_document_previewed` | `ui/tabs/theme_designer_tab.py:911` | Arm one preview frame when an in-flight left-panel value lands. |
| `ThemeDesignerTab._apply_to_previews` | `ui/tabs/theme_designer_tab.py:1188` | Start a one-shot 16 ms frame timer once per burst, never restart it. |
| `ThemeDesignerTab._flush_preview` | `ui/tabs/theme_designer_tab.py:1207` | Publish the newest theme once, immediate on commit, in place on a frame. |

Renderer files `display/display.js` and `ui/widgets/display_view.py` were read
but **not edited** in this phase; the shared block remains byte-identical.


## Phase 3 baseline measurements (before any change)

Harness: `taskset -c 0 venv/bin/python /tmp/opencode/measure_margin_live.py`,
Qt offscreen, real QTest press/move/release on the shown Box Margin top field,
stub `ThemePreview` and recording `PreviewManager` at the tab boundary. Output
`docs/screenshots/polish_margin_padding_live_preview/measure_before.txt`.
Peak RSS printed from `resource.getrusage`. The 1.2 GHz target is approximated
by single-core pinning only; CDP 4x/6x applies to the renderer, which was not
changed here and already has a rAF live path, so no renderer throttle number
is claimed for this Python-side fix.

| Metric | Before |
|---|---|
| Drag step (mouseMove processed) first / median / p95 | 0.26 / 0.147 / 0.266 ms |
| Publishes in 60 separate press-move-release drags | 62 (all from release flush) |
| `previewed` emits in 60 drags | **0** |
| `changed` emits in 60 drags | 61 |
| 12-move burst: publishes before frame / after frame | **0 / 0** |
| Burst final commit: publishes / flush publishes | 1 / 1 |
| Idle 60 frames: publishes / previewed / changed | 0 / 0 / 0 |
| Determinism 50 identical drags | True (value 2 each time) |
| RSS 200 alternating drags: before / after / delta / peak KiB | 711964 / 1870844 / **1158880** / 1870756 |
| Widgets before / after 200 | 1168 / 1168 |

**Budget miss:** the preview never updates during a drag (0 publishes, 0
`previewed`), so the interactive-edit budget cannot be met at all before the
fix. Idle and determinism pass. RSS grew about 1.16 GB over 200 commit cycles
in this harness; isolated probes showed the growth is in the commit signal
path (one `document.set` with connected slots grows about 4 to 6 MB), not in
the drag-move path and not in `ThemeDocument.set` with no listeners. Widget
count stayed constant. The exact cause is **not confirmed** and is outside
this target (preview live path). It is recorded in KOSHER DECIDES.

## Phase 4 root causes (measured, not theorized)

**Primary, confirmed.** `ui/widgets/theme_designer/property_editor.py:3532`
`_add_sides` wires only the commit signal at line 3609 via `_connect`, and
`_connect` (line 360) looks only at `changed` / `textChanged`. `FourSideField`
emits `preview` on every drag step (`ui/theme_kit/four_side.py:104-106` and
`:204`, from `NumberField.scrub_to` at `ui/theme_kit/number_field.py:792-794`)
but nothing listens. The working pattern is `_bind` at
`property_editor.py:3868-3870`, which connects `preview` to `_preview_value`
and `ThemeDocument.preview` (`document.py:160`). This contradicts the written
rule `docs/theme_designer_spec.md:96-99` and the app's own consistent pattern,
so inventory row 10 is a BUG.

**Not a cause.** `blockSignals` / `_updating` in `FourSideField.set_value`
(`four_side.py:148-166,188-198`) only suppress programmatic rebinds; the
`mouseMove` probe emitted `preview` with no RSS growth. The 16 ms frame timer
(`theme_designer_tab.py:1188-1195`) is a coalescer and is unused because no
`previewed` emit occurs. The renderer rAF path (`display.js:1390-1455`) is
unused until an in-place theme publish arrives.

## Checklist

- [ ] Phase 0 setup
- [x] Phase 1 behavior inventory + intent comments
- [x] Phase 2 characterization tests: FEATURE tests 3 of 3 green before change;
      BUG reproduction `test_box_margin_drag_publishes_before_release` 3 of 3
      failed before change (expected, inventory row 10).
- [x] Phase 3 baseline measurements
- [x] Phase 4 root causes
- [x] Phase 5 one-change commits (in progress: first fix commit)
- [x] Phase 6 stress and failure cases
- [x] Phase 7 verify like Kosher would
- [x] Report

## KOSHER DECIDES

To fill from inventory. Anything ambiguous is left untouched.

## Feature map

To fill: function, file, line, one-line WHAT.

## Baseline numbers

To fill: time, throttled time, work counts, memory, idle, determinism.

## INTENT NOT CONFIRMED tags

To fill.

## Root causes

To fill with file and line.

## Commit list

To fill with before and after numbers. Comment-only commits listed separately.

## Report

To fill per phase with DONE / PARTIAL / NOT DONE.

---

# Final report

Branch `polish/margin-padding-live-preview` from `polish/justify-alignment`
(`81d175c`). No push. No stash. No em dash in added text. `SCHEMA_VERSION=2`.
Renderer files `display/display.js` and `ui/widgets/display_view.py` were
**not edited** on this branch (`git diff 81d175c..HEAD` empty for both), so
the byte-identical shared block is untouched. Pre-existing uncommitted
`themes/template.json` preserved and excluded.

## Phase 0 setup: DONE

Progress file created and ticked after every commit.

## Phase 1 inventory + intent comments: DONE

Inventory above (11 rows, file:line + evidence). FEATURE rows 1-9 and 11;
row 10 BUG with proof (contradicts `docs/theme_designer_spec.md:96-99` and
the app's `_bind` pattern). Comment-only commit `4cc356e` (5 files, comments
only; `test_theme_designer_live_preview.py` 6 passed, `test_refine_box.py`
111 passed after).

## Phase 2 characterization: DONE (one test updated at Phase 5, justified)

`tests/test_polish_margin_padding_live_preview.py`, commit `1e17165`.
Before fix: 2 pass 3/3, bug reproduction
`test_box_margin_drag_publishes_before_release` failed 3/3 (stable).
At Phase 5 the commit test was updated: it pinned `document.changed` count
and revision+1, artifacts of the no-preview world. The FEATURE invariant
(rows 3, 6: release finalizes all four sides in one commit pass) is now
pinned by final stored values plus exactly one editor `theme_changed` on
release, matching every `_bind` field. Justification recorded in KOSHER
DECIDES 6. No other test edited.

## Phase 3 baseline: DONE

Table above. Key miss: 0 `previewed` emits, 0 burst publishes before any
frame; preview could only repaint on release. Idle 0, determinism True.

## Phase 4 root cause: DONE

`_add_sides` (`property_editor.py:3532`) wired only `changed` via `_connect`
(line 3609; `_connect` at line 360 checks `changed`/`textChanged` only).
`FourSideField.preview` (emitted per drag step from `four_side.py:204`) had
no listener. Working pattern: `_bind` lines 3868-3870. Not causes:
`_updating`/`blockSignals`, the 16 ms coalescer, renderer rAF.

## Phase 5 fix: DONE, one commit

`18eac96`: `ThemeDocument.preview_many` (one emit + one revision per burst)
plus sides `previewed` handler mirroring the commit key building, writing
only through `preview_many` (no `_after_edit`, no normalize, no rebuild).
Intent comments updated in the same commit. After: 61/61 previewed emits,
12-move burst coalesced to 1 frame publish, release flush 1, idle 0.
Tests: characterization 3 passed 3/3; `test_refine_box.py` 111 passed;
`test_theme_designer_live_preview.py` 6 passed; `test_theme_kit_color_field.py`
23 passed; `test_theme_designer_stage2.py` 10 passed;
`test_theme_kit_paint_field.py` 5 passed; `test_refine_align_direction.py`
8 passed. No no-gain reverts.

## Phase 6 stress: DONE

Printed `docs/screenshots/polish_margin_padding_live_preview/stress_printed.txt`:
100 real edits in 0.142 s (budget met), no exception; rapid equals slow
(10==10); pending edit published before release; external revert during drag
no exception; extremes clamp 200/0; close/reopen editor 50 no exception;
peak RSS 163908 KiB in that process. Edit-during-drag with mouse grab is the
same gesture path as pending edit (covered). No undo stack on the document;
external revert covered instead. 4x throttle: `taskset -c 0` single-core
approximation used for all harness runs; CDP renderer throttle not
applicable (no renderer change), stated honestly.

## Phase 7 verify: DONE (visual not confirmed)

Frame tables `frame_tables_printed.txt`: at 60 Hz and 30 Hz, stored equals
published every frame, monotonic, no flicker, frame 30 equals frame 9,
release flush seen. Strips saved:
`docs/screenshots/polish_margin_padding_live_preview/margin_60hz_strip.png`
and `margin_30hz_strip.png` (Pillow tiles of frame vs published margin_top).
**Not confirmed visually**: this model has no image input; strips were
generated from the printed tables, not inspected. Characterization 3/3
after, regressions above one file at a time, `tools/autosize_table.py`
unchanged output saved. Comment audit
`comment_audit.txt`: INTENT NOT CONFIRMED tags in touched files 0;
KOSHER-DECIDES source tags in touched files 0 (decisions live in this file).
Every touched function has WHAT plus WHY/RULES/INVARIANT/PERF/SEE as
applicable; feature map below.

## KOSHER DECIDES (consolidated)

1. Typed side values do not preview per keystroke (NumberField pattern;
   one-line change noted in inventory). Untouched.
2. Live values increment document revision (existing pattern). Untouched.
3. Margin px/em, padding px, unset sides stored 0 (commit `c9c30de`).
   Untouched.
4. Release is one commit pass for all four sides. Untouched.
5. Commit-time RSS growth observed pre-fix (about 1.16 GB/200 cycles in
   harness, cause not confirmed, in changed-slot work). Post-fix delta in
   the same harness is 152 KiB because the deduped commit no longer emits
   `changed`. Untouched; needs its own measured prompt if pursued.
6. Live revision/commit-emit semantics match `_bind` fields: revision per
   live step, commit write deduped, `_after_edit` still emits once. The
   second shared editor also stays stale after ordinary field drags today
   (probe: B 40px vs doc 44). Untouched; one-line change noted above.

## Feature map (final)

| Function | File:line | WHAT |
|---|---|---|
| `FourSideField._on_field_changed` | `ui/theme_kit/four_side.py:196` | Forward side edit as live `preview` or committed `changed`. |
| `NumberField.scrub_to` | `ui/theme_kit/number_field.py:770` | Move by drag delta; emit one preview per changed step. |
| `NumberField._scrub_release` | `ui/theme_kit/number_field.py:803` | Commit moved scrub on release. |
| `_connect` | `ui/widgets/theme_designer/property_editor.py:360` | Wire commit signal only. |
| `ThemePropertyEditor._add_sides` (+ `previewed` handler) | `ui/widgets/theme_designer/property_editor.py:3540`, `:3624` | Build Box rows; commit writes keys, preview publishes keyed values live. |
| `ThemePropertyEditor._bind` / `_preview_value` | `ui/widgets/theme_designer/property_editor.py:3790`, `:3894` | Ordinary controls: commit + live preview pattern sides now mirror. |
| `ThemeDocument.preview` / `preview_many` | `ui/widgets/theme_designer/document.py:160`, `:177` | Publish in-flight values with limited emits; never `changed`. |
| `ThemeDesignerTab._on_document_previewed` | `ui/tabs/theme_designer_tab.py:911` | Arm one frame for a live value. |
| `ThemeDesignerTab._apply_to_previews` | `ui/tabs/theme_designer_tab.py:1188` | One-shot 16 ms coalescer, never restarted in a burst. |
| `ThemeDesignerTab._flush_preview` | `ui/tabs/theme_designer_tab.py:1207` | Publish newest theme once; immediate on commit. |

## Commits

- `4963192` docs: inventory + KOSHER DECIDES (no behavior change)
- `4cc356e` docs: intent comments (comment-only)
- `1e17165` test: characterization + bug reproduction
- `e2128ad` docs: baseline + root cause
- `18eac96` polish: live preview wiring (the fix)
- docs/evidence commit after this report

## Not confirmed

Real window (offscreen harness used, about 2x slower in real window per
AGENTS.md); Windows 1.2 GHz (single-core pin approximation only); CDP 4x
renderer throttle (no renderer change); strips not viewed; commit RSS
growth root cause (KOSHER DECIDES 5); full repo suite not run (relevant
files only, one at a time). Known baseline failure
`test_display_js::test_v2_block_visibility_toggles` untouched by this run.

## Before / after summary

| Metric | Before | After |
|---|---|---|
| previewed emits per 60 drags | 0 | 61 |
| burst publishes before frame | 0 | 0 (coalesced) |
| burst publishes after 1 frame | 0 | 1 |
| release flush publishes | 1 | 1 |
| idle 60 frames publishes | 0 | 0 |
| determinism 50 | True | True |
| RSS 200 drags delta | 1158880 KiB | 152 KiB |
| 100 edits in 1 s | n/a (no live path) | 0.142 s |
