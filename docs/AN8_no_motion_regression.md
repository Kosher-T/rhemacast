# AN8: something plays with every animation off (items 0 and 1)

Reproduction first, then the trace. No fix in this note.

## Item 0: the reproduction

### A verified all-off theme plays nothing, anywhere

Built a three-container theme (verse, reference, translation) with every
phase slot explicitly `None` on every container and text block, no
property tracks, no Sustain, verified in the raw dict, then run through
`core.theme_schema.normalize_theme` and through the Designer panel's
load/round-trip (`AnimationPanel.load_theme(...).theme()`). Both outputs
contain zero non-None animation values.

That resolved theme was displayed in headless Chrome in both renderer
copies (`display/display.js` and the embedded copy in
`ui/widgets/display_view.py`), with `content_types` attached as the real
tabs send it, through this trigger sequence: first Scripture display,
Scripture change, theme switch (to a second all-off theme with overlap
motion settings), first deck slide, same-deck Next, other-deck Next,
Out toggle, In toggle, Cloak, Uncloak, Clear, display after Clear.
Instrumentation wrapped `Element.prototype.animate` (and the SVG
prototype) before any payload and sampled `document.getAnimations()`
every 25 ms for 700 ms after each trigger, plus an A0-style computed
style scan (animation-name, transition-duration, pseudo-elements).

Result in both copies: **zero animate calls and zero running animations
on every trigger**, and an empty computed-style scan. A genuinely
all-off theme is still, through the real `handlePayload` path the
Display tabs drive.

### The shape that does play while every phase slot is None

The operator's working theme (`themes/template.json`, uncommitted,
read-only here) was then resolved exactly as the tabs resolve it
(`core.theme_loader.resolve_theme("template", kind=SCRIPTURE)`) and
displayed the same way. Its structure, in the parts that matter:

- Every phase slot on every container and block is absent/None.
- `containers[0].animation.properties["border.draw"]` is present:
  phase `entry`, duration 1000 ms, direction counterclockwise.
- `containers[0].border` paints (6 px dotted), so the Border element
  exists for that container.
- Resolved output keeps the track (and drops its legacy `speed` key).

Result: **one running animation on display** (maxAnims 1 over the
window), none on the following Scripture change. The mechanism, by
`animate()` stack and by elimination against the variants below, is
`_applyBorderDrawOverlay` via the `border.draw` property animator
(`display.js`, PROPERTY_ANIMATORS): on an entry display the renderer
plays property tracks for the entry phase even when the entry slot
itself is None, because tracks are an independent channel
(`_runAnimation`: "Property tracks run even when the slot is empty").

Variants run through the same Chrome driver (resolved themes,
all phase slots None unless stated):

| Shape | display | change | Why |
|---|---|---|---|
| all-off (verified above) | still | still | nothing to play |
| border.draw track only, phase entry | **border draws** | still | track plays on its phase regardless of slot |
| container (Border element) entry slot only | **border layer fades** | still | slot plays on `.rc-border-layer` |
| split config only | still | still | split runs only under a slot |
| slot `{type: fade_in}` with no duration | **text fades 600 ms** | still | normalize fills duration 600 with a warning; the type is set in data, the panel selector shows it chosen, so this is not "off" |
| Sustain slot with a sustain-role definition | still on display/change in the repro | still | see sustain note below |

Fully qualified answer for the reported symptom: element
`.rc-border-layer`'s SVG border path, mechanism border.draw property
track (WAAPI on the path via `_applyBorderDrawOverlay`), driving
value `containers[0].animation.properties["border.draw"]` with
`phase: "entry"` in the operator's theme file, duration 1000 ms after
resolution. It plays on entry displays (first display, after Clear,
after Out/In, theme-switch rebroadcasts that re-enter) while every
phase slot shows None.

### Why the panel makes this easy to miss

Loaded into `AnimationPanel`, that theme shows Text entry as `none`,
chips `[text, border]`, and the border.draw section (Phase, Direction,
From, To, Duration 1000) only after selecting the Border chip. With
Text selected (the default), nothing in the Animations tab mentions
the track. The same applies to container-level Border slots: visible
only under the Border chip. "Every phase None, as far as he can tell"
is exactly what the panel shows in that state, and it is accurate for
the Text element while Border data plays.

## Item 1: trace to origin, suspect by suspect

Each suspect from the task, with the evidence gathered:

- **AN3 conversion writing a non-None default where the source was
  off: ruled out.** `inline_animation_references`
  (`core/theme_schema.py:2402-2515`) returns `"none"`, empty and
  missing slots unchanged (lines 2429-2430, and `walk` only touches
  keys present). Verified empirically: missing-keys, empty-dict and
  explicit-None shapes convert 0 slots and normalize to no animation
  values. The one default normalize does fill is `duration_ms: 600`
  (with a warning) when a slot dict already carries a `type` but no
  duration; that line predates AN3 (present since the initial v2
  schema commit `1597593`) and the slot is visibly chosen in the panel,
  so it is not an off phase coming alive.
- **AN4 definition loader applying default tracks/durations to unset
  slots: ruled out.** The loader only registers definitions; `spec`
  defaults are used when the panel creates a slot from a chosen type.
  No loader path writes into a None slot (shapes above stay clean
  through load, normalize and panel round-trip).
- **AN5 token resolution introducing a fallback: ruled out.**
  `resolve_shared` (`core/theme_shared.py:309-324`) runs
  `expand_colors` over animation dicts that already exist; it rewrites
  colour strings and cannot create a slot or track.
- **AN3 50 ms Duration minimum reaching a None phase: ruled out.**
  The minimum applies only while a phase is active
  (`ui/theme_kit/animation_phase.py:615, 847`: low is 0 when mode is
  none). Switching a phase off writes the off value through
  `_on_switch`/`_slot_edits`, which removes the slot; the verified
  round-trip stays clean.
- **Sustain gaining an unconditional default: ruled out.** A Sustain
  slot holding an IN-role animation (fade_in) is dropped by the
  normalizer's role check (verified: resolves clean). Built-ins have
  no SUSTAIN role (AN3); a sustain-role user definition plays only
  when deliberately stored, and in the repro it did not start on
  display or change at all. Nothing plays Sustain from a None slot,
  cloaked or not.
- **Fresh container defaults: ruled out.**
  `ThemeDocument.add_container` creates a container whose
  `animation` is null; normalized output stays clean.
- **The Motion section itself: ruled out as a motion source.** All
  four settings only order or suppress pair/sustain behaviour of
  slots and tracks that exist; with no slots and no tracks every
  combination sampled (sequential and overlap, pause and run, instant
  and out_in) stayed still in the trigger matrix.

**Root cause.** The playing mechanism is the long-standing independent
property-track channel: `border.draw` plays on its named phase
regardless of that phase's slot, by design since the v2 property-track
model, and the Border element introduced in AN1 (`771cfbc`) scopes its
panel editor under the Border chip only. No AN3-AN7 commit introduced
a default, a fallback, or a conversion that writes this track; the
track in the working theme file is stored data (its legacy `speed`
key, dropped on resolve, marks it as written by an older panel).
What regressed is observability: AN1's element scoping (kept through
AN3, AN6, AN7) means the playing Border data is invisible while Text
is selected, and the A0 guard never covered it (next section). So the
fix in item 2 is surfacing, not playback changes: Border data must be
visible from the Animations tab even when Text is selected, so "every
animation off" can be verified in one place. Playback of a genuinely
set track or Border slot does not change, and no existing theme data
is repaired (the track is well-formed stored data; removing it is the
operator's explicit `Remove track` action under the Border element).

## Why the A0 guard did not catch this

Three holes, all verified by running the guard today:

1. **Coverage shape.** `test_a0_no_motion_dom.py` themes have no
   painting border (the container has no `border` key, so no Border
   element exists), no container-level slots with values, and no
   property tracks. The Border element channel was never exercised
   by the runtime guard.
2. **The runtime guard is red for a stale reason.** Both
   `test_a_slide_change_is_still_without_theme_animations` variants
   fail on stale sample text (the synchronous sample still shows the
   harness page's default Genesis text because the render is
   rAF-coalesced), and the moving sanity test fails with it
   (6 pre-existing failures, documented in `docs/TEST_DEBT.md`). A
   permanently red file trains everyone to ignore it.
3. **The static allowlist rotted.** AN4 renamed `_playTypewriter` to
   `_playReveal` and AN7 added preview loop/play-all timers;
   `test_a0_motion_guard.py` now fails on unlisted owners
   (`_playReveal`, `_previewLoopStep`, `_playAllRun`, `_playAllFilter`)
   and stale `_playTypewriter` entries, so the guard that should have
   flagged new motion paths in AN4/AN7 was itself failing unnoticed.
   It also asserts only Designer-preview mechanisms for AN7's additions
   by allowlist reason, with no runtime check that the live path stays
   still.

Item 3 closes these: repair the stale DOM guard driver, refresh the
allowlist with reasons, and add runtime guards through the real
payload path for a verified all-off theme **with a painting border**,
a fresh container, a converted legacy theme, and a panel
round-tripped theme, across every trigger, plus a positive control
proving the same checks detect a lone border track playing.
