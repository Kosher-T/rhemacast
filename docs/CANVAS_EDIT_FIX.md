# Canvas editing snap fix (integration/release)

## Item 0: branch consolidation

`integration/release` was created from `feat/typewriter-fade` and
`feat/sections-toc` (which held the merge of that chain with
HOTKEY and SYNTAX16) was merged into it; the merge fast-forwarded
to the sections-toc tip plus one renderer-parity fix commit. Every
local branch is an ancestor of `integration/release` except:

| Branch | Commits not in the release | Disposition |
|---|---|---|
| an4/animation-definitions | 9 | Superseded original AN4 work; the same features landed via an5 and later (test_an4 passes on the release). Merging would duplicate. |
| designer/new-theme-button | 1 | Patch-identical cherry-pick already in the tree (AN10 995b419). |
| fix/container-grid-position | 3 | Grid placement rewrite, not yet ruled; conflicts in premise with mainline P3b/position work. Awaiting Kosher. |
| fix/group-grid-referent | 8 | Supersedes container-grid (contains its 3 commits); same pending ruling. |
| freebuff/theme-designer-ui-token-widgets | 1 | Single WIP commit, no tests quoted. |
| wip/text-groups | 4 | Old phase9 test updates; superseded by later suites. |

Missing-from-release tasks named in the prompt: HOTKEY present
(merged at the syntax16 base), trigger fix (the typewriter-fade
base chain: AN10/STT1/AN12/restore/ties/fade), sections and ToC:
sections omitted as a UI task (no commits exist yet; the section
parser syntax shipped in SYNTAX16), ToC has no commits at all.

## Item 1: reproduction (real drags, operator theme copy)

Probe: `/tmp/opencode/restore/snap_probe.py` (real QTest drags on a
shown ThemeDesignerTab, longest sample so painted rects have grown:
verse paints 1800x474 against nominal 541x103). Logged per press,
move and release: stored position, nominal rect, painted rect, and
the rect the drag reads.

Findings:

1. Drag out and back committed the far delta permanently:
   press at the verse center, move +60/+40 design px, move back to
   the press point, release: stored canvas offsets kept +60/+40 and
   the document revision advanced. Cause: `_update_drag` returns
   early below the press threshold, so returning to the start never
   recomputes the delta; the release commits the last computed
   (farthest) state.
2. Resize reads the painted rect: the drag origin was the overlay
   box, whose x/y/width/height are the renderer's grown rects wins.
   A resize payload is absolute, so a handle drag wrote the painted
   size (1800-ish) into stored geometry. Move commits were
   delta-based from nominal, so moves mostly survived; resize and
   the live preview did not.
3. Group drag origin and clamp read the painted union: with the
   painted group touching the canvas edge, a +30 design px group
   drag committed dx=0 (clamped in painted space) while dy applied.
4. Late painted results rebuild the overlay mid-drag: preview
   frames re-sync boxes from `_painted_rects`, so a renderer repaint
   (for example a sample change) moved the frames and handles under
   the pointer while the drag state still pointed at press-time
   painted coordinates.
5. Press/focus alone changed nothing in storage (revision stable):
   the visible snap on focus is the selection being painted at the
   grown rect, then the first real move committing painted-space
   numbers (findings 1-3).

The group-tie commits were checked: 20162f7 rewrote group-tie
placement in both solvers and the Python mirror, and be3d85b is the
test suite. The nominal resolver and `subtree_box_rect` agree (ties
suite green before and after); `_apply_rect` measures group-tied
drags from the nominal subtree box. No tie-math defect was found:
branch erratics came from findings 1-3 feeding painted-space rects
into nominal writes, not from the tie arithmetic itself.

## Item 2/3: fix and tests

One fresh nominal snapshot per drag: overlay boxes now carry the
nominal rect alongside the painted one; `_begin_drag` and group
drags start from nominal (group union via `rect_nominal`), snap
lines are collected in nominal space, and the press threshold
undoes the in-flight preview when the pointer returns, so release
at the press point commits nothing. While a drag is active the
workspace stops substituting painted rects into boxes and group
frames, so late renderer results cannot move the drag; painted
frames resume at release. Ties and clamps keep their stored gaps;
nothing clamps a branch in nominal space beyond the existing
canvas clamp applied to the nominal rect.

Tests: `tests/test_canvas_drag_snapshot.py` (8 passed: press without
moving changes nothing, out-and-back exact, trunk and group live
rects from the nominal snapshot, resize writes the nominal delta,
drilled branch drag, tie gaps preserved while content grows, and a
mid-drag sample change cannot move the drag). Regression suites
green: canvas_restore_geometry 9, group_branch_drag 5, snap_drag 12,
snapping 28, nominal_geometry 14, ties_absolute 11. Pre-existing
failures verified on the parent tree are recorded in TEST_DEBT.
