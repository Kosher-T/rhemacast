# AN6: one container selection, not two

Research note for AN6 item 0, written against the AN5 tip
(`an5/animation-finish`). It records where the middle pane's container
selection lives, where the Animations tab's second container list lives, and
how the two are kept in sync today. The conclusion is at the end.

## 1. The one selection: the middle pane

The middle pane is `ContainerWorkspace`
(`ui/widgets/theme_designer/container_workspace.py:58`). It is the centre
column of the Theme Designer tab: the Stage with, on its right bar, the
containers list and the selected container's text style.

- The list widget is a `ContainerStrip`
  (`ui/theme_kit/container_canvas.py:993`). Its heading reads "Containers"
  (`container_canvas.py:1029`), and it carries one row per container with
  select, visibility, reorder, add, duplicate and delete. Signals:
  `container_canvas.py:1005-1010`.
- The workspace builds it at `container_workspace.py:108-115` and connects
  `selected` to `_on_selected` (line 109), `visibility_toggled` to
  `_set_visible`, and `reordered` to `_reorder`.
- The selection state is `ContainerWorkspace._selected_id`, declared at
  `container_workspace.py:70`, normalized on every document refresh at
  lines 157-166 (an unknown or vanished id falls back to the first
  container), and set in `_select` at lines 352-372.
- `_select` fans the choice out inside the workspace: the Stage
  (`canvas.set_selected`), the strip itself (`strip.set_selected`), and the
  text style panel (`text_panel.set_selected_container`), then emits
  `container_selected` when asked to (line 372). `_sync_all` (lines 244-253)
  does the same three-way sync on a refresh.
- A click on the Stage canvas reaches the same state:
  `Canvas.selected` is connected to `_on_selected` (line 90), which calls
  `_select(..., emit=True, allow_empty=True)` (lines 375-379).
- A group selection uses the same id: `select_group` (lines 381-392) selects
  the trunk without emitting and hides the text panel's content;
  `_on_group_selected` (lines 394-400) then emits `group_selected`.

The Font, Size and Color sections the operator already uses read this one
selection and nothing else:

- The text style beside the Stage is a `ThemePropertyEditor(text_only=True)`
  built at `container_workspace.py:120-122`. `ContainerWorkspace._select`
  calls `text_panel.set_selected_container(container_id)` on every choice
  (line 370).
- `ThemePropertyEditor.set_selected_container`
  (`ui/widgets/theme_designer/property_editor.py:1240-1268`) follows the
  tab's selection without emitting it back: same index returns at once, the
  text page rebinds its values in place, the container page rebinds when the
  row structure matches, otherwise it rebuilds. No click anywhere else is
  needed, and no document write happens.
- The left properties panel is the same editor class
  (`ThemePropertyEditor`, not text-only) and follows the same call from the
  tab (see section 3).

The tab holds the shared copy of the choice, `ThemeDesignerTab
._selected_container_id`, and owns the fan-out:

- `ui/tabs/theme_designer_tab.py:397-398` connects the workspace's
  `container_selected` and `group_selected` to the tab handlers.
- `_on_container_selected` (`theme_designer_tab.py:1005-1025`) sets the
  properties panel, the workspace, the workspace text panel and the
  animations panel (`_animations_panel.set_container(container_id)`, line
  1025).
- `_on_group_selected` (`theme_designer_tab.py:1044-1063`) does the same for
  a group and tells the animations panel with `set_group(trunk_id)` (line
  1063).
- The left panel can also ask for a change: its identity dropdown emits
  `container_selected` (`property_editor.py:883-884`, connected at
  `theme_designer_tab.py:360-361`) into the same tab handler.

## 2. The second list: inside the Animations tab

AN3 item 7 added a second `ContainerStrip` inside `AnimationPanel`
(`ui/widgets/theme_designer/animation_panel.py`). It is a separate widget
instance, built in `__init__` at `animation_panel.py:183-191`:

- `ContainerStrip(max_visible_rows=3, parent=self)` (line 183), added to the
  panel's root layout under a caption line (lines 181-182).
- Its add, duplicate and delete buttons are hidden after construction
  (lines 184-186), but the widget, its "Containers" heading, its rows, its
  visibility eyes and its drag reorder are all still constructed and wired:
  `selected` to `_on_picker_selected` (line 187), `visibility_toggled` to
  `_on_picker_visibility` (lines 188-189), `reordered` to
  `_on_picker_reordered` (line 190).
- The panel keeps its own copy of the choice, `_container_id`
  (`animation_panel.py:156`), plus `_group_id` (line 159). Nothing else in
  the panel reads the workspace's `_selected_id`; the panel only learns the
  id when the tab calls `set_container` (`animation_panel.py:359-393`) or
  `set_group` (lines 395-402).
- `_sync_picker` (lines 414-435) rebuilds the strip's boxes from the theme
  and selects `_container_id` in it, and writes the caption: "Animations
  for {label}", or "Animations apply to containers, not groups. Pick a
  container:" for a group, or "This theme has no container." It runs from
  `_refresh_from_document` (line 252), `_refresh_element_shape` (line 288),
  `set_container` (lines 369, 372) and `set_group` (line 401).
- The panel also declares its own `container_selected` signal (lines
  142-144, "the tab owns the selection and applies it"), emitted by
  `_on_picker_selected` (lines 437-438). The tab connects it back into the
  same `_on_container_selected` handler (`theme_designer_tab.py:447-448`),
  which then calls `set_container`, which calls `_sync_picker` again. So a
  click in the Animations copy round-trips: strip, signal, tab handler,
  `set_container`, strip rebuilt with the new selection.
- The other two strip capabilities write the document directly from the
  Animations copy: `_on_picker_visibility` (lines 440-450) sets
  `containers[index].visible`, and `_on_picker_reordered` (lines 452-455)
  calls `document.reorder_containers`. Both duplicate what the middle
  pane's strip already does (`container_workspace.py:113-114, 759-779`).
- The public accessor is `container_strip()` (lines 404-406).
- For a group, `_rebuild` shows "A group has no animation. Pick one of its
  containers above." (lines 739-747), where "above" is this strip.

## 3. How the two stay in sync today

One direction is direct, the other goes through the tab:

1. Middle pane to Animations: strip row or canvas click sets
   `ContainerWorkspace._selected_id`, emits `container_selected`, the tab's
   `_on_container_selected` stores `_selected_container_id` and calls
   `_animations_panel.set_container(id)`. The panel stores its own
   `_container_id`, runs `_sync_picker` (its strip highlights the row), and
   syncs or rebuilds its phase cards. This already works with no extra
   click.
2. Animations to middle pane: strip row click emits the panel's
   `container_selected`, the tab handler stores the id and calls
   `workspace.set_selected(id)`, which highlights the middle strip row and
   rebinds every other panel. The tab then calls `set_container` back on
   the animations panel, rebuilding its strip a second time.

Both panels also refresh from the shared `ThemeDocument` (`changed` and
`replaced` signals, `animation_panel.py:217-225`), and each keeps its own
fallback to the first container id when its id vanishes
(`animation_panel.py:248-251`, `container_workspace.py:163-165`, plus the
tab's at `theme_designer_tab.py:941-943`).

## 4. Conclusion

Yes, there are two separate widgets on screen today, even though AN3 wired
them to the same underlying id. The middle pane's `ContainerStrip`
(`container_workspace.py:108`) and the Animations tab's `ContainerStrip`
(`animation_panel.py:183`) are two instances of the same class, each with
its own rows, heading, visibility eyes and reorder drag, each keeping its
own selection copy (`ContainerWorkspace._selected_id` and
`AnimationPanel._container_id`), synchronized only by a signal round-trip
through the tab. The Font, Size and Color sections need no such copy: they
follow `set_selected_container` from the one tab-owned selection.

AN6 item 1 therefore deletes the Animations copy outright (widget, signal,
picker handlers and the `container_strip()` accessor), keeps the caption as
a plain heading that names the selected container, and lets
`AnimationPanel.set_container` / `set_group` remain the one-way follow the
tab already performs at `theme_designer_tab.py:1025` and `:1063`.
