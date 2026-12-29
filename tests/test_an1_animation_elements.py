"""AN1: the element registry is the only place elements and their animations
are declared, and the animation UI is built from it.

One registry (`core.animation_elements`) says which elements exist and which
animations each supports. The Designer chips, the phase-card animation lists,
the schema normalizer and the renderer lookup all read it.
"""
from __future__ import annotations

import ast
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from core import animation_elements as elements  # noqa: E402
from core import animation_registry as registry  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication([])
    return _QAPP


@pytest.fixture(autouse=True)
def _clean_registry():
    yield
    elements.reset_registry()


# ─── the registry itself ────────────────────────────────────────────────────

def test_only_text_and_border_are_elements():
    assert [element.id for element in elements.all_elements()] == [
        elements.TEXT, elements.BORDER]
    assert elements.get(elements.TEXT).label == "Text"
    assert elements.get(elements.BORDER).label == "Border"


def test_text_offers_typewriter_and_border_does_not():
    text = elements.animations_for(elements.TEXT)
    border = elements.animations_for(elements.BORDER)
    assert "typewriter" in text
    assert "typewriter" not in border
    # A border is a line: drawing it is its own pair of definitions.
    assert "border_draw_in" in border and "border_draw_out" in border
    assert "border_draw_in" not in text
    # Every definition that declares text can move it.
    from core import animation_definitions
    for definition in animation_definitions.definitions().values():
        if "text" in definition.elements:
            assert definition.id in text, definition.id


def test_every_registered_slot_animation_declares_its_elements():
    declared = elements.declared_slot_animations()
    assert set(declared) == set(registry.ANIMATION_SPECS), (
        "an ANIMATION_SPECS entry has no element declaration")


def test_typewriter_is_not_offered_on_out_phases():
    from core.animation_registry import role_fits, role_for

    assert role_for("typewriter") == "in"
    assert not role_fits("in", "out")
    assert not role_fits("in", "transition_out")
    assert role_fits("in", "entry")
    # Roles, not elements, decide the phase now.
    assert not role_fits(role_for("fade_in"), "out")


def test_a_throwaway_element_and_animation_come_from_the_registry_only(qapp):
    from ui.widgets.theme_designer.animation_panel import AnimationPanel

    doodle = elements.ElementSpec(
        "doodle", "Doodle", target="text",
        empty_note="Nothing to doodle.")
    elements.register_element(doodle)
    elements.register_animation("fade_in", (elements.TEXT, "doodle"),
                                replace=True)

    panel = AnimationPanel()
    panel.load_theme({
        "schema_version": 2,
        "containers": [{"id": "c1", "type": "verse",
                        "blocks": {"text": {}}}],
    })
    qapp.processEvents()

    assert "doodle" in [chip.option().value for chip in panel.element_chips()._chips]
    panel.select_element("doodle")
    assert "fade_in" in panel.offered_animations("entry")
    assert "typewriter" not in panel.offered_animations("entry")
    panel.deleteLater()


# ─── no second list outside the registry ────────────────────────────────────

_REGISTRY_FILES = {
    ROOT / "core" / "animation_elements.py",
    ROOT / "core" / "animation_registry.py",
    # The declarative definitions are the registry's data (AN4).
    ROOT / "core" / "animation_builtins.py",
    ROOT / "core" / "animation_definitions.py",
}
#: Files that predate the registry and are not part of the animation model.
_DEAD_FILES: set = set()


def _literal_names(node):
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        values = []
        for item in node.elts:
            if isinstance(item, ast.Constant) and isinstance(item.value, str):
                values.append(item.value)
            else:
                return None
        return values
    return None


def test_no_element_or_animation_list_lives_outside_the_registry():
    """A literal list of animation or element ids outside the registry fails."""
    animation_ids = set(registry.ANIMATION_SPECS) | {"shadow.bloom"}
    element_ids = set(elements.element_ids())
    offenders = []
    for path in sorted((ROOT / "core").rglob("*.py")) + sorted(
            (ROOT / "ui").rglob("*.py")):
        if path in _REGISTRY_FILES or path in _DEAD_FILES:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            values = _literal_names(node)
            if not values or len(values) < 2:
                continue
            if set(values) <= animation_ids:
                offenders.append((str(path.relative_to(ROOT)), values))
            elif set(values) <= element_ids and len(values) > 1:
                offenders.append((str(path.relative_to(ROOT)), values))
    assert offenders == [], (
        "declare these in core/animation_elements.py instead: "
        + repr(offenders))


# ─── item 2: chips ─────────────────────────────────────────────────────────

def _panel(qapp, theme=None):
    from ui.widgets.theme_designer.animation_panel import AnimationPanel

    panel = AnimationPanel()
    panel.load_theme(theme or {
        "schema_version": 2,
        "containers": [
            {"id": "c1", "type": "verse", "border": "2px solid #fff",
             "blocks": {"text": {}}},
            {"id": "c2", "type": "verse", "border": "none",
             "blocks": {"text": {}}},
        ],
    })
    qapp.processEvents()
    return panel


def _click_chip(qapp, panel, value):
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest

    chip = next(chip for chip in panel.element_chips()._chips
                if chip.option().value == value)
    QTest.mouseClick(chip, Qt.MouseButton.LeftButton,
                     pos=chip.rect().center())
    qapp.processEvents()


def test_chips_are_single_select_and_default_to_text(qapp):
    panel = _panel(qapp)
    values = [option.value for option in panel.element_chips().options()]
    assert values == [elements.TEXT, elements.BORDER]
    assert panel.element() == elements.TEXT
    panel.deleteLater()


def test_clicking_a_chip_switches_what_the_phase_cards_edit(qapp):
    panel = _panel(qapp)
    assert set(panel._cards) == {"entry", "transition_in", "sustain",
                                "transition_out", "out"}
    _click_chip(qapp, panel, elements.BORDER)
    assert panel.element() == elements.BORDER
    # Border has no split editor; Text does. Neither has a track section.
    assert not hasattr(panel, "_property_section")
    assert panel._split_section is None
    _click_chip(qapp, panel, elements.TEXT)
    assert panel.element() == elements.TEXT
    assert not hasattr(panel, "_property_section")
    assert panel._split_section is not None
    panel.deleteLater()


def test_the_chip_follows_the_element_the_container_has(qapp):
    panel = _panel(qapp)
    _click_chip(qapp, panel, elements.BORDER)
    # c2 draws no border: Border is not offered, Text is the only element.
    panel.set_container("c2")
    qapp.processEvents()
    assert panel.element() == elements.TEXT
    assert panel._target_row.isHidden()
    # Back on c1 both exist again; the last choice (Text) stays selected.
    panel.set_container("c1")
    qapp.processEvents()
    assert panel.element() == elements.TEXT
    assert not panel._target_row.isHidden()
    _click_chip(qapp, panel, elements.BORDER)
    assert panel.element() == elements.BORDER
    panel.deleteLater()


def test_play_button_previews_the_selected_element(qapp):
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest

    panel = _panel(qapp)
    seen = []
    panel.replay_requested.connect(seen.append)
    _click_chip(qapp, panel, elements.BORDER)
    card = panel.card("entry")
    card.set_value("fade_in")
    card.changed.emit(card.value())
    qapp.processEvents()
    card = panel.card("entry")
    QTest.mouseClick(card.replay_button, Qt.MouseButton.LeftButton,
                     pos=card.replay_button.rect().center())
    qapp.processEvents()
    assert seen == [("entry", elements.BORDER, "c1")]
    panel.deleteLater()


def test_an_element_that_draws_nothing_is_not_offered(qapp):
    panel = _panel(qapp)
    # Container c1 has a real border: both elements exist.
    assert {chip.option().value for chip in panel.element_chips()._chips} == {
        elements.TEXT, elements.BORDER}
    panel.set_container("c2")
    qapp.processEvents()
    # c2 draws no border, so Border is not offered and the chooser is gone.
    assert {chip.option().value for chip in panel.element_chips()._chips} == {
        elements.TEXT}
    assert panel._target_row.isHidden()
    panel.deleteLater()


def test_split_caption_is_named_from_the_registry():
    from ui.widgets.theme_designer.animation_panel import AnimationPanel

    assert AnimationPanel.split_caption() == "Split applies to Text."


def test_motion_is_reachable_with_either_chip(qapp):
    panel = _panel(qapp)
    for element in (elements.TEXT, elements.BORDER):
        _click_chip(qapp, panel, element)
        for key in ("in_out", "transition", "sustain_when_cloaked"):
            control = panel.motion_control(key)
            assert control is not None, (element, key)
            assert control.isVisibleTo(panel), (element, key)
        assert panel.motion_control("deck_steps") is None
        assert panel.motion_offset_field() is not None
    panel.deleteLater()


# ─── item 3: the list follows the element, stored data stays valid ────────

def _normalize(theme):
    from core import theme_schema as schema

    return schema.normalize_theme(theme, kind="scripture", name="an1")


def _base_theme(**container):
    data = {
        "schema_version": 2,
        "name": "an1",
        "containers": [{"id": "c1", "type": "verse",
                        "border": "2px solid #ffffff",
                        "blocks": {"text": {}}}],
    }
    data["containers"][0].update(container)
    return data


def test_border_cannot_run_typewriter_on_load():
    theme = _base_theme(animation={"entry": {
        "type": "typewriter", "duration_ms": 500}})
    resolved, report = _normalize(theme)
    assert "entry" not in resolved["containers"][0].get("animation", {})
    assert any("cannot run" in note for note in report.notes), report.notes


def test_border_keeps_a_box_animation_on_load():
    theme = _base_theme(animation={"entry": {"type": "fade_in",
                                            "duration_ms": 500}})
    resolved, _report = _normalize(theme)
    assert resolved["containers"][0]["animation"]["entry"]["type"] == "fade_in"


def test_a_stored_border_track_converts_to_a_slot():
    theme = _base_theme(animation={"properties": {
        "border.draw": {"phase": "entry"},
        "shadow.bloom": {"phase": "entry"},
    }})
    resolved, _report = _normalize(theme)
    animation = resolved["containers"][0]["animation"]
    assert "properties" not in animation
    assert animation["entry"]["type"] == "border_draw_in"


def test_text_keeps_typewriter_and_split_but_not_border_tracks():
    theme = _base_theme(blocks={"text": {"animation": {
        "entry": {"type": "typewriter", "duration_ms": 400},
        "split": {"by": "word"},
        "properties": {"border.draw": {"phase": "entry"}},
    }}})
    resolved, _report = _normalize(theme)
    animation = resolved["containers"][0]["blocks"]["text"]["animation"]
    assert animation["entry"]["type"] == "typewriter"
    assert animation["split"]["by"] == "word"
    assert "properties" not in animation


def test_a_named_definition_is_checked_after_the_library_resolves():
    theme = _base_theme(animation={"entry": "typing"})
    theme["animations"] = {"typing": {"type": "typewriter",
                                     "duration_ms": 500}}
    resolved, report = _normalize(theme)
    assert "entry" not in resolved["containers"][0].get("animation", {})
    assert any("cannot run" in note for note in report.notes), report.notes

    theme = _base_theme(blocks={"text": {"animation": {"entry": "typing"}}})
    theme["animations"] = {"typing": {"type": "typewriter",
                                     "duration_ms": 500}}
    resolved, _report = _normalize(theme)
    slot = resolved["containers"][0]["blocks"]["text"]["animation"]["entry"]
    assert slot["type"] == "typewriter", slot
    assert slot["duration_ms"] == 500, slot


def test_the_designer_shows_an_unsupported_stored_animation_as_none(qapp):
    theme = _base_theme(animation={"entry": {
        "type": "typewriter", "duration_ms": 500}})
    panel = _panel(qapp, theme)
    _click_chip(qapp, panel, elements.BORDER)
    assert panel.card("entry").value() in (None, "none")
    panel.deleteLater()


# ─── item 5: Motion is not an element animation ──────────────────────────

def test_motion_is_the_first_section_and_editable_with_either_chip(qapp):
    panel = _panel(qapp)
    for element in (elements.TEXT, elements.BORDER):
        _click_chip(qapp, panel, element)
        first = panel._layout.itemAt(0).widget()
        assert first is panel._motion_section, element
        panel.motion_control("transition").set_value("overlap", emit=True)
        assert panel.theme()["motion"]["transition"] == "overlap"
        panel.motion_offset_field().set_value(320, emit=True)
        assert panel.theme()["motion"]["overlap_in_offset_ms"] == 320
    panel.deleteLater()


def test_motion_is_reachable_without_a_v2_container(qapp):
    panel = _panel(qapp, {"animations": {}})
    assert panel._container() is None
    assert panel.motion_control("in_out") is not None
    assert panel.motion_offset_field() is not None
    panel.deleteLater()


# ─── item 6: every phase, every chip, against the registry ────────────────

def _offered_everywhere(panel, phase):
    card = panel.card(phase)
    values = set()
    for option in card._selector_options():
        value = option.value
        if isinstance(value, tuple):
            value = value[1]
        if value:
            values.add(value)
    return values


def test_each_of_the_five_phases_offers_exactly_its_role_and_element(qapp):
    from core.animation_registry import role_fits, role_for
    from ui.widgets.theme_designer.animation_panel import PHASE_ROLES

    panel = _panel(qapp)
    phases = ("entry", "transition_in", "sustain", "transition_out", "out")
    for element in (elements.TEXT, elements.BORDER):
        _click_chip(qapp, panel, element)
        for phase in phases:
            expected = {name for name in elements.slot_animations_for(element)
                        if role_fits(role_for(name), PHASE_ROLES[phase])}
            offered = _offered_everywhere(panel, phase)
            assert offered == expected, (element, phase,
                                         offered ^ expected)
            assert ("typewriter" in offered) == (
                element == elements.TEXT and phase in ("entry",
                                                       "transition_in"))
    panel.deleteLater()


def test_a_border_offers_its_draw_definitions_and_text_does_not(qapp):
    panel = _panel(qapp)
    _click_chip(qapp, panel, elements.BORDER)
    entry = panel.offered_animations("entry")
    out = panel.offered_animations("out")
    assert "border_draw_in" in entry and "border_draw_out" not in entry
    assert "border_draw_out" in out and "border_draw_in" not in out
    _click_chip(qapp, panel, elements.TEXT)
    assert "border_draw_in" not in panel.offered_animations("entry")
    panel.deleteLater()


def test_a_container_with_no_text_offers_no_text(qapp):
    from ui.theme_kit import InlineMessage

    panel = _panel(qapp, {
        "schema_version": 2,
        "containers": [{"id": "c1", "type": "none", "blocks": {"text": {}}}],
    })
    assert {chip.option().value for chip in panel.element_chips()._chips} == set()
    notes = [note.text() for note in panel.findChildren(InlineMessage)
             if note.isVisibleTo(panel)]
    assert "Nothing to animate in this container." in notes, notes
    panel.deleteLater()
