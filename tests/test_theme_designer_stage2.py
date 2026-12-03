"""Stage 2 gate: the Designer property editor round-trips the raw document.

Covers unknown keys, shared refs, palette tokens and one edit per property
group (canvas, container, body, text, reference, translation, verse_num).
"""

import copy
import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import pytest
from PyQt6.QtWidgets import QApplication

from core.theme_schema import normalize_theme

_EDITORS = []


_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    if _QAPP is None:
        _QAPP = QApplication.instance() or QApplication(["test"])
    return _QAPP


@pytest.fixture(autouse=True)
def _cleanup():
    yield
    for editor in _EDITORS:
        try:
            editor.deleteLater()
        except RuntimeError:
            pass
    _EDITORS.clear()


def _editor(theme):
    from ui.widgets.theme_designer import ThemePropertyEditor

    editor = ThemePropertyEditor()
    _EDITORS.append(editor)
    editor.load_theme(theme)
    return editor


def _theme():
    return {
        "schema_version": 2,
        "name": "probe",
        "label": "Probe",
        "kind": "scripture",
        "author": "keep-me",
        "canvas": {
            "width": 1920, "height": 1080,
            "background": "@accent", "fit": "contain",
        },
        "containers": [{
            "id": "main",
            "label": "Main",
            "kind": "scripture",
            "type": "verse",
            "show_verse_numbers": True,
            "layer": 10,
            "visible": True,
            "min_width": 0,
            "max_width": None,
            "min_height": 0,
            "max_height": None,
            "background": "transparent",
            "border": {"shared": "gold_frame"},
            "border_radius": 0,
            "box_shadow": {"shared": "soft"},
            "backdrop_filter": "none",
            "opacity": 1,
            "overflow": "hidden",
            "unknown_container_key": {"keep": [1, 2, 3]},
            "blocks": {
                "body": {
                    "visible": True, "valign": "center", "gap": 0,
                    "padding": 0, "padding_top": 0, "padding_right": 0,
                    "padding_bottom": 0, "padding_left": 0,
                },
                "text": {
                    "visible": True, "color": "@accent",
                    "font_family": "'Nunito', sans-serif",
                    "size": "40px", "min_size": 4, "max_size": 300,
                    "weight": 700, "line_height": 1.2,
                    "letter_spacing": "-0.01em", "word_spacing": 0,
                    "text_shadow": {"x": 0, "y": 4, "blur": 12, "spread": 0,
                                    "color": "rgba(0,0,0,0.4)", "inset": False},
                    "text_outline": "none", "text_transform": "none",
                    "text_align": "center", "font_style": "normal",
                    "text_decoration": "none", "opacity": 1,
                    "max_lines": None, "direction": "ltr",
                    "margin_top": 0, "margin_right": 0, "margin_bottom": 24,
                    "margin_left": 0, "padding": 0, "padding_top": 0,
                    "padding_right": 0, "padding_bottom": 0,
                    "padding_left": 0, "autosize": True,
                    "legacy_note": "keep me",
                    "verse_num": {
                        "visible": True, "mode": "inline",
                        "vertical_align": "top",
                        "margin_right": "0.15em", "size": "0.6em",
                        "weight": 700, "opacity": 0.7, "line_height": 1,
                        "color": "inherit", "font_family": "inherit",
                    },
                },
            },
        }],
        "animations": {"fade_in": {"type": "fade_in", "duration_ms": 600}},
        "theme_meta": {"author_note": "keep"},
    }


def test_untouched_round_trip_preserves_everything(qapp):
    theme = _theme()
    editor = _editor(theme)
    assert editor.get_theme() == theme
    assert editor.get_theme() is not theme


def test_canvas_and_container_groups(qapp):
    theme = _theme()
    editor = _editor(theme)
    editor.set_field("canvas.width", 1600)
    editor.set_field("canvas.background", "@accent")
    editor.set_field("containers.0.label", "Stage")
    editor.set_field("containers.0.layer", 30)
    editor.set_field("containers.0.opacity", 0.5)
    editor.set_field("containers.0.border_radius", 12)
    editor.set_field("containers.0.max_width", "50%")
    editor.set_field("containers.0.overflow", "visible")

    doc = editor.get_theme()
    assert doc["canvas"]["width"] == 1600
    assert doc["canvas"]["background"] == "@accent"
    assert doc["containers"][0]["label"] == "Stage"
    assert doc["containers"][0]["layer"] == 30
    assert doc["containers"][0]["opacity"] == 0.5
    assert doc["containers"][0]["border_radius"] == 12
    assert doc["containers"][0]["max_width"] == "50%"
    assert doc["containers"][0]["overflow"] == "visible"
    # shared refs and unknown keys survive
    assert doc["containers"][0]["border"] == {"shared": "gold_frame"}
    assert doc["containers"][0]["box_shadow"] == {"shared": "soft"}
    assert doc["containers"][0]["unknown_container_key"] == {"keep": [1, 2, 3]}
    assert doc["theme_meta"] == {"author_note": "keep"}
    assert doc["animations"] == theme["animations"]


def test_block_groups(qapp):
    theme = _theme()
    editor = _editor(theme)
    editor.set_field("containers.0.blocks.body.padding", 16)
    editor.set_field("containers.0.blocks.text.size", "48px")
    editor.set_field("containers.0.blocks.text.weight", 600)
    editor.set_field("containers.0.blocks.text.text_transform", "uppercase")
    editor.set_field("containers.0.blocks.text.color", "@accent")
    editor.set_field("containers.0.blocks.reference.position", "above_verse")
    editor.set_field("containers.0.blocks.translation.position",
                     "below_reference")
    editor.set_field("containers.0.blocks.verse_num.mode", "block")

    doc = editor.get_theme()
    blocks = doc["containers"][0]["blocks"]
    assert blocks["body"]["padding"] == 16
    assert blocks["text"]["size"] == "48px"
    assert blocks["text"]["weight"] == 600
    assert blocks["text"]["text_transform"] == "uppercase"
    assert blocks["text"]["color"] == "@accent"
    assert blocks["reference"]["position"] == "above_verse"
    assert blocks["translation"]["position"] == "below_reference"
    assert blocks["verse_num"]["mode"] == "block"
    assert blocks["text"]["legacy_note"] == "keep me"


def test_structured_shadow_shape_round_trips(qapp):
    theme = _theme()
    editor = _editor(theme)
    shadow = {"x": 2, "y": 6, "blur": 18, "spread": -2,
              "color": "@accent", "inset": True}
    editor.set_field("containers.0.box_shadow", shadow)
    assert editor.get_theme()["containers"][0]["box_shadow"] == shadow


def test_validator_message_is_surfaced_not_reimplemented(qapp):
    theme = _theme()
    editor = _editor(theme)
    editor.set_field("canvas.width", 99999)
    # the raw document keeps what was typed; the schema clamps and reports
    assert editor.get_theme()["canvas"]["width"] == 99999
    assert editor._note.text().strip() != ""
    resolved, _report = normalize_theme(editor.get_theme(), kind="scripture")
    assert resolved["canvas"]["width"] == 7680


def test_every_group_is_reachable(qapp):
    theme = _theme()
    editor = _editor(theme)
    canvas_paths = editor.field_paths()
    assert "canvas.width" in canvas_paths
    assert "canvas.background" in canvas_paths

    editor._pages.set_value("container")
    container_paths = editor.field_paths()
    for path in ("containers.0.border", "containers.0.box_shadow",
                 "containers.0.backdrop_filter", "containers.0.opacity"):
        assert path in container_paths

    # The text style now lives in the Stage bar, not a sidebar page.
    from ui.widgets.theme_designer import ThemePropertyEditor
    text = ThemePropertyEditor(text_only=True)
    text.bind_document(editor._document, "main")
    text.show()
    block_paths = text.field_paths()
    for path in ("containers.0.blocks.text.size",
                 "containers.0.blocks.text.text_shadow",
                 "containers.0.blocks.text.margin_top",
                 "containers.0.blocks.text.padding"):
        assert path in block_paths
    assert "containers.0.blocks.body.padding" in block_paths
    text.close()


def test_page_switch_leaves_no_old_rows_visible(qapp):
    from ui.theme_kit import PropertyRow
    from ui.widgets.theme_designer.property_editor import block_specs

    from ui.widgets.theme_designer import ThemePropertyEditor
    text = ThemePropertyEditor(text_only=True)
    text.load_theme(_theme())
    text.show()
    # one row per non-sides spec, plus the four-side rows (text padding and
    # the folded Body padding).
    expected = sum(1 for spec in block_specs("text")
                   if spec["kind"] != "sides") + 2
    # S1: rows live inside collapsible sections; open every section first,
    # then count all rows on the page (not just direct children of _host).
    from ui.theme_kit import PropertySection
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    for section in text._host.findChildren(PropertySection):
        if not section.header._expanded:
            QTest.mouseClick(section.header, Qt.MouseButton.LeftButton)
    rows = [w for w in text._host.findChildren(PropertyRow)
            if not w.isHidden()]
    assert len(rows) >= expected
    text.close()

    editor = _editor(_theme())
    editor._pages.set_value("canvas", emit=True)
    rows = [w for w in editor._host.findChildren(PropertyRow)
            if w.parent() is editor._host and not w.isHidden()]
    assert len(rows) == 3  # width, height, background


def test_background_reset_restores_the_default_through_the_document(qapp):
    """The reset glyph beside Background is a document write, so the preview
    (which reads the document) follows it immediately.

    Regression: the row owned a reset glyph but nothing was connected, and a
    paint edit that stayed inside the popover never reached the document
    because the preview path had already written the field's value.
    """
    from ui.theme_kit.property_row import PropertyRow
    from ui.theme_kit.paint_field import PaintField

    editor = _editor(_theme())
    row = next(r for r in editor._host.findChildren(PropertyRow)
               if r.label() == "Background")
    field = row.control()
    assert isinstance(field, PaintField)
    assert field.value() == "@accent"

    field.set_value("#123456", emit=True)
    assert editor.get_theme()["canvas"]["background"] == "#123456"

    row.reset_requested.emit()
    assert editor.get_theme()["canvas"]["background"] == "transparent"
    assert field.value() == "transparent"
    assert field.paint_mode() == "none"


def test_untouched_document_normalizes_cleanly(qapp):
    theme = _theme()
    editor = _editor(theme)
    resolved, report = normalize_theme(copy.deepcopy(editor.get_theme()),
                                       kind="scripture")
    # shared refs and the palette are the only unresolved inputs here; the
    # document itself must not introduce schema errors of its own.
    assert resolved["canvas"]["width"] == 1920
    assert resolved["containers"][0]["blocks"]["text"]["size"] == 40


def test_live_paint_value_is_written_without_being_a_commit(qapp):
    """Drag values land in the document (the preview's only source) but do
    not fire the commit signal the save path and JSON pane hang off."""
    from ui.theme_kit.paint_field import PaintField
    from ui.theme_kit.property_row import PropertyRow
    from ui.widgets.theme_designer import ThemePropertyEditor
    from ui.widgets.theme_designer.document import ThemeDocument

    document = ThemeDocument(_theme())
    changed, previewed = [], []
    document.changed.connect(lambda paths, src: changed.append(paths))
    document.previewed.connect(lambda paths, src: previewed.append(paths))

    editor = ThemePropertyEditor()
    _EDITORS.append(editor)
    editor.bind_document(document)
    row = next(r for r in editor._host.findChildren(PropertyRow)
               if r.label() == "Background")
    field = row.control()
    assert isinstance(field, PaintField)

    field._open_popover()
    popover = field._popover
    try:
        popover.editor.preview.emit("#112233")
        assert document.get(("canvas", "background")) == "#112233"
        assert previewed == [(("canvas", "background"),)]
        assert changed == []

        popover.editor.committed.emit("#112233")
        assert field.committed_value() == "#112233"
        assert document.get(("canvas", "background")) == "#112233"
    finally:
        popover.close()
