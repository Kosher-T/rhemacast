"""Derived theme eligibility for UI listing only.

A theme is listed in a tab when at least one container carries a content type
that tab's payload provides. The types come from the registry
(core/content_types.py), so a type added later counts automatically. The
result is computed from containers in memory and is never stored in the theme
file, never read by schema validation, resolver/renderer paths, or backend
output.
"""
from __future__ import annotations

from typing import Any

from core import content_types

SCRIPTURE = "scripture"
FREEFORM = "freeform"

#: UI listing kind -> payload source. Freeform is the Decks folder.
_KIND_SOURCE = {SCRIPTURE: content_types.SCRIPTURE,
                FREEFORM: content_types.DECKS}


def _containers(theme: Any) -> list:
    if isinstance(theme, list):
        return theme
    if isinstance(theme, dict):
        raw = theme.get("containers") or []
        if isinstance(raw, dict):
            return list(raw.values())
        if isinstance(raw, list):
            return raw
    return []


def theme_serves(kind: str, theme: Any) -> bool:
    """THE one eligibility check: does this theme serve this tab?

    ``kind`` is a tab kind (``scripture`` / ``freeform``) or a payload source
    (``scripture`` / ``decks``). True when at least one container's type is
    provided by that source. A theme whose containers are all ``none``
    serves neither tab.
    """
    source = _KIND_SOURCE.get(kind, kind)
    provided = set(content_types.source_ids(source))
    if not provided:
        return False
    for container in _containers(theme):
        if not isinstance(container, dict):
            continue
        if str(container.get("type") or content_types.NONE) in provided:
            return True
    return False


def classify(theme: Any) -> str:
    """Legacy single label: scripture when it serves Scripture, else freeform.

    Listing uses :func:`theme_serves` directly so a theme with containers for
    both tabs appears in both; this stays for callers that need one label
    (the designer's sort order, the quick editor's mode).
    """
    return SCRIPTURE if theme_serves(SCRIPTURE, theme) else FREEFORM
