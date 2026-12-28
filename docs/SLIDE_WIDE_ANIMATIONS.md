# Slide-wide animation scope: design proposal (AN12 item 1)

Status: proposal for Kosher's review. Nothing here is wired into the
live Display tabs, Cloak, or deck-step playback. AN12 implements only
the `scope` field on definitions (item 2, container scope) and a
Designer-preview sandbox demonstration (item 3). Real wiring is a
later prompt.

## The question the scope answers

Every animation today needs to know one container's element box: the
text block's words (`blocks.text.animation`) or the container's border
(`container.animation`), recorded per element in
`core/animation_elements.py`. A slide-wide animation needs only to
know "the slide is showing" or "the slide is hiding". Cloak already
acts at that level, but Cloak is an instant state (A1), not an
animation: it has no Entry, Transition or Exit of its own. This
proposal adds the missing scope so a slide-level motion can be
authored as data with the same four phases as any container motion.

## Schema: a `scope` field on definitions

One optional top-level field on an animation definition
(`core/animation_definitions.py`, format 1):

```json
{
  "format": 1,
  "id": "slide_fade_in",
  "label": "Slide Fade In",
  "help": "Fades the whole slide in.",
  "role": "in",
  "scope": "slide",
  "elements": [],
  "unit": "whole",
  "params": {"duration_ms": {"default": 600}, "easing": {"default": "ease-out"}},
  "tracks": [{"at": 0, "opacity": 0}, {"at": 100, "opacity": "base"}]
}
```

Parser rules proposed:

- `scope` is `"container"` or `"slide"`. Absent means `"container"`,
  so every definition file written before AN12 keeps its meaning.
- Container scope (today's behaviour, unchanged): `elements` is a
  non-empty list drawn from `text`, `border`.
- Slide scope: `elements` must be absent or empty. A slide definition
  is not attached to a container, so it declares no element. Listing
  `text` or `border` with `scope: "slide"` is a definition error.
- Slide scope: `unit` must be the string `"whole"` (reasoning under
  Units below). A param-mapped unit object is rejected for slide
  scope in this proposal.
- Everything else is shared: `role`, `params`, `custom`, `timing`,
  `tracks`, `cursor`, `order`, `stagger_ms`. A slide definition with a
  `reveal` track would split text it does not own; the parser proposal
  does not special-case primitives per scope, but the renderer target
  has no text element to reveal into, so a reveal slide definition
  plays nothing. Whether to reject `reveal`/`border` tracks for slide
  scope at parse time is left to the wiring prompt; the safe default
  proposed here is to reject them, since a silent no-op definition is
  worse than a refused one.

`AnimationSpec` gains the same `scope` next to `role`
(`core/animation_registry.py:101`), and `Definition.motion_data()`
carries it to the renderer (item 2 adds exactly this). No slot grammar
changes for container scope.

## Where slide slots live

Proposed: one top-level theme object with the same slot grammar as a
container's `animation`:

```json
"slide_animation": {
  "entry": {...}, "sustain": {...}, "out": {...},
  "transition": {"in": {...}, "out": {...}}
}
```

One per theme, not per container: the subject is the slide, and a
theme renders one slide at a time. Each phase slot is `None` (off,
the AN8/AN9 guarantee) or an inline definition object, exactly like
`container.animation` and `blocks.text.animation`. Whether this
top-level home is right, against per-container copies, is filed as a
KOSHER-DECIDES item (storage and UI shape travel together).

## Roles and phases apply unchanged

Roles are already phase-relative, not element-relative:
`role_fits()` (`core/animation_registry.py:250`) maps `entry` and
`transition_in` to role `in`, `sustain` to `sustain`, `out` and
`transition_out` to `out`; the renderer repeats the same gate in
`_playElementAnimation` (`display/display.js:3479`). A slide
definition declares a role the same way (`slide_fade_in` is `in`, a
slide fade out is `out`, a slide breathing motion is `sustain`), and
the phase cards offer it only where the role fits. No new role, no
new phase name, no scope branch in the role logic.

Lifecycle, following AN10: Entry on publish and on In replay;
Transition out then Transition in for a same-deck step; Sustain
starting after Entry completes, running underneath Transition out,
Transition in and Exit, stopping when Exit completes. A slide target
joins the same collectors (`_animationTargets`, `_collectExit`,
`_collectTransitionOut`, `_runAnimation`, `_sustainTargets` in
`display/display.js`), so it inherits this lifecycle instead of
reimplementing it.

## Renderer target

Proposed resolver beside `_animationTargets` (`display.js:3900`): one
extra target per render,

```
{ el: <stage element>, kind: "slide", anim: theme.slide_animation }
```

The stage element is the node `_renderMultiContainers` paints into
(`display.js:2694`, `#stage` with body fallback). It is added once,
not per container, and only when `theme.slide_animation` exists.
Element allowance: today `_elementAllowed` (`display.js:3130`) checks
`definition.elements` against the target kind. For slide definitions
`elements` is empty by construction, so the check becomes:
`scope === "slide"` matches kind `slide`; container definitions keep
the current list test. The renderer reads `scope` from motion data,
never a type name.

Preview filtering follows the existing fields: the Designer preview
element filter can name `slide`; the container filter never matches
the slide target (it has no container id), which is the correct
behaviour when replaying one container.

## Stacking rule (proposed, KOSHER-DECIDES)

When a slide animation and container animations share a phase, the
proposal is: **they run concurrently, slide first, phase ends at the
longest**.

- Different nodes: the slide animation plays on the stage element,
  container animations on their own elements inside it. WAAPI composes
  ancestor and descendant animations (opacities multiply, transforms
  concatenate), so there is no shared engine state to fight over.
- Order: the slide target is first in the target list, so in the
  collectors' single pass its animation starts in the same frame,
  before container targets. Visual result: the whole slide eases in
  while its containers do their own entries over it.
- Phase length: every collector already takes
  `total = max(total, _phaseDuration(...))` across its plan
  (`display.js:3531` honours a player-reported total). A longer slide
  phase therefore extends the phase; container phases cannot shorten
  it. Exit hide timing already keys off the last finishing target.
- The honest hazard is authoring, not engine conflict: a slide fade
  out under a container fade in multiplies to invisibility at the fade
  end. The Designer shows both, so this is visible while authoring.
  No suppression rule is proposed.

Alternatives considered: slide replaces container animations in the
same phase, or containers replace the slide. Both need suppression
state, both make a phase's result depend on the other scope's slot,
and both weaken the None-means-off reasoning (a `None` container slot
would no longer be a complete description of that phase). Concurrent
is the only rule under which each scope's slots mean the same thing
alone and together.

Overlap caveat: the overlap transition pair renders the incoming
slide into a separate layer while the outgoing slide stays on the
stage. A slide-scope Transition out must play on the outgoing layer's
root and Transition in on the incoming layer's root, not both on
`#stage`. The resolver therefore takes the layer root as its element
when called from the overlap path. Skipping slide animations during
overlap pairs is the simpler alternative; it is noted here for the
wiring prompt, not decided here.

## Cloak interaction (proof by construction)

Requirement: Cloak's instant, absolute, no-animation guarantee (A1)
must hold over slide animations exactly as over container ones. It
does, with no scope special case, because Cloak acts through the two
existing choke points every animation already registers with:

1. Cancellation. The `cloak` action (`display.js:5514`) calls
   `_cancelAllAnimations()` and `_stopSustain()` before hiding
   anything. `_cancelAllAnimations` (`:3010`) cancels the per-element
   WAAPI map, every active reveal, property cleanups and all phase
   timers. A slide animation registers in the same map keyed by the
   stage element (and slide sustain in the AN10 `_sustainAnims` base
   layer), so the same call cancels it. Cloak never inspects scope.
2. No entry behind the cloak. Content published while cloaked renders
   silently (`display.js:5648`); uncloak (`:5532`) shows the content
   with no entry phase and only schedules sustain. Slide Entry is a
   phase animation started by the same publish path, so it is
   suppressed the same way. Cloak and uncloak start no slide phase.
3. Sustain behind the cloak follows the existing setting.
   `sustain_when_cloaked: "run"` restarts sustain through
   `_startSustain` (`:5525`), which iterates the sustain targets;
   including the slide target there means a slide sustain runs behind
   the cloak exactly when a container sustain does, and pauses when
   the operator chose pause. One setting governs both scopes.

Obligations for the wiring prompt (tests to write then, not now): a
renderer case with a slide Entry mid-flight when Cloak lands (stage
animations cancelled, page hidden, zero motion), decloak showing the
staged slide with no slide entry, and slide sustain obeying both
values of `sustain_when_cloaked`.

## None means off

A slide phase set to `None` resolves to no definition
(`_resolveSlotDef`, `display.js:3072` returns null for `None`/`"none"`),
and every collector pushes a target only when its slot resolves. A
theme with all container phases and all slide phases `None` therefore
collects empty plans in every phase and creates zero animations,
meeting the A0 bar (`document.getAnimations().length === 0`, the
assertion shape in `tests/test_a0_no_motion_dom.py:125`). The slide
target existing in the list is not enough to animate: plans are built
from resolved slots, as they are for containers today. The wiring
prompt's all-off matrix must include the slide slots.

## Authoring shape in the Designer (described, not built)

The Animations panel already has an "Animate" chip row choosing the
element (`_element_chips`, `ui/widgets/theme_designer/`
`animation_panel.py:180`), offering Text and Border from the element
registry. Proposal: a third chip, **Slide**, in the same row.
Selecting it binds the five phase cards to `theme.slide_animation`
instead of the selected container; dropdowns offer slide-scope
definitions through the same role filter; the ParamForm below renders
their params as it does for any definition; replay targets the
preview's slide target. Picking a container in the middle list does
not disturb the Slide cards, and the Slide cards never write to a
container. A separate picker or tab is the alternative; the chip row
already means "which part animates", and slide is another part, so one
panel grammar covers both scopes. The chip-versus-picker choice is
filed with the storage question below.

## Units: only `whole` translates

`UNITS` (`core/animation_definitions.py:51`) is `whole`, `line`,
`word`, `letter`. Letter, word and line are container concepts: the
reveal player splits text nodes inside one text element
(`_splitReveal`, `display.js:3235`) and groups them by their offsets
within that element (`_revealGroups`, `:3321`). A slide has no text
node of its own. A "slide letter reveal" would have to define a scene
order across containers, cross-container rewrap behaviour and
per-container fonts, none of which exists today; silently ignoring
the unit would play the wrong motion. Proposal: slide definitions
are restricted to `whole` (the stage element is the one box), enforced
by the parser rule above. A scene-ordered split reveal can be its own
later proposal. Filed as a KOSHER-DECIDES item for confirmation.

## Schema version question (reported, not decided)

Two version numbers exist: theme `SCHEMA_VERSION` = 2
(`core/theme_schema.py:48`) and definition `FORMAT_VERSION` = 1
(`core/animation_definitions.py:42`). Standing instruction keeps the
theme schema at 2 unless Kosher rules otherwise; this proposal does
not bump either.

Reasoning for Kosher:

- The `scope` field alone (AN12 item 2) needs no bump to be safe
  inside this build: built-in definitions ship with the code, and
  container themes written before AN12 parse unchanged because absent
  scope defaults to container. The exposure is exchange between
  builds: a user definition stored inside a theme slot is written
  with `scope` present (`stored_data()`), and an older build's parser
  refuses unknown top-level keys (`parse_definition`, `:500`), which
  drops that slot rather than misplaying it.
- Persisting `slide_animation` in themes (the wiring prompt) is the
  bigger step: a new top-level theme key that older builds do not
  know. Options: (A) no bump, additive key, older builds ignore or
  drop slide slots; (B) bump theme `SCHEMA_VERSION` to 3 at wiring
  time with a migration defaulting absent `slide_animation` to all
  `None` (today's behaviour), so old builds refuse new slide themes
  loudly instead of silently losing motion; (C) bump only the
  definition format.
- Recommendation recorded for the ruling: decide at wiring time;
  lean (B) if `slide_animation` becomes persisted theme data, because
  a silent slot drop on another computer is harder to notice than a
  version refusal. AN12 itself changes neither number.

## What AN12 does and does not do

- Item 2 adds `scope` to the parser, specs and motion data, declares
  `scope: "container"` on every built-in, and proves Typewriter
  through the user-file path. Slide definitions then parse but are
  offered and played nowhere: the element registry has no slide
  element, so no card offers them and no collector targets the stage.
- Item 3 adds one fade demonstration inside the AN7 Designer preview
  sandbox only, behind the same guard pattern as Play All.
- Wiring (target collection in live playback, Cloak obligations,
  overlap layer roots, Designer Slide chip, schema version ruling)
  is deferred to a later prompt after review of this document.
