"""Item 3: Align + Direction single-select SVG icon chips."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

from ui.theme_kit import ChipSelect, PropertySection
from ui.widgets.theme_designer import ThemePropertyEditor
from tools.frame_capture import pump

ROOT = Path(__file__).resolve().parents[1]

DRIVER = r"""
window.__errs = [];
window.addEventListener("error", function (e) { window.__errs.push(String(e.message)); });
window.__RC_PREVIEW = true;
window.__run = async function () {
  applyTheme(window.__th);
  handlePayload({action: "display", theme_data: window.__th, kind: "scripture",
                 text: "Align direction proof", reference: "", translation: ""}, true);
  await new Promise(function (r) { setTimeout(r, 60); });
  const h1 = document.querySelector("#rc-cont-c1 .verse-text");
  const cs = h1 ? getComputedStyle(h1) : null;
  const tag = document.createElement("script"); tag.type = "text/plain";
  tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify({style: cs ? {textAlign: cs.textAlign,
      direction: cs.direction} : null, errs: window.__errs});
  document.body.appendChild(tag);
};
"""


def _render(theme):
    from tests.test_theme_v2_animation_runtime import _build_page
    from tests.harness.webengine import run_chrome

    html = _build_page(str(ROOT / "display/display.js"), theme=theme,
                       driver=DRIVER + "\nwindow.__th = "
                       + json.dumps(theme) + ";\n")
    out = run_chrome(html, budget_ms=12000, timeout=180)
    found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                       out, re.S)
    assert found, out[:1000]
    data = json.loads(found[-1]); assert data["errs"] == [], data["errs"]
    return data["style"]


def _theme(align="left", direction="ltr"):
    return {"schema_version": 2, "kind": "scripture",
            "canvas": {"width": 1920, "height": 1080}, "groups": {},
            "containers": [{
                "id": "c1", "type": "verse", "visible": True, "layer": 0,
                "position": {"mode": "canvas", "anchor": "top_left",
                             "canvas": {"x": 0, "y": 0}},
                "width": 400, "height": 300,
                "blocks": {"text": {"text_align": align, "direction": direction,
                                    "autosize": False}, "body": {}},
            }]}


def _panel(qapp):
    w = ThemePropertyEditor()
    w.load_theme(_theme())
    w.resize(384, 800); w.show()
    w._pages.set_value("text"); w._on_page("text"); pump(20)
    for sec in w.findChildren(PropertySection):
        if sec.header._title == "Text style" and not sec.is_expanded():
            QTest.mouseClick(sec.header, Qt.MouseButton.LeftButton); pump(20)
            break
    qapp.processEvents(); return w


def _widget(w, leaf):
    for widget, _spec, path in w._bound_widgets:
        if tuple(path)[-1] == leaf:
            return widget
    raise AssertionError(leaf)


def _click(chips, value):
    for chip in chips._chips:
        if chip.option().value == value:
            QTest.mouseClick(chip, Qt.MouseButton.LeftButton); return
    raise AssertionError(value)


def test_align_direction_icon_chips(qapp):
    w = _panel(qapp)
    align = _widget(w, "text_align")
    direction = _widget(w, "direction")
    assert isinstance(align, ChipSelect) and isinstance(direction, ChipSelect)
    assert align._icons_only and direction._icons_only
    assert [c.option().value for c in align._chips] == [
        "left", "center", "right", "justify"]
    assert [c.option().text for c in align._chips] == [
        "Left", "Center", "Right", "Justify"]
    assert [c.option().value for c in direction._chips] == ["ltr", "rtl"]
    assert [c.option().text for c in direction._chips] == ["LTR", "RTL"]
    for chips in (align, direction):
        for chip in chips._chips:
            assert chip.accessibleName() == chip.option().text
            assert chip.property("_rc_kit_tooltip") == chip.option().text
            assert chip.option().icon is not None
            assert chip.option().icon.svg.lstrip().startswith("<svg")
            selected = [c for c in chips._chips if c.isChecked()]
            assert len(selected) == 1
        # Layout has no horizontal overflow at 384 px panel width.
        assert chips.width() <= w.width()
        for chip in chips._chips:
            assert chip.isVisible()
            assert chip.geometry().left() >= 0
            assert chip.geometry().right() <= chips.width()
    w.close()


@pytest.mark.parametrize("value,expected", [
    ("left", "left"), ("center", "center"), ("right", "right"),
    ("justify", "justify"),
])
def test_align_chip_computed_style(value, expected):
    assert _render(_theme(align="left"))["textAlign"] == "left"
    theme = _theme(align=value)
    assert _render(theme)["textAlign"] == expected


@pytest.mark.parametrize("value", ["ltr", "rtl"])
def test_direction_chip_computed_style(value):
    assert _render(_theme(direction="ltr"))["direction"] == "ltr"
    assert _render(_theme(direction=value))["direction"] == value


def test_align_direction_panel_chips_write_and_render(qapp):
    w = _panel(qapp)
    for value in ("left", "center", "right", "justify"):
        _click(_widget(w, "text_align"), value); pump(10)
        assert w._document.get(("containers", 0, "blocks", "text",
                                "text_align")) == value
    for value in ("ltr", "rtl"):
        _click(_widget(w, "direction"), value); pump(10)
        assert w._document.get(("containers", 0, "blocks", "text",
                                "direction")) == value
    theme = w._document.snapshot(); w.close()
    style = _render(theme)
    assert style == {"textAlign": "justify", "direction": "rtl"}
