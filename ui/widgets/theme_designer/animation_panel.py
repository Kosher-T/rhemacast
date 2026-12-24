"""Stage 3 animation panel: phase cards with embedded ParamForm/Timeline.

Each of the four phases is an `AnimationPhaseCard`. Its editor area hosts a
registry-driven `ParamForm` for the animation in the slot. Every chosen
animation is an editable inline definition in the theme; a legacy reference is
resolved for display and converted on first edit (the tab converts the whole
document on load). `custom` also hosts a `Timeline` for its keyframes.
"""

from __future__ import annotations

import copy
from typing import Any, Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget,
)

from core import animation_elements
from core import animation_registry as registry
from core import theme_schema as schema
from core.constants import (
    ANIMATION_DURATION_MAX_MS,
    OVERLAP_IN_OFFSET_MAX_MS,
    OVERLAP_IN_OFFSET_MIN_MS,
    OVERLAP_IN_OFFSET_MS,
)
from core.motion_state import DEFAULT_MOTION
from core.theme_shared import load_family
from ui.theme_kit import (
    AnimationPhaseCard, ChoiceOption, ChipSelect, CompactDropdown,
    IconButton, InlineMessage, NumberField,
    PropertyRow, PropertySection, SplitEditor, Timeline,
)
from ui.widgets.theme_designer.document import ThemeDocument
from ui.widgets.theme_designer.param_form import ParamForm

def palette_pairs() -> list[tuple[str, str]]:
    return _palette()


def available_animations(theme: dict) -> dict:
    """Every definition a legacy slot may name, for the display-only read.

    Not a library the Designer offers: the dropdown lists types, and a chosen
    one is stored inline. This only resolves an old reference so it is shown
    and edited as its real definition instead of being dropped.
    """
    available: dict = {}
    available.update(registry.default_definitions())
    local = theme.get("animations") if isinstance(theme, dict) else None
    if isinstance(local, dict):
        available.update({name: raw for name, raw in local.items()
                          if isinstance(raw, dict)})
    return available


PHASES = (
    ("entry", "Entry"),
    ("transition_in", "Transition in"),
    ("sustain", "Sustain"),
    ("transition_out", "Transition out"),
    ("out", "Exit"),
)

#: The role each phase offers: what the animation does to the content.
PHASE_ROLES = {
    "entry": registry.ROLE_IN,
    "transition_in": registry.ROLE_IN,
    "sustain": registry.ROLE_SUSTAIN,
    "transition_out": registry.ROLE_OUT,
    "out": registry.ROLE_OUT,
}

#: The card already edits these on every phase; repeating them in the form was
#: the Stage 3 real-display duplicate-rows defect. Keyframes belong to Timeline.
CARD_OWNED_PARAMS = ("duration_ms", "easing", "keyframes")

TRACK_PHASE_VALUES = tuple(value for value, _label in PHASES)
PROPERTY_PHASES = PHASES
BORDER_DIRECTIONS = (
    ("clockwise", "Clockwise"),
    ("counterclockwise", "Counterclockwise"),
    ("start:top", "Start top"),
    ("start:right", "Start right"),
    ("start:bottom", "Start bottom"),
    ("start:left", "Start left"),
    ("start:top counterclockwise", "Start top, counterclockwise"),
    ("start:right counterclockwise", "Start right, counterclockwise"),
    ("start:bottom counterclockwise", "Start bottom, counterclockwise"),
    ("start:left counterclockwise", "Start left, counterclockwise"),
)
BORDER_DIRECTION_VALUES = tuple(value for value, _label in BORDER_DIRECTIONS)
TRACK_TIMING_DEFAULTS = {
    "duration_ms": 600,
    "easing": "ease-out",
}
#: Theme-level motion keys, their labels and option labels. The values and
#: defaults are the schema's, not a second table: ``schema`` imports them
#: from ``core.motion_state`` and this panel only chooses display labels.
MOTION_ROWS = (
    ("in_out", "In / out", (
        ("sequential", "Sequential"),
        ("overlap", "Overlap"),
    )),
    ("transition", "Transition", (
        ("sequential", "Sequential"),
        ("overlap", "Overlap"),
    )),
    ("deck_steps", "Deck steps", (
        ("out_in", "OUT then IN"),
        ("instant", "Instant in one deck"),
    )),
    ("sustain_when_cloaked", "While cloaked", (
        ("pause", "Pause sustain"),
        ("run", "Keep sustain running"),
    )),
)

MOTION_DEFAULTS = dict(DEFAULT_MOTION)
MOTION_VALUES = {key: tuple(value for value, _label in options)
                 for key, _label, options in MOTION_ROWS}


def _palette() -> list[tuple[str, str]]:
    family = load_family("palettes") or {}
    colors = family.get("colors") if isinstance(family, dict) else {}
    if not isinstance(colors, dict):
        return []
    return [(str(k), str(v)) for k, v in colors.items()
            if isinstance(v, str) and not v.startswith("@")]


class AnimationPanel(QWidget):
    """Phase cards for the selected container or block target."""

    theme_changed = pyqtSignal(dict)
    #: ``(phase, element_id, container_id)``: the card's play button previews
    #: one element of one container.
    replay_requested = pyqtSignal(object)
    #: AN7: the phase being edited changed (or None: focus left the panel).
    #: ``(phase_or_None, element_id, container_id)``.
    focused_phase_changed = pyqtSignal(object, object, object)
    #: Request only: the tab keeps the single selection and tells the left
    #: Blocks section to follow this target.
    block_selected = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._document: Optional[ThemeDocument] = None
        self._theme: dict = {}
        self._loading = False
        self._cards: dict[str, AnimationPhaseCard] = {}
        self._palette = _palette()
        self._container_id = ""
        #: A group is selected, not a container: the panel says so and offers
        #: no editing here, without animating the group.
        self._group_id = ""
        #: The one selected element (Text by default, kept across containers
        #: and tab visits). A block selected on the left that has no element
        #: is reported, not followed.
        self._element = animation_elements.TEXT
        #: AN7: the phase the operator is currently working on, reported
        #: through focused_phase_changed. None until something is touched.
        self._focused_phase: Optional[str] = None
        self._focused_reported: tuple = ()
        self._unmapped_block = ""
        self._shown_empty_note = ""
        self._property_section: Optional[PropertySection] = None
        self._property_controls: dict[str, QWidget] = {}
        self._split_editor: Optional[SplitEditor] = None
        self._split_section: Optional[PropertySection] = None
        self._split_builder: Optional[Any] = None
        self._motion_controls: dict[str, CompactDropdown] = {}
        self._motion_offset: Optional[NumberField] = None
        self._motion_note: Optional[InlineMessage] = None
        self._motion_section: Optional[PropertySection] = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        # A heading only: it names the container the middle pane selected.
        # Choosing a container happens in one place in the app, beside the
        # Stage, and this panel follows it like the Font/Size/Color sections.
        self._heading = InlineMessage("", "muted")
        root.addWidget(self._heading)
        # AN7: a quiet line when the focused phase has nothing to loop.
        self._focus_note = InlineMessage("", "muted")
        self._focus_note.setVisible(False)
        root.addWidget(self._focus_note)
        # AN8: a quiet line when the other element still plays on this
        # container, so "every animation off" can be verified in one
        # place instead of element by element.
        self._other_note = InlineMessage("", "muted")
        self._other_note.setVisible(False)
        root.addWidget(self._other_note)
        self._element_chips = ChipSelect(
            self._element_options(), self._element, parent=self)
        self._element_chips.set_accessible_label("Animate")
        self._element_chips.changed.connect(self._on_element_changed)
        self._target_row = PropertyRow(
            "Animate", self._element_chips, label_width=52)
        self._target_row.set_help_key("animate")
        root.addWidget(self._target_row)
        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self._host = QWidget(self._scroll)
        self._layout = QVBoxLayout(self._host)
        self._layout.setContentsMargins(8, 8, 8, 8)
        self._layout.setSpacing(6)
        self._scroll.setWidget(self._host)
        root.addWidget(self._scroll, 1)
        # AN7 focus tracking: the phase being edited is the one whose card
        # (or the Border property-track section) holds Qt focus. One
        # app-wide connection covers every present and future control.
        app = QApplication.instance()
        if app is not None and hasattr(app, "focusChanged"):
            app.focusChanged.connect(self._on_focus_widget_changed)

    # ── public ──────────────────────────────────────────────────────────────
    def bind_document(self, document: ThemeDocument) -> None:
        """Share the tab's document; this panel only renders and requests edits."""
        if self._document is document:
            self._refresh_from_document()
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
        self._refresh_from_document()

    def load_theme(self, theme: dict) -> None:
        """Standalone load (tests); the tab uses ``bind_document`` instead."""
        converted, _count = schema.inline_animation_references(
            theme if isinstance(theme, dict) else {})
        if self._document is None:
            self.bind_document(ThemeDocument(converted))
            return
        self._loading = True
        try:
            self._document.replace(converted, source=self)
            self._refresh_from_document()
        finally:
            self._loading = False

    def _refresh_from_document(self) -> None:
        self._theme = (self._document.snapshot()
                       if self._document is not None else {})
        self._available = available_animations(self._theme)
        containers = self._theme.get("containers")
        ids = [str(c.get("id", "")) for c in containers
               if isinstance(c, dict)] if isinstance(containers, list) else []
        if self._container_id not in ids:
            self._container_id = ids[0] if ids else ""
        if self._group_id and self._group_id not in ids:
            self._group_id = ""
        self._sync_heading()
        self._rebuild()

    def _on_document_changed(self, paths, source) -> None:
        if source is self:
            return
        for path in paths or ():
            if not isinstance(path, tuple):
                continue
            if path == ("containers",) or path[:1] == ("animations",):
                self._refresh_from_document()
                return
            if path[:1] == ("motion",):
                self._sync_motion()
                return
            if "animation" in path:
                self._refresh_from_document()
                return
            if path[:1] == ("containers",) and any(
                    key in path for key in ("border", "type", "visible")):
                self._refresh_element_shape()
                return

    def _refresh_element_shape(self) -> None:
        """Rebuild only when a container edit changes which elements exist."""
        before = [spec.id for spec in self._present_elements()]
        self._theme = (self._document.snapshot()
                       if self._document is not None else self._theme)
        self._available = available_animations(self._theme)
        after = [spec.id for spec in self._present_elements()]
        if before == after:
            return
        ids = [str(c.get("id", "")) for c in self._theme.get("containers") or []
               if isinstance(c, dict)]
        if self._container_id not in ids:
            self._container_id = ids[0] if ids else ""
        self._sync_heading()
        self._rebuild()

    def _on_document_replaced(self, source) -> None:
        if self._loading:
            return
        self._refresh_from_document()

    def theme(self) -> dict:
        if self._document is not None:
            return self._document.snapshot()
        return copy.deepcopy(self._theme)

    def card(self, phase: str) -> Optional[AnimationPhaseCard]:
        return self._cards.get(str(phase))

    def container_id(self) -> str:
        """The container this panel is following (the tab's selection)."""
        return self._container_id

    def element_chips(self) -> ChipSelect:
        """The single-select Text / Border chips (tests and automation)."""
        return self._element_chips

    def element(self) -> str:
        return self._element

    def select_element(self, element_id: str) -> None:
        """Pick an element as a chip click would."""
        self._element_chips.set_value(str(element_id), emit=True)

    def offered_animations(self, phase: str) -> list[str]:
        """Animation ids the selected element is offered in one phase."""
        card = self._cards.get(str(phase))
        if card is None:
            return list(animation_elements.property_animations_for(
                self._element))
        out = []
        for option in card._selector_options():
            value = option.value
            if isinstance(value, tuple) and len(value) == 2:
                value = value[1]
            if isinstance(value, str) and value:
                out.append(value)
        return out

    def motion_control(self, key: str) -> Optional[CompactDropdown]:
        """The dropdown editing one theme-level motion key (tests/automation)."""
        return self._motion_controls.get(str(key))

    def motion_offset_field(self) -> Optional[NumberField]:
        """The field editing motion.overlap_in_offset_ms."""
        return self._motion_offset

    def _motion(self) -> dict:
        raw = self._theme.get("motion")
        motion = dict(MOTION_DEFAULTS)
        if isinstance(raw, dict):
            for key, allowed in MOTION_VALUES.items():
                value = raw.get(key)
                if value in allowed:
                    motion[key] = value
            offset = raw.get("overlap_in_offset_ms")
            if not isinstance(offset, bool):
                try:
                    offset = int(offset)
                except (TypeError, ValueError):
                    offset = None
                if offset is not None:
                    motion["overlap_in_offset_ms"] = max(
                        OVERLAP_IN_OFFSET_MIN_MS,
                        min(OVERLAP_IN_OFFSET_MAX_MS, offset))
        return motion

    # ── document access ─────────────────────────────────────────────────────
    def set_container(self, container_id: str) -> None:
        """Select the container whose animation slots this panel edits."""
        containers = self._theme.get("containers")
        ids = [str(c.get("id", "")) for c in containers
               if isinstance(c, dict)] if isinstance(containers, list) else []
        if container_id not in ids:
            container_id = ids[0] if ids else ""
        group_changed = bool(self._group_id)
        self._group_id = ""
        if container_id == self._container_id and not group_changed:
            self._sync_heading()
            return
        self._container_id = container_id
        self._sync_heading()
        # The focused phase (if any) now belongs to the new container.
        self._focused_reported = ()
        if group_changed:
            self._rebuild()
            self._sync_focus_note()
            if self._focused_phase is not None:
                self._emit_focus(self._focused_phase, force=True)
            return
        spec = animation_elements.get(self._element)
        note = self._empty_note(spec) if spec is not None else ""
        if note != self._shown_empty_note:
            # The note is a row: a container whose border or text appeared or
            # disappeared needs the rebuilt layout, not just new values.
            self._rebuild()
            return
        if self._cards or self._property_section is not None:
            # Prompt J: same rows, different values. Only the split editor
            # can gain or lose a value; its structure is unchanged.
            self._theme = (self._document.snapshot()
                           if self._document is not None else self._theme)
            self._sync_target()
            self._sync_split_editor()
            self._sync_cards()
            self._sync_property_section()
            self._sync_focus_note()
            if self._focused_phase is not None:
                self._emit_focus(self._focused_phase, force=True)
            return
        self._rebuild()

    def set_group(self, trunk_id: str) -> None:
        """A group is selected: say so here, change and offer no group."""
        trunk = str(trunk_id or "")
        if not trunk or trunk == self._group_id:
            return
        self._group_id = trunk
        self._sync_heading()
        self._rebuild()
        self._sync_focus_note()

    # ── AN7 focused-phase reporting ───────────────────────────────────────
    def _emit_focus(self, phase: Optional[str], *, force: bool = False) -> None:
        if phase is not None:
            self._focused_phase = phase
        elif force:
            self._focused_phase = None
        report = (phase, self._element, self._container_id)
        if report == self._focused_reported and not force:
            return
        self._focused_reported = report
        if phase is not None:
            self._focused_phase = phase
        else:
            self._focused_phase = None
        self.focused_phase_changed.emit(phase, self._element,
                                        self._container_id)

    def _on_focus_widget_changed(self, _old, new) -> None:
        if new is None:
            if self._focused_phase is not None:
                self._emit_focus(None, force=True)
            return
        if self.isAncestorOf(new) or new is self:
            widget = new
            while widget is not None:
                for phase, card in self._cards.items():
                    if widget is card:
                        self._emit_focus(phase)
                        return
                if (self._property_section is not None
                        and widget is self._property_section):
                    self._emit_focus(self._track_phase(self._property_track()))
                    return
                widget = widget.parentWidget()
            return  # inside the panel but not in a phase: keep the last one
        # A kit popup (dropdown list) taking focus mid-choice is not
        # leaving: its surface is parented to a control inside this panel.
        from ui.theme_kit.popup import PopupSurface

        widget = new
        while widget is not None:
            if isinstance(widget, PopupSurface):
                owner = widget.parentWidget()
                while owner is not None:
                    if owner is self or self.isAncestorOf(owner):
                        return
                    owner = owner.parentWidget()
                break
            widget = widget.parentWidget()
        if self._focused_phase is not None:
            self._emit_focus(None, force=True)

    def _phase_has_loop_content(self, phase: str) -> bool:
        card = self._cards.get(phase)
        if card is not None:
            try:
                if card.duration.value() and card.duration.value() > 0:
                    return True
            except Exception:
                pass
        value = self._slot(phase)
        if isinstance(value, dict) and value.get("duration_ms"):
            return True
        if (self._element == animation_elements.BORDER
                and self._track_phase(self._property_track()) == phase):
            track = self._track_defaults(self._property_track())
            if track.get("duration_ms"):
                return True
        return False

    def _animation_for(self, spec) -> Optional[dict]:
        container = self._container()
        if container is None:
            return None
        if spec.source == "block":
            blocks = container.get("blocks")
            block = (blocks.get(spec.block)
                     if isinstance(blocks, dict) else None)
            animation = block.get("animation") if isinstance(block, dict) else None
        else:
            animation = container.get("animation")
        return animation if isinstance(animation, dict) else None

    def _element_playing_parts(self, spec) -> list[str]:
        """What this element will play here, in the panel's own terms."""
        saved = self._element
        self._element = spec.id
        try:
            labels = dict(PHASES)
            parts = [labels[phase] for phase, _label in PHASES
                     if self._slot(phase) not in (None, "", "none")]
            animation = self._animation_for(spec) or {}
            tracks = animation.get("properties")
            if isinstance(tracks, dict):
                for track_id, track in tracks.items():
                    if isinstance(track, dict):
                        t_phase = track.get("phase")
                        if t_phase not in labels:
                            t_phase = "entry"
                        parts.append(f"{track_id} on {labels[t_phase]}")
            return parts
        finally:
            self._element = saved

    def _sync_other_note(self) -> None:
        if self._group_id or self._container() is None:
            self._other_note.setVisible(False)
            return
        notes = []
        for spec in self._present_elements():
            if spec.id == self._element:
                continue
            parts = self._element_playing_parts(spec)
            if parts:
                notes.append(f"{spec.label} also plays: {', '.join(parts)}")
        if notes:
            self._other_note.setText("; ".join(notes) + ".")
            self._other_note.setVisible(True)
        else:
            self._other_note.setVisible(False)

    def _sync_focus_note(self) -> None:
        phase = self._focused_phase
        if phase is None or self._group_id or not self._cards:
            self._focus_note.setVisible(False)
            return
        title = next((label for value, label in PHASES if value == phase),
                     phase)
        if self._phase_has_loop_content(phase):
            self._focus_note.setVisible(False)
            return
        self._focus_note.setText(f"Nothing loops for {title}: it is off.")
        self._focus_note.setVisible(True)

    def _container_label(self, container_id: str) -> str:
        for container in self._theme.get("containers") or []:
            if isinstance(container, dict) and str(container.get("id")) == container_id:
                return str(container.get("label") or container_id)
        return container_id

    def _sync_heading(self) -> None:
        """Name the selected container; this panel never chooses it."""
        if self._group_id:
            self._heading.setText(
                "Animations apply to containers, not groups.")
        elif self._container_id:
            self._heading.setText(
                f"Animations for {self._container_label(self._container_id)}")
        else:
            self._heading.setText("This theme has no container.")
        self._sync_focus_note()
        self._sync_other_note()

    def set_block(self, block: str) -> None:
        """Follow the tab's block selection without emitting it back.

        Only a block with an element is followed (Text). Body has no
        animation element, so it is reported instead of silently keeping a
        stale selection.
        """
        block = str(block or "")
        for spec in animation_elements.all_elements():
            if spec.block == block:
                if self._element == spec.id and not self._unmapped_block:
                    return
                self._unmapped_block = ""
                self._element = spec.id
                self._element_chips.set_value(spec.id)
                self._rebuild()
                return
        if block and block != self._unmapped_block:
            self._unmapped_block = block
            self._rebuild()

    def _container_index(self) -> int:
        containers = self._theme.get("containers")
        if not isinstance(containers, list):
            return -1
        for index, container in enumerate(containers):
            if not isinstance(container, dict):
                continue
            if not self._container_id or str(container.get("id", "")) == self._container_id:
                return index
        return -1

    def _container(self) -> Optional[dict]:
        index = self._container_index()
        containers = self._theme.get("containers")
        if isinstance(containers, list) and 0 <= index < len(containers):
            return containers[index] if isinstance(containers[index], dict) else None
        return None

    def _target_animation(self) -> Optional[dict]:
        container = self._container()
        if container is None:
            return None
        spec = animation_elements.get(self._element)
        if spec is None:
            return None
        if spec.source == "block":
            blocks = container.get("blocks")
            block = (blocks.get(spec.block)
                     if isinstance(blocks, dict) else None)
            animation = block.get("animation") if isinstance(block, dict) else None
        else:
            animation = container.get("animation")
        return animation if isinstance(animation, dict) else None

    def _slot_type(self, value: Any) -> str:
        """The animation type behind a slot value, or ""."""
        if isinstance(value, dict) and "type" in value:
            return str(value.get("type") or "")
        name = value.get("use") if isinstance(value, dict) else value
        if not isinstance(name, str) or name in ("", "none"):
            return ""
        base = self._available.get(name)
        return str(base.get("type") or "") if isinstance(base, dict) else ""

    def _resolved_slot(self, value: Any) -> Any:
        """A legacy named slot shown as the inline definition it means."""
        if isinstance(value, str):
            name, slot = value, {}
        elif isinstance(value, dict) and "use" in value:
            name, slot = value.get("use"), value
        else:
            return value
        base = self._available.get(name)
        if not isinstance(base, dict):
            return value
        out = copy.deepcopy(base)
        for key in ("duration_ms", "easing"):
            if key in slot:
                out[key] = slot[key]
        return out

    def _playable_slot(self, value: Any) -> Any:
        """Treat an animation the selected element cannot run as none."""
        typ = self._slot_type(value)
        if typ and not animation_elements.supports(typ, self._element):
            stored = value.get("definition") if isinstance(value, dict) else None
            if not (isinstance(stored, dict)
                    and self._element in (stored.get("elements") or [])):
                return "none"
        return value

    def _raw_slot(self, phase: str) -> Any:
        animation = self._target_animation() or {}
        if phase in ("entry", "sustain", "out"):
            return animation.get(phase)
        transition = animation.get("transition")
        return (transition.get("in" if phase == "transition_in" else "out")
                if isinstance(transition, dict) else None)

    def _slot(self, phase: str) -> Any:
        animation = self._target_animation() or {}
        if phase in ("entry", "sustain", "out"):
            value = animation.get(phase, "none")
        else:
            transition = animation.get("transition")
            value = (transition.get(
                "in" if phase == "transition_in" else "out", "none")
                if isinstance(transition, dict) else "none")
        value = self._resolved_slot(value)
        typ = self._slot_type(value)
        role = registry.role_for(typ)
        if not role and isinstance(value, dict) \
                and isinstance(value.get("definition"), dict):
            # A definition stored in the theme declares its own role.
            role = str(value["definition"].get("role") or "")
        if role and not registry.role_fits(role, PHASE_ROLES[phase]):
            return "none"
        return self._playable_slot(value)

    def _animation_path(self) -> tuple:
        index = max(0, self._container_index())
        spec = animation_elements.get(self._element)
        if spec is not None and spec.source == "block":
            return ("containers", index, "blocks", spec.block, "animation")
        return ("containers", index, "animation")

    def _slot_path(self, phase: str) -> tuple:
        base = self._animation_path()
        if phase in ("entry", "sustain", "out"):
            return base + (phase,)
        key = "in" if phase == "transition_in" else "out"
        return base + ("transition", key)

    def _slot_edits(self, phase: str, value: Any) -> tuple[list[tuple], dict]:
        """The path edits for one slot write, and the animation they build."""
        animation = copy.deepcopy(self._target_animation() or {})
        if phase in ("entry", "sustain", "out"):
            if value in (None, "none", ""):
                animation.pop(phase, None)
            else:
                animation[phase] = copy.deepcopy(value)
        else:
            key = "in" if phase == "transition_in" else "out"
            transition = animation.get("transition")
            if not isinstance(transition, dict):
                transition = {}
            if value in (None, "none", ""):
                transition.pop(key, None)
            else:
                transition[key] = copy.deepcopy(value)
            if transition:
                animation["transition"] = transition
            else:
                animation.pop("transition", None)
        base = self._animation_path()
        target_exists = self._target_animation() is not None
        if phase in ("entry", "sustain", "out"):
            slot_path = base + (phase,)
        else:
            key = "in" if phase == "transition_in" else "out"
            slot_path = base + ("transition", key)
        new_value = (None if value in (None, "none", "")
                     else copy.deepcopy(value))
        # The leaf path is what lets the preview manager identify the exact
        # phase.  Write it before the parent so ThemeDocument records the
        # leaf even when the parent ends up carrying the same value.  A new
        # target needs an empty parent first and, when the edited value is
        # cleared again, a final cleanup write.
        edits = []
        if not target_exists:
            edits.append((base, {}))
        edits.append((slot_path, new_value))
        if not animation:
            edits.append((base, None))
        elif not target_exists:
            edits.append((base, animation))
        return edits, animation

    def _write_slot(self, phase: str, value: Any) -> None:
        document = self._document
        spec = animation_elements.get(self._element)
        if (document is None or self._container() is None
                or spec is None or not self._element_exists(spec)):
            return
        edits, _animation = self._slot_edits(phase, value)
        document.set_many(edits, source=self)
        self._theme = document.snapshot()

    def _preview_slot(self, phase: str, value: Any) -> None:
        """Publish an in-flight slot value so the preview paints next frame."""
        document = self._document
        spec = animation_elements.get(self._element)
        if (document is None or self._container() is None
                or spec is None or not self._element_exists(spec)):
            return
        edits, _animation = self._slot_edits(phase, value)
        # The cleanup write (removing an empty parent) is a commit concern;
        # a preview keeps the parent so the path exists for the next step.
        if edits and edits[-1][1] is None and edits[-1][0] != edits[-2][0]:
            edits = edits[:-1]
        document.preview_many(edits, source=self)
        self._theme = document.snapshot()

    def _element_exists(self, spec) -> bool:
        """Whether this container paints anything for that element."""
        container = self._container()
        if container is None:
            return True  # no v2 container: the read-only view stays whole
        if spec.id == animation_elements.TEXT:
            from core import content_types
            type_value = container.get("type")
            if (content_types.get(type_value) is None
                    or str(type_value) == content_types.NONE):
                return False
            blocks = container.get("blocks")
            text = blocks.get("text") if isinstance(blocks, dict) else None
            return not (isinstance(text, dict)
                        and text.get("visible") is False)
        if spec.id == animation_elements.BORDER:
            return schema.border_paints(container.get("border"))
        return True

    def _present_elements(self) -> list:
        return [spec for spec in animation_elements.all_elements()
                if self._element_exists(spec)]

    def _element_options(self) -> list[ChoiceOption]:
        return [ChoiceOption(spec.id, spec.label)
                for spec in self._present_elements()]

    def _sync_target(self) -> None:
        present = self._present_elements()
        ids = [spec.id for spec in present]
        if ids and self._element not in ids:
            self._element = ids[0]
        # With nothing present the last element stays named (a replay still
        # identifies it) but no slot is written: the write guards check it.
        self._element_chips.set_options(
            self._element_options(), value=self._element)
        enabled = self._container() is not None and bool(present)
        self._element_chips.setEnabled(enabled)
        self._target_row.setEnabled(enabled)
        # One element is no choice: hide the chooser and show its animations.
        self._target_row.setVisible(len(present) > 1)

    def _on_element_changed(self, value: Any) -> None:
        element_id = str(value or "")
        if element_id == self._element and not self._unmapped_block:
            return
        self._element = element_id
        self._unmapped_block = ""
        self._rebuild()
        spec = animation_elements.get(element_id)
        if spec is not None and spec.block and not self._loading:
            self.block_selected.emit(spec.block)

    def _emit(self) -> None:
        if not self._loading:
            self.theme_changed.emit(copy.deepcopy(self._theme))

    # ── build ───────────────────────────────────────────────────────────────
    def _rebuild(self) -> None:
        present = self._present_elements()
        while self._layout.count():
            item = self._layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        self._cards = {}
        self._motion_controls = {}
        self._motion_offset = None
        self._property_section = None
        self._property_controls = {}
        self._split_editor = None
        self._split_section = None
        self._split_builder = None
        self._sync_target()
        spec = animation_elements.get(self._element)
        self._shown_empty_note = self._empty_note(spec) if spec is not None else ""
        if self._group_id:
            # A group has no animation of its own: the containers list
            # beside the Stage is the way out, and nothing here edits it.
            self._target_row.setVisible(False)
            self._layout.addWidget(InlineMessage(
                "A group has no animation. "
                "Select one of its containers beside the Stage.",
                "muted"))
            self._layout.addStretch(1)
            self._sync_other_note()
            return
        self._target_row.setVisible(len(present) > 1)
        # Motion is the container's choreography, not an element animation:
        # it stays first and editable whatever the chips select.
        self._layout.addWidget(self._build_motion_section())
        if not present:
            self._layout.addWidget(InlineMessage(
                "Nothing to animate in this container.", "muted"))
            self._layout.addStretch(1)
            self._sync_other_note()
            return
        if self._unmapped_block:
            self._layout.addWidget(InlineMessage(
                f"{self._unmapped_block.title()} has no animation element.",
                "muted"))
        spec = animation_elements.get(self._element)
        if spec is None:
            self._layout.addStretch(1)
            self._sync_other_note()
            return
        note = self._empty_note(spec)
        if note:
            self._layout.addWidget(InlineMessage(note, "muted"))
        if spec.property_tracks:
            self._layout.addWidget(self._build_property_section())
        if spec.slot_phases:
            if spec.split:
                self._layout.addWidget(self._build_split_section())
            self._build_phase_cards(spec)
        self._layout.addStretch(1)
        if self._container() is None:
            note = InlineMessage(
                "This theme has no v2 container; animations are read-only.",
                "warning")
            self._layout.addWidget(note)
        self._sync_other_note()

    def _sample_text(self) -> str:
        """The selected container's content sample, for derived timing."""
        container = self._container()
        if container is None:
            return ""
        from core import content_types
        content = content_types.get(container.get("type"))
        return str(content.sample) if content is not None else ""

    def _empty_note(self, spec) -> str:
        """One short honest line when the element paints nothing."""
        container = self._container()
        if container is None:
            return ""
        if spec.id == animation_elements.TEXT:
            from core import content_types
            if content_types.get(container.get("type")) is None \
                    or str(container.get("type")) == content_types.NONE:
                return spec.empty_note
            blocks = container.get("blocks")
            text = blocks.get("text") if isinstance(blocks, dict) else None
            if isinstance(text, dict) and text.get("visible") is False:
                return spec.empty_note
        elif spec.id == animation_elements.BORDER:
            if not schema.border_paints(container.get("border")):
                return spec.empty_note
        return ""

    def _build_phase_cards(self, spec) -> None:
        for phase, title in PHASES:
            role = PHASE_ROLES[phase]
            types = [name for name in registry.ANIMATION_TYPES
                     if animation_elements.supports(name, spec.id)
                     and registry.role_fits(registry.role_for(name), role)]
            card = AnimationPhaseCard(
                title, self._slot(phase), phase=phase,
                types=types,
                duration_range=(0, ANIMATION_DURATION_MAX_MS),
                easing_presets=list(registry.ANIMATION_EASINGS),
                palette=self._palette,
                sample_text=self._sample_text(),
                off_value="none", off_label="None",
                help_prefix=f"animation_phase.{spec.id}",
                expanded=(phase == "entry"),
            )
            card.changed.connect(
                lambda value, p=phase: self._on_slot_changed(p, value))
            card.changed.connect(
                lambda _v, p=phase: self._emit_focus(p))
            card.preview.connect(
                lambda value, p=phase: self._preview_slot(p, value))
            card.preview.connect(
                lambda _v, p=phase: self._emit_focus(p))
            card.header.toggled.connect(
                lambda expanded, p=phase: self._emit_focus(p) if expanded
                else None)
            card.replay.connect(
                lambda _v, p=phase: self.replay_requested.emit(
                    (p, self._element, self._container_id)))
            self._layout.addWidget(card)
            self._cards[phase] = card
            self._refresh_editor(phase)

    def _sync_cards(self) -> None:
        spec = animation_elements.get(self._element)
        if spec is None:
            return
        for phase, card in self._cards.items():
            card.set_value(self._slot(phase))
            self._refresh_editor(phase)

    # ── container property tracks ───────────────────────────────────────────
    def _property_track_id(self) -> str:
        """The property track the selected element edits (registry order)."""
        tracks = animation_elements.property_animations_for(self._element)
        return tracks[0] if tracks else ""

    def _property_track(self) -> Optional[dict]:
        animation = self._target_animation()
        properties = animation.get("properties") if isinstance(animation, dict) else None
        track = (properties.get(self._property_track_id())
                 if isinstance(properties, dict) else None)
        return copy.deepcopy(track) if isinstance(track, dict) else None

    def _track_phase(self, track: Optional[dict]) -> str:
        phase = track.get("phase") if isinstance(track, dict) else None
        return phase if phase in TRACK_PHASE_VALUES else "entry"

    def _track_defaults(self, track: Optional[dict]) -> dict:
        out = copy.deepcopy(track) if isinstance(track, dict) else {}
        out["phase"] = self._track_phase(out)
        for key, default in TRACK_TIMING_DEFAULTS.items():
            if key not in out:
                out[key] = default
        if self._property_track_id() == "border.draw":
            direction = out.get("direction")
            if isinstance(direction, str):
                direction = direction.strip().lower().replace(
                    "counter-clockwise", "counterclockwise")
                if direction.endswith(" clockwise"):
                    direction = direction[:-len(" clockwise")]
            if direction not in BORDER_DIRECTION_VALUES:
                direction = "clockwise"
            out["direction"] = direction
            out.setdefault("from", 0)
            out.setdefault("to", 1)
        return out

    def _build_property_section(self) -> PropertySection:
        track = self._track_defaults(self._property_track())
        track_id = self._property_track_id()
        title = animation_elements.PROPERTY_LABELS.get(track_id, track_id)
        section = PropertySection(title, expanded=True)
        self._property_section = section
        self._property_controls = {}

        phase = CompactDropdown(
            [ChoiceOption(value, label) for value, label in PROPERTY_PHASES],
            track.get("phase"), parent=section)
        phase.changed.connect(
            lambda value: self._on_track_changed("phase", value))
        phase_row = PropertyRow("Phase", phase, label_width=86)
        phase_row.set_help_key(f"{track_id}.phase")
        section.add_row(phase_row)
        self._property_controls["phase"] = phase

        if track_id == "border.draw":
            direction = CompactDropdown(
                [ChoiceOption(value, label) for value, label in BORDER_DIRECTIONS],
                track.get("direction"), parent=section)
            direction.changed.connect(
                lambda value: self._on_track_changed("direction", value))
            direction_row = PropertyRow(
                "Direction", direction, label_width=86)
            direction_row.set_help_key("border.draw.direction")
            section.add_row(direction_row)
            self._property_controls["direction"] = direction

            from_field = self._track_number(
                track.get("from"), 0, section, "From", "Draw start")
            to_field = self._track_number(
                track.get("to"), 1, section, "To", "Draw end")
            from_field.changed.connect(
                lambda value: self._on_track_changed("from", value))
            to_field.changed.connect(
                lambda value: self._on_track_changed("to", value))
            self._property_controls["from"] = from_field
            self._property_controls["to"] = to_field

        duration = NumberField(
            track.get("duration_ms"), minimum=0, maximum=5000, step=10,
            integer=True, suffix="ms", label="Duration", parent=section)
        duration.changed.connect(
            lambda value: self._on_track_changed("duration_ms", value))
        duration_row = PropertyRow("Duration", duration, label_width=86)
        duration_row.set_help_key("border.draw.duration_ms")
        section.add_row(duration_row)
        self._property_controls["duration_ms"] = duration

        easing = CompactDropdown(
            [ChoiceOption(value, value.replace("-", " ").title())
             for value in registry.ANIMATION_EASINGS],
            track.get("easing"), parent=section)
        easing.changed.connect(
            lambda value: self._on_track_changed("easing", value))
        easing_row = PropertyRow("Easing", easing, label_width=86)
        easing_row.set_help_key("border.draw.easing")
        section.add_row(easing_row)
        self._property_controls["easing"] = easing

        if track_id != "border.draw":
            section.add_widget(InlineMessage(
                "This track is saved here; check the renderer note.", "muted"))

        row = QWidget(section)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addStretch(1)
        clear = IconButton(
            text="Remove track",
            tooltip=f"Remove the {title.lower()} track",
            accessible_name=f"Remove {title} track", parent=row)
        clear.setEnabled(self._property_track() is not None)
        clear.clicked.connect(lambda _checked=False: self._remove_track())
        layout.addWidget(clear)
        section.add_widget(row)
        return section

    def _track_number(self, value: Any, fallback: float,
                      section: PropertySection, label: str,
                      accessible: str) -> NumberField:
        number = value if isinstance(value, (int, float)) \
            and not isinstance(value, bool) else fallback
        field = NumberField(
            number, minimum=0, maximum=1, step=0.05, decimals=2,
            label=accessible, parent=section)
        row = PropertyRow(label, field, label_width=86)
        row.set_help_key(f"border.draw.{label.lower()}")
        section.add_row(row)
        return field

    def _on_track_changed(self, key: str, value: Any) -> None:
        if self._loading or self._document is None or not self._property_track_id():
            return
        if key in ("from", "to") and self._property_track_id() == "border.draw":
            try:
                value = min(1.0, max(0.0, float(value)))
            except (TypeError, ValueError):
                return
        self._write_track({key: value})
        if key == "phase":
            # Choosing a track phase moves the Border loop with it.
            self._emit_focus(str(value))
        self._sync_focus_note()
        self._sync_other_note()

    def _write_track(self, updates: Optional[dict] = None, *,
                     remove: bool = False) -> None:
        document = self._document
        track_id = self._property_track_id()
        if document is None or not track_id or self._container() is None:
            return
        base = self._animation_path()
        animation_exists = self._target_animation() is not None
        animation = copy.deepcopy(self._target_animation() or {})
        properties = animation.get("properties")
        properties_exists = isinstance(properties, dict)
        properties = copy.deepcopy(properties) if properties_exists else {}
        current = properties.get(track_id)
        current = copy.deepcopy(current) if isinstance(current, dict) else {}
        if remove:
            properties.pop(track_id, None)
        else:
            current = self._track_defaults(current)
            for key, value in (updates or {}).items():
                if value is None:
                    current.pop(key, None)
                else:
                    current[key] = copy.deepcopy(value)
            properties[track_id] = current
        if properties:
            animation["properties"] = properties
        else:
            animation.pop("properties", None)
        properties_path = base + ("properties",)
        track_path = properties_path + (track_id,)
        edits: list[tuple[tuple, Any]] = []
        if not animation_exists:
            edits.append((base, {}))
        if properties and not properties_exists:
            edits.append((properties_path, {}))
        edits.append((track_path, None if remove else copy.deepcopy(
            properties.get(track_id))))
        if not properties:
            edits.append((properties_path, None))
        if not animation:
            edits.append((base, None))
        document.set_many(edits, source=self)
        self._theme = document.snapshot()
        self._emit()

    def _remove_track(self) -> None:
        if self._loading or self._document is None:
            return
        self._write_track(remove=True)
        self._rebuild()

    # ── split ───────────────────────────────────────────────────────────────
    def _build_split_section(self) -> QWidget:
        """Split editor for the element the registry marks as splittable."""
        animation = self._target_animation() or {}
        split = animation.get("split")
        section = PropertySection("Split", expanded=False)
        self._split_section = section
        self._split_editor = None

        def build() -> None:
            """Create the SplitEditor on first expand (Prompt J)."""
            if self._split_editor is not None:
                return
            current = (self._target_animation() or {}).get("split")
            editor = SplitEditor(
                current if isinstance(current, dict) else None,
                palette=self._palette,
                defaults=schema.split_defaults(),
                unit_labels=("First line", "Rest"), parent=self._host)
            editor.changed.connect(self._on_split_changed)
            section.add_widget(editor)
            self._split_editor = editor

        def on_expanded(_key: str, is_open: bool) -> None:
            if is_open:
                build()

        section.expanded_changed.connect(on_expanded)
        self._split_builder = build
        if isinstance(split, dict):
            section.set_expanded(True)
            build()
        return section

    @staticmethod
    def split_caption() -> str:
        """The split note, named from the registry, never a block literal."""
        labels = [spec.label for spec in animation_elements.all_elements()
                  if spec.split]
        if not labels:
            return "Split is not available."
        return "Split applies to " + ", ".join(labels) + "."

    def _sync_split_editor(self) -> None:
        section = self._split_section
        if section is None:
            return
        split = (self._target_animation() or {}).get("split")
        section.set_expanded(isinstance(split, dict))
        if isinstance(split, dict) and self._split_editor is None:
            if self._split_builder is not None:
                self._split_builder()
            return
        if self._split_editor is not None:
            self._split_editor.set_value(split if isinstance(split, dict)
                                         else None)

    def _on_split_changed(self, value: Any) -> None:
        if self._loading or self._document is None:
            return
        animation = copy.deepcopy(self._target_animation() or {})
        base = self._animation_path()
        edits = []
        if isinstance(value, dict):
            unknown = {}
            current = animation.get("split")
            if isinstance(current, dict):
                unknown = {key: item for key, item in current.items()
                           if key not in ("by", "stagger_ms", "first", "rest",
                                          "look")}
            animation["split"] = {**unknown, **copy.deepcopy(value)}
            edits.append((base + ("split",), animation["split"]))
        else:
            if "split" not in animation:
                return
            animation.pop("split", None)
            edits.append((base + ("split",), None))
        if not animation:
            edits.append((base, None))
        self._document.set_many(edits, source=self)
        self._theme = self._document.snapshot()
        self._emit()

    # ── theme motion ────────────────────────────────────────────────────────
    def _build_motion_section(self) -> PropertySection:
        section = PropertySection("Motion")
        self._motion_section = section
        values = self._motion()
        for key, label, options in MOTION_ROWS:
            dropdown = CompactDropdown(
                [ChoiceOption(value, text) for value, text in options],
                values.get(key), parent=section)
            dropdown.changed.connect(
                lambda value, k=key: self._on_motion_changed(k, value))
            row = PropertyRow(label, dropdown, label_width=86)
            row.set_help_key(f"motion.{key}")
            section.add_row(row)
            self._motion_controls[key] = dropdown
        self._motion_offset = NumberField(
            values.get("overlap_in_offset_ms", OVERLAP_IN_OFFSET_MS),
            minimum=OVERLAP_IN_OFFSET_MIN_MS,
            maximum=OVERLAP_IN_OFFSET_MAX_MS,
            step=10, integer=True, suffix="ms",
            label="Overlap incoming offset", parent=section)
        self._motion_offset.changed.connect(
            self._on_motion_offset_changed)
        offset_row = PropertyRow(
            "In offset", self._motion_offset, label_width=86)
        offset_row.set_help_key("motion.overlap_in_offset_ms")
        section.add_row(offset_row)
        self._motion_note = InlineMessage("", "muted")
        self._motion_note.setVisible(False)
        section.add_widget(self._motion_note)
        self._update_motion_note()
        return section

    def _sync_property_section(self) -> None:
        section = self._property_section
        if section is None:
            return
        track = self._track_defaults(self._property_track())
        phase = self._property_controls.get("phase")
        if phase is not None:
            phase.set_value(track.get("phase"), emit=False)
        for key, control in self._property_controls.items():
            if key == "phase" or key not in track:
                continue
            if hasattr(control, "set_value"):
                control.set_value(track.get(key), emit=False)

    def _sync_motion(self) -> None:
        if not self._motion_controls:
            return
        values = self._motion()
        for key, dropdown in self._motion_controls.items():
            dropdown.set_value(values.get(key), emit=False)
        if self._motion_offset is not None:
            self._motion_offset.set_value(
                values.get("overlap_in_offset_ms", OVERLAP_IN_OFFSET_MS),
                emit=False)
        self._update_motion_note()

    def _update_motion_note(self) -> None:
        if self._motion_note is None:
            return
        values = self._motion()
        overlap = [key for key in ("in_out", "transition")
                   if values.get(key) == "overlap"]
        if overlap:
            labels = {"in_out": "In / out", "transition": "Transition"}
            names = " and ".join(labels[key] for key in overlap)
            offset = values.get("overlap_in_offset_ms",
                                OVERLAP_IN_OFFSET_MS)
            self._motion_note.setText(
                f"{names}: outgoing starts at 0 ms, incoming starts "
                f"{offset} ms later and stacks above it.")
            self._motion_note.set_role("info")
            self._motion_note.setVisible(True)
        else:
            self._motion_note.setVisible(False)

    def _on_motion_changed(self, key: str, value: Any) -> None:
        if self._loading or self._document is None:
            return
        if not isinstance(value, str) or not value:
            return
        self._document.set(("motion", key), value, source=self)
        self._theme = self._document.snapshot()
        self._update_motion_note()
        self._emit()

    def _on_motion_offset_changed(self, value: Any) -> None:
        if self._loading or self._document is None:
            return
        try:
            offset = int(value)
        except (TypeError, ValueError):
            return
        offset = max(OVERLAP_IN_OFFSET_MIN_MS,
                     min(OVERLAP_IN_OFFSET_MAX_MS, offset))
        self._document.set(
            ("motion", "overlap_in_offset_ms"), offset, source=self)
        self._theme = self._document.snapshot()
        self._update_motion_note()
        self._emit()

    # ── editors ─────────────────────────────────────────────────────────────
    def _editor_target(self, phase: str) -> tuple[str, Optional[dict]]:
        """The animation type and the inline definition it edits.

        A stored animation this build does not have is still reported (the
        editor shows a notice), but a slot the element cannot run is not.
        """
        slot = self._slot(phase)
        if isinstance(slot, dict) and "type" in slot:
            return str(slot["type"]), slot
        raw = self._raw_slot(phase)
        if isinstance(raw, str) and raw not in ("", "none"):
            return raw, None
        if isinstance(raw, dict) and raw.get("type") \
                and not isinstance(raw.get("definition"), dict):
            return str(raw["type"]), raw
        return "", None

    def _refresh_editor(self, phase: str) -> None:
        card = self._cards.get(phase)
        if card is None:
            return
        card.set_editor_builder(
            lambda p=phase, c=card: self._make_editor(p, c))
        if not card.body_built():
            # Prompt J: a closed card gets its editor on first expand.
            card.set_editor_widget(None)
            return
        card.set_editor_widget(self._make_editor(phase, card))

    def _spec_for(self, typ: str, target: Any):
        """The registry spec, or one built from a definition stored inline."""
        spec = registry.ANIMATION_SPECS.get(typ)
        if spec is None and isinstance(target, dict) \
                and isinstance(target.get("definition"), dict):
            try:
                spec = registry.spec_from_definition(target["definition"])
            except ValueError:
                spec = None
        return spec

    def _make_editor(self, phase: str, card: QWidget) -> Optional[QWidget]:
        typ, target = self._editor_target(phase)
        if not typ:
            return None
        editor = QWidget(card)
        layout = QVBoxLayout(editor)
        layout.setContentsMargins(0, 2, 0, 0)
        layout.setSpacing(6)
        spec = self._spec_for(typ, target)
        if spec is None:
            layout.addWidget(InlineMessage(
                "This animation is not installed, so it does not play.",
                "warning"))
            return editor
        editable = [param for param in spec.params
                    if param.key not in CARD_OWNED_PARAMS]
        if editable:
            form = ParamForm(spec, target, palette=self._palette,
                             exclude=CARD_OWNED_PARAMS, parent=editor)
            form.changed.connect(
                lambda values, p=phase: self._on_params_changed(p, values))
            layout.addWidget(form)
        if typ == "custom" and isinstance(target, dict):
            timeline = Timeline(
                target.get("keyframes") or [], minimum=2, maximum=8,
                show_editor=True, parent=editor)
            timeline.changed.connect(
                lambda frames, p=phase: self._on_frames_changed(p, frames))
            layout.addWidget(timeline)
        if layout.count() == 0:
            return None
        return editor

    @staticmethod
    def _editable_params(typ: str) -> list:
        spec = registry.ANIMATION_SPECS.get(typ)
        if spec is None:
            return []
        return [param for param in spec.params
                if param.key not in CARD_OWNED_PARAMS]

    def _on_slot_changed(self, phase: str, value: Any) -> None:
        if self._loading:
            return
        self._write_slot(phase, value)
        self._refresh_editor(phase)
        self._sync_focus_note()
        self._sync_other_note()
        self._emit()

    def _write_target(self, phase: str, values: dict) -> None:
        document = self._document
        if document is None:
            return
        slot = copy.deepcopy(self._slot(phase))
        if not isinstance(slot, dict) or "type" not in slot:
            return
        slot.update(values)
        document.set(self._slot_path(phase), slot, source=self)
        self._theme = document.snapshot()

    def _on_params_changed(self, phase: str, values: dict) -> None:
        if self._loading:
            return
        self._write_target(phase, values)
        card = self._cards.get(phase)
        if card is not None and "reveal" in values:
            # In speed mode the time stays and the speed follows the new unit
            # count, so switching character/word does not make it jump.
            card.keep_timing_after_unit_change(values)
        self._emit()

    def _on_frames_changed(self, phase: str, frames: list) -> None:
        if self._loading:
            return
        document = self._document
        if document is None:
            return
        slot = copy.deepcopy(self._slot(phase))
        if not isinstance(slot, dict) or "type" not in slot:
            return
        slot["keyframes"] = copy.deepcopy(frames)
        document.set(self._slot_path(phase), slot, source=self)
        self._theme = document.snapshot()
        self._emit()
