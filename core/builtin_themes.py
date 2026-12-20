"""Built-in fallback themes: the safety net, never a design asset.

A fallback exists so the display can never be left without a theme, however
the operator got there (all themes deleted, a corrupt file, a fresh install,
a selected theme edited until it no longer fits). It is generated from the
content type registry (core/content_types.py), so a type added later gets a
container automatically and the fallback cannot drift from the app.

They live in code, not in the user's theme folder or database:

- they are never in the theme cache, the theme lists or the designer
  catalog, so no UI can select, rename, edit or delete them;
- their ids start with ``_``, the prefix the loader already refuses to read
  from disk, so a user file can never collide with one;
- ``save_theme`` refuses a reserved id as well.

Plain by design: high contrast, large readable text, one stacked container
per type the tab's payload provides, no animations and no effects.
"""

from __future__ import annotations

import copy

from core import content_types

#: Reserved ids. The leading underscore is the loader's own "not a theme"
#: namespace, so no file under themes/ can ever take one of these names.
SCRIPTURE_ID = "_rc_builtin_scripture"
DECKS_ID = "_rc_builtin_decks"

_IDS = {content_types.SCRIPTURE: SCRIPTURE_ID,
        content_types.DECKS: DECKS_ID,
        "scripture": SCRIPTURE_ID,
        "freeform": DECKS_ID}

_MARGIN = 60
_GAP = 24
_CANVAS_W = 1920
_CANVAS_H = 1080

#: (theme id, registry ids) -> normalized theme. The registry is part of the
#: key so a type registered later gets its container without a restart.
_resolved: dict[tuple, dict] = {}


def is_reserved(name: str | None) -> bool:
    return str(name or "") in (SCRIPTURE_ID, DECKS_ID)


def is_builtin(name: str | None) -> bool:
    return is_reserved(name)


def fallback_id(kind: str) -> str:
    """The fallback theme id for a tab kind (``scripture`` / ``freeform``)."""
    return _IDS.get(str(kind), SCRIPTURE_ID)


def _source_for(theme_id: str) -> str:
    return (content_types.DECKS if theme_id == DECKS_ID
            else content_types.SCRIPTURE)


def _raw(theme_id: str) -> dict:
    source = _source_for(theme_id)
    specs = [spec for spec in content_types.provided_by(source)
             if not spec.box_only]
    count = max(1, len(specs))
    height = (_CANVAS_H - 2 * _MARGIN - (count - 1) * _GAP) // count
    containers = []
    for index, spec in enumerate(specs):
        containers.append({
            "id": spec.id,
            "label": spec.label,
            "type": spec.id,
            "slot": content_types.SLOT_DEFAULT,
            "visible": True,
            "layer": 10 + index,
            "position": {
                "mode": "canvas", "anchor": "top_left",
                "canvas": {"aligned": None, "anchor": "top_left",
                           "x": _MARGIN,
                           "y": _MARGIN + index * (height + _GAP)},
            },
            "width": _CANVAS_W - 2 * _MARGIN,
            "height": height,
            "overflow": "hidden",
            "container_background": "transparent",
            "background": "transparent",
            "border": "none",
            "box_shadow": "none",
            "border_shadow": "none",
            "backdrop_filter": "none",
            "blocks": {
                "body": {"valign": "center", "padding": 24},
                "text": {
                    "size": 60, "min_size": 14, "max_size": 120,
                    "autosize": True, "color": "#ffffff",
                    "line_height": 1.25, "text_align": "left",
                    "font_family": "sans-serif",
                },
            },
        })
    return {
        "schema_version": 2,
        "name": theme_id,
        "label": "Built-in default",
        "description": "Plain, readable fallback generated from the "
                       "content type registry.",
        "author": "RhemaCast",
        "canvas": {"width": _CANVAS_W, "height": _CANVAS_H,
                   "background": "#0b0b0f"},
        "containers": containers,
    }


def resolved(theme_id: str) -> dict:
    """The normalized v2 theme for one fallback id (cached per registry)."""
    key = (theme_id, content_types.ids())
    if key not in _resolved:
        from core.theme_schema import normalize_theme
        raw = _raw(theme_id)
        theme, _report = normalize_theme(raw, name=theme_id)
        _resolved[key] = theme
    return _resolved[key]


def all_resolved() -> dict[str, dict]:
    return {theme_id: copy.deepcopy(resolved(theme_id))
            for theme_id in (SCRIPTURE_ID, DECKS_ID)}
