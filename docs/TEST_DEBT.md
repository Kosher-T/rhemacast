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
| test_slides_theme.py + test_a7_deck_lazy.py | 8 (found in SYNTAX16, verified pre-existing) |
| **Total** | **57** |

## Recommendation

Repair first the ones that look like real bugs, because they hide behind a
red file: `test_shared_is_not_a_theme_kind`, the roundtrip text size, the
columns overflow and `test_v2_block_visibility_toggles`. Then rewrite the
stale-layout and stale-API files. Nothing was deleted: that is Kosher's call.
