"""Theme Designer sample content library.

The library lives in ``sample_content.json`` beside this module. Only the
Theme Designer preview and its animation panel read it; the live Display
tabs, display renderer and WebSocket path never import this module.

Each content pool is separate. A content type asks its own pool for text, so
verse content can never become a reference or a translation, and selection is
a fixed dictionary lookup in ``SELECTION_ORDER``; there is no randomness.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

LIBRARY_FILE = Path(__file__).with_name("sample_content.json")

#: Fixed order used by tests and any walker that steps through the samples.
SELECTION_ORDER = (
    "short", "medium", "long", "very_long_word", "explicit_line_breaks",
)

#: Content type id -> pool name. "verse" and "custom" share one pool.
TYPE_POOLS = {
    "verse": "verse_custom",
    "custom": "verse_custom",
    "reference": "reference",
    "translation": "translation",
    "deck_title": "deck_title",
}

#: Designer sample state id -> library key.
SAMPLE_KEYS = {
    "shortest": "short",
    "short": "short",
    "medium": "medium",
    "longest": "long",
    "long": "long",
    "very_long_word": "very_long_word",
    "freeform": "explicit_line_breaks",
    "explicit_line_breaks": "explicit_line_breaks",
}


@lru_cache(maxsize=1)
def load_library() -> dict[str, Any]:
    """Read and cache the one library file."""
    return json.loads(LIBRARY_FILE.read_text(encoding="utf-8"))


def pools() -> dict[str, Any]:
    """The pool dictionary, keyed by pool name."""
    return load_library()["pools"]


def pool_for_type(type_id: str) -> str:
    """Pool name for a content type id. Unknown types are an error."""
    if type_id not in TYPE_POOLS:
        raise KeyError(f"no sample pool for content type {type_id!r}")
    return TYPE_POOLS[type_id]


def pool_for_type_data(type_id: str) -> dict[str, Any]:
    """The pool record for one content type."""
    return pools()[pool_for_type(type_id)]


def sample_key(sample_id: str | None) -> str:
    """Resolve a Designer state id to a fixed library key."""
    return SAMPLE_KEYS.get(str(sample_id), "medium")


def _value(pool: dict[str, Any], key: str) -> str:
    if key in ("very_long_word", "explicit_line_breaks"):
        return str(pool.get("edge_cases", {}).get(key, ""))
    return str(pool.get(key, ""))


def sample_text(type_id: str, sample_id: str | None = "medium") -> str:
    """The sample for one content type from its own pool only."""
    pool = pool_for_type_data(type_id)
    key = sample_key(sample_id)
    return _value(pool, key)


def ordered_samples_for_type(type_id: str) -> list[tuple[str, str]]:
    """All samples for a type in the fixed library order."""
    pool = pool_for_type_data(type_id)
    return [(key, _value(pool, key)) for key in SELECTION_ORDER]


def payload_fields(sample_id: str | None = "medium") -> dict[str, Any]:
    """Preview payload fields, each read from its own content pool."""
    return {
        "text": sample_text("verse", sample_id),
        "reference": sample_text("reference", sample_id),
        "translation": sample_text("translation", sample_id),
        "deck_title": sample_text("deck_title", sample_id),
        "slots": {"custom": sample_text("custom", sample_id)},
    }
