"""FIX14: scripture and deck items use their own gateways.

The item type decides the gateway (verse -> outputs 1-3, slide -> outputs
4-6) for every publish path. The tab the operator stands in never does.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import json

import pytest

import core.database as db
import core.output_router as output_router

SCRIPTURE_OUTPUTS = ("1", "2", "3")
DECK_OUTPUTS = ("4", "5", "6")


@pytest.fixture(autouse=True)
def _clean(tmp_path, monkeypatch):
    from core.display_state import reset_display_states, follow_output_mode
    from core.outputs import MODE_SIMULTANEOUS, set_output_mode

    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "app.db"))
    db.init_db()
    db.set_setting("display.output_1_theme", "default")
    db.set_setting("display.output_2_theme", "default")
    db.set_setting("display.output_3_theme", "default")
    db.set_setting("display.slides_output_4_theme", "template")
    db.set_setting("display.slides_output_5_theme", "template")
    db.set_setting("display.slides_output_6_theme", "template")
    monkeypatch.setattr(db, "log_live_payload", lambda *a, **k: None)
    reset_display_states()
    set_output_mode(MODE_SIMULTANEOUS)
    follow_output_mode()
    yield
    reset_display_states()


class _BrowserStub:
    def __init__(self):
        self._current_book = "John"
        self._current_translation = "KJV"
        self._verse = {"chapter": "11", "verse": "36", "text": "Jesus wept."}
        self.navigations = []

    def get_selected_verse(self):
        return dict(self._verse)

    def navigate_to_reference(self, *a, **k):
        self.navigations.append((a, k))

    def _set_highlight(self, *a, **k):
        pass

    def _scroll_to_highlight(self):
        pass

    def _update_navigator(self):
        pass


class _ScheduleStub:
    def __init__(self, items=None):
        self.items = list(items or [])

    def get_schedule(self):
        return self.items

    def add_item(self, data):
        self.items.append(data)
        return data


class _LiveStub:
    def __init__(self):
        self.live_view = self
        self.motion_calls = []

    def motion(self, action):
        self.motion_calls.append(action)

    def set_live_payload(self, *a, **k):
        pass

    def set_preview_payload(self, *a, **k):
        pass

    def clear_live(self, *a, **k):
        pass

    def set_clear_active(self, *a, **k):
        pass

    def reveal_live(self, *a, **k):
        pass

    def set_motion_state(self, *a, **k):
        pass


def _verse_item(uid="v1", text="Jesus wept."):
    return {
        "item_type": "verse",
        "_sched_uid": uid,
        "ref": "[KJV] John 11:36",
        "book": "John",
        "chapter": "11",
        "verse": "36",
        "text": text,
        "translation": "KJV",
        "theme": "default",
    }


def _slide_item(uid="s1", count=2):
    return {
        "item_type": "slide",
        "_sched_uid": uid,
        "ref": "Deck",
        "name": "Deck",
        "deck_id": 7,
        "slides": [{"text": f"Slide {i}", "section": ""}
                   for i in range(count)],
        "format": None,
        "theme": "template",
    }


def _deck(count=2, deck_id=7, title="Deck"):
    return {"id": deck_id, "title": title,
            "slides": [{"text": f"Slide {i}", "section": ""}
                       for i in range(count)]}


def _capture(monkeypatch):
    import core.websocket_server as ws

    sent = []

    class _Loop:
        def is_closed(self):
            return False

    def fake_broadcast(payload, target=None):
        sent.append((dict(payload), target))

        async def _done():
            return None
        return _done()

    monkeypatch.setattr(ws, "_server_loop", _Loop())
    monkeypatch.setattr(ws, "broadcast_display", fake_broadcast)
    monkeypatch.setattr(output_router.asyncio, "run_coroutine_threadsafe",
                        lambda coro, loop: coro.close())
    return sent


def _presentation():
    from core.display_state import display_state_for
    from ui.tabs.presentation_tab import PresentationTab

    tab = PresentationTab.__new__(PresentationTab)
    tab._display = display_state_for("SCRIPTURE")
    tab._themes_by_output = {"1": "default", "2": "default", "3": "default"}
    tab._main_output = "1"
    tab._current_theme = "default"
    tab.browser_panel = _BrowserStub()
    tab._record_scripture_display = lambda *a, **k: None
    tab._arm_schedule_ring = lambda *a, **k: None
    tab._disarm_schedule_ring = lambda *a, **k: None
    tab.schedule_panel = _ScheduleStub()
    tab.live_preview = _LiveStub()
    tab._prev_verse_data = None
    tab._next_verse_data = None
    return tab


def _slides():
    from core.display_state import display_state_for
    from ui.tabs.slides_tab import SlidesTab

    tab = SlidesTab.__new__(SlidesTab)
    tab._display = display_state_for("SLIDES")
    tab._themes_by_output = {"4": "template", "5": "template",
                             "6": "template"}
    tab._verse_themes_by_output = {"4": "default", "5": "default",
                                   "6": "default"}
    tab._main_output = "4"
    tab._current_theme = "template"
    tab.browser_panel = _BrowserStub()
    tab.live_grid = object()
    tab.preview_grid = object()
    tab._sync_grid = lambda *a, **k: None
    tab._song_nav_active = False
    tab._song_nav_index = None
    tab.schedule_panel = _ScheduleStub()
    tab.live_preview = _LiveStub()
    return tab


def _display_targets(sent):
    return {target for payload, target in sent
            if payload.get("action") == "display"}


def _assert_gateway(sent, gateway, label=""):
    expected = set(SCRIPTURE_OUTPUTS if gateway == "SCRIPTURE"
                   else DECK_OUTPUTS)
    targets = _display_targets(sent)
    assert targets == expected, (
        f"{label}: expected {sorted(expected)}, got {sorted(targets)}")


# ── Table over the publish paths: each item type uses its gateway ──────────

def test_every_publish_path_routes_by_item_type(monkeypatch):
    import core.bible_service as bible
    monkeypatch.setattr(bible, "get_verse",
                        lambda *a, **k: {"text": "Fetched verse."})
    sent = _capture(monkeypatch)

    def clear():
        sent.clear()

    verse = _verse_item()
    slide = _slide_item()
    deck = _deck()

    def run(path_rows):
        for label, gateway, setup, call in path_rows:
            clear()
            tab = setup()
            call(tab)
            _assert_gateway(sent, gateway, label)

    def step_after_publish(tab, first):
        tab._on_schedule_double_click(dict(first))
        clear()
        tab._step_schedule(1)

    # SCRIPTURE tab: verse paths
    def _preview_double_verse(tab):
        tab._on_schedule_click(dict(verse))
        tab._on_preview_double_click()

    def _preview_double_slide(tab):
        tab._on_schedule_click(dict(slide))
        tab._on_preview_double_click()

    def _theme_double(tab, item):
        if item.get("item_type") == "slide":
            tab._on_schedule_double_click(dict(item))
        else:
            tab._on_schedule_double_click(dict(item))
        tab._on_theme_double_click(
            "4" if item.get("item_type") == "slide" else "1",
            "template" if item.get("item_type") == "slide" else "default")

    def _rename(tab, item):
        tab._on_schedule_double_click(dict(item))
        tab.refresh_display_names("KJV", "NKJV")

    scripture_rows = [
        ("scripture queue show", "SCRIPTURE", _presentation,
         lambda t: t._on_display_verse({
             "item_type": "verse", "text": "Queue verse.", "book": "John",
             "chapter": "11", "verse_num": "36", "version": "KJV"})),
        ("scripture browser double click", "SCRIPTURE", _presentation,
         lambda t: t._on_browser_broadcast("KJV")),
        ("scripture translation double click", "SCRIPTURE", _presentation,
         lambda t: t._on_translation_broadcast("KJV")),
        ("scripture navigator push", "SCRIPTURE", _presentation,
         lambda t: t._on_navigator_push("John", "11", "36")),
        ("scripture search live", "SCRIPTURE", _presentation,
         lambda t: t._on_search_to_live({
             "book": "John", "chapter": "11", "verse_num": "36",
             "version": "KJV"})),
        ("scripture translation badge live", "SCRIPTURE", _presentation,
         lambda t: t._on_trans_badge_to_live({
             "book": "John", "chapter": "11", "verse_num": "36",
             "text": "Badge verse.", "version": "KJV"})),
        ("scripture history double click", "SCRIPTURE", _presentation,
         lambda t: t._on_history_verse_double_clicked({
             "book": "John", "chapter": "11", "verse_num": "36",
             "version": "KJV"})),
        ("scripture preview double click verse", "SCRIPTURE", _presentation,
         _preview_double_verse),
        ("scripture schedule double click verse", "SCRIPTURE", _presentation,
         lambda t: t._on_schedule_double_click(dict(verse))),
        ("scripture schedule next item verse", "SCRIPTURE",
         lambda: _with_schedule(_presentation(), [slide, verse]),
         lambda t: step_after_publish(t, slide)),
        ("scripture schedule double click slide", "SLIDES", _presentation,
         lambda t: t._on_schedule_double_click(dict(slide))),
        ("scripture preview double click slide", "SLIDES", _presentation,
         _preview_double_slide),
        ("scripture schedule next item slide", "SLIDES",
         lambda: _with_schedule(_presentation(), [verse, slide]),
         lambda t: step_after_publish(t, verse)),
        ("scripture live slide", "SLIDES", _presentation,
         lambda t: t._apply_slide_display(None, "Deck",
                                          deck["slides"], 0)),
        ("scripture theme double verse", "SCRIPTURE", _presentation,
         lambda t: _theme_double(t, verse)),
        ("scripture theme double slide", "SLIDES", _presentation,
         lambda t: _theme_double(t, slide)),
        ("scripture rename verse", "SCRIPTURE", _presentation,
         lambda t: _rename(t, verse)),
        ("scripture rename slide", "SLIDES", _presentation,
         lambda t: _rename(t, slide)),
    ]
    run(scripture_rows)

    # DECKS tab: both item types through schedule, preview, live, stepping
    def _slides_schedule_next(tab, first, second):
        tab.schedule_panel = _ScheduleStub([dict(first), dict(second)])
        tab._on_schedule_double_click(tab.schedule_panel.items[0])
        clear()
        return tab._step_schedule(1)

    def _slides_preview_double_verse(tab):
        tab._on_schedule_click(dict(verse))
        tab._on_preview_double_click()

    def _slides_preview_double_slide(tab):
        tab._on_schedule_click(dict(slide))
        tab._on_preview_double_click()

    def _slides_theme_double(tab, item):
        if item.get("item_type") == "slide":
            tab._on_schedule_double_click(dict(item))
            tab._on_output_theme_double_click("4", "template")
        else:
            tab._on_schedule_double_click(dict(item))
            tab._on_output_theme_double_click("4", "default")

    def _slides_rename(tab, item):
        tab._on_schedule_double_click(dict(item))
        tab.refresh_display_names("KJV", "NKJV")

    slides_rows = [
        ("deck schedule double click verse", "SCRIPTURE", _slides,
         lambda t: t._on_schedule_double_click(dict(verse))),
        ("deck schedule double click slide", "SLIDES", _slides,
         lambda t: t._on_schedule_double_click(dict(slide))),
        ("deck schedule next item verse", "SCRIPTURE", _slides,
         lambda t: _slides_schedule_next(t, slide, verse)),
        ("deck schedule next item slide", "SLIDES", _slides,
         lambda t: _slides_schedule_next(t, verse, slide)),
        ("deck preview double click verse", "SCRIPTURE", _slides,
         _slides_preview_double_verse),
        ("deck preview double click slide", "SLIDES", _slides,
         _slides_preview_double_slide),
        ("deck live slide", "SLIDES", _slides,
         lambda t: t._show_slide(deck, 0, live=True)),
        ("deck live verse", "SCRIPTURE", _slides,
         lambda t: t._show_verse("[KJV] John 11:36", "Jesus wept.", "KJV",
                                 live=True)),
        ("deck theme double verse", "SCRIPTURE", _slides,
         lambda t: _slides_theme_double(t, verse)),
        ("deck theme double slide", "SLIDES", _slides,
         lambda t: _slides_theme_double(t, slide)),
        ("deck rename verse", "SCRIPTURE", _slides,
         lambda t: _slides_rename(t, verse)),
        ("deck rename slide", "SLIDES", _slides,
         lambda t: _slides_rename(t, slide)),
    ]
    run(slides_rows)


def _with_schedule(tab, items):
    items = [dict(item) for item in items]
    tab.schedule_panel = _ScheduleStub(items)
    return tab


# ── Same scripture item from both tabs: same payloads, same theme rules ───

def test_scripture_from_deck_tab_matches_scripture_tab(monkeypatch):
    sent = _capture(monkeypatch)
    item = _verse_item()

    scripture = _presentation()
    sent.clear()
    scripture._on_schedule_double_click(dict(item))
    from_scripture = {target: payload for payload, target in sent
                      if payload.get("action") == "display"}

    decks = _slides()
    sent.clear()
    decks._on_schedule_double_click(dict(item))
    from_decks = {target: payload for payload, target in sent
                  if payload.get("action") == "display"}

    assert set(from_scripture) == set(SCRIPTURE_OUTPUTS)
    assert set(from_decks) == set(SCRIPTURE_OUTPUTS)
    assert from_decks == from_scripture
    for payload in from_decks.values():
        assert payload["content"] == "verse"
        assert payload["kind"] == "scripture"


# ── Mixed schedule stepped both directions across type boundaries ─────────

@pytest.mark.parametrize("builder", [_presentation, _slides])
def test_mixed_schedule_steps_both_directions_across_boundaries(monkeypatch,
                                                                 builder):
    sent = _capture(monkeypatch)
    verse_a = _verse_item("va", "Verse A.")
    slide = _slide_item("sl", count=3)
    verse_b = _verse_item("vb", "Verse B.")
    tab = builder()
    tab.schedule_panel = _ScheduleStub([dict(verse_a), dict(slide),
                                        dict(verse_b)])

    # Forward: verse A -> deck first slide -> verse B.
    tab._on_schedule_double_click(tab.schedule_panel.items[0])
    assert tab._display.live_data["item_type"] == "verse"
    _assert_gateway(sent, "SCRIPTURE", "start verse")

    sent.clear()
    tab._step_schedule(1)
    assert tab._display.live_data["item_type"] == "slide"
    assert tab._display.live_data["slide_index"] == 0
    _assert_gateway(sent, "SLIDES", "verse -> deck")

    sent.clear()
    tab._step_schedule(1)
    assert tab._display.live_data["item_type"] == "verse"
    _assert_gateway(sent, "SCRIPTURE", "deck -> verse")

    # Backward: verse B -> deck last slide -> verse A.
    sent.clear()
    tab._step_schedule(-1)
    assert tab._display.live_data["item_type"] == "slide"
    assert tab._display.live_data["slide_index"] == 2
    _assert_gateway(sent, "SLIDES", "verse -> deck backward")

    sent.clear()
    tab._step_schedule(-1)
    assert tab._display.live_data["item_type"] == "verse"
    _assert_gateway(sent, "SCRIPTURE", "deck -> verse backward")


# ── Cloak and Out act on the gateway actually showing the item ────────────

def test_cloak_and_out_follow_displayed_item_gateway(monkeypatch):
    sent = _capture(monkeypatch)
    verse = _verse_item()
    slide = _slide_item()

    # Deck tab shows a scripture item, then presses Out and Cloak.
    decks = _slides()
    decks._on_schedule_double_click(dict(verse))
    sent.clear()
    decks._on_motion_toggle()
    assert sent, "Out/In must reach the showing gateway"
    assert {t for _p, t in sent} == set(SCRIPTURE_OUTPUTS), sent
    assert all(p.get("target") != "4" for p, _t in sent)

    sent.clear()
    decks._on_clear_recall()  # cloak
    assert sent
    assert {t for _p, t in sent} == set(SCRIPTURE_OUTPUTS), sent

    # Scripture tab shows a deck item, then presses Out and Cloak.
    scripture = _presentation()
    scripture._on_schedule_double_click(dict(slide))
    scripture._display.set_cloaked(False)
    sent.clear()
    scripture._on_motion_toggle()
    assert sent, "Out/In must reach the showing gateway"
    assert {t for _p, t in sent} == set(DECK_OUTPUTS), sent

    sent.clear()
    scripture._on_clear_recall()  # cloak
    assert sent
    assert {t for _p, t in sent} == set(DECK_OUTPUTS), sent


# ── Legacy saved schedule and unknown type refusal ────────────────────────

def test_legacy_saved_scripture_schedule_routes_to_scripture_gateway(
        tmp_path, monkeypatch):
    legacy = tmp_path / "legacy.json"
    legacy.write_text(json.dumps({
        "version": 1,
        "items": [{
            "ref": "[KJV] John 11:36", "book": "John", "chapter": "11",
            "verse": "36", "text": "Jesus wept.", "translation": "KJV",
            "theme": "default", "_sched_uid": "legacy-1",
        }],
    }), encoding="utf-8")

    from core.schedule_model import ScheduleModel
    model = ScheduleModel()
    assert model.load(str(legacy)) is True
    item = model.get_items()[0]
    assert item["item_type"] == "verse"

    sent = _capture(monkeypatch)
    for builder in (_presentation, _slides):
        tab = builder()
        tab.schedule_panel = _ScheduleStub(model.get_items())
        sent.clear()
        tab._on_schedule_double_click(model.get_items()[0])
        _assert_gateway(sent, "SCRIPTURE", f"legacy {builder.__name__}")

    # Type travels through save and reload too.
    saved = model.save(str(tmp_path / "saved.json"))
    assert saved
    reloaded = ScheduleModel()
    assert reloaded.load(saved) is True
    assert reloaded.get_items()[0]["item_type"] == "verse"


def test_type_travels_through_preview_live_snapshot_and_save(
        tmp_path, monkeypatch):
    from core.schedule_model import ScheduleModel
    sent = _capture(monkeypatch)
    verse = _verse_item()
    slide = _slide_item()

    # Schedule: add/reload keeps the type (and saves it).
    model = ScheduleModel()
    model.add_item(dict(verse))
    model.add_item(dict(slide))
    path = model.save(str(tmp_path / "typed.json"))
    assert path
    reloaded = ScheduleModel()
    assert reloaded.load(path) is True
    assert [i["item_type"] for i in reloaded.get_items()] == ["verse", "slide"]

    # Preview and live carry the verse type; deck pushes carry slide and
    # the live snapshot carries the type too.
    decks = _slides()
    decks._on_schedule_click(dict(verse))
    assert decks._display.preview_data["item_type"] == "verse"
    sent.clear()
    decks._on_preview_double_click()
    assert decks._display.live_data["item_type"] == "verse"
    _assert_gateway(sent, "SCRIPTURE", "verse preview -> live")

    decks._on_schedule_click(dict(slide))
    assert decks._display.preview_data["item_type"] == "slide"
    sent.clear()
    decks._on_preview_double_click()
    assert decks._display.live_data["item_type"] == "slide"
    assert decks._display.live_snapshot.deck["item_type"] == "slide"
    _assert_gateway(sent, "SLIDES", "slide preview -> live")



def test_unknown_item_type_is_refused_with_logged_error(monkeypatch, caplog):
    import logging
    sent = _capture(monkeypatch)
    unknown = {"item_type": "video", "ref": "clip", "text": "Clip text",
               "_sched_uid": "u1"}

    with caplog.at_level(logging.ERROR):
        decks = _slides()
        decks._on_schedule_double_click(dict(unknown))
        scripture = _presentation()
        scripture._on_schedule_double_click(dict(unknown))

    assert not sent, "unknown item type must not be sent to any gateway"
    assert any("video" in rec.getMessage() or "Unknown" in rec.getMessage()
               for rec in caplog.records), caplog.text
