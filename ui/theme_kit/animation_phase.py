"""ui/theme_kit/animation_phase.py

AnimationPhaseCard — one animation phase (Entry, Transition In/Out, Exit).

The card speaks the slot grammar from the theme reference:

* absent (``None``) or ``"none"`` — the phase is off / inherits its parent,
* an inline definition object with a ``type``, which is what every chosen
  animation is stored as.

A legacy ``"name"`` or ``{"use": name, ...}`` value is still read (the
migration converts it), but the card no longer resolves libraries. Nothing
here validates a slot; invalid choices are disabled with the caller's reason
(plus the registry's role rule).
"""

from __future__ import annotations

import math
import re

from typing import Any, Iterable, Optional

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PyQt6.QtWidgets import (
    QAbstractButton, QFrame, QHBoxLayout, QLineEdit, QSizePolicy, QVBoxLayout,
    QWidget,
)

from core import animation_elements
from core import animation_registry
from core.constants import (
    ANIMATION_DURATION_MAX_MS,
    ANIMATION_DURATION_MIN_MS,
    ANIMATION_DURATION_STEP_MS,
)
from ui import tokens
from ui.theme_kit.base import (
    ChoiceOption, coerce_options, draw_chevron, elide, font, paint_focus_ring,
)
from ui.theme_kit.chip_select import ChipSelect
from ui.theme_kit.color_field import ColorField
from ui.theme_kit.dropdown import CompactDropdown
from ui.theme_kit.easing_picker import EasingPicker
from ui.theme_kit.number_field import NumberField
from ui.theme_kit.property_row import PropertyRow
from ui.theme_kit.small import IconButton, InlineMessage
from ui.theme_kit.switch import Switch

#: Every animation type, in registry order. The caller narrows it by element
#: and role; the card keeps no list of its own.
INLINE_TYPES = tuple(animation_registry.ANIMATION_TYPES)
_OVERRIDE_KEYS = ("duration_ms", "easing")


def slot_mode(value: Any) -> str:
    """``none``, ``name``, ``overrides`` or ``inline``."""
    if value is None:
        return "none"
    if isinstance(value, str):
        return "none" if value.strip().lower() in ("none", "off", "") else "name"
    if isinstance(value, dict):
        if "use" in value:
            return "overrides"
        if value:
            return "inline"
    return "none"


def resolve_slot(value: Any,
                 definitions: dict[str, dict]
                 ) -> dict[str, Any]:
    """Effective definition data for a slot (empty when the phase is off)."""
    mode = slot_mode(value)
    if mode == "none":
        return {}
    if mode == "name":
        definition = definitions.get(str(value))
        return definition.as_dict() if definition else {}
    if mode == "overrides":
        name = str(value.get("use"))
        definition = definitions.get(name)
        # An unknown name has no definition: no animation, never a made-up fade.
        data = definition.as_dict() if definition else {}
        for key in _OVERRIDE_KEYS:
            if key in value:
                data[key] = value[key]
        return data
    return dict(value)


class _PhaseHeader(QAbstractButton):
    """Collapsed line: chevron, phase name and type chip."""

    def __init__(self, title: str, *, light: bool = False, parent=None):
        super().__init__(parent)
        self._title = title
        self._type_label = "None"
        self._active = False
        self._light = light
        self._hover = False
        self.setCheckable(True)
        self.setChecked(False)
        self.setFixedHeight(22 if light else 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Fixed)
        self.setAccessibleName(f"{title} phase")
        self.toggled.connect(self.update)

    def set_type(self, type_label: str, *, active: bool) -> None:
        self._type_label = type_label
        self._active = bool(active)
        self.update()

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        if self._hover:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(tokens.BG_CARD_HOVER))
            painter.drawRoundedRect(rect, tokens.RADIUS_SM, tokens.RADIUS_SM)
        draw_chevron(
            painter, QRectF(rect.left() + 2, rect.top(), 14,
                            rect.height()).center(),
            "down" if self.isChecked() else "right",
            tokens.TEXT_SECONDARY if self._hover else tokens.TEXT_MUTED,
            size=4.6)

        title_font = font(tokens.TYPE_CAPTION, tokens.WEIGHT_SEMIBOLD)
        painter.setFont(title_font)
        painter.setPen(QColor(tokens.TEXT_PRIMARY if self._active
                              else tokens.TEXT_SECONDARY))
        title_width = min(
            QFontMetrics(title_font).horizontalAdvance(self._title) + 6,
            96.0, max(30.0, rect.width() * 0.62))
        title_rect = QRectF(rect.left() + 18, rect.top(),
                            title_width, rect.height())
        painter.drawText(
            title_rect,
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            elide(self._title, title_rect.width(),
                  weight=tokens.WEIGHT_SEMIBOLD))

        chip_font = font(10, tokens.WEIGHT_SEMIBOLD)
        metrics = QFontMetrics(chip_font)
        chip_text = self._type_label
        chip_width = min(metrics.horizontalAdvance(chip_text) + 12, 68.0,
                         max(0.0, rect.right() - title_rect.right() - 8))
        chip = QRectF(title_rect.right() + 4, rect.center().y() - 8,
                      chip_width, 16)
        if chip_width > 24:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(tokens.ACCENT_TINT if self._active
                                    else tokens.BG_FIELD))
            painter.drawRoundedRect(chip, 8, 8)
            painter.setFont(chip_font)
            painter.setPen(QColor(tokens.ACCENT_TEXT if self._active
                                  else tokens.TEXT_MUTED))
            painter.drawText(
                chip.adjusted(5, 0, -5, 0),
                int(Qt.AlignmentFlag.AlignLeft |
                    Qt.AlignmentFlag.AlignVCenter),
                metrics.elidedText(chip_text, Qt.TextElideMode.ElideRight,
                                   int(chip.width() - 10)))
        if self.hasFocus():
            paint_focus_ring(painter, rect.adjusted(1, 1, -1, -1),
                             tokens.RADIUS_SM)
        painter.end()


class AnimationPhaseCard(QFrame):
    """One animation phase, collapsible, with library overrides and replay.

    Signals
        changed(object) — the new slot value.
        preview(object) — the slot value while a continuous control drags.
        replay(object) — the current slot, for playing just this phase.

    Args
        phase: ``entry``, ``transition_in``, ``sustain``, ``transition_out``
            or ``out``. A phase only offers the roles that suit it (AN3).
        types: animation type values the dropdown offers (the caller has
            already filtered them by element and phase).
        disabled_types: ``[(type, reason)]`` from the caller.
        off_value: value emitted when the switch is off (``"none"`` for a
            normal phase, ``None`` for an inheritable split assignment).
        cursor_part: show the nested cursor controls when the definition
            declares a cursor part (default True).
    """

    changed = pyqtSignal(object)
    preview = pyqtSignal(object)
    replay = pyqtSignal(object)

    def __init__(self, title: str, value: Any = None, *,
                 phase: str = "entry",
                 types: Iterable[str] = INLINE_TYPES,
                 disabled_types: Iterable[tuple[str, str]] = (),
                 duration_range: tuple[float, float] = (
                     0, ANIMATION_DURATION_MAX_MS),
                 easing_presets: Optional[list[str]] = None,
                 palette: Iterable[tuple[str, str]] = (),
                 allow_none: bool = True,
                 off_value: Any = "none",
                 off_label: str = "None",
                 cursor_part: bool = True,
                 sample_text: str = "",
                 help_prefix: str = "animation_phase",
                 slot_defaults: Optional[dict[str, Any]] = None,
                 light: bool = False,
                 expanded: bool = False,
                 parent=None):
        super().__init__(parent)
        self._title = str(title)
        self._phase = phase
        self._light = bool(light)
        self._off_value = off_value
        self._off_label = off_label
        self._allow_none = bool(allow_none)
        self._duration_range = duration_range
        self._easing_presets = easing_presets
        self._palette = list(palette)
        self._slot_defaults = dict(slot_defaults or {})
        self._cursor_part_enabled = bool(cursor_part)
        self._sample_text = str(sample_text or "")
        self._help_prefix = str(help_prefix)
        self._types = [str(t) for t in types]
        self._disabled_types = dict(disabled_types)

        self._mode = "none"
        self._name = ""
        self._overrides: dict[str, Any] = {}
        self._inline: dict[str, Any] = {}
        self._last_on: Any = None
        self._updating = False
        self._expanded = bool(expanded)
        self._replay_available = True
        self._editor: Optional[QWidget] = None

        self._label_width = 68 if self._light else 84
        self.setObjectName("rcPhaseCard")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(
            f"QFrame#rcPhaseCard {{ background: {tokens.BG_CARD};"
            f" border-radius: {tokens.RADIUS_MD}px; }}")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(tokens.SPACE_4, tokens.SPACE_4,
                                 tokens.SPACE_4, tokens.SPACE_4)
        outer.setSpacing(tokens.SPACE_4)

        head = QWidget(self)
        head_row = QHBoxLayout(head)
        head_row.setContentsMargins(0, 0, 0, 0)
        head_row.setSpacing(2)
        self.header = _PhaseHeader(self._title, light=self._light, parent=head)
        self.header.setChecked(self._expanded)
        self.header.toggled.connect(self._on_header_toggled)
        head_row.addWidget(self.header, 1)
        self.replay_button = IconButton(
            glyph="play", tooltip="Replay this phase",
            accessible_name="Replay this phase",
            variant="ghost", compact=True, parent=head)
        self.replay_button.clicked.connect(self._on_replay)
        head_row.addWidget(self.replay_button, 0)
        self.switch = Switch(self._mode != "none", parent=head)
        self.switch.setAccessibleName(f"{self._title} enabled")
        self.switch.changed.connect(self._on_switch)
        head_row.addWidget(self.switch, 0)
        outer.addWidget(head)

        self.body = QWidget(self)
        self.body.setVisible(self._expanded)
        body = QVBoxLayout(self.body)
        body.setContentsMargins(2, 2, 2, 2)
        body.setSpacing(tokens.SPACE_4)

        self._body_built = False
        self._pending_editor: Optional[QWidget] = None
        self._editor_builder: Optional[Any] = None
        self._pending_warning = ""

        def build_body() -> None:
            """Create the collapsed body on first expand (Prompt J)."""
            if self._body_built:
                return
            self.selector = CompactDropdown(self._selector_options(), None,
                                            searchable=True, parent=self.body)
            self.selector.changed.connect(self._on_selector)
            self.selector_row = PropertyRow(
                "Animation", self.selector, label_width=self._label_width)
            self.selector_row.set_help_key(
                f"{self._help_prefix}.animation")
            body.addWidget(self.selector_row)

            self.duration = NumberField(
                self._duration_shown(),
                minimum=duration_range[0], maximum=duration_range[1],
                integer=True, step=ANIMATION_DURATION_STEP_MS,
                coarse_step=500, suffix="ms", label=f"{title} duration")
            self.duration_row = PropertyRow(
                "Duration", self.duration, label_width=self._label_width)
            self.duration_row.set_help_key(
                f"{self._help_prefix}.duration_ms")
            self.duration_row.reset_requested.connect(
                lambda: self._clear_override("duration_ms"))
            body.addWidget(self.duration_row)

            self.timing_host = QWidget(self.body)
            timing_layout = QVBoxLayout(self.timing_host)
            timing_layout.setContentsMargins(0, 0, 0, 0)
            timing_layout.setSpacing(tokens.SPACE_4)
            self.timing_chips = ChipSelect((), None, parent=self.timing_host)
            self.timing_chips.changed.connect(self._on_timing_mode_changed)
            self.timing_row = PropertyRow(
                "Timing", self.timing_chips, label_width=self._label_width)
            timing_layout.addWidget(self.timing_row)
            self.speed = NumberField(
                1, minimum=1, maximum=200, integer=True, step=1,
                suffix="items/s", label=f"{title} speed")
            self.speed.changed.connect(self._on_speed_changed)
            self.speed.preview.connect(self._on_speed_preview)
            self.speed_row = PropertyRow(
                "Speed", self.speed, label_width=self._label_width)
            timing_layout.addWidget(self.speed_row)
            self.timing_readout = InlineMessage("", "muted")
            timing_layout.addWidget(self.timing_readout)
            self.timing_note = InlineMessage(
                "The real time follows the slide's text length.", "muted")
            timing_layout.addWidget(self.timing_note)
            self.timing_host.setVisible(False)
            body.addWidget(self.timing_host)

            self.easing = EasingPicker(
                self._value("easing") or "ease-out",
                presets=easing_presets, parent=self.body)
            self.easing_row = PropertyRow(
                "Easing", self.easing, label_width=self._label_width)
            self.easing_row.set_help_key(f"{self._help_prefix}.easing")
            self.easing_row.reset_requested.connect(
                lambda: self._clear_override("easing"))
            body.addWidget(self.easing_row)

            self.cursor_host = QWidget(self.body)
            tw = QVBoxLayout(self.cursor_host)
            tw.setContentsMargins(0, 2, 0, 0)
            tw.setSpacing(tokens.SPACE_4)
            self.tw_title = InlineMessage("", role="info")
            tw.addWidget(self.tw_title)
            self.tw_cursor = ChipSelect(
                [ChoiceOption("default", "Default", muted=True),
                 ChoiceOption("none", "None"), ChoiceOption("custom", "Custom")],
                "default", parent=self.cursor_host)
            self.tw_cursor.changed.connect(self._on_cursor_changed)
            self.tw_cursor_row = PropertyRow(
                "Cursor", self.tw_cursor, label_width=self._label_width)
            tw.addWidget(self.tw_cursor_row)
            self.tw_char = QLineEdit(self.cursor_host)
            self.tw_char.setMaxLength(2)
            self.tw_char.setFixedHeight(tokens.CONTROL_HEIGHT)
            self.tw_char.setPlaceholderText("▌")
            self.tw_char.setAccessibleName("Cursor character")
            self.tw_char.setStyleSheet(
                f"QLineEdit {{ background: {tokens.BG_FIELD};"
                f" color: {tokens.TEXT_PRIMARY};"
                f" border: 1px solid {tokens.BORDER_POPOVER};"
                f" border-radius: {tokens.RADIUS_SM}px;"
                f" padding: 0 {tokens.SPACE_8}px;"
                f" font-size: {tokens.TYPE_CAPTION}px; }}"
                f"QLineEdit:focus {{ border-color: {tokens.ACCENT}; }}")
            self.tw_char.editingFinished.connect(
                lambda: self._set_cursor_field("char", self.tw_char.text()))
            self.tw_char_row = PropertyRow("Char", self.tw_char,
                                        label_width=self._label_width)
            tw.addWidget(self.tw_char_row)
            self.tw_color = ColorField(
                "currentColor", palette=self._palette,
                keywords=("currentColor",), nullable=True, parent=self.cursor_host)
            self.tw_color.changed.connect(
                lambda value: self._set_cursor_field("color", value))
            self.tw_color_row = PropertyRow("Color", self.tw_color,
                                        label_width=self._label_width)
            tw.addWidget(self.tw_color_row)
            self.tw_blink = NumberField(
                None, minimum=0, maximum=2000, integer=True, step=50,
                suffix="ms", nullable=True, placeholder="Default",
                label="Cursor blink")
            self.tw_blink.changed.connect(
                lambda value: self._set_cursor_field("blink_ms", value))
            self.tw_blink_row = PropertyRow("Blink", self.tw_blink,
                                        label_width=self._label_width)
            tw.addWidget(self.tw_blink_row)
            self.tw_hide = NumberField(
                None, minimum=0, maximum=5000, integer=True, step=100,
                suffix="ms", nullable=True, placeholder="Default",
                label="Cursor hide after")
            self.tw_hide.changed.connect(
                lambda value: self._set_cursor_field("hide_after_ms", value))
            self.tw_hide_row = PropertyRow("Hide", self.tw_hide,
                                        label_width=self._label_width)
            tw.addWidget(self.tw_hide_row)
            body.addWidget(self.cursor_host)

            self.note = InlineMessage("", role="muted")
            self.note.hide()
            body.addWidget(self.note)
            self.duration.changed.connect(self._on_duration_changed)
            self.duration.preview.connect(self._on_duration_preview)
            self.easing.changed.connect(
                lambda value: self._write_override("easing", value))
            self.easing.preview.connect(
                lambda value: self._write_override("easing", value,
                                                   commit=False))
            self._body_built = True
            self._sync()
            if self._pending_warning:
                self.set_warning(self._pending_warning)
            if self._pending_editor is None and self._editor_builder is not None:
                self._pending_editor = self._editor_builder()
            if self._pending_editor is not None:
                self.set_editor_widget(self._pending_editor)

        self._build_body_impl = build_body
        outer.addWidget(self.body)

        self.set_value(value)
        self._apply_expanded()

    # ── public ──────────────────────────────────────────────────────────────
    def value(self) -> Any:
        if self._mode == "none":
            return self._off_value
        if self._mode == "name":
            return self._name
        if self._mode == "overrides":
            data: dict[str, Any] = {"use": self._name}
            data.update(self._overrides)
            return data
        return dict(self._inline)

    def set_value(self, value: Any) -> None:
        self._updating = True
        try:
            mode = slot_mode(value)
            self._mode = mode
            self._name = ""
            self._overrides = {}
            self._inline = {}
            if mode == "name":
                self._name = str(value)
            elif mode == "overrides":
                self._name = str(value.get("use", ""))
                # Keep overrides the card has no row for (a definition's
                # own fields) so editing one cannot silently drop the rest.
                self._overrides = {key: value[key] for key in value
                                   if key != "use"}
            elif mode == "inline":
                self._inline = dict(value)
            if mode != "none":
                self._last_on = self.value()
            self._sync()
        finally:
            self._updating = False

    def effective(self) -> dict[str, Any]:
        return resolve_slot(self.value(), {})

    def is_active(self) -> bool:
        return self._mode != "none"

    def set_expanded(self, expanded: bool) -> None:
        self._expanded = bool(expanded)
        self.header.blockSignals(True)
        self.header.setChecked(self._expanded)
        self.header.blockSignals(False)
        self._apply_expanded()

    def is_expanded(self) -> bool:
        return self._expanded

    def set_replay_available(self, available: bool) -> None:
        self._replay_available = bool(available)
        self._sync_replay()

    def set_warning(self, text: str) -> None:
        self._pending_warning = str(text or "")
        if not self._body_built:
            return
        self.note.setText(self._pending_warning)
        self.note.set_role("warning" if text else "muted")
        self.note.setVisible(bool(text))

    def set_editor_widget(self, widget: Optional[QWidget]) -> None:
        """Attach a caller-owned editor (ParamForm/Timeline) below the rows."""
        if not self._body_built:
            if widget is not self._pending_editor:
                self._pending_editor = widget
            return
        if widget is self._editor:
            return
        if self._editor is not None:
            self.body.layout().removeWidget(self._editor)
            self._editor.setParent(None)
            self._editor.deleteLater()
        self._editor = widget
        if widget is not None:
            self.body.layout().addWidget(widget)

    def editor_widget(self) -> Optional[QWidget]:
        return self._editor if self._body_built else self._pending_editor

    def set_editor_builder(self, builder: Optional[Any]) -> None:
        """Build the caller-owned editor only when this card opens."""
        self._editor_builder = builder

    def body_built(self) -> bool:
        return self._body_built

    # ── state ───────────────────────────────────────────────────────────────
    def _value(self, key: str, default: Any = None) -> Any:
        mode = self._mode
        if mode == "none":
            return self._slot_defaults.get(key, default)
        if mode in ("name", "overrides"):
            if key in self._overrides:
                return self._overrides[key]
            return self._slot_defaults.get(key, default)
        return self._inline.get(key, self._slot_defaults.get(key, default))

    def _selector_options(self) -> list[ChoiceOption]:
        """One flat list of animation types: no groups, no Inline prefix."""
        options = [ChoiceOption(None, self._off_label, muted=True)]
        for type_value in self._types:
            spec = animation_registry.ANIMATION_SPECS.get(type_value)
            reason = self._disabled_types.get(type_value, "")
            options.append(ChoiceOption(
                ("inline", type_value),
                spec.label if spec is not None else type_value.replace(
                    "_", " ").title(),
                disabled_reason=reason,
                tooltip=(spec.label + (" - " + reason if reason else ""))
                        if spec is not None else ""))
        if self._mode in ("name", "overrides") and self._name and not any(
                option.value == ("inline", self._name) for option in options):
            options.insert(1, ChoiceOption(
                self._name, f"{self._name} (unavailable)"))
        return options

    def _selector_value(self) -> Any:
        if self._mode == "none":
            return None
        if self._mode == "inline":
            return ("inline", self._inline.get("type", self._types[0]
                                               if self._types else ""))
        if self._name in self._types:
            return ("inline", self._name)
        return self._name

    def _type_label(self) -> str:
        if self._mode == "none":
            return self._off_label if self._allow_none else "None"
        name = str(self.effective().get("type", ""))
        spec = animation_registry.ANIMATION_SPECS.get(name)
        if spec is not None:
            return spec.label
        return self._name or "Unknown"

    def _sync(self) -> None:
        self._updating = True
        try:
            self.switch.set_value(self._mode != "none")
            data = self.effective()
            self.header.set_type(
                self._type_label(), active=self._mode != "none")
            self._sync_replay()
            if not self._body_built:
                return
            self.selector.set_options(self._selector_options(),
                                      value=self._selector_value())
            self.duration.set_value(self._duration_shown())
            self.easing.set_value(self._value("easing") or "ease-out")
            self._sync_changed()
            self._sync_timing()
            self._sync_cursor_part()
        finally:
            self._updating = False

    def _sync_changed(self) -> None:
        if not self._body_built:
            return
        overridden = set(self._overrides) if self._mode == "overrides" else set()
        if self._mode == "inline":
            overridden = set(self._inline)
        self.duration_row.set_changed("duration_ms" in overridden)
        self.easing_row.set_changed("easing" in overridden)
        active = self._mode != "none"
        for row in (self.duration_row, self.easing_row):
            row.setEnabled(active)
        # 0 is only meaningful while the phase is off: with an animation,
        # 0 ms would be the same as None.
        self.duration.set_range(
            0 if not active else ANIMATION_DURATION_MIN_MS,
            ANIMATION_DURATION_MAX_MS, emit=False)
        self.selector_row.setEnabled(True)

    def _sync_replay(self) -> None:
        self.replay_button.setEnabled(
            self._mode != "none" and self._replay_available)
        self.replay_button.setVisible(self._replay_available)

    def _apply_expanded(self) -> None:
        if self._expanded and not self._body_built:
            self._build_body_impl()
        self.body.setVisible(self._expanded)

    def _spec(self):
        """The registry spec, or one built from a definition stored inline."""
        typ = str(self.effective().get("type", ""))
        spec = animation_registry.ANIMATION_SPECS.get(typ)
        if spec is None and isinstance(self._inline.get("definition"), dict):
            try:
                spec = animation_registry.spec_from_definition(
                    self._inline["definition"])
            except ValueError:
                spec = None
        return spec

    def _duration_shown(self) -> int:
        """The box value: the stored one, else the type's real default."""
        value = self._value("duration_ms", None)
        if value is None:
            spec = self._spec()
            value = spec.param("duration_ms").default if spec else 0
        return self._snap_duration(value)

    # ── timing modes ────────────────────────────────────────────────────────
    def _timing_modes(self) -> list[dict]:
        spec = self._spec()
        return list(spec.timing) if spec is not None else []

    def _speed_param_key(self) -> str:
        """The slot key for the speed-like timing value (AN12).

        The definition names it in its timing entry; older slots used
        the plain "speed" key, which still reads.
        """
        entry = self._speed_entry()
        return str(entry.get("param") or "speed") if entry else "speed"

    def _stored_speed(self, data: Optional[dict] = None) -> Optional[float]:
        data = data if isinstance(data, dict) else self.effective()
        value = data.get(self._speed_param_key())
        if value is None:
            value = data.get("speed")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        return float(value)

    def _unit(self, data: Optional[dict] = None) -> str:
        data = data if isinstance(data, dict) else self.effective()
        spec = self._spec()
        if spec is not None and spec.definition is not None:
            return spec.definition.unit_for(data)
        return "whole"

    def _sample_units(self, data: Optional[dict] = None) -> int:
        """How many units the sample text has, for the derived readout."""
        text = self._sample_text
        if not text.strip():
            return 0
        unit = self._unit(data)
        if unit == "whole":
            return 1
        if unit == "word":
            return len(re.findall(r"\S+", text))
        if unit == "line":
            # No layout here: explicit lines plus a 48 character wrap estimate,
            # which the "about" wording covers.
            lines = text.splitlines() or [text]
            return sum(max(1, math.ceil(len(line) / 48.0)) for line in lines)
        return len(text)

    @staticmethod
    def _speed_suffix(unit: str) -> str:
        return {"letter": "chars/s", "word": "words/s",
                "line": "lines/s"}.get(unit, "items/s")

    def _speed_entry(self) -> Optional[dict]:
        for entry in self._timing_modes():
            if entry.get("param"):
                return entry
        return None

    def _snap_speed(self, value: Any) -> Optional[int]:
        entry = self._speed_entry() or {}
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        low = float(entry.get("min", 1))
        high = float(entry.get("max", 200))
        step = float(entry.get("step", 1)) or 1.0
        number = max(low, min(high, number))
        return int(round(number / step) * step)

    def _current_mode(self, data: Optional[dict] = None) -> str:
        data = data if isinstance(data, dict) else self.effective()
        modes = [entry["id"] for entry in self._timing_modes()]
        if not modes:
            return ""
        mode = str(data.get("timing_mode") or modes[0])
        return mode if mode in modes else modes[0]

    def _on_timing_mode_changed(self, mode_id: Any) -> None:
        if self._updating or self._mode == "none":
            return
        entry = next((item for item in self._timing_modes()
                      if item["id"] == mode_id), None)
        if entry is None:
            return
        data = self.effective()
        units = self._sample_units(data)
        duration = float(self._duration_shown() or 0)
        speed = self._stored_speed(data)
        if speed is None and duration > 0 and units:
            speed = units / (duration / 1000.0)
        values: dict = {"timing_mode": entry["id"]}
        if entry.get("param"):
            if units and duration > 0:
                values[str(entry["param"])] = self._snap_speed(
                    units / (duration / 1000.0))
        elif speed and units:
            values["duration_ms"] = self._snap_duration(
                units / speed * 1000.0)
        self._write_fields(values)

    def _speed_fields(self, speed: float) -> dict:
        values: dict = {self._speed_param_key(): speed}
        units = self._sample_units()
        if units:
            values["duration_ms"] = self._snap_duration(units / speed * 1000.0)
        return values

    def _on_speed_changed(self, value: Any) -> None:
        if self._updating or self._mode == "none":
            return
        speed = self._snap_speed(value)
        if speed is None:
            return
        if speed != value:
            self.speed.set_value(speed)
        self._write_fields(self._speed_fields(speed))

    def _on_speed_preview(self, value: Any) -> None:
        if self._updating or self._mode == "none":
            return
        speed = self._snap_speed(value)
        if speed is None:
            return
        candidate = dict(self._inline)
        candidate.update(self._speed_fields(speed))
        self.preview.emit(candidate)

    def _write_fields(self, values: dict) -> None:
        """Write several slot fields as one change (one undo entry)."""
        if self._mode != "inline":
            return
        for key, value in values.items():
            if value is None:
                self._inline.pop(key, None)
            else:
                self._inline[key] = value
        self._last_on = self.value()
        self._sync()
        self.changed.emit(self.value())

    def keep_timing_after_unit_change(self, values: dict) -> None:
        """Recompute speed for a new unit count, keeping the effective time."""
        speed_entry = self._speed_entry()
        if speed_entry is None or self._current_mode() != speed_entry["id"]:
            return
        duration = float(self._duration_shown() or 0)
        data = dict(self.effective())
        data.update(values)
        units = self._sample_units(data)
        if units and duration > 0:
            self._write_fields({
                self._speed_param_key(): self._snap_speed(
                    units / (duration / 1000.0))})

    def _sync_timing(self) -> None:
        if not self._body_built:
            return
        modes = self._timing_modes()
        visible = bool(modes) and self._mode != "none"
        self.timing_host.setVisible(visible)
        if not visible:
            return
        data = self.effective()
        mode_id = self._current_mode(data)
        self.timing_chips.set_options(
            [ChoiceOption(entry["id"], entry["label"]) for entry in modes],
            value=mode_id)
        self.timing_row.setVisible(len(modes) > 1)
        entry = next(item for item in modes if item["id"] == mode_id)
        units = self._sample_units(data)
        duration = float(self._duration_shown() or 0)
        speed = self._stored_speed(data)
        if speed is None and duration > 0 and units:
            speed = units / (duration / 1000.0)
        speed_entry = self._speed_entry()
        suffix = self._speed_suffix(self._unit(data))
        self.speed_row.setVisible(speed_entry is not None)
        if speed_entry is None:
            self.timing_readout.setText("")
            return
        self.speed.set_range(float(speed_entry.get("min", 1)),
                             float(speed_entry.get("max", 200)), emit=False)
        self.speed.set_step(float(speed_entry.get("step", 1)))
        self.speed.set_suffix(suffix)
        if mode_id == speed_entry["id"]:
            self.duration_row.setEnabled(False)
            self.speed.setEnabled(True)
            shown_speed = speed if speed is not None else float(
                speed_entry.get("min", 1))
            self.speed.set_value(self._snap_speed(shown_speed))
            seconds = (units / shown_speed) if (units and shown_speed) else 0.0
            self.duration.set_value(self._snap_duration(seconds * 1000.0))
            self.timing_readout.setText(
                f"about {seconds:.1f} s for the sample text" if units
                else "The sample text has no units to count.")
        else:
            self.duration_row.setEnabled(True)
            self.speed.setEnabled(False)
            if speed is not None:
                self.speed.set_value(self._snap_speed(speed))
            self.timing_readout.setText(
                f"about {speed:.0f} {suffix} for the sample text"
                if speed else "")

    def _snap_duration(self, value: Any) -> Optional[int]:
        """Nearest 50 ms, clamped; 0 only while the phase is off."""
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        low = 0 if self._mode == "none" else ANIMATION_DURATION_MIN_MS
        number = max(low, min(ANIMATION_DURATION_MAX_MS, number))
        return int(round(number / ANIMATION_DURATION_STEP_MS)
                   * ANIMATION_DURATION_STEP_MS)

    def _on_duration_changed(self, value: Any) -> None:
        snapped = self._snap_duration(value)
        if snapped is None:
            return
        if snapped != value:
            self.duration.set_value(snapped)
        self._write_override("duration_ms", snapped)

    def _on_duration_preview(self, value: Any) -> None:
        snapped = self._snap_duration(value)
        if snapped is None:
            return
        self._write_override("duration_ms", snapped, commit=False)

    # ── writing ─────────────────────────────────────────────────────────────
    def _candidate(self, key: str, value: Any) -> Any:
        """The slot value an override would produce, without writing it."""
        if self._mode == "inline":
            data = dict(self._inline)
        else:
            data = {"use": self._name}
            data.update(self._overrides)
        if value is None:
            data.pop(key, None)
        else:
            data[key] = value
        if self._mode != "inline" and set(data) == {"use"}:
            return data["use"]
        return data

    def _write_override(self, key: str, value: Any, *,
                        commit: bool = True) -> None:
        if self._updating or self._mode == "none":
            return
        if not commit:
            # An in-flight drag: publish the candidate, change nothing here.
            # Syncing the rows now would reset the field's own scrub state.
            self.preview.emit(self._candidate(key, value))
            return
        if self._mode == "inline":
            if value is None:
                self._inline.pop(key, None)
            else:
                self._inline[key] = value
        else:
            if self._mode == "name":
                self._mode = "overrides"
                self._overrides = {}
            if value is None:
                self._overrides.pop(key, None)
                if not self._overrides:
                    self._mode = "name"
            else:
                self._overrides[key] = value
        self._last_on = self.value()
        self._sync()
        self.changed.emit(self.value())

    def _clear_override(self, key: str) -> None:
        if self._mode == "inline":
            self._inline.pop(key, None)
        elif self._mode == "overrides":
            self._overrides.pop(key, None)
            if not self._overrides:
                self._mode = "name"
        else:
            return
        self._sync()
        self.changed.emit(self.value())

    def _on_selector(self, value: Any) -> None:
        if self._updating:
            return
        if value is None:
            self._mode = "none"
            self._name = ""
            self._overrides = {}
            self._inline = {}
        elif isinstance(value, tuple) and value and value[0] == "inline":
            self._mode = "inline"
            self._inline = animation_registry.default_definition(value[1])
            self._name = ""
            self._overrides = {}
        else:
            self._mode = "name"
            self._name = str(value)
            self._overrides = {}
            self._inline = {}
        if self._mode != "none":
            self._last_on = self.value()
        self._sync()
        self.changed.emit(self.value())

    def _on_switch(self, checked: bool) -> None:
        if self._updating:
            return
        if checked:
            if self._last_on is not None and slot_mode(self._last_on) != "none":
                self.set_value(self._last_on)
            else:
                self._select_default()
        else:
            if self._mode != "none":
                self._last_on = self.value()
            self._mode = "none"
            self._name = ""
            self._overrides = {}
            self._inline = {}
            self._sync()
        self.changed.emit(self.value())

    def _select_default(self) -> None:
        for option in self._selector_options():
            if option.value is None or option.disabled_reason:
                continue
            if isinstance(option.value, tuple):
                self._mode = "inline"
                self._inline = animation_registry.default_definition(
                    option.value[1])
            else:
                self._mode = "name"
                self._name = str(option.value)
            self._last_on = self.value()
            self._sync()
            return

    def _on_header_toggled(self, expanded: bool) -> None:
        self._expanded = bool(expanded)
        self._apply_expanded()

    def _on_replay(self) -> None:
        if self._mode != "none":
            self.replay.emit(self.value())

    # ── cursor part ─────────────────────────────────────────────────────────
    @staticmethod
    def _cursor_data(data: dict[str, Any]) -> dict[str, Any]:
        cursor = data.get("cursor", None)
        if isinstance(cursor, dict):
            return dict(cursor)
        return {}

    def _cursor_mode(self) -> str:
        data = self.effective()
        cursor = data.get("cursor", None)
        if cursor in (None, ""):
            return "default"
        if isinstance(cursor, str):
            return "none" if cursor == "none" else "default"
        return "custom"

    def _effective_cursor(self) -> dict[str, Any]:
        return self._cursor_data(self.effective())

    def _sync_cursor_part(self) -> None:
        """Show the cursor part only when the definition declares one."""
        if not self._body_built:
            return
        data = self.effective()
        typ = str(data.get("type", ""))
        spec = self._spec()
        has_cursor = bool(spec is not None and spec.cursor)
        self.tw_title.setText(spec.label if spec is not None else "")
        self.cursor_host.setVisible(has_cursor and self._cursor_part_enabled)
        if not (has_cursor and self._cursor_part_enabled):
            for row in (self.tw_cursor_row, self.tw_char_row,
                        self.tw_color_row, self.tw_blink_row,
                        self.tw_hide_row):
                row.setVisible(False)
            return
        cursor = self._cursor_data(data)
        # The help catalog is keyed by the definition, so a user animation's
        # cursor rows get its own words, not a built-in's.
        for key, row in (("cursor.enabled", self.tw_cursor_row),
                         ("cursor.char", self.tw_char_row),
                         ("cursor.color", self.tw_color_row),
                         ("cursor.blink_ms", self.tw_blink_row),
                         ("cursor.hide_after_ms", self.tw_hide_row)):
            row.set_help_key(f"animation_param.{typ}.{key}")
        for widget in (self.tw_cursor, self.tw_char,
                       self.tw_color, self.tw_blink, self.tw_hide):
            widget.setEnabled(True)
        self.tw_cursor_row.setVisible(True)
        self.tw_cursor.set_value(self._cursor_mode())
        custom_visible = self._cursor_mode() == "custom"
        for row, widget in ((self.tw_char_row, self.tw_char),
                            (self.tw_color_row, self.tw_color),
                            (self.tw_blink_row, self.tw_blink),
                            (self.tw_hide_row, self.tw_hide)):
            widget.setVisible(custom_visible)
            row.setVisible(custom_visible)
        if custom_visible:
            self.tw_char.setText(str(cursor.get("char", "")))
            self.tw_color.set_value(cursor.get("color", "currentColor"))
            self.tw_blink.set_value(cursor.get("blink_ms"))
            self.tw_hide.set_value(cursor.get("hide_after_ms"))

    def _on_cursor_changed(self, value: Any) -> None:
        if self._updating:
            return
        if value == "none":
            self._write_override("cursor", "none")
        elif value == "default":
            self._write_override("cursor", None)
        else:
            self._write_override("cursor", dict(self._effective_cursor()))

    def _set_cursor_field(self, key: str, value: Any) -> None:
        if self._updating or self._mode != "inline":
            return
        cursor = dict(self._effective_cursor())
        if value in (None, ""):
            cursor.pop(key, None)
        else:
            cursor[key] = value
        self._inline["cursor"] = cursor
        self._sync()
        self.changed.emit(self.value())

__all__ = [
    "AnimationPhaseCard", "INLINE_TYPES", "slot_mode", "resolve_slot",
]
