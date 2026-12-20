"""A4: autosize belongs to the container, not to the content type.

Every type goes through the same fit path. A run that cannot wrap still
overflows sideways, so the fit must see horizontal overflow, not only height.
"""
from __future__ import annotations

import json
import os
import re

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from core import content_types
from tests.harness.display_page import CHROME, _build_page
from tests.harness.webengine import run_chrome

pytestmark = pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium")

RENDERERS = ["display/display.js", "ui/widgets/display_view.py"]

VERSE_TEXT = (
    "Now on the day when Esther came before the king, she obtained favour "
    "in his sight more than all the virgins.")
REFERENCE = "1 THESSALONIANS 4:16-17"
TRANSLATION = "DARBY"


def _container(cid, kind, **extra):
    container = {
        "id": cid, "label": cid, "type": kind, "visible": True, "layer": 1,
        "width": 90, "height": 50,
        "position": {"mode": "canvas", "anchor": "top_left",
                     "canvas": {"aligned": None, "anchor": "top_left",
                                "x": 100, "y": 100}},
        "blocks": {"text": {"size": 40, "autosize": True, "min_size": 8},
                   "body": {"valign": "center"}},
    }
    container.update(extra)
    return container


def _theme(*containers):
    return {"schema_version": 2, "name": "a4", "canvas": {
        "width": 1920, "height": 1080, "background": "#101010"},
        "containers": list(containers)}


def _payload():
    return {"action": "display", "kind": "scripture", "content": "verse",
            "text": VERSE_TEXT, "reference": REFERENCE,
            "translation": TRANSLATION,
            "content_types": content_types.renderer_registry()}


DRIVER = """
window.__payload = %s;
window.__run = function () {
  applyTheme(window.__theme);
  handlePayload(window.__payload, true);
  setTimeout(function () {
    const out = {};
    window.__theme.containers.forEach(function (c) {
      const el = document.getElementById("rc-cont-" + c.id);
      const t = el ? el.querySelector(".verse-text") : null;
      out[c.id] = {
        width: el ? parseFloat(el.style.width) : null,
        height: el ? parseFloat(el.style.height) : null,
        font: t ? parseFloat(getComputedStyle(t).fontSize) : null,
        scroll: t ? t.scrollWidth : null,
        client: t ? t.clientWidth : null,
      };
    });
    const tag = document.createElement("script");
    tag.type = "text/plain"; tag.setAttribute("data-rc", "log");
    tag.textContent = JSON.stringify(out);
    document.body.appendChild(tag);
  }, 450);
};
""" % json.dumps(_payload())


def _render(renderer, theme):
    page = _build_page(renderer, theme=theme, driver=DRIVER)
    out = run_chrome(page, window_size=(1920, 1080), budget_ms=8000,
                     timeout=120)
    found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                       out, re.S)
    assert found, out[:800]
    return json.loads(found[-1])


def _fits(row):
    return row["scroll"] <= row["client"] + 1


@pytest.mark.parametrize("renderer", RENDERERS)
def test_a_translation_autosizes_its_font_to_fit(renderer):
    theme = _theme(_container("translation", "translation"))
    row = _render(renderer, theme)["translation"]
    assert _fits(row) or row["font"] == 8, (renderer, row)


@pytest.mark.parametrize("renderer", RENDERERS)
def test_a_translation_container_grows_to_fit_its_text(renderer):
    theme = _theme(_container(
        "translation", "translation", autosize=True, max_width=400,
        grow_order="width-first",
        blocks={"text": {"size": 40, "autosize": True, "min_size": 8,
                         "autosize_order": "container-first"},
                "body": {"valign": "center"}}))
    row = _render(renderer, theme)["translation"]
    assert row["width"] > 90, (renderer, row)
    assert _fits(row), (renderer, row)


@pytest.mark.parametrize("renderer", RENDERERS)
def test_a_single_word_autosizes_the_same_as_a_sentence(renderer):
    """The type decides the text, never whether fitting runs."""
    word = "Hallelujah"
    theme = _theme(
        _container("verse", "verse", blocks={
            "text": {"size": 40, "autosize": True, "min_size": 8},
            "body": {"valign": "center"}}),
        _container("translation", "translation", blocks={
            "text": {"size": 40, "autosize": True, "min_size": 8},
            "body": {"valign": "center"}}),
    )
    payload = {"action": "display", "kind": "scripture", "content": "verse",
               "text": word, "reference": "", "translation": word,
               "content_types": content_types.renderer_registry()}
    driver = DRIVER.replace(json.dumps(_payload()), json.dumps(payload))
    page = _build_page(renderer, theme=theme, driver=driver)
    out = run_chrome(page, window_size=(1920, 1080), budget_ms=8000,
                     timeout=120)
    found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                       out, re.S)
    rows = json.loads(found[-1])
    # Same word, same size, different type: same outcome.
    assert _fits(rows["verse"]) == _fits(rows["translation"]), (renderer, rows)
    assert rows["verse"]["font"] == rows["translation"]["font"], (
        renderer, rows)


# ─── fonts: bundled, offline, identical everywhere ────────────────────────

def test_every_display_font_is_bundled_with_its_license():
    from pathlib import Path
    fonts = Path(__file__).resolve().parents[1] / "display" / "fonts"
    for name in ("nunito-latin.woff2", "nunito-latin-ext.woff2",
                 "dm-sans-latin.woff2", "dm-sans-latin-ext.woff2",
                 "OFL-Nunito.txt", "OFL-DM-Sans.txt"):
        assert (fonts / name).is_file(), name
    # No runtime network font is left on either page.
    root = Path(__file__).resolve().parents[1]
    for rel in ("display/display.html", "ui/widgets/display_view.py",
                "display/themes.css"):
        src = (root / rel).read_text()
        assert "fonts.googleapis" not in src, rel
        assert "fonts.gstatic" not in src, rel


@pytest.mark.parametrize("renderer", RENDERERS)
def test_both_fonts_load_with_the_network_blocked(renderer):
    """A live service cannot depend on the venue's internet."""
    theme = _theme(_container("reference", "reference"))
    driver = """
window.__run = function () {
  handlePayload({action: "display", kind: "scripture", text: "Jesus wept.",
                 reference: "JOHN 11:35", translation: "KJV",
                 content_types: window.__ct,
                 theme_data: window.__theme}, true);
  setTimeout(function () {
    const out = {
      nunito: document.fonts.check("16px Nunito"),
      dm: document.fonts.check("16px 'DM Sans'"),
      loaded: (function () {
        const list = [];
        document.fonts.forEach(function (f) {
          if (f.status === "loaded") list.push(f.family);
        });
        return list;
      })(),
    };
    const tag = document.createElement("script");
    tag.type = "text/plain"; tag.setAttribute("data-rc", "log");
    tag.textContent = JSON.stringify(out);
    document.body.appendChild(tag);
  }, 500);
};
"""
    boot = ("window.__ct = "
            + json.dumps(content_types.renderer_registry()) + ";\n")
    page = _build_page(renderer, theme=theme, driver=boot + driver)
    out = run_chrome(page, window_size=(1280, 720), budget_ms=8000,
                     timeout=120,
                     extra_args=("--host-resolver-rules=MAP * 0.0.0.0",))
    found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                       out, re.S)
    assert found, out[:800]
    row = json.loads(found[-1])
    assert row["nunito"] is True, (renderer, row)
    assert row["dm"] is True, (renderer, row)


# ─── the matrix: every registry type, every autosize combination ──────────

MATRIX_JS = r"""
const CT = window.__ct;
const TEXTS = {
  short: "Hi",
  long: "The quick brown fox jumps over the lazy dog and keeps running.",
  very_long: "Supercalifragilisticexpialidocious antidisestablishmentarianism "
           + "pneumonoultramicroscopicsilicovolcanoconiosis and more words "
           + "that keep the paragraph going for several wrapped lines.",
};
const AUTOS = [{font: true, box: false}, {font: false, box: true},
               {font: true, box: true}, {font: false, box: false}];
const ORDERS = ["font-first", "container-first"];
const GROWS = ["height-first", "width-first", "keep-ratio"];
const failures = [];
const rows = [];
Object.keys(CT).forEach(function (type) {
  const spec = CT[type];
  AUTOS.forEach(function (auto) {
    ORDERS.forEach(function (order) {
      GROWS.forEach(function (grow) {
        Object.keys(TEXTS).forEach(function (len) {
          const text = TEXTS[len];
          const payload = {action: "display", kind: "scripture",
                           content: "verse", content_types: CT};
          if (spec.slot) payload.slots = {custom: text};
          else if (spec.field) payload[spec.field] = text;
          const theme = {schema_version: 2, name: "matrix",
            canvas: {width: 1920, height: 1080},
            containers: [{id: "c", type: type, visible: true, layer: 1,
              width: 90, height: 50, autosize: auto.box,
              max_width: 500, max_height: 300, grow_order: grow,
              position: {mode: "canvas", anchor: "top_left",
                         canvas: {aligned: null, anchor: "top_left",
                                  x: 100, y: 100}},
              blocks: {text: {size: 40, autosize: auto.font, min_size: 8,
                              autosize_order: order},
                       body: {valign: "center"}}}]};
          applyTheme(theme);
          handlePayload(payload, true);
          const el = document.getElementById("rc-cont-c");
          const t = el ? el.querySelector(".verse-text") : null;
          const row = {type: type, auto: auto, order: order, grow: grow,
                       len: len,
                       w: el ? parseFloat(el.style.width) : null,
                       h: el ? parseFloat(el.style.height) : null,
                       font: t ? parseFloat(getComputedStyle(t).fontSize) : null,
                       scroll: t ? t.scrollWidth : null,
                       client: t ? t.clientWidth : null,
                       storedW: theme.containers[0].width,
                       storedH: theme.containers[0].height};
          rows.push(row);
          if (row.storedW !== 90 || row.storedH !== 50) {
            failures.push(["nominal rewritten", row]);
          }
          if (row.w > 500.5 || row.h > 300.5) {
            failures.push(["max exceeded", row]);
          }
          const fits = row.scroll == null || row.scroll <= row.client + 1;
          const hasText = !!spec.field;
          if (!fits) {
            // The font may only be expected to fit when font autosize is on;
            // at min size the theme is allowed to clip (as verse does).
            if (auto.font && row.font > 8.5) {
              failures.push(["font not fitted", row]);
            }
            // A box that still does not fit must have used its room.
            if (auto.box && row.w < 499.5 && row.h < 299.5) {
              failures.push(["box stopped early", row]);
            }
          }
          if (hasText && !auto.font && Math.abs(row.font - 40) > 0.5) {
            failures.push(["font moved with autosize off", row]);
          }
          if (!auto.box && (row.w !== 90 || row.h !== 50)) {
            failures.push(["box moved with autosize off", row]);
          }
        });
      });
    });
  });
});
const tag = document.createElement("script");
tag.type = "text/plain"; tag.setAttribute("data-rc", "log");
tag.textContent = JSON.stringify({rows: rows, failures: failures});
document.body.appendChild(tag);
"""


def _matrix(renderer):
    # Metrics must be stable before the matrix runs: a font that swaps in
    # mid-matrix would change the fitted numbers between cases.
    driver = ("window.__ct = " + json.dumps(content_types.renderer_registry())
              + ";\nwindow.__run = function () {\n"
              "(document.fonts && document.fonts.ready"
              " ? document.fonts.ready : Promise.resolve())"
              ".then(function () {\n" + MATRIX_JS + "\n});\n};\n")
    theme = _theme(_container("c", "verse"))
    page = _build_page(renderer, theme=theme, driver=driver)
    out = run_chrome(page, window_size=(1920, 1080), budget_ms=20000,
                     timeout=180)
    found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                       out, re.S)
    assert found, out[:800]
    return json.loads(found[-1])


def test_every_registry_type_autosizes_the_same_way():
    """The cases come from the registry, so a new type is covered here."""
    spec = content_types.ContentType(
        id="throwaway_matrix", label="Throwaway matrix",
        sources=(content_types.SCRIPTURE,), field="throwaway_text",
        sample="Throwaway")
    content_types.register(spec)
    try:
        results = {renderer: _matrix(renderer) for renderer in RENDERERS}
    finally:
        content_types.unregister("throwaway_matrix")
    for renderer, result in results.items():
        assert result["failures"] == [], (renderer, result["failures"][:3])
        assert any(row["type"] == "throwaway_matrix"
                   for row in result["rows"]), renderer
    # The two renderer copies are the same code: same rows, exactly.
    assert results[RENDERERS[0]]["rows"] == results[RENDERERS[1]]["rows"]


def test_no_renderer_sizing_code_names_a_content_type():
    """Guard: a type may choose the text, never the sizing behavior."""
    import re as _re
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    # `none` is also a universal CSS value, so only content-bearing ids
    # can be a type branch.
    ids = {type_id for type_id in content_types.ids() if type_id != "none"}
    names = ("_fitPanelText", "_fitPanelTextGrow", "_fitPanelTextGrowCompute",
             "_growBox", "_hOverflowPx", "_autoFitPanels", "_containerAutosizeOn")
    for rel in RENDERERS:
        src = (root / rel).read_text()
        if rel.endswith(".py"):
            html = src.split('_DISPLAY_HTML = r"""', 1)[1].split('"""', 1)[0]
            src = "\n".join(_re.findall(r"<script>(.*?)</script>", html, _re.S))
        for name in names:
            start = src.index("function " + name + "(")
            end = src.index("\nfunction ", start + 1)
            body = src[start:end]
            for type_id in ids:
                assert ('"%s"' % type_id) not in body, (rel, name, type_id)


# ─── real event: toggling autosize in the Theme Designer repaints ─────────

@pytest.fixture(scope="module")
def qapp():
    from PyQt6.QtWidgets import QApplication
    from PyQt6.QtCore import Qt
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    from PyQt6 import QtWebEngineWidgets  # noqa: F401
    import ui.tabs.theme_designer_tab  # noqa: F401
    return QApplication.instance() or QApplication(["a4"])


def _pump(ms=20):
    from PyQt6.QtCore import QEventLoop, QTimer
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def _run_js(view, code, timeout_ms=4000):
    from PyQt6.QtCore import QEventLoop, QTimer
    box = {}
    loop = QEventLoop()

    def done(value):
        box["v"] = value
        loop.quit()

    view.page().runJavaScript(code, done)
    QTimer.singleShot(timeout_ms, loop.quit)
    loop.exec()
    return box.get("v")


def test_toggling_autosize_on_a_translation_container_repaints(qapp):
    """A real click on the Autosize switch changes the next painted frame."""
    from PyQt6.QtTest import QTest
    from PyQt6.QtCore import Qt
    import ui.tabs.theme_designer_tab as tabmod

    tab = tabmod.ThemeDesignerTab()
    tab.resize(1500, 950)
    tab.show()
    _pump(50)
    try:
        theme = {
            "schema_version": 2, "name": "a4_toggle", "canvas": {
                "width": 1920, "height": 1080, "background": "#101010"},
            "containers": [{
                "id": "c", "label": "Translation", "type": "translation",
                "visible": True, "layer": 1, "width": 90, "height": 50,
                "position": {"mode": "canvas", "anchor": "top_left",
                             "canvas": {"aligned": None,
                                        "anchor": "top_left",
                                        "x": 100, "y": 100}},
                "blocks": {"text": {"size": 40, "autosize": False,
                                    "min_size": 8},
                           "body": {"valign": "center"}},
            }],
        }
        tab._document.replace(theme, source=object())
        _pump(50)
        view = tab._preview._view
        import time
        deadline = time.time() + 30
        while time.time() < deadline and not view._page_ready:
            _pump(25)
        assert view._page_ready
        resolved = tab._preview._resolved_theme(tab._document.snapshot())
        view.display_verse({
            "action": "display", "kind": "scripture", "content": "verse",
            "translation": "DARBY", "text": "Jesus wept.",
            "reference": "JOHN 11:35",
            "content_types": content_types.renderer_registry(),
            "theme_data": resolved})
        _pump(450)

        read = ("(function(){const el=document.getElementById('rc-cont-c');"
                "const t=el?el.querySelector('.verse-text'):null;"
                "return JSON.stringify({font:t?parseFloat(getComputedStyle(t).fontSize):null,"
                "w:el?parseFloat(el.style.width):null,"
                "serial:window._rcPaintSerial||0});})()")
        before = json.loads(_run_js(view, read))

        panel = tab._properties_panel
        panel._pages.set_value("text")
        panel._on_page("text")
        _pump(30)
        switch = None
        for widget, _spec, path in panel._bound_widgets:
            if tuple(path)[-1:] == ("autosize",) and "text" in tuple(path):
                switch = widget
        assert switch is not None
        QTest.mouseClick(switch, Qt.MouseButton.LeftButton)
        deadline = time.time() + 5
        after = before
        while time.time() < deadline and after["serial"] == before["serial"]:
            _pump(20)
            after = json.loads(_run_js(view, read))
        assert after["serial"] != before["serial"], (before, after)
        assert after["font"] < before["font"] or after["w"] > before["w"], (
            before, after)
    finally:
        tab.close()
        _pump(30)
