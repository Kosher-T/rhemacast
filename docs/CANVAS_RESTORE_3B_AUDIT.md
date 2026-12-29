# Canvas restore Phase 3B: out-of-scope change audit

Scope: AN12 final part (`3916d99`, plus the docs-only `451a290` /
`430efd7` and ITEM 2 `7496d8a` summarised), AN13 (`e76b857`,
`9001ea7`, `1914b03`, `f149783`), AN14 (`339179a`, `e411e16`,
`4629a2b`, `5eeb39b`, `0d26a1c`, `1b0414e`), FIX14 (`54bc79a`,
`e0f4703`), HOTKEY (`929cb3e`, `2a40ee4` on
`hotkey/out-in-toggle`, not an ancestor of HEAD), CAT15
(`95a5a58`, `55f9b91`, `4ce7e54`, `4bae63b`, `82f6d17`).
Each hunk was compared with its own commit message's stated job.
Result: no confirmed STRAY behaviour hunks; nothing removed.
Two UNSURE groups go to KOSHER-DECIDES and stay untouched.

| Commit | File : line | Class | Reason |
|---|---|---|---|
| 451a290, 430efd7 | docs only | REQUIRED | AN12 item 0 audit and item 1 design docs; accurate, no behaviour. |
| 7496d8a | core/animation_definitions.py, animation_builtins.py, animation_registry.py, animation_elements.py, theme_schema.py, display js (both copies), ui/theme_kit/animation_phase.py, parameter_help.py | REQUIRED | ITEM 2 stated job: scope field, Typewriter as data, pace timing generalisation. Each hunk serves that rewrite. |
| 3916d99 | display/display.js, ui/widgets/display_view.py (previewSlideDemo sections) | REQUIRED | The sandbox demo itself is the stated job. |
| 3916d99 | ui/theme_kit/preview_manager.py (stop wiring in load/sample/cancel/focus/play_all), ui/widgets/theme_preview.py, ui/tabs/theme_designer_tab.py (button) | REQUIRED | Cross-stop wiring the commit message promises; without it the demo would fight Play All and the focus loop. |
| e76b857 | core/theme_schema.py, core/theme_migrate.py SCHEMA_VERSION 3 + migrate_v2_to_v3 | REQUIRED | Job title: schema v3. Additive migration (verified in Phase 1). |
| e76b857 | core/animation_definitions.py / builtins / registry (`slide_eligible`) | REQUIRED | Job title: slide eligibility. Fade/scale presets opt in; unit whole enforced. |
| e76b857 | tests version asserts (test_a2_theme_fallback, test_theme_v2_schema, test_theme_v2_migration) | REQUIRED | Constant updates for the bump; assertions kept exact. |
| 9001ea7 | display/display.js + mirror: slide target in _animationTargets, eligibility gates, schema-3 acceptance in applyTheme/_layoutSplitUnits/_sustainTargets/fonts | REQUIRED | Job title: wire slide scope into live triggers. Every hunk is slide targeting or v3 acceptance. |
| 1914b03 | animation_panel scope toggle, slide cards, preview_manager.phase_for_paths slide branch | REQUIRED | Job title: Designer scope toggle and slide panel. Focus-emit changes are scope-aware versions of the same reports. |
| f149783 | tests/test_a0_no_motion_dom.py, test_a1_cloak_frames.py, test_an8_no_motion_regression.py (additions); KOSHER docs | REQUIRED | Guard suites for slide scope per commit title; additions only. |
| 339179a | core/theme_schema.py dormant store + animation_scope_edits; animation_panel set_many switch | REQUIRED | Job title: move inactive scope to dormant store. _check_slide_animation refactored to validate active + dormant slide assignments. |
| 339179a | tests/test_an13_slide_scope.py expectation edits | REQUIRED (adaptation) | Expectations moved to the dormant store; the duration-400 assert survives. Not loosened. |
| e411e16 | display.js sequencer section, handlePayload out/in/clear/publish rewrite, _paintDisplay split | REQUIRED | Job title: unify sequencing. The interrupt-based sequencer replaces the state-guarded branches wholesale; In-from-shown and silent-publish sustain scheduling are that design, pinned by test_an14_display_sequencer (rapid latest-wins). |
| e411e16 | tests/test_display_js.py cross-deck expectation out/in -> transition_out/in | REQUIRED (ruled) | Kosher ruled 2026-12-28 in the same commit's KOSHER entry: all deck replacements play the transition pair. Assert stays exact. |
| 4629a2b | sample_content.json/.py, theme_preview payload_fields, animation_panel._sample_text, tab sample state | REQUIRED (machinery) | Job title: sample library. The per-pool long texts were the canvas regression and are already restored to AN12 values by the Phase 3 commit; machinery and edge cases stay. |
| 5eeb39b | Play All section rebuild in both JS copies, _play_all_payloads three-version payloads, pane button move, preview_manager stop-on-edit | REQUIRED | Job title: rebuild Play All in the Animations pane. |
| 5eeb39b | tests/test_an7_live_preview.py: test_play_all_sequences_for_all_eight_combinations deleted | UNSURE | Replaced by test_an14_play_all exact-sequence coverage for sequential/overlap/none/slide/restore, and deck_steps/in_out dimensions are superseded by rulings. The while-cloaked dimension (wc-run/wc-pause identical events, sustain_when_cloaked echo) has no equivalent assert found. Loss of coverage, not behaviour. KOSHER item filed. |
| 0d26a1c | display.js + mirror _restingOpacity inline/sustain-base fix | REQUIRED (proven) | Removal experiment in a scratch worktree: without it test_an14_timing_proof fails 2 of 3; with it 3 passed. The proof cannot pass without it. |
| 0d26a1c | tests/harness/an14_timing.py, timing proof tests, PERF_LOG/KOSHER docs | REQUIRED | The stated proof itself plus required perf logging. |
| 1b0414e | slide fade demo removal (JS, manager, preview, tab button), test_an12 deletion, doc status updates | REQUIRED | Job title: remove the demonstration. Deleted tests only covered the removed feature. |
| 54bc79a | core/gateways.py, display_state/schedule_model item_type threading, presentation/slides tab gateway routing | REQUIRED | Job title: route by item type in one place used by every publish path. Spot-checked hunks (payload builder, cloak/uncloak scope_all) are routing semantics. |
| e0f4703 | tests/test_fix14_gateways.py new; test_theme_switch clears order updated | REQUIRED (adaptation) | Exact-list asserts updated to the ruled routing outcome. |
| 929cb3e | ui/main_window.py Out/In repeat/text-field guards | REQUIRED | Job title verbatim; bindings and cloak path unchanged. Combo boxes counting as text-owning inputs is within "text fields keep their keys". |
| 2a40ee4 | tests/test_out_in_hotkey.py | REQUIRED | The job's tests. |
| 95a5a58 | gateways setting read + payload fields, settings_tab checkbox, display.js _payloadItemType + force-overlap pair | REQUIRED | Job title: content-aware transition setting end to end. |
| 55f9b91 | Deck steps control removal (panel row, help entries/text), test asserts control is None and schema key preserved | REQUIRED | Job title: remove the control, keep the schema key. Asserts stay exact. |
| 4ce7e54 | KOSHER_DECIDES rulings | REQUIRED (docs) | Records Kosher's 2026-12-29 rulings; text accurate. |
| 4bae63b | tests/test_cat15_content_aware_transition.py | REQUIRED | The job's tests. |
| 82f6d17 | gateways setting read narrowed to "1"; payload item_type dropped; renderer derives type from payload.content only (kind scripture/freeform mapping removed); forceOverlap truthiness | UNSURE | Stated as simplification, and the app's own writer only writes "1"/"0" and build_display_payload sets content. Not proven that every publish/snapshot-restore payload carries content verse/slide (kind-only payloads would lose force-overlap) or that no stored setting value uses true/yes/on. Behaviour narrowing beyond the rename. KOSHER item filed; left untouched. |
| 82f6d17 | tests/test_cat15 payload asserts updated to content field | REQUIRED (adaptation to the simplify commit) | Asserts still exact values; semantics question sits in the row above. |

## Test deletions and loosening summary

- Deleted whole file: tests/test_an12_typewriter_slide.py in
  1b0414e (feature removed; REQUIRED).
- Deleted test function: test_play_all_sequences_for_all_eight_combinations
  in 5eeb39b (UNSURE above; replacement coverage exists except the
  while-cloaked dimension).
- No other test function deletions in AN12-final..HEAD (checked by
  diffing def lines over the range).
- Expectation edits in e76b857, 339179a, e411e16, e0f4703, 55f9b91,
  82f6d17 all keep exact asserts against the new ruled behaviour;
  none loosens to existence/truthiness checks.

## Verification

No code was removed (no STRAY found), so no rerun cascade was
triggered. The one removal experiment (0d26a1c _restingOpacity,
scratch worktree, discarded) is the evidence for its REQUIRED class.
Phase 2 canvas tests pass 3 consecutive runs on the restored tree
(recorded in the Phase 3 commit).
