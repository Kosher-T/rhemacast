"""Real-browser rendering tests for the display renderers.

`tests/test_display_js.py` evaluates the renderer scripts under a DOM stub,
which has no layout: the outline conversion cleanly no-ops there. That is
enough for parsing and determinism, but NOT for the render path — a stale
inline-formatting stash, a clipped outline or a spacing regression are only
visible in a browser that actually lays text out.

So these tests build a page from the real `display/display.html` + CSS + JS,
drive `handlePayload()` with a sequence of payloads, and assert on the DOM
that comes back. Skipped when no Chrome/Chromium is available.

The payload sequence matters as much as each payload: the bug this file
exists for only appeared on the payload AFTER a theme-outlined one.
"""

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHROME = (shutil.which("google-chrome-stable")
          or shutil.which("google-chrome")
          or shutil.which("chromium")
          or shutil.which("chromium-browser"))

pytestmark = pytest.mark.skipif(CHROME is None,
                                reason="no Chrome/Chromium available")

# The OBS renderer and the copy embedded in the preview widget must render
# identically; both are driven through the same payload sequence.
RENDERERS = ["display/display.js", "ui/widgets/display_view.py"]

TEXT = "The Williams Family"
# The marked-up runs spell exactly TEXT, so every case must end up displaying
# the same words: an outline may not add, drop or reorder a glyph.
OUTLINE_RUN = "The Williams [Family (outline=6px #ff2d55)]"
SHADOW_RUN = "The Williams [Family (shadow=10px 45% 6px #ff2d55 135)]"
# Over-max on purpose: stored 25px must clamp to the 12px max, never render thin.
WIDE_RUN = "The Williams [Family (outline=25px #ff2d55)]"

# The sequence is the point: theme outline -> inline shadow -> theme outline.
# Before the stash was invalidated on a new payload, the middle case lost its
# inline shadow to the previous payload's restored pristine HTML.
SEQUENCE = [
    ("plain", TEXT, None),
    ("theme_outline", TEXT, "8px #22d3ee"),
    ("inline_shadow", SHADOW_RUN, None),
    ("inline_outline", OUTLINE_RUN, None),
    ("shadow_again", SHADOW_RUN, None),
    ("wide", WIDE_RUN, None),
]

DRIVER = """
window.__results = [];
function __flush() {
  const old = document.querySelector("script[data-rc]");
  if (old) old.remove();
  const tag = document.createElement("script");
  tag.type = "text/plain";
  tag.setAttribute("data-rc", "results");
  tag.textContent = JSON.stringify(window.__results);
  document.body.appendChild(tag);
}
async function __drive(cases) {
  __flush();
  for (const c of cases) {
    const base = window.__realTheme || {};
    const theme = Object.assign({}, base,
      {text: Object.assign({}, base.text)});
    // Content blocks live in the active container; the flat top level is
    // only a fallback for hand-written themes.
    let textBlock = theme.text;
    if (Array.isArray(theme.containers) && theme.containers.length) {
      const cont = Object.assign({}, theme.containers[0]);
      theme.containers = [cont];
      if (cont.blocks && cont.blocks.text) {
        cont.blocks = Object.assign({}, cont.blocks);
        cont.blocks.text = Object.assign({}, cont.blocks.text);
        textBlock = cont.blocks.text;
      } else if (cont.text) {
        cont.text = Object.assign({}, cont.text);
        textBlock = cont.text;
      }
    } else {
      const cnames = theme.containers && Object.keys(theme.containers);
      if (cnames && cnames.length) {
        const cont = Object.assign({}, theme.containers[cnames[0]]);
        theme.containers = Object.assign({}, theme.containers);
        theme.containers[cnames[0]] = cont;
        cont.text = Object.assign({}, cont.text);
        textBlock = cont.text;
      }
    }
    delete textBlock.text_outline;
    delete textBlock.text_shadow;
    if (c.themeOutline) textBlock.text_outline = c.themeOutline;
    const vt = document.getElementById("verse-text");
    try {
      handlePayload({action: "display", text: c.text, reference: "Ps 133",
                     containers: {}, theme_data: theme});
      // a timer, not rAF: rAF never fires under --virtual-time-budget
      await new Promise(function (r) { setTimeout(r, 40); });
      const svgs = [...vt.querySelectorAll("svg")].map(function (s) {
        const b = s.getBoundingClientRect();
        return {w: Math.round(b.width), h: Math.round(b.height),
                x: Math.round(b.x), y: Math.round(b.y),
                // the attribute is in CSS px: unaffected by the preview's
                // body scale(), so widths can be compared across renderers
                attrW: parseInt(s.getAttribute("width"), 10),
                attrH: parseInt(s.getAttribute("height"), 10),
                stroke: (s.querySelector("text") || {}).getAttribute
                    ? s.querySelector("text").getAttribute("stroke-width") : null};
      });
      window.__results.push({
        name: c.name,
        svgs: svgs,
        hasShadow: /text-shadow/.test(vt.innerHTML),
        hasStroke: /-webkit-text-stroke/.test(vt.innerHTML),
        literal: /\\[Family \\(/.test(vt.textContent),
        text: vt.textContent,
        stash: vt.dataset.rcOcSrc !== undefined,
        box: [Math.round(vt.getBoundingClientRect().width),
              Math.round(vt.getBoundingClientRect().height)],
        fontPx: Math.round(parseFloat(getComputedStyle(vt).fontSize) * 10) / 10,
        overflowX: document.documentElement.scrollWidth -
                   document.documentElement.clientWidth,
      });
    } catch (e) {
      window.__results.push({name: c.name,
                             error: String(e && e.message ? e.message : e)});
    }
    __flush();
  }
  __flush();
}
"""


def _page_html(rel_path: str) -> str:
    """The page a renderer is actually served in.

    `display/display.js` runs in `display/display.html` with `themes.css`
    linked, so that page is rebuilt with both inlined. The preview copy is
    already shipped as a complete self-contained document
    (`display_view._DISPLAY_HTML` carries its own <style> and <script>), so
    it is used verbatim -- feeding it the OBS markup would test a page that
    does not exist.
    """
    if rel_path.endswith(".py"):
        # The document is a raw string that ends at the FIRST closing
        # triple quote (line 1128, "</html>\"\"\""). Using the last one
        # instead swallows the rest of the Python file, which yields a
        # malformed page (see the sibling test that boots the real page).
        src = (ROOT / rel_path).read_text()
        return src.split('_DISPLAY_HTML = r"""', 1)[1].split('"""', 1)[0]
    html = (ROOT / "display/display.html").read_text()
    css = (ROOT / "display/themes.css").read_text()
    js = (ROOT / rel_path).read_text()
    html = html.replace('<link rel="stylesheet" href="themes.css">',
                        f"<style>{css}</style>")
    html = html.replace('<script src="display.js"></script>',
                        f"<script>{js}</script>")
    return html


def _build_page(rel_path: str, tmp: Path) -> Path:
    """A self-contained page: real CSS + the renderer, no server needed."""
    html = _page_html(rel_path)
    html = re.sub(r'<script src="display\.js"></script>', "", html)
    html = html.replace(
        "</head>",
        "<script>window.WebSocket = function () {this.close = function () {};"
        "this.send = function () {}; this.readyState = 3;}</script></head>", 1)
    theme = json.loads((ROOT / "themes/template.json").read_text())
    boot = ("<script>window.__realTheme = " + json.dumps(theme) + ";"
            + DRIVER +
            "__drive(" + json.dumps([
                {"name": n, "text": t, "themeOutline": o}
                for n, t, o in SEQUENCE]) + ");\n</script>")
    html = html.replace("</body>", boot + "</body>", 1)
    page = tmp / "page.html"
    page.write_text(html)
    return page


def _run(rel_path: str) -> dict:
    from tests.harness.webengine import run_chrome

    tmp = Path(tempfile.mkdtemp(prefix="rc-render-"))
    try:
        page = _build_page(rel_path, tmp)
        out = run_chrome(page.read_text(encoding="utf-8"),
                         window_size=(1400, 700), budget_ms=8000, timeout=120)
        found = re.findall(
            r'<script[^>]*data-rc="results"[^>]*>(.*?)</script>', out, re.S)
        assert found, f"{rel_path}: renderer produced no results"
        rows = json.loads(found[-1])
        assert [r["name"] for r in rows] == [n for n, _, _ in SEQUENCE], rows
        return {r["name"]: r for r in rows}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture(scope="module")
def rendered():
    return {rel: _run(rel) for rel in RENDERERS}


@pytest.mark.parametrize("renderer", RENDERERS)
def test_no_payload_ever_renders_markup_literally(rendered, renderer):
    for name, row in rendered[renderer].items():
        assert row.get("literal") is False, (renderer, name, row.get("text"))


@pytest.mark.parametrize("renderer", RENDERERS)
def test_outline_is_never_a_text_stroke(rendered, renderer):
    """-webkit-text-stroke straddles the glyph path and eats the letters."""
    for name, row in rendered[renderer].items():
        assert row.get("hasStroke") is False, (renderer, name)


@pytest.mark.parametrize("renderer", RENDERERS)
def test_no_case_raises(rendered, renderer):
    for name, row in rendered[renderer].items():
        assert "error" not in row, (renderer, name, row["error"])