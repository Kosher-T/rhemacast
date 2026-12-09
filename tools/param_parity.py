#!/usr/bin/env python3
"""S12b Item 1: full schema-generated parity matrix, any container count.

Enumerates CONTAINER_SPECS + block_specs("text") + payload picker `type` +
custom `slot`, sets a non-default probe per leaf where safe, renders three
cases in real Chrome: (a) one custom container, (b) two custom containers,
(c) custom + verse + reference + translation. Compares target `c1` computed
styles + rect. Prints renderer dispatch (multi vs legacy) per case.

Output is a Markdown table saved by `main()`. `not confirmed` marks leaves
with no safe renderer probe in this harness (not silently skipped).
"""
from __future__ import annotations

import json
import re
import sys
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.test_theme_v2_animation_runtime import _build_page  # noqa: E402
from tests.harness.webengine import run_chrome  # noqa: E402
from tools.theme_param_matrix import CSS_CONTAINER, CSS_TEXT  # noqa: E402

SCALARS = CSS_CONTAINER + CSS_TEXT + ["display", "margin-top", "margin-right",
                                       "margin-bottom", "margin-left"]

DRIVER = r"""
window.__run = async function () {
    applyTheme(window.__theme);
    const slots = {}; const names = (window.__theme.containers || [])
        .filter(c => c.type === "custom").map(c => c.slot || "custom");
    (window.__slots || ["custom","custom_2"]).forEach(k => slots[k] = "sample custom");
    slots.custom = "sample custom"; slots.custom_2 = "sample custom";
    if (names[0]) slots[names[0]] = "sample custom";
    handlePayload({action:"display", kind:"freeform", text:"sample custom",
        reference:"John 1:1", translation:"T", slots, theme_data:window.__theme}, true);
    if (document.fonts && document.fonts.ready) await document.fonts.ready;
    await new Promise(r => setTimeout(r, 30));
    const el = document.getElementById("rc-cont-c1");
    const h1 = el ? el.querySelector(".verse-text") : null;
    const cs = el ? getComputedStyle(el) : null;
    const ts = h1 ? getComputedStyle(h1) : null;
    const rect = el ? el.getBoundingClientRect() : null;
    const props = %s;
    const out = {multi: !!document.getElementById("rc-cont-c1"),
        legacyVisible: !!(document.getElementById("container") &&
            document.getElementById("container").style.display !== "none"),
        renderedFn: document.getElementById("rc-cont-c1")
            ? "_renderMultiContainers" : "_renderDisplay",
        rect: rect ? {x:rect.x,y:rect.y,w:rect.width,h:rect.height} : null,
        container:{}, text:{}};
    props.forEach(p => { if(cs) out.container[p]=cs.getPropertyValue(p); });
    props.forEach(p => { if(ts) out.text[p]=ts.getPropertyValue(p); });
    const tag=document.createElement("script"); tag.type="text/plain";
    tag.setAttribute("data-rc","log"); tag.textContent=JSON.stringify(out);
    document.body.appendChild(tag);
};
""" % json.dumps(SCALARS)


def container(cid: str, kind: str) -> dict:
    return {"id": cid, "label": cid, "type": kind, "visible": True,
            "layer": 1, "position": {"mode": "canvas", "anchor": "top_left",
            "canvas": {"x": 0, "y": 0}}, "width": 300, "height": 150,
            "blocks": {"text": {"size": "40px", "color": "#ffffff"},
                       "body": {}}}


def template() -> dict:
    shipped = json.loads((ROOT / "themes" / "template.json").read_text())
    shipped.pop("kind", None); return shipped


def leaves() -> list[tuple[str, bool, object, str]]:
    """Return leaf, safe flag, probe value, area."""
    from ui.widgets.theme_designer.property_editor import CONTAINER_SPECS, block_specs

    values = {
        "visible": True, "layer": 7, "opacity": .73, "width": "413px",
        "height": "217px", "overflow": "hidden", "autosize": True,
        "grow_order": "width-first", "max_width": "500px",
        "max_height": "300px", "container_background": "#123456",
        "border": {"width": 2, "style": "solid", "color": "#abcdef"},
        "background": "#fedcba", "border_padding": 3, "border_radius": 7,
        "border_shadow": "0 0 4px #000000", "box_shadow": "0 2px 4px #000",
        "backdrop_filter": "blur(2px)", "color": "#123abc",
        "font_family": "sans-serif", "size": "37px", "min_size": "13px",
        "autosize_order": "container-first", "weight": 800,
        "line_height": 1.45, "letter_spacing": ".1em", "word_spacing": ".2em",
        "text_shadow": "0 1px 2px #000", "text_outline": "2px #ff0000",
        "text_transform": "upper", "text_align": "right", "font_style": "italic",
        "underline": True, "text_decoration": "underline", "max_lines": 3,
        "direction": "rtl", "margin_top": "3px", "margin_right": "4px",
        "margin_bottom": "5px", "margin_left": "6px", "padding": "1px",
        "padding_top": "1px", "padding_right": "2px", "padding_bottom": "3px",
        "padding_left": "4px", "slot": "custom_2",
    }
    result = []
    for spec in CONTAINER_SPECS:
        if spec.get("kind") in ("note", "container_identity", "content_type"):
            continue
        path = spec.get("path")
        if path:
            name = ".".join(str(x) for x in path)
            result.append((name, name in values, values.get(name), "container"))
        elif spec.get("kind") == "sides":
            base = str(spec.get("base", ""))
            template = str(spec.get("template", base + "_{side}"))
            for side in ("top", "right", "bottom", "left"):
                name = template.format(side=side)
                result.append((name, name in values, values.get(name),
                               "container"))
    # S12b explicitly includes the payload picker + custom slot + type + id
    result.append(("type", False, None, "payload"))
    # `slot` is panel-only for custom; CONTAINER_SPECS prints separately.
    for spec in block_specs("text"):
        if spec.get("kind") == "note":
            continue
        path = spec.get("path") or ()
        if path:
            name = ".".join(str(x) for x in path)
            result.append(("blocks.text." + name, name in values,
                           values.get(name), "text"))
        elif spec.get("kind") == "sides":
            base = str(spec.get("base", ""))
            template = str(spec.get("template", base + "_{side}"))
            for side in ("top", "right", "bottom", "left"):
                name = template.format(side=side)
                result.append(("blocks.text." + template.format(side=side),
                               name in values, values.get(name), "text"))
    # `slot` lives on Container type panel but CONTAINER_SPECS doesn't list it.
    return result


def set_path(obj: dict, dotted: str, value) -> None:
    parts = dotted.split(".")
    node = obj
    for key in parts[:-1]:
        node = node.setdefault(key, {})
    node[parts[-1]] = value


def render(kind_case: str, leaf: str | None = None, value=None,
           area="container", has_probe=True) -> dict:
    target = container("c1", "custom"); target["slot"] = "custom"
    if leaf and has_probe:
        leaf_name = leaf.split(".", 2)[-1] if leaf.startswith("blocks.text.") \
            else leaf
        set_path(target, leaf, value)
    extras = []
    if kind_case in ("b", "c"):
        extras.append(container("c2", "custom") | {"slot": "custom_2"})
    if kind_case == "c":
        extras += [container("c3", "verse"), container("c4", "reference"),
                   container("c5", "translation")]
    theme = template(); theme["containers"] = [target, *extras]
    page = _build_page(str(ROOT / "display/display.js"), theme=theme,
                       driver=DRIVER)
    out = run_chrome(page, window_size=(800, 743), budget_ms=10000, timeout=120)
    found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                       out, re.S)
    if not found:
        raise AssertionError(f"no renderer log: {out[:500]}")
    return json.loads(found[-1])


def simplify(row: dict) -> str:
    return json.dumps(row, sort_keys=True, separators=(",", ":"))


def print_table(output=sys.stdout) -> tuple[list[dict], int]:
    ls = leaves(); count = len(ls)
    print(f"Enumerated params: {count}\n", file=output)
    for item in ls:
        print("-", item[0], file=output)
    print(f"\nparam | (a) one custom | (b) two customs | (c) custom+scripture "
          f"| same?", file=output)
    print("---|---|---|---|---", file=output)
    differing = []
    for leaf, has_probe, value, area in ls:
        if not has_probe:
            print(f"`{leaf}` | not confirmed | not confirmed | not confirmed "
                  f"| not confirmed (no safe probe)", file=output)
            differing.append({"leaf": leaf, "not_confirmed": True})
            continue
        print("RENDERING", leaf, file=sys.stderr)
        a = render("a", leaf, value, area, True)
        b = render("b", leaf, value, area, True)
        c = render("c", leaf, value, area, True)
        same = simplify(a) == simplify(b) == simplify(c)
        marker = "same" if same else "DIFF"
        print(f"`{leaf}` | `{simplify(a)}` | `{simplify(b)}` | `{simplify(c)}`"
              f" | {marker}", file=output)
        if not same:
            first = next((k for k in a if a.get(k) != b.get(k)
                          or a.get(k) != c.get(k)), None)
            differing.append({"leaf": leaf, "cause": first,
                              "a": a, "b": b, "c": c})
    print(f"\nSummary: {count} params; {len(differing)} differing or "
          f"unconfirmed.", file=output)
    return differing, count


def main() -> int:
    print_table()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
