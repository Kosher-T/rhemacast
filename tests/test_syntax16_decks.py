"""SYNTAX16: deck sections v2 change, container targeting v3, .rcmd.

Author text is never lost and never shows where it was not sent:
tags are stored verbatim (hidden text included), export re-emits
them, and at display time only a matching Custom container shows
tagged text. Old v2 files and stored decks parse exactly as before.
"""

from __future__ import annotations

import copy
import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
from PyQt6 import QtWebEngineWidgets  # noqa: F401,E402

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["syntax16"])
    return _QAPP


# ─── Item 1: section syntax ─────────────────────────────────────────────────

BORDERED_NEW = """# Hymn

*Verse 1*
First line.

---

*Chorus*
Sing out loud.

---

Second verse text.
"""

BORDERED_OLD = """# Hymn

*Verse 1
First line.

---

Plain sectionless after valued.
"""


def test_new_section_form_starts_and_ends_with_asterisk():
    from core.slide_parser import parse_slide_txt

    parsed = parse_slide_txt(BORDERED_NEW)
    assert parsed["title"] == "Hymn"
    sections = [(s["section"], s["text"]) for s in parsed["slides"]]
    assert sections[0] == ("Verse 1", "First line.")
    assert sections[1] == ("Chorus", "Sing out loud.")
    assert sections[2] == ("Chorus", "Second verse text.")  # sticky


def test_old_section_form_still_parses():
    from core.slide_parser import parse_slide_txt

    parsed = parse_slide_txt(BORDERED_OLD)
    assert parsed["slides"][0]["section"] == "Verse 1"
    assert parsed["slides"][0]["text"] == "First line."
    assert parsed["slides"][1]["section"] == "Verse 1"  # sticky, no clear


def test_legacy_section_forms_still_parse():
    from core.slide_parser import parse_slide_txt

    raw = "# Song\n\n\n*Verse\nLine one\n\n\n*Chorus*\nLine two\n"
    parsed = parse_slide_txt(raw)
    assert [(s["section"], s["text"]) for s in parsed["slides"]] == [
        ("Verse", "Line one"), ("Chorus", "Line two")]


def test_double_asterisk_line_is_not_a_section():
    from core.slide_parser import parse_slide_txt

    raw = "# Song\n\n**Not a section**\nBody text.\n\n---\n\nNext.\n"
    parsed = parse_slide_txt(raw)
    assert parsed["slides"][0]["section"] is None
    assert parsed["slides"][0]["text"] == "**Not a section**\nBody text."


def test_escaped_asterisk_is_literal_text():
    from core.slide_parser import parse_slide_txt

    raw = "# Song\n\n\\*Chorus* is not a section\nBody.\n"
    parsed = parse_slide_txt(raw)
    assert parsed["slides"][0]["section"] is None
    assert parsed["slides"][0]["text"] == "*Chorus* is not a section\nBody."


def test_section_export_round_trips_both_forms():
    from core.slide_parser import deck_to_txt, parse_slide_txt

    for raw in (BORDERED_NEW, BORDERED_OLD):
        parsed = parse_slide_txt(raw)
        exported = deck_to_txt(parsed["title"], parsed["slides"],
                               parsed.get("format"))
        again = parse_slide_txt(exported)
        assert again["slides"] == parsed["slides"], exported
    # New exports use the new form.
    exported = deck_to_txt("Hymn", parse_slide_txt(BORDERED_OLD)["slides"])
    assert "*Verse 1*" in exported


def test_literal_asterisk_line_round_trips_through_export():
    from core.slide_parser import deck_to_txt, parse_slide_txt

    slides = [{"section": None, "text": "*not a section*\nBody.",
               "marker": False}]
    exported = deck_to_txt("T", slides)
    assert "\\*not a section*" in exported
    assert parse_slide_txt(exported)["slides"] == slides


# ─── Item 2: container targeting (parser shape) ─────────────────────────────

TAGGED = """# Hymn

*Verse 1*
[!Lyrics] First line for lyrics.

Still the same container.
[!Notes] Text for notes.

---

Default only slide.
"""


def test_tagged_slide_splits_default_and_targets():
    from core.slide_parser import parse_slide_txt

    parsed = parse_slide_txt(TAGGED)
    slide = parsed["slides"][0]
    assert slide["section"] == "Verse 1"
    assert slide["text"] == ""
    assert slide["targets"] == {
        "Lyrics": "First line for lyrics.\n\nStill the same container.",
        "Notes": "Text for notes.",
    }
    # Untagged slide keeps the exact v2 dict shape.
    plain = parsed["slides"][1]
    assert plain == {"section": "Verse 1", "text": "Default only slide.",
                     "marker": False}


def test_text_before_first_tag_goes_to_default():
    from core.slide_parser import parse_slide_txt

    raw = "# T\n\nIntro line.\n[!Lyrics] Sung line.\n"
    slide = parse_slide_txt(raw)["slides"][0]
    assert slide["text"] == "Intro line."
    assert slide["targets"] == {"Lyrics": "Sung line."}


def test_same_tag_twice_joins_with_blank_line():
    from core.slide_parser import parse_slide_txt

    raw = "# T\n\n[!Lyrics] One part.\n[!Notes] Aside.\n[!lyrics] Two part.\n"
    slide = parse_slide_txt(raw)["slides"][0]
    assert slide["targets"]["Lyrics"] == "One part.\n\nTwo part."
    assert list(slide["targets"]) == ["Lyrics", "Notes"]


def test_tag_name_is_trimmed_and_run_includes_blank_lines():
    from core.slide_parser import parse_slide_txt

    raw = "# T\n\n[!  Lyrics  ] First.\n\nSecond paragraph.\n"
    slide = parse_slide_txt(raw)["slides"][0]
    assert slide["targets"] == {"Lyrics": "First.\n\nSecond paragraph."}


def test_section_line_ends_a_tag_run():
    from core.slide_parser import parse_slide_txt

    raw = ("# T\n\n[!Lyrics] Sung.\n*Chorus*\nAfter heading default.\n"
           "\n---\n\nNext.\n")
    slide = parse_slide_txt(raw)["slides"][0]
    assert slide["section"] == "Chorus"
    assert slide["targets"] == {"Lyrics": "Sung."}
    assert slide["text"] == "After heading default."


def test_malformed_tags_stay_ordinary_text():
    from core.slide_parser import parse_slide_txt

    raw = ("# T\n\n[!] empty name\n[!unclosed text\n"
           "[plain] no bang\nlead [!Lyrics] not at start\n")
    slide = parse_slide_txt(raw)["slides"][0]
    assert "targets" not in slide
    assert slide["text"] == ("[!] empty name\n[!unclosed text\n"
                             "[plain] no bang\nlead [!Lyrics] not at start")


def test_tagged_deck_round_trips_every_character():
    from core.slide_parser import deck_to_txt, parse_slide_txt

    parsed = parse_slide_txt(TAGGED)
    exported = deck_to_txt(parsed["title"], parsed["slides"],
                           parsed.get("format"))
    assert "[!Lyrics] First line for lyrics." in exported
    assert parse_slide_txt(exported)["slides"] == parsed["slides"]


# ─── Item 2/3: storage, .rcmd import, warnings ──────────────────────────────

def _fresh_db(tmp_path):
    import core.database as db

    old = db.DB_PATH
    db.DB_PATH = str(tmp_path / "app.db")
    db.init_db()
    return old


def test_rcmd_imports_and_stores_hidden_text(tmp_path):
    import core.database as db
    from core.slide_service import import_txt, get_deck

    old = _fresh_db(tmp_path)
    try:
        path = tmp_path / "hymn.rcmd"
        path.write_text(TAGGED, encoding="utf-8")
        decks = import_txt(str(path))
        assert len(decks) == 1
        stored = get_deck(decks[0]["id"])
        slide = stored["slides"][0]
        assert slide["targets"]["Notes"] == "Text for notes."
        # Reload from raw_text keeps every character too.
        from core.slide_parser import parse_slide_txt

        assert parse_slide_txt(stored["raw_text"])["slides"] == stored["slides"]
    finally:
        db.DB_PATH = old


def test_directory_import_accepts_rcmd_and_txt(tmp_path):
    import core.database as db
    from core.slide_service import import_all_txts

    old = _fresh_db(tmp_path)
    try:
        (tmp_path / "a.rcmd").write_text(TAGGED, encoding="utf-8")
        (tmp_path / "b.txt").write_text("# Plain\n\nLine.\n",
                                         encoding="utf-8")
        decks = import_all_txts(str(tmp_path))
        assert len(decks) == 2
    finally:
        db.DB_PATH = old


def _theme_data():
    return {"containers": [
        {"id": "c-lyr", "label": "Lyrics", "type": "custom",
         "slot": "lyrics"},
        {"id": "c-notes", "label": "Notes", "type": "custom",
         "slot": "notes"},
        {"id": "c-verse", "label": "Verse", "type": "verse"},
        {"id": "c-def", "label": "Main", "type": "custom"},
    ]}


def test_import_warning_lists_unmatched_and_non_custom_names(tmp_path):
    import core.database as db
    from core.slide_service import import_txt

    old = _fresh_db(tmp_path)
    try:
        path = tmp_path / "hymn.rcmd"
        path.write_text(TAGGED.replace("[!Notes]", "[!Missing]")
                        .replace("[!Lyrics]", "[!Verse]"),
                        encoding="utf-8")
        decks = import_txt(str(path), theme_data=_theme_data())
        warnings = decks[0]["_target_warnings"]
        assert "Missing" in warnings
        assert "Verse" in warnings
    finally:
        db.DB_PATH = old


# ─── Item 2: payload resolution per output theme ────────────────────────────

def _payload(text, targets, theme_data):
    from core.gateways import build_display_payload

    return build_display_payload(
        text=text, ref="Hymn", content="slide", theme_name="t",
        theme_data=theme_data, targets=targets)


def test_payload_routes_tags_to_matching_custom_slots():
    payload = _payload("", {"Lyrics": "Sung.", "Notes": "Aside."},
                       _theme_data())
    assert payload["slots"]["lyrics"] == "Sung."
    assert payload["slots"]["notes"] == "Aside."
    # Untouched custom containers get an explicit empty slot: the
    # renderer's custom fallback can never move text into them.
    assert payload["slots"]["custom"] == ""
    assert "target_warnings" not in payload


def test_payload_default_text_and_explicit_empties():
    payload = _payload("Intro.", {"Lyrics": "Sung."}, _theme_data())
    assert payload["slots"]["custom"] == "Intro."
    assert payload["slots"]["lyrics"] == "Sung."
    assert payload["slots"]["notes"] == ""


def test_payload_hides_unmatched_and_non_custom_with_warning():
    payload = _payload("", {"Missing": "Hidden.", "Verse": "Nope.",
                            "  lyrics ": "Sung."}, _theme_data())
    assert payload["slots"]["lyrics"] == "Sung."  # case/space-insensitive
    assert payload["target_warnings"] == ["Missing", "Verse"]
    assert "Hidden." not in payload["slots"].values()
    assert "Nope." not in payload["slots"].values()


def test_payload_without_targets_is_exactly_the_old_shape():
    payload = _payload("Plain slide.", None, _theme_data())
    assert payload["slots"] == {"custom": "Plain slide."}
    assert "targets" not in payload
    assert "target_warnings" not in payload


def test_payloads_for_outputs_4_5_6_with_different_themes():
    from core.gateways import build_display_payload

    targets = {"Lyrics": "Sung line."}
    theme4 = _theme_data()  # Lyrics custom container exists
    theme5 = {"containers": [  # different name: nothing matches
        {"id": "c1", "label": "Words", "type": "custom", "slot": "words"}]}
    theme6 = {"containers": [  # name exists but is a verse container
        {"id": "c1", "label": "Lyrics", "type": "verse"}]}
    p4 = build_display_payload(text="", ref="H", content="slide",
                               theme_name="t4", theme_data=theme4,
                               targets=targets)
    p5 = build_display_payload(text="", ref="H", content="slide",
                               theme_name="t5", theme_data=theme5,
                               targets=targets)
    p6 = build_display_payload(text="", ref="H", content="slide",
                               theme_name="t6", theme_data=theme6,
                               targets=targets)
    assert p4["slots"]["lyrics"] == "Sung line."
    assert p5["slots"].get("words", "") == ""
    assert p5["target_warnings"] == ["Lyrics"]
    assert p6["target_warnings"] == ["Lyrics"]
    assert "Sung line." not in p6["slots"].values()


def test_retheme_payload_re_resolves_targets_for_the_new_theme():
    from core.gateways import retheme_payload

    payload = _payload("Intro.", {"Lyrics": "Sung."}, _theme_data())
    other = {"containers": [
        {"id": "c1", "label": "Words", "type": "custom", "slot": "words"}]}
    moved = retheme_payload(payload, {}, "slide", "other", other)
    assert moved["slots"]["custom"] == "Intro."
    assert moved["slots"]["words"] == ""
    assert moved["target_warnings"] == ["Lyrics"]


# ─── Item 4: renderer (two tied custom containers, transitions, autosize) ───

def _renderer_theme():
    from tests.harness.display_page import THEME

    theme = copy.deepcopy(THEME)
    theme["name"] = "syntax16"
    base = {"visible": True, "layer": 1, "opacity": 1,
            "blocks": {"body": {"visible": True, "valign": "top",
                                "gap": 0, "padding": 0},
                       "text": {"visible": True, "size": 40,
                                "color": "#ffffff", "line_height": 1.2,
                                "autosize": True}}}
    c1 = dict(base, id="c1", label="Lyrics", type="custom", slot="lyrics",
              width="400px", height="120px", autosize=True,
              position={"anchor": "top_left", "x": 40, "y": 40})
    c2 = dict(base, id="c2", label="Notes", type="custom", slot="notes",
              width="400px", height="120px", autosize=True,
              position={"anchor": "top_left", "edge": "top", "d": 24,
                        "target": "c1", "targetPoint": "bottom_left",
                        "axis": "y", "x": 40})
    c3 = dict(base, id="c3", label="Main", type="custom", slot="custom",
              width="400px", height="120px",
              position={"anchor": "top_left", "x": 40, "y": 600})
    theme["containers"] = [c1, c2, c3]
    theme["animations"] = {}
    return theme


CDP_DRIVER = r"""
window.__log = [];
window.__errs = [];
window.addEventListener("error", function (e) {
  window.__errs.push(String(e.message) + " @" + e.lineno + ":" + e.colno);
});
window.__wait = function (ms) { return new Promise(r => setTimeout(r, ms)); };
window.__snap2 = function (label) {
  const read = function (cid) {
    const root = document.getElementById("rc-cont-" + cid);
    const el = root && root.querySelector(".verse-text");
    const rr = root ? root.getBoundingClientRect() : null;
    return {
      text: el ? el.textContent : null,
      display: root ? root.style.display : null,
      rect: rr ? [rr.top, rr.height] : null,
      scrollH: el ? el.scrollHeight : null,
      clientH: el ? el.clientHeight : null,
    };
  };
  window.__log.push({label: label, c1: read("c1"), c2: read("c2"),
                     c3: read("c3")});
};
window.__run = async function () {
  try {
    for (const pc of __PAYLOADS__) {
      handlePayload({action: "clear"}, true);
      handlePayload(pc.payload);
      await window.__wait(700);
      window.__snap2(pc.label);
    }
  } catch (e) {
    window.__errs.push("run: " + e + " " + (e.stack || ""));
  }
  window.__log.push({label: "errors", errs: window.__errs});
  const tag = document.createElement("script");
  tag.type = "text/plain";
  tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify(window.__log);
  document.body.appendChild(tag);
};
"""


@pytest.mark.parametrize("renderer", __import__(
    "tests.harness.display_page", fromlist=["RENDERERS"]).RENDERERS)
def test_renderer_targeted_containers_tie_and_autosize(renderer):
    from tests.harness.display_page import CHROME, _drive

    if CHROME is None:
        pytest.skip("no Chrome installed")
    theme = _renderer_theme()
    from core.gateways import build_display_payload

    def payload(label, text, targets):
        return {"label": label, "payload": build_display_payload(
            text=text, ref="Hymn", content="slide", theme_name="syntax16",
            theme_data=theme, deck_title="Hymn", targets=targets)}

    long_lyrics = " ".join(["A very long sung line that must grow the "
                            "box or shrink the type to fit."] * 4)
    payloads = [
        payload("short", "", {"Lyrics": "Short sung line.",
                              "Notes": "A note."}),
        payload("long", "", {"Lyrics": long_lyrics, "Notes": "A note."}),
        payload("plain", "Default text only.", None),
        payload("empty-notes", "", {"Lyrics": "Only lyrics here."}),
    ]
    driver = CDP_DRIVER.replace("__PAYLOADS__", json.dumps(payloads))
    # CHROME harness driver must be async: _drive appends __run() call.
    log = _drive(renderer, theme=theme, driver=driver, budget_ms=30000)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]

    short = log["short"]
    assert short["c1"]["text"] == "Short sung line."
    assert short["c2"]["text"] == "A note."
    assert (short["c3"]["text"] or "") == ""
    gap_short = short["c2"]["rect"][0] - (short["c1"]["rect"][0]
                                          + short["c1"]["rect"][1])

    long_ = log["long"]
    assert long_["c1"]["text"] == long_lyrics
    assert long_["c2"]["text"] == "A note."
    gap_long = long_["c2"]["rect"][0] - (long_["c1"]["rect"][0]
                                         + long_["c1"]["rect"][1])
    # The tie gap is the stored 24 px at both sizes (autosize growth
    # moves the tied container, never the gap), and nothing clips.
    assert gap_long == pytest.approx(gap_short, abs=3)
    assert long_["c1"]["scrollH"] <= long_["c1"]["clientH"] + 2

    plain = log["plain"]
    assert plain["c3"]["text"] == "Default text only."
    assert plain["c1"]["text"] in ("", "Default text only.")
    # Legacy fallback documented in the audit: an untagged slide fills
    # the default slot only; named containers without their slot text
    # fall back to it in the renderer. Tagged payloads never do this
    # because their slots are resolved explicitly.
    empty = log["empty-notes"]
    assert empty["c1"]["text"] == "Only lyrics here."
    assert (empty["c2"]["text"] or "") == ""
