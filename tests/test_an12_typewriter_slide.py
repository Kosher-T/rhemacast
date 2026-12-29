"""AN12: Typewriter as an ordinary definition, plus the scope field.

Item 2: Typewriter is data through the AN4 loader, declared
scope "container", with no typewriter-specific code outside its
definition block. A renamed user copy of the same definition (loaded
from a JSON file) must render identically in both renderer copies,
and a copy whose timing entry is renamed (`pace` for `speed`) must
keep speed timing end to end.
"""

from __future__ import annotations

import copy
import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

# WebEngine pre-import rule: this must precede the first QApplication.
QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
from PyQt6 import QtWebEngineWidgets  # noqa: F401,E402

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication([])
    return _QAPP


RENDERERS = __import__(
    "tests.harness.display_page", fromlist=["RENDERERS"]).RENDERERS


# ─── the scope field (parser, specs, motion data) ──────────────────────────

def _raw(definition_id: str, **overrides):
    raw = {
        "format": 1,
        "id": definition_id,
        "label": "Probe",
        "help": "A probe definition.",
        "role": "in",
        "elements": ["text"],
        "unit": "whole",
        "params": {"duration_ms": {"default": 500},
                   "easing": {"default": "linear"}},
        "tracks": [{"at": 0, "opacity": 0}, {"at": 100, "opacity": "base"}],
    }
    raw.update(overrides)
    return raw


def test_every_builtin_declares_container_scope():
    from core import animation_definitions

    definitions = animation_definitions.definitions()
    assert definitions["typewriter"].scope == "container"
    for definition in definitions.values():
        if definition.source == "built-in":
            assert definition.scope == "container", definition.id


def test_scope_defaults_to_container_when_absent():
    from core import animation_definitions

    parsed, issues = animation_definitions.parse_definition(_raw("probe_a"))
    assert issues == []
    assert parsed.scope == "container"


def test_slide_scope_parses_with_no_elements():
    from core import animation_definitions

    parsed, issues = animation_definitions.parse_definition(
        _raw("probe_slide", scope="slide", elements=[]))
    assert issues == []
    assert parsed.scope == "slide"
    assert parsed.elements == ()


def test_slide_scope_rejects_elements_and_split_units():
    from core import animation_definitions

    _parsed, issues = animation_definitions.parse_definition(
        _raw("probe_slide", scope="slide", elements=["text"]))
    assert any(issue.field == "elements" for issue in issues)

    _parsed, issues = animation_definitions.parse_definition(
        _raw("probe_slide", scope="slide", elements=[], unit="letter"))
    assert any(issue.field == "unit" for issue in issues)

    _parsed, issues = animation_definitions.parse_definition(
        _raw("probe_slide", scope="slide", elements=[],
             unit={"param": "reveal", "map": {"char": "letter"}}))
    assert any(issue.field == "unit" for issue in issues)


def test_container_scope_still_requires_elements():
    from core import animation_definitions

    _parsed, issues = animation_definitions.parse_definition(
        _raw("probe_b", elements=[]))
    assert any(issue.field == "elements" for issue in issues)

    _parsed, issues = animation_definitions.parse_definition(
        _raw("probe_b", scope="everywhere"))
    assert any(issue.field == "scope" for issue in issues)


def test_motion_and_stored_data_carry_scope_and_timing():
    from core import animation_definitions

    definition = animation_definitions.definition_for("typewriter")
    motion = definition.motion_data()
    assert motion["scope"] == "container"
    assert [entry["id"] for entry in motion["timing"]] == [
        "duration", "speed"]
    assert definition.stored_data()["scope"] == "container"

    spec = __import__(
        "core.animation_registry", fromlist=["spec_for"]).spec_for(
            "typewriter")
    assert spec.scope == "container"


def test_typewriter_copy_loads_from_a_user_file(tmp_path):
    """The exact user path: a JSON file in the animations directory."""
    from core import animation_definitions

    builtin = animation_definitions.definition_for("typewriter")
    raw = copy.deepcopy(builtin.raw)
    raw["id"] = "mine_typewriter"
    (tmp_path / "mine_typewriter.json").write_text(json.dumps(raw))

    loaded, issues = animation_definitions.load_definitions(tmp_path)
    assert [str(issue) for issue in issues] == []
    mine = loaded["mine_typewriter"]
    assert mine.scope == "container"
    # Motion data carries no id, so the copy and the built-in agree
    # key for key, scope and timing included.
    assert mine.motion_data() == builtin.motion_data()


# ─── no typewriter-specific data outside the definition ────────────────────

def test_no_static_elements_row_for_typewriter():
    from core import animation_elements
    from core import animation_registry as registry

    assert "typewriter" not in animation_elements.ANIMATION_ELEMENTS
    # The definition itself still drives the offers.
    assert "typewriter" in animation_elements.animations_for(
        animation_elements.TEXT)
    assert "typewriter" not in animation_elements.animations_for(
        animation_elements.BORDER)
    declared = animation_elements.declared_slot_animations()
    assert set(declared) == set(registry.ANIMATION_SPECS)


def test_no_help_catalog_entries_for_typewriter():
    from core import animation_registry as registry
    from ui.theme_kit import parameter_help

    leaked = [key for key in parameter_help.HELP
              if key.startswith("animation_param.typewriter.")]
    assert leaked == []
    # The definition's own words serve instead.
    expected = registry.spec_for("typewriter").param("fade_ms").help
    assert parameter_help.lookup(
        "animation_param.typewriter.fade_ms") == expected


# ─── renamed timing entry (`pace`) end to end ──────────────────────────────

PACE_TIMING = [
    {"id": "duration", "label": "By duration"},
    {"id": "pace", "label": "By pace", "unit": "items/s", "param": "pace",
     "count": "units", "min": 1, "max": 200, "step": 1},
]


def _pace_raw():
    from core import animation_definitions

    builtin = animation_definitions.definition_for("typewriter")
    raw = copy.deepcopy(builtin.raw)
    raw["id"] = "mine_pace"
    raw["timing"] = copy.deepcopy(PACE_TIMING)
    return raw


@pytest.fixture
def pace_spec():
    from core import animation_definitions, animation_elements
    from core import animation_registry as registry

    definition, issues = animation_definitions.parse_definition(_pace_raw())
    assert issues == []
    spec = registry.spec_from_definition(definition)
    old_types = registry.ANIMATION_TYPES
    registry.ANIMATION_SPECS["mine_pace"] = spec
    registry.ANIMATION_TYPES = old_types + ("mine_pace",)
    animation_elements.register_animation(
        "mine_pace", ("text",), replace=True)
    try:
        yield spec
    finally:
        registry.ANIMATION_SPECS.pop("mine_pace", None)
        registry.ANIMATION_TYPES = old_types
        animation_elements.reset_registry()


def test_schema_writes_the_timing_param_key(pace_spec):
    from core.theme_schema import validate_animation_definition

    out = validate_animation_definition(
        {"type": "mine_pace", "duration_ms": 500, "easing": "linear",
         "reveal": "char", "timing_mode": "pace", "pace": 25},
        "probe", path="probe", report=_Report())
    assert out["timing_mode"] == "pace"
    assert out["pace"] == 25
    assert "speed" not in out

    # A legacy slot key still reads, and is rewritten under the new name.
    legacy = validate_animation_definition(
        {"type": "mine_pace", "duration_ms": 500, "easing": "linear",
         "reveal": "char", "timing_mode": "pace", "speed": 25},
        "probe", path="probe", report=_Report())
    assert legacy["pace"] == 25


class _Report:
    def warn(self, *args, **kwargs):
        pass

    def note(self, *args, **kwargs):
        pass


def test_panel_timing_writes_the_pace_key(qapp, pace_spec):
    from ui.widgets.theme_designer.animation_panel import AnimationPanel

    panel = AnimationPanel()
    panel.load_theme({
        "schema_version": 2, "kind": "scripture", "name": "pace probe",
        "containers": [{
            "id": "c1", "type": "verse", "border": "2px solid #ffffff",
            "blocks": {"text": {"animation": {"entry": {
                "type": "mine_pace", "duration_ms": 500,
                "reveal": "char", "timing_mode": "pace", "pace": 20}}}}}]})
    panel.resize(420, 1000)
    panel.show()
    qapp.processEvents()
    try:
        card = panel.card("entry")
        card.set_expanded(True)
        qapp.processEvents()
        assert not card.timing_host.isHidden()
        card.speed.set_value(10, emit=True)
        qapp.processEvents()
        slot = card.value()
        assert slot["pace"] == 10, slot
        assert "speed" not in slot, slot
        # The sample duration rides along, as with the built-in timing.
        assert slot["duration_ms"] >= 1050, slot
    finally:
        panel.close()


# ─── renderer parity: built-in vs renamed copies, both copies ──────────────

PARITY_DRIVER = r"""
window.__lineDef = {format: 1, elements: ["text"], unit: "line",
  order: "forward", stagger_ms: 0,
  tracks: [{at: 0, reveal: 0}, {at: 100, reveal: 1}], cursor: null};
window.__case = function (label, text, slot, widthPx) {
  handlePayload({action: "clear"}, true);
  window.__theme = window.__themeFor({entry: slot});
  window.__theme.containers[0].blocks.text.size = 40;
  window.__theme.containers[0].width = widthPx;
  const el = (function () {
    handlePayload({action: "display", kind: "scripture", text: text,
                   reference: "1:1", content_types: window.__contentTypes,
                   theme_data: window.__theme});
    return document.querySelector("#rc-cont-main .verse-text");
  })();
  const spans = Array.from(el.querySelectorAll(
    '[data-rc-tw-unit="1"]'));
  const cursors = el.querySelectorAll(".rc-tw-cursor").length;
  const tops = new Set(spans.map(s => s.offsetTop));
  // The publish above already started the one real play; its handle
  // reports the resolved total (speed totals included).
  let total = 0;
  _activeReveals.forEach(function (handle) { total = handle.total; });
  const counts = [spans.filter(s => Number(s.style.opacity || 0) > 0).length];
  let spent = 0;
  [0.25, 0.5, 0.75, 1].forEach(function (frac) {
    const until = Math.round(total * frac);
    window.__advance(Math.max(0, until - spent));
    spent = until;
    counts.push(spans.filter(
      s => Number(s.style.opacity || 0) > 0).length);
  });
  window.__advance(100);
  const allEnd = spans.length > 0
    && spans.every(s => Number(s.style.opacity || 0) >= 1);
  window.__advance(700);
  window.__log.push({label: label, total: total, units: spans.length,
                     cursors: cursors, lines: tops.size, counts: counts,
                     allEnd: allEnd});
  handlePayload({action: "clear"}, true);
};
window.__run = function () {
  try {
    const cursor = {char: "\u258c", color: "currentColor",
                    blink_ms: 500, hide_after_ms: 600};
    const builtin = function (extra) {
      return Object.assign({type: "typewriter", duration_ms: 600,
        easing: "linear", reveal: "char", cursor: cursor}, extra || {});
    };
    const mine = function (extra) {
      return Object.assign({type: "mine_typewriter", duration_ms: 600,
        easing: "linear", reveal: "char", cursor: cursor,
        definition: __COPY_DEF__}, extra || {});
    };
    const pace = function (extra) {
      return Object.assign({type: "mine_pace", duration_ms: 600,
        easing: "linear", reveal: "char", cursor: cursor,
        definition: __PACE_DEF__}, extra || {});
    };
    const longText = "The Lord is my shepherd, I shall not want. " +
      "He makes me lie down in green pastures, he leads me beside " +
      "still waters, he restores my soul.";
    window.__case("short-builtin", "Hi", builtin(), "900px");
    window.__case("short-mine", "Hi", mine(), "900px");
    window.__case("word-builtin", "Jesus wept and prayed.",
      builtin({duration_ms: 800, reveal: "word"}), "900px");
    window.__case("word-mine", "Jesus wept and prayed.",
      mine({duration_ms: 800, reveal: "word"}), "900px");
    window.__case("long-builtin", longText,
      builtin({timing_mode: "speed", speed: 10}), "900px");
    window.__case("long-pace", longText,
      pace({timing_mode: "pace", pace: 10}), "900px");
    window.__case("line-builtin", longText,
      builtin({definition: window.__lineDef}), "220px");
    window.__case("line-mine", longText,
      mine({definition: window.__lineDef}), "220px");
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


def _parity_log(renderer):
    from core import animation_definitions, content_types
    from tests.harness.display_page import _drive
    from tests.test_an3_animation_panel import TIMING_DRIVER

    builtin = animation_definitions.definition_for("typewriter")
    copy_raw = copy.deepcopy(builtin.raw)
    copy_raw["id"] = "mine_typewriter"
    parsed, issues = animation_definitions.parse_definition(copy_raw)
    assert issues == []
    pace_parsed, issues = animation_definitions.parse_definition(_pace_raw())
    assert issues == []

    driver = PARITY_DRIVER.replace(
        "__COPY_DEF__", json.dumps(parsed.stored_data())).replace(
        "__PACE_DEF__", json.dumps(pace_parsed.stored_data()))
    full = ("window.__contentTypes = "
            + json.dumps(content_types.renderer_registry()) + ";\n"
            + TIMING_DRIVER.split("window.__run = function")[0].replace(
                "window.__themeFor", "window.__themeFor")
            + driver)
    return _drive(renderer, driver=full, budget_ms=25000)


@pytest.mark.parametrize("renderer", RENDERERS)
def test_typewriter_parity_builtin_vs_user_copies(renderer):
    from tests.harness.display_page import CHROME

    if CHROME is None:
        pytest.skip("no Chrome installed")
    log = _parity_log(renderer)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]

    def pair(a_label, b_label):
        return log[a_label], log[b_label]

    for a_label, b_label in (("short-builtin", "short-mine"),
                             ("word-builtin", "word-mine"),
                             ("line-builtin", "line-mine")):
        a, b = pair(a_label, b_label)
        assert a["total"] == b["total"], (a_label, a, b)
        assert a["units"] == b["units"], (a_label, a, b)
        assert a["counts"] == b["counts"], (a_label, a, b)
        assert a["cursors"] == b["cursors"] == 0, (a_label, a, b)
        assert a["allEnd"] is True and b["allEnd"] is True, (a_label, a, b)

    # Per-line reveal really is line grouped in both.
    assert log["line-builtin"]["lines"] > 1, log["line-builtin"]

    # Speed timing past the 3000 ms Duration cap, renamed entry included:
    # total follows the real unit count at the declared pace.
    long_builtin, long_pace = pair("long-builtin", "long-pace")
    for entry in (long_builtin, long_pace):
        assert entry["total"] > 3000, entry
        # Speed sets the spread; the run then adds the default fade.
        assert entry["total"] == entry["units"] / 10 * 1000 + 120, entry
    assert long_pace["counts"] == long_builtin["counts"], (
        long_builtin, long_pace)


