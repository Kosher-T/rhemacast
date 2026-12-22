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
