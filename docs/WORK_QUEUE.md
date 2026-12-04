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
- [ ] C1 width growth both orders max_width; axis order recorded; bounded cached; nine-pin; old identical
- [ ] C2 timing one fit + 60 edits; <20ms goal; PERF_LOG
- [ ] C3 python/js 0.5; Chrome table width+height; docs
- [ ] checklist

## PHASE D (S5)
- [ ] D1 hide autoOrder/aspectLock/aspectRatio/ratioLimit UI (not fields); round trip
- [ ] D2 tests; A1 still works
- [ ] D3 docs; aspect ratio undecided note
