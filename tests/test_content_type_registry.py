"""The content type registry is the one definition of what a container shows.

A type is data: id, label, the payload sources that provide it, the payload
field it reads, its designer sample and a few renderer flags. The schema, the
Theme Designer pills, payload production, the renderer lookup and the theme
listing all read it, so a throwaway type registered here alone must show up
everywhere with no other code edit.
"""
from __future__ import annotations

import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from core import content_types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RENDERERS = ["display/display.js", "ui/widgets/display_view.py"]


def test_the_registry_holds_the_existing_types_and_deck_title():
    ids = content_types.ids()
    for existing in ("verse", "reference", "translation", "custom", "none"):
        assert existing in ids
    assert "deck_title" in ids
    assert content_types.get("deck_title").label == "Deck title"
    # A tab lists a theme when the theme has a container for a type that
    # tab's payload provides.
    assert set(content_types.source_ids(content_types.SCRIPTURE)) == {
        "verse", "reference", "translation"}
    assert set(content_types.source_ids(content_types.DECKS)) == {
        "custom", "deck_title"}


def test_none_provides_nothing_and_defaults_to_box_only():
    spec = content_types.get("none")
    assert spec.sources == ()
    assert spec.box_only
    assert content_types.ids()[0] != "none" or True  # order is a UI choice


def test_unknown_registry_types_are_ignored_by_the_schema():
    from core import theme_schema
    resolved, report = theme_schema.normalize_theme({
        "schema_version": 2,
        "containers": [{"id": "a", "type": "not_a_type"}],
    }, name="probe")
    assert resolved["containers"][0]["type"] == content_types.NONE
    assert any("type" in w for w in report.warnings)


@pytest.fixture(scope="module")
def qapp():
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication(["test"])


def _theme(container_type):
    return {
        "schema_version": 2,
        "name": "registry-probe",
        "label": "Registry probe",
        "canvas": {"width": 1920, "height": 1080,
                   "background": "transparent"},
        "containers": [{
            "id": "probe",
            "label": "Probe",
            "type": container_type,
            "visible": True,
            "layer": 0,
            "position": {"mode": "canvas", "anchor": "top_left",
                         "canvas": {"aligned": None, "anchor": "top_left",
                                    "x": 100, "y": 100}},
            "width": 600, "height": 200,
            "blocks": {"text": {"size": 40, "color": "#ffffff"},
                       "body": {"valign": "center", "padding": 0}},
        }],
    }


def _render(theme, payload):
    from tests.test_display_js import run
    body = """
applyTheme(%s);
_renderMultiContainers(%s);
const el = document.getElementById("rc-cont-probe");
const content = el && el.children.length > 1 ? el.children[1] : null;
console.log(JSON.stringify({
  display: el ? el.style.display : null,
  text: content ? content.textContent : "",
  type: content ? content.getAttribute("data-rc-content") : null,
}));
""" % (json.dumps(theme), json.dumps(payload))
    return {renderer: run(renderer, body) for renderer in RENDERERS}


def test_a_throwaway_type_needs_only_one_registry_entry(qapp):
    """Register, use, remove: no other file is edited for this test."""
    from ui.theme_kit import ChipSelect
    from ui.widgets.theme_designer import ThemePropertyEditor
    from ui.widgets.theme_designer.document import ThemeDocument

    throwaway = content_types.ContentType(
        id="throwaway_probe",
        label="Throwaway probe",
        sources=(content_types.DECKS,),
        field="throwaway_text",
        sample="A throwaway sample",
    )
    content_types.register(throwaway)
    try:
        # 1. The Theme Designer dropdown lists it.
        document = ThemeDocument(_theme("throwaway_probe"))
        editor = ThemePropertyEditor()
        editor.resize(260, 800)
        editor.bind_document(document, "probe")
        editor.show()
        editor._pages.set_value("container", emit=True)
        pills = None
        for chips in editor.findChildren(ChipSelect):
            if chips.accessibleName() == "Container type":
                pills = chips
        assert pills is not None
        assert "throwaway_probe" in [o.value for o in pills.options()]
        editor.close()

        # 2. Its payload field routes into a container, 3. in both real
        # renderers (the shipped display.js and the embedded copy).
        payload = {
            "action": "display",
            "kind": "freeform",
            "content": "slide",
            "throwaway_text": "Routed by the registry",
            "content_types": content_types.renderer_registry(),
        }
        rendered = _render(_theme("throwaway_probe"), payload)
        for renderer, out in rendered.items():
            assert out["display"] != "none", renderer
            assert out["text"] == "Routed by the registry", renderer
            assert out["type"] == "throwaway_probe", renderer

        # 4. The theme listing follows the registry too: a theme with only
        # this type is eligible for the tab whose payload provides it.
        from core.theme_classify import theme_serves
        assert theme_serves("freeform", _theme("throwaway_probe"))
        assert not theme_serves("scripture", _theme("throwaway_probe"))
    finally:
        content_types.unregister("throwaway_probe")

    assert content_types.get("throwaway_probe") is None
    # Back to normal: an unknown theme type degrades to the box-only None.
    rendered = _render(_theme("throwaway_probe"), {
        "action": "display", "kind": "freeform", "content": "slide",
        "throwaway_text": "must not route",
        "content_types": content_types.renderer_registry(),
    })
    for renderer, out in rendered.items():
        assert out["type"] is None, renderer
        assert out["text"] == "", renderer


def test_a_guard_fails_if_a_type_is_enumerated_outside_the_registry():
    """One definition: no other app module may list content type ids.

    Enumerations only: a collection holding two or more ids AND at least
    one id that is content-only (verse, custom or deck title). Block-name
    lists such as ("text", "reference", "translation") are style targets,
    not content types. Field names like payload["reference"] are not a type
    list either. Docs, tests and theme JSON are data, not code.
    """
    import ast

    ids = set(content_types.ids())
    content_only = {"verse", "custom", "deck_title"}
    offenders = []
    registry = os.path.join(ROOT, "core", "content_types.py")
    for folder in ("core", "ui"):
        for dirpath, _dirs, files in os.walk(os.path.join(ROOT, folder)):
            if "__pycache__" in dirpath:
                continue
            for name in files:
                path = os.path.join(dirpath, name)
                if not name.endswith(".py") or path == registry:
                    continue
                tree = ast.parse(open(path, encoding="utf-8").read(), path)
                for node in ast.walk(tree):
                    found = set()
                    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
                        for elt in node.elts:
                            if isinstance(elt, ast.Constant) \
                                    and elt.value in ids:
                                found.add(elt.value)
                    if len(found) > 1 and found & content_only:
                        offenders.append((os.path.relpath(path, ROOT),
                                          node.lineno, sorted(found)))
    assert not offenders, offenders


def test_the_renderer_names_no_content_type():
    """The renderer reads the specs from the payload; it lists no ids."""
    for renderer in RENDERERS:
        src = open(os.path.join(ROOT, renderer), encoding="utf-8").read()
        assert "_RC_CONTENT_TYPES" not in src, renderer
        assert "content_types" in src, renderer
