"""AN9: border draw is a per-phase animation like every other one.

Border draw becomes two AN4 definitions (in/out by the dashoffset
evidence in docs/AN9_border_unify.md). The independent property-track
system is deleted: no `properties` storage, no Phase dropdown section,
no renderer property-animator path. A stored track converts on load to
the equivalent slot, and None on that row then really means off.
"""

from __future__ import annotations

import copy
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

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


def _container(cid="verse", border="2px solid #ffffff"):
    return {
        "id": cid, "label": "Verse", "type": "verse", "visible": True,
        "layer": 1, "width": "100%", "height": "120px",
        "position": {"anchor": "center"}, "opacity": 1, "border": border,
        "blocks": {"text": {"visible": True, "size": 48,
                            "color": "#ffffff"}},
    }


def _track_theme(**track_overrides) -> dict:
    track = {"phase": "entry", "duration_ms": 1000, "delay_ms": 0,
             "easing": "spring", "direction": "counterclockwise",
             "from": 0, "to": 1, "speed": 600.0}
    track.update(track_overrides)
    container = _container()
    container["animation"] = {"properties": {"border.draw": track}}
    return {
        "schema_version": 2, "name": "an9_track", "kind": "scripture",
        "canvas": {"width": 1920, "height": 1080, "fit": "contain",
                   "background": "transparent"},
        "containers": [container],
        "motion": {"in_out": "overlap", "transition": "overlap",
                   "overlap_in_offset_ms": 10,
                   "sustain_when_cloaked": "run",
                   "deck_steps": "out_in"},
    }


def _resolved(theme: dict) -> dict:
    from core.theme_schema import normalize_theme

    out, _report = normalize_theme(copy.deepcopy(theme), name="an9")
    return out


def _find_properties(node):
    found = []
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "properties":
                found.append(value)
            found += _find_properties(value)
    elif isinstance(node, list):
        for value in node:
            found += _find_properties(value)
    return found


# ─── item 1: the definitions ───────────────────────────────────────────────

def test_border_draw_definitions_exist_with_honest_roles():
    from core import animation_elements as elements
    from core import animation_registry as registry

    spec_in = registry.ANIMATION_SPECS["border_draw_in"]
    spec_out = registry.ANIMATION_SPECS["border_draw_out"]
    assert spec_in.role == "in"
    assert spec_out.role == "out"
    assert elements.supports("border_draw_in", elements.BORDER)
    assert elements.supports("border_draw_out", elements.BORDER)
    assert not elements.supports("border_draw_in", elements.TEXT)

    # The AN3 pattern: declared role must match the actual start/end
    # state, read from the definition's own border track.
    def track_values(spec):
        definition = spec.definition
        assert definition is not None
        values = [track["border"] for track in definition.tracks
                  if "border" in track]
        return values

    assert track_values(spec_in) == [0, 1]
    assert track_values(spec_out) == [1, 0]

    # Custom parameters carry the old track's knobs; common params are
    # the card-owned Duration/Easing pair.
    params = {param.key: param for param in spec_in.params}
    assert params["duration_ms"].default == 600
    assert params["easing"].default == "ease-out"
    assert params["direction"].default == "clockwise"
    direction_values = [o.value for o in params["direction"].options]
    assert direction_values == [
        "clockwise", "counterclockwise", "start:top", "start:right",
        "start:bottom", "start:left", "start:top counterclockwise",
        "start:right counterclockwise", "start:bottom counterclockwise",
        "start:left counterclockwise"]
    assert params["from"].default == 0
    assert params["to"].default == 1
    out_params = {param.key: param for param in spec_out.params}
    assert out_params["from"].default == 1
    assert out_params["to"].default == 0


# ─── item 3: conversion on load ────────────────────────────────────────────

def test_a_stored_track_converts_to_the_entry_slot():
    resolved = _resolved(_track_theme())
    animation = resolved["containers"][0]["animation"]
    assert _find_properties(resolved) == []
    entry = animation["entry"]
    assert entry["type"] == "border_draw_in"
    assert entry["duration_ms"] == 1000
    assert entry["easing"] == "spring"
    assert entry["direction"] == "counterclockwise"
    assert entry["from"] == 0 and entry["to"] == 1
    assert "speed" not in entry and "delay_ms" not in entry


def test_an_undraw_track_converts_to_the_out_definition():
    resolved = _resolved(_track_theme(phase="out", **{"from": 1, "to": 0}))
    animation = resolved["containers"][0]["animation"]
    assert animation["out"]["type"] == "border_draw_out"
    assert animation["out"]["from"] == 1 and animation["out"]["to"] == 0


def test_an_occupied_slot_wins_over_the_track():
    theme = _track_theme()
    theme["containers"][0]["animation"]["entry"] = {
        "type": "fade_in", "duration_ms": 700}
    resolved = _resolved(theme)
    animation = resolved["containers"][0]["animation"]
    assert animation["entry"]["type"] == "fade_in"
    assert _find_properties(resolved) == []


def test_a_sustain_track_has_no_sustain_definition_and_drops():
    resolved = _resolved(_track_theme(phase="sustain"))
    animation = resolved["containers"][0].get("animation") or {}
    assert "sustain" not in animation
    assert _find_properties(resolved) == []


def test_inline_conversion_moves_the_track_for_the_designer():
    from core.theme_schema import inline_animation_references

    converted, _count = inline_animation_references(_track_theme())
    animation = converted["containers"][0]["animation"]
    assert animation["entry"]["type"] == "border_draw_in"
    assert animation["entry"]["direction"] == "counterclockwise"
    assert _find_properties(converted) == []


def test_the_panel_shows_the_converted_border_draw_and_none_kills_it(qapp):
    from ui.widgets.theme_designer.animation_panel import AnimationPanel

    panel = AnimationPanel()
    panel.load_theme(_track_theme())
    panel.resize(420, 1000)
    panel.show()
    qapp.processEvents()
    try:
        # No standalone track section any more.
        assert not hasattr(panel, "_property_section")
        panel.select_element("border")
        qapp.processEvents()
        entry = panel.card("entry").value()
        assert isinstance(entry, dict) and entry["type"] == "border_draw_in", entry
        assert entry["duration_ms"] == 1000
        assert entry["direction"] == "counterclockwise"

        # Turning Entry off with its real switch writes a genuinely
        # empty assignment: no slot, no properties, nothing hidden.
        card = panel.card("entry")
        QTest.mouseClick(card.switch, Qt.MouseButton.LeftButton,
                         pos=card.switch.rect().center())
        _settle(qapp)
        saved = panel.theme()["containers"][0].get("animation") or {}
        assert "entry" not in saved
        assert "properties" not in saved
    finally:
        panel.close()
        panel.deleteLater()
        qapp.processEvents()


# ─── item 2: removal proof ─────────────────────────────────────────────────

def test_no_trace_of_the_track_system_remains():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    renderer_text = "\n".join(
        (root / rel).read_text(encoding="utf-8")
        for rel in ("display/display.js", "ui/widgets/display_view.py"))
    for needle in ("PROPERTY_ANIMATORS", "_playPropertyTracks",
                   "_hasPropertyTracks", "_propertyPhaseDuration",
                   '"border.draw"', "'border.draw'"):
        assert needle not in renderer_text, needle

    panel_text = (root / "ui/widgets/theme_designer/animation_panel.py"
                  ).read_text(encoding="utf-8")
    for needle in ("_build_property_section", "_remove_track",
                   "_property_track_id", "border.draw", "_write_track"):
        assert needle not in panel_text, needle

    schema_text = (root / "core/theme_schema.py").read_text(encoding="utf-8")
    assert "_normalize_property_tracks" not in schema_text
    # The conversion helper may name the old key; nothing may write a
    # properties assignment back out.
    assert 'out["properties"]' not in schema_text


# ─── items 3/4: frame-level behaviour and None-means-off ───────────────────

BORDER_DRIVER = r"""
window.__log = [];
window.__errs = [];
window.addEventListener("error", function (e) {
  window.__errs.push(String(e.message) + " @" + e.lineno + ":" + e.colno);
});
window.__wait = function (ms) { return new Promise(r => setTimeout(r, ms)); };
window.__snap = function (label) {
  const ring = document.querySelector("#rc-cont-verse .rc-border-layer")
    || document.getElementById("rc-cont-verse");
  const svg = ring ? ring.querySelector(".rc-border-draw") : null;
  const path = svg ? svg.querySelector("path") : null;
  const anims = path && path.getAnimations ? path.getAnimations() : [];
  const pcs = path ? getComputedStyle(path) : null;
  window.__log.push({
    label: label,
    svg: !!svg,
    direction: svg ? svg.getAttribute("data-rc-direction") : null,
    duration: svg ? svg.getAttribute("data-rc-duration-ms") : null,
    anims: anims.length,
    dashComputed: pcs ? parseFloat(pcs.strokeDashoffset) : null,
    borderColor: ring ? getComputedStyle(ring).borderTopColor : null,
  });
};
window.__run = async function () {
  try {
    handlePayload({action: "display", kind: "scripture",
                   content_types: window.__contentTypes,
                   text: "Jesus wept.", reference: "John 11:35",
                   translation: "KJV", theme_data: window.__theme});
    await window.__wait(200);
    window.__snap("mid-draw");
    await window.__wait(1700);
    window.__snap("after-draw");
    window.__log.push({label: "total-anims-now",
                       n: document.getAnimations().length});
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


def _border_log(renderer, theme):
    import json

    from core import content_types
    from tests.harness.display_page import _drive

    driver = ("window.__contentTypes = "
              + json.dumps(content_types.renderer_registry()) + ";\n"
              + BORDER_DRIVER)
    return _drive(renderer, theme=theme, driver=driver, budget_ms=25000)


@pytest.mark.parametrize(
    "renderer",
    __import__("tests.harness.display_page", fromlist=["RENDERERS"]).RENDERERS)
def test_the_converted_track_draws_exactly_like_the_old_one(renderer):
    from tests.harness.display_page import CHROME

    if CHROME is None:
        pytest.skip("no Chrome installed")
    converted = _resolved(_track_theme())
    direct = _track_theme()
    direct["containers"][0]["animation"] = {
        "entry": {"type": "border_draw_in", "duration_ms": 1000,
                  "easing": "spring", "direction": "counterclockwise",
                  "from": 0, "to": 1}}
    direct = _resolved(direct)
    for theme in (converted, direct):
        log = _border_log(renderer, theme)
        assert log["errors"]["errs"] == [], log["errors"]["errs"]
        mid = log["mid-draw"]
        # Legacy overlay identity: counterclockwise from the top,
        # 1000 ms, mid-draw dashoffset strictly between drawn and not.
        assert mid["svg"] is True, mid
        assert mid["direction"] == "top counterclockwise", mid
        assert mid["duration"] == "1000", mid
        assert mid["anims"] >= 1, mid
        assert mid["dashComputed"] is not None and 0 < mid["dashComputed"] < 1, mid
        after = log["after-draw"]
        # End state reached: fully drawn (dashoffset 0). The overlay's
        # finished-promise cleanup does not fire under the harness's
        # virtual-time budget (verified: playState is finished but the
        # promise/event never delivers), so removal itself is not
        # asserted here; the drawn end state is the frame evidence.
        assert after["svg"] is True, after
        assert after["dashComputed"] == 0, after


@pytest.mark.parametrize(
    "renderer",
    __import__("tests.harness.display_page", fromlist=["RENDERERS"]).RENDERERS)
def test_none_now_stops_the_converted_border_draw(renderer):
    from tests.harness.display_page import CHROME

    if CHROME is None:
        pytest.skip("no Chrome installed")
    theme = _resolved(_track_theme())
    # The operator sets Entry to None after conversion, as in the report.
    theme["containers"][0]["animation"].pop("entry", None)
    log = _border_log(renderer, theme)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    assert log["mid-draw"]["svg"] is False, log["mid-draw"]
    assert log["mid-draw"]["anims"] == 0, log["mid-draw"]
    assert log["total-anims-now"]["n"] == 0


# ─── item 4: Kosher's working theme, converted, every phase None ───────────

def _set_every_animation_none(theme: dict) -> dict:
    """Remove every stored animation choice from a resolved theme."""
    theme = copy.deepcopy(theme)

    def clear(node):
        if isinstance(node, dict):
            for key in ("animation", "properties", "split"):
                node.pop(key, None)
            for value in node.values():
                clear(value)
        elif isinstance(node, list):
            for value in node:
                clear(value)

    clear(theme)
    return theme


@pytest.mark.parametrize(
    "renderer",
    __import__("tests.harness.display_page", fromlist=["RENDERERS"]).RENDERERS)
def test_the_converted_working_theme_is_still_with_every_phase_none(renderer):
    """Item 4, exactly as reported: all rows None, displaying plays nothing.

    Starts from themes/template.json as checked out in this worktree
    (read-only: if it carries the old border.draw track it converts on
    load; if it does not, the equivalent entry track is injected into
    the in-memory copy only). After conversion every animation field
    is removed, then AN8's full trigger matrix runs through the real
    payload actions in both renderer copies.
    """
    import json
    from pathlib import Path

    from tests.harness.display_page import _drive
    from tests.test_an8_no_motion_regression import (
        TRIGGER_DRIVER, _TRIGGERS, _animation_values)

    root = Path(__file__).resolve().parents[1]
    raw = json.loads((root / "themes/template.json").read_text(encoding="utf-8"))
    track = ((raw.get("containers") or [{}])[0].get("animation") or {}).get(
        "properties", {}).get("border.draw")
    if not isinstance(track, dict):
        # The worktree file may be the committed, track-free template;
        # inject the reported track into this test's copy only.
        raw.setdefault("containers", [])
        if raw["containers"]:
            raw["containers"][0].setdefault("animation", {})[
                "properties"] = {"border.draw": dict(_track_theme()
                    ["containers"][0]["animation"]["properties"]["border.draw"])}

    converted = _resolved(raw)
    first_animation = converted["containers"][0].get("animation") or {}
    assert first_animation.get("entry", {}).get("type") == "border_draw_in", \
        first_animation
    assert _find_properties(converted) == []

    all_none = _set_every_animation_none(converted)
    assert _animation_values(all_none) == []

    from core import content_types

    driver = ("window.__contentTypes = "
              + json.dumps(content_types.renderer_registry()) + ";\n"
              "window.__themeA = " + json.dumps(all_none) + ";\n"
              "window.__themeB = " + json.dumps(all_none) + ";\n"
              + TRIGGER_DRIVER)
    log = _drive(renderer, theme=all_none, driver=driver, budget_ms=40000)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    for label in _TRIGGERS:
        entry = log[label]
        assert entry["maxAnims"] == 0, (label, entry)
        assert entry["calls"] == 0, (label, entry)
