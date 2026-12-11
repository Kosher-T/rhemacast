"""Item 1: Bold + Italic style, Decoration None / Underline / Strikethrough."""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

from ui.theme_kit import ChipSelect, PropertySection
from ui.widgets.theme_designer import ThemePropertyEditor

ROOT = Path(__file__).resolve().parents[1]

DRIVER = r"""
window.__errs = [];
window.addEventListener("error", function (e) { window.__errs.push(String(e.message)); });
window.__RC_PREVIEW = true;
window.__run = async function () {
  applyTheme(window.__th);
  handlePayload({action: "display", theme_data: window.__th, kind: "scripture",
                 text: "Decoration proof", reference: "", translation: "",
                 slide_format: window.__slideFormat || null}, true);
  await new Promise(function (r) { setTimeout(r, 60); });
  const rows = [];
  document.querySelectorAll("[id^='rc-cont-'] .verse-text").forEach(function (h1) {
    const cs = getComputedStyle(h1);
    const rect = h1.getBoundingClientRect();
    rows.push({id: h1.parentElement.id, textDecorationLine: cs.textDecorationLine,
               textDecoration: cs.textDecoration, fontWeight: cs.fontWeight,
               fontStyle: cs.fontStyle, rect: {x: rect.x, y: rect.y,
               width: rect.width, height: rect.height}});
  });
  const tag = document.createElement("script"); tag.type = "text/plain";
  tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify({rows: rows, errs: window.__errs});
  document.body.appendChild(tag);
};
"""


def _theme(count=1):
    containers = []
    for i in range(count):
        containers.append({
            "id": f"c{i + 1}", "type": "verse", "visible": True, "layer": i,
            "position": {"mode": "canvas", "anchor": "top_left",
                         "canvas": {"x": i * 500, "y": 0}},
            "width": 400, "height": 300,
            "blocks": {"text": {"size": 40, "autosize": False,
                                "text_decoration": "none"}, "body": {}},
        })
    return {"schema_version": 2, "name": "decoration", "kind": "scripture",
            "canvas": {"width": 1920, "height": 1080}, "groups": {},
            "containers": containers}


def render(theme, slide_format=None):
    from tests.test_theme_v2_animation_runtime import _build_page
    from tests.harness.webengine import run_chrome

    driver = (DRIVER + "\nwindow.__th = " + json.dumps(theme)
              + ";\nwindow.__slideFormat = " + json.dumps(slide_format)
              + ";\n")
    html = _build_page(str(ROOT / "display/display.js"), theme=theme,
                       driver=driver)
    out = run_chrome(html, budget_ms=12000, timeout=180,
                     extra_args=("--window-size=1200,800",))
    found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                       out, re.S)
    assert found, out[:1000]
    data = json.loads(found[-1])
    assert data["errs"] == [], data["errs"]
    return data["rows"]


def _widget(w, leaf, kind=None):
    for widget, spec, path in w._bound_widgets:
        if tuple(path)[-1:] == (leaf,):
            if kind is None or spec.get("kind") == kind:
                return widget, spec
    raise AssertionError(f"no widget for {leaf}")


def _panel():
    w = ThemePropertyEditor()
    w.load_theme(_theme())
    w.show()
    w._pages.set_value("text")
    w._on_page("text")
    for sec in w.findChildren(PropertySection):
        if sec.header._title == "Text style" and not sec.is_expanded():
            QTest.mouseClick(sec.header, Qt.MouseButton.LeftButton)
    QApplication_process = getattr(w, "_app", None)
    if QApplication_process is not None:
        QApplication_process.processEvents()
    return w


def _process(qapp):
    qapp.processEvents()


def _click_value(chips, value):
    for chip in chips._chips:
        option = chip.option()
        if option.value == value or chip.text() == value:
            QTest.mouseClick(chip, Qt.MouseButton.LeftButton)
            return
    raise AssertionError(f"no chip for {value!r}; "
                         f"labels={[c.text() for c in chips._chips]}")


def test_style_keeps_bold_italic_and_drops_underline(qapp):
    w = _panel(); _process(qapp)
    style, _spec = _widget(w, "style_chips", "style_chips")
    assert isinstance(style, ChipSelect)
    labels = [chip.option().text for chip in style._chips]
    assert labels == ["Bold", "Italic"], labels
    assert "Underline" not in labels
    w.close()


def test_decoration_single_select_icon_chips(qapp):
    w = _panel(); _process(qapp)
    decoration, spec = _widget(w, "text_decoration")
    assert isinstance(decoration, ChipSelect), type(decoration)
    assert spec.get("kind") == "enum"
    assert spec.get("icons_only") is True
    values = [chip.option().value for chip in decoration._chips]
    labels = [chip.option().text for chip in decoration._chips]
    tooltips = [chip.property("_rc_kit_tooltip") for chip in decoration._chips]
    assert values == ["none", "underline", "line-through"], values
    assert labels == ["None", "Underline", "Strikethrough"], labels
    assert tooltips == labels
    assert [chip.accessibleName() for chip in decoration._chips] == labels
    w.close()


@pytest.mark.parametrize("value,expected", [
    ("none", "none"), ("underline", "underline"),
    ("line-through", "line-through"),
])
@pytest.mark.parametrize("count", [1, 3])
def test_decoration_chips_computed_dom_reload(value, expected, count):
    theme = _theme(count)
    for c in theme["containers"]:
        c["blocks"]["text"]["text_decoration"] = value
    rows = render(theme)
    assert len(rows) == count
    for row in rows:
        assert row["textDecorationLine"] == expected, row
    # Reload through schema normalization and renderer again.
    from core.theme_schema import normalize_theme
    normalized, _report = normalize_theme(theme)
    rows = render(normalized)
    assert len(rows) == count
    for row in rows:
        assert row["textDecorationLine"] == expected, row


@pytest.mark.parametrize("value", ["underline", "line-through"])
def test_decoration_chip_panel_writes_and_renders(value, qapp):
    w = _panel(); _process(qapp)
    chips, _spec = _widget(w, "text_decoration", None)
    _click_value(chips, value); _process(qapp)
    assert w._document.get(("containers", 0, "blocks", "text",
                            "text_decoration")) == value
    theme = w._document.snapshot(); w.close()
    rows = render(theme)
    assert len(rows) == 1
    assert rows[0]["textDecorationLine"] == value, rows[0]


def test_slide_format_decoration_overrides_still_work():
    cases = [
        ({"underline": True}, "underline"),
        ({"strike": True}, "line-through"),
        ({"underline": True, "strike": True}, "underline line-through"),
    ]
    for slide_format, expected in cases:
        row = render(_theme(), slide_format)[0]
        assert row["textDecorationLine"] == expected, (slide_format, row)
    theme = _theme()
    theme["containers"][0]["blocks"]["text"]["text_decoration"] = "underline"
    row = render(theme, {"underline": False})[0]
    assert row["textDecorationLine"] == "none", row
    theme["containers"][0]["blocks"]["text"]["text_decoration"] = "line-through"
    row = render(theme, {"strike": False})[0]
    assert row["textDecorationLine"] == "none", row
