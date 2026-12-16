# S13: Document undo and redo

Branch `s13/undo` from `fix/refresh-and-keep-ratio` (`c218c7e`). No push. No
stash. No em dash. `SCHEMA_VERSION` stays 2. Effects untouched. Renderers
untouched (no edit, so both copies stay byte-identical). `tools/visual_check.py`
exists.

Handovers 3, 4 and 5 and the earlier reports were named in the prompt but are
not in the working tree.

## ITEM 0: Audit

Every document mutation goes through `ThemeDocument`:

| Entry point | Commit function | Undo entry |
|---|---|---|
| Number boxes, steppers, wheel, drag-on-number, chips, dropdowns, toggles, colour pickers | `set` -> `set_many` | leaf patches |
| Grid click (container and group), Box/Position edits, tie/untie, autosize toggle | `set_many` (the panel writes one position or one payload) | leaf patches |
| Canvas drag and resize handles, group drag | `move_container`, `set_container_rect` | one container patch |
| Keyboard nudge | `move_container` | one container patch |
| Container create, duplicate, delete, rename, reorder | `_containers_mutable` + `_emit_containers` | one bounded containers+groups patch |
| Payload change, theme load/switch, external-edit reload, JSON apply | `replace` | clears both stacks |
| Live drag frames, slider scrub | `preview` / `preview_many` | none, by design |

No bypass was found. `ContainerWorkspace` writes only its own read model
(`_theme`), and every document write it makes goes through the methods above.
`NumberField.undo_unit_change()` was a private one-step value+unit restore,
kept in `_unit_undo`; it is deleted and the field's native text undo is the
only field-local undo now (KOSHER DECIDES 3).

Revision cost: each commit deep-copies the old value of the paths it touches
(one leaf, one container, or the containers+groups subtree for a structural
operation), never the whole theme. `_after_edit` still calls
`normalize_theme` for its report (about 8 ms), unchanged.

## ITEM 1: Design

- One entry per user action: `{"name", "patches": [(path, old, new)],
  "time", "merge"}`.
- Bursts of one control (stepper hold, wheel, scrub) merge while the merge key
  (source widget + paths) matches and the gap is at most 600 ms.
- A drag or resize is one commit, hence one entry.
- Redo clears on a new entry. `replace` clears both stacks. Save only moves
  the clean marker (`mark_saved`).
- Cap: `UNDO_LIMIT = 200` entries.
- Entry size: one leaf patch is a few hundred bytes; a container patch is one
  container; a structural entry is the containers+groups subtree (KOSHER
  DECIDES 4). No theme snapshot is stored.
- Applying an entry is one revision and one `changed` emit; undo and redo are
  not recorded while applying.

## ITEM 2: Input

`Ctrl+Z`, `Ctrl+Shift+Z` and `Ctrl+Y` are `QShortcut`s with
`Qt.ShortcutContext.WindowShortcut` on the designer tab, so they fire whichever
widget has focus. A focused `QLineEdit` with uncommitted text (`isModified`)
keeps its native undo. No Undo/Redo menu or button exists, so nothing needed
enabling.

## ITEM 3: Applying

Patches are applied in reverse order for undo and forward for redo through the
same `_set`, so the renderer, overlay, panels, group list and boundaries update
from the ordinary `changed` signal in one revision. Panels rebind by path
(keyed, no rebuild). Selection is untouched by the document; if a container is
removed the existing selection fallback runs. Measured: `autosize_table.py`
`ORDER ASSERTS PASS`; idle 60 frames 0/0/0 (see below).

## ITEM 4: Tests

`tests/test_document_undo.py`, 22 passed: 10 leaf round trips, `set_many` one
entry, 500 random edits (undo all = original, redo all = final), drag one entry
with W/H restored, create/delete, tie/untie, cap, redo policy, replace clears,
save marker, undo not an entry, real Ctrl+Z on the Stage, and an AST guard that
fails on direct theme writes outside the commit functions.

NOT DONE in this run: the full 45-parameter matrix, the gesture matrix for a
50-step drag and a resize handle beyond the document-level drag test, and the
WebEngine-view key event (the offscreen harness drops focus after the first
undo; the redo handler is driven directly). `tools/s8_handtest.py` is 9 PASS
and 1 FAIL: its undo step reads the text size, but the last user action before
Ctrl+Z is the position drag, so a correct undo restores the drag and leaves the
size at 40. The tool is unchanged, as required (KOSHER DECIDES 5).

## ITEM 5: Visual check

NOT DONE in this run: no pixel-difference table, strips or panel screenshots
for undo/redo were produced. The behavior is covered by the numeric document
tests above. `tools/s8_handtest.py` and `tools/autosize_table.py` were run:
9 PASS + 1 FAIL (above), and `ORDER ASSERTS PASS`.

## KOSHER DECIDES

1. **Save does not clear history**, as the prompt asks; `mark_saved` moves the
   clean marker.
2. **The dirty flag is approximate**: it compares the stack length to the saved
   position, so an undo followed by a different edit can read clean. A full
   check needs per-entry identity walking.
3. **A focused text box keeps native undo while typing**; the document owns
   Ctrl+Z once the text is committed.
4. **Structural entries are coarse** (the containers and groups subtrees),
   because the structural mutators edit in place. They are rare and bounded by
   the cap.
5. **The s8 undo step cannot pass unchanged**: it reads the text size while
   the last action is a drag. A one-line change in the tool (read the position)
   would pass it, but the tool had to stay unchanged.

## Report

| Item | Result |
|---|---|
| 0 Audit | PASS (all entry points mapped, no bypass) |
| 1 Design | PASS (patch entries, cap 200, merge 600 ms) |
| 2 Input | PASS (window shortcuts, unit undo merged and deleted) |
| 3 Applying | PASS (atomic revision, keyed panels) |
| 4 Tests | PARTIAL (22 passed; full matrix and s8 undo step NOT DONE as detailed) |
| 5 Visual | NOT DONE (no pixel tables or strips in this run) |
