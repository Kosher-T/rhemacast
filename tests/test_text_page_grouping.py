"""S1: text-page parameters grouped into collapsible sections; no row lost.

Real QTest mouse clicks. Row-set test passes on old (flat) and new (grouped)
code. Lazy-build test fails on old code.
"""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from ui.theme_kit import PropertyRow, PropertySection
from ui.widgets.theme_designer import ThemePropertyEditor

QtApp = QApplication

# Captured on pre-grouping code; paths relative to the block prefix.
TEXT_PREFIX = "containers.0.blocks.text."
BODY_PREFIX = "containers.0.blocks.body."

EXPECTED_ROWS = frozenset({
    # 20 text params (blocks.text.*); S3 removed blocks.text.visible + opacity
    ("text", "font_family"), ("text", "weight"), ("text", "style_chips"),
    ("text", "size"), ("text", "min_size"),
    ("text", "min_size"), ("text", "autosize"), ("text", "autosize_order"), ("text", "color"),
    ("text", "line_height"), ("text", "letter_spacing"),
    ("text", "word_spacing"), ("text", "max_lines"),
    ("text", "transform_chips"), ("text", "text_align"),
    ("text", "text_decoration"), ("text", "direction"),
    ("text", "text_shadow"), ("text", "text_outline"),
    ("text", "margin"), ("text", "margin_top"), ("text", "margin_right"),
    ("text", "margin_bottom"), ("text", "margin_left"),
    ("text", "padding"), ("text", "padding_top"), ("text", "padding_right"),
    ("text", "padding_bottom"), ("text", "padding_left"),
    # VERSE NUMBERS (blocks.text.verse_num.*)
    ("text", "verse_num.mode"), ("text", "verse_num.size"),
    ("text", "verse_num.weight"), ("text", "verse_num.opacity"),
    ("text", "verse_num.color"), ("text", "verse_num.vertical_align"),
    ("text", "verse_num.margin_right"),
    # LAYOUT (blocks.body.*)
    ("body", "valign"), ("body", "gap"), ("body", "padding"),
    ("body", "padding_top"), ("body", "padding_right"),
    ("body", "padding_bottom"), ("body", "padding_left"),
})

SECTION_TITLES = ["Font", "Color", "Spacing", "Text style",
                  "Effects", "Box"]


def _app():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _reset_state():
    """Fresh remembered-state for test isolation."""
    from ui.theme_kit import panel_state
    panel_state.reset_cache()
    try:
        from core.database import set_setting
        set_setting("ui.designer.panel.container", "")
    except Exception:
        pass
    panel_state.reset_cache()


def _theme():
    return {"kind": "scripture", "canvas": {"width": 1920, "height": 1080},
            "groups": {}, "containers": [
                {"id": "c1", "label": "c1", "type": "verse", "visible": True,
                 "layer": 0, "position": {"mode": "canvas",
                 "anchor": "top_left", "canvas": {"x": 0, "y": 0}},
                 "width": 400, "height": 300, "blocks": {"text": {},
                 "body": {}}},
                {"id": "c2", "label": "c2", "type": "verse", "visible": True,
                 "layer": 1, "position": {"mode": "canvas",
                 "anchor": "top_left", "canvas": {"x": 0, "y": 0}},
                 "width": 400, "height": 300, "blocks": {"text": {},
                 "body": {}}}]}


def _make(app):
    _reset_state()
    t = ThemePropertyEditor(text_only=True)
    t.load_theme(_theme())
    t.show()
    app.processEvents()
    return t


def _open_all(app, text):
    """Open every collapsible section with real mouse clicks (no-op on old)."""
    for section in text.findChildren(PropertySection):
        if not section.header._expanded:
            QTest.mouseClick(section.header, Qt.MouseButton.LeftButton)
    app.processEvents()


def _collect_paths(text):
    """(block, leaf) set actually built, normalized; duplicates detectable."""
    out = []  # list to count duplicates
    for _w, _spec, path in text._bound_widgets:
        dotted = ".".join(str(p) for p in path)
        for block, prefix in (("text", TEXT_PREFIX), ("body", BODY_PREFIX)):
            if dotted.startswith(prefix):
                out.append((block, dotted[len(prefix):]))
                break
    for widget, prefix, spec in text._sides_fields:
        joined = ".".join(str(p) for p in prefix)
        base = str(spec.get("base", ""))
        template = str(spec.get("template", base + "_{side}"))
        block = joined.rsplit(".", 1)[1]
        out.append((block, base))
        for side in ("top", "right", "bottom", "left"):
            out.append((block, template.format(side=side)))
    return out


def test_row_set_unchanged(qapp):
    app = _app()
    text = _make(app)
    _open_all(app, text)
    got = _collect_paths(text)
    # exactly once
    dupes = sorted({p for p in got if got.count(p) > 1})
    assert not dupes, f"duplicate rows: {dupes}"
    assert set(got) == EXPECTED_ROWS, (
        f"missing={sorted(EXPECTED_ROWS - set(got))} "
        f"extra={sorted(set(got) - EXPECTED_ROWS)}")
    text.close()


def test_seven_sections_plus_existing(qapp):
    app = _app()
    text = _make(app)
    titles = [s.header._title for s in text.findChildren(PropertySection)]
    for name in SECTION_TITLES + ["Split", "Layout", "Verse numbers"]:
        assert name in titles, (name, titles)
    text.close()


def test_header_click_toggles(qapp):
    app = _app()
    text = _make(app)
    section = [s for s in text.findChildren(PropertySection)
               if s.header._title == "Color"][0]
    initial = section.header._expanded
    QTest.mouseClick(section.header, Qt.MouseButton.LeftButton)
    app.processEvents()
    assert section.header._expanded == (not initial)
    QTest.mouseClick(section.header, Qt.MouseButton.LeftButton)
    app.processEvents()
    assert section.header._expanded == initial
    text.close()


def test_collapsed_section_lazy_build(qapp):
    app = _app()
    text = _make(app)
    section = [s for s in text.findChildren(PropertySection)
               if s.header._title == "Effects"][0]
    # collapsed by default; no rows built yet
    assert not section.header._expanded
    counter = {"calls": 0, "rows": 0}
    orig_add_specs = text._add_specs

    def counting_add_specs(specs, prefix, section=None, *a, **k):
        if section is target_section:
            counter["calls"] += 1
        return orig_add_specs(specs, prefix, section=section, *a, **k)

    target_section = section
    text._add_specs = counting_add_specs
    counter["rows"] = len(section.findChildren(PropertyRow))
    assert counter["calls"] == 0 and counter["rows"] == 0, counter
    QTest.mouseClick(section.header, Qt.MouseButton.LeftButton)
    app.processEvents()
    counter["rows"] = len(section.findChildren(PropertyRow))
    assert counter["calls"] >= 1 and counter["rows"] > 0, counter
    text.close()


def test_edit_in_closed_then_opened_section_same_value(qapp):
    app = _app()
    text = _make(app)
    doc = text._document
    # open Color, set a value through the document-bound widget path
    section = [s for s in text.findChildren(PropertySection)
               if s.header._title == "Color"][0]
    QTest.mouseClick(section.header, Qt.MouseButton.LeftButton)
    app.processEvents()
    row = section.findChildren(PropertyRow)[0]
    # find bound widget for blocks.text.color
    target = None
    for w, spec, path in text._bound_widgets:
        if ".".join(str(p) for p in path).endswith("blocks.text.color"):
            target = w
            break
    assert target is not None
    # read current value, set a new one via widget API, check document write
    if hasattr(target, "set_value"):
        target.set_value("#ff0000", emit=True)
    app.processEvents()
    assert doc.get(("containers", 0, "blocks", "text", "color")) == "#ff0000"
    text.close()


def test_open_state_survives_switching_containers(qapp):
    app = _app()
    text = _make(app)
    section = [s for s in text.findChildren(PropertySection)
               if s.header._title == "Spacing"][0]
    QTest.mouseClick(section.header, Qt.MouseButton.LeftButton)
    app.processEvents()
    assert section.header._expanded
    # switch container; section object not rebuilt, state kept
    text.set_selected_container("c2")
    app.processEvents()
    assert section in text.findChildren(PropertySection)
    assert section.header._expanded
    text.set_selected_container("c1")
    app.processEvents()
    assert section.header._expanded
    text.close()
