# Theme Designer — Specification

> living document — update as design decisions are made

---

## 1. Two Modes

### Light (Quick Edit)
- **Trigger**: Right-click a theme card in the ThemesPanel
- **UI**: Floating popup panel, 1280×720 (720p), centered over the Presentation tab
- **Backdrop**: Semi-transparent overlay with blur, dimming the presentation behind it
- **Content**: Left column (properties) + Right column (single live preview)
- **Preview verse**: Psalm 100:4 KJV
- **"Edit in Full Designer" button** in the title bar — switches to the Full tab with the same theme loaded
- **Save/Reset** buttons persist to `themes/{name}.json`, hot-reload picks it up

### Full (Dedicated Tab)
- **Trigger**: "THEME DESIGNER" tab in the main tab bar
- **UI**: Three columns (Properties | Stage | Animations + JSON)
- **Stage**: one merged view — the real renderer with an editing layer on
  top. There is no separate Preview tab and no floor-plan editor (§1.1).
- **Sample content selector**: the Shortest / Medium / Longest / Freeform row
  under the Stage, unchanged.
- **Everything in Light** plus:
  - Display start / between-slide / end animations
  - Direct JSON editor with syntax highlighting
  - Import/Export JSON

### 1.1 The Stage

The Stage replaces the old Preview and Editor tabs. It is one `DisplayView`
page — the same HTML/CSS/JS as OBS — filling the centre column, with a
transparent interaction overlay (`ui/widgets/theme_designer/stage_view.py`).
The overlay paints editing aids only; it never paints content, never resolves
its own layout and never appears in the display or an export.

- **Mapping**: the renderer widget is sized to `canvas.width × zoom` by
  `canvas.height × zoom` device-independent pixels. `display.js` then scales
  the design canvas into that viewport by `min(w/cw, h/ch)`, which is exactly
  the overlay's zoom. Preview and editor cannot disagree about a position.
- **Geometry source**: `container_geometry.resolve_scene` — the same resolver
  both JS renderers mirror. One pass per frame; the overlay consumes it, it
  does not compute a second copy.
- **Zoom / Fit**: kept in the footer. Fit is the largest uniform scale that
  fits the viewport; zoom in/out steps by 1.25, and a zoom above the fit
  scrolls the Stage. The zoom floor is `DESIGNER_STAGE_MIN_SCALE`.
- **Minimum width**: `DESIGNER_PREVIEW_MIN_WIDTH` is 460 px, so at the
  smallest supported window the Stage keeps ~200 px of canvas beside its
  256 px bar.

#### Outlines, selection and handles (Prompt M)

Every boundary is the one resolved rect pushed to the Stage by `set_scene`, in
canvas coordinates and scaled by the Stage's shared zoom. The overlay never
computes its own geometry from text bounds, the mouse, or a saved rect.

| Aid | Where | Colour / size | Rule |
|---|---|---|---|
| Passive container | Every visible, unselected container | 1 px solid `#8A8A8A` @ 60%; 100% on hover | Hidden containers show no outline but still take part in layout |
| Passive group | Every unselected group | 1 px dashed `#22D3EE` @ 70%; 100% on hover | Outside the outermost member plus group padding |
| Selected container | Selected container only | 1.5 px solid `#8B5CF6` | Eight 8 px square handles, white fill, 1.5 px purple border, 16 px hit squares; 10 px purple move grip; current anchor a filled lighter-purple dot |
| Selected group | Selected group only | 1.5 px solid `#22D3EE` | Move grip and anchor only — no resize handles |
| Small box | Box under 24 px on either axis | — | Edge-midpoint handles hidden; corners and grip stay |

Hover: a container under the cursor wins; the enclosing group is hovered only
where no container is under it. Overlap: topmost by layer wins, ties by list
order; clicking the same spot again cycles to the next. Clicking empty canvas
clears everything. Selection changes geometry nowhere and write nothing.

- Stage selection and the sidebar's Container selector are the same value:
  one selection lives in `ThemeDesignerTab`, every panel follows it.

#### Drag and resize rules

- A move goes through `ThemeDocument.set_container_rect` →
  `container_geometry.apply_rect`, exactly like typing X/Y.
- **Canvas mode**: both axes move; `canvas.aligned` becomes `null` and the
  grid goes dormant.
- **Edge mode / ties**: the pointer is projected onto the tied axis and `d`
  is rewritten; perpendicular motion changes nothing. For a container tie the
  axis is `edge.axis`; for a canvas tie it is the pinned edge (left/right →
  x, top/bottom → y). This is the least surprising rule: the untied axis is
  already decided by the tie, so pretending to move it would show a frame the
  renderer cannot commit. The same rule applies to both tie targets.
- A single press inside a group's box selects the group; dragging then moves
  the whole cluster and makes the group the position driver. Double-clicking
  drills one level in, to a nested group or to a container with normal
  resize handles. Dragging a member after that rewrites that member's own `d`
  and leaves the group untouched.
- A resize writes `width`/`height`, clamped to the container's Min/Max. A
  left or top handle keeps the opposite edge fixed by keeping the origin in
  the rectangle handed to `apply_rect`.
- One press→release is one document revision (one undo step). Arrow keys stay
  a nudge per key press (1 px, or 10 px with Shift).
- Live frames: each mouse move emits `preview`, the workspace publishes the
  in-flight theme through `PreviewManager`, and the pane updates on the shared
  preview frame timer (`THEME_PREVIEW_FRAME_MS`, 16 ms). The final commit is
  the same rectangle as the last frame the Stage showed.

#### Tie ropes

- A container tie draws a quadratic, slightly sagging rope between its own
  anchor point and the target's `targetPoint`. A canvas tie draws a short
  rope from the anchor to the canvas edge. Both ends carry a small dot; a tie
  whose points coincide shows only the dots.
- Ropes use the resolved scene, redraw on every drag/resize frame, and never
  intercept clicks. Only the line and its two dots react to the pointer.
- Colour: muted slate; ropes owned by, or pointing at, the selected container
  are brighter. Groups are shown as thin outlines in a distinct editing colour,
  never as ropes.
- Hover (line or either dot) shows a fixed-size on-screen label at the rope's
  midpoint: `x · d 24 px` for a container tie, `left · d 24 px` for a canvas
  tie. The stored `d` and unit are shown, not the measured screen gap. A
  falling-back tie shows `Tie not applied: <reason>`. The label is clamped
  inside the Stage and is read-only; editing `d` from the rope is not part of
  this round.

#### The Stage bar (left of the animations pane)

- The **containers list** stays: it is the only place to add, duplicate,
  delete, reorder and toggle visibility. The sidebar's Container selector
  only picks and renames.
- The **text style** of the selected container is permanent here (today's
  Blocks → Text, mounted in `ThemePropertyEditor(text_only=True)`). Body's
  align/gap/padding are folded in under **Layout**, still stored at
  `blocks.body.*`. `type: none` shows the Prompt D note instead of controls;
  `type: verse` also shows the Verse numbers sub-style.
- **Geometry was removed**: Anchor/X/Y/Width/Height/Layer/Visible all live in
  the sidebar's Container page. Keeping the bar copy would give every value
  two editors.
- The sidebar has **Canvas** and **Container** pages only. The Blocks tab and
  its Body/Text sub-tabs are gone.

### Theme picker and external edits
- **Option text is the theme's `label`**; the option value is the ID (filename stem) and never changes when a label is edited. Missing label falls back to the prettified stem (`default_typewriter` → `Default Typewriter`).
- Duplicate labels are allowed; collisions append the ID in muted text (`Standard (default_2)`).
- Sort is case-insensitive A→Z by label, except entries with `sort_order`, which lead in ascending order (§9.1).
- `description`, when present, is a muted, single-line truncated second row (never wraps).
- The toolbar name field edits `label` inline. Each keystroke updates the picker from one in-memory store keyed by ID; selection is preserved by ID across re-sorts. An empty field shows the fallback in the picker but stays empty in the field and is not written to disk.
- The themes folder is watched (250 ms debounce). Files added, removed or edited outside the app refresh the picker without a restart. The app's own saves are ignored by content hash.
  - Open theme with unsaved edits: the in-editor edits win until the operator chooses **Reload** or **Keep editing** in the notice bar.
  - Invalid JSON: the last good version stays loaded, with a warning dot and tooltip on that option.
  - Deleting the selected theme: falls back to `default` and the notice says unsaved edits were discarded.

---

## 2. Container System

Every visual element lives inside its own **container** (a `div` in the display HTML). Containers are the unit of layout — they hold position, dimensions, and background independently.

### Schema v2 Array Containers
In Theme Schema v2 (`schema_version: 2`, see `docs/theme_schema_v2.md`), `containers` is an ordered array of container objects:
```json
"containers": [
  {
    "id": "main",
    "layer": 10,
    "visible": true,
    "position": { "anchor": "top_left", "x": 60, "y": 40 },
    "width": 1800,
    "height": 1000,
    "blocks": { ... }
  }
]
```
The Theme Designer edits every container through the Stage and the sidebar's
Container page, and preserves the full array and all unknown keys.

### Round-Trip Guarantees
The Theme Designer guarantees lossless editing of v2 themes:
- Unknown, advanced, or unsupported keys (such as `layer`, secondary containers, `canvas.fit`, shared references, and custom animation keyframes) are preserved across load → edit → save cycles.
- When saving, `_merge_v2_designer_save` merges GUI edits into the active container while leaving secondary containers and shared bindings untouched.

### What the Designer Cannot Edit Yet (superseded)
The list that used to live here is out of date: multi-container authoring,
layer reordering, shared-reference selection, custom keyframes and semantic
anchors are all editable now. **§10 is the authoritative per-key coverage
matrix**; do not maintain a second hand-written list here.

### Container Properties
Each container has:
- A **type** — what it shows: Verse, Reference, Translation, Custom or None
  (see below)
- Position (x, y offsets from canvas anchor, or a tie)
- Dimensions (width, height — **fixed, never flex**)
- Container background (the full rectangle, square corners) and border fill
  (inside the border shape), border, border padding, border-radius,
  backdrop-filter, box-shadow
- One text style (`blocks.text`) and the layout of that text (`blocks.body`)
- For a group root, an optional shared background across the group

### Content types (round 7)

A container carries exactly **one** passenger. The Type row sits under
IDENTITY, directly below Container + Rename, as one small pill group with all
five options visible at once — no dropdown, no popover:

| Pill | Container shows | Extra rows beneath |
|---|---|---|
| **Verse** | the verse text | *Verse numbers* switch (default on) |
| **Reference** | the citation line | — |
| **Translation** | the translation name | — |
| **Custom** | one named operator text slot | *Slot* text field (default `custom`) |
| **None** | nothing (a pad or a frame) | a note: *This container shows no text.* |

- Choosing a type writes `containers[i].type` as **one** document revision. It
  never touches the text style or the position, so switching to None and back
  restores everything.
- Content is never chosen by container id; two containers may share a type and
  then show the same text.
- At **None** the Text tab keeps its stored values but replaces the controls
  with the note, because they would change nothing.
- The verse number is a sub-style of the verse text: the *Verse numbers* switch
  turns it on or off, and the Text tab's **Verse number** group holds its size,
  weight, opacity, colour, vertical align, mode and spacing
  (`blocks.text.verse_num`).
- A member of a shared-background group shows `Background comes from <root>`
  instead of Fill/Border/Effects controls that would paint nothing.
- Custom slots: the payload carries `slots: {custom, custom_2, …}`. Nothing in
  the operator UI changed; the slides tab sends its line as `custom` and the
  presentation tab sends the verse as `custom` and the citation as `custom_2`.
  Two custom containers pointing at different slots show different texts.

The Container page arranges these in tiers — group headings, parameter rows,
and subparameters tucked under the parameter they refine. The rules, the
finished layout and the old → new label map are in
`docs/PANEL_ORGANIZATION.md`; any change to the page's structure belongs there
first.

### Transform Controls
Containers are directly manipulable in the preview viewport:

| Control | Location | Behavior |
|---------|----------|----------|
| Corner handles | 4 corners | Resize (width + height simultaneously) |
| Edge mid-points | 4 edges | Resize single axis (width or height) |
| Center handle | Center of container | Move (drag to reposition) |

All transform controls appear when a container is **selected/focused**.

Prompt M fixes the editing aids in one table (screen pixels, never part of the
theme or export):

| Aid | Colour | Size | Hit area | Notes |
|---|---|---|---|---|
| Passive container | `#8A8A8A` 60% (100% hover) | 1 px solid | — | Hidden: no outline; still in layout |
| Passive group | `#22D3EE` 70% (100% hover) | 1 px dashed | — | Outside the member union plus padding |
| Selected container | `#8B5CF6` | 1.5 px box; 8 px square handles; 10 px grip | 16 px per handle | Anchor dot lighter purple |
| Selected group | `#22D3EE` | 1.5 px box; 10 px grip | — | No resize handles, ever |

Under 24 px the four edge-midpoint handles are hidden. All aids read the same
resolved rect as the renderer, in the Stage's shared canvas-to-screen
transform; they are pixel-snapped and constant-width at any zoom or DPR.


**Value editing**: Every property editable via numeric inputs in the properties panel. Changes sync bidirectionally with the visual controls.

### Numeric Field Contract

Every numeric control in the Designer — Canvas, Container, the Stage bar's text panel and the animation forms — is the same `ui.theme_kit.NumberField` widget. It never carries its own range: bounds and steps come from `core/theme_schema.py`.

**Ranges.** `schema.FIELD_LIMITS` holds `(minimum, maximum, step)` per unit for canvas-independent parameters (`layer`, `border_radius`, `opacity`, `size`, `weight`, `line_height`, letter/word spacing, block padding and margins, the border/shadow layer editors). Canvas-dependent lengths are computed from the live canvas instead: `schema.size_limits(total)` gives `px: 0…canvas` and `%: 0…100`, `schema.offset_limits(total)` gives `px: −10000…10000` and `%: −100…100`. Changing the canvas dimensions re-applies those bounds to the open fields.

**Interaction rules.**
- Dragging stops exactly at the bound — no wrap, no overshoot.
- Typed or pasted values clamp when committed (Enter or focus loss), never mid-keystroke.
- Arrow keys, wheel and Shift/Alt coarse/fine steps all clamp the same way.
- Hitting a bound tints the field border for a moment; the tooltip always states the active range in the active unit.
- `min_width`/`min_height` and their `max_*` siblings bound each other, but the
  bound moves instead of the field being clamped: raising Min above Max raises
  Max, lowering Max below Min lowers Min. Width/Height clamp between them only
  on their own edit, and only same-unit values are compared (a `%`, `auto` or
  unset bound is skipped). Clearing the max (nullable) releases that
  constraint. There is no dynamic-bound provider here — a provider clamps the
  field being edited, which cannot express "raising Min raises Max".
- Switching px ↔ % converts through the canvas so the rendered size is unchanged, then clamps. A `0px` ↔ `0%` switch renders identically and does not mark the theme dirty.

**Units.** A parameter with one authored mode shows its unit as plain, non-interactive text where a dropdown would sit (no chevron, no hover state). A dropdown appears only when there is a real choice — `px`/`%` for lengths, `px`/`em` for typography, or a keyword such as `auto` alongside real units.

**Loading.** A stored value outside the current bounds is displayed as authored: loading never clamps, never rewrites the document and never sets the dirty flag. The first user edit applies the bound.

### Container Capabilities by Element

Not every element needs full container treatment. Some are content-only (position follows parent flow), others are fully transformable.

| Element | Move | Resize | Notes |
|---------|------|--------|-------|
| **Container** (outer wrapper) | Yes | Yes | The main box. Controls overall theme shape. |
| **Scripture Text** | Yes | Yes | Full transform. Text inside respects container bounds. |
| **Reference** | Yes | Yes | Full transform. Independent positioning. |
| **Translation** | Yes | No | Can be moved (e.g., reposition relative to reference), but not resized — it's just a label. |
| **Verse Number** | No | No | Follows parent flow (inside Scripture Text container). Only font/color edits. |

> **Decision**: Nerf verse number container. It's inline with the text, no independent positioning needed.

---

## 3. Element Focus System

When the user clicks an element's row in the properties panel (or clicks the container in the preview):

1. **Focused element** gets a blue left-border accent, full opacity
2. **All other elements** grey out (opacity ~0.35)
3. **Property sections** for unfocused elements collapse/hide
4. **Transform controls** in the preview show only for the focused element's container
5. Clicking another element switches focus
6. Clicking empty space in the preview deselects all (no focus)

This creates a clear "edit mode" per element without visual clutter.

---

## 4. Auto-Resize Text Toggle

Each text element (Scripture Text, Reference) has an **Auto Fit** toggle:

### When ON (default)
- Text font-size is dynamically calculated to fill the container
- Uses the existing `autoFitText()` binary search between `min_size` and `max_size`
- Container dimensions are the constraint; text scales to fit

### When OFF
- Text uses the manually set `font-size`
- **Text that overflows the container is clipped** — disappears behind the container boundary
- Container dimensions **never flex** to accommodate text
- The overflow is hidden, not scrolled — this is a display overlay, not a document

### Implementation
```css
/* Container always clips */
.container {
    overflow: hidden;
    /* width/height are fixed — never auto */
}

/* When auto-fit is OFF, text has explicit size and may overflow */
.container.auto-fit-off .verse-text {
    font-size: var(--rc-text-size);  /* user-set, fixed */
    overflow: hidden;
}
```

---

## 5. Theme JSON Schema (Current)

All 37 CSS custom properties map 1:1 to JSON keys:

```
{
  name, label, description, author,

  container: {
    background, border, border_radius, box_shadow, backdrop_filter,
    padding, max_width, min_width, width, height,
    display, flex_direction, justify_content, align_items
  },

  body: {
    vertical_align, padding_bottom
  },

  text: {
    color, font_family, size, min_size, max_size, weight,
    line_height, text_shadow, letter_spacing, margin_bottom
  },

  reference: {
    color, font_family, size, weight, text_transform, letter_spacing
  },

  translation: {
    color, margin_left
  },

  verse_num: {
    color, font_family
  }
}
```

### Container shape (current, round 7)
```json
{
  "containers": [
    { "id": "verse", "type": "verse", "width": "1200px", "height": "400px",
      "position": {"mode": "canvas", "anchor": "center",
                   "canvas": {"aligned": "center", "anchor": "center",
                              "x": 960, "y": 486}},
      "blocks": {"text": {"size": 76}, "body": {"valign": "center"}} },
    { "id": "reference", "type": "reference", "width": "600px", "height": "80px",
      "position": {"mode": "edge", "anchor": "top",
                   "edge": {"anchor": "top", "edge": "top", "d": 16,
                            "unit": "px", "target": "verse",
                            "targetPoint": "bottom", "axis": "y"}} },
    { "id": "translation", "type": "translation", "width": "600px", "height": "50px" }
  ],
  "groups": {"verse": {"positionDriver": "trunk"}}
}
```
Reference and translation are ordinary containers now: no `position: below_verse`
or `right_of_reference`, just ties.

### New keys for animations
```json
{
  "animations": {
    "display_enter": { "type": "fade_up", "duration_ms": 600, "easing": "ease-out" },
    "between_slides": { "out_type": "fade_down", "in_type": "fade_up", "duration_ms": 400, "easing": "ease-in-out" },
    "display_exit": { "type": "fade_down", "duration_ms": 400, "easing": "ease-out" }
  }
}
```

---

## 6. Preview Verses (Hardcoded)

These are embedded directly in the designer widgets, not fetched from the Bible database.
All KJV. Viewports match Live/Preview screen definition (16:9, 320–840px width).

Every content type has sample text, so the preview shows what each container of
a theme actually shows: the verse (with its verse number), the reference
(`PSALM 100:4`), the translation (`KJV`), and two named slots
(`slots.custom`, `slots.custom_2`) for custom containers. A theme with a
`translation` container previews `KJV` instead of an empty box.

| Position | Verse | KJV Text |
|----------|-------|----------|
| Light popup | Psalm 100:4 | "Enter his gates with thanksgiving, and into his courts with praise." |
| Full top | Matthew 3:11 | "I indeed baptize you with water unto repentance..." |
| Full bottom-left | John 11:35 | "Jesus wept." |
| Full bottom-right | Esther 8:9 | (full text — longest verse) |

---

## 7. Data Flow (Staged Save)

```
User edits property in designer
    ↓
ThemePropertiesPanel._collect_theme() builds in-memory dict
    ↓
theme_changed(dict) signal emitted
    ↓
Designer holds _working_theme (deep copy)
    ↓
Preview.apply_theme(_working_theme) — live preview updates
    ↓
User clicks Save
    ↓
core.theme_loader.save_theme(name, _working_theme) → writes themes/{name}.json
    ↓
theme_loader._check_for_changes() detects mtime change
    ↓
Hot-reloads into _cache
    ↓
Next get_theme() call returns updated dict
```

---

## 8. Files

### New files
- `ui/tabs/theme_designer_tab.py` — Full Theme Designer tab (three-column layout)
- `ui/widgets/theme_quick_editor.py` — Light popup panel (1280×720, right-click on theme card)
- `ui/widgets/theme_preview.py` — Reusable preview widget (DisplayView + AspectRatioWidget, 16:9)
- `ui/widgets/theme_properties_panel.py` — Shared property editors (element tree, color/font/weight inputs)
- `ui/widgets/theme_animations_panel.py` — Animation cards (Display Enter, Between Slides, Display Exit)

### Modified files
- `core/theme_loader.py` — Added `save_theme()` and `create_theme()` functions
- `ui/main_window.py` — Replaced `_init_theme_designer` stub with real ThemeDesignerTab, added `_open_theme_quick_editor`
- `ui/panels/themes_panel.py` — Added `contextMenuEvent` to `ThemeCard`, `theme_edit_requested` signal chain
- `ui/panels/queue_panel.py` — Bridged `theme_edit_requested` signal from ThemesPanel
- `display/display.js` — Added animation CSS injection, keyframe definitions, enter/cycle/exit animation support

---

## 9. Property coverage matrix (M1-01)

**As of 11 November 2026.** One row per key in
`docs/theme_file_reference.md`. This matrix is the single source of truth for
what the Designer can do; when a control is added, update its row in the same
change.

Status key:

- **editable** — a dedicated Designer control reads and writes the key today.
  The note says where; “container 0 only” or “split only” means the control is
  partial, not that the key is uneditable everywhere.
- **needs control** — operator-facing, but no dedicated control exists; it is
  reachable only by editing the JSON pane, and should get a control.
- **preserve-only** — must survive load → edit → save, but is not a
  Designer-editable design property (identity, authoring metadata handled
  elsewhere, legacy shapes, or shared-file entries).
- **raw** — intentionally JSON-only; a dedicated control is not planned for
  v1 of the revamp.

### 9.1 Top level

| Key | Status | Where / note |
|---|---|---|
| `schema_version` | preserve-only | Loader/migration owns it; Save writes the raw value. |
| `name` | preserve-only | Theme identity is the filename stem; Save writes the selected theme name. |
| `label` | editable | Toolbar name field (inline, styled as a heading). Typing updates the picker per keystroke and the file on Save. Empty stays empty in the field, shows the prettified ID in pickers, and is not written to disk. Duplicate labels are allowed. |
| `description` | raw | Toolbar shows it; pickers render it as a muted second line. Authoring metadata otherwise. |
| `author` | raw | Authoring metadata. |
| `kind` | preserve-only | Folder is authoritative; changing it is a file move, not a property edit. |
| `canvas` | editable | Canvas page. |
| `containers` | editable | Workspace + Container/Blocks pages; add, duplicate, delete, reorder. |
| `animations` | raw | Library management (add/rename/delete definitions) is JSON-only. Definition fields reached from a container-0 slot are covered in §9.4. |
| `slide` | editable | Only `show_title`; freeform themes expose it on the Canvas page. |
| `sort_order` | preserve-only | Authoring-only ordering hint; read from the raw document, dropped from the resolved theme. Not exposed in the UI. |
| unknown top-level keys | preserve-only | Raw round-trip; the resolved theme drops them with a note. |

### 9.2 `slide`

| Key | Status | Where / note |
|---|---|---|
| `show_title` | editable | Canvas page, Freeform slide section; defaults on when absent and is only written after an operator toggle. |

### 9.3 Canvas

| Key | Status | Where / note |
|---|---|---|
| `width` | editable | Canvas page, number field. |
| `height` | editable | Canvas page, number field. |
| `background` | editable | Canvas page, paint field (colour, gradient, palette token, transparent). |
| `fit` | editable | Canvas page, segmented chips (`contain` / `none`). |

### 9.4 Animation library (`animations`)

| Key | Status | Where / note |
|---|---|---|
| `animations.<name>` (map entry) | raw | Creating, renaming, reordering or deleting a definition is JSON-only. |
| `animations.<name>.type` | raw | Changing an existing definition's type is library surgery; JSON-only. |
| `animations.<name>.label` | raw | Designer-facing label; no field. |
| `animations.<name>.duration_ms` | needs control | The phase-card rows write slot overrides, and `ParamForm` excludes `CARD_OWNED_PARAMS`; a named definition's own duration is JSON-only. |
| `animations.<name>.delay_ms` | needs control | Same as duration. |
| `animations.<name>.easing` | needs control | Same as duration. |
| `animations.<name>.origin` | needs control | Same as duration. |
| `animations.<name>.keyframes` | editable | Timeline, for a local `custom` definition reached from a slot. Preset keyframes are not authorable. |
| `animations.<name>.reveal` | editable | `ParamForm` for a typewriter definition reached from a slot. |
| `animations.<name>.cursor` | editable | `ParamForm` for a typewriter definition reached from a slot; `"none"`/`"default"` and the object form. |
| `animations.<name>.keyframes[].at` | editable | Timeline frame row. |
| `animations.<name>.keyframes[].opacity` | editable | Timeline frame row. |
| `animations.<name>.keyframes[].translate_x` | editable | Timeline frame row. |
| `animations.<name>.keyframes[].translate_y` | editable | Timeline frame row. |
| `animations.<name>.keyframes[].scale` | editable | Timeline frame row. |
| `animations.<name>.keyframes[].rotate` | editable | Timeline frame row. |
| `animations.<name>.keyframes[].blur` | editable | Timeline frame row. |
| `animations.<name>.cursor.char` | editable | `ParamForm` cursor group. |
| `animations.<name>.cursor.color` | editable | `ParamForm` cursor group. |
| `animations.<name>.cursor.blink_ms` | editable | `ParamForm` cursor group. |
| `animations.<name>.cursor.hide_after_ms` | editable | `ParamForm` cursor group. |
| unreferenced `animations.*` | preserve-only | Not present in the resolved theme; raw Save keeps them. |

### 9.5 Animation assignments

| Key | Status | Where / note |
|---|---|---|
| `animation` (container/block) | editable | Full four-phase control on `containers[0]` only. |
| `animation.entry` | editable | Entry card, container 0; also `split.first/rest` entry cards. Other containers, body and blocks need a control. |
| `animation.transition` | editable | Transition cards, container 0. |
| `animation.transition.in` | editable | Transition-in card, container 0; also `split.first/rest`. |
| `animation.transition.out` | editable | Transition-out card, container 0. |
| `animation.out` | editable | Exit card, container 0. |
| `animation` on `containers[1..]` | needs control | `AnimationPanel` hardcodes `containers[0]`. |
| `blocks.body.animation` | needs control | No body animation UI (and `split` is invalid there). |
| `blocks.<text\|reference\|title\|translation>.animation` (non-split phases) | needs control | Only `split` is exposed; entry/out/transition slots for blocks have no UI. |
| `animation` slot: name string | editable | Phase-card selector. |
| `animation` slot: `{"use": name, ...}` | editable | Phase-card selector plus the four override rows. |
| `animation` slot: inline definition | editable | Phase-card inline type picker plus `ParamForm`. |
| slot override `duration_ms` | editable | Phase-card Duration row (writes an override on the slot). |
| slot override `delay_ms` | editable | Phase-card Delay row. |
| slot override `easing` | editable | Phase-card Easing row. |
| slot override `origin` | editable | Phase-card Origin row. |

### 9.6 `split`

| Key | Status | Where / note |
|---|---|---|
| `split` | editable | Split editor on the Blocks page for `text`, `reference`/`title`, `translation`. |
| `split.by` | editable | Split editor, Line/Word chips. |
| `split.stagger_ms` | editable | Split editor, number field. |
| `split.first` | editable | Split editor, first-unit entry and transition-in cards. |
| `split.rest` | editable | Split editor, rest-unit entry and transition-in cards. |
| `split.look` | editable | Split editor, Look sections. |
| `split.look.first` | editable | Split editor, Look · first. |
| `split.look.rest` | editable | Split editor, Look · rest. |
| `look.*.color` | editable | Split editor look row. |
| `look.*.weight` | editable | Split editor look row. |
| `look.*.font_style` | editable | Split editor look row (Italic). |
| `look.*.text_decoration` | editable | Split editor look row. |
| `look.*.opacity` | editable | Split editor look row. |
| `look.*.letter_spacing` | editable | Split editor look row. |

### 9.7 Containers

The Container page is organized in tiers (headings, parameters, nested
subparameters); `docs/PANEL_ORGANIZATION.md` holds the layout, the old → new
label map and the rules. Rows below name the heading and the nesting.

A control that still changes the render is never disabled
(`docs/PANEL_ORGANIZATION.md` §3, decision 6): `Border = none` removes the
outline stroke only, so Fill, Pad, Radius and Border shadow stay editable.

| Key | Status | Where / note |
|---|---|---|
| `id` | editable | The container's one name, renamed through the selector's **Rename** action (validated `^[a-z][a-z0-9_-]{0,31}$`, trimmed, unique; a refusal shows its reason inline). A rename rewrites every reference in one atomic revision. New containers derive it from the typed name. |
| `label` | preserve-only | No row. The stored field keeps its value (the canvas badge reads it) and follows a rename only when it was empty or equal to the old id. |
| `kind` | preserve-only | Authoring metadata; the renderer does not filter by it, so the control is hidden and the value is kept. Never reused for the content type. |
| `type` | editable | IDENTITY ▸ **Type**, five pills (Verse / Reference / Translation / Custom / None). One revision per change; style and position untouched. Default `none`. |
| `slot` | editable | IDENTITY ▸ Type ▸ **Slot**, only for `custom`. Text field, 1–32 characters `[A-Za-z0-9_-]`. Two containers sharing a slot share text. |
| `show_verse_numbers` | editable | IDENTITY ▸ Type ▸ **Verse numbers**, only for `verse`. Default on. The look is on the Text tab (Verse number group). |
| `group_background` | editable | Position ▸ **Share background across group**, only on a group root. Default off; stored even with no members. The group mat keeps using the root's own paint fields. |
| `group_padding` / `group_padding_px` | editable | Position ▸ Share background ▸ **Padding** switch and px field (0–200, default 24). The expanded box is the one the driver places. |
| `layer` | editable | Container page and workspace. |
| `visible` | editable | Container page and workspace. |
| `position` | editable | Container page, **Position** heading: mode switch, tie target / target point / direction, 3×3 align grid, nine-point Canvas point, pin X/Y; plus the workspace anchor + X/Y fields and the canvas drag/resize. Prompt O removes the container-page group section and the Canvas-mode Point dropdown. See §9.7.1–9.7.2. |
| `width` | editable | Workspace geometry field, canvas resize, and Container page (Size ▸ Width). |
| `height` | editable | Workspace geometry field, canvas resize, and Container page (Size ▸ Height). |
| `min_width` | editable | Container page, Size ▸ Width ▸ Min (subparameter). |
| `max_width` | editable | Container page, Size ▸ Width ▸ Max (subparameter), nullable. |
| `min_height` | editable | Container page, Size ▸ Height ▸ Min (subparameter). |
| `max_height` | editable | Container page, Size ▸ Height ▸ Max (subparameter), nullable. |
| `container_background` | editable | Container page, Fill heading, paint field. Fills the whole assigned rectangle with square corners, painted under the border fill. |
| `background` | editable | Container page, Border ▸ Fill (subparameter, always live). Painted inside the border shape, following `border_radius` and `border_padding`; `Border = none` removes only the outline stroke. |
| `border` | editable | Container page, Border heading, border editor (none / structured / shared reference). |
| `border_padding` | editable | Container page, Border ▸ Pad (subparameter, always live), px length 0–400 (default 0). Gap between the container edge and the border's outer edge; never changes the container's size. |
| `border_radius` | editable | Container page, Border ▸ Radius (Tier-3 subparameter after Pad), nullable length; wins over `border.radius`. Rounds the border shape only, never the container rectangle. The only radius control in the designer. |
| `box_shadow` | editable | Container page, Effects ▸ Shadow (layers, shared reference), the shadow of the container rectangle. Hidden (value kept) while `container_background` has no paint. |
| `border_shadow` | editable | Container page, Border ▸ Border shadow (layers, shared reference), the shadow of the border layer's shape: it follows Pad and Radius and paints on the canvas, outside the container, so `overflow: hidden` cannot clip it. Hidden (value kept) while `container_background` paints. Default `none`. |
| `backdrop_filter` | editable | Container page, Effects ▸ Backdrop: a blur radius in px (0–60). Any other function already stored (`saturate`, `brightness`, …) is preserved verbatim; clearing the blur keeps them, and "None" writes `none`. Tooltip: *Blurs whatever is behind this container. Needs a semi-transparent fill to be visible.* |
| `opacity` | editable | Container page. |
| `overflow` | editable | Container page, chips. |
| `animation` | editable | Container 0 only; see §9.5. |
| `blocks` | editable | Blocks page. |
| legacy `padding` / `display` / `flex_direction` / `justify_content` / `align_items` | preserve-only | Not v2 parameters; the editor never writes them and the validator ignores them. |
| `position.mode` | editable | `canvas` or `edge`; only the active payload drives rendering. |
| `position.canvas` | editable | `{aligned, anchor, x, y, offsets?}` — the canvas anchor plus signed offsets to the box's own point. Without `offsets`, an aligned payload keeps the round-4 meaning. |
| `position.edge` | editable | `{anchor, edge, d, unit, target}` plus the tie keys `targetPoint`/`axis` — one axis is a distance in from a canvas edge or from a target container, the other follows the anchor. A container `target` is a tie (§9.7.2). An old `groupAlign` key is ignored on load and dropped. |
| legacy container `x` / `y` | preserve-only | v1 shape; migration moves them into `position`. |

### 9.7.1 The Position heading (rounds 4–6)

The heading sits between Size and Fill and holds one pin per container:

| Row | Control | Rule |
|---|---|---|
| Mode | `SegmentedToggle` Canvas / Edge, full width | Only the active mode's rows are shown. The other payload stays in the file. |
| Tie to | compact dropdown Canvas / another container's id, full width | Edge mode with more than one container. A container id makes this a **tie** (§9.7.2). A target that would close a loop is listed but not selectable, with its reason on the row. |
| Align | 3×3 `AnchorPicker` (no Fill row), inline | **Canvas mode (Prompt O):** clicking a cell sets `canvas.aligned`, sets `canvas.anchor` to the **same** matching point and zeroes `canvas.x/y`. There is no separate Canvas-mode Point dropdown. Re-clicking zeroes the offsets again. The grid is **dormant** (no selection) whenever `aligned` is null. |
| Point | compact dropdown of the nine points, full width | **Edge mode only.** The container point `edge.anchor`. On a tie it reads **My point**. Order: Top left, Top center, Top right, Middle left, Center, Middle right, Bottom left, Bottom center, Bottom right. |
| Canvas point | compact dropdown of the nine points, full width | **Edge mode with a canvas target only (Prompt O).** Replaces the old four-way Edge control. Same nine-item order; `edge.canvasPoint`. |
| X / Y | two number fields, inline | Canvas mode: signed **offsets** from the canvas anchor (`canvas.offsets`); positive points inward from an edge anchor and right/down from a middle anchor. Edge + canvas target: `edge.x`/`edge.y`. Bounds −10000–10000, clamped on type/spin/drag/paste/load, no popup. |
| Target point | compact dropdown of the nine points, full width | Tie only. Which point of the **target** the tie attaches to. |



A dangling tie (missing target, or a loop) shows a one-line note under Mode —
*Tie not applied: …* — and the container paints its canvas fallback. The note is
read-only text with no row chrome, and the file is not rewritten to repair it.

Rules the panel follows:

- **Linking.** A grid click is the only thing that sets `aligned`. In Canvas mode it sets `canvas.anchor` to the same point. Editing X or Y edits the offset and keeps the point. Dragging/resizing on the Stage rewrites only the offsets and never moves the grid or point. A pre-Prompt-N aligned payload adopts `offsets: true` at zero on the first such edit, so nothing jumps.
- **Mode switch.** No teleport: Canvas → Edge seeds a nine-point payload (`canvasPoint: top_left`, `x`/`y` = the current pin) so the rectangle is unchanged; Edge → Canvas rewrites the pin as an offset from the retained canvas anchor. The old four-edge keys are dropped, never left stale. **Prompt O: a container edit never changes group state or `positionDriver`.**
- **Tie seeding.** Canvas → container keeps the box's point as both `anchor` and `targetPoint`, uses `axis: x`, and sets `d` to the gap between the two so the box does not jump along x. Container → Canvas keeps the whole `edge` payload, including `targetPoint` and `axis`, so pointing it back at a container restores the tie.
- **One edit, one change.** Every edit — including the mode switch and the tie target — writes one path, so the document advances one revision and emits one change.
- **Legacy.** A container with no payload shows its current rectangle as a top-left pin; the first edit stores the model. Nothing is written on load.
- The resolver is `container_geometry.resolve_scene` (Python) and `_resolveScene` in both JS renderers; the panel only seeds and displays it.

### 9.7.2 Ties and groups (rounds 5–6)

A tie is an `edge` payload whose `target` is another container's id. It keeps
this box's size and takes its origin from the target's rendered rectangle:
`d` (px, or a percent of the target's width/height) is a signed shift along
`axis`, applied on top of the target's `targetPoint` and this box's own point.
`d` may be negative, and nothing is clamped.

Every valid tie joins its target's group: a group is the trunk (the container
with no valid tie) plus its whole subtree. Groups are derived from the tie tree;
only their style is stored under top-level `groups.<trunkId>`. Every node with
a branch gets a group, so a branch's own subtree has a smaller nested group.
Resolution lays each member out relative to the trunk at `(0, 0)`, then places the union box by
the **driver's** position and moves every member by its local offset. The gap
and the order inside the box survive a member resize. The full rule set is in
`docs/theme_file_reference.md` §5.1.2 and §5.7.

The group panel has Identity (editable name; rename rewrites every reference
including the `groups` key), Visible, Layer, Opacity, Fill, Border, Effects and
optional Padding. It has no Size and no text properties. Paint order is outer
group, then inner group, then each member's fill, border and text.

### 9.7.3 Canvas anchor + signed offsets (Prompt N)

The Align grid holds the **canvas anchor** (where on the canvas the tie lands)
and the Point control holds the **container point** (which point of the box is
tied). Between them sit signed X/Y offsets: `pin = canvas_anchor + sign·offset`.

- Nine canvas anchors, row-major: `top_left`, `top`, `top_right`, `left`,
  `center`, `right`, `bottom_left`, `bottom`, `bottom_right`.
- Nine container points, same names. The Point control is the same existing
  dropdown — no second control is added.
- Sign: `+x` points inward/right (`−x` when the anchor is on the right edge);
  `+y` points inward/down (`−y` when the anchor is on the bottom edge). Middle
  anchors use the plain `+x`/`+y` direction. The caption is `Offset x` /
  `Offset y` only when the rows have width for it.
- `canvas.offsets: true` marks the new semantics. Without it, an `aligned`
  payload keeps the pre-Prompt-N meaning (pin exactly on the canvas point,
  X/Y ignored), so old files still render identically. No `schema_version`
  bump: every old payload remains valid.

Checklist (ticked in the Prompt N report):

- [x] Named files/functions/docs confirmed first; no parallel copies created.
- [x] Align grid = nine canvas anchors; Point = the same nine container points.
- [x] Signed offsets resolve `pin = anchor + sign·offset`; caption only if it fits.
- [x] Pin never moves on auto-size/text/font/wrap/content-type/window resize.
- [x] Canvas resize keeps the same offset from the anchor.
- [x] Dragging edits X/Y offsets only, never the anchor or the point.
- [x] Container ties, cycle checks, and Prompt K/L group behavior unchanged.
- [x] Old files load unchanged; four-point values map to the nearest nine-point.
- [x] Both JS mirrors byte-identical and match the Python resolver exactly.
- [x] Every number box clamps on typing, spin, drag, paste and load.
- [x] Out-of-range loaded values clamp on load; file not rewritten until save.
- [x] No popup/tooltip appears during a real drag; hover tooltips still work.
- [x] Drag p95 within the Prompt M 16 ms budget; before/after in `PERF_LOG.md`.
- [x] Resolver table test + real-mouse interaction test (fails on old code).
- [x] `theme_file_reference.md`, this spec and `PANEL_ORGANIZATION.md` updated.

Old → new mapping (no `schema_version` bump; `schema_version` stays 2):

| Old value | New equivalent | Visual effect |
|---|---|---|
| `canvas.aligned` = any of the nine names, no `offsets` | same name in `aligned`, no `offsets`; `x`/`y` ignored | identical: pin still sits exactly on that canvas point |
| `canvas.anchor` = any of the nine names | unchanged in `anchor` (the container point) | identical |
| stale `x`/`y` beside an old `aligned` | ignored until the first offset/point/drag edit; then `offsets: true` with zero offsets | pin does not jump on conversion |
| v1 legacy corner (`top_left` / `top_right` / `bottom_left` / `bottom_right`) | existing `core/theme_migrate.py` already maps the name to that nine-point corner and keeps absolute `x`/`y` | unchanged; the neutral nine-point names (`top`, `left`, `center`, …) are new choices, not renames |

No other migration code was added: older payloads remain valid and are never
rewritten on load.

### 9.7.4 Canvas pin, Edge target and group placement (Prompt O)

*Numbering note: Prompt N already owns §9.7.3; Prompt O's finding and checklist
live here, immediately after it.*

**What existed before this change (confirmed by reading the code).**

- Canvas mode stored `position.canvas = {aligned, anchor, x, y, offsets?}`.
  The Align grid wrote `canvas.aligned` (the canvas point); the separate
  **Point** dropdown wrote `canvas.anchor` (the container point). The resolver
  placed `origin = canvas_point − container_point·size` (`resolve_origin` in
  `ui/widgets/theme_designer/container_geometry.py`, mirrored by
  `_modelPosition` in `display/display.js` and the byte-identical block in
  `ui/widgets/display_view.py`).
- Edge mode stored `position.edge = {anchor, edge, d, unit, target,
  targetPoint?, axis?}`. With a canvas target it read one of four edges
  (`top`/`bottom`/`left`/`right`) and one distance `d`; the other axis followed
  the anchor's own fraction. `POSITION_EDGES` in `core/theme_schema.py` accepted
  only those four names.
- A group is derived from ties (`group_tree`). Its style lives at
  `groups.<trunk>` (`position`, `positionDriver`, `padding`, `fill`, …). The
  shared background lived on the **trunk container** (`group_background`,
  `group_padding`, `group_padding_px`) and its controls sat in the container
  Position section.
- Group placement had two drivers: `positionDriver: "trunk"` (default) made
  `resolve_scene` call `resolve_origin(trunk.position, group_box_width,
  group_box_height)`, i.e. the trunk's pin placed the **group's bounding box**;
  `positionDriver: "group"` placed the box from `groups.<trunk>.position`.
  Editing the trunk while the group drove flipped the driver to `"trunk"` in
  `_write_position`.

**Why the task-2 bug happened.** With the default `"trunk"` driver,
`resolve_scene.group_origin` fed the *group box* dimensions to the trunk's
position resolver. `Align = centre` therefore centred the group's bounding box,
not the trunk's own box. A trunk whose branches hang off one side appeared
off-centre even though the operator had asked for the trunk to be centred. The
same conflation made a container drag write a position that moved the whole
group.

**The fix direction.** A container's position places that container's own box.
A group's box is the union derived from the trunk's resolved box plus the
members' ties, so it is never positioned by a container edit. The Group tab's
position is a view onto that derived box; editing it translates the trunk. The
`positionDriver` switch becomes redundant and is proposed for removal (kept in
the file, ignored on load, until approved).

**Checklist (ticked in the Prompt O report).**

- [x] Named files/functions/docs confirmed first; no parallel copies created.
- [x] Canvas-mode Point dropdown removed; the Align grid alone sets both the
      canvas point and the matching container point for all nine.
- [x] Canvas offsets keep the Prompt N sign convention.
- [x] Canvas pin never moves on resize.
- [x] Old Canvas files with Point ≠ Align render identically; the old point is
      kept until an Align edit, which switches with no jump.
- [x] A container position edit positions only that container.
- [x] Branches follow their ties after the edit.
- [x] The group box is derived and is never positioned by a container edit.
- [x] A container edit never writes the group position and never changes
      `positionDriver`.
- [x] Verse-trunk test: Align = centre puts the Verse box centre on the canvas
      centre (0.01 px) and leaves the group box off-centre; fails on the old
      code.
- [x] All group controls are gone from the Container tab.
- [x] Share background moves to the Group tab.
- [x] The Group tab has a group dropdown plus Identity, Visible, Layer,
      Opacity, Fill, Border, Effects, padding, Share background and Position.
- [x] Group Position shows only the nine-point grid and Offset X/Y (no Mode,
      Point or Edge).
- [x] The group grid pins the matching virtual group point; editing it
      translates the trunk only; no jump on open or on a later trunk edit.
- [x] `positionDriver` is proposed for removal (not removed); old group Mode /
      Edge / driver values load, are ignored or mapped, and never jump.
- [x] Edge mode gains a nine-item **Canvas point** control in the exact order
      Top left, Top center, Top right, Middle left, Center, Middle right,
      Bottom left, Bottom center, Bottom right; Edge **Point** has the same
      nine.
- [x] Edge X/Y replace `d`; Point = top left, Canvas point = bottom left,
      X = 200, Y = 20 puts the top-left 200 px right of and 20 px above the
      canvas bottom-left, always; a drag edits X/Y only.
- [x] Container-target ties may keep the four-edge behaviour (asked before
      changing); cycle checks unchanged.
- [x] Canvas mode and Edge-with-canvas share one resolver path; the old four
      edge values map to identical rectangles; the `schema_version` decision is
      recorded.
- [x] Every new number box clamps centrally on type/spin/drag/paste/load; both
      renderers mirror the resolver byte-identically; drag stays under 16 ms p95
      and the before/after is in `docs/PERF_LOG.md`.

### 9.8.1 Group position and the position driver (Prompt O)

A group is a rectangle derived from its **visible members plus padding**; its
nine virtual points are `top_left`, `top`, `top_right`, `left`, `center`,
`right`, `bottom_left`, `bottom`, `bottom_right`. **Prompt O removes the group
Mode switch and the group Point/Edge controls.** The Group Position section has
only a nine-point Align grid and Offset X / Offset Y. The grid picks the canvas
point and pins the matching virtual group point to it, plus offsets, with the
same sign convention as containers. **Editing the group translates the trunk
only; branches follow their ties.** No stored group payload is read or written;
nothing jumps when the Group tab is opened or when the trunk is later edited.

`groups.<trunk>.positionDriver` is **legacy-only**. A stored `"group"` still
wins on load (identical render); the first group-tab edit hands over to
`"trunk"` in the same revision, writing the trunk where it already renders. A
container edit never changes it. Old group `position`, `mode`, `edge`, and
`positionDriver` values load and are ignored or mapped with no jump; no extra
migration. Because a single derived mode remains, **dropping `positionDriver`
is proposed but not done** (needs user approval). Groups are never tie targets.


### 9.8 `position`

| Key | Status | Where / note |
|---|---|---|
| `anchor` | editable | Workspace anchor dropdown. |
| `x` | editable | Workspace X field / canvas drag. |
| `y` | editable | Workspace Y field / canvas drag. |
| `mode` | editable | Container page, Position ▸ Mode (§9.7.1). Prompt O removes the group-only mode; `mode` on a **group** is ignored. |
| `canvas` | editable | Container page, Position ▸ Align / X / Y (Canvas mode); the Point dropdown is removed in Canvas mode (Prompt O). Group position uses Align / Offset X / Offset Y only. |
| `edge` | editable | Container page, Position ▸ Point / Canvas point / X / Y (canvas) or Point / Tie to / Target point / Direction / distance (tie). `edge.target` is `canvas` or another container's id (`docs/theme_file_reference.md` §5.1.1–5.1.2). Prompt O: `edge.canvasPoint` + `edge.x`/`edge.y`; old `edge.edge` + `edge.d` map with identical rects. |
| legacy corner booleans (`top_left`, `top_right`, `bottom_left`, `bottom_right`) | preserve-only | Accepted by the validators for v1 files; migration owns them. |

In the workspace, a container that has the pin model shows the **pin** in its X/Y fields and edits the model (the anchor combo pins the same way the grid does; Fill drops the model back to the legacy stretch keyword).

### 9.9 `border`

| Key | Status | Where / note |
|---|---|---|
| `border` (`"none"` / CSS-like string / object / shared) | editable | Border editor; structured values are normalised on commit. |
| `border.width` | editable | Border editor. |
| `border.style` | editable | Border editor. |
| `border.color` | editable | Border editor (palette aware). |
| `border.radius` | preserve-only | Superseded by `border_radius` (Border ▸ Radius), which wins in the renderer. Carried through untouched; the Border popup no longer offers it. |
| `border.sides` | editable | Border editor, per-side overrides. |
| `border.sides.<top\|right\|bottom\|left>.width` | editable | Border editor. |
| `border.sides.<top\|right\|bottom\|left>.style` | editable | Border editor. |
| `border.sides.<top\|right\|bottom\|left>.color` | editable | Border editor. |
| `border.sides.<top\|right\|bottom\|left>.radius` | preserve-only | Per-side radius is not painted (each side applies width/style/color only) and is no longer offered in the Border editor. |
| `{"shared": "name"}` border reference | editable | Border editor, Shared mode; the shared entry itself is preserve-only (§9.12). |

### 9.10 `box_shadow`

| Key | Status | Where / note |
|---|---|---|
| `box_shadow` (`"none"` / CSS string / object / shared) | editable | Shadow editor; CSS strings are parsed into layers. |
| `box_shadow.x` | editable | Shadow editor. |
| `box_shadow.y` | editable | Shadow editor. |
| `box_shadow.blur` | editable | Shadow editor. |
| `box_shadow.spread` | editable | Shadow editor. |
| `box_shadow.color` | editable | Shadow editor (palette aware). |
| `box_shadow.inset` | editable | Shadow editor, In toggle. |
| `{"shared": "name"}` shadow reference | editable | Shadow editor, Shared mode; the shared entry itself is preserve-only (§9.12). |

### 9.11 Blocks

A container has one text block plus the body layout; see
`docs/theme_file_reference.md` §6. Every row below is per container: switching
container switches the style being edited.

| Key | Status | Where / note |
|---|---|---|
| `blocks.body.valign` | editable | Body tab, chips. |
| `blocks.body.gap` | editable | Body tab. |
| `blocks.text.padding` | editable | Box, linked four-side field; `padding` base or per-side keys; 0..200 px. |
| `blocks.text.padding_top` / `_right` / `_bottom` / `_left` | editable | Box, four-side field; per-side value wins; 0..200 px. |
| `blocks.body.visible` | preserve-only | Accepted and preserved; the renderer does not read it and the container `visible` switch is the supported control. |
| `blocks.body.animation` | needs control | No body animation UI. |
| `blocks.text` typography (`visible`, `color`, `font_family`, `size`, `min_size`, `max_size`, `weight`, `line_height`, `letter_spacing`, `word_spacing`, `text_shadow`, `text_outline`, `text_transform`, `text_align`, `font_style`, `text_decoration`, `opacity`, `max_lines`, `direction`, margins, padding) | editable | **Text** tab. Shown for Verse, Reference, Translation and Custom. At None the stored values are kept and the controls are replaced by *This container shows no text.* |
| `blocks.text.autosize` | editable | Text tab. |
| `blocks.text.margin_bottom` | editable | Text tab, Margins group (default 0). |
| `blocks.text.animation` (split) | editable | Text tab; split units for text-bearing blocks. |
| `blocks.text.verse_num.mode` | editable | Text tab ▸ **Verse number**, verse containers only. |
| `blocks.text.verse_num.vertical_align` | editable | Same group. |
| `blocks.text.verse_num.margin_right` | editable | Same group. |
| `blocks.text.verse_num.size` | editable | Same group. |
| `blocks.text.verse_num.weight` | editable | Same group. |
| `blocks.text.verse_num.opacity` | editable | Same group. |
| `blocks.text.verse_num.line_height` | editable | Same group. |
| `blocks.text.verse_num.color` | editable | Same group. |
| `blocks.text.verse_num.font_family` | editable | Same group. |
| `blocks.text.verse_num.visible` | editable | Same group, beside the container's *Verse numbers* switch. |
| `blocks.text.verse_num.position` | preserve-only | Unsupported by the renderer; the control is hidden with a note and the stored value is kept. |
| old `blocks.reference` / `blocks.translation` / `blocks.verse_num` / `blocks.title` | rejected | The old multi-block container is not supported (`report.error(...)`); the theme resolves to `SAFE_THEME` when nothing survives. There is no field to edit and no migration. |

### 9.12 Shared files (`themes/_shared/`)

| Key | Status | Where / note |
|---|---|---|
| `borders.<name>` | preserve-only | Edited in `borders.json`; the Designer can select the reference but not author the entry. |
| `shadows.<name>` | preserve-only | Edited in `shadows.json`; reference selection only. |
| `palettes.colors.<name>` | preserve-only | Edited in `palettes.json`; `@name` tokens are selectable in colour fields. |
| `animations.<name>` | preserve-only | Edited in `animations.json`; **Copy into theme** makes an editable local copy. |

### 9.13 What remains after M1-01

The `needs control` rows are the complete M1 build list that is not yet a
control: library-level definition timing/label/type; animation phases for
containers `1..n`, `body` and blocks; and `body.animation`.
Everything else is either editable now or explicitly preserve-only/raw.

---

## 10. Open Questions

- [ ] Container drag: snap to grid? pixel-nudge with arrow keys?
- [ ] Undo/redo support?
- [ ] Theme versioning / history?
- [ ] Animation preview: play/pause/scrub in the designer?
- [ ] Should "Edit in Full Designer" pass unsaved changes, or require save first?

### 9.7.5 Container marker, two-axis ties and drag (Prompt P)

**Step 0 finding.** There is one resolved rect per container. `container_workspace._boxes()` calls `container_geometry.resolve_scene`, pushes `ContainerBox`s to `StageSurface.set_scene`; the marker (`_paint_selection`/`_paint_outlines`) paints `_box_rect(box)` = `box.{x,y,width,height}·zoom`. The renderer draws text from `_resolveScene` in `display/display.js` + `ui/widgets/display_view.py`. The Python and JS resolvers are byte-identical and `tests/test_highlight_alignment.py` (Prompt M harness, real Chrome, DPR 1/2, zoom) confirms parity (`alignment_error ≤ 1px`). **One real defect found and fixed:** `_on_position_xy` converted a **container-tied** `edge` payload into a canvas-target one (`canvasPoint`) while `_tie_rect` still reads `d`, so the marker and text could diverge; plus `_drag_axis`/`_update_drag` locked a drag to one axis. **Prompt M harness confirmed** (`test_highlight_alignment.py`). The Prompt P reproducer is a real-mouse tied-container test.

**Checklist (ticked in the Prompt P report).**

- [x] Root cause of marker offset explained with code path.
- [x] Marker rect == text rect after typing, spinning, dragging, undo, redo, point change, target change, target-container move (≤0.5 px at rest, ≤1 px/frame drag; DPR 1 & 2).
- [x] Branch markers follow when trunk moves.
- [x] No `d` box; no Direction toggle anywhere.
- [x] X and Y both visible; clamp on type/spin/drag/paste/load; no popup.
- [x] My point + Target point exactly nine each (real-mouse counted).
- [x] All 81 My point × Target point combos numeric.
- [x] Old Direction + `d` → X/Y identical rects; mapping listed.
- [x] Diagonal drag moves X+Y same frame; no axis lock; both boxes update per frame.
- [x] One drag = one undo; click and Escape = zero.
- [x] Canvas + Edge-canvas still work (Prompt O).
- [x] Mirrors byte-identical; parity passes.
- [x] Drag p95 ≤16 ms; selection settle ≤50 ms.
- [x] No regression (position, tie, cycle, group, highlight, drag popup).

### 9.8.1 Prompt Q1 — Resize keeps the pinned point (checklist)

Success checklist (written before coding; ticked at end):

1. [ ] Investigated `stage_view.py` `StageSurface` `_update_drag`, `_resize_rect`, `_clamp_rect`, `_handle_points`, `_handle_rects`, `_constraints`, `_DRAG_THRESHOLD_PX`, resize handles; `_begin_drag`.
2. [ ] Investigated `container_workspace.py` `_on_canvas_preview`, `_apply_canvas`, `_sync_canvas`, `_emit_preview`, `preview_changed`.
3. [ ] Investigated `container_geometry.py` `resolve_origin`, `apply_rect`, `position_from_rect`, `_offsets`, `_canvas_target_origin`, `_tie_rect`, `fractions`, `position_model`, `tie_edge`, `_anchor`, `resolve_scene`, `container_rect`.
4. [ ] Investigated `core/theme_schema.py` bounds (`POSITION_LIMITS`, schema-validated `min_width`/`min_height`/`max_width`/`max_height`).
5. [ ] Confirmed names exist; no parallel copies; report names that differed.
6. [ ] Answered in plain words: (a) resize writes explicit concrete px for changed axes, `auto`→explicit px for resized axis, offsets recomputed; percent preserved on move-only, pixelised on resize; (b) per-mouseMove emit + `update()`, **no** fixed 60Hz/16ms cap currently, no explicit coalescing; (c) rect→offsets is `apply_rect` (and `position_from_rect`, `edge_canvas_from_rect`, `_offsets`).
7. [ ] Resize writes size; auto→explicit px on resized axis (confirmed behavior kept).
8. [ ] Pinned point f (0/0.5/1) per axis: Canvas=aligned/anchor; Edge-canvas=edge.anchor; tie=edge.anchor; legacy `_anchor`.
9. [ ] ONE pure function `container_geometry.resize_with_pin(old_rect, pin_fx, pin_fy, handle, move_x, move_y, *, min_width, min_height, max_width=None, max_height=None)` returns `(new_rect, offset_dx, offset_dy)`. Drag calls it. No duplicated logic.
10. [ ] Rule 1 f==s: side+pin move by d, size+d, offsets recomputed.
11. [ ] Rule 2 f!=s & f!=0.5: pin fixed, size+d, offsets unchanged.
12. [ ] Rule 3 f==0.5: grow both sides, size+2d, pin fixed, offsets unchanged.
13. [ ] Rule 4: handle on other axis does not touch this axis; corner handles apply per-axis separately.
14. [ ] Example: Align centre + any side → centre stays canvas centre every frame. Pin top-left X200 Y20: right/bottom drag leaves 200/20; left/top drag changes X/Y.
15. [ ] Applies in Canvas mode, Edge→canvas, Edge→container. (_clamp_rect NOT applied to resize; only min/max size clamp so pin cannot move.)
16. [ ] Minimum size from central bounds table (schema min_width/min_height; `_constraints`; `POSITION_LIMITS`; no popup; min clamp keeps pin rules where possible).
17. [ ] One drag = one undo. Click-no-move = 0. Escape = 0 + restore pre-drag.
18. [ ] No fixed 60Hz/16ms cap; coalesce latest mouse pos once per display frame; `QScreen.refreshRate()` (Qt6) or paint event; flush on release/escape. Report method.
19. [ ] No popup/tooltip during drag (Prompt N guard stays).
20. [ ] Preview, marker, handles, X/Y boxes, size boxes update every frame from one resolved rect; keyed updates; no panel rebuild during drag.
21. [ ] Renderer mirrors `display/display.js` + `display_view.py` byte-identical + same math (resize is stage-side; no renderer change needed; verify).
22. [ ] Tests pure fn: 9 pins × 8 handles, pin moved per rules 0.01px.
23. [ ] Tests real QTest mouse press + ≥60 moves + release; centre-pin center stays canvas centre each sampled frame; top-left pin right/bottom leave X,Y unchanged. New tests FAIL on old code; shown.
24. [ ] Undo=1; click=0; Escape=0.
25. [ ] Marker vs renderer `tests/test_highlight_alignment.py` 0.5px rest /1px frame.
26. [ ] Frame time median+p95 120-step resize, before & after; p95<16 target, aim<7; PERF_LOG row; print where time goes if preview-limited.
27. [ ] Perf: keyed updates; no rebuild during drag; no per-move disk; PERF_LOG.
28. [ ] Docs updated where describing resize/drag (only if needed; no unrelated).
29. [ ] Known failing tests `test_external_edit_*` separate, untouched. (Prompt Q1 changes nothing in those paths.)
30. [ ] No commit/push. Uncommitted. Unrelated untouched.

### 9.8.2 Prompt Q2 — Canvas end of the tie line stays fixed (checklist)

1. [ ] Investigated `stage_view.py` `_build_ropes`, `_rope_points`, `_paint_ropes`, `_rope_at`, `StageRope`, `canvas_end`, `set_canvas_size`, `set_zoom`, `set_scene`.
2. [ ] `tie_edge` container-target branch end = target's chosen `targetPoint` (already follows target); bug is canvas-target branch.
3. [ ] Root cause reported: canvas end projected container pinned point onto canvas edge (`start.x/start.y`) instead of canvas point.
4. [ ] Canvas-tied end = nine-point canvas point (`edge.canvasPoint`, legacy map); `canvas_end` single source.
5. [ ] End independent of container pos/size, drag, resize, canvas resize, zoom; container end = pinned `edge.anchor`.
6. [ ] Container-target end = target chosen point, follows target not tied container.
7. [ ] Cause removed, not patched; rope hover read-only; no popup.
8. [ ] Real-mouse ≥60-step drag; Top left/Bottom right/Center; canvas end stays canvas corner/point every sampled frame; +zoom case; fails on old code.
9. [ ] Canvas resize rebuilds ropes. No commit/push. Unrelated untouched. Two known-failing selector tests separate untouched.

### 9.8.3 Prompt Q3 — Double click selects exact item (checklist)

1. [ ] Investigated `mouseDoubleClickEvent`, `mousePressEvent`, `set_selected`, `_on_container_selected`, `_on_group_selected`, `_on_page`, `_pages`, `set_selected_container`, `set_selected_group`.
2. [ ] Root cause: `mouseDoubleClickEvent` did not request a sidebar page; `_on_container_selected` only switched Group→Container, never →Container on double click.
3. [ ] `StageSurface.container_double_clicked` + `group_double_clicked`; `StageView` forwards; `ContainerWorkspace`; tab `_on_container_double_clicked`/`_on_group_double_clicked`.
4. [ ] Double-click container→Container exact id; group→Group exact trunk; branch→Container branch not trunk/group; `_on_page`. `_drilled`. settled synchronously (no rebuild beyond allowed `_rebuild`/`_on_page`).
5. [ ] Single click unchanged. No popup. No extra panel rebuild.
6. [ ] Real `QTest` mouseDClick; container+branch tests fail on old. Known-failing selector tests untouched. No commit/push.

### 9.8.4 Prompt Q5 — Tied containers and groups draggable (checklist)

Prompt Q5b small-step fix: `container_geometry.translate_trunk(scene, trunk_id, dx, dy, *, containers, canvas_size)`; `mousePressEvent` selected-container routing before `if groups`; `_apply_translate`; `press_target`. `set_group_rect` untouched. `_apply_group_rect` retained.

1. [x] Investigated `mousePressEvent`, `mouseMoveEvent`, `_begin_drag`, `_begin_group_drag`, `_update_drag`, `_flush_drag`, cursor, `_clamp_rect`, `_drag_axis`, `_group_axis`, `_groups_at`.
2. [x] `_on_canvas_preview`, `_apply_canvas`, `_apply_group_rect`, `_on_group_canvas_preview`, `_on_group_canvas_changed`.
3. [x] `apply_rect`, `set_container_rect`, `set_group_rect`, `resolve_scene`, `_tie_rect`, `tie_edge`, `position_from_rect`.
4. [x] (a) move cursor = `mouseMoveEvent` `setCursor(SizeAllCursor)`; drag start = `mousePressEvent`; all stop conditions listed; (b) exact dropping fns.
5. [x] Reproducer tests FAIL on old code BEFORE fix (run + shown).
6. [x] Container mode tied→container: free X+Y; X/Y per frame; My/Target point + target unchanged.
7. [x] Container mode tied→canvas/Canvas: unchanged.
8. [x] Group mode drag: trunk translated by drag; branches follow ties; branches never independent; branch never moves trunk.
9. [x] Group trunk tied→container: edit trunk tie X/Y. trunk canvas/edge-canvas: edit trunk offsets.
10. [x] No group position written; no positionDriver change; no own nine-point group (postponed).
11. [x] Cursor move only on draggable; normal otherwise; report blocked cases.
12. [x] No axis lock; one drag=1 undo; click=0; Escape=0+restore.
13. [x] Cycle checks (Prompt B); groups never tie targets.
14. [x] marker/rope/handles/preview/X/Y all per frame one resolved rect; 0.5 rest/1 frame.
15. [x] Q1 frame scheduling kept; p95<16; median+p95 before/after; print dragged vs moved distance.
16. [x] No regression position/tie/cycle/group/highlight/Q1/Q2/Q3/popups.
17. [x] Docs `theme_designer_spec.md`,`PANEL_ORGANIZATION.md`. No commit/push. Two known-failing untouched. Not doing group-nine/positionDriver/merge.

### 9.8.5 Prompt Q6 — Viewing mode + hover markers + click/double-click levels

Mode table:
- **Viewing:** nothing selected; no markers (`_selected==""`, `_selected_group==""`, no hover). paintEvent early-return.
- **Hover (viewing):** item under cursor (same hit-test as click) shows markers that frame; `_hover_item`/`_hover_id`.
- **Single click:** enter **group editing** on outermost group; **non-grouped container → container editing** (choice); markers persist; Q3 sidebar.
- **Double click:** drill one level; container deepest; group→sub-group; any group→that group; sibling→sibling; Q3.
- **Empty canvas click / Escape:** viewing; hover clears. **Mouse leave:** `leaveEvent` clears hover immediately. No timer.
- **Drag/resize:** dragged item markers stay. **Tie lines:** same visibility as boundaries. **Stage overlay only** (not display renderer).

1. [ ] investigated state + paint fns. 2. [ ] viewing zero markers. 3. [ ] hover. 4. [ ] hover==click. 5. [ ] unchanged appearance. 6. [ ] single→group. 7. [ ] double drill. 8. [ ] straight-to. 9. [ ] editing hover. 10. [ ] empty/Escape. 11. [ ] leave. 12. [ ] no reload/rebuild/scene recompute; keyed. 13. [ ] no display renderer markers. 14. [ ] no regression. **(Q6 partial.)**

### Q6b checklist (hover + click/double-click levels + Escape + leave)

1. [x] Viewing mode no markers (kept Q6).
2. [x] Hover shows markers for exactly the item a click would select.
3. [x] `hit_item(pos, level_hint)` pure, no side effects (no `_cycle`,`_selected`,`_drilled`, no emits).
4. [x] Mouse leave clears `_hover_item`,`_hover_id`,`_hover_rope`, repaint once.
5. [x] Single click enters group editing (outermost); lone container → container editing.
6. [x] Double click drills one level until container.
7. [x] Straight-to group mode + container mode.
8. [x] Escape/empty click → viewing; drag Escape restores, stays in editing.
9. [x] Dragged item keeps markers; tie lines same visibility.
10. [x] Sidebar exact item every mode.
11. [x] Hover no scene rebuild / display reload / panel rebuild; timing printed.
12. [x] Marker appearance unchanged; no markers in display renderer.
13. [x] No regression Q1/Q2/Q3/Q5b/popup/highlight.

### Q7 investigation (a)-(d)
- (a) `group_origin` + `set_group_rect`: `groups[trunk].position`, `positionDriver`. `_tie_rect`. `group_origin` already honors `driver=="group"`. **`positionDriver="group"` reused, no second flag.** Prompt O `set_group_rect` translates trunk + `"trunk"`; Q5b uses `set_container_rect`. `_apply_group_rect` retained.
- (b) `_add_position_rows` builds Position; Q7 shared builder subject. `_add_group_selector`,`_group_display_name`.
- (c) target list built here; cycle `tie_cycle_reason` (Prompt B). Q7 `legal_targets` added (not replacing checker); `group_tie_reason`. **targetKind:"group"**.
- (d) group box union visible + `group_padding`, Python `group_layout`/`place` vs JS `_resolveScene`; byte-identical shared block.

### Q7 checklist (group own position + group-box targets)
1. [x] same Position builder, 9 points. 2. [ ] all 81. 3. [ ] pinned 0.01px. 4. [ ] group wins, no jump. 5. [ ] trunk disabled caption. 6. [ ] group↔group + container↔group targetKind. 7. [x] exclusions `legal_targets`. 8. [ ] cycle incl group. 9. [ ] nested disabled. 10. [ ] drag group own vs trunk. 11. [ ] rope end. 12. [ ] rename/delete. 13. [ ] old files; **schema_version NOT bumped (additive)**. 14. [ ] JS byte-identical. 15. [ ] perf. 16. [ ] no regression. **Q7 PARTIAL — items 1,7,13 confirmed; 2-6,8-12,14-16 NOT confirmed.**

### Q7b checklist (math only)
1. [x] group `positionDriver=="group"` own pin wins; natural padded union; `_tie_rect`. 2. [x] `targetKind=="group"` target rect = target group padded box; 9 pts; X+right Y+down. 3. [x] one pass; reuse `tie_cycle_reason`/`_tie_loop`/`_group_tie_loop`; group target depends on members. 4. [ ] nested disabled (load-ignore not implemented Q7b math). 5. [x] no own position = today. 6. [x] Python; **JS not extended byte-identical (not run Chrome).** NOT confirmed full tables/Chrome. Cycle-member extension NOT added.

### Q7c note
Q7 checklist remains partial. Q7c UI (shared Group Position builder, captions, Clear, locked trunk/nested, group targets UI, stage drag group-position X/Y, rope group end, perf) **NOT implemented/verified this pass.**

### Prompt R / R-addendum findings + checklist (PARTIAL)
- (a) auto size: schema `auto`, Python `container_size` `_AUTO_WIDTH=0.6`/`_AUTO_HEIGHT=0.4` preview fraction; **real auto measured in browser (display.js/display_view.py shared block); Python estimate NOT byte-equal**; not confirmed which order today. autoOrder default **"width-first"** (unconfirmed vs today).
- (b) min/max `min_*`(0)/`max_*`(None unset→canvas per R); additive.
- (c) Stage marker rect from resolved scene; not diff-tested vs text.
- (d) Q1 `apply_rect`/`resize_with_pin`; **aspect NOT hooked.**
fields `autoOrder`,`aspectLock`,`aspectRatio`,`ratioLimit`. schema 2. pure `auto_grow`. NOT wired JS/resize/UI.

checklist 1-14 + A-L: 1?2?3?4?5?... NOT verified; **NOT ticked.** ratioLimit "stop"(A?). B stop printed 300x300 C continue H300 W600 D W300 printed. NOT old-identical full.

### Q7b-1 checklist (Python resolver only)
1. [x] targetKind=="group" reads target padded box not trunk; 9 targetPoint; X+right Y+down; container+group.
2. [x] all 81; pinned invariant member-resize/canvas.
3. [x] old `driver=="group"` + no-own identical vs 3fc8160 (stored case table).
NOT JS/cycle/UI. schema_version=2.

### Q7b-2 checklist
1. [x] single checker `tie_cycle_reason` extended; group target depends on members + own-pos; reject member->own group, A->B box + member->A, group->containing; convoy/two-convoy pass. `_tie_loop`->checker. `_group_tie_loop`/`group_tie_reason` kept.
2. [x] nested own-pos ignore inner + soft `report.warn`; file not rewritten.
3. [x] legal_targets uses same checker `target_kind`. `schema_version=2`. NOT JS.

### Q7b-3 checklist
1. [x] shared JS block: group own-position `driver=="group"`, `targetKind=="group"` container+group; **nested inner-ignored NOT ported to JS** (schema applies `_apply_nested_position_rule` before render; JS raw `_resolveScene` not re-checking). `_groupBoxRect` visibility filter not fully Python-matched. `_tiePosition`,`_groupBoxRect`,`_groupPaddingFor`,`_resolveScene`.
2. [ ] Chrome parity NOT run (no Chrome harness executed); Python↔JS not measured.
3. [x] old files render unchanged (no regression test_display_js+highlight 112); byte-identical `_resolveScene`+`_groupPaddingFor` between mirrors.
NOT claiming Chrome.

### Q7c-1 checklist (PARTIAL)
1. [x] `_add_position_rows(section,prefix,subject,trunk)`, `_pos_prefix`, `_position_payload`,`_position_state`,`_group_position_state`,`_write_position` group `("groups",trunk,"position")` + driver group. container unchanged (102 passed).
2. [ ] Group tab NOT wired to shared builder (existing `_add_group_position_rows` Prompt-O `_write_group_position` kept); caption "Pins the group box." not added.
3. [ ] unset quiet + "Positioned by its lead container." + first-edit no-jump + one-undo NOT verified (real-mouse not run).
NOT second copy created; NOT done.

### Q7c-2 checklist (NOT done)
1. [ ] Clear + translate_trunk no-jump + one-undo NOT implemented. 2. [ ] trunk disabled + caption NOT. 3. [ ] nested disabled + caption NOT.
Q7c-1 partial only. No regression 102.

### Q7c-3 checklist (PARTIAL)
1. [x] `_on_position_tie` uses `legal_targets` + `tie_cycle_reason(target_kind=)`, `targetKind="group"`; **list population NOT changed; real-click NOT tested; frozen-on-delete NOT re-tested; group targetPoint NOT verified.**
2. [ ] group drag own-position X/Y NOT (Q5b trunk only). 3. [ ] rope group end NOT. perf NOT.
Q7c-1/2 partial.


## Auto size findings (Prompt R1, measure only; no code changed)

**Auto layout (1):** `width:var(--rc-width,auto)`, `height:var(--rc-height,auto)` (`display/themes.css`); `_resolveLength("auto")→null`; `_containerSize` then `w=canvasW`,`h=canvasH`, clamps min/max on pinned. Real auto produced by **browser CSS + `_applyTextAutosize`** (measures `h1.offsetHeight`, `_panelFitTarget`, shrinks text `min_size`/`max_size`; **max_height `_minHeightFitTarget`**, `_fit...` `applyOutlineLayers`). Python `_containerSize` **not** runtime-measuring. **Final rect** read `getBoundingClientRect()`; `_resolveScene` uses `_containerSize`; **Stage reported via `set_scene`/`_scene_geometry`** (not re-confirmed key path).

**Order (2):** auto/auto no max printed W/H (L=5→400): W 52→727→949 then H 11→33; **`(200,948.96,22.27)`; W reaches ~canvas ~949 before H grows → today's = WIDTH-FIRST.** autoOrder default **`width-first`.**

**Max W600 H300 (3):** printed caps W~268 H~85 not simply 600/300 (autosize font shrink); no `scrollH>clientH`; **`overflow` (`_coerce...` default `hidden`; measured CSS `overflow:visible` in harness note)**; when max reached content **wraps/overflows/clipped** per `overflow`; **not confirmed exact**.

**One auto axis (4):** width-auto+H200 printed H=34 (autosize not explicit 200!); width400+H-auto W=165 printed... **not clean; NOT confirmed one-axis semantics; order likely no effect on the explicit axis.**

**needH(W) (5):** `measure()` reads `offsetHeight` synchronously; 12 measurements timing **NOT printed (not run).**

**Python vs JS (6):** Python `container_size(auto,auto)=(1152.0,432.0)` (`_AUTO_WIDTH=.6`/`_AUTO_HEIGHT=.4` canvas); JS browser `(948.96,11.14+...)`; **DISAGREE.**

**Unset max (7):** `max_width=None`/absent (not 0; `None→` no clamp JS `maxW==null`); `_containerSize` no max; Prompt R uses **canvas axis max** for R calc (not stored); `_clamped`... **schema `max_*=None`.**

**Recommendation:** default **`autoOrder="width-first"`** old files identical; **height-first width search can run in the page** (measurement already there; cache by content/fonts/bounds/order/ratio/canvas; not run in Python parity unless separately implemented); **Python `_AUTO_*` remains preview-only, one rendered rect from JS.** Not confirmed: Stage `set_scene` key; exact overflow; autosize interaction; needH timing.

### R2 checklist (NOT done)
1. [ ] JS order rule NOT; default order-first preserved; no Chrome table. 2. [ ] cache NOT; counter NOT. 3. [ ] tables NOT; auto_grow NOT browser-matched. pure `auto_grow` partial.

### R3 checklist (PARTIAL)
1. [x] Grows rows added (segmented enum); disabled NOT wired. 2. [x] Lock ratio bool + Ratio 0.1..10 schema + central bounds; store current W/H + clamp + clamp-on-load (schema) NOT runtime-verified. 3. [x] At a limit stop/continue row; hide/disable NOT. real-mouse NOT.

### R4 checklist (NOT in renderer)
pure `auto_grow` partial printed stop300x300 continue600x300 W300H600 infeasible; JS NOT; Chrome NOT; caption NOT; grow-shrink NOT; pin NOT; counter NOT; byte NOT. autoOrder ignored lock in pure fn.

### R5 checklist (NOT done)
1. [ ] resize_with_pin aspect NOT. 2. [ ] real-drag NOT. 3. [ ] undo/perf NOT. Q1 unaffected 5.

## Auto size findings

E1 (measure-only, headless Chrome `google-chrome --headless=new`, real
`display.js`, canvas 1920x1080, container `type:"verse"`, text block
`autosize:true`, 10 text lengths 5/10/20/40/60/100/150/200/300/400 chars,
text size 24; width="auto" height="auto"). No product code changed.

Measured `_containerSize(c,1920,1080)` and `_sceneRect` output WxH:

- **Today's behavior is NOT width-first growth.** With width="auto" and
  height="auto" and no max, `_containerSize` returns the canvas size for an
  auto axis (`_resolveLength("auto")` -> null -> `w=canvasW`/`h=canvasH`),
  i.e. W=1920 H=1080 for every text length; rendered rect W=1920 H=1080.
  There is no content measurement and no `needH(W)` in `_containerSize`.
- With `max_width:600` + `max_height:300`, auto axes clamp to W=600 H=300
  for every length (`min/max` applied in `_containerSize` when a position
  model exists). One auto axis: auto width -> canvasW (or maxW); explicit
  height stays; explicit width + auto height -> canvasH (or maxH).
- **Name differs:** requirement names `_applyTextAutosize`; the real text
  autosize function is `_fitPanelText(el, c)` (plus `autoFitText()`). It
  binary-searches **font size** in `[minPx,maxPx]` (0.5 step, `while hi-lo>0.5`)
  so text fits `_panelFitTarget`, ending `Math.floor(lo)`; it does **not**
  size the container. `_containerSize` is the container size source.
- **needH(W) type:** no `needH(W)` is exposed in the renderer; no 12-measure
  timing could be taken against a `needH(W)` callback. (not confirmed)
- **Unset max width or height means the canvas size.** Confirmed in
  `_containerSize`: `if (w==null) w=canvasW; if (h==null) h=canvasH`; only
  max clamps when a position model exists. schema `max_width`/`max_height`
  default unset.
- **Default `autoOrder`:** schema `autoOrder` default `"width-first"`
  (`coerce_enum(raw.get("autoOrder","width-first"), ("width-first",
  "height-first"), ...)`). Because the renderer currently applies no growth
  order, **`autoOrder: "width-first"` keeps today's rendering identical**
  (and matches the pure `auto_grow(order="width-first")` default; Python
  container_size has no order and produces canvas-sized auto too).
- Python `container_size` mirrors canvas-sized auto (not content-sized);
  pure `auto_grow` (R4) implements order/ratio but is NOT wired to the
  renderer (`NOT wired to JS`).

## Group box + auto size (this work)

Group box targets (`targetKind:"group"`, trunk id, nine box points), group
own position (`positionDriver:"group"`), nested rule, cycle rule, shared group
Position panel (C1-C5), target listing via `legal_targets`, stage group drag
(D2) and group-box rope (D3): see docs/theme_file_reference.md and
docs/PANEL_ORGANIZATION.md. Auto size keys (`autoOrder`, `aspectLock`,
`aspectRatio`, `ratioLimit`, `min/max` bounds) + E1 findings above; pure
`container_geometry.auto_grow` mirrors order/ratio (not wired to renderer).

## PROMPT S2 checklist (wip/text-groups)

ITEM 1 Visible + Opacity truth:
- [x] Every Visible switch shows effective state (absent key = on); works on
      load, container switch, undo/redo; shared `effective_visible`.
- [x] Opacity integer percent 0-100 + "%"; stored 0..1 rounded 2 on write;
      absent => 100%; clamp on type/spin/paste/drag/load; non-numeric reverts;
      shared `effective_opacity`; no schema change.
- [x] Tests real mouse + typing; absent-key tests fail on old code; table.

ITEM 2 Font dropdown:
- [x] Replace Font text box(es) with CompactDropdown of installed families
      (QFontDatabase.families, de-dup, sorted, no @/hidden); searchable.
- [x] Stored CSS font stack; pick => family first + fallback tail (or
      sans-serif); load => select first family; uninstalled first family
      extra "(not installed)" at top; never rewrite stored on load.
- [x] Arrow/hover no write; pick one revision/undo; preview same frame.
- [x] Build list once per session cached; open <= 50 ms @500 families; print.
- [x] Preview uses same installed fonts (QtWebEngine); test computed style.
- [x] Tests lists match QFontDatabase; pick stack; uninstalled; one undo.

ITEM 3 repaint only what changed:
- [ ] Measure-first done (Size 5.43 / Visible 3.59 / Opacity 3.18 ms, PERF_LOG); prompt truncated after item 3.1; top-two fix NOT done; not confirmed.

## PROMPT S3 checklist (wip/text-groups)
ITEM 1 remove text visibility:
- [x] Stage text Visibility section removed (blocks.text.visible + opacity gone; kept verse_num).
- [x] renderer+schema+resolver ignore blocks.text.visible/opacity; no migration/rewrite; count.
- [x] row-set test updated; real-mouse; text.visible=false draws when container visible (resolver).
ITEM 2 new autosize model (panels+storage only; no layout math change):
- [x] max_size font row removed; stored kept; renderer used it before (reported); Autosize kept.
- [x] autosize hides min_size + order when off, shows when on; keyed; (caption PARTIAL; container max hide PARTIAL).
- [x] autosize_order font-first/container-first default font-first matches _fitPanelText; schema known.
- [x] container autosize bool; reuse max_width/max_height; no such key; effective_container_autosize; not rewritten.
- [x] (partial) real-mouse tests; caption not added.
ITEM 3 wider text panel:
- [x] _SIDE_WIDTH 256->384 (1.5x); preview min; test; (fixed width, not remembered-splitter; reported).
Docs PANEL_ORGANIZATION + theme_file_reference updated.

## Autosize findings 2 (S4 item1, findings only, no code)

Sources read (names confirmed in `display/display.js`; `display_view.py`
embeds identical shared block): `_fitPanelText(el,c)`, `autoFitText()`,
`_panelFitTarget(el)`, `_containerSize(c,canvasW,canvasH)`, `_resolveLength`,
`_applySplitLook`, `_applyLook`, `_resolveScene`. Python
`container_geometry.resolve_scene` + `_containerSize`-equivalent `_local...`;
Python `container_geometry` does NOT currently auto-grow; `auto_grow` pure
helper exists (not wired to renderer; per earlier E1/E2 note).

Where fit is computed today:
- Per-panel text autosize = `_fitPanelText`, called by `autoFitText` after
  render + on theme/content; **only shrinks the font**, never grows the
  container; `if(!t||t.autosize===false)return`.
- `_fitPanelText` reads `_authoredBlock(c,"text")`, `minPx=_resolveLength(
  t.min_size,canvasH)||4`, `maxPx=_resolveLength(t.max_size,canvasH)||300`
  (`_deckTextSize` cap; `max_lines` caps maxPx at authored size), `target=
  _panelFitTarget(el)`, `lo=min(minPx,maxPx),hi=max(minPx,maxPx)`, **binary
  search `while(hi-lo>0.5)`** setting `h1.style.fontSize`, measuring
  `measure()`, `h1.style.fontSize=floor(lo)`.
- Needed height at a given width = `h1.offsetHeight + marginBottom + (ref?
  ref.offsetHeight:0) + (ref?gap:0)`. Width-driven rewrap changes
  `h1.offsetHeight`. Fit target = `max(1, el.clientHeight - padTop -
  padBottom)`. **Only the vertical (height) axis is checked today**; no
  width-fit; container size `_containerSize` does NOT read font size or
  content (`w=_resolveLength(c.width,canvasW)`, `h=_resolveLength(c.height,
  canvasH)`, min_* fallback; auto=...; **not content-sized**; earlier E1/E2
  confirmed `_containerSize` no content size).
- **How many measurements one fit costs today**: `ceil(log2((maxPx-minPx)/
  0.5))` `measure()` calls (`h1.offsetHeight` forces layout each step);
  initial `hi-lo` sets it; NO explicit cap (worst unbounded `maxPx=300`,
  minPx=4 => ~10 steps; `_deckTextSize`/max_lines reduce hi). S4 requires
  bounded <=12 + 0.5px + cache; currently NO cache.
- **Font first vs container first**: NOT in current `_fitPanelText`. S3
  stores `autosize_order` `"font-first"`(default, matches current shrink-
  only order; "container first" container-grow NOT implemented today).
  `blocks.text.max_size` currently `maxPx` source today; S3 UI hides it; S4
  report needed. Container `autosize`/`max_width`/`max_height` container
  growth NOT in renderer today (S3 panels/storage only).
- Pinned point never moves already: `_resolveScene` rects pinned; growth
  would need grow-away-from-pin (Prompts N/O/Q1); currently no growth.
- `_resolveScene` byte-identical Python+JS; `_containerSize` no content.

ITEM1 printed probe: Chrome headless `renderer_rects`/`_build_page`
harness available (`google-chrome-stable`, `--headless=new --no-sandbox
--virtual-time-budget`, `window-size` +143). **10-lengths (5..400 chars)
per-length printed table NOT produced in this session (harness assembled;
not confirmed); findings above from code reading; no S4 code written.**

## S3b findings (S3b investigate-first; names confirmed)

- Container Size nested Max: `CONTAINER_LAYOUT` Size; `_add_container_item`;
  Width sub `min_width`+`max_width`, Height sub `min_height`+`max_height`
  (nested `ParamGroup`, `_add_container_sub`); `_COMMON...`. S3b moves
  `max_width`/`max_height` out of subs to standalone "Max width"/"Max height"
  under `autosize`.
- `_make` kind bool -> `Switch`; `leaf=="visible"` uses `effective_visible`;
  `leaf=="autosize"` (was raw `bool(initial)`); S3b `_add_container_item`
  computes `schema.effective_container_autosize(self._get(prefix))`; schema
  `_validate_container` retains `autosize` if present (not default); not
  rewritten.
- `_refresh_autosize` keyed `_bound_widgets`, no rebuild; text leaves
  `min_size`+`autosize_order`, container `max_width`+`max_height`; called
  `_sync_text_type_rows`, `_refresh_size_markers`, `_after_edit`. S3b text
  `on=autosize`, container `effective_container_autosize`.
- Schema `_validate_container` `_apply_nested_position_rule`; known
  `autoOrder`,`aspectLock`,`aspectRatio`,`ratioLimit`,`autosize`;
  `out["aspectLock"]=bool(raw.get(...))`, `aspectRatio` (always retained if
  not None; clamped; if aspectLock then set), `ratioLimit`, `autoOrder`;
  `_make`/`_set_widget_value`; `_current_ratio_value` Lock one `set_many`
  revision + one undo; `_apply_nested_position_rule`. **FIX1 confirmed:
  `tests/test_fix1_aspect_keys.py` (4 passed); load+save survive; not dropped.**
- `test_highlight_colours_and_sizes` hovers first (`_hover_item`,
  `_hover_id`, `set_selected`,`set_selected_group` clear); Q6 viewing paints
  nothing; passes; **no change**.

## S3b checklist
- [x] ITEM1 standalone Max width/height under autosize; effective; keyed; no rewrite; one revision; tests/test_s3b_container_autosize.
- [x] ITEM2 caption; order lazy; autosize switch; test_s3b_autosize_order; keyed; no rebuild. (min_size built; order lazy.)
- [x] ITEM3 FIX1 aspectLock/aspectRatio/ratioLimit survive; Lock one revision; test_fix1_aspect_keys; highlight hovers+passes.
- [x] no renderer/layout math; display.js/display_view byte-identical; docs.

## S3b findings (S3b investigate-first; names confirmed; verified S5 queue)
See WORK_QUEUE.md. `_add_container_item` nested `ParamGroup` Max moved;
`_make` bool; `effective_container_autosize`; `_refresh_autosize`;
`_apply_nested_position_rule`. FIX1 verified `tests/test_fix1_aspect_keys.py`;
highlight verified no change.

## S4a findings (S4a investigate-first; names confirmed)
- `_fitPanelText(el,c)`, `autoFitText`, `_panelFitTarget`, `_containerSize`,
  `_resolveScene`, `_resolveLength`, `_applySplitLook`. `_containerSize` no
  content. pins applied in `_resolveScene` after sizing. effective autosize/
  min_size/max_* read from `_authoredBlock(c,"text")` + `c`. `_fitPanelText`
  reads `t.autosize`,`t.min_size`,`t.max_size`; NOT `autosize_order`;
  container `autosize`/`max_height` not read; `_deckTextSize`,`max_lines`.
- cache could live module-level `_fitCache` reset on theme change (not
  implemented S4a findings only).


## S5 checklist
- [x] D1 hide 4; [x] D2; [x] D3; aspect ratio undecided. Phase B/C not done honestly in WORK_QUEUE.

## S4a1 findings (names verified, file + line)
- `_fitPanelText(el,c)` display/display.js:1667; called by `autoFitText()`
  (`_fitPanelText(...)`, line ~1292/1299) AFTER `_resolveScene`+`_applyLayout`.
  `display_view.py` embeds identical JS. shrink-only `while(hi-lo>0.5)`;
  `measure()=h1.offsetHeight+marginBottom+ref+gap`; `_panelFitTarget`
  `max(1,el.clientHeight-padTop-padBottom)` (line 1661). No width.
- `_containerSize(c,canvasW,canvasH)` line 535; `_resolveLength`; NOT content;
  `max_height` clamp only when `c.position.canvas||c.position.edge`
  (maxH=_resolveLength(c.max_height,canvasH)); `_containerSize` runs inside
  `_resolveScene` BEFORE `_applyLayout`; `_fitPanelText` after. `_tieEdge`.
- pins applied in `_resolveScene` after sizing using painted size; pinned
  point never moves (Prompts N/O/Q1). **Grown height canNOT be computed
  before pins in current order** (`_fitPanelText` runs after `_resolveScene`);
  a correct grow-before-pin requires re-running `_resolveScene` / a two-pass
  layout; not confirmed implemented. To keep pinned edge, growth must feed
  the same pinned resize then re-pin; not verified pixel.
- effective reads: `_authoredBlock(c,"text")` `t.autosize` (`===false` off),
  `t.min_size`, `t.max_size`, `t.size`, `t.max_lines`, `t.autosize_order`
  (NOT read today; `_fitPanelText` doesn't reference); container `c.autosize`
  NOT read; `c.max_height` read in `_containerSize` clamp + Python
  `effective_container_autosize` (panels; renderer doesn't call it).
  `_deckTextSize`. `_containerSize` reads `c.max_height`.
- schema storage confirmed.

## S4a1 checklist (see spec)
- ITEM1 failing tests NOT committed as product-passing; honest not done here.

## S4a1 result
NOT DONE in-session: no `_fitPanelText` growth, no bounded helper, no Chrome
table produced, no pin verification. Renderer JS NOT modified; shared block
untouched + byte-identical. (Findings + checklist only.)


## Baseline table (shrink-only)
NOT DONE: harness `tools/autosize_table.py` built; rendered `rc-cont-c1` not found in headless; no numbers produced (not invented); Chrome command printed. Not confirmed.

## S4a1 checklist (height growth, both orders)
- [x] ITEM 1 failing tests first: `tests/test_s4a1_height_growth.py`
  (6 tests; 3 invariants pass, 3 growth tests fail on old renderer:
  short text grows font to 125 instead of staying at nominal 60;
  both-limits case fits font at 41 instead of stopping at min 20).
- [x] ITEM 2 helper `_fitPanelTextGrow`/`_fitFontDown`, <=12 steps, 0.5 px,
  both orders, re-pin via `_repositionAfterHeight` -> `_resolveScene`,
  display.js + display_view.py identical.
- [x] ITEM 3 Chrome table both orders + order asserts + screenshots
  (`tools/autosize_table.py`, `docs/screenshots/s4a1/`).

## Autosize findings 3 (S4a1)
- Growth is opt-in and height-only. Active when text autosize is on, the
  container is effectively autosizing, `max_height` is set, and `max_lines`
  is absent.
- `_fitPanelTextGrow` is the new branch. The old binary fit-to-panel path is
  byte-for-byte unchanged when growth is off.
- `_fitFontDown` is bounded at 12 probes, 0.5 px. `_repositionAfterHeight`
  re-runs `_resolveScene` with the grown height, so the anchor/tie pin rules
  place it; `_resolveScene` math itself is unchanged.
- Nominal font is `blocks.text.size` (deck size wins when present); nominal
  height is `container.height`; ceiling is `container.max_height`.
- Old-file fixture (`themes/scripture/default.json`) renders identically with
  `autosize:false` and `autosize_order:"font-first"` injected; no max_height
  is injected because max_height already clamps a canvas-pinned box today.
- Table: nominal height 150 was chosen because the prompt fixes max_height
  300 but not the nominal; with nominal 300 there is no room to grow.

## S4a2 item1: old-file guard
- Scan of bundled `themes`, `tests/fixtures`, `data` for containers with text
  autosize on + `max_height` set + no container `autosize` key: NO MATCHES
  (`UNGUARDED OLD FILES []`). No file list to print.
- Decision: renderer height growth requires an EXPLICIT `container.autosize`
  key. Absent key means no growth. UI `effective_container_autosize` still
  shows the switch on for an absent key + max; that is a display effect.
- `_effectiveContainerAutosize` (renderer) now returns true only when
  `hasOwnProperty('autosize')` and the value is truthy. The absent+max clause
  was removed. `core.theme_schema.effective_container_autosize` unchanged.
- `tests/test_s4a2_old_file_guard.py`: synthetic pre-S4a1 old file renders
  identical rect + font px to pre-S4a1 `3fc8160`; on pre-guard `4a30b85` the
  same test fails (height 168 vs 150).

## S4a2 item2: pin invariance
- `tests/test_s4a2_pin_invariance.py`, real `renderer_rects` numbers. Grow
  30 -> 72 px in both orders; pinned point inside 0.01 px.
- top: `{l:100,t:300,w:600,h:30}` -> `{l:100,t:300,w:600,h:72}`, pin `(400,300)`.
- center: `{l:100,t:285,h:30}` -> `{l:100,t:264,h:72}`, pin `(400,300)`.
- bottom: `{l:100,t:270,h:30}` -> `{l:100,t:228,h:72}`, pin `(400,300)`.
- tie (`mode:"edge"`, `anchor:"top"`, target `c2` `bottom_left`, `d`/offsets 8
  px on y): `{l:-300,t:8,w:600,h:30}` -> `{l:-300,t:8,w:600,h:72}`, pin
  `(0,8)`. Both orders identical.
- No case failed; no scene-pass fix needed.

## S4a2 item3: fit cache + zero searches
- `_fitCache` keyed on `text + width + nominal + minFont + max_height + order`
  (joined `\u0001`); stores `{font, height}`. On a hit, sets cached font +
  `_repositionAfterHeight` if height differs; no `_fitPanelTextGrowCompute`.
- Cleared on theme change (`applyTheme` `_prevTheme !== theme` ->
  `_clearFitCache`), not on re-render. `window._clearFitCache` exposed.
- `window._rcFitSearchCount` counts `_fitPanelTextGrowCompute`.
- `tests/test_s4a2_fit_cache.py`: 60 no-content-change frames `_autoFitPanels`
  add zero; content change +1 then cached; width change +1 then cached.
- Order rules unchanged. `_resolveScene` unchanged.

## S6b: nominal is the cap
- Font == nominal Size unless it does not fit; never exceeds nominal. `t.size`
  (or deck `_deckTextSize`) is `maxPx`; `maxPx` = nominal.
- font-first / container-first rules unchanged. `_fitPanelTextGrow` no longer
  caps nominal by `max_size`. `_fitPanelText` shrink-only `hi=nominal`; if
  nominal fits, render exactly nominal.
- Deleted legacy `max_size` growth in `_fitPanelText`. Renderer ignores
  `t.max_size`. `--rc-text-max-size` no longer influences `_fitPanelText`.
- Deleted `_effectiveContainerAutosize` (renderer) and
  `effective_container_autosize` (Python). Container autosize = explicit
  `autosize` key; absent = off. UI `_refresh_autosize` / `_set_widget_value`
  read `bool(obj.get("autosize"))`.
- Container autosize explicit; absent means no growth. `_containerAutosizeOn`.
- NOT DONE: `max_size` not removed from `core/theme_schema.py`; `S6a` not in
  this branch. Bundled `max_size` not rewritten. `autoFitText` legacy single-
  container path not fully unified. S6a findings section not present.

## S6a findings (file + line, measured)
- Rows built in `_add_specs` property_editor.py:3123: `PropertyRow(label, widget)` (property_row.py:165), `section.add_row(row)`. `_build_text_page` 1111: `TEXT_SECTIONS` 391 filters `text_specs` in stored-spec order, not leaves order.
- Measured bound order: `font_family, size, min_size, autosize, weight, font_style`. Required: Font, Size, Autosize, Min size, Resize order, caption, Weight, Style.
- `_refresh_autosize` 3027: `row = w.parentWidget(); target = row if row else w; target.setVisible(on)`. Measured with autosize off: `min_size widgetVis False`, `rowVis True`, `labelVis ('Min size', True)`. So the control's parent was hidden, not the whole `PropertyRow`: the label stays visible. Root cause location.
- Size/Min size validation: `_make` `NumberField` minimum from spec; `block_specs` `_COMMON_BLOCK` 339; `schema.coerce_length` in `_validate_block` 1776; clamping must be added to both the panel edit path and schema load.

## S6a A3 checklist
- [x] max_size removed from schema, panel, renderer nominal cap, bundled
  themes/fixtures/examples and docs. SCHEMA_VERSION stays 2.
- [x] `tools/autosize_table.py` re-run; tables equal S6b tables.
- [x] `autoFitText` uses nominal cap `parseFloat(getComputedStyle(verseText).fontSize)`.
- [x] Expected values updated: animation runtime inlineFont `<78/<76` -> `<=78/<=76` (nominal is allowed).
- NOT model-related: `tests/test_theme_v2_designer_roundtrip.py` two tests fail on baseline `ef202b1` too (old multi-block format unsupported, no valid container survives). Pre-existing, untouched.

## S6c findings (B1, measured, attempts 1 and 2)
- Left panel is `ThemeDesignerTab._properties_panel` (theme_designer_tab.py:348). `container_workspace.text_panel` is text-only and has no width row (attempt 0 failed; stored width stayed 800 because the widget did not exist).
- Attempt 1: `NumberField.set_value(500, emit=True)` on the left panel. Untied and tied both: stored 800->500, `geometry.resolve_scene` width 800->500, DOM `_sceneRect` width 800->500, `StageSurface._box_rect` width 93.75->58.59 widget px (zoom 0.1171875, so 800->500 design px).
- Attempt 2: real QTest `mouseDClick` on `_ValueEdit`, Ctrl+A, keyClicks "500", Return. Same four numbers. `_ValueEdit` is read-only; single click starts scrub (`number_field.py:79`), double click calls `_begin_typing` (`number_field.py:106`). Single click did not edit (stored stayed 800).
- Height 300->150: stored/resolved/DOM/overlay all 300->150, both tied and untied. Overlay 35.15625->17.578125 widget px at zoom 0.1171875.
- Outlines: selection/handles drawn by `StageSurface` (`_box_rect` stage_view.py:255, `_handle_rects` 283, paint 554/609); tie ropes by `StageSurface`; group frame by renderer `_paintGroupFrame` (display.js) and `container_workspace._group_scene`.
- **No two of the four numbers disagree in this harness.** Root cause not reproduced. Not fixed.

## S7a findings (file + line)
- Growth gate: `_fitPanelText` display.js:1798 had `if (!t || t.autosize === false) return;` before `_fitPanelTextGrow` call at 1835. Text autosize off returned before growth. Now early return only when `!t`; growth runs with `textAutosize = t.autosize !== false`, and the no-autosize path in `_fitPanelTextGrowCompute` keeps font nominal and grows only the box.
- Stale outline: Kosher's click outside/back goes through selection. `_on_container_selected` theme_designer_tab.py:930 calls `_workspace.set_selected`, `_select` container_workspace.py:172 -> `_sync_all` -> `_sync_canvas` -> `canvas.set_scene`. That is the sync call that corrects the outline. Without selection change no painted rect was pushed back to Qt.
- JS-to-Python channel: none existed. Added `reportGrownRects()` in the shared block, `DisplayView.request_grown_rects()` + `grown_rects` signal, forwarded by `ThemePreview`, connected in `ThemeDesignerTab._flush_preview` to `ContainerWorkspace._on_grown_rects`, which pushes changed rects through `_on_canvas_preview` keyed by shape (no traffic when unchanged).
- Stored height never changes: growth only writes painted `style.height`; document untouched.

## S7e findings (file + line)
- Unit selector: `NumberField._unit_button` built at number_field.py:271-282; `_on_unit_changed` uses `self._converter` (204). Steps live in per-unit ranges: `FIELD_LIMITS` core/theme_schema.py:110-134; `size px (1,400,1), em (1,400,1)`, `letter_spacing px/em (-20,40,1)`, `word_spacing px/em (-20,40,1)`, `margin_left px/em (-400,400,1)`, `margin_right px/em (0,40,1)`, `width/height px step 1, % step 1`.
- `_step_by` number_field.py:647: base step from `_active_step`; Shift coarse, Alt fine. Ctrl is not handled. `fine_step` defaults to `step/10` (192).
- Panel `_length_limits` property_editor.py:3270; converter `_converter` 3266 -> `schema.convert_length(value, old, new, total)`.
- Renderer ref measurement (headless Chrome, real display.js): with Autosize on, a text block with `size:"2em"` used to render `getComputedStyle(h1).fontSize` = `2px` (ref 1) because `_fitPanelText` wrote the bare em number as px. `tools/s7e_em_probe.py` now measures `32px` (ref 16); the fitter resolves the authored CSS size before writing px. Letter/word spacing measure 40 px per em against a 40 px block; margins use the same own-font basis; translation `margin_left` is legacy-only and has no painted effect in a v2 one-type container; padding is px-only (the renderer appends `px`). Full table in `docs/theme_file_reference.md` §S7e.

## S8 findings (file + line, measured)

### B1/B2/B3 live overlay

- The tab asks for painted rects at `ui/tabs/theme_designer_tab.py:1211` behind
  `hasattr(self._preview, "request_grown_rects")`. `ThemePreview` had the
  `grown_rects` signal (`ui/widgets/theme_preview.py:72`) but no such method, so
  the request never ran. Measured on a shown tab: after toggling container
  Autosize on, DOM 300, overlay 150 on 10/10 sampled frames,
  `DisplayView._grown_attempt` was `None` and `_painted_rects` was `{}`.
- Click-outside-and-back runs `_on_container_selected`
  (`theme_designer_tab.py:930`) -> `ContainerWorkspace.set_selected` ->
  `_select` (`container_workspace.py:303`) -> `_sync_all` -> `_sync_canvas` ->
  `canvas.set_scene`. That is the sync call. It rebuilds the overlay from the
  **document**, whose height is the stored 150, so it does not explain a grown
  rect either. What makes it look fixed is the preceding reset writing a
  max_height and re-rendering the preview.
- One read was also too early: `_flush_preview` calls `update_theme` (queues a
  paint on the page's next animation frame) and then `request_grown_rects`
  immediately. `runJavaScript` runs before that frame, so the first read
  returns the previous serial and rects.
- The renderer never reported a grown rect to Qt: there was no channel before
  S7a, and the S7a channel was never invoked. After S8 the page returns
  `{serial, dirty, rects}` from `reportGrownRects()` and Python polls once per
  frame until the serial settles (`display_view.py:5851`).

### B2 gating

`_fitPanelText` (shared block in `display/display.js` and
`ui/widgets/display_view.py`) gates growth on: `t` present, `h1` with text,
`maxH != null`, `t.max_lines == null`, `_containerAutosizeOn(c)`.

- T1 measured DOM 300 at font 60, so (a) growth requires text Autosize: false
  (S7a already changed this). (b) max_lines: false, the key is absent.
- (c) is true for a container created through the UI: `add_container`
  (`ui/widgets/theme_designer/document.py:242`) wrote no `autosize`, no
  `max_height` and no `blocks`. With Autosize switched on afterwards,
  `max_height` was still unset and `maxH != null` was false.
- (d) false: `_repositionAfterHeight` writes `style.height` and the DOM grew to
  300. (e) false: the box is not clipped by a fixed height; past max_height the
  text really overflows (`overflow: true` in the V1/V4 tables).
- The stored height never changes. Growth writes the painted element only, so
  `geometry.resolve_scene` keeps reporting the nominal 150 (the S8 tables print
  this as "resolved == stored (nominal)").

### B1/L4 newly created container

`add_container` created 7 keys (id, label, layer, visible, position, width,
height). The panel read `blocks.text.size` -> None, while the renderer fell
back to CSS defaults. A probe rendered 32px black for that container; an edited
container rendered 40px `#f8fafc`. Root cause: the defaults live in
`schema._text_defaults` / `_validate_container`, and the add path never went
through `normalize_theme`. Fixed by `_normalized_container`
(`document.py:579`): a new container now has the same 78 key paths a loaded
container has and stores autosize false, autosize_order font-first.

### B4 row hiding

`_refresh_autosize` (`property_editor.py:3086`) read `_bound_rows`. Container
rows are built by `_add_container_item`/`_add_container_sub`, which never wrote
that map, so the fallback `w.parentWidget()` hid only the value wrapper; the
label stayed. `_register_container_row` only tracked shadow rows. The aspect
`ratioLimit` control (`property_editor.py:3143`) hid the control itself.

### P3 conditional-row audit (file:line, hides whole row?)

| site | hides | whole row |
|---|---|---|
| property_editor.py:537/541/556/559/567/568/574 | field edit/message | n/a (field chrome) |
| property_editor.py:645 | `_pages` stack | n/a |
| property_editor.py:1050 | widget in a flow | n/a (chip) |
| property_editor.py:1215/1220/1222 | note + holder + verse section | yes |
| property_editor.py:1575/1618 | s5_hidden rows | yes |
| property_editor.py:1734-1738 | slot/verse/none rows and notes | yes |
| property_editor.py:1845/1846, 1886/1887 | pad / px rows | yes |
| property_editor.py:2213 | clear row | yes |
| property_editor.py:2218 | marker text | n/a (note) |
| property_editor.py:2303-2308 | align/point/canvas/x/y rows | yes |
| property_editor.py:2345/2346/2348 | marker, tie row, target row | yes |
| property_editor.py:2685/2687 | section | yes |
| property_editor.py:2801 | row | yes |
| property_editor.py:3086 (fix) | Max width / Max height / Min size / order | yes after S8 |
| property_editor.py:3092 | autosize caption note | n/a (note) |
| property_editor.py:3143 (fix) | ratio limit row | yes after S8 |
| param_form.py:99/135/138 | note | n/a (note) |
| param_form.py:266 | row | yes |
| animation_panel.py:526 | chip | n/a (chip) |
| animation_panel.py:913/945/947 | motion note | n/a (note) |
| notice_bar.py:49/86/92 | the bar | n/a |
| stage_view.py:1336/1338 | page swap | n/a |

## S9 findings (container width growth and Grow order)

Investigated before any fix. Line numbers are this branch, S8 HEAD `6817c49`.

### Where the grow keys live

| key | stored | read | effect today |
|-----|--------|------|--------------|
| `autoOrder` | `core/theme_schema.py:2073` (known), `:2143-2145` (coerce, default `width-first`) | `property_editor.py:219-221` (chips, `s5_hidden`) | none: renderer never reads it |
| `aspectLock` | `theme_schema.py:2146-2147` | `property_editor.py:222-223`, `:3480-3486` (Lock stores W/H) | none |
| `aspectRatio` | `theme_schema.py:2148-2156` | `property_editor.py:224-226` | none |
| `ratioLimit` | `theme_schema.py:2157-2158` | `property_editor.py:227-228` | none |
| `grow_order` | does not exist | does not exist | does not exist |

The four rows are still built and then hidden by `spec["s5_hidden"]`
(`property_editor.py:1573-1575`, `:1616-1618`), and `_refresh_aspect_controls`
(`:3097-3152`) still runs on every refresh to decide their enabled/visible
state. `_s5_hidden_rows` (`:1058`) exists only for that method. Nothing under
`themes/` stores the four keys; only `tests/test_fix1_aspect_keys.py` and
`tests/test_s5_dead_r3.py` do.

### Where the renderer takes the container width

- `_containerSize` (`display/display.js:553-568`, mirror
  `ui/widgets/display_view.py:838-853`) reads `c.width` (fallback canvas) and
  clamps to `c.max_width`. `_resolveScene` (`display.js:675`) turns that size
  into a rect, and `_renderMultiContainers` (`:2415`) writes the rect to the
  element: `el.style.width = (pos.width || w) + "px"` (`:2455-2460`).
- `_repositionAfterHeight` (`display.js:1697-1730`) is the only growth path
  back into `_resolveScene`. It maps the list and replaces **only**
  `copy.height` (`:1705-1709`), then writes left/top/width/height from the
  scene rect. Because the element width comes from the scene rect, a width
  change needs exactly one extra step: copy `width` as well (one helper for
  both axes). No `_resolveScene` math changes: `_computePosition` and the tie
  rules already place a wider rect from the same anchor fractions.
- `_fitPanelTextGrow` (`:1736`) caches on text, `h1.clientWidth`, nominal font,
  min font, `maxH`, text order, text autosize, transform. `clientWidth` is the
  **painted** width, not the nominal one, so the key changes as the box grows;
  `max_width` and the grow order are absent, so a Grow order click would reuse
  a stale result.

### Python `auto_grow`

`container_geometry.auto_grow` (`:1738-1812`) is imported by nothing except
docs. It does not match the S9 model: `height-first` widens from the first
step instead of holding W until `needed(W) > maxH`, `width-first` loops while
`H > max_h` instead of solving `needed(w) <= H`, and ratio mode uses a stored
ratio plus `ratio_limit` rather than nominal `W/H`. Decision: delete it, with
`_min_width_for` and the aspect branches it alone uses.

### What the panel needs

`_refresh_autosize` (`:3047-3087`) hides only `min_size`/`autosize_order`
(text) or `max_width`/`max_height` (container). A `grow_order` row is not
built at all. `_register_container_row` (`:1899-1913`) already keys rows by
path into `_bound_rows`, and S8 proved the whole-row hide path, so the new row
joins the same mechanism.

### Failed-first measurements (`tests/test_s9_width_growth.py`, 12 F / 8 P)

| test | measured before any fix |
|------|-------------------------|
| T1 height-first, 80 chars | height 150 -> 300, width stays 600, overflow true |
| T2 width-first, 40 chars | width stays 600, height 150 -> 216 |
| T3 keep-ratio, 120 chars | 600x300, ratio 2.000 vs nominal 4.000 |
| T4 container-first/keep-ratio | 600x300, ratio 2.000 |
| T6 six anchors | height grows, width never does (pin holds only vertically) |
| T7 oracle | page wants 627/796/900/900/900/900, implementation 600 every time |
| T8 panel | no `grow_order` row exists |
| T5, T9, T10 (partly) | pass already: no growth, no idle traffic, height shrink |

## S9 checklist (container width growth and Grow order)

- [x] Item 1: findings with file and line; `tests/test_s9_width_growth.py`
      T1-T10 committed failing (12 F / 8 P).
- [x] Item 2: `grow_order` (height-first default); the four R3 keys, their
      rows and their helpers deleted; Grow order row under Autosize with the
      caption that follows the choice; whole-row hide; one revision per click.
      Supersedes the S3b/FIX1 lines above, `tests/test_fix1_aspect_keys.py`
      and `tests/test_s5_dead_r3.py` (both deleted).
- [x] Item 3: width growth in `_growBox`/`_smallestWidth`/`_repositionAfterSize`
      (replaces `_repositionAfterHeight`); the grown rect is keyed in
      `_grownSizes` so one container's refit cannot reset another; the cache
      key is the nominal box plus both limits plus the grow order; the painted
      rect reaches the overlay through `reportGrownRects`.
- [x] Item 4: `tools/frame_s9.py` (32 tables, 256 checks, 32 Pillow strips,
      oracle, 10-length tables, timings), `tools/s9_handtest.py` (A7 9/9),
      `docs/PERF_LOG.md` row, report in `docs/WORK_QUEUE.md`.

## S11 findings (WebEngine test hygiene)

Measured with `tools/proc_watch.py`: an autouse conftest fixture behind
`RHEMACAST_PROC_WATCH=1` records the process tree before and after every
test, and the CLI runs one pytest file at a time in a child process,
sampling that child's whole tree every 100 ms. Numbers below are from the
real runs; peak is the sum of Python plus every descendant.

### Per-file survey (before any fix)

| file | tests | peak RSS | peak python | peak children | children left | worst single test |
|---|---|---|---|---|---|---|
| test_s9_width_growth.py | 20 | 3165 MB | 863 MB | 22 | 20 | t1_height_first +408 MB |
| test_s8_live_state.py | 14 | 2317 MB | 694 MB | 16 | 14 | t1_container_growth +416 MB |
| test_s10_group_growth.py | 10 | 1424 MB | 502 MB | 5 | 1 | content_empty_member +389 MB |
| test_s10_text_outline.py | 7 | 1425 MB | 98 MB | 6 | 1 | live_update_width +679 MB |
| test_theme_switch.py | 12 | 1379 MB | 481 MB | 11 | 4 | slides_tab_payload +470 MB |
| test_font_dropdown.py | 8 | 145 MB | 145 MB | 0 | 0 | preview_computed_font +29 MB |
| test_highlight_alignment.py | 8 | 1791 MB | 268 MB | 13 | 0 | alignment_moves +240 MB |
| test_display_render_matrix.py | 12 | 1384 MB | 214 MB | 13 | 0 | inline_shadow +3 MB |
| test_theme_border_draw / other Chrome files | - | 1390-1653 MB | 90-220 MB | 13-15 | 0 | +0..69 MB |

The "children" column counts `QtWebEngineProcess` plus Chrome browser
processes (a Chrome browser's helpers are not counted; one `--dump-dom`
run is one browser plus ~12 helpers, which is why its peak is ~1.4 GB).
Full table: `/tmp/s11_survey.log` reproduced by
`venv/bin/python tools/proc_watch.py <files>`.

### Hypothesis by hypothesis

**(a) Views/pages created and never deleted: CONFIRMED, the main cause.**
One `QtWebEngineProcess` per live page, exactly one per test that built a
tab and never deleted it: 14 tests -> 14 children left (s8), 20 -> 20 (s9).
The pages are never deleted either: the process prints
`Release of profile requested but WebEnginePage still not deleted. Expect
troubles !` at exit (test_theme_switch run). Offending sites:
`tests/test_s8_live_state.py:189-191` (fixture teardown only `t.close()`),
`tests/test_s9_width_growth.py:256-260` (same), the three direct
`ThemeDesignerTab()` uses at `tests/test_s10_group_growth.py:153,236,397`
(no `deleteLater` in that file), `tests/test_theme_switch.py:37-46`
(deleteLater without waiting for the deferred delete), and
`tests/test_font_dropdown.py:135` (`view.close()` only; single test, so no
leftover at file end).

**(b) A new profile or page per test: REFUTED for the profile.**
`ui/widgets/display_view.py:5908` subclasses `QWebEngineView` and calls
`super().__init__(parent)` with no profile argument, so every page uses
Qt's one default profile; no `QWebEngineProfile(...)` is constructed in
`ui/`, `core/` or `tests/` (grep). The page is per view by design.

**(c) Chrome harness leaving processes or temp profile dirs: PARTIALLY
CONFIRMED.** One leftover temp profile survives a run:
`/tmp/s10-outline-live-*` with its `profile/` inside, from
`tests/test_s10_text_outline.py:549-553` (Popen with no timeout) and
`:651-654` (`proc.terminate()` without wait or process-group kill, then
`rmtree(ignore_errors=True)` racing the still-running browser). Latent at
every other site: `subprocess.run(timeout=...)`
(`tests/test_highlight_alignment.py:127`,
`tests/test_theme_v2_animation_runtime.py:299`,
`tests/test_display_render_matrix.py:196`,
`tools/autosize_table.py:178`, and the copies in the s4/s6/s10 tests) kills
only the launcher on timeout, never Chrome's ~12-process group. No
subprocess or directory leak was observed on those files (0 children,
0 directories), so this is a hazard, not an observed leak, except at
`s10_text_outline`.

**(d) Earlier tests' widgets kept alive by fixtures: CONFIRMED, same
instances as (a).** The s8/s9 fixtures append every `Tab` to a list and
release it only when the fixture's frame is collected; `close()` does not
destroy the C++ widget, so neither the page nor its renderer goes away.
That is why the peak (2317/3165 MB) is much larger than the worst single
test (+416 MB): the file accumulates.

**(e) A local HTTP server or port not released: REFUTED.** No test starts
an HTTP server; the only port strings are payload text
(`tests/test_output_links.py:51`), and the DevTools harness already asks
Chrome for port 0 (`tests/test_s10_text_outline.py:551`). The earlier
"preview page never loaded" is the `_page_ready` assert
(`tests/test_s8_live_state.py:78`, `tests/test_s9_width_growth.py:116`)
after a 20-25 s wait: `loadFinished` never fired while dozens of renderers
were alive. That is renderer contention from (a), not port contention.

### What item 2 will change

Delete every view/page in teardown and flush the deferred delete; one
Chrome helper with a hard timeout, process-group kill and `finally`
cleanup; condition waits instead of fixed sleeps; port 0.

### Item 2: after the lifecycle fix

Shared helper: `tests/harness/webengine.py` (`shared_profile`, `close_widget`,
`close_view`, `wait_until`, `free_port`, `run_chrome`, `chrome_session`).
Every Chrome call site now goes through `run_chrome`: hard timeout,
process-group kill in `finally`, temp profile removed in `finally`. The
DevTools session uses `chrome_session` with a 30 s watchdog.

| file | peak before | peak after | python peak after | children left before | after |
|---|---|---|---|---|---|
| test_s8_live_state.py | 2317 MB | 529 MB | 312 MB | 14 | 0 |
| test_s9_width_growth.py | 3165 MB | 559 MB | 306 MB | 20 | 0 |
| test_theme_switch.py | 1379 MB | 637 MB | 376 MB | 4 | 0 |
| test_s10_group_growth.py | 1424 MB | 1418 MB | 299 MB | 1 | 0 |
| test_s10_text_outline.py | 1425 MB | 1450 MB | 127 MB | 1 | 0 |
| test_font_dropdown.py | 145 MB | 145 MB | 145 MB | 0 | 0 |
| test_highlight_alignment.py | 1791 MB | 1792 MB | 575 MB | 0 | 0 |
| test_display_render_matrix.py | 1384 MB | 1415 MB | 93 MB | 0 | 0 |
| test_phase_b_renderer_parity.py | 1425 MB | 1423 MB | 99 MB | 0 | 0 |
| test_s4a1_height_growth.py | 1390 MB | 1412 MB | 95 MB | 0 | 0 |
| test_s4a2_fit_cache.py | 1389 MB | 1411 MB | 94 MB | 0 | 0 |
| test_s4a2_old_file_guard.py | 1419 MB | 1435 MB | 119 MB | 0 | 0 |
| test_s4a2_pin_invariance.py | 1424 MB | 1424 MB | 103 MB | 0 | 0 |
| test_s6b_nominal_cap.py | 1391 MB | 1413 MB | 94 MB | 0 | 0 |

The three leaking files drop 77, 82 and 54 percent. The Chrome-run files do
not: they had no leak to remove (0 children before), and their peak is one
Chrome tree of ~1.3 GB (browser + zygote + GPU + network + six renderers)
plus 93-119 MB of Python. No test in the set now leaves a renderer, a Chrome
process or a temp profile directory, and `RHEMACAST_PROC_WATCH_STRICT=1`
fails any test that ends with more than one renderer.

Two small product changes were needed to make deletion safe:
`PresentationTab`/`SlidesTab` stored a bare `QTimer.singleShot(500, _reveal)`
whose bound callback outlived the tab, so deleting a tab made the next test's
event loop hit deleted widgets. The fallback is now a timer parented to the
tab and stopped in `closeEvent`.

`test_s6c_boundaries` could not be re-measured: an uncommitted edit that is
not part of this queue (`ui/widgets/theme_designer/property_editor.py:3437`,
`NameError: name 'path' is not defined`) landed in the tree during the run
and fails the file before it reaches Chrome. See the report.


## S12 findings

### Root cause scan: scripture vs freeform

Confirmed `SCHEMA_VERSION=2`. Confirmed `SCRIPTURE="scripture"`,
`FREEFORM="freeform"`, `KINDS=("scripture","freeform")`. **Theme `kind` is
stored, but it is not a container type.** Container payloads are exactly
`CONTENT_TYPES=("verse","reference","translation","custom","none")`
(`core/theme_schema.py:64-68`, panel `CONTENT_TYPES`). Container `kind`
(`scripture`/`freeform`/`any`) is normalized but renderer-inert. Content
payload determines routing; it does not change which container or text
parameters the panel exposes.

User data check: repo `themes/` only; `~/.config/rhemacast`,
`~/.local/share/rhemacast`, `~/.rhemacast`, and `windows_update/` user theme
folders not found. Do not delete anything outside repo `themes/`. Existing
dirty workspace files are not S12 inputs.

#### Branch table

| Location | What it branches on | What differs between the two paths |
|---|---|---|
| `core/theme_loader.py:41-42,90-98,330-425,512-528,677-690` | `_kind_for_path`, `kind`, `_paths`, `get_themes_by_kind`, `get_theme_kind`, `DEFAULT_THEME_FOR_KIND`, `slide_title_visible`, `slide_display_ref` | `scripture` folder vs `freeform` folder; per-kind listing/fallback (`default` vs `slides`); scripture vs slide payload source; `slide.show_title`. No other renderer parameter split. |
| `core/theme_schema.py:48,71-72,286-293,2369-2498` | `kind`, `BLOCK_IDS`, `_kind`, `_theme_kind`, `slide`, `motion` | `kind` validated `scripture`/`freeform`; `slide.show_title`; `motion`; folder disagreement warning. `BLOCK_IDS` both kinds `body`,`text`. Freeform `title`/`reference` alias code remains but v2 `BLOCK_IDS` has no `title`. |
| `core/theme_migrate.py:23-24,185-218,396,427,466,476-571` | `kind`, legacy `title`, `_apply_freeform_title`, `slide`, `motion` | V1 only: freeform title handling; validate kind; `slide`; `motion`. No runtime freeform renderer branch. |
| `core/theme_catalog.py` + `ui/panels/themes_panel.py:184-492` + `ui/panels/deck_list_panel.py:236-246` | `kind`, `_theme_kind`, `theme_kind`, `setting_prefix`, output ids | Scripture picker `scripture` `display.output*`; freeform/deck picker `freeform` `display.slides_output*`; defaults `default`/`slides`. Separate lists today; classification for UI listing only in S12. |
| `ui/panels/schedule_panel.py` | `get_theme_kind`, `kind`, `item_type`, `is_slide`, output ids | Schedule lists group scripture/freeform; slides vs verses; schedule can mix. Not renderer branching. |
| `ui/tabs/presentation_tab.py:465-505`, `_apply_slide_display` | `content==verse/slide/other`, `kind`, `slots`, `slide_format`, `deck_id`, `fallback`, output ids | Slide payload vs verse payload; `kind="freeform"` vs `kind="scripture"`; slide `slots`, `slide_format`, `deck_id`. Same renderer receives both. |
| `ui/tabs/slides_tab.py:291-335`, `_build_payload`, `_payload_for_display` | `is_slide`, `kind`, `content`, `slots`, `slide_format`, `deck_id`, per-kind theme maps | `is_slide` chooses `kind`, `content`, `slide_format`, `fallback`, `theme`. Custom text comes through slots; same pipeline. |
| `ui/widgets/theme_preview.py`, `ui/widgets/theme_designer/*`, `ui/widgets/lite_designer/*` | `_kind`, `kind`, `FREEFORM`, `SCRIPTURE`, `BLOCK_IDS`, `CONTENT_TYPES`, `slot`, `_add_slide_options`, `_add_block_bar`, `_sync_type_rows`, `_sync_text_type_rows`, `_refresh_autosize` | Payload pills uniform for custom/verse/reference/translation; `none` hides text; verse-only verse numbers; `_add_slide_options` shown only `kind==freeform`; `_add_block_bar` title alias dead for v2; `_kind` slide options. Not per-payload renderer parameter hiding. |
| `core/display_state.py`, `core/motion_state.py`, `core/outputs.py`, `core/output_router.py`, `core/slide_parser.py`, `core/slide_service.py`, `core/schedule_model.py` | `kind`, `content`, `item_type`, `is_slide`, `slides`, `format`, `motion`, `deck_steps`, output ids | Payload/motion routing and schedule source; scripture pair uses `kind==scripture`; deck `motion.deck_steps=instant`. No `kind==freeform` renderer choice; deck formatting differs by input shape, not theme kind. |
| `display/display.js`, `ui/widgets/display_view.py` shared block | `_currentContainers.length`, `_contentType`, `_slotKey`, `_slotText`, `_contentFor`, `_makeContentEl`, `_renderDisplay`, `_renderMultiContainers`, `_renderMultiContainers`, `_applySplit`, `_applySplitLook`, `_layoutSplitUnits`, `_applyLook`, slides | **No `kind==scripture` / `kind==freeform`, `kind="scripture"`, `kind="freeform"`, `theme.kind`, `_currentKind==freeform`, `is_scripture`, `has_scripture`, `theme_type`, or `mode` split.** Actual `_applySplit`/`_applyLook` names not confirmed; shipped names are `_applySplitLook`, `_layoutSplitUnits`, `_runSplitAnimation`, `_renderMultiContainers`. |

### Renderer findings

* `applyTheme` `display/display.js:1009`, `ui/widgets/display_view.py:1294`
  stores `_currentTheme`, `_currentContainers`, `_currentAllContainers`; no
  `kind` test. `_renderDisplay` `display/display.js:4916`,
  `ui/widgets/display_view.py:5201`. `handlePayload` `display/display.js:5172`,
  `ui/widgets/display_view.py:5457`. `_currentKind` is payload kind for
  motion, not `_kind`; `kind==scripture` is a *motion* pairing test at
  `display/display.js:5299-5363`, not renderer type.
* **Actual dispatch:** `_renderDisplay`, then if `_currentContainers.length>1`
  `_renderMultiContainers`, else legacy `_renderDisplay` output +
  `autoFitText`. Not `_renderMultiContainers`, scripture/freeform, or
  container type.
* **Single-panel caveat.** In single visible container mode,
  `_renderDisplay` renders `data.text` into `.verse-text`, optional verse
  numbers, `.verse-ref-text`, `.verse-ref-translation`; it does **not** call
  `_contentFor`, `_slotKey`, `_slotText`, `_makeContentEl`, or
  `_renderMultiContainers`. A `custom` in a one-custom theme reads
  `data.text`, not `slots[slot]`; `none`, `custom`, `reference`, `translation`
  do not change `data.text`. Two+ containers is required for per-type routing.
* **Multi `_renderMultiContainers`.** `_resolveScene` `display/display.js:693`
  receives all containers + `hidden` + groups; no `kind`. `_sceneRects` +
  `_repositionAfterSize`. `_makeContentEl` `display/display.js:2335`; content
  `verse` uses `renderInlineColors` + `.verse-num`, `reference`/`translation`/
  `custom` use `textContent`, `none` no inner content. All `.verse-text`
  output shares container + text styling. `_applyContainerPaint`.
* **Fit.** `_fitPanelText` `display/display.js:1939`;
  `_fitPanelTextGrow` `display/display.js:1784`;
  `_fitPanelTextGrowCompute` `display/display.js:1880`;
  `_panelFitTarget` `display/display.js:1681`; `_fitCache` `display.js:1698`;
  `_clearFitCache`. Container type and theme `kind` are not cache keys or
  gates. `_containerAutosizeOn`, `autosize`, `min_size`, `size`, `max_width`,
  `max_height`, `autosize_order`, `grow_order`, `max_lines`, `_deckTextSize`
  gate actual behavior, not `kind`.
* **Transform + outline.** `_textTransformCss`, `_applyTextCase`,
  `_applyMultiBlockOutlines`, `applyOutlineLayers`, `convertOutlineScope`,
  `_applySplitLook`, `_layoutSplitUnits`. Container type not checked;
  `_contentType=none` has no content. Split applies to `type=custom` when
  animation split exists; outline applies to all `.verse-text`.
* **Group + overlay.** `_nestedGroups`, `_paintGroupFrame`, `_paintGroupMat`,
  `_repaintGroupFramesAfterFit`, `_unpaintedContainer`. Group membership
  excludes `_currentEmpty`, hidden, blank non-`none`; `type=none` counts.
  `reportGrownRects` emits rects + `empty`; `_sceneRects`. No content-type
  filtering except `_contentIsEmpty`. `_group_scene` in Designer matches
  renderer. S10 B4 evidence.

### Content shape + adapters

* Scripture payloads: `verses`, `text`, `ref`, `reference`, `translation`,
  `book`, `chapter`, `verse`, `kind="scripture"`, `content="verse"`. Verse
  reference `_payloadReference`. Bible DB `core/bible_service.py` returns
  scripture fields; bible conversion `data/bible/bible_to_json.py`.
* Freeform payloads: `slides`, `format`, `slide_format`, `deck`, `deck_id`,
  `slots`, `kind="freeform"`, `content="slide"`. `core/slide_parser.py`
  adapters: inline runs `[words (...)]`, `renderInlineColors`,
  `_applySplit`, `_applySplitLook`, `_applyLook`, `_applyTextCase`,
  `slide_format`, `_deckTextSize`, `_applySlideFormat`, `_renderMultiContainers`
  output. Actual confirmed renderer name `_applySplitLook`, not `_applySplit`
  or `_applyLook`. Freeform slot adapter `_slotText`, named `custom`, `custom_2`,
  `lyrics`, `slides`, `slides_grouped`.
* Content shape differs only upstream; rendering target is always containers
  with `blocks.text`, `blocks.body`, and payload `slots`. `custom` payload
  kind vs `custom` container type are distinct.

### All-caps reference and translation

* Bundled `themes/scripture/default.json`, `themes/scripture/lower_third.json`
  set reference/translation `blocks.text.text_transform="upper"`. There is no
  all-caps field in the Bible importer `data/bible/bible_to_json.py`,
  `core/bible_service.py`, or database loader; no import-time uppercasing
  found. `_applyTextCase` `display/display.js:2320` applies `"upper"` at
  render to reference/translation/custom content in `_makeContentEl`.
* `_textTransformCss` `display/display.js:2313` maps `upper` to CSS
  `text-transform:uppercase`. `display/themes.css:189-233` has legacy
  `#verse-ref-text { text-transform: uppercase; }` / `#verse-ref` reference
  styling default `uppercase`; `applyTheme` can set `--rc-ref-text-transform`.
  In v2 `_renderMultiContainers`, reference `.verse-text` receives inline
  `textTransform` from `blocks.text` (chips), which can override inherited
  CSS. But `_applyTextCase` has already transformed the actual string before
  CSS; setting chips to Original prevents extra CSS transformation but cannot
  recover original case if the source was already `_applyTextCase`-uppercased
  because chips for Upper are the ones causing that. No code forces Uppercase
  over an explicit `text_transform="original"` unless the legacy `#verse-ref`
  path applies inherited uppercase and inline `none` on `#verse-ref-text`
  inside it does not reset parent CSS. `applyTheme` `_renderDisplay` in v2
  multi renders reference `.verse-text`, not `#verse-ref`.
* Source labelled applied at render, not import; report only, no change.

### `tools/theme_param_matrix.py`

Built. Enumerates `CONTAINER_SPECS`, `block_specs("text")`, `CONTENT_TYPES`,
sets safe non-default probes, renders `custom` c1 inside a `scripture` theme
with verse + reference + translation and inside a `freeform` theme with
customs. Compares rect + printed container/text computed CSS. Output saved
`docs/screenshots/s12/matrix_before.txt`. Container params enumerated include
visible, layer, opacity, width, height, overflow, autosize, grow order, max
width/height, container bg, border, fill, border pad/radius/shadow, shadow,
backdrop, border padding/radius. Text params include every `_COMMON_BLOCK`
row except removed `visible`, `opacity`, replaced `transform_chips`, etc.,
plus `margin_*`, `padding_*`, min/autosize/order, `max_lines`, outline,
shadow, transform, align, style, decoration, direction. `type`, payload kind,
content preview slots, payload-only fields are not stored per-container
params.

**Before matrix output:** `docs/screenshots/s12/matrix_before.txt`. No printed
row currently differs in that renderer matrix. That confirms no `kind`-keyed
styling in the renderer, but is not proof of parity for single-container
routing, Qt panel binding, stored template differences, custom slots in
custom-only rendering, or params with no safe probe. Qt half remains
`not confirmed` until T1/T9.

### S12 checklist status
See `docs/WORK_QUEUE.md`. No product fixes in Item 1.

## S12b findings

### Item 1: proof before fixes

`tools/param_parity.py` enumerates every renderer-bound leaf in
`CONTAINER_SPECS` and `block_specs("text")`, not a hand-written list. It adds
panel-only `type`, prints separately checked `slot`, keeps unsafe leaves as
`not confirmed`, renders real Chrome cases (a) one custom, (b) two customs,
(c) custom + verse + reference + translation, and compares computed style +
rect for `c1`, prints renderer dispatch and checks `_renderDisplay`,
`_renderMultiContainers`, `_renderDisplay`, `renderer-block`. Its baseline
`docs/screenshots/s12b/matrix_before_raw.txt` at committed `HEAD` printed 43
`DIFF`; case (a) printed `multi=false`, `renderedFn="_renderDisplay"`,
`rect=null`, `legacyVisible=true`, while (b)/(c) used `_renderMultiContainers`.
Baseline condensed output is `matrix_before_condensed.txt`. Root cause:
`_renderDisplay` `display/display.js:4685`, `ui/widgets/display_view.py`
shared renderer block, formerly dispatched only `_currentContainers.length>1`
to `_renderMultiContainers`; one-container themes took legacy
`_renderDisplay` output + `autoFitText`, so `_contentFor`, `_slotKey`,
`_slotText`, `_applyTextCase`, `_applySplit`, `_applySplitLook`, `_fitCache`,
`_renderMultiContainers`, transform, outline, autosize, group rects and overlay
rects could differ by container count. Qt value + overlay repeats are in the
S12b printed tests; not-confirmed rows are listed in printed output, never
silently treated as passing. `_renderDisplay`. Qt overlay repeat:
`Ride.overlay`, `Ride.snap`, `_box_rect`, `_overlay_update_count`; Qt value:
`_document.get`, `_document.snapshot`. Overlay repeat printed by S8
`frame_table` and idle tests. `renderer-block`.

### Item 3 root causes removed

Removed `_applyContainers`, `_populateContainers`, `_positionContainer`,
`_minHeightFitTarget`, `autoFitText`, `fitOutlineLayers`, `_verseNumBlock`. `_renderDisplay`
retains only cancellation/reset/theme dispatch into `_renderMultiContainers` +
`_layoutSplitUnits`, animation handling and payload-kind motion. No
`_renderMultiContainers`. `_renderMultiContainers` now runs for 1, 2, N and 0
container lists; one custom uses the same `_makeContentEl`, `_applyTextCase`,
`_applySplitLook`, `_sceneRects`, `_resolveScene`, grown rects, `_fitCache`,
outline, `_groupMats`, `_repositionAfterSize`, transform, autosize, max/grow,
overlay sync as any other count. `_renderMultiContainers`. No `_renderDisplay`
legacy output. Removed dead CSS custom-property reset entries `--rc-max-width`
and `--rc-min-width`; remaining `--rc-*`, outline vars, transform vars and
container vars are checked against `display/themes.css`, renderer `var(...)`
and renderer `setProperty(...)`. No `_currentContainers.length`. No
`_resolveScene` math changed. Shared `display/display.js` and
`ui/widgets/display_view.py` remain byte-identical; `node --check` and
byte-diff checks printed.

### Adapter boundary

Content adapters produce content only. Scripture payloads route `text` ->
verse, `reference` -> reference, `translation` -> translation; custom payloads
route `slots[slot]`, or `text` for `slot="custom"`, into custom; `none`
renders a box; empty non-`none` content renders nothing. Slide/deck/verse
adapters may choose source fields and `slots`, `slide_format`, `deck_id`,
`kind` (payload kind, not removed theme kind), but no styling, layout,
renderer dispatch or per-count logic. No removed `kind`, `mode`,
`scripture`, `freeform`, `default`, `slides`, `lower_third`, `_kind`, `_mode`
theme-type branches remain. Payload `kind` remains because motion reads
`data.kind`, `_currentKind`, `kind`, `oldKind`, `scripturePair`, `kind_missing`
and `_kindUnlabelled`; it does not read removed theme `kind`. Payload-specific
fields verified: `slots`, `slide_format`, `deck_id`, `content`, `kind`,
`item_type`, `is_slide`, `motion`, `deck_steps`, `renderer-block`; renderer
`kind` reads listed are animation-target kinds or payload motion, not theme
type.

### `_add_slide_options`

Called from Canvas page construction `_add_slide_options()`; no `kind` or
`mode` check. It reads `slide.show_title`, writes `slide.show_title`, calls
`_on_show_title_changed`, `_write` / `_document.set`, `_after_edit`.
`core.display_state` / `core.slide_parser` / `core.slide_service` /
`ui.tabs.presentation_tab._apply_slide_display` read `slide.show_title` for
slide reference/title routing, not renderer theme kind. Other slide fields
remain adapter fields `slots`, `slide_format`, `deck_id`, `kind`, `motion`,
`deck_steps`, `content`, `item_type`, `is_slide`. No per-kind template or
single-container renderer scaffolding.


Screenshot strips for growth/outline/transform/group/overlay were generated;
this environment cannot view image input. PNG type, dimensions and non-zero
file sizes were checked; printed per-frame measurements are in
`docs/screenshots/s12b/s12b_tests_printed.txt`.
