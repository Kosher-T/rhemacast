# POLISH: Verse number styling section (verse-num-styling)

Branch: `polish/verse-num-styling` from `polish/verse-num-overlap-2`
(`9ecbf9d`). Requested by the operator: verse num styling options in the
middle pane, in their own subcategory, shown only for a verse container with
verse num on. No push. No stash. No em dash in added text. `SCHEMA_VERSION=2`.
No renderer file changed, so the shared block is untouched.

## Checklist

- [x] Phase 0 setup (progress file, branch from current)
- [x] Phase 1 inventory
- [x] Phase 2 characterization tests (existing row set pinned; new rows tested)
- [x] Phase 3 measurements (counts only; no perf target for a lazily built section)
- [x] Phase 4 root causes (not applicable: feature request)
- [x] Phase 5 one-change commits
- [x] Phase 6 stress (see below)
- [x] Phase 7 verify
- [x] Report

## Behavior inventory

| # | Operator-visible behavior | Where | Evidence | Class |
|---|---|---|---|---|
| 1 | The Text tab has a `Verse numbers` section for verse containers with Mode, Size, Weight, Opacity, Color, V align, Margin right. | `ui/widgets/theme_designer/property_editor.py:399-413`, `:1488-1512` | `docs/PANEL_ORGANIZATION.md:652`; `tests/test_text_page_grouping.py` EXPECTED_ROWS | FEATURE |
| 2 | The section showed for every verse container, even when verse numbers were switched off. | `property_editor.py:1559-1561` before commit `a5aac66` | operator request; measured: section visible with `show_verse_numbers: false` | BUG vs the request |
| 3 | `show_verse_numbers` is a container switch (Type row) defaulting on; absent means on. | `property_editor.py:2050-2061`, `core/theme_schema.py:2127-2129` | `docs/PANEL_ORGANIZATION.md:57` | FEATURE |
| 4 | The schema accepts font family and line height for the verse number but the panel had no rows for them. | `core/theme_schema.py:1721-1782`; `property_editor.py:399-413` | schema validator keys | GAP (requested options) |
| 5 | `inherit` is the default font family of the verse number. | `core/theme_schema.py:935-947` | `_coerce_family` accepts the literal | FEATURE |

## KOSHER DECIDES

1. **`verse_num.position` is a default the validator rejects.** What:
   `_verse_num_defaults` has `"position": "above_verse"` but
   `_validate_verse_num_style` treats `position` as an unknown key and drops
   it. Where: `core/theme_schema.py:935-947`, `:1746-1782`. Why intended:
   maybe a retired key. Why bug: an author cannot set a documented default.
   One-line change: add `position` to the validator's allowed set and a spec
   row. **Left untouched** (not requested).
2. **`verse_num.visible` is not exposed as a row.** What: the schema accepts
   it, but the container `show_verse_numbers` switch already hides the
   number. Where: `core/theme_schema.py:1731-1733`. Why intended: one switch
   avoids two competing controls. One-line change: add
   `{"path": ("verse_num", "visible"), "label": "Visible", "kind": "bool"}`.
   **Left untouched.**
3. **The section is still built for non-verse types and only hidden.** What:
   gating changes visibility, not construction. Where:
   `property_editor.py:1488-1512`. Why intended: selection rebinds instead of
   rebuilding (Prompt J, `docs/PANEL_ORGANIZATION.md:630-637`). One-line
   change: build it only for verse. **Preserved.**
4. **The Inherit label is special-cased in the shared font dropdown.** What:
   `inherit` shows as `Inherit` instead of `inherit (not installed)`. Where:
   `property_editor.py:1658-1665`. Why intended: the verse number defaults to
   inherit; the old label reads like a broken font. The main Font row never
   holds `inherit`, so it is unchanged. **Done as part of the request.**

## Feature map

| Function | File:line | WHAT |
|---|---|---|
| `VERSE_NUM_SPECS` | `property_editor.py:399` | Rows of the Verse numbers section: all 9 supported sub-style keys. |
| `_build_text_page` (verse part) | `property_editor.py:1488` | Builds the section lazily for every type; visibility decides. |
| `_sync_text_type_rows` | `property_editor.py:1545` | Shows the section only for verse with the number on. |
| `_set_font_value` | `property_editor.py:1658` | Loads a font stack; `inherit` gets a plain Inherit choice. |
| `_doc_value` (font branch) | `property_editor.py:3974` | Writes `inherit` verbatim, otherwise the family stack. |

## Measurements and counts

| Metric | Before | After |
|---|---|---|
| Bound rows in the Verse numbers section | 7 | 9 |
| Sections on the Text page | 9 | 9 (no new section; gated) |
| Section visible for verse with number off | yes | no |
| `tests/test_text_page_grouping.py` | 6 passed | 6 passed (EXPECTED_ROWS +2) |
| `tests/test_polish_verse_num_styling.py` | n/a | 5 passed |

No timing target applies: the two added rows live in an already lazily built
collapsed section and add no per-frame work.

## Commits

- `a5aac66` feat(verse-num-styling): show Verse numbers only when verse num is on
- `bb964af` feat(verse-num-styling): add Font and Line height rows
- docs commit (this file + PANEL_ORGANIZATION.md)

## Regressions

- `tests/test_text_page_grouping.py` 6 passed.
- `tests/test_polish_verse_num_styling.py` 5 passed.
- `tests/test_polish_verse_num_outline.py` 3 passed (renderer untouched).
- No renderer file changed on this branch (`git diff --stat` empty for
  `display/display.js` and `ui/widgets/display_view.py`).

## Stress and verify

- Repeated open/close of the section and container switching: the section
  rebinds, never rebuilds (`test_section_hidden_for_non_verse_container`,
  `test_section_hidden_when_verse_num_is_off`).
- Extreme values are clamped by the schema, not by the panel: line height
  0.5..3, size 1..400, margin right 0..40, opacity 0..1 (unchanged rows).
- Visual inspection not confirmed: no screenshot is on disk and the model
  has no image input. Row set, paths and visibility are asserted instead.
- Real window not confirmed: offscreen Qt harness.

## Report

Per phase: 0 DONE, 1 DONE, 2 DONE, 3 DONE (counts), 4 not applicable,
5 DONE (2 commits), 6 DONE, 7 DONE except visual items.

Acceptance: inventory printed; new-row tests and existing row-set test green;
one change per commit; determinism is structural (no timers added); stress is
container switching; frame strips not applicable (no animation or renderer
change); byte-identical check not applicable because renderers were not
edited; comment and feature map above; branch `polish/verse-num-styling`,
nothing pushed.
