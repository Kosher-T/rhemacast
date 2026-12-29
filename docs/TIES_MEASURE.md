# Ties absolute: Item 1 measurement

Law under test: for every tie, branch tie point minus trunk tie
point equals the stored x/y, in painted rects, within 0.5 px.
Trunk for a group tie is the target group's box (union of final
member rects plus padding). Measured on copies of the operator
theme (verse trunk, reference and translation branches) plus
derived variants changing only `targetKind`/targets, across every
library sample selection, in the external renderer, the in-app
renderer copy, the Designer overlay (real tab), and the nominal
Python resolver. Failing runs are summarised; passing ties are
dx=dy=0 everywhere.

## Violations found

All violations have one cause: a group-kind tie is silently
downgraded to a container tie on the named container.

- Where: `display/display.js` `_resolveScene` `localRect` group
  branch (targetKind group honoured only when
  `troot !== roots[id]`), mirrored in
  `ui/widgets/theme_designer/container_geometry.py` `local_rect`.
  Because `rootOf`/`_group_roots` walk every tie regardless of
  kind, a group-tie branch always joins the target group, so
  `troot === roots[id]` always holds for container group ties and
  the group-box path never fires. The branch is placed by the
  named container's rect instead of the group box.
- V2 (reference -> group(verse), targetPoint top_right):
  dy = +103.58 at every sample (group box top is the branch's own
  top, 103.58 above the trunk container top point it was actually
  placed from); dx = 0 at short/medium/longest, -268.78 at
  very_long_word, -309.78 at freeform, tracking how far the grown
  translation member extends the group box past the trunk.
  Identical in external renderer, in-app copy, Designer overlay
  painted boxes, and nominal Python resolver.
- V3 (both branches -> group(verse)): reference dx = -126.13
  (offset doubled: placed from trunk, measured from group box),
  dy = +103.58; translation dx = -126.13, dy = -26.5, varying with
  sample growth as above.
- V5 (note -> group(verse) from outside, extra -> group(note)):
  note dx = -410, dy = -98 (grown translation extends the group
  box 410 px past the trunk's right edge; branch placed from the
  trunk container instead). Nominal Python gives the same class
  (dx -130, dy -90 at nominal sizes; extra->group(note) resolves
  to the verse group box nominally, dx 551.24).
- Container ties (V1, all samples, all outputs): no violations.
  Growth re-resolves through `_repositionAfterSize` with final
  sizes, so painted container-tie offsets hold even when boxes
  grow to max clamps or past the canvas edge.
- Group-position-driven trunk (V4, groups.verse.positionDriver
  "group"): no violations. That path honours group boxes through
  `groupOrigin`/`group_origin` today.

## Designer creation path

`tie_cycle_reason` (container_geometry.py) already refuses cyclic
and own-group ties at creation time in the property editor, and
`legal_targets` excludes own-group targets. The renderer has no
equivalent report: a cyclic or own-group group tie in a file is
silently downgraded instead of reported in `_sceneErrors`.

## Fix shape (Item 2)

Group-kind ties stop joining the target group in `rootOf` /
`_group_roots`; the branch becomes a root placed, in `place()`,
by its tie to the target group's final box (trunks before
branches, sizes final via the existing grown-size re-resolve).
Root-level group cycles are detected and reported in errors with
the existing fallback. Python resolver mirrors. Designer refusal
at creation already exists via `tie_cycle_reason`; its group
dependency closure is rechecked against the new membership.
