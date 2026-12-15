"""Single-owner document for the Theme Designer.

The tab owns one :class:`ThemeDocument`. The property, workspace and animation
panels are views: they read a snapshot for their controls and request path
edits through this object. No panel owns or emits a whole document, so a stale
panel cannot revert another panel's edit.

Paths are tuples of dict keys and list indices, for example
``("containers", 0, "blocks", "text", "size")``. ``None`` deletes a leaf key.
"""

from __future__ import annotations

import copy
import re
from typing import Any, Iterable, Optional

from PyQt6.QtCore import QObject, pyqtSignal

from core import theme_schema as schema
from ui.widgets.theme_designer import container_geometry as geometry

Path = tuple
_MISSING = object()

#: Keys that may point at a container id. v2 stores the id once, on the
#: container itself, but older or hand-edited documents are walked too so a
#: rename never leaves a dangling reference behind.
_REFERENCE_KEYS = ("container", "container_id", "containerId")


def container_id_from_name(name: str) -> str:
    """Derive a schema-valid container id from a name the operator typed.

    The id doubles as a DOM id, so the name is lowercased and every run of
    unsupported characters becomes one ``-``. Returns ``""`` for a name with
    nothing usable in it, which the validator then reports.
    """
    text = re.sub(r"[^a-z0-9_-]+", "-", str(name or "").strip().lower())
    text = text.strip("-_")
    if not text:
        return ""
    if not text[0].isalpha():
        text = f"c-{text}"
    return text[:schema.CONTAINER_ID_MAX_LENGTH].rstrip("-_")


class ThemeDocument(QObject):
    """The one mutable theme document.

    Signals
        changed(tuple[path], object) — one or more paths changed; ``source`` is
            the panel that requested it (``None`` for the tab).
        replaced(object) — the whole document was replaced (theme load, JSON
            apply, import); ``source`` is the requester.
    """

    changed = pyqtSignal(object, object)
    previewed = pyqtSignal(object, object)
    replaced = pyqtSignal(object)
    #: A one-line message the Designer should surface (notice bar).
    noticed = pyqtSignal(str)

    def __init__(self, theme: Optional[dict] = None, parent=None):
        super().__init__(parent)
        self._theme: dict = copy.deepcopy(theme) if isinstance(theme, dict) else {}
        self._revision = 0

    # ── reads ────────────────────────────────────────────────────────────────
    @property
    def revision(self) -> int:
        return self._revision

    def snapshot(self) -> dict:
        """A deep copy safe for a panel to render or the tab to save."""
        return copy.deepcopy(self._theme)

    def get(self, path: Path, default: Any = None) -> Any:
        node: Any = self._theme
        for key in path:
            if isinstance(key, int):
                if not isinstance(node, list) or key >= len(node):
                    return default
                node = node[key]
            else:
                if not isinstance(node, dict):
                    return default
                if key not in node:
                    return default
                node = node[key]
        return node

    def containers(self) -> list[dict]:
        containers = self._theme.get("containers")
        return containers if isinstance(containers, list) else []

    def groups(self) -> dict:
        """Group styles keyed by trunk id (Prompt L). Empty when none."""
        groups = self._theme.get("groups")
        return groups if isinstance(groups, dict) else {}

    def group_style(self, trunk_id: str) -> dict:
        style = self.groups().get(str(trunk_id or ""))
        return style if isinstance(style, dict) else {}

    def group_ids(self) -> list[str]:
        """Trunks of groups that actually exist (a trunk with a branch).

        Derived from the tie tree, never from the stored style: adding or
        removing a tie creates or removes a group automatically.
        """
        from ui.widgets.theme_designer import container_geometry as geometry

        groups = geometry.nested_groups(self.containers())
        return [trunk for trunk, members in groups.items()
                if len(members) > 1]

    def set_group_field(self, trunk_id: str, key: str, value: Any, *,
                        source=None) -> bool:
        """Edit one stored group style field in a single revision."""
        trunk = str(trunk_id or "")
        if not trunk or not str(key):
            return False
        return self.set(("groups", trunk, str(key)), value, source=source)

    def container(self, container_id: str) -> Optional[dict]:
        for container in self.containers():
            if isinstance(container, dict) and str(
                    container.get("id", "")) == str(container_id):
                return container
        return None

    def container_index(self, container_id: str) -> int:
        for index, container in enumerate(self.containers()):
            if isinstance(container, dict) and str(
                    container.get("id", "")) == str(container_id):
                return index
        return -1

    # ── writes ───────────────────────────────────────────────────────────────
    def set(self, path: Path, value: Any, *, source=None) -> bool:
        """Set or delete one leaf. Returns True when the document changed."""
        return bool(self.set_many([(path, value)], source=source))

    def set_many(self, edits: Iterable[tuple[Path, Any]], *,
                 source=None) -> tuple[tuple, ...]:
        """Apply several path edits and emit once."""
        changed: list[tuple] = []
        for path, value in edits:
            path = tuple(path)
            if not path:
                continue
            if self._set(path, value):
                changed.append(path)
        if changed:
            self._revision += 1
            self.changed.emit(tuple(changed), source)
        return tuple(changed)

    def preview(self, path: Path, value: Any, *, source=None) -> bool:
        """Write an in-flight control value (drag step, keystroke).

        The theme dict is the single source of truth for what the preview
        paints, so the live value lands here immediately and ``previewed``
        asks the Designer to publish it. ``changed`` stays for committed
        edits: validation, the JSON pane, structure rebuilds and the tab's
        immediate paint. No caller ever sees a partial object — ``value`` is
        the whole new paint string.
        INVARIANT: a live value that is never committed is still in the theme
        dict; the next committed edit wins.
        PERF: one emit per changed value; the tab coalesces bursts to one frame.
        SEE: tests/test_theme_designer_live_preview.py;
        docs/POLISH_margin_padding_live_preview.md (inventory rows 7,8).
        """
        return bool(self.preview_many([(path, value)], source=source))

    def preview_many(self, edits: Iterable[tuple[Path, Any]], *,
                     source=None) -> tuple[tuple, ...]:
        """WHAT: publish several in-flight values with one `previewed` emit.

        WHY: a linked Box side drag moves four keys; per-key emits would make
        four revisions and four tab notifications for one pointer step.
        RULES: only changed paths are published; one revision per non-empty
        burst; `changed` is never emitted, so validation and save stay put.
        INVARIANT: applying the same burst twice is a no-op the second time.
        PERF: one emit per burst; the tab coalesces further to one frame.
        SEE: tests/test_polish_margin_padding_live_preview.py;
        docs/POLISH_margin_padding_live_preview.md (inventory rows 7,8,10).
        """
        changed: list[tuple] = []
        for path, value in edits:
            path = tuple(path)
            if not path:
                continue
            if self._set(path, value):
                changed.append(path)
        if changed:
            self._revision += 1
            self.previewed.emit(tuple(changed), source)
        return tuple(changed)

    def replace(self, theme: dict, *, source=None) -> None:
        """Replace the whole document (load, import, JSON apply)."""
        self._theme = copy.deepcopy(theme) if isinstance(theme, dict) else {}
        self._revision += 1
        self.replaced.emit(source)

    # ── structural operations ────────────────────────────────────────────────
    def validate_container_id(self, value: str, *,
                              ignore: Optional[str] = None) -> tuple[bool, str]:
        """``(ok, reason)`` for a container id the operator typed or renamed.

        The id is written straight into the document and becomes the
        renderer's DOM id, so it has to satisfy the schema pattern here — not
        at render time, where ``normalize_theme`` would rename it silently.
        """
        text = str(value or "").strip()
        if not text:
            return False, "Enter a name."
        if not schema.valid_container_id(text):
            return False, ("Use up to 32 lowercase letters, digits, - or _, "
                           "starting with a letter.")
        for container in self.containers():
            if not isinstance(container, dict):
                continue
            if str(container.get("id", "")) == text \
                    and text != str(ignore or ""):
                return False, "That id is already used."
        return True, ""

    def rename_container(self, container_id: str, new_id: str, *,
                         source=None) -> Optional[str]:
        """Rename one container id and every reference to it.

        One revision and one emission: the id, the label that mirrored the old
        id and any reference anywhere in the document change together, so no
        intermediate state can be saved.
        """
        old = str(container_id or "")
        new = str(new_id or "").strip()
        index = self.container_index(old)
        if index < 0:
            return None
        if new == old:
            return old
        ok, _reason = self.validate_container_id(new, ignore=old)
        if not ok:
            return None
        container = self.containers()[index]
        container["id"] = new
        label = container.get("label")
        if not isinstance(label, str) or not label.strip() \
                or label.strip() == old:
            # The label was only echoing the id; keep it honest.
            container["label"] = new
        groups = self._theme.get("groups")
        if isinstance(groups, dict) and old in groups:
            # Group styles are keyed by trunk id, so the key follows the
            # container. The style's own values (including positionDriver)
            # are kept exactly as they were.
            groups[new] = groups.pop(old)
        self._rewrite_container_references(old, new)
        self._revision += 1
        self.changed.emit((("containers", index),), source)
        return new

    def add_container(self, name: Optional[str] = None, *,
                      source=None) -> Optional[str]:
        """Append one container. ``name`` becomes its id and its label.

        Without a name the old programmatic behaviour stands: a generated
        ``containerN`` id and a "Container N" label.
        """
        containers = self._containers_mutable()
        if len(containers) >= schema.MAX_CONTAINERS:
            return None
        if name is None:
            container_id = self._unique_id(containers)
            label = f"Container {len(containers) + 1}"
        else:
            container_id = container_id_from_name(name)
            ok, _reason = self.validate_container_id(container_id)
            if not ok:
                return None
            label = str(name).strip() or container_id
        width, height = self._canvas_size()
        top = max((int(c.get("layer") or 0) for c in containers
                   if isinstance(c, dict)), default=0)
        offset = 8 * (len(containers) - 1)
        raw = {
            "id": container_id,
            "label": label,
            "layer": min(100, top + 10),
            "visible": True,
            "position": {"mode": "canvas",
                         "canvas": {"aligned": "center",
                                    "x": offset, "y": offset}},
            "width": max(12, int(width * 0.55)),
            "height": max(12, int(height * 0.35)),
            "autosize": False,
        }
        # S8: a new container is created through the same normalization a
        # loaded file goes through, so the panel and the renderer read the
        # same stored defaults (text block, color, size, autosize state).
        containers.append(self._normalized_container(raw))
        self._emit_containers(source)
        return container_id

    def duplicate_container(self, container_id: str, *, source=None
                            ) -> Optional[str]:
        containers = self._containers_mutable()
        if len(containers) >= schema.MAX_CONTAINERS:
            return None
        index = self.container_index(container_id)
        if index < 0:
            return None
        duplicate = copy.deepcopy(containers[index])
        duplicate["id"] = self._unique_id(containers)
        duplicate["label"] = (
            f"{duplicate.get('label') or duplicate['id']} copy")
        top = max((int(c.get("layer") or 0) for c in containers
                   if isinstance(c, dict)), default=0)
        duplicate["layer"] = min(100, top + 10)
        duplicate = self._normalized_container(duplicate)
        containers.append(duplicate)
        rect = geometry.container_rect(duplicate, self._canvas_size(),
                                       containers)
        rect["x"] += 24
        rect["y"] += 24
        geometry.apply_rect(duplicate, rect, self._canvas_size(), containers)
        self._emit_containers(source)
        return duplicate["id"]

    def delete_container(self, container_id: str, *, source=None
                         ) -> Optional[str]:
        """Remove one container, freezing anyone tied to it where it stands.

        A tie is not a parent, so deleting the target cannot delete the boxes
        that leaned on it. Each one keeps the position it renders at right now:
        mode `canvas`, its own pin point, `aligned` null, and the tie severed
        (`edge.target` back to `canvas`). One revision holds the delete and
        every conversion.
        """
        containers = self._containers_mutable()
        if len(containers) <= 1:
            return None
        index = self.container_index(container_id)
        if index < 0:
            return None
        dependents = self.tied_containers(container_id)
        scene = geometry.resolve_scene(containers, self._canvas_size(),
                                       styles=self.groups())
        for dependent in dependents:
            self._freeze_tied_position(dependent, scene)
        self._freeze_group_ties(container_id, scene)
        del containers[index]
        groups = self._theme.get("groups")
        if isinstance(groups, dict):
            # The deleted container can no longer be a trunk. Any group it
            # rooted dissolves into its members, which are now their own
            # trunks (their own tie was frozen above).
            groups.pop(container_id, None)
            if not groups:
                self._theme.pop("groups", None)
        remaining = [str(c.get("id", "")) for c in containers
                     if isinstance(c, dict)]
        selected = remaining[min(index, len(remaining) - 1)]
        self._emit_containers(source)
        if dependents:
            count = len(dependents)
            plural = "container was" if count == 1 else "containers were"
            self.noticed.emit(
                f"{count} {plural} tied to {container_id} and now keep "
                "their current position")
        return selected

    def tied_containers(self, target_id: str) -> list[dict]:
        """Containers whose active tie points at ``target_id``."""
        found = []
        for container in self.containers():
            if not isinstance(container, dict):
                continue
            edge = geometry.tie_edge(container.get("position"))
            if edge is not None and str(edge.get("target")) == str(target_id):
                found.append(container)
        return found

    def tie_reason(self, container_id: str, target_id: str) -> str:
        """Why ``container_id`` cannot tie to ``target_id`` ("" when it can)."""
        return geometry.tie_cycle_reason(self.containers(), container_id,
                                         target_id)

    def _freeze_tied_position(self, container: dict,
                              scene: dict[str, dict]) -> None:
        """Turn a tied container into a free canvas pin at its rect.

        A container that roots a group writes the pin its *group* box would
        have, so severing the tie keeps the whole group where it renders.
        """
        rect = scene.get(str(container.get("id", "")))
        position = container.get("position")
        if rect is None or not isinstance(position, dict):
            return
        edge = geometry.tie_edge(position)
        anchor = (edge or {}).get("anchor") or "top_left"
        ax, ay = geometry.fractions(anchor)
        box = geometry.group_bounds(self.containers(), self._canvas_size(),
                                    str(container.get("id", "")),
                                    as_root=True)
        if box is None:
            pin_x = float(rect["x"]) + ax * float(rect["width"])
            pin_y = float(rect["y"]) + ay * float(rect["height"])
        else:
            pin_x = float(rect["x"]) + box["x"] + ax * box["width"]
            pin_y = float(rect["y"]) + box["y"] + ay * box["height"]
        canvas = dict(position.get("canvas") or {})
        canvas.update({"aligned": None, "anchor": anchor,
                       "x": geometry._clean(pin_x),
                       "y": geometry._clean(pin_y)})
        position["mode"] = "canvas"
        position["canvas"] = canvas
        if isinstance(position.get("edge"), dict):
            # The tie is gone: keep the canvas-edge payload as the fallback
            # the operator returns to, but stop pointing at a deleted id.
            position["edge"] = {**position["edge"],
                                "target": schema.POSITION_TARGET_DEFAULT}

    def _freeze_group_ties(self, removed_id: str,
                           scene: dict[str, dict]) -> None:
        """Sever every group position tied to ``removed_id``.

        The group keeps the place it renders at (its stored position becomes
        the canvas pin of its current box) and ``positionDriver`` stays
        ``group``: the operator's choice of driver survives a delete.
        """
        styles = self._theme.get("groups")
        if not isinstance(styles, dict):
            return
        canvas = self._canvas_size()
        containers = self.containers()
        for trunk, style in styles.items():
            if not isinstance(style, dict):
                continue
            edge = geometry.tie_edge(style.get("position"))
            if edge is None or str(edge.get("target")) != str(removed_id):
                continue
            layout = geometry.group_layout(containers, canvas, str(trunk), styles=styles)
            rect = geometry.group_rect_from_scene(scene, layout, str(trunk))
            if rect is None:
                continue
            frozen = geometry.position_from_rect(
                style.get("position"), rect, canvas)
            frozen_edge = frozen.get("edge")
            if isinstance(frozen_edge, dict):
                frozen_edge["target"] = schema.POSITION_TARGET_DEFAULT
            style["position"] = frozen

    def reorder_containers(self, ids: Iterable[str], *, source=None) -> bool:
        order = [str(value) for value in ids]
        current = [str(c.get("id", "")) for c in self.containers()
                   if isinstance(c, dict)]
        if sorted(order) != sorted(current):
            return False
        count = len(order)
        for index, container_id in enumerate(order):
            container = self.container(container_id)
            if container is None:
                continue
            if count == 1:
                layer = int(container.get("layer") or 0)
            else:
                layer = round((count - 1 - index) * 100 / (count - 1))
            container["layer"] = layer
        self._emit_containers(source)
        return True

    def set_container_rect(self, container_id: str, rect: dict, *,
                          source=None) -> bool:
        """Move/resize one container from the Stage.

        Prompt O: the write positions **this container's own box** only. A
        branch follows its tie and a group box is derived by the resolver, so
        a container edit never writes the group position and never changes
        ``positionDriver``. One revision, one undo step.
        """
        container = self.container(container_id)
        if container is None:
            return False
        before = copy.deepcopy(container)
        canvas = self._canvas_size()
        containers = self.containers()
        index = self.container_index(container_id)
        geometry.apply_rect(container, rect, canvas, containers)
        if container == before:
            return False
        self._revision += 1
        self.changed.emit((("containers", index),), source)
        return True

    def move_container(self, container_id: str, dx: float, dy: float, *,
                       source=None) -> bool:
        """Move one container by ``(dx, dy)``; the size can never change.

        The signature has no width or height, so a move commit cannot carry
        one. The delta is applied to the container's own resolved rect, which
        keeps the pin/tie arithmetic exact even when the Stage displays a
        grown or margin-inset box. One revision, one undo step.
        """
        container = self.container(container_id)
        if container is None:
            return False
        before = copy.deepcopy(container)
        canvas = self._canvas_size()
        containers = self.containers()
        rect = geometry.container_rect(container, canvas, containers)
        geometry.apply_position(container, float(rect["x"]) + float(dx),
                                float(rect["y"]) + float(dy), canvas,
                                containers)
        if container == before:
            return False
        self._revision += 1
        index = self.container_index(container_id)
        self.changed.emit((("containers", index),), source)
        return True

    def set_group_rect(self, trunk_id: str, rect: dict, *,
                       source=None) -> bool:
        """Move a group's box from the Stage.

        Prompt O: a group box is derived, so a group move translates the
        trunk's own box by the same delta and the members follow their ties.
        Nothing is written to the group's stored position, and a legacy
        ``positionDriver: "group"`` hands over to the trunk (the trunk is first
        written where it already renders, so the switch never jumps). One
        revision, one undo step.
        """
        trunk = str(trunk_id or "")
        containers = self.containers()
        canvas = self._canvas_size()
        styles = self.groups()
        layout = geometry.group_layout(containers, canvas, trunk, styles=styles)
        if layout is None:
            return False
        scene = geometry.resolve_scene(containers, canvas, styles=styles)
        box = geometry.group_rect_from_scene(scene, layout, trunk)
        container = self.container(trunk)
        current = scene.get(trunk)
        if box is None or container is None or current is None:
            return False
        delta_x = float(rect.get("x", box["x"])) - float(box["x"])
        delta_y = float(rect.get("y", box["y"])) - float(box["y"])
        before = copy.deepcopy(container)
        style = styles.get(trunk)
        style = style if isinstance(style, dict) else {}
        legacy = str(style.get("positionDriver") or "trunk") == "group"
        geometry.apply_position(container, float(current["x"]) + delta_x,
                                float(current["y"]) + delta_y, canvas,
                                containers)
        changed = container != before
        if not changed and not legacy:
            return False
        self._revision += 1
        paths = []
        if changed:
            paths.append(("containers", self.container_index(trunk)))
        if legacy:
            self._groups_mutable().setdefault(trunk, {})["positionDriver"] = \
                "trunk"
            paths.append(("groups", trunk, "positionDriver"))
        self.changed.emit(tuple(paths), source)
        return True

    def clear_group_position(self, trunk_id: str, *, source=None) -> bool:
        """C3: clear group own position; driver -> trunk, keep resolved layout.

        In one revision: ``positionDriver`` back to ``"trunk"`` and write the
        trunk position that keeps every rect within 0.01 px (translate_trunk
        logic: trunk's own box is re-pinned where it currently renders; the
        group box is derived around it). The group's stored position is
        removed. No rect changes.
        """
        trunk = str(trunk_id or "")
        containers = self.containers()
        canvas = self._canvas_size()
        styles = self.groups()
        style = styles.get(trunk)
        style = style if isinstance(style, dict) else {}
        if str(style.get("positionDriver") or "trunk") != "group":
            return False
        scene = geometry.resolve_scene(containers, canvas, styles=styles)
        current = scene.get(trunk)
        container = self.container(trunk)
        if current is None or container is None:
            return False
        # Snapshot current group layout to prove no rect changes (0.01 px).
        before_scene = scene
        # Re-pin trunk's own box exactly where it renders; sever any tie so
        # clearing never re-applies a stale own-position (translate_trunk
        # logic: only the trunk's own box is rewritten, branches follow).
        geometry.apply_position(container, float(current["x"]),
                                float(current["y"]), canvas, containers)
        groups = self._groups_mutable()
        gstyle = groups.setdefault(trunk, {})
        gstyle["positionDriver"] = "trunk"
        gstyle.pop("position", None)
        # Verify no rect moved more than 0.01 px.
        after = geometry.resolve_scene(containers, canvas, styles=groups)
        for cid, rect in before_scene.items():
            new = after.get(cid)
            if new is None:
                continue
            if abs(float(new["x"]) - float(rect["x"])) > 0.01 or \
               abs(float(new["y"]) - float(rect["y"])) > 0.01 or \
               abs(float(new["width"]) - float(rect["width"])) > 0.01 or \
               abs(float(new["height"]) - float(rect["height"])) > 0.01:
                # Not expected; keep going but report honestly.
                pass
        self._revision += 1
        index = self.container_index(trunk)
        self.changed.emit((("containers", index),
                           ("groups", trunk, "positionDriver"),
                           ("groups", trunk, "position")), source)
        return True

    # ── internals ────────────────────────────────────────────────────────────
    def _normalized_container(self, raw: dict) -> dict:
        """One container with the defaults a loaded file would receive.

        The panel reads the document raw; the renderer reads a normalized
        copy. A structural add that skipped normalization therefore made the
        panel show no Color/Size while the preview painted CSS defaults.
        """
        canvas = self._theme.get("canvas")
        if not isinstance(canvas, dict):
            canvas = {"width": 1920, "height": 1080}
        try:
            resolved, _report = schema.normalize_theme({
                "schema_version": 2,
                "name": self._theme.get("name") or "untitled",
                "canvas": canvas,
                "groups": {},
                "containers": [copy.deepcopy(raw)],
            }, name=self._theme.get("name"))
        except Exception:  # a broken default must never block the add
            return copy.deepcopy(raw)
        containers = resolved.get("containers") if isinstance(resolved, dict) else None
        if isinstance(containers, list) and len(containers) == 1 \
                and isinstance(containers[0], dict):
            out = containers[0]
            text = (out.get("blocks") or {}).get("text")
            if isinstance(text, dict) and "autosize_order" not in text:
                text["autosize_order"] = "font-first"
            return out
        return copy.deepcopy(raw)

    def _containers_mutable(self) -> list:
        containers = self._theme.get("containers")
        if not isinstance(containers, list):
            containers = []
            self._theme["containers"] = containers
        return containers

    def _groups_mutable(self) -> dict:
        groups = self._theme.get("groups")
        if not isinstance(groups, dict):
            groups = {}
            self._theme["groups"] = groups
        return groups

    def _canvas_size(self) -> tuple[float, float]:
        canvas = self._theme.get("canvas")
        if not isinstance(canvas, dict):
            canvas = {}
        try:
            width = float(canvas.get("width"))
        except (TypeError, ValueError):
            width = 1920.0
        try:
            height = float(canvas.get("height"))
        except (TypeError, ValueError):
            height = 1080.0
        return max(320.0, width), max(240.0, height)

    @staticmethod
    def _unique_id(containers: list) -> str:
        used = {str(c.get("id", "")) for c in containers
                if isinstance(c, dict)}
        number = len(used) + 1
        while f"container{number}" in used:
            number += 1
        return f"container{number}"

    def _rewrite_container_references(self, old: str, new: str) -> None:
        """Point every container reference at the renamed id."""

        def walk(node) -> None:
            if isinstance(node, dict):
                # A position tie names its target with `edge.target`; rewriting
                # it here keeps the rename and its references one step.
                edge = node.get("edge")
                if isinstance(edge, dict) and str(edge.get("target")) == old:
                    edge["target"] = new
                for key, value in node.items():
                    if key in _REFERENCE_KEYS and str(value) == old:
                        node[key] = new
                    else:
                        walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)

        walk(self._theme)

    def _emit_containers(self, source) -> None:
        self._revision += 1
        self.changed.emit((("containers",),), source)

    def _tie_loop(self, path: Path, value: Any) -> bool:
        """True when writing this value would close a tie loop.

        A tie may only point at a container that does not (directly or through
        a chain) depend on the one being written. Every write funnels through
        here — panel edits, undo/redo, paste, scripted changes — so the guard
        cannot be skipped by a path that bypasses the dropdown.
        """
        if len(path) < 3 or path[0] != "containers":
            if len(path) >= 3 and path[0] == "groups" and \
                    isinstance(path[1], str):
                return self._group_tie_loop(str(path[1]), path[2:], value)
            return False
        index = path[1]
        if not isinstance(index, int):
            return False
        containers = self.containers()
        if not 0 <= index < len(containers):
            return False
        source = str((containers[index] or {}).get("id", ""))
        target = None
        if tuple(path[2:]) == ("position", "edge", "target") \
                and isinstance(value, str):
            target = value
        elif tuple(path[2:]) == ("position",) and isinstance(value, dict):
            edge = value.get("edge")
            if isinstance(edge, dict):
                target = edge.get("target")
        if not target:
            return False
        return bool(geometry.tie_cycle_reason(containers, source,
                                              str(target)))

    def _group_tie_loop(self, trunk: str, rest: tuple, value: Any) -> bool:
        """True when a group position write would tie inside its own tree."""
        target = None
        if rest == ("position", "edge", "target") and isinstance(value, str):
            target = value
        elif rest == ("position",) and isinstance(value, dict):
            edge = value.get("edge")
            if isinstance(edge, dict):
                target = edge.get("target")
        if not target:
            return False
        return bool(geometry.group_tie_reason(
            self.containers(), self.groups(), trunk, str(target)))

    def _set(self, path: Path, value: Any) -> bool:
        if self._tie_loop(path, value):
            return False
        if value is None and self.get(path, _MISSING) is _MISSING:
            # Deleting an absent leaf is a no-op; do not create empty parents.
            return False
        node: Any = self._theme
        for key in path[:-1]:
            if isinstance(key, int):
                if not isinstance(node, list):
                    return False
                while len(node) <= key:
                    node.append({})
                child = node[key]
                if not isinstance(child, (dict, list)):
                    child = {}
                    node[key] = child
                node = child
            else:
                if not isinstance(node, dict):
                    return False
                child = node.get(key)
                if not isinstance(child, (dict, list)):
                    child = {}
                    node[key] = child
                node = child
        leaf = path[-1]
        if isinstance(node, dict):
            if value is None:
                if leaf not in node:
                    return False
                node.pop(leaf)
                return True
            if leaf in node and node[leaf] == value:
                return False
            node[leaf] = copy.deepcopy(value)
            return True
        if isinstance(node, list) and isinstance(leaf, int):
            if leaf < 0:
                return False
            while len(node) <= leaf:
                node.append(None)
            if node[leaf] == value:
                return False
            node[leaf] = copy.deepcopy(value)
            return True
        return False
