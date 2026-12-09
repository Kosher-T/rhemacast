"""Phase 2 characterization of autosize behavior. Do not edit these tests.

Every test pins one inventory entry in docs/POLISH_autosize_interaction.md.
Chrome rows come from one harness run; panel rows use real QTest on a shown
window. Exact numbers were observed on this branch before any optimization.
"""
from __future__ import annotations

import json
import os
import re
import resource
import shutil
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.test_theme_v2_animation_runtime import _build_page  # noqa: E402
from tests.harness.webengine import run_chrome  # noqa: E402
from ui.theme_kit import Switch  # noqa: E402
from ui.widgets.theme_designer import ThemePropertyEditor  # noqa: E402

WRAP = "lorem ipsum dolor sit amet consectetur "


def _text(n: int) -> str:
    return (WRAP * ((n // len(WRAP)) + 1))[:n]


def _theme(*, ca=True, ta=True, mh=300, maxw=600, order=None,
           grow_order=None, max_lines=None, nominal=60, minfont=20,
           omit_ca=False):
    c = {
        "id": "c1", "label": "c1", "type": "verse", "visible": True,
        "layer": 1, "position": {"mode": "canvas", "anchor": "top_left",
                                 "canvas": {"x": 0, "y": 0}},
        "width": 600, "height": 150, "max_width": maxw,
        "max_height": mh,
        "blocks": {"text": {"size": f"{nominal}px", "min_size": f"{minfont}px",
                            "autosize": ta, "font_family": "sans-serif",
                            "line_height": 1.2, "color": "#111111"},
                   "body": {}},
    }
    if not omit_ca:
        c["autosize"] = ca
    if grow_order is not None:
        c["grow_order"] = grow_order
    if order is not None:
        c["blocks"]["text"]["autosize_order"] = order
    if max_lines is not None:
        c["blocks"]["text"]["max_lines"] = max_lines
    c2 = {"id": "c2", "label": "c2", "type": "reference", "visible": True,
          "layer": 0, "position": {"mode": "canvas", "anchor": "bottom_left",
          "canvas": {"x": 0, "y": 0}},
          "width": 300, "height": 60, "blocks": {"reference": {"size": "20px"}}}
    return {"schema_version": 2, "name": "char", "kind": "scripture",
            "canvas": {"width": 800, "height": 600}, "groups": {},
            "containers": [c, c2]}


DRIVER = r"""
window.__errs = [];
window.addEventListener("error", function (e) { window.__errs.push(String(e.message)); });
window.__RC_PREVIEW = true;
window.__run = async function () {
  const out = [];
  for (const frame of window.__frames) {
    applyTheme(frame.theme);
    const before = JSON.stringify(frame.theme);
    const payload = {action: "display", theme_data: frame.theme,
                     kind: "scripture", text: frame.text,
                     reference: "John 11:35", translation: ""};
    window._rcFitSearchCount = 0;
    handlePayload(payload, true);
    const first = window._rcFitSearchCount;
    if (frame.probe_cache) handlePayload(payload, true);
    const second = window._rcFitSearchCount;
    await new Promise(function (r) { setTimeout(r, 60); });
    const el = document.getElementById("rc-cont-c1");
    const h1 = el && el.querySelector(".verse-text");
    out.push({tag: frame.tag,
              font: h1 ? parseFloat(getComputedStyle(h1).fontSize) : null,
              height: el ? el.clientHeight : null,
              width: el ? el.offsetWidth : null,
              mutated: JSON.stringify(frame.theme) !== before,
              cacheFirst: first, cacheSecond: second});
  }
  const tag = document.createElement("script"); tag.type = "text/plain";
  tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify({rows: out, errs: window.__errs});
  document.body.appendChild(tag);
};
"""


def _frames():
    out = []

    def add(tag, kw, n=400, **extra):
        d = {"tag": tag, "theme": _theme(**kw), "text": _text(n)}
        d.update(extra)
        out.append(d)

    # Inventory 1, 7, KOSHER DECIDES 1.
    for ca in (True, False, None):
        for ta in (True, False):
            kw = dict(ca=ca, ta=ta)
            if ca is None:
                kw.pop("ca")
                kw["omit_ca"] = True
            add(f"sw-ca={ca},ta={ta},len=10", kw, 10)
            add(f"sw-ca={ca},ta={ta},len=400", kw, 400)
    # Inventory 3.
    for order in ("font-first", "container-first"):
        for n in (200, 400):
            add(f"order-{order}-{n}", dict(order=order), n)
    # Inventory 4 and 8.
    add("maxlines-400", dict(max_lines=2), 400)
    add("keepratio-400", dict(grow_order="keep-ratio"), 400)
    # Inventory 10 and 12/14.
    add("cache-400", {}, 400, probe_cache=True)
    return out


@pytest.fixture(scope="module")
def chrome_rows():
    frames = _frames()
    driver = DRIVER + "\nwindow.__frames = " + json.dumps(frames) + ";\n"
    page = _build_page(str(ROOT / "display/display.js"),
                       theme=frames[0]["theme"], driver=driver)
    tmp = Path(tempfile.mkdtemp(prefix="char-autosize-"))
    try:
        out = run_chrome(page, window_size=(800, 743), budget_ms=15000,
                         timeout=180, dump=True,
                         extra_args=["--window-size=800,743", "--dump-dom"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                       out, re.S)
    assert found, "renderer produced no log"
    data = json.loads(found[-1])
    assert data["errs"] == [], data["errs"]
    print("PEAK RSS KiB self:", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
          "children:", resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
    return {r["tag"]: r for r in data["rows"]}


# ───────────────────────────── Chrome rows ─────────────────────────────
def test_char_font_autosize_off_keeps_nominal_font(chrome_rows):
    """Pins inventory 1 and 7: font autosize off keeps the font at nominal."""
    for ca in (True, False, None):
        for n in (10, 400):
            row = chrome_rows[f"sw-ca={ca},ta=False,len={n}"]
            assert row["font"] == pytest.approx(60), row


def test_char_container_growth_is_independent(chrome_rows):
    """Pins inventory 7 and KOSHER DECIDES 1: box grows with text autosize off."""
    on = chrome_rows["sw-ca=True,ta=False,len=400"]
    off = chrome_rows["sw-ca=False,ta=False,len=400"]
    absent = chrome_rows["sw-ca=None,ta=False,len=400"]
    assert (on["font"], on["height"]) == (60, 300), on
    assert (off["font"], off["height"]) == (60, 150), off
    assert (absent["font"], absent["height"]) == (60, 150), absent


def test_char_font_only_shrinks_when_container_autosize_off(chrome_rows):
    """Pins inventory 1: font shrink needs text autosize on, not container on."""
    only_font = chrome_rows["sw-ca=False,ta=True,len=400"]
    both = chrome_rows["sw-ca=True,ta=True,len=400"]
    assert (only_font["font"], only_font["height"]) == (20, 150), only_font
    assert (both["font"], both["height"]) == (20, 168), both


def test_char_resize_order_exact_numbers(chrome_rows):
    """Pins inventory 3: font-first shrinks first; container-first grows first."""
    ff200 = chrome_rows["order-font-first-200"]
    ff400 = chrome_rows["order-font-first-400"]
    cf200 = chrome_rows["order-container-first-200"]
    cf400 = chrome_rows["order-container-first-400"]
    assert (ff200["font"], ff200["height"]) == (25, 150), ff200
    assert (ff400["font"], ff400["height"]) == (20, 168), ff400
    assert (cf200["font"], cf200["height"]) == (35, 300), cf200
    assert (cf400["font"], cf400["height"]) == (25, 300), cf400


def test_char_max_lines_and_keep_ratio_limits(chrome_rows):
    """Pins inventory 4 and 8: max_lines blocks growth; keep-ratio cannot grow."""
    ml = chrome_rows["maxlines-400"]
    kr = chrome_rows["keepratio-400"]
    assert (ml["font"], ml["height"]) == (60, 150), ml
    assert (kr["font"], kr["height"]) == (20, 150), kr


def test_char_growth_never_mutates_theme(chrome_rows):
    """Pins inventory 10: growth changes only painted rects, never the theme."""
    for r in chrome_rows.values():
        assert r["mutated"] is False, r


def test_char_fit_cache_does_no_repeat_work(chrome_rows):
    """Pins inventory 12 and 14: cached fit avoids a second bounded search."""
    row = chrome_rows["cache-400"]
    assert row["cacheFirst"] > 0, row
    assert row["cacheSecond"] == row["cacheFirst"], row


# ───────────────────────────── Panel rows ─────────────────────────────
def _panel(qapp, autosize=False):
    theme = {
        "schema_version": 2, "kind": "scripture",
        "canvas": {"width": 1920, "height": 1080}, "groups": {},
        "containers": [{
            "id": "c1", "type": "verse", "visible": True, "layer": 0,
            "position": {"mode": "canvas", "anchor": "top_left",
                         "canvas": {"x": 0, "y": 0}},
            "width": 400, "height": 300,
            "blocks": {"text": {"autosize": autosize, "size": 40,
                                "min_size": 40}, "body": {}},
        }],
    }
    w = ThemePropertyEditor()
    w.load_theme(theme)
    w.show()
    w._pages.set_value("text")
    w._on_page("text")
    qapp.processEvents()
    return w


def _bound(w, leaf):
    for widget, _spec, path in w._bound_widgets:
        if len(path) >= 3 and path[-1] == leaf:
            return widget
    return None


def _value(w, leaf):
    return w._document.get(("containers", 0, "blocks", "text", leaf))


def test_char_panel_autosize_off_ignores_min_size(qapp):
    """Pins inventory 2 and 6: with autosize off, size edits are not clamped."""
    w = _panel(qapp, False)
    _bound(w, "size").set_value(8, emit=True)
    qapp.processEvents()
    assert _value(w, "size") == 8
    assert _value(w, "min_size") == 40
    w.close()


def test_char_panel_switch_on_captures_size_in_one_revision(qapp):
    """Pins inventory 5: switch-on writes autosize and min_size in one revision."""
    w = _panel(qapp, False)
    _bound(w, "size").set_value(8, emit=True)
    qapp.processEvents()
    switch = _bound(w, "autosize")
    assert isinstance(switch, Switch)
    rev = w._document.revision
    QTest.mouseClick(switch, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    assert w._document.revision - rev == 1
    assert _value(w, "autosize") is True
    assert _value(w, "min_size") == 8
    w.close()


def test_char_panel_clamp_only_while_on(qapp):
    """Pins inventory 6: the size floor applies only while autosize is on."""
    w = _panel(qapp, True)
    assert _value(w, "min_size") == 40
    _bound(w, "size").set_value(5, emit=True)
    qapp.processEvents()
    assert _value(w, "size") == 40
    w.close()


def test_char_panel_rows_hidden_when_text_autosize_off(qapp):
    """Pins inventory 13: subparameter rows are hidden when the switch is off."""
    w = _panel(qapp, False)
    w._pages.set_value("text")
    w._on_page("text")
    qapp.processEvents()
    for leaf in ("min_size", "autosize_order"):
        row = w._bound_rows.get(("containers", 0, "blocks", "text", leaf))
        assert row is None or not row.isVisible(), leaf
    _bound(w, "autosize").set_value(True, emit=True)
    qapp.processEvents()
    for leaf in ("min_size", "autosize_order"):
        row = w._bound_rows.get(("containers", 0, "blocks", "text", leaf))
        assert row is not None and row.isVisible(), leaf
    w.close()


def test_char_schema_defaults_and_clamp():
    """Pins inventory 1 and 6: schema defaults and autosize-only clamp."""
    from core.theme_schema import normalize_theme

    def norm(autosize):
        t = _theme(ca=False, ta=autosize)
        b = t["containers"][0]["blocks"]["text"]
        b.update({"size": 8, "min_size": 40})
        n, _r = normalize_theme(t)
        return n["containers"][0]["blocks"]["text"]

    assert norm(False)["size"] == 8
    assert norm(True)["size"] == 40
    assert norm(True)["autosize"] is True
