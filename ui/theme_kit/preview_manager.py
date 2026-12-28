"""ui/theme_kit/preview_manager.py

Preview replay policy for the Theme Designer.

The manager is the single place that decides *whether* the preview should
replay an animation phase. ``ThemePreview`` remains a read-only renderer view;
the Designer document remains the sole owner of theme data.

This module deliberately has no WebEngine dependency so its state machine can
be tested headlessly.
"""

from __future__ import annotations

from typing import Any, Iterable, Optional

from PyQt6.QtCore import QObject, QTimer, Qt
from PyQt6.QtWidgets import QApplication, QWidget

from core import animation_elements
from core import constants

_PHASE_PRIORITY = ("entry", "transition_in", "sustain", "transition_out", "out")


def _animation_slot_phases(animation: Any, name: str) -> list[str]:
    """Return the phases in *animation* that use the named library entry."""
    if not isinstance(animation, dict):
        return []
    found: list[str] = []

    def uses(value: Any) -> bool:
        if isinstance(value, str):
            return value == name
        if isinstance(value, dict):
            return value.get("use") == name
        return False

    if uses(animation.get("entry")):
        found.append("entry")
    if uses(animation.get("sustain")):
        found.append("sustain")
    transition = animation.get("transition")
    if isinstance(transition, dict):
        if uses(transition.get("in")):
            found.append("transition_in")
        if uses(transition.get("out")):
            found.append("transition_out")
    elif uses(transition):
        found.append("transition_in")
    if uses(animation.get("out")):
        found.append("out")
    return found


def _target_animations(theme: dict) -> Iterable[tuple[str, Any]]:
    """Yield ``(label, animation)`` for every container and block target."""
    containers = theme.get("containers")
    if isinstance(containers, list):
        for index, container in enumerate(containers):
            if not isinstance(container, dict):
                continue
            label = str(container.get("id") or index)
            animation = container.get("animation")
            if isinstance(animation, dict):
                yield label, animation
            blocks = container.get("blocks")
            if isinstance(blocks, dict):
                # Only an element's assignment can be replayed. Body and the
                # old content blocks are not elements any more.
                for element in animation_elements.all_elements():
                    block = blocks.get(element.block) if element.block else None
                    if isinstance(block, dict) and isinstance(
                            block.get("animation"), dict):
                        yield f"{label}.{element.block}", block["animation"]
    # Legacy v1 has a single top-level container.
    container = theme.get("container")
    if isinstance(container, dict) and isinstance(container.get("animation"), dict):
        yield "container", container["animation"]


def _phase_for_library(name: str, theme: dict) -> Optional[str]:
    for _label, animation in _target_animations(theme):
        phases = _animation_slot_phases(animation, name)
        if phases:
            return min(phases, key=_PHASE_PRIORITY.index)
    return None


def phase_for_paths(paths: Iterable[Any], theme: dict) -> Optional[str]:
    """Map a document change to the one phase the preview should replay.

    Returns ``None`` for style/geometry edits. Split edits map to the entry
    phase because a split belongs to an entry animation.
    """
    found: list[str] = []
    for raw_path in paths or ():
        path = tuple(raw_path)
        if path and path[0] == "animations" and len(path) > 1:
            phase = _phase_for_library(str(path[1]), theme)
            if phase:
                found.append(phase)
            continue
        if path and path[0] == "slide_animation":
            rest = path[1:]
        elif "animation" in path:
            rest = path[path.index("animation") + 1:]
        else:
            continue
        if not rest:
            continue
        head = rest[0]
        if head == "split":
            found.append("entry")
        elif head == "transition":
            # Transition edits normally identify in/out. A change to the
            # transition object itself defaults to the in phase.
            found.append("transition_out" if len(rest) > 1 and rest[1] == "out"
                         else "transition_in")
        elif head in ("entry", "sustain", "out"):
            found.append(head)
    if not found:
        return None
    return min(found, key=_PHASE_PRIORITY.index)


class PreviewManager(QObject):
    """Schedule animation replays for one live Theme Designer preview."""

    def __init__(self, preview, animation_root: Optional[QWidget] = None,
                 parent: Optional[QObject] = None, *,
                 debounce_ms: Optional[int] = None,
                 loop_ms: Optional[int] = None):
        super().__init__(parent)
        self._preview = preview
        self._animation_root = animation_root
        self._theme: dict = {}
        self._sample_id: Optional[str] = None
        self._pending_phase: Optional[str] = None
        self._pending_element: Optional[str] = None
        self._pending_container: Optional[str] = None
        self._last_phase: Optional[str] = None
        self._last_element: Optional[str] = None
        self._last_container: Optional[str] = None
        self._focus_inside = False
        #: The AN7 focused-phase loop target (phase, element, container),
        #: or None. While set, the page loops that phase itself and this
        #: manager only refreshes its payloads on edits.
        self._focus_loop: tuple | None = None
        #: AN7 Part B: True while the sandboxed Play All sequence runs.
        self._playing_all = False
        #: AN12 item 3: True while the sandboxed slide-wide demo runs.
        self._slide_demo = False
        self._visible = True
        self._active = True
        self._running = True

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(
            constants.THEME_PREVIEW_REPLAY_DEBOUNCE_MS
            if debounce_ms is None else max(0, int(debounce_ms)))
        self._debounce.timeout.connect(self._play_pending)

        self._loop = QTimer(self)
        self._loop.setInterval(
            constants.THEME_PREVIEW_REPLAY_LOOP_MS
            if loop_ms is None else max(1, int(loop_ms)))
        self._loop.timeout.connect(self._loop_tick)

        app = QApplication.instance()
        if app is not None and hasattr(app, "focusChanged"):
            app.focusChanged.connect(self._on_focus_changed)
        if app is not None and hasattr(app, "applicationStateChanged"):
            app.applicationStateChanged.connect(self._on_app_state)
            self._active = app.applicationState() == (
                Qt.ApplicationState.ApplicationActive)

    # ── public API ──────────────────────────────────────────────────────────
    @property
    def focus_loop(self):
        """The focused-phase loop target, or None (AN7 Part A)."""
        return self._focus_loop

    def _page_has_loop(self) -> bool:
        return hasattr(self._preview, "loop_phase")

    def _stop_page_play_all(self) -> None:
        if self._playing_all and hasattr(self._preview, "stop_play_all"):
            try:
                self._preview.stop_play_all()
            except Exception:
                pass
        self._playing_all = False

    def _stop_page_slide_demo(self) -> None:
        if self._slide_demo and hasattr(self._preview, "stop_slide_demo"):
            try:
                self._preview.stop_slide_demo()
            except Exception:
                pass
        self._slide_demo = False

    def _stop_page_loop(self) -> None:
        if self._page_has_loop() and hasattr(self._preview, "stop_loop_phase"):
            try:
                self._preview.stop_loop_phase()
            except Exception:
                pass

    def load_theme(self, theme: dict, sample_id: Optional[str] = None) -> None:
        """Load a theme and redraw the current sample through the normal path."""
        self._theme = theme if isinstance(theme, dict) else {}
        if sample_id is not None:
            self._sample_id = sample_id
        self._pending_phase = None
        self._last_phase = None
        self._focus_loop = None
        self._stop_page_loop()
        self._stop_page_play_all()
        self._stop_page_slide_demo()
        self._stop_timers()
        try:
            self._preview.apply_theme(self._theme, sample_id=self._sample_id)
        except TypeError:
            # Lightweight preview stubs predate the sample_id keyword.
            self._preview.apply_theme(self._theme)
            if self._sample_id and hasattr(self._preview, "set_verse"):
                self._preview.set_verse(self._sample_id)

    def update_theme(self, theme: dict, paths: Iterable[Any] = (), *,
                     flush: bool = False) -> None:
        """Apply an edited theme, scheduling a phase only for animation paths.

        Left-panel style/paint edits (`phase is None`) are handed to the
        preview and nothing else: the manager must not stop, start or re-time
        a replay the right panel owns. Replay timers are only touched by
        animation paths, exactly as before.

        ``flush`` paints the newest value synchronously (pointer release)
        instead of letting the page coalesce it into the next frame.
        """
        if not self._running:
            return
        self._theme = theme if isinstance(theme, dict) else {}
        phase = phase_for_paths(paths, self._theme)
        if self._playing_all:
            # AN14: editing stops Play all and restores the prior view, then
            # the edited theme lands on that restored view. No replay is
            # queued behind the stopped sequence.
            self._stop_page_play_all()
            self._pending_phase = None
            self._pending_element = None
            self._pending_container = None
            self._last_phase = None
            if hasattr(self._preview, "apply_theme_in_place"):
                self._preview.apply_theme_in_place(self._theme, flush=flush)
            else:
                self._preview.apply_theme(self._theme)
            return
        if hasattr(self._preview, "apply_theme_in_place"):
            self._preview.apply_theme_in_place(self._theme, flush=flush)
        else:
            self._preview.apply_theme(self._theme)
        if self._focus_loop is not None:
            # The page loop owns replays now: refresh its payloads so the
            # next iteration picks edits up, and queue nothing behind it.
            if hasattr(self._preview, "refresh_loop_phase"):
                self._preview.refresh_loop_phase()
            return
        if phase is None:
            return
        self._pending_phase = phase
        self._loop.stop()
        self._debounce.start()

    def set_sample(self, sample_id: str, theme: Optional[dict] = None) -> None:
        """Swap samples. The renderer's normal content transition is enough."""
        if not self._running:
            return
        if theme is not None:
            self._theme = theme if isinstance(theme, dict) else {}
        self._sample_id = sample_id
        self._pending_phase = None
        self._last_phase = None
        self._focus_loop = None
        self._stop_page_loop()
        self._stop_page_play_all()
        self._stop_page_slide_demo()
        self._stop_timers()
        if hasattr(self._preview, "show_sample"):
            self._preview.show_sample(sample_id, self._theme)
        else:
            if hasattr(self._preview, "set_verse"):
                self._preview.set_verse(sample_id)
            self._preview.apply_theme(self._theme)

    def request_replay(self, request) -> None:
        """Phase-card replay entry point; uses the same debounce as edits.

        ``request`` is a phase name, ``(phase, element_id)`` or
        ``(phase, element_id, container_id)``. The element narrows the replay
        to that element's targets and the container to that one container.
        """
        if isinstance(request, (tuple, list)) and len(request) == 3:
            phase, element, container = request
        elif isinstance(request, (tuple, list)) and len(request) == 2:
            phase, element = request
            container = None
        else:
            phase, element, container = request, None, None
        if not self._running or phase not in _PHASE_PRIORITY:
            return
        if self._playing_all:
            # AN14: a phase replay request stops Play all and restores the
            # prior view before the requested replay starts.
            self._stop_page_play_all()
        if self._focus_loop is not None:
            l_phase, l_element, l_container = self._focus_loop
            same = (phase == l_phase
                    and element in (None, l_element)
                    and container in (None, l_container))
            if same and self._page_has_loop():
                # The play button for the looping phase restarts it now.
                self._pending_phase = None
                self._pending_element = None
                self._pending_container = None
                self._preview.loop_phase(phase, element=l_element,
                                         container=l_container)
            # Anything else is dropped: the focused loop owns the preview
            # until focus moves, and reloads edits at its boundaries.
            return
        self._pending_phase = phase
        self._pending_element = element
        self._pending_container = container
        self._loop.stop()
        self._debounce.start()

    def cancel_replay(self) -> None:
        """Drop a queued or looping replay without touching the preview.

        The Designer calls this when the selected container changes: a
        replay queued for the previous container must not play against the
        new selection. A single play already handed to the page is not
        interrupted, the same as focus leaving the Animations tab today.
        """
        self._pending_phase = None
        self._pending_element = None
        self._pending_container = None
        self._last_phase = None
        self._last_element = None
        self._last_container = None
        self._focus_loop = None
        self._stop_page_loop()
        self._stop_page_play_all()
        self._stop_page_slide_demo()
        self._debounce.stop()
        self._loop.stop()

    # ── AN7 Part A: the focused-phase loop ────────────────────────────────
    def request_focus_loop(self, phase, element=None, container=None) -> None:
        """Loop ``phase`` for ``element``/``container`` in the page.

        Called when the Animations panel reports the phase being edited.
        The page loop reloads parameters at each iteration boundary, so a
        mid-loop edit lands on the next iteration, never mid-animation.
        Previews without a page loop fall back to the debounced replay
        plus the focus timer loop below.
        """
        if not self._running or phase not in _PHASE_PRIORITY:
            return
        self._stop_page_play_all()
        self._stop_page_slide_demo()
        self._pending_phase = None
        self._pending_element = None
        self._pending_container = None
        self._last_phase = None
        self._loop.stop()
        self._debounce.stop()
        if self._page_has_loop():
            self._focus_loop = (phase, element, container)
            self._preview.loop_phase(phase, element=element,
                                     container=container)
        else:
            # No page loop (lightweight preview stubs): the debounced
            # replay plus focus timer loop below is the fallback.
            self._focus_loop = None
            self.request_replay((phase, element, container))

    def request_no_focus(self) -> None:
        """Focus left the Animations panel: stop whatever loop is running."""
        self._stop_page_play_all()
        self._stop_page_slide_demo()
        self._focus_loop = None
        self._pending_phase = None
        self._pending_element = None
        self._pending_container = None
        self._last_phase = None
        self._stop_page_loop()
        self._stop_timers()

    # ── AN7 Part B: Play All (Designer sandbox demonstration only) ───────
    def play_all(self, element=None, container=None) -> None:
        """Run the canonical sequence in the Designer preview only.

        Sandboxed demonstration (docs/AN7_canonical_sequence.md): it uses
        the preview primitives and the selected container's own motion
        settings, and shares no state or code path with the real Display
        tabs, cloak logic or deck-step logic. Starting it stops any
        focused-phase loop; focusing a phase stops it in return.
        """
        if not self._running or not hasattr(self._preview, "play_all"):
            return
        self._focus_loop = None
        self._pending_phase = None
        self._pending_element = None
        self._pending_container = None
        self._last_phase = None
        self._loop.stop()
        self._debounce.stop()
        self._stop_page_loop()
        self._stop_page_slide_demo()
        # AN14: Play all again stops and restores the previous run first.
        self._stop_page_play_all()
        self._playing_all = True
        self._preview.play_all(element=element, container=container)

    def stop_play_all(self) -> None:
        self._stop_page_play_all()

    # ── AN12 item 3: slide-wide demo (Designer sandbox only) ─────────────
    def play_slide_demo(self) -> None:
        """Run the sandboxed slide-wide fade in the Designer preview only.

        Mirrors Play All: it stops the focused-phase loop and Play All, and
        the same actions stop it in return. It shares no code or state with
        the real Display tabs, cloak logic or deck-step logic.
        """
        if not self._running or not hasattr(self._preview, "play_slide_demo"):
            return
        self._focus_loop = None
        self._pending_phase = None
        self._pending_element = None
        self._pending_container = None
        self._last_phase = None
        self._loop.stop()
        self._debounce.stop()
        self._stop_page_loop()
        self._stop_page_play_all()
        self._stop_page_slide_demo()
        self._slide_demo = True
        self._preview.play_slide_demo()

    def stop_slide_demo(self) -> None:
        self._stop_page_slide_demo()

    def set_visible(self, visible: bool) -> None:
        self._visible = bool(visible)
        if not self._visible:
            self._loop.stop()
            self._stop_page_loop()
        else:
            if self._focus_loop is not None and self._page_has_loop():
                phase, element, container = self._focus_loop
                self._preview.loop_phase(phase, element=element,
                                         container=container)
            self._refresh_loop()

    def set_active(self, active: bool) -> None:
        self._active = bool(active)
        if not self._active:
            self._loop.stop()
        else:
            self._refresh_loop()

    def shutdown(self) -> None:
        self._running = False
        self._focus_loop = None
        self._stop_page_loop()
        self._stop_page_play_all()
        self._stop_page_slide_demo()
        self._stop_timers()
        app = QApplication.instance()
        if app is not None:
            try:
                app.focusChanged.disconnect(self._on_focus_changed)
            except (TypeError, RuntimeError):
                pass
            try:
                app.applicationStateChanged.disconnect(self._on_app_state)
            except (TypeError, RuntimeError):
                pass

    # ── internals ───────────────────────────────────────────────────────────
    def _stop_timers(self) -> None:
        self._debounce.stop()
        self._loop.stop()

    def _set_focus_inside(self, inside: bool) -> None:
        self._focus_inside = bool(inside)
        if not self._focus_inside:
            self._last_phase = None
            self._loop.stop()
        else:
            self._refresh_loop()

    def _refresh_loop(self) -> None:
        if self._can_loop():
            if not self._loop.isActive():
                self._loop.start()
        else:
            self._loop.stop()

    def _can_loop(self) -> bool:
        if self._focus_loop is not None and self._page_has_loop():
            return False  # the page loops itself; no Qt timer replay
        return bool(self._running and self._visible and self._active
                    and self._focus_inside and self._last_phase)

    def _on_focus_changed(self, _old, new) -> None:
        root = self._animation_root
        inside = bool(root is not None and new is not None
                      and (new is root or root.isAncestorOf(new)))
        self._set_focus_inside(inside)

    def _on_app_state(self, state) -> None:
        self.set_active(state == Qt.ApplicationState.ApplicationActive)

    def _play_pending(self) -> None:
        if not self._running or self._focus_loop is not None:
            # The page loop owns playback while a phase is focused.
            self._pending_phase = None
            self._pending_element = None
            self._pending_container = None
            return
        phase = self._pending_phase or self._last_phase
        element = self._pending_element if self._pending_phase else None
        container = self._pending_container if self._pending_phase else None
        self._pending_phase = None
        self._pending_element = None
        self._pending_container = None
        if phase is None:
            return
        if hasattr(self._preview, "replay_phase"):
            try:
                self._preview.replay_phase(
                    phase, element=element, container=container)
            except TypeError:
                # Lightweight preview stubs predate the keyword.
                self._preview.replay_phase(phase)
        self._last_phase = phase
        self._last_element = element
        self._last_container = container
        self._refresh_loop()

    def _loop_tick(self) -> None:
        if not self._can_loop():
            self._loop.stop()
            return
        try:
            self._preview.replay_phase(
                self._last_phase, element=self._last_element,
                container=self._last_container)
        except TypeError:
            self._preview.replay_phase(self._last_phase)
