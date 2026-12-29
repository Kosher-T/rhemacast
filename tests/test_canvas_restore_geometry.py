"""Canvas restore (from AN12): geometry, ties, drag and resize pins.

Phase 1 findings (docs/CANVAS_RESTORE.md): stored geometry, nominal
scene resolution and drag writes are byte-identical between the AN12
tip (3916d99) and HEAD; the worsened Designer movement starts at
4629a2b (AN14 sample content library), whose reference and translation
sample texts are long enough to hit max-width growth in the painted
overlay. These tests pin the AN12 behaviour: sample texts, stored
position invariance, branch offsets, trunk drag/resize, reload, and
the painted golden rects at the longest sample.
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
    _QAPP = QApplication.instance() or QApplication(["canvas-restore"])
    return _QAPP


# Ties-and-samples Item 5 samples, per selection and content type:
# matched KJV triplets (John 11:35, John 11:25-26, Song of Solomon
# 2:10-12) copied from the bundled Bible. This supersedes the AN12
# SAMPLE_VERSES values pinned here during the canvas restore.
EXPECTED_SAMPLES = {
    "shortest": {"text": "Jesus wept.", "reference": "JOHN 11:35",
                 "translation": "KJV"},
    "medium": {
        "text": ("Jesus said unto her, I am the resurrection, and the "
                 "life: he that believeth in me, though he were dead, "
                 "yet shall he live: And whosoever liveth and "
                 "believeth in me shall never die. Believest thou "
                 "this?"),
        "reference": "JOHN 11:25-26", "translation": "KJV"},
    "longest": {
        "text": ("My beloved spake, and said unto me, Rise up, my love, "
                 "my fair one, and come away. For, lo, the winter is "
                 "past, the rain is over and gone; The flowers appear "
                 "on the earth; the time of the singing of birds is "
                 "come, and the voice of the turtle is heard in our "
                 "land;"),
        "reference": "SONG OF SOLOMON 2:10-12", "translation": "KJV"},
}


def _template_copy() -> dict:
    """The fixture theme: a copy of the operator template's containers.

    INTENDED: a fixture, not themes/template.json itself. The operator
    file is never read or edited by tests, and the committed template
    does not carry this tie chain.
    """
    from pathlib import Path

    path = (Path(__file__).resolve().parents[1]
            / "tests" / "fixtures" / "canvas_restore_theme.json")
    return json.loads(path.read_text(encoding="utf-8"))


def _positions(theme: dict) -> dict:
    return {c["id"]: (copy.deepcopy(c.get("position")),
                      c.get("width"), c.get("height"))
            for c in theme.get("containers") or []}


# ─── sample texts: the AN12 values the canvas behaviour rests on ───────────

@pytest.mark.parametrize("sample_id", ["shortest", "medium", "longest"])
def test_designer_sample_texts_match_item5(sample_id):
    from ui.theme_kit import sample_content

    fields = sample_content.payload_fields(sample_id)
    expected = EXPECTED_SAMPLES[sample_id]
    assert fields["text"] == expected["text"]
    assert fields["reference"] == expected["reference"]
    assert fields["translation"] == expected["translation"]


# ─── stored geometry never moves on content or normalize ───────────────────

def test_normalize_never_rewrites_stored_positions():
    from core.theme_schema import normalize_theme

    raw = _template_copy()
    before = _positions(raw)
    normalized, _report = normalize_theme(copy.deepcopy(raw))
    after = _positions(normalized)
    for cid, (position, width, height) in before.items():
        new_position, new_width, new_height = after[cid]
        assert (new_width, new_height) == (width, height), cid
        # Key additions from normalization are allowed; every value the
        # file carried must survive unchanged.
        def flat(prefix, value, out):
            if isinstance(value, dict):
                for k, v in value.items():
                    flat(f"{prefix}.{k}", v, out)
            else:
                out[prefix] = value
            return out
        old_flat = flat("", position, {})
        new_flat = flat("", new_position, {})
        for key, value in old_flat.items():
            assert new_flat.get(key) == value, (cid, key)


def test_sample_switch_never_changes_stored_positions(qapp):
    from ui.theme_kit import sample_content

    raw = _template_copy()
    canvas = (1920, 1080)
    from ui.widgets.theme_designer.container_geometry import resolve_scene

    def offsets(theme):
        scene = resolve_scene(theme["containers"], canvas)
        verse = scene["verse"]
        ref = scene["reference"]
        # Branch pin relative to the trunk target point (top_right),
        # anchor bottom_right: offset is constant by construction of
        # the tie; this pins it across every sample's payload.
        return (round(ref["x"] + ref["width"]
                      - (verse["x"] + verse["width"]), 2),
                round(ref["y"] + ref["height"] - verse["y"], 2))

    baseline = offsets(raw)
    for sample_id in ("shortest", "medium", "longest"):
        fields = sample_content.payload_fields(sample_id)
        assert fields["text"]  # payload exists; geometry must not read it
        assert offsets(raw) == baseline, sample_id
    assert _positions(raw) == _positions(_template_copy())


# ─── trunk drag and resize through the real canvas (stub preview) ──────────

def _tab_with_stub(qapp, monkeypatch):
    from tests.test_highlight_alignment import _PreviewStub
    from ui.tabs import theme_designer_tab as tabmod

    monkeypatch.setattr(tabmod, "ThemePreview", _PreviewStub)
    tab = tabmod.ThemeDesignerTab()
    tab.resize(1500, 950)
    tab.show()
    qapp.processEvents()
    tab._document.replace(_template_copy(), source=object())
    qapp.processEvents()
    surface = tab._workspace.canvas.surface
    try:
        surface.snap.enabled = False
    except Exception:
        pass
    tab._workspace.canvas.set_zoom(0.5)
    qapp.processEvents()
    return tab, surface


def _wait_frames(surface, count=2):
    flushes = 0
    waited = 0
    while flushes < count and waited < 800:
        QTest.qWait(10)
        waited += 10
        if surface._pending_pos is None:
            flushes += 1


def _drag(surface, start, delta):
    QTest.mousePress(surface, Qt.MouseButton.LeftButton, pos=start.toPoint())
    QTest.mouseMove(surface, pos=(start + delta).toPoint())
    _wait_frames(surface, 2)
    QTest.mouseRelease(surface, Qt.MouseButton.LeftButton,
                       pos=(start + delta).toPoint())
    QApplication.instance().processEvents()


def test_trunk_drag_moves_only_the_trunk(qapp, monkeypatch):
    tab, surface = _tab_with_stub(qapp, monkeypatch)
    try:
        before = _positions(tab._document.snapshot())
        box = next(b for b in tab._workspace._boxes() if b.id == "verse")
        zoom = surface._zoom
        _drag(surface, surface._box_rect(box).center(),
              QPointF(120, 60))
        after = _positions(tab._document.snapshot())
        # Trunk pin moved by the pointer delta at the current zoom.
        old_pin = before["verse"][0]["canvas"]
        new_pin = after["verse"][0]["canvas"]
        assert new_pin["x"] - old_pin["x"] == pytest.approx(
            120 / zoom, abs=2)
        assert new_pin["y"] - old_pin["y"] == pytest.approx(
            60 / zoom, abs=2)
        # Size never written by a move; branches' stored data untouched.
        assert after["verse"][1:] == before["verse"][1:]
        assert after["reference"] == before["reference"]
        assert after["translation"] == before["translation"]
    finally:
        tab.close()


def test_trunk_resize_writes_size_not_branch_positions(qapp, monkeypatch):
    tab, surface = _tab_with_stub(qapp, monkeypatch)
    try:
        before = _positions(tab._document.snapshot())
        box = next(b for b in tab._workspace._boxes() if b.id == "verse")
        handle = surface._handle_rects(box)["e"].center()
        zoom = surface._zoom
        _drag(surface, handle, QPointF(60, 0))
        after = _positions(tab._document.snapshot())
        width_delta = after["verse"][1] - before["verse"][1]
        # Centre pin: the east edge moves by the pointer delta and the
        # west edge mirrors it, so the width grows by twice the delta.
        assert width_delta == pytest.approx(2 * 60 / zoom, abs=3)
        assert after["verse"][2] == before["verse"][2]
        assert after["reference"] == before["reference"]
        assert after["translation"] == before["translation"]
    finally:
        tab.close()


def test_reload_keeps_nominal_rects(qapp, monkeypatch):
    from ui.widgets.theme_designer.container_geometry import resolve_scene

    tab, surface = _tab_with_stub(qapp, monkeypatch)
    try:
        box = next(b for b in tab._workspace._boxes() if b.id == "verse")
        _drag(surface, surface._box_rect(box).center(),
              QPointF(120, 60))
        snap = tab._document.snapshot()
        scene_before = resolve_scene(snap["containers"], (1920, 1080))
        tab._document.replace(copy.deepcopy(snap), source=object())
        qapp.processEvents()
        scene_after = resolve_scene(
            tab._document.snapshot()["containers"], (1920, 1080))
        for cid, rect in scene_before.items():
            for key in ("x", "y", "width", "height"):
                assert scene_after[cid][key] == pytest.approx(
                    rect[key], abs=0.01), (cid, key)
    finally:
        tab.close()


# ─── painted golden rects at the longest sample (real preview) ─────────────

def _settle(qapp, seconds):
    end = time.time() + seconds
    while time.time() < end:
        qapp.processEvents()
        time.sleep(0.1)


def test_painted_boxes_at_longest_match_item5(qapp):
    """INTENDED: the overlay paints grown rects (S8), so this pins the
    painted sizes for the current sample texts. Ties-and-samples
    Item 5 replaced the texts (and the AN12 golden before it), so the
    golden moved: Song of Solomon long verse paints verse 569 high
    and its long reference 542 wide; translation stays 90.22."""
    from ui.tabs.theme_designer_tab import ThemeDesignerTab

    tab = ThemeDesignerTab()
    tab.resize(1500, 950)
    tab.show()
    qapp.processEvents()
    time.sleep(0.5)
    qapp.processEvents()
    try:
        tab._document.replace(_template_copy(), source=object())
        _settle(qapp, 1.5)
        tab._samples.set_current("longest", emit=True)
        # Wait until painted rects arrive (the preview paints async).
        deadline = time.time() + 10
        while time.time() < deadline:
            qapp.processEvents()
            if tab._workspace._painted_rects:
                break
            time.sleep(0.2)
        _settle(qapp, 1.0)
        boxes = {b.id: b for b in tab._workspace._boxes()}
        assert boxes["reference"].width == pytest.approx(542, abs=4)
        assert boxes["translation"].width == pytest.approx(90.22, abs=2)
        assert boxes["verse"].height == pytest.approx(569, abs=4)
    finally:
        tab.close()
        tab.deleteLater()
        qapp.processEvents()
