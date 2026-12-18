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
| THEME-DRIVEN | 12 (#9, #10, #11, #12, #13, #14, #15, #17, #19, #21 and the two SVG/opacity rows) |
| HARDCODED | 2 (#2/#3 and #4: one dead mechanism, duplicated in both CSS copies) |
| OUT OF SCOPE | 7 (#6, #7, #8, #22, #24, #25, #26) |
| no motion (explicit none / hard cut / static) | the rest |

## What the audit means

The motion that reaches the audience is theme-driven except the dead
`.rc-cursor` blink rule, which no element can ever use. Absence is already
"none": unknown or empty animation slots resolve to no animation and no
fallback is invented (`_resolveSlotDef`, `_playElementAnimation`).

The designer's own UI (panel hovers, dropdown fades, editor chrome) is out of
scope and was not touched.
