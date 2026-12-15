# Panel Organization — parameter tiers

How a Theme Designer panel is arranged so it reads as a short list of
parameters instead of a wall of fields: what counts as a parameter, what
belongs tucked under one, where its control sits, and how to refine the next
panel without changing a single stored value.

The Container panel is the worked example. It was reorganized first; every
other panel follows the same procedure (§4) before it is touched.

---

## 1. The test: parameter or subparameter

Ask one question of every control:

> Does this control mean anything without another control, or does it only
> refine that control?

If **yes**, it is a **subparameter**. If **no**, it is a **parameter**.

The test is about meaning, not about how the value is stored or how often it is
used. A control that is technically independent but meaningless on its own is a
subparameter; a control that looks small but stands alone is a parameter.

### The second test: does the control still change the render?

> If a control changes what the display paints, it is never disabled.

Disabling is reserved for a control whose only effect is already decided by
something else. A control that still affects the output stays live even when
the *other* thing it looks related to is off — "Border: none" removes an
outline stroke, not the border layer. Fill, Pad, Radius and Border shadow all
paint on that layer, so all four stay editable at every Border value. See §3,
decision 6.

### Container examples

| Control | Verdict | Why |
|---|---|---|
| `width` | Parameter | A size in its own right. |
| `min_width` | Subparameter of Width | Nothing to minimize until a width exists. |
| `max_width` | Subparameter of Width | Same. |
| `height`, `min_height`, `max_height` | Parameter + two subparameters | Same reasoning as Width. |
| `border` | Parameter | The border itself (style, width, colour, sides). |
| `background` ("Border fill") | Subparameter of Border | It is the paint inside the border shape. |
| `border_padding` ("Border pad") | Subparameter of Border | The gap between the edge and the border. |
| `border_radius` | Subparameter of Border | It shapes the border layer and nothing else; the container stays a rectangle — see decision 1. |
| `border_shadow` | Subparameter of Border | The shadow of the border layer's shape; meaningless without that shape. |
| `visible`, `layer`, `opacity` | Parameters | Each stands on its own. |
| `overflow`, `box_shadow`, `backdrop_filter` | Parameters | Independent effects. `box_shadow` shadows the container rectangle. |
| `position.mode` | Parameter | Which placement model the container uses; it stands alone. |
| `position.canvas` / `position.edge` | Parameters under Position | Two answers to the same question (where does the pin go), so they are two rows of one heading rather than two headings. Only the active mode's rows are shown; both payloads stay stored. |
| `container id` | **Parameter** (Identity) | The container's one name; edited through the selector's Rename. |
| `type` | **Parameter** (Identity) | What the container shows, so it sits with the container's identity; one pill group, no dropdown. |
| `slot` | Subparameter of Type | It only names a slot for `custom`; it has no meaning for the other four types. |
| `show_verse_numbers` | Subparameter of Type | It only applies to `verse`; the number's look lives in the Stage bar's text panel (Verse numbers). |
| `group_background`, `group_padding`, `group_padding_px` | **Share background** + subparameters on the **Group tab** | They describe a group mat. Prompt O moves **Share background** off the container Position panel onto the Group page. The stored fields (on the trunk) and rendering are unchanged. |
| `groups.<trunk>` | Separate **Group** page, opened from the Groups list beside the Stage | A **group dropdown** plus Identity (name), Visible, Layer, Opacity, Fill, Border, Effects, optional padding, **Share background**, and **Position**. No text properties and no Size. Prompt O removes all group controls from the Container page. Group Position has no Mode switch and no Point/Edge: only a nine-point Align grid and Offset X / Offset Y; the matching virtual group point is pinned; editing translates the trunk only; nothing jumps. `positionDriver` is legacy-only. Groups never appear in the containers list. |
| `label` | Not a control | It only repeated the id; the field is kept in the document, the row is gone (§3). |

The trap is grouping by *topic* instead of by *dependency*. "Border padding"
lives near the border, but that is not why it is nested: it is nested because
it has no meaning without a border to pad.

---

## 2. The three tiers

| Tier | Widget | What it is | UI pattern |
|---|---|---|---|
| 1 | `PropertySection` | Group heading | A row with a chevron and a caption-cased title. Collapsible; open state remembered per panel. It is a label organizer, never a value. |
| 2 | `PropertyRow` | Parameter | Label + control, always visible once its heading is open. If the parameter has subparameters, it carries a disclosure chevron in the leading gutter. If it has none, it carries an empty gutter and no chevron. |
| 3 | `ParamGroup` body | Subparameters | Rows of the same height, in the same label/control grid, indented one step and hung from a hairline guide under the chevron. Revealed and hidden by the parameter's chevron. |

Implementation:

- `ui/theme_kit/property_row.py` — `PropertySection` (Tier 1), `PropertyRow`
  with `set_disclosure(enabled, expanded=..., reserve=...)` (Tier 2).
- `ui/theme_kit/param_group.py` — `ParamGroup` (Tier 2 row + Tier 3 body),
  `SUB_INDENT`, `GUIDE_X`.
- `ui/theme_kit/panel_state.py` — per-panel open state in the settings table
  under `ui.designer.panel.<panel>` as JSON `{"group": expanded}`. Missing
  entries fall back to the spec default, so a new group needs no migration.

> **Removed in round 2:** the `DISCLOSURE_GUTTER`/`SUB_INDENT`/`GUIDE_X` values
> quoted in the round-1 version of this document (16/28/14 px) no longer
> describe the layout. The grid is now the three constants below.

### The grid

Three numbers, defined once in `ui/theme_kit/panel_layout.py`:

| Constant | Value | Meaning |
|---|---|---|
| `PANEL_PAD` | 8 px | Left and right margin of the panel, outside every heading. |
| `TIER_STEP` | 12 px | How far each tier steps in from the one above it. |
| `GUTTER` | 12 px | The arrow slot at the left of every row; reserved even when the row has no arrow. |

A row's edge and its label's x follow from the tier alone:

```
edge(N)    = PANEL_PAD + (N - 1) * TIER_STEP
label_x(N) = edge(N) + GUTTER
```

With the defaults that is **Tier 1 label 20, Tier 2 label 32, Tier 3 label 44**
in panel coordinates (the scroll host starts at `PANEL_PAD`, so the same rows
measure 12 / 24 / 36 inside the host).

Every child label sits strictly right of its parent's label, and a Tier-3 row
reserves the gutter even though it has no arrow, so its label never collapses
back to the Tier-2 position.

How the builder produces it:

- The panel's root layout uses `PANEL_PAD` on both sides.
- A tiered `_SectionHeader` draws its chevron at x=0 and its text at `GUTTER`,
  so the heading text itself lands on `label_x(1)`.
- A tiered `PropertySection` body indents `TIER_STEP`.
- `PropertyRow` reserves `GUTTER` for the arrow and keeps its label after it.
- `param_group.SUB_INDENT == TIER_STEP`, `param_group.GUIDE_X == GUTTER // 2`.

**If the panel feels too narrow, change `TIER_STEP` and `GUTTER` here and
nothing else.** The row chrome, section body, parameter body and stacked-control
indent all read these three values; nothing else may hardcode a tier offset.

Width budget at the minimum panel width (240 px): 8 px inset on each side and a
permanently reserved 8 px scroll lane leave 216 px of content. The block page's
four-side rows need 214 px, so the properties panel reserves and styles its own
lane (`reserve_scrollbar_lane` + the token scrollbar QSS) instead of letting the
platform's 14 px bar appear the moment content overflows. Re-run
`tests/test_theme_designer_columns.py` after touching any of this.

### Controls: inline or stacked

Two placements, decided by the control, not by the page:

| Placement | Which controls | Where the control sits |
|---|---|---|
| **Inline** | Number fields and small toggles (switches, chips) | The shared value column: the same x on every row of the same tier. |
| **Stacked** | Dropdowns (`enum`), colour and paint boxes, text inputs, and the compound Border, Shadow and Backdrop editors — plus the Identity selector | Starts at **its label's left edge** and runs to the right margin. |

Why: at 240 px a dropdown or a colour box in the value column is narrower than
its own content, while the label above it already names the field. Stacking
gives the control the full row and keeps the reading order label → control.

The page builder decides placement in one place (`_stacked()` in
`property_editor.py`), from the control kind plus an explicit `"full": True` in
the spec. A panel does not get to choose per row by hand.

Measured rule (pinned by tests):

- Every stacked control's left edge equals its label's left edge.
- Every inline control shares one x per tier, and the Tier-3 inline column is
  exactly `TIER_STEP` right of the Tier-2 column.

### Size semantics: preferred, min, max

`width` / `height` are the **preferred** size; `min_*` / `max_*` bound them.

- **On edit, the bound moves — not the field.** Raising Min above Max raises
  Max; lowering Max below Min lowers Min. Never silently clamp the control the
  operator is dragging; the other bound follows.
- **Width/Height are kept between Min and Max on their own edit only.** Typing
  900 px into Width with a 400 px Max writes 400 px, visibly.
- **Only same units are compared.** px with px; a `%`, `auto` or unset bound is
  skipped, so a percent Max never bounds a pixel Width.
- **Loading never rewrites stored values.** If Min/Max push the preferred size
  somewhere else, the authored value stays and the row carries a warning marker
  — `Renders as 400px` (with a tooltip) — so the operator can see the
  difference without the document changing.
- The labels stay **Width** and **Height**; their tooltip reads
  *"Preferred size. Kept between Min and Max."*
- There is no dynamic-bound provider on these rows any more: a provider clamps
  the field being edited, which cannot express "raising Min raises Max".

---

## 3. Worked example: the Container panel

### Finished layout

```
Identity      Container (selector) + Rename   [parameter: identity control]
              Type                             [parameter: five-pill group; one row]
              └ Slot                           [subparameter; custom only]
              └ Verse numbers                  [subparameter switch, inline; verse only]
              └ This container shows no text.  [note; replaces the text rows at none]
              · Kind note                      [note; describes Kind, not Label]
Visibility    Visible                          [parameter, inline]
              Layer                            [parameter, inline]
              Opacity                          [parameter, inline]
Size          Width                            [parameter, chevron, inline]
              └ Min                            [subparameter, default collapsed]
              └ Max                            [subparameter]
              Height                           [parameter, chevron, inline]
              └ Min                            [subparameter, default collapsed]
              └ Max                            [subparameter]
              Overflow                         [parameter, stacked]
Position      Mode                             [parameter, stacked: Canvas / Edge]
              Tie not applied: …               [note; only on a dangling tie]
              Tie to                           [parameter, stacked: Canvas / an id; edge only]
              Align                            [parameter, inline: 3×3 canvas-anchor grid;
                                                canvas mode — sets both points, zeroes offsets]
              Point                            [parameter, stacked: the nine points of
                                                this box; edge mode only; "My point" on a tie]
              Canvas point                     [parameter, stacked: nine-point canvas
                                                target; edge + canvas only; replaces Edge]
              X / Y                            [parameters, inline; canvas: signed offsets;
                                                edge + canvas: edge.x / edge.y;
                                                −10000–10000, clamped, no popup]
              Target point                     [parameter, stacked; tie only]
              X / Y                            [tie: both visible together; Prompt P replaces d + Direction]
(Prompt O: no Group section and no Share background on the Container page; no
 group Mode/Point/Edge here.)
Fill          Container bg                     [parameter, stacked paint]
Border        Border (style)                   [parameter, chevron, stacked,
                                                default expanded]
              └ Fill                           [subparameter: border fill, stacked]
              └ Pad                            [subparameter, inline]
              └ Radius                         [subparameter, inline]
              └ Border shadow                  [subparameter, stacked]
Effects       Shadow                           [parameter, stacked; the container
                                                shadow — hidden while Container bg
                                                is None]
              Backdrop                         [parameter, stacked, blur px]
```

**Selection rebinds, it does not rebuild.** The container page, the Stage text
page and the animation panel are built once. Selecting another container keeps
their rows and sections, repoints the bindings at the new container and loads
the new values with change signals suppressed, so no document write or undo step
is created. Type-specific rows (Slot, Verse nums, the none note) and the
group-background rows are built for every container and only shown for the one
that owns them. A panel rebuilds only when its row structure genuinely differs
(a shared-background member replaces its paint rows with a note, and a
shared-background root's rows cannot be reused by a member). Closed bodies are
lazy: the Split editor and each animation card's body are created on first
expand; reopened state is preserved across selections.

There is no Shape heading any more (round 3). Radius shapes the border layer,
which Border owns, so it lives there, after Pad, and keeps its stored key
(`border_radius`), its default, its px unit and its drag scrub.

The Border popup does not offer a radius of its own. It used to carry a base
and a per-side "Radius" that wrote `border.radius`, while the container's
`border_radius` wins in the renderer — so the popup control changed nothing on
screen. Both are gone (round 3b); a stored `border.radius` is preserved
untouched and is simply no longer editable there.

**Position (round 4, Prompt N; Prompt O).** Canvas mode has one choice and
offsets: the 3×3 **Align** grid names a point of the canvas **and** sets the
matching container point; **no separate Canvas-mode Point dropdown**; X/Y are
signed offsets (positive inward from an edge anchor, right/down from a middle
anchor). Edge mode keeps **Point** (nine) and, for a canvas target, **Canvas
point** (nine) + X/Y; `d` is replaced by X/Y; old four-edge values map with
identical rects. Both payloads stay in the file so switching back restores
them. Dragging on the Stage rewrites only the offsets; the anchor and point
never move, and the box grows away from the point on any resize. The canvas
edges are the single source of the arithmetic
(`container_geometry.resolve_origin` and `_modelPosition` in both JS
renderers); the panel only seeds and displays it. A container with no payload
keeps the legacy anchor arithmetic and is never rewritten on load; its
rectangle is shown as a top-left pin and the first edit stores the model.

Only the active mode's rows are shown. The 3×3 grid is **dormant** (no
selection) whenever the canvas anchor is free; clicking a cell sets it, sets
the box point to the same, and zeroes the offsets (re-clicking zeroes again).
Editing X/Y changes an offset; it never moves the grid or point. **Prompt O: a
container edit never changes group state or `positionDriver`.**

**Position (rounds 5–6).** A container-targeted edge is a tie: the box keeps its
size and takes its origin from the target. `Tie to` picks the target,
`Target point` picks the point on it, `Direction` says which axis the distance
is spent along, and **Canvas point** pins one of nine canvas points. The rows are hidden when
they cannot apply and keep their values, the resolver is still the single one
in both languages, and the reasoning is decision 10 below
(`docs/theme_designer_spec.md` §9.7.2 holds the rule set).

### Old → new names

Renaming happened only where nesting made the old name redundant. Nothing else
changed.

| Old label | New label | Where |
|---|---|---|
| Border fill | **Fill** | Border ▸ subparameter |
| Border pad | **Pad** | Border ▸ subparameter |
| Min width | **Min** | Size ▸ Width ▸ subparameter |
| Max width | **Max** | Size ▸ Width ▸ subparameter |
| Min height | **Min** | Size ▸ Height ▸ subparameter |
| Max height | **Max** | Size ▸ Height ▸ subparameter |
| **Label** | **removed** (row only) | Identity; the stored `label` field survives — see decision 4 |
| — | **Type** (+ Slot / Verse numbers) | New in round 7, directly under Rename; the five content types replace the multi-block container |
| — | **Share background** | New in round 7; **Prompt O moves it to the Group page** |
| Radius | **Radius**, moved | From the Shape heading to Border ▸ subparameter, after Pad |
| — | **Position** heading | New in round 4, between Size and Fill (`position.mode` / `canvas` / `edge`) |
| Corner radius (in the Border popup) | **removed** | Duplicate of Radius; it wrote `border.radius`, which the container's `border_radius` overrides — see decision 1 |
| Container bg, Layer, Visible, Opacity, Overflow, Shadow, Backdrop, Border | unchanged | — |
| — | **Border shadow** | New Border ▸ subparameter (`border_shadow`) |

### Behaviour that did not change

- Every existing value, schema default, "Inherit" state and drag-scrub
  behaviour is identical; the document round-trips byte-identically through
  load → snapshot.
- Width and Height were added as *editable parameters* on this page. They were
  previously editable only in the workspace geometry panel. Min/Max cannot be
  nested under a parent that the page does not show, so the parent had to be
  present. Both write the same keys the workspace writes.
- Min/Max no longer clamp each other through limit providers; they cross-clamp
  on edit (§2, size semantics).

### The decisions, as resolved

**1. Radius sits under Border, after Pad.** *Resolved (round 3): a Tier-3
subparameter of Border. The Shape heading is gone.*

Round 2 put Radius in its own Shape heading because it looked independent.
It is not: the renderer applies `border_radius` to `.rc-border-layer` only and
sets the container's own radius to `0`, so a radius is a property of the
border shape. It therefore belongs to Border, hangs from it like Pad, and
keeps its stored key, its default and its scrub. Nothing about the stored
document changed — only where the row sits.

**2. Border ▸ Fill and Pad are never disabled.** *Resolved (round 3): the
"Border is none" gate is removed; so is its reason text.*

The border layer always exists. `Border = none` means "no outline stroke" and
nothing else: the fill, the pad, the radius and the border shadow all still
change what the display paints. Round 2 disabled Fill and Pad in that state,
which made two working controls unreachable, and the disable also explained
the dead-drag bug: the mounted `NumberField` was disabled after the first
edit while the row label kept its scrub cursor, and `_begin_label_scrub`
silently returns for a disabled control. See decision 6.

**3. Headings are collapsible and remember their open state.** *Resolved: yes,
per panel.*

State is stored per panel in the settings table, keyed by the heading's
`state_key` and the disclosure group's `state_key` (`"border"`,
`"size.width"`). New groups open to their spec default, so no migration is
needed when a group is added.

**4. The Label row is gone; the selector is the identity surface.**
*Resolved: one name for the id, renamed in place.*

A container had two names — `id` and `label` — and the Label row edited the
second one. Renaming the id was impossible in the Designer, and the label
usually just repeated the id. Now:

- The selector dropdown picks the container; **Rename** beside it starts an
  inline edit of the selected container's id. Enter commits, Esc cancels, and
  the button becomes Cancel while editing.
- Validation is the schema's: trimmed, non-empty, unique among containers, and
  matching `^[a-z][a-z0-9_-]{0,31}$` (`theme_schema.valid_container_id`,
  `CONTAINER_ID_MAX_LENGTH = 32`). A rejected id shows its reason inline and
  keeps the edit open. The Designer validates *before* writing because
  `normalize_theme` silently renames an invalid id to `containerN` at render
  time — a theme that rendered fine could otherwise be saved under a different
  id than the one on screen.
- A rename rewrites `containers[i].id` and every reference to the old id in one
  step. The document stores the id only on the container itself, but the rewrite
  also walks `container` / `container_id` / `containerId` keys anywhere in the
  document (typed targets, nested lists) so an older or hand-edited file cannot
  keep a dangling reference.
- `label` follows the new id **only when it was empty or equal to the old id**;
  a custom label is the operator's and is preserved.
- **One undo.** The Designer has no undo stack. "One undo" is implemented as one
  atomic `ThemeDocument` revision with a single `changed` emission, so a save, a
  preview refresh or a JSON export can never observe a half-renamed document.
- `main` is **not** reserved. Only `SAFE_THEME` and the migration defaults use
  it; the renderer builds `rc-cont-<id>` DOM ids and `theme_compat` falls back
  to the first container id, then `"main"`. Renaming away from, or back to,
  `main` is safe.
- The stored `label` field stays in the document even though it has no row: the
  canvas badge and its accessible name read it (`ContainerBox.title()`), and
  dropping it would rewrite files. The Kind note stays too — it describes Kind,
  not Label.

**5. Adding a container starts with a name.** *Resolved: ask first, then slug.*

**6. Never disable a control that still changes the render.** *Resolved
(round 3): the one gating rule for every panel.*

A control is disabled only when its effect is already decided by another
control (nothing it can write would change the output). "Looks related to X,
and X is off" is not enough. Round 3's bug was exactly that mistake: Border
was `none`, so Fill and Pad were disabled, but the renderer still painted the
border fill and still inset the layer by the pad. A rule of thumb: read the
renderer before adding `set_disabled_reason`. If the renderer reads the value
unconditionally, the row must stay live.

The mirror rule for the UI's *visibility*: a control whose value only matters
in one state may be hidden in the other, but the value is kept. The two
shadows follow this: `box_shadow` is shown only while `container_background`
paints, `border_shadow` only while it does not (decision 7).

**7. Exactly one shadow paints, and the UI shows that one.** *Resolved
(round 3).*

- `container_background` has a paint → the container is a rectangle, so the
  **Container shadow** (`box_shadow`, Effects) paints and the Border shadow
  row is hidden.
- `container_background` is None → the shape is the border layer, so the
  **Border shadow** (`border_shadow`, Border ▸ subparameter) paints and the
  Container shadow row is hidden.
- Hiding a row never clears its value, and the renderer only ever paints the
  shadow whose row is visible.
- The border shadow is drawn by a host element that is a *sibling* of the
  container on `#stage`, at the border layer's rect (inset by Pad, shaped by
  Radius). A child would be clipped by the container's `overflow: hidden` and
  by its bounds; the whole point is that the shadow reaches the canvas.
- "Container bg is None" means the paint field's **None** option. The editor
  and the renderer share one rule: absent, `none`, `transparent`, and a colour
  with alpha 0 all count as no paint.

**8. Position is a pin, and the panel edits exactly one pin.** *Resolved
(round 4): nine pin points, two modes, one resolver.*

A container had an anchor plus offsets whose meaning changed per keyword: with
`center` the offsets were measured from the box's centre, with `top_right` from
its right edge, and `fill` overrode the size entirely. There was no way to say
"keep this corner where it is" that survived a resize, which is what the 1920×
1080 clipping bug was really about — position and size disagreeing.

The model is a pin: pick one of nine points of the box, then say where on the
canvas that point goes. Resizing grows the box around the pin, so a centred
container stays centred and a flush one stays flush, by construction.

- **Storage is additive.** `position.mode` / `canvas` / `edge` join the legacy
  `anchor`/`x`/`y`, which are never removed, so no format bump is needed and an
  older renderer still reads the file. Both mode payloads stay in the file;
  only `mode` decides what renders.
- **Legacy files are not rewritten.** With no payload the old anchor
  arithmetic still runs (a legacy centred panel keeps tracking a resize). The
  panel shows that rectangle as a top-left pin and stores the model on the
  first position edit.
- **One resolver.** `container_geometry.resolve_origin` for the Designer and
  the canvas, `_modelPosition` in `display/display.js` and in the mirror in
  `ui/widgets/display_view.py` for the renderers; one case table in
  `tests/test_theme_designer_position.py` runs through all three.
- **No clamping in the resolver.** Negative and off-canvas pins are valid
  positions; the operator can hang a panel half off the canvas on purpose. The
  number boxes clamp their *inputs* to the shared bounds (§5.1.3 of the file
  reference), and a loaded out-of-range value is clamped for display without
  rewriting the file.
- **One edit, one change.** Every edit, including the mode switch, writes the
  whole `position` object at one path (the same "one undo" rule as decision 4).
- **Nothing is disabled.** X, Y and the pin point stay live while the canvas
  anchor is set; they edit the offset / the box's own point and keep the grid.
- **Canvas anchor and point are separate.** The 3×3 grid picks the point of the
  canvas; Point picks the point of the box; their signed gap is X/Y. A Stage
  drag changes only that gap.
- **The workspace follows.** A container with the model shows the pin in its
  X/Y fields and is moved by the canvas drag through the same writer; selecting
  Fill in the workspace anchor drops the model so the legacy stretch applies.

The strip's **+** opens a validated one-field dialog. The typed name becomes the
label; `container_id_from_name` derives the id (lowercase; runs of unsupported
characters become one `-`; leading/trailing `-`/`_` stripped; a `c-` prefix when
it does not start with a letter; truncated to 32). A name that slugs to nothing
or collides with an existing id is refused with the reason inline and the dialog
stays open. Programmatic `add_container()` keeps the old generated
`containerN` behaviour.

**9. A multi-field popover behaves like one editor.** *Resolved: the Border
surface commits every field and stays open until it is dismissed.*

`_BorderPopover._on_committed` emitted the value and then called `close()`, so
the first committed field took the whole surface down: the width landed, and
the style, the colour and every per-side override each needed a fresh visit.
A border could never be finished in one pass, and a colour edit closed the
popover before the style could be set.

- **A commit writes through and keeps the surface open.** The popover closes
  only when it is dismissed: click away, Esc, or a second click on its field.
  That is the contract `ColorField`, `PaintField` and `ShadowField` already
  followed, so the Border surface now matches them.
- **Single-choice surfaces still close on the pick.** The dropdown, the easing
  picker and the sample list end their gesture with the choice; there is
  nothing left to edit.
- **The mode switch commits.** It used to be a preview only, because a commit
  closed the surface; that made "None" a lie — it painted, the dismiss rewound
  it, and the border came back. A switch is now one more committed edit, and
  switching to None leaves the container without a border.
- **Cancel semantics are kept for in-flight values.** A drag that never
  committed (scrub in progress, keystroke not yet applied) still rewinds on
  dismissal. The surface tracks the preview separately (`_preview_open`) so
  committed values are never rewound with it.
- **A base edit owns the base, a side edit owns that side.** The base row
  writes the base only, and the side row stores just the keys it changes
  relative to the base the operator sees. Selecting a side no longer rewrites
  the base row (or seeds the side row) from the value the popover opened with
  — which had reset a border opened as "none" to 1px / Solid / currentColor
  the moment a side was clicked. A base edit made while a side is selected no
  longer bakes the seeded side values into `sides` either.
- **A side edit previews live.** A scrub updates the fields, not the model, so
  a preview composed from the committed `sides` dropped the side being
  dragged and the renderer kept painting the old border until the release.
  Previews fold the selected side's in-flight value in.
- **The panel does not rebuild on commit.** `_after_edit` re-syncs fields and
  the notice, never the row tree, so the field that owns the popover survives
  the edit the popover just made.
- **A commit is deduped against the store, never against the live value.**
  The preview path advances `_value` on every pointer move, so
  `ColorField._on_popover_committed` comparing with `_value` returned early
  for the colour the drag had just previewed: the swatch and the hex text
  showed the new colour while the theme kept the old one, and a per-side
  colour never left the popover. It now tracks `_committed_value` (as
  `PaintField` already did), so a release — or a close after a drag — writes
  what the field shows, while an unchanged dismissal still writes nothing.
- **Each row commits its own half of the value.** `BorderEditor` routed every
  field through one handler that re-derived the side override, so a base edit
  made while a side was selected froze the seeded side values (the old base
  width, plus an always-present colour) into `sides`. Base fields now write
  the base only; the side row owns the selected side and stores just the keys
  it actually changes, so an untouched side keeps following the base.

**10. A tie is one name and one switch; the group is a read-only sentence.**
*Resolved (rounds 5–6).*

The Position heading grew from one pin to a pin plus an optional relationship
with another container. The rows follow the same tier rules as the rest of the
panel rather than inventing a second layout:

- **A row whose value only matters in one state is hidden in the other**, and
  the value is kept (decision 6's mirror rule). `Tie to` appears in Edge mode
  only and only when there is someone to tie to; `Target point`, `Direction`
  and `Group` appear only on a tie; `Edge` disappears once the target is a
  container, because a tie measures from the target, not the canvas.
- **Stacked vs inline is decided by content width, not by importance.**
  `Tie to` and `Target point` hold variable-width names and get the full
  column; `Direction` is two words and `Distance` is one field, so they stay
  inline; `Group` is a switch whose label is the whole sentence, so it takes
  the row.
- **A refusal is shown, not hidden.** A container whose tie would close a loop
  stays in the `Tie to` list, greyed, with its reason on the row — the
  operator's question is "why can't I pick this", and hiding the entry never
  answers it.
- **The switch names its target.** `Align as one group with <id>` is the only
  text; there is no separate heading to keep in sync. The root then carries a
  section-level sentence, `Aligned as a group with b, c`, listing the other
  members. It is a note, not a row: no chrome, no focus, never editable.
- **Ticking may move the group, and nothing compensates for it.** The flag is
  the whole edit, in one revision (decision 4's "one undo"). The group is
  placed by its bounding box from then on, so the movement *is* the result;
  seeding or compensating would only make the first drag behave differently
  from every later one.

**Prompt O supersedes the group-join wording above.** There is no `Group`
switch on a tie; groups are derived, **groups are never tie targets**, and the
container-target tie rows are Point / Tie to / Target point / Direction /
Distance. Container-target ties keep their existing four-edge behaviour when
asked; the nine-point `canvasPoint` + X/Y applies to a **canvas** target.

---

## 3.1 The Stage surface layout (round 8)

The centre column is one **Stage**: the real renderer with a transparent
editing layer. The sidebar keeps the same tier rules; only its pages and the
bar beside the Stage changed.

```
┌──────────────┬───────────────────────────────┬──────────────┐
│ sidebar      │ Stage (real DisplayView)      │ Animations / │
│ Canvas       │  resolved outlines · handles │ JSON         │
│ Container    │  tie ropes · zoom / Fit       │              │
│              ├───────────────────────────────┤              │
│              │ [containers list]             │              │
│              │ [text style of the selection] │              │
└──────────────┴───────────────────────────────┴──────────────┘
```

- **Sidebar pages**: Canvas and Container only. The Blocks page and its
  Body/Text sub-tabs are removed; every text parameter is in the Stage bar.
- **Group frames follow the rendered members.** A group frame, its points and
  its tie ropes are drawn from the renderer's painted member rects when a
  member grew or shrank through autosize, otherwise from the resolved box.
  The stored height is never written by that follow; when the text shrinks the
  frame shrinks back from the same source.
- **Stage bar** (256 px, right of the canvas): the containers list (the only
  add/duplicate/delete/reorder/visibility surface), then the selected
  container's text style. The text style is the same `ThemePropertyEditor`
  mounted in `text_only=True`: Tier-1 `PropertySection` headings, the same
  `PropertyRow` grid, the same remembered open state under
  `ui.designer.panel.*`.
- **Body folded in**: `blocks.body.valign` and `gap` are rows of **Layout**.
  Container inside padding is the Box `blocks.text.padding*` group. Nothing
  else reads Body: the renderer reads it to place the container's own text,
  and nothing in the whole-view chrome does.
- **Geometry removed**: Anchor, X, Y, Width, Height, Layer and Visible are all
  in the sidebar's Container page (Position / Size / Visibility). The bar does
  not repeat them.

### Opacity + Font truth (S2)

- **Opacity** is an integer percent, `0`-`100`, with a `"%"` suffix; stored
  value stays a number `0`-`1`, rounded to two decimals on write
  (50% stores `0.5`, 33% stores `0.33`); absent key renders `1` and shows
  `100%`; clamped `0`-`100`; non-numeric reverts; no schema change. Shared
  `core.theme_schema.effective_opacity`. Applies to `containers.N.opacity`,
  `groups.X.opacity`, `blocks.*.opacity`, `blocks.text.verse_num.opacity`.
- **Visible** shows effective state: absent key = visible = on; shared
  `core.theme_schema.effective_visible`; renderer agrees. `visible` absent
  on old raw docs no longer reads off.
- **Font** is a searchable `CompactDropdown` of installed `QFontDatabase`
  families (de-duplicated, sorted, no `@`/hidden; built once per session);
  stored value is a CSS font stack; picking keeps the fallback tail; an
  uninstalled first family shows `(not installed)`; never rewritten on load.
  Replaces the Font text box (kind `font_family`, not `text`).

### S3b container autosize + caption

- Container `autosize`: standalone **Max width** / **Max height** under the
  Autosize switch (moved out of Width/Height subs); reuse `max_width` /
  `max_height`; shown when on; effective `effective_container_autosize`;
  old max + no key => on; not rewritten; one revision; Ctrl+Z. No layout
  math.
- Text Resize order: one-line caption "Font shrinks first." / "Container
  grows first."; min size + Resize order not built when Autosize off; built
  on first switch-on (lazy); keyed; no rebuild.

### Stage text panel sections (S1)

The Stage bar text panel groups its `blocks.text.*` / `blocks.body.*` rows
into six collapsible **`PropertySection`** Tier-1 headings (same component,
look and remembered open state as the left pane; key namespace
`ui.designer.panel.container`, `text.*` keys). No row is added, removed or
re-valued; only which section it sits in changes. Cold sections build their
rows lazily on first open. Selecting another container rebinds bound rows by
key; sections are not rebuilt; open/closed state survives switching containers
and tabs in the session. Then **SPLIT**, **LAYOUT** and **VERSE NUMBERS** are
kept unchanged below these, in that order (SPLIT = collapsible `Split`, lazy
`SplitEditor`, expanded iff a `split` is stored; LAYOUT = `blocks.body.*`;
VERSE NUMBERS = `blocks.text.verse_num.*`, verse with `show_verse_numbers` on; the three keep their
current defaults + remembered state). Order within a group follows the table.

| # | Section (header) | `state_key` | Default | Rows (label → stored path) |
|---|---|---|---|---|
| 1 | **Visibility** | `text.visibility` | collapsed | Visible → `blocks.text.visible`; Opacity → `blocks.text.opacity` |
| 2 | **Font** | `text.font` | **expanded** | Font → `blocks.text.font_family`; Weight → `blocks.text.weight`; Style → `blocks.text.font_style`; Size → `blocks.text.size`; Min size → `blocks.text.min_size`; Autosize → `blocks.text.autosize` |
| 3 | **Color** | `text.color` | collapsed | Color → `blocks.text.color` |
| 4 | **Spacing** | `text.spacing` | collapsed | Line height → `blocks.text.line_height`; Letter space → `blocks.text.letter_spacing`; Word space → `blocks.text.word_spacing`; Max lines → `blocks.text.max_lines` |
| 5 | **Text style** | `text.style` | collapsed | Transform → `blocks.text.text_transform`; Align → `blocks.text.text_align`; Decoration → `blocks.text.text_decoration`; Direction → `blocks.text.direction` |
| 6 | **Effects** | `text.effects` | collapsed | Shadow → `blocks.text.text_shadow`; Outline → `blocks.text.text_outline`. Outline is an `OutlineField`: on/off; when on, integer width `1..12 px` and lowercase `#rrggbb`. Width + color are shown only when on; toggling off retains remembered width + color; `none` / `off` load as off; `off` is saved as `none`. One revision per edit; keyed rebinds retain the control. |
| 7 | **Box** | `text.box` | collapsed | Margins → `blocks.text.margin_top`, `margin_right`, `margin_bottom`, `margin_left`; Padding → `blocks.text.padding{,_top,_right,_bottom,_left}`. Values clamp 0..200 px (margin em converts to px); Link toggles each group in one revision. |
| 8 | **SPLIT** | `Split` | expanded iff `blocks.text.animation.split` set | (unchanged SplitEditor; `blocks.text.animation.split`) |
| 9 | **LAYOUT** | `Layout` | expanded | Align → `blocks.body.valign`; Gap → `blocks.body.gap`. Padding is Box. |
| 10 | **VERSE NUMBERS** | `Verse numbers` | expanded; shown only for `verse` with `show_verse_numbers` on | Mode → `blocks.text.verse_num.mode`; Font → `blocks.text.verse_num.font_family` (Inherit is stored verbatim); Size; Weight; Opacity; Color; Line height → `blocks.text.verse_num.line_height`; V align → `blocks.text.verse_num.vertical_align`; Margin right → `blocks.text.verse_num.margin_right` (all `blocks.text.verse_num.*`) |

`TEXT_SECTIONS` in `property_editor.py` is the source of truth for sections
1–7; `_text_spec_key` matches each `block_specs("text")` row to exactly one
section (unlisted rows fall into a hidden "Other", never dropped).
- **Scrolling**: the strip is fixed-height (five rows max); the text panel is
  the scroller and fills the rest. At the smallest window
  (`DESIGNER_PREVIEW_MIN_WIDTH` = 460) the canvas keeps ~200 px beside the
  256 px bar. 256 px is the width at which the four-side Padding/Margins rows
  fit their scroll viewport without a horizontal bar.

## 4. Refining another panel

Do these in order. Do not skip step 1; every later mistake is a control that
was classified before it was understood.

1. **Inventory every control.** List every row the panel builds, with its
   path, label, control kind, default, and whether it is nullable/inheritable.
   Sources: the panel's spec list (for example `CONTAINER_SPECS` / the layout
   tree in `ui/widgets/theme_designer/property_editor.py`), the schema in
   `core/theme_schema.py`, and the matching rows in §9 of
   `docs/theme_designer_spec.md`.
2. **Classify each control with the test in §1.** Write the verdict down next
   to the control. "It belongs with X" is not a classification; "it has no
   meaning without X" is.
3. **Group the parameters into Tier-1 headings.** A heading is a promise about
   what kind of question the controls answer (identity, visibility, size,
   fill, border, shape, effects). Do not create a heading for a single
   parameter unless that parameter genuinely starts a new topic.
4. **Nest the subparameters under their parameter.** Every subparameter must sit
   under exactly one parameter. If a control refines two things, it is a
   parameter of its own.
5. **Place each control: inline or stacked.**
   - Number fields and small toggles are inline: they join the tier's shared
     value column.
   - Dropdowns, colour/paint boxes, text inputs and compound editors are
     stacked: `"full": True` in the spec, or their kind is in `_STACKED_KINDS`.
   - Never nudge a single row by hand; the placement rule is shared.
6. **Apply the behaviour rules.**
   - Values, defaults, Inherit states and scrub/commit behaviour stay exactly
     as they are. This is a layout change.
   - If two controls bound each other, decide which one moves on an edit and
     write that down (see §2, size semantics). Never let a load rewrite stored
     values; show a marker instead.
   - Rename only to drop redundancy once nested ("Border fill" → "Fill").
     Record every rename in an old → new table in this document.
   - Subparameters are indented one step and keep the same row height.
   - A parameter with subparameters gets a chevron and a declared default open
     state; a parameter without them gets the reserved gutter and no chevron.
   - If a field's editor becomes a row of its own (like `id`/`label`), keep the
     stored field so files round-trip; remove only the control.
7. **Build it from the spec tree, not by hand.** Declare the layout as nested
   data (`<PANEL>_LAYOUT`), flatten it for path/validation consumers
   (`_flatten_layout`), and let the builder place rows into
   `PropertySection` / `ParamGroup`. Keep the flat list as the source for
   `field_paths()` so reachability tests keep working.
8. **Gate dependent controls honestly — and rarely.** A control that still
   changes the render is never disabled, whatever its neighbours are set to
   (§3, decision 6). A subparameter whose effect is genuinely decided by
   another control may be disabled with a reason the operator can read, but
   only after checking the renderer: if the renderer reads the value
   unconditionally, the row stays live. If the two disagree, fix the gate —
   never just document the conflict.
9. **Validate before you write.** Anything that becomes an id, a filename or a
   DOM id is checked against the schema pattern in the Designer, with the
   reason shown inline — never left to `normalize_theme`'s silent repair.
10. **Update the docs in the same change.** Add the panel's finished layout and
    old → new map to §3 of this document, update the rows in
    `docs/theme_designer_spec.md`, and — if any theme property, default, range
    or renderer behaviour changed — update `docs/theme_file_reference.md`.
11. **Add tests, then run the neighbours.** A refined panel needs tests for
    section order, nesting, disclosure defaults, open-state persistence, the
    disabled states, field-path reachability, stacked/inline alignment, any
    cross-clamp, and any id validation. Then run the existing designer suites
    (§5).

---

## 5. Verification checklist

A refined panel is done when every line is true.

- [ ] **No value or default changed.** Loading a theme and snapshotting it
      without edits is byte-identical to the input; absent keys still show
      their schema meaning (opacity 1, empty nullable length, Inherit).
- [ ] **Nothing is orphaned.** Every row is inside a Tier-1 heading (directly
      or through one `ParamGroup`), and every subparameter is inside a group.
- [ ] **Every control is reachable.** `field_paths()` still lists every path the
      page had before the change, and every listed path has a mounted control.
      A removed row (like Label) leaves its stored field untouched.
- [ ] **One grid.** `edge()`/`label_x()` increase strictly with the tier; the
      measured heading text, Tier-2 label and Tier-3 label sit on
      `label_x(1..3)`; no module hardcodes a tier offset.
- [ ] **Stacked controls start at their label's left edge**, and inline
      controls share one column per tier, with the Tier-3 column exactly
      `TIER_STEP` further right.
- [ ] **Chevrons only where they belong.** A row with subparameters has a
      chevron; a row without them has none but reserves the gutter, so labels
      stay on one grid.
- [ ] **Subparameters are indented one step** and keep the row height; their
      controls remain usable at the panel's minimum width.
- [ ] **Bounded sizes behave.** Raising Min raises Max; lowering Max lowers Min;
      Width/Height clamp only on their own edit; mixed units and `auto`/unset
      are never compared; loading shows `Renders as …` without rewriting the
      stored value.
- [ ] **Ids are validated before writing.** Rejected and duplicate names show a
      reason inline and leave the document unchanged; a rename rewrites every
      reference in one revision; `main` is treated like any other id.
- [ ] **Open state persists.** Collapse a heading or a disclosure group, switch
      pages or reopen the Designer, and it comes back the same way. A group
      with no saved state opens to its declared default.
- [ ] **Nothing that renders is disabled.** Every row's control still changes
      the output in the row's current state, and nothing is disabled merely
      because a neighbouring property is off (§3, decisions 2 and 6).
- [ ] **Any disabled state is accurate and explained.** A control that truly
      cannot apply is disabled with a reason the operator can read, and that
      reason matches what the renderer actually does.
- [ ] **Hidden rows keep their value.** A row hidden by a state rule (the two
      shadows, the inactive position mode) round-trips its stored value
      untouched, and the renderer paints only what the visible row describes.
- [ ] **Position is one pin.** The panel shows only the active mode's rows, the
      grid names the canvas anchor and stays lit while offsets are edited, a
      mode switch does not jump on its tied axis, and every position edit is
      one document revision. A legacy container renders through the old
      arithmetic until it is edited.
- [ ] **A popover survives its own edits.** A multi-field surface (Border,
      Shadow, Colour, Paint) stays open through every commit and closes only on
      dismissal, and a mode switch made after an edit still rewinds when the
      surface is dismissed (§3, decision 9).
- [ ] **Suites are green:**       `tests/test_theme_designer_panel_tiers.py`,
      `test_theme_designer_panel_layout.py`,
      `test_theme_designer_position.py`,
      `test_theme_kit_border_popover.py`,
      `test_theme_designer_container_round3.py`,
      `test_theme_designer_number_fields.py`,
      `test_theme_designer_columns.py`,
      `test_theme_designer_discrepancy_fixes.py`,
      `test_theme_designer_stage2.py`, `test_theme_designer_stage4.py`,
      `test_theme_designer_m1.py`, and the preview suites.

Prompt Q5: a press on a container starts `_begin_drag` (tied containers included); a group drag calls `translate_trunk` to move only the trunk, branches follow; no `groups.position`/`positionDriver`; `press_target` decides container/group/handle; move cursor only on `container`/`group`.

Prompt Q6 modes: Viewing (nothing selected, zero markers), Hover, Group editing, Container editing; single→group/container, double drills, empty/Escape→Viewing; markers Stage-only.

## Group Position (C1-C5) + auto size (E4)

Group tab **Position** is the shared `_add_position_rows(subject="group")`
builder (replaces `_add_group_position_rows`). Controls: Mode, Align (nine),
My point (nine), Canvas point (nine), Target, Target point (nine), X, Y with
central bounds, plus **Clear**. Caption "Pins the group box." only if it fits.
Unset: current resolved box, quiet style, caption "Positioned by its lead
container."; first edit writes group position + `positionDriver:"group"`, one
revision, one undo. Clear (shown only when `positionDriver:"group"`): driver
-> trunk + trunk re-pinned, one revision, no rect changes > 0.01 px. Locked
trunk Position disabled caption "Positioned by its group."; nested lock
caption "A group inside or around this one is already positioned." Keyed
updates; no panel rebuild.

Auto size (container Size), in this order: **Autosize**, **Grow order**,
**Max width**, **Max height**. Grow order is one single-select ChipSelect:
Height first, Width first, Keep ratio. A caption under the row follows the
choice: "Height first: grows taller, then wider.", "Width first: grows wider,
then taller.", "Keep ratio: grows both together." With Autosize off all three
rows (label, control, caption) are hidden together; nothing is left orphaned.
One click is one revision. Keyed refresh, no rebuild.


## S9: R3 controls deleted
Grows (`autoOrder`), Lock ratio (`aspectLock`), Ratio (`aspectRatio`) and At a
limit (`ratioLimit`) are gone from the schema, the panel and the resolver; no
container stores them. `grow_order` is the only growth key.
