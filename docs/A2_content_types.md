# A2: content types

Branch `a2/content-types`, from `polish/preview-push`. Research only in this
document; the changes are in the commits after it.

## 1. Where a content type lives

### Defined

| Place | File:line | What |
|---|---|---|
| Schema enum | `core/theme_schema.py:63` | `CONTENT_TYPES = ("verse", "reference", "translation", "custom", "none")` |
| Schema default | `core/theme_schema.py:64` | `CONTENT_TYPE_DEFAULT = "none"` |
| Schema validation | `core/theme_schema.py:2121-2124` | `coerce_enum` on `containers[].type`; unknown values become `none` with a warning |
| Written contract | `docs/theme_file_reference.md:317` (§4.2) and `:725-765` (§5.5) | the property table and the meaning of each type |
| Designer control | `ui/widgets/theme_designer/property_editor.py:2100-2130` | type pills, built from `schema.CONTENT_TYPES` |
| Designer sync | `ui/widgets/theme_designer/property_editor.py:2170-2198` | which rows the chosen type shows |
| Designer write | `ui/widgets/theme_designer/property_editor.py:2200-2211` | one undo step per type change |
| Designer warning | `ui/widgets/theme_designer/property_editor.py:2213-2228` | "no container for ..." |
| Renderer | `display/display.js:635` | `_RC_CONTENT_TYPES` |
| Renderer copy | `ui/widgets/display_view.py:906` | byte-identical mirror |
| Listing classifier | `core/theme_classify.py:16` | `SCRIPTURE_PAYLOADS = {"verse", "reference", "translation"}` |
| Tool copy | `tools/theme_param_matrix.py:24` | its own `CONTENT_TYPES` tuple |
| Test pin | `tests/test_s12_one_theme.py:160-164` | asserts the five ids |

### Stored

Only in the theme JSON: `containers[].type` (string) and
`containers[].slot` (string, used by `custom`). Normalized with the schema
defaults at load (`core/theme_schema.py:2121`), `SCHEMA_VERSION` 2. Nothing
is stored in the database and no payload stores a theme's container types.

### Consumed

| Consumer | File:line | Reads |
|---|---|---|
| Renderer lookup | `display/display.js:637-640` | validates `container.type`, unknown -> `none` |
| Renderer content | `display/display.js:663-671` | `_contentFor` per type |
| Renderer emptiness | `display/display.js:675-679` | `_contentIsEmpty` |
| Renderer text element | `display/display.js:1464-1490` | `_makeContentEl`, verse is the special case |
| Renderer loop | `display/display.js:2588-2760` | `_renderMultiContainers` |
| Same code in the preview | `ui/widgets/display_view.py:906-948`, `:1735-1761`, `:2859-3030` | mirror |
| Theme classification | `core/theme_classify.py:18-48` | scripture vs freeform for UI listing |
| Loader listing | `core/theme_loader.py:390-402` | `get_theme_kind`, `get_themes_by_kind` |
| Designer stage | `ui/widgets/theme_designer/stage_view.py:608-612` | `none` is an empty box |
| Payload producers | `ui/tabs/slides_tab.py:314-355`, `ui/tabs/presentation_tab.py:470-514`, `ui/widgets/theme_preview.py:152-172` | fill `text`, `reference`, `translation`, `slots` |

The display payload carries the content fields, not the type list:
`{"text", "reference", "translation", "slots": {"custom", "custom_2"}}`
(`docs/theme_file_reference.md:756-765`).

## 2. What each type means today

| Type | Shows | Source | Empty when |
|---|---|---|---|
| `verse` | verse body, optional leading verse number | payload `text`; number parsed from `reference` | `text` blank |
| `reference` | citation line | payload `reference`, or `book chapter:verse` | both blank |
| `translation` | translation label | payload `translation` | blank |
| `custom` | one named operator slot | `slots[container.slot]`, then `slots.custom`, then `text` for the default slot | that slot blank |
| `none` | nothing, an intentional pad or frame | none | never |

### What Custom is today

Custom is **runtime payload text in a named slot**, not static text typed in
the theme. Two custom containers with the same `slot` show the same text
(`docs/theme_file_reference.md:740-741`). Today both tabs fill it:

- Decks (`ui/tabs/slides_tab.py:344-346`): `slots.custom` = slide body,
  `slots.custom_2` = the deck title line.
- Scripture (`ui/tabs/presentation_tab.py:498-501`): `slots.custom` = verse
  text, `slots.custom_2` = the reference.

Does it fit deck slide content? Yes for the body: the slide body is already
in `slots.custom`, and a custom container is exactly "operator text I chose
to show". It conflicts in one place: `custom_2` carries the deck title, so a
custom container can show title content that the new Deck title type should
own. If Custom keeps `custom_2` for decks, a deck title still travels as
Custom. Recommendation: decks supply only `slots.custom` (the slide body);
the title is supplied as Deck title. Recorded as KOSHER-DECIDES 1.

## 3. How a Decks slide becomes a display payload

1. Storage: `core/slide_service.py` keeps decks in `slide_decks`
   (`title`, `author`, `year`, `ccli`, `tags`, `format`, `slides_json`) and
   slides as `[{"section": str|None, "text": str}]`, parsed by
   `core/slide_parser.py:1016` (`parse_slide_txt`).
2. Showing: `ui/tabs/slides_tab.py:618` `_show_slide` builds
   `data = {"item_type": "slide", "text": slide text, "ref": "Title · Section",
   "deck_title": title, "slide_index", "slides", "slide_format", "deck_id"}`
   (`:629-638`); `_slide_ref` is at `:549-551`.
3. Payload: `ui/tabs/slides_tab.py:314` `_build_payload` writes
   `text` (`:333`), `reference` (`:335`), `translation` (`:336`),
   `book/chapter/verse` (`:340-342`), and
   `slots = {"custom": text, "custom_2": reference}` (`:346`).
4. Renderer: a `verse` container reads `text`, a `reference` container reads
   `reference`, a `custom` container with slot `custom_2` reads the title.

That is the exact path that makes deck content act like a verse and the deck
title act like a reference. The same payload also goes to OBS through
`_broadcast_to_ws` (`ui/tabs/slides_tab.py:457-530`).

## 4. What else depends on it

| Dependent | File:line | Why |
|---|---|---|
| Live/preview replay matching | `core/display_state.py:180-190` | matches a stored slide payload by `content == "slide"`, `text` and `deck_id` |
| Display history | `core/database.py:472-490` `log_live_payload` | stores payload `text`, `reference`, `translation` |
| History UI | `ui/panels/scripture_history_panel.py:323-325` | reads those rows |
| Re-theming a live payload | `ui/tabs/presentation_tab.py:1750-1790`, `ui/tabs/slides_tab.py:457-500` | rebuilds a payload from its own fields |
| In-app live preview | `ui/panels/live_preview_panel.py:334-441` | renders the same payload in `DisplayView` |
| Designer sample | `ui/widgets/theme_preview.py:15-58`, `:152-172` | sample verses and sample slots |
| Tests | `tests/test_theme_designer_content_types.py`, `tests/test_display_js.py`, `tests/test_s12_one_theme.py`, `tests/test_theme_v2_schema.py` | pin the semantics |

## 5. Where a new type must be added today

1. `core/theme_schema.py:63` (`CONTENT_TYPES`)
2. `display/display.js:635` (`_RC_CONTENT_TYPES`)
3. `ui/widgets/display_view.py:906` (mirror)
4. `display/display.js:663-671` (`_contentFor` if/elif)
5. `display/display.js:1464-1490` (`_makeContentEl`, verse special case)
6. `ui/widgets/display_view.py:934-942` and `:1735-1761` (mirror)
7. `ui/widgets/theme_designer/property_editor.py:2110-2116` (pills),
   `:2170-2198` (rows), `:2213-2228` (warnings)
8. `core/theme_classify.py:16` (`SCRIPTURE_PAYLOADS`, if the type belongs to a tab)
9. `tools/theme_param_matrix.py:24`
10. `docs/theme_file_reference.md:317` and §5.5
11. `tests/test_s12_one_theme.py:160-164`
12. Payload producers if the type needs content: `ui/tabs/slides_tab.py:331-347`,
    `ui/tabs/presentation_tab.py:488-501`, `ui/widgets/theme_preview.py:152-172`

Eleven code places for one type. That is the scatter the registry removes.

## 6. What a deck and a slide contain

- Deck: `id`, `title`, `author`, `year`, `ccli`, `tags`, `format` (deck-level
  text formatting), and `slides`.
- Slide: **one text body** (`text`, may hold newlines and inline color
  markup) plus an optional **section** (`section` is a sticky heading shared
  by following slides; it is not a per-slide title). There is no per-slide
  title.
- **Deck content** = the slide text body.
- **Deck title** = the deck's title line, `Title · Section` when the slide is
  in a section and the title alone otherwise. That is the exact string the
  reference container shows today.

## 7. Theme eligibility and deletion (addendum)

### How Scripture lists themes today

`ui/panels/queue_panel.py:234-237` builds a `ThemesPanel` with the default
`SCRIPTURE` kind. `OutputColumn._load_themes`
(`ui/panels/themes_panel.py:341-366`) asks
`get_themes_by_kind(self._theme_kind)` (`core/theme_loader.py:397-402`),
which keeps every theme whose `classify()` is `scripture`
(`core/theme_classify.py:18-48`: any container type in
`{verse, reference, translation}`). Decks does the same with `FREEFORM`
(`ui/panels/deck_list_panel.py:244-249`), which today means "not scripture",
so a theme with only `none` or only `custom` containers is listed in Decks.

### When nothing qualifies

`_load_themes` leaves the grid empty. The saved theme is not among the cards,
so no card is active, and `_current_theme` stays `self._default_theme`
(`"template"`, `ui/panels/themes_panel.py:196`, `:272`). The tab's own
`_themes_by_output` still holds the saved name and `resolve_theme`
(`core/theme_loader.py:345-374`) quietly falls back to `template`, or to
`SAFE_THEME` (`core/theme_schema.py:2630+`) when even that is gone. Nothing
is shown for an empty list.

### Selected theme deleted or unloadable

- Deleted: no card is active after the next reload; the saved setting still
  names the dead theme; display falls back as above.
- Unloadable (bad JSON): `_load_all` skips the file with a log
  (`core/theme_loader.py:140-170`); same fallback.
- The Theme Designer is the only UI that reacts immediately:
  `ui/tabs/theme_designer_tab.py:1155-1175` `_handle_deleted_theme` switches
  to `template` or the first remaining theme and posts a notice.

### Where the list refreshes

- `ThemesPanel.reload()` (`ui/panels/themes_panel.py:543-547`), called from
  `ui/main_window.py:853` after a designer save (Scripture only; the Decks
  panel is not reloaded).
- On construction and when outputs are added/removed
  (`_rebuild_columns`, `ui/panels/themes_panel.py:470-505`).
- The designer watches the folder (`ui/widgets/theme_designer/theme_watcher.py`),
  the theme selector panels do not.

### Where users delete themes

There is no in-app delete UI in the current code. `docs/theme_designer.md:261`
documents a delete action, but no widget or handler exists (grep for theme
deletion finds only the designer's reaction to a file that disappeared).
Deletion is a filesystem action, and the app reacts through the designer
watcher and the next `reload()`. Afterwards a tab that was using the theme
keeps its stale name until reload, and the display falls back as described.
That gap is what ITEM 5 and ITEM 6 close.
