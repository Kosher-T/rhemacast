"""Snap settings: persistence, the Snap bar, and the theme staying untouched."""
from __future__ import annotations

import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
from PyQt6 import QtWebEngineWidgets  # noqa: F401,E402

import ui.tabs.theme_designer_tab as tabmod  # noqa: E402
from tests.test_highlight_alignment import _PreviewStub  # noqa: E402
from ui.widgets.theme_designer import snapping  # noqa: E402

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["test"])
    return _QAPP


class _DictStore:
    def __init__(self, values=None):
        self.values = dict(values or {})

    def get(self, key, default=None):
        return self.values.get(key, default)

    def set(self, key, value):
        self.values[key] = str(value)


@pytest.fixture()
def db_snap():
    """Use the real settings table, and put every snap key back afterwards."""
    from ui.widgets.theme_designer.stage_view import _DatabaseSnapStore
    store = _DatabaseSnapStore()
    yield store
    settings = snapping.SnapSettings(store)
    settings.enabled = True
    settings.threshold = snapping.DEFAULT_THRESHOLD
    settings.options = snapping.default_options()
    settings.save()


def test_settings_round_trip_through_the_store():
    store = _DictStore()
    first = snapping.SnapSettings(store)
    assert first.enabled is True
    assert first.threshold == 8.0
    assert first.options == snapping.default_options()
    first.set_enabled(False)
    first.set_threshold(13)
    first.set_option("canvas", "left", False)
    first.set_options("groups", ["top"])
    second = snapping.SnapSettings(store)
    assert second.enabled is False
    assert second.threshold == 13.0
    assert second.is_on("canvas", "left") is False
    assert second.is_on("canvas", "right") is True
    assert second.options["groups"] == {"top"}
    assert second.is_on("containers", "bottom") is True


def test_threshold_is_clamped_to_its_range():
    store = _DictStore()
    settings = snapping.SnapSettings(store)
    settings.set_threshold(0)
    assert settings.threshold == snapping.MIN_THRESHOLD
    settings.set_threshold(999)
    assert settings.threshold == snapping.MAX_THRESHOLD
    assert snapping.SnapSettings(store).threshold == snapping.MAX_THRESHOLD


def test_settings_persist_in_the_real_store(db_snap):
    settings = snapping.SnapSettings(db_snap)
    settings.set_enabled(False)
    settings.set_threshold(6)
    settings.set_option("groups", "bottom", False)
    again = snapping.SnapSettings(db_snap)
    assert again.enabled is False
    assert again.threshold == 6.0
    assert again.is_on("groups", "bottom") is False


class Ride:
    def __init__(self, app):
        tabmod.ThemePreview = _PreviewStub
        self.app = app
        self.tab = tabmod.ThemeDesignerTab()
        self.tab.resize(1400, 900)
        self.tab.show()
        self.tab.activateWindow()
        app.processEvents()
        self.stage = self.tab._workspace.canvas
        self.settings = self.stage.surface.snap

    def close(self):
        self.tab.close()
        self.app.processEvents()


@pytest.fixture()
def ride(qapp, db_snap):
    r = Ride(qapp)
    yield r
    r.close()


def _theme_bytes(ride):
    return json.dumps(ride.tab._document.snapshot(), sort_keys=True)


def test_the_snap_bar_opens_from_the_stage_footer(ride, qapp):
    assert ride.stage.snap_bar.isVisible() is False
    QTest.mouseClick(ride.stage.snap_button, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    assert ride.stage.snap_bar.isVisible() is True
    QTest.mouseClick(ride.stage.snap_button, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    assert ride.stage.snap_bar.isVisible() is False


def test_a_chip_toggles_one_option_and_never_the_theme(ride, qapp, db_snap):
    QTest.mouseClick(ride.stage.snap_button, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    theme_before = _theme_bytes(ride)
    revision_before = ride.tab._document._revision
    undo_before = len(ride.tab._document._undo)
    chip = ride.stage.snap_bar.chips["canvas"]._chips[0]
    assert ride.settings.is_on("canvas", "left") is True
    QTest.mouseClick(chip, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    assert ride.settings.is_on("canvas", "left") is False
    # persisted for the next launch
    assert snapping.SnapSettings(db_snap).is_on("canvas", "left") is False
    # and the document did not move: not one revision, not one undo entry
    assert _theme_bytes(ride) == theme_before
    assert ride.tab._document._revision == revision_before
    assert len(ride.tab._document._undo) == undo_before
    QTest.mouseClick(chip, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    assert ride.settings.is_on("canvas", "left") is True


def test_the_threshold_box_persists(ride, qapp, db_snap):
    QTest.mouseClick(ride.stage.snap_button, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    edit = ride.stage.snap_bar.threshold._edit
    QTest.mouseDClick(edit, Qt.MouseButton.LeftButton)
    QTest.keyClick(edit, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClicks(edit, "5")
    QTest.keyClick(edit, Qt.Key.Key_Return)
    qapp.processEvents()
    assert ride.settings.threshold == 5.0
    assert snapping.SnapSettings(db_snap).threshold == 5.0
