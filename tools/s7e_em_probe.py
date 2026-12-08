#!/usr/bin/env python3
"""S7e: measure the renderer's px-per-em reference for every em field.

Builds a real display page with one em-valued field at a time, applies the
theme through the shipped `display/display.js`, and reads computed styles.
Prints one row per field: authored em value, computed px, and the reference
(computed px / authored em). The panel converter uses the same references so
switching px -> em preserves the rendered size.

`python tools/s7e_em_probe.py`
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from tests.test_theme_v2_animation_runtime import _build_page  # noqa: E402
from tests.harness.webengine import run_chrome  # noqa: E402

DRIVER = r"""
window.__run = async function () {
    applyTheme(window.__theme);
    handlePayload({action: "display", kind: "scripture", text: "X",
                   reference: "R", translation: "T",
                   theme_data: window.__theme}, true);
    await new Promise(r => setTimeout(r, 250));
    const out = {};
    const q = id => document.getElementById(id);
    const cs = el => el ? getComputedStyle(el) : null;
    const text = q("rc-cont-c1") &&
        q("rc-cont-c1").querySelector('[data-rc-content="verse"]');
    const reference = q("rc-cont-c2") &&
        q("rc-cont-c2").querySelector('[data-rc-content="reference"]');
    const translation = q("rc-cont-c3") &&
        q("rc-cont-c3").querySelector('[data-rc-content="translation"]');
    const cont = q("rc-cont-c1");
    const s = cs(text), r = cs(reference), t = cs(translation), c = cs(cont);
    out.size = {target: "verse text", own: s && parseFloat(s.fontSize),
                parent: (text && text.parentElement) ?
                    parseFloat(cs(text.parentElement).fontSize) : null};
    out.letter_spacing = {target: "verse text",
                          own: s && parseFloat(s.letterSpacing),
                          font: s && parseFloat(s.fontSize)};
    out.word_spacing = {target: "verse text",
                        own: s && parseFloat(s.wordSpacing),
                        font: s && parseFloat(s.fontSize)};
    out.margin_left = {target: "verse text",
                       own: s && parseFloat(s.marginLeft),
                       font: s && parseFloat(s.fontSize)};
    out.margin_right = {target: "reference text",
                        own: r && parseFloat(r.marginRight),
                        font: r && parseFloat(r.fontSize)};
    out.padding_left = {target: "rc-cont-c1 body",
                        own: c && parseFloat(c.paddingLeft),
                        font: c && parseFloat(c.fontSize)};
    out.translation_margin_left = {
        target: "translation text", own: t && parseFloat(t.marginLeft),
        font: t && parseFloat(t.fontSize)};
    const tag = document.createElement("script");
    tag.type = "text/plain"; tag.setAttribute("data-rc", "log");
    tag.textContent = JSON.stringify(out);
    document.body.appendChild(tag);
};
"""


def container(cid: str, kind: str, y: int, *, size: str = "40px") -> dict:
    return {
        "id": cid, "label": cid, "type": kind, "visible": True, "layer": 0,
        "position": {"mode": "canvas", "anchor": "top_left",
                     "canvas": {"x": 0, "y": y}},
        "width": 600, "height": 140,
        "blocks": {"text": {"size": size, "min_size": "20px",
                            "color": "#ffffff", "font_family": "sans-serif",
                            "autosize": True, "text_shadow": "none",
                            "text_outline": "none"},
                   "body": {"padding": "0px", "gap": "0px"}},
    }


def theme_for(field: str, value: str) -> dict:
    theme = {
        "schema_version": 2, "kind": "scripture", "name": "em-probe",
        "canvas": {"width": 800, "height": 600}, "groups": {},
        "containers": [container("c1", "verse", 0),
                       container("c2", "reference", 160, size="20px"),
                       container("c3", "translation", 300, size="16px")],
    }
    c1 = theme["containers"][0]["blocks"]
    c1["body"]["padding"] = "0px"
    if field in ("size", "letter_spacing", "word_spacing"):
        c1["text"][field] = value
    if field == "size":
        c1["text"]["autosize"] = True
    if field in ("letter_spacing", "word_spacing"):
        c1["text"]["autosize"] = False
    if field == "padding_left":
        c1["body"]["padding_left"] = value
    if field == "translation_margin_left":
        theme["containers"][2]["blocks"]["text"]["margin_left"] = value
    return theme


def measure(field: str, value: str) -> dict:
    page = _build_page(str(ROOT / "display/display.js"),
                       theme=theme_for(field, value), driver=DRIVER)
    out = run_chrome(page, window_size=(800, 743), budget_ms=12000,
                     timeout=120)
    found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                       out, re.S)
    if not found:
        raise AssertionError(f"no renderer log for {field}: {out[:500]}")
    return json.loads(found[-1])[field]


def main() -> int:
    fields = (
        ("size", "2em"),
        ("letter_spacing", "1em"),
        ("word_spacing", "1em"),
        ("translation_margin_left", "1em"),
        ("padding_left", "1em"),
    )
    print(f"{'field':>25} {'authored':>9} {'own px':>8} {'ref px':>8}")
    for field, value in fields:
        row = measure(field, value)
        own = row.get("own")
        ref = (own / float(value[:-2])) if own is not None else None
        print(f"{field:>25} {value:>9} {str(own):>8} {str(ref):>8}")
        print(f"    detail {json.dumps(row)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
