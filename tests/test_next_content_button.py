"""Ties-and-samples Item 4: the Next-content button.

Focus is the middle-pane selection: a focused container cycles only
its type's pool, a focused group cycles every container in it
(nested groups included), nothing focused cycles every container.
Each container draws from its own pool in fixed order; the others
keep their content.
"""

from __future__ import annotations

import copy
import json
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import QPointF, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
from PyQt6 import QtWebEngineWidgets  # noqa: F401,E402

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["next-content"])
    return _QAPP


def _theme() -> dict:
    from pathlib import Path

    path = (Path(__file__).resolve().parents[1]
            / "tests" / "fixtures" / "canvas_restore_theme.json")
    return json.loads(path.read_text(encoding="utf-8"))


def _settle(qapp, seconds=1.0):
    end = time.time() + seconds
    while time.time() < end:
        qapp.processEvents()
        time.sleep(0.05)


@pytest.fixture
def tab(qapp):
    from ui.tabs.theme_designer_tab import ThemeDesignerTab

    widget = ThemeDesignerTab()
    widget.resize(1500, 950)
    widget.show()
    qapp.processEvents()
    time.sleep(0.5)
    qapp.processEvents()
    widget._document.replace(copy.deepcopy(_theme()), source=object())
    _settle(qapp, 1.5)
    widget._workspace.canvas.set_zoom(0.5)
    qapp.processEvents()
    yield widget
    widget.close()
    widget.deleteLater()
    qapp.processEvents()


def _fields(widget):
    preview = widget._preview
    payload = preview._payload(preview._verse_key)
    return {"text": payload["text"], "reference": payload["reference"],
            "translation": payload["translation"],
            "deck_title": payload["deck_title"],
            "custom": payload["slots"]["custom"]}


def _reset_sample(qapp, widget):
    widget._samples.set_current("medium", emit=True)
    _settle(qapp, 0.8)


def _click_box(qapp, widget, cid):
    # Middle-pane selection: real click on the container's strip row.
    rows = widget._workspace.strip.body.rows
    row = next(item for item in rows if item.box().id == cid)
    QTest.mouseClick(row, Qt.MouseButton.LeftButton,
                     pos=row.rect().center())
    qapp.processEvents()


def _click_next(qapp, widget):
    QTest.mouseClick(widget._next_content_button,
                     Qt.MouseButton.LeftButton,
                     pos=widget._next_content_button.rect().center())
    _settle(qapp, 0.8)


def test_container_focus_cycles_only_its_pool(qapp, tab):
    from ui.theme_kit import sample_content

    _reset_sample(qapp, tab)
    before = _fields(tab)
    assert before["reference"] == sample_content.sample_text(
        "reference", "medium")

    _click_box(qapp, tab, "reference")
    assert tab._workspace._selected_id == "reference"
    _click_next(qapp, tab)

    after = _fields(tab)
    assert after["reference"] == sample_content.sample_text(
        "reference", "long")
    assert after["text"] == before["text"]
    assert after["translation"] == before["translation"]
    assert after["deck_title"] == before["deck_title"]
    assert after["custom"] == before["custom"]


def test_group_focus_cycles_every_member_pool(qapp, tab):
    from ui.theme_kit import sample_content

    _reset_sample(qapp, tab)
    before = _fields(tab)

    # Real canvas click on the group frame corner selects the group.
    surface = tab._workspace.canvas.surface
    scene = tab._workspace._group_scene()
    rect = scene["verse"]["rect"]
    box = next(b for b in tab._workspace._boxes() if b.id == "verse")
    brect = surface._box_rect(box)
    zoom = surface._zoom
    gx = rect["x"] * zoom + (brect.left() - box.x * zoom) + 3
    gy = rect["y"] * zoom + (brect.top() - box.y * zoom) + 3
    QTest.mousePress(surface, Qt.MouseButton.LeftButton,
                     pos=QPointF(gx, gy).toPoint())
    QTest.mouseRelease(surface, Qt.MouseButton.LeftButton,
                       pos=QPointF(gx, gy).toPoint())
    qapp.processEvents()
    assert tab._workspace.canvas.selected_group() == "verse"

    _click_next(qapp, tab)
    after = _fields(tab)
    # verse + reference + translation are in the group (nested chain).
    assert after["text"] == sample_content.sample_text("verse", "long")
    assert after["reference"] == sample_content.sample_text(
        "reference", "long")
    assert after["translation"] == "KJV"
    assert after["deck_title"] == before["deck_title"]


def test_nothing_focused_cycles_everything(qapp, tab):
    from ui.theme_kit import sample_content

    _reset_sample(qapp, tab)
    before = _fields(tab)

    # Click empty canvas (design point far from every box) to deselect.
    surface = tab._workspace.canvas.surface
    box = next(b for b in tab._workspace._boxes() if b.id == "verse")
    brect = surface._box_rect(box)
    zoom = surface._zoom
    ox = brect.left() - box.x * zoom
    oy = brect.top() - box.y * zoom
    QTest.mousePress(surface, Qt.MouseButton.LeftButton,
                     pos=QPointF(60 * zoom + ox, 60 * zoom + oy).toPoint())
    QTest.mouseRelease(surface, Qt.MouseButton.LeftButton,
                       pos=QPointF(60 * zoom + ox, 60 * zoom + oy).toPoint())
    qapp.processEvents()
    assert tab._workspace._selected_id == ""
    assert tab._workspace.canvas.selected_group() == ""

    _click_next(qapp, tab)
    after = _fields(tab)
    assert after["text"] == sample_content.sample_text("verse", "long")
    assert after["reference"] == sample_content.sample_text(
        "reference", "long")
    # This theme has no custom or deck_title container, so those pools
    # keep their content: cycling is driven by containers present.
    assert after["custom"] == before["custom"]
    assert after["deck_title"] == before["deck_title"]
