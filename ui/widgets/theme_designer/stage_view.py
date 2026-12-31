"""The Theme Designer Stage: the real display, with an editing layer on top.

The Stage shows exactly what the renderer paints — the same ``DisplayView``
page the operator preview and OBS use — and draws only editing aids over it:
a hairline outline per container, the selected container's accent ring and
nine points, and the tie ropes. None of it is a theme property: the overlay is
a separate QWidget and never writes to the document or the renderer.

Interaction is the canvas contract the workspace already had:
``selected(str)``, ``preview(str, rect)`` while the pointer is down and
``changed(str, rect)`` once on release. The workspace turns those into the
single ``ThemeDocument.set_container_rect`` write, so a drag is one undo step
and every position mode, tie and group rule keeps going through
``container_geometry.apply_rect``.

Mapping: the page scales the design canvas uniformly into its viewport
(``display.js`` ``_sizeStage``). Here the renderer widget is given a viewport
of exactly ``canvas * zoom`` design-independent pixels, so the page's scale
*is* the Stage's scale and the overlay cannot drift from the render.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Iterable, Optional

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QScrollArea, QSizePolicy, QVBoxLayout,
    QWidget,
)

from core import content_types
from core import theme_schema as schema
from core.constants import DESIGNER_STAGE_MIN_SCALE
from ui import tokens
from ui.app_theme import color as theme_color
from ui.theme_kit import (
    ChipSelect, ChoiceOption, ContainerBox, IconButton, NumberField, Switch,
)
from ui.theme_kit.base import font
from ui.widgets.theme_designer import container_geometry as geometry
from ui.widgets.theme_designer import snapping

_HANDLES = ("nw", "n", "ne", "e", "se", "s", "sw", "w")
_HANDLE_CURSORS = {
    "nw": Qt.CursorShape.SizeFDiagCursor,
    "se": Qt.CursorShape.SizeFDiagCursor,
    "ne": Qt.CursorShape.SizeBDiagCursor,
    "sw": Qt.CursorShape.SizeBDiagCursor,
    "n": Qt.CursorShape.SizeVerCursor,
    "s": Qt.CursorShape.SizeVerCursor,
    "e": Qt.CursorShape.SizeHorCursor,
    "w": Qt.CursorShape.SizeHorCursor,
}

#: Screen-pixel sizes for the nine points: a small visible dot with a larger
#: hit target, so they stay clickable when the canvas is zoomed far out.
_HIT_RADIUS = 8.0

#: Editing-aid colours. They never reach the display renderer. Alpha is
#: expressed out of 255: 60% grey passive, 70% cyan group, 100% on hover.
_PASSIVE = (138, 138, 138, 153)
_PASSIVE_HOVER = (138, 138, 138, 255)
_GROUP_PASSIVE = (34, 211, 238, 178)      # #22D3EE @ 70%
_GROUP_SELECTED = (34, 211, 238, 255)     # #22D3EE
_SELECTION = (139, 92, 246, 255)          # #8B5CF6
_ANCHOR_DOT = (196, 181, 253, 255)        # a lighter purple shade
_ROPE = (148, 163, 184, 120)
_ROPE_BRIGHT = (203, 213, 225, 210)
_ROPE_FAINT = (148, 163, 184, 55)
#: Snap guides: overlay only, never the preview render or the theme.
_SNAP_GUIDE = (236, 72, 153, 210)

_SELECTION_RING_PX = 1.5
_HANDLE_SIZE_PX = 8.0
_HANDLE_BORDER_PX = 1.5
_GRIP_DIAMETER_PX = 10.0
_ANCHOR_RADIUS = 3.0
#: A click under this screen travel is a click, not a drag.
_DRAG_THRESHOLD_PX = 3.0


@dataclass
class StageRope:
    """One tie rope: the two points it joins and the hover label it shows."""

    owner: str
    target: str
    start: QPointF
    end: QPointF
    label: str
    applied: bool = True


def _point(rect: dict, fractions: tuple[float, float]) -> QPointF:
    return QPointF(float(rect["x"]) + fractions[0] * float(rect["width"]),
                   float(rect["y"]) + fractions[1] * float(rect["height"]))


def canvas_end(edge: dict, canvas_w: float, canvas_h: float) -> QPointF:
    """Prompt Q2: the single source for a canvas-tied rope's canvas end.

    The end sits at the nine-point canvas point chosen in "Canvas point"
    (``edge.canvasPoint``; Prompt O, falling back to the legacy ``edge.edge``
    mapping) on the canvas rect ``(0,0,canvas_w,canvas_h)``. It is independent
    of the container's position/size, drags, resizes, canvas resize and zoom.
    Container-target ties use the target's chosen point instead (see
    ``_build_ropes``). Rope hover stays read-only.
    """
    canvas_rect = {"x": 0.0, "y": 0.0, "width": float(canvas_w),
                   "height": float(canvas_h)}
    try:
        canvas_point, _x, _y = geometry.edge_canvas_values(
            edge, (float(canvas_w), float(canvas_h)))
    except Exception:
        canvas_point = str(edge.get("canvasPoint") or "top_left")
    return _point(canvas_rect, geometry.fractions(canvas_point))


def _distance_text(edge: dict) -> str:
    value = edge.get("d")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        number = f"{float(value):g}"
    else:
        number = str(value if value is not None else 0)
    suffix = "%" if str(edge.get("unit") or "px") == "percent" else "px"
    return f"{number} {suffix}"


class _StageBackdrop(QWidget):
    """Placeholder renderer for headless builds: a black canvas."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background: black;")
        self.setSizePolicy(QSizePolicy.Policy.Ignored,
                           QSizePolicy.Policy.Ignored)


class StageSurface(QWidget):
    """Transparent editing layer over the real renderer.

    The widget is sized to the design canvas times zoom, so ``zoom`` is the
    only mapping factor: a design point ``(x, y)`` paints at ``(x·z, y·z)``.
    """

    selected = pyqtSignal(str)
    changed = pyqtSignal(str, object)
    preview = pyqtSignal(str, object)
    #: Position-only drag channel: (container id, dx, dy) in design pixels.
    #: A move can never carry a size because the payload is two floats.
    move_preview = pyqtSignal(str, float, float)
    moved = pyqtSignal(str, float, float)
    group_selected = pyqtSignal(str)
    group_changed = pyqtSignal(str, object)
    group_preview = pyqtSignal(str, object)
    # Prompt Q3: explicit double-click requests (single click unchanged).
    container_double_clicked = pyqtSignal(str)
    group_double_clicked = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._canvas_w = 1920.0
        self._canvas_h = 1080.0
        self._zoom = 0.3
        #: Global snap preferences (app settings, never the theme document).
        self.snap = snapping.SnapSettings(_DatabaseSnapStore())
        self._boxes: list[ContainerBox] = []
        self._containers: list[dict] = []
        self._errors: dict[str, str] = {}
        self._selected = ""
        self._groups: dict[str, dict] = {}
        self._selected_group = ""
        self._drilled = False
        self._ropes: list[StageRope] = []
        self._hover_rope: Optional[StageRope] = None
        self._hover_id = ""
        # Prompt Q6: hovered item (same `_select_at` hit-test as click).
        self._hover_item: Optional[tuple[str, str]] = None
        # Prompt Q6b
        self._last_hover_pos: Optional[QPointF] = None
        self._drag: Optional[dict[str, Any]] = None
        # Prompt Q1: coalesce to the latest mouse position once per display
        # frame, driven by the screen's real refresh rate. No fixed 60 Hz /
        # 16 ms cap.
        self._frame_timer = QTimer(self)
        self._frame_timer.setSingleShot(True)
        self._frame_timer.timeout.connect(self._flush_drag)
        self._pending_pos: Optional[QPointF] = None
        self._cycle: tuple[tuple[str, ...], QPointF, int] | None = None
        #: Alt is the temporary off switch for snapping, read from key events
        #: and mouse modifiers; guides and previews follow it at once.
        self._alt_held = False
        self._last_drag_pos: Optional[QPointF] = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)

    # ── controlled data ─────────────────────────────────────────────────────
    def is_gesture_active(self) -> bool:
        """True while the surface owns a drag or resize."""
        return self.surface.is_gesture_active()

    def set_canvas_size(self, width: float, height: float) -> None:
        self._canvas_w = max(1.0, float(width))
        self._canvas_h = max(1.0, float(height))
        self.updateGeometry()
        # Prompt Q2: rebuild ropes so the canvas end follows the new canvas
        # size, not the container.
        self._ropes = self._build_ropes()
        self.update()

    def set_zoom(self, zoom: float) -> None:
        self._zoom = max(0.01, float(zoom))
        self.update()

    def zoom(self) -> float:
        return self._zoom

    def set_scene(self, boxes: Iterable[Any], containers: Iterable[dict],
                  selected: str = "", errors: Optional[dict] = None,
                  groups: Optional[dict] = None) -> None:
        self._boxes = [ContainerBox.from_any(box) for box in boxes]
        self._containers = [c for c in containers or []
                            if isinstance(c, dict)]
        self._errors = dict(errors or {})
        self._selected = str(selected or "")
        if self._selected and not any(b.id == self._selected
                                      for b in self._boxes):
            self._selected = ""
        self._groups = dict(groups or {})
        if self._selected_group and self._selected_group not in self._groups:
            self._selected_group = ""
        self._ropes = self._build_ropes()
        self.update()

    def set_selected_group(self, trunk_id: str, *, emit: bool = False) -> None:
        value = str(trunk_id or "")
        if value and value not in self._groups:
            value = ""
        self._drilled = False
        if value == self._selected_group:
            return
        self._selected_group = value
        self.update()
        if emit and value:
            self.group_selected.emit(value)

    def selected_group(self) -> str:
        return self._selected_group

    def set_selected(self, box_id: str, *, emit: bool = False) -> None:
        value = str(box_id or "")
        # A selection from outside the Stage (strip, panel) is not the
        # double-click drill-down, so the next press on a group picks the
        # group again instead of dragging this container.
        self._drilled = False
        if value == self._selected:
            return
        self._selected = value
        self.update()
        if emit:
            self.selected.emit(value)

    def selected_id(self) -> str:
        return self._selected

    # ── compatibility with the old canvas surface ───────────────────────────
    def _box_rect(self, box: ContainerBox) -> QRectF:
        # One source: the resolved rect pushed by set_scene on every preview
        # frame. The drag's mouse-derived rect is never a second geometry.
        if box.fill:
            return QRectF(0, 0, self._canvas_w * self._zoom,
                          self._canvas_h * self._zoom)
        return QRectF(box.x * self._zoom, box.y * self._zoom,
                      box.width * self._zoom, box.height * self._zoom)

    def _design_point(self, position: QPointF) -> QPointF:
        return QPointF(position.x() / self._zoom,
                       position.y() / self._zoom)

    def _selected_box(self) -> Optional[ContainerBox]:
        for box in self._boxes:
            if box.id == self._selected:
                return box
        return None

    def _stack_at(self, position: QPointF) -> list[ContainerBox]:
        ordered = sorted(self._boxes, key=lambda b: (b.layer, b.id))
        inside = [b for b in ordered if self._box_rect(b).contains(position)]
        return list(reversed(inside))

    def _box_at(self, position: QPointF) -> Optional[ContainerBox]:
        stack = self._stack_at(position)
        return stack[0] if stack else None

    def _handle_rects(self, box: ContainerBox) -> dict[str, QRectF]:
        rect = self._box_rect(box)
        points = {
            "nw": QPointF(rect.left(), rect.top()),
            "n": QPointF(rect.center().x(), rect.top()),
            "ne": QPointF(rect.right(), rect.top()),
            "e": QPointF(rect.right(), rect.center().y()),
            "se": QPointF(rect.right(), rect.bottom()),
            "s": QPointF(rect.center().x(), rect.bottom()),
            "sw": QPointF(rect.left(), rect.bottom()),
            "w": QPointF(rect.left(), rect.center().y()),
        }
        r = _HIT_RADIUS
        return {name: QRectF(p.x() - r, p.y() - r, 2 * r, 2 * r)
                for name, p in self._handle_points(self._box_rect(box)).items()}

    # ── tie ropes ───────────────────────────────────────────────────────────
    def _rects(self) -> dict[str, dict]:
        return {box.id: {"x": box.x, "y": box.y, "width": box.width,
                         "height": box.height, "fill": box.fill}
                for box in self._boxes}

    def _group_box_for(self, trunk_id: str):
        """QRectF-like group padded box for a trunk (D3 rope ends)."""
        containers = self._containers
        canvas = self._canvas_w, self._canvas_h
        styles = getattr(self, "_groups", None) or {}
        layout = geometry.any_group_layout(containers, canvas, trunk_id,
                                           styles=styles)
        scene = self._rects()
        rect = geometry.group_rect_from_scene(
            scene, layout, trunk_id, use_scene=True,
            exclude=getattr(self, "_renderer_empty", None))
        if rect is None:
            return None
        return rect

    def _tie_end(self, edge: dict, rects: dict[str, dict],
                 start: QPointF) -> QPointF:
        """The far end of one tie rope.

        Container target: the target box's ``targetPoint``. Group target: the
        same nine points on the target group's padded box (D3), taken from the
        box the Stage draws so the rope ends on the visible boundary. Canvas
        target: the chosen canvas point (Prompt Q2). A dangling target
        collapses the rope to its start, as before.
        """
        target_id = str(edge.get("target") or schema.POSITION_TARGET_DEFAULT)
        if target_id == schema.POSITION_TARGET_DEFAULT:
            return canvas_end(edge, self._canvas_w, self._canvas_h)
        target = rects.get(target_id)
        if target is None:
            return start
        tx, ty = geometry.fractions(
            edge.get("targetPoint") or edge.get("anchor"))
        end_target = target
        if str(edge.get("targetKind") or "container") == "group":
            box = (self._groups.get(target_id) or {}).get("rect")
            if box is None:
                box = self._group_box_for(target_id)
            if box is not None:
                end_target = box
        return _point(end_target, (tx, ty))

    def _build_ropes(self) -> list[StageRope]:
        rects = self._rects()
        ropes: list[StageRope] = []
        for container in self._containers:
            cid = str(container.get("id", ""))
            rect = rects.get(cid)
            if rect is None:
                continue
            position = container.get("position")
            position = position if isinstance(position, dict) else {}
            tied = geometry.tie_edge(position)
            if tied is not None:
                target_id = str(tied.get("target"))
                ax, ay = geometry.fractions(tied.get("anchor"))
                # INTENDED: a group tie starts on the group boundary, the box
                # the operator sees and positions. The trunk rect is only the
                # stored handle; the panel converts its offsets (see
                # PropertyEditor._group_pin_delta). No handles are drawn on
                # the boundary, so it never suggests the group can resize.
                start_rect = rect
                group = self._groups.get(cid)
                if isinstance(group, dict) \
                        and isinstance(group.get("rect"), dict):
                    start_rect = group["rect"]
                start = _point(start_rect, (ax, ay))
                reason = self._errors.get(cid)
                axis = str(tied.get("axis") or "x")
                label = (reason_label(reason) if reason else
                         f"{axis} · d {_distance_text(tied)}")
                ropes.append(StageRope(
                    owner=cid, target=target_id, start=start,
                    end=self._tie_end(tied, rects, start),
                    label=label, applied=reason is None))
                continue
            edge = position.get("edge") if isinstance(position.get("edge"),
                                                       dict) else None
            if str(position.get("mode") or "canvas") != "edge" or not edge:
                continue
            if str(edge.get("target") or schema.POSITION_TARGET_DEFAULT) \
                    != schema.POSITION_TARGET_DEFAULT:
                continue
            ax, ay = geometry.fractions(edge.get("anchor"))
            start = _point(rect, (ax, ay))
            pinned = str(edge.get("edge") or "left")
            # Prompt Q2: the canvas end is the chosen canvas point, fixed on
            # the canvas. It never projects the container's pinned point onto
            # a canvas edge, and it does not move with the container.
            end = canvas_end(edge, self._canvas_w, self._canvas_h)
            ropes.append(StageRope(
                owner=cid, target=schema.POSITION_TARGET_DEFAULT,
                start=start, end=end,
                label=f"{pinned} · d {_distance_text(edge)}"))
        return ropes

    def ropes(self) -> list[StageRope]:
        return list(self._ropes)

    def _rope_points(self, rope: StageRope) -> tuple[QPointF, QPointF, float]:
        """Screen start, screen end and the quadratic control point."""
        start = QPointF(rope.start.x() * self._zoom,
                        rope.start.y() * self._zoom)
        end = QPointF(rope.end.x() * self._zoom,
                      rope.end.y() * self._zoom)
        distance = math.hypot(end.x() - start.x(), end.y() - start.y())
        sag = 0.0 if distance < 6 else min(34.0, distance * 0.22)
        control = QPointF((start.x() + end.x()) / 2.0,
                          (start.y() + end.y()) / 2.0 + sag)
        return start, end, distance

    def _sample(self, start: QPointF, control: QPointF, end: QPointF,
                steps: int = 26) -> list[QPointF]:
        points = []
        for index in range(steps + 1):
            t = index / steps
            inv = 1.0 - t
            points.append(QPointF(
                inv * inv * start.x() + 2 * inv * t * control.x()
                + t * t * end.x(),
                inv * inv * start.y() + 2 * inv * t * control.y()
                + t * t * end.y()))
        return points

    def _rope_at(self, position: QPointF) -> Optional[StageRope]:
        best: Optional[StageRope] = None
        best_distance = 6.0
        for rope in self._ropes:
            start, end, _distance = self._rope_points(rope)
            if _distance < 2.0:
                candidates = [start]
            else:
                control = QPointF((start.x() + end.x()) / 2.0,
                                  (start.y() + end.y()) / 2.0
                                  + min(34.0, _distance * 0.22))
                candidates = self._sample(start, control, end)
            for point in candidates:
                gap = math.hypot(point.x() - position.x(),
                                 point.y() - position.y())
                if gap < best_distance:
                    best_distance = gap
                    best = rope
        return best

    # ── painting ────────────────────────────────────────────────────────────
    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        # Prompt Q6/Q6b: VIEWING mode paints ZERO marker pixels; hover or
        # editing shows markers. Stage overlay only, never display renderer.
        editing = bool(self._selected or self._selected_group
                       or self._drag is not None)
        hover = self._hover_item or (
            (("container", self._hover_id) if self._hover_id else None))
        if not editing and not hover and self._hover_rope is None:
            painter.end()
            return
        self._paint_outlines(painter)
        self._paint_groups(painter)
        self._paint_ropes(painter)
        self._paint_snap_guides(painter)
        if self._selected_group:
            self._paint_group_selection(painter, self._selected_group)
        else:
            selected = self._selected_box()
            if selected is not None:
                self._paint_selection(painter, selected)
        if self._hover_rope is not None:
            self._paint_rope_label(painter, self._hover_rope)
        painter.end()

    # ── groups (editing aid only) ───────────────────────────────────────────
    def _group_design_rect(self, trunk: str) -> Optional[QRectF]:
        group = self._groups.get(str(trunk))
        if not isinstance(group, dict):
            return None
        rect = group.get("rect")
        if not isinstance(rect, dict):
            return None
        return QRectF(float(rect["x"]), float(rect["y"]),
                      float(rect["width"]), float(rect["height"]))

    def _group_rect(self, trunk: str) -> Optional[QRectF]:
        rect = self._group_design_rect(trunk)
        if rect is None:
            return None
        return QRectF(rect.x() * self._zoom, rect.y() * self._zoom,
                      rect.width() * self._zoom, rect.height() * self._zoom)

    def _groups_at(self, position: QPointF) -> list[str]:
        found = []
        for trunk in self._groups:
            rect = self._group_rect(trunk)
            if rect is not None and rect.contains(position):
                found.append(trunk)
        # Outermost first: the biggest box a click lands in.
        found.sort(key=lambda t: (self._group_rect(t) or QRectF()).width()
                   * (self._group_rect(t) or QRectF()).height(), reverse=True)
        return found

    def _paint_groups(self, painter: QPainter) -> None:
        scope = self._paint_scope()
        for trunk in self._groups:
            if scope is not None and trunk not in scope:
                continue
            if trunk == self._selected_group:
                continue
            rect = self._group_rect(trunk)
            if rect is None:
                continue
            colour = (_GROUP_SELECTED if trunk == self._hover_id
                      else _GROUP_PASSIVE)
            pen = QPen(QColor(*colour), 1.0)
            pen.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            # Half-pixel inset keeps a 1 px screen line on one pixel row.
            painter.drawRect(rect.adjusted(0.5, 0.5, -0.5, -0.5))

    def _paint_group_selection(self, painter: QPainter, trunk: str) -> None:
        rect = self._group_rect(trunk)
        if rect is None:
            return
        accent = QColor(*_GROUP_SELECTED)
        painter.setPen(QPen(accent, _SELECTION_RING_PX))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(rect.adjusted(_SELECTION_RING_PX / 2,
                                       _SELECTION_RING_PX / 2,
                                       -_SELECTION_RING_PX / 2,
                                       -_SELECTION_RING_PX / 2))
        # A 10 px move grip is the only handle a group has.
        radius = _GRIP_DIAMETER_PX / 2.0
        centre = rect.center()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(accent)
        painter.drawEllipse(centre, radius, radius)
        anchor = str((self._groups.get(trunk) or {}).get("anchor") or "")
        if anchor in geometry.FRACTIONS:
            self._paint_anchor(painter, rect, anchor, accent)

    @staticmethod
    def _group_grip_rect(rect: QRectF) -> QRectF:
        r = _GRIP_DIAMETER_PX / 2.0
        centre = rect.center()
        return QRectF(centre.x() - r, centre.y() - r, 2 * r, 2 * r)

    @staticmethod
    def _paint_anchor(painter: QPainter, rect: QRectF, name: str,
                      colour: QColor) -> None:
        ax, ay = geometry.fractions(name)
        point = QPointF(rect.left() + ax * rect.width(),
                        rect.top() + ay * rect.height())
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(colour)
        painter.drawEllipse(point, _ANCHOR_RADIUS, _ANCHOR_RADIUS)

    def _group_axis(self, trunk: str) -> str:
        group = self._groups.get(str(trunk)) or {}
        return str(group.get("axis") or "")

    def _paint_scope(self):
        """Q6b: None in editing (paint all); in viewing only hovered keys."""
        if self._selected or self._selected_group or self._drag is not None:
            return None
        scope = set()
        if self._hover_item:  # exactly the item a click would select
            scope.add(self._hover_item[1])
        return scope

    def _paint_outlines(self, painter: QPainter) -> None:
        scope = self._paint_scope()
        for box in sorted(self._boxes, key=lambda b: (b.layer, b.id)):
            if scope is not None and box.id not in scope:
                continue
            if box.id == self._selected or not box.visible:
                continue
            rect = self._box_rect(box)
            if rect.width() < 1 or rect.height() < 1:
                continue
            colour = (_PASSIVE_HOVER if box.id == self._hover_id
                      else _PASSIVE)
            painter.setPen(QPen(QColor(*colour), 1.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(rect.adjusted(0.5, 0.5, -0.5, -0.5))

    def _is_empty(self, box_id: str) -> bool:
        """True for a box-only type (none): a painted pad, not missing content."""
        for container in self._containers:
            if str(container.get("id", "")) == box_id:
                return content_types.get_or_none(
                    container.get("type")).box_only
        return False

    def _paint_ropes(self, painter: QPainter) -> None:
        scope = self._paint_scope()
        for rope in self._ropes:
            if scope is not None and rope.owner not in scope \
                    and rope.target not in scope:
                continue
            selected = self._selected in (rope.owner, rope.target)
            colour = QColor(*(_ROPE_BRIGHT if selected else
                              _ROPE if rope.applied else _ROPE_FAINT))
            width = 1.6 if selected else 1.0
            start, end, distance = self._rope_points(rope)
            if distance < 2.0:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(colour)
                painter.drawEllipse(start, 2.4, 2.4)
                painter.drawEllipse(end, 2.4, 2.4)
                continue
            midpoint_y = ((start.y() + end.y()) / 2.0
                          + min(34.0, distance * 0.22))
            control = QPointF((start.x() + end.x()) / 2.0, midpoint_y)
            pen = QPen(colour, width)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            if not rope.applied:
                pen.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            points = self._sample(start, control, end)
            for first, second in zip(points, points[1:]):
                painter.drawLine(first, second)
            painter.setPen(QPen(colour, 1.0))
            painter.setBrush(colour)
            painter.drawEllipse(start, 2.4, 2.4)
            painter.drawEllipse(end, 2.4, 2.4)

    def _paint_snap_guides(self, painter: QPainter) -> None:
        """Thin guide on every matched target line, only while it matches.

        Overlay only: nothing here reaches the renderer, the preview or the
        theme. The span is the union of the dragged box and the target box, so
        the line joins the two things it aligns.
        """
        drag = self._drag
        if drag is None or not self._snap_active():
            return
        matches = drag.get("snap_matches") or ()
        live = drag.get("live")
        if not matches or not isinstance(live, QRectF):
            return
        zoom = float(self._zoom)
        pen = QPen(QColor(*_SNAP_GUIDE), 1.0)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for match in matches:
            tx, ty, tw, th = (float(v) for v in match.rect)
            if match.axis == "x":
                x = float(match.value) * zoom
                top = min(live.top(), ty) * zoom
                bottom = max(live.bottom(), ty + th) * zoom
                painter.drawLine(QPointF(x, top), QPointF(x, bottom))
            else:
                y = float(match.value) * zoom
                left = min(live.left(), tx) * zoom
                right = max(live.right(), tx + tw) * zoom
                painter.drawLine(QPointF(left, y), QPointF(right, y))

    def _paint_selection(self, painter: QPainter, box: ContainerBox) -> None:
        rect = self._box_rect(box)
        accent = QColor(*_SELECTION)
        painter.setPen(QPen(accent, _SELECTION_RING_PX))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        half = _SELECTION_RING_PX / 2.0
        painter.drawRect(rect.adjusted(half, half, -half, -half))

        # Square 8 px handles on a 16 px hit square. When the box is smaller
        # than three handle widths the four edge midpoints are hidden: there
        # is no room for them without covering the corners or the grip.
        points = dict(self._handle_points(rect))
        if min(rect.width(), rect.height()) < _HANDLE_SIZE_PX * 3:
            points = {name: point for name, point in points.items()
                      if name in ("nw", "ne", "se", "sw")}
        size = _HANDLE_SIZE_PX
        for _name, point in points.items():
            handle = QRectF(point.x() - size / 2, point.y() - size / 2,
                            size, size)
            painter.setPen(QPen(accent, _HANDLE_BORDER_PX))
            painter.setBrush(Qt.GlobalColor.white)
            painter.drawRect(handle)
        # Centre move grip: a 10 px purple circle.
        centre = rect.center()
        radius = _GRIP_DIAMETER_PX / 2.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(accent)
        painter.drawEllipse(centre, radius, radius)
        anchor = self._anchor_point(box)
        if anchor in geometry.FRACTIONS:
            self._paint_anchor(painter, rect, anchor,
                               QColor(*_ANCHOR_DOT))

    @staticmethod
    def _handle_points(rect: QRectF) -> dict[str, QPointF]:
        return {
            "nw": QPointF(rect.left(), rect.top()),
            "n": QPointF(rect.center().x(), rect.top()),
            "ne": QPointF(rect.right(), rect.top()),
            "e": QPointF(rect.right(), rect.center().y()),
            "se": QPointF(rect.right(), rect.bottom()),
            "s": QPointF(rect.center().x(), rect.bottom()),
            "sw": QPointF(rect.left(), rect.bottom()),
            "w": QPointF(rect.left(), rect.center().y()),
        }

    def _anchor_point(self, box: ContainerBox) -> Optional[str]:
        """Which of the nine points is the container's current anchor."""
        names = {"top_left": "nw", "top": "n", "top_right": "ne",
                 "left": "w", "center": "center", "right": "e",
                 "bottom_left": "sw", "bottom": "s", "bottom_right": "se"}
        for container in self._containers:
            if str(container.get("id", "")) != box.id:
                continue
            position = container.get("position")
            position = position if isinstance(position, dict) else {}
            model = geometry.position_model(position)
            if model is not None:
                canvas = model.get("canvas") if isinstance(
                    model.get("canvas"), dict) else {}
                edge = model.get("edge") if isinstance(
                    model.get("edge"), dict) else {}
                anchor = (edge.get("anchor")
                          if str(model.get("mode") or "canvas") == "edge"
                          else canvas.get("anchor")) or "top_left"
            else:
                anchor = geometry._anchor(container)
            return names.get(str(anchor))
        return None

    def _paint_rope_label(self, painter: QPainter, rope: StageRope) -> None:
        start, end, _distance = self._rope_points(rope)
        label = rope.label
        label_font = QFont()
        label_font.setPixelSize(10)
        label_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(label_font)
        metrics = QFontMetrics(label_font)
        width = metrics.horizontalAdvance(label) + 12
        height = 18
        x = (start.x() + end.x()) / 2.0 - width / 2.0
        y = (start.y() + end.y()) / 2.0 - height / 2.0
        x = max(2.0, min(x, self.width() - width - 2.0))
        y = max(2.0, min(y, self.height() - height - 2.0))
        chip = QRectF(x, y, width, height)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(tokens.BG_POPOVER))
        painter.drawRoundedRect(chip, 4, 4)
        painter.setFont(label_font)
        painter.setPen(QColor(tokens.TEXT_PRIMARY))
        painter.drawText(chip, int(Qt.AlignmentFlag.AlignCenter), label)

    # ── interaction ─────────────────────────────────────────────────────────
    def hit_item(self, position: QPointF, level_hint=None):
        """Prompt Q6b: pure hit-test. No side effects.

        Returns ``("group", trunk_id)``, ``("container", id)`` or ``None``.
        Same geometry as `press_target`. Outermost group under cursor wins;
        empty space inside a group box counts as that group; a container not
        in any group -> ``("container", id)``. Never touches `_cycle`,
        `_selected`, `_selected_group`, `_drilled`, never emits.
        ``level_hint`` may force ``"container"`` / ``"group"``.
        """
        point = QPointF(position)
        groups = self._groups_at(point)
        box = self._box_at(point)
        container = box if (box is not None and not box.fill) else None
        if level_hint == "container":
            return ("container", container.id) if container is not None else None
        if level_hint == "group":
            return ("group", groups[0]) if groups else None
        if groups:
            return ("group", groups[0])
        if container is not None:
            return ("container", container.id)
        return None

    def is_gesture_active(self) -> bool:
        """True while a drag or resize owns the pointer."""
        return self._drag is not None

    def press_target(self, position: QPointF) -> Optional[str]:
        """Prompt Q5: single decision for what a press will start.

        Returns ``"container"``, ``"group"``, ``"handle"`` or ``None``.
        `mousePressEvent` and the cursor code both call this. Move cursor is
        shown only for ``"container"`` / ``"group"``.
        """
        # group editing mode owns the pointer inside its box
        if self._selected_group:
            group_rect = self._group_rect(self._selected_group)
            if group_rect is not None and group_rect.contains(position):
                return "group"
        selected = self._selected_box()
        if selected is not None and not selected.fill and not self._selected_group:
            for _handle, rect in self._handle_rects(selected).items():
                if rect.contains(position):
                    return "handle"
            if self._drilled and self._box_rect(selected).contains(position):
                return "container"
        point = QPointF(position)
        if not self._selected_group:
            hit = self._box_at(point)
            if hit is not None and hit.id == self._selected and not hit.fill:
                return "container"
        if self._groups_at(point):
            return "group"
        hit = self._box_at(point)
        if hit is not None and not hit.fill:
            return "container"
        return None

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        self._alt_held = bool(
            event.modifiers() & Qt.KeyboardModifier.AltModifier)
        position = event.position()
        # A selected group owns the pointer anywhere inside its box: no resize
        # handles, only the move grip (and dragging the box itself).
        if self._selected_group:
            group_rect = self._group_rect(self._selected_group)
            if group_rect is not None and group_rect.contains(position):
                self._begin_group_drag(self._selected_group, position)
                event.accept()
                return
        selected = self._selected_box()
        if selected is not None and not selected.fill and \
                not self._selected_group:
            for handle, rect in self._handle_rects(selected).items():
                if rect.contains(position):
                    self._begin_drag(selected, "resize", handle, position)
                    event.accept()
                    return
            # A container picked by double-click inside a group keeps its
            # normal drag; the group still owns a plain press anywhere else.
            if self._drilled and self._box_rect(selected).contains(position):
                self._begin_drag(selected, "move", "", position)
                event.accept()
                return
        # Prompt Q5 (step 3): in container editing mode, a press on the
        # SELECTED container starts a container move, never `_begin_group_drag`.
        if not self._selected_group:
            hit = self._box_at(position)
            # Q5b routing only shadows `if groups`; a lone (non-grouped)
            # container still goes through `_select_at` so click-cycling works.
            if hit is not None and hit.id == self._selected and not hit.fill \
                    and self._groups_at(position):
                self._begin_drag(hit, "move", "", position)
                event.accept()
                return
        groups = self._groups_at(position)
        if groups:
            trunk = groups[0]
            if trunk != self._selected_group:
                self._selected_group = trunk
                self._drilled = False
                self.group_selected.emit(trunk)
                self.update()
            self._begin_group_drag(trunk, position)
            event.accept()
            return
        if self._selected_group:
            self._selected_group = ""
            self._drilled = False
            self.update()
        box = self._select_at(position)
        if box is None:
            # Q6b rule 8: click on empty canvas returns to viewing mode.
            self._hover_item = None; self._hover_id = ""; self._hover_rope = None
            if self._selected_group:
                self._selected_group = ""; self._drilled = False
                self.group_selected.emit("")
            self.set_selected("", emit=True)
            event.accept()
            return
        if box.id != self._selected:
            self.set_selected(box.id, emit=True)
        if box.fill:
            event.accept()
            return
        self._begin_drag(box, "move", "", position)
        event.accept()

    def mouseDoubleClickEvent(self, event) -> None:
        """Drill one level in: outermost group → inner group → container."""
        if event.button() != Qt.MouseButton.LeftButton:
            return
        position = event.position()
        groups = self._groups_at(position)
        if self._selected_group:
            current = self._group_rect(self._selected_group)
            # Q6b rule 5: double click on any other group (not an ancestor
            # of the current one) goes straight to editing that group.
            for trunk in groups:
                if trunk == self._selected_group:
                    continue
                other = self._group_rect(trunk)
                if current is not None and other is not None \
                        and other.contains(current):
                    continue  # ancestor; not "another" group to dive into
                self._selected_group = trunk
                self.group_selected.emit(trunk)
                self.group_double_clicked.emit(trunk)
                self.update(); event.accept(); return
            inner = []
            for trunk in groups:
                if trunk == self._selected_group:
                    continue
                rect = self._group_rect(trunk)
                if current is not None and rect is not None \
                        and current.contains(rect):
                    inner.append(trunk)
            if inner:
                inner.sort(key=lambda t: (self._group_rect(t) or QRectF())
                           .width() * (self._group_rect(t) or QRectF())
                           .height(), reverse=True)
                self._selected_group = inner[0]
                self.group_selected.emit(inner[0])
                self.group_double_clicked.emit(inner[0])
                self.update()
                event.accept()
                return
        box = self._box_at(position)
        self._selected_group = ""
        if box is not None:
            if box.id != self._selected:
                self.set_selected(box.id, emit=True)
            self._drilled = True
            # Prompt Q3: exact branch/container id, not trunk, not group.
            self.container_double_clicked.emit(box.id)
        else:
            # No container under the cursor: a double click on the group
            # itself selects that exact group (not a branch).
            trunk = self._selected_group or (groups[0] if groups else "")
            if trunk:
                self._selected_group = trunk
                self.group_selected.emit(trunk)
                self.group_double_clicked.emit(trunk)
            else:
                self.update()
        event.accept()

    def _group_drag_rect(self, trunk: str) -> Optional[QRectF]:
        """The press-time snapshot a group drag starts from: the nominal
        (stored-geometry) group rect when the workspace supplied one,
        else the painted design rect. Painting and hit-testing keep
        using _group_design_rect; only the drag reads nominal."""
        group = self._groups.get(str(trunk))
        if isinstance(group, dict):
            rect = group.get("rect_nominal")
            if isinstance(rect, dict):
                return QRectF(float(rect["x"]), float(rect["y"]),
                              float(rect["width"]), float(rect["height"]))
        return self._group_design_rect(trunk)

    def _begin_group_drag(self, trunk: str, position: QPointF) -> None:
        rect = self._group_drag_rect(trunk)
        if rect is None:
            return
        group = self._groups.get(trunk) or {}
        members = {str(member) for member in group.get("members") or ()}
        members.add(str(trunk))
        self._drag = {
            "kind": "group",
            "id": str(trunk),
            "mode": "group",
            "handle": "",
            "start": self._design_point(position),
            "start_screen": QPointF(position),
            "rect": QRectF(rect),
            "live": QRectF(rect),
            "changed": False,
            # PERF: candidates once per drag, never per mouse move. The
            # dragged members and the group's own boundary cannot be targets.
            "snap_lines": self._snap_lines(
                exclude_containers=members, exclude_groups=(str(trunk),)),
        }
        self.update()

    def _select_at(self, position: QPointF) -> Optional[ContainerBox]:
        stack = self._stack_at(position)
        if not stack:
            return None
        ids = tuple(box.id for box in stack)
        cycle = self._cycle
        same = (cycle is not None and cycle[0] == ids
                and abs(cycle[1].x() - position.x()) < 4
                and abs(cycle[1].y() - position.y()) < 4)
        index = (cycle[2] + 1) % len(stack) if same else 0
        self._cycle = (ids, QPointF(position), index)
        return stack[index]

    def _begin_drag(self, box: ContainerBox, mode: str, handle: str,
                    position: QPointF) -> None:
        # INVARIANT: the drag origin is the fresh nominal snapshot from
        # the document scene, never the painted (grown) rect the
        # overlay shows. Only the pointer movement is applied to it.
        origin = QRectF(*box.nominal) if getattr(box, "nominal", None) \
            else QRectF(box.x, box.y, box.width, box.height)
        self._drag = {
            "id": box.id,
            "mode": mode,
            "handle": handle,
            "start": self._design_point(position),
            "start_screen": QPointF(position),
            "rect": QRectF(origin),
            "live": QRectF(origin),
            "changed": False,
            # PERF: candidates once per drag, never per mouse move. The
            # dragged box itself is never a target.
            "snap_lines": self._snap_lines(exclude_containers=(box.id,)),
        }
        self.update()

    def mouseMoveEvent(self, event) -> None:
        position = event.position()
        if self._drag is None:
            rope = self._rope_at(position)
            if rope is not self._hover_rope:
                self._hover_rope = rope
                self.update()
            # Hover rule: a container under the pointer wins; only when no
            # container is under it does the enclosing group get hover.
            box = self._box_at(position)
            hover_id = box.id if box is not None else ""
            if not hover_id:
                groups = self._groups_at(position)
                hover_id = groups[0] if groups else ""
            if hover_id != self._hover_id:
                self._hover_id = hover_id
                self.update()
            # Q6b: hover uses hit_item; repaint only when result changes.
            item = self.hit_item(position)
            self._last_hover_pos = QPointF(position)
            if item != self._hover_item:
                self._hover_item = item
                self.update()
            selected = self._selected_box()
            cursor = Qt.CursorShape.ArrowCursor
            # Prompt Q5: move cursor exactly when `press_target` returns
            # container/group; resize handles keep their own cursor.
            target = self.press_target(position)
            if not self._selected_group and selected is not None \
                    and not selected.fill:
                for handle, rect in self._handle_rects(selected).items():
                    if rect.contains(position):
                        cursor = _HANDLE_CURSORS[handle]
                        break
            if cursor == Qt.CursorShape.ArrowCursor:
                if target in ("container", "group"):
                    cursor = Qt.CursorShape.SizeAllCursor
            self.setCursor(cursor)
            return
        self._alt_held = bool(
            event.modifiers() & Qt.KeyboardModifier.AltModifier)
        self._pending_pos = QPointF(position)
        self._schedule_frame()
        event.accept()

    def leaveEvent(self, event) -> None:
        # Q6b rule 9: mouse leave clears hover markers at once, repaint once.
        changed = (self._hover_item is not None or bool(self._hover_id)
                   or self._hover_rope is not None)
        self._hover_item = None
        self._hover_id = ""
        self._hover_rope = None
        if changed:
            self.update()
        super().leaveEvent(event)

    def _constraints(self, box_id: str) -> tuple[float, float, float, float]:
        for container in self._containers:
            if str(container.get("id", "")) != box_id:
                continue
            high_w = geometry.resolve_length(container.get("max_width"),
                                             self._canvas_w, self._canvas_w)
            high_h = geometry.resolve_length(container.get("max_height"),
                                             self._canvas_h, self._canvas_h)
            low_w = 1.0
            low_h = 1.0
            return low_w, low_h, max(high_w, low_w), max(high_h, low_h)
        return 1.0, 1.0, self._canvas_w, self._canvas_h

    def _drag_axis(self, box_id: str) -> str:
        """Prompt P: no axis lock. A drag always moves X and Y together.

        Editing X/Y only ever rewrites offsets; My point, Target point,
        Align and the tie target never move. `_group_axis` still applies to
        group drags, which is a separate path.
        """
        return ""

    def _frame_interval_ms(self) -> int:
        screen = self.screen()
        rate = 60.0
        if screen is not None:
            try:
                rate = float(screen.refreshRate()) or 60.0
            except Exception:
                rate = 60.0
        return max(1, int(round(1000.0 / rate)))

    def _schedule_frame(self) -> None:
        if not self._frame_timer.isActive():
            self._frame_timer.start(self._frame_interval_ms())

    def _flush_drag(self) -> None:
        pos = self._pending_pos
        self._pending_pos = None
        if pos is not None and self._drag is not None:
            self._update_drag(pos)

    def _pinned_fractions(self, box_id: str) -> tuple[float, float]:
        for container in self._containers:
            if str(container.get("id", "")) == box_id:
                return geometry.pinned_fractions(container)
        return (0.0, 0.0)

    # ── snapping ────────────────────────────────────────────────────────────
    def _snap_active(self) -> bool:
        """The master switch, with Alt as the temporary off switch."""
        return bool(self.snap.enabled) and not self._alt_held

    def _snap_threshold(self) -> float:
        """Design px for the screen-px threshold: the same feel at any zoom."""
        return max(0.0, float(self.snap.threshold)
                   / max(float(self._zoom), 0.01))

    def _snap_lines(self, *, exclude_containers=(), exclude_groups=()) -> list:
        """Candidate target lines, collected once at the start of a drag.

        Excludes the dragged object, invisible containers, and (for a group
        drag) the group's own members and boundary. A container may snap to
        the boundary of the group it belongs to: that is a normal alignment.
        A full-canvas fill box is skipped: its lines are the canvas lines.
        """
        lines = snapping.lines_for_rect(
            {"x": 0.0, "y": 0.0, "width": self._canvas_w,
             "height": self._canvas_h}, "canvas")
        excluded = set(exclude_containers or ())
        for box in self._boxes:
            if box.id in excluded or not box.visible or box.fill:
                continue
            # Snap targets live in the same nominal space as the drag
            # origin, so a grown neighbour cannot pull the drag by its
            # growth amount.
            if getattr(box, "nominal", None):
                nx, ny, nw, nh = box.nominal
            else:
                nx, ny, nw, nh = box.x, box.y, box.width, box.height
            lines.extend(snapping.lines_for_rect(
                {"x": nx, "y": ny, "width": nw,
                 "height": nh}, "containers"))
        for trunk, group in self._groups.items():
            if trunk in set(exclude_groups or ()):
                continue
            rect = group.get("rect") if isinstance(group, dict) else None
            if isinstance(group, dict) and isinstance(
                    group.get("rect_nominal"), dict):
                rect = group["rect_nominal"]
            if not isinstance(rect, dict) or not group.get("visible", True):
                continue
            lines.extend(snapping.lines_for_rect(rect, "groups"))
        return lines

    def _apply_snap(self, rect: QRectF, drag: dict
                    ) -> tuple[QRectF, tuple]:
        """The magnet: adjust the origin, never the size, per axis."""
        if not self._snap_active():
            return QRectF(rect), ()
        result = snapping.snap_rect(
            {"x": rect.x(), "y": rect.y(), "width": rect.width(),
             "height": rect.height()}, self.snap.options,
            self._snap_threshold(), drag.get("snap_lines") or ())
        return (QRectF(result.x, result.y, rect.width(), rect.height()),
                result.matches)

    @staticmethod
    def _matches_still_true(rect: QRectF, matches: tuple) -> tuple:
        """Drop a guide the canvas clamp or the size clamp has invalidated."""
        kept = []
        for match in matches:
            if match.axis == "x":
                fraction = {"left": 0.0, "horizontal_center": 0.5,
                            "right": 1.0}.get(match.dragged, 0.0)
                pos = rect.x() + fraction * rect.width()
            else:
                fraction = {"top": 0.0, "vertical_center": 0.5,
                            "bottom": 1.0}.get(match.dragged, 0.0)
                pos = rect.y() + fraction * rect.height()
            if abs(pos - float(match.value)) <= 0.01:
                kept.append(match)
        return tuple(kept)

    def _snap_edge_move(self, origin: QRectF, axis: str, handle: str,
                        move: float, lines) -> tuple[float, Optional[object]]:
        """Snap the edge a boundary handle moves, as a pointer-delta fix.

        The edge position is linear in the pointer delta, so the magnet is
        applied to `move` before `resize_with_pin`: the pin rules (and the
        min/max clamp) still decide the final rect. The opposite edge is
        whatever the pin rules make it.
        """
        # Every pin rule moves the dragged edge by exactly the pointer
        # delta (rule 1, 2 and the centre rule), so the edge is linear in
        # `move` and a snap is a plain correction of `move`.
        edge = None
        if axis == "x":
            if "w" in handle:
                edge = origin.left() + move
            elif "e" in handle:
                edge = origin.right() + move
        else:
            if "n" in handle:
                edge = origin.top() + move
            elif "s" in handle:
                edge = origin.bottom() + move
        if edge is None:
            return move, None
        threshold = self._snap_threshold()
        best = None
        for line in lines:
            if line.axis != axis:
                continue
            if line.line not in self.snap.options.get(line.target, ()):
                continue
            delta = float(line.value) - edge
            if abs(delta) > threshold:
                continue
            key = (abs(delta),
                   snapping.SNAP_TARGETS.index(line.target)
                   if line.target in snapping.SNAP_TARGETS else 99,
                   snapping.SNAP_LINES.index(line.line)
                   if line.line in snapping.SNAP_LINES else 99)
            if best is None or key < best[0]:
                best = (key, delta, line)
        if best is None:
            return move, None
        _key, delta, line = best
        if axis == "x":
            dragged = "left" if "w" in handle else "right"
        else:
            dragged = "top" if "n" in handle else "bottom"
        match = snapping.SnapMatch(
            axis=axis, dragged=dragged, target=line.target, line=line.line,
            value=float(line.value), delta=delta, rect=line.rect)
        return move + delta, match

    def _refresh_drag_snap(self) -> None:
        """Alt changed mid-drag: re-solve the last position at once."""
        if self._drag is None or self._last_drag_pos is None:
            self.update()
            return
        self._update_drag(self._last_drag_pos)

    def _update_drag(self, position: QPointF) -> None:
        drag = self._drag
        if drag is None:
            return
        self._last_drag_pos = QPointF(position)
        origin_screen = drag.get("start_screen")
        if origin_screen is not None \
                and (QPointF(position) - origin_screen).manhattanLength() \
                < _DRAG_THRESHOLD_PX:
            # Below the press threshold the drag is exactly at its
            # snapshot. Returning here after a real move must UNDO the
            # in-flight delta, never freeze it: a release at the press
            # point commits nothing, however far the pointer travelled.
            if drag.get("_past_threshold"):
                origin: QRectF = drag["rect"]
                drag["live"] = QRectF(origin)
                drag["changed"] = False
                drag.pop("delta", None)
                drag["_past_threshold"] = False
                if drag.get("kind") == "group":
                    self.group_preview.emit(drag["id"], {"dx": 0.0, "dy": 0.0})
                elif drag["mode"] == "move":
                    self.move_preview.emit(drag["id"], 0.0, 0.0)
                else:
                    self.preview.emit(drag["id"], {
                        "x": origin.x(), "y": origin.y(),
                        "width": origin.width(), "height": origin.height()})
                self.update()
            return
        drag["_past_threshold"] = True
        point = self._design_point(position)
        start = drag["start"]
        origin: QRectF = drag["rect"]
        dx = point.x() - start.x()
        dy = point.y() - start.y()
        if drag.get("kind") == "group":
            # Prompt Q5: no axis lock; groups move in X and Y together.
            rect = QRectF(origin)
            rect.translate(dx, dy)
            # INTENDED: the magnet adjusts the group origin before the clamp,
            # so the group preview and the commit both carry the snapped delta.
            rect, matches = self._apply_snap(rect, drag)
            rect = self._clamp_position(rect)
            drag["snap_matches"] = self._matches_still_true(rect, matches)
            drag["live"] = rect
            drag["changed"] = (
                round(rect.x()) != round(origin.x())
                or round(rect.y()) != round(origin.y()))
            # The delta from the press, not the absolute rect: the workspace
            # translates the trunk and must not re-derive the origin from
            # painted rects that move while the drag paints.
            self.group_preview.emit(drag["id"], {
                "dx": rect.x() - origin.x(), "dy": rect.y() - origin.y()})
            self.update()
            return
        if drag["mode"] == "move":
            axis = self._drag_axis(drag["id"])
            if axis == "x":
                dy = 0.0
            elif axis == "y":
                dx = 0.0
            rect = QRectF(origin)
            rect.translate(dx, dy)
            rect, matches = self._apply_snap(rect, drag)
            rect = self._clamp_position(rect)
            drag["snap_matches"] = self._matches_still_true(rect, matches)
            drag["live"] = rect
            # The move channel carries deltas only: two floats, no rect, so a
            # size cannot ride along into the document write.
            drag["delta"] = (rect.x() - origin.x(), rect.y() - origin.y())
            drag["changed"] = (
                round(rect.x()) != round(origin.x())
                or round(rect.y()) != round(origin.y()))
            self.move_preview.emit(drag["id"], *drag["delta"])
            self.update()
            return
        low_w, low_h, high_w, high_h = self._constraints(drag["id"])
        pin_fx, pin_fy = self._pinned_fractions(drag["id"])
        move_x = point.x() - start.x()
        move_y = point.y() - start.y()
        matches = []
        if self._snap_active():
            lines = drag.get("snap_lines") or ()
            move_x, match_x = self._snap_edge_move(
                origin, "x", drag["handle"], move_x, lines)
            move_y, match_y = self._snap_edge_move(
                origin, "y", drag["handle"], move_y, lines)
            matches = [m for m in (match_x, match_y) if m is not None]
        new_rect, _off_dx, _off_dy = geometry.resize_with_pin(
            {"x": origin.x(), "y": origin.y(), "width": origin.width(),
             "height": origin.height()},
            pin_fx, pin_fy, drag["handle"], move_x, move_y,
            max_width=max(high_w, max(1.0, low_w)),
            max_height=max(high_h, max(1.0, low_h)))
        rect = QRectF(new_rect["x"], new_rect["y"], new_rect["width"],
                      new_rect["height"])
        # Prompt Q1: no `_clamp_rect` on resize; only min/max size is
        # clamped inside `resize_with_pin`, so the pin cannot move.
        drag["snap_matches"] = self._matches_still_true(rect, tuple(matches))
        drag["live"] = rect
        drag["changed"] = (
            round(rect.x()) != round(origin.x())
            or round(rect.y()) != round(origin.y())
            or round(rect.width()) != round(origin.width())
            or round(rect.height()) != round(origin.height()))
        payload = {"x": rect.x(), "y": rect.y(),
                   "width": rect.width(), "height": rect.height()}
        self.preview.emit(drag["id"], payload)
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        self._frame_timer.stop()
        self._flush_drag()
        drag = self._drag
        self._drag = None
        if drag is not None:
            live: QRectF = drag.get("live", drag["rect"])
            if drag.get("kind") == "group":
                self.group_preview.emit(drag["id"], {})
                if drag.get("changed"):
                    origin = drag["rect"]
                    self.group_changed.emit(drag["id"], {
                        "dx": live.x() - origin.x(),
                        "dy": live.y() - origin.y()})
            else:
                if drag.get("mode") == "move":
                    self.move_preview.emit(drag["id"], 0.0, 0.0)
                    if drag.get("changed"):
                        dx, dy = drag.get("delta", (0.0, 0.0))
                        self.moved.emit(drag["id"], dx, dy)
                else:
                    self.preview.emit(drag["id"], {})
                    if drag.get("changed"):
                        self.changed.emit(drag["id"], {
                            "x": live.x(), "y": live.y(),
                            "width": live.width(), "height": live.height()})
        self.update()
        event.accept()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Alt and self._drag is not None:
            # INTENDED: Alt is the temporary off switch; pressing it mid-drag
            # releases the magnet at once, without waiting for a mouse move.
            self._alt_held = True
            self._refresh_drag_snap()
            event.accept()
            return
        if event.key() == Qt.Key.Key_Escape and self._drag is not None:
            self._frame_timer.stop()
            self._pending_pos = None
            drag = self._drag
            self._drag = None
            # Restore the renderer to the pre-drag frame too: no document
            # write and no undo step, but no stale in-flight paint either.
            if drag.get("kind") == "group":
                self.group_preview.emit(drag["id"], {})
            elif drag.get("mode") == "move":
                self.move_preview.emit(drag["id"], 0.0, 0.0)
            else:
                self.preview.emit(drag["id"], {})
            self.update()
            event.accept()
            return
        if event.key() == Qt.Key.Key_Escape and self._drag is None:
            # Q6b rule 8/13: Escape with no drag returns to viewing mode.
            had = bool(self._selected or self._selected_group)
            self._drilled = False
            self._hover_item = None; self._hover_id = ""; self._hover_rope = None
            if self._selected_group:
                self._selected_group = ""
                self.group_selected.emit("")
            if self._selected:
                self._selected = ""
                self.selected.emit("")
            if had:
                self.update()
            event.accept()
            return
        if self._selected_group and event.key() in (
                Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up,
                Qt.Key.Key_Down):
            rect = self._group_design_rect(self._selected_group)
            if rect is not None:
                step = 10 if event.modifiers() & \
                    Qt.KeyboardModifier.ShiftModifier else 1
                if event.key() == Qt.Key.Key_Left:
                    rect.translate(-step, 0)
                elif event.key() == Qt.Key.Key_Right:
                    rect.translate(step, 0)
                elif event.key() == Qt.Key.Key_Up:
                    rect.translate(0, -step)
                else:
                    rect.translate(0, step)
                rect = self._clamp_position(rect)
                self.group_changed.emit(self._selected_group, {
                    "x": rect.x(), "y": rect.y(),
                    "width": rect.width(), "height": rect.height()})
                event.accept()
                return
        box = self._selected_box()
        if box is not None and not box.fill and event.key() in (
                Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up,
                Qt.Key.Key_Down):
            step = 10 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier \
                else 1
            rect = QRectF(box.x, box.y, box.width, box.height)
            if event.key() == Qt.Key.Key_Left:
                rect.translate(-step, 0)
            elif event.key() == Qt.Key.Key_Right:
                rect.translate(step, 0)
            elif event.key() == Qt.Key.Key_Up:
                rect.translate(0, -step)
            else:
                rect.translate(0, step)
            rect = self._clamp_position(rect)
            self.moved.emit(box.id, rect.x() - box.x, rect.y() - box.y)
            event.accept()
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Alt and self._drag is not None:
            self._alt_held = False
            self._refresh_drag_snap()
            event.accept()
            return
        super().keyReleaseEvent(event)

    @staticmethod
    def _resize_rect(origin: QRectF, handle: str, point: QPointF,
                     minimum_w: float = 1.0,
                     minimum_h: float = 1.0) -> QRectF:
        rect = QRectF(origin)
        left, right = origin.left(), origin.right()
        top, bottom = origin.top(), origin.bottom()
        if "w" in handle:
            left = point.x()
        if "e" in handle:
            right = point.x()
        if "n" in handle:
            top = point.y()
        if "s" in handle:
            bottom = point.y()
        # No flip: clamp at the Min size, or 1 px when Min is unset.
        if right - left < minimum_w:
            if "w" in handle:
                left = right - minimum_w
            else:
                right = left + minimum_w
        if bottom - top < minimum_h:
            if "n" in handle:
                top = bottom - minimum_h
            else:
                bottom = top + minimum_h
        return QRectF(QPointF(left, top), QPointF(right, bottom))

    def _clamp_position(self, rect: QRectF) -> QRectF:
        """Keep a moved box on the canvas; only x and y may change.

        The size is carried through untouched: a move at an edge slides the
        box, it never shrinks it.
        """
        x = max(0.0, min(rect.x(), self._canvas_w - rect.width()))
        y = max(0.0, min(rect.y(), self._canvas_h - rect.height()))
        return QRectF(x, y, rect.width(), rect.height())


def reason_label(reason: Optional[str]) -> str:
    return f"Tie not applied: {reason}" if reason else ""


class _DatabaseSnapStore:
    """The app settings store (the SQLite settings table) for snap.

    Snap is how the user works, not part of the theme, so it is never written
    to a theme document. Missing or unreadable settings fall back to defaults.
    """

    def get(self, key: str, default=None):
        try:
            from core.database import get_setting
            value = get_setting(key)
        except Exception:
            return default
        return default if value is None else value

    def set(self, key: str, value) -> None:
        try:
            from core.database import set_setting
            set_setting(key, str(value))
        except Exception:
            pass


class SnapBar(QWidget):
    """Global snap settings: master switch, threshold, 18 chips by target.

    Each chip is one of the six lines of one target. They are global: the same
    settings apply to every container and group drag, and they never enter the
    theme document.
    """

    def __init__(self, settings: "snapping.SnapSettings", parent=None):
        super().__init__(parent)
        self._settings = settings
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, tokens.SPACE_4, 0, 0)
        layout.setSpacing(tokens.SPACE_4)
        caption = (f"color: {tokens.TEXT_MUTED}; font-size: 10px; "
                   "background: transparent;")
        head = QHBoxLayout()
        head.setSpacing(tokens.SPACE_4)
        title = QLabel("Snap", self)
        title.setStyleSheet(caption)
        head.addWidget(title)
        self.enabled = Switch(settings.enabled, parent=self)
        self.enabled.setAccessibleName("Snap enabled")
        head.addWidget(self.enabled)
        head.addStretch(1)
        self.threshold = NumberField(
            settings.threshold, minimum=snapping.MIN_THRESHOLD,
            maximum=snapping.MAX_THRESHOLD, step=1, integer=True, unit="px",
            label="Snap threshold", parent=self)
        self.threshold.setFixedWidth(72)
        head.addWidget(self.threshold)
        layout.addLayout(head)
        self.chips: dict = {}
        for target in snapping.SNAP_TARGETS:
            row = QHBoxLayout()
            row.setSpacing(tokens.SPACE_4)
            label = QLabel(snapping.TARGET_LABELS[target], self)
            label.setStyleSheet(caption)
            label.setFixedWidth(66)
            row.addWidget(label)
            chips = ChipSelect(
                [ChoiceOption(line, snapping.LINE_LABELS[line])
                 for line in snapping.SNAP_LINES],
                [line for line in snapping.SNAP_LINES
                 if settings.is_on(target, line)],
                multi=True, parent=self)
            chips.changed.connect(
                lambda values, t=target: self._settings.set_options(t, values))
            row.addWidget(chips, 1)
            layout.addLayout(row)
            self.chips[target] = chips
        self.enabled.changed.connect(self._settings.set_enabled)
        self.threshold.changed.connect(self._on_threshold)

    def _on_threshold(self, value) -> None:
        """The length field emits '5px'; the setting is a plain number."""
        try:
            number = float(str(value).strip().lower().removesuffix("px"))
        except (TypeError, ValueError):
            return
        self._settings.set_threshold(number)

    def refresh(self) -> None:
        """Re-read the settings into every control (a second bar, a reload)."""
        self.enabled.set_value(self._settings.enabled)
        self.threshold.set_value(self._settings.threshold)
        for target, chips in self.chips.items():
            chips.set_values([line for line in snapping.SNAP_LINES
                              if self._settings.is_on(target, line)])


class StageView(QWidget):
    """The merged Stage: real renderer + editing overlay + zoom footer.

    Signals mirror the old container canvas so the workspace never learns the
    Stage exists. ``set_scene`` is the single push of resolved geometry; the
    overlay never resolves a layout on its own.
    """

    selected = pyqtSignal(str)
    changed = pyqtSignal(str, object)
    preview = pyqtSignal(str, object)
    #: Position-only drag channel: (container id, dx, dy) in design pixels.
    #: A move can never carry a size because the payload is two floats.
    move_preview = pyqtSignal(str, float, float)
    moved = pyqtSignal(str, float, float)
    group_selected = pyqtSignal(str)
    group_changed = pyqtSignal(str, object)
    container_double_clicked = pyqtSignal(str)
    group_double_clicked = pyqtSignal(str)
    group_preview = pyqtSignal(str, object)
    zoom_changed = pyqtSignal(float)

    def __init__(self, canvas_size: tuple[float, float] = (1920, 1080),
                 *, renderer: Optional[QWidget] = None, parent=None):
        super().__init__(parent)
        self._canvas_w = float(canvas_size[0])
        self._canvas_h = float(canvas_size[1])
        self._zoom = 0.3
        self._fit = True
        self._containers: list[dict] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(False)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._scroll.setStyleSheet(
            "QScrollArea, QWidget { background: transparent; }")
        self._host = QWidget()
        self._host.setStyleSheet("background: black;")
        self._renderer = renderer or _StageBackdrop(self._host)
        self._renderer.setParent(self._host)
        self.surface = StageSurface(self._host)
        self.surface.selected.connect(self.selected)
        self.surface.changed.connect(self.changed)
        self.surface.preview.connect(self.preview)
        self.surface.move_preview.connect(self.move_preview)
        self.surface.moved.connect(self.moved)
        self.surface.group_selected.connect(self.group_selected)
        self.surface.container_double_clicked.connect(
            self.container_double_clicked)
        self.surface.group_double_clicked.connect(self.group_double_clicked)
        self.surface.group_changed.connect(self.group_changed)
        self.surface.group_preview.connect(self.group_preview)
        self._scroll.setWidget(self._host)
        layout.addWidget(self._scroll, 1)

        footer = QWidget(self)
        row = QHBoxLayout(footer)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(tokens.SPACE_4)
        self.fill_note = QLabel("", footer)
        self.fill_note.setStyleSheet(
            f"color: {tokens.TEXT_MUTED}; font-size: 10px; "
            "background: transparent;")
        row.addWidget(self.fill_note, 1)
        self.snap_button = IconButton(
            text="Snap", tooltip="Snap settings",
            accessible_name="Snap settings", variant="ghost",
            compact=True, parent=footer)
        self.snap_button.clicked.connect(self._toggle_snap_bar)
        row.addWidget(self.snap_button, 0)
        self.zoom_out_button = IconButton(
            glyph="minus", tooltip="Zoom out", accessible_name="Zoom out",
            variant="ghost", compact=True, parent=footer)
        self.zoom_out_button.clicked.connect(self.zoom_out)
        row.addWidget(self.zoom_out_button, 0)
        self.zoom_label = QLabel("100%", footer)
        self.zoom_label.setFixedWidth(38)
        self.zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.zoom_label.setStyleSheet(
            f"color: {tokens.TEXT_MUTED}; font-size: 10px; "
            "background: transparent;")
        row.addWidget(self.zoom_label, 0)
        self.zoom_in_button = IconButton(
            glyph="plus", tooltip="Zoom in", accessible_name="Zoom in",
            variant="ghost", compact=True, parent=footer)
        self.zoom_in_button.clicked.connect(self.zoom_in)
        row.addWidget(self.zoom_in_button, 0)
        self.fit_button = IconButton(
            text="Fit", tooltip="Fit the canvas to the view",
            accessible_name="Fit canvas to view", variant="ghost",
            compact=True, parent=footer)
        self.fit_button.clicked.connect(self.fit)
        row.addWidget(self.fit_button, 0)
        layout.addWidget(footer)
        self.snap_bar = SnapBar(self.surface.snap, self)
        self.snap_bar.setVisible(False)
        layout.addWidget(self.snap_bar)

        self._apply()

    # ── public API ──────────────────────────────────────────────────────────
    def renderer(self) -> QWidget:
        """The renderer widget (PreviewManager applies themes to it)."""
        return self._renderer

    def set_renderer(self, widget: QWidget) -> None:
        if widget is self._renderer:
            return
        old = self._renderer
        self._renderer = widget
        widget.setParent(self._host)
        widget.setSizePolicy(QSizePolicy.Policy.Ignored,
                             QSizePolicy.Policy.Ignored)
        widget.show()
        if old is not None:
            old.hide()
            old.deleteLater()
        self.surface.raise_()
        self._apply()

    def is_gesture_active(self) -> bool:
        """True while the surface owns a drag or resize."""
        return self.surface.is_gesture_active()

    def set_canvas_size(self, width: float, height: float) -> None:
        self._canvas_w = max(1.0, float(width))
        self._canvas_h = max(1.0, float(height))
        self.surface.set_canvas_size(self._canvas_w, self._canvas_h)
        self._apply()

    def set_scene(self, boxes: Iterable[Any], containers: Iterable[dict],
                  selected: str = "", errors: Optional[dict] = None,
                  groups: Optional[dict] = None) -> None:
        self.surface.set_scene(boxes, containers, selected, errors, groups)
        self._sync_fill_note()

    def set_selected_group(self, trunk_id: str, *, emit: bool = False) -> None:
        self.surface.set_selected_group(trunk_id, emit=emit)

    def selected_group(self) -> str:
        return self.surface.selected_group()

    def set_boxes(self, boxes: Iterable[Any], selected: Optional[str] = None,
                  *, keep_override: bool = False) -> None:
        """Compatibility name for ``set_scene`` without raw containers."""
        boxes = list(boxes)
        self.surface.set_scene(boxes, self._containers,
                               selected if selected is not None
                               else self.surface.selected_id())

    def set_containers(self, containers: Iterable[dict]) -> None:
        self._containers = list(containers or [])

    def set_selected(self, box_id: str, *, emit: bool = False) -> None:
        self.surface.set_selected(box_id, emit=emit)
        self._sync_fill_note()

    def selected_id(self) -> str:
        return self.surface.selected_id()

    def zoom(self) -> float:
        return self._zoom

    def _toggle_snap_bar(self) -> None:
        self.snap_bar.setVisible(not self.snap_bar.isVisible())

    def set_zoom(self, value: float) -> None:
        self._fit = False
        self._zoom = max(DESIGNER_STAGE_MIN_SCALE, min(4.0, float(value)))
        self._apply()

    def zoom_in(self) -> None:
        self.set_zoom(self._zoom * 1.25)

    def zoom_out(self) -> None:
        self.set_zoom(self._zoom / 1.25)

    def fit(self) -> None:
        self._fit = True
        self._apply()

    # ── geometry ────────────────────────────────────────────────────────────
    def _available(self) -> QSize:
        size = self._scroll.viewport().size()
        if size.width() < 2 or size.height() < 2:
            size = self.size()
        return size

    def _fit_zoom(self) -> float:
        available = self._available()
        return max(0.01, min(available.width() / self._canvas_w,
                             available.height() / self._canvas_h))

    def _apply(self) -> None:
        if self._fit:
            self._zoom = self._fit_zoom()
        # Truncate, never round up: at Fit the host must not be one pixel
        # wider than the viewport or the Stage grows a scrollbar for nothing.
        width = max(40, int(self._canvas_w * self._zoom))
        height = max(30, int(self._canvas_h * self._zoom))
        available = self._available()
        if self._fit:
            # Fit zoom is min(available/canvas), so the canvas aspect ratio is
            # preserved by the multiplication alone. Clamping width and height
            # independently used to letterbox the renderer inside the host
            # while the overlay still filled the host — a real offset at rest.
            scale = min(available.width() / max(1.0, self._canvas_w),
                        available.height() / max(1.0, self._canvas_h))
            width = max(40, int(self._canvas_w * scale))
            height = max(30, int(self._canvas_h * scale))
        self._host.setFixedSize(width, height)
        self._renderer.setGeometry(0, 0, width, height)
        self.surface.setGeometry(0, 0, width, height)
        self.surface.set_zoom(width / self._canvas_w)
        self.surface.raise_()
        self.zoom_label.setText(f"{round(self._zoom * 100)}%")
        self.zoom_changed.emit(self._zoom)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._fit:
            self._apply()
        else:
            QTimer.singleShot(0, self._apply)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._apply()
        QTimer.singleShot(0, self._apply)

    def _sync_fill_note(self) -> None:
        selected = self.surface._selected_box()
        if selected is not None and selected.fill:
            self.fill_note.setText("Fill · not draggable")
        else:
            self.fill_note.setText("")
