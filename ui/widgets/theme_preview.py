"""
ui/widgets/theme_preview.py

Reusable theme preview widget — identical pattern to LivePreviewPanel viewports.
QFrame (black bg, border) → DisplayView, wrapped in AspectRatioWidget (16:9).
"""

from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame
from PyQt6.QtCore import Qt, pyqtSignal

from core import content_types
from ui.widgets.display_view import DisplayView
from ui.widgets.aspect_ratio import AspectRatioWidget
from ui.styles import TEXT_MUTED

SAMPLE_VERSES = {
    "shortest": {
        "text": "Jesus wept.",
        "reference": "JOHN 11:35",
        "translation": "KJV",
        "book": "John", "chapter": "11", "verse": "35",
    },
    "longest": {
        "text": (
            'So the king called Haman the son of Hammedatha the Agagite, the Jew, and said: '
            '"The law has given Esther the house of Haman, and they have hanged him on the gallows, '
            'because he sought to lay a hand on the Jews. You yourself may write concerning the Jews, '
            'as you please, in the king\'s name, and seal it with the king\'s signet ring; for whatever '
            'is written in the king\'s name and sealed with the king\'s signet ring no one can revoke."'
        ),
        "reference": "ESTHER 8:9",
        "translation": "KJV",
        "book": "Esther", "chapter": "8", "verse": "9",
    },
    "medium": {
        "text": (
            "I indeed baptize you with water unto repentance: but he that cometh after me "
            "is mightier than I, whose shoes I am not worthy to bear: he shall baptize you "
            "with the Holy Ghost, and with fire:"
        ),
        "reference": "MATTHEW 3:11",
        "translation": "KJV",
        "book": "Matthew", "chapter": "3", "verse": "11",
    },
    "popup": {
        "text": "Enter his gates with thanksgiving, and into his courts with praise.",
        "reference": "PSALM 100:4",
        "translation": "KJV",
        "book": "Psalms", "chapter": "100", "verse": "4",
    },
    "freeform": {
        "text": "Sunday morning, we gather in Your presence.\n"
                "Every heart is open; every voice is raised.",
        "title": "Sunday Morning",
        "reference": "",
        "translation": "",
        "book": "", "chapter": "", "verse": "",
    },
}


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
        verse = SAMPLE_VERSES.get(verse_key, SAMPLE_VERSES["popup"])
        theme = (self._theme_data if theme_data is None
                 else theme_data)
        resolved = (self._resolved_theme(theme)
                    if theme is not None else None)
        # Designer samples are scripture verses unless the theme is
        # freeform: the pairing rule uses this label, not the theme name.
        kind = "scripture"   # payload motion kind; renderer needs no theme kind
        # One sample for every registered type, from the registry: a container
        # set to Deck title or Custom has something sensible to show while
        # the operator designs, and a type added later is covered here too.
        parts = {
            "text": verse["text"],
            "reference": verse["reference"],
            "translation": verse["translation"],
            "slots": {"custom": verse["text"]},
            "deck_title": (verse.get("title")
                           or content_types.get("deck_title").sample),
        }
        return {
            "action": "display",
            "kind": kind,
            "title": verse.get("title", ""),
            "book": verse.get("book", ""),
            "chapter": verse.get("chapter", ""),
            "verse": verse.get("verse", ""),
            "content_types": content_types.renderer_registry(),
            **content_types.sample_fields(parts),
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
        self._verse_key = verse_key
        self._view.display_verse(self._payload(verse_key))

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

    def play_slide_demo(self):
        """Run the AN12 sandbox slide-wide fade (Designer preview only)."""
        self._view.play_slide_demo_preview(
            self._payload(self._verse_key), self._payload(self._alternate_key()))

    def stop_slide_demo(self):
        self._view.stop_slide_demo_preview()

    def play_all(self, element: str | None = None,
                 container: str | None = None):
        """Run the AN7 Part B sandbox sequence (Designer preview only)."""
        self._view.play_all_preview(
            self._payload(self._verse_key), self._payload(self._alternate_key()),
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
        self._verse_key = verse_key
        if self._theme_data is not None:
            self.show_sample(verse_key)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)
