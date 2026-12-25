"""Schema coverage for stored border.draw tracks converting on load (AN9).

The independent property-track system is gone: a stored
`animation.properties["border.draw"]` converts into the equivalent
per-phase slot (`border_draw_in`/`border_draw_out`) during normalize,
with direction, from/to, duration and easing carried over, and no
`properties` key survives. Unknown tracks are dropped with a note
instead of being preserved for a newer renderer, because there is no
second channel left for them to live in.
"""

from __future__ import annotations

import copy

from core import theme_schema as schema


def _theme(properties):
    return {
        "schema_version": 2,
        "name": "property_probe",
        "kind": "scripture",
        "canvas": {"width": 1920, "height": 1080},
        "containers": [{
            "id": "main",
            "visible": True,
            "width": 640,
            "height": 360,
            "position": {"anchor": "center"},
            "border": {"width": 2, "style": "solid", "color": "#ff00ff"},
            "animation": {"properties": copy.deepcopy(properties)},
            "blocks": {"text": {"visible": True, "size": 48}},
        }],
    }


def _resolve(properties):
    resolved, report = schema.normalize_theme(
        _theme(properties), kind="scripture", name="property_probe")
    anim = resolved["containers"][0].get("animation", {})
    return anim, report


def test_border_draw_converts_with_defaults():
    anim, _report = _resolve({
        "border.draw": {"phase": "entry", "direction": "clockwise"},
    })

    assert "properties" not in anim
    entry = anim["entry"]
    assert entry["type"] == "border_draw_in"
    assert entry["direction"] == "clockwise"
    assert entry["duration_ms"] == 600
    assert entry["easing"] == "ease-out"
    assert entry["from"] == 0
    assert entry["to"] == 1


def test_border_draw_keeps_direction_and_range():
    anim, _report = _resolve({
        "border.draw": {
            "phase": "transition_in",
            "direction": "start:left counterclockwise",
            "from": 0.25,
            "to": 0.75,
            "duration_ms": 900,
        },
    })

    assert "properties" not in anim
    slot = anim["transition"]["in"]
    assert slot["type"] == "border_draw_in"
    assert slot["direction"] == "start:left counterclockwise"
    assert slot["from"] == 0.25
    assert slot["to"] == 0.75
    assert slot["duration_ms"] == 900


def test_border_draw_values_are_clamped_and_direction_falls_back():
    anim, _report = _resolve({
        "border.draw": {
            "phase": "entry",
            "direction": "sideways",
            "speed": 1,
            "from": -2,
            "to": 4,
            "duration_ms": 9000,
        },
    })

    entry = anim["entry"]
    assert entry["direction"] == "clockwise"
    assert "speed" not in entry
    assert entry["from"] == 0
    assert entry["to"] == 1
    # Slot durations clamp at the common 3000 ms maximum (AN3), not the
    # old track-only 5000.
    assert entry["duration_ms"] == 3000


def test_unknown_tracks_are_dropped_with_a_note():
    anim, report = _resolve({
        "background.fade": {
            "phase": "entry",
            "from": "#000000",
            "to": "#ffffff",
            "stops": ["#000000", "#ffffff"],
        },
    })

    assert "properties" not in anim
    assert any("property tracks are gone" in note for note in report.notes)


def test_track_without_a_phase_is_dropped():
    anim, _report = _resolve({
        "border.draw": {"direction": "clockwise"},
    })

    assert anim == {}


def test_malformed_track_id_is_dropped():
    anim, _report = _resolve({
        "border": {"phase": "entry"},
    })

    assert anim == {}
