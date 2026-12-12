# Polish: justify alignment

Branch `polish/justify-alignment`. Target only `blocks.text.text_align: justify`.
No em dash. No push. No stash. No backward compatibility. SCHEMA_VERSION stays 2.
Other alignment values and Effects are out of scope.

## Checklist

- [x] Phase 0 branch + progress.
- [x] Phase 1 inventory + comments.
- [x] Phase 2 failing characterization test first; reproduced 3 of 3. Existing characterization tests green; new regression test committed alone.
- [x] Phase 3 baseline measurements; see results and honest gaps.
- [x] Phase 4 root cause.
- [x] Phase 5 one-change renderer fix; no separate performance optimization.
- [x] Phase 6 stress; one measured speed miss remains, no memory regression confirmed.
- [ ] Phase 7 verification + report.

## KOSHER DECIDES

None yet.

## Feature map

To fill.

## Baseline numbers

To fill.

## Decisions

Default PRESERVE. Bug proof required. No behavior change unless it makes an
already documented `justify` value render as justification.

## Phase 1 behavior inventory

Line numbers on `polish/justify-alignment` before any justify renderer change.

### FEATURE entries

1. **Stored key + value.** `blocks.text.text_align`; allowed `left`, `center`,
   `right`, `justify`; `justify` stored verbatim. `TEXT_ALIGNS` includes it at
   `core/theme_schema.py:50`. `_validate_block`, `core/theme_schema.py:1915`,
   accepts `justify`; unknown values fall back to current `left`/`center`;
   absent key preserves current value; schema-normalized absent value uses
   `center` (`core/theme_schema.py:877`); schema default policy itself is
   unchanged. No key rename. Evidence: `docs/theme_file_reference.md` Align;
   `tests/test_refine_align_direction.py::test_align_chip_computed_style`.
2. **Panel.** `_COMMON_BLOCK`, `ui/widgets/theme_designer/property_editor.py:581`.
   Single-select `ChipSelect`, `kind=enum`, `force_chips`, icons-only, four
   options; values/order unchanged; Justify icon SVG; `LTR/RTL` not relevant.
   **Justify** displayed label, tooltip and accessible name; exactly one chip
   active; absent shows current/first `left`, schema-normalized absent `center`.
   No shortcut, step size, hidden quirk. `_make`, `property_editor.py:3701`;
   `_set_widget_value`, `property_editor.py:1552`. Edit is one keyed document
   `set`; one revision; no rebuild on `text_align`; keyed rebind after external
   edit. `_render_autosize` not triggered. Evidence:
   `tests/test_refine_align_direction.py`, `tests/test_polish_justify_alignment.py`.
3. **Renderer + scene + type**. `_makeContentEl`, `display/display.js:1457`.
   `el` is rendered `.verse-text`, verse `h1` / other `p`; `_renderMultiContainers`
   creates it. `el.style.textAlign = t.text_align`, including `justify`;
   `_renderMultiContainers`, `display/display.js:2551`, appends it. `_renderDisplay`,
   `display/display.js:4991`, calls it for every container count. Text case,
   inline colors, verse numbers and clamps happen separately; no content model
   key is added. `_applyMultiBlockOutlines`, `display/display.js:2752`, paints
   outline only; `_applyMultiBlockOutlines` + `_renderMultiContainers` keep DOM
   styles; `renderInlineColors`, `display/display.js:4893`, inserts only known
   inline runs and does not rewrite alignment. CSS `.verse-text` does not set
   `text-align` except hidden `#verse-text`, so inline container value wins.
4. **Wrapped output.** Real Chrome + QtWebEngine probe, long multi-word text,
   `autosize=false`, margins/padding=0, width=400, size=20. `left` leaves space
   at right on non-final lines; `center` splits it; `right` puts space left;
   `justify` makes every non-final wrapped line reach both line edges.
   **Final line remains `text-align-last:auto`, normally left; short/single
   line is not stretched.** Computed `text-align=justify`, `text-align-last=auto`.
   No renderer bug on ordinary wrapped non-final lines. **BUG PROOF** reproduced
   3 of 3 runs on unmodified code: final-line checks fail on one + multiple,
   reload + raw; short single-line check fails; renderer + panel + schema checks
   pass. We implement only full justify, not other alignments.
5. **Formatting interactions**. `renderInlineColors`, `_applyTextCase`,
   `_applyMultiBlockOutlines`, `_fitPanelText`, autosize, `max_lines`,
   margins/padding and container width influence which lines exist / line
   breaks; they do not replace `text-align`. With `max_lines`, clamped content
   may have no wrapped lines; shorter final lines still need `text-align-last`.
   `text-transform` affects line breaks. `direction=rtl` changes start/end but
   not justify. Letter/word spacing, font, size, weight affect breaks. Container
   `justifyContent`, `valign`, `gap` affect vertical placement, not horizontal
   justification. `_renderMultiContainers` `_applyContainerPaint` border /
   outline separate. No Effects change.
6. **Conflict.** `_currentSlideFormat.align`, `_makeContentEl`, wins over
   `t.text_align` when truthy. `_renderDisplay` receives `slide_format`;
   `applyTheme` sets `_currentSlideFormat` only when argument is not undefined.
   Scope says only Justify; any `slide_format.align` other than `justify`
   means theme Justify is not rendered. Not changed. `_renderMultiContainers`
   `deckDecorations` not relevant. `_currentSlideFormat` absent slide format
   leaves theme align; explicit `slide_format=null` clears it. **KOSHER-DECIDES**
   slide-format precedence listed below, untouched.
7. **Defaults + limits.** No value range besides enum; no step size; no new
   shortcut; no row reorder; no conditional hiding. Justify adds no model key.
   Order within Text style unchanged. Lazy section construction unchanged.
   Other `left`, `center`, `right` rendering untouched. `SCHEMA_VERSION=2`.
8. **Persistence.** `_document.set(...,"text_align","justify",source=self)`;
   `_renderMultiContainers`, `_render`, `_document.snapshot`, schema normalize;
   reload `_on_document_replaced`; keyed rebind; output same. No cache in
   `_makeContentEl`; `_fitCache` key includes text, geometry, font, autosize
   and not `text_align`. But `_renderMultiContainers` rebuilds content on
   render, and new `text-align-last` would not need cache invalidation. Any
   line-break change caused by alignment is not cached across calls; currently
   renderer re-fits on each render. No renderer idle work added.
9. **Docs.** `docs/PANEL_ORGANIZATION.md` lists Justify under Text style;
   `docs/theme_file_reference.md` lists `text_align=justify`. No statement that
   only non-final lines justify, and no statement `text-align-last`. Update if
   implemented.

### KOSHER DECIDES

1. `slide_format.align`, `_makeContentEl`, overrides `blocks.text.text_align`
   when truthy; a truthy value other than `justify` prevents Justify rendering.
   Reason intended: deck formatting cascades over theme in existing renderer;
   bug possibility: operator selects Justify in theme while slide has left.
   One-line change would remove `if (deck.align) el.style.textAlign=deck.align`.
   Left untouched; current scope cannot distinguish which setting should win.
2. Ordinary CSS `text-align:justify` vs `text-align-last:justify`. We have
   reproduced only final-line + short-line output remaining left; wrapped
   non-final lines are justified. We are testing `text-align-last`. If accepted,
   output changes only `justify`, not other alignments. Until test passes no
   renderer change is shipped.
3. Plain `applyTheme` without `slide_format` does not clear `_currentSlideFormat`
   because `applyTheme` checks `undefined`; currently documented test says
   plain reapply preserves deck; `slide_format=null` clears. We preserve it.
   One-line change would make undefined clear; would break existing documented
   test `test_deck_size_survives_a_plain_theme_reapply`. Left untouched.
4. Absent `text_align` raw renders inherited/left; schema-normalized absent
   value is `center`, existing default. Only explicit `justify` is in scope.

### Intent comments

See renderer comments on `_makeContentEl`, `_renderMultiContainers`,
`_applyMultiBlockOutlines`, `renderInlineColors`, `_applyTextCase`; panel
`_make`, `_set_widget_value`, `_render`, `_renderMultiContainers` where present.
No `INTENT NOT CONFIRMED:` tags added; uncertainties are in KOSHER DECIDES.

### Feature map

| Function | File and line | WHAT |
|---|---|---|
| `_makeContentEl` | `display/display.js:1457` + `ui/widgets/display_view.py` | Build rendered `.verse-text`; apply type/style/alignment/decoration, then slide overrides. |
| `_renderMultiContainers` | `display/display.js:2551` + `ui/widgets/display_view.py` | Render every container into painted rects; append rendered text; fit + report rects. |
| `_applyMultiBlockOutlines` | `display/display.js:2752` + `ui/widgets/display_view.py` | Add paint-only outline copies without changing horizontal alignment. |
| `renderInlineColors` | `display/display.js:4893` + `ui/widgets/display_view.py` | Convert supported inline runs to spans without touching `text-align`. |
| `_renderDisplay` | `display/display.js:4991` + `ui/widgets/display_view.py` | Dispatch payload through `_renderMultiContainers`. |
| `_applyTextCase` | `display/display.js` + `ui/widgets/display_view.py` | Apply original/upper/lower/title/sentence case before rendering + fitting. |
| `_make` | `ui/widgets/theme_designer/property_editor.py:3701` | Build `ChipSelect` with Justify + other Align values. |
| `_set_widget_value` | `ui/widgets/theme_designer/property_editor.py:1552` | Rebind `text_align=justify`, emit no write during reload. |
| `_render` (test helper) | `tests/test_polish_justify_alignment.py` | Render one + multiple containers through real Chrome. |
