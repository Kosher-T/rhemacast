# KOSHER DECIDES

Open decisions the agent surfaced for Kosher to rule on, kept in one file so
they can be found and revisited later.

Rules:

- Append, never rewrite history. When Kosher rules, add the ruling under the
  item (date and what was decided) instead of deleting the question.
- Every item names its context: the feature, file or place it refers to, so it
  can be understood without the report it came from.
- Keep the agent's recommendation and why, so the decision can be
  re-evaluated later.
- This file starts with the next task. Earlier items stay in their reports.

Each item uses this shape (an indented block, so it stays readable as text):

    ### Short title

    - Where: feature / file / panel it refers to
    - Question: what needs deciding
    - Recommendation: what the agent suggests, and why
    - Ruled: open, or the date and what Kosher decided

## Open items

### Duration minimum of 50 ms once an animation is chosen

- Where: Theme Designer, Animations tab, the Duration box on every phase card
  (`ui/theme_kit/animation_phase.py`, constants in `core/constants.py`).
- Question: may the operator set 0 ms?
- Recommendation: 0 only while the phase is off. With an animation, the
  minimum is 50 ms because 0 ms is the same as None (the renderer plays
  nothing for duration <= 0), so a 0 would be a control with no effect.
- Ruled: open

### Typewriter cursor controls appear twice

- Where: Animations tab, Typewriter card (`ui/theme_kit/animation_phase.py`)
  and the embedded `ParamForm` built from `core/animation_registry.py`.
- Question: which cursor copy should stay?
- Recommendation: keep the registry-driven Cursor section (toggle plus
  Character, Color, Blink, Hide) and remove the card's Cursor chip
  (Default / None / Custom) and its Char, Color, Blink and Hide rows. The
  registry is the single source and the chip only adds a mode switch. AN3
  removed only the duplicate Reveal, as instructed.
- Ruled: open

### Sustain has no animation to offer

- Where: Animations tab, the Sustain phase card, and
  `core/animation_registry.py` (`AnimationSpec.role`).
- Question: what should Sustain offer now that every animation is declared IN
  or OUT?
- Recommendation: add one deliberate SUSTAIN animation (a pulse or breathe
  that starts and ends in the same state) when the operator needs it. Do not
  reuse an IN animation: a looping Fade Out would hide the content, and a
  looping Fade In is a pulse only by accident. The card stays with no type
  until then.
- Ruled: open

### Custom's role is read from its default frames

- Where: `core/animation_registry.py` (`custom` is declared IN) and every
  phase card.
- Question: may a custom animation with OUT frames be chosen for Exit?
- Recommendation: derive a custom definition's role from its first and last
  keyframe when offering it, so an authored OUT custom appears in Exit while
  the registry declaration still describes the default. Today only the
  declared IN role is used.
- Ruled: open

### The shared animations file stays as migration input

- Where: `themes/_shared/animations.json`, `core/theme_shared.py`,
  `core/theme_schema.inline_animation_references`.
- Question: when can the shared animation family be deleted?
- Recommendation: it is no longer offered anywhere (no group in the
  dropdown, no library in the card), but old themes may still name its
  entries, and item 5 requires converting those instead of dropping them.
  Keep the file until no old theme can reference it, then remove the family.
- Ruled: open

### Border draw has no Speed control

- Where: Animations tab, Border draw track
  (`ui/widgets/theme_designer/animation_panel.py`).
- Question: is losing pixels-per-second acceptable?
- Recommendation: yes. Speed silently overrode Duration, which contradicts
  Duration being the true run time. The track now has one timing value.
- Ruled: open

### Typewriter has no OUT counterpart

- Where: `core/animation_registry.py` (typewriter is IN) and the Exit and
  Transition out phase cards.
- Question: should Exit offer a reverse typewriter?
- Recommendation: not now. Erasing text would be a separate OUT type with its
  own renderer path; the prompt's own example of a role gap. The Exit card
  simply does not offer typewriter, which is the honest state.
- Ruled: open
