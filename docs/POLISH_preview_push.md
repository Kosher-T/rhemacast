# POLISH: preview queue push to live

Branch `polish/preview-push`, from `a1/cloak-inout`. Never pushed. No stash.
`themes/template.json` untouched. No em dash.

## Target

Decks tab, "Preview Queue": double clicking a preview card pushes it to the
live display. The operator reports it feels slow and suspects the live strip
UI is rebuilt on every push. Out of scope: everything else. Deck loading into
the live and preview strips may be touched only to help this.

## Checklist

- [x] Phase 0: branch + this file
- [x] Phase 1: behavior inventory
- [x] Phase 2: characterization tests (3 of 3 runs green before any change)
- [x] Phase 3: baseline numbers
- [x] Phase 4: root causes
- [x] Phase 5: optimizations, one per commit, both with a measured gain
- [x] Phase 6: stress (partial, see below)
- [x] Phase 7: verify (partial, see below)

## Behavior inventory

The target is one gesture: double click a preview card.

| Behavior | Evidence | Class |
|---|---|---|
| Pushes the clicked slide to live: `_current_display`, `publish_live`, live strip selection | `slides_tab.py` `_on_preview_slide_double_clicked` -> `_show_slide(live=True)` | FEATURE |
| Live strip is refreshed when its copy of the deck is stale (same id, edited slides) | `_sync_grid` docstring "Pass force=True when the deck object is fresh" | FEATURE |
| One payload per active output, each from that output's own theme | `_broadcast_to_ws` per-output loop | FEATURE |
| A single click on a preview card is preview-only | `_on_preview_slide_clicked` -> `_show_slide(live=False)` | FEATURE |
| A push while Out sets In | `publish_live` -> `motion.push` | FEATURE |
| Does not decloak (A1 privilege: only the LIVE queue does) | `DECLOAK_GESTURES` | FEATURE |

No BUG was found in the behavior itself. The report is about cost.

## Root causes (measured, file and line)

1. `ui/tabs/slides_tab.py:844` `_on_preview_slide_double_clicked` passes
   `force_grid=True`; `_sync_grid` (`:580`) then calls
   `SlideGridPanel.set_deck`, which destroys and rebuilds the whole LIVE
   strip (`ui/panels/slide_grid_panel.py:472`). On a 100 slide deck that is
   about 57 `SlideCard.__init__` per push, each re-reading strip settings
   from SQLite (1230 `get_setting` calls per 10 pushes in the profile).
2. `ui/tabs/slides_tab.py:457` `_broadcast_to_ws` resolved each output's
   theme twice (once in `_slide_display_ref`, once in `_build_payload`), and
   `_show_slide` resolved the main output once more: 8 `resolve_theme` per
   push. Each resolve scans the theme files for changes and deep-copies the
   whole theme (about 3 to 4 ms).

## Baseline and after (100 slide deck, offscreen harness)

| Metric | Before | After |
|---|---|---|
| median push | 215.45 ms | 24.49 ms |
| p95 push | 243.11 ms | 106.61 ms |
| first push (cold) | 300.56 ms | 201.88 ms |
| LIVE strip rebuilds per push | 1 | 0 |
| `resolve_theme` per push | 8 | 4 |
| `_build_payload` per push | 4 | 4 |
| one core pinned (taskset), median | not measured | 24.75 ms (no change: the rest is not CPU bound in this process) |

The first push is cold (fonts, lazy strip build, WebEngine warm-up) and was
not optimized. The remaining median is dominated by the 4 theme resolves
(about 13 ms) and the live WebEngine paint.

## Commits

| Commit | What |
|---|---|
| `e13fdcd` | characterization tests (5, 3 of 3 green on unmodified code) |
| `e58a7b6` | an unchanged deck moves the selection instead of rebuilding the strip |
| `2763282` | one theme resolve per output per push |
| (this one) | measurement tool and report |

## Feature map

| Function | File:line | WHAT |
|---|---|---|
| `deck_fingerprint` | `ui/panels/slide_grid_panel.py:59` | What a strip paints for a deck, as a comparable value |
| `SlideGridPanel.set_deck` | `ui/panels/slide_grid_panel.py:472` | Builds the cards and records the fingerprint they came from |
| `_sync_grid` | `ui/tabs/slides_tab.py:580` | Selection-only when the strip's cards already match, rebuild otherwise |
| `_resolved_output_theme` | `ui/tabs/slides_tab.py:295` | One output's theme, resolved once per push |
| `_build_payload` | `ui/tabs/slides_tab.py:314` | The payload, taking a shared resolved theme |
| `_slide_display_ref` | `ui/tabs/slides_tab.py:549` | The title line, sharing the same resolved theme |
| `preview_push_measure` | `tools/preview_push_measure.py` | Counts rebuilds/resolves and times the real push |

## INTENT NOT CONFIRMED

None. The fingerprints' purpose and the per-output resolve are documented in
the code and the commits.

## KOSHER DECIDES

1. **The rest of the cost needs a theme cache in `core/theme_loader.py`.**
   What: 4 resolves per push remain, about 13 ms, each a file-change scan plus
   a deep copy. Why intended: resolving is the documented way to get a theme
   and theme_loader is outside the allowed target. Why a bug: the same theme
   name is resolved 4 times in one push. One-line change to alter it: cache
   `_resolved_for(name)` and clear it in `_check_for_changes`. Left untouched.
2. **`_sync_grid`'s `force` is now advisory.** What: a forced sync with an
   unchanged fingerprint is selection-only, so the scroll position is kept
   instead of reset (`slides_tab.py:580`). Why intended: the docstring says
   force means "fresh object", not "reset the view". Why it might matter: a
   caller that wanted the reset no longer gets it. One-line change: rebuild
   whenever `force` is true.
3. **The seed payload still resolves the main output separately from the
   broadcast.** What: `_show_slide` resolves once for its payload, then the
   broadcast resolves that same output again (`slides_tab.py:618`). Why
   intended: the two calls are separate and the seed also serves the in-app
   live view. One-line change: pass the resolved tuple into the broadcast.
   Left untouched.

## Stress

- 100 rapid real double clicks, then 100 with 5 ms waits: identical final
  state `(slide 5, "line 5")`, about 28 ms per push in both, so no degradation
  under load.
- Determinism: 50 identical pushes produced 1 distinct result.
- Memory (warm): 200 pushes grew RSS by 4.8 MB, the next two rounds by 0.8
  and 0.7 MB, so it plateaus (no per-push leak). Peak RSS of the run stayed
  under 400 MB, well inside the 4 GB limit.

Not run: edit during a drag, close/reopen 50 times, the Chrome 4x throttle
(the target action is a Qt path, not a Chrome page).

## Phase status

| Phase | Status |
|---|---|
| 0 Setup | DONE |
| 1 Inventory | DONE (6 behaviors, all FEATURE, no BUG) |
| 2 Characterization | DONE (5 tests, 3 of 3 runs) |
| 3 Baseline | DONE |
| 4 Root cause | DONE (2 causes, profiled) |
| 5 Optimize | DONE (2 commits, both measured) |
| 6 Stress | PARTIAL (rapid input, determinism and memory done; the rest listed above) |
| 7 Verify | PARTIAL: no frame table or strips, because the target is a Qt UI action whose WebEngine surface cannot be captured in this harness, and this deployment cannot report image content anyway. Regressions re-run, memory re-measured, comment audit by reading. |

## NOT DONE

- Frame protocol and contact sheet: not done. The pushed surface is a
  `QWebEngineView` that grabs as an all-black image in this offscreen harness
  (measured in A0), and I cannot view images in this deployment.
- 4x CPU throttle of the Qt action: approximated with a one-core pin, which
  showed no change, so it is not a CPU-bound path in this process.
- Real Wayland window.
