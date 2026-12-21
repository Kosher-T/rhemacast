"""A6: the Live queue is a frozen snapshot of what was published.

Editing the Preview queue must not reach live until the operator publishes by
double clicking a Preview item. See docs/A6_live_snapshot.md.
"""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import ui.widgets.display_view  # noqa: F401  (WebEngine pre-import first)

from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402
import pytest  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(["test"])
    return app


@pytest.fixture(autouse=True)
def _isolated_state(tmp_path):
    import core.database as db
    from core.display_state import reset_display_states
    old_path = db.DB_PATH
    db.DB_PATH = str(tmp_path / "app.db")
    db.init_db()
    reset_display_states()
    try:
        yield
    finally:
        reset_display_states()
        db.DB_PATH = old_path


_OPEN = []


@pytest.fixture()
def tab(qapp):
    from core.schedule_model import ScheduleModel
    from core.slide_service import create_deck
    from ui.tabs.slides_tab import SlidesTab

    create_deck("# T\n\n\nl1\n\n\nl2\n\n\nl3\n\n\nl4\n\n\nl5")
    widget = SlidesTab(schedule_model=ScheduleModel())
    widget.show()
    qapp.processEvents()
    from core.slide_service import get_deck
    deck = get_deck(1)
    widget.preview_grid.set_deck(deck, select_index=0)
    qapp.processEvents()
    _OPEN.append(widget)
    yield widget
    while _OPEN:
        open_tab = _OPEN.pop()
        try:
            open_tab.close()
            open_tab.deleteLater()
        except RuntimeError:
            pass
    qapp.processEvents()


def _preview_double(qapp, tab, index):
    QTest.mouseDClick(tab.preview_grid._card_at(index),
                      Qt.MouseButton.LeftButton)
    qapp.processEvents()


def _live_click(qapp, tab, index):
    QTest.mouseClick(tab.live_grid._card_at(index), Qt.MouseButton.LeftButton)
    qapp.processEvents()


def _live_body(tab):
    slots = tab._display.live_payload.get("slots") or {}
    return slots.get("custom", "")


def _edit(qapp, tab, index, text):
    """The production edit path: DB write, then the tab's update handler."""
    from core.slide_service import update_slide
    update_slide(1, index, text)
    tab._on_deck_slide_updated(1, index)
    qapp.processEvents()


def test_editing_a_live_slide_does_not_reach_live(tab, qapp):
    _preview_double(qapp, tab, 1)
    assert _live_body(tab) == "l2"
    _edit(qapp, tab, 1, "this is a story")
    # The Live queue UI still shows the published text.
    assert "l2" in tab.live_grid._card_at(1)._body.text()
    # Stepping next and back inside live.
    tab._step_live(1)
    qapp.processEvents()
    tab._step_live(-1)
    qapp.processEvents()
    assert _live_body(tab) == "l2"
    # A real click on the Live card.
    _live_click(qapp, tab, 1)
    assert _live_body(tab) == "l2"
    # Under cloak and after Out/In, the stored payload is still the old one.
    tab._display.motion.out()
    tab._display.motion.push()
    assert _live_body(tab) == "l2"


def test_publishing_moves_the_whole_queue_at_once(tab, qapp):
    _preview_double(qapp, tab, 1)
    _edit(qapp, tab, 1, "this is a story")
    _preview_double(qapp, tab, 1)
    assert _live_body(tab) == "this is a story"
    assert "this is a story" in tab.live_grid._card_at(1)._body.text()
    snap = tab._display.live_snapshot
    assert snap is not None
    assert snap.deck["slides"][1]["text"] == "this is a story"


def _rewrite(qapp, tab, raw):
    from core.slide_service import update_deck
    update_deck(1, raw_text=raw)
    tab._on_deck_text_updated(1)
    qapp.processEvents()


def test_delete_reorder_and_add_in_preview_do_not_reach_live(tab, qapp):
    _preview_double(qapp, tab, 2)
    assert _live_body(tab) == "l3"
    _rewrite(qapp, tab, "# T\n\n\nl1\n\n\nbrand new\n\n\nl5")
    assert _live_body(tab) == "l3"
    _live_click(qapp, tab, 2)
    assert _live_body(tab) == "l3"


def test_a_deck_title_or_section_edit_does_not_reach_live(tab, qapp):
    _preview_double(qapp, tab, 1)
    snapshot = tab._display.live_snapshot
    assert snapshot.title == "T"
    _rewrite(qapp, tab, "# Renamed\n\n* Chorus\n\n\nl1\n\n\nl2\n\n\nl3")
    assert tab._display.live_snapshot is snapshot
    assert tab._display.live_snapshot.title == "T"
    assert _live_body(tab) == "l2"
    assert tab._display.live_payload["deck_title"] == "T"


def test_publishing_takes_a_snapshot_and_navigation_does_not(tab, qapp):
    _preview_double(qapp, tab, 1)
    first = tab._display.live_snapshot
    assert first is not None
    _live_click(qapp, tab, 0)
    assert tab._display.live_snapshot is first
    tab._step_live(1)
    qapp.processEvents()
    assert tab._display.live_snapshot is first
    _preview_double(qapp, tab, 2)
    assert tab._display.live_snapshot is not first
    assert tab._display.live_snapshot.index == 2


def test_a_schedule_double_click_publishes(tab, qapp):
    tab._on_deck_to_schedule(tab.preview_grid.deck)
    items = [i for i in tab.schedule_panel.get_schedule()
             if i.get("item_type") == "slide"]
    assert items
    before = tab._display.live_snapshot
    tab._on_schedule_double_click(items[0])
    qapp.processEvents()
    assert tab._display.live_snapshot is not before


def test_only_publish_writes_the_live_snapshot():
    """Guard: one creator, one writer, and no deck store in the builder."""
    import ast
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    offenders = []
    for folder in ("core", "ui"):
        for path in (root / folder).rglob("*.py"):
            if "__pycache__" in str(path) or path.name.startswith("test"):
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
            for node in ast.walk(tree):
                if isinstance(node, (ast.Assign, ast.AnnAssign)):
                    targets = (node.targets if isinstance(node, ast.Assign)
                               else [node.target])
                    for target in targets:
                        if isinstance(target, ast.Attribute) \
                                and target.attr == "live_snapshot" \
                                and path.name != "display_state.py":
                            offenders.append((str(path), node.lineno,
                                              "writes live_snapshot"))
                if isinstance(node, ast.Call) \
                        and isinstance(node.func, ast.Name) \
                        and node.func.id == "publish_live_snapshot" \
                        and path.name not in ("display_state.py",
                                              "live_snapshot.py"):
                    offenders.append((str(path), node.lineno,
                                      "creates a snapshot"))
    assert not offenders, offenders

    # The payload builder reads its arguments, never the deck store.
    src = (root / "ui/tabs/slides_tab.py").read_text()
    tree = ast.parse(src)
    for name in ("_build_payload", "_payload_for_display"):
        fn = next(n for n in ast.walk(tree)
                  if isinstance(n, ast.FunctionDef) and n.name == name)
        body = ast.get_source_segment(src, fn)
        for banned in ("get_deck", "slide_service", "preview_grid",
                       "live_grid", "live_snapshot"):
            assert banned not in body, (name, banned)


def _displayed_dom_text(payload):
    """Render a live payload in the real display page and read the DOM text."""
    import json
    import re

    from tests.harness.display_page import CHROME, _build_page
    from tests.harness.webengine import run_chrome
    if CHROME is None:
        pytest.skip("no Chrome/Chromium")

    # A theme with a Custom container: the point is the payload's text, not
    # the operator's current theme.
    theme = {"schema_version": 2, "name": "a6_dom",
             "canvas": {"width": 1920, "height": 1080,
                        "background": "#101010"},
             "containers": [{
                 "id": "body", "type": "custom", "visible": True,
                 "layer": 1, "width": 1200, "height": 500,
                 "position": {"mode": "canvas", "anchor": "top_left",
                              "canvas": {"aligned": None,
                                         "anchor": "top_left",
                                         "x": 100, "y": 100}},
                 "blocks": {"text": {"size": 48, "color": "#ffffff"},
                            "body": {"valign": "center"}}}]}
    payload = {**payload, "theme_data": theme}
    driver = """
window.__payload = %s;
window.__run = function () {
  applyTheme(window.__theme);
  handlePayload(window.__payload, true);
  setTimeout(function () {
    const texts = [];
    document.querySelectorAll(".verse-text").forEach(function (t) {
      texts.push(t.textContent);
    });
    const tag = document.createElement("script");
    tag.type = "text/plain"; tag.setAttribute("data-rc", "log");
    tag.textContent = JSON.stringify(texts);
    document.body.appendChild(tag);
  }, 400);
};
""" % json.dumps(payload)
    page = _build_page("display/display.js", theme=theme, driver=driver)
    out = run_chrome(page, window_size=(1280, 720), budget_ms=8000,
                     timeout=120)
    found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                       out, re.S)
    assert found, out[:500]
    return " ".join(json.loads(found[-1]))


def test_the_external_display_dom_keeps_the_published_text(tab, qapp):
    """The payload an external display stores on reconnect still renders
    the published text, not the unpublished edit."""
    _preview_double(qapp, tab, 1)
    _edit(qapp, tab, 1, "this is a story")
    _live_click(qapp, tab, 1)
    text = _displayed_dom_text(tab._display.live_payload)
    assert "l2" in text, text
    assert "this is a story" not in text, text
