"""M1 batch 1 proof: shipped-theme round-trip gate (M1-25) and offscreen
Designer smoke (M1-26).

The tab is built with a lightweight preview stub: these gates exercise the
real property/workspace/animation panels and the one tab-owned document, but
not QtWebEngine. The display-renderer tests own that path.
"""

from __future__ import annotations

import copy
import os
import shutil
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtWidgets import QApplication, QWidget  # noqa: E402

# Import WebEngine before QApplication exists; the module import is enough for
# the real preview import chain, while these gates construct a stub instead.
QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
from PyQt6 import QtWebEngineWidgets  # noqa: F401,E402

import core.theme_loader as theme_loader  # noqa: E402
from core import theme_schema as schema  # noqa: E402
from ui.theme_kit import BlockTabBar  # noqa: E402

_ROOT = Path(__file__).resolve().parent.parent
_THEMES = _ROOT / "themes"
SHIPPED = sorted(
    (kind, path.stem, path)
    for kind in ("scripture", "freeform")
    for path in (_THEMES / kind).glob("*.json")
)

_QAPP = None
_TAB_MODULE = None
_REAL_PREVIEW = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication([])
    return _QAPP


@pytest.fixture(scope="module")
def theme_tree(tmp_path_factory):
    """A disposable copy of themes/ so Save never touches the repository."""
    root = tmp_path_factory.mktemp("themes-tree") / "themes"
    shutil.copytree(_THEMES, root)
    previous = theme_loader._THEMES_DIR
    theme_loader._THEMES_DIR = root
    theme_loader.reload_themes()
    try:
        yield root
    finally:
        theme_loader._THEMES_DIR = previous
        theme_loader.reload_themes()


@pytest.fixture
def designer(qapp, theme_tree, monkeypatch):
    """A real ThemeDesignerTab with only the QtWebEngine preview stubbed."""
    global _TAB_MODULE, _REAL_PREVIEW
    if _TAB_MODULE is None:
        from ui.tabs import theme_designer_tab as module
        _TAB_MODULE = module
        _REAL_PREVIEW = module.ThemePreview

    class _PreviewStub(QWidget):
        def __init__(self, *args, **kwargs):
            super().__init__()
            self.theme = {}
            self.sample = ""

        def apply_theme(self, theme):
            self.theme = copy.deepcopy(theme)

        def set_verse(self, sample_id):
            self.sample = str(sample_id)

    monkeypatch.setattr(_TAB_MODULE, "ThemePreview", _PreviewStub)
    tab = _TAB_MODULE.ThemeDesignerTab()
    tab.resize(1400, 900)
    yield tab
    tab.close()
    tab.deleteLater()
    qapp.processEvents()


# ── leaf helpers ────────────────────────────────────────────────────────────

def _flatten(value, prefix=""):
    if isinstance(value, dict):
        for key, item in value.items():
            child = f"{prefix}.{key}" if prefix else str(key)
            yield from _flatten(item, child)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _flatten(item, f"{prefix}[{index}]")
    else:
        yield prefix, value


def _leaves(value):
    return dict(_flatten(value))


def _resolve(raw, kind, name):
    return schema.normalize_theme(copy.deepcopy(raw), kind=kind, name=name)


# ── M1-25 ───────────────────────────────────────────────────────────────────

def _edit_one_field_per_group(tab, raw):
    """Touch every Designer property group through real widget APIs."""
    props = tab._properties_panel
    props.set_field("canvas.background", "#123456")
    props.set_field("containers.0.opacity", 0.9)
    props.set_field("containers.0.border_radius", 9)
    if isinstance(raw.get("slide"), dict):
        props.set_field("slide.show_title", True)

    containers = raw.get("containers") or []
    for index, container in enumerate(containers):
        if not isinstance(container, dict):
            continue
        border = container.get("border")
        if isinstance(border, dict) and "shared" not in border:
            key = "radius" if "radius" in border else (
                "width" if "width" in border else "")
            if key:
                props.set_field(f"containers.{index}.border.{key}", 11)
        shadow = container.get("box_shadow")
        if isinstance(shadow, dict) and "shared" not in shadow:
            key = "blur" if "blur" in shadow else (
                "x" if "x" in shadow else "")
            if key:
                props.set_field(f"containers.{index}.box_shadow.{key}", 12)
        if "backdrop_filter" in container:
            props.set_field(f"containers.{index}.backdrop_filter", "none")
        blocks = container.get("blocks") or {}
        for block_id, block in blocks.items():
            if not isinstance(block, dict):
                continue
            base = f"containers.{index}.blocks.{block_id}"
            if block_id == "body":
                props.set_field(f"{base}.gap", 11)
            elif block_id == "text":
                props.set_field(f"{base}.size", 43)
                props.set_field(f"{base}.line_height", 1.25)
                if str(container.get("type")) == "verse":
                    props.set_field(f"{base}.verse_num.opacity", 0.8)

    # Split group, on the first text-bearing block that exists.
    split_done = False
    for index, container in enumerate(containers):
        if split_done or not isinstance(container, dict):
            continue
        blocks = container.get("blocks") or {}
        for block_id in schema.SPLIT_BLOCKS:
            block = blocks.get(block_id)
            if not isinstance(block, dict):
                continue
            animation = block.get("animation")
            existing = (animation.get("split")
                        if isinstance(animation, dict) else None)
            split = dict(existing) if isinstance(existing, dict) else {}
            split.update({"by": "word", "stagger_ms": 120})
            props.set_field(
                f"containers.{index}.blocks.{block_id}.animation.split",
                split)
            split_done = True
            break

    # Geometry group: a Stage drag emits exactly like an operator edit.
    from ui.widgets.theme_designer import container_geometry as geometry
    first_id = tab._container_ids()[0]
    tab._on_container_selected(first_id)
    container = next(c for c in containers
                     if isinstance(c, dict)
                     and str(c.get("id", "")) == first_id)
    rect = geometry.container_rect(
        container, (1920.0, 1080.0), containers)
    tab._workspace.canvas.changed.emit(
        first_id, dict(rect, x=rect["x"] + 37))

    # Animation group: add a phase the theme does not use, so no authored
    # slot is replaced. If all four exist, add a timing override instead.
    panel = tab._animations_panel
    animation = (containers[0].get("animation")
                 if containers and isinstance(containers[0], dict) else None)
    animation = animation if isinstance(animation, dict) else {}
    transition = animation.get("transition")
    transition = transition if isinstance(transition, dict) else {}
    phases = {
        "entry": animation.get("entry"),
        "out": animation.get("out"),
        "transition_in": transition.get("in"),
        "transition_out": transition.get("out"),
    }
    absent = next((phase for phase, value in phases.items()
                   if value in (None, "none", "")), None)
    if absent:
        card = panel.card(absent)
        card.set_value("fade_up")
        card.changed.emit(card.value())
    else:
        panel.card("entry")._write_override("duration_ms", 777)

    # Per-element animation: every container's text block must be reachable
    # and must write to its own path, not container 0.
    for container in containers:
        if not isinstance(container, dict):
            continue
        container_id = str(container.get("id", ""))
        if not container_id:
            continue
        tab._on_container_selected(container_id)
        panel.set_block("text")
        # Add only: replacing an authored slot would change its leaf shape
        # (a name is one leaf, an inline definition has many) and this gate
        # is about key survival.
        if panel._slot("sustain") in (None, "none", ""):
            panel._write_slot("sustain", {"use": "fade_in"})
        panel._on_split_changed({"by": "word", "stagger_ms": 90})


def test_container_selection_drives_animation_panel(designer):
    """There is no Blocks tab; the animation target follows selection."""
    designer.set_theme("default")
    props = designer._properties_panel
    panel = designer._animations_panel

    # The sidebar offers Canvas, Container and Group (D2 group styles);
    # there is still no Blocks page.
    assert [option.value for option in props._pages._options] == [
        "canvas", "container", "group"]
    assert designer._workspace.findChild(BlockTabBar) is None

    for index, container_id in enumerate(designer._container_ids()):
        designer._on_container_selected(container_id)
        assert panel._container_id == container_id
        assert panel._animation_path()[1] == index

    # Text is the one element with a block behind it: choosing it moves the
    # Blocks selection without pulling the sidebar to a dead Blocks page.
    panel.select_element("text")
    assert props.selected_block() == "text"
    assert props._page() in ("canvas", "container")
    # Body has no element: it is reported, never followed.
    panel.set_block("body")
    assert props.selected_block() == "text"
    assert panel._unmapped_block == "body"
    panel.select_element("border")
    assert panel._unmapped_block == ""


@pytest.mark.parametrize(
    "kind,name,path", SHIPPED,
    ids=[f"{kind}/{name}" for kind, name, path in SHIPPED])
def test_every_shipped_theme_survives_designer_edit_save_reload(
        designer, theme_tree, kind, name, path):
    raw = theme_loader.get_theme(name)
    assert raw is not None, name
    before_warnings = _resolve(raw, kind, name)[1].warnings
    source_keys = set(_leaves(raw))
    original_pin_x = _leaves(raw).get("containers[0].position.canvas.x")

    designer.set_theme(name)
    # A legacy canvas.fit key on disk is ignored on read, so it is not an
    # unsaved change and never blocks an unload.
    assert not designer.is_dirty(), f"{name} is dirty right after load"
    _edit_one_field_per_group(designer, raw)

    working = copy.deepcopy(designer._working_theme)
    designer._on_save()
    theme_loader.reload_themes()
    saved = theme_loader.get_theme(name)

    assert saved is not None, name
    assert (theme_tree / kind / f"{name}.json").is_file()

    lost = sorted(source_keys - set(_leaves(saved)))
    assert lost == [], f"{name} lost keys after Save: {lost}"
    assert set(_leaves(saved)) == set(_leaves(working))

    # The edits itself must have landed, not merely preserved the source.
    saved_leaves = _leaves(saved)
    assert saved_leaves["canvas.background"] == "#123456"
    # The retired canvas.fit key is gone from the file after Save.
    assert "canvas.fit" not in saved_leaves
    # The workspace pin field writes the pin-model payload, not a legacy x;
    # the value is the pin for the moved box, not the raw drag number.
    assert saved_leaves["containers[0].position.canvas.x"] != original_pin_x
    assert any(key.startswith("containers[") and key.endswith(".animation.split.by")
               and value == "word" for key, value in saved_leaves.items())

    resolved, report = _resolve(saved, kind, name)
    assert not report.errors, f"{name} resolve errors: {report.errors}"
    assert len(report.warnings) <= len(before_warnings), (
        f"{name} gained warnings: {report.warnings}")
    assert resolved["schema_version"] == 2
    assert resolved["containers"], name
    assert not designer.is_dirty()


# ── M1-26 ───────────────────────────────────────────────────────────────────

def test_designer_opens_every_pane_and_saves(designer, qapp):
    from ui.theme_kit import BlockTabBar

    designer.show()
    designer.set_theme("default")
    qapp.processEvents()

    # Left panel: Canvas and Container only (Blocks is gone).
    props = designer._properties_panel
    for page in ("canvas", "container"):
        props._pages.set_value(page, emit=True)
        qapp.processEvents()
        assert props._page() == page
        assert props._layout.count() >= 2
    assert props.findChild(BlockTabBar) is None

    # One centre view: the Stage mounts the real workspace and the text bar.
    assert designer._workspace.isVisible()
    assert designer._workspace.text_panel.isVisibleTo(designer)

    # Right panel: Animations and JSON.
    for tab, index in (("animations", 0), ("json", 1)):
        designer._switch_right_tab(tab)
        qapp.processEvents()
        assert designer._right_stack.currentIndex() == index

    designer._on_save()
    theme_loader.reload_themes()
    saved = theme_loader.get_theme("default")
    assert saved is not None
    assert set(_leaves(saved)) == set(_leaves(designer._working_theme))
    assert not designer.is_dirty()
    assert designer.can_unload()[0] is True


def _click_container(designer, qapp, container_id):
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest

    strip = designer._workspace.strip
    row = next(row for row in strip.body.rows
               if row.box().id == container_id)
    QTest.mouseClick(row, Qt.MouseButton.LeftButton,
                     pos=row.rect().center())
    qapp.processEvents()


def test_container_click_stays_under_the_generous_budget(designer, qapp):
    """The click rebuilds nothing; a rebuild would blow this 400 ms budget."""
    import time

    designer.show()
    designer.set_theme("default")
    qapp.processEvents()
    _click_container(designer, qapp, "verse")
    start = time.perf_counter()
    _click_container(designer, qapp, "translation")
    elapsed = time.perf_counter() - start
    assert designer._properties_panel.container_id() == "translation"
    assert elapsed < 0.4, f"selection took {elapsed * 1000:.0f} ms"


def test_selection_rebinds_values_without_an_extra_undo_step(designer, qapp):
    designer.show()
    designer.set_theme("default")
    qapp.processEvents()
    props = designer._properties_panel
    props._pages.set_value("container", emit=True)
    qapp.processEvents()
    containers = designer._document.containers()
    verse_index = next(i for i, c in enumerate(containers)
                       if c.get("id") == "verse")
    translation_index = next(i for i, c in enumerate(containers)
                             if c.get("id") == "translation")

    _click_container(designer, qapp, "verse")
    props.set_field(f"containers.{verse_index}.opacity", 0.42)
    props.set_field(f"containers.{verse_index}.blocks.text.size", 55)
    qapp.processEvents()
    revision = designer._document.revision
    dirty = designer.is_dirty()

    _click_container(designer, qapp, "translation")
    assert props.container_id() == "translation"
    assert designer._document.revision == revision
    assert designer.is_dirty() == dirty

    # No row may still show the previous container's values.
    for editor in (props, designer._workspace.text_panel):
        for widget, spec, path in editor._bound_widgets:
            expected = editor._get(path)
            shown = editor._doc_value(spec, widget)
            if expected is not None:
                same = shown == expected
                if (not same and isinstance(expected, str)
                        and expected.endswith("px")
                        and isinstance(shown, (int, float))):
                    same = float(expected[:-2]) == float(shown)
                assert same, (tuple(path), shown, expected)
            if tuple(path) == ("containers", translation_index, "opacity"):
                assert widget.numeric_value() != 0.42
            if tuple(path) == ("containers", translation_index,
                               "blocks", "text", "size"):
                assert widget.value() != "55px"
    for phase, card in designer._animations_panel._cards.items():
        assert card.value() == designer._animations_panel._slot(phase)


def test_expand_state_survives_a_container_switch(designer, qapp):
    from ui.theme_kit.param_group import ParamGroup

    designer.show()
    designer.set_theme("default")
    qapp.processEvents()
    props = designer._properties_panel
    props._pages.set_value("container", emit=True)
    qapp.processEvents()
    _click_container(designer, qapp, "verse")
    size = next(group for group in props.findChildren(ParamGroup)
                if group.state_key == "size.width")
    size.set_expanded(True)
    closed = designer._animations_panel.card("transition_in")
    assert not closed.body_built()
    card = designer._animations_panel.card("transition_out")
    card.set_expanded(True)
    assert size.sub_rows()

    _click_container(designer, qapp, "translation")
    assert size.is_expanded() and size.sub_rows()
    assert card.is_expanded() and card.body_built()


def test_panels_share_the_tab_owned_document(designer):
    """The tab owns one document; panels request edits instead of merging."""
    document = designer._document
    assert designer._properties_panel._document is document
    assert designer._animations_panel._document is document
    assert designer._workspace._document is document

    designer._properties_panel.set_field("canvas.background", "#123456")
    designer._animations_panel._write_slot("entry", "fade_up")

    working = designer._working_theme
    assert working["canvas"]["background"] == "#123456"
    assert working["containers"][0]["blocks"]["text"]["animation"][
        "entry"] == "fade_up"
    assert document.snapshot() == working
