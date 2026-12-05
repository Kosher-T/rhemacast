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
