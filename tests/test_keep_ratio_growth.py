"""Keep-ratio grows both dimensions by one scale factor.

The decided model: nominal W and H plus Max width and Max height; growth is
computed at render time and never stored. Keep-ratio grows both dimensions by
the same s, so the grown box has the ratio W:H, and s is limited by
min(maxW/W, maxH/H). Whichever max is reached first stops growth; the other
dimension does not continue to its own max.

The real ``_growBox`` from both renderer copies is evaluated through the DOM
stub, so a divergence between the copies also fails here.
"""
from __future__ import annotations

import json

import pytest

from tests.test_display_js import run

RENDERERS = ["display/display.js", "ui/widgets/display_view.py"]


def _grow(renderer, order, W, H, maxW, maxH, constant):
    body = f"""
const needAt = w => Math.max(5, Math.ceil({constant} / Math.max(1, w)) * 15);
const r = _growBox({json.dumps(order)}, {W}, {H}, {maxW}, {maxH}, needAt);
console.log(JSON.stringify({{w: r.width, h: r.height,
                             need: needAt({W}), needAtW: needAt(r.width)}}));
"""
    return run(renderer, body)


@pytest.mark.parametrize("renderer", RENDERERS)
def test_keep_ratio_case_table(renderer):
    # (name, W, H, maxW, maxH, constant)
    cases = [
        ("max unset (canvas limits)", 400, 100, 1920, 1080, 40000),
        ("max width equals width", 400, 100, 400, 1080, 40000),
        ("max height equals height", 400, 100, 1920, 100, 40000),
        ("max width below nominal", 400, 100, 300, 1080, 40000),
        ("max height below nominal", 400, 100, 1920, 80, 40000),
        ("width reached first", 400, 100, 500, 1080, 40000),
        ("height reached first", 400, 100, 1920, 130, 40000),
        ("both reached together", 400, 100, 500, 125, 40000),
        ("text never needs growth", 400, 100, 1920, 1080, 100),
        ("overflows even at max", 400, 100, 500, 125, 1000000),
    ]
    table = []
    for name, W, H, maxW, maxH, constant in cases:
        got = _grow(renderer, "keep-ratio", W, H, maxW, maxH, constant)
        w, h = float(got["w"]), float(got["h"])
        scale = w / float(W)
        # One scale factor for both sides: the ratio is exact.
        assert h == pytest.approx(H * scale, abs=1e-9), (name, got)
        # Never smaller than nominal.
        assert w >= W - 1e-9 and h >= H - 1e-9, (name, got)
        # Never past a max that is above nominal (below-nominal max keeps the
        # current behavior: nominal wins, documented in the report).
        if maxW > W:
            assert w <= maxW + 1e-6, (name, got)
        if maxH > H:
            assert h <= maxH + 1e-6, (name, got)
        # The first max reached stops both dimensions.
        limit = min(maxW / W, maxH / H)
        if limit > 1 and got["needAtW"] > h + 1e-6:
            assert scale == pytest.approx(limit, abs=1e-3), (name, got)
        table.append({"case": name, "w": round(w, 3), "h": round(h, 3),
                      "ratio": round(w / h, 6), "nominal": round(W / H, 6)})
    print(renderer, json.dumps(table, indent=1))


@pytest.mark.parametrize("renderer", RENDERERS)
def test_keep_ratio_rounding_stays_within_one_pixel(renderer):
    import random
    rng = random.Random(7)
    cases = []
    for _ in range(200):
        W = rng.randint(20, 600)
        H = rng.randint(20, 400)
        cases.append((W, H, W + rng.randint(0, 800), H + rng.randint(0, 600),
                      rng.randint(2000, 200000)))
    body = "const cases = " + json.dumps(cases) + """;
const out = [];
for (const [W, H, maxW, maxH, C] of cases) {
  const needAt = w => Math.max(5, Math.ceil(C / Math.max(1, w)) * 15);
  const r = _growBox("keep-ratio", W, H, maxW, maxH, needAt);
  out.push([W, H, r.width, r.height]);
}
console.log(JSON.stringify(out));
"""
    grown = run(renderer, body)
    worst = 0.0
    independent = 0.0
    for W, H, w, h in grown:
        worst = max(worst, abs(w - h * W / H), abs(h - w * H / W))
        # What independent integer rounding would cost, reported as evidence.
        rw, rh = round(w), round(h)
        independent = max(independent, abs(rw - rh * W / H),
                          abs(rh - rw * H / W))
    # The returned pair derives one side from the other: zero drift.
    assert worst <= 1e-6, worst
    print(renderer, "independent rounding would drift",
          round(independent, 2), "px")


@pytest.mark.parametrize("renderer", RENDERERS)
def test_keep_ratio_never_grows_one_dimension(renderer):
    # Width and height at their max: s is 1, so neither moves.
    got = _grow(renderer, "keep-ratio", 400, 100, 400, 100, 40000)
    assert (got["w"], got["h"]) == (400.0, 100.0)
    # Both limits equal the nominal ratio: both sides reach their max.
    got = _grow(renderer, "keep-ratio", 400, 100, 500, 125, 40000)
    assert (got["w"], got["h"]) == pytest.approx((500.0, 125.0))


@pytest.mark.parametrize("renderer", RENDERERS)
def test_height_first_and_width_first_are_unchanged(renderer):
    # The S9 numbers for this needAt: height grows to fit, width stays;
    # width-first finds the smallest fitting width and keeps the height.
    height = _grow(renderer, "height-first", 400, 100, 1920, 1080, 5400)
    width = _grow(renderer, "width-first", 400, 100, 1920, 1080, 5400)
    assert (height["w"], height["h"]) == pytest.approx((400.0, 210.0))
    assert (width["w"], width["h"]) == pytest.approx((901.0, 100.0))
