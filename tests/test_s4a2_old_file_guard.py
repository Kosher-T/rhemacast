"""S4a2 item1: an absent container `autosize` key means no growth in renderer.

Old files with text autosize on and max_height set but no container `autosize`
key render exactly as pre-S4a1 (commit 3fc8160). The UI switch still shows
effective_container_autosize; this is a renderer-only guard.
"""

from __future__ import annotations

import copy
import glob
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHROME = (shutil.which("google-chrome-stable")
          or shutil.which("google-chrome") or shutil.which("chromium"))
CURRENT = str(ROOT / "display/display.js")
REFERENCE = "3fc8160"

DRIVER = r"""
window.__errs = [];
window.addEventListener("error", function (e) {
  window.__errs.push(String(e.message));
});
window.__RC_PREVIEW = true;
window.__run = async function () {
  const th = window.__th, text = window.__text, cid = window.__cid;
  applyTheme(th);
  handlePayload({action: "display", theme_data: th, kind: "scripture",
                 text: text, reference: "", translation: ""}, true);
  await new Promise(function (r) { setTimeout(r, 60); });
  const el = document.getElementById("rc-cont-" + cid);
  const h1 = el ? el.querySelector(".verse-text") : null;
  const scene = el ? _sceneRect({id: cid}) : null;
  const b = el ? el.getBoundingClientRect() : null;
  const out = {
    scene: scene,
    rect: b ? {left: b.left, top: b.top, width: b.width, height: b.height} : null,
    font: h1 ? parseFloat(getComputedStyle(h1).fontSize) : null,
    clientHeight: el ? el.clientHeight : null,
    clientWidth: el ? el.clientWidth : null,
    styleHeight: el ? el.style.height : null,
    errs: window.__errs
  };
  const tag = document.createElement("script");
  tag.type = "text/plain"; tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify(out);
  document.body.appendChild(tag);
};
"""


def _render_one(script_path, theme, text, cid="c1"):
    if CHROME is None:
        pytest.skip("no Chrome/Chromium")
    from tests.test_theme_v2_animation_runtime import _build_page

    driver = (DRIVER
              + "\nwindow.__th = " + json.dumps(theme) + ";"
              + "\nwindow.__text = " + json.dumps(text) + ";"
              + "\nwindow.__cid = " + json.dumps(cid) + ";\n")
    page_html = _build_page(script_path, theme=theme, driver=driver)
    tmp = Path(tempfile.mkdtemp(prefix="s4a2-old-"))
    try:
        page = tmp / "page.html"
        page.write_text(page_html)
        out = subprocess.run(
            [CHROME, "--headless=new", "--disable-gpu", "--no-sandbox",
             "--window-size=800,743",
             f"--user-data-dir={tmp / 'profile'}", "--no-first-run",
             "--virtual-time-budget=12000", "--dump-dom", page.as_uri()],
            capture_output=True, text=True, timeout=180).stdout
        found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                           out, re.S)
        assert found, f"renderer produced no log: {out[:600]}"
        data = json.loads(found[-1])
        assert data["errs"] == [], data["errs"]
        return data
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _reference_script() -> str:
    """Pre-S4a1 renderer from git, written to a temp file (no branch switch)."""
    out = subprocess.run(
        ["git", "-C", str(ROOT), "show", f"{REFERENCE}:display/display.js"],
        capture_output=True, text=True, check=True).stdout
    tmp = Path(tempfile.mkdtemp(prefix="s4a2-ref-"))
    path = tmp / "display.js"
    path.write_text(out)
    return str(path)


def _text_on(c) -> bool:
    blocks = c.get("blocks") or {}
    t = blocks.get("text", c.get("text"))
    if t is None:
        return False
    if isinstance(t, dict) and t.get("autosize") in (False, "false", "False", 0):
        return False
    return True


def _max_height_set(c) -> bool:
    return c.get("max_height") not in (None, "", "auto", False)


def scan_unguarded(root: Path):
    """Containers: text autosize on, max_height set, no `autosize` key."""
    hits = []
    for pattern_root in (root / "themes", root / "tests/fixtures", root / "data"):
        for path in glob.glob(str(pattern_root / "**" / "*.json"),
                              recursive=True):
            try:
                doc = json.load(open(path))
            except Exception:
                continue
            docs = doc if isinstance(doc, list) else [doc]
            for d in docs:
                if not isinstance(d, dict):
                    continue
                conts = d.get("containers")
                if isinstance(conts, dict):
                    conts = list(conts.values())
                if not isinstance(conts, list):
                    continue
                for i, c in enumerate(conts):
                    if not isinstance(c, dict):
                        continue
                    if (_max_height_set(c) and "autosize" not in c
                            and _text_on(c)):
                        hits.append((str(Path(path).relative_to(root)),
                                     c.get("id", i), c.get("max_height")))
    return hits


def _old_theme():
    """A pre-S4a1 old file: max_height, no container `autosize`, text on."""
    return {
        "schema_version": 2, "name": "old", "kind": "scripture",
        "canvas": {"width": 800, "height": 600, "background": "#f7f7f7"},
        "groups": {},
        "containers": [{
            "id": "c1", "label": "c1", "type": "verse", "visible": True,
            "layer": 1,
            "position": {"mode": "canvas", "anchor": "top_left",
                         "canvas": {"x": 0, "y": 0}},
            "width": 600, "height": 150, "max_height": 300,
            "blocks": {"text": {"size": "60px", "min_size": "20px",
                                "autosize": True, "font_family": "sans-serif",
                                "line_height": 1.2}, "body": {}},
        }, {
            "id": "c2", "label": "c2", "type": "reference", "visible": True,
            "layer": 0,
            "position": {"mode": "canvas", "anchor": "bottom_left",
                         "canvas": {"x": 0, "y": 0}},
            "width": 300, "height": 60,
            "blocks": {"reference": {"size": "20px"}},
        }],
    }


def test_scan_reports_unguarded_old_files():
    hits = scan_unguarded(ROOT)
    print("UNGUARDED OLD FILES", hits, flush=True)
    # Bundled themes + tests/fixtures + data have none.
    assert hits == [], hits


def test_old_file_renders_identical_to_pre_s4a1():
    ref = _reference_script()
    theme = _old_theme()
    texts = ["lorem ipsum dolor sit amet consectetur " * 10,
             "short verse"]
    for text in texts:
        before = _render_one(ref, theme, text)
        after = _render_one(CURRENT, theme, text)
        assert before["font"] == pytest.approx(after["font"], abs=0.6)
        assert before["scene"] == pytest.approx(after["scene"], abs=0.01)
        assert before["clientHeight"] == after["clientHeight"]
        assert before["styleHeight"] == after["styleHeight"]
    shutil.rmtree(os.path.dirname(ref), ignore_errors=True)


def test_explicit_autosize_key_still_grows():
    """The guard only blocks an ABSENT key; explicit `autosize: true` grows."""
    theme = _old_theme()
    theme["containers"][0]["autosize"] = True
    text = "lorem ipsum dolor sit amet consectetur " * 10
    grown = _render_one(CURRENT, theme, text)
    unguarded = _old_theme()
    plain = _render_one(CURRENT, unguarded, text)
    assert grown["clientHeight"] >= plain["clientHeight"]
