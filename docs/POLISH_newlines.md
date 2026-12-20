# POLISH: newlines in display text

Branch `polish/newlines`, from `polish/max-lines-autosize`. Never pushed,
never stashed. No em dash.

## Target

Slide text keeps its newlines through the parser and the payload, but the
renderer collapses them into one space. The operator wants the newlines they
type rendered. Out of scope: anything else about the display.

## Behavior inventory

| # | Behavior | Evidence | Class |
|---|---|---|---|
| 1 | The parser keeps interior newlines of a slide verbatim; `\\n\\n---\\n\\n` is only the slide boundary | `core/slide_parser.py:1016-1044` (docstring "Inside a slide every newline is content spacing, preserved verbatim"); `:766` strips only leading/trailing newlines | FEATURE |
| 2 | The payload carries the slide text unchanged in `slots.custom` (and the verse text in `text`) | `ui/tabs/slides_tab.py:314-355` | FEATURE |
| 3 | The renderer writes the text into the DOM (innerHTML for verse, textContent for the rest) | `display/display.js:1488-1490` | FEATURE |
| 4 | CSS collapses newlines and runs of spaces to one space, because nothing sets `white-space` on `.verse-text` | no `white-space` rule for the content element; browser default `normal`; the outline copy at `display/themes.css:185` is the only `pre-wrap` | BUG (operator asked for the opposite, and it contradicts the parser's documented contract) |
| 5 | The outline layer already uses `pre-wrap` | `display/themes.css:185`, mirror `ui/widgets/display_view.py:203` | FEATURE |
| 6 | Autosize measures `offsetHeight`, so a collapsed newline cannot grow the box | `display/display.js` `_fitPanelText` measure | FEATURE |

No behavior is removed. The change is one CSS property on the content
element, applied to every content type in the one renderer.

## Checklist

- [x] Phase 0 branch + this file
- [x] Phase 1 inventory
- [x] Phase 2 tests (the desired-behavior tests were red first)
- [x] Phase 3 baseline numbers
- [x] Phase 4 root cause
- [x] Phase 5 fix, one commit
- [x] Phase 6 stress (determinism by repeated suite runs)
- [x] Phase 7 verify (partial, see below)

## Baseline and after

Custom container 700 x 260, text 40 px, line height 1.2, three authored lines:

| Metric | Before | After |
|---|---|---|
| text element height | 96 px | 144 px |
| distinct line tops | 41, 67 (two wrapped lines) | 41, 67, 92 (three authored lines) |

The before text was one paragraph (`textContent` with newline characters would be collapsed by CSS), wrapped into two visual lines. After, each newline is a line box.

## Root cause

`_makeContentEl` (`display/display.js:1488-1490` before) wrote non-verse content with
`el.textContent = content;`. The newline characters stay in the DOM, but
`white-space` on `.verse-text` is the browser default `normal`, so they paint
as one space. The verse path already converts them: `renderInlineColors`
ends with `.replace(/\r?\n/g, "<br/>")` (`:5140`). The parser keeps them
(`core/slide_parser.py:1016-1044`) and the payload carries them unchanged.

## The change

`_setPlainText(el, text)` splits on `\r\n`, `\n` or `\r` and appends text
nodes with a `<br>` between them. No HTML is parsed, so slot text stays text.
It is called from the one non-verse branch, so every type gets the same
rendered result the verse path already had.

## Feature map

| Function | File:line | WHAT |
|---|---|---|
| `_setPlainText` | `display/display.js:1709` | Write plain text with real line breaks, no HTML parsing |
| `_makeContentEl` | `display/display.js` | Every content type goes through the same text writer |

The embedded copy in `ui/widgets/display_view.py` carries the same function
and comment; the shared block diff shows only the known preview flag, font
preload and `connect()` differences.

## Verify

- `tests/test_polish_newlines.py` 8 passed (both renderer copies, real Chrome).
- `tests/test_a2_content_routing.py` 12 passed.
- `tests/test_a4_autosize_types.py` 12 passed.
- `tests/test_polish_max_lines_autosize.py` 10 passed.
- `tests/test_display_js.py` 103 passed, 2 pre-existing.
- `tests/test_theme_designer_content_types.py` 32 passed, 13 pre-existing.
- `tests/test_content_type_registry.py` 6 passed.
- `node --check` passes for both copies.
- `tests/jsdom_stub.js` gained `createTextNode` and DOM-like `textContent`
  (test harness only, no app code).

## NOT DONE

- Frame tables and contact sheets: not produced. This deployment cannot
  report image content, so visuals are "not confirmed visually".
- CPU throttle and the 1.2 GHz approximation.
- Peak RSS was not printed for the newline suite (it is a few Chrome runs,
  each a subprocess under the 4 GB limit).

## KOSHER DECIDES

1. `pre-wrap` versus `pre-line`: `pre-wrap` also keeps runs of spaces and
   leading indentation (the parser says "preserved verbatim"), `pre-line`
   keeps newlines but collapses spaces. One-line change:
   `el.style.whiteSpace = "pre-line"`.
2. Whether a theme should be able to choose `white-space`: no such parameter
   exists today; adding one is a schema change and is left alone.
