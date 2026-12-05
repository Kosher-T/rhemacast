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
- [x] B1 investigate 4 numbers untied+tied; name outlines; root cause; commit.
- [x] B2 failing QTest test on left properties panel; commit.
- [x] B3 fix root cause; pins + growth boundary tests; commit.

## Final
- [ ] Save report into this file; git status clean.

## FINAL REPORT Queue 6

### A0 DONE
`ccf947c`. Standing rule confirmed.

### A1 DONE
`8553ff5` (failing), `fdfc2df` (fix). Two failures first: autosize off showed `rowVis=True, labelVis=True` for Min size; order `font_family,size,min_size,autosize,weight,font_style`. Fix: whole `PropertyRow` hidden via `_bound_rows`; Min size built once in text specs; order Font,Size,Autosize,Min size,Resize order,caption,Weight,Style. Tests `test_s6a_font_section.py` 2 passed.

### A2 PARTIAL
`2d6196c` (failing: first attempt `setValue` missing, second `set_value` no emit, third `set_value(emit=True)` wrote 10/50 unclamped), `ef202b1` (fix). Panel clamps Size>=Min and Min<=Size, one revision; schema clamp on load verified (`size:10,min:20 -> size:20`). `test_s6a_clamping.py` 3 passed. **Missing:** Ctrl+Z real-key verification. `ThemeDocument` has no `undo()` (document.py:48); tests revert with `replace(snapshot, source=object())`. One revision shown, real Ctrl+Z not confirmed.

### A3 DONE
`7fe574f`. Removed `max_size` from schema/defaults/validation, panel, renderer (`--rc-text-max-size`, autoFitText nominal cap, applyLook/applySplitLook/applySplit), bundled themes, fixtures, examples, docs. Rewritten: themes/scripture/default.json + .bak, lower_third.json, themes/freeform/slides.json, slides_grouped.json, tests/fixtures/v1_shipped_themes.json, docs/theme_schema_examples/*.json, tests/test_theme_v2_animation_runtime.py, test_theme_designer_stage2.py, test_theme_v2_designer_roundtrip.py, test_theme_v2_schema.py, test_slides_theme.py, test_s6b_nominal_cap.py, docs/PANEL_ORGANIZATION.md, theme_file_reference.md, theme_schema_v2.md, theme_effect_matrix.json, theme_parameter_atlas.json, others. 85 relevant tests passed. `test_theme_v2_designer_roundtrip` two failures reproduced on baseline `ef202b1` (old multi-block format unsupported, no valid container survives). Animation runtime inlineFont expectations updated `<78/<76 -> <=78/<=76` only. Tables equal S6b:

```
font-first: 5 60.0/150.0/no; 10 60.0/150.0/no; 20 60.0/150.0/no; 40 57.0/150.0/no; 60 41.0/150.0/no; 100 31.0/150.0/no; 150 29.0/150.0/no; 200 25.0/150.0/no; 300 20.0/150.0/no; 400 20.0/168.0/no
container-first: 5 60.0/150.0/no; 10 60.0/150.0/no; 20 60.0/150.0/no; 40 60.0/216.0/no; 60 60.0/288.0/no; 100 50.0/300.0/no; 150 41.0/300.0/no; 200 35.0/300.0/no; 300 31.0/300.0/no; 400 25.0/300.0/no
```

### B1 PARTIAL
`553e267`. Attempt 1: `set_value(emit=True)` on left panel; attempt 2: QTest double-click + type (single click was attempt 0 and did nothing; `_ValueEdit` read-only, double-click enters typing). Numbers untied width 800->500: stored 800->500, resolve_scene 800->500, DOM 800->500, overlay 93.75->58.59 widget px at zoom 0.1171875 (800->500 design px). Tied identical. Height 300->150: all four agree; overlay 35.15625->17.578125 widget px. **No two numbers disagree; root cause not reproduced.** Outlines: selection/handles StageSurface `_box_rect`/`_handle_rects`, tie ropes StageSurface, group frame renderer `_paintGroupFrame` + `_group_scene`.

### B2 PARTIAL
`1df5b59`. `test_s6c_boundaries.py::test_width_height_edit_moves_boundary` 4 passed with real QTest double-click/type. It is not a failing test: no disagreement reproduced in B1. First version failed only because it compared before-DOM to after-resolved; fixed to compare each frame to its own resolved rect.

### B3 PARTIAL
`1df5b59`. `test_grown_boundary_can_follow_both_orders` 1 passed: growth > nominal and overlay follows when the grown rect is fed through `_on_canvas_preview`. **Missing:** automatic overlay update when the renderer grows (S4a) is not confirmed; no renderer-to-Qt feedback path was found. Two attempts: probe with QTest edits where no growth occurred, then direct `_render_one` growth + explicit preview feed.

### Totals
51 passed final relevant run. Byte-identical: `_fitPanelText`, `_fitPanelTextGrow`, `_fitPanelTextGrowCompute`, `_containerAutosizeOn`, `_clearFitCache`, `_resolveScene`, `autoFitText` in display.js == display_view.py; `node --check` ok. Branch `wip/text-groups`; nothing pushed; no stash; git status clean at final check.
