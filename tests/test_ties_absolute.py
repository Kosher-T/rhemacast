"""Ties are absolute: painted offset == stored offset, always.

For every tie kind (container, group, group-to-group, nested chain,
group-position trunk), in the nominal resolver and in both painted
renderer copies, branch tie point minus trunk tie point must equal
the stored x/y within 0.5 px, including content that pushes boxes
past the canvas edge. Off-canvas is allowed: nothing may clamp or
shift a tied box to keep it on screen.

Cycle refusal: a group-tie cycle between roots is reported at
creation (tie_cycle_reason) and in the renderer scene errors.
"""

from __future__ import annotations

import copy
import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["ties-absolute"])
    return _QAPP


FRACTIONS = {
    "top_left": (0.0, 0.0), "top": (0.5, 0.0), "top_right": (1.0, 0.0),
    "left": (0.0, 0.5), "center": (0.5, 0.5), "right": (1.0, 0.5),
    "bottom_left": (0.0, 1.0), "bottom": (0.5, 1.0),
    "bottom_right": (1.0, 1.0),
}
CANVAS = (1920, 1080)
TOL = 0.5


def _fixture() -> dict:
    from pathlib import Path

    path = (Path(__file__).resolve().parents[1]
            / "tests" / "fixtures" / "canvas_restore_theme.json")
    return json.loads(path.read_text(encoding="utf-8"))


def _by_id(theme):
    return {c["id"]: c for c in theme["containers"]}


def variant(name: str) -> dict:
    theme = _fixture()
    by = _by_id(theme)
    if name == "container":
        pass
    elif name == "group":
        by["reference"]["position"]["edge"]["targetKind"] = "group"
    elif name == "group2":
        by["reference"]["position"]["edge"]["targetKind"] = "group"
        by["translation"]["position"]["edge"].update(
            {"target": "verse", "targetKind": "group",
             "targetPoint": "bottom_right"})
    elif name == "grouppos":
        theme["groups"] = {"verse": {
            "positionDriver": "group",
            "position": {"anchor": "center", "mode": "canvas",
                         "canvas": {"aligned": "center",
                                    "anchor": "center",
                                    "x": 50, "y": 0, "offsets": True},
                         "edge": {"anchor": "top_left", "edge": "left",
                                  "d": 0, "unit": "px",
                                  "target": "canvas"}}}}
    elif name == "groupgroup":
        note = copy.deepcopy(by["translation"])
        note.update({"id": "note", "label": "note", "layer": 40,
                     "width": 120, "height": 40})
        note["position"] = {"mode": "edge", "edge": {
            "anchor": "bottom_left", "target": "verse",
            "targetKind": "group", "targetPoint": "bottom_right",
            "x": 10, "y": 20, "unit": "px"}}
        extra = copy.deepcopy(note)
        extra.update({"id": "extra", "label": "extra", "layer": 41})
        extra["position"] = {"mode": "edge", "edge": {
            "anchor": "top_left", "target": "note",
            "targetKind": "group", "targetPoint": "bottom_left",
            "x": 0, "y": 30, "unit": "px"}}
        theme["containers"] += [note, extra]
    elif name == "cycle":
        # Two lone trunks group-tied to each other: a root cycle.
        by["reference"]["position"] = {"mode": "edge", "edge": {
            "anchor": "top_left", "target": "translation",
            "targetKind": "group", "targetPoint": "top_left",
            "x": 5, "y": 5, "unit": "px"}}
        by["translation"]["position"] = {"mode": "edge", "edge": {
            "anchor": "top_left", "target": "reference",
            "targetKind": "group", "targetPoint": "top_left",
            "x": 5, "y": 5, "unit": "px"}}
    elif name == "past-edge":
        # Trunk hard against the right edge; branch lands off-canvas.
        by["verse"]["position"] = {"mode": "canvas", "canvas": {
            "aligned": None, "anchor": "top_right",
            "x": 1900, "y": 100}}
    else:  # pragma: no cover
        raise AssertionError(name)
    return theme


def _group_roots(theme):
    """Roots under the enforced semantics: group ties do not join."""
    from ui.widgets.theme_designer.container_geometry import tie_edge

    by = _by_id(theme)

    def root(cid, seen=()):
        edge = tie_edge((by.get(cid) or {}).get("position"))
        if (edge is None or cid in seen
                or str(edge.get("targetKind") or "container") == "group"):
            return cid
        return root(str(edge.get("target")), seen + (cid,))

    roots = {cid: root(cid) for cid in by}
    groups = {}
    for cid, r in roots.items():
        groups.setdefault(r, []).append(cid)
    return roots, groups


def _offsets(theme, rects):
    """(dx, dy) law errors per tie, computed independently here."""
    from ui.widgets.theme_designer.container_geometry import (
        group_padding, tie_edge)

    by = _by_id(theme)
    roots, groups = _group_roots(theme)
    styles = theme.get("groups") or {}

    def group_box(trunk):
        # Subtree semantics: the named container's container-tie
        # subtree (itself plus its container-tied descendants).
        children = {}
        for c in theme["containers"]:
            e = tie_edge(c.get("position"))
            if e is not None and str(
                    e.get("targetKind") or "container") != "group":
                children.setdefault(str(e.get("target")), []).append(
                    c["id"])
        members = []
        stack = [trunk]
        seen = set()
        while stack:
            node = stack.pop()
            if node in seen:
                continue
            seen.add(node)
            members.append(node)
            stack.extend(children.get(node) or [])
        rs = [rects[m] for m in members if m in rects]
        pad = group_padding(by[trunk], styles.get(trunk))
        return {"x": min(r["x"] for r in rs) - pad,
                "y": min(r["y"] for r in rs) - pad,
                "width": max(r["x"] + r["width"] for r in rs)
                - min(r["x"] for r in rs) + 2 * pad,
                "height": max(r["y"] + r["height"] for r in rs)
                - min(r["y"] for r in rs) + 2 * pad}

    errors = {}
    for c in theme["containers"]:
        edge = tie_edge(c.get("position"))
        if edge is None:
            continue
        target = str(edge.get("target"))
        if str(edge.get("targetKind") or "container") == "group":
            trunk_rect = group_box(target)
        else:
            trunk_rect = rects[target]
        branch = rects[c["id"]]
        af = FRACTIONS.get(str(edge.get("anchor") or "top_left"), (0, 0))
        tf = FRACTIONS.get(
            str(edge.get("targetPoint") or edge.get("anchor")
                or "top_left"), (0, 0))
        bp = (branch["x"] + af[0] * branch["width"],
              branch["y"] + af[1] * branch["height"])
        tp = (trunk_rect["x"] + tf[0] * trunk_rect["width"],
              trunk_rect["y"] + tf[1] * trunk_rect["height"])
        if edge.get("x") is not None or edge.get("y") is not None:
            pct = str(edge.get("unit") or "px") == "percent"
            ex = (trunk_rect["width"] * float(edge.get("x") or 0) / 100
                  if pct else float(edge.get("x") or 0))
            ey = (trunk_rect["height"] * float(edge.get("y") or 0) / 100
                  if pct else float(edge.get("y") or 0))
        else:
            axis = str(edge.get("axis") or "x")
            extent = (trunk_rect["width"] if axis == "x"
                      else trunk_rect["height"])
            d = float(edge.get("d") or 0)
            shift = extent * d / 100 if str(
                edge.get("unit") or "px") == "percent" else d
            ex, ey = (shift, 0) if axis == "x" else (0, shift)
        errors[c["id"]] = (round(bp[0] - tp[0] - ex, 3),
                           round(bp[1] - tp[1] - ey, 3))
    return errors


# ─── nominal resolver (Designer stored geometry) ───────────────────────────

@pytest.mark.parametrize(
    "name", ["container", "group", "group2", "grouppos", "groupgroup",
             "past-edge"])
def test_nominal_ties_hold_exactly(name):
    from ui.widgets.theme_designer.container_geometry import resolve_scene

    theme = variant(name)
    rects = resolve_scene(theme["containers"], CANVAS,
                          styles=theme.get("groups") or {})
    for cid, (dx, dy) in _offsets(theme, rects).items():
        assert abs(dx) <= TOL and abs(dy) <= TOL, (name, cid, dx, dy)


def test_group_cycle_is_reported_not_silently_downgraded():
    from ui.widgets.theme_designer.container_geometry import (
        resolve_scene, tie_cycle_reason)

    theme = variant("cycle")
    # Creating the second leg of the cycle is refused.
    reason = tie_cycle_reason(theme["containers"], "translation",
                              "reference", target_kind="group")
    assert "loop" in reason
    errors = {}
    resolve_scene(theme["containers"], CANVAS, errors=errors)
    assert errors.get("reference") == "Tie would create a loop"
    assert errors.get("translation") == "Tie would create a loop"


# ─── painted rects, both renderer copies ───────────────────────────────────

TIE_DRIVER = r"""
window.__log = [];
window.__errs = [];
window.addEventListener("error", function (e) {
  window.__errs.push(String(e.message) + " @" + e.lineno + ":" + e.colno);
});
window.__themes = __THEMES__;
window.__texts = __TEXTS__;
window.__painted = function (id) {
  const r = _paintedRects[String(id)] || _sceneRects[String(id)];
  if (!r) return null;
  return {left: r.left != null ? r.left : r.x,
          top: r.top != null ? r.top : r.y,
          width: r.width, height: r.height};
};
window.__run = function () {
  try {
    Object.keys(window.__themes).forEach(function (vname) {
      const theme = window.__themes[vname];
      window.__texts.forEach(function (spec) {
        handlePayload({action: "clear"}, true);
        handlePayload({action: "display", kind: "scripture",
          text: spec.text, reference: spec.reference,
          translation: spec.translation,
          content_types: window.__contentTypes, theme_data: theme});
        const painted = {};
        (theme.containers || []).forEach(function (c) {
          painted[c.id] = window.__painted(c.id);
        });
        window.__log.push({label: vname + "/" + spec.id,
                           painted: painted,
                           errors: Object.assign({}, _sceneErrors)});
      });
    });
  } catch (e) {
    window.__errs.push("run: " + e + " " + (e && e.stack));
  }
  window.__log.push({label: "errors", errs: window.__errs});
  const tag = document.createElement("script");
  tag.type = "text/plain"; tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify(window.__log);
  document.body.appendChild(tag);
};
"""


def _painted_log(renderer):
    from core import content_types
    from tests.harness.display_page import _drive

    names = ["container", "group", "group2", "grouppos", "groupgroup",
             "past-edge"]
    texts = [
        {"id": "short", "text": "Jesus wept.", "reference": "JOHN 11:35",
         "translation": "KJV"},
        {"id": "long", "text": ("The Lord is my shepherd, I shall not "
                                "want. " * 12),
         "reference": "THE EPISTLE OF PAUL THE APOSTLE TO THE ROMANS "
                      "8:38-39",
         "translation": "KING JAMES VERSION"},
    ]
    driver = ("window.__contentTypes = "
              + json.dumps(content_types.renderer_registry()) + ";\n"
              + TIE_DRIVER.replace(
                  "__THEMES__", json.dumps({n: variant(n) for n in names}))
              .replace("__TEXTS__", json.dumps(texts)))
    return _drive(renderer, driver=driver, budget_ms=30000), names


def _painted_offsets(theme, painted):
    rects = {cid: {"x": r["left"], "y": r["top"],
                   "width": r["width"], "height": r["height"]}
             for cid, r in painted.items() if r}
    return _offsets(theme, rects)


@pytest.mark.parametrize(
    "renderer",
    __import__("tests.harness.display_page", fromlist=["RENDERERS"]).RENDERERS)
def test_painted_ties_hold_exactly(renderer):
    from tests.harness.display_page import CHROME

    if CHROME is None:
        pytest.skip("no Chrome installed")
    log, names = _painted_log(renderer)
    assert log["errors"]["errs"] == [], log["errors"]["errs"]
    for name in names:
        theme = variant(name)
        for spec_id in ("short", "long"):
            entry = log[f"{name}/{spec_id}"]
            assert entry["errors"] == {}, (name, spec_id, entry["errors"])
            for cid, (dx, dy) in _painted_offsets(
                    theme, entry["painted"]).items():
                assert abs(dx) <= TOL and abs(dy) <= TOL, (
                    renderer, name, spec_id, cid, dx, dy)


@pytest.mark.parametrize(
    "renderer",
    __import__("tests.harness.display_page", fromlist=["RENDERERS"]).RENDERERS)
def test_painted_group_cycle_is_reported(renderer):
    from core import content_types
    from tests.harness.display_page import CHROME, _drive

    if CHROME is None:
        pytest.skip("no Chrome installed")
    driver = ("window.__contentTypes = "
              + json.dumps(content_types.renderer_registry()) + ";\n"
              + TIE_DRIVER.replace(
                  "__THEMES__", json.dumps({"cycle": variant("cycle")}))
              .replace("__TEXTS__", json.dumps(
                  [{"id": "short", "text": "Jesus wept.",
                    "reference": "JOHN 11:35", "translation": "KJV"}])))
    log = _drive(renderer, driver=driver, budget_ms=30000)
    entry = log["cycle/short"]
    assert entry["errors"].get("reference") == "Tie would create a loop"
    assert entry["errors"].get("translation") == "Tie would create a loop"
