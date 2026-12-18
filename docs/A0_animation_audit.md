# A0: Animation audit

Branch `a0/animation-audit` from `s14/snap` (the latest accepted branch). No
push. No em dash. `SCHEMA_VERSION` stays 2. Effects untouched.
`themes/template.json` untouched.

## Method

Searched both renderer copies (`display/display.js` and the JS embedded in
`ui/widgets/display_view.py`), both CSS copies (`display/themes.css` and the
CSS embedded in `display_view.py`), `display/display.html` and
`display/animation_defaults.js` for: `animation`, `@keyframes`, `transition`
(in every shorthand and in JS-assigned inline styles), `scroll-behavior`,
`will-change`, `requestAnimationFrame`, `setTimeout`, `setInterval`,
`.animate(`, SMIL (`animate`, `animateTransform`), media (GIF, APNG, video,
Lottie), `QPropertyAnimation`/`QVariantAnimation` on the Qt side, and every
class toggle or inline opacity/visibility write that could trigger a
transition. Read every hit in context.

The two JS copies differ by one existing block (the embedded copy preloads the
Nunito face, `display_view.py` lines 282-285); everything else is the same
code. Line numbers below are `display/display.js` (the embedded copy is the
same + 4 lines after the preload block). CSS line numbers are
`display/themes.css`.

## Table

Verdicts: THEME-DRIVEN (a theme value decides whether and how it moves),
HARDCODED (moves without the theme asking), OUT OF SCOPE (not motion the
audience sees on a displayed slide).

| # | File:line | Mechanism | What it does | Driven by | Verdict |
|---|---|---|---|---|---|
| 1 | `themes.css:76` | CSS `transition: none` | Explicitly disables transitions on the container | nothing | no motion (explicit none) |
| 2 | `themes.css:234` | CSS `animation: rc-blink 1s step-start infinite` on `.rc-cursor` | Blinks opacity 1 -> 0 -> 1 forever | nothing: no element ever gets the class (the typewriter uses `.rc-tw-cursor`, not `.rc-cursor`) | HARDCODED, dead |
| 3 | `themes.css:237` | `@keyframes rc-blink` | The keyframes of #2 | nothing | HARDCODED, dead |
| 4 | `display_view.py` embedded CSS (same two rules) | Same as #2/#3 | Same | nothing | HARDCODED, dead |
| 5 | `display.html:13-16` | Inline CSS | Static layout rules only | nothing | no motion |
| 6 | `display.js:44` | `setTimeout(connect, 2000)` | WebSocket reconnect | network state | OUT OF SCOPE (not visual) |
| 7 | `display.js:342` | one-shot `requestAnimationFrame` for the border shadow | Re-measures the shadow host after layout | container border geometry | OUT OF SCOPE (layout sync, no interpolation; one frame) |
| 8 | `display.js:1325-1432` | preview paint scheduler: `requestAnimationFrame` loop + 1 s `setInterval` heartbeat | Coalesces theme edits to one paint per frame, then idles | newest theme value | OUT OF SCOPE (scheduling, not motion; no interpolation, only `window.__RC_PREVIEW`) |
| 9 | `display.js:2825-2886` | v1 fallback: injected `@keyframes` + `el.style.animation` | Plays a named preset on a raw v1 payload | `animations.display_enter/between_slides` (v1), `containers[].animation.type` | THEME-DRIVEN (v1 raw payload only; a resolved v2 theme never reaches it) |
| 10 | `display.js:3140-3300` | typewriter: `requestAnimationFrame` reveal, `setInterval` cursor blink, finish timers | Reveals text span by span, blinks the caret | `blocks.<block>.animation.transition.in` type `typewriter`, `duration_ms`, `delay_ms`, `cursor.blink_ms`, `cursor.hide_after_ms` | THEME-DRIVEN |
| 11 | `display.js:3314` | `el.animate(frames, ...)` (WAAPI) | Plays the resolved keyframes | `animation.<phase>` slot and `animations.<name>` (duration, easing, keyframes) | THEME-DRIVEN |
| 12 | `display.js:3560` | SVG `path.animate` for `border.draw` | Traces the border | `animation.properties["border.draw"]` | THEME-DRIVEN |
| 13 | `display.js:3596` | `setTimeout(finish, delay + duration)` | Cleanup fallback for #12 | same as #12 | THEME-DRIVEN |
| 14 | `display.js:3997-4035` | overlap/phase `setTimeout`s and `_phaseTimer` | Gates the in/out pair and the swap | `motion.transition` / `motion.in_out` = overlap, `motion.overlap_in_offset_ms`, phase durations | THEME-DRIVEN |
| 15 | `display.js:5282` | `_sustainTimer` + infinite WAAPI iterations | Runs sustain animations | `animation.sustain`, `motion.sustain_when_cloaked` | THEME-DRIVEN |
| 16 | `display.js:5200-5222`, `5373-5386` | class toggles `hidden`, inline visibility | Hard show/hide | payload/render state | no motion: no transition is defined on `.hidden`, so it is a cut (the desired behavior) |
| 17 | `display.js:2654`, `2697`, `1135` | `classList.remove("hidden")`, inline opacity from the theme | Sets the resting state directly | `containers[].opacity` | THEME-DRIVEN (a value, not a motion) |
| 18 | `display.js:2305` | `node.style.opacity = look.opacity` for outlines | Static style | theme outline | no motion |
| 19 | `display.js:3117`, `3205`, `3248` | inline `visibility` toggles | Typewriter reveal and caret | see #10 | THEME-DRIVEN |
| 20 | `display.js` SVG outline conversion (`convertOutlineScope`, `_ocSnapshot`) | Creates SVG copies of text | Static geometry | theme outline | no motion |
| 21 | `display.js` background image (`theme.canvas.background`, container background) | Paints an image asset | GIF/APNG would animate on its own | the theme's asset | THEME-DRIVEN by the asset (the renderer has no video/Lottie support) |
| 22 | `display_view.py:6192` | `QTimer.singleShot(1000/60)` grown-rects polling | Asks the renderer for painted rects | measurement | OUT OF SCOPE (measurement, not motion) |
| 23 | `display_view.py` Python wrapper | No `QPropertyAnimation`, `QVariantAnimation` or opacity effect anywhere in the display/preview path | nothing animates on the Qt side | nothing | no motion |
| 24 | bundled font `Nunito` (`font-display: swap`, embedded preload) | Font swap after load can reflow text once | font loading | OUT OF SCOPE (a load-time relayout, not an animation; happens before a slide is displayed) |
| 25 | Designer Stage overlay (selection ring, ropes, hover, group frame) | Editing aids painted on demand | operator input | OUT OF SCOPE (designer UI, not the audience) |
| 26 | `prefers-reduced-motion` (`_reducedMotion`) | Skips every phase | OS preference | OUT OF SCOPE (removes motion, never adds it) |
| 27 | `animation_defaults.js` `RC_ANIM_DEFAULTS` | Duration/easing/cursor defaults for a theme-requested animation | `core/animation_registry.py` | parameter defaults, not motion by themselves |

## Counts

| Verdict | Hits |
|---|---|
| THEME-DRIVEN | 10 (#9, #10, #11, #12, #13, #14, #15, #17, #19, #21) |
| HARDCODED | 3 rows, one mechanism (#2/#3 and #4: the dead blink, duplicated in both CSS copies) |
| OUT OF SCOPE | 7 (#6, #7, #8, #22, #24, #25, #26) |
| no motion (explicit none / hard cut / static / defaults) | 7 (#1, #5, #16, #18, #20, #23, #27) |

## What the audit means

The motion that reaches the audience is theme-driven except the dead
`.rc-cursor` blink rule, which no element can ever use. Absence is already
"none": unknown or empty animation slots resolve to no animation and no
fallback is invented (`_resolveSlotDef`, `_playElementAnimation`).

The designer's own UI (panel hovers, dropdown fades, editor chrome) is out of
scope and was not touched.

## Report

Branch `a0/animation-audit` from `s14/snap` (`86c2b60`), the latest accepted
branch. Nothing pushed.

### Commits

| Commit | Item |
|---|---|
| `8352481` | 2: drop the dead cursor blink (test + fix) |
| `c8c54e2` | 0: this audit |
| `eaf05de` | 1: runtime no-motion proof (DOM and real frames) |
| `19456b6` | 3: the standing motion guard |
| `7734c6c` | the old stylesheet allowlist follows the removal |
| (this one) | 4: frame strips, measurements, report |

### The only HARDCODED motion

`.rc-cursor { animation: rc-blink 1s ... }` plus `@keyframes rc-blink`, in
`display/themes.css` and in the embedded CSS of `ui/widgets/display_view.py`.
No element ever gets the class (the typewriter uses `.rc-tw-cursor`, whose
blink is a JS interval from the theme's `cursor.blink_ms`), so it was dead,
but it was motion no theme value could switch off. Both copies were removed.
No theme-driven animation changed. The old allowlist test that called it "the
typewriter cursor" was corrected.

### Runtime numbers

Headless Chrome, real page, both renderer copies:

| Reading | No-animation theme | One 500 ms entry fade |
|---|---|---|
| `document.getAnimations()` | 0 at every one of 22 samples | at least 1 in the first 10 samples |
| Elements with computed `animation-name` or non-zero `transition-duration` | 0 (whole DOM, shadow roots, SVG, `::before`, `::after`) | 0 (a WAAPI fade sets no computed `animation-name`, so the count is the detector) |
| Renderer rAF | 0 (only the one-shot border-shadow layout sync) | 0 extra |
| Renderer timers | 0 | 0 extra |
| DOM signature after the first frame | identical for all 20 frames, no mutation | changes across frames |
| Re-broadcast of the same content | identical signature | n/a |

The same check catches a real animation, so it can fail.

### Frame table

`tools/a0_frame_strips.py`, real Chrome frames over CDP, diff in changed
pixels against the first painted frame. Capture cadence is about 100 ms, so
the +16 and +32 requests land on the same captured frame; the elapsed time is
what was actually captured.

| Scenario | Requested | Captured | Changed pixels |
|---|---|---|---|
| Hard cut | +16 ms | +95 ms | 0 |
| Hard cut | +32 ms | +95 ms | 0 |
| Hard cut | +80 ms | +95 ms | 0 |
| Hard cut | +320 ms | +309 ms | 0 |
| Fade | +16 ms | +118 ms | 264 |
| Fade | +32 ms | +118 ms | 264 |
| Fade | +80 ms | +118 ms | 264 |
| Fade | +320 ms | +366 ms | 266 |

Strips and sidecars: `docs/screenshots/a0_motion/`.

### Test results per file

| File | Result |
|---|---|
| `tests/test_a0_no_hardcoded_motion.py` | 2 passed |
| `tests/test_a0_no_motion_dom.py` | 6 passed |
| `tests/test_a0_no_motion_pixels.py` | 3 passed |
| `tests/test_a0_motion_guard.py` | 6 passed |
| `tests/test_display_js.py` | 103 passed, 2 pre-existing failures |
| `tests/test_keep_ratio_growth.py` | 8 passed |
| `tests/test_display_deck_formats.py` | 7 passed |
| `tests/test_per_element_animation.py` | 10 passed, 6 pre-existing failures, 1 skipped |
| `tests/test_theme_v2_animations.py` | 86 passed, 1 pre-existing failure |
| `tests/test_display_motion_state.py` | 5 passed |
| `tests/test_phase7_display.py` | 8 passed |
| `tests/test_display_render_matrix.py` | 6 passed, 6 pre-existing failures |
| `tests/test_display_step_and_push.py` | 29 passed, 1 skipped |
| `tests/test_display_payload_kind.py` | 28 passed |

Pre-existing failures were checked against a worktree at the branch base, not
assumed.

### KOSHER DECIDES

1. **The v1 fallback stays.** `_applyAnimation` injects hardcoded CSS
   keyframes, but a raw v1 theme payload names the animation type and a
   resolved v2 theme never reaches it. It is on the guard allowlist as
   theme-driven. Removing it would break v1 files.
2. **Parameter defaults are not invented motion.** `RC_ANIM_DEFAULTS`
   (duration, easing, cursor blink 500 ms) fills fields of an animation the
   theme asked for. A theme with no animation still plays nothing.
3. **The typewriter caret blink is a JS interval**, part of the typewriter
   the theme requested (`cursor.blink_ms`), not a CSS animation.
4. **The font swap is not motion.** `font-display: swap` can reflow text once
   while the font loads; it is a load-time layout change, not an animation,
   and happens before a slide is displayed. Left alone.
5. **The pixel proof runs in headless Chrome over CDP.** Grabbing a
   `QWebEngineView` in the offscreen Qt harness returns an all-black image
   (measured), so a Qt-side pixel diff would prove nothing.
6. **`tests/test_theme_v2_animation_runtime.py` is pre-existing red** in this
   tree (its theme's containers have no `type`, so the renderer paints only a
   box). It is the harness this work reuses; it was not "fixed" here because
   that is outside A0.

### NOT DONE

- The strips were not viewed. This deployment cannot report image content, so
  every strip sidecar says `agent_viewed: false`; the frame table and the
  pixel tests are the evidence. The prompt says images can be viewed, but I
  cannot honestly claim to have seen them.
- A real Wayland window (the harness is offscreen/headless).
