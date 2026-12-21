# A7 Part B: large deck loading

Test deck: "Stage 4 Breast Cancer Healing", database id 1237, 189 slides
(found by title in the app database, the real one).
Tool: `tools/deck_load_bench.py`, real UI path (`SlidesTab._on_deck_selected`
-> `_show_slide` -> `SlideGridPanel.set_deck`), offscreen Qt harness, 1 ms
heartbeat for the longest main-thread stall, 5 opens per figure (3 warm runs
plus repeated opens). Peak RSS is from `resource.getrusage`.

## Before

| Metric | Value |
|---|---|
| click to first frame, median | 110.27 ms |
| click to first frame, p95 | 142.87 ms |
| full background load, median | 407.81 ms |
| full background load, p95 | 523.26 ms |
| longest main-thread stall, worst | 154.79 ms |
| RSS growth over 10 reopens of two decks | 99.3 MB |
| peak RSS | 428188 KiB |

The strip already built cards incrementally (`_build_jobs`, `_build_gen`,
`_build_more`), but each background chunk was a fixed 25 cards and the first
paint was a fixed 30 cards, so a chunk or the open blocked the event loop for
100 to 225 ms.

## Top costs

- `SlideCard` construction dominates: 2457 cards over the run, 3054.6 ms
  total, about 1.2 ms per card (widget, labels, style sheet, font metrics).
- `set_deck`'s plan pass over 189 slides is small (list work only).
- `get_deck` (SQLite read plus JSON parse) is small against the widget cost.

## After

`_BUILD_BUDGET_S` bounds every slice (8 ms, then tuned to 5 ms): the first
paint builds at least one row per column and then stops at the budget, and
each background slice builds cards until the budget is spent, then yields.
A generation token still cancels the chain when another deck opens.

| Metric | Before | After |
|---|---|---|
| click to first frame, median | 110.27 ms | 17.51 ms |
| click to first frame, p95 | 142.87 ms | 19.94 ms |
| full background load, median | 407.81 ms | 459.81 ms |
| full background load, p95 | 523.26 ms | 475.49 ms |
| longest main-thread stall, worst | 154.79 ms | 26.65 ms |
| RSS growth over 10 reopens | 99.3 MB | 94.6 MB |
| peak RSS | 428188 KiB | 421356 KiB |

The visible part is instant (target about 100 ms, met). The stall is much
smaller but still above one 60 Hz frame (16.7 ms) in the worst case.

## Leak check

RSS grows by about 95 MB over 10 reopens of two decks and does not come
back. That matches the earlier reports of tens of MB per editor reopen.
Not fixed here: it needs its own profile of what is retained (cards are
`deleteLater`d, so the suspects are QWebEngine views and Qt style caches).
Recorded as NOT DONE.

## What is not lazy

Every card is still a real `SlideCard` widget once its slice runs; there is
no row recycling or placeholder virtualization, so a 189 slide deck ends
with 189 widgets. Scrolling does not build on demand yet (`_build_through`
exists for selection). That is the next step if the memory matters.
