"""AN2: every Theme Designer parameter has real help, and no tip echoes a label.

Builds the real property editor (all pages, both the left panel and the Stage
text panel) and the animation panel (both chips), collects every PropertyRow
and checks that its help key resolves to a plain-language entry in the one
catalog. Rows in the Effects section are excluded: that section is out of
scope and keeps its existing tooltips.
"""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from ui.theme_kit import PropertyRow, parameter_help  # noqa: E402
from tools.parameter_help_doc import collect, render  # noqa: E402

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication([])
    return _QAPP


def test_every_visible_parameter_row_has_good_help(qapp):
    """The catalog completeness gate for every visible row (Effects out).

    Fails on a row with no key, empty help, help that only repeats the label,
    help over the length cap, an em dash, or a word from the jargon list.
    """
    rows = collect(qapp)
    assert rows, "the inventory found no rows"
    no_key = sorted(f"{row.label()}" for row in rows if not row.help_key())
    assert no_key == [], no_key
    bad = {row.help_key(): parameter_help.help_problems(
        row.help_key(), row.label()) for row in rows}
    bad = {key: problems for key, problems in bad.items() if problems}
    assert bad == {}, bad


def test_every_help_key_resolves(qapp):
    rows = collect(qapp)
    unresolved = sorted({row.help_key() for row in rows
                         if row.help_key()
                         and not parameter_help.lookup(row.help_key())})
    assert unresolved == [], unresolved


def test_no_tooltip_echoes_its_label(qapp):
    echoes = []
    for row in collect(qapp):
        tip = row._label_tooltip().strip()
        if tip and tip.splitlines()[0].strip().lower() == row.label().strip().lower():
            echoes.append((row.label(), row.help_key(), tip))
    assert echoes == [], echoes


def test_control_tooltips_never_echo_a_label():
    """The stray label-echo tips on controls, not just rows."""
    from ui.theme_kit.anchor_picker import AnchorPicker

    picker = AnchorPicker("top_left", allow_fill=False)
    tip = picker.property("_rc_kit_tooltip")
    assert not (callable(tip) and tip() == "Top Left")


def test_the_generated_help_doc_is_current(qapp):
    from tools import parameter_help_doc

    current = (parameter_help_doc.OUT.read_text()
               if parameter_help_doc.OUT.exists() else "")
    assert current == render(qapp), (
        "docs/parameter_help.md is stale; run tools/parameter_help_doc.py")


def test_effects_section_keeps_its_old_tooltip(qapp):
    """Effects is out of scope: its rows keep the pre-AN2 label tip."""
    from tools.parameter_help_doc import _theme
    from ui.widgets.theme_designer.document import ThemeDocument
    from ui.widgets.theme_designer.property_editor import ThemePropertyEditor

    editor = ThemePropertyEditor()
    editor.bind_document(ThemeDocument(_theme()))
    editor.set_selected_container("verse")
    editor._pages.set_value("container", emit=True)
    qapp.processEvents()
    rows = {row.help_key(): row for row in editor.findChildren(PropertyRow)
            if row.parent() is not None}
    shadow = rows.get("containers.box_shadow")
    assert shadow is not None
    assert shadow._label_tooltip() == "Shadow"
    editor.deleteLater()


# ─── registries bring their own help ───────────────────────────────────────

def test_a_throwaway_content_type_shows_its_help(qapp):
    from core import content_types

    content_types.register(content_types.ContentType(
        "probe", "Probe", (), None, help="Shows a probe for the test."))
    try:
        tip = parameter_help.tooltip("containers.type")
        assert "Probe: Shows a probe for the test." in tip, tip
    finally:
        content_types.unregister("probe")


def test_a_content_type_without_help_fails_completeness(qapp):
    from core import content_types

    content_types.register(content_types.ContentType(
        "blank", "Blank", (), None))
    try:
        problems = parameter_help.registry_help_problems()
        assert any("blank" in problem for problem in problems), problems
    finally:
        content_types.unregister("blank")


def test_a_throwaway_element_and_animation_show_their_help(qapp):
    from core import animation_elements, animation_registry

    animation_elements.register_element(animation_elements.ElementSpec(
        "probe", "Probe", target="text", help="Moves the probe."))
    animation_registry.ANIMATION_SPECS["spin"] = animation_registry.AnimationSpec(
        "spin", "Spin", "preset", "Turns the probe around.",
        (animation_registry.SLOT_PARAMS["duration_ms"],))
    animation_elements.register_animation("spin", ("probe",))
    try:
        assert "Probe: Moves the probe." in parameter_help.tooltip("animate")
        tip = parameter_help.tooltip("animation_phase.probe.animation")
        assert "Spin: Turns the probe around." in tip, tip
    finally:
        animation_registry.ANIMATION_SPECS.pop("spin")
        animation_elements.reset_registry()


def test_an_animation_without_help_fails_completeness(qapp):
    from core import animation_registry

    animation_registry.ANIMATION_SPECS["mute"] = animation_registry.AnimationSpec(
        "mute", "Mute", "preset", "",
        (animation_registry.SLOT_PARAMS["duration_ms"],))
    try:
        problems = parameter_help.registry_help_problems()
        assert any("mute" in problem for problem in problems), problems
    finally:
        animation_registry.ANIMATION_SPECS.pop("mute")
