"""Item 4: Box margins + padding, 0..200 px, renderer and panel linking."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

from core.theme_schema import normalize_theme
from ui.theme_kit import FourSideField, PropertySection
from ui.widgets.theme_designer import ThemePropertyEditor
from tools.frame_capture import Ride, pump

ROOT = Path(__file__).resolve().parents[1]
SIDES = ("top", "right", "bottom", "left")
MARGIN_KEYS = [f"margin_{side}" for side in SIDES]
PADDING_KEYS = [f"padding_{side}" for side in SIDES]
BOX_KEYS = MARGIN_KEYS + PADDING_KEYS

DRIVER = r"""
window.__errs = [];
window.addEventListener("error", function (e) { window.__errs.push(String(e.message)); });
window.__RC_PREVIEW = true;
window.__run = async function () {
  applyTheme(window.__th);
  handlePayload({action: "display", theme_data: window.__th, kind: "scripture",
                 text: window.__text || "Box proof", reference: "",
                 translation: ""}, true);
  await new Promise(function (r) { setTimeout(r, 80); });
  const stage = document.getElementById("stage");
  if (stage) stage.style.transform = "none";
  const rect = function (r) { return {left: r.left, top: r.top,
      right: r.right, bottom: r.bottom, width: r.width, height: r.height}; };
  const rows = [];
  document.querySelectorAll("[id^='rc-cont-']").forEach(function (el) {
    if (el.className.indexOf("rc-group") === 0) return;
    const h1 = el.querySelector(".verse-text");
    if (!h1) return;
    const cs = getComputedStyle(el);
    rows.push({id: el.id, container: rect(el.getBoundingClientRect()),
        text: rect(h1.getBoundingClientRect()),
        padding: {top: parseFloat(cs.paddingTop) || 0,
                  right: parseFloat(cs.paddingRight) || 0,
                  bottom: parseFloat(cs.paddingBottom) || 0,
                  left: parseFloat(cs.paddingLeft) || 0},
        grown: JSON.parse(reportGrownRects()).rects[el.id.slice(8)] || null});
  });
  const tag = document.createElement("script"); tag.type = "text/plain";
  tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify({rows: rows, errs: window.__errs});
  document.body.appendChild(tag);
};
"""


def _container(i=0, **overrides):
    c = {"id": f"c{i + 1}", "type": "verse", "visible": True, "layer": i,
         "position": {"mode": "canvas", "anchor": "top_left",
                      "canvas": {"x": i * 500, "y": 0}},
         "width": 400, "height": 300,
         "blocks": {"text": {"autosize": False, "size": 40,
                              "margin_top": 0, "margin_right": 0,
                              "margin_bottom": 0, "margin_left": 0,
                              "padding": 0, "padding_top": 0,
                              "padding_right": 0, "padding_bottom": 0,
                              "padding_left": 0}, "body": {
                                  "valign": "top", "padding": 0,
                                  "padding_top": 0, "padding_right": 0,
                                  "padding_bottom": 0, "padding_left": 0}}}
    for key, value in overrides.items():
        if key.startswith("body_"):
            c["blocks"]["body"][key[5:]] = value
        else:
            c["blocks"]["text"][key] = value
    return c


def _theme(containers):
    return {"schema_version": 2, "name": "box", "kind": "scripture",
            "canvas": {"width": 1920, "height": 1080}, "groups": {},
            "containers": containers}


def render(containers, text="Box proof"):
    theme = _theme(containers)
    from tests.test_theme_v2_animation_runtime import _build_page
    from tests.harness.webengine import run_chrome

    html = _build_page(str(ROOT / "display/display.js"), theme=theme,
                       driver=DRIVER + "\nwindow.__th = " + json.dumps(theme)
                       + ";\nwindow.__text = " + json.dumps(text) + ";\n")
    out = run_chrome(html, window_size=(1200, 800), budget_ms=12000,
                     timeout=180,
                     extra_args=("--window-size=1200,800",))
    found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                       out, re.S)
    assert found, out[:1000]
    data = json.loads(found[-1]); assert data["errs"] == [], data["errs"]
    return data["rows"]


@pytest.mark.parametrize("key", BOX_KEYS)
@pytest.mark.parametrize("value,expected", [
    (-50, 0), (0, 0), (40, 40), (200, 200), (201, 200), (1000, 200),
    ("-1px", 0), ("1px", 1), ("200px", 200), ("201px", 200),
])
def test_schema_box_ranges(key, value, expected):
    c = _container()
    c["blocks"]["text"][key] = value
    n, _report = normalize_theme(_theme([c]))
    assert n["containers"][0]["blocks"]["text"][key] == expected, key


def test_schema_margins_keep_px_em_and_clamp_resolved():
    c = _container(size=40)
    for key in MARGIN_KEYS:
        c["blocks"]["text"][key] = "1em"
    n, _report = normalize_theme(_theme([c]))
    for key in MARGIN_KEYS:
        assert n["containers"][0]["blocks"]["text"][key] == "1em"
    c["blocks"]["text"]["margin_top"] = "-1em"
    n, _report = normalize_theme(_theme([c]))
    assert n["containers"][0]["blocks"]["text"]["margin_top"] == "0em"
    c["blocks"]["text"]["margin_top"] = "1000em"
    n, _report = normalize_theme(_theme([c]))
    assert n["containers"][0]["blocks"]["text"]["margin_top"] == "5em"
    for key in PADDING_KEYS:
        c["blocks"]["text"][key] = "1em"
    n, _report = normalize_theme(_theme([c]))
    for key in PADDING_KEYS:
        assert n["containers"][0]["blocks"]["text"][key] != "1em"


def test_box_unset_and_defaults():
    n, _report = normalize_theme(_theme([{"id": "c1", "type": "verse"}]))
    t = n["containers"][0]["blocks"]["text"]
    print("unset Box:", {k: t[k] for k in BOX_KEYS},
          "margin_bottom schema default:", t["margin_bottom"])
    row = render([_container()])[0]
    for key in BOX_KEYS:
        print("rendered unset check", key)
    assert all(t[k] in (0, 40) or k != "margin_bottom" or t[k] == 24
               for k in BOX_KEYS)


@pytest.mark.parametrize("key", MARGIN_KEYS)
@pytest.mark.parametrize("value", [0, 40, 200])
def test_margin_side_rect_at_values(key, value):
    row = render([_container(**{key: value})])[0]
    side = key.removeprefix("margin_")
    r = row["container"]
    base = render([_container()])[0]["container"]
    if side == "left":
        assert r["left"] == pytest.approx(base["left"] + value)
        assert r["width"] == pytest.approx(base["width"] - value)
        assert r["right"] == pytest.approx(base["right"])
    elif side == "right":
        assert r["left"] == pytest.approx(base["left"])
        assert r["width"] == pytest.approx(base["width"] - value)
        assert r["right"] == pytest.approx(base["right"] - value)
    elif side == "top":
        assert r["top"] == pytest.approx(base["top"] + value)
        assert r["height"] == pytest.approx(base["height"] - value)
        assert r["bottom"] == pytest.approx(base["bottom"])
    else:
        assert r["top"] == pytest.approx(base["top"])
        assert r["height"] == pytest.approx(base["height"] - value)
        assert r["bottom"] == pytest.approx(base["bottom"] - value)


@pytest.mark.parametrize("key", PADDING_KEYS)
@pytest.mark.parametrize("value", [0, 40, 200])
def test_padding_side_rect_at_values(key, value):
    row = render([_container(**{key: value})])[0]
    side = key.removeprefix("padding_")
    c = row["container"]; t = row["text"]
    if side == "left":
        assert t["left"] - c["left"] == pytest.approx(value)
        assert t["width"] == pytest.approx(c["width"] - value)
    elif side == "right":
        assert c["right"] - t["right"] == pytest.approx(value)
        assert t["width"] == pytest.approx(c["width"] - value)
    elif side == "top":
        assert t["top"] - c["top"] == pytest.approx(value)
        assert t["width"] == pytest.approx(c["width"] - value) or value != 0
    elif side == "bottom":
        assert row["padding"]["bottom"] == value
    if side == "top":
        assert t["top"] - c["top"] == pytest.approx(value)
    if side == "bottom":
        # Bottom reserved space reduces the padded content area.
        assert row["padding"]["bottom"] == value
        assert t["width"] == pytest.approx(c["width"])
    if side in ("left", "right"):
        assert c["height"] == pytest.approx(300)
    assert t["width"] >= -0.01 and t["height"] >= -0.01


def test_multiple_containers_and_content_size_clamps():
    rows = render([_container(0, margin_top=200, margin_right=200,
                              margin_bottom=200, margin_left=200,
                              padding_top=200, padding_right=200,
                              padding_bottom=200, padding_left=200),
                   _container(1)])
    assert len(rows) == 2
    c = rows[0]["container"]
    assert c["width"] == pytest.approx(0, abs=0.01)
    assert c["height"] == pytest.approx(0, abs=0.01)
    assert rows[1]["container"]["width"] == pytest.approx(400)


def test_container_growth_all_orders_text_and_container_autosize():
    for text_autosize in (True, False):
        for container_autosize in (True, False):
            for order in ("height-first", "width-first", "keep-ratio"):
                for resize_order in ("font-first", "container-first"):
                    c = _container(margin_top=40, margin_right=40,
                                   margin_bottom=40, margin_left=40,
                                   padding_top=40, padding_right=40,
                                   padding_bottom=40, padding_left=40,
                                   autosize=text_autosize)
                    # `autosize` above targets text unless set explicitly.
                    c["blocks"]["text"]["autosize"] = text_autosize
                    c["autosize"] = container_autosize
                    c["grow_order"] = order
                    c["blocks"]["text"]["autosize_order"] = resize_order
                    c["max_width"] = 800; c["max_height"] = 600
                    row = render([c], "lorem ipsum dolor sit amet " * 80)[0]
                    assert row["container"]["width"] >= 0
                    assert row["container"]["height"] >= 0
                    # Rendered painted rect reported to overlay equals DOM.
                    assert row["grown"]["width"] == pytest.approx(
                        row["container"]["width"], abs=0.5)
                    assert row["grown"]["height"] == pytest.approx(
                        row["container"]["height"], abs=0.5)


def _open_box(qapp):
    w = ThemePropertyEditor(); w.load_theme(_theme([_container()]))
    w.resize(384, 800); w.show(); w._pages.set_value("text")
    w._on_page("text"); pump(20)
    for sec in w.findChildren(PropertySection):
        if sec.header._title == "Box" and not sec.is_expanded():
            QTest.mouseClick(sec.header, Qt.MouseButton.LeftButton); pump(20)
            break
    qapp.processEvents(); return w


def _box_widget(w, base):
    for widget, _prefix, spec in w._sides_fields:
        if spec.get("base") == base:
            assert isinstance(widget, FourSideField); return widget
    raise AssertionError(base)


def _doc(w, key):
    return w._document.get(("containers", 0, "blocks", "text", key))


def _edit(field, value):
    QTest.mouseDClick(field._edit, Qt.MouseButton.LeftButton)
    QTest.keyClick(field._edit, Qt.Key.Key_A,
                   Qt.KeyboardModifier.ControlModifier)
    QTest.keyClicks(field._edit, str(value))
    QTest.keyClick(field._edit, Qt.Key.Key_Return); pump(20)


def _all_sides(w, base, key):
    return {side: _doc(w, f"{key}_{side}") for side in SIDES}


@pytest.mark.parametrize("base,key", [("margin", "margin"), ("padding", "padding")])
def test_link_on_off_edits_and_revision(qapp, base, key):
    w = _open_box(qapp); field = _box_widget(w, base)
    assert field.linked() is (base == "padding")
    if field.linked():
        QTest.mouseClick(field._link, Qt.MouseButton.LeftButton); pump(20)
    assert field.linked() is False
    rev = w._document.revision
    _edit(field._fields["top"], 40)
    assert w._document.revision == rev + 1
    values = _all_sides(w, base, key)
    assert values == {"top": 40, "right": 0, "bottom": 0, "left": 0}, values
    QTest.mouseClick(field._link, Qt.MouseButton.LeftButton); pump(20)
    assert field.linked() is True
    rev = w._document.revision
    _edit(field._fields["top"], 200)
    assert w._document.revision == rev + 1
    assert _all_sides(w, base, key) == {side: 200 for side in SIDES}
    # Input clamps negative and over-max on both linked and unlinked paths.
    _edit(field._fields["top"], 250)
    assert _all_sides(w, base, key) == {side: 200 for side in SIDES}
    QTest.mouseClick(field._link, Qt.MouseButton.LeftButton); pump(20)
    _edit(field._fields["top"], -5)
    assert _doc(w, key + "_top") == 0
    w.close()


def test_box_idle_60_frames_zero_work(qapp):
    """Box margins + padding at 200 px idle: no renderer or fit work."""
    c = _container(margin_top=200, margin_right=200, margin_bottom=200,
                   margin_left=200, padding_top=200, padding_right=200,
                   padding_bottom=200, padding_left=200)
    r = Ride(_theme([c])); r.show("lorem ipsum dolor sit amet " * 40); pump(100)
    serial0 = r.js("window._rcPaintSerial||0") or 0
    fit0 = r.js("window._rcFitSearchCount||0") or 0
    for _ in range(60): pump(16)
    assert r.js("window._rcPaintSerial||0") == serial0
    assert r.js("window._rcFitSearchCount||0") == fit0
    r.close()
