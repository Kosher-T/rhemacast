"""One text block per container: what rides in a container is its type.

Round 7 replaced the multi-block container (verse + reference + translation +
verse number laid out by hard-coded rules) with typed containers:

- `type` is verse / reference / translation / custom / none. The id is a name
  only; no render path reads it to decide content.
- `slot` binds a custom container to a named operator text slot.
- `show_verse_numbers` + `blocks.text.verse_num` style the verse display.
- `group_background` on a group root paints the root's own fill/border/shadow
  once over the union of its visible members; `group_padding` expands it.

Renderer behaviour is asserted under the JS DOM stub for BOTH renderers
(`display/display.js` and the copy embedded in `ui/widgets/display_view.py`),
then the starter themes are rendered in real Chrome for both, so the two
mirrors cannot drift. Designer behaviour (type pills, undo, the none note) is
covered offscreen through `ThemePropertyEditor` and `ThemeDocument`.
"""

import copy
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from core import content_types
from core import theme_loader
from core import theme_schema as schema

ROOT = Path(__file__).resolve().parents[1]
RENDERERS = ["display/display.js", "ui/widgets/display_view.py"]
CHROME = (shutil.which("google-chrome-stable")
          or shutil.which("google-chrome")
          or shutil.which("chromium")
          or shutil.which("chromium-browser"))

NODE = shutil.which("node")
node = pytest.mark.skipif(NODE is None, reason="node not available")


def _run(renderer: str, body: str):
    from tests.test_display_js import run
    return run(renderer, body)


# ─── fixtures / theme builders ──────────────────────────────────────────────

def _container(cid, content_type, **extra):
    container = {
        "id": cid,
        "type": content_type,
        "layer": 0,
        "visible": True,
        "position": {"mode": "canvas", "anchor": "top_left",
                     "canvas": {"aligned": None, "anchor": "top_left",
                                "x": 100, "y": 100}},
        "width": 600,
        "height": 200,
        "blocks": {
            "text": {"size": 40, "color": "#ffffff", "autosize": False},
            "body": {"valign": "center", "padding": 0},
        },
    }
    container.update(extra)
    return container


def _theme(*containers):
    return {
        "schema_version": 2,
        "name": "content-probe",
        "label": "Content probe",
        "kind": "scripture",
        "canvas": {"width": 1920, "height": 1080,
                   "background": "transparent"},
        "containers": list(containers),
    }


def _tie(target, *, x=0, y=0, group=True, anchor="top", target_point="bottom"):
    return {
        "mode": "edge",
        "anchor": anchor,
        "edge": {"anchor": anchor, "edge": "top", "d": y, "unit": "px",
                 "target": target, "targetPoint": target_point,
                 "axis": "y", "groupAlign": group},
    }


PAYLOAD = {
    "text": "Enter his gates with thanksgiving.",
    "reference": "PSALM 100:4",
    "translation": "KJV",
    "slots": {"custom": "First slot", "custom_2": "Second slot"},
    # Type definitions travel with every payload; the renderer names none.
    "content_types": content_types.renderer_registry(),
}


def _render(theme, payload=None, *, cid="verse"):
    """Render through both renderers' real entry points and read one box."""
    body = """
applyTheme(%s);
_renderMultiContainers(%s);
const el = document.getElementById("rc-cont-%s");
const kids = (el && el.children) || [];
const content = kids.length > 1 ? kids[1] : null;
console.log(JSON.stringify({
  display: el ? el.style.display : null,
  children: kids.length,
  layerClass: kids.length ? kids[0].className : null,
  text: content ? (content.innerHTML || content.textContent || "") : "",
  textClass: content ? content.className : null,
  tag: content ? content.tagName : null,
  left: el ? el.style.left : null,
  top: el ? el.style.top : null,
  width: el ? el.style.width : null,
  height: el ? el.style.height : null,
}));
""" % (json.dumps(theme), json.dumps(payload or PAYLOAD), cid)
    return body


@node
@pytest.mark.parametrize("renderer", RENDERERS)
def test_a_container_shows_the_content_for_its_type(renderer):
    theme = _theme(_container("a", "verse"),
                   _container("b", "reference",
                              position={"mode": "canvas", "anchor": "top_left",
                                        "canvas": {"aligned": None,
                                                   "anchor": "top_left",
                                                   "x": 100, "y": 400}}),
                   _container("c", "translation",
                              position={"mode": "canvas", "anchor": "top_left",
                                        "canvas": {"aligned": None,
                                                   "anchor": "top_left",
                                                   "x": 100, "y": 700}}))
    body = """
applyTheme(%s);
_renderMultiContainers(%s);
function txt(id) {
  const el = document.getElementById("rc-cont-" + id);
  return el && el.children.length > 1 ? (el.children[1].innerHTML || el.children[1].textContent) : "";
}
console.log(JSON.stringify({verse: txt("a"), reference: txt("b"),
                            translation: txt("c")}));
""" % (json.dumps(theme), json.dumps(PAYLOAD))
    out = _run(renderer, body)
    assert "thanksgiving" in out["verse"]
    assert "PSALM 100:4" in out["reference"]
    assert out["translation"] == "KJV"
    # The reference container does not also show the verse: presence is by
    # type, not by what the payload happens to carry.
    assert "thanksgiving" not in out["reference"]


@node
@pytest.mark.parametrize("renderer", RENDERERS)
def test_two_containers_of_one_type_show_the_same_content(renderer):
    theme = _theme(_container("verse", "verse"),
                   _container("verse_2", "verse",
                              position={"mode": "canvas", "anchor": "top_left",
                                        "canvas": {"aligned": None,
                                                   "anchor": "top_left",
                                                   "x": 900, "y": 100}}))
    body = """
applyTheme(%s);
_renderMultiContainers(%s);
function txt(id) {
  const el = document.getElementById("rc-cont-" + id);
  return el.children.length > 1 ? (el.children[1].innerHTML || el.children[1].textContent) : "";
}
console.log(JSON.stringify({one: txt("verse"), two: txt("verse_2")}));
""" % (json.dumps(theme), json.dumps(PAYLOAD))
    out = _run(renderer, body)
    assert out["one"] == out["two"]
    assert "thanksgiving" in out["one"]


@node
@pytest.mark.parametrize("renderer", RENDERERS)
def test_custom_containers_read_their_named_slot(renderer):
    theme = _theme(
        _container("custom", "custom", slot="custom"),
        _container("custom_2", "custom", slot="custom_2",
                   position={"mode": "canvas", "anchor": "top_left",
                             "canvas": {"aligned": None, "anchor": "top_left",
                                        "x": 100, "y": 500}}),
    )
    body = """
applyTheme(%s);
_renderMultiContainers(%s);
function txt(id) {
  const el = document.getElementById("rc-cont-" + id);
  return el.children.length > 1 ? (el.children[1].textContent || el.children[1].innerHTML) : "";
}
console.log(JSON.stringify({first: txt("custom"), second: txt("custom_2")}));
""" % (json.dumps(theme), json.dumps(PAYLOAD))
    out = _run(renderer, body)
    assert out["first"] == "First slot"
    assert out["second"] == "Second slot"



@node
@pytest.mark.parametrize("renderer", RENDERERS)
def test_verse_numbers_are_a_switch_on_the_verse_container(renderer):
    theme = _theme(_container("verse", "verse"))
    themed = copy.deepcopy(theme)
    themed["containers"][0]["show_verse_numbers"] = False
    on = _run(renderer, _render(theme, cid="verse"))
    off = _run(renderer, _render(themed, cid="verse"))
    assert "verse-num" in on["text"] and ">4<" in on["text"]
    assert "verse-num" not in off["text"]
    assert "thanksgiving" in off["text"]


@node
@pytest.mark.parametrize("renderer", RENDERERS)
def test_empty_content_paints_nothing_at_all(renderer):
    theme = _theme(_container("translation", "translation"))
    payload = dict(PAYLOAD, translation="")
    out = _run(renderer, _render(theme, payload, cid="translation"))
    # No box, no border layer, no text: nothing that could leave an orphan.
    assert out["display"] == "none"
    assert out["children"] == 0


@node
@pytest.mark.parametrize("renderer", RENDERERS)
def test_type_none_paints_its_box_and_no_text(renderer):
    theme = _theme(_container("pad", "none",
                              container_background="#112233"))
    out = _run(renderer, _render(theme, PAYLOAD, cid="pad"))
    assert out["display"] == "flex"
    # The border layer is the only child: the box exists, the text does not.
    assert out["children"] == 1
    assert out["layerClass"] == "rc-border-layer"



@node
@pytest.mark.parametrize("renderer", RENDERERS)
def test_none_counts_in_the_group_box_while_empty_content_does_not(renderer):
    def build(member_type):
        root = _container("verse", "verse", width=600, height=200,
                          group_background=True)
        member = _container("member", member_type, width=300, height=60,
                            position=_tie("verse", y=20))
        return _theme(root, member)

    body = """
applyTheme(%s);
_renderMultiContainers(%s);
function matEl() {
  const stg = document.getElementById("stage");
  return (stg.children || []).filter(
    e => String(e.className).indexOf("rc-group-mat") >= 0)[0] || null;
}
const el = matEl();
console.log(JSON.stringify(el ? {width: el.style.width,
                                 height: el.style.height,
                                 left: el.style.left,
                                 top: el.style.top} : null));
"""
    painted = _run(renderer, body % (json.dumps(build("none")),
                                     json.dumps(PAYLOAD)))
    # Type none is intentional: the pad joins the union box.
    assert painted is not None
    assert painted["height"] == "280px"      # 200 + 20 gap + 60 member
    empty = _run(renderer, body % (
        json.dumps(build("translation")),
        json.dumps(dict(PAYLOAD, translation=""))))
    # Empty content paints nothing, so it is not in the union box: the mat is
    # the root's own 600x200.
    assert empty is not None
    assert empty["height"] == "200px"


@node
@pytest.mark.parametrize("renderer", RENDERERS)
def test_none_can_be_a_tie_target_and_a_group_root(renderer):
    theme = _theme(
        _container("pad", "none", width=600, height=120,
                   group_background=True, container_background="#101820"),
        _container("verse", "verse", width=600, height=200,
                   position=_tie("pad", y=16)),
    )
    body = """
applyTheme(%s);
_renderMultiContainers(%s);
const pad = document.getElementById("rc-cont-pad");
const verse = document.getElementById("rc-cont-verse");
function matEl() {
  const stg = document.getElementById("stage");
  return (stg.children || []).filter(
    e => String(e.className).indexOf("rc-group-mat") >= 0)[0] || null;
}
console.log(JSON.stringify({padTop: pad.style.top, verseTop: verse.style.top,
                            mat: !!matEl()}));
""" % (json.dumps(theme), json.dumps(PAYLOAD))
    out = _run(renderer, body)
    assert out["padTop"] == "100px"
    assert out["verseTop"] == "236px"     # 100 + 120 + 16
    assert out["mat"] is True


@node
@pytest.mark.parametrize("renderer", RENDERERS)
def test_shared_background_paints_the_root_once_on_the_union_box(renderer):
    theme = _theme(
        _container("verse", "verse", width=600, height=200,
                   group_background=True, container_background="#112233",
                   border="2px solid #ff0000", box_shadow="0 4px 8px #000"),
        _container("reference", "reference", width=600, height=60,
                   container_background="#445566",
                   position=_tie("verse", y=10)),
    )
    body = """
applyTheme(%s);
_renderMultiContainers(%s);
function matEl() {
  const stg = document.getElementById("stage");
  return (stg.children || []).filter(
    e => String(e.className).indexOf("rc-group-mat") >= 0)[0] || null;
}
const mat = matEl();
const member = document.getElementById("rc-cont-reference");
console.log(JSON.stringify({
  mat: mat ? {w: mat.style.width, h: mat.style.height, left: mat.style.left,
              bg: mat.style.background, shadow: mat.style.boxShadow,
              z: mat.style.zIndex} : null,
  memberBg: member.style.background,
  memberLayer: member.children.length ? member.children[0].style.background : null,
}));
""" % (json.dumps(theme), json.dumps(PAYLOAD))
    out = _run(renderer, body)
    assert out["mat"] is not None
    assert out["mat"]["w"] == "600px"
    assert out["mat"]["h"] == "270px"        # 200 + 10 gap + 60
    assert out["mat"]["bg"] == "#112233"     # the root's own Container bg
    assert "8px" in out["mat"]["shadow"]
    # Below every member, above anything layered before the group.
    assert out["mat"]["z"] == "-0.5"
    # Members keep their paint in the file and paint none of it.
    assert out["memberBg"] == "transparent"
    assert out["memberLayer"] == "transparent"


@node
@pytest.mark.parametrize("renderer", RENDERERS)
def test_shared_background_works_for_a_gradient_fill(renderer):
    theme = _theme(
        _container("verse", "verse", width=600, height=200,
                   group_background=True, container_background="transparent",
                   background="linear-gradient(90deg, #000000, #334455)",
                   border_radius=12),
        _container("reference", "reference", width=600, height=60,
                   position=_tie("verse", y=0)),
    )
    body = """
applyTheme(%s);
_renderMultiContainers(%s);
function matEl() {
  const stg = document.getElementById("stage");
  return (stg.children || []).filter(
    e => String(e.className).indexOf("rc-group-mat") >= 0)[0] || null;
}
const mat = matEl();
const layer = mat.children.length ? mat.children[0] : null;
console.log(JSON.stringify({
  fill: layer ? layer.style.background : null,
  radius: layer ? layer.style.borderRadius : null,
}));
""" % (json.dumps(theme), json.dumps(PAYLOAD))
    out = _run(renderer, body)
    assert "linear-gradient" in out["fill"]
    assert out["radius"] == "12px"



@node
@pytest.mark.parametrize("renderer", RENDERERS)
def test_group_padding_expands_the_aligned_box(renderer):
    def build(padded):
        return _theme(
            _container("verse", "verse", width=600, height=200,
                       group_background=True, group_padding=padded,
                       group_padding_px=30, container_background="#101010"),
            _container("reference", "reference", width=600, height=60,
                       position=_tie("verse", y=0)),
        )

    body = """
applyTheme(%s);
_renderMultiContainers(%s);
function matEl() {
  const stg = document.getElementById("stage");
  return (stg.children || []).filter(
    e => String(e.className).indexOf("rc-group-mat") >= 0)[0] || null;
}
const mat = matEl();
const verse = document.getElementById("rc-cont-verse");
console.log(JSON.stringify({w: mat.style.width, h: mat.style.height,
                            left: mat.style.left, top: mat.style.top,
                            verseLeft: verse.style.left,
                            verseTop: verse.style.top}));
"""
    off = _run(renderer, body % (json.dumps(build(False)), json.dumps(PAYLOAD)))
    on = _run(renderer, body % (json.dumps(build(True)), json.dumps(PAYLOAD)))
    assert off["w"] == "600px" and off["h"] == "260px"
    assert on["w"] == "660px" and on["h"] == "320px"
    # The padded box is what gets aligned: the mat still starts where the pin
    # says, and its content is inset by the padding on every side.
    assert on["left"] == off["left"] and on["top"] == off["top"]
    assert int(on["verseLeft"].rstrip("px")) == \
        int(off["verseLeft"].rstrip("px")) + 30
    assert int(on["verseTop"].rstrip("px")) == \
        int(off["verseTop"].rstrip("px")) + 30


@node
@pytest.mark.parametrize("renderer", RENDERERS)
def test_a_stale_mat_never_survives_a_render(renderer):
    root = _container("verse", "verse", width=600, height=200,
                      group_background=True, container_background="#101010")
    member = _container("reference", "reference", width=600, height=60,
                        position=_tie("verse", y=0))
    body = """
function mats() {
  const stg = document.getElementById("stage");
  return (stg.children || []).filter(e =>
    String(e.className).indexOf("rc-group-mat") >= 0);
}
applyTheme(%s);
_renderMultiContainers(%s);
const withMember = mats().length;
// Deleting the member severs the tie (the designer does this), so the same
// root now renders alone: the mat must be recomputed, not left over.
applyTheme(%s);
_renderMultiContainers(%s);
const withoutMember = mats().length;
function matEl() {
  const stg = document.getElementById("stage");
  return (stg.children || []).filter(
    e => String(e.className).indexOf("rc-group-mat") >= 0)[0] || null;
}
const mat = matEl();
console.log(JSON.stringify({withMember: withMember,
                            withoutMember: withoutMember,
                            height: mat ? mat.style.height : null,
                            memberBox: !!document.getElementById("rc-cont-reference")}));
""" % (json.dumps(_theme(root, member)), json.dumps(PAYLOAD),
       json.dumps(_theme(root)), json.dumps(PAYLOAD))
    out = _run(renderer, body)
    assert out["withMember"] == 1
    assert out["withoutMember"] == 1      # rebuilt, never duplicated
    assert out["height"] == "200px"       # a lone root is its own box


# ─── schema ─────────────────────────────────────────────────────────────────

def test_missing_type_defaults_to_none():
    resolved, _ = schema.normalize_theme({
        "schema_version": 2, "containers": [{"id": "a"}],
    }, name="probe")
    assert resolved["containers"][0]["type"] == "none"
    assert resolved["containers"][0]["slot"] == "custom"
    assert resolved["containers"][0]["show_verse_numbers"] is True
    assert resolved["containers"][0]["group_padding_px"] == 24


def test_an_unknown_type_falls_back_to_none_with_a_warning():
    resolved, report = schema.normalize_theme({
        "schema_version": 2,
        "containers": [{"id": "a", "type": "image"}],
    }, name="probe")
    assert resolved["containers"][0]["type"] == "none"
    assert any("type" in w for w in report.warnings)


def test_type_none_keeps_the_text_style_in_the_file():
    raw = {
        "schema_version": 2,
        "containers": [{
            "id": "a", "type": "none",
            "blocks": {"text": {"size": 52, "color": "#abcdef",
                                "font_family": "'Lora', serif"}},
        }],
    }
    resolved, report = schema.normalize_theme(copy.deepcopy(raw), name="probe")
    assert report.ok
    text = resolved["containers"][0]["blocks"]["text"]
    assert (text["size"], text["color"], text["font_family"]) == (
        52, "#abcdef", "'Lora', serif")


def test_old_format_files_fail_gracefully():
    old = {
        "schema_version": 2,
        "containers": [{
            "id": "main",
            "blocks": {"text": {}, "reference": {"position": "below_verse"},
                       "translation": {}, "verse_num": {}},
        }],
    }
    resolved, report = schema.normalize_theme(old, name="old")
    assert not report.ok
    assert any("old multi-block container format" in e for e in report.errors)
    # Graceful: a complete safe theme, not a crash and not a half container.
    assert resolved["containers"][0]["type"] == "verse"


# ─── theme files ────────────────────────────────────────────────────────────

def test_only_one_bundled_template_and_nothing_else():
    theme_loader.reload_themes()
    names = theme_loader.get_theme_names()
    assert names == ["template"], names
    files = [p for p in theme_loader.iter_theme_files()]
    assert files == [ROOT / "themes/template.json"], files
    assert not any(p.suffix == ".bak" for p in (ROOT / "themes").rglob("*.bak"))
    assert "kind" not in theme_loader.get_theme("template")


def test_template_classification_is_derived():
    from core.theme_classify import theme_serves

    theme_loader.reload_themes()
    scripture = theme_loader.get_themes_by_kind(theme_loader.SCRIPTURE)
    freeform = theme_loader.get_themes_by_kind(theme_loader.FREEFORM)
    raw = theme_loader.get_theme("template")
    # The template is operator-owned and edited by hand: assert the lists
    # agree with its containers instead of pinning today's content.
    assert ("template" in scripture) == theme_serves(
        theme_loader.SCRIPTURE, raw), (scripture, raw.get("containers"))
    assert ("template" in freeform) == theme_serves(
        theme_loader.FREEFORM, raw), (freeform, raw.get("containers"))
    theme_loader.reload_themes()


@pytest.mark.parametrize("kind,name", [
    ("scripture", "default"),
    ("scripture", "lower_third"),
    ("freeform", "slides"),
    ("freeform", "slides_grouped"),
])
def test_every_starter_theme_resolves_cleanly(kind, name):
    theme_loader.reload_themes()
    raw = theme_loader.get_theme(name)
    assert raw is not None, name
    resolved, report = schema.normalize_theme(raw, kind=kind, name=name)
    assert report.errors == [] and report.warnings == [], report.warnings
    assert resolved["kind"] == kind
    types = [c["type"] for c in resolved["containers"]]
    if kind == "scripture":
        assert set(types) == {"verse", "reference", "translation"}
    else:
        assert set(types) == {"custom"}
    # No animation fields in the starter set; the engine still supports them.
    assert "animations" not in raw
    theme_loader.reload_themes()


def test_the_lower_third_and_grouped_freeform_share_a_background():
    theme_loader.reload_themes()
    for name, kind in (("lower_third", "scripture"),
                       ("slides_grouped", "freeform")):
        resolved, _ = schema.normalize_theme(theme_loader.get_theme(name),
                                             kind=kind, name=name)
        roots = [c for c in resolved["containers"] if c["group_background"]]
        assert len(roots) == 1, name
        assert roots[0]["group_padding"] is True
    theme_loader.reload_themes()


def test_no_rendering_path_reads_the_container_id_for_content():
    """Type decides content. The id may be a DOM id, never a content switch."""
    from tests.test_display_js import _script_text
    for renderer in RENDERERS:
        src = _script_text(renderer)
        start = src.index("function _contentFor(")
        end = src.index("function _contentIsEmpty(")
        body = src[start:end]
        assert ".id" not in body, renderer
        assert "id ===" not in body and "id ==" not in body, renderer


def test_the_two_renderers_serve_the_same_content_code():
    """The mirrors are copies; the typed render block must stay byte-equal."""
    def block(path, start, end):
        text = (ROOT / path).read_text()
        return text[text.index(start):text.index(end)]

    for start, end in (
        ("function _contentFor(", "function _contentIsEmpty("),
        ("function _resolveScene(", "function _isNewContainers("),
        ("function _paintGroupMat(", "function _renderMultiContainers("),
    ):
        assert block(RENDERERS[0], start, end) == block(RENDERERS[1], start,
                                                        end), start


# ─── designer ──────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def qapp():
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication(["test"])


def _editor(theme):
    from ui.widgets.theme_designer import ThemePropertyEditor
    from ui.widgets.theme_designer.document import ThemeDocument
    document = ThemeDocument(theme)
    editor = ThemePropertyEditor()
    editor.resize(260, 800)
    editor.bind_document(document, theme["containers"][0]["id"])
    editor.show()
    editor._pages.set_value("container", emit=True)
    return editor, document


def _pills(editor):
    from ui.theme_kit import ChipSelect
    for chips in editor.findChildren(ChipSelect):
        if chips.accessibleName() == "Container type":
            return chips
    return None


def test_the_type_block_offers_every_registry_pill(qapp):
    from core import content_types
    editor, _ = _editor(_theme(_container("verse", "verse")))
    pills = _pills(editor)
    assert pills is not None
    assert [option.value for option in pills.options()] == list(
        content_types.ids())
    assert pills.value() == "verse"
    editor.close()


def test_changing_type_is_one_undo_step(qapp):
    editor, document = _editor(_theme(_container("verse", "verse")))
    before = document.revision
    pills = _pills(editor)
    pills.set_value("custom", emit=True)
    qapp.processEvents()
    assert document.revision == before + 1
    container = document.containers()[0]
    assert container["type"] == "custom"
    # Style and position are untouched by a type change.
    assert container["blocks"]["text"]["size"] == 40
    assert container["position"]["canvas"]["x"] == 100
    editor.close()


def test_switching_away_from_none_restores_the_stored_text_style(qapp):
    theme = _theme(_container("a", "none"))
    theme["containers"][0]["blocks"]["text"]["size"] = 52
    editor, document = _editor(theme)
    pills = _pills(editor)
    pills.set_value("verse", emit=True)
    qapp.processEvents()
    pills.set_value("none", emit=True)
    qapp.processEvents()
    assert document.containers()[0]["blocks"]["text"]["size"] == 52
    editor.close()


def test_the_none_type_shows_a_note_instead_of_dead_text_controls(qapp):
    from ui.theme_kit import PropertyRow
    from ui.widgets.theme_designer import ThemePropertyEditor
    _, document = _editor(_theme(_container("a", "none")))
    editor = ThemePropertyEditor(text_only=True)
    editor.bind_document(document, "a")
    editor.show()
    # Uniform rows are built for rebinding but hidden when the type is none.
    labels = {row.label() for row in editor.findChildren(PropertyRow)
              if row.isVisibleTo(editor)}
    assert "Size" not in labels and "Color" not in labels
    assert any("shows no text" in label.text()
               for label in editor.findChildren(type(editor._note)))
    editor.close()


def test_the_verse_type_offers_the_number_switch_and_sub_style(qapp):
    from ui.widgets.theme_designer import ThemePropertyEditor
    editor, document = _editor(_theme(_container("verse", "verse")))
    container_paths = editor.field_paths()
    assert "containers.0.show_verse_numbers" in container_paths
    text = ThemePropertyEditor(text_only=True)
    text.bind_document(document, "verse")
    text.show()
    paths = text.field_paths()
    assert "containers.0.blocks.text.verse_num.size" in paths
    assert "containers.0.blocks.text.verse_num.opacity" in paths
    text.close()
    editor.close()


def test_a_member_says_where_its_background_comes_from(qapp):
    from ui.theme_kit import PropertyRow
    root = _container("verse", "verse", group_background=True)
    member = _container("reference", "reference", position=_tie("verse", y=8))
    editor, _ = _editor(_theme(root, member))
    editor.set_selected_container("reference")
    editor._pages.set_value("container", emit=True)
    labels = {row.label() for row in editor.findChildren(PropertyRow)}
    assert "Container bg" not in labels and "Border" not in labels
    editor.close()


# ─── real Chrome: both renderers, every starter theme ──────────────────────

CHROME_BOOT = """
<script>
window.__ctResults = [];
function __ctDump() {
  const out = [];
  __ctThemes.forEach(function (item) {
    try {
      applyTheme(item.theme);
      _renderMultiContainers(item.payload);
      const rows = item.theme.containers.map(function (c) {
        const el = document.getElementById("rc-cont-" + c.id);
        if (!el) return {id: c.id, missing: true};
        const content = el.querySelector("[data-rc-content]");
        return {
          id: c.id,
          type: c.type,
          display: el.style.display,
          text: content ? content.textContent.trim() : "",
          left: el.style.left,
          top: el.style.top,
          width: el.style.width,
          height: el.style.height,
        };
      });
      const root = item.theme.containers.find(c => c.group_background);
      const mat = root ? document.getElementById("rc-group-" + root.id) : null;
      out.push({name: item.theme.name, rows: rows,
                mat: mat ? {w: mat.style.width, h: mat.style.height} : null});
    } catch (e) {
      out.push({name: item.theme.name,
                error: String(e && e.message ? e.message : e)});
    }
  });
  const tag = document.createElement("script");
  tag.setAttribute("data-rc", "content");
  tag.textContent = JSON.stringify(out);
  document.body.appendChild(tag);
}
setTimeout(__ctDump, 40);
</script>
"""


def _page_html(rel_path):
    from tests.test_display_render_matrix import _page_html as build
    return build(rel_path)


def _chrome_render(rel_path):
    from tests.harness.webengine import run_chrome

    tmp = Path(tempfile.mkdtemp(prefix="rc-content-"))
    try:
        html = _page_html(rel_path)
        theme_loader.reload_themes()
        items = []
        for name, kind in (("default", "scripture"),
                           ("lower_third", "scripture"),
                           ("slides", "freeform"),
                           ("slides_grouped", "freeform")):
            _, theme = theme_loader.resolve_theme(name)
            items.append({"theme": {"name": name, **theme},
                          "payload": {"text": "Enter his gates with thanksgiving.",
                                      "reference": "PSALM 100:4",
                                      "translation": "KJV",
                                      "slots": {"custom": "First slot",
                                                "custom_2": "Second slot"}}})
        boot = "<script>window.__ctThemes = " + json.dumps(items) + ";</script>"
        html = html.replace(
            "</head>",
            "<script>window.WebSocket = function () {this.close = function () {};"
            "this.send = function () {}; this.readyState = 3;}</script>"
            + boot + "</head>", 1)
        html = html.replace("</body>", CHROME_BOOT + "</body>", 1)
        out = run_chrome(html, window_size=(1920, 1080), budget_ms=8000,
                         timeout=120)
        found = re.findall(r'<script[^>]*data-rc="content"[^>]*>(.*?)</script>',
                           out, re.S)
        assert found, f"{rel_path}: renderer produced no results"
        return {row["name"]: row for row in json.loads(found[-1])}
    finally:
        theme_loader.reload_themes()
        shutil.rmtree(tmp, ignore_errors=True)


@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium available")
@pytest.mark.parametrize("renderer", RENDERERS)
def test_every_starter_theme_renders_in_a_real_browser(renderer):
    rendered = _chrome_render(renderer)
    assert set(rendered) == {"default", "lower_third", "slides",
                            "slides_grouped"}
    for name, row in rendered.items():
        assert "error" not in row, (renderer, name, row.get("error"))
        shown = [r for r in row["rows"] if r.get("display") != "none"]
        assert shown, (renderer, name)
        verse = next((r for r in row["rows"]
                      if r.get("type") == "verse"), None)
        if verse is not None:
            assert "thanksgiving" in verse["text"], (renderer, name, verse)
        reference = next((r for r in row["rows"]
                          if r.get("type") == "reference"), None)
        if reference is not None:
            assert "PSALM 100:4" in reference["text"], (renderer, name)
    # The two themes that prove the shared mat.
    for name in ("lower_third", "slides_grouped"):
        assert rendered[name]["mat"] is not None, (renderer, name)
    for name in ("default", "slides"):
        assert rendered[name]["mat"] is None, (renderer, name)
