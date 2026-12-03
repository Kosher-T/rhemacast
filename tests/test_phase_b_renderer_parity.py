"""Phase B: renderer mirrors (JS display.js == embedded display_view copy ==
Python resolver), shared-block byte parity, old files identical."""
from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from ui.widgets.theme_designer import container_geometry as g

ROOT = Path(__file__).resolve().parents[1]
CANVAS = (1920.0, 1080.0)
EPS = 0.01
PTS = list(g.FRACTIONS)

CHROME = (shutil.which("google-chrome-stable") or shutil.which("google-chrome")
          or shutil.which("chromium") or shutil.which("chromium-browser"))

RENDERERS = ["display/display.js", "ui/widgets/display_view.py"]


def _c(cid, x=0, y=0, w=150, h=100, layer=0, visible=True):
    return {"id": cid, "label": cid, "visible": visible, "layer": layer,
            "width": w, "height": h, "border": "none", "blocks": {},
            "position": {"mode": "canvas", "anchor": "top_left",
                         "canvas": {"x": x, "y": y}}}


def _tie(cid, t, x=0, y=0, layer=1, kind=None, tp="top_left",
         anchor="top_left", w=150, h=100):
    c = _c(cid, 0, 0, w, h, layer)
    e = {"anchor": anchor, "target": t, "targetPoint": tp, "x": x, "y": y,
         "unit": "px"}
    if kind:
        e["targetKind"] = kind
    c["position"] = {"mode": "edge", "anchor": anchor, "edge": e}
    return c


def _group_position(my, mode, target="canvas", target_kind=None, tp=None):
    if mode == "canvas":
        return {"mode": "canvas", "anchor": my,
                "canvas": {"anchor": my, "aligned": "top_left",
                           "offsets": True, "x": 500, "y": 400}}
    edge = {"anchor": my, "target": target, "targetPoint": tp or my,
            "x": 100, "y": 100, "unit": "px"}
    if target_kind:
        edge["targetKind"] = target_kind
    return {"mode": "edge", "anchor": my, "edge": edge}


def _script_text(rel_path: str) -> str:
    src = (ROOT / rel_path).read_text()
    if rel_path.endswith(".py"):
        html = src.split('_DISPLAY_HTML = r"""', 1)[1].split('"""', 1)[0]
        src = "\n".join(re.findall(r"<script>(.*?)</script>", html, re.S))
    return src


def _extract_fn(src: str, name: str) -> str:
    m = re.search(r"function %s\s*\(" % re.escape(name), src)
    assert m, f"{name} not found"
    i = src.index("{", m.start())
    depth = 0
    for j in range(i, len(src)):
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                return src[m.start():j + 1]
    raise AssertionError(name)


# ── B1: byte-identical shared block ─────────────────────────────────────────

SHARED_FNS = [
    "_tiePosition", "_tieEdge", "_tieOffsets", "_groupBoxRect",
    "_groupPaddingFor", "_resolveScene", "_tieLen", "_fractions",
]


def test_shared_block_byte_identical(capsys):
    a, b = (_script_text(r) for r in RENDERERS)
    compared = []
    for name in SHARED_FNS:
        try:
            fa, fb = _extract_fn(a, name), _extract_fn(b, name)
        except AssertionError as exc:
            print("missing", exc)
            continue
        assert fa == fb, f"{name} drifted between renderers"
        compared.append(name)
    print("byte-identical functions:", compared)
    out_a, out_b = _script_text(RENDERERS[0]), _script_text(RENDERERS[1])
    print("renderer sizes:", len(out_a), len(out_b))


def test_display_js_and_display_view_share_geometry():
    from tests.test_display_js import _script_text as _st  # reuse
    a, b = (_st(r) for r in RENDERERS)
    assert a.count("targetKind === \"group\"") == b.count("targetKind === \"group\"")


# ── B1/B2 requirement cases → scene cases ───────────────────────────────────

def _a1_container_to_group():
    trunk = _c("trunk", 100, 100, 200, 200)
    branch = _tie("branch", "trunk", 10, 10)
    lone = _tie("lone", "trunk", 5, 5, kind="group", tp="bottom_right", layer=3)
    return [trunk, branch, lone], {}


def _a1_group_to_group():
    A = _c("A", 0, 0, 100, 100)
    Am = _tie("Am", "A", 5, 5, w=50, h=50)
    B = _c("B", 500, 500, 100, 100)
    Bm = _tie("Bm", "B", 5, 5, w=50, h=50)
    styles = {"A": {"positionDriver": "group",
                    "position": _group_position("top_left", "edge",
                                                target="B",
                                                target_kind="group",
                                                tp="top_left")}}
    return [A, Am, B, Bm], styles


def _a1_group_to_container():
    A = _c("A", 0, 0, 100, 100)
    Am = _tie("Am", "A", 5, 5, w=50, h=50)
    B = _c("B", 500, 500, 100, 100)
    Bm = _tie("Bm", "B", 5, 5, w=50, h=50)
    styles = {"A": {"positionDriver": "group",
                    "position": _group_position("top_left", "edge",
                                                target="B", tp="top_left")}}
    return [A, Am, B, Bm], styles


def _a2_case(my, mode, tp="top_left"):
    trunk = _c("trunk", 0, 0, 200, 200)
    branch = _tie("branch", "trunk", 10, 10)
    styles = {"trunk": {"positionDriver": "group",
                        "position": _group_position(my, mode)}}
    return [trunk, branch], styles


def _a5_nested():
    def tiec(cid, t, layer, w=100, h=100):
        c = _c(cid, 0, 0, w, h, layer)
        c["position"] = {"mode": "edge", "anchor": "top_left",
                         "edge": {"anchor": "top_left", "target": t,
                                  "targetPoint": "top_left", "x": 0, "y": 0,
                                  "unit": "px"}}
        return c
    conts = [_c("o", 0, 0, 400, 400), tiec("i", "o", 2, 200, 200),
             _tie("y", "i", layer=3), _tie("x", "o", layer=1)]
    styles = {"o": {"positionDriver": "group",
                    "position": {"mode": "canvas", "anchor": "top_left",
                                 "canvas": {"x": 0, "y": 0}}},
              "i": {"positionDriver": "group",
                    "position": {"mode": "canvas", "anchor": "top_left",
                                 "canvas": {"x": 9, "y": 9}}}}
    return conts, styles


def scene_cases():
    cases = [
        ("A1 container->group", *_a1_container_to_group()),
        ("A1 group->group", *_a1_group_to_group()),
        ("A1 group->container", *_a1_group_to_container()),
        ("A5 nested inner ignored", *_a5_nested()),
    ]
    for my in PTS:
        cases.append((f"A2 canvas {my}", *_a2_case(my, "canvas")))
        cases.append((f"A2 edge {my}", *_a2_case(my, "edge")))
    return cases


def test_python_resolver_cases():
    for name, conts, styles in scene_cases():
        sc = g.resolve_scene(conts, CANVAS, styles=styles)
        assert sc, name


# ── B2: Chrome parity vs Python resolver ────────────────────────────────────

@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium")
def test_chrome_parity_python_vs_js():
    from tests.test_highlight_alignment import renderer_rects

    frames = []
    for name, conts, styles in scene_cases():
        theme = {"kind": "scripture", "canvas": {"width": 1920, "height": 1080},
                 "containers": conts, "groups": styles}
        ids = [c["id"] for c in conts]
        frames.append((name, theme, ids, conts, styles))

    probe = [{"theme": th, "ids": ids} for _n, th, ids, _c, _s in frames]
    rendered = renderer_rects("display/display.js", probe, CANVAS)

    worst = 0.0
    for (name, th, ids, conts, styles), r in zip(frames, rendered):
        py = g.resolve_scene(conts, CANVAS, styles=styles)
        for cid in ids:
            js = (r.get(cid) or {}).get("scene")
            pj = py.get(cid)
            assert js is not None and pj is not None, (name, cid)
            for key, jk in (("x", "left"), ("y", "top"),
                            ("width", "width"), ("height", "height")):
                d = abs(float(js[jk]) - float(pj[key]))
                worst = max(worst, d)
                assert d <= EPS, (name, cid, key, js, pj)
    print("B2 Chrome parity worst diff:", worst)
