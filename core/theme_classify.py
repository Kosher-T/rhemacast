"""Derived theme classification for UI listing only.

A theme is scripture when at least one container carries verse, reference or
translation payload; every other theme is freeform. The result is computed
from containers in memory and is never stored in the theme file, never read
by schema validation, resolver/renderer paths, or backend output.
"""
from __future__ import annotations

from typing import Any

SCRIPTURE = "scripture"
FREEFORM = "freeform"

SCRIPTURE_PAYLOADS = {"verse", "reference", "translation"}


def classify(theme: Any) -> str:
    """Return `scripture` iff any container type is a scripture payload."""
    if isinstance(theme, list):
        containers = theme
    elif isinstance(theme, dict):
        raw = theme.get("containers") or []
        if isinstance(raw, dict):
            containers = list(raw.values())
        elif isinstance(raw, list):
            containers = raw
        else:
            containers = []
    else:
        containers = []
    for container in containers or []:
        if not isinstance(container, dict):
            continue
        kind = str(container.get("type") or "").strip().lower()
        if kind in SCRIPTURE_PAYLOADS:
            return SCRIPTURE
    return FREEFORM
