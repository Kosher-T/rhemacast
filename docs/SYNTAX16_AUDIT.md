# SYNTAX16 Item 0: v2 deck syntax, storage, containers (as implemented)

Base: `cat15/content-aware-transition` (82f6d17) merged with
`hotkey/out-in-toggle` (2a40ee4) as d3f02f6. Both branch suites run
before new work: CAT15 15 passed in the combined run, HOTKEY 1
combined-run flake that passes standalone (28 passed, 1 failed in
combination).

## v2 syntax (core/slide_parser.py, parse_slide_txt)

- Format line(s) `k=v; k=v` before the title (size, bold, color,
  italics, case), then a title line `^#\s*(.+?)\s*$` or `%`.
- Bordered format: if any `---` divider exists (a `---` line with a
  blank line on each side; file edges count as padded), segments
  between dividers are slides, interior blank lines are preserved
  content, padding next to dividers is dropped. A trailing divider
  is an end-marker, not an empty slide. Legacy format without
  dividers: a double blank line splits, a section line splits, a
  single blank line is spacing.
- Sections today: a line matching `^\*\s*(.+?)\s*$` sets the sticky
  section for following slides (in bordered files it never splits;
  a bare `*` clears the section). So `*Chorus` and `* Chorus` are
  sections today, `**foo` parses as section `*foo`, and there is no
  escape for a literal leading asterisk. Every slide dict is
  `{"section": str|None, "text": str, "marker": bool}` where marker
  means the slide owns its section line on export.
- Slide text is otherwise verbatim (inline color markup such as
  `[words: (#rrggbb)]` stays in the text; the renderer converts it).
  There is no length limit on slide text.

## Import, storage, edit, export

- Import: `core/slide_service.import_txt` (file dialog in
  `ui/panels/deck_list_panel.py`, filter `Text files (*.txt)`;
  directory import takes `*.txt` only). Multi-song files split by
  `split_multisong` (5+ newlines before a title line).
  `create_deck` parses, then `create_deck_from_slides` stores both
  `raw_text` (verbatim) and `slides_json` (the parsed slides) in
  SQLite `slide_decks`, and syncs FTS from markup-stripped text.
- Edit: the Slides tab editor edits slide dicts; Save serializes via
  `deck_to_txt` (header, `# title`, blocks joined by `\n\n---\n\n`,
  section lines as `*Name`, bare `*` for a section-less slide after
  a valued one, end-marker for single-slide decks) and re-parses
  through `update_deck`. `reparse_all` re-parses every stored
  `raw_text` with the current parser (used after parser changes).
- Export: `deck_to_txt` / `slides_body_to_txt` from the stored
  slides; the .txt file in data/slides is a convention, the DB row
  is the store.

## Container naming in themes

A container has three names: `id` (machine id), `label` (human name
shown in the Designer, defaults to the id), and `slot` (only
meaningful for Custom containers; the named text slot it displays,
default `custom`, max 32 chars). At display time a Custom container
reads payload `slots[slot]`; the renderer falls back to
`slots.custom` for any other named slot (display.js `_slotText`).
Payloads are built per output in `core/gateways.py`
(`build_display_payload`, `retheme_payload`) from the one slide
text, against that output's own theme.

## Impact of the section syntax change on stored decks

Stored `slides_json` is unaffected: section values are stored
without asterisks, so existing decks keep rendering. Export will
write the new `*Name*` form; the new parser accepts both forms, so
old files and new exports re-parse to the same slides. The one
migration risk is `reparse_all`: re-parsing old raw text with the
new parser changes only lines that start with `**` (was section
`*rest`, becomes content) and lines starting `\*` (backslash becomes
a literal asterisk, and export re-escapes it). Bare `*` keeps its
clear-the-section meaning for backward compatibility.

## Targeting design (Items 2-3), decisions taken

- The parser is theme-agnostic, so tags are stored, not resolved:
  a tagged slide keeps its default text in `text` and gains
  `targets` (name as written, trimmed, to joined text, in order).
  Untagged slides keep exactly the v2 dict shape.
- Resolution happens per output at payload build: a tag name
  matches a theme container by label first, then id, then slot,
  ignoring case and outer spaces; only Custom containers receive
  text, under their slot key. Unmatched or non-Custom names are
  hidden and reported as warnings (payload `target_warnings`, and
  the import-time warning against the main slides output theme).
  Every other Custom container's slot is explicitly emptied in a
  tagged payload, so the renderer's custom-slot fallback can never
  move text into a container it was not sent to.
- `.rcmd` joins `.txt` in the import dialog and directory import;
  both go through the same parser. No editor or reader UI in this
  update: tags round-trip through the existing editor as plain
  slide text lines.
