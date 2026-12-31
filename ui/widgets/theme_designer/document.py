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
    #: The undo/redo availability or names changed (menus follow it).
    history_changed = pyqtSignal()

    #: Entries kept. Each entry is a patch list, not a theme snapshot.
    UNDO_LIMIT = 200
    #: A burst of the same control inside this window is one entry.
    UNDO_MERGE_MS = 600

    def __init__(self, theme: Optional[dict] = None, parent=None):
        super().__init__(parent)
        self._theme: dict = copy.deepcopy(theme) if isinstance(theme, dict) else {}
        self._revision = 0
        # Undo/redo: one entry per user action, each a list of
        # (path, old, new) patches captured at the commit point.
        self._undo: list[dict] = []
        self._redo: list[dict] = []
        self._history_applying = False
        # Baseline of a structural operation, set by _begin_structure.
        self._history_base: Optional[tuple] = None
        # The entry the saved theme sits at (None: the base state). Identity,
        # not a stack length: undo followed by a different edit must stay
        # dirty, and a burst must not merge into the saved step.
        self._saved_entry: Optional[dict] = None
        self._saved_evicted = False
        # First pre-preview value per path: a preview writes into the theme,
        # so the later commit must patch from here, not from the preview.
        self._preview_origin: dict[tuple, Any] = {}
        self._migrate_group_positions()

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
        patches: list[tuple] = []
        for path, value in edits:
            path = tuple(path)
            if not path:
                continue
            old = self.get(path, _MISSING)
            if old is not _MISSING:
                old = copy.deepcopy(old)
            # A preview already wrote this path; its pre-preview value is the
            # real "old" for undo, and the commit still counts as one action
            # even when the preview wrote the committed value already.
            had_origin = path in self._preview_origin
            origin = self._preview_origin.pop(path, _MISSING)
            did_set = self._set(path, value)
            new = copy.deepcopy(self.get(path, _MISSING))
            if did_set:
                changed.append(path)
            if did_set or (had_origin and origin != new):
                patch_old = origin if had_origin else old
                if patch_old != new or (patch_old is _MISSING) != (new is _MISSING):
                    patches.append((path, patch_old, new))
        if changed or patches:
            self._revision += 1
            # INTENDED: the inverse patch is captured here, at the one commit
            # point, before anything can observe the new value.
            self._record("edit", patches,
                         merge=self._merge_key(patches, source))
            if changed:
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
            if path not in self._preview_origin:
                origin = self.get(path, _MISSING)
                self._preview_origin[path] = (
                    _MISSING if origin is _MISSING else copy.deepcopy(origin))
            if self._set(path, value):
                changed.append(path)
        if changed:
            self._revision += 1
            self.previewed.emit(tuple(changed), source)
        return tuple(changed)

    def replace(self, theme: dict, *, source=None) -> None:
        """Replace the whole document (load, import, JSON apply).

        KOSHER-DECIDES: a theme load or switch clears both history stacks.
        Save does not (mark_saved only moves the clean marker).
        """
        self._theme = copy.deepcopy(theme) if isinstance(theme, dict) else {}
        self._migrate_group_positions()
        self.clear_history()
        self._revision += 1
        self.replaced.emit(source)

    # ── undo / redo ──────────────────────────────────────────────────────────
    # INTENDED: one entry per user action, each the list of (path, old, new)
    # patches of that action. Applying an entry is one atomic revision.
    # INVARIANT: undo and redo are not entries themselves; a new edit clears
    # the redo stack; a preview is never an entry.
    # PERF: one patch list per edit, no theme snapshot, bounded by UNDO_LIMIT.

    def can_undo(self) -> bool:
        return bool(self._undo)

    def can_redo(self) -> bool:
        return bool(self._redo)

    def undo_name(self) -> str:
        return self._undo[-1]["name"] if self._undo else ""

    def redo_name(self) -> str:
        return self._redo[-1]["name"] if self._redo else ""

    def clear_history(self) -> None:
        had = bool(self._undo or self._redo)
        self._undo.clear()
        self._redo.clear()
        self._preview_origin.clear()
        self._saved_entry = None
        self._saved_evicted = False
        if had:
            self.history_changed.emit()

    def mark_saved(self) -> None:
        """The current state is the saved one (identity, not a position)."""
        self._saved_entry = self._undo[-1] if self._undo else None
        self._saved_evicted = False

    def is_modified(self) -> bool:
        """True when the current state is not the saved one.

        The saved state is the entry object on top of the stack when save ran
        (None for the base state). Undo and redo move entries between the two
        stacks without changing their identity, so returning to the saved
        entry reads clean again. Once the saved entry is dropped by the cap
        it can never be reached, so the document stays modified.
        """
        if self._saved_evicted:
            return True
        current = self._undo[-1] if self._undo else None
        return current is not self._saved_entry

    def _merge_key(self, patches: list, source) -> str:
        if not patches:
            return ""
        return f"{id(source)}:" + ",".join(
            ".".join(str(part) for part in path) for path, _o, _n in patches)

    def _record(self, name: str, patches: list, merge: str = "") -> None:
        if self._history_applying or not patches:
            return
        import time as _time
        entry = {"name": name,
                 "patches": [(path, old, new) for path, old, new in patches],
                 "time": _time.monotonic(), "merge": merge}
        last = self._undo[-1] if self._undo else None
        # Never merge into the saved step: extending its patches would change
        # the state it stands for and make the dirty flag lie.
        if merge and last is not None and last is not self._saved_entry \
                and last.get("merge") == merge \
                and entry["time"] - last["time"] <= self.UNDO_MERGE_MS / 1000:
            # A stepper hold, wheel burst or scrub: one entry.
            last["patches"].extend(entry["patches"])
            last["time"] = entry["time"]
        else:
            self._undo.append(entry)
            if len(self._undo) > self.UNDO_LIMIT:
                dropped = self._undo.pop(0)
                if dropped is self._saved_entry:
                    self._saved_evicted = True
        self._redo.clear()
        self.history_changed.emit()

    def _begin_structure(self) -> None:
        """Baseline containers+groups before an in-place structural edit."""
        if self._history_base is None and not self._history_applying:
            self._history_base = (
                copy.deepcopy(self._theme.get("containers")),
                copy.deepcopy(self._theme.get("groups")))

    def _capture_structure(self) -> None:
        base = self._history_base
        self._history_base = None
        if base is None or self._history_applying:
            return
        patches = []
        for key, old in zip(("containers", "groups"), base):
            new = self._theme.get(key)
            if old != new:
                patches.append(((key,), old, copy.deepcopy(new)))
        # A structural entry is coarse on purpose: the mutators edit the
        # subtrees in place, and only a rare create/delete/rename gets here.
        self._record("structure", patches)

    def _apply_patches(self, patches: list, forward: bool) -> None:
        pairs = patches if forward else list(reversed(patches))
        for path, old, new in pairs:
            value = new if forward else old
            self._set(path, None if value is _MISSING else copy.deepcopy(value))

    def undo(self) -> bool:
        if not self._undo or self._history_applying:
            return False
        entry = self._undo.pop()
        self._preview_origin.clear()
        self._history_applying = True
        try:
            self._apply_patches(entry["patches"], forward=False)
        finally:
            self._history_applying = False
        self._redo.append(entry)
        self._break_merge()
        self._revision += 1
        self.changed.emit(tuple(path for path, _o, _n in entry["patches"]),
                          None)
        self.history_changed.emit()
        return True

    def redo(self) -> bool:
        if not self._redo or self._history_applying:
            return False
        entry = self._redo.pop()
        self._preview_origin.clear()
        self._history_applying = True
        try:
            self._apply_patches(entry["patches"], forward=True)
        finally:
            self._history_applying = False
        self._undo.append(entry)
        self._break_merge()
        self._revision += 1
        self.changed.emit(tuple(path for path, _o, _n in entry["patches"]),
                          None)
        self.history_changed.emit()
        return True

    def _break_merge(self) -> None:
        """The next edit starts a new entry, never joins the restored one.

        A burst merge after an undo or redo would fold two user actions into
        one entry, so one Ctrl+Z would reverse both.
        """
        if self._undo:
            self._undo[-1]["merge"] = ""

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
        self._begin_structure()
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
            # container. The style's own values are kept exactly as they were.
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
        self._begin_structure()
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
        self._begin_structure()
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
        self._begin_structure()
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

    def _migrate_group_positions(self) -> None:
        """Fold a legacy group position into its trunk's own tie.

        Old files (the operator's template among them) store a group tie on
        ``groups.<trunk>.position`` with ``positionDriver: "group"``. The
        renderers still read it, but the designer's one group tree does not,
        so such a file showed no parent boundary and no list entry. On load
        the payload moves to the trunk container (same target, same points,
        X/Y solved so every rendered rect stays), and the group payload is
        removed. Nothing is written to disk here; a save persists the new
        shape.
        """
        groups = self._theme.get("groups")
        if not isinstance(groups, dict) or not groups:
            return
        trunks = [str(trunk) for trunk, style in groups.items()
                  if isinstance(style, dict)
                  and str(style.get("positionDriver") or "trunk") == "group"]
        if not trunks:
            return
        canvas = self._canvas_size()
        containers = self.containers()
        original = geometry.resolve_scene(containers, canvas, styles=groups)
        for trunk in trunks:
            style = groups.get(trunk)
            if not isinstance(style, dict):
                continue
            stored = style.get("position")
            stored = copy.deepcopy(stored) if isinstance(stored, dict) else {}
            container = self.container(trunk)
            if container is None:
                style.pop("position", None)
                style.pop("positionDriver", None)
                continue
            rect = original.get(trunk) or geometry.container_rect(
                container, canvas, containers)
            edge = geometry.tie_edge(stored)
            target = str((edge or {}).get("target")
                         or schema.POSITION_TARGET_DEFAULT)
            target_rect = None
            if edge is not None and target != schema.POSITION_TARGET_DEFAULT:
                if str(edge.get("targetKind") or "container") == "group":
                    layout = geometry.any_group_layout(containers, canvas,
                                                       target, styles=groups)
                    target_rect = geometry.group_rect_from_scene(
                        original, layout, target, use_scene=True)
                else:
                    target_rect = original.get(target)
                if target_rect is None:
                    # A dangling target renders through the canvas fallback;
                    # make that explicit so the solved X/Y are canvas offsets.
                    stored["edge"] = {**stored["edge"], "target": "canvas"}
            if geometry.position_model(stored) is not None:
                container["position"] = geometry.position_from_rect(
                    stored, rect, canvas, target_rect=target_rect)
            else:
                geometry.apply_position(container, float(rect["x"]),
                                        float(rect["y"]), canvas, containers)
            style.pop("position", None)
            style.pop("positionDriver", None)
            # The legacy canvas (the point the group box was aligned to) is
            # the new referent; the grid validates it against the real box.
            legacy_canvas = stored.get("canvas")
            if isinstance(legacy_canvas, dict) and legacy_canvas:
                style["canvas"] = copy.deepcopy(legacy_canvas)
            if not style:
                groups.pop(trunk, None)
        # Every container keeps its rect. A group-box target can change shape
        # once another group has migrated, so correct any residual drift.
        for _ in range(3):
            scene = geometry.resolve_scene(containers, canvas, styles=groups)
            moved = [cid for cid, rect in original.items()
                     if cid in scene and any(
                         abs(float(scene[cid][key]) - float(rect[key])) > 0.01
                         for key in ("x", "y", "width", "height"))]
            if not moved:
                break
            for cid in moved:
                container = self.container(cid)
                if container is not None:
                    geometry.apply_position(
                        container, float(original[cid]["x"]),
                        float(original[cid]["y"]), canvas, containers)

    def reorder_containers(self, ids: Iterable[str], *, source=None) -> bool:
        self._begin_structure()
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
        a container edit never writes group state. One revision, one undo
        step.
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
        self._record("resize", [(("containers", index), before,
                                 copy.deepcopy(container))])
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
        self._record("move", [(("containers", index), before,
                               copy.deepcopy(container))])
        self.changed.emit((("containers", index),), source)
        return True

    def set_group_rect(self, trunk_id: str, rect: dict, *,
                       source=None) -> bool:
        """Move a group's box from the Stage.

        Prompt O: a group box is derived, so a group move translates the
        trunk's own box by the same delta and the members follow their ties.
        Nothing is written to group state. One revision, one undo step.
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
        geometry.apply_position(container, float(current["x"]) + delta_x,
                                float(current["y"]) + delta_y, canvas,
                                containers)
        if container == before:
            return False
        self._revision += 1
        self.changed.emit((("containers", self.container_index(trunk)),),
                          source)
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
        self._capture_structure()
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

    def _set(self, path: Path, value: Any) -> bool:
        if self._tie_loop(path, value):
            return False
        if value is None and self.get(path, _MISSING) is _MISSING:
            # Deleting an absent leaf is a no-op; do not create empty parents.
            return False
        node: Any = self._theme
        parents: list[tuple] = []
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
                parents.append((node, key))
                node = child
            else:
                if not isinstance(node, dict):
                    return False
                child = node.get(key)
                if not isinstance(child, (dict, list)):
                    child = {}
                    node[key] = child
                parents.append((node, key))
                node = child
        leaf = path[-1]
        if isinstance(node, dict):
            if value is None:
                if leaf not in node:
                    return False
                node.pop(leaf)
                # Restoring a value that did not exist must not leave the
                # empty parents the write created: prune empty dicts upward,
                # never list items.
                for parent, key in reversed(parents):
                    if not isinstance(parent, dict):
                        break
                    child = parent.get(key)
                    if not isinstance(child, dict) or child:
                        break
                    parent.pop(key)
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
