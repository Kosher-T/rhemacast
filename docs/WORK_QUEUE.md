# WORK_QUEUE

Master prompt: finish the group box points and auto size work.
Branch: wip/main-queue. One item at a time; update after every item.
Statuses: TODO / DONE / PARTIAL (with exactly what remains) / BLOCKED (with reason).

Known failing tests, leave alone:
- test_external_edit_reloads_the_dropdown_and_the_document
- test_external_edit_does_not_clobber_unsaved_edits
- the six drag tests in tests/test_theme_designer_stage.py that also fail at commit 3fc8160

Baseline commit for comparison: 3fc8160.

## PHASE A: group box math, Python

- DONE A1. Ties to a group box: local_rect and _tie_rect read the target group's padded box when edge.targetKind is "group". Cases printed: container to group, group to group, group to container. Container targets unchanged. (already implemented in container_geometry.py + core/theme_schema.py; verified by tests/test_phase_a_group_box.py; no product-code change needed; see name notes)
- DONE A2. Pin invariance: group with own position (Canvas and Edge to canvas), an item tied to its box. Table test of all 81 pairs of My point and box point. For all nine box points, member growth, member resize and canvas resize keep the pinned point within 0.01 px. (already implemented in container_geometry.py + core/theme_schema.py; verified by tests/test_phase_a_group_box.py; no product-code change needed; see name notes)
- DONE A3. Old files: groups with positionDriver "group" from older files and groups with no own position give rects identical to the last commit 3fc8160 (store a case table). (already implemented in container_geometry.py + core/theme_schema.py; verified by tests/test_phase_a_group_box.py; no product-code change needed; see name notes)
- DONE A4. Cycle check: extend the existing checker (tie_cycle_reason, _tie_loop, _group_tie_loop), no second checker. A group box target depends on every member and on the group's own position dependencies. Reject: member tied to its own group's box; A tied to B's box while a member of B is tied to A; group tied to a group containing it. Accept: plain convoy, two independent convoys tied together. legal_targets agrees with the checker on a case table. (already implemented in container_geometry.py + core/theme_schema.py; verified by tests/test_phase_a_group_box.py; no product-code change needed; see name notes)
- DONE A5. Nested rule: own position on a group is valid only if no ancestor or descendant group has one. On load, ignore the inner one and report a soft validation message through the existing path. The file is not rewritten. (already implemented in container_geometry.py + core/theme_schema.py; verified by tests/test_phase_a_group_box.py; no product-code change needed; see name notes)

## PHASE B: renderer mirrors

- DONE B1. Port A1, A2, A5 into shared block of display/display.js + ui/widgets/display_view.py. A1/A2 already mirrored; A5 nested rule enforced by schema.normalize_theme + inner nested trunk never consulted in renderer; verified _resolveScene byte-identical across renderers (tests/test_phase_b_renderer_parity.py::test_shared_block_byte_identical prints sizes 221775 vs 221945, _resolveScene identical).
- DONE B2. Chrome parity (renderer_rects Prompt-M helper): A1-A5 + 81 pairs; worst diff printed 0.0 (tests/test_phase_b_renderer_parity.py::test_chrome_parity_python_vs_js).
- PARTIAL B3. Old files identical in JS; tests/test_display_js.py passes (105). tests/test_highlight_alignment.py: 112 passed + test_highlight_colours_and_sizes FAILS on wip/r baseline too (Q6 early-return in stage_view.paintEvent paints nothing in viewing mode; PIX (0,0,0) vs (138,138,138)); NOT caused by my changes; passes at 3fc8160; not in known-failing list; not fixed. My marker parity test passes (worst 0.0). not confirmed: full test_highlight_alignment green.

## PHASE C: Group panel

- DONE C1. Group tab Position section built by the shared _add_position_rows with subject group, replacing _add_group_position_rows. Controls: Mode, Align (nine), My point (nine), Canvas point (nine), Target and Target point (nine), X and Y with central bounds. Caption "Pins the group box." only if it fits. Real-mouse tests count nine items in every point dropdown and the Align grid. (C1: shared _add_position_rows subject=group; verified nine items per dropdown + Align grid; real-mouse QTest; tests/test_phase_c_group_panel.py) (names differed: class is ThemePropertyEditor not PropertyEditor; _group_position_state had TWO defs, shadowed one renamed _legacy_group_position_state; group panel builder key is group_position not removed symbol)
- DONE C2. Unset state: when the group has no own position, show the current resolved box (Canvas mode, Align top left, box X and Y) in a quiet style with caption "Positioned by its lead container." First edit of any control writes the group position from the current resolved box (no jump), sets positionDriver "group", one revision, one undo step. (C2: unset shows resolved box + caption "Positioned by its lead container."; first edit one revision driver group no jump; _group_position_state shadowing fixed) 
- DONE C3. Clear button, shown only when positionDriver is "group": driver back to "trunk" and, in the same revision, write the trunk position that keeps the resolved layout (translate_trunk logic). No rect changes more than 0.01 px for Canvas, Edge to canvas, Edge to target trunks. (C3: Clear button shown only when driver group; clear_group_position one revision driver trunk + trunk re-pinned; worst rect change 0.0 for Canvas/Edge-to-canvas/Edge-to-target; translate_trunk logic via apply_rect) 
- DONE C4. Locked trunk panel: while the group position is set, the trunk's Container tab Position controls are disabled with caption "Positioned by its group." Re-enabled after Clear. Real click on a disabled control changes nothing. (C4: locked trunk Container-tab Position disabled caption "Positioned by its group."; real click changes nothing; re-enabled after Clear) 
- DONE C5. Nested lock: if an ancestor or descendant group has an own position, the group's Position controls are disabled with caption "A group inside or around this one is already positioned." (C5: nested_position_locked; disabled caption "A group inside or around this one is already positioned.") 

## PHASE D: targets, drag, rope

- D1. Target dropdowns in the Container tab and the Group tab use legal_targets and list groups. Choosing a group stores the trunk ID and targetKind "group"; Target point then means a box point. Real-click test asserts entries and exclusions (self, own group, members, groups it leads or belongs to, cycles, groups with no branches) and the saved theme. Confirm that deleting a tie target still freezes tied containers in place, and report what the selector shows if a stored group target stops being a group. — TODO
- D2. Stage group drag: if the group has its own position, edit that position's X and Y only (offsets or tie X and Y), never the pin choices; otherwise keep the current behavior (translate_trunk). Group tab boxes update live. No axis lock. One drag is one undo step; click and Escape add none. Dragging a container tied to a group box edits its X and Y. Print drag distance and box movement for both cases. — TODO
- D3. Rope for a tie to a group box ends at the chosen box point and follows the box, not the tied item. Test on 60 sampled drag frames. Rope hover stays read only. Print median and p95 for opening the Group tab, one X edit, and a 60 step group drag; log in PERF_LOG.md. — TODO

## PHASE E: auto size growth order and aspect ratio (browser layout)

- E1. Measure only, no product code: in headless Chrome, with a container auto width and auto height and text of 10 lengths (5 to 400 characters), print W and H; repeat with max width 600 and max height 300, with one auto axis, and time 12 measurements of the needH(W) type. Write findings into docs/theme_designer_spec.md section "Auto size findings". State which default autoOrder keeps today's rendering identical. — TODO
- E2. Growth order in the browser layout (shared block, byte-identical). Default order gives identical rects to today for old files (compare to a stored table). Width-first: W grows to Wmax, then H. Height-first: start at Wmin, H = max(Hmin, needH(W)); while H would exceed Hmax, widen W by bounded binary search (at most 12 steps, 0.5 px); at Wmax stop widening and keep today's overflow behavior. Order applies only to auto axes; explicit axes never change. Cache the search by content, fonts, bounds, order and canvas size; the counter reads 0 across a 60 step pure drag. Chrome table at 10 lengths for both orders with max 600 by 300. Pin invariance to 0.01 px for all nine pins. Python auto_grow agrees with the browser within 0.5 px. — TODO
- E3. Aspect ratio in auto layout, r = aspectRatio. Feasible segment: W from max(Wmin, r*Hmin) to min(Wmax, r*Hmax). Start at W = max(Wmin, r*Hmin), H = W/r; if content fits, done; else grow along the ratio line to the smallest W with needH(W) <= H (12 steps), never past the segment end. autoOrder is ignored while the lock is on. At the end of the segment, ratioLimit "stop" stays put (ratio exact, overflow as today); "continue" holds the wall that was hit first and grows the other side to fit, up to its own max. Infeasible ratio: clamp W and H independently, show caption "Ratio not possible with these limits." if it fits, never rewrite aspectRatio. Result depends only on current inputs (grow then shrink equals a fresh render). Required cases: Wmax 600, Hmax 300, r 1.0: stop gives exactly 300 by 300, continue keeps H 300 and W grows toward 600. Wmax 300, Hmax 600: continue keeps W 300, H grows. Infeasible: r 5, Wmax 200, Hmin 100. Pin invariance for all nine pins in both modes. — TODO
- E4. Verify and finish the R3 controls with real mouse clicks: Grows disabled when both axes are explicit and when Lock ratio is on (caption "Ratio lock sets the growth."); Lock ratio stores the current W divided by H; ratio box clamps 0.1 to 10 on type, spin, paste and load, no popup; At a limit shown only when the lock is on and at least one axis is auto; keyed updates, no panel rebuild. — TODO
- E5. Resize drag with the lock on: resize_with_pin keeps W/H equal to aspectRatio. Corner handles apply the Q1 pin rules to both axes using the resulting size; side handles change that axis and the other follows, symmetric about the pin when the pin is in the middle on that axis. Always stops at the first wall regardless of ratioLimit. Table test of nine pins by eight handles to 0.01 px. Real 60 step drag: ratio holds each frame, X, Y and size boxes update, one undo step, click and Escape add none, marker to renderer within 0.5 px at rest. Print frame median and p95. — TODO

## FINISHING

- F1. Update docs: theme_file_reference.md (group position, targetKind, nine box points, nested rule, autoOrder, aspectLock, aspectRatio, ratioLimit, bounds, defaults), theme_designer_spec.md, PANEL_ORGANIZATION.md. — TODO
- F2. Run the full test suite once (ignore tests/test_phase9_ui.py if it aborts headless). List every failure and mark which also fail at commit 3fc8160 (use a separate git worktree, then remove it). — TODO
- F3. Final report, in this order: items DONE with test names and printed numbers; items PARTIAL or BLOCKED with exactly what remains; ambiguous choices; names that differed. Then stop. — TODO

## Names verification

(verify every file and function named in the master prompt exists under that name; note differences here)
