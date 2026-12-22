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

## test_a0_no_motion_dom.py (6)

| Test | Cause | Recommendation |
|---|---|---|
| `test_a_slide_change_is_still_without_theme_animations[2 themes x both renderers]` | The sample payload's container has no content type, so the initial static page content stays and the test's first sample is the wrong text. Stale fixture after the content type rework. | Rewrite the fixture container with a real `type`. |
| `test_the_same_checks_detect_one_real_entry_fade[both]` | Follows the same fixture. | Rewrite. |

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
| test_a0_no_motion_dom.py | 6 |
| **Total** | **44** |

## Recommendation

Repair first the ones that look like real bugs, because they hide behind a
red file: `test_shared_is_not_a_theme_kind`, the roundtrip text size, the
columns overflow and `test_v2_block_visibility_toggles`. Then rewrite the
stale-layout and stale-API files. Nothing was deleted: that is Kosher's call.
