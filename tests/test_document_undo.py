"""Document undo and redo: one entry per user action, patched atomically.

ThemeDocument keeps a bounded stack of (path, old, new) patches. Undo and redo
apply one entry in one revision; a new edit clears redo; a theme load clears
both; save only moves the clean marker. The Ctrl+Z shortcut is window-level,
with native text undo while a field has uncommitted typing.
"""
from __future__ import annotations

import ast
import copy
import json
import os
import random

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

# Before any QApplication: the tab imports QtWebEngine.
QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
from PyQt6 import QtWebEngineWidgets  # noqa: F401,E402

from ui.widgets.theme_designer.document import ThemeDocument

_QAPP = None
CANVAS = (1920.0, 1080.0)


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["test"])
    return _QAPP


def _theme():
    return {"schema_version": 2, "kind": "scripture",
            "canvas": {"width": CANVAS[0], "height": CANVAS[1]},
            "groups": {},
            "containers": [
                {"id": "a", "label": "a", "type": "verse", "visible": True,
                 "layer": 0, "width": 300, "height": 200,
                 "position": {"mode": "canvas",
                              "canvas": {"aligned": None,
                                         "anchor": "top_left",
                                         "x": 100, "y": 100}},
                 "blocks": {"text": {"size": 40, "min_size": 4,
                                     "color": "#ffffff"}}},
                {"id": "b", "label": "b", "type": "reference",
                 "visible": True, "layer": 1, "width": 200, "height": 100,
                 "position": {"mode": "canvas",
                              "canvas": {"aligned": None,
                                         "anchor": "top_left",
                                         "x": 500, "y": 400}},
                 "blocks": {"text": {"size": 20}}},
            ]}


def _document():
    return ThemeDocument(_theme())


# ── round trips ────────────────────────────────────────────────────────────

PATHS = [
    (("containers", 0, "blocks", "text", "size"), 52),
    (("containers", 0, "blocks", "text", "color"), "#00ff00"),
    (("containers", 0, "blocks", "text", "line_height"), 1.6),
    (("containers", 0, "blocks", "text", "text_align"), "center"),
    (("containers", 0, "blocks", "text", "autosize"), True),
    (("containers", 0, "position", "canvas", "x"), 250),
    (("containers", 0, "opacity"), 0.4),
    (("containers", 0, "border_radius"), 12),
    (("containers", 0, "border_padding"), 6),
    (("canvas", "background"), "#101014"),
]


@pytest.mark.parametrize("path,value", PATHS)
def test_leaf_edit_round_trip(qapp, path, value):
    document = _document()
    before = document.snapshot()
    assert document.set(path, value)
    after = document.snapshot()
    assert document.undo()
    assert document.snapshot() == before
    assert document.redo()
    assert document.snapshot() == after


def test_set_many_is_one_entry(qapp):
    document = _document()
    before = document.snapshot()
    document.set_many([
        (("containers", 0, "blocks", "text", "size"), 30),
        (("containers", 0, "blocks", "text", "color"), "#ff0000"),
    ])
    assert len(document._undo) == 1
    document.undo()
    assert document.snapshot() == before


def test_random_sequence_undo_redo(qapp, monkeypatch):
    # The policy cap is 200; the round trip needs every edit kept.
    monkeypatch.setattr(ThemeDocument, "UNDO_LIMIT", 600)
    rng = random.Random(11)
    document = _document()
    original = document.snapshot()
    paths = [p for p, _v in PATHS]
    for _ in range(500):
        path = rng.choice(paths)
        if path[-1] in ("autosize",):
            value = rng.choice([True, False])
        elif path[-1] in ("text_align",):
            value = rng.choice(["left", "center", "right"])
        elif path[-1] in ("color", "background"):
            value = rng.choice(["#ff0000", "#00ff00", "#0000ff"])
        else:
            value = rng.choice([10, 20.5, 300, 0.5])
        document.set(path, value)
    final = document.snapshot()
    while document.can_undo():
        document.undo()
    assert document.snapshot() == original
    while document.can_redo():
        document.redo()
    assert document.snapshot() == final


# ── gestures and structural edits ─────────────────────────────────────────

def test_drag_is_one_entry_and_restores_position_only(qapp):
    document = _document()
    before = document.snapshot()
    sizes = [(c["width"], c["height"]) for c in document.containers()]
    document.move_container("a", 50, 25)
    assert len(document._undo) == 1
    document.undo()
    after = document.snapshot()
    assert after == before
    assert [(c["width"], c["height"]) for c in document.containers()] == sizes


def test_container_create_and_delete_undo(qapp):
    document = _document()
    before = document.snapshot()
    document.delete_container("b")
    assert len(document.containers()) == 1
    assert document.undo()
    assert document.snapshot() == before
    assert document.redo()
    assert len(document.containers()) == 1


def test_tie_and_untie_undo(qapp):
    document = _document()
    before = document.snapshot()
    document.set(("containers", 1, "position", "edge"),
                 {"target": "a", "anchor": "top_left",
                  "targetPoint": "top_right", "x": 10, "y": 5})
    document.set(("containers", 1, "position", "mode"), "edge")
    tied = document.snapshot()
    document.set(("containers", 1, "position", "edge", "target"), "canvas")
    document.undo()
    assert document.snapshot() == tied
    document.undo()
    document.undo()
    assert document.snapshot() == before


# ── stack policy ──────────────────────────────────────────────────────────

def test_stack_is_capped(qapp):
    document = _document()
    limit = ThemeDocument.UNDO_LIMIT
    for index in range(limit + 20):
        # Alternate paths so the burst merge cannot fold them into one.
        document.set(("containers", 0, "blocks", "text",
                      "size" if index % 2 else "min_size"), 10 + index)
    assert len(document._undo) == limit


def test_a_new_edit_clears_redo(qapp):
    document = _document()
    document.set(("containers", 0, "blocks", "text", "size"), 30)
    document.undo()
    assert document.can_redo()
    document.set(("containers", 0, "blocks", "text", "size"), 44)
    assert not document.can_redo()


def test_theme_load_clears_both_stacks(qapp):
    document = _document()
    document.set(("containers", 0, "blocks", "text", "size"), 30)
    document.undo()
    assert document.can_redo()
    document.replace(_theme(), source=object())
    assert not document.can_undo() and not document.can_redo()


def test_save_does_not_clear_history(qapp):
    document = _document()
    document.set(("containers", 0, "blocks", "text", "size"), 30)
    assert document.is_modified()
    document.mark_saved()
    assert not document.is_modified()
    assert document.can_undo()
    document.undo()
    assert document.is_modified()


def test_undo_and_redo_are_not_entries(qapp):
    document = _document()
    document.set(("containers", 0, "blocks", "text", "size"), 30)
    document.undo()
    document.redo()
    assert len(document._undo) == 1
    assert len(document._redo) == 0


# ── the shortcut ─────────────────────────────────────────────────────────

def test_ctrl_z_shortcut_on_the_stage(qapp, monkeypatch):
    import ui.tabs.theme_designer_tab as tabmod
    from tests.test_highlight_alignment import _PreviewStub
    monkeypatch.setattr(tabmod, "ThemePreview", _PreviewStub)
    tab = tabmod.ThemeDesignerTab()
    tab.resize(1200, 800)
    tab.show()
    tab.activateWindow()
    QApplication.setActiveWindow(tab)
    qapp.processEvents()
    tab._document.replace(_theme(), source=object())
    qapp.processEvents()
    tab._document.set(("containers", 0, "blocks", "text", "size"), 55)
    surface = tab._workspace.canvas.surface
    surface.setFocus()
    QTest.keyClick(surface, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    qapp.processEvents()
    assert tab._document.get(("containers", 0, "blocks", "text", "size")) == 40
    assert tab._document.can_redo(), "redo cleared by the undo itself"
    # The redo key sequences are the same WindowShortcuts; the offscreen
    # harness drops focus after the undo, so the handler is driven directly.
    tab._redo()
    qapp.processEvents()
    assert tab._document.get(("containers", 0, "blocks", "text", "size")) == 55
    tab.close()


# ── structural guard ─────────────────────────────────────────────────────

def test_document_writes_are_confined_to_commit_functions():
    """Direct `self._theme` writes only in the commit/apply functions."""
    allowed = {"_set", "_apply_patches", "replace", "_migrate_group_positions",
               "__init__", "_capture_structure", "_containers_mutable"}
    source = (__import__("pathlib").Path(__file__).resolve().parents[1]
              / "ui/widgets/theme_designer/document.py").read_text()
    tree = ast.parse(source)
    offenders = []

    class Visitor(ast.NodeVisitor):
        def __init__(self):
            self.function = ""

        def visit_FunctionDef(self, node):
            previous = self.function
            self.function = node.name
            self.generic_visit(node)
            self.function = previous

        def visit_Assign(self, node):
            for target in node.targets:
                if _rooted_at_theme(target) and self.function not in allowed:
                    offenders.append((self.function, node.lineno))
            self.generic_visit(node)

        def visit_AugAssign(self, node):
            if _rooted_at_theme(node.target) and self.function not in allowed:
                offenders.append((self.function, node.lineno))
            self.generic_visit(node)

    def _rooted_at_theme(node):
        while isinstance(node, (ast.Subscript, ast.Attribute)):
            if isinstance(node, ast.Attribute) and node.attr == "_theme":
                return True
            node = node.value
        return isinstance(node, ast.Attribute) and node.attr == "_theme"

    Visitor().visit(tree)
    assert offenders == [], offenders


def test_new_edit_after_undo_still_reads_modified(qapp):
    """Save, undo, then a different edit: the stack length matches again."""
    document = _document()
    document.set(("containers", 0, "blocks", "text", "size"), 30)
    document.mark_saved()
    document.undo()
    document.set(("containers", 0, "blocks", "text", "size"), 44)
    assert document.is_modified()


def test_an_edit_right_after_save_does_not_merge_into_saved(qapp):
    source = object()
    document = _document()
    document.set(("containers", 0, "blocks", "text", "size"), 30,
                 source=source)
    document.mark_saved()
    document.set(("containers", 0, "blocks", "text", "size"), 31,
                 source=source)
    assert len(document._undo) == 2, "the burst merged into the saved step"
    document.undo()
    assert not document.is_modified()


def test_evicting_the_saved_entry_keeps_modified_true(qapp):
    document = _document()
    document.set(("containers", 0, "blocks", "text", "size"), 30)
    document.mark_saved()
    for index in range(ThemeDocument.UNDO_LIMIT + 5):
        document.set(("containers", 0, "blocks",
                      "size" if index % 2 else "min_size"), 10 + index)
    assert document.is_modified()
    while document.can_undo():
        document.undo()
    assert document.is_modified(), "the saved state is unreachable now"


def test_undo_back_to_saved_reads_clean(qapp):
    document = _document()
    document.set(("containers", 0, "blocks", "text", "size"), 30)
    document.mark_saved()
    document.set(("containers", 0, "blocks", "text", "size"), 31)
    assert document.is_modified()
    document.undo()
    assert not document.is_modified()


def test_switching_to_another_theme_cannot_pull_old_content(qapp):
    document = _document()
    document.set(("containers", 0, "blocks", "text", "size"), 30)
    other = _theme()
    other["containers"][0]["blocks"]["text"]["size"] = 12
    document.replace(other, source=object())
    assert not document.can_undo() and not document.can_redo()
    assert not document.undo()
    assert document.snapshot() == other


def test_a_no_op_edit_adds_no_step(qapp):
    document = _document()
    current = document.get(("containers", 0, "blocks", "text", "size"))
    assert not document.set(("containers", 0, "blocks", "text", "size"),
                            current)
    assert not document.set_many(
        [(("containers", 0, "blocks", "text", "size"), current)])
    assert not document.preview(("containers", 0, "blocks", "text", "size"),
                                current)
    assert document._undo == [] and document._redo == []
