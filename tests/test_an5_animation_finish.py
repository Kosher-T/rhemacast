"""AN5: the finished animation system.

Generic tests: a throwaway definition exercises the timing modes, the line
unit runs in the real page, and the shared animation family stays gone.
"""

from __future__ import annotations

import copy
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication([])
    return _QAPP


PROBE_TIMING = {
    "format": 1,
    "id": "probe_timing",
    "label": "Probe Timing",
    "help": "Reveals the probe text.",
    "role": "in",
    "elements": ["text"],
    "unit": {"param": "reveal", "map": {"char": "letter", "word": "word"}},
    "params": {
        "duration_ms": {"default": 500},
        "easing": {"default": "linear"},
    },
    "custom": [
        {"id": "reveal", "label": "Reveal", "type": "enum", "control": "chips",
         "default": "char",
         "options": [{"value": "char", "label": "Character"},
                     {"value": "word", "label": "Word"}],
         "help": "Reveal one character or one word at a time."},
    ],
    "timing": [
        {"id": "duration", "label": "By duration"},
        {"id": "speed", "label": "By speed", "param": "speed",
         "count": "units", "unit": "items/s", "min": 1, "max": 100,
         "step": 1},
    ],
    "tracks": [{"at": 0, "reveal": 0}, {"at": 100, "reveal": 1}],
}


@pytest.fixture
def probe():
    """A throwaway animation registered for one test, removed after."""
    from core import animation_definitions, animation_elements
    from core import animation_registry as registry

    definition, issues = animation_definitions.parse_definition(PROBE_TIMING)
    assert issues == []
    spec = registry.spec_from_definition(definition)
    old_types = registry.ANIMATION_TYPES
    registry.ANIMATION_SPECS["probe_timing"] = spec
    registry.ANIMATION_TYPES = old_types + ("probe_timing",)
    animation_elements.register_animation("probe_timing", ("text",),
                                          replace=True)
    try:
        yield spec
    finally:
        registry.ANIMATION_SPECS.pop("probe_timing", None)
        registry.ANIMATION_TYPES = old_types
        animation_elements.reset_registry()


def _panel(qapp, slot: dict):
    from ui.widgets.theme_designer.animation_panel import AnimationPanel

    panel = AnimationPanel()
    panel.load_theme({
        "schema_version": 2, "kind": "scripture", "name": "probe",
        "containers": [{"id": "c1", "type": "verse",
                        "border": "2px solid #ffffff",
                        "blocks": {"text": {"animation": {"entry": slot}}}}],
    })
    panel.resize(420, 1000)
    panel.show()
    qapp.processEvents()
    card = panel.card("entry")
    card.set_expanded(True)
    qapp.processEvents()
    return panel, card


def _click_chip(qapp, chip_select, value):
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest

    chip = next(chip for chip in chip_select._chips
                if chip.option().value == value)
    QTest.mouseClick(chip, Qt.MouseButton.LeftButton,
                     pos=chip.rect().center())
    qapp.processEvents()


# ─── item 1: timing modes through the generator ──────────────────────────

def test_a_timing_animation_gets_the_mode_ui(qapp, probe):
    panel, card = _panel(qapp, {
        "type": "probe_timing", "duration_ms": 500, "reveal": "char",
        "timing_mode": "duration", "speed": 10,
    })
    assert not card.timing_host.isHidden()
    assert card.duration_row.isEnabled()
    assert not card.speed.isEnabled()
    assert "chars/s" in card.timing_readout.text(), card.timing_readout.text()
    assert "for the sample text" in card.timing_readout.text()

    _click_chip(qapp, card.timing_chips, "speed")
    assert not card.duration_row.isEnabled()
    assert card.speed.isEnabled()
    readout = card.timing_readout.text()
    assert readout.startswith("about ") and readout.endswith(
        "s for the sample text"), readout
    slot = panel.card("entry").value()
    assert slot["timing_mode"] == "speed"
    assert slot["speed"] > 0
    panel.close()


def test_switching_mode_keeps_the_sample_time(qapp, probe):
    # The medium verse sample is 201 characters (ties Item 5), so
    # 2500 ms at 80 chars/s keeps the sample-time round trip in range.
    panel, card = _panel(qapp, {
        "type": "probe_timing", "duration_ms": 2500, "reveal": "char",
        "timing_mode": "duration", "speed": 80,
    })
    before = card.duration.value()
    _click_chip(qapp, card.timing_chips, "speed")
    after = card.duration.value()
    assert abs(after - before) <= 50, (before, after)
    _click_chip(qapp, card.timing_chips, "duration")
    assert abs(card.duration.value() - before) <= 50, card.duration.value()
    panel.close()


def test_speed_snaps_clamps_and_writes_the_sample_duration(qapp, probe):
    panel, card = _panel(qapp, {
        "type": "probe_timing", "duration_ms": 500, "reveal": "char",
        "timing_mode": "speed", "speed": 10,
    })
    card.speed.set_value(20, emit=True)
    qapp.processEvents()
    slot = panel.card("entry").value()
    assert slot["speed"] == 20
    # The medium verse sample (ties Item 5) is 201 characters; at
    # 20 per second that is 10050 ms, clamped to the 3000 ms cap.
    assert slot["duration_ms"] == 3000, slot
    card.speed.set_value(10_000, emit=True)
    qapp.processEvents()
    assert panel.card("entry").value()["speed"] == 100
    panel.close()


def test_a_definition_without_timing_modes_shows_none(qapp):
    from ui.widgets.theme_designer.animation_panel import AnimationPanel

    panel = AnimationPanel()
    panel.load_theme({
        "schema_version": 2, "kind": "scripture", "name": "plain",
        "containers": [{"id": "c1", "type": "verse",
                        "blocks": {"text": {"animation": {"entry": {
                            "type": "fade_in", "duration_ms": 600}}}}}],
    })
    panel.resize(420, 900)
    panel.show()
    qapp.processEvents()
    card = panel.card("entry")
    card.set_expanded(True)
    qapp.processEvents()
    assert card.timing_host.isHidden()
    panel.close()


# ─── items 1 and 4: the real page, with a deterministic clock ────────────

def _clock_prefix() -> str:
    from tests.test_an3_animation_panel import TIMING_DRIVER

    return TIMING_DRIVER.split("window.__run = function")[0]


REVEAL_DRIVER = r"""
window.__definition = function (unit) {
  return {format: 1, elements: ["text"], unit: unit, order: "forward",
          stagger_ms: 0, tracks: [{at: 0, opacity: 0, reveal: 0},
                                  {at: 100, opacity: "base", reveal: 1}],
          cursor: null};
};
window.__playSlot = function (text, slot) {
  handlePayload({action: "clear"}, true);
  window.__theme = window.__themeFor({entry: slot});
  window.__theme.containers[0].blocks.text.size = 40;
  window.__theme.containers[0].width = "220px";
  handlePayload({action: "display", kind: "scripture", text: text,
                 reference: "1:1", content_types: window.__contentTypes,
                 theme_data: window.__theme});
  return document.querySelector("#rc-cont-main .verse-text");
};
window.__speedCase = function (label, text, speed, reveal) {
  const slot = {type: "probe", duration_ms: 600, timing_mode: "speed",
                speed: speed, reveal: reveal,
                definition: window.__definition(
                  {param: "reveal", map: {char: "letter", word: "word"}})};
  window.__playSlot(text, slot);
  const spans = document.querySelectorAll(
    '#rc-cont-main .verse-text [data-rc-tw-unit="1"]');
  const total = _runAnimation("entry", {any: true, text: true});
  // Speed sets the spread; the run adds the default fade time.
  window.__log.push({label: label, units: spans.length, total: total,
                     expected: spans.length / speed * 1000 + 120});
  handlePayload({action: "clear"}, true);
};
window.__lineCase = function (duration) {
  const slot = {type: "probe", duration_ms: duration, reveal: "char",
                definition: window.__definition("line")};
  const el = window.__playSlot(
    "one two three four five six seven eight nine ten eleven twelve", slot);
  const spans = Array.from(
    el.querySelectorAll('[data-rc-tw-unit="1"]'));
  const tops = [];
  spans.forEach(span => {
    if (tops.indexOf(span.offsetTop) === -1) tops.push(span.offsetTop);
  });
  const lines = tops.length;
  const lineOf = index => tops.indexOf(spans[index].offsetTop);
  window.__advance(duration / 2);
  const halfLines = Array.from(new Set(spans
    .map((span, index) => Number(span.style.opacity || 0) > 0 ? lineOf(index) : -1)
    .filter(index => index >= 0))).sort((a, b) => a - b);
  window.__advance(duration / 2 + 120);
  const allAtEnd = spans.every(span => Number(span.style.opacity || 0) >= 1);
  // Rewrap while it runs: the width changes, the reveal keeps its groups.
  const el2 = window.__playSlot(
    "one two three four five six seven eight nine ten eleven twelve", slot);
  const spans2 = Array.from(el2.querySelectorAll('[data-rc-tw-unit="1"]'));
  window.__advance(duration / 3);
  const linesBefore = new Set(spans2.map(span => span.offsetTop)).size;
  document.getElementById("rc-cont-main").style.width = "420px";
  window.__advance(16);
  const linesAfter = new Set(spans2.map(span => span.offsetTop)).size;
  window.__advance(duration);
  const allAfterRewrap = spans2.every(
    span => Number(span.style.opacity || 0) >= 1);
  window.__log.push({label: "line", lines: lines, duration: duration,
                     halfLines: halfLines, allAtEnd: allAtEnd,
                     linesBefore: linesBefore, linesAfter: linesAfter,
                     allAfterRewrap: allAfterRewrap});
  handlePayload({action: "clear"}, true);
};
window.__run = function () {
  try {
    window.__speedCase("short-char", "Hi", 10, "char");
    window.__speedCase("medium-char", "Jesus wept.", 10, "char");
    window.__speedCase("long-char",
      "The Lord is my shepherd, I shall not want. He makes me lie down in green pastures, he leads me beside still waters, he restores my soul.", 10, "char");
    window.__speedCase("medium-word", "Jesus wept and prayed.", 10, "word");
    window.__lineCase(600);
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


def _reveal_log(renderer):
    import json

    from core import content_types
    from tests.harness.display_page import _drive

    driver = ("window.__contentTypes = "
              + json.dumps(content_types.renderer_registry()) + ";\n"
              + _clock_prefix() + REVEAL_DRIVER)
    return _drive(renderer, driver=driver, budget_ms=25000)


@pytest.mark.parametrize(
    "renderer",
    __import__("tests.harness.display_page", fromlist=["RENDERERS"]).RENDERERS)
def test_speed_mode_is_the_real_unit_count_over_the_speed(renderer):
    from tests.harness.display_page import CHROME

    if CHROME is None:
        pytest.skip("no Chrome installed")
    log = _reveal_log(renderer)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    for label in ("short-char", "medium-char", "long-char", "medium-word"):
        entry = log[label]
        assert entry["units"] > 0, entry
        assert abs(entry["total"] - entry["expected"]) <= 1, entry
    # Longer than the 3000 ms Duration cap on purpose.
    assert log["long-char"]["total"] > 3000, log["long-char"]


@pytest.mark.parametrize(
    "renderer",
    __import__("tests.harness.display_page", fromlist=["RENDERERS"]).RENDERERS)
def test_the_line_unit_reveals_line_by_line_in_the_real_page(renderer):
    from tests.harness.display_page import CHROME

    if CHROME is None:
        pytest.skip("no Chrome installed")
    log = _reveal_log(renderer)
    entry = log["line"]
    assert entry["lines"] > 1, entry
    # Halfway, the first lines are visible in order, not the last ones.
    assert entry["halfLines"], entry
    assert entry["halfLines"] == list(range(len(entry["halfLines"]))), entry
    assert len(entry["halfLines"]) < entry["lines"], entry
    assert entry["allAtEnd"] is True, entry
    # A rewrap mid-run reflows the spans but does not re-group the reveal.
    assert entry["linesAfter"] != entry["linesBefore"], entry
    assert entry["allAfterRewrap"] is True, entry
