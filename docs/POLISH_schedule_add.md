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
- [ ] Phase 2 characterization tests
- [ ] Phase 3 baseline (numbers above)
- [ ] Phase 4 root cause (above)
- [ ] Phase 5 fix
- [ ] Phase 6 stress
- [ ] Phase 7 verify
