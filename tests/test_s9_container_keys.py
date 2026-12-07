"""S9: the container autosize keys that survive load, normalize and save.

The R3 aspect keys (autoOrder, aspectLock, aspectRatio, ratioLimit) are gone;
`grow_order` is the one growth key, defaulting to height-first.
"""
from __future__ import annotations

import copy
import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import theme_schema as schema  # noqa: E402


def _c(extra=None):
    base = {"id": "c1", "label": "c", "visible": True, "layer": 0,
            "width": 100, "height": 100, "blocks": {}, "type": "none",
            "position": {"mode": "canvas", "anchor": "top_left",
                         "canvas": {"x": 0, "y": 0}}}
    base.update(extra or {})
    return base


def _theme(containers, groups=None):
    return {"kind": "scripture", "canvas": {"width": 1920, "height": 1080},
            "containers": containers, "groups": groups or {}}


def test_grow_order_round_trips_and_defaults():
    for value in ("height-first", "width-first", "keep-ratio"):
        n1, rep1 = schema.normalize_theme(_theme([_c({"grow_order": value})]))
        assert n1["containers"][0]["grow_order"] == value
        assert not any("ignoring unknown container keys" in note
                       for note in rep1.notes), rep1.notes
        n2, _ = schema.normalize_theme(json.loads(json.dumps(n1)))
        assert n2["containers"][0]["grow_order"] == value
    n, _ = schema.normalize_theme(_theme([_c()]))
    assert n["containers"][0]["grow_order"] == "height-first"
    n, rep = schema.normalize_theme(_theme([_c({"grow_order": "sideways"})]))
    assert n["containers"][0]["grow_order"] == "height-first"
    assert rep.warnings, "an unknown value must be reported"


def test_dead_aspect_keys_are_not_revived():
    dead = {"autoOrder": "height-first", "aspectLock": True,
            "aspectRatio": 1.5, "ratioLimit": "continue"}
    n, rep = schema.normalize_theme(_theme([_c(dead)]))
    out = n["containers"][0]
    for key in dead:
        assert key not in out, key
    notes = [note for note in rep.notes if "ignoring unknown" in note]
    assert notes and all("grow_order" not in note for note in notes), notes


def test_old_files_without_keys_identical_rects():
    from ui.widgets.theme_designer import container_geometry as g
    conts = [_c(), _c({"id": "c2", "position": {
        "mode": "edge", "anchor": "top_left",
        "edge": {"target": "c1", "anchor": "top_left",
                 "targetPoint": "top_left", "x": 10, "y": 10,
                 "unit": "px"}}})]
    base = g.resolve_scene(conts, (1920.0, 1080.0), styles={})
    n, _ = schema.normalize_theme(_theme(copy.deepcopy(conts)))
    after = g.resolve_scene(n["containers"], (1920.0, 1080.0),
                            styles=n.get("groups", {}))
    assert base == after


def test_group_keys_and_targetKind_survive():
    conts = [_c(),
             _c({"id": "c2", "position": {
                 "mode": "edge", "anchor": "top_left",
                 "edge": {"target": "c1", "targetKind": "group",
                          "anchor": "top_left", "targetPoint": "top_left",
                          "x": 0, "y": 0, "unit": "px"}}})]
    groups = {"c1": {"positionDriver": "group",
                     "position": {"mode": "canvas", "anchor": "top_left",
                                  "canvas": {"x": 5, "y": 5}}}}
    n, rep = schema.normalize_theme(_theme(copy.deepcopy(conts), groups))
    assert n["groups"]["c1"]["positionDriver"] == "group"
    assert n["groups"]["c1"]["position"]["canvas"]["x"] == 5
    assert n["containers"][1]["position"]["edge"]["targetKind"] == "group"
    dropped = [note for note in rep.notes if "ignoring unknown" in note]
    assert not dropped, dropped
