"""The pure snap engine: 18 options, ties, range, axis independence."""
from __future__ import annotations

import pytest

from ui.widgets.theme_designer import snapping as snap


def _rect(x=0.0, y=0.0, width=40.0, height=20.0):
    return {"x": x, "y": y, "width": width, "height": height}


def _line(target, line, value):
    return snap.SnapLine(target, line, value, (0.0, 0.0, 0.0, 0.0))


def _one(target, *lines):
    return {target: set(lines)}


@pytest.mark.parametrize("target", snap.SNAP_TARGETS)
@pytest.mark.parametrize("line", snap.SNAP_LINES)
def test_each_option_alone_snaps_only_its_own_line(target, line):
    axis = snap.LINE_AXIS[line]
    rect = _rect(x=105.0) if axis == "x" else _rect(y=105.0)
    lines = [_line(target, line, 100.0)]
    on = snap.snap_rect(rect, _one(target, line), 8.0, lines)
    if axis == "x":
        assert on.x == pytest.approx(100.0)
        assert on.y == pytest.approx(rect["y"])
    else:
        assert on.y == pytest.approx(100.0)
        assert on.x == pytest.approx(rect["x"])
    assert len(on.matches) == 1
    assert on.matches[0].target == target
    assert on.matches[0].line == line
    off = snap.snap_rect(rect, {target: set()}, 8.0, lines)
    assert (off.x, off.y) == pytest.approx((rect["x"], rect["y"]))
    assert off.matches == ()


def test_one_target_option_does_not_enable_another_target():
    lines = [_line("groups", "left", 100.0)]
    result = snap.snap_rect(_rect(x=105.0), _one("canvas", "left"), 8.0, lines)
    assert result.x == pytest.approx(105.0)
    assert result.matches == ()


def test_nearer_line_wins():
    lines = [_line("containers", "left", 100.0),
             _line("containers", "right", 104.0)]
    result = snap.snap_rect(_rect(x=103.0), _one("containers", "left", "right"),
                            8.0, lines)
    assert result.x == pytest.approx(104.0)
    assert result.match("x").line == "right"
    assert result.match("x").delta == pytest.approx(1.0)


def test_equal_distance_picks_the_stable_order_not_the_list_order():
    # Right is listed first, but left wins the equal tie (line order).
    lines = [_line("containers", "right", 106.0),
             _line("containers", "left", 100.0)]
    result = snap.snap_rect(_rect(x=103.0), _one("containers", "left", "right"),
                            8.0, lines)
    assert result.x == pytest.approx(100.0)
    assert result.match("x").line == "left"


def test_equal_distance_across_targets_prefers_the_target_order():
    lines = [_line("groups", "left", 106.0),
             _line("canvas", "left", 100.0)]
    result = snap.snap_rect(
        _rect(x=103.0),
        {"groups": {"left"}, "canvas": {"left"}}, 8.0, lines)
    assert result.x == pytest.approx(100.0)
    assert result.match("x").target == "canvas"


def test_nothing_in_range_leaves_the_rect_alone():
    lines = [_line("containers", "left", 100.0)]
    result = snap.snap_rect(_rect(x=120.0), _one("containers", "left"),
                            8.0, lines)
    assert result.x == pytest.approx(120.0)
    assert result.matches == ()


def test_the_threshold_is_inclusive_and_bounded():
    lines = [_line("containers", "left", 100.0)]
    at = snap.snap_rect(_rect(x=108.0), _one("containers", "left"), 8.0, lines)
    past = snap.snap_rect(_rect(x=108.01), _one("containers", "left"),
                          8.0, lines)
    assert at.x == pytest.approx(100.0)
    assert past.x == pytest.approx(108.01)
    zero = snap.snap_rect(_rect(x=100.0), _one("containers", "left"),
                          0.0, lines)
    assert zero.matches == ()


def test_axes_are_independent():
    lines = [_line("canvas", "left", 100.0), _line("canvas", "top", 50.0)]
    rect = _rect(x=105.0, y=55.0)
    both = snap.snap_rect(rect, _one("canvas", "left", "top"), 8.0, lines)
    assert (both.x, both.y) == pytest.approx((100.0, 50.0))
    x_only = snap.snap_rect(rect, _one("canvas", "left"), 8.0, lines)
    assert (x_only.x, x_only.y) == pytest.approx((100.0, 55.0))
    y_only = snap.snap_rect(rect, _one("canvas", "top"), 8.0, lines)
    assert (y_only.x, y_only.y) == pytest.approx((105.0, 50.0))


def test_center_and_edges_all_match_the_same_target_line():
    lines = [_line("containers", "left", 100.0)]
    left = snap.snap_rect(_rect(x=104.0), _one("containers", "left"),
                          8.0, lines)
    center = snap.snap_rect(_rect(x=84.0), _one("containers", "left"),
                            8.0, lines)
    right = snap.snap_rect(_rect(x=64.0), _one("containers", "left"),
                           8.0, lines)
    assert left.x == pytest.approx(100.0)
    assert center.x == pytest.approx(80.0)
    assert right.x == pytest.approx(60.0)
    assert left.match("x").dragged == "left"
    assert center.match("x").dragged == "horizontal_center"
    assert right.match("x").dragged == "right"


def test_lines_for_rect_has_the_six_named_lines():
    lines = snap.lines_for_rect(_rect(x=10, y=20, width=100, height=50),
                                "groups")
    values = {(line.target, line.line): line.value for line in lines}
    assert values == {
        ("groups", "left"): 10.0,
        ("groups", "right"): 110.0,
        ("groups", "horizontal_center"): 60.0,
        ("groups", "top"): 20.0,
        ("groups", "bottom"): 70.0,
        ("groups", "vertical_center"): 45.0,
    }
    assert {line.axis for line in lines if line.line in ("left", "right",
                                                         "horizontal_center")} == {"x"}


def test_normalize_options_drops_unknown_and_accepts_mappings():
    clean = snap.normalize_options({
        "canvas": {"left": True, "bogus": True},
        "groups": ["top", "nope"],
        "nope": ["left"],
    })
    assert clean["canvas"] == frozenset({"left"})
    assert clean["containers"] == frozenset()
    assert clean["groups"] == frozenset({"top"})
    assert set(clean) == set(snap.SNAP_TARGETS)
    assert snap.default_options() == {
        target: set(snap.SNAP_LINES) for target in snap.SNAP_TARGETS}
