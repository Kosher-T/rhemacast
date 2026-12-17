# S13 finish: document undo and redo

Branch `s13/undo`, based on `fix/refresh-and-keep-ratio` (`c218c7e`). Nothing
pushed. No stash. `SCHEMA_VERSION` stays 2. Effects untouched. Renderers
untouched: `display/display.js` and `ui/widgets/display_view.py` are unchanged
since the base and both pass `node --check`. `themes/template.json` was left
as it was. This report replaces the partial one in `docs/S13_undo.md`.

## Commits

| Item | Commit | What |
|---|---|---|
| 1 | `fix(undo): repeated Ctrl+Z works from Stage, panel and preview` | strip rows hide before unparenting |
| 2 | `fix(undo): the dirty flag tracks the saved state by identity` | saved entry object, merge guard, eviction |
| 3 | `fix(undo): every parameter round-trips through its real control` | 55-row matrix, preview origin, empty-parent prune, shadow commit |
| 4 | `fix(undo): a gesture and a structural action are one step` | add-container entry, merge barrier, drag guard |
| 5 | `test(undo): history lifetime is pinned` | switch clears, no-op adds nothing |
| 6 | `test(undo): s8 checks the drag first, then the size` | s8 10 of 10 |
| 7 | this report + `tools/undo_visual_check.py` + `docs/screenshots/undo_check/` | numeric visual table |

## ITEM 1: keyboard works repeatedly

Cause, not a harness limit: `_StripBody._rebuild` did `row.setParent(None)`
on visible rows without hiding them. A reparented visible widget becomes a
top-level window; the leaked rows took activation from the designer tab, and
the window-level shortcut stopped firing after the first undo. The same
rebuild runs on every document change, so it happened after any undo.

Fix: `row.hide()` before `setParent(None)` in `ui/theme_kit/container_canvas.py`.
`tests/test_undo_focus.py` drives real key events with no click between:

- five Ctrl+Z and five Ctrl+Shift+Z from the Stage: PASS
- from a panel control (the autosize switch): PASS
- from the WebEngine preview: PASS
- a focused text box with uncommitted typing keeps native undo, and the
  document owns Ctrl+Z once the text is committed: PASS
- a strip rebuild leaves no visible top-level rows: PASS (fails without the
  fix)

Ctrl+Y is registered next to Ctrl+Shift+Z; the stage test exercises Ctrl+Y on
the document directly in `tests/test_document_undo.py`.

## ITEM 2: unsaved changes

The saved state is now an identity: the entry object on top of the stack at
save time (`None` for the base state), not a stack length.

- save, undo, new edit reads modified (was clean by length): PASS
- an edit right after save never merges into the saved step: PASS
- evicting the saved entry by the 200 cap keeps modified true: PASS
- undo back to the saved state reads clean: PASS
- save does not clear history: PASS

## ITEM 3: every parameter round-trips

`tests/test_undo_parameter_matrix.py` drives the real control for each bound
parameter with QTest events, compares the whole theme before/after undo and
redo, and checks the control shows the restored value.

The 45-parameter matrix of S12b is the schema leaf set of
`CONTAINER_SPECS` + `block_specs("text")` + `type`. This run drives 55 rows:
every bound leaf on the Container and Text pages, the four text margins and
paddings, and the verse-number sub-style. `type`/`slot` are payload pickers,
not stored leaves, so they are not undo rows.

Rows (all PASS):

```
visible layer opacity width height overflow autosize grow_order max_width
max_height container_background border background border_padding border_radius
border_shadow box_shadow backdrop_filter
blocks.text.font_family size autosize min_size autosize_order weight
style_chips color line_height letter_spacing word_spacing max_lines
transform_chips text_align text_decoration direction text_shadow text_outline
blocks.body.valign gap
blocks.text.verse_num.mode font_family size weight opacity color line_height
vertical_align margin_right
blocks.text.margin_top margin_right margin_bottom margin_left
blocks.text.padding_top padding_right padding_bottom padding_left
```

Two fidelity bugs were found by this matrix and fixed:

1. Undoing a leaf that did not exist left an empty parent dict. `_set` now
   prunes empty dict parents on delete (never list items).
2. A preview writes into the document, so the later commit patched from the
   previewed value. `ThemeDocument` now remembers the pre-preview value per
   path and consumes it at commit; an edit that only confirms the preview is
   still one history entry. The shadow popover also committed against the
   already-previewed value and dropped its `changed`; it now compares with the
   value at open.

## ITEM 4: gestures and structure are one step

`tests/test_undo_gestures.py`, all with real mouse/key events:

- 50-move drag: one entry; undo restores the theme exactly; W/H unchanged
- resize by each of the 8 handles (`nw n ne e se s sw w`): one entry each;
  undo restores the theme exactly
- held stepper (six Up presses): one entry
- position grid click: one entry; the grid shows the restored value
- create container: one entry (was zero: `add_container` never opened a
  structural baseline; fixed)
- delete container: one entry
- tie and untie: one entry each; group list and ropes follow undo/redo
- selection survives undo while the container exists
- Ctrl+Z during an active drag: ignored

KOSHER-DECIDES: Ctrl+Z during a drag does nothing. The gesture is unfinished;
undoing under it would commit the drag against a different document state.
The drag stays one entry, undoable after release.

Also fixed: a burst could merge across a redo, so one Ctrl+Z reversed two
user actions. Undo and redo now break the merge.

## ITEM 5: history lifetime

- theme load and theme switch clear both stacks and cannot pull the old
  theme back: PASS (document `replace` and the real tab `set_theme`)
- a new edit clears redo: PASS
- a no-op `set`, `set_many` or `preview` adds no step: PASS
- save moves only the clean marker: PASS

## ITEM 6: s8 undo check

`tools/s8_handtest.py` now asserts: first Ctrl+Z restores the position and
leaves the size at 40; the second reaches the previous step, never moves the
position, and restores the size to its pre-Size-step value (threaded from
`step_size`, because typing 40 can be a no-op when 40 is already stored).
Other assertions are unchanged. Result: **10 of 10 PASS**, exit 0.

## ITEM 7: visual check

`tools/undo_visual_check.py` uses the helpers in `tools/visual_check.py`
(present on this branch). For each scenario it captures before, after, undone
and redone frames of the Stage overlay and the properties panel, with real
QTest input and real Ctrl+Z / Ctrl+Shift+Z. Bounding boxes of the painted
content are compared with a 1 px tolerance.

| Scenario | Stage before vs undone | Stage after vs redone | Panel before vs undone | Panel after vs redone | Updated on the next frame |
|---|---|---|---|---|---|
| drag | 0,0,0,0 | 0,0,0,0 | 0,0,0,0 | 0,0,0,0 | stage |
| resize | 0,0,0,0 | 0,0,0,0 | 0,0,0,0 | 0,0,0,0 | stage |
| size change | 0,0,0,0 | 0,0,0,0 | 0,0,0,0 | 0,0,0,0 | panel |
| grid click | 0,0,0,0 | 0,0,0,0 | 0,0,0,0 | 0,0,0,0 | stage |
| tie | 0,0,0,0 | 0,0,0,0 | 0,0,0,0 | 0,0,0,0 | stage |
| group growth | 0,0,0,0 | 0,0,0,0 | 0,0,0,0 | 0,0,0,0 | stage |

Deltas are (x, y, w, h) in px; 0,0,0,0 means identical bounding boxes.
30 of 30 checks pass; `docs/screenshots/undo_check/measurements.json` holds
every row and the strips are next to it. The size scenario uses the panel as
the update witness: the Stage overlay paints the container box, not the text
size, so its overlay is identical for a text-size edit.

KOSHER-DECIDES: group creation is not a separate action. A group exists
because a tie makes it, so the measured "group growth" scenario joins a third
container to an existing group and the "tie" scenario creates one.

## KOSHER DECIDES (new)

1. Ctrl+Z during a drag is ignored; the gesture is one entry after release.
2. The undo patch of a previewed path starts at the pre-preview value. An
   abandoned preview keeps that origin until the next commit on the path.
3. Deleting a leaf prunes empty dict parents; an empty dict left by a write
   is not a stored value. List items are never pruned.
4. A burst never merges across undo/redo and never extends the saved step.
5. The saved state is an entry identity. If the cap evicts it, the document
   stays modified, because that state cannot be reached again.
6. Group creation has no separate action; it is the tie.
7. The s8 undo step compares the second undo with the size before the Size
   step, captured in `step_size`, because that edit can be a no-op.
8. The size scenario's "next frame" witness is the panel.

## NOT DONE

- None of the requested items is missing. The strips were not viewed: I
  opened `docs/screenshots/visual_check/self_test_strip.png` through the read
  tool and the harness returned an image, but I cannot report what it looks
  like, so every strip stays `agent_viewed: false`. The numbers above are the
  evidence.
- The 45-parameter matrix includes only stored leaves; `type` and `slot` are
  payload pickers with no stored leaf to undo.
