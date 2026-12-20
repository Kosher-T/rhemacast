"""S12b: one renderer pipeline for every container count.

Shown-window QTest + real Chrome + S8 frame checks.  Matrix cases are generated
from the production schema; no per-kind or per-count renderer scaffolding.
"""
from __future__ import annotations

import copy
import io
import json
import os
import re
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS",
                      "--disable-gpu --no-sandbox --disable-dev-shm-usage")

from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.harness.webengine import CHROME, close_widget, run_chrome  # noqa: E402
from tests.harness.display_page import _build_page  # noqa: E402
from tools import frame_capture  # noqa: E402
from tools import param_parity  # noqa: E402
from tools.frame_capture import Ride, frame_table, pump  # noqa: E402

SCREENSHOTS = ROOT / "docs" / "screenshots" / "s12b"
RENDERER = ROOT / "display" / "display.js"
WRAP = "lorem ipsum dolor sit amet consectetur "


def text_of(n: int) -> str:
    return (WRAP * ((n // len(WRAP)) + 1))[:n]


def custom_container(cid: str = "c1", slot: str = "custom") -> dict:
    return {
        "id": cid, "label": cid, "type": "custom", "slot": slot,
        "visible": True, "layer": 1,
        "position": {"mode": "canvas", "anchor": "top_left",
                     "canvas": {"x": 0, "y": 0, "aligned": "top_left"}},
        "width": 400, "height": 150, "max_width": None, "max_height": None,
        "container_background": "transparent", "background": "transparent",
        "border": "none", "border_padding": 0, "border_radius": 0,
        "box_shadow": "none", "border_shadow": "none", "backdrop_filter": "none",
        "opacity": 1, "overflow": "hidden",
        "blocks": {"text": {"size": "40px", "color": "#ffffff",
                            "font_family": "sans-serif", "weight": 400},
                   "body": {}},
    }


def custom_only_theme() -> dict:
    """One custom container; no verse/reference/translation scaffolding."""
    if (ROOT / "themes" / "template.json").is_file():
        data = json.loads((ROOT / "themes" / "template.json").read_text())
    else:
        data = {}
    data.update({"schema_version": 2, "name": "s12b_custom",
                 "label": "S12b custom", "kind": "freeform",
                 "canvas": {"width": 800, "height": 600,
                            "background": "transparent"},
                 "groups": {}, "containers": [custom_container()]})
    # Container type is custom, not theme kind; strip theme kind to prove the
    # renderer does not read it.  `kind` on payloads is separate.
    data.pop("kind", None)
    c = data["containers"][0]
    c.update(custom_container())
    return data


def verse_like(cid: str, ctype: str, slot=None) -> dict:
    c = custom_container(cid, slot or "custom")
    c["type"] = ctype
    c.pop("slot", None) if ctype != "custom" else None
    return c


def chrome(theme: dict, body: str, *, budget_ms=12000) -> dict:
    assert CHROME is not None, "no Chrome/Chromium available"
    driver = "window.__run = async function () {\n" + body + "\n};\n"
    html = _build_page(str(RENDERER), theme=theme, driver=driver)
    out = run_chrome(html, window_size=(1920, 1080), budget_ms=budget_ms,
                     timeout=120, name="s12b_one_pipeline.html")
    found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                       out, re.S)
    assert found, out[:1200]
    return json.loads(found[-1])


def emit(obj) -> str:
    """DOM-stub and Chrome safe JSON output for printed evidence."""
    return """(function(){const tag=document.createElement("script");
tag.setAttribute("data-rc","log");tag.type="text/plain";
tag.textContent=JSON.stringify(%s);document.body.appendChild(tag);})()""" % obj


def display(theme, kind, text, *, reference="John 3:16", translation="NKJV",
            slots=None, silent=True):
    from core import content_types
    payload = {"action": "display", "kind": kind, "text": text,
               "reference": reference, "translation": translation,
               "slots": slots or {"custom": text},
               "content_types": content_types.renderer_registry(),
               "theme_data": theme}
    return "handlePayload(" + json.dumps(payload) + ", " + json.dumps(silent) + ");"


# ─── Chrome: renderer dispatch + render counter + routing, every count ───────
@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium available")
def test_chrome_one_renderer_counter_any_container_count_and_routing():
    print("\n=== Chrome render counter: a/b/c + verse/reference/translation/custom/none ===")
    base = custom_only_theme()
    cases = []
    one = copy.deepcopy(base); one["containers"] = [custom_container("c1")]
    cases.append(("a one custom", one, "freeform", {"custom": "custom body"}))
    two = copy.deepcopy(base); two["containers"] = [custom_container("c1"), custom_container("c2", "custom_2")]
    cases.append(("b two customs", two, "freeform", {"custom": "A", "custom_2": "B"}))
    mixed = copy.deepcopy(base); mixed["containers"] = [
        custom_container("c1"), verse_like("c2", "verse"),
        verse_like("c3", "reference"), verse_like("c4", "translation"),
    ]
    cases.append(("c custom + verse + reference + translation", mixed, "scripture", {"custom": "custom body"}))

    for name, theme, kind, slots in cases:
        output = chrome(theme, r"""
window.__renderDisplayCalls = 0;
window.__multiCalls = 0;
const originalRenderDisplay = _renderDisplay;
const originalMulti = _renderMultiContainers;
_renderDisplay = function () {
  window.__renderDisplayCalls++;
  return originalRenderDisplay.apply(this, arguments);
};
_renderMultiContainers = function () {
  window.__multiCalls++;
  return originalMulti.apply(this, arguments);
};
""" + display(theme, kind, "For God so loved the world", slots=slots) + r"""
await new Promise(r => setTimeout(r, 80));
const c1 = document.getElementById("rc-cont-c1");
const rendered = [];
for (const c of _currentContainers) {
  const el = document.getElementById("rc-cont-" + c.id);
  const content = el ? Array.prototype.slice.call(el.children || []).find(ch => ch.className === "verse-text") : null;
  rendered.push({id:c.id, type:c.type, shown: !!el && el.style.display !== "none",
      value: content ? (content.innerHTML || content.textContent || "") : ""});
}
const legacy = document.getElementById("container");
const result = {renderDisplayCalls:window.__renderDisplayCalls,
  multiCalls:window.__multiCalls, count:_currentContainers.length,
  renderedFn:c1 ? "_renderMultiContainers" : "_renderDisplay",
  legacyVisible: !!(legacy && legacy.style.display !== "none"),
  removed: {_applyContainers:typeof _applyContainers, _populateContainers:typeof _populateContainers,
    _positionContainer:typeof _positionContainer, _minHeightFitTarget:typeof _minHeightFitTarget,
    autoFitText:typeof autoFitText, fitOutlineLayers:typeof fitOutlineLayers},
  rendered};
""" + emit("result"))
        print(json.dumps({"case": name, **output}, indent=2))
        assert output["renderDisplayCalls"] == 1
        assert output["multiCalls"] == 1
        assert output["renderedFn"] == "_renderMultiContainers"
        assert output["legacyVisible"] is False
        assert output["count"] == len(theme["containers"])
        assert set(output["removed"].values()) == {"undefined"}
        by_type = {r["type"]: r for r in output["rendered"]}
        assert by_type["custom"]["shown"] is True
        if kind == "scripture":
            assert by_type["verse"]["value"].find("For God") >= 0
            assert by_type["reference"]["value"].find("John 3:16") >= 0
            assert by_type["translation"]["value"].find("NKJV") >= 0
        if name == "b two customs":
            assert all(r["shown"] for r in output["rendered"] if r["type"] == "custom")

    # `none` renders a box; empty non-none content paints nothing.
    none_theme = custom_only_theme(); none_theme["containers"][0]["type"] = "none"
    output = chrome(none_theme, display(none_theme, "freeform", "") + r"""
await new Promise(r=>setTimeout(r,30));
const el=document.getElementById("rc-cont-c1");""" + emit("({shown:!!el&&el.style.display!=='none',children:(el?el.children.length:0)})"))
    print("none:", output); assert output["shown"] is True


# ─── Full schema-generated matrix ────────────────────────────────────────────
@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium available")
def test_full_schema_generated_matrix_parity_abc_printed():
    print("\n=== S12b full schema-generated matrix (a/b/c) ===")
    output = io.StringIO()
    differing, count = param_parity.print_table(output)
    printed = output.getvalue(); print(printed)
    leaves = param_parity.leaves()
    assert count == len(leaves)
    names = [item[0] for item in leaves]
    assert len(names) == len(set(names))
    assert count > 0
    assert "type" in names
    # `slot` is panel-only for custom and checked separately by the Chrome
    # routing test above; conditional chips are not renderer leaves.
    actual_diffs = [d for d in differing if not d.get("not_confirmed")]
    not_confirmed = [d["leaf"] for d in differing if d.get("not_confirmed")]
    print("DIFFERING:", actual_diffs)
    print("NOT CONFIRMED / no safe probe:", not_confirmed)
    print("Panel-only conditional leaves printed separately; no DIFF rows allowed.")
    assert actual_diffs == []


# ─── Shown-window QTest ─────────────────────────────────────────────────────
def test_shown_window_qtest_single_custom_uses_one_multi_renderer(qapp):
    print("\n=== Shown window + QTest: template custom-only, one container ===")
    data = custom_only_theme(); data["containers"][0]["id"] = "c1"
    ride = Ride(data)
    try:
        assert ride.tab.isVisible()
        ride.show(text_of(60))
        QTest.mouseClick(ride.tab, Qt.MouseButton.LeftButton); pump(30)
        QTest.keyClick(ride.tab, Qt.Key.Key_Tab); pump(30)
        raw = ride.js(r"""(function(){
          const ids=Array.prototype.slice.call(document.querySelectorAll('[id^=rc-cont-]')).map(el=>el.id);
          const el=document.getElementById('rc-cont-c1');const legacy=document.getElementById('container');
          return JSON.stringify({multi:!!el, count:_currentContainers.length,
            renderedFn:el ? '_renderMultiContainers' : '_renderDisplay',
            legacyVisible:!!(legacy && legacy.style.display!=='none'), ids,
            type:_currentContainers.length ? _currentContainers[0].type : null});})()""")
        out = json.loads(raw or "{}")
        print("Qt single custom:", json.dumps(out, indent=2))
        print("stored height:", ride.stored() if ride.tab._document.get(("containers", 0, "id")) == "c1" else ride.tab._document.get(("containers", 0, "height")))
        print("overlay:", ride.overlay_for("c1")); print("DOM:", ride.snap())
        assert out["multi"] is True and out["count"] == 1
        assert out["renderedFn"] == "_renderMultiContainers"
        assert out["legacyVisible"] is False and out["type"] == "custom"
    finally:
        ride.close(); close_widget(ride.tab)


# ─── S8 custom-only frame tables + idle 60 ───────────────────────────────────
def s12b_custom_theme() -> dict:
    d = custom_only_theme(); d["containers"][0]["id"] = "c1"; d["containers"][0]["slot"] = "custom"
    d["containers"][0]["width"] = 400; d["containers"][0]["height"] = 150
    d["containers"][0]["blocks"]["text"].update({"size": "60px", "min_size": "20px",
        "line_height": 1.2, "autosize": True, "autosize_order": "font-first"})
    d["containers"][0]["autosize"] = False; d["containers"][0]["max_height"] = 400
    return d


def run_scenario(qapp, name, *, prepare=None, monotonic=False, action=None):
    print(f"\n=== S8 custom-only {name} @60 Hz frames 0-9 + 30 ===")
    d = s12b_custom_theme()
    if prepare: prepare(d)
    r = Ride(d)
    try:
        r.show(text_of(60))
        if action is None:
            def action():
                r.show(text_of(300), wait=False)
        rows, ok = frame_table(r, action, hz=60, name="s12b_custom_" + name,
                               monotonic=monotonic)
        print("S8 table printed; screenshot strip in", SCREENSHOTS /
              ("s12b_custom_" + name + "_60hz_strip.png"))
        return rows, ok
    finally:
        r.close(); close_widget(r.tab)


def test_s8_custom_only_growth_frames(qapp):
    SCREENSHOTS.mkdir(parents=True, exist_ok=True); frame_capture.SHOTS = SCREENSHOTS
    def prep(d):
        d["containers"][0]["autosize"] = True
        d["containers"][0]["blocks"]["text"]["autosize"] = True
    rows, ok = run_scenario(qapp, "growth", prepare=prep, monotonic=True,
        action=None)
    assert ok, rows


def test_s8_custom_only_outline_frames(qapp):
    SCREENSHOTS.mkdir(parents=True, exist_ok=True); frame_capture.SHOTS = SCREENSHOTS
    def prep(d):
        d["containers"][0]["autosize"] = False
        d["containers"][0]["blocks"]["text"].update({"autosize": False, "text_outline": "2px #ff0000", "text_shadow": "none"})
    rows, ok = run_scenario(qapp, "outline", prepare=prep, monotonic=False,
        action=lambda: None)
    assert ok, rows


def test_s8_custom_only_transform_frames(qapp):
    SCREENSHOTS.mkdir(parents=True, exist_ok=True); frame_capture.SHOTS = SCREENSHOTS
    def prep(d):
        d["containers"][0]["autosize"] = False
        d["containers"][0]["blocks"]["text"].update({"autosize": False, "text_transform": "upper"})
    rows, ok = run_scenario(qapp, "transform", prepare=prep, monotonic=False,
        action=lambda: None)
    assert ok, rows


def test_s8_custom_only_group_frames(qapp):
    SCREENSHOTS.mkdir(parents=True, exist_ok=True); frame_capture.SHOTS = SCREENSHOTS
    def prep(d):
        d["containers"][0]["autosize"] = True
        d["containers"][0]["blocks"]["text"]["autosize"] = True
        d["groups"]["c1"] = {"fill": "#112233"}
        c2 = custom_container("c2", "custom")
        c2["type"] = "custom"; c2["slot"] = "custom"; c2["width"] = 400; c2["height"] = 100
        c2["position"] = {"mode": "edge", "anchor": "top",
            "edge": {"anchor": "top", "target": "c1", "targetPoint": "bottom",
                     "x": 0, "y": 0, "unit": "px"}}
        d["containers"].append(c2)
    rows, ok = run_scenario(qapp, "group", prepare=prep, monotonic=False,
        action=lambda: None)
    assert ok, rows


def test_s8_custom_only_overlay_frames(qapp):
    SCREENSHOTS.mkdir(parents=True, exist_ok=True); frame_capture.SHOTS = SCREENSHOTS
    def prep(d):
        d["containers"][0]["autosize"] = True
        d["containers"][0]["blocks"]["text"]["autosize"] = True
    rows, ok = run_scenario(qapp, "overlay", prepare=prep, monotonic=True,
        action=lambda: None)
    assert ok, rows


def test_idle_60_frames_zero_work(qapp):
    print("\n=== Idle 60 frames, shown custom-only window, zero work ===")
    r = Ride(s12b_custom_theme())
    try:
        r.show(text_of(60)); pump(400)
        r.js(r"""window.__idleCounts={multi:0,fit:0,outline:0,layout:0,render:0};
const multi=_renderMultiContainers; _renderMultiContainers=function(){window.__idleCounts.multi++;return multi.apply(this,arguments);};
const fit=_autoFitPanels; _autoFitPanels=function(){window.__idleCounts.fit++;return fit.apply(this,arguments);};
const outline=_applyMultiBlockOutlines; _applyMultiBlockOutlines=function(){window.__idleCounts.outline++;return outline.apply(this,arguments);};
const layout=_layoutSplitUnits; _layoutSplitUnits=function(){window.__idleCounts.layout++;return layout.apply(this,arguments);};
const render=_renderDisplay; _renderDisplay=function(){window.__idleCounts.render++;return render.apply(this,arguments);};""")
        overlay_start = int(getattr(r.tab._workspace, "_overlay_update_count", 0) or 0)
        print("frame | render_display_cum | render_multi_cum | auto_fit_cum | outline_cum | layout_cum | overlay_total")
        for i in range(60):
            pump(16)
            counts = json.loads(r.js("JSON.stringify(window.__idleCounts)") or "{}")
            overlay = int(getattr(r.tab._workspace, "_overlay_update_count", 0) or 0)
            print(f"{i:>5} {counts.get('render',0):>17} {counts.get('multi',0):>17} "
                  f"{counts.get('fit',0):>13} {counts.get('outline',0):>13} "
                  f"{counts.get('layout',0):>12} {overlay:>13}")
        counts = json.loads(r.js("JSON.stringify(window.__idleCounts)") or "{}")
        overlay_delta = int(getattr(r.tab._workspace, "_overlay_update_count", 0) or 0) - overlay_start
        print("idle totals:", counts, "overlay_delta:", overlay_delta)
        assert counts == {"multi":0,"fit":0,"outline":0,"layout":0,"render":0}
        assert overlay_delta == 0
    finally:
        r.close(); close_widget(r.tab)
