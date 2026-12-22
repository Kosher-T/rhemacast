"""One registry for animatable elements and the animations each supports.

An element is something in a container that can move: ``text`` (the text) or
``border`` (the box around it). Every slot animation declares the elements it
can move, and every property track does the same, so the Designer lists, the
schema normalizer and the renderer lookup read one table.

Compatibility is decided from what the renderer actually does with an
animation, conservatively:

| Animation | Text | Border | Why |
|---|---|---|---|
| fade_in / fade_out | yes | yes | opacity works on any painted element |
| scale_up / scale_down | yes | yes | transform from an origin works on the border layer |
| fade_up / fade_down | yes | no | a border that drifts is not a border |
| slide_up / slide_down | yes | no | moves the box away from its geometry |
| typewriter | yes | no | a border has no characters to reveal |
| custom | yes | yes | authored keyframes are explicit: the operator chose them |
| border.draw | no | yes | it draws the border path |
| shadow.bloom | no | no | no renderer animator; the element is removed |

Adding an element is one :class:`ElementSpec` here plus a target resolver in
``display.js``. Adding an animation is one entry in :data:`ANIMATION_ELEMENTS`
(or :data:`PROPERTY_ANIMATIONS`) here; the UI, validator and normalizer pick it
up. See docs/AN1_animation_elements.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional

__all__ = [
    "ANIMATION_ELEMENTS", "BORDER", "ELEMENTS", "ElementSpec",
    "PHASE_RESTRICTIONS", "PROPERTY_ANIMATIONS", "PROPERTY_LABELS", "TEXT",
    "all_elements", "animations_for", "declared_property_animations",
    "declared_slot_animations", "element_ids", "get", "phase_supports",
    "property_animations_for", "register_animation", "register_element",
    "register_property_animation", "reset_registry", "slot_animations_for",
    "supports", "supports_split",
]

TEXT = "text"
BORDER = "border"


@dataclass(frozen=True)
class ElementSpec:
    """One animatable element.

    ``target`` is the renderer lookup strategy (``display.js``
    ``_animationTargets``): ``text`` finds ``.verse-text``, ``border`` finds
    the container's ``.rc-border-layer``. ``empty_note`` is the short muted
    line shown when the element paints nothing.
    """

    id: str
    label: str
    target: str
    empty_note: str = ""
    #: Where the assignment lives: ``container`` (the container's own
    #: ``animation``) or ``block`` (``blocks.<block>.animation``).
    source: str = "container"
    #: Block id for a ``block`` source.
    block: str = ""
    #: ``any`` when every content change is relevant to it (the box),
    #: ``own`` when only a change of that element's content is.
    relevance: str = "own"
    #: Show the five phase cards for this element.
    slot_phases: bool = True
    #: Show the property track sections this element supports.
    property_tracks: bool = False
    #: ``animation.split`` is meaningful (a text-bearing element).
    split: bool = False
    #: One plain sentence for the Designer.
    help: str = ""


ELEMENTS: tuple[ElementSpec, ...] = (
    ElementSpec(
        TEXT, "Text", target="text",
        empty_note="This container shows no text.",
        source="block", block="text", relevance="own",
        slot_phases=True, property_tracks=False, split=True,
        help="The words in the container. They can fade, move, be revealed "
             "letter by letter, or split into lines or words."),
    ElementSpec(
        BORDER, "Border", target="border",
        empty_note="This container draws no border.",
        source="container", relevance="any",
        slot_phases=True, property_tracks=True, split=False,
        help="The line and fill around the container. It can be drawn, "
             "faded or scaled."),
)

#: Slot animation id -> the elements it can move. Every ANIMATION_SPECS entry
#: must appear here (tests/test_an1_animation_elements.py checks it).
ANIMATION_ELEMENTS: dict[str, tuple[str, ...]] = {
    "fade_in": (TEXT, BORDER),
    "fade_out": (TEXT, BORDER),
    "fade_up": (TEXT,),
    "fade_down": (TEXT,),
    "scale_up": (TEXT, BORDER),
    "scale_down": (TEXT, BORDER),
    "slide_up": (TEXT,),
    "slide_down": (TEXT,),
    "typewriter": (TEXT,),
    "custom": (TEXT, BORDER),
}

#: Property track id -> the elements it can move.
PROPERTY_ANIMATIONS: dict[str, tuple[str, ...]] = {
    "border.draw": (BORDER,),
    # Removed with the Shadow element: known, so normalization drops it, but
    # no element offers it and the renderer never played it.
    "shadow.bloom": (),
}
PROPERTY_LABELS: dict[str, str] = {
    "border.draw": "Border draw",
}

#: Animation id -> phases it cannot run in, on top of the element support.
#: The typewriter reveals text, so it has no meaning in an out phase.
PHASE_RESTRICTIONS: dict[str, tuple[str, ...]] = {
    "typewriter": ("transition_out", "out"),
}

_REGISTRY: dict[str, ElementSpec] = {spec.id: spec for spec in ELEMENTS}
_ANIMATIONS: dict[str, tuple[str, ...]] = dict(ANIMATION_ELEMENTS)
_PROPERTIES: dict[str, tuple[str, ...]] = dict(PROPERTY_ANIMATIONS)


# ─── reading ───────────────────────────────────────────────────────────────

def all_elements() -> tuple[ElementSpec, ...]:
    return tuple(_REGISTRY.values())


def element_ids() -> tuple[str, ...]:
    return tuple(_REGISTRY)


def get(element_id: str | None) -> Optional[ElementSpec]:
    return _REGISTRY.get(str(element_id)) if element_id is not None else None


def declared_slot_animations() -> dict[str, tuple[str, ...]]:
    return dict(_ANIMATIONS)


def declared_property_animations() -> dict[str, tuple[str, ...]]:
    return dict(_PROPERTIES)


def slot_animations_for(element_id: str) -> tuple[str, ...]:
    """Slot animations this element supports, in registry order."""
    from core.animation_registry import ANIMATION_SPECS

    return tuple(name for name in ANIMATION_SPECS
                 if element_id in _ANIMATIONS.get(name, ()))


def property_animations_for(element_id: str) -> tuple[str, ...]:
    return tuple(track for track, wheres in _PROPERTIES.items()
                 if element_id in wheres)


def animations_for(element_id: str) -> tuple[str, ...]:
    return (slot_animations_for(element_id)
            + property_animations_for(element_id))


def supports(animation: str, element_id: str) -> bool:
    return (element_id in _ANIMATIONS.get(str(animation), ())
            or element_id in _PROPERTIES.get(str(animation), ()))


def phase_supports(animation: str, phase: str) -> bool:
    return str(phase) not in PHASE_RESTRICTIONS.get(str(animation), ())


def supports_split(element_id: str) -> bool:
    spec = get(element_id)
    return bool(spec and spec.split)


def renderer_registry() -> dict:
    """What the Display page needs: the element list and its animations.

    The page resolves each element's DOM node by its ``target`` strategy and
    plays only what ``animations`` lists here.
    """
    return {"elements": [
        {
            "id": spec.id,
            "label": spec.label,
            "target": spec.target,
            "source": spec.source,
            "block": spec.block,
            "relevance": spec.relevance,
            "split": spec.split,
            "animations": list(animations_for(spec.id)),
        }
        for spec in all_elements()
    ]}


# ─── registering (tests and future elements) ───────────────────────────────

def register_element(spec: ElementSpec, *, replace: bool = False) -> ElementSpec:
    if not isinstance(spec, ElementSpec):
        raise TypeError("register_element() takes an ElementSpec")
    if spec.id in _REGISTRY and not replace:
        raise ValueError(f"element {spec.id!r} is already registered")
    _REGISTRY[spec.id] = spec
    return spec


def register_animation(animation: str, element_ids: Iterable[str], *,
                       replace: bool = False) -> tuple[str, ...]:
    key = str(animation)
    if key in _ANIMATIONS and not replace:
        raise ValueError(f"animation {key!r} is already registered")
    _ANIMATIONS[key] = tuple(str(e) for e in element_ids)
    return _ANIMATIONS[key]


def register_property_animation(track: str, element_ids: Iterable[str], *,
                                replace: bool = False) -> tuple[str, ...]:
    key = str(track)
    if key in _PROPERTIES and not replace:
        raise ValueError(f"property animation {key!r} is already registered")
    _PROPERTIES[key] = tuple(str(e) for e in element_ids)
    return _PROPERTIES[key]


def reset_registry() -> None:
    """Restore the built-in declarations (tests)."""
    _REGISTRY.clear()
    _REGISTRY.update({spec.id: spec for spec in ELEMENTS})
    _ANIMATIONS.clear()
    _ANIMATIONS.update(ANIMATION_ELEMENTS)
    _PROPERTIES.clear()
    _PROPERTIES.update(PROPERTY_ANIMATIONS)
