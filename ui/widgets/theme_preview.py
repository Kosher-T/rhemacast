"""
ui/widgets/theme_preview.py

Reusable theme preview widget — identical pattern to LivePreviewPanel viewports.
QFrame (black bg, border) → DisplayView, wrapped in AspectRatioWidget (16:9).
"""

from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame
from PyQt6.QtCore import Qt, pyqtSignal

from core import content_types
from ui.theme_kit import sample_content as sample_library
from ui.widgets.display_view import DisplayView
from ui.widgets.aspect_ratio import AspectRatioWidget
from ui.styles import TEXT_MUTED

class ThemePreview(QWidget):
    """A 16:9 theme preview — identical viewport to LivePreviewPanel.

    Structure: QFrame (black bg) → DisplayView, wrapped in AspectRatioWidget.
    Header label sits above the viewport.

    Signals:
        clicked() — when the preview viewport is clicked
    """

    clicked = pyqtSignal()
    grown_rects = pyqtSignal(object)
    renderer_empty = pyqtSignal(object)

    def __init__(self, verse_key: str = "popup", label: str = "",
                 min_width: int = 320, max_width: int = 840, parent=None,
                 aspect: float | None = 16.0 / 9.0):
        super().__init__(parent)
        self._verse_key = verse_key
        self._theme_data: dict | None = None
        # Ties-and-samples Item 4: per-type next-content cycle state.
        # None means every type follows the selected sample, as before.
        self._cycle_keys: dict[str, str] | None = None
        # ``aspect=None`` is the Stage: the page already fits the theme's own
        # canvas, so there is no fixed 16:9 wrapper to fight it.
        self._aspect = aspect

        self.setStyleSheet("background: transparent; border: none;")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        # Header label
        if label:
            lbl = QLabel(label)
            lbl.setStyleSheet(
                "color: " + TEXT_MUTED + "; font-size: 12px; font-weight: 700; "
                "letter-spacing: 1px; text-transform: uppercase; background: transparent;"
            )
            lbl.setAlignment(Qt.AlignmentFlag.AlignLeft)
            layout.addWidget(lbl)

        # Viewport frame — same as LivePreviewPanel
        self._frame = QFrame()
        self._frame.setStyleSheet(
            "background: black;"
            "border: 1px solid rgba(255, 255, 255, 0.08);"
            "border-radius: 8px;"
        )

        self._view = DisplayView(live_mode=False)
        self._view.grown_rects.connect(self.grown_rects)
        self._view.renderer_empty.connect(self.renderer_empty)
        self._view.setMinimumHeight(1)

        frame_inner = QVBoxLayout(self._frame)
        frame_inner.setContentsMargins(0, 0, 0, 0)
        frame_inner.addWidget(self._view)

        if aspect is None:
            self._ar = None
            layout.addWidget(self._frame, 1)
        else:
            # AspectRatioWidget wraps the frame — same as LivePreviewPanel
            self._ar = AspectRatioWidget(
                self._frame, aspect_ratio=aspect,
                min_width=min_width, max_width=max_width
            )
            layout.addWidget(self._ar, 1)

    def request_grown_rects(self) -> None:
        """S8: forward the painted-rect request to the page. The tab checks
        this method with hasattr; without it the channel never ran."""
        self._view.request_grown_rects()

    def _resolved_theme(self, theme_data: dict) -> dict:
        """Resolve a raw v2 theme for display without mutating the document."""
        if not isinstance(theme_data, dict):
            return theme_data
        from core.theme_compat import looks_v2
        if not looks_v2(theme_data):
            return theme_data
        from core.theme_schema import normalize_theme
        resolved, _report = normalize_theme(
            theme_data, name=theme_data.get("name"))
        return resolved

    def _payload(self, verse_key: str, theme_data: dict | None = None) -> dict:
        theme = (self._theme_data if theme_data is None
                 else theme_data)
        resolved = (self._resolved_theme(theme)
                    if theme is not None else None)
        # Designer samples are scripture payloads; the renderer pairs by
        # this motion kind, not by the theme name.
        kind = "scripture"
        # Each field comes from its own content pool. No pool's text passes
        # through another content type's API or fills another type's slot.
        # Item 4: after Next content, types cycle independently; other
        # payloads (alternate versions for replay/Play All) keep the
        # plain per-selection fields.
        try:
            _cycled = bool(getattr(self, "_cycle_keys", None)) \
                and verse_key == self._verse_key
        except Exception:
            # Uninitialized preview doubles in tests have no cycle state.
            _cycled = False
        if _cycled:
            keys = self._cycle_keys
            fields = {
                "text": sample_library.sample_text(
                    "verse", keys.get("verse", verse_key)),
                "reference": sample_library.sample_text(
                    "reference", keys.get("reference", verse_key)),
                "translation": sample_library.sample_text(
                    "translation", keys.get("translation", verse_key)),
                "deck_title": sample_library.sample_text(
                    "deck_title", keys.get("deck_title", verse_key)),
                "slots": {"custom": sample_library.sample_text(
                    "custom", keys.get("custom", verse_key))},
            }
        else:
            fields = sample_library.payload_fields(verse_key)
        return {
            "action": "display",
            "kind": kind,
            "title": fields["deck_title"],
            "book": "",
            "chapter": "",
            "verse": "",
            "content_types": content_types.renderer_registry(),
            "text": fields["text"],
            "reference": fields["reference"],
            "translation": fields["translation"],
            "deck_title": fields["deck_title"],
            "slots": fields["slots"],
            "theme_data": resolved,
        }

    def apply_theme(self, theme_data: dict, *, sample_id: str | None = None):
        """Load a theme and redraw the selected sample.

        This is the normal content payload path: the renderer may play an
        entry for the first payload or a transition for a content change. The
        Designer's non-animation edits use ``apply_theme_in_place`` instead.
        """
        if sample_id is not None:
            self._verse_key = sample_id
        self._theme_data = theme_data
        self._view.display_verse(self._payload(self._verse_key))

    def apply_theme_in_place(self, theme_data: dict, *, flush: bool = False):
        """Restyle the current payload without running entry or exit.

        The page's ``applyTheme`` updates CSS variables and container
        geometry from the payload already on screen. Unknown document keys
        never reach this path: the caller passes a resolved display theme and
        the Designer document remains the sole owner of raw data.

        ``flush`` paints immediately (a pointer release) instead of handing
        the value to the page's frame scheduler.
        """
        self._theme_data = theme_data
        self._view.apply_theme(self._resolved_theme(theme_data), flush=flush)

    def show_sample(self, verse_key: str, theme_data: dict | None = None):
        """Swap the preview sample through the normal content-change path."""
        if theme_data is not None:
            self._theme_data = theme_data
        if verse_key != self._verse_key:
            # A fresh sample selection resets per-type cycling (Item 4).
            self._cycle_keys = None
        self._verse_key = verse_key
        self._view.display_verse(self._payload(verse_key))

    def cycle_content(self, type_ids) -> None:
        """Item 4: advance each named type to its next pool sample.

        Each container draws from its own pool in fixed order; types
        not named keep their current sample. Repaints the current
        sample with the cycled fields; stored theme data is untouched.
        """
        order = list(sample_library.SELECTION_ORDER)
        if self._cycle_keys is None:
            self._cycle_keys = {}
        for type_id in type_ids:
            type_id = str(type_id)
            if type_id not in sample_library.TYPE_POOLS:
                continue
            current = self._cycle_keys.get(type_id) or (
                sample_library.sample_key(self._verse_key))
            index = order.index(current) if current in order else -1
            self._cycle_keys[type_id] = order[(index + 1) % len(order)]
        if self._theme_data is not None:
            self._view.display_verse(self._payload(self._verse_key))

    def replay_phase(self, phase: str, element: str | None = None,
                     container: str | None = None):
        """Ask the page to replay one Designer animation phase.

        ``element`` narrows the replay to that element's targets and
        ``container`` to that one container (the phase card's play button);
        None replays every target.
        """
        alternate = self._alternate_key()
        self._view.replay_preview(
            phase, self._payload(self._verse_key), self._payload(alternate),
            element=element, container=container)

    def _alternate_key(self) -> str:
        return "shortest" if self._verse_key != "shortest" else "medium"

    def loop_phase(self, phase: str, element: str | None = None,
                   container: str | None = None):
        """Start the page-side focused-phase loop (AN7 Part A)."""
        self._view.loop_preview(
            phase, self._payload(self._verse_key),
            self._payload(self._alternate_key()),
            element=element, container=container)

    def stop_loop_phase(self):
        self._view.stop_loop_preview()

    def refresh_loop_phase(self):
        """Refresh the running loop's payloads (used at loop boundaries)."""
        self._view.refresh_loop_preview(
            self._payload(self._verse_key), self._payload(self._alternate_key()))

    def _theme_containers(self, payload: dict) -> list[dict]:
        """Container records from a resolved payload theme, in theme order."""
        theme = payload.get("theme_data") or {}
        containers = theme.get("containers")
        if not isinstance(containers, list):
            legacy = theme.get("container")
            containers = [legacy] if isinstance(legacy, dict) else []
        return [c for c in containers if isinstance(c, dict)]

    @staticmethod
    def _container_slot(container: dict) -> str:
        slot = str(container.get("slot") or "").strip()
        return slot or "custom"

    def _slide_pool_payload(self, current: dict, containers: list[dict],
                            key: str) -> dict:
        """Every container's field comes from its own pool at ``key``."""
        fields = sample_library.payload_fields(key)
        slots = {"custom": sample_library.sample_text("custom", key)}
        for container in containers:
            if str(container.get("type") or "none") == "custom":
                slots[self._container_slot(container)] = (
                    sample_library.sample_text("custom", key))
        fields["slots"] = slots
        payload = dict(current)
        payload.update(fields)
        payload["title"] = fields["deck_title"]
        return payload

    def _container_pool_payload(self, current: dict, focused: dict | None,
                                key: str) -> dict:
        """Only the focused container's field changes, from its own pool."""
        payload = dict(current)
        if not isinstance(focused, dict):
            return payload
        type_id = str(focused.get("type") or "none")
        if type_id == "verse":
            payload["text"] = sample_library.sample_text("verse", key)
        elif type_id == "custom":
            slots = dict(current.get("slots") or {})
            slots[self._container_slot(focused)] = (
                sample_library.sample_text("custom", key))
            payload["slots"] = slots
        elif type_id == "reference":
            payload["reference"] = sample_library.sample_text(
                "reference", key)
        elif type_id == "translation":
            payload["translation"] = sample_library.sample_text(
                "translation", key)
        elif type_id == "deck_title":
            text = sample_library.sample_text("deck_title", key)
            payload["deck_title"] = text
            payload["title"] = text
        return payload

    def _play_all_payloads(self, container: str | None = None) -> list[dict]:
        """A (current sample) and the fixed B, C, D samples for Play all.

        B, C and D use the library's short, medium and long keys in that
        fixed order. Slide scope changes every container from its own pool;
        Container scope changes only the focused container and leaves all
        other payload fields at the current sample.
        """
        current = self._payload(self._verse_key)
        theme = current.get("theme_data") or {}
        scope = ("slide" if str(theme.get("animation_scope")) == "slide"
                 else "container")
        containers = self._theme_containers(current)
        keys = ("short", "medium", "long")
        if scope == "slide":
            return [current] + [
                self._slide_pool_payload(current, containers, key)
                for key in keys]
        focused = None
        focused_id = str(container or "")
        for item in containers:
            if str(item.get("id") or "") == focused_id:
                focused = item
                break
        if focused is None and containers:
            focused = containers[0]
        return [current] + [
            self._container_pool_payload(current, focused, key)
            for key in keys]

    def play_all(self, element: str | None = None,
                 container: str | None = None):
        """Run the AN14 Play all sequence (Designer preview only)."""
        current, content_b, content_c, content_d = self._play_all_payloads(
            container)
        self._view.play_all_preview(
            current, content_b, content_c, content_d,
            element=element, container=container)

    def stop_play_all(self):
        self._view.stop_play_all_preview()

    def refresh_play_all(self):
        self._view.refresh_play_all_preview(
            self._payload(self._verse_key), self._payload(self._alternate_key()))

    def animation_state(self, callback):
        """Read the page-side animation state (tests and diagnostics)."""
        self._view.preview_animation_state(callback)

    def clear(self):
        """Clear the viewport."""
        self._view.clear()

    def set_verse(self, verse_key: str):
        """Switch to a different sample verse and redraw it."""
        if verse_key != self._verse_key:
            self._cycle_keys = None
        self._verse_key = verse_key
        if self._theme_data is not None:
            self.show_sample(verse_key)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)
