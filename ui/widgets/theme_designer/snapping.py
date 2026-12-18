"""Pure snap math for the Theme Designer Stage: no widgets, no document.

THE INTUITION
Snap is a magnet, not a cage. A dragged object has three vertical lines (its
left, horizontal center, right) and three horizontal lines (top, vertical
center, bottom). Each line is pulled to the nearest enabled target line of the
same direction, but only while it is within the threshold. X and Y are solved
independently, so an object can snap horizontally and stay free vertically.

The caller owns what the user sees: it passes the rect drawn on screen (grown
state included), the enabled options, a threshold in design pixels, and the
candidate lines. This module only answers "where should this end up, and why".

Options are ``{target: {line, ...}}`` with target in :data:`SNAP_TARGETS` and
line in :data:`SNAP_LINES`, so one target can be on while another is off, and
one line of a target can be off while its siblings are on.

Tie-break, when two lines are equally near: target order (canvas, containers,
groups), then line order (left, right, horizontal center, top, bottom,
vertical center), then the dragged line order (left/top, center, right/bottom).
It is deterministic, so an equal tie never flickers between frames.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping, Optional

#: Target order is also the tie-break order and the UI order.
SNAP_TARGETS = ("canvas", "containers", "groups")
#: Line order is also the tie-break order. "horizontal_center" is the vertical
#: line at the horizontal center (x), "vertical_center" the horizontal line at
#: the vertical center (y).
SNAP_LINES = ("left", "right", "horizontal_center",
              "top", "bottom", "vertical_center")
LINE_AXIS = {"left": "x", "right": "x", "horizontal_center": "x",
             "top": "y", "bottom": "y", "vertical_center": "y"}
TARGET_LABELS = {"canvas": "Canvas", "containers": "Containers",
                 "groups": "Groups"}
LINE_LABELS = {"left": "Left", "right": "Right",
               "horizontal_center": "H center", "top": "Top",
               "bottom": "Bottom", "vertical_center": "V center"}
#: The dragged object's own lines per axis: (name, fraction of the rect).
DRAGGED_X = (("left", 0.0), ("horizontal_center", 0.5), ("right", 1.0))
DRAGGED_Y = (("top", 0.0), ("vertical_center", 0.5), ("bottom", 1.0))
_DRAGGED_ORDER = {name: index
                  for index, (name, _f) in enumerate(DRAGGED_X + DRAGGED_Y)}


@dataclass(frozen=True)
class SnapLine:
    """One candidate target line: a coordinate on one axis."""

    target: str
    line: str
    value: float
    #: The target box (x, y, w, h), used to draw the guide span.
    rect: tuple = (0.0, 0.0, 0.0, 0.0)

    @property
    def axis(self) -> str:
        return LINE_AXIS.get(self.line, "x")


@dataclass(frozen=True)
class SnapMatch:
    """Why one axis moved: the dragged line and the target line it met."""

    axis: str
    dragged: str
    target: str
    line: str
    value: float
    delta: float
    rect: tuple = (0.0, 0.0, 0.0, 0.0)


@dataclass(frozen=True)
class SnapResult:
    """The adjusted origin plus one match per snapped axis (at most two)."""

    x: float
    y: float
    matches: tuple = ()

    def match(self, axis: str) -> Optional[SnapMatch]:
        for match in self.matches:
            if match.axis == axis:
                return match
        return None


def default_options() -> dict:
    """Every option on: useful on first run, and the threshold keeps it quiet."""
    return {target: set(SNAP_LINES) for target in SNAP_TARGETS}


def normalize_options(options: Optional[Mapping]) -> dict:
    """A read-only copy: unknown targets/lines dropped, missing means off."""
    clean: dict = {}
    for target in SNAP_TARGETS:
        raw = (options or {}).get(target) or ()
        if isinstance(raw, Mapping):
            raw = [line for line, on in raw.items() if on]
        clean[target] = frozenset(str(line) for line in raw
                                 if str(line) in SNAP_LINES)
    return clean


def rect_box(rect: Mapping) -> tuple:
    """(x, y, width, height) from a rect mapping, tolerant of missing keys."""
    return (float(rect.get("x") or 0.0), float(rect.get("y") or 0.0),
            float(rect.get("width") or 0.0),
            float(rect.get("height") or 0.0))


def lines_for_rect(rect: Mapping, target: str) -> list:
    """The six candidate lines of one target box."""
    x, y, width, height = rect_box(rect)
    box = (x, y, width, height)
    return [
        SnapLine(target, "left", x, box),
        SnapLine(target, "right", x + width, box),
        SnapLine(target, "horizontal_center", x + width / 2.0, box),
        SnapLine(target, "top", y, box),
        SnapLine(target, "bottom", y + height, box),
        SnapLine(target, "vertical_center", y + height / 2.0, box),
    ]


def _snap_axis(origin: float, span: float, axis: str, options: Mapping,
               threshold: float, lines: Iterable[SnapLine]) -> Optional[SnapMatch]:
    dragged = DRAGGED_X if axis == "x" else DRAGGED_Y
    best_key = None
    best: Optional[SnapMatch] = None
    for line in lines:
        if line.axis != axis:
            continue
        if line.line not in options.get(line.target, ()):
            continue
        for name, fraction in dragged:
            delta = float(line.value) - (origin + fraction * span)
            if abs(delta) > threshold:
                continue
            key = (abs(delta), SNAP_TARGETS.index(line.target)
                   if line.target in SNAP_TARGETS else len(SNAP_TARGETS),
                   SNAP_LINES.index(line.line)
                   if line.line in SNAP_LINES else len(SNAP_LINES),
                   _DRAGGED_ORDER.get(name, 0))
            if best_key is None or key < best_key:
                best_key = key
                best = SnapMatch(axis=axis, dragged=name, target=line.target,
                                 line=line.line, value=float(line.value),
                                 delta=delta, rect=line.rect)
    return best


def snap_rect(rect: Mapping, options: Mapping, threshold: float,
              lines: Iterable[SnapLine]) -> SnapResult:
    """Snap one rect's origin. X and Y are solved independently.

    ``rect`` is the rect as drawn; ``threshold`` is in the same unit (design
    pixels); ``lines`` are the candidate target lines, already filtered for
    exclusions by the caller. Returns the adjusted origin and the matches.
    """
    x, y, width, height = rect_box(rect)
    options = normalize_options(options)
    threshold = max(0.0, float(threshold))
    lines = list(lines)
    if threshold <= 0:
        return SnapResult(x=x, y=y)
    match_x = _snap_axis(x, width, "x", options, threshold, lines)
    match_y = _snap_axis(y, height, "y", options, threshold, lines)
    matches = tuple(m for m in (match_x, match_y) if m is not None)
    return SnapResult(x=x + (match_x.delta if match_x else 0.0),
                      y=y + (match_y.delta if match_y else 0.0),
                      matches=matches)


#: Snap is how the user works, not part of the theme: these live in the app
#: settings store, never in the theme JSON.
SETTINGS_PREFIX = "designer.snap"
DEFAULT_THRESHOLD = 8.0
MIN_THRESHOLD = 1.0
MAX_THRESHOLD = 30.0


class SnapSettings:
    """The 18 flags, the master switch and the threshold, persisted.

    ``store`` is any object with ``get(key, default)`` and ``set(key, value)``:
    the app passes the database settings store, a test a dict. Nothing here
    touches the theme document, so changing snap can never dirty a theme.
    """

    def __init__(self, store=None):
        self._store = store
        self.enabled = True
        self.threshold = DEFAULT_THRESHOLD
        self.options = default_options()
        self.load()

    # ── store ───────────────────────────────────────────────────────────────
    def _get(self, key: str, default: str) -> str:
        if self._store is None:
            return default
        value = self._store.get(key, default)
        return default if value is None else str(value)

    def _set(self, key: str, value: str) -> None:
        if self._store is not None:
            self._store.set(key, str(value))

    @staticmethod
    def _flag(value: str, default: bool = True) -> bool:
        text = str(value).strip().lower()
        if text in ("0", "false", "off", "no", ""):
            return False
        if text in ("1", "true", "on", "yes"):
            return True
        return default

    def load(self) -> None:
        self.enabled = self._flag(
            self._get(SETTINGS_PREFIX + ".enabled", "1"))
        try:
            threshold = float(self._get(SETTINGS_PREFIX + ".threshold",
                                        str(DEFAULT_THRESHOLD)))
        except (TypeError, ValueError):
            threshold = DEFAULT_THRESHOLD
        self.threshold = min(MAX_THRESHOLD, max(MIN_THRESHOLD, threshold))
        options = default_options()
        for target in SNAP_TARGETS:
            for line in SNAP_LINES:
                key = f"{SETTINGS_PREFIX}.{target}.{line}"
                if not self._flag(self._get(key, "1")):
                    options[target].discard(line)
        self.options = options

    def save(self) -> None:
        self._set(SETTINGS_PREFIX + ".enabled", "1" if self.enabled else "0")
        self._set(SETTINGS_PREFIX + ".threshold", f"{self.threshold:g}")
        for target in SNAP_TARGETS:
            for line in SNAP_LINES:
                self._set(f"{SETTINGS_PREFIX}.{target}.{line}",
                          "1" if line in self.options[target] else "0")

    # ── edits (each saves) ──────────────────────────────────────────────────
    def set_enabled(self, enabled: bool) -> None:
        self.enabled = bool(enabled)
        self.save()

    def set_threshold(self, threshold: float) -> None:
        self.threshold = min(MAX_THRESHOLD,
                             max(MIN_THRESHOLD, float(threshold)))
        self.save()

    def set_option(self, target: str, line: str, on: bool) -> None:
        if target not in SNAP_TARGETS or line not in SNAP_LINES:
            return
        if on:
            self.options[target].add(line)
        else:
            self.options[target].discard(line)
        self.save()

    def set_options(self, target: str, lines: Iterable[str]) -> None:
        if target not in SNAP_TARGETS:
            return
        wanted = {str(line) for line in lines if str(line) in SNAP_LINES}
        self.options[target] = wanted
        self.save()

    def is_on(self, target: str, line: str) -> bool:
        return line in self.options.get(target, ())


__all__ = [
    "SNAP_TARGETS", "SNAP_LINES", "LINE_AXIS", "TARGET_LABELS", "LINE_LABELS",
    "DRAGGED_X", "DRAGGED_Y", "SnapLine", "SnapMatch", "SnapResult",
    "default_options", "normalize_options", "rect_box", "lines_for_rect",
    "snap_rect", "SnapSettings", "SETTINGS_PREFIX", "DEFAULT_THRESHOLD",
    "MIN_THRESHOLD", "MAX_THRESHOLD",
]
