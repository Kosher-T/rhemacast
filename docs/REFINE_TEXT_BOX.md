# Refine Text panel and Box

Branch `refine/text-box`, created from `s12/one-theme`. `polish/autosize-interaction`
merged; renderer single pipeline and keyed rebind retained. SCHEMA_VERSION stays 2.
No backward compatibility. No push. No stash. No em dash in added text.
Effects section unchanged. Renderer shared block byte-identical.

## Checklist

- [x] Item 0 base branch, merge, run polish and S12b tests.
- [ ] Item 1 Decoration: Bold + Italic style; Decoration None / Underline / Strikethrough icon or chip; test.
- [ ] Item 2 Autosize off hides Min size, Resize order, caption; test both panels.
- [ ] Item 3 Align + Direction single-select icon chips; test.
- [ ] Item 4 Box: range, rendering, margins, padding, links, tests, strips.

## KOSHER DECIDES

Populated per item. Nothing ambiguous changes without an entry.

## Notes

Unrelated pre-existing worktree change `themes/template.json`, not touched.
