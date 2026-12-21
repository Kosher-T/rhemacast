# A6: the Live queue is an inviolable snapshot

Branch `a6/live-snapshot`, from `polish/newlines`. No em dash.

## 1. What the Live queue holds today

`SlideGridPanel` stores whatever deck object it is given (`ui/panels/slide_grid_panel.py:472`, `self._deck = deck`). Both strips are plain views over that object.

- On a preview double click, `_show_slide` (`ui/tabs/slides_tab.py:665`) takes the deck from `preview_grid.deck` (`:893-900`) and syncs the LIVE strip with **the same deck object** (`_sync_grid(self.live_grid, deck, ...)`, `:706`).
- `_current_display` (`:691`) stores `data["slides"] = slides`, the **same list object** as the deck's (`:682`).
- The Preview edit path `_on_deck_slide_updated` (`:852-890`) reloads the deck and then does `grid.deck["slides"] = fresh` (`:868`) on the shared deck object. The LIVE strip's deck now points at the edited slides, though its cards still paint the old text (only the preview card is updated at `:872`).
- A live card click `_on_live_slide_clicked` (`:902`) or double click (`:911`) calls `_show_slide(self.live_grid.deck, ...)`, which reads the edited list.
- `_step_live` (`:1200-1218`) rebuilds from `_current_display["slides"]`.

So in the reproduction: the old text is read from the LIVE strip's cards (not rebuilt), and the new text comes from the aliased deck object the LIVE strip holds. The display payload is rebuilt from that object on the next live click or step.

## 2. Paths that put content on live, and what each reads

| Path | File:line | Reads |
|---|---|---|
| Preview queue double click | `ui/tabs/slides_tab.py:893-900` | `preview_grid.deck` (draft) |
| Live queue single click | `:902-909` | `live_grid.deck` (aliased draft) |
| Live queue double click | `:911-918` | `live_grid.deck` (aliased draft) |
| Next / previous slide, hotkeys | `:1200-1218` via `_step_displayed` | `_current_display["slides"]` |
| Schedule item double click | `:933-948` | the schedule item's `slides` list |
| Schedule step | `:1222-1243` | the schedule item's `slides` list |
| Section hop (Ctrl+Left/Right) | `:1245-1330` | `_current_display["slides"]` |
| Replay (Out then In) | `core/display_state.py` motion and `live_payload` | the stored payload |
| Decloak | `core/display_state.py:130-136` | `live_payload` |
| External reconnect | `core/websocket_server.py:50-52`, `:145`, `:181` | `current_display_state[oid]`, the last sanitized broadcast payload |
| History and replay matching | `core/display_state.py:160-190`; `core/database.py:472` | payload fields compared with `live_data` |
| Theme change on live output | `ui/tabs/slides_tab.py:430-445` | `_payload_for_display(_current_display)` |
| Window resize | renderer only | container rects, not the payload |

## 3. Where editing writes

`DeckListPanel.open_slide_editor` (`ui/panels/deck_list_panel.py:731-761`) calls `update_slide` (`core/slide_service.py:285`), which loads the deck, edits one slide, and saves `slides_json` through `update_deck`. The database is written immediately. The returned fresh deck reaches the tab through `deck_slide_updated` (`:760`), handled by `_on_deck_slide_updated` (`:852`).

Aliasing: yes. The Preview strip and the LIVE strip hold the same deck dict, and `_current_display["slides"]` is the same list at publish time. Edits are persisted at once.

## 4. Gestures that send content to live

| Gesture | What it does today |
|---|---|
| Preview queue double click | `_show_slide(..., live=True, force_grid=True)` |
| Live queue single click | pushes that slide live (`:902`, KOSHER-DECIDES from A1) |
| Live queue double click | pushes and may decloak (`:911`) |
| Schedule item double click | pushes the item (`:933`) |
| Preview screen double click | pushes the preview (`:1043-1057`) |
| Deck "go live" | `_on_deck_go_live` (`:812-818`) |
| Search result double click | no search surface exists in the Decks tab; the Scripture tab is out of scope |

## 5. Restart

The live queue does not survive an app restart: `_current_display` and `live_payload` live in `DisplayState` memory (`core/display_state.py:60-61`), nothing persists them. Reported, unchanged.

## 6. Root cause

The live side holds references to the draft instead of its own copy. There is no snapshot object, so the LIVE strip, `_current_display`, and the payload builder all read through aliases into the Preview queue's deck. The fix is to copy at publish time and read only from the copy.

## 7. Design (ITEM 1 and 2)

- `core/live_snapshot.py`: `LiveSnapshot`, a frozen dataclass over a deep-frozen deck (MappingProxyType dicts, tuples for lists) plus the published index. `publish_live_snapshot(deck, index)` is the only creator.
- `DisplayState.live_snapshot` is the single source of truth. `DisplayState.publish_live_snapshot(deck, index)` is the only writer (publish).
- `_show_slide` grows `publish: bool`. Publishing gestures (preview queue double click, schedule double click, preview screen double click, deck go live) take a fresh snapshot of the whole queue. Live clicks, stepping and section hops read the existing snapshot and only move the index.
- The LIVE strip is fed a fresh plain copy of the snapshot (`deck_copy()`), never the draft.
- The payload builder keeps reading its arguments (text, title), which come from the snapshot copy.

## 8. Theme fields

`theme`, `theme_data` and `slide_format` come from the theme resolution at payload time (`_resolved_output_theme`), not from the deck, so they are not in the snapshot. Recommendation: keep them out. A theme change is live by design (`:430-445`) and snapshotting it would freeze the look until the next publish. `slide_format` belongs to the deck and is snapshotted.

## KOSHER DECIDES

1. **Schedule stepping to another item** (`_step_schedule`, `:1222`) takes a fresh snapshot in this change, because it switches decks. If it should instead move within the published queue, one line changes.
2. **Live single click pushes** (`:902`, inherited from A1). Kept exactly.
3. **Search result double click**: no such surface in the Decks tab. Nothing to change.
