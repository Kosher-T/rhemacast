"""ui/theme_kit/property_row.py

PropertyRow — the wrapper every Theme Designer control sits in — and
PropertySection, the collapsible group around rows.

The row owns layout and state chrome only. It never inspects a value, a
schema range or a property name: the caller supplies the label, the control,
the changed flag, warning text and disabled reason.
"""

from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import QEvent, QPoint, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PyQt6.QtWidgets import (
    QAbstractButton, QApplication, QFrame, QHBoxLayout, QLabel, QSizePolicy,
    QVBoxLayout, QWidget,
)

from ui import tokens
from ui.theme_kit.base import draw_chevron, paint_focus_ring
from ui.theme_kit.panel_layout import GUTTER, TIER_STEP
from ui.theme_kit import parameter_help
from ui.theme_kit.popup import attach_tooltip

#: Width of the leading arrow slot. Tier-2 rows in a tiered panel reserve this
#: gutter whether or not they have an arrow, so all parameter labels share one
#: x; the subparameter body is then indented by ``param_group.SUB_INDENT``
#: (docs/PANEL_ORGANIZATION.md §2). The one source of truth is
#: ``panel_layout.GUTTER``.
DISCLOSURE_GUTTER = GUTTER

#: Space kept clear at the right of the label column for state chrome that is
#: painted over the label rather than laid out beside it.
_CHANGED_CHROME = tokens.CHANGED_DOT_SIZE + tokens.SPACE_4
_WARNING_CHROME = 6 + tokens.SPACE_4
_RESET_CHROME = 16 + 3


class _Marker(QWidget):
    """Tiny state dot beside a label (accent = changed, amber = warning)."""

    def __init__(self, color: str, size: int = tokens.CHANGED_DOT_SIZE,
                 parent=None):
        super().__init__(parent)
        self._color = color
        self._size = size
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self._color))
        painter.drawEllipse(QRectF(0, 0, self._size, self._size))


class _ResetButton(QAbstractButton):
    """A quiet reset-to-default glyph, drawn rather than typed.

    A Unicode ``↺`` would render differently per platform; a painted arc
    keeps the row identical on Windows and Linux and lets the glyph scale
    with the label's font size.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(16, 16)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName("Reset to default")
        self._visible = False
        attach_tooltip(self, "Reset to default")

    def set_shown(self, shown: bool) -> None:
        if self._visible == shown:
            # The initial call passes False while _visible already is False;
            # still apply it, or the overlay starts life visible and reserves
            # label space in rows that have no reset.
            self.setVisible(shown)
            return
        self._visible = shown
        self.setVisible(shown)
        self.update()

    def is_shown(self) -> bool:
        return self._visible

    def paintEvent(self, event) -> None:
        if not self._visible:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        # The glyph is an overlay on the label column while it is showing;
        # wash out the text underneath instead of letting it show through.
        painter.fillRect(self.rect(), QColor(tokens.BG_PANEL))
        rect = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        color = tokens.ACCENT_TEXT if self.underMouse() else tokens.TEXT_MUTED
        if self.hasFocus():
            paint_focus_ring(painter, QRectF(self.rect()),
                             tokens.RADIUS_SM)
            color = tokens.ACCENT_TEXT
        pen = QPen(QColor(color), 1.3)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawArc(rect, 35 * 16, 285 * 16)
        # Arrow head at the open end of the arc.
        head = QPoint(int(rect.right() - 1), int(rect.top() + 2))
        painter.drawLine(head, head + QPoint(-4, 0))
        painter.drawLine(head, head + QPoint(0, 4))
        painter.end()


class _DisclosureArrow(QAbstractButton):
    """Painted chevron that reveals a parameter's subparameters.

    Drawn rather than typed for the same reason as the reset glyph: one glyph
    on every platform, scaling with the row's font size.
    """

    toggled_expanded = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(GUTTER, tokens.CONTROL_HEIGHT)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self._expanded = False
        self.clicked.connect(self._on_clicked)

    def _on_clicked(self) -> None:
        self.set_expanded(not self._expanded, emit=True)

    def set_expanded(self, expanded: bool, *, emit: bool = False) -> None:
        expanded = bool(expanded)
        if expanded == self._expanded:
            if emit:
                self.toggled_expanded.emit(expanded)
            return
        self._expanded = expanded
        self.update()
        if emit:
            self.toggled_expanded.emit(expanded)

    def is_expanded(self) -> bool:
        return self._expanded

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if self.hasFocus():
            paint_focus_ring(painter, QRectF(self.rect()), tokens.RADIUS_SM)
        colour = (tokens.ACCENT_TEXT if self.underMouse() or self.hasFocus()
                  else tokens.TEXT_MUTED)
        draw_chevron(painter,
                     QRectF(self.rect()).center(),
                     "down" if self._expanded else "right",
                     colour, size=5.0)
        painter.end()


class PropertyRow(QFrame):
    """Label + control row with changed/warning/disabled chrome.

    Signals
        reset_requested() — the reset glyph or the context action fired.
        disclosure_toggled(bool) — the parameter's chevron was clicked.

    The control can expose ``begin_scrub`` / ``scrub_to`` / ``end_scrub`` to
    let the label itself be a scrub handle (NumberField does); otherwise the
    label is inert.
    """

    reset_requested = pyqtSignal()
    disclosure_toggled = pyqtSignal(bool)

    def __init__(self, label: str, control: Optional[QWidget] = None, *,
                 label_width: int = tokens.LABEL_COLUMN_WIDTH,
                 full_width: bool = False, changed: bool = False,
                 warning: str = "", disabled_reason: str = "",
                 parent=None):
        super().__init__(parent)
        self.setObjectName("rcPropertyRow")
        self._label_text = str(label)
        self._label_width = label_width
        # A label longer than the configured column grows it instead of
        # eliding. The configured width stays the minimum, so ordinary rows
        # keep the shared column at any panel width.
        self._effective_label_width = int(label_width)
        self._full_width = bool(full_width)
        self._changed = bool(changed)
        self._warning = ""
        self._disabled_reason = ""
        self._base_enabled = True
        self._hovered = False
        self._focus_inside = False
        self._scrub_active = False
        self._scrub_origin = QPoint()
        self._scrubbing_control = False
        self._disclosure: Optional[_DisclosureArrow] = None
        self._disclosure_enabled = False
        self._disclosure_reserved = False
        self._gutter: Optional[QWidget] = None
        self._label_hint = ""
        self._help_key = ""
        self._direct_help = ""
        #: Legacy-only: keep the old "tip is the label" behavior for a section
        #: that is explicitly out of scope (the Designer's Effects section).
        self._echo_label = False
        self.setMouseTracking(True)

        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(0, 0, 0, 0)
        self._outer.setSpacing(2)

        self._label_row = QWidget(self)
        self._label_layout = QHBoxLayout(self._label_row)
        self._label_layout.setContentsMargins(0, 0, 0, 0)
        self._label_layout.setSpacing(0)

        # The label is the only layout item. Every leading slot (the arrow or
        # its reserved gutter) is inserted before it by set_disclosure().
        self._label = QLabel(self._label_text, self)
        self._label.setTextFormat(Qt.TextFormat.PlainText)
        self._label.setSizePolicy(QSizePolicy.Policy.Ignored,
                                  QSizePolicy.Policy.Preferred)
        self._label.setStyleSheet(
            f"color: {tokens.TEXT_SECONDARY};"
            f"font-size: {tokens.TYPE_CAPTION}px;"
            f"font-weight: {tokens.WEIGHT_MEDIUM};"
            "background: transparent;")
        attach_tooltip(self._label, lambda: self._label_tooltip(),
                       avoid=lambda: self,
                       order=("left", "right", "above", "below"))
        self._label_layout.addWidget(self._label, 1)

        # State dots are painted over the trailing end of the label column,
        # never laid out before the label: the label must start exactly at the
        # tier's gutter (docs/PANEL_ORGANIZATION.md §2).
        self._changed_dot = _Marker(tokens.ACCENT, parent=self._label_row)
        self._changed_dot.setProperty("role", "changed")
        self._changed_dot.hide()

        self._warning_dot = _Marker(tokens.WARNING, 6,
                                    parent=self._label_row)
        attach_tooltip(self._warning_dot, lambda: self._warning)
        self._warning_dot.hide()

        self._reset = _ResetButton(self)
        self._reset.clicked.connect(self.reset_requested)
        self._reset.set_shown(False)

        self._reset_above = False
        self._spacer: Optional[QWidget] = None
        self._label_control: Optional[QWidget] = None

        self._control_host = QWidget(self)
        self._control_layout = QHBoxLayout(self._control_host)
        self._control_layout.setContentsMargins(0, 0, 0, 0)
        self._control_layout.setSpacing(tokens.SPACE_4)
        self._control: Optional[QWidget] = None

        self._build_layout()
        if control is not None:
            self.set_control(control)

        # Re-elide when the row or font changes.
        self._label.installEventFilter(self)
        QApplication.instance().focusChanged.connect(self._on_focus_changed)

        self.set_changed(changed)
        self.set_warning(warning)
        if disabled_reason:
            self.set_disabled_reason(disabled_reason)

    # ── construction ────────────────────────────────────────────────────────
    def _build_layout(self) -> None:
        while self._outer.count():
            item = self._outer.takeAt(0)
            if item.widget() is not None:
                item.widget().setParent(None)
        if self._full_width:
            self._label_row.setMinimumWidth(0)
            if self._reset_above:
                if self._spacer is None:
                    self._spacer = QWidget(self)
                    self._spacer.setFixedHeight(16)
                    self._spacer.setAttribute(
                        Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
                self._outer.addWidget(self._spacer)
            self._outer.addWidget(self._label_row)
            self._outer.addWidget(self._control_host)
        else:
            self._effective_label_width = self.required_label_width()
            self._label_row.setFixedWidth(self._effective_label_width)
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(tokens.SPACE_4)
            row.addWidget(self._label_row, 0)
            row.addWidget(self._control_host, 1)
            self._outer.addLayout(row)
        # The reset glyph and the state dots are overlays, not layout items:
        # they must not steal width from the label column when hidden.
        self._reset.setParent(self)
        self._reset.raise_()
        self._position_chrome()

    def _label_chrome(self) -> int:
        """Width in the label row that is not the text itself."""
        chrome = _CHANGED_CHROME + _RESET_CHROME
        if self._disclosure_reserved:
            chrome += DISCLOSURE_GUTTER
        if self._warning_dot.isVisible():
            chrome += _WARNING_CHROME
        return chrome

    def required_label_width(self) -> int:
        """The configured column, or the width this label actually needs."""
        metrics = QFontMetrics(self._label.font())
        needed = metrics.horizontalAdvance(self._label_text) + self._label_chrome()
        return max(int(self._label_width), needed)

    def _update_label_column(self) -> None:
        """Grow the label column to its text; never shrink below the minimum."""
        if self._full_width:
            return
        width = self.required_label_width()
        if width == self._effective_label_width:
            return
        self._effective_label_width = width
        self._label_row.setFixedWidth(width)
        self._position_chrome()

    def _sync_label_width(self) -> None:
        # The same chrome the column was sized with, so text never elides to
        # make room for a dot that is painted over the column, not laid out.
        # Two pixels of slack keep ``elidedText`` from replacing the last glyph
        # when the text is exactly as wide as the space it was given.
        control_w = (self._label_control.width()
                     if self._label_control is not None else 0)
        available = max(0, self._label_row.width() - self._label_chrome()
                        - control_w + 2)
        metrics = QFontMetrics(self._label.font())
        elided = metrics.elidedText(self._label_text,
                                    Qt.TextElideMode.ElideRight,
                                    max(0, available))
        if elided != self._label.text():
            self._label.setText(elided)

    def set_label_tooltip(self, text: str) -> None:
        """Show a fixed hint when the label is hovered (Width/Height use this)."""
        self._label_hint = str(text or "")

    def set_help_key(self, key: str) -> None:
        """Look the label help up in the one catalog by this key."""
        self._help_key = str(key or "")

    def help_key(self) -> str:
        return self._help_key

    def set_echo_label_tooltip(self, echo: bool) -> None:
        """Keep the pre-AN2 label tip. Only the out-of-scope Effects section."""
        self._echo_label = bool(echo)

    def set_help(self, text: str) -> None:
        """Direct help for a row whose text comes from a registry entry."""
        self._direct_help = str(text or "")

    def _label_tooltip(self) -> str:
        """Help for this label, or nothing. Never the label itself."""
        if self._echo_label:
            # Out-of-scope section (Effects): exactly the pre-AN2 tip.
            text = self._label_hint or self._label_text
            if self._disabled_reason:
                text = f"{text}: {self._disabled_reason}"
            return text
        text = self._direct_help
        if not text and self._help_key:
            text = parameter_help.tooltip(self._help_key)
        if not text:
            text = self._label_hint
        if self._disabled_reason:
            text = (text + "\n" if text else "") + self._disabled_reason
        return "" if text.strip() == self._label_text else text

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_label_column()
        self._sync_label_width()
        self._position_chrome()

    def _position_chrome(self) -> None:
        """Place the reset glyph and the state dots on the trailing edge."""
        if self._full_width:
            base = max(0, self.width())
            reset_y = 0 if self._reset_above else 4
        else:
            base = max(0, self._effective_label_width)
            reset_y = max(0, (tokens.CONTROL_HEIGHT - 16) // 2)
        self._reset.move(max(0, base - 17), reset_y)
        self._reset.raise_()

        label_w = max(0, self._label_row.width())
        row_h = self._label_row.height()
        x = label_w - 17 - tokens.SPACE_4
        if self._changed_dot.isVisible():
            x -= self._changed_dot.width()
            self._changed_dot.move(
                max(0, x),
                max(0, (row_h - self._changed_dot.height()) // 2))
            self._changed_dot.raise_()
            x -= tokens.SPACE_4
        if self._warning_dot.isVisible():
            x -= self._warning_dot.width()
            self._warning_dot.move(
                max(0, x),
                max(0, (row_h - self._warning_dot.height()) // 2))
            self._warning_dot.raise_()

    def eventFilter(self, obj, event) -> bool:
        if obj is self._label:
            if event.type() == QEvent.Type.Resize:
                self._sync_label_width()
            elif event.type() == QEvent.Type.MouseButtonPress:
                if self._begin_label_scrub(event):
                    return True
            elif event.type() == QEvent.Type.MouseMove:
                if self._scrub_active and self._scrubbing_control:
                    self._move_label_scrub(event)
                    return True
            elif event.type() == QEvent.Type.MouseButtonRelease:
                if self._scrub_active and self._scrubbing_control:
                    self._end_label_scrub()
                    return True
        return super().eventFilter(obj, event)

    # ── control ─────────────────────────────────────────────────────────────
    def set_control(self, control: QWidget) -> None:
        if self._control is control:
            return
        if self._control is not None:
            self._control_layout.removeWidget(self._control)
            self._control.setParent(None)
        self._control = control
        control.setParent(self._control_host)
        control.setSizePolicy(QSizePolicy.Policy.Expanding,
                              control.sizePolicy().verticalPolicy())
        self._control_layout.addWidget(control, 1)
        self._base_enabled = control.isEnabled()
        if self._disabled_reason:
            control.setEnabled(False)
        if hasattr(control, "begin_scrub"):
            self._label.setCursor(Qt.CursorShape.SizeHorCursor)
        else:
            self._label.unsetCursor()

    def control(self) -> Optional[QWidget]:
        return self._control

    def set_reset_above(self, above: bool) -> None:
        """Full-width rows: give the reset glyph its own line above the label."""
        value = bool(above)
        if value == self._reset_above:
            return
        self._reset_above = value
        self._build_layout()
        self._position_chrome()

    def add_label_control(self, control: QWidget) -> None:
        """Put a small control on the label line instead of below it."""
        if self._label_control is control:
            return
        if self._label_control is not None:
            self._label_layout.removeWidget(self._label_control)
            self._label_control.setParent(None)
        self._label_control = control
        self._label_layout.addWidget(control, 0)
        self._sync_label_width()

    def set_label(self, text: str) -> None:
        self._label_text = str(text)
        if self._disclosure is not None:
            self._disclosure.setAccessibleName(
                f"Toggle {self._label_text} options")
            self._disclosure.setToolTip(f"Toggle {self._label_text} options")
        self._update_label_column()
        self._sync_label_width()

    def set_label_column_width(self, width: int) -> None:
        """Adopt a shared column width; the row never drops below it."""
        if self._full_width:
            return
        self._label_width = max(int(width), self._label_width)
        self._update_label_column()
        self._sync_label_width()

    def label(self) -> str:
        return self._label_text

    # ── disclosure (Tier 3) ─────────────────────────────────────────────────
    def set_disclosure(self, enabled: bool, expanded: bool = False, *,
                       reserve: bool = False) -> None:
        """Give the row a chevron that opens its subparameters.

        The chevron takes the row's leading gutter and subparameter rows are
        indented by the same amount, so the labels line up. A row without
        subparameters never gets a chevron, but ``reserve`` keeps its empty
        gutter so every parameter label in a tiered panel starts at the same
        x whether or not it has subparameters.
        """
        self._disclosure_enabled = bool(enabled)
        self._disclosure_reserved = bool(reserve) or bool(enabled)
        if self._disclosure_reserved:
            if self._disclosure is None:
                arrow = _DisclosureArrow(self)
                arrow.set_expanded(expanded)
                arrow.setAccessibleName(f"Toggle {self._label_text} options")
                arrow.setToolTip(f"Toggle {self._label_text} options")
                arrow.toggled_expanded.connect(self._on_disclosure_toggled)
                self._disclosure = arrow
                self._label_layout.insertWidget(0, arrow)
            if self._gutter is None:
                gutter = QWidget(self)
                gutter.setFixedSize(GUTTER, tokens.CONTROL_HEIGHT)
                gutter.setAttribute(
                    Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
                self._gutter = gutter
                self._label_layout.insertWidget(0, gutter)
            self._disclosure.setVisible(self._disclosure_enabled)
            self._gutter.setVisible(not self._disclosure_enabled)
            if self._disclosure_enabled:
                self._disclosure.set_expanded(expanded)
        else:
            if self._disclosure is not None:
                self._disclosure.setVisible(False)
            if self._gutter is not None:
                self._gutter.setVisible(False)
        self._apply_control_indent()
        self._update_label_column()
        self._sync_label_width()
        self._position_chrome()

    def _apply_control_indent(self) -> None:
        """Stacked rows start at their label, so indent by the arrow gutter.

        Inline rows already sit after the fixed label column; only a
        full-width row puts its control on a second line that would otherwise
        begin at the row edge.
        """
        left = GUTTER if (self._full_width and self._disclosure_reserved) else 0
        self._control_layout.setContentsMargins(left, 0, 0, 0)

    def _on_disclosure_toggled(self, expanded: bool) -> None:
        self.disclosure_toggled.emit(bool(expanded))

    def set_disclosure_expanded(self, expanded: bool) -> None:
        if self._disclosure is not None:
            self._disclosure.set_expanded(expanded)

    def disclosure_expanded(self) -> bool:
        return bool(self._disclosure is not None
                    and self._disclosure.is_expanded())

    def has_disclosure(self) -> bool:
        return bool(self._disclosure_enabled and self._disclosure is not None)

    # ── state chrome ────────────────────────────────────────────────────────
    def set_changed(self, changed: bool) -> None:
        self._changed = bool(changed)
        self._changed_dot.setVisible(self._changed)
        self._sync_label_width()
        self._refresh_reset()

    def is_changed(self) -> bool:
        return self._changed

    def set_warning(self, text: str) -> None:
        self._warning = str(text or "")
        self._warning_dot.setVisible(bool(self._warning))
        self._update_label_column()
        self._sync_label_width()
        self._refresh_reset()

    def warning(self) -> str:
        return self._warning

    def set_disabled_reason(self, reason: str) -> None:
        self._disabled_reason = str(reason or "")
        disabled = bool(self._disabled_reason)
        if self._control is not None:
            self._control.setEnabled(
                self._base_enabled and not disabled)
        self._label.setStyleSheet(
            f"color: {tokens.TEXT_MUTED if disabled else tokens.TEXT_SECONDARY};"
            f"font-size: {tokens.TYPE_CAPTION}px;"
            f"font-weight: {tokens.WEIGHT_MEDIUM};"
            "background: transparent;")
        self.setProperty("disabled", disabled)
        self._reset.setEnabled(not disabled)
        self._refresh_reset()

    def disabled_reason(self) -> str:
        return self._disabled_reason

    def set_reset_visible_mode(self, mode: str) -> None:
        """``hover`` (default), ``always`` or ``never``."""
        self._reset_mode = mode
        self._refresh_reset()

    _reset_mode = "hover"

    def _refresh_reset(self) -> None:
        if self._reset_mode == "never":
            shown = False
        elif self._reset_mode == "always":
            shown = True
        else:
            shown = (self._changed or self._hovered or self._focus_inside)
        changed = self._reset.isVisible() != shown
        self._reset.set_shown(shown)
        if changed:
            self._sync_label_width()
        self._position_chrome()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self._refresh_reset()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self._refresh_reset()
        super().leaveEvent(event)

    def _on_focus_changed(self, old, new) -> None:
        inside = new is self or (new is not None
                                 and self.isAncestorOf(new))
        if inside != self._focus_inside:
            self._focus_inside = inside
            self._refresh_reset()

    # ── label scrubbing ────────────────────────────────────────────────────
    def _begin_label_scrub(self, event) -> bool:
        control = self._control
        if control is None or not hasattr(control, "begin_scrub"):
            return False
        if not control.isEnabled():
            return False
        self._scrub_origin = event.globalPosition().toPoint()
        self._scrub_active = True
        self._scrubbing_control = True
        control.begin_scrub()
        event.accept()
        return True

    def _move_label_scrub(self, event) -> None:
        control = self._control
        delta = event.globalPosition().toPoint() - self._scrub_origin
        if hasattr(control, "scrub_to"):
            control.scrub_to(delta.x(), event.modifiers())
        event.accept()

    def _end_label_scrub(self) -> None:
        control = self._control
        self._scrub_active = False
        self._scrubbing_control = False
        if control is not None and hasattr(control, "end_scrub"):
            control.end_scrub()

    # ── size ────────────────────────────────────────────────────────────────
    def sizeHint(self) -> QSize:
        hint = super().sizeHint()
        if not self._full_width:
            hint.setHeight(max(tokens.CONTROL_HEIGHT, hint.height()))
        return hint


# ─── Sections ───────────────────────────────────────────────────────────────

class _SectionHeader(QAbstractButton):
    toggled_expanded = pyqtSignal(bool)

    def __init__(self, title: str, *, tiered: bool = False, parent=None):
        super().__init__(parent)
        self._title = str(title)
        self._tiered = bool(tiered)
        self._count = 0
        self._expanded = True
        self.setCheckable(True)
        self.setChecked(True)
        self.setFixedHeight(tokens.BUTTON_HEIGHT)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName(f"{title} section")
        self.clicked.connect(self._on_clicked)

    def _on_clicked(self, checked: bool) -> None:
        self._expanded = bool(checked)
        self.toggled_expanded.emit(self._expanded)
        self.update()

    def set_expanded(self, expanded: bool) -> None:
        if self._expanded == bool(expanded):
            return
        self._expanded = bool(expanded)
        self.setChecked(self._expanded)
        self.update()

    def set_count(self, count: int) -> None:
        if self._count == count:
            return
        self._count = int(count)
        self.update()

    def enterEvent(self, event) -> None:
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = self.rect()
        if self.underMouse():
            painter.fillRect(rect, QColor(tokens.BG_CARD))
        if self.hasFocus():
            paint_focus_ring(painter, QRectF(rect).adjusted(1, 1, -1, -1),
                             tokens.RADIUS_SM)

        # A tiered heading puts its chevron in the same GUTTER slot every row
        # uses and starts its text where a Tier-2 label starts, so the group
        # name sits one gutter left of its parameters (docs/PANEL_ORGANIZATION.md §2).
        if self._tiered:
            chevron_x = 0
            text_left = GUTTER
        else:
            chevron_x = 8
            text_left = 26
        draw_chevron(
            painter,
            QRectF(chevron_x, 0, GUTTER, rect.height()).center(),
            "down" if self._expanded else "right",
            tokens.TEXT_SECONDARY if self.underMouse() else tokens.TEXT_MUTED,
            size=6.0)
        text_rect = rect.adjusted(text_left, 0, -34 if self._count else -8, 0)
        f = QFont(self.font())
        f.setPixelSize(11)
        f.setWeight(QFont.Weight(tokens.WEIGHT_SEMIBOLD))
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.6)
        painter.setFont(f)
        painter.setPen(QColor(tokens.TEXT_SECONDARY))
        metrics = QFontMetrics(f)
        painter.drawText(
            text_rect,
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            metrics.elidedText(self._title.upper(),
                               Qt.TextElideMode.ElideRight,
                               text_rect.width()))

        if self._count:
            badge_w = 18
            badge = QRectF(rect.right() - badge_w - 8,
                           (rect.height() - 16) / 2, badge_w, 16)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(tokens.ACCENT_TINT))
            painter.drawRoundedRect(badge, 8, 8)
            f2 = QFont(self.font())
            f2.setPixelSize(10)
            f2.setWeight(QFont.Weight(tokens.WEIGHT_SEMIBOLD))
            painter.setFont(f2)
            painter.setPen(QColor(tokens.ACCENT_TEXT))
            painter.drawText(badge, int(Qt.AlignmentFlag.AlignCenter),
                             str(self._count))
        painter.end()


class PropertySection(QWidget):
    """Collapsible group of PropertyRows.

    ``state_key`` is passed back in ``expanded_changed(state_key, expanded)``
    so the caller can persist collapse state; the section itself never writes
    settings.
    """

    expanded_changed = pyqtSignal(str, bool)

    def __init__(self, title: str, *, state_key: str = "",
                 expanded: bool = True, tiered: bool = False, parent=None):
        super().__init__(parent)
        self.state_key = state_key or title
        self._rows: list[PropertyRow] = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.header = _SectionHeader(title, tiered=tiered)
        self.header.set_expanded(expanded)
        layout.addWidget(self.header)
        layout.addSpacing(tokens.SPACE_4)

        self.body = QWidget(self)
        self._body_layout = QVBoxLayout(self.body)
        self._body_layout.setContentsMargins(TIER_STEP if tiered else 0, 0, 0,
                                             tokens.SPACE_8)
        self._body_layout.setSpacing(tokens.SPACE_4)
        layout.addWidget(self.body)
        self.body.setVisible(expanded)

        self.header.toggled_expanded.connect(self._on_toggled)

    def _on_toggled(self, expanded: bool) -> None:
        self.body.setVisible(expanded)
        self.expanded_changed.emit(self.state_key, expanded)

    def add_row(self, row: QWidget) -> QWidget:
        self._body_layout.addWidget(row)
        if isinstance(row, PropertyRow):
            self._rows.append(row)
            self._align_rows()
        return row

    def _align_rows(self) -> None:
        """Give every row in the section the widest label column."""
        rows = []
        for row in self._rows:
            try:
                if row.parent() is not None:
                    rows.append(row)
            except RuntimeError:
                # A rebuilt form deleted the underlying widget.
                continue
        self._rows = rows
        if not rows:
            return
        width = max(row.required_label_width() for row in rows)
        for row in rows:
            row.set_label_column_width(width)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._align_rows()

    def add_widget(self, widget: QWidget) -> QWidget:
        self._body_layout.addWidget(widget)
        return widget

    def add_layout(self, layout) -> None:
        self._body_layout.addLayout(layout)

    def set_changed_count(self, count: int) -> None:
        self.header.set_count(count)

    def set_expanded(self, expanded: bool) -> None:
        self.header.set_expanded(expanded)
        self.body.setVisible(bool(expanded))

    def is_expanded(self) -> bool:
        return self.body.isVisible()


__all__ = ["PropertyRow", "PropertySection"]
