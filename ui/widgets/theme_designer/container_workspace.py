"""Stage workspace: the merged Stage plus its containers list and text style.

The Stage replaces the old floor-plan canvas and the separate Preview tab. It
renders the real display (``ThemePreview`` / ``DisplayView``) and owns only
editing aids; this widget feeds it the resolved scene and turns its drag
events into document writes through ``ThemeDocument.set_container_rect`` — the
same path typing a position uses.

Layout: the Stage fills the centre; the bar on its right holds the containers
list (the only place to add, duplicate and delete) and the selected
container's text style. The old Geometry panel is gone: Position and Size live
in the sidebar's Container page, and keeping a second copy here would give the
same value two editors.
"""

from __future__ import annotations

import copy
from typing import Any, Optional

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (QHBoxLayout,
                             QVBoxLayout, QWidget)

from core import theme_schema as schema
from ui import dialogs
from ui.theme_kit import ContainerBox, ContainerStrip
from ui.widgets.theme_designer import container_geometry as geometry
from ui.widgets.theme_designer.document import ThemeDocument, container_id_from_name
from ui.widgets.theme_designer.property_editor import ThemePropertyEditor
from ui.widgets.theme_designer.stage_view import StageView

#: The Stage bar: the containers list and the full text style. S3 item3:
#: default width 1.5x (256 -> 384 px); minimum proportional; preview minimum
#: (DESIGNER_PREVIEW_MIN_WIDTH) preserved; any user-dragged width remembered
#: as before. Historical 256 px was where Padding/Margins rows fit without a
#: horizontal bar.
_SIDE_WIDTH = int(256 * 1.5)


def _canvas_size(theme: dict) -> tuple[float, float]:
    canvas = theme.get("canvas")
    if not isinstance(canvas, dict):
        canvas = {}
    width = canvas.get("width")
    height = canvas.get("height")
    try:
        width = float(width)
    except (TypeError, ValueError):
        width = 1920.0
    try:
        height = float(height)
    except (TypeError, ValueError):
        height = 1080.0
    return max(320.0, width), max(240.0, height)


class ContainerWorkspace(QWidget):
    """Stage + layer strip + text style for the raw theme document."""

    theme_changed = pyqtSignal(dict)
    preview_changed = pyqtSignal(dict)
    container_selected = pyqtSignal(str)
    group_selected = pyqtSignal(str)

    def __init__(self, parent=None, *, renderer: Optional[QWidget] = None):
        super().__init__(parent)
        self._document: Optional[ThemeDocument] = None
        self._theme: dict = {}
        self._selected_id = ""
        self._syncing = False
        # S8: the renderer's painted rects (design px). Overlay-only: they
        # never enter the document, so a paint cannot feed back as an edit.
        self._painted_rects: dict[str, tuple] = {}
        # Which containers render nothing (hidden, or type with no content);
        # the renderer excludes them from its painted group frames.
        self._renderer_empty: dict[str, bool] = {}
        self._renderer_empty_changed = False
        self._overlay_update_count = 0

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.stage = StageView((1920, 1080), renderer=renderer)
        self.stage.setMinimumWidth(220)
        # The workspace has always exposed the editor surface as `canvas`;
        # keep that name for callers that drive the exact same signals.
        self.canvas = self.stage
        self.canvas.selected.connect(self._on_selected)
        self.canvas.changed.connect(self._on_canvas_changed)
        self.canvas.preview.connect(self._on_canvas_preview)
        self.canvas.move_preview.connect(self._on_canvas_move_preview)
        self.canvas.moved.connect(self._on_canvas_moved)
        self.canvas.group_selected.connect(self._on_group_selected)
        self.canvas.group_changed.connect(self._on_group_canvas_changed)
        self.canvas.group_preview.connect(self._on_group_canvas_preview)
        if renderer is not None and hasattr(renderer, "renderer_empty"):
            renderer.renderer_empty.connect(self._on_renderer_empty)
        root.addWidget(self.canvas, 1)

        side = QWidget(self)
        side.setFixedWidth(_SIDE_WIDTH)
        side_layout = QVBoxLayout(side)
        side_layout.setContentsMargins(4, 4, 4, 4)
        side_layout.setSpacing(6)

        self.strip = ContainerStrip(max_visible_rows=5)
        self.strip.selected.connect(self._on_selected)
        self.strip.add_requested.connect(self.prompt_add_container)
        self.strip.duplicate_requested.connect(self.duplicate_container)
        self.strip.delete_requested.connect(self.delete_container)
        self.strip.visibility_toggled.connect(self._set_visible)
        self.strip.reordered.connect(self._reorder)
        side_layout.addWidget(self.strip, 0)

        # The selected container's text style, permanently beside the Stage.
        # It is the same editor class, mounted in text-only mode: schema rows,
        # Min/Max rules and validation stay in one implementation.
        self.text_panel = ThemePropertyEditor(text_only=True)
        self.text_panel.setMinimumHeight(120)
        side_layout.addWidget(self.text_panel, 1)
        root.addWidget(side, 0)

    # ── public API ──────────────────────────────────────────────────────────
    def bind_document(self, document: ThemeDocument,
                      selected_id: str = "") -> None:
        """Share the tab's document; this panel only renders and requests edits."""
        if self._document is document:
            self._refresh_from_document(selected_id)
            return
        if self._document is not None:
            try:
                self._document.changed.disconnect(self._on_document_changed)
                self._document.replaced.disconnect(self._on_document_replaced)
            except (TypeError, RuntimeError):
                pass
        self._document = document
        document.changed.connect(self._on_document_changed)
        document.replaced.connect(self._on_document_replaced)
        self.text_panel.bind_document(document, selected_id or None)
        self._refresh_from_document(selected_id)

    def load_theme(self, theme: dict, selected_id: str = "") -> None:
        """Standalone load (tests); the tab uses ``bind_document`` instead."""
        if self._document is None:
            self.bind_document(ThemeDocument(theme), selected_id)
            return
        self._syncing = True
        try:
            self._document.replace(
                theme if isinstance(theme, dict) else {}, source=self)
            self._refresh_from_document(selected_id)
        finally:
            self._syncing = False

    def _refresh_from_document(self, selected_id: str = "") -> None:
        self._theme = (self._document.snapshot()
                       if self._document is not None else {})
        # Painted rects belong to one theme; edits keep them for the one
        # frame until the next report, a replaced document drops them.
        ids = self._ids()
        self._selected_id = (selected_id if selected_id in ids else
                             (self._selected_id if self._selected_id in ids
                              else (ids[0] if ids else "")))
        self._sync_all()

    def _on_document_changed(self, _paths, source) -> None:
        if source is self or self._syncing:
            return
        self._refresh_from_document()

    def _on_document_replaced(self, source) -> None:
        if self._syncing:
            return
        self._painted_rects = {}
        self._last_renderer_rects = {}
        self._refresh_from_document()

    def theme(self) -> dict:
        if self._document is not None:
            return self._document.snapshot()
        return copy.deepcopy(self._theme)

    def selected_id(self) -> str:
        return self._selected_id

    def set_selected(self, container_id: str, *, emit: bool = False,
                     allow_empty: bool = False) -> None:
        self._select(container_id, emit=emit, allow_empty=allow_empty)

    def container_ids(self) -> list[str]:
        return self._ids()

    # ── document access ─────────────────────────────────────────────────────
    def _ids(self) -> list[str]:
        return [str(c.get("id", "")) for c in self._containers()
                if isinstance(c, dict)]

    def _containers(self) -> list[dict]:
        containers = self._theme.get("containers")
        if not isinstance(containers, list):
            containers = []
            self._theme["containers"] = containers
        return containers

    def _selected(self) -> Optional[dict]:
        for container in self._containers():
            if isinstance(container, dict) and \
                    str(container.get("id", "")) == self._selected_id:
                return container
        return None

    def _index(self, container_id: str) -> int:
        for index, container in enumerate(self._containers()):
            if isinstance(container, dict) and \
                    str(container.get("id", "")) == container_id:
                return index
        return -1

    def _unique_id(self) -> str:
        used = set(self._ids())
        number = len(used) + 1
        while f"container{number}" in used:
            number += 1
        return f"container{number}"

    def _emit(self) -> None:
        self.theme_changed.emit(self.theme())

    def _emit_preview(self) -> None:
        # Preview-only geometry lives in the read model until release; the
        # document must not see a drag frame.
        self.preview_changed.emit(copy.deepcopy(self._theme))

    def _canvas(self) -> tuple[float, float]:
        return _canvas_size(self._theme)

    def _groups(self) -> dict:
        groups = self._theme.get("groups")
        return groups if isinstance(groups, dict) else {}

    # ── syncing ─────────────────────────────────────────────────────────────
    def _sync_all(self) -> None:
        self._sync_canvas()
        if self._selected_id:
            self.canvas.set_selected(self._selected_id)
            self.strip.set_selected(self._selected_id)
            self.text_panel.set_selected_container(self._selected_id)
        else:
            self.canvas.set_selected("")
            self.strip.set_selected("")
            self.text_panel.set_selected_container("")

    def _boxes(self) -> list[ContainerBox]:
        size = self._canvas()
        containers = self._containers()
        # One scene pass: a tied box is drawn where its target puts it, and a
        # group-driven trunk is drawn where its group position puts it.
        scene = geometry.resolve_scene(containers, size, styles=self._groups())
        painted = getattr(self, "_painted_rects", {})
        boxes = []
        for container in containers:
            if not isinstance(container, dict):
                continue
            cid = str(container.get("id", ""))
            rect = scene.get(cid) or geometry.container_rect(container, size)
            # S8: the renderer's grown rect wins. The overlay must show the
            # frame OBS shows, not the stored nominal height.
            shape = painted.get(cid)
            if shape is not None:
                rect = {"x": shape[0], "y": shape[1],
                        "width": shape[2], "height": shape[3]}
            boxes.append(ContainerBox(
                id=cid,
                label=str(container.get("label", "")),
                x=float(rect["x"]), y=float(rect["y"]),
                width=float(rect["width"]), height=float(rect["height"]),
                layer=int(container.get("layer") or 0),
                visible=bool(container.get("visible", True)),
                fill=bool(rect.get("fill")),
            ))
        return boxes

    def _group_scene(self) -> dict:
        """The group boxes the Stage draws: trunk -> members, rect, anchor.

        S10 B4: the renderer's painted rects win over the stored geometry, so
        a member that grew (or shrank back) draws its group frame around what
        OBS shows. Stored values are never written.

        ``tie`` is the group's own tie when the group drives its position
        (``positionDriver: "group"``), otherwise None. The Stage draws it as a
        rope, so a tie between a group and a container looks like any other
        tie. A group placed by its trunk has no group tie to draw.
        """
        containers = self._containers()
        size = self._canvas()
        styles = self._groups()
        scene = geometry.resolve_scene(containers, size, styles=styles)
        painted = getattr(self, "_painted_rects", {})
        if painted:
            scene = dict(scene)
            for cid, shape in painted.items():
                scene[cid] = {"x": shape[0], "y": shape[1],
                              "width": shape[2], "height": shape[3]}
        groups = geometry.nested_groups(containers)
        found: dict = {}
        for trunk, members in groups.items():
            if len(members) <= 1:
                continue
            layout = geometry.any_group_layout(containers, size, trunk,
                                                styles=styles)
            rect = geometry.group_rect_from_scene(
                scene, layout, trunk, use_scene=True,
                exclude=self._renderer_empty if painted else None)
            if rect is None:
                continue
            position = geometry.resolved_group_position(
                containers, size, styles, trunk, scene, layout)
            edge = geometry.tie_edge(position)
            style = styles.get(trunk)
            style = style if isinstance(style, dict) else {}
            own_tie = None
            if str(style.get("positionDriver") or "trunk") == "group":
                stored = style.get("position")
                # Any edge is a tie worth drawing, including a canvas target:
                # ``tie_edge`` drops those because it means "targets a
                # container", which a rope does not require.
                if isinstance(stored, dict) \
                        and str(stored.get("mode") or "canvas") == "edge" \
                        and isinstance(stored.get("edge"), dict):
                    own_tie = dict(stored["edge"])
            found[trunk] = {
                "members": list(members),
                "rect": rect,
                "anchor": geometry._position_anchor(position),
                "axis": str(edge.get("axis") or "x") if edge is not None
                else "",
                "tie": dict(own_tie) if own_tie is not None else None,
            }
        return found

    def _sync_canvas(self) -> None:
        width, height = self._canvas()
        canvas_theme = self._theme.get("canvas")
        self.canvas.set_canvas_size(width, height)
        containers = [c for c in self._containers()
                      if isinstance(c, dict)]
        errors: dict[str, str] = {}
        geometry.resolve_scene(containers, (width, height), styles=self._groups(),
                               errors=errors)
        boxes = self._boxes()
        surface = getattr(self.canvas, "surface", self.canvas)
        surface._renderer_empty = dict(self._renderer_empty)
        self.canvas.set_scene(boxes, containers, self._selected_id, errors,
                              self._group_scene())
        ordered = sorted(boxes, key=lambda b: (b.layer, b.id), reverse=True)
        self.strip.set_boxes(ordered, self._selected_id)

    def _select(self, container_id: str, *, emit: bool,
                allow_empty: bool = False) -> None:
        ids = self._ids()
        if not container_id and allow_empty:
            self._selected_id = ""
            self.canvas.set_selected("")
            self.strip.set_selected("")
            self.text_panel.set_selected_container("")
            if emit:
                self.container_selected.emit("")
            return
        if container_id not in ids:
            container_id = ids[0] if ids else ""
        if not container_id:
            return
        self._selected_id = container_id
        self.canvas.set_selected(container_id)
        self.strip.set_selected(container_id)
        self.text_panel.set_selected_container(container_id)
        if emit:
            self.container_selected.emit(container_id)

    # ── canvas events ───────────────────────────────────────────────────────
    def _on_selected(self, container_id: str) -> None:
        if self.canvas.selected_group():
            self.canvas.set_selected_group("")
        self._select(container_id, emit=True, allow_empty=True)

    def _on_group_selected(self, trunk_id: str) -> None:
        trunk = str(trunk_id or "")
        if not trunk:
            self.group_selected.emit("")
            return
        self._select(trunk, emit=False)
        self.canvas.set_selected_group(trunk)
        self.group_selected.emit(trunk)

    def _apply_canvas(self, container_id: str,
                      rect: dict[str, Any]) -> None:
        for container in self._containers():
            if str(container.get("id", "")) == container_id:
                geometry.apply_rect(container, rect, self._canvas(),
                                    self._containers())
                return

    def _on_grown_rects(self, rects: dict) -> None:
        """S7a/S8: keyed painted rects from the renderer move the overlay only
        when they change; no rebuild, one update per delivered frame.

        The rect is overlay-only: writing it into ``_theme`` would make the
        overlay feed a grown height back into the preview as an edit, and the
        next panel edit would reset it. Stored values stay untouched.
        """
        if not isinstance(rects, dict):
            return
        last = getattr(self, "_last_renderer_rects", {})
        changed = False
        painted: dict[str, tuple] = {}
        for cid, rect in rects.items():
            if not isinstance(rect, dict):
                continue
            shape = (float(rect.get("x") or 0.0),
                     float(rect.get("y") or 0.0),
                     float(rect.get("width") or 0.0),
                     float(rect.get("height") or 0.0))
            painted[str(cid)] = shape
            if last.get(str(cid)) == shape:
                continue
            changed = True
        self._last_renderer_rects = dict(painted)
        self._painted_rects = painted
        if changed or self._renderer_empty_changed:
            self._renderer_empty_changed = False
            self._overlay_update_count += 1
            self._sync_canvas()

    def _on_renderer_empty(self, empty: object) -> None:
        """Renderer-side content filtering for group frames."""
        snapshot = ({str(k): bool(v) for k, v in empty.items()}
                    if isinstance(empty, dict) else {})
        if snapshot == self._renderer_empty:
            return
        self._renderer_empty = snapshot
        self._renderer_empty_changed = True

    def _on_canvas_preview(self, container_id: str,
                           rect: dict[str, Any]) -> None:
        if rect:
            self._apply_canvas(container_id, rect)
            # The overlay follows the live frame from the same resolved scene
            # the renderer is about to show.
            self._sync_canvas()
        elif self._document is not None:
            # End of a drag with no commit: drop the in-flight copy so the
            # Stage never keeps a frame the document does not own.
            self._theme = self._document.snapshot()
            self._sync_canvas()
        self._emit_preview()

    def _apply_canvas_move(self, container_id: str, dx: float,
                           dy: float) -> None:
        """Move one container in the read model: position only, no size."""
        containers = self._containers()
        canvas = self._canvas()
        for container in containers:
            if str(container.get("id", "")) != container_id:
                continue
            rect = geometry.container_rect(container, canvas, containers)
            geometry.apply_position(container, float(rect["x"]) + float(dx),
                                    float(rect["y"]) + float(dy), canvas,
                                    containers)
            return

    def _on_canvas_move_preview(self, container_id: str, dx: float,
                                dy: float) -> None:
        """A move frame: document snapshot plus the total drag delta.

        Always starting from the snapshot (never the previous frame) makes a
        zero delta at release restore the drag's start exactly.
        """
        if self._document is not None:
            self._theme = self._document.snapshot()
        self._apply_canvas_move(container_id, dx, dy)
        self._sync_canvas()
        self._emit_preview()

    def _on_canvas_moved(self, container_id: str, dx: float,
                         dy: float) -> None:
        """The move commit: one position-only document write."""
        if self._document is not None:
            self._document.move_container(container_id, dx, dy, source=self)
            self._theme = self._document.snapshot()
        else:
            self._apply_canvas_move(container_id, dx, dy)
        self._sync_canvas()
        self._emit()

    def _on_canvas_changed(self, container_id: str,
                           rect: dict[str, Any]) -> None:
        if self._document is not None:
            self._document.set_container_rect(
                container_id, rect, source=self)
            self._theme = self._document.snapshot()
        else:
            self._apply_canvas(container_id, rect)
        self._sync_canvas()
        self._emit()

    def _drag_group_position(self, trunk_id: str, gstyle: dict,
                             dx: float, dy: float) -> None:
        """D2: move a group-owned position's X/Y only (one revision)."""
        import copy
        position = copy.deepcopy(gstyle.get("position") or {})
        mode = str(position.get("mode") or "canvas")
        if mode == "edge" and isinstance(position.get("edge"), dict):
            edge = position["edge"]
            edge["x"] = float(edge.get("x") or 0.0) + dx
            edge["y"] = float(edge.get("y") or 0.0) + dy
            edge.pop("d", None)
        else:
            canvas = position.setdefault("canvas", {})
            canvas["x"] = float(canvas.get("x") or 0.0) + dx
            canvas["y"] = float(canvas.get("y") or 0.0) + dy
        if self._document is not None:
            self._document.set_many(
                [(("groups", str(trunk_id), "position"), position)], source=self)

    def _apply_group_rect(self, trunk_id: str, rect: dict[str, Any]) -> None:
        """Move a group in the read model (drag preview, no document write)."""
        containers = self._containers()
        size = self._canvas()
        styles = self._groups()
        layout = geometry.any_group_layout(containers, size, trunk_id,
                                            styles=styles)
        if layout is None:
            return
        scene = geometry.resolve_scene(containers, size, styles=styles)
        current = geometry.resolved_group_position(
            containers, size, styles, trunk_id, scene, layout)
        edge = geometry.tie_edge(current)
        target_rect = scene.get(str(edge.get("target"))) \
            if edge is not None else None
        position = geometry.position_from_rect(
            current, rect, size, target_rect=target_rect)
        groups = self._theme.setdefault("groups", {})
        if not isinstance(groups, dict):
            groups = {}
            self._theme["groups"] = groups
        style = groups.setdefault(trunk_id, {})
        if not isinstance(style, dict):
            style = {}
            groups[trunk_id] = style
        style["position"] = position
        style["positionDriver"] = "group"

    def _apply_translate(self, trunk_id: str, rect: dict[str, Any]) -> None:
        """Prompt Q5: preview translate_trunk; no group value written."""
        containers = self._containers()
        size = self._canvas()
        styles = self._groups()
        scene = geometry.resolve_scene(containers, size, styles=styles)
        box = scene.get(str(trunk_id))
        layout = geometry.any_group_layout(containers, size, trunk_id,
                                            styles=styles)
        if box is None or layout is None:
            return
        group = geometry.group_rect_from_scene(scene, layout, trunk_id)
        gx = group["x"] if group else box["x"]; gy = group["y"] if group else box["y"]
        dx = float(rect.get("x", gx)) - float(gx)
        dy = float(rect.get("y", gy)) - float(gy)
        geometry.translate_trunk(scene, trunk_id, dx, dy,
                                 containers=containers, canvas_size=size)

    def _on_group_canvas_preview(self, trunk_id: str,
                                 rect: dict[str, Any]) -> None:
        if self._document is not None:
            self._theme = self._document.snapshot()
        if rect:
            # Prompt Q5 step 4: `_apply_translate`, not `_apply_group_rect`.
            self._apply_translate(trunk_id, rect)
            self._sync_canvas()
        elif self._document is not None:
            self._sync_canvas()
        self._emit_preview()

    def _on_group_canvas_changed(self, trunk_id: str,
                                 rect: dict[str, Any]) -> None:
        if self._document is not None:
            containers = self._document.containers()
            size = self._document._canvas_size()
            styles = self._document.groups()
            scene = geometry.resolve_scene(containers, size, styles=styles)
            layout = geometry.any_group_layout(containers, size, trunk_id,
                                                styles=styles)
            cur = scene.get(str(trunk_id))
            group = geometry.group_rect_from_scene(scene, layout, trunk_id) \
                if layout is not None else None
            if cur is not None:
                gx = group["x"] if group else cur["x"]
                gy = group["y"] if group else cur["y"]
                dx = float(rect.get("x", gx)) - float(gx)
                dy = float(rect.get("y", gy)) - float(gy)
                gstyle = styles.get(str(trunk_id)) or {}
                driver = str(gstyle.get("positionDriver") or "trunk")
                if driver == "group" and isinstance(gstyle.get("position"), dict):
                    # D2: group has own position -> edit stored position's
                    # X and Y only (offsets or tie X/Y), never pin choices.
                    self._drag_group_position(trunk_id, gstyle, dx, dy)
                else:
                    # translate_trunk; no group value, no positionDriver.
                    # Position only: a group drag is not a size edit.
                    self._document.move_container(trunk_id, dx, dy,
                                                  source=self)
            self._theme = self._document.snapshot()
        else:
            self._apply_group_rect(trunk_id, rect)
        self._sync_canvas()
        self._emit()

    # ── exact fields ────────────────────────────────────────────────────────
    def _write(self, path: str, value: Any) -> None:
        if self._syncing:
            return
        container = self._selected()
        if container is None:
            return
        index = self._index(self._selected_id)
        if self._document is not None and index >= 0:
            if geometry.position_model(container.get("position")) is not None \
                    and path in ("position.anchor", "position.x",
                                 "position.y"):
                self._write_model_position(container, index, path, value)
                self._theme = self._document.snapshot()
                self._sync_canvas()
                self._emit()
                return
            if path == "position.anchor":
                self._document.set(
                    ("containers", index, "position", "anchor"), value,
                    source=self)
            elif path in ("position.x", "position.y"):
                self._document.set(
                    ("containers", index, "position", path.split(".")[-1]),
                    value if value not in (None, "") else None, source=self)
            elif path in ("width", "height"):
                self._document.set(
                    ("containers", index, path),
                    "auto" if value in (None, "") else value, source=self)
            elif path == "layer":
                self._document.set(("containers", index, "layer"),
                                   int(value or 0), source=self)
            elif path == "visible":
                self._document.set(("containers", index, "visible"),
                                   bool(value), source=self)
            self._theme = self._document.snapshot()
            self._sync_canvas()
            self._emit()
            return
        if path == "position.anchor":
            position = container.get("position")
            if not isinstance(position, dict):
                position = {}
            position["anchor"] = value
            container["position"] = position
        elif path in ("position.x", "position.y"):
            position = container.get("position")
            if not isinstance(position, dict):
                position = {}
            key = path.split(".")[-1]
            if value in (None, ""):
                position.pop(key, None)
            else:
                position[key] = value
            container["position"] = position
        elif path in ("width", "height"):
            container[path] = "auto" if value in (None, "") else value
        elif path == "layer":
            container["layer"] = int(value or 0)
        elif path == "visible":
            container["visible"] = bool(value)
        self._sync_canvas()
        self._emit()

    def _write_model_position(self, container: dict, index: int, path: str,
                              value: Any) -> None:
        """Apply a geometry field to a pin-model container.

        The anchor combo pins that point of the box to that canvas point (the
        same thing the panel's grid does). X/Y move the pin through the drag
        writer, which knows how each mode turns a rectangle into a pin. Fill
        drops the model so the legacy stretch keyword applies again.
        """
        assert self._document is not None
        canvas_size = self._canvas()
        if path == "position.anchor":
            payload = copy.deepcopy(container.get("position"))
            if value == "fill":
                for key in ("canvas", "edge", "mode"):
                    payload.pop(key, None)
                self._document.set(("containers", index, "position"),
                                   payload or None, source=self)
                return
            canvas = payload.get("canvas")
            canvas = dict(canvas) if isinstance(canvas, dict) else {}
            # Prompt N: this field names the container's own point; the canvas
            # anchor (`aligned`) is a separate choice and stays as it is.
            canvas["anchor"] = value
            if canvas.get("aligned") in geometry.FRACTIONS \
                    and not canvas.get("offsets"):
                canvas.update({"offsets": True, "x": 0, "y": 0})
            payload["mode"] = "canvas"
            payload["canvas"] = canvas
            self._document.set(("containers", index, "position"), payload,
                               source=self)
            return
        axis = path.split(".")[-1]
        total = canvas_size[0] if axis == "x" else canvas_size[1]
        number = geometry.resolve_length(value, total, 0.0)
        payload = container.get("position")
        canvas = (payload.get("canvas")
                  if isinstance(payload, dict)
                  and isinstance(payload.get("canvas"), dict) else {})
        aligned = canvas.get("aligned")
        if aligned in geometry.FRACTIONS and canvas.get("offsets"):
            # The field holds a signed offset; the drag writer wants the pin.
            fraction = geometry.fractions(aligned)[0 if axis == "x" else 1]
            number = (fraction * total
                      + geometry.offset_sign(fraction) * number)
        rect = dict(geometry.container_rect(container, canvas_size,
                                            self._containers()))
        rect[axis] = number
        self._document.move_container(
            self._selected_id,
            number - float(rect["x"]) if axis == "x" else 0.0,
            number - float(rect["y"]) if axis == "y" else 0.0, source=self)

    # ── structural operations ───────────────────────────────────────────────
    def add_container(self, name: Optional[str] = None) -> None:
        """Append a container. Programmatic: no prompt, no dialog."""
        if self._document is None:
            return
        container_id = self._document.add_container(name, source=self)
        if not container_id:
            return
        self._theme = self._document.snapshot()
        self._selected_id = container_id
        self._sync_all()
        self._emit()
        self.container_selected.emit(container_id)

    def prompt_add_container(self) -> None:
        """The strip's + button: ask for a name, then add one container.

        The name becomes the id, so it is validated here rather than at render
        time; a rejected name keeps the dialog open with the reason showing.
        """
        if self._document is None:
            return
        if len(self._containers()) >= schema.MAX_CONTAINERS:
            return
        name, accepted = dialogs.get_validated_text(
            self, "Add container", "Name",
            validator=self._new_container_reason,
            placeholder="e.g. Lower third")
        if not accepted:
            return
        self.add_container(name)

    def _new_container_reason(self, name: str) -> str:
        """Rejection reason for a new container name, or ``\"\"``."""
        if self._document is None:
            return ""
        container_id = container_id_from_name(name)
        _ok, reason = self._document.validate_container_id(container_id)
        if reason == "That id is already used." and container_id:
            return f"'{container_id}' is already used."
        return reason

    def duplicate_container(self, container_id: str) -> None:
        if self._document is None:
            return
        duplicate_id = self._document.duplicate_container(
            container_id, source=self)
        if not duplicate_id:
            return
        self._theme = self._document.snapshot()
        self._selected_id = duplicate_id
        self._sync_all()
        self._emit()
        self.container_selected.emit(self._selected_id)

    def delete_container(self, container_id: str) -> None:
        if self._document is None:
            return
        selected = self._document.delete_container(container_id, source=self)
        if not selected:
            return
        self._theme = self._document.snapshot()
        self._selected_id = selected
        self._sync_all()
        self._emit()
        self.container_selected.emit(self._selected_id)

    def _set_visible(self, container_id: str, visible: bool) -> None:
        index = self._index(container_id)
        if index < 0:
            return
        if self._document is not None:
            self._document.set(
                ("containers", index, "visible"), bool(visible), source=self)
            self._theme = self._document.snapshot()
        else:
            self._containers()[index]["visible"] = bool(visible)
        self._sync_canvas()
        self._emit()

    def _reorder(self, ids: list) -> None:
        if self._document is None:
            return
        if not self._document.reorder_containers(ids, source=self):
            return
        self._theme = self._document.snapshot()
        self._sync_canvas()
        self._emit()
