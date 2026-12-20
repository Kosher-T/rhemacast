# A3: one look everywhere

Branch `a3/render-parity`, from `a2/content-types`. The external display is
the truth; every other surface is a mirror. No em dash.

## 1. Which code draws each surface

| Surface | Widget / page | Renderer | Scaling |
|---|---|---|---|
| External display | `display/display.html` served to a browser (OBS or any browser) | `display/display.js` | `applyCanvas` (`display/display.js:980-1000`): one uniform CSS transform on `#stage` |
| In-app preview pane | `DisplayView` in `ui/panels/live_preview_panel.py:131-166`, wrapped in `AspectRatioWidget` (16:9) | the embedded copy in `ui/widgets/display_view.py` | same `applyCanvas` |
| In-app live pane | `DisplayView` in `ui/panels/live_preview_panel.py:212-240`, also `AspectRatioWidget` 16:9 | same embedded copy | same `applyCanvas` |
| Theme Designer stage | `ThemePreview` in `ui/tabs/theme_designer_tab.py:386-390`, with `ContainerWorkspace` on top | same embedded copy | same `applyCanvas` |

They are the same renderer, not different code paths. The two JS copies
differ only by `window.__RC_PREVIEW = true;`, a font preload line, and the
`connect()` call (verified by diffing the extracted scripts). Since S12b
(`bb51606`, "collapse rendering to one multi-container pipeline") every
surface runs `_renderDisplay` -> `_renderMultiContainers`; there is no
legacy single-container renderer left.

The Designer adds an interaction layer (`ContainerWorkspace` /
`StageView`) on top, which paints handles, outlines, ropes and guides. It
never paints the content itself.

## 2. How a container's position is resolved

All four content surfaces call the same `_resolveScene`
(`display/display.js:700-900`), which handles canvas anchors, edge ties,
groups (a valid tie joins the target's group), group trunks, and nested
groups. `_renderMultiContainers` (`:2588`) then places each box at the
resolved rect and applies grown sizes from `_autoFitPanels`. The P2/P3/S10
tie, group and growth work all lives in that one function pair.

The Designer overlay is the only separate resolver:
`ui/widgets/theme_designer/container_geometry.py` computes a seed scene for
hit testing and handles. It is not the content truth: `_boxes()`
(`ui/widgets/theme_designer/container_workspace.py:257-287`) replaces every
rect with the renderer's own painted rect from `reportGrownRects`
(`display/display.js:554-570`) as soon as one arrives, and `_group_scene`
(`:289-330`) does the same for group frames. So the overlay follows the
renderer; the Python geometry is only the pre-paint seed.

Fractions are identical at every size: positions are computed in canvas
units and the whole stage is transformed once.

## 3. Font size and fit

- Autosize and fit run in the page in CSS layout px
  (`_fitFontDown`, `_autoFitPanels`, `_panelFitTarget`), measured with
  `offsetWidth` / `offsetHeight` / `clientHeight`. A CSS transform does not
  change layout px, so the fit result is independent of the surface size.
- `getBoundingClientRect` is the only scaled measure, and it is normalized
  by `_ocScale` (`display/display.js:4229-4250`) before being mixed with
  layout px in the outline pass.
- Nothing in the fit path uses `window.innerWidth` or `innerHeight`. The only
  viewport read is `applyCanvas`, and it only decides the scale and offset.

## 4. Aspect ratio rule

`applyCanvas` always contains the whole canvas and letterboxes or
pillarboxes the rest. Until A3 the in-app surfaces took a different branch:
`window.__RC_PREVIEW` forced a centred 16:9 box before containing
(`display/display.js:988-993`). The external display did not. The panes are
already 16:9 widgets, but the Designer stage is any shape, so a non-16:9
canvas there was scaled differently from the external display.

A3 removed that branch from both copies. Every surface now uses one formula:

```
scale = min(window.innerWidth / canvas.width,
            window.innerHeight / canvas.height)
left  = (window.innerWidth  - canvas.width  * scale) / 2
top   = (window.innerHeight - canvas.height * scale) / 2
```

Nothing is cropped, nothing is stretched. A container outside the canvas is
outside on every surface, clipped by the same stage box.

## 5. What diverged, and the git evidence

The layout math did not diverge: one function, one transform, shared by
every surface since S12b (`bb51606`). Measuring the same theme and payload on
all four surfaces at six shapes showed **identical container rectangles** at
every size (the parity tool prints them; the A3 tests assert them within
1 px at the largest surface).

What did diverge was the text inside the boxes, from two copy drifts:

1. **The in-app page could not load the bundled fonts.**
   `DisplayView` used `setHtml(..., QUrl("http://localhost"))`
   (`ui/widgets/display_view.py:6096`), so the relative
   `url('./fonts/nunito-latin.woff2')` in the inlined CSS resolved against
   `http://localhost` instead of `display/fonts/`. The panes silently fell
   back to system fonts while the external display used the bundled ones.
   A3 uses the real display folder as the base URL.
2. **The CSS copies had drifted.** `display/display.html:15` has an inline
   `.rc-container .verse-num { font-size: inherit; ... }` that the embedded
   HTML copy never had, and `display.html` loaded the Google Fonts sheet
   after `themes.css`, so a network font could override the bundled one,
   while the embedded page always used the bundled one. A3 mirrors the rule
   into the embedded HTML and moves the Google links before `themes.css` so
   the bundled font wins everywhere. DM Sans has no bundled file: recorded
   as a KOSHER DECIDE.

The first of these is not tied to one recent commit: the base URL dates from
the original `DisplayView` (`ebc9ac7`) and the CSS copy drift from `812c162`.
A strict "last good commit / first bad commit" for the qualitative screenshot
could not be established, because the shared layout has been correct
throughout and the remaining differences are font sources. That bisect is
listed as NOT DONE rather than guessed.

## 6. The screenshots' theme and payload, and the clipped translation

The most likely theme is the operator's working `themes/template.json`: a
centred `verse`, a `reference` tied to the verse's top right, and a
`translation` tied to the reference's right edge (all three are in the file's
containers). The payload is a Scripture verse.

Reproduced with the same shape in the A3 regression test
(`tests/test_a3_render_parity.py::test_a_translation_past_the_canvas_edge_is_not_clipped_differently`):
a verse near the right edge with the reference and translation chained to its
right. The translation container resolves past x = 1920, so it is the
container that is out of place, because the theme chains it to the
reference's right edge instead of placing it independently. Every surface
clips it at the same stage boundary and shows the same text; the test pins
that. What I could not reproduce is one surface clipping it differently from
another.

## 7. Parity measurement

`tools/render_parity.py` (run with `python tools/render_parity.py`) loads one
theme and one payload into each surface and prints, per container, its rect
as fractions of the stage, its text and its Range line boxes, for 16:9 at
three sizes, 4:3, 21:9 and portrait. It writes a JSON table and names the
first container and field that differs beyond 1 px at the largest surface
(1/1920 as a fraction). It uses `getBoundingClientRect` and
`Range.getClientRects` inside each page, never screenshots, because
QWebEngine pixels grabbed offscreen are black.

Result with the probe theme: container rectangles identical on all four
surfaces at all six shapes; the only remaining differences are glyph
advances in the reference line (about 1.5 canvas px), caused by DM Sans not
being bundled for the panes.

## 8. What now shares code

- One stage transform: `applyCanvas`, identical in both copies, with no
  surface branch (guard test).
- One content renderer: `_renderMultiContainers` on every surface.
- One font source: the bundled Nunito, loaded by both pages (the external
  page's Google links no longer override it).
- The Designer overlay consumes the renderer's painted rects; it never lays
  out content itself in steady state.

## KOSHER DECIDES (A3)

1. **DM Sans is not bundled.** The external page can load it from Google
   Fonts; the panes cannot. Recommendation: bundle DM Sans in
   `display/fonts/`, or make the reference's default font Nunito. Until then
   an online external display may shape the reference with DM Sans while the
   panes use the fallback.
2. **Bare deck title (A2 follow-up).** The Deck title content is now the
   title alone; the `Title · Section` string stays only in `ref` (logs and
   queue identity).
3. **`custom_2`.** It is a legal slot name, not a container type. Git history
   shows a bundled `slides_grouped` theme once had a container with id
   `custom_2` and slot `custom_2` (added in `9531508`, removed in `544a378`
   / S12). No current theme file uses it. The production special case was
   removed in A2; A3 also removed the designer sample and the frame-capture
   fixture that implied it carried the title. Generic multi-slot fixtures in
   tests and tools keep using it as an arbitrary second slot name.
