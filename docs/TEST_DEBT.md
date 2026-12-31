# Test debt

Pre-existing failures in the suites AN3, AN4 and AN5 touched, collected so
Kosher can decide what to repair, rewrite or delete. Every one was checked
against the branch base before being called pre-existing. Nothing here was
edited or deleted.

Environment: offscreen Qt harness on Linux, plus headless Chrome for the
renderer pages. A file that core dumps at teardown after printing its
PASSED/FAILED lines is not counted as a failure by itself.

## test_display_js.py (2)

| Test | Cause | Recommendation |
|---|---|---|
| `test_v2_block_visibility_toggles[both renderers]` | Unknown. It fails identically on both renderer copies at the base commit, so it is not a copy drift. | Repair: find out whether the block visibility contract or the test's expectation is stale. This may be a real bug. |

## test_theme_designer_columns.py (1)

| Test | Cause | Recommendation |
|---|---|---|
| `test_no_horizontal_scrollbars_at_minimum_widths` | A 216 px wide row overflows the 240 px scripture container page. Likely a real layout overflow. | Repair the row's minimum width, then keep the test. |

## test_theme_designer_content_types.py (13)

| Test | Cause | Recommendation |
|---|---|---|
| `test_none_counts_in_the_group_box_while_empty_content_does_not[both]` | Stale group-box expectation after the content type rework. | Rewrite against the current group scene. |
| `test_group_padding_expands_the_aligned_box[both]` | Same area. | Rewrite. |
| `test_a_stale_mat_never_survives_a_render[both]` | Same area. | Rewrite. |
| `test_every_starter_theme_resolves_cleanly[4 themes]` | The shipped starter themes no longer resolve without warnings. | Investigate: a theme data bug or a stale expected warning list. |
| `test_the_lower_third_and_grouped_freeform_share_a_background` | Stale starter theme data. | Rewrite. |
| `test_every_starter_theme_renders_in_a_real_browser[both]` | Follows the resolution failures. | Rewrite after the theme data is fixed. |

## test_theme_designer_m1_batch1.py (4)

| Test | Cause | Recommendation |
|---|---|---|
| `test_container_selection_drives_animation_panel` | Full-tab tests that drive WebEngine and many panels; probably stale panel APIs and timing. | Rewrite as narrow panel tests, or quarantine. |
| `test_designer_opens_every_pane_and_saves` | Same. | Rewrite. |
| `test_selection_rebinds_values_without_an_extra_undo_step` | Same. | Rewrite. |
| `test_expand_state_survives_a_container_switch` | Same. | Rewrite. |

## test_theme_designer_panel_layout.py (5)

| Test | Cause | Recommendation |
|---|---|---|
| `test_a_tier_three_row_reserves_the_gutter_without_an_arrow` | Pixel metrics drifted with kit changes. | Rewrite with the current tokens. |
| `test_switch_rows_keep_the_label_and_switch_on_one_row` | Same. | Rewrite. |
| `test_the_marker_clears_when_the_value_already_fits` | Same. | Rewrite. |
| `test_only_same_unit_values_are_compared` | Same. | Rewrite. |
| `test_an_unset_max_does_not_bound_the_preferred_size` | Same. | Rewrite. |

## test_theme_designer_preview_renderer.py (4)

| Test | Cause | Recommendation |
|---|---|---|
| `test_preview_transition_replay_uses_overlap_pair[both]` | The preview replay API changed several times (element, then container); the test still speaks an older shape. | Rewrite against `previewReplay(phase, current, alternate, element, container)`. |
| `test_preview_replay_hook_reports_each_phase[both]` | Same. | Rewrite. |

## test_theme_v2_designer_roundtrip.py (2)

| Test | Cause | Recommendation |
|---|---|---|
| `test_a_collected_v2_theme_resolves_without_warnings` | The text block resolves to size 80 instead of the authored 48, so a default overwrites a stored value somewhere in the property panel. | Investigate: this looks like a real adapter bug, not a stale test. |
| `test_a_disabled_block_still_resolves_without_warnings` | Same family. | Investigate. |

## test_theme_v2_migration.py (6)

| Table | Cause | Recommendation |
|---|---|---|
| `test_flat_themes_get_one_container_and_a_40px_content_padding` | Expected values from the old migration output. | Rewrite to the current migration. |
| `test_oldest_absolute_boxes_use_center_coordinates` | Same. | Rewrite. |
| `test_shipped_scripture_themes_migrate_without_warnings[default, lower_third]` | The shipped themes warn during migration. | Investigate the warnings, then update. |
| `test_shipped_freeform_theme_migrates_without_warnings[slides, slides_grouped]` | Same. | Investigate. |

## test_theme_v2_shared.py (1)

| Test | Cause | Recommendation |
|---|---|---|
| `test_shared_is_not_a_theme_kind` | A `_shared` directory still appears in a theme kind listing. | Repair: this looks like a real catalog filtering bug. |

## test_a0_no_motion_dom.py (6, resolved in AN8)

Repaired in AN8: the drivers now attach the content_types registry the
real tabs send and poll for the painted slide instead of sampling
synchronously against the rAF-coalesced render. All 6 pass. The pixel
guard (`test_a0_no_motion_pixels.py`, 3 failures with the same cause)
was repaired the same way in AN8 and passes.

## test_an2_tooltip.py (9, found in AN12)

Verified pre-existing in AN12 by running the file on the untouched
base (`git stash` of the AN12 changes): same 9 failures, tooltip popup
never becomes visible in the offscreen harness (`_popup.isVisible()`
and the follow-the-row geometry assertions). Unrelated to the AN12
help catalog change; `test_an2_parameter_help.py` passes (10).

| Test | Cause | Recommendation |
|---|---|---|
| `test_tip_does_not_cover_the_rows_own_control` and 8 siblings | Unknown; popup visibility/timing in the offscreen harness. Passed in the AN9 session, so something in the environment or shared widgets drifted since. | Investigate the tooltip popup show path offscreen; may be a real bug hiding behind a red file. |

## test_an9_border_unify.py converted-template case (2, found in AN12)

`test_the_converted_working_theme_is_still_with_every_phase_none` in
both renderers. Verified pre-existing in AN12 on the untouched base:
the test reads the working-tree `themes/template.json` (operator
owned, modified outside these tasks), whose first container no longer
carries the track shape the test converts from, so the converted entry
is empty and the `border_draw_in` assertion fails before any renderer
code runs. The other 12 tests in the file pass.

| Test | Cause | Recommendation |
|---|---|---|
| `test_the_converted_working_theme_is_still_with_every_phase_none[both]` | Working-tree template drift (operator file), not committed code. | Rewrite to inject the reported track unconditionally into the in-memory copy, or pin the fixture; do not edit the operator template. |

## test_slides_theme.py (7) and test_a7_deck_lazy.py (1), found in SYNTAX16

Verified pre-existing in SYNTAX16: identical failures on the
pre-change tree (8f45675 worktree). Slides theme lookup assertions
(themes on disk no longer match the pinned shapes) and one frame
stall timing case.

| Test | Cause | Recommendation |
|---|---|---|
| `test_theme_kinds_split`, `test_slides_theme_lookup`, `test_one_text_block_per_container`, `test_slides_lyric_params`, `test_slides_has_no_translation_or_verse_num`, `test_slides_hides_title`, `test_scripture_themes_declare_new_keys_neutral` | Shipped/operator theme shapes drifted from the pins. | Rewrite against the current theme set or quarantine. |
| `test_no_stall_above_a_frame_while_loading` | Timing-sensitive stall bound fails on this machine, base included. | Re-measure with a wider budget or drop the bound. |

## test_group_ties.py dropdown cases (found in canvas-restore)

Tie-creation tests drive a CompactDropdown and assert its popup
becomes visible offscreen; the popup never shows (`_popup.isVisible()`
false, "Failed to create grabbing popup" Qt warning), the same family
as test_an2_tooltip above. Count varies run to run (1 to 6).
Verified pre-existing during canvas-restore: the same tests fail
identically on the pre-restore tree (82f6d17 worktree) and on the
restored tree; geometry values under test are unaffected.

| Test | Cause | Recommendation |
|---|---|---|
| `test_group_to_group_creates_the_group`, `test_container_to_container_creates_the_group` and siblings | Offscreen popup grab failure, timing-variable. | Fix the offscreen popup path once (shared with the tooltip entry above), then these should pass as they did in earlier sessions. |

## test_a0_motion_guard.py (4, found in typewriter-fade)

Verified pre-existing in typewriter-fade: the same 4 failures occur
identically on the pre-change tree (f38f49b worktree). The allowlist
no longer covers sequencer mechanisms (`_makeSequencer` timers,
`_displayHideAll` inline animation clear), so both guard tests fail
on both renderer copies. Not caused by the typewriter fade change
(line numbers shift; the hits are all sequencer code).

| Test | Cause | Recommendation |
|---|---|---|
| `test_only_allowlisted_entry_points_can_move_the_display[both]`, `test_the_allowlist_has_no_stale_entries[both]` | Stale ALLOWED list against AN14 sequencer mechanisms. | Re-audit the sequencer hits and refresh the allowlist with reasons. |

## test_canvas_restore_geometry.py painted boxes (1 intermittent, found in typewriter-fade)

`test_painted_boxes_at_longest_match_item5` reads stale initial
painted rects (reference 83.84 wide instead of the longest-sample
542): the wait loop accepts the first non-empty painted rects, which
can be the pre-sample-change render. Fails identically on the
pre-change tree (f38f49b worktree) and passed in the ties-and-samples
session, so it is a settle-timing race, not a geometry change.

| Test | Cause | Recommendation |
|---|---|---|
| `test_painted_boxes_at_longest_match_item5` | Painted-rects arrival race in the test's wait loop. | Wait for the longest-sample rects specifically (value-based settle), or lengthen the settle. |

## test_theme_designer_stage4.py + test_theme_designer_stage.py (8, found in typewriter-fade)

Verified pre-existing in typewriter-fade: the identical 8 failures
occur on the pre-change tree (f38f49b worktree, same test names).
Save/reload unknown-key and sidebar/drag cases; unrelated to the
typewriter fade change. Extra drag failures seen once under load
did not reproduce in either tree on re-run.

| Test | Cause | Recommendation |
|---|---|---|
| `test_save_and_reload_keeps_unknown_keys`, `test_duplicate_and_delete_round_trip_unknowns`, `test_absent_float_rows_show_schema_defaults`, `test_split_editor_only_mounts_for_the_text_style` (stage4) | Unknown-key round-trip and split mounting broken on base. | Investigate as one unknown-key preservation bug. |
| `test_resize_respects_min_and_max`, `test_hovering_a_rope_shows_its_stored_distance`, `test_body_fields_are_under_the_text_panel`, `test_the_sidebar_offers_canvas_container_and_group` (stage) | Stale panel/drag expectations on base. | Rewrite against current panel APIs. |

## Canvas-edit adjacent suites (s6b 3, drag popups 1, group align 1, highlight 1), found in canvas fix

Verified pre-existing in the canvas-edit fix: identical failures on
the parent tree (d2db3cc worktree, run before the fix was applied).
Nominal-cap font expectations, offscreen tooltip popup visibility
(one further popup case is timing-variable), one group-style float
compare, and the min/max resize case (fails earlier on the parent,
at box lookup).

| Test | Cause | Recommendation |
|---|---|---|
| `test_s6b_nominal_cap.py` (3 of 4) | Nominal-cap expectations drifted from current fit behaviour. | Rewrite against current autosize. |
| `test_theme_designer_drag_popups.py::test_a_tooltip_event_during_a_drag_is_ignored_but_hover_still_works` (+1 timing-variable sibling observed on parent) | Offscreen tooltip popup never visible. | Fix offscreen popup path once. |
| `test_theme_designer_group_align.py::test_editing_one_group_style_field_is_one_revision` | Float compare 0.0 vs 0.25 on base. | Investigate the style-field write. |
| `test_highlight_alignment.py::test_min_max_and_no_flip` | Red on parent at box lookup; on the fix branch it reaches the stored-width assert (width 1 after extreme shrink). | Re-pin min-size clamp semantics for extreme handle drags. |

## Slides-clear and prev/next semantics (2 + crash flake, 1), found in animation-triggers

Verified pre-existing in animation-triggers: identical results on
the parent tree (edf4b2d worktree). `test_slides_clear.py` shows
the same 2 failures at the same positions on both trees and
segfaults intermittently in WebEngine teardown on both.
`test_prev_next_semantics.py::test_slides_tab_deck_boundary_does_not_step_schedule`
fails on both trees: its `_FakeDisplay` double lacks the
`live_snapshot` attribute the tab now reads.

| Test | Cause | Recommendation |
|---|---|---|
| `test_slides_clear.py` (2 failures + intermittent segfault) | Stale expectations plus offscreen WebEngine teardown crash. | Separate the 2 real failures from the crash; fix the fake/teardown path. |
| `test_slides_tab_deck_boundary_does_not_step_schedule` | Test double missing `live_snapshot`. | Add the attribute to the fake. |

## Totals

| File | Pre-existing failures |
|---|---|
| test_display_js.py | 2 |
| test_theme_designer_columns.py | 1 |
| test_theme_designer_content_types.py | 13 |
| test_theme_designer_m1_batch1.py | 4 |
| test_theme_designer_panel_layout.py | 5 |
| test_theme_designer_preview_renderer.py | 4 |
| test_theme_v2_designer_roundtrip.py | 2 |
| test_theme_v2_migration.py | 6 |
| test_theme_v2_shared.py | 1 |
| test_a0_no_motion_dom.py | 0 (resolved in AN8) |
| test_an2_tooltip.py | 9 (found in AN12, verified pre-existing) |
| test_an9_border_unify.py | 2 (found in AN12, verified pre-existing) |
| test_group_ties.py | 6 max observed, variable (found in canvas-restore, verified pre-existing) |
| test_a0_motion_guard.py | 4 (found in typewriter-fade, verified pre-existing) |
| test_canvas_restore_geometry.py | 1 intermittent (found in typewriter-fade, verified pre-existing) |
| test_theme_designer_stage4.py + test_theme_designer_stage.py | 8 (found in typewriter-fade, verified pre-existing) |
| test_slides_theme.py + test_a7_deck_lazy.py | 8 (found in SYNTAX16, verified pre-existing) |
| Canvas-edit adjacent (s6b 3, drag popups 1, group align 1, highlight 1) | 6 (found in canvas fix, verified pre-existing) |
| Slides-clear (2) + prev/next boundary (1) | 3 (found in animation-triggers, verified pre-existing) |
| **Total** | **74** (73 deterministic + 1 intermittent) |

## Recommendation

Repair first the ones that look like real bugs, because they hide behind a
red file: `test_shared_is_not_a_theme_kind`, the roundtrip text size, the
columns overflow and `test_v2_block_visibility_toggles`. Then rewrite the
stale-layout and stale-API files. Nothing was deleted: that is Kosher's call.
