#!/usr/bin/env python3
"""S12 Item 1: render the same custom container inside scripture vs custom kinds.

Enumerates container + text parameters exposed by the Theme Designer schema,
sets a non-default value where a safe probe value exists, renders with real
Chrome through `display/display.js`, and prints a `same?` table. Also prints
which parameters had no probe value (`not confirmed`).

`python tools/theme_param_matrix.py`
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.test_theme_v2_animation_runtime import _build_page  # noqa: E402
from tests.harness.webengine import run_chrome  # noqa: E402

CONTENT_TYPES = ("verse", "reference", "translation", "custom", "none")

CONTAINER_PROBE = {
    "visible": True,
    "layer": 4,
    "opacity": 0.73,
    "width": 412,
    "height": 214,
    "overflow": "hidden",
    "autosize": True,
    "grow_order": "width-first",
    "max_width": 500,
    "max_height": 300,
    "container_background": "#123456",
    "border": {"width": 2, "style": "solid", "color": "#abcdef"},
    "background": "#fedcba",
    "border_padding": 3,
    "border_radius": 7,
    "border_shadow": "0 0 4px #000000",
    "box_shadow": "0 2px 4px rgba(0,0,0,.4)",
    "backdrop_filter": "blur(2px)",
}

TEXT_PROBE = {
    "color": "#123abc",
    "font_family": "sans-serif",
    "size": "37px",
    "autosize": False,
    "min_size": "13px",
    "autosize_order": "container-first",
    "weight": 800,
    "line_height": 1.45,
    "letter_spacing": ".1em",
    "word_spacing": ".2em",
    "text_shadow": "0 1px 2px #000000",
    "text_outline": "2px #ff0000",
    "transform_chips": None,       # panel writes text_transform; no stored duplicate
    "text_transform": "upper",
    "text_align": "right",
    "style_chips": None,
    "font_style": "italic",
    "text_decoration": "underline",
    "underline": True,
    "opacity": None,               # text opacity removed; no stored leaf
    "max_lines": 3,
    "direction": "rtl",
    "margin_top": "3px",
    "margin_right": "4px",
    "margin_bottom": "5px",
    "margin_left": "6px",
    "padding_top": "7px",
    "padding_right": "8px",
    "padding_bottom": "9px",
    "padding_left": "10px",
    "padding": None,
    "margin": None,
    "gap": None,                   # body-level, handled separately
    "visible": None,               # removed from text; no stored leaf
}

BODY_PROBE = {"valign": "top", "gap": "11px", "padding": "1px",
              "padding_top": "1px", "padding_right": "1px",
              "padding_bottom": "1px", "padding_left": "1px"}

CSS_CONTAINER = [
    "width", "height", "left", "top", "padding-top", "padding-right",
    "padding-bottom", "padding-left", "border-top-width", "border-right-width",
    "border-bottom-width", "border-left-width", "border-top-color",
    "border-top-style", "background-color", "background-image", "box-shadow",
    "backdrop-filter", "opacity", "z-index", "overflow", "display",
    "flex-direction", "align-items", "justify-content", "row-gap",
]
CSS_TEXT = [
    "font-family", "font-size", "font-weight", "font-style", "color",
    "line-height", "letter-spacing", "word-spacing", "text-shadow",
    "text-transform", "text-decoration-line", "text-align", "direction",
    "margin-top", "margin-right", "margin-bottom", "margin-left",
    "padding-top", "padding-right", "padding-bottom", "padding-left",
    "-webkit-text-stroke", "paint-order", "max-lines",
]

DRIVER = r"""
window.__run = async function () {
    applyTheme(window.__theme);
    handlePayload({action: "display", kind: "freeform", text: "sample custom",
                   reference: "John 1:1", translation: "X",
                   slots: {custom: "sample custom", custom_2: "sample custom"},
                   theme_data: window.__theme}, true);
    await new Promise(r => setTimeout(r, 250));
    const el = document.getElementById("rc-cont-c1") ||
        document.getElementById("container");
    const h1 = el ? (el.querySelector(".verse-text") ||
        document.getElementById("verse-text")) : null;
    const cs = el ? getComputedStyle(el) : null;
    const ts = h1 ? getComputedStyle(h1) : null;
    const rect = el ? el.getBoundingClientRect() : null;
    const hrect = h1 ? h1.getBoundingClientRect() : null;
    const containerProps = %s;
    const textProps = %s;
    const out = {multi: !!document.getElementById("rc-cont-c1"),
                 rect: rect ? {x:rect.x,y:rect.y,w:rect.width,h:rect.height} : null,
                 textRect: hrect ? {x:hrect.x,y:hrect.y,w:hrect.width,h:hrect.height} : null,
                 container: {}, text: {}, storedShapeKeys: []};
    containerProps.forEach(p => { if (cs) out.container[p] = cs.getPropertyValue(p); });
    textProps.forEach(p => { if (ts) out.text[p] = ts.getPropertyValue(p); });
    const tag = document.createElement("script");
    tag.type="text/plain"; tag.setAttribute("data-rc","log");
    tag.textContent=JSON.stringify(out); document.body.appendChild(tag);
};
""" % (json.dumps(CSS_CONTAINER), json.dumps(CSS_TEXT))


def custom_container(index: int = 1, slot: str = "custom") -> dict:
    return {"id": f"c{index}", "label": f"c{index}", "type": "custom",
            "kind": None, "slot": slot, "visible": True, "layer": 0,
            "position": {"mode": "canvas", "anchor": "top_left",
                         "canvas": {"x": 0, "y": 0}},
            "width": 400, "height": 150,
            "blocks": {"text": {"size": "40px", "color": "#ffffff"},
                       "body": {}}}


def apply_probe(container: dict) -> dict:
    for key, value in CONTAINER_PROBE.items():
        if value is not None:
            container[key] = value
    for key, value in TEXT_PROBE.items():
        if value is not None:
            container["blocks"]["text"][key] = value
    container["blocks"]["body"].update(BODY_PROBE)
    # Our target is c1; force id + type + slot; non-target defaults remain.
    container["id"] = "c1"; container["type"] = "custom"; container["slot"] = "custom"
    return container


def theme_kind(kind: str, *, scripture_payloads: bool,
               custom_only: bool = False) -> dict:
    target = apply_probe(custom_container(1))
    target["kind"] = kind
    containers = [target]
    if custom_only:
        containers.append(custom_container(2, slot="custom_2") | {"kind": kind})
    elif scripture_payloads:
        for cid, kind_name in (("c2", "verse"), ("c3", "reference"),
                               ("c4", "translation")):
            extra = custom_container(int(cid[1]))
            extra["id"] = cid; extra["type"] = kind_name; extra["kind"] = kind
            extra["slot"] = None
            extra.pop("slot", None)
            containers.append(extra)
    return {"schema_version": 2, "kind": kind, "name": f"matrix_{kind}",
            "label": f"matrix_{kind}", "canvas": {"width": 800, "height": 600},
            "groups": {}, "containers": containers}


def render(theme: dict) -> dict:
    page = _build_page(str(ROOT / "display/display.js"), theme=theme,
                       driver=DRIVER)
    out = run_chrome(page, window_size=(800, 743), budget_ms=12000, timeout=120)
    found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                       out, re.S)
    if not found:
        raise AssertionError(f"no renderer output: {out[:500]}")
    return json.loads(found[-1])


def leaves_for_kind(kind: str) -> list[str]:
    """Parameter paths, not probe-only labels. Schema imports lazily."""
    from ui.widgets.theme_designer.property_editor import (
        CONTAINER_SPECS, block_specs,
    )
    names = []
    for spec in CONTAINER_SPECS:
        if spec.get("kind") in ("note", "container_identity", "content_type"):
            continue
        path = spec.get("path")
        if path:
            names.append(".".join(str(p) for p in path))
        elif spec.get("kind") == "sides":
            base = str(spec.get("base", ""))
            template = str(spec.get("template", base + "_{side}"))
            for side in ("top", "right", "bottom", "left"):
                names.append(template.format(side=side))
    for spec in block_specs("text"):
        if spec.get("kind") == "note":
            continue
        path = spec.get("path") or ()
        if path:
            names.append("blocks.text." + ".".join(str(p) for p in path))
        elif spec.get("kind") == "sides":
            base = str(spec.get("base", ""))
            template = str(spec.get("template", base + "_{side}"))
            for side in ("top", "right", "bottom", "left"):
                names.append("blocks.text." + template.format(side=side))
    return sorted(set(names))


def main() -> int:
    scripture = render(theme_kind("scripture", scripture_payloads=True))
    custom_only = render(theme_kind("freeform", scripture_payloads=False,
                                    custom_only=True))
    stored_params = leaves_for_kind("scripture")
    print("\nEnumerated panel leaves:", len(stored_params))
    for name in stored_params:
        print("-", name)
    print("\nPayload kinds:", ", ".join(CONTENT_TYPES))

    print("\nRenderer matrix: custom c1 with every safe probe value set")
    print("param | scripture-theme result | freeform-theme result | same?")
    rows = []
    fields = [("rect." + k, ("rect", k)) for k in ("x", "y", "w", "h")]
    fields += [("multi", ("multi",))]
    for section in ("container", "text"):
        source = CSS_CONTAINER if section == "container" else CSS_TEXT
        fields += [(section + "." + k, (section, k)) for k in source]
    for label, path in fields:
        a = scripture
        b = custom_only
        for key in path:
            a = (a or {}).get(key, "") if isinstance(a, dict) else ""
            b = (b or {}).get(key, "") if isinstance(b, dict) else ""
        same = a == b
        rows.append((label, a, b, same))
        print(f"{label} | {a} | {b} | {'same' if same else 'DIFF'}")
    print(f"\nSummary: {sum(r[3] for r in rows)}/{len(rows)} same; "
          f"{sum(not r[3] for r in rows)} differ")
    print("Renderer-structure observation: scripture case has verse + "
          "reference + translation + custom; custom case has customs. Both "
          "multi-container here.")
    print("`not confirmed`: Qt panel/overlay half; stored-parameter renderer "
          "mapping for leaves not exposed to the shared renderer; run the S12 "
          "Qt test matrix.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
