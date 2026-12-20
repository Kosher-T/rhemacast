"""A2 addendum: built-in fallback themes.

The display always has a theme: the selected one while eligible, another
eligible one, else the plain built-in fallback (generated from the registry,
never a file, never listed, never deletable).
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

import core.database as db
from core import builtin_themes, content_types, theme_loader

_APP = None


@pytest.fixture(scope="module")
def qapp():
    global _APP
    _APP = QApplication.instance() or QApplication(["test"])
    return _APP


@pytest.fixture()
def tmpdb(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "app.db"))
    db.init_db()
    return tmp_path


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

# ─── built-in fallbacks ───────────────────────────────────────────────────

@pytest.mark.parametrize("theme_id,source", [
    (builtin_themes.SCRIPTURE_ID, content_types.SCRIPTURE),
    (builtin_themes.DECKS_ID, content_types.DECKS),
])
def test_the_fallbacks_are_generated_from_the_registry_and_validate(
        theme_id, source):
    from core.theme_schema import SCHEMA_VERSION, normalize_theme
    theme = builtin_themes.resolved(theme_id)
    resolved, report = normalize_theme(theme, name=theme_id)
    assert SCHEMA_VERSION == 2
    assert resolved["schema_version"] == SCHEMA_VERSION
    assert report.ok, report.errors
    container_types = {c["type"] for c in resolved["containers"]}
    for spec in content_types.provided_by(source):
        if spec.box_only:
            continue
        assert spec.id in container_types, spec.id
    # Plain: no animation and no effects anywhere.
    assert theme.get("animations") in (None, {})
    for container in theme["containers"]:
        assert "animation" not in container
        assert container["box_shadow"] == "none"
        assert container["border_shadow"] == "none"
        assert container["backdrop_filter"] == "none"
        assert container["overflow"] in ("hidden", "visible")


def test_the_fallbacks_are_not_listed_and_cannot_be_taken(themes_root):
    ids = {builtin_themes.SCRIPTURE_ID, builtin_themes.DECKS_ID}
    assert not ids & set(theme_loader.get_theme_names())
    assert not ids & set(theme_loader.get_themes_by_kind("scripture"))
    assert not ids & set(theme_loader.get_themes_by_kind("freeform"))
    assert not ids & {p.stem for p in theme_loader.iter_theme_files()}
    for theme_id in ids:
        with pytest.raises(ValueError):
            theme_loader.save_theme(theme_id, _theme(theme_id, ["verse"]))
    # Clearing the folder cannot touch them: they are code, not files.
    for path in list(themes_root.rglob("*.json")):
        path.unlink()
    theme_loader.reload_themes()
    assert builtin_themes.resolved(builtin_themes.SCRIPTURE_ID)["containers"]


def test_selection_keeps_the_selected_theme_while_eligible(themes_root):
    _write(themes_root, "a", ["verse"])
    _write(themes_root, "b", ["verse"])
    theme_loader.reload_themes()
    assert theme_loader.select_theme("b", theme_loader.SCRIPTURE) == "b"
    assert theme_loader.select_theme("missing", theme_loader.SCRIPTURE) in (
        "a", "b")
    assert theme_loader.select_theme("a", theme_loader.FREEFORM) == \
        builtin_themes.DECKS_ID


def test_an_empty_install_resolves_its_fallback(themes_root):
    name, theme = theme_loader.resolve_theme(
        "template", kind=theme_loader.SCRIPTURE)
    assert name == builtin_themes.SCRIPTURE_ID
    assert {c["type"] for c in theme["containers"]} >= {
        "verse", "reference", "translation"}


def test_a_corrupt_theme_file_still_resolves(themes_root):
    (themes_root / "scripture" / "broken.json").write_text(
        "{ not json", encoding="utf-8")
    theme_loader.reload_themes()
    name, theme = theme_loader.resolve_theme(
        "broken", kind=theme_loader.SCRIPTURE)
    assert name == builtin_themes.SCRIPTURE_ID
    assert theme.get("containers")


def test_a_selected_theme_that_loses_eligibility_falls_back(themes_root):
    path = _write(themes_root, "mover", ["verse"])
    theme_loader.reload_themes()
    assert theme_loader.select_theme("mover", theme_loader.SCRIPTURE) == "mover"
    path.write_text(json.dumps(_theme("mover", ["none"])), encoding="utf-8")
    theme_loader.reload_themes()
    name, _theme_data = theme_loader.resolve_theme(
        "mover", kind=theme_loader.SCRIPTURE)
    assert name == builtin_themes.SCRIPTURE_ID


def test_a_deleted_selected_theme_falls_back(themes_root):
    path = _write(themes_root, "doomed", ["custom"], subdir="freeform")
    theme_loader.reload_themes()
    assert theme_loader.select_theme(
        "doomed", theme_loader.FREEFORM) == "doomed"
    path.unlink()
    theme_loader.reload_themes()
    name, _theme_data = theme_loader.resolve_theme(
        "doomed", kind=theme_loader.FREEFORM)
    assert name == builtin_themes.DECKS_ID


def test_a_new_type_joins_the_fallback_and_the_lists():
    spec = content_types.ContentType(
        id="chorus_probe", label="Chorus probe",
        sources=(content_types.DECKS,), field="chorus_text",
        sample="Worthy is the Lamb")
    content_types.register(spec)
    try:
        theme = builtin_themes.resolved(builtin_themes.DECKS_ID)
        assert "chorus_probe" in {c["type"] for c in theme["containers"]}
        from core.theme_classify import theme_serves
        assert theme_serves("freeform", _theme("x", ["chorus_probe"]))
    finally:
        content_types.unregister("chorus_probe")
    theme = builtin_themes.resolved(builtin_themes.DECKS_ID)
    assert "chorus_probe" not in {c["type"] for c in theme["containers"]}


@pytest.mark.parametrize("theme_id,source,fields", [
    (builtin_themes.SCRIPTURE_ID, content_types.SCRIPTURE,
     {"text": "Jesus wept.", "reference": "JOHN 11:35", "translation": "KJV"}),
    (builtin_themes.DECKS_ID, content_types.DECKS,
     {"slots": {"custom": "Deck body"},
      "deck_title": "Sunday Morning \u00b7 Verse 1"}),
])
def test_the_fallback_renders_every_content_of_its_payload(
        theme_id, source, fields):
    from tests.test_display_js import run
    theme = builtin_themes.resolved(theme_id)
    payload = {"action": "display", **fields,
               "content_types": content_types.renderer_registry()}
    body = """
const theme = %s;
const payload = %s;
applyTheme(theme);
_renderMultiContainers(payload);
const out = {};
theme.containers.forEach(function (c) {
  const el = document.getElementById("rc-cont-" + c.id);
  const content = el && el.children.length > 1 ? el.children[1] : null;
  out[c.type] = {shown: !!el && el.style.display !== "none",
                 text: content ? (content.textContent || content.innerHTML) : ""};
});
console.log(JSON.stringify(out));
""" % (json.dumps(theme), json.dumps(payload))
    for renderer in ("display/display.js", "ui/widgets/display_view.py"):
        out = run(renderer, body)
        for spec in content_types.provided_by(source):
            if spec.box_only:
                continue
            assert out[spec.id]["shown"], (renderer, spec.id, out)
            assert out[spec.id]["text"].strip(), (renderer, spec.id, out)


# ─── the real panels: delete everything, both tabs still show ─────────────

def _panel(kind, prefix, default="template", output="1"):
    from ui.panels.themes_panel import ThemesPanel
    panel = ThemesPanel(output_ids=(output,), theme_kind=kind,
                        setting_prefix=prefix, default_theme=default)
    return panel


def _note_text(panel):
    labels = [label.text() for label in panel.findChildren(QLabel)]
    return " ".join(labels)


def test_deleting_every_theme_leaves_both_tabs_on_the_fallback(
        qapp, tmpdb, themes_root):
    _write(themes_root, "s_theme", ["verse"])
    _write(themes_root, "d_theme", ["custom"], subdir="freeform")
    theme_loader.reload_themes()
    scripture = _panel(theme_loader.SCRIPTURE, "display.output", output="1")
    decks = _panel(theme_loader.FREEFORM, "display.slides_output", output="4")
    try:
        # Real click on the real card chooses the theme.
        card = scripture._columns["1"]._cards["s_theme"]
        QTest.mouseClick(card, Qt.MouseButton.LeftButton)
        qapp.processEvents()
        assert scripture.get_theme_for_output("1") == "s_theme"

        # There is no in-app delete UI: deletion is a file action, and the
        # panel's own reload is the production refresh path.
        for path in list(themes_root.rglob("*.json")):
            path.unlink()
        theme_loader.reload_themes()
        scripture.reload()
        decks.reload()
        qapp.processEvents()

        assert scripture.get_theme_for_output("1") == \
            builtin_themes.SCRIPTURE_ID
        assert decks.get_theme_for_output("4") == builtin_themes.DECKS_ID
        assert "Using built-in default" in _note_text(scripture)
        assert "Using built-in default" in _note_text(decks)
        for theme_id in (builtin_themes.SCRIPTURE_ID,
                         builtin_themes.DECKS_ID):
            assert theme_loader.resolve_theme(theme_id)[1]["containers"]
    finally:
        scripture.close()
        decks.close()


def test_a_fresh_install_shows_the_fallbacks_in_both_panels(
        qapp, tmpdb, themes_root):
    """Empty folder at startup: no cards, the fallback, one subtle line."""
    scripture = _panel(theme_loader.SCRIPTURE, "display.output", output="1")
    decks = _panel(theme_loader.FREEFORM, "display.slides_output", output="4")
    try:
        assert not scripture._columns["1"]._cards
        assert not decks._columns["4"]._cards
        assert scripture.get_theme_for_output("1") == \
            builtin_themes.SCRIPTURE_ID
        assert decks.get_theme_for_output("4") == builtin_themes.DECKS_ID
        assert "Using built-in default" in _note_text(scripture)
        assert "Using built-in default" in _note_text(decks)
        for kind, theme_id in ((theme_loader.SCRIPTURE,
                               builtin_themes.SCRIPTURE_ID),
                              (theme_loader.FREEFORM,
                               builtin_themes.DECKS_ID)):
            name, theme = theme_loader.resolve_theme(theme_id, kind=kind)
            assert name == theme_id
            assert theme["containers"]
    finally:
        scripture.close()
        decks.close()
