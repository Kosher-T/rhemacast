# A4: autosize for every content type

Branch `a4/autosize-all-types`, from `a3/render-parity`. No em dash.

## 1. Reproduction

Theme: three containers with identical text settings, each 90 x 50 px, at
x = 100 / 300 / 500, y = 100, `autosize: true`, `max_width: 400`,
`grow_order: "width-first"`, `blocks.text = {size: 40, autosize: true,
min_size: 8}`.

Payload: a Scripture verse, `reference: "1 THESSALONIANS 4:16-17"`,
`translation: "DARBY"`.

Measured in real Chrome through `display/display.js`:

| Container | Nominal rect | Resolved rect | Font | Text width | Box width | Result |
|---|---|---|---|---|---|---|
| verse (long body) | 90 x 50 | 92 x 50 | 8 px | 92 | 92 | grew and shrank |
| reference | 90 x 50 | 90 x 50 | 14 px | 117 | 90 | shrank, still overflows |
| translation | 90 x 50 | 90 x 50 | 40 px | 138 | 90 | **nothing happened** |

The translation text is 138 px wide in a 90 px box: 48 px of it is clipped.
Neither the box grew nor the font shrank.

With the operator's edge-chained shape (translation tied to the reference's
right edge near the canvas edge), the box is at the right of the canvas and
the clipped part disappears past the stage's `overflow: hidden`
(`display/display.css` / `display.html` `#stage` rule), which is how "DARBY"
became "DAR" and "NKJV" became "NK.".

## 2. Why: the fit measure is height-only

`_fitPanelText` (`display/display.js:2184-2280`, the embedded copy in
`ui/widgets/display_view.py`) measures the text as:

```js
const measure = function () {
    const margin = parseInt(getComputedStyle(h1).marginBottom) || 0;
    return h1.offsetHeight + margin + (ref ? ref.offsetHeight : 0)
        + (ref ? gap : 0);
};
```

and compares it with `_panelFitTarget(el)` (`:1701-1706`), the box's inner
height. Both font shrink (`_fitFontDown`, `:1731`) and container growth
(`_growBox`, `:2070-2135`) work on that one number.

A run with no break opportunity ("DARBY", "NKJV") cannot wrap. Its line box
keeps one line of height however narrow the box is; the extra width simply
overflows. So the measured height always fits, `fits()` is true, and every
autosize branch returns without doing anything. Verse text is a sentence and
wraps, so its height grows and the same code works. The difference is not
the content type: it is that the measure cannot see horizontal overflow.

Code path comparison with the same settings:

| Type | Content spec (A2) | Fit input | Autosize action |
|---|---|---|---|
| verse | `field: "text"`, `verse_numbers: true` | long wrapping text, height grows | shrinks and/or grows |
| reference | `field: "reference"` | wraps at spaces, height grows | shrinks |
| translation | `field: "translation"` | one unbreakable word, height constant | none |

The content spec only chooses the text. There is no per-type flag in the
fit path, no white-space or overflow rule that differs by type, and
`_autoFitPanels` (`:2530-2540`) calls `_fitPanelText` for every visible
container with text. The grown-rect computation is the same for all.

## 3. Is it a regression?

No. The same probe at `3a12358` (the tip of `polish/preview-push`, before the
A2 registry refactor) gives exactly the same numbers: 90 x 50 box, 40 px font,
138 px text. The height-only measure predates the registry refactor; the A2
change only moved where a type's field name is looked up. There is no commit
to name as the breaker.

## 4. Designer controls

Nothing hides or ignores autosize for translation containers:

- `_sync_type_block` (`ui/widgets/theme_designer/property_editor.py:2170-2198`)
  shows the slot row for slot-reading types and the verse-number rows for
  the verse type. Autosize rows are ordinary text-page rows, shown for every
  type except `none` (`_sync_text_type_rows`, `:1620-1650`).
- The type pills and warnings read the registry (A2).

## 5. Python auto_grow

There is no Python `auto_grow` in the tree (grep finds none). The Designer
does not model autosize in `container_geometry.py`; it consumes the
renderer's painted rects through `reportGrownRects`
(`display/display.js:554-570`) and `_on_grown_rects`
(`ui/widgets/theme_designer/container_workspace.py:410-439`). So the seed
geometry and the renderer cannot disagree about growth: the renderer is the
only source, for every type.

## 6. Ties, anchors and the canvas edge

- `_containerGrowLimits` (`display/display.js:1751-1758`): a missing
  `max_width` / `max_height` means the canvas width / height. It does not
  cap by the distance to the canvas edge.
- Growth is applied by `_repositionAfterSize` (`:1889-1960`), which resolves
  the scene again with the grown size. The container's own anchor ("my
  point") decides which side stays put and which side moves, exactly as for
  a manual resize; tied dependents follow.
- Therefore a container near the right edge can grow past x = canvas width.
  The stage clips at the canvas edge (`#stage { overflow: hidden }`), on every
  surface. That is today's verse rule and A4 keeps it for every type.
- Recommendation (KOSHER DECIDES): warn in the Designer when a container's
  maximum rect extends past the canvas, so the author sees it before the
  audience does.

## 7. The failing tests written before the fix

`tests/test_a4_autosize_types.py`:

- `test_a_translation_autosizes_its_font_to_fit`: the reproduction above;
  fails while the font stays 40 px and the text overflows.
- `test_a_translation_container_grows_to_fit_its_text`: container-first
  order; fails while the width stays 90 px.
- `test_a_single_word_autosizes_the_same_as_a_sentence`: a verse container
  and a translation container with the same unbreakable word must behave the
  same; the translation case fails today.

## 8. The fix

`measure()` now also reports horizontal overflow: when the text element's
`scrollWidth` exceeds its `clientWidth` by more than 1 px, the need is raised
above the largest target (the box height or the max height). The existing
searches then behave as they do for wrapped text: the font shrinks toward
minimum, and the width grow search widens the box in its order. There is no
type check anywhere in the path; every registered type uses it.

## 9. Fonts on every surface

Bundled in `display/fonts/`, all SIL Open Font License:

| Family | Files | Used by |
|---|---|---|
| Nunito | `nunito-latin.woff2`, `nunito-latin-ext.woff2`, `OFL-Nunito.txt` | text default (`core/theme_schema.py:870`), safe theme |
| DM Sans | `dm-sans-latin.woff2`, `dm-sans-latin-ext.woff2`, `OFL-DM-Sans.txt` | reference default (`core/theme_schema.py:915`) |

Both pages declare them in `themes.css` and neither loads a network font
any more (`display/display.html`, the embedded HTML in
`ui/widgets/display_view.py`). The embedded page resolves `./fonts/` from
the real display folder (the A3 base-URL fix), so a pane loads the same
files as OBS.

The Theme Designer's Font control is the list of installed system families
(`_installed_families`, `ui/widgets/theme_designer/property_editor.py:4119-4145`),
so it offers far more than the app bundles. The two families the app's own
themes and defaults use are bundled. Any other family the operator picks is
as portable as the machine it was picked on: it cannot be guaranteed on the
venue's OBS machine. Nothing is silently substituted: the family name is
written as chosen and the browser falls back if it is absent.

With DM Sans bundled, the parity table is clean: container rects, line
boxes, font sizes and text all agree across external, designer, preview and
live at every measured shape.

## 10. The final test set

`tests/test_a4_autosize_types.py` (12 tests):

- the three ITEM 1 reproductions, on both renderer copies;
- a matrix generated from the registry: every registered type (including a
  throwaway type registered by the test), font/container/both/neither, both
  resize orders, height-first / width-first / keep-ratio, and short, long and
  very long text. It asserts the final rect never exceeds the max, the
  nominal W/H are never rewritten, the font never moves when font autosize
  is off, the box never moves when container autosize is off, the font fits
  when it can, and a still-unfitted box used all its room. The two renderer
  copies produce identical rows;
- a real QTest click on the Autosize switch of a translation container that
  must change the next painted frame;
- a guard that fails if any sizing function names a content type;
- the font bundle and offline loading tests.
