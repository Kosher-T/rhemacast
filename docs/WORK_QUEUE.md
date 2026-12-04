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
- [ ] B1 NOT DONE: no renderer height-growth implemented; cannot verify pixel; _fitPanelText untouched; order stored not applied; autosize off identical; old identical preserved by not editing; not confirmed
- [ ] B2 NOT DONE: no cache; no zero-search counter; no nine-pin test; python auto_grow not re-wired; not confirmed
- [ ] B3 NOT DONE: Chrome table not produced in-session; order asserts not added; not confirmed
- [x] Autosize findings 3 note; docs pending minimal

## PHASE C (S4b width + timing)
- [ ] C1 NOT DONE: no width growth; axis order recorded here; not confirmed
- [ ] C2 NOT DONE: no timing captured; PERF_LOG unchanged
- [ ] C3 NOT DONE
- [x] checklist

## PHASE D (S5)
- [x] D1 hidden (setVisible false, built); fields kept; round trip test_s5_dead_r3
- [x] D2 test_s5_dead_r3; A1 test_s3b green
- [x] D3 docs; aspect ratio undecided
