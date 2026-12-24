"""AN6: one container selection drives every panel, Animations included.

The operator picks a container in the middle pane (``ContainerWorkspace``,
the Stage's containers list). Every parameter panel reads that one choice.
The Animations tab must not build a second containers list of its own: it
shows a heading naming the selected container, the Text/Border element
chips, and that container's phase values, and it follows the middle pane
with no further click.
"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication, QWidget  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
from PyQt6 import QtWebEngineWidgets  # noqa: F401,E402

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication([])
    return _QAPP


def _theme() -> dict:
    """Four containers: text only, both elements, border only, neither."""
    return {
        "schema_version": 2, "kind": "scripture", "name": "an6",
        "containers": [
            {"id": "textonly", "label": "Text only", "type": "verse",
             "border": "none", "layer": 1,
             "blocks": {"text": {"animation": {"entry": {
                 "type": "fade_in", "duration_ms": 700}}}}},
            {"id": "both", "label": "Both", "type": "verse",
             "border": "2px solid #ffffff", "layer": 2,
             "blocks": {"text": {"animation": {"entry": {
                 "type": "fade_up", "duration_ms": 900}}}},
             "animation": {"entry": {
                 "type": "fade_in", "duration_ms": 1300}}},
            {"id": "borderonly", "label": "Border only", "type": "none",
             "border": "2px solid #ffffff", "layer": 3,
             "blocks": {"text": {}},
             "animation": {"entry": {
                 "type": "fade_in", "duration_ms": 1100}}},
            {"id": "neither", "label": "Neither", "type": "none",
             "border": "none", "layer": 4,
             "blocks": {"text": {}}},
        ],
    }


def _settle(qapp, rounds: int = 4) -> None:
    for _ in range(rounds):
        qapp.processEvents()


def _click_workspace_row(qapp, workspace, container_id: str) -> None:
    _settle(qapp)
    row = next((item for item in workspace.strip.body.rows
                if item.box().id == container_id), None)
    assert row is not None, [item.box().id for item in workspace.strip.body.rows]
    QTest.mouseClick(row, Qt.MouseButton.LeftButton,
                     pos=row.rect().center())
    _settle(qapp)


def _click_chip(qapp, panel, value: str) -> None:
    chip = next(chip for chip in panel.element_chips()._chips
                if chip.option().value == value)
    QTest.mouseClick(chip, Qt.MouseButton.LeftButton,
                     pos=chip.rect().center())
    _settle(qapp)


def _options(panel) -> list[str]:
    return [option.value for option in panel.element_chips().options()]


# ─── guard: the Animations tab builds no container list of its own ─────────

def test_the_animations_tab_builds_no_container_list(qapp):
    from ui.theme_kit import ContainerStrip
    from ui.widgets.theme_designer.animation_panel import AnimationPanel

    panel = AnimationPanel()
    panel.load_theme(_theme())
    panel.resize(420, 900)
    panel.show()
    qapp.processEvents()
    try:
        # No ContainerStrip anywhere under the panel, and none of the old
        # picker state or signals survive on it.
        assert panel.findChildren(ContainerStrip) == []
        assert not hasattr(panel, "_container_strip")
        assert not hasattr(panel, "container_strip")
        assert not hasattr(panel, "container_selected")
        # What stays is the heading naming the selected container.
        assert panel._heading.text() == "Animations for Text only"
    finally:
        panel.close()
        panel.deleteLater()
        qapp.processEvents()


# ─── one selection, shared document, real clicks on the middle pane ────────

def _workspace_and_panel(qapp):
    """Middle pane plus Animations panel on one document.

    The two connections are the tab's own fan-out lines
    (`theme_designer_tab.py`): the workspace announces the choice and the
    animations panel follows it, exactly like the Font/Size/Color sections.
    """
    from ui.widgets.theme_designer.animation_panel import AnimationPanel
    from ui.widgets.theme_designer.container_workspace import ContainerWorkspace
    from ui.widgets.theme_designer.document import ThemeDocument

    document = ThemeDocument(_theme())
    workspace = ContainerWorkspace()
    workspace.bind_document(document)
    panel = AnimationPanel()
    panel.bind_document(document)
    workspace.container_selected.connect(panel.set_container)
    workspace.group_selected.connect(panel.set_group)
    workspace.resize(900, 700)
    workspace.show()
    panel.resize(420, 900)
    panel.show()
    _settle(qapp)
    return workspace, panel


def _close_all(qapp, *widgets) -> None:
    for widget in widgets:
        widget.close()
        widget.deleteLater()
    _settle(qapp)


def test_clicking_the_middle_pane_updates_the_animations_tab(qapp):
    workspace, panel = _workspace_and_panel(qapp)
    try:
        # Starts on the first container, like every other panel.
        assert panel._heading.text() == "Animations for Text only"
        assert _options(panel) == ["text"]
        assert panel.element() == "text"
        assert panel._target_row.isHidden()
        assert panel.card("entry").duration.value() == 700
        assert workspace.text_panel.container_id() == "textonly"

        _click_workspace_row(qapp, workspace, "both")
        assert panel._heading.text() == "Animations for Both"
        assert _options(panel) == ["text", "border"]
        assert not panel._target_row.isHidden()
        assert panel.element() == "text"
        assert panel.card("entry").duration.value() == 900
        assert workspace.text_panel.container_id() == "both"

        _click_chip(qapp, panel, "border")
        assert panel.card("entry").duration.value() == 1300

        _click_workspace_row(qapp, workspace, "borderonly")
        assert panel._heading.text() == "Animations for Border only"
        assert _options(panel) == ["border"]
        assert panel._target_row.isHidden()
        assert panel.element() == "border"
        assert panel.card("entry").duration.value() == 1100
        assert workspace.text_panel.container_id() == "borderonly"

        _click_workspace_row(qapp, workspace, "neither")
        assert panel._heading.text() == "Animations for Neither"
        assert _options(panel) == []
        assert panel._target_row.isHidden()
        assert panel.card("entry") is None
        assert workspace.text_panel.container_id() == "neither"

        _click_workspace_row(qapp, workspace, "textonly")
        assert panel._heading.text() == "Animations for Text only"
        assert _options(panel) == ["text"]
        assert panel.element() == "text"
        assert panel.card("entry").duration.value() == 700
    finally:
        _close_all(qapp, panel, workspace)


def test_a_group_selection_says_so_and_changes_no_group(qapp):
    workspace, panel = _workspace_and_panel(qapp)
    try:
        before = panel.theme()
        workspace._on_group_selected("both")
        qapp.processEvents()
        assert "not groups" in panel._heading.text()
        assert panel._target_row.isHidden()
        assert panel.card("entry") is None
        assert panel.theme() == before

        # Picking a container in the middle pane leaves the group state.
        _click_workspace_row(qapp, workspace, "textonly")
        assert panel._heading.text() == "Animations for Text only"
        assert panel.card("entry") is not None
        assert panel.card("entry").duration.value() == 700
    finally:
        _close_all(qapp, panel, workspace)


# ─── the real tab: fan-out, preview stop, tab-switch persistence ───────────

class _PreviewStub(QWidget):
    """Stand-in for the QtWebEngine preview; records replay requests."""

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.theme = {}
        self.replays: list = []

    def apply_theme(self, theme, sample_id=None):
        self.theme = dict(theme)

    def set_verse(self, sample_id):
        self.sample = str(sample_id)

    def replay_phase(self, phase, element=None, container=None):
        self.replays.append((phase, element, container))


def test_the_tab_fans_one_selection_out_and_stops_the_preview(qapp, monkeypatch):
    from ui.tabs import theme_designer_tab as module

    monkeypatch.setattr(module, "ThemePreview", _PreviewStub)
    tab = module.ThemeDesignerTab()
    tab.resize(1500, 950)
    tab.show()
    _settle(qapp)
    try:
        tab._document.replace(_theme(), source=object())
        _settle(qapp)
        panel = tab._animations_panel
        assert tab._selected_container_id == "textonly"
        assert panel._heading.text() == "Animations for Text only"

        # A replay is queued for the old container (300 ms debounce).
        tab._preview_manager.request_replay(("entry", "text", "textonly"))
        assert tab._preview_manager._pending_container == "textonly"

        # One real click in the middle pane: the Animations tab follows at
        # once, and the queued preview for the old container is cancelled.
        _click_workspace_row(qapp, tab._workspace, "both")
        assert tab._selected_container_id == "both"
        assert panel._heading.text() == "Animations for Both"
        assert panel.card("entry").duration.value() == 900
        assert tab._preview_manager._pending_phase is None
        assert tab._preview_manager._pending_container is None
        assert tab._preview_manager._last_phase is None
        assert not tab._preview_manager._debounce.isActive()
        QTest.qWait(400)
        _settle(qapp)
        assert tab._preview.replays == [], tab._preview.replays

        # Switching the right tab away and back keeps the same container.
        QTest.mouseClick(tab._tab_json, Qt.MouseButton.LeftButton,
                         pos=tab._tab_json.rect().center())
        _settle(qapp)
        QTest.mouseClick(tab._tab_anim, Qt.MouseButton.LeftButton,
                         pos=tab._tab_anim.rect().center())
        _settle(qapp)
        assert tab._selected_container_id == "both"
        assert panel._heading.text() == "Animations for Both"
        assert panel.card("entry").duration.value() == 900
    finally:
        tab.close()
        tab.deleteLater()
        _settle(qapp)
