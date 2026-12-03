"""Theme position model ↔ absolute canvas rectangles.

Two models live in ``containers[i].position``:

* the legacy one — ``{anchor, x, y}``, where x/y are offsets from the anchor
  and every anchor keyword (``center``, ``left``, ``fill``…) has its own
  arithmetic. Files that only carry these keys render exactly as they always
  did, and are never rewritten on load;
* the pin model (round 4) — ``{mode, canvas, edge}``. A container picks one of
  nine points of its own box (the pin) and says where on the canvas the pin
  goes. Resizing then grows the box around the pin.

:func:`resolve_origin` is the one resolver for the pin model; the renderers
(``display/display.js`` and its mirror in ``ui/widgets/display_view.py``) carry
the same function in JavaScript. The Stage 1 canvas works in absolute design
pixels, so these helpers are the only place that converts between the stored
form and a rectangle; the canvas, strip and exact fields cannot drift.
"""

from __future__ import annotations

import copy
import json
import re
from typing import Any, Optional

from core import theme_schema as schema

_PX_RE = re.compile(r"^(-?\d+(?:\.\d+)?)\s*px$", re.I)
_PCT_RE = re.compile(r"^(-?\d+(?:\.\d+)?)\s*%$")

_AUTO_WIDTH = 0.6
_AUTO_HEIGHT = 0.4

#: Where each of the nine pin points sits in the box, as fractions.
FRACTIONS = {
    "top_left": (0.0, 0.0), "top": (0.5, 0.0), "top_right": (1.0, 0.0),
    "left": (0.0, 0.5), "center": (0.5, 0.5), "right": (1.0, 0.5),
    "bottom_left": (0.0, 1.0), "bottom": (0.5, 1.0),
    "bottom_right": (1.0, 1.0),
}

#: The nine pin points, row-major (docs/PANEL_ORGANIZATION.md §3).
POINTS = schema.POSITION_POINTS


def fractions(point: Any) -> tuple[float, float]:
    """``(ax, ay)`` for a pin point; unknown points pin the top-left."""
    return FRACTIONS.get(str(point or ""), (0.0, 0.0))


def offset_sign(fraction: float) -> float:
    """Direction a positive offset points, for one axis of a canvas anchor.

    ``+1`` for left/centre anchors (inward is right/down), ``-1`` for the far
    edge (inward is left/up). A middle anchor keeps the plain ``+`` direction,
    so the offset reads the way the field is labelled.
    """
    return -1.0 if float(fraction) >= 1.0 else 1.0


def position_model(position: Any) -> Optional[dict]:
    """The pin-model payload, or None for a legacy position.

    Presence of either mode payload is the marker: a legacy file only has
    ``anchor``/``x``/``y`` and keeps rendering through the old arithmetic.
    """
    if not isinstance(position, dict):
        return None
    if isinstance(position.get("canvas"), dict) \
            or isinstance(position.get("edge"), dict):
        return position
    return None


def _clamped(value: float, minimum: Any, maximum: Any,
             axis_total: float) -> float:
    """A size with Min/Max applied, the way the box is painted."""
    low = resolve_length(minimum, axis_total, 0.0)
    if low > value:
        value = low
    if maximum is not None:
        high = resolve_length(maximum, axis_total, value)
        if value > high:
            value = high
    return value


def _number(value: Any) -> float:
    """A stored number, tolerant of a string or a missing key."""
    if isinstance(value, bool) or value is None:
        return 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


#: The canvas point an old four-edge payload maps onto. The free axis keeps
#: the anchor's own coordinate, so the mapping reproduces the old rectangle.
_EDGE_CANVAS_POINT = {"top": "top", "bottom": "bottom",
                      "left": "left", "right": "right"}


def edge_canvas_values(edge: dict, canvas_size: tuple[float, float]) \
        -> tuple[str, float, float]:
    """The nine-point canvas target and signed offsets for an edge payload.

    A Prompt O payload stores ``canvasPoint`` plus ``x``/``y``. An older one
    stores ``edge`` plus ``d``: it maps to that edge's midpoint, with an
    offset on the free axis that keeps the rendered rectangle identical. The
    free-axis offset is zero whenever the old anchor was centred on that axis,
    which is the common case and the one the migration table documents.
    """
    point = edge.get("canvasPoint")
    if point in FRACTIONS:
        return str(point), _number(edge.get("x")), _number(edge.get("y"))
    width_total, height_total = float(canvas_size[0]), float(canvas_size[1])
    ax, ay = fractions(edge.get("anchor"))
    pinned = str(edge.get("edge") or "left")
    distance = _edge_distance(edge, canvas_size)
    if pinned == "top":
        return "top", (ax - 0.5) * width_total, distance
    if pinned == "bottom":
        return "bottom", (ax - 0.5) * width_total, distance
    if pinned == "left":
        return "left", distance, (ay - 0.5) * height_total
    return "right", distance, (ay - 0.5) * height_total


def _canvas_target_origin(anchor: Any, canvas_point: Any,
                          offset_x: float, offset_y: float,
                          width: float, height: float,
                          canvas_size: tuple[float, float]
                          ) -> tuple[float, float]:
    """Place the box's ``anchor`` point at ``canvas_point + sign·offset``.

    One function for Canvas mode and Edge mode with a canvas target: they are
    the same arithmetic, only the stored payload differs (Prompt O).
    """
    ax, ay = fractions(anchor)
    alx, aly = fractions(canvas_point)
    width_total, height_total = float(canvas_size[0]), float(canvas_size[1])
    pin_x = alx * width_total + offset_sign(alx) * float(offset_x)
    pin_y = aly * height_total + offset_sign(aly) * float(offset_y)
    return pin_x - ax * width, pin_y - ay * height


def edge_canvas_from_rect(edge: dict, rect: dict[str, Any],
                          canvas_size: tuple[float, float]) -> None:
    """Write ``canvasPoint``/``x``/``y`` so ``edge`` resolves to ``rect``.

    Used by a drag and by :func:`position_from_rect`. The canvas point is kept
    from the payload (or the old edge's midpoint), so a drag edits the offsets
    only and never moves the target (Prompt O).
    """
    width_total, height_total = float(canvas_size[0]), float(canvas_size[1])
    anchor = str(edge.get("anchor") or "top_left")
    ax, ay = fractions(anchor)
    canvas_point, _x, _y = edge_canvas_values(edge, canvas_size)
    alx, aly = fractions(canvas_point)
    pin_x = float(rect["x"]) + ax * float(rect["width"])
    pin_y = float(rect["y"]) + ay * float(rect["height"])
    edge["canvasPoint"] = canvas_point
    edge["x"] = _clean((pin_x - alx * width_total) * offset_sign(alx))
    edge["y"] = _clean((pin_y - aly * height_total) * offset_sign(aly))


def _edge_distance(edge_payload: dict, canvas_size: tuple[float, float]) \
        -> float:
    """Resolve ``d`` to design pixels: px as-is, percent of the tied axis."""
    edge = str(edge_payload.get("edge") or "left")
    axis = 0 if edge in ("left", "right") else 1
    value = edge_payload.get("d")
    if isinstance(value, bool) or value is None:
        return 0.0
    if isinstance(value, (int, float)):
        number = float(value)
    else:
        number = resolve_length(value, canvas_size[axis], 0.0)
        return number
    if str(edge_payload.get("unit") or "px") == "percent":
        return canvas_size[axis] * number / 100.0
    return number


def resolve_origin(position: Any, width: float, height: float,
                   canvas_size: tuple[float, float]) \
        -> tuple[float, float]:
    """Top-left origin of the pin model, in design pixels.

    Canvas mode and Edge mode with a canvas target are one arithmetic
    (Prompt O): the box's ``anchor`` point sits on a canvas point plus a signed
    offset, so ``origin = pin − anchor·size``. Edge mode with a container
    target is a tie and is resolved by :func:`_tie_rect` instead. Floats
    throughout; the caller rounds at paint. Nothing is clamped, so off-canvas
    positions are valid.
    """
    position = position if isinstance(position, dict) else {}
    canvas = position.get("canvas") if isinstance(position.get("canvas"),
                                                  dict) else {}
    edge = position.get("edge") if isinstance(position.get("edge"), dict) else {}
    if str(position.get("mode") or "canvas") == "edge" and edge:
        anchor = edge.get("anchor") or canvas.get("anchor") or "top_left"
        canvas_point, offset_x, offset_y = edge_canvas_values(edge, canvas_size)
        return _canvas_target_origin(anchor, canvas_point, offset_x, offset_y,
                                     width, height, canvas_size)
    anchor = canvas.get("anchor") or "top_left"
    ax, ay = fractions(anchor)
    aligned = canvas.get("aligned")
    if aligned in FRACTIONS:
        if canvas.get("offsets"):
            # Prompt N: the anchor is the canvas point; x/y are signed
            # offsets from it, positive pointing inward from an edge anchor.
            offset_x = resolve_length(canvas.get("x"), canvas_size[0], 0.0)
            offset_y = resolve_length(canvas.get("y"), canvas_size[1], 0.0)
        else:
            # Pre-Prompt-N: an aligned pin sits exactly on the canvas point
            # and x/y are ignored, so old files render as they always did.
            offset_x = offset_y = 0.0
        return _canvas_target_origin(anchor, aligned, offset_x, offset_y,
                                     width, height, canvas_size)
    # A free pin stores the pin's absolute canvas coordinates.
    pin_x = _number(canvas.get("x"))
    pin_y = _number(canvas.get("y"))
    return pin_x - ax * width, pin_y - ay * height


def resolve_length(value: Any, total: float, fallback: float) -> float:
    """Resolve a schema length against the design canvas for display."""
    if isinstance(value, bool) or value is None:
        return float(fallback)
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().lower()
    if not text or text == "auto":
        return float(fallback)
    match = _PX_RE.match(text)
    if match:
        return float(match.group(1))
    match = _PCT_RE.match(text)
    if match:
        return total * float(match.group(1)) / 100.0
    return float(fallback)


def _anchor(container: dict) -> str:
    position = container.get("position")
    value = position.get("anchor") if isinstance(position, dict) else None
    return value if value in schema.ANCHORS else "center"


def _offset(position: dict, key: str, total: float) -> float:
    value = position.get(key)
    return resolve_length(value, total, 0.0)


def container_size(container: dict,
                   canvas_size: tuple[float, float]) -> tuple[float, float]:
    """The box the renderer paints: width/height after Min/Max.

    Position takes no part, which is what lets a tie read its target's size
    before its own origin is known (round 5).
    """
    width_total, height_total = float(canvas_size[0]), float(canvas_size[1])
    width = resolve_length(container.get("width"), width_total,
                           width_total * _AUTO_WIDTH)
    height = resolve_length(container.get("height"), height_total,
                            height_total * _AUTO_HEIGHT)
    if position_model(container.get("position")) is not None:
        # The pin places the box the renderer actually paints, so Min/Max are
        # applied before resolving (docs/theme_file_reference.md §5.1.1).
        width = _clamped(width, container.get("min_width"),
                         container.get("max_width"), width_total)
        height = _clamped(height, container.get("min_height"),
                          container.get("max_height"), height_total)
    return width, height


def container_rect(container: dict, canvas_size: tuple[float, float],
                   containers: Optional[list] = None) -> dict[str, Any]:
    """Absolute design-pixel box for one container.

    Pass the theme's whole ``containers`` list when a tie must be resolved
    against another container. Without it the container resolves against the
    canvas alone, which is the documented fallback for a dangling tie.
    """
    if containers is not None:
        scene = resolve_scene(containers, canvas_size)
        rect = scene.get(str(container.get("id", "")))
        if rect is not None:
            return rect
    return _canvas_rect(container, canvas_size)


def _canvas_rect(container: dict,
                 canvas_size: tuple[float, float]) -> dict[str, Any]:
    """The rect with no tie applied: the pin model or the legacy arithmetic.

    `auto` sizes have no intrinsic value without layout; they use a canvas
    fraction only for the canvas preview. The document keeps `auto`.
    """
    width_total, height_total = float(canvas_size[0]), float(canvas_size[1])
    width, height = container_size(container, canvas_size)
    position = container.get("position")
    if not isinstance(position, dict):
        position = {}
    if position_model(position) is not None:
        left, top = resolve_origin(position, width, height,
                                   (width_total, height_total))
        return {"x": left, "y": top, "width": width, "height": height,
                "fill": False}
    if _anchor(container) == "fill":
        return {"x": 0.0, "y": 0.0, "width": width_total,
                "height": height_total, "fill": True}
    left, top = _legacy_origin(container, width, height, canvas_size)
    return {"x": left, "y": top, "width": width, "height": height,
            "fill": False}


def _legacy_origin(container: dict, width: float, height: float,
                   canvas_size: tuple[float, float]) -> tuple[float, float]:
    """The v1 anchor arithmetic for a box of the given size.

    Split out of :func:`_canvas_rect` so a group can place its bounding box —
    not one member's box — through the root's own rule.
    """
    width_total, height_total = float(canvas_size[0]), float(canvas_size[1])
    position = container.get("position")
    if not isinstance(position, dict):
        position = {}
    anchor = _anchor(container)
    if anchor == "fill":
        return 0.0, 0.0

    x = _offset(position, "x", width_total)
    y = _offset(position, "y", height_total)
    has_x = position.get("x") is not None
    has_y = position.get("y") is not None

    if anchor == "top_left":
        left, top = x, y
    elif anchor == "top_right":
        left, top = width_total - width - x, y
    elif anchor == "bottom_left":
        left, top = x, height_total - height - y
    elif anchor == "bottom_right":
        left = width_total - width - x
        top = height_total - height - y
    elif anchor == "left":
        left = x
        top = y if has_y else (height_total - height) / 2.0
    elif anchor == "right":
        left = width_total - width - x
        top = y if has_y else (height_total - height) / 2.0
    elif anchor == "top":
        left = x if has_x else (width_total - width) / 2.0
        top = y
    elif anchor == "bottom":
        left = x if has_x else (width_total - width) / 2.0
        top = height_total - height - y
    else:  # center
        left = (width_total - width) / 2.0 + x
        top = (height_total - height) / 2.0 + y
    return left, top


def _clean(value: float) -> int | float:
    rounded = round(float(value), 2)
    return int(rounded) if float(rounded).is_integer() else rounded


def _offsets(rect: dict[str, Any], anchor: str,
             canvas_size: tuple[float, float],
             position: dict) -> tuple[float, float]:
    width_total, height_total = float(canvas_size[0]), float(canvas_size[1])
    left = float(rect["x"])
    top = float(rect["y"])
    width = float(rect["width"])
    height = float(rect["height"])
    if anchor == "top_left":
        return left, top
    if anchor == "top_right":
        return width_total - width - left, top
    if anchor == "bottom_left":
        return left, height_total - height - top
    if anchor == "bottom_right":
        return (width_total - width - left,
                height_total - height - top)
    if anchor in ("left", "right"):
        x_offset = left if anchor == "left" else width_total - width - left
        # `left`/`right` centre vertically unless y was authored.
        y_offset = (top if position.get("y") is not None
                    else top - (height_total - height) / 2.0)
        return x_offset, y_offset
    if anchor in ("top", "bottom"):
        # `top`/`bottom` centre horizontally unless x was authored.
        x_offset = (left if position.get("x") is not None
                    else left - (width_total - width) / 2.0)
        y_offset = top if anchor == "top" else height_total - height - top
        return x_offset, y_offset
    return (left - (width_total - width) / 2.0,
            top - (height_total - height) / 2.0)


def _x_follows_width(anchor: str, position: dict) -> bool:
    """True when the x offset is measured against the container's width."""
    if anchor in ("top_right", "bottom_right", "right", "center"):
        return True
    return anchor in ("top", "bottom") and position.get("x") is None


def _y_follows_height(anchor: str, position: dict) -> bool:
    """True when the y offset is measured against the container's height."""
    if anchor in ("bottom_left", "bottom_right", "bottom", "center"):
        return True
    return anchor in ("left", "right") and position.get("y") is None


# The canvas emits integer geometry (ContainerBox.geometry rounds), so half a
# design pixel is display rounding, not an edit.
_EPS = 0.51


def _moved(before: dict[str, Any], rect: dict[str, Any], key: str) -> bool:
    return abs(float(rect[key]) - float(before[key])) > _EPS


def apply_rect(container: dict, rect: dict[str, Any],
               canvas_size: tuple[float, float],
               containers: Optional[list] = None) -> None:
    """Write an absolute canvas rect back as anchor-relative schema values.

    Only axes whose geometry actually changed are rewritten. A pure move keeps
    an authored ``auto``/percentage size, and a move along one axis keeps the
    other axis's authored offset, so round-tripping through the canvas does not
    silently pixelise the document. A resize writes concrete pixels for the
    axes it changed (and for an offset that is measured against that size).

    Pass ``containers`` when a tie has to be measured against its target. A
    tied box moves only along its tie axis: a drag rewrites ``d``, and the
    other axis stays where the tie puts it.

    Unknown keys inside `position` and the container survive. `fill` ignores
    geometry, matching the validator.
    """
    anchor = _anchor(container)
    if position_model(container.get("position")) is not None:
        # A drag/resize on the canvas is a manual pin. Prompt O: the position
        # places **this container's own box**; a group box is derived by the
        # resolver and is never written from a container edit.
        position = container["position"]
        width = float(rect["width"])
        height = float(rect["height"])
        left = float(rect["x"])
        top = float(rect["y"])
        before = container_rect(container, canvas_size, containers)
        width_changed = _moved(before, rect, "width")
        height_changed = _moved(before, rect, "height")
        tied = tie_edge(position)
        if tied is not None and containers is not None:
            target = resolve_scene(containers, canvas_size).get(
                str(tied.get("target")))
            if target is not None:
                ax, ay = fractions(tied.get("anchor"))
                tx, ty = fractions(tied.get("targetPoint")
                                   or tied.get("anchor"))
                point_x = target["x"] + tx * target["width"]
                point_y = target["y"] + ty * target["height"]
                pin_x = left + ax * width
                pin_y = top + ay * height
                # Prompt P: a drag writes only X/Y (screen direction), never
                # `d`, never `axis`, never My point / Target point.
                shift_x = pin_x - point_x
                shift_y = pin_y - point_y
                if str(tied.get("unit") or "px") == "percent":
                    tied["x"] = _clean(shift_x / target["width"] * 100.0
                                       if target["width"] else 0.0)
                    tied["y"] = _clean(shift_y / target["height"] * 100.0
                                       if target["height"] else 0.0)
                else:
                    tied["x"] = _clean(shift_x)
                    tied["y"] = _clean(shift_y)
                tied.pop("d", None)
                position["edge"] = tied
                if width_changed:
                    container["width"] = _clean(width)
                if height_changed:
                    container["height"] = _clean(height)
                return
        if str(position.get("mode") or "canvas") == "edge":
            edge = position.get("edge") if isinstance(position.get("edge"),
                                                       dict) else {}
            # A canvas-targeted edge is the same pin arithmetic as canvas mode:
            # a nine-point canvas point plus X/Y (Prompt O). Only the offsets
            # change, so the target point never moves.
            edge_canvas_from_rect(edge, rect, canvas_size)
            edge.setdefault("target", schema.POSITION_TARGET_DEFAULT)
            position["edge"] = edge
        else:
            canvas = position.get("canvas") if isinstance(
                position.get("canvas"), dict) else {}
            ax, ay = fractions(canvas.get("anchor") or "top_left")
            pin_x = left + ax * width
            pin_y = top + ay * height
            aligned = canvas.get("aligned")
            if aligned in FRACTIONS:
                # Prompt N: a drag edits the offsets only. The canvas anchor
                # (and therefore the align grid) never moves, whether the
                # payload already used offsets or is an old aligned one.
                alx, aly = fractions(aligned)
                width_total, height_total = (float(canvas_size[0]),
                                             float(canvas_size[1]))
                canvas["x"] = _clean(
                    (pin_x - alx * width_total) * offset_sign(alx))
                canvas["y"] = _clean(
                    (pin_y - aly * height_total) * offset_sign(aly))
                canvas["offsets"] = True
            else:
                canvas["x"] = _clean(pin_x)
                canvas["y"] = _clean(pin_y)
            position["canvas"] = canvas
        if width_changed:
            container["width"] = _clean(width)
        if height_changed:
            container["height"] = _clean(height)
        return
    if anchor == "fill":
        return
    before = container_rect(container, canvas_size)
    position = container.get("position")
    if not isinstance(position, dict):
        position = {"anchor": anchor}
    # Prompt O: a legacy container that roots a group also places only its own
    # box; the group box is derived by the resolver.
    x, y = _offsets(rect, anchor, canvas_size, position)
    width_changed = _moved(before, rect, "width")
    height_changed = _moved(before, rect, "height")
    if _moved(before, rect, "x") or (
            width_changed and _x_follows_width(anchor, position)):
        position["x"] = _clean(x)
    if _moved(before, rect, "y") or (
            height_changed and _y_follows_height(anchor, position)):
        position["y"] = _clean(y)
    container["position"] = position
    if width_changed:
        container["width"] = _clean(float(rect["width"]))
    if height_changed:
        container["height"] = _clean(float(rect["height"]))


def offset_value(container: dict, key: str) -> Any:
    position = container.get("position")
    if not isinstance(position, dict):
        return 0
    value = position.get(key)
    return 0 if value is None else value


def size_value(container: dict, key: str) -> Any:
    value = container.get(key)
    return "auto" if value is None else value


# ─── Ties between containers (round 5) ──────────────────────────────────────

#: Reasons a tie cannot be applied. Stored nowhere; read from `resolve_scene`.
TIE_MISSING = "Target container not found"
TIE_LOOP = "Tie would create a loop"


def tie_edge(position: Any) -> Optional[dict]:
    """The active tie payload, or None when this container is not tied.

    Only ``mode: "edge"`` can tie: the ``canvas`` payload has no target. A
    tie is an edge payload whose ``target`` names another container.
    """
    if not isinstance(position, dict):
        return None
    if str(position.get("mode") or "canvas") != "edge":
        return None
    edge = position.get("edge")
    if not isinstance(edge, dict):
        return None
    target = str(edge.get("target") or schema.POSITION_TARGET_DEFAULT)
    if target == schema.POSITION_TARGET_DEFAULT:
        return None
    return edge


def _distance(edge: dict, extent: float) -> float:
    """``d`` in pixels: px as-is, percent of the axis extent it measures."""
    value = edge.get("d")
    if isinstance(value, bool) or value is None:
        return 0.0
    if not isinstance(value, (int, float)):
        # A string length carries its own unit ("12px", "10%").
        return resolve_length(value, extent, 0.0)
    number = float(value)
    if str(edge.get("unit") or "px") == "percent":
        return extent * number / 100.0
    return number


def tie_offsets(edge: dict, target_rect: dict) -> tuple[float, float]:
    """The (X, Y) shift for a container tie, in screen direction.

    **Prompt P:** ``pin = target point + (X, Y)``; positive X is right,
    positive Y is down. A stored `x`/`y` is read; an old payload maps its
    legacy `d` onto `X`/`Y` by `axis` (`x`→`(d,0)`, `y`→`(0,d)`); a percent
    `d` is still a fraction of the tied target axis; `axis` is ignored going
    forward. Both renderer mirrors use the same arithmetic.
    """
    if edge.get("x") is not None or edge.get("y") is not None:
        width_total = float(target_rect.get("width") or 0.0)
        height_total = float(target_rect.get("height") or 0.0)
        off_x = edge.get("x")
        off_y = edge.get("y")
        percent = str(edge.get("unit") or "px") == "percent"
        dx = _tie_len(off_x, width_total if percent else 0.0)
        dy = _tie_len(off_y, height_total if percent else 0.0)
        return dx, dy
    # Legacy: one `d`, `axis` picks which side it lands on.
    axis = str(edge.get("axis") or "x")
    extent = float(target_rect.get("width" if axis == "x" else "height")
                   or 0.0)
    shift = _distance(edge, extent)
    return (shift, 0.0) if axis == "x" else (0.0, shift)


def _tie_len(value: Any, extent: float) -> float:
    if isinstance(value, bool) or value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    return resolve_length(value, extent, 0.0)


def _tie_rect(target_rect: dict, width: float, height: float, edge: dict
              ) -> dict[str, Any]:
    """Stick this box to a point of ``target_rect``, then shift by (X, Y).

    The point is a screen direction, not an inward distance: positive X moves
    right, positive Y moves down (Prompt P).
    """
    ax, ay = fractions(edge.get("anchor"))
    tx, ty = fractions(edge.get("targetPoint") or edge.get("anchor"))
    point_x = target_rect["x"] + tx * target_rect["width"]
    point_y = target_rect["y"] + ty * target_rect["height"]
    shift_x, shift_y = tie_offsets(edge, target_rect)
    left = point_x - ax * width + shift_x
    top = point_y - ay * height + shift_y
    return {"x": left, "y": top, "width": width, "height": height,
            "fill": False}


def group_padding(container: dict, style: Optional[dict] = None) -> float:
    """Padding around the group box in pixels.

    Mirrors ``_groupPaddingFor`` in both JS renderers: the padded box is what
    gets aligned, so the visible frame is what centres. The group's own style
    padding wins; the trunk's round-7 shared-background padding stays for
    older files.
    """
    own = 0.0
    if isinstance(style, dict):
        value = style.get("padding")
        if isinstance(value, bool) or value is None:
            value = 0
        own = (max(0.0, float(value)) if isinstance(value, (int, float))
               else max(0.0, resolve_length(value, 0.0, 0.0)))
    if own:
        return own
    if not isinstance(container, dict):
        return 0.0
    if container.get("group_background") is not True \
            or container.get("group_padding") is not True:
        return 0.0
    value = container.get("group_padding_px")
    if isinstance(value, bool) or value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return max(0.0, float(value))
    return max(0.0, resolve_length(value, 0.0, 0.0))


def _tie_reasons(by_id: dict[str, dict], ties: dict[str, Optional[dict]]
                 ) -> dict[str, str]:
    """Why each tie cannot be applied: a missing target or a loop."""
    reasons: dict[str, str] = {}

    for cid, edge in ties.items():
        if edge is not None and str(edge.get("target")) not in by_id:
            reasons[cid] = TIE_MISSING

    # Loops: walk each target chain; every node from the repeated one on is a
    # member of the cycle and renders through the fallback.
    for cid in by_id:
        if cid in reasons or ties.get(cid) is None:
            continue
        seen: list[str] = []
        node: Optional[str] = cid
        while node is not None and node in by_id and node not in seen \
                and node not in reasons and ties.get(node) is not None:
            seen.append(node)
            node = str(ties[node].get("target"))
        if node is not None and node in seen:
            for member in seen[seen.index(node):]:
                if ties.get(member) is not None:
                    reasons.setdefault(member, TIE_LOOP)
    return reasons


def _group_roots(by_id: dict[str, dict], ties: dict[str, Optional[dict]],
                 reasons: dict[str, str]) -> dict[str, str]:
    """The trunk of each container's group.

    Every valid tie joins its target's group (Prompt L: the ``groupAlign``
    switch is gone), so a container walks up until it reaches one that is not
    tied — that one is the trunk and places the whole group. A tie that falls
    back (missing target, loop) leaves the group: its container is its own
    trunk, exactly as it renders without the tie.
    """
    roots: dict[str, str] = {}

    def root(cid: str) -> str:
        known = roots.get(cid)
        if known is not None:
            return known
        edge = ties.get(cid)
        if edge is not None and cid not in reasons:
            value = root(str(edge.get("target")))
        else:
            value = cid
        roots[cid] = value
        return value

    for cid in by_id:
        root(cid)
    return roots


def _group_data(containers: list) -> tuple[dict, dict, dict, dict]:
    by_id: dict[str, dict] = {}
    for container in containers or []:
        if isinstance(container, dict):
            by_id[str(container.get("id", ""))] = container
    ties = {cid: tie_edge(container.get("position"))
            for cid, container in by_id.items()}
    reasons = _tie_reasons(by_id, ties)
    return by_id, ties, reasons, _group_roots(by_id, ties, reasons)


def _group_map(by_id: dict[str, dict], roots: dict[str, str]
               ) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {}
    for cid in by_id:
        groups.setdefault(roots[cid], []).append(cid)
    for root, members in groups.items():
        if members and members[0] != root:
            members.remove(root)
            members.insert(0, root)
    return groups


def group_tree(containers: list
               ) -> tuple[dict, dict, dict, dict, dict]:
    """``(by_id, ties, reasons, roots, groups)`` for one container list."""
    by_id, ties, reasons, roots = _group_data(containers)
    return by_id, ties, reasons, roots, _group_map(by_id, roots)


def nested_groups(containers: list) -> dict[str, list[str]]:
    """Every group: each node with at least one branch plus its subtree.

    ``group_tree`` returns one group per tree (its root). Prompt K also gives
    a branch with its own branch a smaller group nested inside the root's
    box, so this walks the same valid ties from every such node.
    """
    by_id, ties, reasons, _roots, _groups = group_tree(containers)
    children: dict[str, list[str]] = {}
    for node, edge in ties.items():
        if edge is not None and node not in reasons:
            children.setdefault(str(edge.get("target")), []).append(node)
    found: dict[str, list[str]] = {}
    for cid in by_id:
        if not children.get(cid):
            continue
        members = _subtree(by_id, ties, reasons, cid)
        found[cid] = [cid] + [member for member in members if member != cid]
    return found


def _subtree(by_id: dict[str, dict], ties: dict[str, Optional[dict]],
             reasons: dict[str, str], cid: str) -> list[str]:
    """``cid`` and everything tied to it, as if its own tie were cut."""
    children: dict[str, list[str]] = {}
    for node, edge in ties.items():
        if edge is not None and node not in reasons:
            children.setdefault(str(edge.get("target")), []).append(node)
    members: list[str] = []
    stack = [cid]
    while stack:
        node = stack.pop()
        members.append(node)
        stack.extend(children.get(node) or [])
    return members


def _local_rects(by_id: dict[str, dict], ties: dict[str, Optional[dict]],
                 members: list[str], root_id: str,
                 canvas: tuple[float, float]) -> dict[str, dict]:
    """Member rects in the group's own frame: the trunk sits at ``(0, 0)``."""
    local: dict[str, dict] = {}

    def local_rect(cid: str) -> dict:
        known = local.get(cid)
        if known is not None:
            return known
        width, height = container_size(by_id[cid], canvas)
        if cid == root_id:
            rect = {"x": 0.0, "y": 0.0, "width": width, "height": height}
        else:
            edge = ties[cid]
            rect = _tie_rect(local_rect(str(edge.get("target"))),
                             width, height, edge)
        local[cid] = rect
        return rect

    for cid in members:
        local_rect(cid)
    return local


def _layout(by_id: dict[str, dict], ties: dict[str, Optional[dict]],
            members: list[str], root_id: str,
            canvas: tuple[float, float],
            style: Optional[dict] = None) -> Optional[dict]:
    """Group layout: members, local rects, padding and the union box.

    The box is the union of the visible members plus the trunk's padding. A
    hidden member keeps its resolved rect (a tie to it still holds) but does
    not grow the box, so the group re-centres around what is painted.
    """
    if len(members) <= 1:
        return None
    local = _local_rects(by_id, ties, members, root_id, canvas)
    pad = group_padding(by_id[root_id], style)
    visible = [cid for cid in members
               if by_id[cid].get("visible") is not False]
    box_ids = visible or members
    rects = [local[cid] for cid in box_ids]
    min_x = min(float(rect["x"]) for rect in rects)
    min_y = min(float(rect["y"]) for rect in rects)
    max_x = max(float(rect["x"]) + float(rect["width"]) for rect in rects)
    max_y = max(float(rect["y"]) + float(rect["height"]) for rect in rects)
    return {
        "members": members,
        "local": local,
        "pad": pad,
        "box": {
            "x": min_x - pad,
            "y": min_y - pad,
            "width": max_x - min_x + pad * 2,
            "height": max_y - min_y + pad * 2,
        },
    }


def group_members(containers: list, container_id: str) -> list[str]:
    """IDs in this container's group, trunk first.

    A lone container is its own group and returns ``[container_id]``. Used by
    the shared-background rows, the group panel and the delete path.
    """
    by_id, ties, reasons, roots, groups = group_tree(containers)
    cid = str(container_id or "")
    if cid not in by_id:
        return []
    return list(groups.get(roots[cid]) or [cid])


def group_layout(containers: list, canvas_size: tuple[float, float],
                 container_id: str, *, as_root: bool = False,
                 styles: Optional[dict] = None) -> Optional[dict]:
    """The group box and member layout for ``container_id``'s trunk.

    ``as_root`` lays out the subtree rooted at the container itself, treating
    its own tie as already cut (deleting its target does exactly that).
    """
    by_id, ties, reasons, roots, groups = group_tree(containers)
    cid = str(container_id or "")
    if cid not in by_id:
        return None
    if as_root:
        members = _subtree(by_id, ties, reasons, cid)
        root_id = cid
    else:
        root_id = roots[cid]
        if root_id != cid:
            return None
        members = groups.get(root_id) or [cid]
    canvas = (float(canvas_size[0]), float(canvas_size[1]))
    style_map = styles if isinstance(styles, dict) else {}
    return _layout(by_id, ties, members, root_id, canvas,
                   style_map.get(root_id))


def any_group_layout(containers: list, canvas_size: tuple[float, float],
                     trunk: str, *, styles: Optional[dict] = None
                     ) -> Optional[dict]:
    """Layout for any group trunk, including a nested branch trunk."""
    roots = group_tree(containers)[3]
    return group_layout(containers, canvas_size, trunk,
                        as_root=roots.get(str(trunk)) != str(trunk),
                        styles=styles)


def group_rect_from_scene(scene: dict[str, dict], layout: Optional[dict],
                          root_id: str) -> Optional[dict[str, Any]]:
    """The group's box in canvas pixels, from its trunk's resolved rect."""
    rect = scene.get(str(root_id or ""))
    if rect is None or not isinstance(layout, dict):
        return None
    box = layout["box"]
    return {
        "x": float(rect["x"]) + float(box["x"]),
        "y": float(rect["y"]) + float(box["y"]),
        "width": float(box["width"]),
        "height": float(box["height"]),
    }


def group_bounds(containers: list, canvas_size: tuple[float, float],
                 container_id: str, *, as_root: bool = False,
                 styles: Optional[dict] = None) -> Optional[dict[str, Any]]:
    """The local bounding box of the group ``container_id`` would place.

    Returns ``{"members", "x", "y", "width", "height"}`` with ``x``/``y`` the
    box origin relative to the container's own origin, or ``None`` when the
    container has no group to place.
    """
    layout = group_layout(containers, canvas_size, container_id,
                          as_root=as_root, styles=styles)
    if layout is None:
        return None
    box = layout["box"]
    return {"members": layout["members"], "x": box["x"], "y": box["y"],
            "width": box["width"], "height": box["height"]}


def _position_anchor(payload: dict) -> str:
    """The point of the box a position payload pins, whichever mode is on."""
    canvas = payload.get("canvas") if isinstance(payload.get("canvas"),
                                                 dict) else {}
    edge = payload.get("edge") if isinstance(payload.get("edge"), dict) else {}
    if str(payload.get("mode") or "canvas") == "edge":
        return str(edge.get("anchor") or canvas.get("anchor") or "top_left")
    return str(canvas.get("anchor") or "top_left")


def position_from_rect(payload: Any, rect: dict[str, Any],
                       canvas_size: tuple[float, float], *,
                       target_rect: Optional[dict[str, Any]] = None
                       ) -> dict[str, Any]:
    """A position payload that resolves to ``rect``.

    The non-driver side of a group is computed here: same mode, anchor and
    tie, with ``x``/``y`` (canvas) or ``d`` (edge) rewritten so resolving the
    payload lands the box exactly where the driver put it. Nothing jumps when
    the operator edits the other side, because the edit starts from this.
    """
    position = dict(payload) if isinstance(payload, dict) else {}
    canvas = dict(position.get("canvas") or {})
    edge = dict(position.get("edge") or {})
    width_total, height_total = (float(canvas_size[0]), float(canvas_size[1]))
    width = float(rect["width"])
    height = float(rect["height"])
    left = float(rect["x"])
    top = float(rect["y"])
    mode = str(position.get("mode") or "canvas")
    if mode == "edge" and edge:
        anchor = str(edge.get("anchor") or canvas.get("anchor") or "top_left")
        ax, ay = fractions(anchor)
        pin_x = left + ax * width
        pin_y = top + ay * height
        target = str(edge.get("target") or schema.POSITION_TARGET_DEFAULT)
        percent = str(edge.get("unit") or "px") == "percent"
        if target != schema.POSITION_TARGET_DEFAULT \
                and target_rect is not None:
            tx, ty = fractions(edge.get("targetPoint") or anchor)
            point_x = float(target_rect["x"]) + tx * float(
                target_rect["width"])
            point_y = float(target_rect["y"]) + ty * float(
                target_rect["height"])
            shift_x = pin_x - point_x
            shift_y = pin_y - point_y
            if percent and target_rect.get("width"):
                shift_x = shift_x / float(target_rect["width"]) * 100.0
            if percent and target_rect.get("height"):
                shift_y = shift_y / float(target_rect["height"]) * 100.0
            edge["x"] = _clean(shift_x)
            edge["y"] = _clean(shift_y)
            edge.pop("d", None)
        else:
            # Canvas target: the shared nine-point pin arithmetic (Prompt O).
            edge_canvas_from_rect(edge, rect, canvas_size)
        position["edge"] = edge
        position["mode"] = "edge"
    else:
        anchor = str(canvas.get("anchor") or "top_left")
        ax, ay = fractions(anchor)
        canvas["anchor"] = anchor
        aligned = canvas.get("aligned")
        if aligned in FRACTIONS and canvas.get("offsets"):
            # Prompt N: keep the canvas anchor and rewrite the signed offsets
            # so the payload resolves exactly to `rect`.
            alx, aly = fractions(aligned)
            canvas["x"] = _clean(
                (left + ax * width - alx * width_total) * offset_sign(alx))
            canvas["y"] = _clean(
                (top + ay * height - aly * height_total) * offset_sign(aly))
        else:
            # An old aligned payload (or a free pin) is detached to a plain
            # pin so resolving this payload lands the box exactly.
            canvas["aligned"] = None
            canvas["x"] = _clean(left + ax * width)
            canvas["y"] = _clean(top + ay * height)
        position["canvas"] = canvas
        position["mode"] = "canvas"
    return position


def resolved_group_position(containers: list,
                            canvas_size: tuple[float, float],
                            styles: Optional[dict], trunk: str,
                            scene: dict[str, dict],
                            layout: Optional[dict] = None) -> dict[str, Any]:
    """The group position in force, in the Group tab's terms.

    Prompt O: the group tab shows only a nine-point canvas grid and offsets, so
    the state is always derived from the resolved group box. The stored group
    payload seeds the grid cell and point (so old files show what they had and
    do not jump), but the rect comes from the resolver. The grid cell is the
    matching virtual group point: ``anchor == aligned`` whenever a cell is
    selected.
    """
    styles = styles if isinstance(styles, dict) else {}
    style = styles.get(str(trunk or ""))
    style = style if isinstance(style, dict) else {}
    stored = style.get("position")
    stored = stored if isinstance(stored, dict) else {}
    if layout is None:
        layout = group_layout(containers, canvas_size, trunk, styles=styles)
    if layout is None:
        return dict(stored)
    rect = group_rect_from_scene(scene, layout, trunk)
    if rect is None:
        return dict(stored)
    canvas = dict(stored.get("canvas") or {})
    aligned = canvas.get("aligned")
    if aligned in FRACTIONS:
        canvas["anchor"] = aligned
        canvas["offsets"] = True
    else:
        canvas["anchor"] = canvas.get("anchor") or "top_left"
        canvas.pop("offsets", None)
    return position_from_rect({"mode": "canvas", "canvas": canvas}, rect,
                              canvas_size)


def resolved_container_position(containers: list,
                                canvas_size: tuple[float, float],
                                styles: Optional[dict], container_id: str,
                                scene: dict[str, dict]) -> dict[str, Any]:
    """The container position currently in force, in its panel's terms.

    Only a group trunk changes: when the group drives, the trunk's stored
    payload is ignored and its panel shows the pin the resolved rect implies.
    A member's own tie is always authoritative, so it shows what is stored.
    """
    styles = styles if isinstance(styles, dict) else {}
    by_id, ties, reasons, roots, groups = group_tree(containers)
    cid = str(container_id or "")
    container = by_id.get(cid) or {}
    stored = container.get("position")
    stored = stored if isinstance(stored, dict) else {}
    root = roots.get(cid)
    if root != cid or len(groups.get(cid) or []) <= 1:
        return dict(stored)
    style = styles.get(cid)
    style = style if isinstance(style, dict) else {}
    if str(style.get("positionDriver") or "trunk") != "group":
        return dict(stored)
    rect = scene.get(cid)
    if rect is None:
        return dict(stored)
    return position_from_rect(stored, rect, canvas_size)


def group_tie_reason(containers: list, styles: Optional[dict], trunk: str,
                     target: str) -> str:
    """Why the group's position cannot tie to ``target`` ("" when it can).

    A group ties only to a container outside its own tree. The reason is shown
    on hover in the target picker and enforced on every write, so the UI and
    the document cannot disagree.
    """
    target = str(target or "")
    if not target or target == schema.POSITION_TARGET_DEFAULT:
        return ""
    by_id, ties, reasons, roots, groups = group_tree(containers)
    trunk = str(trunk or "")
    if trunk not in by_id:
        return TIE_MISSING
    if target not in by_id:
        return TIE_MISSING
    if target in (groups.get(trunk) or [trunk]):
        return "Target is in this group"
    styles = styles if isinstance(styles, dict) else {}
    seen: set[str] = set()
    node = roots.get(target)
    while node and node not in seen:
        if node == trunk:
            return TIE_LOOP
        seen.add(node)
        style = styles.get(node)
        style = style if isinstance(style, dict) else {}
        if str(style.get("positionDriver") or "trunk") != "group":
            break
        edge = tie_edge(style.get("position"))
        if edge is None:
            break
        nxt = str(edge.get("target") or schema.POSITION_TARGET_DEFAULT)
        if nxt == schema.POSITION_TARGET_DEFAULT or nxt not in by_id:
            break
        node = roots.get(nxt)
    return ""


def _own_position(styles: Optional[dict], trunk: str) -> bool:
    style = (styles or {}).get(str(trunk))
    style = style if isinstance(style, dict) else {}
    return str(style.get("positionDriver") or "trunk") == "group" and \
        isinstance(style.get("position"), dict)


def nested_position_conflict(containers: list, styles: Optional[dict],
                             trunk: str) -> bool:
    """A5/C5: own position on a group valid only if no ancestor/descendant
    group has one. True when another nested group already has own position."""
    trunk = str(trunk or "")
    styles = styles if isinstance(styles, dict) else {}
    if not _own_position(styles, trunk):
        return False
    nested = nested_groups(containers)
    members = {k: set(v or []) for k, v in nested.items()}
    # ancestors: groups whose subtree contains trunk
    ancestors = {k for k, mem in members.items()
                 if k != trunk and trunk in mem}
    # descendants: groups rooted at a member of trunk's group
    own = set(members.get(trunk) or set())
    descendants = {k for k in members if k != trunk and k in own}
    for other in (ancestors | descendants):
        if _own_position(styles, other):
            return True
    return False


def nested_position_locked(containers: list, styles: Optional[dict],
                           trunk: str) -> bool:
    """C5: lock if an ANCESTOR or DESCENDANT group has own position
    (regardless of whether this group itself has one)."""
    trunk = str(trunk or "")
    styles = styles if isinstance(styles, dict) else {}
    nested = nested_groups(containers)
    members = {k: set(v or []) for k, v in nested.items()}
    ancestors = {k for k, mem in members.items()
                 if k != trunk and trunk in mem}
    own = set(members.get(trunk) or set())
    descendants = {k for k in members if k != trunk and k in own}
    for other in (ancestors | descendants):
        if _own_position(styles, other):
            return True
    return False


def resolve_scene(containers: list, canvas_size: tuple[float, float],
                  *, styles: Optional[dict] = None,
                  errors: Optional[dict] = None) -> dict[str, dict]:
    """Every container's rectangle, in one pass, ties resolved after targets.

    Each group is placed once (memoised). Its members are laid out locally
    around the trunk; the group box is the union of the visible members plus
    the trunk's padding. Where the box goes:

    * ``trunk`` (the default) — the trunk's **own box** is placed by the
      trunk's position; the group box is derived around it. A container edit
      therefore moves only that container and never the group (Prompt O);
    * ``group`` — a legacy stored group position still places the whole box,
      so old files render identically. New group edits translate the trunk and
      write the trunk driver instead (Group tab).

    A member whose tie cannot be applied — a missing target, or a loop in the
    data — falls back to its own canvas arithmetic and leaves the group. The
    file is never rewritten here.
    """
    canvas = (float(canvas_size[0]), float(canvas_size[1]))
    styles = styles if isinstance(styles, dict) else {}
    by_id, ties, reasons, roots, groups = group_tree(containers)

    sizes = {cid: container_size(container, canvas)
             for cid, container in by_id.items()}
    rects: dict[str, dict] = {}
    local: dict[str, dict] = {}
    placed: set[str] = set()
    placing: set[str] = set()

    def local_rect(cid: str) -> dict:
        rect = local.get(cid)
        if rect is not None:
            return rect
        width, height = sizes[cid]
        if roots[cid] == cid:
            rect = {"x": 0.0, "y": 0.0, "width": width, "height": height,
                    "fill": False}
        else:
            edge = ties[cid]
            target_name = str(edge.get("target"))
            if str(edge.get("targetKind") or "container") == "group":
                # Q7b item 1: tie to a GROUP's resolved padded box, not the
                # trunk container rect. targetPoint = nine box points.
                troot = roots.get(target_name, target_name)
                if target_name in by_id and troot in groups \
                        and len(groups.get(troot) or []) > 1 \
                        and troot != roots.get(cid, cid) \
                        and troot not in placing:
                    place(troot)
                    grect = _group_box_rect(troot, by_id, groups, rects,
                                            styles, roots, canvas, sizes)
                    if grect is not None:
                        rect = _tie_rect(grect, width, height, edge)
                        local[cid] = rect
                        return rect
                # fall through: missing/non-group/lone/cycle -> container
            rect = _tie_rect(local_rect(target_name), width, height, edge)
        local[cid] = rect
        return rect

    def _group_box_rect(root: str, by_id, groups, rects, styles, roots,
                        canvas, sizes):
        """Q7b: target group's resolved padded box (union visible + pad)."""
        trunk = root
        members = groups.get(root) or [root]
        visible = [m for m in members if by_id.get(m, {}).get("visible")
                   is not False] or members
        rs = [rects.get(m) for m in visible]
        rs = [r for r in rs if r is not None]
        if not rs:
            return None
        min_x = min(float(r["x"]) for r in rs)
        min_y = min(float(r["y"]) for r in rs)
        max_x = max(float(r["x"]) + float(r["width"]) for r in rs)
        max_y = max(float(r["y"]) + float(r["height"]) for r in rs)
        pad = group_padding(by_id.get(trunk) or {}, styles.get(trunk))
        return {"x": min_x - pad, "y": min_y - pad,
                "width": (max_x - min_x) + pad * 2,
                "height": (max_y - min_y) + pad * 2, "fill": False}

    def group_origin(root: str, box_width: float, box_height: float
                     ) -> Optional[tuple[float, float]]:
        """Where a group that stores its own position puts its box.

        Returns ``None`` when the group is placed by its trunk: Prompt O makes
        the trunk's position place the trunk's own box, and the group box is
        derived around it (``place`` does that). A stored ``positionDriver`` of
        ``"group"`` still wins for old files, so they do not jump on load.
        """
        style = styles.get(root)
        style = style if isinstance(style, dict) else {}
        driver = str(style.get("positionDriver") or "trunk")
        position = style.get("position")
        position = position if isinstance(position, dict) else {}
        if driver == "group" and position_model(position) is not None:
            edge = tie_edge(position)
            if edge is None:
                return resolve_origin(position, box_width, box_height, canvas)
            target_id = str(edge.get("target") or "")
            target_root = roots.get(target_id)
            if target_id in by_id and target_root is not None \
                    and target_root != root and target_root not in placing:
                place(target_root)
                target_rect = rects.get(target_id)
                if str(edge.get("targetKind") or "container") == "group":
                    target_rect = _group_box_rect(
                        target_root, by_id, groups, rects,
                        styles, roots, canvas, sizes)
                if target_rect is not None:
                    box = _tie_rect(target_rect, box_width, box_height, edge)
                    return float(box["x"]), float(box["y"])
            if errors is not None:
                errors.setdefault(root, TIE_LOOP
                                  if target_root == root else TIE_MISSING)
        return None

    def place(root: str) -> None:
        if root in placed or root in placing:
            return
        placing.add(root)
        container = by_id[root]
        member_ids = groups[root]
        pad = group_padding(container, styles.get(root))
        if len(member_ids) == 1:
            # A lone container is its own group: exactly its own arithmetic,
            # legacy files included. A padded shared mat is placed by its
            # padded box, so the container sits `pad` inside that box.
            if pad and position_model(container.get("position")) is not None:
                width, height = container_size(container, canvas)
                box_x, box_y = resolve_origin(
                    container.get("position"), width + pad * 2,
                    height + pad * 2, canvas)
                rects[root] = {"x": box_x + pad, "y": box_y + pad,
                               "width": width, "height": height,
                               "fill": False}
            else:
                rects[root] = _canvas_rect(container, canvas)
            placing.discard(root)
            placed.add(root)
            return

        visible = [cid for cid in member_ids
                   if by_id[cid].get("visible") is not False]
        box_ids = visible or member_ids
        members = [local_rect(cid) for cid in box_ids]
        min_x = min(float(rect["x"]) for rect in members)
        min_y = min(float(rect["y"]) for rect in members)
        box_width = max(float(rect["x"]) + float(rect["width"])
                        for rect in members) - min_x + pad * 2
        box_height = max(float(rect["y"]) + float(rect["height"])
                         for rect in members) - min_y + pad * 2

        origin = group_origin(root, box_width, box_height)
        if origin is None:
            # Prompt O: the trunk's own position places its own box; the group
            # box is the union derived around that box. `min_x - pad` is the
            # group box's local offset from the trunk, so the trunk lands
            # exactly on its own resolved origin and the branches follow.
            trunk_width, trunk_height = sizes[root]
            trunk = by_id[root]
            trunk_position = trunk.get("position")
            if position_model(trunk_position) is not None:
                trunk_x, trunk_y = resolve_origin(
                    trunk_position, trunk_width, trunk_height, canvas)
            else:
                trunk_x, trunk_y = _legacy_origin(
                    trunk, trunk_width, trunk_height, canvas)
            box_x = trunk_x + min_x - pad
            box_y = trunk_y + min_y - pad
        else:
            box_x, box_y = origin

        for cid in member_ids:
            rect = local_rect(cid)
            rects[cid] = {
                "x": box_x + float(rect["x"]) - min_x + pad,
                "y": box_y + float(rect["y"]) - min_y + pad,
                "width": float(rect["width"]),
                "height": float(rect["height"]),
                "fill": False,
            }
        placing.discard(root)
        placed.add(root)

    for cid in by_id:
        place(roots[cid])
    if errors is not None:
        errors.clear()
        errors.update(reasons)
    return rects


def tie_cycle_reason(containers: list, source: str, target: str,
                     *, target_kind: str = "container") -> str:
    """Why ``source`` cannot tie to ``target``, or ``""`` when it can.

    Single checker (Prompt B + Q7b-2). A group-box target
    (``targetKind=="group"``) depends on EVERY member of that group and on
    whatever the group's own position depends on. Rejects loops incl through
    group targets. `_tie_loop`/`_group_tie_loop` call this. `target_kind`
    lets the in-progress edge kind be checked before it is stored.
    """
    target = str(target or "")
    if not target or target == schema.POSITION_TARGET_DEFAULT:
        return ""
    src = str(source or "")
    ids = {str(c.get("id", "")) for c in containers or []
           if isinstance(c, dict)}
    if target not in ids:
        return TIE_MISSING
    if target == src:
        return "would create a loop"
    by_id = {str(c.get("id", "")): c for c in containers or []
             if isinstance(c, dict)}
    _b, _t, _r, roots, groups = group_tree(containers)

    def kind_of(edge):
        return str((edge or {}).get("targetKind") or "container")

    def raw_edge(node):
        return tie_edge((by_id.get(node) or {}).get("position"))

    def group_trunk(node):
        return roots.get(node, node)

    # Build dependency closure. depends(X) = nodes X needs.
    def deps(node, src_override_kind=None, src_override_target=None,
             seen=None):
        seen = set() if seen is None else seen
        if node in seen:
            return set()
        seen.add(node)
        out = set()
        edge = raw_edge(node)
        kind = src_override_kind if node == src and src_override_kind             else kind_of(edge)
        tgt = src_override_target if node == src and src_override_target             else str((edge or {}).get("target") or schema.POSITION_TARGET_DEFAULT)
        # own position dependency
        if tgt != schema.POSITION_TARGET_DEFAULT and tgt in ids:
            out.add(tgt)
            out |= deps(tgt, seen=seen)
            if kind == "group":
                tr = group_trunk(tgt)
                # group box depends on every member + own-position target
                for m in groups.get(tr, []):
                    out.add(m)
                    out |= deps(m, seen=seen)
                gedge = raw_edge(tr)
                if gedge is not None:
                    gt = str(gedge.get("target") or schema.POSITION_TARGET_DEFAULT)
                    if gt != schema.POSITION_TARGET_DEFAULT and gt in ids:
                        out.add(gt)
                        out |= deps(gt, seen=seen)
                        if kind_of(gedge) == "group":
                            gtr = group_trunk(gt)
                            for m in groups.get(gtr, []):
                                out.add(m); out |= deps(m, seen=seen)
                # group members' ties
                for m in groups.get(tr, []):
                    out |= deps(m, seen=seen)
        return out

    # proposed: source depends on target(+kind). reject if target depends on source.
    needed = {target}
    tr = group_trunk(target)
    kind = target_kind
    if kind == "group":
        for m in groups.get(tr, []):
            needed.add(m)
    closure = set()
    for n in list(needed):
        closure.add(n)
        closure |= deps(n, seen=set())
    # also source is inside target group -> loop
    src_root = roots.get(src, src)
    if src in closure:
        return "would create a loop"
    # target GROUP-BOX contains source? (only when kind=="group")
    if kind == "group" and (src in groups.get(tr, []) or src == tr):
        return "would create a loop"
    # any member of target group depends on source?
    if kind == "group":
        for m in groups.get(tr, []):
            mclosure = {m} | deps(m, seen=set())
            if src in mclosure:
                return "would create a loop"
    # existing source->... chain already includes target-deps to source?
    src_closure = deps(src, seen=set())
    if target in src_closure and target != src:
        pass
    # does target depend on source already in file?
    if src in (deps(target, seen=set()) | {target}):
        return "would create a loop"
    return ""


# ─── Prompt Q1: resize keeps the pinned point ───────────────────────────────

def _resize_axis(p: float, length: float, f: float, s: Optional[int],
                 d: float, min_len: float, max_len: Optional[float]
                 ) -> tuple[float, float]:
    """One axis of :func:`resize_with_pin`. Returns ``(new_p, new_len)``."""
    if s is None:
        return p, length
    if f == 0.5:
        # Rule 3: grow both sides -> size grows by 2d, pinned centre fixed.
        raw_len = length + 2.0 * d
    else:
        raw_len = length + d
    new_len = max(min_len, raw_len)
    if max_len is not None:
        new_len = min(new_len, max(min_len, max_len))
    actual_d = new_len - length
    if f == 0.5:
        # Rule 3: pinned centre fixed, grow both sides.
        pinned = p + 0.5 * length
        new_p = pinned - 0.5 * new_len
    elif f == s:
        # Rule 1: pinned side is the dragged side; it moves with it.
        new_p = (p - actual_d) if s == 0 else p
    else:
        # Rule 2: pinned opposite side fixed.
        new_p = (p - actual_d) if s == 0 else p
    return new_p, new_len


def resize_with_pin(old_rect: dict[str, Any], pin_fx: float, pin_fy: float,
                    handle: str, move_x: float, move_y: float, *,
                    min_width: float = 1.0, min_height: float = 1.0,
                    max_width: Optional[float] = None,
                    max_height: Optional[float] = None,
                    aspect_ratio: Optional[float] = None
                    ) -> tuple[dict[str, float], float, float]:
    """Prompt Q1: resize one side/corner keeping the pinned point.

    ``old_rect`` is ``{x, y, width, height}`` in design px. ``pin_fx``/``pin_fy``
    are the pinned point fractions on each axis (0 / 0.5 / 1). ``handle`` is
    one of ``nw n ne e se s sw w``. ``move_x``/``move_y`` is the cursor
    movement since drag start in design px. ``d`` (movement of the dragged
    side outward) is derived per axis; a handle on one axis does not touch the
    other (rule 4). Corner handles apply both axes separately.

    Rules per axis (``f`` pinned fraction, ``s`` dragged side 0/1, ``d``
    outward size growth):
    1. ``f == s``: side moves by ``d``, size ``+d``, pin moves with side.
    2. ``f != s`` and ``f != 0.5``: pin fixed, size ``+d``.
    3. ``f == 0.5``: grow both sides, size ``+2d``, pinned centre fixed,
       offsets do not change.
    4. other axis untouched.

    Returns ``(new_rect, offset_dx, offset_dy)``: the new rect and the pin
    movement on each axis (what offsets must absorb). Size is clamped to
    ``min_width``/``min_height`` (central bounds; no popup). Nothing is
    clamped to the canvas here, so the pin rules are exact.
    """
    x = float(old_rect["x"]); y = float(old_rect["y"])
    w = float(old_rect["width"]); h = float(old_rect["height"])
    fx = float(pin_fx); fy = float(pin_fy)
    name = str(handle or "")

    s_x: Optional[int]
    s_y: Optional[int]
    d_x = 0.0
    d_y = 0.0
    s_x = s_y = None
    if "w" in name:
        s_x = 0; d_x = -float(move_x)
    elif "e" in name:
        s_x = 1; d_x = float(move_x)
    if "n" in name:
        s_y = 0; d_y = -float(move_y)
    elif "s" in name:
        s_y = 1; d_y = float(move_y)

    pin_x_before = x + fx * w
    pin_y_before = y + fy * h

    nx, nw = _resize_axis(x, w, fx, s_x, d_x, float(min_width),
                          None if max_width is None else float(max_width))
    ny, nh = _resize_axis(y, h, fy, s_y, d_y, float(min_height),
                          None if max_height is None else float(max_height))

    new_rect = {"x": nx, "y": ny, "width": nw, "height": nh}
    if aspect_ratio and float(aspect_ratio) > 0:
        # E5: keep W/H == ratio. Corner handles use both axes; side handles
        # drive one axis and the other follows, symmetric about the pin when
        # the pin is in the middle on that axis. Stops at first wall.
        r = float(aspect_ratio)
        min_w = float(min_width); min_h = float(min_height)
        max_w = None if max_width is None else float(max_width)
        max_h = None if max_height is None else float(max_height)
        corner = s_x is not None and s_y is not None
        if corner:
            # drive by the larger relative change, then lock ratio
            kw = nw / w if w else 1.0
            kh = nh / h if h else 1.0
            k = kw if abs(kw - 1.0) >= abs(kh - 1.0) else kh
            tw = w * k; th = tw / r
        elif s_x is not None:
            tw = nw; th = tw / r
        else:
            th = nh; tw = th * r
        # clamp to walls (first wall wins); keep ratio if possible
        tw = max(min_w, tw); th = max(min_h, th)
        if max_w is not None:
            tw = min(tw, max(min_w, max_w))
        if max_h is not None:
            th = min(th, max(min_h, max_h))
        # re-lock ratio against walls: hold wall hit first, grow other
        if max_w is not None and tw >= max(min_w, max_w) - 1e-9 and th > tw / r:
            th = max(min_h, tw / r)
            if max_h is not None:
                th = min(th, max(min_h, max_h))
        if max_h is not None and th >= max(min_h, max_h) - 1e-9 and tw > th * r:
            tw = max(min_w, th * r)
            if max_w is not None:
                tw = min(tw, max(min_w, max_w))
        nw = tw; nh = th
        # re-apply pin rules to recover nx, ny from pinned point
        pin_x_before = x + fx * w
        pin_y_before = y + fy * h
        # hold pinned point per Q1: pinned side fixed etc. recompute via
        # _resize_axis semantics on target size.
        nx = pin_x_before - fx * nw if not (fx == 0.5) else pin_x_before - 0.5 * nw
        ny = pin_y_before - fy * nh if not (fy == 0.5) else pin_y_before - 0.5 * nh
        new_rect = {"x": nx, "y": ny, "width": nw, "height": nh}
    pin_x_after = new_rect["x"] + fx * new_rect["width"]
    pin_y_after = new_rect["y"] + fy * new_rect["height"]
    return new_rect, pin_x_after - pin_x_before, pin_y_after - pin_y_before


def pinned_fractions(container: dict) -> tuple[float, float]:
    """Pinned point fractions for a container (Prompt Q1).

    Canvas mode: ``canvas.aligned``/``anchor``; Edge mode: ``edge.anchor``
    (tied to canvas or container); legacy: ``_anchor``.
    """
    position = container.get("position")
    position = position if isinstance(position, dict) else {}
    mode = str(position.get("mode") or "canvas")
    if mode == "edge":
        edge = position.get("edge") if isinstance(position.get("edge"),
                                                   dict) else {}
        point = edge.get("anchor") or "top_left"
        return fractions(point)
    canvas = position.get("canvas") if isinstance(position.get("canvas"),
                                                   dict) else {}
    point = canvas.get("anchor") or _anchor(container)
    return fractions(point)


def translate_trunk(scene: dict, trunk_id: str, dx: float, dy: float, *,
                    containers: Optional[list] = None,
                    canvas_size: tuple[float, float] = (1920.0, 1080.0)
                    ) -> bool:
    """Prompt Q5: translate ONLY the trunk's own box by ``(dx, dy)``.

    ``scene`` is :func:`resolve_scene` output. Picks ``trunk_id``; branches
    follow through their ties. Edits exactly one kind of the trunk's own
    positioning:

    - Canvas mode: its canvas ``x``/``y`` offsets;
    - Edge-to-canvas: its ``edge.x``/``edge.y``;
    - container tie: its ``edge.x``/``edge.y`` (tie to a container; My point,
      Target point, target never change; cycle checks unchanged).

    Writes **no** group value, **not** ``positionDriver``, **no** branch.
    Reuses :func:`apply_rect`. Returns whether anything changed.
    """
    trunk = str(trunk_id or "")
    current = scene.get(trunk) if isinstance(scene, dict) else None
    if current is None:
        return False
    source = list(containers) if containers is not None else []
    container = next((c for c in source if isinstance(c, dict)
                      and str(c.get("id", "")) == trunk), None)
    if container is None:
        return False
    target = {"x": float(current["x"]) + float(dx),
              "y": float(current["y"]) + float(dy),
              "width": float(current["width"]),
              "height": float(current["height"])}
    before = json.dumps(container, sort_keys=True, default=str)
    apply_rect(container, target, canvas_size, source)
    return json.dumps(container, sort_keys=True, default=str) != before


def legal_targets(containers: list, styles: Optional[dict], source: str
                  ) -> list[dict]:
    """Prompt Q7: legal tie targets for a container or group ``source``.

    One function for both tabs. Returns list of ``{"id","kind","label"}``.
    ``kind`` is ``"container"`` or ``"group"``. A group appears only if it
    has >=1 branch. Excludes: X itself, X's own group, every group X belongs
    to or leads, every member of X's group, anything that would create a
    cycle. Lone container listed as container only. Group label = trunk label
    (+"group"), matching `_group_display_name`. `targetKind:"group"` storage
    uses the trunk id. No scene rebuild side effects.
    """
    src = str(source or "")
    containers = [c for c in (containers or []) if isinstance(c, dict)]
    styles = styles if isinstance(styles, dict) else {}
    by_id, _ties, _reasons, roots, groups = group_tree(containers)
    labels = {cid: str((by_id.get(cid) or {}).get("label")
                       or (by_id.get(cid) or {}).get("name") or cid)
              for cid in by_id}

    def gname(trunk: str) -> str:
        st = styles.get(trunk); st = st if isinstance(st, dict) else {}
        name = str(st.get("name") or "").strip()
        base = name if (name and name != trunk) else labels.get(trunk, trunk)
        return base if base.lower().endswith("group") else f"{base} group"

    own_group = roots.get(src, src)
    my_group_members = set(groups.get(own_group) or [own_group])
    # groups source leads or belongs to
    my_groups = {own_group}
    for trunk, members in groups.items():
        if src in (members or []) or src == trunk:
            my_groups.add(trunk)

    out: list[dict] = []
    # containers
    for cid in sorted(by_id):
        if cid == src:
            continue
        if cid in my_group_members:
            continue
        if roots.get(cid, cid) in my_groups:
            continue
        if tie_cycle_reason(containers, src, cid):
            continue
        out.append({"id": cid, "kind": "container", "label": labels[cid]})
    # groups: >=1 branch; not self/own; not source member/lead; no cycle
    for trunk in sorted(groups):
        members = [m for m in (groups.get(trunk) or []) if m != trunk]
        if not members:
            continue  # lone container -> container only
        if trunk == src or trunk == own_group:
            continue
        if trunk in my_groups or trunk in my_group_members:
            continue
        if any(m in my_group_members for m in members):
            continue
        if tie_cycle_reason(containers, src, trunk, target_kind="group"):
            continue  # Q7b-2: same checker incl group-box members
        out.append({"id": trunk, "kind": "group", "label": gname(trunk)})
    return out


def auto_grow(need_h, w_min, w_max, h_min, h_max, *,
              order="width-first", ratio=None, ratio_limit="stop",
              w_explicit=False, h_explicit=False, w=0.0, h=0.0):
    """Prompt R + addendum pure auto-size. needH(W)->H. One resolved size.

    Explicit axes never change. `order` only when >=1 auto axis. ratio lock:
    ratio = W/H; feasible segment; `ratio_limit` stop|continue. Canvas-max
    handled by caller via w_max/h_max. Pure; cached by caller. NOT wired to JS.
    """
    if w_explicit and h_explicit:
        return float(w), float(h)
    if w_explicit:
        W = float(w); H = max(float(h_min), float(need_h(W)))
        H = min(H, float(h_max)) if h_max is not None else H
        return W, H
    if h_explicit:
        H = float(h); W = float(w_min)
        W = max(W, _min_width_for(need_h, H, w_min, w_max))
        return W, H
    if ratio:
        r = float(ratio)
        seg_lo = max(float(w_min), r * float(h_min))
        seg_hi = min(float(w_max), r * float(h_max))
        if seg_lo > seg_hi:  # infeasible
            return min(max(float(w_min), seg_lo), float(w_max)), \
                   min(max(float(h_min), seg_lo / r), float(h_max))
        W = seg_lo; H = W / r
        if float(need_h(W)) > H:
            lo = W; hi = seg_hi
            for _ in range(12):
                mid = (lo + hi) / 2.0
                if need_h(mid) <= mid / r: hi = mid
                else: lo = mid
                if hi - lo <= 0.5: break
            W = min(seg_hi, hi); H = W / r
        if need_h(W) > H + 1e-6:
            if W >= seg_hi - 1e-6:  # wall reached
                if ratio_limit == "continue":
                    if W >= float(w_max) - 1e-6:  # width wall first
                        H = min(float(h_max), max(H, float(need_h(W))))
                    elif H >= float(h_max) - 1e-6:  # height wall first
                        W = min(float(w_max), _min_width_for(need_h, float(h_max), W, float(w_max)))
                        H = float(h_max)
                    return W, H
                return W, H
        return W, H
    # no ratio lock
    if order == "height-first":
        W = float(w_min); H = max(float(h_min), float(need_h(W)))
        while H > float(h_max) and W < float(w_max):
            W += max(0.5, (float(w_max) - W) / 12.0)
            H = max(float(h_min), float(need_h(W)))
            if W >= float(w_max):
                W = float(w_max); H = max(float(h_min), float(need_h(W))); break
        H = min(H, float(h_max)) if h_max is not None else H
        return W, H
    # width-first: W grows to Wmax, then H grows with wrap at Wmax
    W = max(float(w_min), float(w_min)); 
    # content may need W larger; width-first: prefer grow W until Wmax then H
    W = float(w_min); H = max(float(h_min), float(need_h(W)))
    while H > float(h_max) and W < float(w_max):
        W = min(float(w_max), W + max(0.5, (float(w_max) - W) / 12.0))
        H = max(float(h_min), float(need_h(W)))
    if W >= float(w_max):
        H = max(float(h_min), float(need_h(float(w_max))))
    H = min(H, float(h_max)) if h_max is not None else H
    return W, H


def _min_width_for(need_h, height, w_min, w_max):
    lo = float(w_min); hi = float(w_max)
    if float(need_h(lo)) <= height: return lo
    for _ in range(12):
        mid = (lo + hi) / 2.0
        if need_h(mid) <= height: hi = mid
        else: lo = mid
        if hi - lo <= 0.5: break
    return min(float(w_max), hi)
