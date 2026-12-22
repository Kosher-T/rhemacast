"""One catalog of plain-language help for every Theme Designer parameter.

Keys are theme paths without the container index (``containers.width``,
``blocks.text.max_lines``, ``motion.in_out``) or a phase key
(``animation_phase.text.entry``). A key with no entry shows NO tooltip: a
label is never echoed back as its own help.

Registry-backed keys read the help field of the registry entry, so a new
content type, element, animation or animation parameter brings its words with
it:

- ``content_type.<id>`` -> ``ContentType.help``
- ``element.<id>`` -> ``ElementSpec.help``
- ``animation.<type>`` -> ``AnimationSpec.help``
- ``animation_param.<type>.<param>`` -> ``ParamSpec.help``
- ``animation_phase.<element>.<row>`` -> generated from the element's
  supported animations.

``docs/parameter_help.md`` is generated from this catalog
(``python tools/parameter_help_doc.py``); never edit it by hand.
"""

from __future__ import annotations

import re
from typing import Optional

__all__ = [
    "HELP", "JARGON", "MAX_HELP_CHARS", "MAX_OPTION_CHARS", "OPTIONS",
    "help_problems", "lookup", "option", "options", "registry_help_problems",
    "tooltip",
]

#: Longest main help and option line, in characters.
MAX_HELP_CHARS = 400
MAX_OPTION_CHARS = 160

#: Words the help must not use: internal or technical names a church operator
#: does not meet anywhere in the UI. (UI terms such as Slot or Easing are not
#: here: they are what the operator reads on the row.)
JARGON = (
    "bm25", "css", "dom", "faiss", "json", "keyframe", "keyframes",
    "nominal", "normalize", "payload", "referent", "schema", "sqlite",
    "viewport", "waapi",
)

#: Parameter key -> one to three plain sentences.
HELP: dict[str, str] = {
    # ── Canvas ─────────────────────────────────────────────────────────────
    "canvas.width": "How wide the theme's stage is, in pixels. Everything is "
                    "placed inside this area, so a wider stage keeps the left "
                    "edge and moves the right one.",
    "canvas.height": "How tall the stage is, in pixels. Containers are placed "
                     "inside this area.",
    "canvas.background": "What fills the whole stage behind every container. "
                         "Transparent shows nothing, which is what an OBS "
                         "overlay usually wants.",

    # ── Element chips ─────────────────────────────────────────────────────
    "animate": "Which part of the container you are animating. Text is the "
                "words; Border is the line and fill around them.",

    # ── Container identity and content ────────────────────────────────────
    "containers.identity": "Which container this page edits. You can also "
                           "rename it here; the name is a label for you and "
                           "does not change what it shows.",
    "containers.type": "What this container shows on screen. Each choice "
                       "below says what it puts there.",
    "containers.slot": "The name of the text slot this container reads when "
                       "its type is Custom. Two custom containers can show "
                       "different slots.",
    "containers.show_verse_numbers": "Shows the small verse number in front of "
                                     "the verse text. It only applies when "
                                     "this container shows a verse.",

    # ── Visibility and size ────────────────────────────────────────────────
    "containers.visible": "Whether this container is drawn at all. Turning it "
                          "off hides it without deleting anything.",
    "containers.layer": "Stacking order when containers overlap. A higher "
                        "number sits on top.",
    "containers.opacity": "How solid the whole container is, from fully "
                          "see-through at 0 to fully solid at 1. It applies "
                          "to its text, fill and border together.",
    "containers.width": "How wide the box is. Auto fits its content, a number "
                        "fixes it in pixels, and a percentage follows the "
                        "stage width.",
    "containers.height": "How tall the box is. Auto fits its content, a "
                         "number fixes it in pixels, and a percentage follows "
                         "the stage height.",
    "containers.overflow": "What happens to text that does not fit the box. "
                           "Hidden cuts it off at the edge; visible lets it "
                           "spill outside.",
    "containers.autosize": "Lets the box grow to fit its text, up to Max "
                           "width and Max height. Turn it off to keep a fixed "
                           "box.",
    "containers.grow_order": "Which way the box grows when Autosize is on. "
                             "Height first grows taller, Width first grows "
                             "wider, Keep ratio grows both while keeping the "
                             "shape.",
    "containers.max_width": "The widest the box may grow when Autosize is on. "
                            "Unset means no limit.",
    "containers.max_height": "The tallest the box may grow when Autosize is "
                             "on. Unset means no limit.",

    # ── Paint ─────────────────────────────────────────────────────────────
    "containers.container_background": "The paint of the whole rectangle, "
                                       "square corners included. It sits "
                                       "behind the border shape.",
    "containers.background": "The paint inside the border shape. With no "
                             "container background, this is what shows, and it "
                             "takes the rounded corners.",
    "containers.border": "The outline around the box: its width, style, "
                         "colour and corner radius.",
    "containers.border_padding": "How far the border shape sits inside the "
                                 "box edge, in pixels. It moves the border and "
                                 "fill inward without moving the text.",
    "containers.border_radius": "How round the corners of the border shape "
                                "are, in pixels. Unset means square corners.",
    "containers.border_shadow": "A shadow around the border shape. It only "
                                "paints when the container background is "
                                "empty, because the filled rectangle owns its "
                                "own shadow.",

    # ── Position ──────────────────────────────────────────────────────────
    "containers.position.mode": "How the box is placed. Canvas pins one point "
                                "of the box to a point on the stage; Edge "
                                "ties it to another box or to a screen edge.",
    "containers.position.align": "Which point of the box is pinned, and which "
                                 "stage point it lands on. The two points move "
                                 "together.",
    "containers.position.point": "The point on the box that is being placed. "
                                 "It pairs with the stage point.",
    "containers.position.canvas_point": "The point on the stage the box is "
                                        "pinned to.",
    "containers.position.tie": "What the box is attached to: the stage, or "
                               "another container. Tying to a container keeps "
                               "them together when it moves.",
    "containers.position.target_point": "The point on the thing you are tied "
                                        "to that the box lines up with.",
    "containers.position.x": "A pixel nudge from the chosen point. Positive "
                             "moves right.",
    "containers.position.y": "A pixel nudge from the chosen point. Positive "
                             "moves down.",
    "groups.position.mode": "How the group box is placed. Canvas pins one "
                            "point of the box to a point on the stage; Edge "
                            "ties it to another box or to a screen edge.",
    "groups.position.align": "Which point of the group box is pinned, and "
                             "which stage point it lands on.",
    "groups.position.point": "The point on the group box that is being placed.",
    "groups.position.canvas_point": "The point on the stage the group box is "
                                    "pinned to.",
    "groups.position.tie": "What the group box is attached to, the stage or "
                           "another container.",
    "groups.position.target_point": "The point on the target that the group "
                                    "box lines up with.",
    "groups.position.x": "A pixel nudge from the chosen point. Positive moves "
                         "right.",
    "groups.position.y": "A pixel nudge from the chosen point. Positive moves "
                         "down.",

    # ── Text ──────────────────────────────────────────────────────────────
    "blocks.text.color": "The colour of the text.",
    "blocks.text.font_family": "The typeface for the text. The app carries "
                               "its own fonts, so a choice looks the same on "
                               "Windows and Linux.",
    "blocks.text.size": "The starting text size. With Autosize on this is the "
                        "largest size; the text shrinks from here until it "
                        "fits.",
    "blocks.text.autosize": "Shrinks the text until it fits the box, down to "
                            "Min size. Turn it off to keep the exact size and "
                            "let long text be cut.",
    "blocks.text.min_size": "The smallest the text may shrink to when "
                            "Autosize is on, in pixels. Below this it stops "
                            "fitting and clips.",
    "blocks.text.autosize_order": "When text and box both need room, which one "
                                  "gives first: shrink the font or grow the "
                                  "container.",
    "blocks.text.weight": "How heavy or bold the letters are. 400 is normal "
                          "and 700 is bold.",
    "blocks.text.line_height": "The distance between lines, as a multiple of "
                               "the text size. 1 is tight, 1.5 is airy.",
    "blocks.text.letter_spacing": "Extra space between letters. A negative "
                                 "value pulls them together.",
    "blocks.text.word_spacing": "Extra space between words.",
    "blocks.text.transform_chips": "Changes the capitalisation: upper case, "
                                   "lower case, title case or as written.",
    "blocks.text.text_align": "Where the lines sit inside the text box: left, "
                              "centre, right or justified.",
    "blocks.text.style_chips": "Bold and italic, as quick toggles.",
    "blocks.text.text_decoration": "An underline or a line through the text.",
    "blocks.text.max_lines": "The most lines that may show. Extra lines are "
                             "cut off. Unset shows every line.",
    "blocks.text.direction": "The reading direction. Left to right for "
                             "English, right to left for Hebrew or Arabic.",
    "blocks.text.margin": "Space outside the text box, pushing it away from "
                          "its neighbours.",
    "blocks.text.padding": "Space inside the text box, between the text and "
                           "its edge.",
    "blocks.text.verse_num.mode": "Whether the verse number sits inline with "
                                  "the first line or on its own line.",
    "blocks.text.verse_num.font_family": "The typeface for the verse number "
                                         "only.",
    "blocks.text.verse_num.size": "The verse number's size. A value in em "
                                  "follows the verse text size.",
    "blocks.text.verse_num.weight": "How bold the verse number is.",
    "blocks.text.verse_num.opacity": "How solid the verse number is, from 0 "
                                     "to 1.",
    "blocks.text.verse_num.color": "The colour of the verse number.",
    "blocks.text.verse_num.line_height": "The line height for the verse "
                                         "number.",
    "blocks.text.verse_num.vertical_align": "How the number sits against the "
                                            "first line: top, middle, "
                                            "baseline or bottom.",
    "blocks.text.verse_num.margin_right": "Space between the verse number and "
                                          "the verse text.",

    # ── Body layout (shown with the text panel) ──────────────────────────
    "blocks.body.valign": "Where the text sits vertically inside the box: top, "
                          "middle or bottom.",
    "blocks.body.gap": "Space between stacked items in the box, in pixels.",
    "blocks.body.padding": "Space inside the box, between its edge and the "
                           "text, in pixels.",

    # ── Groups ────────────────────────────────────────────────────────────
    "groups.pick": "Which group this page edits. A group is a set of "
                   "containers tied together.",
    "groups.name": "A name for the group, for you only. It does not change "
                   "what is drawn.",
    "groups.visible": "Whether the group's own fill, border and padding are "
                      "drawn. The containers inside keep their own "
                      "visibility.",
    "groups.layer": "Stacking order of the group box. A higher number sits on "
                    "top.",
    "groups.opacity": "How solid the group's own paint is, from 0 to 1.",
    "groups.fill": "The paint behind the whole group.",
    "groups.border": "The outline around the whole group.",
    "groups.padding": "Space added around the whole group before its box is "
                      "measured, in pixels.",
    "groups.group_background": "Draws one background behind the whole group "
                               "instead of letting each member paint its own. "
                               "Members stop painting theirs while it is on.",
    "groups.group_padding": "Adds padding around the shared group background.",
    "groups.group_padding_px": "How much padding around the shared background, "
                               "in pixels.",

    # ── Motion (the container's choreography) ────────────────────────────
    "motion.in_out": "How two slides that are not both Bible verses swap: a "
                     "verse slide and a deck slide, or deck slides from two "
                     "different decks (and from one deck unless Deck steps "
                     "is Instant). Sequential plays them one after the "
                     "other; Overlap shows both for a moment.",
    "motion.transition": "How two Bible verse slides swap: the old verse "
                         "slide leaves and the new one arrives. Every other "
                         "slide change uses In / out.",
    "motion.deck_steps": "Moving between slides of the same deck: play the full "
                         "exit then entry, or swap instantly.",
    "motion.sustain_when_cloaked": "What a looping Sustain animation does while "
                                   "the display is cloaked (hidden). Pause "
                                   "stops it; run keeps it going.",
    "motion.overlap_in_offset_ms": "How long after the exit starts the entry "
                                   "begins when a motion is set to Overlap, in "
                                   "milliseconds. Bigger means more time with "
                                   "both on screen.",

    # ── Border draw track ────────────────────────────────────────────────
    "border.draw.phase": "Which moment plays the draw: when the slide appears, "
                         "changes, loops, or leaves.",
    "border.draw.direction": "Where the drawn line starts and which way it "
                             "travels around the box.",
    "border.draw.speed": "How fast the line draws, in pixels per second. 0 uses "
                         "Duration instead.",
    "border.draw.from": "How much of the border is drawn when it starts. 0 is "
                        "nothing, 1 is complete.",
    "border.draw.to": "How much is drawn at the end. Below 1 leaves part of the "
                      "border missing.",
    "border.draw.duration_ms": "How long the draw takes, in milliseconds. "
                               "Ignored when Speed is above 0.",
    "border.draw.delay_ms": "Wait before the draw starts, in milliseconds.",
    "border.draw.easing": "The speed curve of the draw: fast then settling, "
                          "slow then speeding up, even, and so on.",

    # ── Phase card rows ──────────────────────────────────────────────────
    "animation_phase.text.duration_ms": "How long the text animation takes, in "
                                        "milliseconds. 0 jumps to the end.",
    "animation_phase.text.delay_ms": "Wait before it starts, in milliseconds. "
                                     "Useful when two elements should not "
                                     "move at once.",
    "animation_phase.text.easing": "The shape of the speed curve. Ease out "
                                   "starts fast and settles; ease in starts "
                                   "slow; linear is even.",
    "animation_phase.text.origin": "The point the scale and rotation grow "
                                   "from. Top left grows down and right; "
                                   "centre grows from the middle.",
    "animation_phase.border.duration_ms": "How long the border animation "
                                          "takes, in milliseconds. 0 jumps to "
                                          "the end.",
    "animation_phase.border.delay_ms": "Wait before it starts, in "
                                      "milliseconds.",
    "animation_phase.border.easing": "The shape of the speed curve. Ease out "
                                     "starts fast and settles; ease in starts "
                                     "slow; linear is even.",
    "animation_phase.border.origin": "The point the border scales from. Top "
                                     "left grows down and right; centre grows "
                                     "from the middle.",

    # ── Typewriter parameters ────────────────────────────────────────────
    "animation_param.typewriter.reveal": "What appears one piece at a time: "
                                         "single characters or whole words.",
    "animation_param.typewriter.cursor.enabled": "Shows a caret at the edge of "
                                                 "the text while it types.",
    "animation_param.typewriter.cursor.char": "The character used as the "
                                              "caret. One or two characters.",
    "animation_param.typewriter.cursor.color": "The caret colour. currentColor "
                                               "follows the text colour.",
    "animation_param.typewriter.cursor.blink_ms": "How long the caret stays on "
                                                  "or off, in milliseconds. 0 "
                                                  "keeps it steady.",
    "animation_param.typewriter.cursor.hide_after_ms": "How long the caret "
                                                       "stays after typing "
                                                       "ends, in "
                                                       "milliseconds, before "
                                                       "it disappears.",

    # ── Split ────────────────────────────────────────────────────────────
    "split.by": "Whether the text is broken into lines or into words for the "
                "staggered animation.",
    "split.look.color": "A resting colour for the split pieces.",
    "split.look.weight": "A resting weight for the split pieces.",
    "split.look.font_style": "Italic or normal for the split pieces.",
    "split.look.text_decoration": "Underline or strike through the split "
                                 "pieces.",
    "split.look.opacity": "A resting opacity for the split pieces.",
    "split.look.letter_spacing": "Extra letter spacing for the split pieces.",

    # ── Slide options ────────────────────────────────────────────────────
    "slide.show_title": "Shows the slide's title line when the deck has one.",
}

#: Parameter key -> {option value: one short line}.
OPTIONS: dict[str, dict[str, str]] = {
    "containers.overflow": {
        "hidden": "Hidden: cuts anything outside the box.",
        "visible": "Visible: lets content paint outside the box.",
    },
    "containers.grow_order": {
        "height-first": "Height first: grows taller before it grows wider.",
        "width-first": "Width first: grows wider before it grows taller.",
        "keep-ratio": "Keep ratio: grows both while keeping the shape.",
    },
    "containers.position.mode": {
        "canvas": "Canvas: pin a box point to a matching point on the stage.",
        "edge": "Edge: tie the box to another box or to a screen edge.",
    },
    "groups.position.mode": {
        "canvas": "Canvas: pin a group point to a matching point on the stage.",
        "edge": "Edge: tie the group to another box or to a screen edge.",
    },
    "blocks.text.autosize_order": {
        "font-first": "Font first: shrinks the text before the box grows.",
        "container-first": "Container first: grows the box before the text "
                           "shrinks.",
    },
    "motion.in_out": {
        "sequential": "Sequential: the old slide leaves completely, then the "
                      "new one comes in.",
        "overlap": "Overlap: the old slide starts leaving while the new one "
                   "comes in, so both show for a moment.",
    },
    "motion.transition": {
        "sequential": "Sequential: the old slide leaves completely, then the "
                      "new one comes in.",
        "overlap": "Overlap: the old slide starts leaving while the new one "
                   "comes in, so both show for a moment.",
    },
    "motion.deck_steps": {
        "out_in": "Out then in: plays the exit, then the entry.",
        "instant": "Instant: swaps with no exit or entry.",
    },
    "motion.sustain_when_cloaked": {
        "pause": "Pause: stops the looping animation while hidden.",
        "run": "Keep running: the looping animation continues while hidden.",
    },
    "border.draw.phase": {
        "entry": "Entry: when the slide first appears.",
        "transition_in": "Transition in: when new content comes in.",
        "sustain": "Sustain: loops while the slide is shown.",
        "transition_out": "Transition out: before content is replaced.",
        "out": "Exit: when the slide is cleared.",
    },
    "border.draw.direction": {
        "clockwise": "Clockwise: starts at the top left and goes around.",
        "counterclockwise": "Counterclockwise: starts at the top left and goes "
                            "the other way.",
        "start:top": "Starts at the top edge.",
        "start:right": "Starts at the right edge.",
        "start:bottom": "Starts at the bottom edge.",
        "start:left": "Starts at the left edge.",
        "start:top counterclockwise": "Starts at the top, going "
                                      "counterclockwise.",
        "start:right counterclockwise": "Starts at the right, going "
                                        "counterclockwise.",
        "start:bottom counterclockwise": "Starts at the bottom, going "
                                         "counterclockwise.",
        "start:left counterclockwise": "Starts at the left, going "
                                       "counterclockwise.",
    },
    "animation_param.typewriter.reveal": {
        "char": "Char: one letter at a time.",
        "word": "Word: one whole word at a time.",
    },
    "split.by": {
        "line": "Line: each rendered line is one step.",
        "word": "Word: each word is one step.",
    },
}


def _registry_help(key: str) -> str:
    """Help carried by a registry entry, or ""."""
    area, _, rest = str(key).partition(".")
    if area == "content_type" and rest:
        from core import content_types
        spec = content_types.get(rest)
        return spec.help if spec is not None else ""
    if area == "element" and rest:
        from core import animation_elements
        spec = animation_elements.get(rest)
        return spec.help if spec is not None else ""
    if area == "animation" and rest:
        from core import animation_registry
        spec = animation_registry.ANIMATION_SPECS.get(rest)
        return spec.help if spec is not None else ""
    if area == "animation_param" and rest:
        from core import animation_registry
        typ, _, param = rest.partition(".")
        spec = animation_registry.ANIMATION_SPECS.get(typ)
        if spec is None:
            return ""
        try:
            return spec.param(param).help
        except KeyError:
            return ""
    return ""


def _generated(key: str) -> str:
    """Help composed from a registry for a key that names an element."""
    parts = str(key).split(".")
    if parts[0] == "animation_phase" and len(parts) >= 3:
        element = parts[1]
        rest = ".".join(parts[2:])
        if rest == "animation":
            from core import animation_elements
            from core import animation_registry

            names = animation_elements.slot_animations_for(element)
            if not names:
                return ""
            lines = ["What this element does when the slide appears or "
                     "changes. Each choice below says what it looks like."]
            for name in names:
                spec = animation_registry.ANIMATION_SPECS[name]
                lines.append(f"{spec.label}: {spec.help}")
            return "\n".join(lines)
    return ""


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", str(text).lower()))


def help_problems(key: str, label: str) -> list[str]:
    """Everything wrong with one parameter's help, as short strings.

    Rules: it exists, it is not just the label, it is not too long, it has no
    em dash, and it avoids the jargon list. Option lines have their own cap.
    """
    text = lookup(key).strip()
    if not text:
        return ["no help"]
    problems = []
    if "\u2014" in text:
        problems.append("em dash")
    lines = text.splitlines()
    main = lines[0].strip()
    if not main:
        problems.append("no main help")
    elif _words(main) <= _words(label):
        problems.append("repeats only the label")
    if len(main) > MAX_HELP_CHARS:
        problems.append(f"main help is {len(main)} characters")
    for line in lines[1:]:
        if len(line) > MAX_OPTION_CHARS:
            problems.append(f"option line is {len(line)} characters")
    words = _words(text)
    for word in JARGON:
        if word in words:
            problems.append(f"jargon: {word}")
    return problems


def registry_help_problems() -> list[str]:
    """Registry entries that would appear with no help."""
    from core import animation_registry
    from core import content_types
    from core import animation_elements

    problems = []
    for spec in content_types.all_types():
        if not spec.help.strip():
            problems.append(f"content type {spec.id} has no help")
    for spec in animation_elements.all_elements():
        if not spec.help.strip():
            problems.append(f"element {spec.id} has no help")
    for name, spec in animation_registry.ANIMATION_SPECS.items():
        if not spec.help.strip():
            problems.append(f"animation {name} has no help")
    return problems


def lookup(key: str) -> str:
    """The help for one key, or "" (never the label)."""
    key = str(key or "")
    if not key:
        return ""
    generated = _generated(key)
    if generated:
        return generated
    from_registry = _registry_help(key)
    if from_registry:
        return from_registry
    return str(HELP.get(key, "") or "")


def options(key: str) -> dict[str, str]:
    """Option value -> one line, for a choice parameter."""
    key = str(key or "")
    if key == "containers.type":
        from core import content_types
        return {spec.id: f"{spec.label}: {spec.help}"
                for spec in content_types.all_types() if spec.help}
    if key == "animate":
        from core import animation_elements
        return {spec.id: f"{spec.label}: {spec.help}"
                for spec in animation_elements.all_elements() if spec.help}
    return dict(OPTIONS.get(key, {}))


def option(key: str, value: str) -> str:
    return options(key).get(str(value), "")


def tooltip(key: str) -> str:
    """The full tooltip: the help, then one line per choice."""
    text = lookup(key).strip()
    lines = [line for line in options(key).values() if line]
    if lines:
        text = (text + "\n" if text else "") + "\n".join(lines)
    return text.strip()
