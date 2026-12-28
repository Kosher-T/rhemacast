"""AN8/AN9: with every animation off, nothing may play.

Regression guard for the reported bug: a slide displayed motion (the
border drawing itself) while every phase slot showed None, because a
stored ``border.draw`` property track on the verse container played on
its phase independently of the slots. AN9 converted that track into
the Border element's Entry slot (border_draw_in), so None on that row
now really means off; the panel note still surfaces it from Text. A verified all-off theme (painting
border included, no tracks, no container slots) must stay still on
every real display trigger in both renderer copies, and the panel must
surface other-element animation data so "off" can be verified in one
place. See docs/AN8_no_motion_regression.md.
"""

from __future__ import annotations

import copy
import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication, QPushButton  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
from PyQt6 import QtWebEngineWidgets  # noqa: F401,E402

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication([])
    return _QAPP


def _settle(qapp, rounds: int = 4) -> None:
    for _ in range(rounds):
        qapp.processEvents()


def _anim_none() -> dict:
    return {"entry": None, "sustain": None, "out": None,
            "transition": {"in": None, "out": None}}


def _container(cid, label, layer):
    return {
        "id": cid, "label": label, "type": "verse", "visible": True,
        "layer": layer, "width": "100%", "height": "120px",
        "position": {"anchor": "center"}, "opacity": 1,
        "border": "2px solid #ffffff",
        "blocks": {"text": {"visible": True, "size": 48,
                            "color": "#ffffff",
                            "animation": _anim_none()}},
        "animation": _anim_none(),
    }


def _all_off_theme(motion=None) -> dict:
    return {
        "schema_version": 2, "name": "an8_all_off", "kind": "scripture",
        "canvas": {"width": 1920, "height": 1080, "fit": "contain",
                   "background": "transparent"},
        "containers": [
            _container("verse", "Verse", 3),
            _container("reference", "Reference", 2),
            _container("translation", "Translation", 1),
        ],
        "animations": {},
        "motion": motion or {
            "in_out": "sequential", "transition": "sequential",
            "overlap_in_offset_ms": 200, "sustain_when_cloaked": "pause",
            "deck_steps": "out_in"},
    }


def _track_theme() -> dict:
    theme = _all_off_theme()
    theme["containers"][0]["animation"]["properties"] = {
        "border.draw": {"phase": "entry", "duration_ms": 1000,
                        "easing": "ease-out", "direction": "clockwise",
                        "from": 0, "to": 1}}
    return theme


def _container_slot_theme() -> dict:
    theme = _all_off_theme()
    theme["containers"][0]["animation"]["entry"] = {
        "type": "fade_in", "duration_ms": 600}
    return theme


def _animation_values(theme: dict) -> list:
    """Every non-off animation value anywhere in a theme dict."""
    hits = []

    def walk(node, path=""):
        if isinstance(node, dict):
            for key, value in node.items():
                p = f"{path}.{key}" if path else key
                if key in ("entry", "sustain", "out", "in", "properties",
                           "split") and value not in (None, "", "none", {}):
                    if not (key == "in" and value is None):
                        hits.append((p, value))
                walk(value, p)
        elif isinstance(node, list):
            for i, value in enumerate(node):
                walk(value, f"{path}[{i}]")

    walk(theme)
    return hits


def _resolved(theme: dict) -> dict:
    from core.theme_schema import normalize_theme

    out, _report = normalize_theme(copy.deepcopy(theme), name="an8")
    return out


# ─── data guards: fresh, converted and round-tripped themes stay off ───────

def test_a_fresh_container_carries_no_animation():
    from ui.widgets.theme_designer.document import ThemeDocument

    document = ThemeDocument(_all_off_theme())
    new_id = document.add_container("Freshy", source=None)
    assert new_id
    fresh = [c for c in document.snapshot()["containers"]
             if c.get("id") == new_id][0]
    assert not fresh.get("animation")
    assert _animation_values(_resolved(document.snapshot())) == []


def test_converted_and_round_tripped_off_themes_stay_off(qapp):
    from core.theme_schema import inline_animation_references
    from ui.widgets.theme_designer.animation_panel import AnimationPanel

    # Legacy shapes for "off": missing keys, empty dicts, "none" strings.
    legacy = _all_off_theme()
    for container in legacy["containers"]:
        del container["animation"]
        container["blocks"]["text"]["animation"] = {
            "entry": "none", "sustain": "", "transition": {"in": "none"}}
    converted, _count = inline_animation_references(copy.deepcopy(legacy))
    assert _animation_values(_resolved(converted)) == []

    # Panel round-trip of the verified all-off theme writes nothing in.
    panel = AnimationPanel()
    panel.load_theme(_all_off_theme())
    qapp.processEvents()
    try:
        assert _animation_values(panel.theme()) == []
    finally:
        panel.close()
        panel.deleteLater()
        qapp.processEvents()


# ─── panel surfacing: other-element data is visible from either element ────

def _shown_panel(qapp, theme):
    from ui.widgets.theme_designer.animation_panel import AnimationPanel

    host = panel_host = None
    from PyQt6.QtWidgets import QWidget

    host = QWidget()
    panel = AnimationPanel()
    panel._test_host = host
    panel.setParent(host)
    panel.load_theme(theme)
    panel.resize(420, 1000)
    host.resize(900, 1000)
    host.show()
    qapp.processEvents()
    return panel


def _close_panel(qapp, panel) -> None:
    window = panel.window()
    panel.close()
    panel.deleteLater()
    if window is not None and window is not panel:
        window.close()
        window.deleteLater()
    _settle(qapp)


def _click_chip(qapp, panel, value):
    chip = next(c for c in panel.element_chips()._chips
                if c.option().value == value)
    QTest.mouseClick(chip, Qt.MouseButton.LeftButton,
                     pos=chip.rect().center())
    _settle(qapp)


def test_the_panel_surfaces_a_border_track_while_text_is_selected(qapp):
    panel = _shown_panel(qapp, _track_theme())
    try:
        assert panel.element() == "text"
        assert panel.card("entry").value() == "none"
        # The track that will play on entry is named from the Text side.
        assert panel._other_note.isVisible(), panel._other_note.text()
        assert "Border" in panel._other_note.text()
        assert "Entry" in panel._other_note.text()

        _click_chip(qapp, panel, "border")
        assert not panel._other_note.isVisible()
        # Entry shows the border_draw_in definition the stored track
        # converted to on load, with its parameters carried over.
        entry = panel.card("entry").value()
        assert isinstance(entry, dict) and entry["type"] == "border_draw_in", entry

        # Turning that phase off (real switch click) clears the note.
        card = panel.card("entry")
        QTest.mouseClick(card.switch, Qt.MouseButton.LeftButton,
                         pos=card.switch.rect().center())
        _settle(qapp)
        _click_chip(qapp, panel, "text")
        assert not panel._other_note.isVisible()
    finally:
        _close_panel(qapp, panel)


def test_the_panel_surfaces_a_border_slot_while_text_is_selected(qapp):
    panel = _shown_panel(qapp, _container_slot_theme())
    try:
        assert panel._other_note.isVisible(), panel._other_note.text()
        assert "Border" in panel._other_note.text()
        assert "Entry" in panel._other_note.text()
    finally:
        _close_panel(qapp, panel)


def test_an_all_off_theme_shows_no_other_element_note(qapp):
    panel = _shown_panel(qapp, _all_off_theme())
    try:
        assert not panel._other_note.isVisible()
        _click_chip(qapp, panel, "border")
        assert not panel._other_note.isVisible()
    finally:
        _close_panel(qapp, panel)


# ─── runtime guard: every trigger, both renderers, zero motion ─────────────

TRIGGER_DRIVER = r"""
window.__log = [];
window.__errs = [];
window.addEventListener("error", function (e) {
  window.__errs.push(String(e.message) + " @" + e.lineno + ":" + e.colno);
});
window.__animateCalls = [];
function _wrapAnimate(proto) {
  if (!proto || !proto.animate) return;
  const orig = proto.animate;
  proto.animate = function (frames, opts) {
    const anim = orig.call(this, frames, opts);
    window.__animateCalls.push({duration: opts && opts.duration,
                                iterations: opts && opts.iterations});
    return anim;
  };
}
_wrapAnimate(Element.prototype);
if (window.SVGElement && SVGElement.prototype !== Element.prototype) {
  _wrapAnimate(SVGElement.prototype);
}
window.__wait = function (ms) { return new Promise(r => setTimeout(r, ms)); };
window.__trigger = async function (label, fn, ms) {
  const callStart = window.__animateCalls.length;
  fn();
  let maxAnims = document.getAnimations().length;
  const t0 = performance.now();
  while (performance.now() - t0 < (ms || 650)) {
    maxAnims = Math.max(maxAnims, document.getAnimations().length);
    await window.__wait(25);
  }
  window.__log.push({label: label, maxAnims: maxAnims,
                     calls: window.__animateCalls.length - callStart});
};
window.__run = async function () {
  try {
    const A = window.__themeA, B = window.__themeB;
    const disp = function (theme, p) {
      handlePayload(Object.assign(
        {action: "display", theme_data: theme,
         content_types: window.__contentTypes}, p || {}));
    };
    const verse = function (text, ref) {
      return {kind: "scripture", text: text, reference: ref,
              translation: "KJV"};
    };
    await window.__trigger("scripture-first", function () {
      disp(A, verse("Jesus wept.", "John 11:35"));
    });
    await window.__trigger("scripture-change", function () {
      disp(A, verse("The Lord is my shepherd.", "Psalm 23:1"));
    });
    await window.__trigger("theme-switch", function () {
      disp(B, verse("In the beginning God created.", "Gen 1:1"));
    });
    await window.__trigger("deck-first", function () {
      disp(A, {kind: "freeform", text: "Deck slide one", deck_id: 7});
    });
    await window.__trigger("deck-next-same", function () {
      disp(A, {kind: "freeform", text: "Deck slide two", deck_id: 7});
    });
    await window.__trigger("deck-next-other", function () {
      disp(A, {kind: "freeform", text: "Deck slide three", deck_id: 8});
    });
    await window.__trigger("out-toggle", function () {
      handlePayload({action: "out"});
    });
    await window.__trigger("in-toggle", function () {
      handlePayload({action: "in"});
    });
    await window.__trigger("cloak", function () {
      handlePayload({action: "cloak"});
    }, 400);
    await window.__trigger("uncloak", function () {
      handlePayload({action: "uncloak", reveal: true});
    });
    await window.__trigger("clear", function () {
      handlePayload({action: "clear"});
    }, 400);
    await window.__trigger("after-clear", function () {
      disp(A, verse("Jesus wept.", "John 11:35"));
    });
  } catch (e) {
    window.__errs.push("run: " + e + " " + (e && e.stack));
  }
  window.__log.push({label: "errors", errs: window.__errs});
  const tag = document.createElement("script");
  tag.type = "text/plain";
  tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify(window.__log);
  document.body.appendChild(tag);
};
"""

_TRIGGERS = ("scripture-first", "scripture-change", "theme-switch",
             "deck-first", "deck-next-same", "deck-next-other",
             "out-toggle", "in-toggle", "cloak", "uncloak", "clear",
             "after-clear")


def _trigger_log(renderer, theme_a, theme_b):
    import json

    from core import content_types
    from tests.harness.display_page import _drive

    driver = ("window.__contentTypes = "
              + json.dumps(content_types.renderer_registry()) + ";\n"
              "window.__themeA = " + json.dumps(theme_a) + ";\n"
              "window.__themeB = " + json.dumps(theme_b) + ";\n"
              + TRIGGER_DRIVER)
    return _drive(renderer, theme=theme_a, driver=driver, budget_ms=40000)


def _overlap_all_off() -> dict:
    return _all_off_theme({
        "in_out": "overlap", "transition": "overlap",
        "overlap_in_offset_ms": 200, "sustain_when_cloaked": "run",
        "deck_steps": "instant"})


@pytest.mark.parametrize(
    "renderer",
    __import__("tests.harness.display_page", fromlist=["RENDERERS"]).RENDERERS)
def test_an_all_off_theme_never_moves_on_any_trigger(renderer):
    from tests.harness.display_page import CHROME

    if CHROME is None:
        pytest.skip("no Chrome installed")
    log = _trigger_log(renderer, _resolved(_all_off_theme()),
                       _resolved(_overlap_all_off()))
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    for label in _TRIGGERS:
        entry = log[label]
        assert entry["maxAnims"] == 0, (label, entry)
        assert entry["calls"] == 0, (label, entry)


@pytest.mark.parametrize(
    "renderer",
    __import__("tests.harness.display_page", fromlist=["RENDERERS"]).RENDERERS)
def test_the_same_checks_detect_a_lone_border_track(renderer):
    """Positive control: the guard above can see this class of motion."""
    from tests.harness.display_page import CHROME

    if CHROME is None:
        pytest.skip("no Chrome installed")
    log = _trigger_log(renderer, _resolved(_track_theme()),
                       _resolved(_all_off_theme()))
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    assert log["scripture-first"]["maxAnims"] >= 1, log["scripture-first"]


# ─── the real Display tab path: payload in, still page out ─────────────────

def test_a_tab_payload_for_an_all_off_theme_is_still(qapp, monkeypatch):
    from core import content_types
    from tests.display_push_paths import (
        install_capture, make_state, presentation_tab, verse_data)
    from tests.harness.display_page import CHROME, _drive

    resolved = _resolved(_all_off_theme())
    monkeypatch.setattr(
        "core.theme_loader.resolve_theme",
        lambda name, fallback=None, kind=None: (name, copy.deepcopy(resolved)))

    state = make_state()
    capture = install_capture(monkeypatch, state)
    tab = presentation_tab(state)
    tab._on_display_verse(verse_data(text="Jesus wept."))
    wire = capture.last_wire_payload
    assert _animation_values(wire["theme_data"]) == []

    if CHROME is None:
        pytest.skip("no Chrome installed")
    driver = ("window.__contentTypes = "
              + json.dumps(content_types.renderer_registry()) + ";\n"
              + TRIGGER_DRIVER)
    # Drive the captured wire payload itself (text swapped for the change).
    driver = ("window.__themeA = " + json.dumps(wire["theme_data"]) + ";\n"
              "window.__themeB = " + json.dumps(wire["theme_data"]) + ";\n"
              + driver)
    log = _drive("display/display.js", theme=wire["theme_data"],
                 driver=driver, budget_ms=40000)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    for label in _TRIGGERS:
        assert log[label]["maxAnims"] == 0, (label, log[label])
        assert log[label]["calls"] == 0, (label, log[label])

# ─── AN13: the same all-off proof under slide animation scope ──────────────

def _slide_all_off_theme(motion=None) -> dict:
    theme = _all_off_theme(motion)
    theme["schema_version"] = 3
    theme["animation_scope"] = "slide"
    theme["slide_animation"] = {
        "entry": None, "sustain": None, "out": None,
        "transition": {"in": None, "out": None},
    }
    return theme


@pytest.mark.parametrize(
    "renderer",
    __import__("tests.harness.display_page", fromlist=["RENDERERS"]).RENDERERS)
def test_an_all_off_slide_theme_never_moves_on_any_trigger(renderer):
    from tests.harness.display_page import CHROME

    if CHROME is None:
        pytest.skip("no Chrome installed")
    log = _trigger_log(renderer, _resolved(_slide_all_off_theme()),
                       _resolved(_slide_all_off_theme({
                           "in_out": "overlap", "transition": "overlap",
                           "overlap_in_offset_ms": 200,
                           "sustain_when_cloaked": "run",
                           "deck_steps": "instant"})))
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    for label in _TRIGGERS:
        entry = log[label]
        assert entry["maxAnims"] == 0, (label, entry)
        assert entry["calls"] == 0, (label, entry)
