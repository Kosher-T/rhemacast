"""S10 B: group frame follows rendered member growth."""
import json
import os
import re
import shutil
import subprocess
import tempfile

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = os.getcwd()
CHROME = shutil.which("google-chrome-stable") or shutil.which("google-chrome")

DRIVER = r"""
window.__errs = [];
window.addEventListener("error", e => window.__errs.push(e.message));
window.__run = async function () {
    applyTheme(window.__th);
    handlePayload({action: "display", theme_data: window.__th,
                   kind: "scripture", text: window.__text,
                   reference: "John 11:35", translation: ""}, true);
    await new Promise(r => setTimeout(r, 100));
    const out = {};
    for (const id of ["rc-cont-c1", "rc-cont-c2", "rc-group-frame-c1"]) {
        const el = document.getElementById(id);
        const b = el ? el.getBoundingClientRect() : null;
        out[id] = el ? {h: el.clientHeight, top: el.offsetTop,
                        rect_h: b ? b.height : null, hidden: el.style.display === "none"} : null;
    }
    const tag = document.createElement("script");
    tag.setAttribute("data-rc", "log"); tag.type = "text/plain";
    tag.textContent = JSON.stringify(out); document.body.appendChild(tag);
};
"""


def _theme():
    return {"schema_version": 2, "kind": "scripture",
            "canvas": {"width": 800, "height": 600}, "groups": {"c1": {"fill": "#ffffff"}},
            "containers": [
                {"id": "c1", "label": "c1", "type": "verse", "visible": True,
                 "layer": 1, "position": {"mode": "canvas", "anchor": "top_left",
                                          "canvas": {"x": 0, "y": 0}},
                 "width": 400, "height": 150, "autosize": True,
                 "max_height": 300,
                 "blocks": {"text": {"size": "60px", "min_size": "20px",
                                     "autosize": True}, "body": {}}},
                {"id": "c2", "label": "c2", "type": "reference", "visible": True,
                 "layer": 0, "position": {"mode": "edge", "anchor": "top",
                                          "edge": {"anchor": "top", "target": "c1",
                                                   "targetPoint": "bottom", "x": 0,
                                                   "y": 0, "unit": "px"}},
                 "width": 400, "height": 100, "blocks": {"reference": {"size": "20px"}}}]}


def _render(text):
    if CHROME is None:
        pytest.skip("no Chrome")
    from tests.test_theme_v2_animation_runtime import _build_page

    th = _theme()
    driver = (DRIVER + "\nwindow.__th = " + json.dumps(th)
              + ";\nwindow.__text = " + json.dumps(text) + ";\n")
    page_html = _build_page(os.path.join(ROOT, "display/display.js"),
                            theme=th, driver=driver)
    tmp = tempfile.mkdtemp(prefix="s10-group-")
    try:
        page = os.path.join(tmp, "page.html")
        with open(page, "w") as f:
            f.write(page_html)
        out = subprocess.run(
            [CHROME, "--headless=new", "--disable-gpu", "--no-sandbox",
             "--window-size=800,743", f"--user-data-dir={tmp}/profile",
             "--no-first-run", "--virtual-time-budget=12000",
             "--dump-dom", "file://" + page],
            capture_output=True, text=True, timeout=120).stdout
        found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                           out, re.S)
        assert found, out[:500]
        return json.loads(found[-1])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_group_frame_follows_grown_member_and_shrinks():
    short = _render("hello")
    long = _render("lorem ipsum dolor sit amet consectetur " * 12)
    assert short["rc-cont-c1"]["h"] == 150
    assert short["rc-cont-c2"]["h"] == 100
    assert long["rc-cont-c1"]["h"] > 150
    sf = short["rc-group-frame-c1"]
    lf = long["rc-group-frame-c1"]
    sd = short["rc-cont-c1"]
    ld = long["rc-cont-c1"]
    sc2 = short["rc-cont-c2"]
    lc2 = long["rc-cont-c2"]
    assert abs(sf["h"] - (sd["h"] + sc2["h"])) <= 0.5, short
    assert abs(lf["h"] - (ld["h"] + lc2["h"])) <= 0.5, long
    assert abs(lf["h"] - sf["h"]) > 1
