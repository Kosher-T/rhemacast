# POLISH: schedule add performance

Branch `polish/schedule-add`, from `a6/live-snapshot`. Never pushed, never
stashed. No em dash.

## Target

Adding an item to a long schedule is slow. Out of scope: anything else.

## Behavior inventory

| # | Behavior | Evidence | Class |
|---|---|---|---|
| 1 | `ScheduleModel.add_item` appends, stamps `_sched_uid` and emits `items_changed` | `core/schedule_model.py:70-77` | FEATURE |
| 2 | Every `SchedulePanel` sharing the model re-renders on that signal | `ui/panels/schedule_panel.py:434-435` | FEATURE |
| 3 | `_rebuild` clears the list and recreates every row widget, preserving selection by uid and scroll position (bottom follows bottom) | `ui/panels/schedule_panel.py:518-551` | FEATURE |
| 4 | A row is a `ScheduleItem` widget set with `setItemWidget`, then unpolished and polished | `:494-516` | FEATURE |
| 5 | Color coding, when on, is assigned positionally over all rows | `:607-678` | FEATURE |
| 6 | Two panels (SCRIPTURE and SLIDES) render the same schedule | `core/schedule_model.py:1-10` | FEATURE |
| 7 | Cost of one add grows with the number of rows | measured below | BUG (operator reports it, and the code is a full rebuild per add) |

## Baseline (offscreen harness, one panel, production add_item)

| Rows before add | One add |
|---|---|
| 10 | 114.49 ms |
| 50 | 598.64 ms |
| 100 | 1277.39 ms |
| 200 | 3447.73 ms |

Linear in the row count per add, so quadratic to build a schedule.

## Root cause

`items_changed` is connected to `_rebuild`
(`ui/panels/schedule_panel.py:434`). `_rebuild` (`:518-551`) clears the
`QListWidget` and constructs one `ScheduleItem` per row through `_add_widget`
(`:494-516`), including `setItemWidget` and a style unpolish/polish per row.
Each add therefore rebuilds every row, in every panel bound to the shared
model.

## Checklist

- [x] Phase 0 branch + this file
- [x] Phase 1 inventory
- [x] Phase 2 characterization tests (6, 3 of 3)
- [x] Phase 3 baseline (numbers above)
- [x] Phase 4 root cause (above)
- [x] Phase 5 fix (two commits: keyed append, incremental colors)
- [x] Phase 6 stress (determinism, memory)
- [x] Phase 7 verify (partial)

## After

| Rows before add | Before | After (colors off) | After (colors on) |
|---|---|---|---|
| 10 | 114.49 ms | 10.33 ms | 10.54 ms |
| 50 | 598.64 ms | 10.27 ms | 10.99 ms |
| 100 | 1277.39 ms | 10.64 ms | 11.15 ms |
| 200 | 3447.73 ms | 11.65 ms | 12.74 ms |

Flat in the row count for both color modes. The remaining ~10 ms is the
construction of the one new `ScheduleItem`.

## Determinism and stress

- 100 adds fast (no waits) versus slow (2 ms between): identical rows, colors
  and order.
- Five repeated 100-add runs: one distinct result.
- Memory: 200 adds raise RSS by 9.6 MB (the 200 live row widgets), then three
  add/remove cycles show zero further growth (76.0 MB steady). No leak.
- Peak RSS of the stress run: 77624 KiB.

## Feature map

| Function | File:line | WHAT |
|---|---|---|
| `_add_widget` | `ui/panels/schedule_panel.py:497` | Build one row widget for one model item |
| `_sync_rows` | `ui/panels/schedule_panel.py:521` | Reconcile rows by uid, appending only the new ones |
| `_rebuild` | `ui/panels/schedule_panel.py:565` | Full re-render, preserving selection and viewport |
| `_color_for` | `ui/panels/schedule_panel.py:682` | One row's palette shade and the next walk state |
| `_assign_colors` | `ui/panels/schedule_panel.py:717` | Full color walk and state reset |
| `_assign_color_tail` | `ui/panels/schedule_panel.py:735` | Color the appended rows only |

## KOSHER DECIDES

1. **Non-append changes still rebuild.** Reorder, delete and a replaced item
   dict go through `_rebuild` (O(n), rare). Reconciling them keyed is possible
   but is more surface for no operator-visible gain today.
2. **Two `_sync_selection_state` definitions** exist in `SchedulePanel`
   (now `:765` and `:825`, were `:682` and `:742`); the later one wins and
   the first is dead. One-line change: delete the first. Left untouched.
3. **`_color_state` invalidation** relies on the model signals. A direct
   mutation of a row's data outside the model could leave the tail walk
   stale. Every mutation in the app goes through `ScheduleModel`.

## NOT DONE

- Frame tables and contact sheets: not produced. This deployment cannot
  report image content, so visual items are not confirmed visually.
- CPU throttle (1.2 GHz approximation) and a full 60-frame idle count.
- Closing and reopening the view 50 times.
- A real Wayland window.
