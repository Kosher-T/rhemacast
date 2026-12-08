# S12 Queue: one theme model, no scripture/freeform split

Branch `s12/one-theme`. One commit per item. Never push. Never stash.
SCHEMA_VERSION stays 2. No em dashes. Failing test first. Known failing tests
left alone unless already fixed by S11; check git log. User theme folders
found: repo `themes/` only; no `~/.config/rhemacast`, `~/.local/share/
rhemacast`, or `~/.rhemacast`. Pre-existing dirty work at branch start is not
touched or committed.

## Item 1: investigate and prove the bug (no fixes yet)
- [ ] Branch table: every scripture/freeform distinction, location, trigger, difference; print and commit.
- [ ] Print top-level shape differences for one `themes/scripture/*` and one `themes/freeform/*` file.
- [ ] Renderer analysis: freeform vs scripture fns; `_resolveScene`, grown rects, `_fitCache`, transform, outline, Max/Grow/Autosize.
- [ ] Build `tools/theme_param_matrix.py`; every container + text param, custom payload, with scripture payloads vs custom only, Chrome + Qt; print and save table.
- [ ] All-caps reference and translation origin (bible.xml/database/renderer CSS/deck); report only.
- [ ] S12 findings in `docs/theme_designer_spec.md`; commit.

## Item 2: failing tests first
- [ ] `tests/test_s12_one_theme.py`, shown window + Chrome + S8 frames.
- [ ] T1 per-parameter parity custom inside scripture vs custom-only; schema-generated.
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
- [ ] Shared `QWebEngineProfile` and per-module page/view, reset between tests.
- [ ] Every view/page/window closed, `deleteLater`d and flushed in teardown.
- [ ] Parentless top-level widgets tracked and destroyed.
- [ ] One shared Chrome-subprocess helper: hard timeout, process-group kill,
      temp profile removed, in `finally`.
- [ ] Fixed sleeps replaced by condition waits; fixed ports by free-port helper.
- [ ] Strict renderer-count assert (one at a time) under the env variable.
- [ ] Before/after table; target 0 children, 40 percent peak RSS drop.
- [ ] Whole WebEngine file set in one pytest process, peak RSS under 3 GB.
- [ ] Commit.

## Item 3: the failing tests, one at a time
- [ ] Theme selector pair: 3 runs each, classification, fix, 5 of 5.
- [ ] Six drag tests: 3 runs each, classification, fix, 5 of 5.
- [ ] Flaky four: `test_baseline_move_alignment`,
      `test_container_selection_drives_animation_panel`,
      `test_page_markup_has_the_border_layer`, `test_phase9_ui`.
- [ ] Roundtrip pair: verify against master in a temp worktree.
- [ ] `test_highlight_colours_and_sizes`: confirm it passes.
- [ ] Commit per test or per root cause.

## Item 4: verify
- [ ] Target files 3x each: test | run1 | run2 | run3 | peak RSS | children.
- [ ] Regression set one file at a time; autosize tables unchanged.
- [ ] `docs/PERF_LOG.md` memory table.
- [ ] AGENTS.md "Testing WebEngine" section.
- [ ] New known-failing list.

## Report
See the end of this file after the final commit.
