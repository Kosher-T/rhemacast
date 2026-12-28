"""AN13: slide-wide animation scope, live wiring.

Covers the parser eligibility flag, theme schema v3 migration and mutual
exclusivity, the renderer's slide target and phase triggers, Cloak and
None-means-off guards under slide scope, and the Designer scope toggle.
"""
from __future__ import annotations

import copy
import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

from core import animation_definitions  # noqa: E402


# ─── item 1: parser eligibility flag ───────────────────────────────────────

def _definition(**extra):
    raw = {
        "format": 1, "id": "probe_slide", "label": "Probe",
        "help": "Probe.", "role": "in", "elements": ["text"],
        "unit": "whole", "params": {"duration_ms": {"default": 300}},
        "tracks": [{"at": 0, "opacity": 0}, {"at": 100, "opacity": "base"}],
    }
    raw.update(extra)
    return raw


def test_user_definition_defaults_to_not_slide_eligible():
    parsed, issues = animation_definitions.parse_definition(_definition())
    assert issues == []
    assert parsed.slide_eligible is False
    assert parsed.motion_data()["slide_eligible"] is False
    assert parsed.stored_data()["slide_eligible"] is False


def test_user_definition_can_opt_into_slide_eligibility():
    parsed, issues = animation_definitions.parse_definition(
        _definition(slide_eligible=True))
    assert issues == []
    assert parsed.slide_eligible is True
    assert parsed.motion_data()["slide_eligible"] is True


def test_slide_eligibility_must_be_a_bool():
    _parsed, issues = animation_definitions.parse_definition(
        _definition(slide_eligible="yes"))
    assert any("slide_eligible" in str(issue) for issue in issues), issues


def test_slide_eligible_definition_must_use_whole_unit():
    raw = _definition(scope="slide", elements=[], slide_eligible=True,
                      unit={"param": "reveal",
                            "map": {"char": "letter"}})
    _parsed, issues = animation_definitions.parse_definition(raw)
    assert any("whole" in str(issue) for issue in issues), issues


def test_builtin_slide_eligibility_classification():
    definitions = animation_definitions.definitions()
    eligible = {name for name, definition in definitions.items()
                if definition.slide_eligible}
    assert eligible == {"fade_in", "fade_out", "scale_up", "scale_down"}
    # Reveal and border/primitive definitions are not slide eligible.
    assert "typewriter" not in eligible
    assert "custom" not in eligible
    assert "border_draw_in" not in eligible
    assert "border_draw_out" not in eligible


# ─── item 1: schema version 3, migration and validation ────────────────────

def _base_theme(**extra):
    theme = {
        "schema_version": 2, "name": "an13_probe", "kind": "scripture",
        "canvas": {"width": 1920, "height": 1080,
                   "background": "transparent"},
        "containers": [{
            "id": "verse", "type": "verse", "visible": True, "layer": 1,
            "width": "100%", "height": "120px",
            "position": {"anchor": "center"}, "opacity": 1,
            "border": "2px solid #ffffff",
            "blocks": {"text": {
                "visible": True, "size": 48, "color": "#ffffff",
                "animation": {"entry": {"type": "fade_in",
                                        "duration_ms": 400}}}},
        }],
        "animations": {},
    }
    theme.update(extra)
    return theme


def test_schema_version_is_three():
    from core.theme_schema import SCHEMA_VERSION
    assert SCHEMA_VERSION == 3


def test_v2_theme_migrates_additively_to_v3_container_scope():
    from core.theme_migrate import migrate_v2_to_v3
    from core.theme_schema import normalize_theme

    raw = _base_theme()
    migrated = migrate_v2_to_v3(copy.deepcopy(raw))
    assert migrated["schema_version"] == 3
    assert migrated["animation_scope"] == "container"
    assert "slide_animation" not in migrated
    assert migrated["containers"] == raw["containers"]

    resolved, report = normalize_theme(copy.deepcopy(raw))
    assert report.errors == []
    assert resolved["schema_version"] == 3
    assert resolved["animation_scope"] == "container"
    assert "slide_animation" not in resolved
    # Existing per-container slot keeps its exact meaning.
    slot = resolved["containers"][0]["blocks"]["text"]["animation"]["entry"]
    assert slot["type"] == "fade_in"
    assert slot["duration_ms"] == 400


def test_theme_fixtures_resolve_with_container_scope_and_same_container_data():
    from pathlib import Path
    from core.theme_schema import normalize_theme

    root = Path(__file__).resolve().parents[1]
    # Fixtures that already resolve cleanly under the current schema; the
    # older multi-block fixtures carry pre-existing errors recorded in
    # docs/TEST_DEBT.md and are not part of this parity check.
    paths = [
        root / "windows_update/themes/freeform/slides.json",
        root / "docs/theme_schema_examples/song_slides.json",
        root / "themes/template.json",
    ]
    assert all(path.exists() for path in paths), paths
    for path in paths:
        raw = json.loads(path.read_text(encoding="utf-8"))
        resolved, report = normalize_theme(copy.deepcopy(raw), name=path.stem)
        assert report.errors == [], (path, report.errors)
        assert resolved["schema_version"] == 3, path
        assert resolved["animation_scope"] == "container", path
        assert "slide_animation" not in resolved, path
        if raw.get("schema_version") == 2:
            # The additive v2 -> v3 migration changes nothing except the
            # version and the scope default: explicit-v3 input resolves to
            # the exact same theme.
            explicit = copy.deepcopy(raw)
            explicit["schema_version"] = 3
            explicit["animation_scope"] = "container"
            again, _ = normalize_theme(explicit, name=path.stem)
            assert resolved == again, path


def test_v1_shipped_theme_fixture_migrates_to_v3_container_scope():
    from pathlib import Path
    from core.theme_schema import normalize_theme

    root = Path(__file__).resolve().parents[1]
    fixtures = json.loads(
        (root / "tests/fixtures/v1_shipped_themes.json").read_text(
            encoding="utf-8"))
    assert fixtures
    for name, raw in fixtures.items():
        if name != "slides":
            # The other shipped v1 fixtures hit a pre-existing multi-block
            # rejection recorded in docs/TEST_DEBT.md.
            continue
        resolved, report = normalize_theme(copy.deepcopy(raw), name=name)
        assert report.errors == [], (name, report.errors)
        assert resolved["schema_version"] == 3, name
        assert resolved["animation_scope"] == "container", name
        assert "slide_animation" not in resolved, name

def test_slide_scope_rejects_per_container_animation_data():
    from core.theme_schema import normalize_theme

    raw = _base_theme(animation_scope="slide", slide_animation={
        "entry": {"type": "fade_in", "duration_ms": 300}})
    resolved, report = normalize_theme(copy.deepcopy(raw))
    assert any("slide-scope theme cannot also carry" in error
               for error in report.errors), report.errors
    assert resolved["name"] == "SAFE_THEME"


def test_slide_scope_rejects_block_animation_data():
    from core.theme_schema import normalize_theme

    raw = _base_theme(animation_scope="slide", slide_animation={})
    # Container data already in _base_theme is on blocks.text.animation.
    resolved, report = normalize_theme(copy.deepcopy(raw))
    assert report.errors
    assert resolved["name"] == "SAFE_THEME"


def test_container_scope_rejects_slide_animation_data():
    from core.theme_schema import normalize_theme

    raw = _base_theme(slide_animation={
        "entry": {"type": "fade_in", "duration_ms": 300}})
    resolved, report = normalize_theme(copy.deepcopy(raw))
    assert any("only allowed when animation_scope is slide" in error
               for error in report.errors), report.errors
    assert resolved["name"] == "SAFE_THEME"


def test_slide_animation_accepts_eligible_whole_slide_definition():
    from core.theme_schema import normalize_theme

    raw = _base_theme(animation_scope="slide", containers=[{
        "id": "verse", "type": "verse", "visible": True, "layer": 1,
        "width": "100%", "height": "120px",
        "position": {"anchor": "center"}, "opacity": 1,
        "border": "2px solid #ffffff",
        "blocks": {"text": {"visible": True, "size": 48,
                            "color": "#ffffff"}},
    }], slide_animation={
        "entry": {"type": "fade_in", "duration_ms": 300},
        "transition": {"out": {"type": "fade_out", "duration_ms": 200},
                       "in": {"type": "fade_in", "duration_ms": 200}},
        "out": {"type": "scale_down", "duration_ms": 250},
    })
    resolved, report = normalize_theme(copy.deepcopy(raw))
    assert report.errors == [], report.errors
    assert resolved["animation_scope"] == "slide"
    slide = resolved["slide_animation"]
    assert slide["entry"]["type"] == "fade_in"
    assert slide["transition"]["out"]["type"] == "fade_out"
    assert slide["out"]["type"] == "scale_down"


def test_slide_animation_rejects_non_slide_eligible_definition():
    from core.theme_schema import normalize_theme

    raw = _base_theme(animation_scope="slide", containers=[{
        "id": "verse", "type": "verse", "visible": True, "layer": 1,
        "width": "100%", "height": "120px",
        "position": {"anchor": "center"}, "opacity": 1,
        "border": "2px solid #ffffff",
        "blocks": {"text": {"visible": True, "size": 48,
                            "color": "#ffffff"}},
    }], slide_animation={
        "entry": {"type": "typewriter", "duration_ms": 300}})
    resolved, report = normalize_theme(copy.deepcopy(raw))
    assert any("not slide eligible" in error for error in report.errors), \
        report.errors
    assert resolved["name"] == "SAFE_THEME"


def test_slide_slot_unit_check_rejects_non_whole_unit():
    from core.theme_schema import _check_slide_animation, ThemeReport

    report = ThemeReport()
    theme = {
        "animation_scope": "slide",
        "slide_animation": {"entry": {
            "type": "mine", "definition": {
                "id": "mine", "slide_eligible": True, "unit": "line"}}},
    }
    assert _check_slide_animation(theme, report) is False
    assert any("whole" in error for error in report.errors), report.errors


# ─── item 2: renderer slide wiring ─────────────────────────────────────────

def _slide_definition():
    parsed, issues = animation_definitions.parse_definition({
        "format": 1, "id": "mine_breathe", "label": "Breathe",
        "help": "Breathe.", "role": "sustain", "scope": "slide",
        "slide_eligible": True, "elements": [], "unit": "whole",
        "params": {"duration_ms": {"default": 90}},
        "tracks": [{"at": 0, "scale": 1}, {"at": 100, "scale": 1.02}],
    })
    assert issues == []
    return parsed.stored_data()


def _slide_theme(with_sustain=True, slot_duration=1000):
    theme = {
        "schema_version": 3, "name": "an13_slide", "animation_scope": "slide",
        "canvas": {"width": 1920, "height": 1080,
                   "background": "transparent"},
        "containers": [{
            "id": "verse", "type": "verse", "visible": True, "layer": 1,
            "width": "100%", "height": "100%",
            "position": {"anchor": "center"}, "opacity": 1,
            "blocks": {"body": {"visible": True, "valign": "center",
                                "gap": 12, "padding": 0},
                       "text": {"visible": True, "size": 64,
                                "color": "#ffffff", "line_height": 1.2,
                                "text_align": "center"}},
        }],
        "slide_animation": {
            "entry": {"type": "fade_in", "duration_ms": 120,
                      "easing": "linear"},
            "transition": {
                "out": {"type": "fade_out", "duration_ms": 140,
                        "easing": "linear"},
                "in": {"type": "fade_in", "duration_ms": 180,
                       "easing": "linear"}},
            "out": {"type": "fade_out", "duration_ms": 220,
                    "easing": "linear"},
        },
        "motion": {"in_out": "sequential", "transition": "sequential",
                   "overlap_in_offset_ms": 200,
                   "sustain_when_cloaked": "pause", "deck_steps": "out_in"},
    }
    if with_sustain:
        theme["slide_animation"]["sustain"] = {
            "type": "mine_breathe", "duration_ms": 90, "easing": "linear",
            "definition": _slide_definition()}
    return theme


def _content_types_prefix():
    from core import content_types
    return ("window.__contentTypes = "
            + json.dumps(content_types.renderer_registry()) + ";\n")


SLIDE_WIRING_DRIVER = r"""
window.__log = [];
window.__errs = [];
window.addEventListener("error", function (e) {
  window.__errs.push(String(e.message) + " @" + e.lineno);
});
window.__calls = [];
const __origAnimate = Element.prototype.animate;
Element.prototype.animate = function (frames, opts) {
  window.__calls.push({
    id: this.id || "", tag: this.tagName,
    duration: opts && opts.duration,
    iterations: (opts && opts.iterations === Infinity) ? "inf"
        : (opts && opts.iterations)
  });
  return __origAnimate.call(this, frames, opts);
};
window.__wait = function (ms) { return new Promise(r => setTimeout(r, ms)); };
window.__mark = function (label) {
  window.__log.push({label: label, calls: window.__calls.slice()});
  window.__calls.length = 0;
};
window.__run = async function () {
  try {
    const theme = window.__theme;
    const stage = document.getElementById("stage");
    const disp = function (text, extra) {
      handlePayload(Object.assign({
        action: "display", content_types: window.__contentTypes,
        theme_data: theme, text: text, reference: "1:1",
        translation: "KJV"}, extra || {}));
    };
    // Entry, Sustain, Exit, entry replay.
    disp("Jesus wept.", {kind: "scripture"});
    window.__mark("entry");
    window.__log.push({label: "entry-stage-anims",
                       n: stage.getAnimations().length});
    await window.__wait(320);
    window.__mark("sustain");
    window.__log.push({label: "sustain-stage-anims",
                       n: stage.getAnimations().length});
    handlePayload({action: "out"});
    window.__mark("out");
    await window.__wait(300);
    handlePayload({action: "in"});
    window.__mark("in");
    await window.__wait(320);

    // Same-deck step: Transition out then Transition in, in order.
    handlePayload({action: "clear"}, true);
    window.__calls.length = 0;
    disp("Deck one", {kind: "freeform", deck_id: 7});
    await window.__wait(320);
    window.__calls.length = 0;
    disp("Deck two", {kind: "freeform", deck_id: 7});
    window.__mark("deck-start");
    await window.__wait(100);
    window.__mark("deck-mid");
    await window.__wait(400);
    window.__mark("deck-done");
    window.__log.push({label: "errors", errs: window.__errs});
  } catch (e) {
    window.__errs.push("run: " + e + " " + (e && e.stack));
    window.__log.push({label: "errors", errs: window.__errs});
  }
  const tag = document.createElement("script");
  tag.type = "text/plain";
  tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify(window.__log);
  document.body.appendChild(tag);
};
"""


def _drive_driver(renderer, theme, driver, budget_ms=15000):
    from tests.harness.display_page import _drive
    full = _content_types_prefix() + driver
    return _drive(renderer, theme=theme, driver=full, budget_ms=budget_ms)


@pytest.mark.parametrize("renderer", [
    "display/display.js", "ui/widgets/display_view.py"])
def test_slide_scope_wires_entry_sustain_transition_exit_to_stage(renderer):
    from tests.harness.display_page import CHROME
    if CHROME is None:
        pytest.skip("no Chrome installed")
    log = _drive_driver(renderer, _slide_theme(), SLIDE_WIRING_DRIVER)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]

    def stage_calls(label):
        return [c for c in log[label]["calls"] if c["id"] == "stage"]

    entry = stage_calls("entry")
    assert any(c["duration"] == 120 and c["iterations"] != float("inf")
               for c in entry), entry
    # No container target is animated under slide scope.
    assert all(c["id"] == "stage" for c in log["entry"]["calls"]), \
        log["entry"]["calls"]

    sustain = stage_calls("sustain")
    assert any(c["iterations"] == "inf" and c["duration"] == 90
               for c in sustain), sustain
    assert log["sustain-stage-anims"]["n"] >= 1

    out = stage_calls("out")
    assert any(c["duration"] == 220 for c in out), out
    replay = stage_calls("in")
    assert any(c["duration"] == 120 for c in replay), replay

    # Deck step: Transition out (140) then Transition in (180), both on stage.
    deck = [c for label in ("deck-start", "deck-mid", "deck-done")
            for c in log[label]["calls"] if c["id"] == "stage"]
    durations = [c["duration"] for c in deck]
    assert 140 in durations and 180 in durations, durations
    assert durations.index(140) < durations.index(180), durations


GUARD_DRIVER = r"""
window.__log = [];
window.__errs = [];
window.addEventListener("error", function (e) {
  window.__errs.push(String(e.message) + " @" + e.lineno);
});
window.__slideTargetCalls = 0;
const __origSlide = window._slideTarget;
window._slideTarget = function () {
  window.__slideTargetCalls++;
  return __origSlide.apply(this, arguments);
};
window.__wait = function (ms) { return new Promise(r => setTimeout(r, ms)); };
window.__run = async function () {
  try {
    const theme = window.__theme;
    window.__log.push({label: "slide-targets",
                       n: _animationTargets(theme).filter(
                         t => t.kind === "slide").length});
    handlePayload({action: "display", kind: "scripture",
                   content_types: window.__contentTypes, theme_data: theme,
                   text: "Jesus wept.", reference: "John 11:35",
                   translation: "KJV"});
    const stage = document.getElementById("stage");
    window.__log.push({label: "stage-anims",
                       n: stage.getAnimations().length});
    await window.__wait(250);
    window.__log.push({label: "slide-target-calls",
                       n: window.__slideTargetCalls});
    window.__log.push({label: "errors", errs: window.__errs});
  } catch (e) {
    window.__errs.push("run: " + e + " " + (e && e.stack));
    window.__log.push({label: "errors", errs: window.__errs});
  }
  const tag = document.createElement("script");
  tag.type = "text/plain";
  tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify(window.__log);
  document.body.appendChild(tag);
};
"""


def _container_theme_with_stray_slide_data():
    theme = _slide_theme(with_sustain=False)
    theme["animation_scope"] = "container"
    # A stray slide block is ignored because the theme declared container
    # scope. This is the guard the schema normally rejects at load.
    theme["containers"][0]["blocks"]["text"]["animation"] = {
        "entry": {"type": "fade_in", "duration_ms": 120,
                  "easing": "linear"}}
    return theme


@pytest.mark.parametrize("renderer", [
    "display/display.js", "ui/widgets/display_view.py"])
def test_container_scope_never_touches_slide_wide_code_path(renderer):
    from tests.harness.display_page import CHROME
    if CHROME is None:
        pytest.skip("no Chrome installed")
    log = _drive_driver(
        renderer, _container_theme_with_stray_slide_data(), GUARD_DRIVER)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    assert log["slide-targets"]["n"] == 0
    assert log["stage-anims"]["n"] == 0
    assert log["slide-target-calls"]["n"] == 0, log["slide-target-calls"]


CLOAK_DRIVER = r"""
window.__log = [];
window.__errs = [];
window.addEventListener("error", function (e) {
  window.__errs.push(String(e.message) + " @" + e.lineno);
});
window.__wait = function (ms) { return new Promise(r => setTimeout(r, ms)); };
window.__run = async function () {
  try {
    const theme = window.__theme;
    handlePayload({action: "display", kind: "scripture",
                   content_types: window.__contentTypes, theme_data: theme,
                   text: "Jesus wept.", reference: "John 11:35",
                   translation: "KJV"});
    const stage = document.getElementById("stage");
    await window.__wait(50);
    const before = stage.getAnimations().length;
    handlePayload({action: "cloak"});
    await window.__wait(20);
    const afterCloak = stage.getAnimations().length;
    await window.__wait(200);
    const later = stage.getAnimations().length;
    window.__log.push({label: "cloak", before: before,
                       afterCloak: afterCloak, later: later,
                       visibility: stage.style.visibility,
                       state: window.__rcMotionState.state});
    // Uncloak and confirm no slide entry starts behind the cloak.
    handlePayload({action: "uncloak", reveal: true});
    await window.__wait(50);
    window.__log.push({label: "uncloak",
                       anims: stage.getAnimations().length,
                       state: window.__rcMotionState.state});
    window.__log.push({label: "errors", errs: window.__errs});
  } catch (e) {
    window.__errs.push("run: " + e + " " + (e && e.stack));
    window.__log.push({label: "errors", errs: window.__errs});
  }
  const tag = document.createElement("script");
  tag.type = "text/plain";
  tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify(window.__log);
  document.body.appendChild(tag);
};
"""


@pytest.mark.parametrize("renderer", [
    "display/display.js", "ui/widgets/display_view.py"])
def test_cloak_cancels_running_slide_wide_animation(renderer):
    from tests.harness.display_page import CHROME
    if CHROME is None:
        pytest.skip("no Chrome installed")
    theme = _slide_theme(with_sustain=False)
    theme["slide_animation"]["entry"]["duration_ms"] = 1000
    log = _drive_driver(renderer, theme, CLOAK_DRIVER)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    cloak = log["cloak"]
    assert cloak["before"] >= 1, cloak
    assert cloak["afterCloak"] == 0, cloak
    assert cloak["later"] == 0, cloak
    assert cloak["visibility"] == "hidden", cloak
    assert cloak["state"] == "cloaked", cloak
    assert log["uncloak"]["anims"] == 0, log["uncloak"]


ALL_OFF_DRIVER = r"""
window.__log = [];
window.__errs = [];
window.addEventListener("error", function (e) {
  window.__errs.push(String(e.message) + " @" + e.lineno);
});
window.__animateCalls = 0;
const __origAnimate = Element.prototype.animate;
Element.prototype.animate = function (frames, opts) {
  window.__animateCalls++;
  return __origAnimate.call(this, frames, opts);
};
window.__wait = function (ms) { return new Promise(r => setTimeout(r, ms)); };
window.__trigger = async function (label, fn, ms) {
  const start = window.__animateCalls;
  fn();
  let maxAnims = document.getAnimations().length;
  const t0 = performance.now();
  while (performance.now() - t0 < (ms || 220)) {
    maxAnims = Math.max(maxAnims, document.getAnimations().length);
    await window.__wait(20);
  }
  window.__log.push({label: label, maxAnims: maxAnims,
                     calls: window.__animateCalls - start});
};
window.__run = async function () {
  try {
    const theme = window.__theme;
    const disp = function (p) {
      handlePayload(Object.assign({
        action: "display", content_types: window.__contentTypes,
        theme_data: theme}, p));
    };
    await window.__trigger("display", function () {
      disp({kind: "scripture", text: "Jesus wept.", reference: "John 11:35",
            translation: "KJV"});
    });
    await window.__trigger("change", function () {
      disp({kind: "scripture", text: "The Lord is my shepherd.",
            reference: "Psalm 23:1", translation: "KJV"});
    });
    await window.__trigger("deck", function () {
      disp({kind: "freeform", text: "Deck one", deck_id: 7});
    });
    await window.__trigger("deck-next", function () {
      disp({kind: "freeform", text: "Deck two", deck_id: 7});
    });
    await window.__trigger("out", function () {
      handlePayload({action: "out"});
    });
    await window.__trigger("in", function () {
      handlePayload({action: "in"});
    });
    await window.__trigger("cloak", function () {
      handlePayload({action: "cloak"});
    }, 150);
    await window.__trigger("uncloak", function () {
      handlePayload({action: "uncloak", reveal: true});
    });
    await window.__trigger("clear", function () {
      handlePayload({action: "clear"});
    }, 150);
    window.__log.push({label: "errors", errs: window.__errs});
  } catch (e) {
    window.__errs.push("run: " + e + " " + (e && e.stack));
    window.__log.push({label: "errors", errs: window.__errs});
  }
  const tag = document.createElement("script");
  tag.type = "text/plain";
  tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify(window.__log);
  document.body.appendChild(tag);
};
"""


@pytest.mark.parametrize("renderer", [
    "display/display.js", "ui/widgets/display_view.py"])
def test_slide_scope_all_phases_none_plays_zero_animations(renderer):
    from tests.harness.display_page import CHROME
    if CHROME is None:
        pytest.skip("no Chrome installed")
    theme = _slide_theme(with_sustain=False)
    theme["slide_animation"] = {
        "entry": None, "sustain": None, "out": None,
        "transition": {"in": None, "out": None},
    }
    log = _drive_driver(renderer, theme, ALL_OFF_DRIVER, budget_ms=20000)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    triggers = ("display", "change", "deck", "deck-next", "out", "in",
                "cloak", "uncloak", "clear")
    for label in triggers:
        assert log[label]["maxAnims"] == 0, (label, log[label])
        assert log[label]["calls"] == 0, (label, log[label])


# ─── item 3: Designer scope toggle and Slide Animation panel ───────────────

def _panel_theme():
    return {
        "schema_version": 3, "name": "an13_panel", "kind": "scripture",
        "animation_scope": "container",
        "canvas": {"width": 1920, "height": 1080,
                   "background": "transparent"},
        "containers": [{
            "id": "main", "label": "Main", "type": "verse", "visible": True,
            "layer": 1, "width": "100%", "height": "120px",
            "position": {"anchor": "center"}, "opacity": 1,
            "border": "2px solid #ffffff",
            "blocks": {"text": {
                "visible": True, "size": 48, "color": "#ffffff",
                "animation": {"entry": {"type": "fade_in",
                                        "duration_ms": 400}}}},
            "animation": {},
        }],
        "animations": {},
    }


def _shown_panel(qapp, theme):
    from PyQt6.QtWidgets import QWidget
    from ui.widgets.theme_designer.animation_panel import AnimationPanel

    host = QWidget()
    panel = AnimationPanel()
    panel._test_host = host
    panel.setParent(host)
    panel.load_theme(theme)
    panel.resize(420, 1400)
    host.resize(900, 1400)
    host.show()
    qapp.processEvents()
    for _ in range(4):
        qapp.processEvents()
    return panel


def _close_panel(qapp, panel):
    window = panel.window()
    panel.close()
    panel.deleteLater()
    if window is not None and window is not panel:
        window.close()
        window.deleteLater()
    for _ in range(4):
        qapp.processEvents()


def _click_option(qapp, chip_select, value):
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest

    chip = next(c for c in chip_select._chips
                if c.option().value == value)
    QTest.mouseClick(chip, Qt.MouseButton.LeftButton,
                     pos=chip.rect().center())
    for _ in range(4):
        qapp.processEvents()


def test_scope_toggle_switches_to_slide_panel_and_preserves_container_data(qapp):
    panel = _shown_panel(qapp, _panel_theme())
    try:
        assert panel.scope() == "container"
        assert panel.card("entry").value()["type"] == "fade_in"
        _click_option(qapp, panel.scope_chips(), "slide")
        assert panel.scope() == "slide"
        theme = panel.theme()
        assert theme["animation_scope"] == "slide"
        # Dormant container animation data is not deleted by the switch.
        existing = theme["containers"][0]["blocks"]["text"]["animation"]
        assert existing["entry"]["type"] == "fade_in"
        assert existing["entry"]["duration_ms"] == 400
        # Per-container element chips are replaced by the Slide panel.
        assert panel._target_row.isHidden()
        assert panel.card("entry") is not None
        assert panel.card("transition_out").y() < \
            panel.card("transition_in").y()

        # Picker offers only slide_eligible definitions (and role fit).
        entry = panel.offered_animations("entry")
        assert "fade_in" in entry and "scale_up" in entry, entry
        assert "typewriter" not in entry, entry
        assert "fade_up" not in entry, entry
        assert "custom" not in entry, entry
        out = panel.offered_animations("out")
        assert "fade_out" in out and "scale_down" in out, out
        assert "border_draw_out" not in out, out
        assert panel.offered_animations("sustain") == []

        # Editing the slide slot writes slide_animation, not the container.
        card = panel.card("entry")
        card.set_expanded(True)
        qapp.processEvents()
        card.selector.set_value(("inline", "fade_in"), emit=True)
        qapp.processEvents()
        theme = panel.theme()
        assert theme["slide_animation"]["entry"]["type"] == "fade_in"
        assert theme["containers"][0]["blocks"]["text"]["animation"][
            "entry"]["type"] == "fade_in"
        # The container entry was never rewritten by the slide edit.
        assert theme["containers"][0]["blocks"]["text"]["animation"][
            "entry"]["duration_ms"] == 400

        # Switching back restores the per-container view and data.
        _click_option(qapp, panel.scope_chips(), "container")
        assert panel.scope() == "container"
        assert panel.card("entry").value() == {
            "type": "fade_in", "duration_ms": 400}
        theme = panel.theme()
        assert theme["animation_scope"] == "container"
        assert theme["containers"][0]["blocks"]["text"]["animation"][
            "entry"]["type"] == "fade_in"
    finally:
        _close_panel(qapp, panel)


def test_slide_panel_picker_rejects_ineligible_stored_slot(qapp):
    theme = _panel_theme()
    theme["animation_scope"] = "slide"
    theme["containers"][0]["blocks"]["text"]["animation"] = {}
    theme["slide_animation"] = {
        "entry": {"type": "typewriter", "duration_ms": 400}}
    panel = _shown_panel(qapp, theme)
    try:
        # An ineligible slot is shown as none, never offered or edited as
        # a slide animation.
        assert panel.card("entry").value() in ("none", None)
    finally:
        _close_panel(qapp, panel)
