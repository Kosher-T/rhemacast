"""
ui/tabs/slides_tab.py

SLIDES tab — songs / announcements / freeform workspace.

Layout (composition of modular panels, see ui/panels/README.md):
  LEFT    SchedulePanel      (same widget as SCRIPTURE tab)
  MIDDLE  LivePreviewPanel   (live + preview screens)
          + SlideGridPanel "PREVIEW" (preview deck's slides)
          + SlideGridPanel "LIVE"    (live deck's slides)
  RIGHT   DeckListPanel      (deck library + import/delete)

The tab owns NO panel internals — it only wires panel signals to panel
public methods plus its own display state (preview/live payloads, schedule
stepping, WebSocket broadcast).
"""

import asyncio
import logging
import os

from PyQt6.QtWidgets import QWidget, QVBoxLayout, QSplitter
from PyQt6.QtCore import Qt

from ui.styles import SLATE_950
from ui.panels.schedule_panel import SchedulePanel
from ui.panels.live_preview_panel import LivePreviewPanel
from ui.panels.slide_grid_panel import SlideGridPanel, deck_fingerprint
from ui.panels.deck_list_panel import DeckListPanel
from core.bible_service import get_display_name

logger = logging.getLogger(__name__)


class SlidesTab(QWidget):
    """SLIDES workspace tab."""

    #: Double-click gestures that may break the cloak in this tab. Only the
    #: LIVE queue is an unmistakable "show it now": a preview, schedule or
    #: search double click still pushes to live, but the blanket stays.
    DECLOAK_GESTURES = frozenset({"live_item"})

    def __init__(self, parent=None, schedule_model=None):
        super().__init__(parent)
        self.setStyleSheet(f"background: {SLATE_950};")

        # Display state (see core/display_state.py) — same contract
        # as the SCRIPTURE tab: shared singleton in prioritized mode,
        # this tab's own scoped state in simultaneous mode. Never plain
        # attrs here: constructing this lazy tab must not wipe the other
        # tab's screens.
        from core.display_state import display_state_for
        self._display = display_state_for("SLIDES")

        self._display.register_owner_op("SLIDES", "step", self._step_displayed)
        self._display.register_owner_op("SLIDES", "uncloak", self._uncloak_now)

        from core.database import get_setting
        from core.outputs import (DECK_OUTPUTS, SCRIPTURE_OUTPUTS,
                                  active_outputs, main_output_for_tab)
        # Slides use their OWN per-output theme namespace on the deck set,
        # independent of the scripture output themes — changing a theme in
        # one tab never affects the other. Defaults to the "slides" theme
        # (no title line). Only the operator's ACTIVE outputs appear here;
        # deleted outputs stop broadcasting entirely.
        self._themes_by_output: dict[str, str] = {}
        for oid in active_outputs("SLIDES"):
            self._themes_by_output[oid] = get_setting(f"display.slides_output_{oid}_theme", "template")
        # The main output is this set's first active id — it follows the
        # Outputs page when the operator deletes/adds outputs.
        self._main_output = main_output_for_tab("SLIDES") or "4"
        self._current_theme = self._themes_by_output.get(self._main_output, "template")
        # Verses shown here (schedule items, recall) render with the SCRIPTURE
        # output themes — theme follows content type, not the tab. Mapped
        # positionally by POOL position (4<-1, 5<-2, 6<-3) so a deck output
        # keeps its scripture theme even when the operator removes another.
        self._verse_themes_by_output: dict[str, str] = {}
        scripture_pool = {oid: theme_oid for oid, theme_oid
                          in zip(DECK_OUTPUTS, SCRIPTURE_OUTPUTS)}
        for deck_oid in self._themes_by_output:
            verse_oid = scripture_pool.get(deck_oid)
            if verse_oid:
                self._verse_themes_by_output[deck_oid] = get_setting(
                    f"display.output_{verse_oid}_theme", "template")

        # Slide section-hop navigation (Ctrl+Left/Right) transient state:
        # highlight position decoupled from the displayed slide while held.
        self._song_nav_active = False
        self._song_nav_index: int | None = None
        # Invisibility cloak over OBS output — SHARED live-screen state
        # (DisplayState.cloaked, replaces per-tab clear): while on, pushes
        # update the model/operator screens normally but nothing is
        # broadcast; only a double-click push or the cloak toggle removes
        # it. Persists across tabs by construction.
        # (initialized on the shared state; see _cloak property below)

        # ── Panels ──
        self.schedule_panel = SchedulePanel(model=schedule_model)
        self.live_preview = LivePreviewPanel()
        self.preview_grid = SlideGridPanel("PREVIEW")
        self.live_grid = SlideGridPanel("LIVE")
        self.live_grid.edit_menu_enabled = False  # live strip is inviolable
        self.deck_panel = DeckListPanel()

        root = QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(0)

        outer = QSplitter(Qt.Orientation.Horizontal)
        outer.setChildrenCollapsible(False)
        outer.addWidget(self._wrap(self.schedule_panel))
        middle = QWidget()
        middle_layout = QVBoxLayout(middle)
        middle_layout.setContentsMargins(4, 4, 4, 4)
        middle_layout.setSpacing(6)

        # Vertical splitter: screens on top, strips below. Drag the handle
        # to enlarge the operator screens (same pattern as SCRIPTURE tab).
        vertical = QSplitter(Qt.Orientation.Vertical)
        vertical.setChildrenCollapsible(False)
        vertical.addWidget(self.live_preview)

        strips = QSplitter(Qt.Orientation.Horizontal)
        strips.setChildrenCollapsible(False)
        strips.addWidget(self.preview_grid)
        strips.addWidget(self.live_grid)
        vertical.addWidget(strips)
        middle_layout.addWidget(vertical)
        outer.addWidget(middle)

        outer.addWidget(self.deck_panel)
        outer.setStretchFactor(0, 0)
        outer.setStretchFactor(1, 1)
        outer.setStretchFactor(2, 0)

        root.addWidget(outer)

        # Persisted layouts (defaults on first run; saved sizes win after).
        from core.panel_layout import track_splitter
        self._outer_splitter = track_splitter("slides.outer", outer, [280, 900, 300])
        self._strips_splitter = track_splitter("slides.strips", strips, [500, 500])
        self._vertical_splitter = track_splitter("slides.vertical", vertical, [380, 620])

        self._connect_signals()
        self._restore_last_schedule()

    def showEvent(self, event):
        super().showEvent(event)
        # Screens first: a hidden WebEngine view keeps a current DOM
        # (background signals) but presents its last committed frame
        # until a fresh one commits — re-push shared state so the tab
        # never shows a stale frame on arrival.
        self.resync_screens()
        # Pick up font changes made in Settings while away
        self.preview_grid.refresh_strip_fonts()
        self.live_grid.refresh_strip_fonts()
        self.deck_panel.refresh_card_size()
        # Re-apply saved splitter layouts once real sizes exist
        from core.panel_layout import restore_splitter
        restore_splitter("slides.outer", self._outer_splitter)
        restore_splitter("slides.strips", self._strips_splitter)
        restore_splitter("slides.vertical", self._vertical_splitter)

    # ── Shared-state aliases (read/write core.display_state) ──────────────

    @property
    def _current_display(self):
        return self._display.live_data

    @_current_display.setter
    def _current_display(self, value):
        self._display.live_data = value

    @property
    def _current_preview(self):
        return self._display.preview_data

    @_current_preview.setter
    def _current_preview(self, value):
        self._display.preview_data = value

    @property
    def _last_cleared_display(self):
        return self._display.last_cleared_data

    @_last_cleared_display.setter
    def _last_cleared_display(self, value):
        self._display.last_cleared_data = value

    @property
    def _is_cleared(self):
        return self._display.is_cleared

    @_is_cleared.setter
    def _is_cleared(self, value):
        self._display.is_cleared = value

    @property
    def _live_sched_uid(self):
        return self._display.live_sched_uid

    @_live_sched_uid.setter
    def _live_sched_uid(self, value):
        self._display.live_sched_uid = value

    @property
    def _cloak(self):
        return self._display.cloaked

    @_cloak.setter
    def _cloak(self, value):
        self._display.set_cloaked(value)

    @property
    def _live_from_schedule(self):
        return self._display.live_from_schedule

    @_live_from_schedule.setter
    def _live_from_schedule(self, value):
        self._display.live_from_schedule = bool(value)

    @staticmethod
    def _wrap(panel: QWidget) -> QWidget:
        wrapper = QWidget()
        layout = QVBoxLayout(wrapper)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(0)
        panel.setProperty("class", "MainPanel")
        layout.addWidget(panel)
        return wrapper

    # ── Wiring ──────────────────────────────────────────────────────────────

    def _connect_signals(self):
        # Deck library → preview / schedule / live
        self.deck_panel.deck_selected.connect(self._on_deck_selected)
        self.deck_panel.add_to_schedule_requested.connect(self._on_deck_to_schedule)
        self.deck_panel.go_live_requested.connect(self._on_deck_go_live)
        self.deck_panel.deck_deleted.connect(self._on_deck_deleted)
        self.deck_panel.deck_text_updated.connect(self._on_deck_text_updated)
        self.deck_panel.deck_edit_requested.connect(self._open_lite_designer)
        self.deck_panel.output_theme_changed.connect(
            self._on_output_theme_changed)
        self.deck_panel.outputs_changed.connect(self._on_outputs_changed)
        self.deck_panel.output_theme_double_clicked.connect(
            self._on_output_theme_double_click)
        # Single-slide edits refresh the preview side only (live rule kept).
        # Only the preview strip offers slide editing — never the live one.
        self.preview_grid.slide_edit_requested.connect(self.deck_panel.open_slide_editor)
        self.deck_panel.deck_slide_updated.connect(self._on_deck_slide_updated)
        self.deck_panel.toc_section_clicked.connect(
            self._on_toc_section_clicked)

        # Preview strip → preview screen; double-click → live
        self.preview_grid.slide_clicked.connect(self._on_preview_slide_clicked)
        self.preview_grid.slide_double_clicked.connect(self._on_preview_slide_double_clicked)

        # Live strip → live screen + broadcast
        self.live_grid.slide_clicked.connect(self._on_live_slide_clicked)
        self.live_grid.slide_double_clicked.connect(
            self._on_live_slide_double_clicked)

        # Schedule (same behavior as SCRIPTURE tab)
        self.schedule_panel.item_clicked.connect(self._on_schedule_click)
        self.schedule_panel.item_double_clicked.connect(self._on_schedule_double_click)
        self.schedule_panel.schedule_loaded.connect(self._on_schedule_loaded)

        # Live/preview screens
        self.live_preview.clear_recall.connect(self._on_clear_recall)
        self.live_preview.motion_toggle.connect(self._on_motion_toggle)
        self.live_preview.prev_verse.connect(self._on_prev)
        self.live_preview.next_verse.connect(self._on_next)
        self.live_preview.preview_double_clicked.connect(self._on_preview_double_click)

        # Screens render the SHARED display state — updates from any tab
        # appear here (and vice versa).
        self._display.live_changed.connect(self.live_preview.set_live_payload)
        self._display.preview_changed.connect(self.live_preview.set_preview_payload)
        self._display.cleared.connect(self.live_preview.clear_live)
        # Cloak button mirrors the SHARED cloak state (cloak_changed fires
        # synchronously, so the button can never drift — whichever tab
        # toggles, both tabs' buttons follow).
        self._display.cloak_changed.connect(self.live_preview.set_clear_active)
        self._display.cloak_changed.connect(
            lambda _on: self._sync_motion_button())
        self._display.revealed.connect(self.live_preview.reveal_live)
        self._display.nav_changed.connect(self._sync_motion_button)
        self.live_preview.set_clear_active(self._display.cloaked)
        self._sync_motion_button()
        if self._display.live_payload:
            self.live_preview.set_live_payload(self._display.live_payload)
        if self._display.preview_payload:
            self.live_preview.set_preview_payload(self._display.preview_payload)

    # ── Payloads + broadcast ────────────────────────────────────────────────

    def _resolved_output_theme(self, output_id: str | None = None,
                               is_slide: bool = True) -> tuple[str, dict]:
        """One output's (theme name, resolved theme data).

        PERF: resolving is a file-change scan plus a deep copy of the whole
        theme, so one push resolves each output ONCE and shares it between the
        reference line (show_title) and the payload (theme_data).
        """
        from core.theme_loader import resolve_theme, SCRIPTURE, FREEFORM
        output_id = output_id or self._main_output_id()
        if is_slide:
            # Slides fall back to the freeform "slides" theme, never the
            # scripture "default" (per-kind defaults, not app-wide).
            # `kind` applies the one selection: selected while eligible,
            # another eligible theme, else the built-in fallback.
            return resolve_theme(
                self._themes_by_output.get(output_id, "template"),
                fallback="template", kind=FREEFORM)
        return resolve_theme(self._verse_themes_by_output.get(
            output_id, "template"), kind=SCRIPTURE)

    def _build_payload(self, text: str, ref: str, version: str = "",
                       output_id: str | None = None, slide_format: dict | None = None,
                       is_slide: bool = True, deck_id: int | None = None,
                       book: str = "", chapter: str = "",
                       verse: str = "", resolved: tuple | None = None,
                       deck_title: str | None = None,
                       targets: dict | None = None) -> dict:
        from core import gateways
        output_id = output_id or self._main_output_id()
        if resolved is None:
            resolved = self._resolved_output_theme(output_id, is_slide)
        theme_name, theme_data = resolved
        # The citation line is the BARE reference. `ref` already carries the
        # translation prefix ("[NKJV] Genesis 1:9"), and the renderer prints
        # the translation separately — sending ref as the reference put
        # "[NKJV] Genesis 1:9 NKJV" on the screen.
        return gateways.build_display_payload(
            text=text, ref=ref, version=version, book=book, chapter=chapter,
            verse=verse, content="slide" if is_slide else "verse",
            slide_format=slide_format, deck_id=deck_id,
            deck_title=deck_title, theme_name=theme_name,
            theme_data=theme_data, targets=targets,
        )

    def _payload_for_display(self, data: dict, output_id: str | None = None) -> dict:
        output_id = output_id or self._main_output_id()
        if data.get("item_type") == "slide":
            title_line = self._slide_display_ref(data, output_id)
            return self._build_payload(data.get("text", ""), title_line,
                                       "", output_id,
                                       slide_format=data.get("slide_format"),
                                       deck_id=data.get("deck_id"),
                                       targets=data.get("targets"),
                                       deck_title=self._deck_title_for(
                                           data, output_id))
        # Verse display dicts carry a prebuilt ref — or book/chapter parts
        # (SCRIPTURE-tab shape); never emit a blank ref when parts exist.
        ref = data.get("ref", "")
        if not ref and data.get("book"):
            ref = (f"[{get_display_name(data.get('version', ''))}] "
                   f"{data.get('book', '')} {data.get('chapter', '')}:{data.get('verse_num', '')}")
        return self._build_payload(
            data.get("text", ""), ref, data.get("version", ""), output_id,
            is_slide=False,
            book=data.get("book", ""),
            chapter=data.get("chapter", ""),
            verse=data.get("verse_num", data.get("verse", "")),
        )

    def _main_output_id(self) -> str:
        """This set's main output, tolerating test harnesses that build the
        tab without __init__ (Qt raises on any attribute then)."""
        try:
            return self._main_output or "4"
        except (AttributeError, RuntimeError):
            return "4"

    def _on_outputs_changed(self, output_ids: list):
        """Outputs page add/remove: adopt the new active set.

        Added outputs pick up their stored theme; removed ones stop
        broadcasting and stop being restored. When the main output itself
        was removed, the next surviving output becomes main.
        """
        from core.database import get_setting
        from core.outputs import active_outputs, main_output_for_tab
        active = list(output_ids or active_outputs("SLIDES"))
        themes: dict[str, str] = {}
        verse_themes: dict[str, str] = {}
        from core.outputs import DECK_OUTPUTS, SCRIPTURE_OUTPUTS
        scripture_pool = dict(zip(DECK_OUTPUTS, SCRIPTURE_OUTPUTS))
        for oid in active:
            themes[oid] = self._themes_by_output.get(oid) or get_setting(
                f"display.slides_output_{oid}_theme", "template")
            verse_oid = scripture_pool.get(oid)
            if verse_oid:
                verse_themes[oid] = self._verse_themes_by_output.get(oid) or \
                    get_setting(f"display.output_{verse_oid}_theme", "template")
        self._themes_by_output = themes
        self._verse_themes_by_output = verse_themes
        self._main_output = main_output_for_tab("SLIDES") or (active[0] if active else "4")
        self._current_theme = themes.get(self._main_output, "template")
        # The operator screens follow the main output's theme immediately.
        if self._current_preview is not None:
            self._display.publish_preview(
                self._payload_for_display(self._current_preview),
                self._current_preview)
        logger.info(f"Deck outputs now: {active} (main {self._main_output})")

    def _on_output_theme_changed(self, output_id: str, theme_name: str):
        """Single-click theme (Outputs page): update that output's theme +
        re-render preview. The main output is this set's first active id."""
        self._themes_by_output[output_id] = theme_name
        if output_id == self._main_output_id():
            self._current_theme = theme_name
        if output_id == self._main_output and self._current_preview is not None:
            data = self._current_preview
            payload = self._payload_for_display(data, output_id=self._main_output)
            self._display.publish_preview(payload, data)
        logger.info(f"Output {output_id} theme changed to: {theme_name}")

    def _on_output_theme_double_click(self, output_id: str, theme_name: str):
        """Double-click theme: update that output's theme + re-render live
        + broadcast."""
        self._themes_by_output[output_id] = theme_name
        if output_id == self._main_output_id():
            self._current_theme = theme_name
        if self._current_display is not None:
            payload = self._payload_for_display(
                self._current_display, output_id=output_id)
            if output_id == self._main_output_id():
                self._display.publish_live(
                    payload, self._current_display,
                    self._display.live_sched_uid,
                    self._display.live_from_schedule)
            # Pass the display data: without it the rebroadcast assumes a
            # verse and re-labels a slide as scripture on the way to OBS.
            self._broadcast_to_ws(payload, self._current_display)
            logger.info(f"Output {output_id} theme double-clicked: {theme_name}")
        else:
            logger.info(f"Output {output_id} theme double-clicked: {theme_name} (nothing live)")

    def _obs_gated(self, payload: dict) -> bool:
        """True when this payload must not reach OBS: cloaked covers
        everything except the blank itself."""
        return self._display.live_blocked(payload)

    def _gateway_preferences(self, gateway: str) -> dict:
        """In-memory theme map fallback for a gateway's outputs."""
        if gateway == "SLIDES":
            return self._themes_by_output
        prefs = {}
        from core.outputs import SCRIPTURE_OUTPUTS, DECK_OUTPUTS
        reverse = dict(zip(SCRIPTURE_OUTPUTS, DECK_OUTPUTS))
        for oid in SCRIPTURE_OUTPUTS:
            if oid in self._verse_themes_by_output:
                prefs[oid] = self._verse_themes_by_output[oid]
            else:
                deck_oid = reverse.get(oid)
                if deck_oid in self._verse_themes_by_output:
                    prefs[oid] = self._verse_themes_by_output[deck_oid]
        return prefs

    def _display_gateway(self, payload: dict | None = None) -> str | None:
        """Gateway for what is on live, chosen from the item's type."""
        from core.gateways import gateway_for_item
        data = self._display.live_data
        live = self._display.live_payload
        if not data and not live and not payload:
            return None
        return gateway_for_item(data, payload or live)

    def _broadcast_to_ws(self, payload: dict, data: dict | None = None,
                           preserve_theme: bool = False,
                           scope_all: bool = False) -> bool:
        from core.database import log_live_payload
        from core.gateways import (GATEWAY_ITEM, gateway_for_item,
                                   gateway_outputs, resolve_gateway_theme,
                                   retheme_payload)
        gateway = gateway_for_item(data, payload)
        if gateway is None:
            return False
        item_type = GATEWAY_ITEM[gateway]
        is_slide = item_type == "slide"
        # History: anything hitting live gets documented (display + clear),
        # independent of whether a WS loop is up for OBS. Slides log their
        # stored ref (identity) even when the theme hides it on screen.
        log_live_payload(payload, kind=("slide" if is_slide else "verse"),
                         ref=(data.get("ref") if is_slide and isinstance(data, dict)
                              else None))
        try:
            outputs = list(gateway_outputs(gateway))
            themed_outputs = {}
            if payload.get("action") != "clear":
                prefs = self._gateway_preferences(gateway)
                if preserve_theme:
                    stored = self._display.matching_live_output_payloads()
                    allowed = {str(oid) for oid in outputs}
                    themed_outputs = {
                        oid: payload for oid, payload in stored.items()
                        if str(oid) in allowed
                    }
                    for output_id in outputs:
                        if output_id not in themed_outputs:
                            theme_name, theme_data = resolve_gateway_theme(
                                gateway, output_id, prefs)
                            themed_outputs[output_id] = retheme_payload(
                                payload, data, item_type, theme_name, theme_data)
                else:
                    for output_id in outputs:
                        theme_name, theme_data = resolve_gateway_theme(
                            gateway, output_id, prefs)
                        themed_outputs[output_id] = retheme_payload(
                            payload, data, item_type, theme_name, theme_data)
                    # Even a muted/behind-cloak push advances the model, so
                    # its per-output themes become the next restore's
                    # authority.
                    self._display.remember_live_output_payloads(themed_outputs)
            # OBS fan-out goes through the output router: only the gateway's
            # own active set, plus cross-set cloaking in prioritized mode.
            from core.output_router import (
                broadcast_tab_payload, clear_tab_outputs)
            if self._obs_gated(payload):
                return False  # cloaked: OBS holds its blank, model advances.
            if payload.get("action") == "clear":
                if scope_all:
                    from core.output_router import clear_all_outputs
                    clear_all_outputs()
                else:
                    clear_tab_outputs(gateway)
            else:
                broadcast_tab_payload(gateway, themed_outputs)
            return True
        except Exception as e:
            logger.error(f"Failed to initiate WebSocket broadcast: {e}")
            return False

    # ── Slide display core ──────────────────────────────────────────────────

    @staticmethod
    def _slide_ref(title: str, section: str | None) -> str:
        title = title or "(untitled)"
        return f"{title} · {section}" if section else title

    def _deck_title_for(self, data: dict, output_id: str | None = None,
                        resolved: tuple | None = None) -> str:
        """The bare deck title for the Deck title content type.

        ``data["ref"]`` is "Title · Section": identity for logs and the queue.
        The display's Deck title container shows the deck's title only, and
        the theme's show_title switch still blanks it.
        """
        if not self._slide_display_ref(data, output_id, resolved=resolved):
            return ""
        title = data.get("deck_title")
        if title:
            return str(title)
        return str(data.get("ref") or "").split(" · ")[0]

    def _slide_display_ref(self, data: dict, output_id: str | None = None,
                           resolved: tuple | None = None) -> str:
        """Reference line for a slide payload, honoring the theme's show_title.

        The stored display dict keeps the full "Title · Section" ref (logs,
        identity); the payload blanks it when the rendering theme opts out
        with {"slide": {"show_title": false}}. ``resolved`` lets a caller that
        already resolved this output's theme pass it in instead of paying for
        a second resolve and deep copy.
        """
        from core.theme_loader import slide_title_visible
        output_id = output_id or self._main_output_id()
        _name, theme = (resolved if resolved is not None
                        else self._resolved_output_theme(output_id, True))
        if not slide_title_visible(theme):
            return ""
        if data.get("ref"):
            return data["ref"]
        return self._slide_ref(data.get("deck_title", ""), data.get("section"))

    def _rebuild_parts(self, payload: dict, data: dict | None,
                       output_id: str, resolved: tuple) -> tuple[str, str]:
        """(body, title line) for re-theming a payload that is already live.

        A slide's payload no longer carries verse fields, so its body comes
        from the display dict (or its Custom slot) and its title line from the
        slide identity; a verse keeps its stored fields.
        """
        if data is not None and data.get("item_type") == "slide":
            return (data.get("text", ""),
                    self._deck_title_for(data, output_id, resolved=resolved))
        return payload.get("text", ""), payload.get("deck_title", "")

    @staticmethod
    def _same_deck(a: dict | None, b: dict | None) -> bool:
        """True if two deck dicts describe the same deck (stable across copies)."""
        if not a or not b:
            return False
        if a.get("id") is not None and b.get("id") is not None:
            return a.get("id") == b.get("id")
        if a.get("source_path") and b.get("source_path"):
            return a.get("source_path") == b.get("source_path")
        return a.get("slides") is not None and a.get("slides") is b.get("slides")

    def _on_toc_section_clicked(self, index: int) -> None:
        """A ToC click is exactly a single click on that live card.

        It goes through the live grid's own card-clicked handler
        (selection, scroll into view, lazy build on demand, push to
        live without decloaking) and then puts focus on the card, so
        the Double Click hotkey acts on it exactly as after clicking
        the card itself. It can do nothing that click cannot.
        """
        self.live_grid._on_card_clicked(index)
        card = self.live_grid._card_at(index)
        if card is not None:
            # Focus sits on the card (or its nearest focusable
            # ancestor, the same walk the F1 hotkey handler makes),
            # so F1 afterwards acts on this card exactly as after a
            # real click on the card itself.
            node = card
            while node is not None:
                if node.focusPolicy() != Qt.FocusPolicy.NoFocus:
                    node.setFocus(Qt.FocusReason.MouseFocusReason)
                    break
                node = node.parentWidget()

    def _sync_grid(self, grid, deck: dict, index: int, title: str, force: bool = False):
        """Show index on a strip WITHOUT rebuilding when the cards are current.

        Rebuilding on every step reset the scrollbar to the top and dropped
        transient view state; a selection-only update keeps them.
        ``force=True`` means "this deck object is fresh (edited / re-sent to
        live), same id, new slides". The strip's content fingerprint decides:
        a fresh object with the same content is still selection-only, and an
        in-place edit (same object, new content) still rebuilds.
        """
        built = getattr(grid, "_built_fingerprint", None)
        if not force and self._same_deck(grid.deck, deck):
            grid.set_selected_index(index)
        elif force and built is not None \
                and built == deck_fingerprint(deck):
            # PERF: the identity check alone cannot see content, this can.
            grid.set_selected_index(index)
        else:
            grid.set_deck(deck, select_index=index)
            grid.set_title(title)
        if grid is self.live_grid:
            # The ToC lists the LIVE queue's sections, rebuilt when a
            # deck is pushed live (fingerprint-guarded inside).
            self.deck_panel.set_live_deck(deck)

    def _set_cloak(self, on: bool):
        """Single funnel for cloak transitions (toggle or double-click
        push). State lives on the shared DisplayState; the button syncs
        via the cloak_changed subscription. Muting rides along: while
        muted, publishes advance the model with zero screen updates
        (no flash possible)."""
        self._display.set_cloaked(on)

    def _may_decloak(self, gesture: str) -> bool:
        """Whether one gesture is allowed to break the cloak in this tab.

        Privileges are per tab: Scripture keeps its own set, Decks only lets
        the LIVE queue through. A gesture that may not decloak still does
        everything else it did (push payload, set In).
        """
        return gesture in self.DECLOAK_GESTURES

    def _show_slide(self, deck: dict, index: int, live: bool,
                    sched_data: dict | None = None, force_grid: bool = False,
                    uncloak: bool = False, publish: bool = False):
        """Show one slide on preview or live (+broadcast when live).

        A slide always belongs to the deck gateway, never to the tab.
        A schedule item with a non-slide explicit type is refused.

        Live is a published snapshot, not the draft:
        - ``publish=True`` is a publishing gesture (Preview queue double
          click, Schedule double click, preview screen push, deck go live).
          It freezes a fresh deep copy of the whole queue first.
        - ``publish=False`` is navigation inside live (Live card click,
          stepping, section hop). It reads the existing snapshot and never
          the draft, so an unpublished edit cannot reach the audience.
        """
        if isinstance(sched_data, dict) and sched_data.get("item_type") not in (None, "slide"):
            logger.error("Unknown schedule item type %r; refusing slide display",
                         sched_data.get("item_type"))
            return
        if live:
            if publish or self._display.live_snapshot is None:
                self._display.publish_live_snapshot(deck, index)
            snapshot = self._display.live_snapshot
            if snapshot is None or not snapshot.count():
                return
            deck = snapshot.deck_copy()
            index = snapshot.clamp(index)
        slides = deck.get("slides", []) if deck else []
        if not slides:
            return
        index = max(0, min(index, len(slides) - 1))
        title = deck.get("title") or "(untitled)"
        slide = slides[index]
        ref = self._slide_ref(title, slide.get("section"))
        data = {
            "item_type": "slide",
            "text": slide.get("text", ""),
            "ref": ref,
            "version": "",
            "deck_id": deck.get("id"),
            "deck_title": title,
            "slide_format": deck.get("format") or None,
            "targets": slide.get("targets") or None,
            "slides": slides,
            "slide_index": index,
        }
        resolved = self._resolved_output_theme(self._main_output_id(), True)
        title_line = self._slide_display_ref(data, resolved=resolved)
        payload = self._build_payload(
            data["text"], title_line, "",
            slide_format=data["slide_format"], deck_id=data.get("deck_id"),
            resolved=resolved, targets=data.get("targets"),
            deck_title=self._deck_title_for(data, resolved=resolved))
        if live:
            # A fresh live send (click, schedule, recall…) cancels any
            # in-progress Ctrl-navigation; nav steps re-arm after calling.
            self._song_nav_active = False
            self._song_nav_index = None
            self._current_display = data
            self._live_sched_uid = (
                sched_data.get("_sched_uid") if isinstance(sched_data, dict) else None
            )
            self._live_from_schedule = sched_data is not None
            if uncloak:
                self._set_cloak(False)
            self._display.publish_live(payload, data,
                                       self._live_sched_uid, self._live_from_schedule)
            self._sync_grid(self.live_grid, deck, index, f"LIVE · {title}", force=force_grid)
            self._broadcast_to_ws(payload, data)
            logger.info(f"Slide live: {ref} ({index + 1}/{len(slides)})")
        else:
            self._current_preview = data
            self._display.publish_preview(payload, data)
            self._sync_grid(self.preview_grid, deck, index, f"PREVIEW · {title}", force=force_grid)
            logger.info(f"Slide preview: {ref}")

    def _show_verse(self, ref: str, text: str, version: str, live: bool,
                    sched_data: dict | None = None, uncloak: bool = False,
                    parts: dict | None = None):
        """Show a verse item on preview or live through the scripture gateway.

        `parts` carries book/chapter/verse when the caller has them (a
        schedule item, a preview push): the renderer draws the inline verse
        number and the full reference from those, so they must survive.
        """
        if isinstance(parts, dict):
            ref = ref or parts.get("ref", "")
            version = (version or parts.get("version")
                       or parts.get("translation") or "")
        data = {"item_type": "verse", "text": text, "ref": ref,
                "version": version}
        if isinstance(parts, dict):
            for key in ("book", "chapter", "verse_num", "translation"):
                if parts.get(key):
                    data[key] = parts[key]
        if not data["ref"] and data.get("book") and data.get("chapter") and data.get("verse_num"):
            data["ref"] = (f"[{get_display_name(data['version'])}] "
                           f"{data['book']} {data['chapter']}:{data['verse_num']}")
            ref = data["ref"]
        payload = self._build_payload(
            text, ref, version, is_slide=False,
            book=data.get("book", ""), chapter=data.get("chapter", ""),
            verse=data.get("verse_num", ""))
        if live:
            self._song_nav_active = False
            self._song_nav_index = None
            self._current_display = data
            self._live_sched_uid = (
                sched_data.get("_sched_uid") if isinstance(sched_data, dict) else None
            )
            self._live_from_schedule = sched_data is not None
            if uncloak:
                self._set_cloak(False)
            self._display.publish_live(payload, data,
                                       self._live_sched_uid, self._live_from_schedule)
            self._broadcast_to_ws(payload, data)
            logger.info(f"Verse live: {ref}")
        else:
            self._current_preview = data
            self._display.publish_preview(payload, data)
            logger.info(f"Verse preview: {ref}")

    # ── Deck library handlers ───────────────────────────────────────────────

    def _on_deck_selected(self, deck: dict):
        """Deck click → load its slides into the preview strip + preview slide 0."""
        # Library rows are summaries (no slides) — fetch the full deck.
        if deck.get("slides") is None and deck.get("id") is not None:
            from core.slide_service import get_deck
            deck = get_deck(deck["id"]) or deck
        if deck.get("slides"):
            self._show_slide(deck, 0, live=False)

    def _on_deck_to_schedule(self, deck: dict):
        if deck.get("slides") is None and deck.get("id") is not None:
            from core.slide_service import get_deck
            deck = get_deck(deck["id"]) or deck
        item_data = {
            "item_type": "slide",
            "ref": deck.get("title") or "(untitled)",
            "name": deck.get("title") or "(untitled)",
            "deck_id": deck.get("id"),
            "slides": deck.get("slides", []),
            "format": deck.get("format"),
            "theme": self._current_theme,
        }
        self.schedule_panel.add_item(item_data)
        logger.info(f"Deck added to schedule: {item_data['ref']}")

    def _open_lite_designer(self, deck_id: int):
        """Deck menu → Edit…: the Lite Designer freeform editor."""
        from ui.widgets.lite_designer.lite_designer import LiteDesigner
        live = (self._current_display or {}).get("deck_id") == deck_id
        editor = LiteDesigner(parent=self.window(), deck_id=deck_id,
                              theme_name=self._current_theme,
                              default_tab="freeform", freeform_enabled=True,
                              live=live)
        editor.deck_saved.connect(self._on_lite_designer_saved)
        editor.edit_full_requested.connect(self._open_theme_designer_tab)
        editor.show()

    def _on_lite_designer_saved(self, deck_id: int, index: int = 0):
        # Titles may have changed → refresh the library, then preview side.
        self.deck_panel.refresh(keep_selection=True)
        # Preview ALWAYS follows the designer's highlighted card — not the
        # tab's stale preview position.
        from core.slide_service import get_deck
        deck = get_deck(deck_id)
        if not deck or not deck.get("slides"):
            return
        index = max(0, min(index, len(deck["slides"]) - 1))
        self.preview_grid.set_deck(deck, select_index=index)
        self.preview_grid.set_title(f"PREVIEW · {deck.get('title') or '(untitled)'}")
        self._show_slide(deck, index, live=False)

    def _open_theme_designer_tab(self, theme_name: str):
        window = self.window()
        if window is not None and hasattr(window, "_open_full_designer"):
            window._open_full_designer(theme_name)

    def _on_deck_go_live(self, deck_id: int):
        from core.slide_service import get_deck
        deck = get_deck(deck_id)
        if deck and deck.get("slides"):
            self._show_slide(deck, 0, live=True, force_grid=True,
                             publish=True)

    def _on_deck_deleted(self, deck_id: int):
        for grid, attr in ((self.preview_grid, "_current_preview"),
                           (self.live_grid, "_current_display")):
            state = getattr(self, attr)
            if state and state.get("item_type") == "slide" and state.get("deck_id") == deck_id:
                grid.clear()
                grid.set_title("PREVIEW" if grid is self.preview_grid else "LIVE")
                setattr(self, attr, None)
                if grid is self.live_grid:
                    self.deck_panel.set_live_deck(None)
        if self._current_display is None:
            self._is_cleared = True

    def _on_deck_text_updated(self, deck_id: int):
        """A deck was edited as text: refresh PREVIEW only.

        Preview strip + preview screen re-show the same index from the fresh
        deck (clamped if slides were removed). Live is deliberately untouched —
        it keeps the old deck state until the operator double-clicks a
        preview slide, which is the only thing that ever sends to live.
        """
        from core.slide_service import get_deck
        deck = get_deck(deck_id)
        if not deck or not deck.get("slides"):
            return
        state = self._current_preview
        if not (state and state.get("item_type") == "slide"
                and state.get("deck_id") == deck_id):
            return
        idx = min(state.get("slide_index", 0), len(deck["slides"]) - 1)
        # Forced rebuild: _sync_grid's same-deck fast path only moves
        # selection, so edited card text would never refresh otherwise.
        self.preview_grid.set_deck(deck, select_index=idx)
        self.preview_grid.set_title(f"PREVIEW · {deck.get('title') or '(untitled)'}")
        self._show_slide(deck, idx, live=False)

    def _on_deck_slide_updated(self, deck_id: int, index: int):
        """One slide edited: refresh that preview card (+screen) only.

        No rebuild, no scroll jump, no selection change. Live is deliberately
        untouched — it keeps the old deck until a preview double-click.
        """
        from core.slide_service import get_deck
        deck = get_deck(deck_id)
        if not deck or not deck.get("slides"):
            return
        if not (0 <= index < len(deck["slides"])):
            return
        fresh = deck["slides"]
        # Strip first: it shows this deck regardless of what the preview
        # SCREEN is showing (verse, another deck, nothing) — previously
        # the screen gate below skipped the strip too, sticking it stale.
        grid = self.preview_grid
        if grid.deck is not None and grid.deck.get("id") == deck_id:
            grid.deck["slides"] = fresh
            grid.deck["title"] = deck.get("title")
            grid.update_slide_card(index, fresh[index]["text"])
        state = self._current_preview
        if not (state and state.get("item_type") == "slide"
                and state.get("deck_id") == deck_id):
            return
        state["slides"] = fresh
        state["deck_title"] = deck.get("title") or "(untitled)"
        if state.get("slide_index", 0) == index:
            self._show_slide(
                {"id": deck_id, "title": deck.get("title") or "(untitled)",
                 "slides": fresh, "format": deck.get("format")},
                index, live=False,
            )

    # ── Strip handlers ──────────────────────────────────────────────────────

    def _on_preview_slide_clicked(self, index: int):
        deck = self.preview_grid.deck
        if deck:
            self._show_slide(deck, index, live=False)

    def _on_preview_slide_double_clicked(self, index: int):
        deck = self.preview_grid.deck
        if deck:
            # Forced: live may hold a stale copy of this deck (same id, old
            # slides) — without it the live screen updates but its strip keeps
            # the old cards.
            self._show_slide(deck, index, live=True, force_grid=True,
                             uncloak=self._may_decloak("preview_item"),
                             publish=True)

    def _live_deck(self) -> dict | None:
        """A fresh copy of the published queue, never the draft.

        Only when nothing was ever published (a harness that feeds the Live
        strip directly) does it read the strip, which then becomes the seed
        of the first snapshot.
        """
        snapshot = self._display.live_snapshot
        if snapshot is not None:
            return snapshot.deck_copy()
        return self.live_grid.deck

    def _on_live_slide_clicked(self, index: int):
        deck = self._live_deck()
        if deck:
            # KOSHER-DECIDES: a single click on the LIVE strip pushes live.
            # That is today's behavior and it sits outside the A1 privilege
            # levels (it neither decloaks nor touches the In/Out button), so
            # it was kept as it is. It may change later.
            self._show_slide(deck, index, live=True)

    def _on_live_slide_double_clicked(self, index: int):
        deck = self._live_deck()
        if deck:
            # Double-click push removes the cloak (one of its two exits).
            self._show_slide(deck, index, live=True,
                             uncloak=self._may_decloak("live_item"))

    # ── Schedule handlers (mirror SCRIPTURE behavior) ───────────────────────

    @staticmethod
    def _schedule_deck_id(data: dict, slides: list) -> int | None:
        """deck_id for a schedule item, resolving legacy items saved
        before the field existed by title plus exact slide content."""
        deck_id = data.get("deck_id")
        if deck_id is not None:
            return deck_id
        from core.slide_service import find_deck_id_for_slides

        title = data.get("name") or data.get("ref") or data.get("deck_title")
        return find_deck_id_for_slides(title, slides)

    def _on_schedule_click(self, data: dict):
        from core.gateways import gateway_for_item, scripture_parts_from_item
        gateway = gateway_for_item(data)
        if gateway is None:
            return
        if gateway == "SLIDES":
            slides = data.get("slides", [])
            if slides:
                self._show_slide(
                    {"id": self._schedule_deck_id(data, slides), "title": data.get("name") or data.get("ref", ""),
                     "slides": slides, "format": data.get("format")},
                    0, live=False,
                )
            return
        parts = scripture_parts_from_item(data)
        self._show_verse(parts["ref"], data.get("text", ""), parts["version"],
                         live=False, parts=parts)

    def _on_schedule_double_click(self, data: dict):
        from core.gateways import gateway_for_item, scripture_parts_from_item
        gateway = gateway_for_item(data)
        if gateway is None:
            return
        if gateway == "SLIDES":
            slides = data.get("slides", [])
            if slides:
                self._show_slide(
                    {"id": self._schedule_deck_id(data, slides), "title": data.get("name") or data.get("ref", ""),
                     "slides": slides, "format": data.get("format")},
                    0, live=True, sched_data=data,
                    uncloak=self._may_decloak("schedule"), publish=True,
                )
            return
        parts = scripture_parts_from_item(data)
        self._show_verse(parts["ref"], data.get("text", ""), parts["version"],
                         live=True, sched_data=data, parts=parts,
                         uncloak=self._may_decloak("schedule"))

    def _on_schedule_loaded(self, file_path: str):
        from core.database import set_setting
        set_setting("display.last_schedule", file_path)

    def _restore_last_schedule(self):
        from core.database import get_setting
        from core.schedule_model import schedule_model
        last_path = get_setting("display.last_schedule", "")
        if not (last_path and os.path.exists(last_path)):
            return
        # The model is shared: skip if this exact file is already loaded
        # (re-loading would re-stamp uids and break step anchors).
        if schedule_model.current_file == last_path and schedule_model.get_items():
            return
        try:
            self.schedule_panel.load_schedule(last_path)
        except Exception as e:
            logger.warning(f"Could not restore last schedule: {e}")

    def refresh_display_names(self, old_display: str, new_display: str):
        """Re-render current screens after a translation rename.

        Stored "[Old] ref" strings are patched, then preview/live rebuild
        (resolving the new name) and live re-broadcasts.
        """
        prefix, new_prefix = f"[{old_display}]", f"[{new_display}]"
        for attr in ("_current_preview", "_current_display",
                     "_last_cleared_display"):
            data = getattr(self, attr, None)
            if isinstance(data, dict):
                ref = data.get("ref")
                if isinstance(ref, str) and ref.startswith(prefix):
                    data["ref"] = new_prefix + ref[len(prefix):]
        if self._current_preview:
            self._display.publish_preview(
                self._payload_for_display(self._current_preview),
                self._current_preview)
        if self._current_display and not self._is_cleared:
            payload = self._payload_for_display(self._current_display)
            self._display.publish_live(payload, self._current_display,
                                        self._display.live_sched_uid,
                                        self._display.live_from_schedule)
            self._broadcast_to_ws(payload, self._current_display)

    # ── Screens ─────────────────────────────────────────────────────────────

    def resync_screens(self):
        """Cover-gated silent re-push of shared payloads into this tab's
        views (idempotent).

        Hidden WebEngine views receive every publish but present their
        last committed frame until a fresh one commits — without this,
        arriving on a tab flashes whatever it last presented. Covers
        hide that stale frame; the silent refresh replays no animation
        and touches no transition memory; reveal fires after 2
        presented frames carry the update (500ms timer as fallback).
        Cloak respected: cloaked re-blanks instead of re-pushing."""
        out_hold = (self._display.motion.is_out
                    and not self._display.cloaked)
        if self._display.cloaked:
            live = "clear"
        elif out_hold and self._display.live_payload:
            # Silent re-render, then replay the held exit after the cover
            # lifts so a tab switch cannot reveal an Out screen.
            live = self._display.live_payload
        elif self._display.live_payload:
            live = self._display.live_payload
        else:
            live = None

        def _reveal():
            if out_hold:
                self.live_preview.live_view.motion("out")
            self.live_preview.reveal_screens()

        self.live_preview.refresh_views(
            live, self._display.preview_payload, done=_reveal)
        self._arm_reveal_fallback(_reveal)

    def _arm_reveal_fallback(self, callback) -> None:
        """One reveal fallback owned by the tab, so it dies with the tab."""
        from PyQt6.QtCore import QTimer

        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(callback)
        timer.start(500)
        self._reveal_timer = timer

    def closeEvent(self, event):
        timer = getattr(self, "_reveal_timer", None)
        if timer is not None:
            timer.stop()
        super().closeEvent(event)

    def _on_preview_double_click(self):
        """Double-click preview screen -> push preview to live.

        Privilege: this is a double click but not on the LIVE queue, so in
        the Decks tab it pushes and may set In without breaking the cloak
        (KOSHER DECIDES in docs/A1_display_actions.md).
        """
        if not self._current_preview:
            return
        may_decloak = self._may_decloak("preview_screen")
        data = self._current_preview
        from core.gateways import gateway_for_item
        if gateway_for_item(data) is None:
            return
        if data.get("item_type") == "slide":
            self._show_slide(
                {"id": self._schedule_deck_id(data, data.get("slides", [])), "title": data.get("deck_title", ""),
                 "slides": data.get("slides", []), "format": data.get("slide_format")},
                data.get("slide_index", 0), live=True, uncloak=may_decloak,
                publish=True,
            )
            return

        # Verse preview: REPLAY the stored payload when it still describes
        # this preview. It is the same gesture as uncloak — the content
        # was already rendered once, with its verse number, scripture
        # reference and theme. Rebuilding from the navigation dict threw
        # those away and OBS came back with bare text + translation.
        stored = self._display.matching_preview_payload()
        if stored is not None:
            self._song_nav_active = False
            self._song_nav_index = None
            self._current_display = data
            if may_decloak:
                self._set_cloak(False)
            self._display.publish_live(
                stored, data, self._display.live_sched_uid,
                self._display.live_from_schedule)
            self._broadcast_to_ws(stored, data)
            logger.info(f"Verse preview pushed to live (replayed): {stored.get('ref', '')}")
            return

        self._show_verse(data.get("ref", ""), data.get("text", ""),
                         data.get("version", ""), live=True,
                         uncloak=may_decloak, parts=data)

    def _on_clear_recall(self):
        if not self._cloak:
            self._cloak_now()
            return
        # Uncloak restores the live screen, so the tab that OWNS the
        # displayed content must do it: a deck slide uncloaked here would
        # otherwise be rebuilt with scripture themes and sent to scripture
        # outputs.
        if self._display.dispatch_to_owner("uncloak"):
            return
        self._uncloak_now()

    def _sync_motion_button(self):
        """Mirror the shared Out/In state on the live-panel button.

        Decks keeps the button live under the cloak: it is the operator's
        command, and decloak shows the settled result.
        """
        self.live_preview.set_motion_state(self._display.motion,
                                           live_while_cloaked=True)

    def _on_motion_toggle(self):
        """Out plays exit and holds; In replays entry from that frame.

        INTENDED: under the cloak the command still flips the state and the
        label, but nothing is sent to a screen and no animation runs; decloak
        shows the settled state (blank when the command was Out).
        """
        from core.output_router import send_action
        machine = self._display.motion
        cloaked = self._display.cloaked
        actions = (machine.set_out() if machine.toggle_target == "out"
                   else machine.set_in())
        if not cloaked:
            # The displayed item's gateway drives its own output set, never
            # the tab the operator stands in.
            gateway = self._display_gateway()
            if gateway is None:
                self._sync_motion_button()
                return
            for action in actions:
                # Operator live view renders the same action, then OBS.
                self.live_preview.live_view.motion(action["action"])
                send_action(gateway, action, scope_all=False)
        self._sync_motion_button()

    def _cloak_now(self):
        """Blank the live screen INSTANTLY; everything stays working.

        Cloak posts {"action": "cloak"} (no exit). Shared display -> one
        live screen, so every active set blanks. Programmatic clear callers
        keep {"action": "clear"} and its existing exit behaviour.
        """
        self._set_cloak(True)
        from core.outputs import shared_display_enabled
        from core.output_router import send_action
        gateway = self._display_gateway()
        send_action(gateway or "SLIDES", {"action": "cloak"},
                    scope_all=shared_display_enabled() or gateway is None)
        logger.info("Display cloaked")

    def _uncloak_now(self):
        """Restore the covered state instantly: shown content, or still Out.

        Replays the stored payload (which carries the originating output
        theme) while still muted, then sends the uncloak action so no entry
        plays. If Out was held, uncloak reveals nothing.
        """
        from core.output_router import send_action
        stored = self._display.matching_live_output_payload()
        gateway = self._display_gateway(stored)
        if self._display.motion.covered_name != "shown":
            self._set_cloak(False)
            send_action(gateway or "SLIDES",
                        {"action": "uncloak", "reveal": False},
                        scope_all=gateway is None)
            logger.info("Display uncloaked to blank (Out was held)")
            return
        payload = stored
        if payload is None and self._current_display:
            payload = self._payload_for_display(self._current_display)
        if payload is not None:
            self._display.publish_live(
                payload, self._current_display,
                self._display.live_sched_uid,
                self._display.live_from_schedule)
            silent = dict(payload)
            silent["silent"] = True
            if gateway is not None:
                send_action(gateway, silent, scope_all=False)
        self._set_cloak(False)
        send_action(gateway or "SLIDES", {"action": "uncloak", "reveal": True},
                    scope_all=gateway is None)
        if self._current_display:
            logger.info("Display uncloaked")

    # ── Prev / Next ─────────────────────────────────────────────────────────

    def _on_prev(self):
        """Entry point for prev: the DISPLAY state routes it.

        A scripture displayed while the operator stands here steps the
        scripture, a deck steps the deck — whichever tab owns the content,
        so the on-screen arrows and the global hotkeys agree.
        """
        if self._display.dispatch_step(-1):
            return
        self._step_displayed(-1)

    def _on_next(self):
        if self._display.dispatch_step(1):
            return
        self._step_displayed(1)

    def _step_displayed(self, delta: int):
        """This tab's own step (the registered stepper): decks only.

        Verses are stepped by the scripture tab — this tab has no verse
        neighbours, and in shared mode the scripture tab holds the queue.
        """
        return self._step_live(delta)

    def _step_live(self, delta: int):
        """Step within the displayed deck only.

        Never bleeds into the schedule: Alt+Left / Alt+Right own schedule
        stepping, so an exhausted deck stays put instead of jumping to the
        neighbouring item.
        """
        cur = self._current_display
        snapshot = self._display.live_snapshot
        if cur and cur.get("item_type") == "slide" and snapshot is not None:
            idx = snapshot.clamp(cur.get("slide_index", 0) + delta)
            if 0 <= idx < snapshot.count():
                return self._show_slide(
                    snapshot.deck_copy(), idx, live=True,
                    sched_data={"_sched_uid": self._live_sched_uid}
                    if self._live_from_schedule else None,
                )
            logger.info("deck boundary — staying on this slide")
            return
        logger.info("prev/next: no deck on live to step through")

    def _step_schedule(self, delta: int):
        from core.gateways import gateway_for_item, scripture_parts_from_item
        items = self.schedule_panel.get_schedule()
        row = next((i for i, d in enumerate(items)
                    if d.get("_sched_uid") == self._live_sched_uid), None)
        if row is None:
            return
        target = row + delta
        while 0 <= target < len(items):
            d = items[target]
            gateway = gateway_for_item(d)
            if gateway is None:
                return
            if gateway == "SLIDES":
                slides = d.get("slides", [])
                if slides:
                    idx = 0 if delta > 0 else len(slides) - 1
                    return self._show_slide(
                        {"id": d.get("deck_id"), "title": d.get("name") or d.get("ref", ""),
                         "slides": slides, "format": d.get("format")},
                        idx, live=True, sched_data=d, publish=True,
                    )
                target += delta
                continue
            parts = scripture_parts_from_item(d)
            return self._show_verse(parts["ref"], d.get("text", ""),
                                    parts["version"], live=True, sched_data=d,
                                    parts=parts)

    # ── Slide section-hop navigation (Ctrl+Left/Right) ────────────────────

    @staticmethod
    def _nav_mode() -> str:
        """Display behavior while section-hopping: instant / deferred / blank."""
        from core.database import get_setting
        return get_setting("slides.nav_mode", "deferred")

    def song_nav_step(self, delta: int):
        """Jump the live-strip highlight to the first slide of the prev/next section.

        Only the highlight moves here (except instant mode, which also sends).
        The display decision happens on Ctrl release in _end_song_nav — so a
        bare Ctrl press/release, without the full combo, does nothing.
        No-ops unless live is showing a slide deck.
        """
        from core.slide_service import section_run_starts
        cur = self._current_display
        if not (cur and cur.get("item_type") == "slide"
                and cur.get("slides")):
            logger.info("Slide nav ignored: live is not showing a slide deck")
            return
        slides = cur["slides"]
        base = cur.get("slide_index", 0)
        runs = section_run_starts(slides)
        if self._song_nav_active and self._song_nav_index is not None:
            base = max(0, min(self._song_nav_index, len(slides) - 1))
        if delta > 0:
            targets = [r for r in runs if r > base]
        else:
            targets = [r for r in runs if r < base]
        if not targets:
            return
        target = targets[0] if delta > 0 else targets[-1]
        mode = self._nav_mode()
        if not self._song_nav_active:
            self._song_nav_active = True
            if mode == "blank":
                # Soft blank: wire + own live screen only. Shared live_data
                # stays intact so release can re-send (publish_clear would
                # wipe it — stranding the screen blank — and clobber the
                # Esc-recall memory as a side effect).
                self.live_preview.clear_live()
                self._broadcast_to_ws({"action": "clear"}, cur)
        self._song_nav_index = target
        if mode == "instant":
            deck = {"id": cur.get("deck_id"), "title": cur.get("deck_title", ""),
                    "slides": slides}
            anchor = ({"_sched_uid": self._live_sched_uid}
                      if self._live_from_schedule else None)
            self._show_slide(deck, target, live=True, sched_data=anchor)
            self._song_nav_active = True
            self._song_nav_index = target
        else:
            # Highlight only — display stays until Ctrl is released.
            self.live_grid.set_selected_index(target)

    def _end_song_nav(self):
        """Ctrl released (or app deactivated): finish section-hop navigation."""
        if not self._song_nav_active:
            return
        mode = self._nav_mode()
        self._song_nav_active = False
        idx = self._song_nav_index
        self._song_nav_index = None
        if mode == "instant" or idx is None:
            return
        cur = self._current_display
        if not (cur and cur.get("item_type") == "slide" and cur.get("slides")):
            return
        if not (0 <= idx < len(cur["slides"])):
            return
        if mode == "deferred" and idx == cur.get("slide_index"):
            return  # released without moving — already showing
        # Blank mode always re-sends: the screen is blank even if the index
        # happens to match the pre-navigation slide.
        deck = {"id": cur.get("deck_id"), "title": cur.get("deck_title", ""),
                "slides": cur["slides"]}
        anchor = ({"_sched_uid": self._live_sched_uid}
                  if self._live_from_schedule else None)
        self._show_slide(deck, idx, live=True, sched_data=anchor)
