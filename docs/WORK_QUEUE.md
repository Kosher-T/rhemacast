# Queue 6 (S6a, S6b leftovers, S6c)

Stop only after the last item. One commit per item. Tick after each commit.

## A0 Setup
- [x] Create WORK_QUEUE.md; standing rule in AGENTS.md; commit `ccf947c`.

## PHASE A font panel (UI + schema, renderer edits only in A3)
- [x] A0 investigate: spec "S6a findings", file+line, label/control isVisible.
- [x] A1 row order + fully hidden rows; build Min size once in autosize group; failing QTest first; commit.
- [x] A2 clamping Size/Min size, one revision, Ctrl+Z, schema load clamp; commit.
- [x] A3 remove max_size from schema/panel/themes/fixtures/docs + renderer nominal cap; tables equal S6b; commit.

## PHASE B S6c boundaries
- [ ] B1 investigate 4 numbers untied+tied; name outlines; root cause; commit.
- [ ] B2 failing QTest test on left properties panel; commit.
- [ ] B3 fix root cause; pins + growth boundary tests; commit.

## Final
- [ ] Save report into this file; git status clean.
