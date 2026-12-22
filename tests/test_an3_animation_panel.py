"""AN3: the animation panel shows fewer, truer controls.

Real QTest events on shown widgets, plus the headless-Chrome harness for the
timing proof. One section per AN3 item.
"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import QEvent  # noqa: E402
from PyQt6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication([])
    return _QAPP


# ─── item 1: the purple bar ────────────────────────────────────────────────

def _accent_pixels(widget) -> int:
    from ui import tokens

    image = QImage(widget.size(), QImage.Format.Format_ARGB32)
    image.fill(QColor("black"))
    painter = QPainter(image)
    widget.render(painter)
    painter.end()
    accent = QColor(tokens.ACCENT)
    count = 0
    for y in range(image.height()):
        for x in range(image.width()):
            pixel = image.pixelColor(x, y)
            if (abs(pixel.red() - accent.red()) <= 6
                    and abs(pixel.green() - accent.green()) <= 6
                    and abs(pixel.blue() - accent.blue()) <= 6
                    and pixel.alpha() > 128):
                count += 1
    return count


def test_the_phase_header_has_no_timing_bar(qapp):
    from ui.theme_kit.animation_phase import _PhaseHeader

    header = _PhaseHeader("Entry")
    header.resize(320, 26)
    # The bar was driven by a delay/duration summary; both the fields and the
    # setter are gone, so nothing can paint it again.
    assert not hasattr(header, "set_summary"), "the timing summary is back"
    assert not hasattr(header, "_delay"), "the delay bar state is back"
    assert not hasattr(header, "_duration"), "the duration bar state is back"
    assert _accent_pixels(header) == 0


# ─── item 2: Duration is the whole run, deterministically ─────────────────

TIMING_DRIVER = r"""
window.__log = [];
window.__errs = [];
window.addEventListener("error", function (e) {
  window.__errs.push(String(e.message) + " @" + e.lineno + ":" + e.colno);
});

// A controllable clock: JS timers and rAF are ours, so the test steps time
// exactly. WAAPI runs on the browser clock, so its timing is read from
// getComputedTiming() instead of waited for.
let _clockNow = 100000;
const _timers = new Map();
const _rafs = new Map();
let _seq = 1;
window.setTimeout = function (fn, ms) {
  const id = _seq++;
  _timers.set(id, {at: _clockNow + Math.max(0, ms || 0), fn: fn,
                   every: 0});
  return id;
};
window.setInterval = function (fn, ms) {
  const id = _seq++;
  const every = Math.max(1, ms || 1);
  _timers.set(id, {at: _clockNow + every, fn: fn, every: every});
  return id;
};
window.clearTimeout = window.clearInterval = function (id) {
  _timers.delete(id);
};
window.requestAnimationFrame = function (fn) {
  const id = _seq++;
  _rafs.set(id, fn);
  return id;
};
window.cancelAnimationFrame = function (id) { _rafs.delete(id); };
try { performance.now = function () { return _clockNow; }; } catch (e) {
  window.__errs.push("clock: " + e);
}

function _runDue(limit) {
  let guard = 0;
  while (guard++ < 100000) {
    let bestId = null, best = null;
    _timers.forEach(function (t, id) {
      if (t.at <= limit && (!best || t.at < best.at)) { best = t; bestId = id; }
    });
    if (!best) return;
    _clockNow = Math.max(_clockNow, best.at);
    if (best.every) best.at += best.every; else _timers.delete(bestId);
    try { best.fn(); } catch (e) { window.__errs.push("timer: " + e); }
  }
}
window.__advance = function (ms) {
  const target = _clockNow + ms;
  while (_clockNow < target) {
    _clockNow = Math.min(target, _clockNow + 16);
    _runDue(_clockNow);
    const due = Array.from(_rafs.values());
    _rafs.clear();
    due.forEach(function (fn) {
      try { fn(_clockNow); } catch (e) { window.__errs.push("raf: " + e); }
    });
  }
};
window.__starveFrames = function () { _rafs.clear(); };

window.__themeFor = function (animation) {
  return {
    schema_version: 2, kind: "scripture", name: "an3_timing",
    canvas: {width: 1920, height: 1080, fit: "contain",
             background: "transparent"},
    containers: [{
      id: "main", type: "verse", visible: true, layer: 1,
      width: "100%", height: "100%", position: {anchor: "center"},
      opacity: 1, border: "4px solid #ffffff",
      blocks: {
        body: {visible: true, valign: "center", gap: 12},
        text: {visible: true, size: 64, color: "#ffffff", line_height: 1.2,
               text_align: "center", animation: animation},
      },
    }],
    animations: {},
  };
};

window.__play = function (def) {
  handlePayload({action: "clear"}, true);
  window.__theme = window.__themeFor({entry: def});
  handlePayload({action: "display", kind: "scripture", text: "Jesus wept.",
                 reference: "John 11:35", content_types: window.__contentTypes,
                 theme_data: window.__theme});
  return document.querySelector("#rc-cont-main .verse-text");
};

function _snapshot(type, duration, el) {
  const anims = el.getAnimations();
  const entry = {label: type + "@" + duration, type: type,
                 duration: duration, count: anims.length, ends: []};
  anims.forEach(function (a) {
    const timing = a.effect.getComputedTiming();
    entry.ends.push({duration: timing.duration, endTime: timing.endTime,
                     delay: a.effect.getTiming().delay});
  });
  anims.forEach(function (a) { try { a.finish(); } catch (e) {} });
  entry.opacity = getComputedStyle(el).opacity;
  entry.transform = getComputedStyle(el).transform;
  anims.forEach(function (a) { try { a.cancel(); } catch (e) {} });
  window.__log.push(entry);
}

window.__case = function (type, duration, extra) {
  const def = Object.assign({type: type, duration_ms: duration,
                             easing: "linear"}, extra || {});
  const el = window.__play(def);
  _snapshot(type, duration, el);
};

window.__outCase = function (duration) {
  handlePayload({action: "clear"}, true);
  window.__theme = window.__themeFor({
    out: {type: "fade_out", duration_ms: duration, easing: "linear"},
  });
  handlePayload({action: "display", kind: "scripture", text: "Jesus wept.",
                 reference: "John 11:35", content_types: window.__contentTypes,
                 theme_data: window.__theme});
  handlePayload({action: "out"});
  _snapshot("fade_out", duration,
            document.querySelector("#rc-cont-main .verse-text"));
};

window.__splitCase = function (duration) {
  const def = {
    type: "fade_in", duration_ms: duration, easing: "linear",
    keyframes: [{at: 0, opacity: 0}, {at: 100, opacity: "base"}],
  };
  handlePayload({action: "clear"}, true);
  window.__theme = window.__themeFor({entry: def});
  window.__theme.containers[0].blocks.text.animation.split = {
    by: "word", stagger_ms: 200,
  };
  handlePayload({action: "display", kind: "scripture", text: "one two three",
                 reference: "A 1:1", content_types: window.__contentTypes,
                 theme_data: window.__theme});
  const units = Array.from(document.querySelectorAll('[data-rc-unit="1"]'));
  const ends = [];
  units.forEach(function (unit) {
    unit.getAnimations().forEach(function (a) {
      ends.push(a.effect.getComputedTiming().endTime);
    });
  });
  window.__log.push({label: "split@" + duration, type: "split",
                     duration: duration, units: units.length, ends: ends});
  handlePayload({action: "clear"}, true);
};

window.__typewriterCase = function (duration) {
  const el = window.__play({
    type: "typewriter", duration_ms: duration, easing: "linear",
    reveal: "char", cursor: "none",
  });
  window.__starveFrames();
  window.__advance(duration - 1);
  const spans = Array.from(el.querySelectorAll("[data-rc-tw] span"));
  const before = spans.filter(s => s.style.visibility === "visible").length;
  window.__advance(1);
  const after = spans.filter(s => s.style.visibility === "visible").length;
  window.__log.push({label: "typewriter@" + duration, type: "typewriter",
                     duration: duration, total: spans.length,
                     before: before, after: after});
  handlePayload({action: "clear"}, true);
};

window.__run = function () {
  try {
    [50, 600, 3000].forEach(function (duration) {
      ["fade_in", "fade_up", "scale_up", "slide_up"].forEach(
        function (type) { window.__case(type, duration); });
      window.__outCase(duration);
      window.__case("custom", duration, {
        keyframes: [{at: 0, opacity: 0}, {at: 100, opacity: "base"}]});
      window.__typewriterCase(duration);
    });
    window.__splitCase(600);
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


@pytest.mark.skipif(
    __import__("tests.harness.display_page", fromlist=["CHROME"]).CHROME is None,
    reason="no Chrome installed")
@pytest.mark.parametrize(
    "renderer",
    __import__("tests.harness.display_page", fromlist=["RENDERERS"]).RENDERERS)
def test_duration_is_the_whole_run(renderer):
    from tests.harness.display_page import _drive

    import json

    from core import content_types

    driver = ("window.__contentTypes = "
              + json.dumps(content_types.renderer_registry()) + ";\n"
              + TIMING_DRIVER)
    log = _drive(renderer, driver=driver, budget_ms=25000)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    cases = [entry for entry in log.values() if "type" in entry]
    assert cases, "no timing case ran"
    for entry in cases:
        duration = entry["duration"]
        if entry["type"] == "typewriter":
            assert entry["before"] < entry["total"], entry
            assert entry["after"] == entry["total"], entry
            continue
        if entry["type"] == "split":
            assert entry["units"] > 1, entry
            # One frame of tolerance for float noise, never a whole stagger.
            assert all(end <= duration + 16 for end in entry["ends"]), entry
            continue
        assert entry["count"] >= 1, entry
        for end in entry["ends"]:
            assert abs(end["duration"] - duration) <= 1, (entry["type"], end)
            assert end["delay"] == 0, (entry["type"], end)
            assert abs(end["endTime"] - duration) <= 1, (entry["type"], end)
        if entry["type"] == "fade_out":
            assert float(entry["opacity"]) == 0, entry
        else:
            assert float(entry["opacity"]) == 1, entry


def _shown_panel(qapp, theme=None):
    from ui.widgets.theme_designer.animation_panel import AnimationPanel

    panel = AnimationPanel()
    panel.load_theme(theme or {
        "schema_version": 2, "kind": "scripture", "name": "an3",
        "containers": [{"id": "c1", "type": "verse",
                        "border": "2px solid #ffffff",
                        "blocks": {"text": {}}}],
    })
    panel.resize(420, 900)
    panel.show()
    qapp.processEvents()
    card = panel.card("entry")
    card.set_expanded(True)
    qapp.processEvents()
    return panel, card


def test_a_duration_drag_previews_the_document_before_release(qapp):
    from PyQt6.QtCore import QPoint, Qt
    from PyQt6.QtTest import QTest

    panel, card = _shown_panel(qapp)
    card.selector.set_value(("inline", "fade_in"), emit=True)
    qapp.processEvents()
    seen: list = []
    panel._document.previewed.connect(
        lambda paths, _source: seen.append(paths))

    field = card.duration
    start = field.value()
    QTest.mousePress(field._edit, Qt.MouseButton.LeftButton,
                     pos=QPoint(5, field._edit.height() // 2))
    QTest.mouseMove(field._edit, QPoint(65, field._edit.height() // 2))
    qapp.processEvents()
    slot = panel.theme()["containers"][0]["blocks"]["text"]["animation"]["entry"]
    in_flight = slot.get("duration_ms")
    assert in_flight is not None and in_flight != start, slot
    assert seen, "a drag must publish a preview"
    QTest.mouseRelease(field._edit, Qt.MouseButton.LeftButton,
                       pos=QPoint(65, field._edit.height() // 2))
    qapp.processEvents()
    committed = panel.theme()["containers"][0]["blocks"]["text"]["animation"]["entry"]
    assert committed.get("duration_ms") == in_flight, committed
    panel.close()


# ─── item 3: Delay is gone ────────────────────────────────────────────────

def test_the_registry_has_no_delay_parameter():
    from core import animation_registry as registry

    assert "delay_ms" not in registry.SLOT_PARAMS
    for spec in registry.ANIMATION_SPECS.values():
        assert "delay_ms" not in [param.key for param in spec.params], spec.type
    defaults = registry.runtime_defaults()
    assert "delay_ms" not in defaults


def test_the_normalizer_drops_delay_from_definitions_and_overrides():
    from core import theme_schema

    theme = {
        "schema_version": 2,
        "containers": [{
            "id": "c1", "type": "verse",
            "blocks": {"text": {"animation": {"entry": {
                "use": "slow", "delay_ms": 300, "duration_ms": 700}}}},
        }],
        "animations": {"slow": {
            "type": "fade_in", "duration_ms": 500, "delay_ms": 200,
            "easing": "linear"}},
    }
    resolved, report = theme_schema.normalize_theme(theme)
    slot = resolved["containers"][0]["blocks"]["text"]["animation"]["entry"]
    assert "delay_ms" not in slot, slot
    assert slot["duration_ms"] == 700, slot
    definition = resolved["animations"].get("slow", {})
    assert "delay_ms" not in definition, definition


def test_the_designer_has_no_delay_control(qapp):
    panel, card = _shown_panel(qapp)
    assert not hasattr(card, "delay"), "the card delay row is back"
    assert not hasattr(card, "delay_row"), "the card delay row is back"
    panel.select_element("border")
    qapp.processEvents()
    assert "delay_ms" not in panel._property_controls, \
        "the border.draw delay field is back"


def test_the_shared_animation_data_has_no_delay():
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    for rel in ("themes/_shared/animations.json",
                "docs/theme_schema_examples/shared/animations.json"):
        data = json.loads((root / rel).read_text())
        text = json.dumps(data.get("animations", data))
        assert "delay_ms" not in text, rel


# ─── item 4: Origin is gone ───────────────────────────────────────────────

def test_the_registry_has_no_origin_parameter():
    from core import animation_registry as registry

    for spec in registry.ANIMATION_SPECS.values():
        assert "origin" not in [param.key for param in spec.params], spec.type
    assert not hasattr(registry, "ORIGIN_VALUES")


def test_the_normalizer_drops_origin_and_keeps_centre_as_the_default():
    from core import theme_schema

    theme = {
        "schema_version": 2,
        "containers": [{
            "id": "c1", "type": "verse",
            "blocks": {"text": {"animation": {"entry": {
                "type": "scale_up", "duration_ms": 500,
                "origin": "top left"}}}},
        }],
    }
    resolved, _report = theme_schema.normalize_theme(theme)
    slot = resolved["containers"][0]["blocks"]["text"]["animation"]["entry"]
    assert "origin" not in slot, slot


def test_the_designer_has_no_origin_control(qapp):
    panel, card = _shown_panel(qapp)
    assert not hasattr(card, "origin"), "the card origin chips are back"
    assert not hasattr(card, "origin_row"), "the card origin chips are back"


def test_the_shared_animation_data_has_no_origin():
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    for rel in ("themes/_shared/animations.json",
                "docs/theme_schema_examples/shared/animations.json"):
        data = json.loads((root / rel).read_text())
        text = json.dumps(data.get("animations", data))
        assert "origin" not in text, rel


# ─── item 5: every animation is an editable copy in the theme ─────────────

def _entry_slot(theme):
    return theme["containers"][0]["blocks"]["text"]["animation"]["entry"]


def test_a_local_named_animation_becomes_an_inline_copy():
    from core import theme_schema

    theme = {
        "schema_version": 2,
        "containers": [{"id": "c1", "type": "verse",
                        "blocks": {"text": {"animation": {
                            "entry": {"use": "slow", "duration_ms": 700}}}}}],
        "animations": {"slow": {"type": "fade_in", "duration_ms": 500,
                                "easing": "linear"}},
    }
    resolved, _report = theme_schema.normalize_theme(theme)
    slot = _entry_slot(resolved)
    assert slot["type"] == "fade_in", slot
    assert slot["duration_ms"] == 700, slot
    assert resolved["animations"] == {}, resolved["animations"]


def test_a_builtin_reference_becomes_an_inline_copy():
    from core import theme_schema

    theme = {"schema_version": 2, "containers": [{
        "id": "c1", "type": "verse",
        "blocks": {"text": {"animation": {"entry": "fade_up"}}}}]}
    resolved, _report = theme_schema.normalize_theme(theme)
    slot = _entry_slot(resolved)
    assert slot["type"] == "fade_up", slot
    assert slot["duration_ms"] == 600, slot
    assert resolved["animations"] == {}, resolved["animations"]


def test_a_shared_reference_becomes_an_inline_copy():
    from core import theme_schema

    raw = {"schema_version": 2, "containers": [{
        "id": "c1", "type": "verse",
        "blocks": {"text": {"animation": {"entry": "verse_rise"}}}}]}
    shared = {"verse_rise": {"type": "fade_up", "duration_ms": 750,
                             "easing": "smooth"}}
    converted, count = theme_schema.inline_animation_references(
        raw, shared=shared)
    assert count == 1
    slot = _entry_slot(converted)
    assert slot == {"type": "fade_up", "duration_ms": 750,
                    "easing": "smooth"}, slot
    assert "animations" not in converted


def test_the_panel_shows_an_old_reference_as_an_editable_copy(qapp):
    from ui.widgets.theme_designer.param_form import ParamForm

    panel, card = _shown_panel(qapp, {
        "schema_version": 2, "kind": "scripture", "name": "old",
        "containers": [{"id": "c1", "type": "verse",
                        "blocks": {"text": {"animation": {
                            "entry": "typewriter"}}}}],
    })
    value = card.value()
    assert value["type"] == "typewriter", value
    assert card.findChild(ParamForm) is not None
    notes = [message.text() for message in card.findChildren(
        __import__("ui.theme_kit", fromlist=["InlineMessage"]).InlineMessage)]
    assert not any("Built-in" in text or "Stored in theme" in text
                   for text in notes), notes


def test_the_dropdown_lists_types_plainly(qapp):
    _panel, card = _shown_panel(qapp)
    options = list(card.selector._options)
    labels = [option.label for option in options if option.value]
    assert "Fade In" in labels, labels
    assert "Typewriter" in labels, labels
    assert not any(label.startswith("Inline ·") for label in labels), labels
    assert not any(option.group in ("Built-in", "Shared", "Inline custom")
                   for option in options), [o.group for o in options]


def test_choosing_an_animation_stores_an_editable_copy(qapp):
    panel, card = _shown_panel(qapp)
    card.selector.set_value(("inline", "fade_in"), emit=True)
    qapp.processEvents()
    slot = _entry_slot(panel.theme())
    assert slot["type"] == "fade_in", slot
    assert slot["duration_ms"] == 600, slot
    assert slot["easing"] == "ease-out", slot


def test_no_builtin_or_shared_animation_source_returns():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    source = ((root / "ui/theme_kit/animation_phase.py").read_text()
              + (root / "ui/widgets/theme_designer/animation_panel.py").read_text())
    for needle in ("Built-in", "Copy into theme", "Stored in theme animations",
                   "definitions_for", "builtins=", "Inline ·"):
        assert needle not in source, needle


# ─── item 6: animations follow direction ─────────────────────────────────

def _first_last(typ):
    from core import animation_registry as registry

    spec = registry.ANIMATION_SPECS[typ]
    frames = list(spec.keyframes)
    if not frames:
        frames = registry.default_definition(typ)["keyframes"]
    return frames[0], frames[-1]


def test_every_declared_role_matches_its_frames():
    from core import animation_registry as registry

    roles = {name: spec.role for name, spec in registry.ANIMATION_SPECS.items()}
    assert set(roles.values()) <= {"in", "out", "sustain"}, roles
    for typ, role in roles.items():
        if typ == "typewriter":
            # The reveal ends with every span visible (proved in the renderer).
            assert role == "in"
            continue
        first, last = _first_last(typ)
        if role == "in":
            assert (last.get("opacity", "base") in ("base", 1)
                    and last.get("translate_y", 0) == 0), (typ, last)
            assert (first.get("opacity", "base") == 0
                    or first.get("translate_y", 0) != 0), (typ, first)
        elif role == "out":
            assert (first.get("opacity", "base") in ("base", 1)
                    and first.get("translate_y", 0) == 0), (typ, first)
            assert (last.get("opacity", "base") == 0
                    or last.get("translate_y", 0) != 0), (typ, last)
        else:
            assert first == last, (typ, first, last)


def test_a_phase_offers_only_its_role_and_element(qapp):
    panel, _card = _shown_panel(qapp)
    entry = panel.offered_animations("entry")
    assert "fade_in" in entry and "fade_out" not in entry, entry
    out = panel.offered_animations("out")
    assert "fade_out" in out and "fade_in" not in out, out
    assert "typewriter" not in out, out

    panel.select_element("border")
    qapp.processEvents()
    border_entry = panel.offered_animations("entry")
    assert "fade_in" in border_entry, border_entry
    assert "fade_up" not in border_entry, border_entry


def test_the_normalizer_drops_a_slot_with_the_wrong_role():
    from core import theme_schema

    theme = {
        "schema_version": 2,
        "containers": [{
            "id": "c1", "type": "verse",
            "blocks": {"text": {"animation": {
                "entry": "fade_out",
                "out": {"type": "fade_in", "duration_ms": 400},
            }}},
        }],
    }
    resolved, report = theme_schema.normalize_theme(theme)
    animation = resolved["containers"][0]["blocks"]["text"]["animation"]
    assert "entry" not in animation, animation
    assert "out" not in animation, animation
    joined = "\n".join(report.notes)
    assert "in" in joined and "out" in joined, report.notes


def test_the_renderer_ignores_a_stray_wrong_role():
    from tests.harness.display_page import CHROME, RENDERERS, _drive

    if CHROME is None:
        pytest.skip("no Chrome installed")
    driver = r"""
window.__log = []; window.__errs = [];
window.__case = function (type, phase, duration) {
  const def = {type: type, duration_ms: duration, easing: "linear"};
  const animation = {};
  animation[phase] = def;
  window.__theme = {
    schema_version: 2, kind: "scripture", name: "role",
    canvas: {width: 1920, height: 1080, fit: "contain",
             background: "transparent"},
    containers: [{id: "main", type: "verse", visible: true, layer: 1,
      width: "100%", height: "100%", position: {anchor: "center"},
      opacity: 1, blocks: {
        body: {visible: true, valign: "center", gap: 12},
        text: {visible: true, size: 64, color: "#ffffff", line_height: 1.2,
               text_align: "center", animation: animation}}}]};
  handlePayload({action: "clear"}, true);
  handlePayload({action: "display", kind: "scripture", text: "Jesus wept.",
                 reference: "John 11:35", content_types: window.__contentTypes,
                 theme_data: window.__theme});
  const el = document.querySelector("#rc-cont-main .verse-text");
  window.__log.push({label: type + "-" + phase,
                     animations: el ? el.getAnimations().length : -1});
};
window.__run = function () {
  window.__case("fade_out", "entry", 600);
  window.__case("fade_in", "out", 600);
  window.__case("fade_in", "entry", 600);
  const tag = document.createElement("script");
  tag.type = "text/plain"; tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify(window.__log);
  document.body.appendChild(tag);
};
"""
    import json

    from core import content_types

    driver = ("window.__contentTypes = "
              + json.dumps(content_types.renderer_registry()) + ";\n" + driver)
    for renderer in RENDERERS:
        log = _drive(renderer, driver=driver, budget_ms=15000)
        assert log["fade_out-entry"]["animations"] == 0, log
        assert log["fade_in-out"]["animations"] == 0, log
        assert log["fade_in-entry"]["animations"] >= 1, log


# ─── item 7: one container selection ──────────────────────────────────────

def _two_container_theme() -> dict:
    return {
        "schema_version": 2, "kind": "scripture", "name": "two",
        "containers": [
            {"id": "c1", "label": "Verse", "type": "verse", "layer": 1,
             "blocks": {"text": {}}},
            {"id": "c2", "label": "Reference", "type": "verse", "layer": 2,
             "blocks": {"text": {}}},
        ],
    }


def test_the_picker_shows_and_selects_containers(qapp):
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest

    panel, _card = _shown_panel(qapp, _two_container_theme())
    strip = panel.container_strip()
    assert strip.selected_id() == "c1"
    assert "Verse" in panel._picker_caption.text()
    picked: list[str] = []
    panel.container_selected.connect(picked.append)
    row = next(row for row in strip.body.rows if row.box().id == "c2")
    QTest.mouseClick(row, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    assert picked == ["c2"], picked
    panel.set_container("c2")
    qapp.processEvents()
    assert strip.selected_id() == "c2"
    assert "Reference" in panel._picker_caption.text()


def test_a_group_selection_changes_no_group_and_offers_the_picker(qapp):
    panel, _card = _shown_panel(qapp, _two_container_theme())
    before = panel.theme()
    panel.set_group("c1")
    qapp.processEvents()
    assert "containers, not groups" in panel._picker_caption.text()
    assert panel._target_row.isHidden()
    assert panel.theme() == before
    assert panel.container_strip().isVisible()


def test_replay_names_the_selected_container(qapp):
    panel, card = _shown_panel(qapp, _two_container_theme())
    panel.set_container("c2")
    card = panel.card("entry")
    card.set_value({"type": "fade_in", "duration_ms": 600})
    card.changed.emit(card.value())
    qapp.processEvents()
    seen: list = []
    panel.replay_requested.connect(seen.append)
    panel.card("entry")._on_replay()
    assert seen == [("entry", "text", "c2")], seen


def test_replay_previews_only_the_selected_container():
    from tests.harness.display_page import CHROME, RENDERERS, _drive

    if CHROME is None:
        pytest.skip("no Chrome installed")
    driver = r"""
window.__log = [];
const animation = {entry: {type: "fade_in", duration_ms: 600,
                           easing: "linear"}};
window.__theme = {
  schema_version: 2, kind: "scripture", name: "replay",
  canvas: {width: 1920, height: 1080, fit: "contain",
           background: "transparent"},
  containers: [
    {id: "c1", type: "verse", visible: true, layer: 1, width: "100%",
     height: "100%", position: {anchor: "center"}, opacity: 1,
     blocks: {body: {visible: true}, text: {visible: true, size: 64,
       color: "#fff", animation: animation}}},
    {id: "c2", type: "verse", visible: true, layer: 2, width: "100%",
     height: "100%", position: {anchor: "center"}, opacity: 1,
     blocks: {body: {visible: true}, text: {visible: true, size: 64,
       color: "#fff", animation: animation}}}
  ]};
window.__run = function () {
  try {
  handlePayload({action: "display", kind: "scripture", text: "Jesus wept.",
                 reference: "John 11:35",
                 content_types: window.__contentTypes,
                 theme_data: window.__theme});
  handlePayload({action: "clear"}, true);
  previewReplay("entry", {action: "display", kind: "scripture",
                          text: "Jesus wept.", reference: "John 11:35",
                          content_types: window.__contentTypes,
                          theme_data: window.__theme},
                null, "text", "c2");
  const count = id => document.getElementById(id)
    .querySelector(".verse-text").getAnimations().length;
  window.__log.push({label: "counts", c1: count("rc-cont-c1"),
                     c2: count("rc-cont-c2")});
  } catch (e) { window.__log.push({label: "error", text: String(e)}); }
  const tag = document.createElement("script");
  tag.type = "text/plain"; tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify(window.__log);
  document.body.appendChild(tag);
};
"""
    import json

    from core import content_types

    driver = ("window.__contentTypes = "
              + json.dumps(content_types.renderer_registry()) + ";\n" + driver)
    for renderer in RENDERERS:
        log = _drive(renderer, driver=driver, budget_ms=15000)
        assert log["counts"]["c1"] == 0, log
        assert log["counts"]["c2"] >= 1, log


# ─── item 8: only elements that exist ─────────────────────────────────────

def _chip_ids(panel):
    return [chip.option().value for chip in panel.element_chips()._chips]


def _element_theme(*, type_value="verse", border="none", text_visible=True,
                   text_animation=None) -> dict:
    text = {"visible": text_visible}
    if text_animation is not None:
        text["animation"] = text_animation
    return {
        "schema_version": 2, "kind": "scripture", "name": "elements",
        "containers": [{"id": "c1", "label": "Verse", "type": type_value,
                        "border": border, "blocks": {"text": text}}],
    }


def test_the_border_chip_hides_when_no_border_is_drawn(qapp):
    panel, _card = _shown_panel(qapp, _element_theme(border="none"))
    assert "border" not in _chip_ids(panel)
    assert "text" in _chip_ids(panel)
    # One element only: no chooser at all.
    assert panel._target_row.isHidden()


def test_the_text_chip_hides_when_the_type_is_none(qapp):
    panel, _card = _shown_panel(
        qapp, _element_theme(type_value="none", border="2px solid #ffffff"))
    assert "text" not in _chip_ids(panel)
    assert "border" in _chip_ids(panel)
    assert panel._target_row.isHidden()


def test_nothing_to_animate_shows_one_short_line(qapp):
    from ui.theme_kit import InlineMessage
    from ui.widgets.theme_designer.animation_panel import AnimationPanel

    panel = AnimationPanel()
    panel.load_theme(_element_theme(type_value="none", border="none"))
    panel.resize(420, 900)
    panel.show()
    qapp.processEvents()
    assert panel._target_row.isHidden()
    lines = [m.text() for m in panel.findChildren(InlineMessage)]
    assert "Nothing to animate in this container." in lines, lines


def test_a_hidden_element_keeps_its_stored_settings_but_does_not_play(qapp):
    from core import theme_schema

    stored = {"entry": {"type": "fade_in", "duration_ms": 500}}
    panel, _card = _shown_panel(qapp, _element_theme(
        type_value="none", border="2px solid #ffffff",
        text_animation=stored))
    kept = panel.theme()["containers"][0]["blocks"]["text"]["animation"]
    assert kept == stored, kept
    resolved, _report = theme_schema.normalize_theme(panel.theme())
    assert "animation" not in resolved["containers"][0]["blocks"]["text"]


def test_turning_the_border_on_brings_the_chip_back(qapp):
    panel, _card = _shown_panel(qapp, _element_theme(border="none"))
    assert "border" not in _chip_ids(panel)
    # The border comes from another panel (the left editor), not this one.
    panel._document.set(("containers", 0, "border"), "2px solid #ffffff")
    qapp.processEvents()
    assert "border" in _chip_ids(panel)
    assert not panel._target_row.isHidden()


# ─── item 9: a reliable Duration box ──────────────────────────────────────

def _duration_card(qapp):
    panel, card = _shown_panel(qapp)
    card.selector.set_value(("inline", "fade_in"), emit=True)
    qapp.processEvents()
    return panel, panel.card("entry")


def _type_duration(qapp, field, text):
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest

    QTest.mouseDClick(field._edit, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    field._edit.selectAll()
    QTest.keyClicks(field._edit, text)
    QTest.keyClick(field._edit, Qt.Key.Key_Return)
    qapp.processEvents()


def _slot_duration(panel):
    slot = panel.theme()["containers"][0]["blocks"]["text"]["animation"]["entry"]
    return slot.get("duration_ms")


def test_typed_duration_snaps_clamps_and_never_jumps_while_typing(qapp):
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest

    panel, card = _duration_card(qapp)
    field = card.duration
    before = _slot_duration(panel)

    QTest.mouseDClick(field._edit, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    field._edit.selectAll()
    QTest.keyClicks(field._edit, "637")
    qapp.processEvents()
    # Typing alone writes nothing and shows exactly what was typed.
    assert field._edit.text() == "637"
    assert _slot_duration(panel) == before
    QTest.keyClick(field._edit, Qt.Key.Key_Return)
    qapp.processEvents()
    assert field.value() == 650, field.value()
    assert _slot_duration(panel) == 650

    _type_duration(qapp, card.duration, "9999")
    assert card.duration.value() == 3000
    assert _slot_duration(panel) == 3000

    _type_duration(qapp, card.duration, "-10")
    assert card.duration.value() == 50
    assert _slot_duration(panel) == 50

    previous = card.duration.value()
    _type_duration(qapp, card.duration, "not a number")
    assert card.duration.value() == previous
    assert _slot_duration(panel) == previous


def test_arrows_and_wheel_move_by_fifty(qapp):
    from PyQt6.QtCore import QPoint, QPointF, Qt
    from PyQt6.QtGui import QWheelEvent
    from PyQt6.QtTest import QTest

    panel, card = _duration_card(qapp)
    field = card.duration
    start = field.value()
    QTest.keyClick(field._edit, Qt.Key.Key_Up)
    qapp.processEvents()
    assert field.value() == start + 50
    QTest.keyClick(field._edit, Qt.Key.Key_Down)
    qapp.processEvents()
    assert field.value() == start

    field._edit.setFocus()
    qapp.processEvents()
    event = QWheelEvent(
        QPointF(10, 10), QPointF(10, 10), QPoint(0, 0), QPoint(0, 120),
        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase, False)
    qapp.sendEvent(field._edit, event)
    qapp.processEvents()
    assert field.value() == start + 50
    assert _slot_duration(panel) == start + 50


def test_a_duration_burst_is_one_undo_entry(qapp):
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest

    panel, card = _duration_card(qapp)
    field = card.duration
    start = field.value()
    for _ in range(4):
        QTest.keyClick(field._edit, Qt.Key.Key_Up)
        qapp.processEvents()
    assert field.value() == start + 200
    document = panel._document
    document.undo()
    qapp.processEvents()
    assert _slot_duration(panel) == start


def test_the_duration_box_is_disabled_with_no_animation(qapp):
    panel, card = _shown_panel(qapp)
    assert not card.duration.isEnabled()
    assert not card.duration_row.isEnabled()


# ─── item 10: one Reveal ──────────────────────────────────────────────────

def test_typewriter_has_one_reveal_control(qapp):
    from ui.widgets.theme_designer.param_form import ParamForm

    panel, card = _shown_panel(qapp, {
        "schema_version": 2, "kind": "scripture", "name": "tw",
        "containers": [{"id": "c1", "type": "verse", "border": "2px solid #fff",
                        "blocks": {"text": {}}}],
    })
    card.selector.set_value(("inline", "typewriter"), emit=True)
    qapp.processEvents()
    card = panel.card("entry")
    assert not hasattr(card, "tw_reveal"), "the second Reveal is back"
    form = card.findChild(ParamForm)
    assert form is not None
    control = form.control_for("reveal")
    assert control is not None
    values = [option.value for option in control._options]
    assert values == ["char", "word"], values


# ─── item 11: guards ─────────────────────────────────────────────────────

def test_no_hardcoded_animation_list_returns():
    import inspect

    from core import animation_definitions
    from core import animation_registry as registry
    from ui.theme_kit import animation_phase, split_editor
    from ui.widgets.theme_designer import animation_panel

    # One list: the registry's order, with no type dropped by hand.
    assert animation_phase.INLINE_TYPES == tuple(registry.ANIMATION_TYPES)
    source = (inspect.getsource(animation_phase)
              + inspect.getsource(split_editor)
              + inspect.getsource(animation_panel))
    # Definitions with a dedicated editor (a cursor part, a timeline) are
    # allowed their own controls; every other animation must not be named.
    special = {definition.id
               for definition in animation_definitions.definitions().values()
               if definition.cursor
               or any(param["type"] == "keyframes"
                      for param in definition.custom)}
    for name in set(registry.ANIMATION_TYPES) - special:
        assert f'"{name}"' not in source, name


def test_the_renderer_ignores_a_stray_delay_and_origin():
    from tests.harness.display_page import CHROME, RENDERERS, _drive

    if CHROME is None:
        pytest.skip("no Chrome installed")
    driver = r"""
window.__log = [];
window.__run = function () {
  const animation = {entry: {type: "fade_in", duration_ms: 600,
                             delay_ms: 250, origin: "top left",
                             easing: "linear"}};
  window.__theme = {
    schema_version: 2, kind: "scripture", name: "stray",
    canvas: {width: 1920, height: 1080, fit: "contain",
             background: "transparent"},
    containers: [{id: "main", type: "verse", visible: true, layer: 1,
      width: "100%", height: "100%", position: {anchor: "center"},
      opacity: 1, blocks: {
        body: {visible: true, valign: "center", gap: 12},
        text: {visible: true, size: 64, color: "#ffffff", line_height: 1.2,
               text_align: "center", animation: animation}}}]};
  handlePayload({action: "display", kind: "scripture", text: "Jesus wept.",
                 reference: "John 11:35",
                 content_types: window.__contentTypes,
                 theme_data: window.__theme});
  const el = document.querySelector("#rc-cont-main .verse-text");
  const anims = el.getAnimations();
  window.__log.push({label: "timing", ends: anims.map(a => {
    const t = a.effect.getComputedTiming();
    return {duration: t.duration, endTime: t.endTime,
            delay: a.effect.getTiming().delay};
  }), transformOrigin: getComputedStyle(el).transformOrigin});
  const tag = document.createElement("script");
  tag.type = "text/plain"; tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify(window.__log);
  document.body.appendChild(tag);
};
"""
    import json

    from core import content_types

    driver = ("window.__contentTypes = "
              + json.dumps(content_types.renderer_registry()) + ";\n" + driver)
    for renderer in RENDERERS:
        log = _drive(renderer, driver=driver, budget_ms=15000)
        for end in log["timing"]["ends"]:
            assert end["delay"] == 0, end
            assert abs(end["duration"] - 600) <= 1, end
            assert abs(end["endTime"] - 600) <= 1, end
