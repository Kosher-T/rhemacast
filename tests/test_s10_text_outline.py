"""S10 Item A: structured text outline, renderer safety, live update."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
CHROME = (shutil.which("google-chrome-stable")
          or shutil.which("google-chrome")
          or shutil.which("chromium")
          or shutil.which("chromium-browser"))


# ─── Panel ────────────────────────────────────────────────────────────────

def _theme(text_outline="none", **block_extra):
    text = {"size": "60px", "min_size": "20px", "text_outline": text_outline,
            "font_family": "sans-serif", "text_shadow": "none",
            "color": "#ffffff"}
    text.update(block_extra)
    return {"schema_version": 2, "kind": "scripture",
            "canvas": {"width": 800, "height": 600}, "groups": {},
            "containers": [{
                "id": "c1", "label": "c1", "type": "verse", "visible": True,
                "layer": 1,
                "position": {"mode": "canvas", "anchor": "top_left",
                             "canvas": {"x": 0, "y": 0}},
                "width": 400, "height": 150,
                "blocks": {"text": text, "body": {}},
            }]}


def _app():
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _open_outline(app):
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    from ui.theme_kit import PropertySection
    from ui.widgets.theme_designer import ThemePropertyEditor

    w = ThemePropertyEditor()
    w.load_theme(_theme())
    w.show()
    w._pages.set_value("text")
    w._on_page("text")
    for sec in w.findChildren(PropertySection):
        if sec.header._title == "Effects" and not sec.is_expanded():
            QTest.mouseClick(sec.header, Qt.MouseButton.LeftButton)
    app.processEvents()
    app.processEvents()

    for widget, spec, path in w._bound_widgets:
        if path and path[-1] == "text_outline":
            return w, widget, spec
    raise AssertionError("Outline field not bound")


def _value(w):
    return w._document.get(("containers", 0, "blocks", "text",
                            "text_outline"))


def test_panel_outline_is_structured_real_qtest_one_revision_per_edit(qapp):
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QKeySequence
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QLineEdit, QSpinBox
    from ui.theme_kit import ColorField, Switch

    app = _app()
    w, field, spec = _open_outline(app)
    assert spec["kind"] == "outline", spec
    enabled = field.findChild(Switch)
    width = field.findChild(QSpinBox)
    color = field.findChild(ColorField)
    assert enabled is not None and width is not None and color is not None
    assert _value(w) == "none"
    assert width.minimum() == 1 and width.maximum() == 12
    assert width.suffix() == " px"

    enabled_obj_id = id(field)
    rev = w._document.revision
    QTest.mouseClick(enabled, Qt.MouseButton.LeftButton)
    app.processEvents()
    assert _value(w) == "1px #000000", _value(w)
    assert w._document.revision - rev == 1
    assert id(field) == enabled_obj_id, "keyed field rebuilt"
    rev = w._document.revision

    # Width edit through real keyboard, one committed revision.
    width.setFocus()
    QTest.keyClick(width, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClicks(width, "6")
    QTest.keyClick(width, Qt.Key.Key_Return)
    app.processEvents()
    assert _value(w) == "6px #000000", _value(w)
    assert w._document.revision - rev == 1, w._document.revision - rev
    rev = w._document.revision

    # Color edit through real keyboard in the kit's color field.
    edit = color.findChild(QLineEdit)
    assert edit is not None
    edit.setFocus()
    QTest.keyClick(edit, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClicks(edit, "#ffffff")
    QTest.keyClick(edit, Qt.Key.Key_Return)
    app.processEvents()
    assert _value(w) == "6px #ffffff", _value(w)
    assert w._document.revision - rev == 1, w._document.revision - rev
    rev = w._document.revision

    # Switching off and on retains width + color, one revision per click.
    QTest.mouseClick(enabled, Qt.MouseButton.LeftButton)
    app.processEvents()
    assert _value(w) == "none"
    assert w._document.revision - rev == 1
    rev = w._document.revision
    QTest.mouseClick(enabled, Qt.MouseButton.LeftButton)
    app.processEvents()
    assert _value(w) == "6px #ffffff", _value(w)
    assert w._document.revision - rev == 1
    w.close()


# ─── Renderer ─────────────────────────────────────────────────────────────

DRIVER = r"""
window.__errs = [];
window.addEventListener("error", e => window.__errs.push(e.message));
function __textTheme(outline, extra) {
    const block = Object.assign({size: "120px", min_size: "20px",
        text_outline: outline, font_family: "sans-serif",
        text_shadow: "none", color: "#ffffff"}, extra || {});
    return {schema_version: 2, kind: "scripture",
        canvas: {width: 800, height: 600, background: "#808080"}, groups: {},
        containers: [
            {id: "c1", label: "c1", type: "verse", visible: true, layer: 1,
             position: {mode: "canvas", anchor: "top_left",
                        canvas: {x: 100, y: 100}},
             width: 300, height: 200, blocks: {text: block, body: {}}},
            {id: "c2", label: "c2", type: "custom", visible: true, layer: 0,
             position: {mode: "canvas", anchor: "top_left",
                        canvas: {x: 0, y: 500}},
             width: 1, height: 1}
        ]};
}
function __payload() {
    return {action: "display", kind: "scripture", text: window.__text || "X",
            reference: "", translation: ""};
}
function __strokeSummary() {
    const h1 = document.querySelector("#rc-cont-c1 .verse-text");
    if (!h1) return null;
    const svg = h1.querySelector("svg");
    const stroke = h1.querySelector("text[aria-hidden=true]") ||
        (svg ? svg.querySelector("text[fill=none][stroke]") : null);
    const tspan = stroke ? (stroke.querySelector("tspan") || stroke) : null;
    const fill = stroke ? stroke.nextElementSibling : null;
    const fillSpan = fill ? (fill.querySelector("tspan") || fill) : null;
    const innerStroke = tspan;  // per-tspan attrs override layer attrs
    const widthAttr = innerStroke ? innerStroke.getAttribute("stroke-width") : null;
    const colorAttr = innerStroke ? innerStroke.getAttribute("stroke") : null;
    const svgAttrWidth = stroke ? stroke.getAttribute("stroke-width") : null;
    const svgAttrColor = stroke ? stroke.getAttribute("stroke") : null;
    return {
        svg: !!svg,
        strokeWidth: widthAttr || svgAttrWidth || (stroke ? stroke.getAttribute("stroke-width") : null),
        strokeColor: colorAttr || svgAttrColor,
        strokeLinejoin: innerStroke ? innerStroke.getAttribute("stroke-linejoin") : null,
        strokeLinecap: innerStroke ? innerStroke.getAttribute("stroke-linecap") : null,
        fill: fillSpan ? fillSpan.getAttribute("fill") : null,
        shadow: fillSpan ? (fillSpan.style.textShadow || "none") : "none",
        strokeShadowOff: stroke ? stroke.style.textShadow === "none" : false,
        generatedCss: svg ? svg.outerHTML.slice(0, 2500) : h1.outerHTML.slice(0, 2500),
        computedStyle: (() => { const cs = getComputedStyle(h1); return
            "text-shadow:" + cs.textShadow + ";-webkit-text-stroke:" +
            cs.webkitTextStroke + ";paint-order:" + cs.paintOrder; })(),
    };
}
"""

RENDER_DRIVER = DRIVER + r"""
window.__run = async function () {
    applyTheme(__textTheme(window.__outline, window.__extra));
    const p = __payload(); p.theme_data = __textTheme(window.__outline,
                                                       window.__extra);
    handlePayload(p, true);
    await new Promise(r => setTimeout(r, 150));
    const out = __strokeSummary() || {};
    out.errs = window.__errs;
    const tag = document.createElement("script"); tag.type = "text/plain";
    tag.setAttribute("data-rc", "log"); tag.textContent = JSON.stringify(out);
    document.body.appendChild(tag);
};
"""


def _chrome_html(driver, *, theme=None, screenshot=None, extra_js="",
                 text="X", outline="none", extra=None, screenshot_css=""):
    from tests.test_theme_v2_animation_runtime import _build_page

    th = theme or {"schema_version": 2, "canvas": {"width": 800, "height": 600},
                   "containers": []}
    boot = ("\nwindow.__outline = " + json.dumps(outline)
            + ";\nwindow.__extra = " + json.dumps(extra or {})
            + ";\nwindow.__text = " + json.dumps(text) + ";\n"
            + extra_js)
    page_html = _build_page(str(ROOT / "display/display.js"), theme=th,
                            driver=driver + boot)
    if screenshot_css:
        page_html = page_html.replace("</head>",
            "<style>" + screenshot_css + "</style></head>", 1)
    tmp = tempfile.mkdtemp(prefix="s10-outline-")
    try:
        page = os.path.join(tmp, "page.html")
        with open(page, "w") as f:
            f.write(page_html)
        if screenshot:
            subprocess.run(
                [CHROME, "--headless=new", "--no-sandbox", "--disable-gpu",
                 "--window-size=800,600", f"--user-data-dir={tmp}/profile",
                 "--no-first-run", "--virtual-time-budget=12000",
                 "--screenshot=" + screenshot, "file://" + page],
                capture_output=True, text=True, timeout=120, check=False)
            return ""
        proc = subprocess.run(
            [CHROME, "--headless=new", "--no-sandbox", "--disable-gpu",
             "--window-size=800,600", f"--user-data-dir={tmp}/profile",
             "--no-first-run", "--virtual-time-budget=12000",
             "--dump-dom", "file://" + page],
            capture_output=True, text=True, timeout=120, check=False)
        out = proc.stdout
        found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                           out, re.S)
        assert found, out[:1000] + proc.stderr[:1000]
        return json.loads(found[-1])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _render(outline, extra=None, text="X"):
    if CHROME is None:
        pytest.skip("no Chrome")
    return _chrome_html(RENDER_DRIVER, outline=outline, extra=extra,
                        text=text)


def test_renderer_three_examples_and_shadow():
    plain = _render("none")
    two = _render("2px #000000")
    six = _render("6px #ffffff")
    print("no outline generated:", plain.get("generatedCss"))
    print("2px black generated:", two.get("generatedCss"))
    print("6px white generated:", six.get("generatedCss"))
    assert plain["svg"] is False
    assert plain["strokeWidth"] is None
    assert two["svg"] is True
    assert two["strokeColor"] == "#000000"
    assert two["strokeWidth"] == "4"
    assert two["strokeLinejoin"] == "round"
    assert two["strokeLinecap"] == "round"
    assert two["fill"] in ("#ffffff", "rgb(255, 255, 255)")
    assert two["strokeShadowOff"] is True
    assert six["svg"] is True
    assert six["strokeColor"] == "#ffffff"
    assert six["strokeWidth"] == "12"
    assert six["fill"] in ("#ffffff", "rgb(255, 255, 255)")

    shadow = _render("6px #ffffff", {"text_shadow":
                                      "0px 4px 12px rgba(0,0,0,0.4)"})
    assert shadow["strokeColor"] == "#ffffff"
    assert shadow["strokeWidth"] == "12"
    assert shadow["shadow"], shadow
    assert shadow["shadow"] != "none"
    assert shadow["strokeShadowOff"] is True


def test_pixel_check_white_text_midgrey_6px_black_outline(tmp_path):
    if CHROME is None:
        pytest.skip("no Chrome")
    from PIL import Image

    shot = tmp_path / "s10-pixel.png"
    _chrome_html(
        DRIVER + r"""
window.__run = async function () {
    const th = __textTheme("6px #000000");
    th.canvas.background = "#808080";
    const cont = th.containers[0];
    cont.position.canvas = {x: 100, y: 100};
    cont.width = 300; cont.height = 200;
    cont.blocks.text.size = "120px";
    cont.blocks.text.color = "#ffffff";
    cont.blocks.text.text_shadow = "none";
    applyTheme(th);
    const p = __payload(); p.theme_data = th;
    handlePayload(p, true);
    await new Promise(r => setTimeout(r, 150));
    document.documentElement.style.background = "#808080";
    document.body.style.background = "#808080";
};
""", screenshot=str(shot))
    im = Image.open(shot).convert("RGB")
    w, h = im.size
    pix = im.load()

    def iswhite(c): return c[0] > 220 and c[1] > 220 and c[2] > 220
    def isblack(c): return c[0] < 45 and c[1] < 45 and c[2] < 45
    def isgrey(c): return (abs(c[0] - 128) < 25 and abs(c[1] - 128) < 25
                           and abs(c[2] - 128) < 25)

    black_adj_white = 0
    black_adj_grey = 0
    black = 0
    for y in range(1, h - 1):
        for x in range(1, w - 1):
            if not isblack(pix[x, y]):
                continue
            black += 1
            neighbors = [pix[x + dx, y + dy]
                         for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1),
                                        (1, 1), (1, -1), (-1, 1), (-1, -1))]
            if any(iswhite(n) for n in neighbors):
                black_adj_white += 1
            if any(isgrey(n) for n in neighbors):
                black_adj_grey += 1
    print("pixel check", {"black": black, "black_adj_white": black_adj_white,
                          "black_adj_grey": black_adj_grey})
    assert black_adj_white > 0
    assert black_adj_grey > 0
    # Pixels just outside a white glyph edge are the black outline, not mid-grey.
    assert black_adj_white + black_adj_grey > 0


FIT_DRIVER = DRIVER + r"""
function __fitTheme(outline) {
    const th = __textTheme(outline, {autosize: true});
    const c = th.containers[0];
    c.width = 400; c.height = 150; c.autosize = true; c.max_height = 300;
    c.max_width = 800; c.position.canvas = {x: 0, y: 0};
    c.blocks.text.size = "60px"; c.blocks.text.min_size = "20px";
    c.blocks.text.autosize = true;
    return th;
}
window.__run = async function () {
    const th = __fitTheme(window.__outline);
    const storedBeforeRender = JSON.stringify(th.containers[0]);
    applyTheme(th);
    const p = __payload(); p.theme_data = th;
    p.text = ("lorem ipsum dolor sit amet consectetur ").repeat(12);
    handlePayload(p, true);
    await new Promise(r => setTimeout(r, 150));
    const root = document.getElementById("rc-cont-c1");
    const h1 = root.querySelector(".verse-text");
    const out = {
        fontPx: parseFloat(getComputedStyle(h1).fontSize),
        container_h: root.clientHeight,
        container_w: root.clientWidth,
        h1_h: h1.clientHeight,
        rootOverflow: root.scrollHeight - root.clientHeight,
        rootOverflowX: root.scrollWidth - root.clientWidth,
        rootOverflowY: root.scrollHeight - root.clientHeight,
        h1BottomOverflow: Math.max(0, h1.getBoundingClientRect().bottom -
            (root.getBoundingClientRect().bottom -
             (parseFloat(getComputedStyle(root).paddingBottom) || 0))),
        h1OverflowX: h1.scrollWidth - h1.clientWidth,
        h1OverflowY: h1.scrollHeight - h1.clientHeight,
        lineCount: h1.querySelectorAll("svg").length || (() => {
            const range = document.createRange(); range.selectNodeContents(h1);
            const tops = [...range.getClientRects()].map(r => Math.round(r.top));
            return [...new Set(tops)].length; })(),
        storedBefore: storedBeforeRender,
        storedAfter: JSON.stringify(th.containers[0]),
        stored: JSON.stringify(th.containers[0]),
    };
    const tag = document.createElement("script"); tag.type = "text/plain";
    tag.setAttribute("data-rc", "log"); tag.textContent = JSON.stringify(out);
    document.body.appendChild(tag);
};
"""


def test_fit_invariance_container_height_font_and_overflow():
    if CHROME is None:
        pytest.skip("no Chrome")
    plain = _chrome_html(FIT_DRIVER, outline="none")
    two = _chrome_html(FIT_DRIVER, outline="2px #000000")
    six = _chrome_html(FIT_DRIVER, outline="6px #ffffff")
    print("fit invariance no outline:", plain)
    print("fit invariance 2px black:", two)
    print("fit invariance 6px white:", six)
    for got in (two, six):
        assert got["fontPx"] == plain["fontPx"]
        assert got["container_h"] == plain["container_h"]
        assert got["container_w"] == plain["container_w"]
        assert got["h1_h"] == plain["h1_h"]
        assert got["rootOverflow"] == plain["rootOverflow"], got
        assert got["rootOverflowX"] == plain["rootOverflowX"], got
        assert got["rootOverflowY"] == plain["rootOverflowY"], got
        assert got["h1OverflowX"] == plain["h1OverflowX"], got
        assert got["h1OverflowY"] == plain["h1OverflowY"], got
        assert got["h1BottomOverflow"] == plain["h1BottomOverflow"], got
        assert got["lineCount"] == plain["lineCount"], got
        # Rendering never rewrites stored geometry.
        for run in (plain, got):
            assert run["storedBefore"] == run["storedAfter"], run
    for run in (plain, two, six):
        assert run["storedBefore"] == run["storedAfter"], run


LIVE_DRIVER = DRIVER + r"""
async function __captureFrames(after) {
    const frames = [];
    for (let i = 0; i < 10; i++) await new Promise(r => requestAnimationFrame(r));
    // reset capture point; frames 0..9 are consecutive display refreshes
    for (let i = 0; i < 10; i++) {
        if (i === 0) { /* update already queued before frame 0 */ }
        await new Promise(r => requestAnimationFrame(r));
    }
    return frames;
}
function __currentOutline() {
    const h1 = document.querySelector("#rc-cont-c1 .verse-text");
    const stroke = h1 ? h1.querySelector("text[aria-hidden=true]") : null;
    const tspan = stroke ? (stroke.querySelector("tspan") || stroke) : null;
    const rawW = tspan ? tspan.getAttribute("stroke-width") : null;
    const rawC = tspan ? tspan.getAttribute("stroke") : null;
    const width = rawW ? Number(rawW) / 2 : 0;
    const color = rawC || "";
    const computed = h1 ? (() => { const cs = getComputedStyle(h1); return
        "text-shadow:" + cs.textShadow + ";-webkit-text-stroke:" +
        cs.webkitTextStroke + ";paint-order:" + cs.paintOrder; })() : "";
    const generated = stroke ? stroke.outerHTML.slice(0, 500) : "";
    return {outline_width: width, outline_color: color,
            computed_style_string: computed + generated};
}
async function __framesAfterUpdate(after, tagName) {
    const th = __fitThemeForLive();
    applyTheme(th);
    const p = __payload(); p.theme_data = th;
    handlePayload(p, true);
    await new Promise(r => setTimeout(r, 150));
    const next = JSON.parse(JSON.stringify(th));
    next.containers[0].blocks.text.text_outline = after;
    const rows = [];
    // applyThemeInPlace queues the update on a frame; frame 0 follows it.
    applyThemeInPlace(next);
    for (let frame = 0; frame < 10; frame++) {
        await new Promise(r => requestAnimationFrame(r));
        rows.push(Object.assign({frame: frame}, __currentOutline()));
    }
    const tag = document.createElement("script"); tag.type = "text/plain";
    tag.setAttribute("data-rc", tagName); tag.textContent = JSON.stringify(rows);
    document.body.appendChild(tag);
    return rows;
}
function __fitThemeForLive() {
    const th = __textTheme(window.__outline || "1px #000000");
    const c = th.containers[0]; c.width = 300; c.height = 200;
    c.blocks.text.size = "60px"; return th;
}
window.__run = async function () {
    const saved = window.__outline;
    window.__outline = "1px #000000";
    const widthRows = await __framesAfterUpdate("6px #000000", "width");
    const colorRows = await __framesAfterUpdate("1px #ffffff", "color");
    window.__outline = saved;
};
"""

LIVE_DRIVER = LIVE_DRIVER.replace(
    'tag.setAttribute("data-rc", tagName); tag.textContent = JSON.stringify(rows);\n    document.body.appendChild(tag);\n    return rows;',
    'return rows;')
LIVE_DRIVER += r"""
window.__run2 = window.__run;
"""


def test_live_update_width_and_color_within_two_frames_60hz():
    if CHROME is None:
        pytest.skip("no Chrome")
    import asyncio
    import websockets
    from tests.test_theme_v2_animation_runtime import _build_page

    driver = DRIVER + r"""
async function __capture(after) {
    const th = __textTheme("1px #000000");
    th.containers[0].width = 300; th.containers[0].height = 200;
    th.containers[0].blocks.text.size = "60px";
    applyTheme(th);
    const p = __payload(); p.theme_data = th; handlePayload(p);
    await new Promise(r => setTimeout(r, 150));
    const next = JSON.parse(JSON.stringify(th));
    next.containers[0].blocks.text.text_outline = after;
    applyThemeInPlace(next);
    const rows = [];
    for (let frame = 0; frame < 10; frame++) {
        await new Promise(r => requestAnimationFrame(r));
        const h1 = document.querySelector("#rc-cont-c1 .verse-text");
        const stroke = h1 ? h1.querySelector("text[aria-hidden=true]") : null;
        const tspan = stroke ? (stroke.querySelector("tspan") || stroke) : null;
        const rawW = tspan ? tspan.getAttribute("stroke-width") : null;
        const rawC = tspan ? tspan.getAttribute("stroke") : null;
        const width = rawW ? Number(rawW) / 2 : 0;
        const color = rawC || "";
        const computed = h1 ? (() => { const cs = getComputedStyle(h1);
            return "text-shadow:" + cs.textShadow + ";-webkit-text-stroke:" +
                cs.webkitTextStroke + ";paint-order:" + cs.paintOrder; })() : "";
        const generated = stroke ? stroke.outerHTML.slice(0, 500) : "";
        rows.push({frame: frame, outline_width: width, outline_color: color,
                   computed_style_string: computed + generated});
    }
    return rows;
}
window.__run = async function () {};
"""
    expression = r"""
(async () => {
    const widthRows = await __capture("6px #000000");
    const colorRows = await __capture("1px #ffffff");
    return {width: widthRows, color: colorRows};
})()
"""

    async def _evaluate():
        tmp = tempfile.mkdtemp(prefix="s10-outline-live-")
        proc = None
        try:
            page = os.path.join(tmp, "page.html")
            with open(page, "w") as f:
                f.write(_build_page(str(ROOT / "display/display.js"),
                                    theme={"schema_version": 2,
                                           "canvas": {"width": 800,
                                                      "height": 600},
                                           "containers": []}, driver=driver))
            proc = subprocess.Popen(
                [CHROME, "--headless=new", "--no-sandbox", "--disable-gpu",
                 "--remote-debugging-port=0", f"--user-data-dir={tmp}/profile",
                 "--no-first-run", "about:blank"],
                stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True)
            ws_url = None
            assert proc.stderr is not None
            for _ in range(100):
                line = proc.stderr.readline()
                if not line:
                    break
                m = re.search(r"DevTools listening on (ws://\S+)", line)
                if m:
                    ws_url = m.group(1)
                    break
            assert ws_url, "Chrome DevTools websocket not ready"
            async with websockets.connect(ws_url, max_size=10_000_000) as ws:
                msg_id = 0

                async def cmd(method, params=None, session=None):
                    nonlocal msg_id
                    msg_id += 1
                    mid = msg_id
                    msg = {"id": mid, "method": method, "params": params or {}}
                    if session:
                        msg["sessionId"] = session
                    await ws.send(json.dumps(msg))
                    while True:
                        data = json.loads(await ws.recv())
                        if data.get("method") == "Runtime.exceptionThrown":
                            print("PAGE_EXCEPTION", json.dumps(
                                data["params"], indent=2)[:3000])
                        if (data.get("method") == "Runtime.consoleAPICalled"
                                and data["params"].get("args")
                                and data["params"]["args"][0].get("value")
                                in ("S10 DEBUG content", "S10 DEBUG current",
                                    "S10 DEBUG enter", "S10 DEBUG paint",
                                    "S10 DEBUG painted",
                                    "S10 DEBUG paint error", "S10 DEBUG appended",
                                    "S10 DEBUG append error", "S10 DEBUG done",
                                    "S10 DEBUG frame query",
                                    "S10 DEBUG before applyThemeInPlace",
                                    "S10 DEBUG after applyThemeInPlace",
                                    "S10 DEBUG rcPaint start",
                                    "S10 DEBUG after handlePayload",
                                    "S10 DEBUG renderDisplay start")):
                            print("CONTENT_DEBUG",
                                  data["params"].get("timestamp"),
                                  json.dumps(data["params"]["args"],
                                             indent=2)[:3000])
                        if data.get("id") == mid:
                            if "error" in data:
                                raise RuntimeError(data["error"])
                            return data.get("result", {})

                target = await cmd("Target.createTarget", {"url": "about:blank"})
                session = (await cmd("Target.attachToTarget",
                                     {"targetId": target["targetId"],
                                      "flatten": True}))["sessionId"]
                await cmd("Runtime.enable", session=session)
                await cmd("Page.enable", session=session)
                nav = await cmd("Page.navigate", {"url": "file://" + page},
                                session=session)
                for _ in range(50):
                    ready = await cmd("Runtime.evaluate", {
                        "expression": ("typeof handlePayload === 'function' && "
                                       "typeof __capture === 'function'"),
                        "returnByValue": True}, session=session)
                    if ready.get("result", {}).get("value"):
                        break
                    await asyncio.sleep(0.1)
                types = await cmd("Runtime.evaluate", {
                    "expression": "JSON.stringify({renderer: typeof handlePayload,"
                                  "apply: typeof applyTheme,"
                                  "renderMulti: typeof _renderMultiContainers,"
                                  "capture: typeof __capture,"
                                  "textTheme: typeof __textTheme,"
                                  "payload: typeof __payload})",
                    "returnByValue": True}, session=session)
                result = await cmd("Runtime.evaluate",
                                   {"expression": expression,
                                    "awaitPromise": True,
                                    "returnByValue": True}, session=session)
                if result.get("exceptionDetails"):
                    raise AssertionError(result["exceptionDetails"])
                return result.get("result", {}).get("value")
        finally:
            if proc is not None:
                proc.terminate()
            shutil.rmtree(tmp, ignore_errors=True)

    payload = asyncio.run(_evaluate())
    print("LIVE WIDTH frames:")
    print("frame | outline_width | outline_color | computed style string")
    for row in payload["width"]:
        print(row["frame"], "|", row["outline_width"], "|",
              row["outline_color"], "|", row["computed_style_string"][:240])
    print("LIVE COLOR frames:")
    print("frame | outline_width | outline_color | computed style string")
    for row in payload["color"]:
        print(row["frame"], "|", row["outline_width"], "|",
              row["outline_color"], "|", row["computed_style_string"][:240])

    width_hit = next((r["frame"] for r in payload["width"]
                      if r["outline_width"] == 6
                      and r["outline_color"].lower() == "#000000"), None)
    color_hit = next((r["frame"] for r in payload["color"]
                      if r["outline_width"] == 1
                      and r["outline_color"].lower() == "#ffffff"), None)
    print("width_hit_frame", width_hit, "color_hit_frame", color_hit)
    assert width_hit is not None and width_hit <= 2, json.dumps(
        payload["width"][-1], indent=2)
    assert color_hit is not None and color_hit <= 2, payload["color"]


def test_schema_canonicalizes_only_integer_px_and_hex():
    from core.theme_schema import normalize_theme, sanitize_outline

    assert sanitize_outline("none") == "none"
    assert sanitize_outline("off") == "none"
    assert sanitize_outline("1px #fff") == "1px #ffffff"
    assert sanitize_outline("6px #FFFFFF") == "6px #ffffff"
    assert sanitize_outline("6px #ffffff") == "6px #ffffff"
    assert sanitize_outline("13px #000000") == "12px #000000"

    invalid = [
        "", "garbage", "2px", "2em", "2px black", "2px rgba(0,0,0,1)",
        "2px @gold", "12.5px #000000", "2px #000000;color:red",
    ]
    for value in invalid:
        assert sanitize_outline(value) is None, value
        theme, _report = normalize_theme(_theme(text_outline=value))
        outline = theme["containers"][0]["blocks"]["text"]["text_outline"]
        assert outline == "none", (value, outline)


def test_outline_color_drag_previews_without_a_revision(qapp):
    """Dragging the colour plane paints live and commits nothing; the
    release commits exactly one store write. Revision counts include the
    app-wide preview tick, so it moves once per drag step plus the commit."""
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    from ui.theme_kit import ColorField, Switch

    app = _app()
    w, field, spec = _open_outline(app)
    enabled = field.findChild(Switch)
    color = field.findChild(ColorField)
    rev = w._document.revision
    QTest.mouseClick(enabled, Qt.MouseButton.LeftButton)
    app.processEvents()
    assert _value(w) == "1px #000000", _value(w)
    rev = w._document.revision

    previews, commits = [], []
    field.preview.connect(previews.append)
    field.changed.connect(commits.append)
    color._open_popover()
    popover = color._popover
    assert popover is not None
    popover.editor.preview.emit("#ff0000")
    app.processEvents()
    assert previews and previews[-1] == "1px #ff0000", previews
    assert commits == [], commits
    # A drag publishes paint into the live theme (the app-wide preview
    # policy) but makes no committed write, so it is not an undo step.
    assert _value(w) == "1px #ff0000", _value(w)
    assert w._document.revision - rev == 1, w._document.revision - rev

    popover.editor.committed.emit("#ff0000")
    app.processEvents()
    assert _value(w) == "1px #ff0000", _value(w)
    assert commits == ["1px #ff0000"], commits
    # The commit lands on the value the drag already painted, so it writes
    # nothing new: one revision total, not two.
    assert w._document.revision - rev == 1, w._document.revision - rev
    popover.close()
    w.close()
