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
