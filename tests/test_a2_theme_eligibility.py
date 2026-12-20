"""A2 addendum: one eligibility check for every tab.

A theme is listed in a tab only if it can show something for that tab. The
rule is one function driven by the content type registry.
"""
from __future__ import annotations

import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import ui.widgets.display_view  # noqa: F401  (WebEngine pre-import rule)

from PyQt6.QtWidgets import QApplication, QLabel
from PyQt6.QtTest import QTest
from PyQt6.QtCore import Qt

import pytest

from core import content_types, theme_loader

_APP = None


@pytest.fixture(scope="module")
def qapp():
    global _APP
    _APP = QApplication.instance() or QApplication(["test"])
    return _APP


@pytest.fixture()
def themes_root(tmp_path, monkeypatch):
    root = tmp_path / "themes"
    (root / "scripture").mkdir(parents=True)
    (root / "freeform").mkdir()
    monkeypatch.setattr(theme_loader, "_THEMES_DIR", root)
    theme_loader.reload_themes()
    yield root
    theme_loader.reload_themes()


def _container(kind):
    return {
        "id": f"c_{kind}", "label": kind, "type": kind, "visible": True,
        "layer": 1,
        "position": {"mode": "canvas", "anchor": "top_left",
                     "canvas": {"aligned": None, "anchor": "top_left",
                                "x": 40, "y": 40}},
        "width": 800, "height": 200,
        "blocks": {"text": {"size": 40, "color": "#ffffff"},
                   "body": {"valign": "center", "padding": 0}},
    }


def _theme(name, kinds):
    return {"schema_version": 2, "name": name, "label": name,
            "canvas": {"width": 1920, "height": 1080,
                       "background": "transparent"},
            "containers": [_container(kind) for kind in kinds]}


def _write(root, name, kinds, subdir="scripture"):
    path = root / subdir / f"{name}.json"
    path.write_text(json.dumps(_theme(name, kinds)), encoding="utf-8")
    return path


# ─── one eligibility check ────────────────────────────────────────────────

def test_one_check_decides_both_lists(themes_root):
    from core.theme_classify import theme_serves
    _write(themes_root, "verse_only", ["verse"])
    _write(themes_root, "custom_only", ["custom"], subdir="freeform")
    _write(themes_root, "both", ["verse", "deck_title"], subdir="freeform")
    _write(themes_root, "nothing", ["none"], subdir="freeform")
    theme_loader.reload_themes()

    scripture = set(theme_loader.get_themes_by_kind(theme_loader.SCRIPTURE))
    freeform = set(theme_loader.get_themes_by_kind(theme_loader.FREEFORM))
    assert scripture == {"verse_only", "both"}
    assert freeform == {"custom_only", "both"}
    assert "nothing" not in scripture | freeform
    assert theme_serves("scripture", _theme("x", ["reference"]))
    assert not theme_serves("scripture", _theme("x", ["custom"]))
    assert theme_serves("freeform", _theme("x", ["deck_title"]))
    assert not theme_serves("freeform", _theme("x", ["none"]))


def test_the_scripture_rule_is_the_old_one():
    """Old rule: any verse/reference/translation container. New check must
    agree for every combination of the five original types."""
    from itertools import combinations
    from core.theme_classify import theme_serves
    old_types = {"verse", "reference", "translation"}
    base = ["verse", "reference", "translation", "custom", "none"]
    for size in range(len(base) + 1):
        for kinds in combinations(base, size):
            old = bool(set(kinds) & old_types)
            assert theme_serves("scripture", _theme("x", kinds)) is old, kinds


def test_classify_and_listing_delegate_to_the_one_check(monkeypatch):
    import core.theme_classify as tc

    def boom(*_args):
        raise AssertionError("eligibility must go through theme_serves")

    monkeypatch.setattr(tc, "theme_serves", boom)
    with pytest.raises(AssertionError):
        tc.classify(_theme("x", ["verse"]))
    with pytest.raises(AssertionError):
        theme_loader.get_themes_by_kind(theme_loader.SCRIPTURE)


def test_no_other_module_decides_eligibility():
    """A container-type membership test may exist only in theme_classify."""
    import ast
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    allowed = os.path.join(root, "core", "theme_classify.py")
    offenders = []
    for folder in ("core", "ui"):
        for dirpath, _dirs, files in os.walk(os.path.join(root, folder)):
            if "__pycache__" in dirpath:
                continue
            for name in files:
                path = os.path.join(dirpath, name)
                if not name.endswith(".py") or path == allowed:
                    continue
                tree = ast.parse(open(path, encoding="utf-8").read(), path)
                for node in ast.walk(tree):
                    if not isinstance(node, ast.Compare):
                        continue
                    if not any(isinstance(op, ast.In) for op in node.ops):
                        continue
                    sides = [node.left, *node.comparators]
                    # Exactly the shape of an eligibility test: a
                    # container's type checked for membership.
                    if any("container" in ast.unparse(side)
                           and "type" in ast.unparse(side) for side in sides):
                        offenders.append((os.path.relpath(path, root),
                                          node.lineno,
                                          ast.unparse(node)))
    assert not offenders, offenders
