"""Out/In hotkey: same action as the button, registered like Cloak, once per
press, ignored in text fields, never decloaks, and Cloak stays unchanged.

All interactions drive real QTest key and mouse events on the real tabs.
"""

from __future__ import annotations

import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import ui.widgets.display_view  # noqa: F401  (WebEngine pre-import first)

from PyQt6.QtCore import QEvent, Qt  # noqa: E402
from PyQt6.QtGui import QKeyEvent  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication, QLineEdit  # noqa: E402
import pytest  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(["test-out-in-hotkey"])
    return app


@pytest.fixture(scope="module")
def window(qapp):
    from core.display_state import reset_display_states
    reset_display_states()
    from ui.main_window import MainWindow
    w = MainWindow()
    w.show()
    w.resize(1500, 950)
    w.activateWindow()
    QApplication.setActiveWindow(w)
    qapp.processEvents()
    try:
        yield w
    finally:
        w._hotkey_bindings = dict(w._HOTKEY_DEFAULTS)
        w._create_shortcuts()
        w.close()
        w.deleteLater()
        qapp.processEvents()


def _tab(window, qapp, key):
    idx = list(window._tabs).index(key)
    window._switch_tab(idx, key)
    qapp.processEvents()
    section = window._tabs[key]
    real = getattr(section, "real_widget", None)
    if real is not None and getattr(section, "_loaded", False):
        section = real
    return section


def _focus_window(window, qapp):
    window.activateWindow()
    QApplication.setActiveWindow(window)
    window.setFocus()
    qapp.processEvents()


def _show_live(tab, qapp, kind):
    display = tab._display
    if display.cloaked:
        display.set_cloaked(False)
    display.publish_clear()
    is_slides = type(tab).__name__ == "SlidesTab"
    if kind == "verse":
        data = {
            "item_type": "verse", "text": "Jesus wept.",
            "ref": "[KJV] John 11:36", "book": "John", "chapter": "11",
            "verse_num": "36", "version": "KJV",
        }
        if is_slides:
            payload = tab._build_payload(
                data["text"], data["ref"], data["version"], "4",
                is_slide=False, book="John", chapter="11", verse="36")
        else:
            payload = tab._build_payload(
                data["text"], data["ref"], data["version"],
                "John", "11", "36", output_id="1")
    else:
        slides = [{"text": "Slide one", "section": ""}]
        data = {
            "item_type": "slide", "text": "Slide one", "ref": "Deck",
            "deck_title": "Deck", "slides": slides, "slide_index": 0,
            "deck_id": 1,
        }
        if is_slides:
            payload = tab._build_payload(
                data["text"], "Deck", "", "4", is_slide=True,
                deck_id=1, deck_title="Deck")
        else:
            payload = tab._build_payload(
                data["text"], "Deck", "", output_id="1",
                content="slide", deck_id=1, deck_title="Deck")
    display.publish_live(payload, data)
    tab._current_display = data
    tab._sync_motion_button()
    qapp.processEvents()
    tab.live_preview.live_view.motion = lambda _action: None


def _capture_actions(monkeypatch):
    import core.output_router as router
    actions = []

    def _send(gateway, payload, scope_all=False):
        actions.append((gateway, dict(payload)))

    monkeypatch.setattr(router, "send_action", _send)
    return actions


def _key_press(window, qapp, key=Qt.Key.Key_F8):
    QTest.keyClick(window, key)
    qapp.processEvents()


def _repeat_press(window, qapp, key=Qt.Key.Key_F8):
    target = window.focusWidget() or window
    event = QKeyEvent(
        QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier,
        "", True, 1)
    QApplication.sendEvent(target, event)
    qapp.processEvents()


def _type_in_field(window, qapp, tab, key, expected_text=""):
    edit = QLineEdit(tab)
    edit.setGeometry(8, 8, 160, 28)
    edit.show()
    edit.setFocus()
    qapp.processEvents()
    assert QApplication.focusWidget() is edit
    QTest.keyClick(edit, key)
    qapp.processEvents()
    text = edit.text()
    edit.deleteLater()
    qapp.processEvents()
    if expected_text:
        assert text == expected_text
    return edit


def test_out_in_hotkey_is_registered_displayed_and_persisted_like_cloak(
        window, qapp, monkeypatch):
    import core.database as db
    from ui.main_window import MainWindow
    from ui.widgets.hotkey_editor import (
        BUILT_IN_BINDINGS, DEFAULT_BINDINGS, HotkeyEditor)

    assert DEFAULT_BINDINGS["out_in_toggle"][2] == "F8"
    assert DEFAULT_BINDINGS["out_in_toggle"][3] == "global"
    assert MainWindow._HOTKEY_DEFAULTS["out_in_toggle"] == "F8"
    assert DEFAULT_BINDINGS["clear_recall"][2] == "Esc"
    assert MainWindow._HOTKEY_DEFAULTS["clear_recall"] == "Esc"

    # The chosen default collides with no other editable binding or built-in.
    others = [spec[2] for aid, spec in DEFAULT_BINDINGS.items()
              if aid != "out_in_toggle"]
    assert "F8" not in others
    assert all("F8" not in keys
               for _name, _desc, keys in BUILT_IN_BINDINGS.values())

    stored = {}
    monkeypatch.setattr(db, "get_setting",
                        lambda key, default=None: stored.get(key, default))
    monkeypatch.setattr(db, "set_setting",
                        lambda key, value: stored.__setitem__(key, value))
    editor = HotkeyEditor()
    try:
        for action_id in ("clear_recall", "out_in_toggle"):
            assert action_id in editor._rows
            assert editor._rows[action_id].get_key() == \
                DEFAULT_BINDINGS[action_id][2]
        editor._on_binding_changed("out_in_toggle", "F10")
        editor._on_binding_changed("clear_recall", "F9")
        saved = json.loads(stored["hotkeys.bindings"])
        assert saved["out_in_toggle"] == "F10"
        assert saved["clear_recall"] == "F9"
    finally:
        editor.deleteLater()
        qapp.processEvents()

    # MainWindow reloads both bindings through the same settings path.
    window._hotkey_bindings = {}
    window._load_hotkey_bindings()
    assert window._hotkey_bindings["out_in_toggle"] == "F10"
    assert window._hotkey_bindings["clear_recall"] == "F9"
    window._hotkey_bindings = dict(window._HOTKEY_DEFAULTS)
    window._create_shortcuts()


@pytest.mark.parametrize("tab_key,kind,gateway", [
    ("SCRIPTURE", "verse", "SCRIPTURE"),
    ("SCRIPTURE", "slide", "SLIDES"),
    ("SLIDES", "slide", "SLIDES"),
    ("SLIDES", "verse", "SCRIPTURE"),
])
def test_hotkey_and_button_run_the_same_action_on_every_tab(
        window, qapp, monkeypatch, tab_key, kind, gateway):
    tab = _tab(window, qapp, tab_key)
    actions = _capture_actions(monkeypatch)

    _show_live(tab, qapp, kind)
    sent_signal = []

    def _spy(*_args):
        sent_signal.append(True)

    tab.live_preview.motion_toggle.connect(_spy)
    try:
        button = tab.live_preview.btn_motion
        assert button.text() == "OUT"

        actions.clear()
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        qapp.processEvents()
        first_button = list(actions)
        button_after_first = button.text()
        actions.clear()
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        qapp.processEvents()
        second_button = list(actions)
        final_button_button = button.text()
        final_state_button = tab._display.motion.state
        assert sent_signal == [True, True]

        sent_signal.clear()
        _show_live(tab, qapp, kind)
        actions.clear()
        _focus_window(window, qapp)
        _key_press(window, qapp)
        first_key = list(actions)
        button_after_key = button.text()
        actions.clear()
        _key_press(window, qapp)
        second_key = list(actions)
        final_button_key = button.text()
        final_state_key = tab._display.motion.state
        assert sent_signal == [True, True]

        assert first_key == first_button
        assert second_key == second_button
        assert button_after_key == button_after_first
        assert final_button_key == final_button_button
        assert final_state_key is final_state_button
        assert first_button and all(g == gateway for g, _p in first_button)
        assert second_button and all(g == gateway for g, _p in second_button)
    finally:
        tab.live_preview.motion_toggle.disconnect(_spy)


@pytest.mark.parametrize("tab_key,kind", [
    ("SCRIPTURE", "verse"),
    ("SLIDES", "slide"),
])
def test_holding_the_hotkey_toggles_once(
        window, qapp, monkeypatch, tab_key, kind):
    tab = _tab(window, qapp, tab_key)
    actions = _capture_actions(monkeypatch)
    _show_live(tab, qapp, kind)
    _focus_window(window, qapp)
    actions.clear()
    button = tab.live_preview.btn_motion
    assert button.text() == "OUT"

    QTest.keyPress(window, Qt.Key.Key_F8)
    qapp.processEvents()
    first_actions = list(actions)
    assert len(first_actions) == 1
    assert button.text() == "IN"
    _repeat_press(window, qapp)
    assert actions == first_actions, "auto-repeat must not toggle again"
    assert button.text() == "IN"
    # A second press while the key is still held must also be ignored.
    QTest.keyPress(window, Qt.Key.Key_F8)
    qapp.processEvents()
    assert actions == first_actions, "held key must not toggle again"
    assert button.text() == "IN"
    QTest.keyRelease(window, Qt.Key.Key_F8)
    qapp.processEvents()


@pytest.mark.parametrize("tab_key,kind", [
    ("SCRIPTURE", "verse"),
    ("SLIDES", "slide"),
])
def test_typing_in_a_text_field_never_triggers_the_hotkey(
        window, qapp, monkeypatch, tab_key, kind):
    tab = _tab(window, qapp, tab_key)
    actions = _capture_actions(monkeypatch)
    _show_live(tab, qapp, kind)
    _focus_window(window, qapp)
    actions.clear()
    button = tab.live_preview.btn_motion
    before = button.text()
    motion_before = tab._display.motion.state

    _type_in_field(window, qapp, tab, Qt.Key.Key_F8)
    assert actions == []
    assert button.text() == before
    assert tab._display.motion.state is motion_before

    window._hotkey_bindings["out_in_toggle"] = "J"
    window._create_shortcuts()
    try:
        _focus_window(window, qapp)
        _type_in_field(window, qapp, tab, Qt.Key.Key_J, expected_text="j")
        assert actions == []
        assert button.text() == before
        assert tab._display.motion.state is motion_before
    finally:
        window._hotkey_bindings["out_in_toggle"] = "F8"
        window._create_shortcuts()


@pytest.mark.parametrize("tab_key,kind", [
    ("SCRIPTURE", "verse"),
    ("SLIDES", "slide"),
])
def test_while_cloaked_hotkey_never_decloaks_and_matches_button(
        window, qapp, monkeypatch, tab_key, kind):
    tab = _tab(window, qapp, tab_key)
    actions = _capture_actions(monkeypatch)
    button = tab.live_preview.btn_motion

    def _run(trigger):
        _show_live(tab, qapp, kind)
        tab._cloak_now()
        qapp.processEvents()
        assert tab._display.cloaked is True
        assert tab._cloak is True
        actions.clear()
        trigger()
        qapp.processEvents()
        assert tab._display.cloaked is True
        assert tab._cloak is True
        return (list(actions), button.text(),
                tab._display.motion.covered_name,
                tab._display.motion.state, button.isEnabled())

    def _by_key():
        _focus_window(window, qapp)
        _key_press(window, qapp)

    def _by_button():
        if button.isEnabled():
            QTest.mouseClick(button, Qt.MouseButton.LeftButton)
            qapp.processEvents()

    after_button = _run(_by_button)
    after_key = _run(_by_key)
    assert after_key == after_button


def test_out_in_hotkey_ui_settles_under_a_generous_budget(
        window, qapp, monkeypatch):
    import statistics
    import time

    tab = _tab(window, qapp, "SCRIPTURE")
    _capture_actions(monkeypatch)
    _show_live(tab, qapp, "verse")
    _focus_window(window, qapp)
    button = tab.live_preview.btn_motion
    preview_before = tab._display.preview_payload
    latencies = []
    for _ in range(20):
        before = button.text()
        start = time.perf_counter()
        QTest.keyClick(window, Qt.Key.Key_F8)
        qapp.processEvents()
        elapsed = (time.perf_counter() - start) * 1000.0
        assert button.text() != before
        latencies.append(elapsed)
    median = statistics.median(latencies)
    assert median < 250.0, f"Out/In hotkey median {median:.2f} ms"
    assert tab._display.preview_payload is preview_before


@pytest.mark.parametrize("tab_key,kind", [
    ("SCRIPTURE", "verse"),
    ("SLIDES", "slide"),
])
def test_cloak_hotkey_is_unchanged(window, qapp, monkeypatch, tab_key, kind):
    actions = _capture_actions(monkeypatch)
    tab = _tab(window, qapp, tab_key)
    _show_live(tab, qapp, kind)
    _focus_window(window, qapp)
    actions.clear()

    QTest.keyClick(window, Qt.Key.Key_Escape)
    qapp.processEvents()
    assert tab._display.cloaked is True
    assert any(p.get("action") == "cloak" for _g, p in actions)

    QTest.keyClick(window, Qt.Key.Key_Escape)
    qapp.processEvents()
    assert tab._display.cloaked is False
