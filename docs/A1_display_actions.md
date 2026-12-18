# A1: Display-affecting actions (Decks tab)

Branch `a1/cloak-inout` from `a0/animation-audit`. Decks tab is
`ui/tabs/slides_tab.py`; Scripture is `ui/tabs/presentation_tab.py` and is out
of scope, pinned by tests.

State today: one `DisplayState` scope (`core/display_state.py`) holds
`cloaked` (cloak), `motion` (`core/motion_state.py`: Out/In plus the covered
state) and the live payload. The tab publishes through it and the renderer
(`display/display.js`) executes the motion actions.

Privilege levels (highest first):
1. Override cloak (decloak).
2. Push payload to live, and set In if the display is Out.
3. Preview display only.
4. Scripture tab only (out of scope).
5. Update the preview queue without the preview display (report only).

## Live queue (the LIVE strip, `SlideGridPanel("LIVE")`)

| Gesture | Handler | Preview display | Live queue | Live payload | In/Out | Cloak | Level |
|---|---|---|---|---|---|---|---|
| single click a card | `_on_live_slide_clicked` | no | yes (selection) | yes (`_show_slide(live=True)`) | model push (In if Out) | respected | none of the levels (pushes live without In button or decloak): report only |
| double click a card | `_on_live_slide_double_clicked` | no | yes | yes | In if Out | **decloaks** | 1 and 2 |
| Prev / Next button or hotkey | `_on_prev`/`_on_next` -> `_step_live` | no | yes | yes | model push | respected | none (steps live, no decloak): report only |
| Ctrl+Left/Right section hop | `song_nav_step`/`_end_song_nav` | no | yes (highlight) | yes on release (or blank then push) | model push | respected | none: report only |

## Preview queue (the PREVIEW strip)

| Gesture | Handler | Preview display | Live queue | Live payload | In/Out | Cloak | Level |
|---|---|---|---|---|---|---|---|
| single click a card | `_on_preview_slide_clicked` | yes | yes (selection) | no | no | untouched | 3 |
| double click a card | `_on_preview_slide_double_clicked` | yes | yes | yes | In if Out | **decloaks today** | 2 (decloak is the A1 change) |
| double click the preview screen | `_on_preview_double_click` | no | no | yes (replay) | In if Out | **decloaks today** | none of the levels: report (see KOSHER DECIDES) |

## Schedule

| Gesture | Handler | Preview display | Live queue | Live payload | In/Out | Cloak | Level |
|---|---|---|---|---|---|---|---|
| single click an item | `_on_schedule_click` | yes | no | no | no | untouched | 3 |
| double click an item | `_on_schedule_double_click` | yes | yes | yes | In if Out | **decloaks today** | 2 (decloak is the A1 change) |
| Prev/Next into the schedule | `_step_schedule` | no | yes | yes | model push | respected | none: report only |

## Search results (the deck library search box)

The Decks tab has no separate search panel: the deck list filters as you
type (`DeckListPanel._on_search`), and a result is a deck row.

| Gesture | Handler | Preview display | Live queue | Live payload | In/Out | Cloak | Level |
|---|---|---|---|---|---|---|---|
| single click a result | `deck_selected` -> `_on_deck_selected` | yes (slide 0) | yes (preview strip) | no | no | untouched | 3 |
| double click a result | none (the row emits one click only) | n/a | n/a | n/a | n/a | n/a | n/a |

There is no level-2 search-result gesture in the Decks tab to change.

## Buttons and other display-affecting actions

| Gesture | Handler | Effect | Cloak | Level |
|---|---|---|---|---|
| Cloak toggle | `_on_clear_recall` -> `_cloak_now`/`_uncloak_now` | blanks or restores instantly | toggles | 1 |
| In/Out toggle | `_on_motion_toggle` | Out plays exit and holds; In replays entry | **ignored while cloaked today** | A1 change |
| Output theme single click | `_on_output_theme_changed` | preview re-render | untouched | 3 |
| Output theme double click | `_on_output_theme_double_click` | live re-render + broadcast | respected (no decloak) | 2 without decloak |
| Deck edited as text / one slide edited | `_on_deck_text_updated`, `_on_deck_slide_updated` | preview strip (and preview screen only if it shows that deck) | untouched | 5 exists here |
| Lite Designer saved | `_on_lite_designer_saved` | preview strip + preview display | untouched | 3 |
| Deck deleted | `_on_deck_deleted` | clears the live/preview state if it showed that deck | untouched | none: report only |
| Outputs added/removed | `_on_outputs_changed` | re-publishes the preview | untouched | 3 |
| Tab shown | `resync_screens` | silent re-push of the shared payloads | respected (cloaked re-blanks) | none: report only |
| Translation renamed | `refresh_display_names` | preview + live re-broadcast | respected | none: report only |

## Level 5: does it exist?

Yes. `_on_deck_slide_updated` updates the preview strip card and only re-shows
the preview screen when the preview screen is already showing that deck and
slide; a card edited on another deck therefore updates the preview queue
without the preview display. No code change (report only, as the prompt asks).

## Actions outside the levels

- Single click on a LIVE queue card (pushes live).
- Prev/Next and Ctrl+Left/Right section hopping (step live).
- The preview screen double click (pushes live and decloaks).
- Output theme double click (pushes live, no decloak).
- Deck delete, outputs changed, resync, translation rename.

Only the preview screen double click's decloak is decided in this run (see
KOSHER DECIDES); the rest keep their behavior.

# A1 report

Branch `a1/cloak-inout` from `a0/animation-audit` (`28d6f81`). Nothing pushed.
`themes/template.json` untouched. No em dash. `SCHEMA_VERSION` stays 2.

## Commits

| Commit | Item |
|---|---|
| `9fbc387` | 0: delete the condemned tests |
| `875e859` | move the shared display-page harness out of the deleted file |
| `3733e33` | 2 and 3: one state model, one gate, In/Out under the cloak, reconnect |
| `9a05921` | 5: click privileges per tab |
| `f9c8ada` | 4: exit ends blank, entry never flashes |
| (this one) | 1 and 6: action map, report |

## Tests deleted (item 0)

| File | Before |
|---|---|
| `tests/test_per_element_animation.py` | 10 passed, 6 failed, 1 skipped |
| `tests/test_theme_v2_animations.py` | 86 passed, 1 failed |
| `tests/test_theme_v2_animation_runtime.py` | 22 passed, 20 failed |
| `tests/test_display_render_matrix.py` | 6 passed, 6 failed; the 3 outline tests x 2 renderers deleted, now 6 passed |

Nothing else was weakened. The A0 tests are kept.

## Test results per file (this run)

| File | Result |
|---|---|
| `tests/test_a1_motion_commands.py` | 8 passed |
| `tests/test_a1_reconnect.py` | 3 passed |
| `tests/test_a1_decks_privileges.py` | 11 passed |
| `tests/test_a1_cloak_frames.py` | 3 passed |
| `tests/test_a0_motion_guard.py` | 6 passed |
| `tests/test_a0_no_hardcoded_motion.py` | 2 passed |
| `tests/test_a0_no_motion_dom.py` | 6 passed |
| `tests/test_a0_no_motion_pixels.py` | 3 passed |
| `tests/test_motion_state.py` | 54 passed |
| `tests/test_slides_clear.py` | 15 passed, 2 pre-existing failures |
| `tests/test_display_step_and_push.py` | 29 passed, 1 skipped |
| `tests/test_display_js.py` | 103 passed, 2 pre-existing failures |
| `tests/test_keep_ratio_growth.py` | 8 passed |
| `tests/test_display_deck_formats.py` | 7 passed |
| `tests/test_display_motion_state.py` | 5 passed |
| `tests/test_phase7_display.py` | 8 passed |
| `tests/test_display_render_matrix.py` | 6 passed |
| `tests/test_display_payload_kind.py` | 28 passed |

Pre-existing failures were compared against a worktree at the branch base.
The test files that construct WebEngine tabs exit with the same
"WebEnginePage still not deleted" teardown message as the existing suite; that
is pre-existing in this environment.

## State model

Three values per scope (`core/display_state.py`): `cloaked`, the motion
`Out/In` (`core/motion_state.py`), and the live payload. Commands:
`set_cloaked`/`set_cloak`, `motion.set_in`/`set_out`, `publish_live`. The one
gate is `DisplayState.live_blocked(payload)`: both tabs' broadcast paths and
`publish_live` ask it; the model still advances while blocked.

Initial values at app start: not cloaked, motion `empty`, no live payload. That
is consistent (nothing is shown, nothing is covered) and kept.

## State matrix

| Cloaked | In/Out (covered) | Screen | In/Out button | Cloak button |
|---|---|---|---|---|
| no | shown | content | OUT | off |
| no | out | blank after exit | IN | off |
| no | entering/transitioning | animating | OUT (until settled) | off |
| yes | covered shown | blank | OUT | on |
| yes | covered out | blank | IN | on |

Cloak alone never changes the In/Out button. An In/Out command behind the
cloak flips the button and only changes what decloak restores.

## Deterministic ordering

- Cloak: blank first. `set_cloaked(True)` emits `cleared` (the live view plays
  the instant `cloak` action, no exit) before the OBS cloak action is sent.
  Pushes during the cloak are muted in the model and gated at the router, so
  no frame can carry content.
- Cloak during Entry or Exit: cancelled, never resumed. Covered remembers
  shown/out; decloak restores the settled state (no mid-animation frame).
- Out during Entry: the renderer cancels the entry and plays the exit from the
  current frame; the button flips to IN immediately (the command, not the
  animation).
- In during Exit: the renderer replays entry; the button flips to OUT.
- Rapid clicks: every command goes through the same `toggle_target`, so the
  final label and state always match the last accepted command.
- Cloak and decloak never change the In/Out button; the sustain "While
  cloaked" setting is unchanged (`pause` by default, `run` keeps it alive and
  can reveal a mid-sustain frame, as before).

## Frame table

Real Chrome frames over CDP (changed pixels against the reference frame).

| Step | Changed pixels |
|---|---|
| cloak: content to blank | 269 |
| 5 frames while cloaked vs the blank frame | 0, 0, 0, 0, 0 |
| a display payload sent behind the cloak (bypassing the tab gate), 5 frames | 0, 0, 0, 0, 0 |
| decloak: blank to revealed current payload | 269 |
| Out: content to the end of the exit | 269 |
| 5 frames after the exit vs its end frame | 0, 0, 0, 0, 0 |
| In: end to content again | 269 |

## KOSHER DECIDES

1. **The preview screen double click no longer decloaks in the Decks tab.**
   It fits none of the levels (it is not a queue item), but the explicit rule
   "a double click never decloaks unless it is on a Live queue item" and the
   safety intuition decide it. One line in `_on_preview_double_click` reverts
   it if Kosher disagrees.
2. **Single click on a LIVE queue card pushes live** (it is today's
   behavior and fits no level). Left unchanged and reported.
3. **Prev/Next and Ctrl+Left/Right step the live screen** without decloaking.
   Left unchanged and reported.
4. **Level 5 exists**: a single-slide edit refreshes the preview strip card
   without the preview display when the preview screen shows something else.
5. **Cloak remains a shared scope value**, so it spans both tabs; privileges
   are per tab, the blanket is not.
6. **Scripture is untouched**: its code keeps its decloak calls and its
   `DECLOAK_GESTURES` constant documents them; one real-event test pins the
   preview-screen decloak.

## NOT DONE

- No image was viewed: this deployment cannot report image content, so no
  strip is marked `agent_viewed: true`. The frame table numbers are the
  evidence.
- The external display surface itself was not captured (no OBS/browser
  output in the harness); the frame proof runs on the shipped renderer page
  in headless Chrome, which is the same code and CSS the output serves.
- A real Wayland window.

## Follow-up: cloak, Out, decloak, then override

Reported: cloak, Out, decloak (blank), then double click preview, live or
schedule. The In/Out button flips to OUT at once, so the override is accepted,
but the screen stays blank as if still cloaked.

Root cause (renderer): decloaking to blank (`uncloak reveal:false`) set
`#stage.visibility = hidden` and left the motion state `empty`, because the Out
command given behind the cloak never reached the renderer. The next display
payload therefore had no show command, and In was ignored (`in` only plays
from `out`). The tab's model and button were right; the page was still blank.

Fix: `reveal:false` means the screen is Out (blank is a state, not a one-way
trip), a display payload lifts the page-level blank, and In lifts it too. Both
renderer copies edited identically; `node --check` passes.

Proven: `test_a1_cloak_frames.py` (a push and an In after decloak to blank both
change real frames) and `test_a1_decks_privileges.py` (the reported sequence
ends with the button OUT and the motion shown).
