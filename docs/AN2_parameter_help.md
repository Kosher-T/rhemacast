# AN2: parameter help inventory and the cause of the useless tooltips

Branch `an2/parameter-help` from `an1/animation-elements` (`771cfbc`), the
latest accepted branch. No push. No em dash. `SCHEMA_VERSION` stays 2.
`themes/template.json` untouched. The Effects section is out of scope.

## Where the label tooltip is set today

One shared row builder does it, and the fallback is the bug:

| File:line | What it does |
|---|---|
| `ui/theme_kit/property_row.py:230` | `attach_tooltip(self._label, lambda: self._label_tooltip())` on every parameter label. |
| `ui/theme_kit/property_row.py:351-356` | `_label_tooltip()` returns the disabled reason, else `_label_hint`, else **`self._label_text`**. That last fallback is why "In / out" says "In / out". |
| `ui/theme_kit/property_row.py:346-349` | `set_label_tooltip()` (Width/Height only) sets a fixed hint and also a native Qt tooltip, so the kit tip and the native one can both appear. |
| `ui/theme_kit/popup.py:292-410` | `TooltipManager`: 500 ms delay, fixed 270 px width, placement below the anchor first. |
| `ui/theme_kit/popup.py:225-258` | `tooltip_position()` avoids the anchor widget but knows nothing about the row, so a tip below a label lands on the row's own control or the next row. |

### The stray "Mode" tooltip

There is no separate "Mode" tooltip in the code. The Position section's
`Mode` row (and every other row without a hint) gets the same label echo
through `_label_tooltip`. Fixing the fallback fixes it. The Position
`AnchorPicker` also had a value echo ("Top Left"); it now has real help.

### Other tooltips that show the wrong text

| File:line | Today | Decision |
|---|---|---|
| `ui/theme_kit/anchor_picker.py:68` | echoes the picked point's name | fixed: explains the grid |
| `ui/theme_kit/color_field.py:465` | "Label - value" on the colour swatch | fixed: explains the swatch |
| `ui/theme_kit/number_field.py:247` | echoes the inline label | left alone: shared with the Effects section, which is out of scope |
| `ui/theme_kit/four_side.py:110` | "Top side" | left alone: a side descriptor, not a parameter tip |

The Effects section is the one place that keeps its pre-AN2 label tips on
purpose (`PropertyRow.set_echo_label_tooltip`), so nothing in it changed.

### Completeness rules

`parameter_help.help_problems(key, label)` is the gate
(`tests/test_an2_parameter_help.py::test_every_visible_parameter_row_has_good_help`):

- the help exists and is not empty;
- it is not just the label (no help whose words are all label words);
- the main help is at most 400 characters and each option line 160;
- it has no em dash;
- it uses no word from the short jargon list (`nominal`, `referent`,
  `payload`, `viewport`, `normalize`, `schema`, `keyframe`, `dom`, `waapi`,
  `faiss`, `bm25`, `css`, `json`, `sqlite`).

Registry entries are checked too: every content type, element and animation
must carry a non-empty help, and a throwaway one registered without help fails
`parameter_help.registry_help_problems()`.

## The parameters

Every `PropertyRow` in the real Theme Designer panels was collected by
`tools/parameter_help_doc.py` (left panel on all pages, the Stage text panel,
and the Animations panel with both Animate chips). That is **117 distinct
parameter keys**, of which **90 are visible** in the representative theme and
therefore part of the completeness gate. A key is a theme path without the
container index, so the same parameter on two containers is one entry. Rows
that repeat across panes (Visible, Opacity, Size, Color) share one help text.

A row hidden by another setting (the Slot row unless the type is Custom, Pad px
while sharing is off) needs no help: the operator cannot hover it. The
collector skips it, and the generated doc lists visible rows.

### Choice parameters

These rows are dropdowns, chips or switches, with their options:

| Parameter | Options |
|---|---|
| `containers.type` | Verse, Reference, Translation, Custom, Deck title, None (content type registry) |
| `containers.overflow` | Hidden, Visible |
| `containers.grow_order` | Height first, Width first, Keep ratio |
| `containers.position.mode`, `groups.position.mode` | Canvas, Edge |
| `containers.position.align`, `groups.position.align` | nine-point grid (AnchorPicker) |
| `containers.position.point`, `.canvas_point`, `.target_point` (and groups) | nine points |
| `containers.position.tie`, `groups.position.tie` | stage or another container |
| `containers.autosize`, `groups.group_background`, `groups.group_padding` | Off, On (switch) |
| `blocks.text.autosize` | Off, On |
| `blocks.text.autosize_order` | Font first, Container first |
| `blocks.text.text_align` | Left, Center, Right, Justify |
| `blocks.text.direction` | LTR, RTL |
| `blocks.text.style_chips` | Bold, Italic |
| `blocks.text.text_decoration` | None, Underline, Strikethrough |
| `blocks.text.transform_chips` | Upper, Lower, Title, Sentence, Original |
| `blocks.text.verse_num.mode` | Inline, Block |
| `blocks.text.verse_num.vertical_align` | Top, Middle, Baseline, Bottom |
| `motion.in_out`, `motion.transition` | Sequential, Overlap |
| `motion.deck_steps` | OUT then IN, Instant in one deck |
| `motion.sustain_when_cloaked` | Pause sustain, Keep sustain running |
| `animate` | Text, Border (element registry) |
| `animation_phase.<element>.animation` | the element's supported animations (registry) |
| `border.draw.phase` | Entry, Transition in, Sustain, Transition out, Exit |
| `border.draw.direction` | Clockwise, Counterclockwise, and the four starts with or without counterclockwise |
| `animation_param.typewriter.reveal` | Default, Char, Word |
| `animation_param.typewriter.cursor.enabled` | Default, None, Custom |
| `split.by` | Line, Word |
| `split.look.font_style` | Inherit, Regular, Italic |
| `split.look.text_decoration` | Inherit, None, Underline, Line through |

## Full inventory


### Canvas

| Label | Theme path | Control | Options |
|---|---|---|---|
| Background | `canvas.background` | PaintField |  |
| Height | `canvas.height` | NumberField |  |
| Width | `canvas.width` | NumberField |  |

### Container, Identity

| Label | Theme path | Control | Options |
|---|---|---|---|
| Container | `containers.identity` | _ContainerIdentity |  |
| Verse nums | `containers.show_verse_numbers` | Switch | Off, On |
| Slot | `containers.slot` | TextInput |  |
| Type | `containers.type` | ChipSelect | Verse, Reference, Translation, Custom, Deck title, None |

### Container, Visibility

| Label | Theme path | Control | Options |
|---|---|---|---|
| Layer | `containers.layer` | NumberField |  |
| Opacity | `containers.opacity` | NumberField |  |
| Visible | `containers.visible` | Switch | Off, On |

### Container, Size

| Label | Theme path | Control | Options |
|---|---|---|---|
| Autosize | `containers.autosize` | Switch | Off, On |
| Grow order | `containers.grow_order` | ChipSelect | Height first, Width first, Keep ratio |
| Height | `containers.height` | NumberField |  |
| Max height | `containers.max_height` | NumberField |  |
| Max width | `containers.max_width` | NumberField |  |
| Overflow | `containers.overflow` | ChipSelect | Hidden, Visible |
| Width | `containers.width` | NumberField |  |

### Container, Position

| Label | Theme path | Control | Options |
|---|---|---|---|
| Align | `containers.position.align` | AnchorPicker | top_left, top, top_right, left, center, right, bottom_left, bottom, bottom_right |
| Canvas point | `containers.position.canvas_point` | CompactDropdown | Top left, Top center, Top right, Middle left, Center, Middle right, Bottom left, Bottom center, Bottom right |
| Mode | `containers.position.mode` | SegmentedToggle | Canvas, Edge |
| Point | `containers.position.point` | CompactDropdown | Top left, Top center, Top right, Middle left, Center, Middle right, Bottom left, Bottom center, Bottom right |
| Target point | `containers.position.target_point` | CompactDropdown | Top left, Top center, Top right, Middle left, Center, Middle right, Bottom left, Bottom center, Bottom right |
| Tie to | `containers.position.tie` | CompactDropdown | Canvas |
| X | `containers.position.x` | NumberField |  |
| Y | `containers.position.y` | NumberField |  |

### Container, Fill

| Label | Theme path | Control | Options |
|---|---|---|---|
| Container bg | `containers.container_background` | PaintField |  |

### Container, Border

| Label | Theme path | Control | Options |
|---|---|---|---|
| Fill | `containers.background` | PaintField |  |
| Border | `containers.border` | BorderField |  |
| Pad | `containers.border_padding` | NumberField |  |
| Radius | `containers.border_radius` | NumberField |  |
| Border shadow | `containers.border_shadow` | ShadowField |  |

### Text

| Label | Theme path | Control | Options |
|---|---|---|---|
| Autosize | `blocks.text.autosize` | Switch | Off, On |
| Resize order | `blocks.text.autosize_order` | CompactDropdown | Font first, Container first |
| Color | `blocks.text.color` | ColorField |  |
| Direction | `blocks.text.direction` | ChipSelect | LTR, RTL |
| Font | `blocks.text.font_family` | CompactDropdown | Installed system fonts (one long list) |
| Letter space | `blocks.text.letter_spacing` | NumberField |  |
| Line height | `blocks.text.line_height` | NumberField |  |
| Max lines | `blocks.text.max_lines` | NumberField |  |
| Min size | `blocks.text.min_size` | NumberField |  |
| Size | `blocks.text.size` | NumberField |  |
| Style | `blocks.text.style_chips` | ChipSelect | Bold, Italic |
| Align | `blocks.text.text_align` | ChipSelect | Left, Center, Right, Justify |
| Decoration | `blocks.text.text_decoration` | ChipSelect | None, Underline, Strikethrough |
| Transform | `blocks.text.transform_chips` | ChipSelect | Upper, Lower, Title, Sentence, Original |
| Weight | `blocks.text.weight` | NumberField |  |
| Word space | `blocks.text.word_spacing` | NumberField |  |

### Text, Verse numbers

| Label | Theme path | Control | Options |
|---|---|---|---|
| Color | `blocks.text.verse_num.color` | ColorField |  |
| Font | `blocks.text.verse_num.font_family` | CompactDropdown | Installed system fonts (one long list) |
| Line height | `blocks.text.verse_num.line_height` | NumberField |  |
| Margin right | `blocks.text.verse_num.margin_right` | NumberField |  |
| Mode | `blocks.text.verse_num.mode` | CompactDropdown | Inline, Block |
| Opacity | `blocks.text.verse_num.opacity` | NumberField |  |
| Size | `blocks.text.verse_num.size` | NumberField |  |
| V align | `blocks.text.verse_num.vertical_align` | CompactDropdown | Top, Middle, Baseline, Bottom |
| Weight | `blocks.text.verse_num.weight` | NumberField |  |

### Text, Box

| Label | Theme path | Control | Options |
|---|---|---|---|
| Margins | `blocks.text.margin` | FourSideField |  |
| Padding | `blocks.text.padding` | FourSideField |  |

### Text, Layout

| Label | Theme path | Control | Options |
|---|---|---|---|
| Gap | `blocks.body.gap` | NumberField |  |
| Align | `blocks.body.valign` | ChipSelect | Top, Center, Bottom |

### Group, Group

| Label | Theme path | Control | Options |
|---|---|---|---|
| Group | `groups.pick` | CompactDropdown | Verse group |

### Group

| Label | Theme path | Control | Options |
|---|---|---|---|
| Border | `groups.border` | BorderField |  |
| Fill | `groups.fill` | PaintField |  |
| Layer | `groups.layer` | NumberField |  |
| Name | `groups.name` | TextInput |  |
| Opacity | `groups.opacity` | NumberField |  |
| Padding | `groups.padding` | NumberField |  |
| Visible | `groups.visible` | Switch | Off, On |

### Group, Position

| Label | Theme path | Control | Options |
|---|---|---|---|
| Align | `groups.position.align` | AnchorPicker | top_left, top, top_right, left, center, right, bottom_left, bottom, bottom_right |
| Canvas point | `groups.position.canvas_point` | CompactDropdown | Top left, Top center, Top right, Middle left, Center, Middle right, Bottom left, Bottom center, Bottom right |
| Mode | `groups.position.mode` | SegmentedToggle | Canvas, Edge |
| Point | `groups.position.point` | CompactDropdown | Top left, Top center, Top right, Middle left, Center, Middle right, Bottom left, Bottom center, Bottom right |
| Target point | `groups.position.target_point` | CompactDropdown | Top left, Top center, Top right, Middle left, Center, Middle right, Bottom left, Bottom center, Bottom right |
| Tie to | `groups.position.tie` | CompactDropdown | Canvas |
| X | `groups.position.x` | NumberField |  |
| Y | `groups.position.y` | NumberField |  |

### Group, Share background

| Label | Theme path | Control | Options |
|---|---|---|---|
| Share background | `groups.group_background` | Switch | Off, On |
| Padding | `groups.group_padding` | Switch | Off, On |
| Pad px | `groups.group_padding_px` | NumberField |  |

### Animations, Animate chips

| Label | Theme path | Control | Options |
|---|---|---|---|
| Animate | `animate` | ChipSelect | Text, Border |

### Animations, Motion

| Label | Theme path | Control | Options |
|---|---|---|---|
| Deck steps | `motion.deck_steps` | CompactDropdown | OUT then IN, Instant in one deck |
| In / out | `motion.in_out` | CompactDropdown | Sequential, Overlap |
| In offset | `motion.overlap_in_offset_ms` | NumberField |  |
| While cloaked | `motion.sustain_when_cloaked` | CompactDropdown | Pause sustain, Keep sustain running |
| Transition | `motion.transition` | CompactDropdown | Sequential, Overlap |

### Animations, Phase cards

| Label | Theme path | Control | Options |
|---|---|---|---|
| Animation | `animation_phase.border.animation` | CompactDropdown | None, Fade In, Fade Out, Scale Up, Scale Down, Inline · Fade In, Inline · Scale Up, Inline · Scale Down, Inline · Custom |
| Delay | `animation_phase.border.delay_ms` | NumberField |  |
| Duration | `animation_phase.border.duration_ms` | NumberField |  |
| Easing | `animation_phase.border.easing` | EasingPicker |  |
| Origin | `animation_phase.border.origin` | ChipSelect | C, T, B, L, R, TL, TR, BL, BR |
| Animation | `animation_phase.text.animation` | CompactDropdown | None, Fade In, Fade Out, Fade Up, Fade Down, Scale Up, Scale Down, Slide Up, Slide Down, Typewriter, Inline · Fade In, Inline · Fade Up, Inline · Fade Down, Inline · Scale Up, Inline · Scale Down, Inline · Slide Up, Inline · Slide Down, Inline · Typewriter, Inline · Custom |
| Delay | `animation_phase.text.delay_ms` | NumberField |  |
| Duration | `animation_phase.text.duration_ms` | NumberField |  |
| Easing | `animation_phase.text.easing` | EasingPicker |  |
| Origin | `animation_phase.text.origin` | ChipSelect | C, T, B, L, R, TL, TR, BL, BR |

### Animations, Border draw

| Label | Theme path | Control | Options |
|---|---|---|---|
| Delay | `border.draw.delay_ms` | NumberField |  |
| Direction | `border.draw.direction` | CompactDropdown | Clockwise, Counterclockwise, Start top, Start right, Start bottom, Start left, Start top, counterclockwise, Start right, counterclockwise, Start bottom, counterclockwise, Start left, counterclockwise |
| Duration | `border.draw.duration_ms` | NumberField |  |
| Easing | `border.draw.easing` | CompactDropdown | Ease Out, Ease In, Ease In Out, Linear, Spring, Smooth |
| From | `border.draw.from` | NumberField |  |
| Phase | `border.draw.phase` | CompactDropdown | Entry, Transition in, Sustain, Transition out, Exit |
| Speed | `border.draw.speed` | NumberField |  |
| To | `border.draw.to` | NumberField |  |

### Animations, Typewriter

| Label | Theme path | Control | Options |
|---|---|---|---|
| Blink | `animation_param.typewriter.cursor.blink_ms` | NumberField |  |
| Char | `animation_param.typewriter.cursor.char` | QLineEdit |  |
| Color | `animation_param.typewriter.cursor.color` | ColorField |  |
| Cursor | `animation_param.typewriter.cursor.enabled` | ChipSelect | Default, None, Custom |
| Hide | `animation_param.typewriter.cursor.hide_after_ms` | NumberField |  |
| Reveal | `animation_param.typewriter.reveal` | ChipSelect | Default, Char, Word |

### Animations, Split

| Label | Theme path | Control | Options |
|---|---|---|---|
| By | `split.by` | QWidget |  |
| Color | `split.look.color` | ColorField |  |
| Italic | `split.look.font_style` | CompactDropdown | Inherit, Regular, Italic |
| Letter spacing | `split.look.letter_spacing` | NumberField |  |
| Opacity | `split.look.opacity` | SliderField |  |
| Decoration | `split.look.text_decoration` | CompactDropdown | Inherit, None, Underline, Line through |
| Weight | `split.look.weight` | NumberField |  |

TOTAL 117
