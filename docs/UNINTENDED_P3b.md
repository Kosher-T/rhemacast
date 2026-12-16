# Unintended P3b changes, marked not reverted

Kosher sees no harm yet. These blocks are kept and tagged
`UNINTENDED-BEHAVIOR:`; a future agent may change or remove them with test
evidence and does not need to preserve them.

| File | Function | One line |
|---|---|---|
| `ui/widgets/theme_designer/property_editor.py` | `_on_position_align` | The placement grid preserves the box instead of putting its point on the clicked cell. |
| `ui/widgets/theme_designer/property_editor.py` | `_sync_position` | A free pin highlights its box point even though no aligned point is stored. |
| `tests/test_theme_designer_position.py` | `test_editing_x_keeps_the_anchor_and_a_grid_click_keeps_the_rect` | Pins the P3b premise that a grid click must not move the box. |
| `tests/test_theme_designer_position.py` | `test_the_grid_names_both_points_and_keeps_the_rect` | Same premise, on the anchor write. |

The audit and the oracle comparison are in
`docs/POLISH_group_grid_referent.md`.

No behavior changed by this marking: the diff against the P3b tip, with comment
lines removed, is empty.
