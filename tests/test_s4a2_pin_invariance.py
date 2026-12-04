"""S4a2 item2: pin invariance under height growth.

Real numbers from tests.test_highlight_alignment.renderer_rects. Growing a
container in font-first and container-first orders must not move the pinned
edge or point. The before value is a no-growth render of the same container
(autosize off); the after value is the grown render. Tolerance 0.01 px.
"""

from __future__ import annotations

import copy
import json
import shutil

import pytest

from tests.test_highlight_alignment import CHROME, renderer_rects

SCRIPT = "display/display.js"
X, Y = 400.0, 300.0
AF = {"top": (0.5, 0.0), "center": (0.5, 0.5), "bottom": (0.5, 1.0),
      "top_left": (0.0, 0.0), "bottom_left": (0.0, 1.0)}


def _theme(anchor, order, *, autosize=True, tie=None):
    pos = {"mode": "canvas", "anchor": anchor,
           "canvas": {"anchor": anchor, "x": X, "y": Y}}
    if tie is not None:
        pos = tie
    return {
        "schema_version": 2, "name": "pin", "kind": "scripture",
        "canvas": {"width": 800, "height": 600, "background": "#f7f7f7"},
        "groups": {},
        "containers": [{
            "id": "c1", "label": "c1", "type": "verse", "visible": True,
            "layer": 1, "position": pos, "width": 600, "height": 30,
            "autosize": autosize, "max_height": 300,
            "blocks": {"text": {"size": "60px", "min_size": "60px",
                                "autosize": True, "autosize_order": order,
                                "font_family": "sans-serif",
                                "line_height": 1.2}, "body": {}},
        }, {
            "id": "c2", "label": "c2", "type": "reference", "visible": True,
            "layer": 0,
            "position": {"mode": "canvas", "anchor": "bottom_left",
                         "canvas": {"anchor": "bottom_left", "x": 0, "y": 0}},
            "width": 300, "height": 60,
            "blocks": {"reference": {"size": "20px"}},
        }],
    }


def _pinned(scene, anchor):
    fx, fy = AF[anchor]
    return (scene["left"] + fx * scene["width"],
            scene["top"] + fy * scene["height"])


def _render_pair(off_theme, on_theme):
    frames = [{"theme": off_theme, "ids": ["c1"]},
              {"theme": on_theme, "ids": ["c1"]}]
    rendered = renderer_rects(SCRIPT, frames, (800, 600))
    return rendered[0]["c1"]["scene"], rendered[1]["c1"]["scene"]


@pytest.mark.parametrize("order", ["font-first", "container-first"])
@pytest.mark.parametrize("anchor", ["top", "center", "bottom"])
def test_canvas_pin_invariant(order, anchor):
    if CHROME is None:
        pytest.skip("no Chrome/Chromium")
    on = _theme(anchor, order, autosize=True)
    off = _theme(anchor, order, autosize=False)
    before, after = _render_pair(off, on)
    assert after["height"] > before["height"] + 0.01, (before, after)
    pb = _pinned(before, anchor)
    pa = _pinned(after, anchor)
    assert pb[0] == pytest.approx(pa[0], abs=0.01), (anchor, pb, pa, before, after)
    assert pb[1] == pytest.approx(pa[1], abs=0.01), (anchor, pb, pa, before, after)
    assert pa[0] == pytest.approx(X, abs=0.01)
    assert pa[1] == pytest.approx(Y, abs=0.01)
    print(json.dumps({"order": order, "anchor": anchor, "before": before,
                      "after": after, "pinned": pa}), flush=True)


@pytest.mark.parametrize("order", ["font-first", "container-first"])
def test_tie_pin_invariant(order):
    if CHROME is None:
        pytest.skip("no Chrome/Chromium")
    edge = {"anchor": "top", "target": "c2", "targetPoint": "bottom_left",
            "x": 0, "y": 8, "unit": "px"}
    tie = {"mode": "edge", "anchor": "top", "edge": edge}
    on = _theme("top", order, autosize=True, tie=tie)
    off = _theme("top", order, autosize=False, tie=tie)
    before, after = _render_pair(off, on)
    anchor = "top"
    assert after["height"] > before["height"] + 0.01, (before, after)
    pb = _pinned(before, anchor)
    pa = _pinned(after, anchor)
    assert pb[0] == pytest.approx(pa[0], abs=0.01), (pb, pa, before, after)
    assert pb[1] == pytest.approx(pa[1], abs=0.01), (pb, pa, before, after)
    print(json.dumps({"order": order, "tie": True, "before": before,
                      "after": after, "pinned": pa}), flush=True)
