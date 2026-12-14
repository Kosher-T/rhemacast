"""Margin/padding live preview: lock the commit path, reproduce the missing live path.

Inventory in docs/POLISH_margin_padding_live_preview.md. FEATURE rows are
pinned by tests that pass on unmodified code; BUG row 10 is pinned by a
reproduction that fails until the renderer receives an in-flight value.
"""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import QPoint, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from core import theme_schema as schema  # noqa: E402
from ui.theme_kit import FourSideField, PropertySection  # noqa: E402
from ui.widgets.theme_designer import ThemePropertyEditor  # noqa: E402
from ui.widgets.theme_designer.document import ThemeDocument  # noqa: E402
from tools.frame_capture import pump  # noqa: E402

_SIDES = ("top", "right", "bottom", "left")


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _theme():
    return {"schema_version": 2, "kind": "scripture",
            "canvas": {"width": 1920, "height": 1080}, "groups": {},
            "containers": [{
                "id": "c1", "type": "verse", "visible": True, "layer": 0,
                "position": {"mode": "canvas", "anchor": "top_left",
                             "canvas": {"x": 0, "y": 0}},
                "width": 400, "height": 300,
                "blocks": {"text": {
                    "text_align": "left", "direction": "ltr",
                    "autosize": False,
                    "margin": 0, "padding": 0,
                    "margin_top": 0, "margin_right": 0,
                    "margin_bottom": 0, "margin_left": 0,
                    "padding_top": 0, "padding_right": 0,
                    "padding_bottom": 0, "padding_left": 0,
                }, "body": {}},
            }]}


@pytest.fixture
def box_editor(qapp):
    """Shown Theme Designer editor with the Box section expanded (inventory 1)."""
    document = ThemeDocument(_theme())
    editor = ThemePropertyEditor()
    editor.resize(384, 800)
    editor.show()
    editor.bind_document(document)
    editor._pages.set_value("text")
    editor._on_page("text")
    pump(20)
    for section in editor.findChildren(PropertySection):
        if section.header._title == "Box" and not section.is_expanded():
            QTest.mouseClick(section.header, Qt.MouseButton.LeftButton)
            pump(20)
            break
    qapp.processEvents()

    def find(base):
        for widget, prefix, spec in editor._sides_fields:
            if (spec.get("base") == base and len(prefix) >= 4
                    and prefix[0] == "containers"
                    and prefix[2] == "blocks" and prefix[3] == "text"):
                return widget, tuple(prefix), spec
        raise AssertionError(base)

    yield editor, document, find
    editor.close()


def _drag(field, dx=12):
    """Real QTest press, move and release on a shown NumberField."""
    start = QPoint(max(10, field.width() // 2), field.height() // 2)
    QTest.mousePress(field, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(field, pos=QPoint(start.x() + dx, start.y()))
    pump(20)
    end = QPoint(start.x() + dx, start.y())
    QTest.mouseRelease(field, Qt.MouseButton.LeftButton, pos=end)
    pump(20)


def test_side_field_emits_preview_during_scrub_then_commit(qapp):
    """Inventory row 5: a scrub emits preview per step, release emits changed once."""
    field = FourSideField({"margin": 0, "margin_right": 0,
                           "margin_bottom": 0, "margin_left": 0},
                          base_key="margin", units=["px"], linked=False)
    field.show()
    pump(20)
    previews, committed = [], []
    field.preview.connect(previews.append)
    field.changed.connect(committed.append)
    start = QPoint(max(10, field._fields["top"].width() // 2),
                   field._fields["top"].height() // 2)
    number = field._fields["top"]
    QTest.mousePress(number, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(number, pos=QPoint(start.x() + 12, start.y()))
    pump(20)
    assert previews, "scrub step emitted no preview"
    assert committed == [], "a scrub step must not commit"
    QTest.mouseRelease(number, Qt.MouseButton.LeftButton,
                       pos=QPoint(start.x() + 12, start.y()))
    pump(20)
    assert len(committed) == 1, committed
    field.close()


def test_box_margin_release_commits_four_sides_in_one_revision(box_editor):
    """Inventory rows 3 and 6: release writes all four keys once, then publishes."""
    editor, document, find = box_editor
    widget, prefix, _spec = find("margin")
    previews, changed = [], []
    document.previewed.connect(lambda paths, src: previews.append(paths))
    document.changed.connect(lambda paths, src: changed.append(paths))
    revision = document.revision
    number = widget._fields["top"]
    _drag(number)
    paths = tuple(changed[-1]) if changed else ()
    assert len(changed) == 1, changed
    # Margin is unlinked: only the edited side changes, and unchanged keys
    # are suppressed by ThemeDocument (inventory rows 1 and 3).
    assert paths == (prefix + ("margin_top",),), paths
    assert document.revision == revision + 1
    for side in _SIDES:
        assert document.get(prefix + (f"margin_{side}",)) == pytest.approx(
            schema.parse_length(widget._fields[side].value()))
    # `previews` may hold live drag publishes after the fix; the commit must
    # still be the single `changed` event checked above.


def test_box_margin_drag_publishes_before_release(box_editor):
    """Inventory row 10 BUG: a Box margin scrub must publish an in-flight value.

    Fails on unmodified code because _add_sides wires only `changed`, so no
    value reaches ThemeDocument.preview during the pointer drag.
    """
    editor, document, find = box_editor
    widget, prefix, _spec = find("margin")
    previews, changed = [], []
    document.previewed.connect(lambda paths, src: previews.append(paths))
    document.changed.connect(lambda paths, src: changed.append(paths))
    path = prefix + ("margin_top",)
    before = document.get(path)
    number = widget._fields["top"]
    start = QPoint(max(10, number.width() // 2), number.height() // 2)
    QTest.mousePress(number, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(number, pos=QPoint(start.x() + 12, start.y()))
    pump(20)
    during = document.get(path)
    assert during != before, (
        f"drag did not publish a live value: before={before!r} during={during!r}")
    assert previews, "no previewed emit during drag"
    assert changed == [], "a drag step must not commit"
    QTest.mouseRelease(number, Qt.MouseButton.LeftButton,
                       pos=QPoint(start.x() + 12, start.y()))
    pump(20)
    assert document.get(prefix + ("padding_top",)) == 0
