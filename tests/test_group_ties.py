"""Every tie makes one group, in all four combinations.

A group is derived from ties. A container tie already joins its target's
group. A group's own tie (``groups.<trunk>.position``) did not: it placed the
group but left the target out of the group, so no boundary enclosed both and
no new entry appeared in the list.

The fix is one path: the tie a group makes is stored on its trunk container,
exactly like any other tie, so membership, boundary and list all come from
the one tie tree. A group keeps its own boundary as a nested group.

The audit is in ``docs/POLISH_group_ties.md``.
"""
from __future__ import annotations

import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLabel, QWidget

import ui.tabs.theme_designer_tab as tabmod
from ui.widgets.theme_designer import container_geometry as geometry
from ui.widgets.theme_designer.container_workspace import ContainerWorkspace
from ui.widgets.theme_designer.document import ThemeDocument
from tests.test_highlight_alignment import _PreviewStub

_QAPP = None
CANVAS = (1920.0, 1080.0)


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["test"])
    return _QAPP


# ─── theme helpers ─────────────────────────────────────────────────────────

def _pin(x, y):
    return {"mode": "canvas",
            "canvas": {"aligned": None, "anchor": "top_left", "x": x, "y": y}}


def _tie(target, *, kind=None, anchor="top_left", point="top_left",
         x=40, y=0):
    edge = {"anchor": anchor, "target": target, "targetPoint": point,
            "x": x, "y": y, "unit": "px"}
    if kind:
        edge["targetKind"] = kind
    return {"mode": "edge", "edge": edge}


def _container(cid, position, width=300, height=100, layer=0, **extra):
    container = {"id": cid, "label": cid.upper(), "type": "verse",
                 "visible": True, "layer": layer, "width": width,
                 "height": height, "position": position,
                 "blocks": {"text": {}, "body": {}}}
    container.update(extra)
    return container


def _theme(containers, groups=None):
    return {"schema_version": 2, "kind": "scripture",
            "canvas": {"width": CANVAS[0], "height": CANVAS[1]},
            "containers": containers,
            "groups": groups if groups is not None else {"reference": {}}}


def _four():
    """verse, reference, translation (tied to reference), sub."""
    return _theme([
        _container("verse", _pin(100, 100), 600, 200),
        _container("reference", _pin(100, 320)),
        _container("translation", _tie("reference"), layer=1),
        _container("sub", _pin(1500, 800), 200, 80),
    ])


def _scene(document):
    return geometry.resolve_scene(document.containers(), CANVAS,
                                  styles=document.groups())


def _union(scene, ids):
    rects = [scene[cid] for cid in ids]
    x = min(r["x"] for r in rects)
    y = min(r["y"] for r in rects)
    right = max(r["x"] + r["width"] for r in rects)
    bottom = max(r["y"] + r["height"] for r in rects)
    return {"x": x, "y": y, "width": right - x, "height": bottom - y}


def _members(document, trunk):
    return geometry.nested_groups(document.containers()).get(trunk) or []


def _ropes(tab):
    return {(rope.owner, rope.target): rope
            for rope in tab._workspace.canvas.surface.ropes()}


def _rect_close(first, second, tolerance=1.0):
    return all(abs(float(first[key]) - float(second[key])) <= tolerance
               for key in ("x", "y", "width", "height"))


# ─── tab helpers ───────────────────────────────────────────────────────────

def _tab(qapp, monkeypatch, theme=None):
    monkeypatch.setattr(tabmod, "ThemePreview", _PreviewStub)
    tab = tabmod.ThemeDesignerTab()
    tab.resize(1400, 900)
    tab.show()
    qapp.processEvents()
    tab._document.replace(theme or _four(), source=object())
    qapp.processEvents()
    return tab


def _open_group(qapp, tab, trunk):
    """The canvas path: a group click on the Stage."""
    tab._workspace._on_group_selected(trunk)
    qapp.processEvents()


def _click_page(qapp, editor, value):
    toggle = editor._pages
    index = next(i for i, option in enumerate(toggle._options)
                 if option.value == value)
    rect = toggle._segment_rect(index)
    QTest.mouseClick(toggle, Qt.MouseButton.LeftButton,
                     pos=rect.center().toPoint())
    qapp.processEvents()


def _choose(qapp, editor, key, value, *, label=None):
    """Open a CompactDropdown with a real click and click the option row."""
    field = editor._position[key]
    QTest.mouseClick(field, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    popup = field._popup
    assert popup is not None and popup.isVisible(), key
    index = next(i for i, option in enumerate(field._options)
                 if option.value == value and
                 (label is None or label in str(option.label)))
    model_index = popup.model.index(index, 0)
    rect = popup.view.visualRect(model_index)
    QTest.mouseClick(popup.view.viewport(), Qt.MouseButton.LeftButton,
                     pos=rect.center())
    qapp.processEvents()


def _tie_via_panel(qapp, tab, source, target, *, group_source=False,
                   kind=None):
    """Make one tie through the real Position rows of the tab."""
    panel = tab._properties_panel
    if group_source:
        _open_group(qapp, tab, source)
    else:
        tab._on_container_selected(source)
        _click_page(qapp, panel, "container")
        qapp.processEvents()
    _choose(qapp, panel, "tie", target,
            label="group" if kind == "group" else None)


# ─── ITEM 1: four combinations, one group ───────────────────────────────────

def test_container_to_container_creates_the_group(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    _tie_via_panel(qapp, tab, "translation", "reference")
    document = tab._document
    assert _members(document, "reference") == ["reference", "translation"]
    assert "reference" in document.group_ids()
    assert "reference" in tab._workspace._group_scene()
    assert ("translation", "reference") in _ropes(tab)
    tab.close()


def test_group_to_container_creates_the_group(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    _tie_via_panel(qapp, tab, "reference", "verse", group_source=True)
    document = tab._document
    assert _members(document, "verse") == ["verse", "reference", "translation"]
    assert "verse" in document.group_ids()
    assert set(tab._workspace._group_scene()["verse"]["members"]) == {
        "verse", "reference", "translation"}
    assert ("reference", "verse") in _ropes(tab)
    tab.close()


def test_container_to_group_creates_the_group(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    _tie_via_panel(qapp, tab, "verse", "reference", kind="group")
    document = tab._document
    assert _members(document, "reference") == ["reference", "translation",
                                               "verse"]
    assert "reference" in document.group_ids()
    assert set(tab._workspace._group_scene()["reference"]["members"]) == {
        "verse", "reference", "translation"}
    assert ("verse", "reference") in _ropes(tab)
    tab.close()


def test_group_to_group_creates_the_group(qapp, monkeypatch):
    theme = _theme([
        _container("a", _pin(100, 100)),
        _container("b", _tie("a"), layer=1),
        _container("reference", _pin(700, 320)),
        _container("translation", _tie("reference"), layer=1),
    ], {"a": {}, "reference": {}})
    tab = _tab(qapp, monkeypatch, theme)
    _tie_via_panel(qapp, tab, "reference", "a", group_source=True,
                   kind="group")
    document = tab._document
    assert set(_members(document, "a")) == {"a", "b", "reference", "translation"}
    assert "a" in document.group_ids()
    assert set(tab._workspace._group_scene()["a"]["members"]) == {
        "a", "b", "reference", "translation"}
    assert ("reference", "a") in _ropes(tab)
    tab.close()


def test_one_tie_is_one_revision(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    _open_group(qapp, tab, "reference")
    before = tab._document.revision
    _choose(qapp, tab._properties_panel, "tie", "verse")
    assert tab._document.revision == before + 1
    tab.close()


def test_the_list_gets_the_new_entry_in_the_same_revision(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    _open_group(qapp, tab, "reference")
    _choose(qapp, tab._properties_panel, "tie", "verse")
    values = [option.value
              for option in tab._properties_panel._group_selector._options]
    assert "verse" in values
    assert "reference" in values
    tab.close()


# ─── ITEM 1: nesting, untie, delete, retie, roundtrip ───────────────────────

def _nested_theme():
    return _theme([
        _container("verse", _pin(100, 100), 600, 200),
        _container("reference", _tie("verse"), layer=1),
        _container("translation", _tie("reference"), layer=2),
        _container("sub", _tie("translation"), layer=3),
    ])


def test_three_levels_are_visible_in_the_list_and_the_scene(qapp):
    document = ThemeDocument(_nested_theme())
    groups = geometry.nested_groups(document.containers())
    assert groups["verse"] == ["verse", "reference", "translation", "sub"]
    assert groups["reference"] == ["reference", "translation", "sub"]
    assert groups["translation"] == ["translation", "sub"]
    assert document.group_ids() == ["verse", "reference", "translation"]
    workspace = ContainerWorkspace()
    workspace.resize(900, 700)
    workspace.bind_document(document, "verse")
    workspace.show()
    qapp.processEvents()
    scene = workspace._group_scene()
    assert set(scene["verse"]["members"]) == {"verse", "reference",
                                             "translation", "sub"}
    assert set(scene["reference"]["members"]) == {"reference", "translation",
                                                 "sub"}
    assert set(scene["translation"]["members"]) == {"translation", "sub"}
    workspace.close()


def test_untie_removes_the_parent_entry_and_keeps_the_child(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    _tie_via_panel(qapp, tab, "reference", "verse", group_source=True)
    document = tab._document
    assert "verse" in document.group_ids()
    _open_group(qapp, tab, "reference")
    _choose(qapp, tab._properties_panel, "tie", "canvas")
    assert "verse" not in document.group_ids()
    assert _members(document, "reference") == ["reference", "translation"]
    assert "verse" not in tab._workspace._group_scene()
    assert "reference" in tab._workspace._group_scene()
    tab.close()


def test_delete_target_keeps_the_child_group(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    _tie_via_panel(qapp, tab, "reference", "verse", group_source=True)
    tab._document.delete_container("verse")
    assert _members(tab._document, "reference") == ["reference", "translation"]
    assert "reference" in tab._document.group_ids()
    assert "verse" not in tab._workspace._group_scene()
    tab.close()


def test_retie_after_untie_creates_the_group_again(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    _open_group(qapp, tab, "reference")
    panel = tab._properties_panel
    _choose(qapp, panel, "tie", "verse")
    _choose(qapp, panel, "tie", "canvas")
    _choose(qapp, panel, "tie", "sub")
    assert set(_members(tab._document, "sub")) == {"sub", "reference",
                                                  "translation"}
    assert "sub" in tab._document.group_ids()
    tab.close()


def test_save_and_load_roundtrip_keeps_the_group(qapp, monkeypatch, tmp_path):
    tab = _tab(qapp, monkeypatch)
    _tie_via_panel(qapp, tab, "reference", "verse", group_source=True)
    path = tmp_path / "theme.json"
    path.write_text(json.dumps(tab._document.snapshot()))
    loaded = ThemeDocument(json.loads(path.read_text()))
    assert _members(loaded, "verse") == ["verse", "reference", "translation"]
    assert "verse" in loaded.group_ids()
    tab.close()


def test_external_edit_is_followed(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    changed = _four()
    changed["containers"][1]["position"] = _tie("verse")
    tab._document.replace(changed, source=object())
    qapp.processEvents()
    assert _members(tab._document, "verse") == ["verse", "reference",
                                               "translation"]
    assert "verse" in tab._properties_panel.document_group_ids()
    tab.close()


# ─── ITEM 1: a tie never moves a container ─────────────────────────────────

def test_tie_creation_does_not_move_any_container(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    before = _scene(tab._document)
    _tie_via_panel(qapp, tab, "reference", "verse", group_source=True)
    after = _scene(tab._document)
    for cid in before:
        assert _rect_close(before[cid], after[cid]), cid
    tab.close()


def test_tie_creation_with_a_grown_trunk_keeps_the_painted_rect(qapp,
                                                               monkeypatch):
    tab = _tab(qapp, monkeypatch)
    scene = _scene(tab._document)
    grown = dict(scene["reference"])
    grown["height"] = float(grown["height"]) + 120.0
    painted = {cid: (r["x"], r["y"], r["width"], r["height"])
               for cid, r in scene.items()}
    painted["reference"] = (grown["x"], grown["y"], grown["width"],
                            grown["height"])
    tab._properties_panel.set_painted_rects(painted)
    _tie_via_panel(qapp, tab, "reference", "verse", group_source=True)
    resolved = _scene(tab._document)["reference"]
    # The grown height is renderer-only and is never stored; the position it
    # paints at is kept, and the stored size is untouched.
    assert (resolved["x"], resolved["y"]) == pytest.approx(
        (grown["x"], grown["y"]), abs=1.0)
    assert (resolved["width"], resolved["height"]) == pytest.approx(
        (scene["reference"]["width"], scene["reference"]["height"]))
    tab.close()


# ─── ITEM 2: boundary is the recursive union ────────────────────────────────

def test_boundary_is_the_member_union_plus_padding(qapp, monkeypatch):
    theme = _four()
    theme["groups"] = {"reference": {"padding": 12}}
    tab = _tab(qapp, monkeypatch, theme)
    _tie_via_panel(qapp, tab, "reference", "verse", group_source=True)
    scene = _scene(tab._document)
    box = tab._workspace._group_scene()["verse"]["rect"]
    union = _union(scene, ["verse", "reference", "translation"])
    # The parent group has no style padding of its own; the member frames are
    # what the box covers.
    assert box["x"] == pytest.approx(union["x"], abs=1.0)
    assert box["y"] == pytest.approx(union["y"], abs=1.0)
    assert box["width"] == pytest.approx(union["width"], abs=1.0)
    assert box["height"] == pytest.approx(union["height"], abs=1.0)
    tab.close()


def test_nested_boundaries_both_show_and_the_parent_encloses_the_child(qapp):
    document = ThemeDocument(_nested_theme())
    workspace = ContainerWorkspace()
    workspace.resize(900, 700)
    workspace.bind_document(document, "verse")
    workspace.show()
    qapp.processEvents()
    scene = workspace._group_scene()
    parent, child = scene["verse"]["rect"], scene["reference"]["rect"]
    assert parent["x"] <= child["x"]
    assert parent["y"] <= child["y"]
    assert parent["x"] + parent["width"] >= child["x"] + child["width"]
    assert parent["y"] + parent["height"] >= child["y"] + child["height"]
    workspace.close()


def test_boundary_follows_a_member_drag_and_growth(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    _tie_via_panel(qapp, tab, "reference", "verse", group_source=True)
    scene = _scene(tab._document)
    painted = {cid: dict(r) for cid, r in scene.items()}
    tab._workspace._on_grown_rects(painted)
    qapp.processEvents()
    members = tab._workspace._group_scene()["verse"]["members"]
    base = tab._workspace._group_scene()["verse"]["rect"]
    assert _rect_close(base, _union(painted, members))
    # A member grows: the boundary follows the painted rects.
    grown_member = dict(painted["translation"])
    grown_member["width"] = float(grown_member["width"]) + 900
    grown_member["height"] = float(grown_member["height"]) + 400
    painted["translation"] = grown_member
    tab._workspace._on_grown_rects(painted)
    qapp.processEvents()
    grown = tab._workspace._group_scene()["verse"]["rect"]
    assert _rect_close(grown, _union(painted, members))
    assert (grown["width"], grown["height"]) != (base["width"],
                                                 base["height"])
    tab.close()


# ─── ITEM 3: no content parameters for a group ─────────────────────────────

def _content_visible_names(editor):
    names = []
    for widget in editor._scroll.widget().findChildren(QWidget):
        if not widget.isVisible():
            continue
        label = widget.text() if isinstance(widget, QLabel) else ""
        if label:
            names.append(label)
    return names


def test_selecting_a_group_hides_the_content_panel(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    _open_group(qapp, tab, "reference")
    assert tab._workspace.text_panel.content_hidden() is True
    assert _content_visible_names(tab._workspace.text_panel) == []
    tab._on_container_selected("translation")
    qapp.processEvents()
    assert tab._workspace.text_panel.content_hidden() is False
    tab.close()


def test_group_selection_from_the_list_hides_the_content_panel(qapp,
                                                              monkeypatch):
    tab = _tab(qapp, monkeypatch)
    _open_group(qapp, tab, "reference")
    tab._properties_panel._on_group_selector_changed("reference")
    qapp.processEvents()
    assert tab._workspace.text_panel.content_hidden() is True
    tab.close()


def test_group_selection_from_the_keyboard_hides_the_content_panel(qapp,
                                                                  monkeypatch):
    tab = _tab(qapp, monkeypatch)
    _open_group(qapp, tab, "reference")
    selector = tab._properties_panel._group_selector
    QTest.keyClick(selector, Qt.Key.Key_Down)      # opens the popup
    qapp.processEvents()
    popup = selector._popup
    assert popup is not None and popup.isVisible()
    QTest.keyClick(popup.view, Qt.Key.Key_Down)
    QTest.keyClick(popup.view, Qt.Key.Key_Return)
    qapp.processEvents()
    assert tab._workspace.text_panel.content_hidden() is True
    tab.close()


def test_container_after_group_restores_the_left_panel_content(qapp,
                                                              monkeypatch):
    tab = _tab(qapp, monkeypatch)
    _open_group(qapp, tab, "reference")
    tab._on_container_selected("translation")
    qapp.processEvents()
    panel = tab._properties_panel
    assert panel._page() == "container"
    labels = _content_visible_names(panel)
    assert "Type" in labels, labels
    tab.close()


# ─── the app's saved data: a legacy group position on load ─────────────────

def _legacy_theme(group_position):
    return _theme([
        _container("verse", _pin(100, 100), 600, 200),
        _container("reference", _pin(100, 320)),
        _container("translation", _tie("reference"), layer=1),
    ], {"reference": {"positionDriver": "group",
                      "position": group_position}})


def test_a_stored_group_position_becomes_a_trunk_tie_on_load(qapp):
    legacy = _legacy_theme(_tie("verse"))
    raw = geometry.resolve_scene(legacy["containers"], CANVAS,
                                 styles=legacy["groups"])
    document = ThemeDocument(legacy)
    assert document.get(
        ("containers", 1, "position", "edge", "target")) == "verse"
    assert "position" not in document.group_style("reference")
    assert "positionDriver" not in document.group_style("reference")
    assert _members(document, "verse") == ["verse", "reference", "translation"]
    assert "verse" in document.group_ids()
    migrated = geometry.resolve_scene(document.containers(), CANVAS,
                                      styles=document.groups())
    for cid in raw:
        assert _rect_close(raw[cid], migrated[cid], 0.01), cid


def test_a_canvas_group_position_becomes_a_trunk_pin_on_load(qapp):
    legacy = _legacy_theme(_pin(500, 400))
    raw = geometry.resolve_scene(legacy["containers"], CANVAS,
                                 styles=legacy["groups"])
    document = ThemeDocument(legacy)
    assert "position" not in document.group_style("reference")
    assert "positionDriver" not in document.group_style("reference")
    migrated = geometry.resolve_scene(document.containers(), CANVAS,
                                      styles=document.groups())
    for cid in raw:
        assert _rect_close(raw[cid], migrated[cid], 0.01), cid


def test_two_group_positions_migrate_without_moving_anything(qapp):
    legacy = _theme([
        _container("verse", _pin(100, 100), 600, 200),
        _container("reference", _pin(100, 320)),
        _container("translation", _tie("reference"), layer=1),
        _container("other", _pin(1200, 700)),
    ], {"reference": {"positionDriver": "group", "position": _tie("verse")},
        "other": {"positionDriver": "group", "position": _tie("reference",
                                                              kind="group")}})
    raw = geometry.resolve_scene(legacy["containers"], CANVAS,
                                 styles=legacy["groups"])
    document = ThemeDocument(legacy)
    migrated = geometry.resolve_scene(document.containers(), CANVAS,
                                      styles=document.groups())
    for cid in raw:
        assert _rect_close(raw[cid], migrated[cid], 0.01), cid
    assert "verse" in document.group_ids()


def test_the_migration_runs_on_replace(qapp):
    document = ThemeDocument(_four())
    document.replace(_legacy_theme(_tie("verse")), source=object())
    assert "verse" in document.group_ids()
    assert "positionDriver" not in document.group_style("reference")


# ─── switching groups rebinds the Position section ─────────────────────────

def test_switching_groups_rebinds_the_position_section(qapp, monkeypatch):
    theme = _theme([
        _container("a", _pin(100, 100)),
        _container("b", _tie("a"), layer=1),
        _container("reference", _pin(700, 320)),
        _container("translation", _tie("reference"), layer=1),
    ], {"a": {}, "reference": {}})
    tab = _tab(qapp, monkeypatch, theme)
    _open_group(qapp, tab, "a")
    tab._properties_panel._on_group_selector_changed("reference")
    qapp.processEvents()
    assert tab._properties_panel._position_group_trunk == "reference"
    before_a = tab._document.get(("containers", 0, "position"))
    tab._properties_panel._position["x"].set_value(
        tab._properties_panel._position["x"].numeric_value() + 9, emit=True)
    qapp.processEvents()
    assert tab._document.get(("containers", 0, "position")) == before_a
    assert tab._document.get(("containers", 2, "position")) is not None
    tab.close()


# ─── group alignment uses the virtual group points ─────────────────────────

def _click_grid(qapp, editor, point):
    grid = editor._position["grid"]
    row, column = {
        "top_left": (0, 0), "top": (0, 1), "top_right": (0, 2),
        "left": (1, 0), "center": (1, 1), "right": (1, 2),
        "bottom_left": (2, 0), "bottom": (2, 1), "bottom_right": (2, 2),
    }[point]
    rect = grid._cell_rect(row, column)
    QTest.mouseClick(grid, Qt.MouseButton.LeftButton,
                     pos=rect.center().toPoint())
    qapp.processEvents()


def _group_box(document, trunk):
    containers = [c for c in document.containers() if isinstance(c, dict)]
    scene = geometry.resolve_scene(containers, CANVAS,
                                   styles=document.groups())
    layout = geometry.any_group_layout(containers, CANVAS, trunk,
                                       styles=document.groups())
    return geometry.group_rect_from_scene(scene, layout, trunk, use_scene=True)


def _pair_theme():
    return _theme([
        _container("verse", _pin(100, 100), 600, 200),
        _container("reference", _pin(100, 320)),
        _container("translation", _tie("reference"), layer=1),
    ])


def test_group_align_places_the_group_box_by_its_virtual_point(qapp,
                                                               monkeypatch):
    tab = _tab(qapp, monkeypatch, _pair_theme())
    _open_group(qapp, tab, "reference")
    revision = tab._document.revision
    _click_grid(qapp, tab._properties_panel, "center")
    box = _group_box(tab._document, "reference")
    assert box["x"] + box["width"] / 2 == pytest.approx(CANVAS[0] / 2, abs=0.5)
    assert box["y"] + box["height"] / 2 == pytest.approx(CANVAS[1] / 2, abs=0.5)
    assert tab._document.revision == revision + 1
    tab.close()


def test_group_align_shows_the_virtual_cell_after_placement(qapp,
                                                            monkeypatch):
    tab = _tab(qapp, monkeypatch, _pair_theme())
    _open_group(qapp, tab, "reference")
    _click_grid(qapp, tab._properties_panel, "bottom_right")
    assert tab._properties_panel._position["grid"].value() == "bottom_right"
    tab.close()


def test_group_offset_fields_move_the_group_box(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch, _pair_theme())
    _open_group(qapp, tab, "reference")
    _click_grid(qapp, tab._properties_panel, "center")
    before = _group_box(tab._document, "reference")
    field = tab._properties_panel._position["x"]
    field.set_value(20, emit=True)
    qapp.processEvents()
    after = _group_box(tab._document, "reference")
    assert after["x"] == pytest.approx(before["x"] + 20, abs=0.5)
    tab.close()


def test_group_tie_still_writes_the_trunk_container(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch, _pair_theme())
    _open_group(qapp, tab, "reference")
    _choose(qapp, tab._properties_panel, "tie", "verse")
    edge = tab._document.get(("containers", 1, "position", "edge"))
    assert edge["target"] == "verse"
    assert "position" not in tab._document.group_style("reference")
    tab.close()
