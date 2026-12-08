# Queue 9 (S11 WebEngine test hygiene, then the failing tests)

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
