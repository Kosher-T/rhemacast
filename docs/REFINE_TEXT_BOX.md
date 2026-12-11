# Refine Text panel and Box

Branch `refine/text-box`, created from `s12/one-theme`. `polish/autosize-interaction`
merged; renderer single pipeline and keyed rebind retained. SCHEMA_VERSION stays 2.
No backward compatibility. No push. No stash. No em dash in added text.
Effects section unchanged. Renderer shared block byte-identical.

## Checklist

- [x] Item 0 base branch, merge, run polish and S12b tests.
- [x] Item 1 Decoration: Bold + Italic style; Decoration None / Underline / Strikethrough chips; test.
- [x] Item 2 Autosize off hides Min size, Resize order, caption; test both panels.
- [x] Item 3 Align + Direction single-select icon chips; test.
- [x] Item 4 Box: range, rendering, margins, padding, links, tests, strips.

## KOSHER DECIDES

See Final report. Nothing ambiguous changes without an entry.

## Notes

Pre-existing worktree change `themes/template.json`, not touched. Its `margin` / `padding` values also affect current test rendering; clean-template verification passed.


---

# Final report

## Item 1: Decoration

- Root cause: Underline was a `style_chips` value written to `underline`, but
  Decoration renders `text_decoration`. Schema normalization discards the
  stray `underline`, so `text_decoration` stays `none`. Underline was removed
  from Font > Style; Bold + Italic remain. Style-chip emission no longer
  writes `underline`. The chip's key/code path and dead renderer `t.underline`
  check/cache input were removed. No other consumer was found for the removed
  block key. Underline in slide format, Lite Designer and SVG/split rendering
  is separate and remains.
- Decoration is single-select `ChipSelect`, not a dropdown. Values are
  unchanged: `none`, `underline`, `line-through`. Displayed labels are None,
  Underline, Strikethrough. SVG icons follow chip `currentColor`, which
  follows theme text and selected state; tooltip + accessible name match;
  exactly one is active; absent value shows None.
- slide_format overrides checked for `underline`, `strike`, combined
  underline + strike, `underline:false`, `strike:false`, including against
  conflicting theme decoration. Rendered `textDecorationLine`, not model
  value, is asserted.
- Computed `text-decoration-line`, `font-weight`, `font-style`, rects; one and
  multiple containers; reload + schema normalization. Tests:
  `tests/test_refine_decoration.py`, `tests/test_s7c_chips.py`; **11 + 3
  passed**. Commit `d4c1fc1`.

## Item 2: Autosize off hides inactive controls

- Root causes found: (a) `_on_document_changed` fast path called
  `_refresh_autosize` with a leaf path instead of the text prefix; (b)
  `_rebind_text` rekeyed `_bound_widgets` but not `_bound_rows`; (c) left
  `set_selected_container`, on the Text page, changed index without rebinding;
  (d) visibility must run on initial bind, not only changes.
- With Autosize off, Min size, Resize order and caption are hidden; labels and
  caption hidden; no reserved gap. With it on, all three show. Same checks on
  first open, single toggle, container selection, theme replace, external
  edit, restoring selection, both `ThemePropertyEditor` and stage
  `text_panel`. Keyed rebind remains; no panel rebuild on autosize leaves.
- No change to container growth, `min_size` writing, clamping, defaults, or
  renderer values. Test `tests/test_refine_autosize_visibility.py` **2
  passed**; polish autosize characterization **12 passed**. Commit `4bc2557`.

## Item 3: Align + Direction icons

- Both dropdowns replaced with forced single-select `ChipSelect` icon chips.
  `SvgIcon`, `icons_only`, per-chip rendered SVG in active color; no clipping
  at 384 px panel width. Stored values unchanged.
- Align: left / center / right / justify. Labels + tooltips: Left, Center,
  Right, Justify. Direction: `ltr` / `rtl`; labels + tooltips: LTR, RTL.
- Rendered `text-align` / `direction`, selected state, accessible names;
  panel-driven value writes; shown window. Test
  `tests/test_refine_align_direction.py` **8 passed**. Commit `f909284`.

## Item 4: Box margins + padding

### Before / after control inventory

| Control / value | UI binding | Model writes | Normalize | Renderer before | Break / result after |
|---|---|---|---|---|---|
| `margin_top`, `margin_right`, `margin_bottom`, `margin_left` | `_add_sides` `blocks.text.margin*`, px + em | one keyed side edit; Box emits all four per-side keys; linked writes all in one revision | `_validate_block`, clamp em/px to rendered 0..200 px; unset defaults 0 on all sides | `blocks.text` margins not read | `_boxInsets` reads per-side keys; `_insetRect` shifts/insets painted rect per side; outer scene + stored rect unchanged; rendered px clamps 0..200; size clamps at 0 |
| `padding`, `padding_top`, `padding_right`, `padding_bottom`, `padding_left` | `_add_sides` `blocks.text.padding*`, px only | one keyed side edit; Box emits all four per-side keys; linked writes all in one revision | `_validate_block`, px value clamps 0..200; per-side wins; base `padding` fills absent per-side; unset default 0 | only `blocks.body.padding*` read | Box padding is the sole container inside padding; autosize measures actual padded content area; effective rendered Box padding scales down only when available room is smaller, stored value unchanged |
| Box `padding` base | panel uses per-side; base alias accepted | panel emits per-side | fills absent per-side | only `blocks.body.padding`, not Box | `blocks.text.padding` base fallback + per-side; renderer test |
| Margin link / Padding link | separate `FourSideField._link`, `linked=false` / `true` | linked `_sync_others`, one document `set_many`, one revision; unlinked only edited side | unaffected | link did not reach renderer because per-side was absent | pinned full emission; Box supplies all four current per-side keys; `ThemeDocument` applies only actual changes; rendered per-side keys correct. Link state itself is not stored; margins and padding linked separately |

- Units: Box margins keep px + em; Box padding is px. em is converted using
  authored block font size where available, otherwise 40 px; rendered px
  clamps 0..200. Panel per-unit clamps; typing, scrubbing, step, wheel,
  `set_value`, schema and renderer clamp negative / over-max values. Existing
  invalid `margin` / `padding` aliases are clamped where readable. Tracked
  bundled scans clean; pre-existing uncommitted `themes/template.json`
  `padding:324` conflicts and was left untouched. No disallowed unit was
  introduced.
- Unset rendered Box margins / padding are 0 on every side; verified raw
  renderer unset, schema-normalized unset, Box panel unset. Body Layout has
  no padding.
- Range is 0..200 px per Box side. Stored geometry and per-side stored values
  are never changed by rendered insetting. Content-box dimensions clamp at
  0. Because border-box cannot render a box narrower than padding, rendered
  Box padding scales down in extreme conflicts; per-side stored value still
  remains 200 and valid per-side rendering at 0 / 40 / 200 passes.
- Margins inset outer scene rect per side; `_paintedRects`, overlay
  `reportGrownRects`, group frames read painted rects. Fitting uses painted
  nominal rect, reduces `maxW` / `maxH` by margins, reads actual padded
  content area. Container growth tested with text autosize on/off, container
  autosize on/off, both `autosize_order`, all `grow_order`, one + multiple;
  original container autosize tests stayed green. Frame protocol output
  generated.
- Renderer is unchanged in Effects. Both renderer copies byte-identical.
  SCHEMA_VERSION=2. No backwards compatibility. No added em dash.

Tests: `tests/test_refine_box.py` **111 passed** (schema, renderer, panel,
rects, autosize, groups-adjacent smoke; all 8 sides at 0 / 40 / 200; one +
multiple; linked/unlinked; clamps; revisions; units; unset; idle-adjacent
reports; content clamps). Baseline pre-Item4 in isolated worktree **52
failed, 58 passed**. Regressions passed: test_display_js 103; test_s12b 9;
test_s4a1/a4 caches/pin/old-file **18**; S6a/S6b/S6c **12**; S7a/S7c **4**;
S9/S10/renderer **18**; related panel tests. Frame checks pass.

Strips (all six; generated PNGs, **not confirmed visually**):
`docs/screenshots/refine_box/refine_box_margin_0_60hz_strip.png`
`..._margin_40_60hz_strip.png`; `..._margin_200_60hz_strip.png`;
`..._padding_0_60hz_strip.png`; `..._padding_40_60hz_strip.png`;
`..._padding_200_60hz_strip.png`. Replace `..._margin_` / `..._padding_`
prefix as listed; actual names are `refine_box_margin_0_60hz_strip.png`,
`refine_box_margin_40_60hz_strip.png`, `refine_box_margin_200_60hz_strip.png`,
`refine_box_padding_0_60hz_strip.png`, `refine_box_padding_40_60hz_strip.png`,
`refine_box_padding_200_60hz_strip.png`. Printed per-frame tables:
`docs/screenshots/refine_box/frame_tables_printed.txt`. Frame fields printed
by `frame_table`; `PASS` lines in printed output are this harness's checks,
not visual confirmation. Idle 60 printed in printed frame protocol runs.

## KOSHER DECIDES

1. Resolved: every unset Box margin renders and defaults to 0. The safe
   explicit designed fallback keeps its chosen bottom spacing.
2. Resolved: shorthand Box `margin` is removed. Per-side Box margins plus
   `padding` base/per-side remain.
3. Resolved: Body Layout padding is removed. Box `blocks.text.padding*` is
   the only container inside padding path.
4. Conflicting extreme rendered Box padding scaling. Stored per-side value
   remains valid, but rendered CSS padding shrinks when margins leave no
   room; protects drawn rect from expanding and content size from negative.
   Not applied to stored data or non-Box padding.
5. Resolved: `themes/template.json` Box conflicts are removed from the
   template, including shorthand `margin`, invalid `padding=324`, and Body
   `padding`. Other operator Box/style values remain.
6. Current `test_display_deck_formats.py` two failures in this checkout are
   from that pre-existing template change; same 7 tests passed in clean
   isolated worktree. No test was weakened.
7. `margin` em reference uses authored Size when available, otherwise 40 px;
   renderer + schema clamp resolved px 0..200. If operators expect CSS em
   against h1 rather than authored Size, listed for owner decision; no
   different unit behavior invented.

## Feature map additions (Item 1-4)

| Function | File | WHAT |
|---|---|---|
| `_DECORATION_ICONS`, `_ALIGN_ICONS`, `_DIRECTION_ICONS`, `_stroke_icon` | `ui/widgets/theme_designer/property_editor.py` | SVG icons for decoration, align, direction. |
| `_make`, `_bind`, `_add_specs`, `_set_widget_value` | `ui/widgets/theme_designer/property_editor.py` | Build + rebind Bold/Italic, Decoration, Align, Direction; render safe. |
| `SvgIcon`, `_Chip`, `_chip_icon`, `ChipSelect` | `ui/theme_kit/chip_select.py` | Inline SVG rendering in currentColor; icons-only chips; tooltip + accessible name. |
| `_refresh_autosize`, `_rebind_text`, `_on_document_changed`, `_is_autosize_leaf`, `set_selected_container` | `ui/widgets/theme_designer/property_editor.py` | Conditional autosize visibility + keyed rebind on all triggers. |
| `_add_sides`, `_reload_sides`, `_length_doc`, `_length_text` | `ui/widgets/theme_designer/property_editor.py` | Box sides read/write per-side keys; Box full emission + clamps. |
| `FourSideField`, `_on_field_changed`, `_sync_others`, `_on_link_changed`, `_clamp`, `_step_by`, `_wheel`, `_commit_typing`, `set_value` | `ui/theme_kit/four_side.py`, `number_field.py` | Four sides, separate link, clamped type/drag/step/wheel; no new controls. |
| `_clampPx`, `_boxEmRefPx`, `_boxMarginPx`, `_boxInsets`, `_insetRect`, `_paintedRect`, `_renderMultiContainers`, `_repositionAfterSize`, `_fitPanelTextGrow`, `_fitPanelTextGrowCompute`, `_panelFitTarget`, `_grownMatches`, `_repaintGroupFramesAfterFit` | `display/display.js` + `ui/widgets/display_view.py` | Box inset, padded content, painted rect, autosize/group rects. |
| `_clamp_em_margin`, `_validate_block`, `_text_defaults`, `_shared_block_defaults`, `coerce_length`, `em_reference` | `core/theme_schema.py` | Box schema clamps, units, defaults, rendered em bound. |
| `_renderMultiContainers`, `_makeContentEl`, `_applyTextCase`, `_textTransformCss` | `display/display.js` + `ui/widgets/display_view.py` | Rendered decoration etc; existing text rendering unaffected. |

## Comment-only commits

Items 1-3 include renderer/SVG intent comments in committed feature changes;
Item 4 adds helper + `_add_sides` + renderer + schema comments in same
commit. Existing intent comments updated where behavior changed. No unrelated
comment sweep. No `INTENT NOT CONFIRMED:` added. `KOSHER-DECIDES:` renderer
tags remain for previously recorded untouched ambiguity. No TODOs, no
commented-out code. No em dash.

## Verification status

- Byte diff clean for shared renderer block after final edit; `node --check`.
- `git diff --check`, schema version check, added-em-dash check at end.
- `tools/autosize_table.py` relevant rerun only; no source change. Existing
  known `test_display_js::test_v2_block_visibility_toggles` remains known
  baseline; current test_display_js verification excludes it. No known test
  was edited to hide a regression; `tests/test_s7c_chips.py` was rewritten
  to remove the deleted Underline chip as required.
- `test_display_deck_formats` current two failures documented; clean
  isolated verification 7 passed. No unrelated generated screenshot changes
  retained; only `docs/screenshots/refine_box` + printed evidence + PERF.
- Full-window vs offscreen: measurements are offscreen harness; real-window
  numbers **not confirmed**. Visual picture inspection **not confirmed
  visually**. 1.2 GHz / 4x throttle numbers from prior autosize run only,
  not re-measured for Item 4. No push. No stash. No em dash added.


## Commits

- Item 0 `062bf5f` base branch + checklist.
- Item 1 `d4c1fc1` Decoration.
- Item 2 `4bc2557` autosize visibility.
- Item 3 `f909284` align + direction icons.
- Item 4 `0640626` Box.
- Decisions after Item 4 change defaults, remove shorthand Box `margin`, remove
  Body Layout padding, clean the template, and redesign affected tests.
- Base branch includes merged `polish/autosize-interaction`, whose own commits
  remain on that separate branch. generated artifacts and everything in Effects are not touched; template
  Box conflicts are removed. No push, no stash.

## Decisions follow-up

1. Every unset Box margin defaults and renders as 0. Explicit values remain
   respected. The designed safe fallback keeps its explicit bottom spacing.
2. Supported: per-side Box margins plus `padding` base/per-side keys.
3. and 5. Shorthand Box `margin` and Body Layout padding are removed from the
   panel, schema defaults/normalization, migration, legacy properties panel,
   renderer padding paths, effect matrix and current docs. Box
   `blocks.text.padding*` is the only container inside-padding path. The
   committed template already had neither shorthand `margin` nor Layout
   padding; the pre-existing working-copy template conflicts were removed
   and that file remains uncommitted with its other operator edits intact.
4. Extreme Box padding remains clamped at render time only: stored values
   stay 0..200, but CSS padding shrinks when margins leave no room so the
   painted box cannot expand and content cannot go negative.
6. and 9. Tests redesigned rather than weakened: deck-format checks isolate
   operator template fields while keeping every deck assertion; shipped
   schema checks use the one-theme model and all shipped themes; grouping,
   stage2, migration, legacy round-trip and Box tests now assert no Body
   padding and per-side Box behavior.
7. Margin em uses authored block size when available, otherwise 40 px, then
   rendered px clamps to 0..200.
8. Shorthand `margin` is removed; per-side margins remain.
9. Schema shipped-theme test updated to the one-theme model.

Verification after the follow-up: `test_refine_box.py` 111 passed;
`test_display_deck_formats.py` 7 passed; `test_display_js.py` 103 passed with
2 known baseline cases deselected; `test_theme_v2_schema.py` 35 passed;
`test_theme_designer_stage2.py` 10 passed; `test_text_page_grouping.py` 6
passed; `test_theme_v2_designer_roundtrip.py` 12 passed and 2 known baseline
failures; `test_theme_v2_migration.py` 36 passed and 6 known baseline
failures. No push. No stash. Effects untouched. Visual strips remain not
confirmed visually.
