"""Phase A verification: group box math, Python.

Requirement cases printed; mirrors repo Q7b tests with explicit printing.
"""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import theme_schema as schema
from ui.widgets.theme_designer import container_geometry as g

CANVAS = (1920.0, 1080.0)
PTS = list(g.FRACTIONS)
EPS = 0.01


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


def _group_rect(scene, members):
    rs = [scene[m] for m in members]
    a = min(r["x"] for r in rs)
    b = min(r["y"] for r in rs)
    c = max(r["x"] + r["width"] for r in rs)
    d = max(r["y"] + r["height"] for r in rs)
    return a, b, c - a, d - b


def _pinned(scene, members, my):
    x, y, w, h = _group_rect(scene, members)
    ax, ay = g.FRACTIONS[my]
    return x + ax * w, y + ay * h


# ── A1 ──────────────────────────────────────────────────────────────────────

def test_a1_cases_printed(capsys):
    # container -> group
    trunk = _c("trunk", 100, 100, 200, 200)
    branch = _tie("branch", "trunk", 10, 10)
    lone = _tie("lone", "trunk", 5, 5, kind="group", tp="bottom_right", layer=3)
    sc = g.resolve_scene([trunk, branch, lone], CANVAS, styles={})
    cg = (sc["lone"]["x"], sc["lone"]["y"])
    print("container->group", cg)
    assert abs(cg[0] - 305) < EPS and abs(cg[1] - 305) < EPS

    # group -> group: trunk A group tied to trunk B group box
    A = _c("A", 0, 0, 100, 100)
    Am = _tie("Am", "A", 5, 5, w=50, h=50)
    B = _c("B", 500, 500, 100, 100)
    Bm = _tie("Bm", "B", 5, 5, w=50, h=50)
    styles = {"A": {"positionDriver": "group",
                    "position": {"mode": "edge", "anchor": "top_left",
                                 "edge": {"anchor": "top_left", "target": "B",
                                          "targetKind": "group",
                                          "targetPoint": "top_left",
                                          "x": 0, "y": 0, "unit": "px"}}}}
    sc = g.resolve_scene([A, Am, B, Bm], CANVAS, styles=styles)
    bx, by, bw, bh = _group_rect(sc, ["B", "Bm"])
    ax, ay = _group_rect(sc, ["A", "Am"])[0], _group_rect(sc, ["A", "Am"])[1]
    gg = (ax, ay)
    print("group->group", gg, "B box", (bx, by, bw, bh))
    assert abs(ax - bx) < EPS and abs(ay - by) < EPS

    # group -> container
    styles = {"A": {"positionDriver": "group",
                    "position": {"mode": "edge", "anchor": "top_left",
                                 "edge": {"anchor": "top_left", "target": "B",
                                          "targetPoint": "top_left",
                                          "x": 0, "y": 0, "unit": "px"}}}}
    sc = g.resolve_scene([A, Am, B, Bm], CANVAS, styles=styles)
    ax, ay = _group_rect(sc, ["A", "Am"])[0], _group_rect(sc, ["A", "Am"])[1]
    print("group->container", (ax, ay), "B at", (sc["B"]["x"], sc["B"]["y"]))
    assert abs(ax - sc["B"]["x"]) < EPS and abs(ay - sc["B"]["y"]) < EPS

    # container targets unchanged when kind absent vs "container"
    trunk = _c("trunk", 100, 100, 200, 200)
    branch = _tie("branch", "trunk", 10, 10)
    a = _tie("a", "trunk", 0, 0, layer=3)
    b = _tie("a", "trunk", 0, 0, kind="container", layer=3)
    s1 = g.resolve_scene([trunk, branch, a], CANVAS, styles={})["a"]
    s2 = g.resolve_scene([trunk, branch, b], CANVAS, styles={})["a"]
    assert s1 == s2


# ── A2 ──────────────────────────────────────────────────────────────────────

def _a2_scene(trunk, branch, extra=None):
    conts = [trunk, branch] + (extra or [])
    return g.resolve_scene(conts, CANVAS, styles=_a2_styles)


def _make_a2(my, mode, member_w=150, member_h=100, canvas=CANVAS):
    trunk = _c("trunk", 0, 0, 200, 200)
    branch = _tie("branch", "trunk", 10, 10, w=member_w, h=member_h)
    if mode == "canvas":
        pos = {"mode": "canvas", "anchor": my,
               "canvas": {"anchor": my, "aligned": "top_left",
                          "offsets": True, "x": 500, "y": 400}}
    else:
        pos = {"mode": "edge", "anchor": my,
               "edge": {"anchor": my, "target": "canvas",
                        "targetPoint": my, "x": 100, "y": 100, "unit": "px"}}
    styles = {"trunk": {"positionDriver": "group", "position": pos}}
    sc = g.resolve_scene([trunk, branch], canvas, styles=styles)
    return sc


def test_a2_81_pairs_and_invariance():
    worst = 0.0
    for my in PTS:
        for tp in PTS:
            trunk = _c("trunk", 0, 0, 200, 200)
            branch = _tie("branch", "trunk", 10, 10)
            styles = {"trunk": {"positionDriver": "group",
                                "position": {"mode": "canvas", "anchor": my,
                                             "canvas": {"anchor": my,
                                                        "aligned": "top_left",
                                                        "offsets": True,
                                                        "x": 500, "y": 400}}}}
            item = _tie("item", "trunk", 0, 0, layer=3, tp=tp, kind="group",
                        w=10, h=10)
            sc = g.resolve_scene([trunk, branch, item], CANVAS, styles=styles)
            gx, gy, gw, gh = _group_rect(sc, ["trunk", "branch"])
            tx, ty = g.FRACTIONS[tp]
            expx, expy = gx + tx * gw, gy + ty * gh
            dx = abs(sc["item"]["x"] - expx)
            dy = abs(sc["item"]["y"] - expy)
            worst = max(worst, dx, dy)
            assert dx <= EPS and dy <= EPS, (my, tp, sc["item"], expx, expy)
    print("A1 81-pair worst", worst)

    # A2 pin invariance: for all nine pins, member growth, member resize,
    # canvas resize keep pinned point within 0.01 px. Both Canvas + Edge.
    for mode in ("canvas", "edge"):
        for my in PTS:
            p0 = _pinned(_make_a2(my, mode), ["trunk", "branch"], my)
            variants = [
                _make_a2(my, mode, member_w=300, member_h=100),
                _make_a2(my, mode, member_w=150, member_h=250),
            ]
            if mode == "canvas":
                variants.append(_make_a2(my, mode, canvas=(1000.0, 800.0)))
            for sc in variants:
                p1 = _pinned(sc, ["trunk", "branch"], my)
                assert abs(p1[0] - p0[0]) <= EPS, (mode, my, p0, p1)
                assert abs(p1[1] - p0[1]) <= EPS, (mode, my, p0, p1)
    print("A2 81 pairs + invariance ok")


# ── A3: old files identical to 3fc8160 ──────────────────────────────────────

def _a3_cases():
    cases = [
        {"containers": [_c("trunk", 50, 50, 200, 200),
                        _tie("branch", "trunk", 10, 10)], "styles": {}},
        {"containers": [_c("trunk", 50, 50, 200, 200),
                        _tie("branch", "trunk", 10, 10)],
         "styles": {"trunk": {"positionDriver": "trunk"}}},
        {"containers": [_c("trunk", 50, 50, 200, 200),
                        _tie("branch", "trunk", 10, 10)],
         "styles": {"trunk": {"positionDriver": "group",
                              "position": {"mode": "canvas",
                                           "anchor": "top_left",
                                           "canvas": {"x": 400, "y": 300}}}}},
        {"containers": [_c("trunk", 0, 0, 100, 100),
                        _tie("branch", "trunk", 10, 10),
                        _tie("branch2", "trunk", -10, -10)],
         "styles": {"trunk": {"positionDriver": "group",
                              "position": {"mode": "canvas",
                                           "anchor": "center",
                                           "canvas": {"x": 300, "y": 300}}}}},
        {"containers": [_c("trunk", 50, 50, 200, 200),
                        _tie("branch", "trunk", 10, 10)],
         "styles": {"trunk": {"positionDriver": "group",
                              "position": {"mode": "edge",
                                           "anchor": "top_left",
                                           "edge": {"anchor": "top_left",
                                                    "target": "canvas",
                                                    "targetPoint": "center",
                                                    "x": 10, "y": 10,
                                                    "unit": "px"}}}}},
    ]
    return cases


def _a3_dump():
    out = []
    for case in _a3_cases():
        sc = g.resolve_scene(case["containers"], CANVAS, styles=case["styles"])
        out.append({k: {"x": round(v["x"], 4), "y": round(v["y"], 4),
                        "width": round(v["width"], 4),
                        "height": round(v["height"], 4)}
                    for k, v in sc.items()})
    return out


A3_FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures",
                          "phase_a3_old_files.json")


def test_a3_old_files_identical_to_3fc8160():
    """Stored case table generated at commit 3fc8160; rects identical."""
    import json
    with open(A3_FIXTURE) as fh:
        stored = json.load(fh)
    assert _a3_dump() == stored


def test_a3_old_files_case_table():
    cases = [
        # no own position
        {"containers": [_c("trunk", 50, 50, 200, 200),
                        _tie("branch", "trunk", 10, 10)], "styles": {}},
        {"containers": [_c("trunk", 50, 50, 200, 200),
                        _tie("branch", "trunk", 10, 10)],
         "styles": {"trunk": {"positionDriver": "trunk"}}},
        # legacy stored group position (older files)
        {"containers": [_c("trunk", 50, 50, 200, 200),
                        _tie("branch", "trunk", 10, 10)],
         "styles": {"trunk": {"positionDriver": "group",
                              "position": {"mode": "canvas",
                                           "anchor": "top_left",
                                           "canvas": {"x": 400, "y": 300}}}}},
        {"containers": [_c("trunk", 0, 0, 100, 100),
                        _tie("branch", "trunk", 10, 10),
                        _tie("branch2", "trunk", -10, -10)],
         "styles": {"trunk": {"positionDriver": "group",
                              "position": {"mode": "canvas",
                                           "anchor": "center",
                                           "canvas": {"x": 300, "y": 300}}}}},
    ]
    for i, case in enumerate(cases):
        base = g.resolve_scene(case["containers"], CANVAS, styles=case["styles"])
        again = g.resolve_scene(case["containers"], CANVAS,
                                styles=case["styles"])
        assert base == again, i
        print("A3 case", i, {k: (round(v["x"], 2), round(v["y"], 2))
                             for k, v in base.items()})


# ── A4 cycle checker ────────────────────────────────────────────────────────

def test_a4_cycle_cases():
    trunk = _c("trunk", 0, 0, 200, 200)
    m = _tie("m", "trunk", kind="group")
    # Ties absolute (canvas-restore): a group-tie branch does not join
    # the target group, so m measures from the trunk-only box and this
    # is well-defined, not a cycle. (Was rejected when group ties
    # joined the group and measured from a box containing themselves.)
    assert not g.tie_cycle_reason([trunk, m], "m", "trunk", target_kind="group")
    print("accept external branch -> trunk group box")

    A = _c("A")
    B = _c("B", 300, 0, 200, 200)
    conts = [_tie("A", "B", kind="group"), B, _tie("bmem", "B", 10, 10)]
    # A external to B's box; bmem container-tied inside it. No cycle:
    # B's box depends on B and bmem only, A depends on that finished box.
    assert not g.tie_cycle_reason(conts, "A", "B", target_kind="group")
    print("accept A->B box with bmem inside B")

    t = _c("t", 0, 0, 200, 200)
    br = _tie("br", "t", 10, 10)
    # group tied to a group containing it
    assert g.tie_cycle_reason([t, br], "t", "t", target_kind="group")
    assert g.tie_cycle_reason([t, br], "br", "t", target_kind="group")
    print("reject group->containing group")

    # accept plain convoy
    assert not g.tie_cycle_reason([t, br], "br", "t")
    # accept two independent convoys tied together
    c1 = _c("c1", 0, 0, 100, 100)
    c1b = _tie("c1b", "c1", 5, 5)
    c2 = _c("c2", 500, 500, 100, 100)
    c2b = _tie("c2b", "c2", 5, 5)
    assert not g.tie_cycle_reason([c1, c1b, c2, c2b], "c1b", "c2",
                                  target_kind="group")
    print("accept convoy + two convoys")


def test_a4_legal_targets_agree():
    A = _c("A")
    B = _c("B", 300, 0, 200, 200)
    conts = [A, B, _tie("bmem", "B", 10, 10)]
    shown = {t["id"] for t in g.legal_targets(conts, {}, "A")}
    for t in g.legal_targets(conts, {}, "A"):
        kind = t["kind"]
        assert not g.tie_cycle_reason(conts, "A", t["id"], target_kind=kind), t
    assert "A" not in shown
    print("legal_targets consistent; shown:", sorted(shown))


# ── A5 nested rule ──────────────────────────────────────────────────────────

def _tiec(cid, t, layer, w=100, h=100):
    c = _c(cid, 0, 0, w, h, layer)
    c["position"] = {"mode": "edge", "anchor": "top_left",
                     "edge": {"anchor": "top_left", "target": t,
                              "targetPoint": "top_left", "x": 0, "y": 0,
                              "unit": "px"}}
    return c


def test_a5_nested_inner_ignored_soft():
    theme = {"kind": "scripture", "canvas": {"width": 1920, "height": 1080},
             "containers": [_c("o", 0, 0, 400, 400), _tiec("i", "o", 2, 200, 200),
                            _tie("y", "i", layer=3), _tie("x", "o", layer=1)],
             "groups": {"o": {"positionDriver": "group",
                              "position": {"mode": "canvas", "anchor": "top_left",
                                           "canvas": {"x": 0, "y": 0}}},
                        "i": {"positionDriver": "group",
                              "position": {"mode": "canvas", "anchor": "top_left",
                                           "canvas": {"x": 9, "y": 9}}}}}
    n, rep = schema.normalize_theme(theme)
    assert n["groups"]["o"]["positionDriver"] == "group"
    assert n["groups"]["i"]["positionDriver"] == "trunk"
    assert any("nested" in w.lower() for w in rep.warnings)
    # file is not rewritten: source theme untouched
    assert theme["groups"]["i"]["positionDriver"] == "group"
    print("A5 soft warnings:", rep.warnings)
