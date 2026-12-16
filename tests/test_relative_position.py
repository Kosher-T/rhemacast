"""Changing what X and Y mean must not move the container.

Every control that reinterprets the position numbers (My point, Tie to, Tie
target, untie, retie, canvas point, mode) is driven through the real widgets.
The branch keeps its rendered rectangle and the stored X/Y reproduce it.

The audit is in docs/POLISH_relative_position.md. The one resolver is
``container_geometry._tie_rect`` (mirrored by ``_tieRect`` in both renderers).
"""
from __future__ import annotations

import copy
import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QWidget

# Must precede the first QApplication: display_view imports QtWebEngine.
QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)

from ui.widgets.theme_designer import container_geometry as geometry
from ui.widgets.theme_designer.container_workspace import ContainerWorkspace
from ui.widgets.theme_designer.document import ThemeDocument

_QAPP = None
CANVAS = (1920, 1080)
POINTS = ("top_left", "top", "top_right", "left", "center", "right",
          "bottom_left", "bottom", "bottom_right")


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["test"])
    return _QAPP


# ─── theme helpers ─────────────────────────────────────────────────────────

def _pin(x, y, anchor="top_left"):
    return {"mode": "canvas",
            "canvas": {"aligned": None, "anchor": anchor, "x": x, "y": y}}


def _tie(target, *, anchor="top_left", point="bottom_left", x=60, y=40,
         unit=None, kind=None):
    edge = {"anchor": anchor, "target": target, "targetPoint": point,
            "x": x, "y": y}
    if unit:
        edge["unit"] = unit
    if kind:
        edge["targetKind"] = kind
    return {"mode": "edge", "edge": edge}


def _container(cid, position, *, width, height, layer=0):
    return {"id": cid, "label": cid.upper(), "type": "verse", "visible": True,
            "layer": layer, "width": width, "height": height,
            "position": position, "blocks": {"text": {}, "body": {}}}


def _theme(*, off_canvas=False):
    """Reference is the trunk of the branch translation."""
    return {
        "kind": "scripture",
        "canvas": {"width": CANVAS[0], "height": CANVAS[1]},
        "groups": {"verse": {}},
        "containers": [
            _container("verse", _pin(200, 200), width=600, height=300),
            _container("reference",
                       _tie("verse", anchor="top_left",
                            point="bottom_left", x=60, y=40),
                       width=400, height=120, layer=1),
            _container("translation",
                       _tie("reference", anchor="center",
                            point="top_right",
                            x=-1500 if off_canvas else 50,
                            y=-900 if off_canvas else 30),
                       width=300, height=80, layer=2),
            _container("other", _pin(1500, 800), width=200, height=100,
                       layer=3),
        ],
    }


def _scene(editor, containers=None, styles=None):
    containers = containers if containers is not None else editor._containers()
    styles = styles if styles is not None else editor._styles()
    return geometry.resolve_scene(containers, editor._canvas_extents(),
                                  styles=styles)


def _edge(editor, cid="translation"):
    for index, container in enumerate(editor._containers()):
        if str(container.get("id")) == cid:
            return copy.deepcopy(editor._get(
                ("containers", index, "position", "edge")))
    raise AssertionError(cid)


def _container_in(editor, cid):
    return next(c for c in editor._containers()
                if str(c.get("id")) == cid)


def _same(first, second, tolerance=1.0):
    return (first is not None and second is not None
            and abs(first["x"] - second["x"]) <= tolerance
            and abs(first["y"] - second["y"]) <= tolerance
            and abs(first["width"] - second["width"]) <= tolerance
            and abs(first["height"] - second["height"]) <= tolerance)


def _stored_reproduces(editor, cid="translation"):
    """The stored X/Y, through the one resolver, give the rendered rect."""
    scene = _scene(editor)
    edge = _edge(editor, cid)
    container = _container_in(editor, cid)
    target = scene.get(str(edge.get("target")))
    if target is None:
        return None
    return geometry._tie_rect(target, float(container["width"]),
                              float(container["height"]), edge)


# ─── editor helpers ───────────────────────────────────────────────────────

def _editor(qapp, theme=None, selected="translation"):
    from ui.widgets.theme_designer import ThemePropertyEditor

    document = ThemeDocument(theme or _theme())
    editor = ThemePropertyEditor()
    editor.resize(260, 1100)
    editor.bind_document(document, selected)
    editor._pages.set_value("container")
    editor._on_page("container")
    editor.show()
    qapp.processEvents()
    return editor, document


def _choose(qapp, editor, key, value):
    """Open a CompactDropdown with a real click and click the option row."""
    field = editor._position[key]
    QTest.mouseClick(field, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    popup = field._popup
    assert popup is not None and popup.isVisible(), key
    index = next(i for i, option in enumerate(field._options)
                 if option.value == value)
    model_index = popup.model.index(index, 0)
    rect = popup.view.visualRect(model_index)
    QTest.mouseClick(popup.view.viewport(), Qt.MouseButton.LeftButton,
                     pos=rect.center())
    qapp.processEvents()


def _click_mode(qapp, editor, value):
    toggle = editor._position["mode"]
    index = next(i for i, option in enumerate(toggle._options)
                 if option.value == value)
    rect = toggle._segment_rect(index)
    QTest.mouseClick(toggle, Qt.MouseButton.LeftButton,
                     pos=QPoint(int(rect.center().x()),
                                int(rect.center().y())))
    qapp.processEvents()


def _click_grid(qapp, editor, point):
    grid = editor._position["grid"]
    row, column = {
        "top_left": (0, 0), "top": (0, 1), "top_right": (0, 2),
        "left": (1, 0), "center": (1, 1), "right": (1, 2),
        "bottom_left": (2, 0), "bottom": (2, 1), "bottom_right": (2, 2),
    }[point]
    rect = grid._cell_rect(row, column)
    pos = QPoint(int(rect.center().x()), int(rect.center().y()))
    QTest.mousePress(grid, Qt.MouseButton.LeftButton, pos=pos)
    QTest.mouseRelease(grid, Qt.MouseButton.LeftButton, pos=pos)
    qapp.processEvents()


# ─── ITEM 1: preserve on change ────────────────────────────────────────────

def test_81_point_combinations_keep_the_rendered_rect(qapp):
    """All 9x9 My point / Tie to pairs, each change preserving the rect."""
    editor, _document = _editor(qapp)
    start = _scene(editor)["translation"]
    for my in POINTS:
        for to in POINTS:
            _choose(qapp, editor, "point", my)
            after_my = _scene(editor)["translation"]
            assert _same(start, after_my), ("my point", my, to, start, after_my)
            _choose(qapp, editor, "target_point", to)
            after_to = _scene(editor)["translation"]
            assert _same(start, after_to), ("tie to", my, to, start, after_to)
            assert _same(_stored_reproduces(editor), after_to), (my, to)
    editor.close()


def test_81_point_combinations_with_a_grown_trunk_and_offcanvas_branch(qapp):
    """The grown render (trunk size copied in) keeps its rect too.

    Growth is a renderer fact: the renderer re-resolves with the grown size.
    Here the same copy is resolved, and the branch starts partly off canvas.
    """
    editor, _document = _editor(qapp, _theme(off_canvas=True))
    grown = {"reference": (800, 500)}

    def grown_scene():
        containers = copy.deepcopy(editor._containers())
        for container in containers:
            size = grown.get(str(container.get("id")))
            if size:
                container["width"], container["height"] = size
        return geometry.resolve_scene(containers, editor._canvas_extents(),
                                      styles=editor._styles())

    start_scene = grown_scene()
    # The renderer's painted rects, fed as the live tab feeds them.
    editor.set_painted_rects({
        cid: (rect["x"], rect["y"], rect["width"], rect["height"])
        for cid, rect in start_scene.items()})
    start = start_scene["translation"]
    assert start["x"] < 0 or start["y"] < 0 or start["x"] + start["width"] > \
        CANVAS[0] or start["y"] + start["height"] > CANVAS[1]
    for my in POINTS:
        for to in POINTS:
            _choose(qapp, editor, "point", my)
            _choose(qapp, editor, "target_point", to)
            after = grown_scene()["translation"]
            assert _same(start, after), (my, to, start, after)
    editor.close()


def test_tie_target_change_untie_and_retie_keep_the_rect(qapp):
    editor, _document = _editor(qapp)
    start = _scene(editor)["translation"]
    _choose(qapp, editor, "tie", "other")
    assert _same(start, _scene(editor)["translation"]), "retarget to other"
    _choose(qapp, editor, "tie", "canvas")
    assert _same(start, _scene(editor)["translation"]), "untie"
    _choose(qapp, editor, "tie", "reference")
    assert _same(start, _scene(editor)["translation"]), "retie"
    editor.close()


def test_free_container_edge_anchor_change_keeps_the_rect(qapp):
    editor, _document = _editor(qapp, selected="verse")
    _click_mode(qapp, editor, "edge")
    start = _scene(editor)["verse"]
    for point in POINTS:
        _choose(qapp, editor, "point", point)
        assert _same(start, _scene(editor)["verse"]), point
    editor.close()


def test_canvas_point_change_keeps_the_rect(qapp):
    editor, _document = _editor(qapp, selected="verse")
    _click_mode(qapp, editor, "edge")
    start = _scene(editor)["verse"]
    for point in POINTS:
        _choose(qapp, editor, "canvas_point", point)
        assert _same(start, _scene(editor)["verse"]), point
    editor.close()


def test_mode_change_keeps_the_rect(qapp):
    editor, _document = _editor(qapp)
    start = _scene(editor)["translation"]
    for mode in ("canvas", "edge", "canvas", "edge"):
        _click_mode(qapp, editor, mode)
        assert _same(start, _scene(editor)["translation"]), mode
    editor.close()


def test_percent_unit_payload_keeps_the_rect(qapp):
    """No unit widget exists; a percent payload is edited through the tie."""
    theme = _theme()
    theme["containers"][2]["position"] = _tie(
        "reference", anchor="center", point="top_right", x=5, y=4,
        unit="percent")
    editor, _document = _editor(qapp, theme)
    start = _scene(editor)["translation"]
    _choose(qapp, editor, "point", "bottom_right")
    assert _same(start, _scene(editor)["translation"])
    assert _edge(editor).get("unit") == "percent"
    editor.close()


def test_branch_width_and_height_are_byte_identical(qapp):
    editor, _document = _editor(qapp)
    before = (_container_in(editor, "translation")["width"],
              _container_in(editor, "translation")["height"])
    for my, to in (("top_left", "bottom_right"), ("right", "left"),
                   ("center", "center")):
        _choose(qapp, editor, "point", my)
        _choose(qapp, editor, "target_point", to)
    _click_mode(qapp, editor, "canvas")
    _click_mode(qapp, editor, "edge")
    after = (_container_in(editor, "translation")["width"],
             _container_in(editor, "translation")["height"])
    assert after == before
    editor.close()


def test_100_cycles_do_not_drift(qapp):
    editor, _document = _editor(qapp)
    _choose(qapp, editor, "point", "top_left")
    _choose(qapp, editor, "target_point", "top_left")
    base = copy.deepcopy(_edge(editor))
    for _ in range(100):
        _choose(qapp, editor, "point", "bottom_right")
        _choose(qapp, editor, "point", "top_left")
        _choose(qapp, editor, "target_point", "bottom_right")
        _choose(qapp, editor, "target_point", "top_left")
    final = _edge(editor)
    assert (final.get("x"), final.get("y")) == (base.get("x"), base.get("y"))
    assert (final.get("anchor"), final.get("targetPoint")) == \
        (base.get("anchor"), base.get("targetPoint"))
    editor.close()


def test_save_and_load_roundtrip_keeps_the_rect(qapp):
    editor, document = _editor(qapp)
    start = _scene(editor)["translation"]
    _choose(qapp, editor, "point", "bottom_right")
    _choose(qapp, editor, "target_point", "top_left")
    saved = json.loads(json.dumps(document.snapshot()))
    loaded = ThemeDocument(saved)
    scene = geometry.resolve_scene(loaded.containers(),
                                   loaded._canvas_size(),
                                   styles=loaded.groups())
    assert _same(start, scene["translation"])


def test_each_reinterpretation_is_one_revision(qapp):
    """The change and the recalculated X/Y land together, no extra step."""
    editor, document = _editor(qapp)
    actions = (
        ("untie", lambda: _choose(qapp, editor, "tie", "canvas")),
        ("canvas point", lambda: _choose(qapp, editor, "canvas_point",
                                         "center")),
        ("my point", lambda: _choose(qapp, editor, "point", "bottom_right")),
        ("mode canvas", lambda: _click_mode(qapp, editor, "canvas")),
        ("mode edge", lambda: _click_mode(qapp, editor, "edge")),
        ("retie", lambda: _choose(qapp, editor, "tie", "reference")),
        ("tie to", lambda: _choose(qapp, editor, "target_point", "top_left")),
    )
    for name, action in actions:
        before = document.revision
        action()
        assert document.revision == before + 1, name
    editor.close()


# ─── ITEM 2: live reflection of position ─────────────────────────────────

class _PreviewStub(QWidget):
    """Headless stand-in: the real renderer is checked in the ITEM 4 run."""

    def __init__(self, *args, **kwargs):
        super().__init__()

    def apply_theme(self, theme):
        self.theme = copy.deepcopy(theme)

    def set_verse(self, sample_id):
        pass


def _tab(qapp, monkeypatch, theme=None):
    import ui.tabs.theme_designer_tab as tabmod

    monkeypatch.setattr(tabmod, "ThemePreview", _PreviewStub)
    tab = tabmod.ThemeDesignerTab()
    tab.resize(1400, 900)
    tab.show()
    qapp.processEvents()
    tab._document.replace(theme or _theme(), source=object())
    qapp.processEvents()
    tab._workspace.set_selected("translation", emit=True)
    tab._properties_panel._pages.set_value("container")
    tab._properties_panel._on_page("container")
    qapp.processEvents()
    return tab


def _tab_box(tab, cid):
    return next(b for b in tab._workspace._boxes() if b.id == cid)


def _tab_drag(qapp, tab, cid, dx, dy, *, steps=3, probe=None):
    """Press, move (one probe per frame), release: real events on the Stage."""
    surface = tab._workspace.canvas.surface
    rect = surface._box_rect(_tab_box(tab, cid))
    start = QPoint(int(round(rect.center().x())),
                   int(round(rect.center().y())))
    QTest.mousePress(surface, Qt.MouseButton.LeftButton, pos=start)
    qapp.processEvents()
    for step in range(1, steps + 1):
        QTest.mouseMove(surface, start + QPoint(dx * step // steps,
                                               dy * step // steps))
        QTest.qWait(25)
        qapp.processEvents()
        if probe is not None:
            probe(step)
    QTest.mouseRelease(surface, Qt.MouseButton.LeftButton,
                       pos=start + QPoint(dx, dy))
    qapp.processEvents()


def _xy_fields(tab):
    position = tab._properties_panel._position
    return (position["x"].numeric_value(), position["y"].numeric_value())


def test_x_y_fields_follow_a_branch_drag(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    before = _xy_fields(tab)
    frames = []
    _tab_drag(qapp, tab, "translation", 40, 25,
              probe=lambda _step: frames.append(_xy_fields(tab)))
    assert frames and frames[-1] != before, (before, frames)
    stored = _edge(tab._properties_panel)
    assert _xy_fields(tab) == pytest.approx(
        (float(stored.get("x")), float(stored.get("y"))), abs=0.01)
    tab.close()


def test_x_y_fields_stay_while_the_trunk_drags(qapp, monkeypatch):
    """The branch follows the trunk; its X/Y offset does not change.

    A press on the trunk selects the trunk, so the branch panel is read after
    the drag; every preview frame is checked for the branch payload instead.
    """
    tab = _tab(qapp, monkeypatch)
    before = _xy_fields(tab)
    previews = []
    tab._workspace.preview_changed.connect(
        lambda theme: previews.append(copy.deepcopy(theme)))

    def branch(theme):
        return next(c for c in theme["containers"]
                    if c["id"] == "translation")

    def rect(theme):
        return geometry.resolve_scene(
            theme["containers"], (1920, 1080),
            styles=theme.get("groups", {})).get("translation")

    _tab_drag(qapp, tab, "reference", 35, 20)
    assert previews
    assert all((branch(t)["position"]["edge"]["x"],
                branch(t)["position"]["edge"]["y"]) == (before[0], before[1])
               for t in previews)
    assert rect(previews[-1]) != rect(previews[0])
    tab.close()


def test_x_y_fields_stay_when_the_trunk_grows(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    before = _xy_fields(tab)
    tab._workspace._on_grown_rects({
        "reference": {"x": 300, "y": 300, "width": 800, "height": 500}})
    qapp.processEvents()
    assert _xy_fields(tab) == before
    assert _tab_box(tab, "reference").width == 800
    tab.close()


def test_idle_60_frames_do_no_work(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    _tab_drag(qapp, tab, "translation", 20, 10)
    qapp.processEvents()
    revisions = tab._document.revision
    updates = tab._workspace._overlay_update_count
    previews = []
    tab._workspace.preview_changed.connect(lambda _t: previews.append(1))
    for _ in range(60):
        QTest.qWait(16)
        qapp.processEvents()
    assert tab._document.revision == revisions
    assert tab._workspace._overlay_update_count == updates
    assert previews == []
    tab.close()
