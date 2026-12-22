"""ui/theme_kit/popup.py

The kit's own floating surfaces: dropdowns, colour pickers, easing cards,
sample lists, and tooltips. No ``QComboBox``/``QMenu``/``QToolTip`` native
popup is used, so Linux and Windows show the same surface, row metrics and
placement rules.

A popup is a top-level ``Qt.Popup`` window painted by us. Placement is
clamped to the active screen's available geometry, opening above the anchor
when there is no room below, so a list can never open off-screen.
"""

from __future__ import annotations

from typing import Callable, Optional

from PyQt6.QtCore import (
    QEvent, QObject, QPoint, QRect, QRectF, QSize, Qt, QTimer, pyqtSignal,
)
from PyQt6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PyQt6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from ui import tokens

_TEXT_ROLE = Qt.ItemDataRole.UserRole + 90


class PopupSurface(QWidget):
    """Opaque rounded surface with a translucent gutter and 1 px edge."""

    #: Emitted after the surface closes. Popups are not deleted on close
    #: (``WA_DeleteOnClose`` is off), so an owning field that waits for
    #: ``destroyed`` never hears about a close and keeps a stale reference —
    #: the second click then only "closes" an already hidden popup.
    closed = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None, *,
                 popup: bool = True, radius: int = tokens.RADIUS_MD):
        # Flags must be passed at construction: setting them afterwards
        # recreates the window without a transient parent, and Wayland then
        # refuses to make the popup grabbing ("Failed to create grabbing
        # popup ... has a transientParent set"), so it never stays visible.
        flags = Qt.WindowType.FramelessWindowHint
        flags |= (Qt.WindowType.Popup if popup else Qt.WindowType.ToolTip)
        flags |= Qt.WindowType.NoDropShadowWindowHint
        super().__init__(parent, flags)
        self._radius = radius
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        if not popup:
            self.setAttribute(
                Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        outer = QVBoxLayout(self)
        gutter = tokens.POPUP_GUTTER
        outer.setContentsMargins(gutter, gutter, gutter, gutter)
        outer.setSpacing(0)
        self.body = QWidget(self)
        self.body.setObjectName("rcKitPopupBody")
        self.body.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.body.setStyleSheet(
            "QWidget#rcKitPopupBody { background: transparent; }")
        outer.addWidget(self.body)
        self.content = QVBoxLayout(self.body)
        self.content.setContentsMargins(
            tokens.SPACE_8, tokens.SPACE_8, tokens.SPACE_8, tokens.SPACE_8)
        self.content.setSpacing(tokens.SPACE_4)

    # ── painting ────────────────────────────────────────────────────────────
    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        gutter = tokens.POPUP_GUTTER
        surface = QRectF(self.rect()).adjusted(
            gutter, gutter, -gutter, -gutter)
        # A cheap, platform-independent halo: six translucent rings instead
        # of QGraphicsDropShadowEffect (which Windows renders differently).
        for step in range(gutter, 0, -1):
            alpha = max(2, 14 - step * 2)
            halo = surface.adjusted(-step, -step, step, step)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, alpha))
            painter.drawRoundedRect(halo, self._radius + step,
                                    self._radius + step)
        painter.setBrush(QColor(tokens.BG_POPOVER))
        painter.setPen(QPen(QColor(tokens.BORDER_POPOVER), 1))
        painter.drawRoundedRect(surface, self._radius, self._radius)
        painter.end()

    # ── placement ───────────────────────────────────────────────────────────
    def follow(self, widget: Optional[QWidget]) -> None:
        """Adopt a transient parent before the surface is shown.

        Wayland refuses to map a tooltip or popup without a transient parent
        ("Failed to create popup. Ensure popup ... has a transientParent
        set"). The kit tooltip is a long-lived singleton created before any
        window exists, so the parent is adopted on every show. This sets the
        platform window's transient parent; it does not reparent the widget,
        so a settings dialog closing can never destroy the shared surface.
        """
        window = widget.window() if widget is not None else None
        if window is None:
            window = QApplication.activeWindow()
        if window is None:
            return
        if window.windowHandle() is None:
            window.winId()
        parent = window.windowHandle()
        if parent is None:
            return
        if self.windowHandle() is None:
            self.winId()
        handle = self.windowHandle()
        if handle is not None and handle.transientParent() is not parent:
            handle.setTransientParent(parent)

    @staticmethod
    def _screen_for(global_point: QPoint):
        screen = QGuiApplication.screenAt(global_point)
        return screen or QGuiApplication.primaryScreen()

    def _place(self, anchor_rect: QRect, width: Optional[int], *,
               max_height: Optional[int], gap: int, prefer_above: bool,
               align: str) -> None:
        screen = self._screen_for(anchor_rect.center())
        available = screen.availableGeometry() if screen else QRect(
            0, 0, 1920, 1080)

        wanted = width if width is not None else anchor_rect.width()
        wanted = max(120, min(wanted, available.width() - 2 * tokens.SPACE_8))
        self.setFixedWidth(wanted)
        self.adjustSize()
        height = self.sizeHint().height()
        if max_height is not None:
            height = min(height, max_height)
        height = min(height, available.height() - 2 * tokens.SPACE_8)
        self.resize(wanted, height)

        if align == "right":
            x = anchor_rect.right() - wanted + 1
        elif align == "center":
            x = anchor_rect.center().x() - wanted // 2
        else:
            x = anchor_rect.left()
        x = max(available.left() + tokens.SPACE_4,
                min(x, available.right() - wanted - tokens.SPACE_4 + 1))

        below = anchor_rect.bottom() + gap
        above = anchor_rect.top() - gap - height
        room_below = available.bottom() - below
        room_above = anchor_rect.top() - gap - available.top()
        if prefer_above and room_above >= height:
            y = above
        elif room_below >= height:
            y = below
        elif room_above >= height or room_above > room_below:
            y = max(available.top() + tokens.SPACE_4, above)
        else:
            y = max(available.top() + tokens.SPACE_4,
                    min(below, available.bottom() - height -
                        tokens.SPACE_4 + 1))
        self.move(x, y)

    def show_below(self, anchor: QWidget, *, width: Optional[int] = None,
                   max_height: Optional[int] = tokens.POPUP_MAX_HEIGHT,
                   gap: int = 2, align: str = "left",
                   prefer_above: bool = False) -> None:
        top_left = anchor.mapToGlobal(QPoint(0, 0))
        rect = QRect(top_left, anchor.size())
        self._place(rect, width, max_height=max_height, gap=gap,
                    prefer_above=prefer_above, align=align)
        self.show()
        self.raise_()

    def show_for(self, anchor: QWidget, *, width: Optional[int] = None,
                 max_height: Optional[int] = tokens.POPUP_MAX_HEIGHT,
                 gap: int = 6, avoid: Optional[QRect] = None,
                 order: Optional[tuple] = None) -> None:
        """Show next to a widget without covering it (tooltips)."""
        top_left = anchor.mapToGlobal(QPoint(0, 0))
        rect = QRect(top_left, anchor.size())
        screen = self._screen_for(rect.center())
        available = screen.availableGeometry() if screen else QRect(
            0, 0, 1920, 1080)
        wanted = width if width is not None else 270
        wanted = max(120, min(wanted, available.width() - 2 * tokens.SPACE_8))
        self.setFixedWidth(wanted)
        self.adjustSize()
        height = self.sizeHint().height()
        if max_height is not None:
            height = min(height, max_height)
        height = min(height, available.height() - 2 * tokens.SPACE_8)
        self.resize(wanted, height)
        self.move(tooltip_position(rect, QSize(wanted, height), available,
                                   gap=gap, avoid=avoid, order=order))
        self.show()
        self.raise_()

    def show_at(self, global_pos: QPoint, *, width: Optional[int] = None,
                max_height: Optional[int] = tokens.POPUP_MAX_HEIGHT,
                gap: int = 2) -> None:
        # Anchor is a zero-size rect at the pointer; content grows down/right
        # and flips above when the screen bottom is close.
        rect = QRect(global_pos, QSize(1, 1))
        self._place(rect, width, max_height=max_height, gap=gap,
                    prefer_above=False, align="left")
        self.show()
        self.raise_()

    # ── keys ────────────────────────────────────────────────────────────────
    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.close()
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event) -> None:
        self.closed.emit()
        super().closeEvent(event)


# ─── Tooltips ───────────────────────────────────────────────────────────────

#: Default try order for a tooltip: below the anchor, then above, then beside.
TOOLTIP_ORDER = ("below", "above", "right", "left")


def tooltip_position(anchor, tip, available, *, gap: int = 6,
                     avoid: Optional[QRect] = None,
                     order: Optional[tuple] = None) -> QPoint:
    """Top-left for a tooltip that does not cover what it describes.

    Tries the sides in ``order`` (below, above, right, left by default). The
    tooltip is never placed over ``avoid`` (the anchor by default), and it is
    clamped to the available screen so it cannot clip off the edge. A dense
    form passes ``avoid`` as its whole row and ``order`` with the sides first,
    so the tip lands beside the row instead of over the control underneath.
    """
    if not isinstance(anchor, QRect):
        anchor = QRect(*anchor)
    if not isinstance(available, QRect):
        available = QRect(*available)
    tip = tip if isinstance(tip, QSize) else QSize(*tip)

    blocked = avoid if isinstance(avoid, QRect) else anchor
    # The candidates are measured from the thing that must stay uncovered, so
    # "beside" really means beside the row, not beside its label.
    base = blocked

    def place(x: int, y: int) -> tuple[bool, QPoint]:
        x = max(available.left(),
                min(int(x), available.right() - tip.width() + 1))
        y = max(available.top(),
                min(int(y), available.bottom() - tip.height() + 1))
        rect = QRect(x, y, tip.width(), tip.height())
        return (available.contains(rect) and not rect.intersects(blocked),
                QPoint(x, y))

    positions = {
        "below": (base.left(), base.bottom() + gap),
        "above": (base.left(), base.top() - gap - tip.height()),
        "right": (base.right() + gap, base.top()),
        "left": (base.left() - gap - tip.width(), base.top()),
    }
    ordered = [positions[name] for name in (order or TOOLTIP_ORDER)
               if name in positions]
    for x, y in ordered:
        fits, point = place(x, y)
        if fits:
            return point
    return place(*ordered[0])[1]


class _TooltipPopup(PopupSurface):
    def __init__(self):
        super().__init__(popup=False, radius=tokens.RADIUS_SM)
        self.content.setContentsMargins(
            tokens.SPACE_8, tokens.SPACE_4, tokens.SPACE_8, tokens.SPACE_4)
        self.content.setSpacing(2)
        self._label = QLabel()
        self._label.setWordWrap(True)
        self._label.setTextFormat(Qt.TextFormat.PlainText)
        self._label.setStyleSheet(
            f"color: {tokens.TEXT_PRIMARY};"
            f"font-size: {tokens.TYPE_CAPTION}px;"
            f"background: transparent;")
        self.content.addWidget(self._label)
        self._more = QLabel()
        self._more.setWordWrap(True)
        self._more.setTextFormat(Qt.TextFormat.PlainText)
        self._more.setStyleSheet(
            f"color: {tokens.ACCENT_TEXT};"
            f"font-size: {tokens.TYPE_CAPTION}px;"
            f"background: transparent;")
        self._more.hide()
        self.content.addWidget(self._more)
        self.setMaximumWidth(320)

    def set_text(self, text: str, learn_more: str = "") -> None:
        self._label.setText(text)
        self._more.setVisible(bool(learn_more))
        self._more.setText(learn_more)


class TooltipManager(QObject):
    """One hover tooltip for the whole kit, with 500 ms hover delay.

    Tooltips are our own widget so Windows and Linux cannot disagree about
    padding, radius, wrapping or maximum width. ``attach_tooltip`` accepts a
    callable so a stateful control can update its text without re-attaching.
    """

    _instance: Optional["TooltipManager"] = None

    @classmethod
    def instance(cls) -> "TooltipManager":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self):
        super().__init__()
        self._popup = _TooltipPopup()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(400)
        self._timer.timeout.connect(self._show_pending)
        self._widget: Optional[QWidget] = None
        self._text: Callable[[], str] | str = ""
        self._more: str = ""
        self._avoid: object = None
        self._avoid_widget: Optional[QWidget] = None
        self._order: Optional[tuple] = None
        self._placed_at: Optional[tuple] = None
        app = QApplication.instance()
        if app is not None:
            # Any click hides the tip, wherever it lands (a control, a chip,
            # the popup's own anchor), and a focus move away hides it too.
            app.installEventFilter(self)
            app.focusChanged.connect(self._on_focus_changed)

    def attach(self, widget: QWidget,
               text: Callable[[], str] | str, learn_more: str = "",
               avoid: object = None, order: Optional[tuple] = None) -> None:
        widget.setProperty("_rc_kit_tooltip", text)
        widget.setProperty("_rc_kit_tooltip_more", learn_more)
        widget.setProperty("_rc_kit_tooltip_avoid", avoid)
        widget.setProperty("_rc_kit_tooltip_order", order)
        widget.installEventFilter(self)
        if isinstance(avoid, QWidget):
            # The row moves (scroll, layout), not always the label: follow it.
            avoid.setProperty("_rc_kit_tooltip_owner", widget)
            avoid.installEventFilter(self)

    @staticmethod
    def _resolve(value: Callable[[], str] | str) -> str:
        try:
            return value() if callable(value) else str(value)
        except Exception:
            return ""

    @staticmethod
    def _dragging() -> bool:
        """True while any mouse button is held (a Stage/field drag)."""
        return QApplication.mouseButtons() != Qt.MouseButton.NoButton

    def _show_pending(self) -> None:
        if self._dragging():
            # A hover that started before the press must not bloom into a
            # tooltip halfway through a Stage drag.
            self.hide()
            return
        widget = self._widget
        try:
            visible = widget is not None and widget.isVisible()
        except RuntimeError:
            self._widget = None
            visible = False
        if not visible:
            return
        text = self._resolve(self._text).strip()
        if not text:
            return
        self._popup.set_text(text, self._more)
        self._place(widget)
        self._popup.raise_()

    def _place(self, widget: QWidget) -> None:
        """Place the tip beside its row, never over it, and keep it on screen.

        Called again when the row moves or resizes while the tip is visible,
        so a scrolled or re-laid-out form never leaves the tip behind.
        """
        avoid = None
        target = self._avoid() if callable(self._avoid) else self._avoid
        try:
            if isinstance(target, QWidget) and target.isVisible():
                avoid = QRect(target.mapToGlobal(QPoint(0, 0)),
                              target.size())
        except RuntimeError:
            avoid = None
        # A Move storm (scroll, drag) re-places only when the geometry really
        # changed; show_for re-measures the surface.
        here = (widget.mapToGlobal(QPoint(0, 0)).x(),
                widget.mapToGlobal(QPoint(0, 0)).y(),
                widget.width(), widget.height(),
                avoid.x() if avoid else None, avoid.y() if avoid else None)
        if here == self._placed_at and not self._popup.isHidden():
            return
        self._placed_at = here
        self._popup.follow(widget)
        self._popup.show_for(widget, width=300, max_height=240,
                             avoid=avoid, order=self._order)

    def hide(self) -> None:
        self._timer.stop()
        self._placed_at = None
        try:
            self._popup.hide()
        except RuntimeError:
            # Qt may have destroyed the tooltip during app teardown while the
            # singleton still receives Leave/Hide events.
            pass

    def _on_focus_changed(self, _old, new) -> None:
        widget = self._widget
        if widget is None:
            return
        try:
            inside = new is not None and (
                new is widget or widget.isAncestorOf(new))
        except RuntimeError:
            # The hovered widget was deleted between the event and this call.
            self._widget = None
            self.hide()
            return
        if not inside:
            self.hide()

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if not isinstance(obj, QWidget):
            return False
        kind = event.type()
        if (kind == QEvent.Type.MouseButtonPress
                and not self._popup.isHidden()):
            self.hide()
        if kind in (QEvent.Type.Move, QEvent.Type.Resize) \
                and not self._popup.isHidden():
            owner = obj.property("_rc_kit_tooltip_owner")
            if owner is not None and obj is self._avoid_widget:
                self._place(owner)
            elif obj is self._widget:
                self._place(obj)
        if self._dragging() and kind in (QEvent.Type.Enter,
                                        QEvent.Type.HoverEnter,
                                        QEvent.Type.ToolTip):
            # Qt keeps delivering hover/ToolTip events to controls the pointer
            # crosses while a Stage drag is active. Never show a tooltip from
            # those: no timer, no opacity trick, just no popup at all. Normal
            # hover tooltips resume after the release.
            self.hide()
            return kind == QEvent.Type.ToolTip
        if kind in (QEvent.Type.Enter, QEvent.Type.HoverEnter):
            text = obj.property("_rc_kit_tooltip")
            if text is None:
                return False
            self._widget = obj
            self._text = text
            self._more = str(obj.property("_rc_kit_tooltip_more") or "")
            self._avoid = obj.property("_rc_kit_tooltip_avoid")
            self._avoid_widget = (self._avoid if isinstance(self._avoid, QWidget)
                                  else None)
            self._order = obj.property("_rc_kit_tooltip_order")
            if str(self._resolve(text)).strip():
                self._timer.start()
            return False
        if kind in (QEvent.Type.Leave, QEvent.Type.HoverLeave,
                    QEvent.Type.MouseButtonPress,
                    QEvent.Type.Wheel):
            if obj is self._widget or event.type() == QEvent.Type.Wheel:
                self.hide()
            return False
        if kind == QEvent.Type.ToolTip:
            text = obj.property("_rc_kit_tooltip")
            if text is None:
                return False
            value = self._resolve(text).strip()
            if not value:
                return True
            self._popup.set_text(
                value, str(obj.property("_rc_kit_tooltip_more") or ""))
            self._popup.follow(obj)
            avoid = None
            target = obj.property("_rc_kit_tooltip_avoid")
            target = target() if callable(target) else target
            if isinstance(target, QWidget) and target.isVisible():
                avoid = QRect(target.mapToGlobal(QPoint(0, 0)),
                              target.size())
            self._popup.show_for(
                obj, width=300, max_height=240, avoid=avoid,
                order=obj.property("_rc_kit_tooltip_order"))
            return True
        if kind in (QEvent.Type.Hide, QEvent.Type.WindowDeactivate,
                    QEvent.Type.FocusOut):
            if obj is self._widget:
                self.hide()
        return False


def attach_tooltip(widget: QWidget, text: Callable[[], str] | str,
                   learn_more: str = "", *, avoid: object = None,
                   order: Optional[tuple] = None) -> None:
    """Attach the kit tooltip to ``widget`` (idempotent).

    ``avoid`` is a widget (or a callable returning one) the tip must not
    cover, and ``order`` overrides the side preference.
    """
    if widget.property("_rc_kit_tooltip_installed"):
        return
    widget.setProperty("_rc_kit_tooltip_installed", True)
    TooltipManager.instance().attach(widget, text, learn_more,
                                     avoid=avoid, order=order)


__all__ = [
    "PopupSurface", "TooltipManager", "TOOLTIP_ORDER", "attach_tooltip",
    "tooltip_position",
]
