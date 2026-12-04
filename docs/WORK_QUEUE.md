# Work Queue 5 (wip/text-groups)

Names verified: `_fitPanelText`, `_panelFitTarget`, `_containerSize`,
`_resolveScene`, `_fitPanelText` shrink-only binary `while(hi-lo>0.5)`,
`_applySplitLook`, `_applyLook`, `_resolveLength`, `_applyNested...`;
`_make`, `_add_container_item`, `_add_specs`, `ParamGroup`, `_add_container_sub`,
`_refresh_autosize`, `_refresh_size_markers`, `_after_edit`,
`effective_container_autosize`, `_validate_container`, `_validate_block`,
`_apply_nested_position_rule`, `_current_ratio_value`, `resize_with_pin`,
`auto_grow`, `container_geometry`. renderer `autoFitText`. `CompactDropdown`,
`ChipSelect`, `PropertySection`. display.js + display_view shared block.

## PHASE A (S3b)
- [x] Investigate findings -> spec "S3b findings"
- [x] A1 container Autosize standalone Max width/height; effective; no rewrite; one rev; tests/test_s3b_container_autosize
- [x] A2 caption; lazy order (partial min); test_s3b_autosize_order; perf
- [x] A3 FIX1 aspect keys; Lock one rev; test_fix1_aspect_keys; highlight hovers+passes (no change)
- [x] docs

## PHASE B (S4a height)
- [x] Investigate findings -> spec "S4a findings"
- [x] B1 height growth both orders (`_fitPanelTextGrow`, `_fitFontDown`, <=12/0.5); autosize off and old path unchanged; tests/test_s4a1_height_growth.py 7 passed
- [x] B2 S4a2: explicit-key guard; pin invariance 0.01 (top/center/bottom+tie); fit cache + zero-search 60; tables identical; nine-pin = top/center/bottom + tie; python `auto_grow` not re-wired
- [x] B3 Chrome table both orders + order asserts PASS; screenshots docs/screenshots/s4a1/; nominal height 150 (prompt fixed max only)
- [x] Autosize findings 3 + theme_file_reference growth rules + PERF_LOG

## PHASE C (S4b width + timing)
- [ ] C1 NOT DONE: no width growth; axis order recorded here; not confirmed
- [ ] C2 NOT DONE: no timing captured; PERF_LOG unchanged
- [ ] C3 NOT DONE
- [x] checklist

## PHASE D (S5)
- [x] D1 hidden (setVisible false, built); fields kept; round trip test_s5_dead_r3
- [x] D2 test_s5_dead_r3; A1 test_s3b green
- [x] D3 docs; aspect ratio undecided
