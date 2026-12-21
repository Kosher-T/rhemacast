"""The published Live queue: a frozen deep copy, taken at publish time.

The Preview queue is a working draft. The Live queue is a published version:
publishing copies the draft, and every live reader uses only that copy, so a
later edit can never change what the audience sees.

`LiveSnapshot` is immutable: its deck is a deep-frozen mapping (mappings are
``MappingProxyType``, lists are tuples) and it is a frozen dataclass. The one
creator is :func:`publish_live_snapshot`. The one writer of the live state is
``DisplayState.publish_live_snapshot`` (core/display_state.py). Navigation
inside a published queue moves the index, it never rewrites the snapshot.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Mapping

#: Marker for a deck that has no slides.
EMPTY = ()


def _freeze(value: Any) -> Any:
    """Deep copy and make read-only: mappings proxy, lists tuples."""
    if isinstance(value, dict):
        return MappingProxyType({str(k): _freeze(v)
                                 for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(v) for v in value)
    return copy.deepcopy(value)


def _thaw(value: Any) -> Any:
    """A fresh plain copy of a frozen value, safe for the UI to keep."""
    if isinstance(value, Mapping):
        return {k: _thaw(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [_thaw(v) for v in value]
    return copy.deepcopy(value)


@dataclass(frozen=True)
class LiveSnapshot:
    """One published deck, frozen, plus where the publish pointed."""

    deck: Mapping
    index: int

    @property
    def deck_id(self):
        return self.deck.get("id")

    @property
    def title(self) -> str:
        return str(self.deck.get("title") or "(untitled)")

    @property
    def slides(self) -> tuple:
        return tuple(self.deck.get("slides") or EMPTY)

    def count(self) -> int:
        return len(self.slides)

    def clamp(self, index: int) -> int:
        count = self.count()
        if count <= 0:
            return 0
        return max(0, min(int(index), count - 1))

    def slide(self, index: int) -> Mapping:
        slides = self.slides
        if not slides:
            return MappingProxyType({})
        return slides[self.clamp(index)]

    def matches(self, deck: Mapping | None) -> bool:
        """True when ``deck`` has the same id and slides as the snapshot."""
        other = dict(deck or {})
        return (self.deck.get("id") == other.get("id")
                and list(self.deck.get("slides") or ())
                == list(other.get("slides") or ()))

    def deck_copy(self) -> dict:
        """A fresh plain deck for a widget or a payload builder.

        The caller owns the copy; mutating it can never reach the snapshot.
        """
        return _thaw(self.deck)


def publish_live_snapshot(deck: Mapping | None, index: int) -> LiveSnapshot:
    """THE only creator: deep copy the draft, freeze it, clamp the index.

    INVARIANT: the result shares no mutable object with ``deck``.
    """
    frozen = _freeze(copy.deepcopy(dict(deck or {})))
    snapshot = LiveSnapshot(deck=frozen, index=0)
    return LiveSnapshot(deck=frozen, index=snapshot.clamp(index))
