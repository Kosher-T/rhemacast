"""A2: Decks content travels as Custom, the deck title as Deck title.

A container's type is a promise. A Decks payload must not fill verse,
reference or translation containers, and a Scripture payload must not fill
Custom or Deck title ones. A container with no content for the current
payload is blank, and a payload switch leaves nothing from the old one.
"""
from __future__ import annotations

import json
import os
import re
import shutil

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

TYPES = ["verse", "reference", "translation", "custom", "deck_title", "none"]


# ─── payload producers ─────────────────────────────────────────────────────

def _slides_tab():
    from ui.tabs.slides_tab import SlidesTab
    tab = SlidesTab.__new__(SlidesTab)
    tab._themes_by_output = {}
    tab._verse_themes_by_output = {}
    return tab


def _presentation_tab():
    from ui.tabs.presentation_tab import PresentationTab
    tab = PresentationTab.__new__(PresentationTab)
    tab._themes_by_output = {}
    return tab


def _content_keys(payload):
    return {key for key in ("text", "reference", "translation", "custom",
                           "deck_title", "slots", "book", "chapter", "verse")
            if key in payload}


def test_a_decks_slide_payload_supplies_only_custom_and_deck_title():
    payload = _slides_tab()._build_payload(
        "Deck body", "Sunday Morning \u00b7 Verse 1", "",
        is_slide=True, deck_title="Sunday Morning \u00b7 Verse 1")
    assert payload["slots"] == {"custom": "Deck body"}
    assert payload["deck_title"] == "Sunday Morning \u00b7 Verse 1"
    assert _content_keys(payload) == {"slots", "deck_title"}, payload


def test_a_scripture_payload_supplies_only_verse_reference_translation():
    payload = _slides_tab()._build_payload(
        "Jesus wept.", "JOHN 11:35", "", is_slide=False)
    assert payload["text"] == "Jesus wept."
    assert payload["reference"] == "JOHN 11:35"
    assert "translation" in payload
    assert "slots" not in payload and "deck_title" not in payload


def test_the_scripture_tab_routes_slide_and_verse_payloads_the_same_way():
    tab = _presentation_tab()
    slide = tab._build_payload("Deck body", "Sunday Morning \u00b7 Verse 1",
                               "", content="slide")
    verse = tab._build_payload("Jesus wept.", "JOHN 11:35", "KJV")
    assert slide["slots"] == {"custom": "Deck body"}
    assert slide["deck_title"] == "Sunday Morning \u00b7 Verse 1"
    assert "text" not in slide and "reference" not in slide
    assert "slots" not in verse and "deck_title" not in verse
    assert verse["text"] == "Jesus wept."


# ─── the real renderers ────────────────────────────────────────────────────

RENDERERS = ["display/display.js", "ui/widgets/display_view.py"]


def _theme():
    containers = []
    for index, kind in enumerate(TYPES):
        containers.append({
            "id": kind, "label": kind, "type": kind, "visible": True,
            "layer": index,
            "position": {"mode": "canvas", "anchor": "top_left",
                         "canvas": {"aligned": None, "anchor": "top_left",
                                    "x": 20, "y": 20 + index * 160}},
            "width": 700, "height": 140,
            # Exact text: the inline verse number is covered elsewhere.
            "show_verse_numbers": False,
            "blocks": {"text": {"size": 30, "color": "#ffffff"},
                       "body": {"valign": "center", "padding": 0}},
        })
    return {"schema_version": 2, "name": "routing-probe",
            "canvas": {"width": 1920, "height": 1080,
                       "background": "transparent"},
            "containers": containers}


DECK = {"action": "display", "kind": "freeform", "content": "slide",
        "slots": {"custom": "Deck body"},
        "deck_title": "Sunday Morning \u00b7 Verse 1"}
SCRIPTURE = {"action": "display", "kind": "scripture", "content": "verse",
             "text": "Jesus wept.", "reference": "JOHN 11:35",
             "translation": "KJV"}


def _render_sequence(payloads):
    from tests.test_display_js import run
    body = """
const theme = %s;
const payloads = %s;
function texts() {
  const out = {};
  %s.forEach(function (t) {
    const el = document.getElementById("rc-cont-" + t);
    const c = el && el.children.length > 1 ? el.children[1] : null;
    const shown = el ? el.style.display !== "none" : false;
    // The node stub does not clear children on innerHTML = "", so a hidden
    // container keeps its old nodes there. Real clearing is asserted in
    // Chrome below.
    out[t] = {text: (shown && c) ? (c.textContent || c.innerHTML) : "",
              shown: shown};
  });
  return out;
}
applyTheme(theme);
const results = [];
payloads.forEach(function (p) {
  p.content_types = __ct;
  _renderMultiContainers(p);
  results.push(texts());
});
console.log(JSON.stringify(results));
""" % (json.dumps(_theme()), json.dumps(payloads), json.dumps(TYPES))
    return {renderer: run(renderer, body) for renderer in RENDERERS}


@pytest.mark.parametrize("renderer", RENDERERS)
def test_only_the_types_the_payload_feeds_show_text(renderer):
    out = _render_sequence([DECK, SCRIPTURE])[renderer]
    deck, scripture = out
    assert deck["custom"]["text"] == "Deck body"
    assert deck["deck_title"]["text"] == "Sunday Morning \u00b7 Verse 1"
    for blank in ("verse", "reference", "translation"):
        assert not deck[blank]["shown"], (blank, deck[blank])
        assert deck[blank]["text"] == "", (blank, deck[blank])
    assert deck["none"]["shown"] and deck["none"]["text"] == ""

    assert scripture["verse"]["text"] == "Jesus wept."
    assert scripture["reference"]["text"] == "JOHN 11:35"
    assert scripture["translation"]["text"] == "KJV"
    for blank in ("custom", "deck_title"):
        assert not scripture[blank]["shown"], (blank, scripture[blank])
        assert scripture[blank]["text"] == "", (blank, scripture[blank])


@pytest.mark.parametrize("renderer", RENDERERS)
def test_switching_payloads_clears_what_the_new_one_does_not_feed(renderer):
    out = _render_sequence([DECK, SCRIPTURE, DECK])[renderer]
    deck, scripture, again = out
    assert deck == again
    assert scripture["custom"]["text"] == ""
    assert scripture["deck_title"]["text"] == ""


@pytest.mark.parametrize("renderer", RENDERERS)
def test_an_empty_deck_title_or_slide_only_blanks_its_own_container(renderer):
    no_title = dict(DECK, deck_title="")
    no_body = dict(DECK, slots={"custom": ""})
    out = _render_sequence([no_title, no_body])[renderer]
    no_title, no_body = out
    assert not no_title["deck_title"]["shown"]
    assert no_title["custom"]["text"] == "Deck body"
    assert not no_body["custom"]["shown"]
    assert no_body["deck_title"]["text"] == "Sunday Morning \u00b7 Verse 1"


# ─── real Chrome: the DOM really loses the old payload's text ──────────────


def test_switching_clears_the_real_dom_in_chrome():
    from tests.harness.display_page import CHROME as chrome, _build_page
    if chrome is None:
        pytest.skip("no Chrome/Chromium")
    from core import content_types
    from core.theme_schema import normalize_theme
    from tests.harness.webengine import run_chrome

    resolved, _report = normalize_theme(_theme(), name="routing-probe")
    driver = """
window.__ct = %s;
window.__run = function () {
  applyTheme(window.__theme);
  const deck = %s; deck.content_types = window.__ct;
  const scripture = %s; scripture.content_types = window.__ct;
  function texts() {
    const out = {};
    %s.forEach(function (t) {
      const el = document.getElementById("rc-cont-" + t);
      out[t] = el ? {text: el.textContent,
                     shown: el.style.display !== "none",
                     kids: el.children.length} : null;
    });
    return out;
  }
  _renderMultiContainers(deck);
  const afterDeck = texts();
  _renderMultiContainers(scripture);
  const afterScripture = texts();
  _renderMultiContainers(deck);
  const afterAgain = texts();
  const tag = document.createElement("script");
  tag.type = "text/plain"; tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify({afterDeck: afterDeck,
                                    afterScripture: afterScripture,
                                    afterAgain: afterAgain});
  document.body.appendChild(tag);
};
""" % (json.dumps(content_types.renderer_registry()), json.dumps(DECK),
       json.dumps(SCRIPTURE), json.dumps(TYPES))
    page = _build_page("display/display.js", theme=resolved, driver=driver)
    out = run_chrome(page, budget_ms=8000, timeout=120)
    found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                       out, re.S)
    assert found, out[:600]
    result = json.loads(found[-1])
    scripture = result["afterScripture"]
    assert scripture["custom"]["text"] == ""
    assert scripture["custom"]["kids"] == 0
    assert scripture["deck_title"]["text"] == ""
    assert scripture["deck_title"]["kids"] == 0
    assert "Jesus wept." in scripture["verse"]["text"]
    # And back: the deck payload refills both and clears the verse.
    again = result["afterAgain"]
    assert again["custom"]["text"] == "Deck body"
    assert again["deck_title"]["text"] == "Sunday Morning \u00b7 Verse 1"
    assert again["verse"]["text"] == ""
    assert again["verse"]["kids"] == 0


@pytest.mark.parametrize("renderer", RENDERERS)
def test_the_real_producer_payload_routes_in_the_real_renderer(renderer):
    """End to end: the tab builds the payload, the renderer routes it."""
    tab = _slides_tab()
    deck = tab._build_payload("Deck body", "Sunday Morning \u00b7 Verse 1",
                              "", is_slide=True,
                              deck_title="Sunday Morning \u00b7 Verse 1")
    verse = tab._build_payload("Jesus wept.", "JOHN 11:35", "",
                               is_slide=False)
    out = _render_sequence([deck, verse])[renderer]
    deck, verse = out
    assert deck["custom"]["text"] == "Deck body"
    assert deck["deck_title"]["text"] == "Sunday Morning \u00b7 Verse 1"
    assert deck["verse"]["text"] == "" and not deck["verse"]["shown"]
    assert deck["reference"]["text"] == ""
    assert verse["verse"]["text"] == "Jesus wept."
    assert verse["reference"]["text"] == "JOHN 11:35"
    assert verse["custom"]["text"] == "" and not verse["custom"]["shown"]
    assert verse["deck_title"]["text"] == ""
