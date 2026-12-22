"""One registry for what can ride in a display container.

A container's ``type`` is a promise: "I show this kind of thing". This module
is the only place a type is defined. The schema validates against it, the
Theme Designer lists it, payload producers fill its field, the renderer reads
its spec from the payload, and theme eligibility asks which source provides
it. Adding a type is one entry here (plus a producer value from a payload
source, if a new source is needed).

A type is data:

- ``id``: the stored value in a theme's ``containers[].type``.
- ``label``: the Theme Designer pill text.
- ``sources``: which payload sources provide it (``scripture``, ``decks``).
  A tab lists a theme when the theme has a container for one of the tab's
  types. ``none`` provides nothing.
- ``field``: the payload field the renderer reads (``None`` for a box-only
  type such as ``none``).
- ``sample``: the text the Theme Designer preview shows for it.
- ``element`` / ``verse_numbers`` / ``slot``: the renderer behavior that is
  specific to it. Everything else about rendering is shared.

The renderer never names a type: every payload carries ``content_types``
(``renderer_registry()``) and the renderer looks the container's type up
there. Unknown ids degrade to ``none`` (an intentional box), never to another
type's content.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

#: Payload sources. A tab feeds one source and lists themes that serve it.
SCRIPTURE = "scripture"
DECKS = "decks"
SOURCES = (SCRIPTURE, DECKS)

#: The box-only id. Always present, whatever the registry says.
NONE = "none"
#: The default named slot a custom container reads.
SLOT_DEFAULT = "custom"


@dataclass(frozen=True)
class ContentType:
    """One kind of content a container can show."""

    id: str
    label: str
    sources: tuple[str, ...]
    field: str | None
    sample: str = ""
    element: str = "p"
    verse_numbers: bool = False
    slot: bool = False
    #: One plain sentence for the Designer (what choosing it shows).
    help: str = ""

    @property
    def box_only(self) -> bool:
        """True when the type paints its box and no text (``none``)."""
        return self.field is None

    def value(self, parts: dict) -> Any:
        """The payload value this type reads from a parts dict.

        ``parts`` holds every field a payload could carry, whatever the
        source. A type only reads its own field, so a source that does not
        provide it simply never produces it.
        """
        if self.field is None:
            return None
        if self.slot:
            slots = parts.get("slots")
            if isinstance(slots, dict) and slots:
                return dict(slots)
            return {SLOT_DEFAULT: self.sample}
        if self.field in parts and parts[self.field] is not None:
            return parts[self.field]
        return self.sample

    def produce(self, parts: dict) -> dict:
        """The payload fields this type contributes, or {} for a box."""
        value = self.value(parts)
        if value is None:
            return {}
        return {self.field: value}

    def renderer_spec(self) -> dict:
        """What the renderer needs to know, shipped in every payload."""
        return {
            "id": self.id,
            "field": self.field,
            "element": self.element,
            "verseNumbers": self.verse_numbers,
            "slot": self.slot,
            "boxOnly": self.box_only,
        }


#: The app's types, in Theme Designer order. ``none`` last: it is a decision,
#: not content.
_BUILTIN: tuple[ContentType, ...] = (
    ContentType("verse", "Verse", (SCRIPTURE,), "text",
                sample="Jesus wept.", element="h1", verse_numbers=True,
                help="Shows the Bible verse itself, the words on screen."),
    ContentType("reference", "Reference", (SCRIPTURE,), "reference",
                sample="JOHN 11:35",
                help="Shows where the verse is from, like JOHN 11:35."),
    ContentType("translation", "Translation", (SCRIPTURE,), "translation",
                sample="KJV",
                help="Shows the Bible version's short name, like KJV."),
    ContentType("custom", "Custom", (DECKS,), "slots",
                sample="Sunday morning, we gather in Your presence.",
                slot=True,
                help="Shows your own text from a deck or a named slot, not "
                     "Bible content."),
    ContentType("deck_title", "Deck title", (DECKS,), "deck_title",
                sample="Sunday Morning",
                help="Shows the title of the deck that is playing."),
    ContentType(NONE, "None", (), None, sample="",
                help="Shows no words at all: the container is only a box or "
                     "frame."),
)

#: id -> entry. Ordered; registration appends, unregistration removes.
_REGISTRY: dict[str, ContentType] = {spec.id: spec for spec in _BUILTIN}


def register(spec: ContentType, *, replace: bool = False) -> ContentType:
    """Add a type. The one call a new type needs."""
    if not isinstance(spec, ContentType):
        raise TypeError("register() takes a ContentType")
    if spec.id in _REGISTRY and not replace:
        raise ValueError(f"content type {spec.id!r} is already registered")
    _REGISTRY[spec.id] = spec
    return spec


def unregister(type_id: str) -> ContentType | None:
    """Remove a type. The built-in set is permanent."""
    if type_id in {spec.id for spec in _BUILTIN}:
        raise ValueError(f"content type {type_id!r} is built in")
    return _REGISTRY.pop(type_id, None)


def all_types() -> tuple[ContentType, ...]:
    """Every registered type, in order."""
    return tuple(_REGISTRY.values())


def ids() -> tuple[str, ...]:
    """Every registered id, in order."""
    return tuple(_REGISTRY)


def get(type_id: str | None) -> ContentType | None:
    return _REGISTRY.get(str(type_id)) if type_id is not None else None


def get_or_none(type_id: str | None) -> ContentType:
    """The entry for an id, degrading an unknown one to the box-only None.

    This is what the schema and the renderer do: an unknown type is never
    another type's content, it shows nothing.
    """
    return get(type_id) or _REGISTRY[NONE]


def provided_by(source: str) -> tuple[ContentType, ...]:
    """The types one payload source provides, in registry order."""
    return tuple(spec for spec in _REGISTRY.values()
                 if source in spec.sources)


def source_ids(source: str) -> tuple[str, ...]:
    """The ids one payload source provides."""
    return tuple(spec.id for spec in provided_by(source))


def content_fields(source: str, parts: dict) -> dict:
    """Every payload field one source provides, from one parts dict."""
    fields: dict = {}
    for spec in provided_by(source):
        fields.update(spec.produce(parts))
    return fields


def sample_fields(parts: dict) -> dict:
    """Every field any type can read, for the Theme Designer preview.

    The preview is not a tab payload: it wants each container to have
    something sensible to show while the operator designs, so it produces
    for every registered type, from the sample parts it was given.
    """
    fields: dict = {}
    for spec in _REGISTRY.values():
        fields.update(spec.produce(parts))
    return fields


def renderer_registry() -> dict:
    """The id -> spec map every display payload carries."""
    return {spec.id: spec.renderer_spec() for spec in _REGISTRY.values()}
