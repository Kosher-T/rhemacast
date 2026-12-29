"""AN14 item 5: frame and real-time timing proof.

The manifest is computed from phase durations and easing only and written
before any capture. Frame proof runs with a controlled clock: virtual timers,
rAF and paused and seeked WAAPI animations share one clock. Computed style and
pixels are compared against the manifest and a mismatch fails the test. The
real-time proof runs one unpaused Play all and compares actual event times
against the same kind of manifest with a stated tolerance.
"""

from __future__ import annotations

import copy
import json
import math
import re
import time

import pytest
from PIL import ImageChops

from core import content_types
from tests.harness.an14_timing import (
    DURATIONS,
    OVERLAP_OFFSET,
    TEXTS,
    WAITS,
    build_manifest,
    controlled_driver,
    scenario_configs,
)
from tests.harness.display_page import CHROME, RENDERERS, _build_page

pytestmark = pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium")

STYLE_OPACITY_TOL = 0.02
STYLE_TRANSFORM_TOL_PX = 0.6
PIXEL_OPACITY_TOL = 0.08
OVERLAP_PIXEL_TOL = 0.25
REALTIME_TOL_MS = 160


def _page_html(renderer: str, driver: str) -> str:
    return _build_page(renderer, theme=copy.deepcopy(_default_theme()),
                       driver=driver)


def _default_theme() -> dict:
    from tests.harness.display_page import THEME
    return THEME


def _driver(configs: dict | None = None) -> str:
    prefix = ("window.__contentTypes = "
              + json.dumps(content_types.renderer_registry()) + ";\n"
              + "window.__clockErrs = [];\n"
              + "var __bg = document.createElement('style');\n"
              + "__bg.textContent = 'html,body{background:#000000 !important;}'"
              + ";\n"
              + "document.head.appendChild(__bg);\n")
    return (prefix + controlled_driver(configs)
            + "\nwindow.__run = function () {};\n")


def _matrix_y(value: str) -> tuple[float, float]:
    """Return (opacity-independent) matrix values for comparison."""
    text = str(value or "none").strip()
    if text == "none" or text == "":
        return (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", text)]
    if len(nums) == 6:
        return tuple(nums)
    if len(nums) == 16:
        return (nums[0], nums[1], nums[4], nums[5], nums[12], nums[13])
    raise AssertionError("unknown transform " + text)


def _transform_close(actual: str, expected: str,
                     tol: float = STYLE_TRANSFORM_TOL_PX) -> bool:
    a = _matrix_y(actual)
    e = _matrix_y(expected)
    return all(abs(a[i] - e[i]) <= tol for i in range(4)) and \
        abs(a[4] - e[4]) <= tol and abs(a[5] - e[5]) <= tol


def _ink_stats(image) -> dict:
    """Pixel measurement: brightest channel and ink count/centroid."""
    rgb = image.convert("RGB")
    width, height = rgb.size
    data = rgb.load()
    max_channel = 0
    count = 0
    sum_y = 0.0
    for y in range(height):
        for x in range(width):
            r, g, b = data[x, y]
            m = r if r >= g and r >= b else (g if g >= b else b)
            if m > max_channel:
                max_channel = m
            if m > 8:
                count += 1
                sum_y += y
    return {
        "max_opacity": max_channel / 255.0,
        "ink_count": count,
        "ink_centroid_y": (sum_y / count) if count else None,
    }


def _run_frame_proof(page, tmp_path, renderer: str) -> dict:
    manifest = build_manifest()
    manifest_path = tmp_path / "an14_manifest.json"
    manifest_text = json.dumps(manifest, indent=2)
    manifest_path.write_text(manifest_text, encoding="utf-8")
    before = manifest_path.read_text(encoding="utf-8")
    assert before == manifest_text

    results = {"renderer": renderer, "scenarios": {}}
    for scenario_name, scenario in manifest["scenarios"].items():
        start_info = page.eval(
            f"__startProofScenario({json.dumps(scenario_name)})")
        start_clock = float(start_info["start"])
        layout_transform = page.eval(
            "__captureProof('#stage').transform")
        captures: list = []
        for entry in scenario["entries"]:
            hold = (entry["kind"] == "phase"
                    and entry["role"] == "last")
            target = start_clock + float(entry["time_ms"])
            page.eval(f"__clockSeek({target!r}, "
                      f"{'true' if hold else 'false'})")
            cap = page.eval(
                f"__captureProof({json.dumps(entry['selector'])})")
            image = page.shot()
            ink = _ink_stats(image)
            expected = entry["expected"]
            assert cap and cap.get("found"), (
                scenario_name, entry["phase"], entry["role"],
                entry["selector"])
            # Computed style checks.
            assert abs(cap["opacity"] - expected["opacity"]) <= STYLE_OPACITY_TOL, (
                scenario_name, entry["phase"], entry["role"],
                "opacity", cap["opacity"], expected["opacity"])
            want_transform = (layout_transform
                              if expected["transform"] == "layout-unchanged"
                              else expected["transform"])
            assert _transform_close(cap["transform"], want_transform), (
                scenario_name, entry["phase"], entry["role"],
                "transform", cap["transform"], want_transform)
            assert ((cap["visibility"] != "hidden")
                    == expected["visible"]), (
                scenario_name, entry["phase"], entry["role"],
                "visibility", cap["visibility"], expected["visible"])
            assert entry["content"] in (cap.get("text") or ""), (
                scenario_name, entry["phase"], entry["role"],
                "content", cap.get("text"), entry["content"])
            # Pixel measurement checks.
            pix_tol = (OVERLAP_PIXEL_TOL
                       if scenario["order"] == "overlap"
                       and entry["kind"] == "phase"
                       else PIXEL_OPACITY_TOL)
            if expected["pixel_opacity"] is not None:
                assert abs(ink["max_opacity"]
                           - expected["pixel_opacity"]) <= pix_tol, (
                    scenario_name, entry["phase"], entry["role"],
                    "pixel", ink["max_opacity"],
                    expected["pixel_opacity"])
            if expected["reveal_visible"] is not None:
                assert cap["reveal_visible"] == expected["reveal_visible"], (
                    scenario_name, entry["phase"], entry["role"],
                    "reveal visible", cap["reveal_visible"],
                    expected["reveal_visible"])
                assert cap["reveal_total"] == expected["reveal_total"]
            captures.append({
                "entry": entry,
                "captured": {
                    "time_ms": entry["time_ms"],
                    "opacity": round(cap["opacity"], 5),
                    "transform": cap["transform"],
                    "visibility": cap["visibility"],
                    "pixel_opacity": round(ink["max_opacity"], 5),
                    "ink_count": ink["ink_count"],
                    "ink_centroid_y": ink["ink_centroid_y"],
                    "reveal_visible": cap.get("reveal_visible"),
                    "stage_scale": cap.get("stage_scale"),
                    "text": cap.get("text"),
                },
            })

        # Transform pixel movement: Entry fade_up (container scope) ink
        # centroid shifts by translate_y * stage scale relative to the last
        # Entry frame (opacity 1, translate 0).
        if scenario["scope"] == "container" and not scenario["none"] \
                and not scenario["reveal"]:
            entry_caps = [c for c in captures
                          if c["entry"]["phase"] == "entry"]
            base = next((c for c in entry_caps
                         if c["entry"]["role"] == "last"), None)
            assert base is not None
            base_y = base["captured"]["ink_centroid_y"]
            scale = base["captured"]["stage_scale"] or 0.5
            for cap in entry_caps:
                if cap["entry"]["role"] == "last":
                    continue
                if cap["entry"]["expected"]["opacity"] < 0.2:
                    continue
                actual_y = cap["captured"]["ink_centroid_y"]
                assert actual_y is not None
                expected_y = _matrix_y(
                    cap["entry"]["expected"]["transform"])[5]
                delta = actual_y - base_y
                want = expected_y * scale
                assert abs(delta - want) <= 4.5, (
                    scenario_name, cap["entry"]["role"], delta, want)

        # Reveal pixels: ink grows with visible characters.
        if scenario["reveal"]:
            entry_caps = [c for c in captures
                          if c["entry"]["phase"] == "entry"]
            last = next(c for c in entry_caps
                        if c["entry"]["role"] == "last")
            last_ink = last["captured"]["ink_count"]
            assert last_ink > 0
            for cap in entry_caps:
                want = cap["entry"]["expected"]["reveal_visible"]
                total = cap["entry"]["expected"]["reveal_total"]
                ratio = cap["captured"]["ink_count"] / float(last_ink)
                assert abs(ratio - want / float(total)) <= 0.25, (
                    scenario_name, cap["entry"]["role"], ratio,
                    want / float(total))

        results["scenarios"][scenario_name] = {
            "start_clock": start_clock,
            "captures": captures,
        }
    after = manifest_path.read_text(encoding="utf-8")
    assert after == before, "manifest was changed after capture"
    results["manifest_file"] = str(manifest_path)
    results["clock_errors"] = page.eval("window.__clockErrs")
    assert results["clock_errors"] == [], results["clock_errors"]
    return results


@pytest.mark.parametrize("renderer", RENDERERS)
def test_an14_frame_proof_manifest_and_captures(renderer, tmp_path):
    from tests.harness.webengine import chrome_session
    from websockets.sync.client import connect
    import urllib.request

    manifest = build_manifest()
    # The example from the prompt is explicit in the manifest.
    ex = manifest["entry_900ms_fade_example"]
    assert [row["frame"] for row in ex] == [1, 28, 55]
    assert ex[0]["time_ms"] == 0.0 and ex[0]["opacity"] == 0.0
    assert ex[1]["time_ms"] == 450.0
    assert 0.90 < ex[1]["opacity"] < 0.99, ex[1]
    assert ex[2]["time_ms"] == 900.0 and ex[2]["opacity"] == 1.0

    # Reuse the CDP page class from the pixel proof harness.
    from tests.test_a0_no_motion_pixels import Page

    html = _page_html(renderer, _driver())
    proc, tmp, close_session = chrome_session(window_size=(960, 540))
    ws = None
    try:
        port_file = tmp / "profile" / "DevToolsActivePort"
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and not port_file.exists():
            time.sleep(0.05)
        assert port_file.exists()
        port = port_file.read_text().splitlines()[0]
        targets = json.load(urllib.request.urlopen(
            f"http://127.0.0.1:{port}/json", timeout=5))
        target = next(t for t in targets if t["type"] == "page")
        cm = connect(target["webSocketDebuggerUrl"], open_timeout=10,
                     close_timeout=2)
        ws = cm.__enter__()
        page = Page(ws)
        page.send("Page.enable")
        page.send("Runtime.enable")
        page.send("Emulation.setDefaultBackgroundColorOverride",
                  {"color": {"r": 0, "g": 0, "b": 0, "a": 255}})
        path = tmp_path / ("proof_" + renderer.replace("/", "_") + ".html")
        path.write_text(html, encoding="utf-8")
        page.send("Page.navigate", {"url": path.as_uri()})
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if page.eval("document.readyState") == "complete":
                break
            time.sleep(0.05)
        time.sleep(0.2)
        results = _run_frame_proof(page, tmp_path, renderer)
        # Keep a compact side-by-side artifact next to the manifest.
        out = tmp_path / ("captured_" + renderer.replace("/", "_") + ".json")
        out.write_text(json.dumps(results, indent=2), encoding="utf-8")
        assert len(results["scenarios"]) == len(manifest["scenarios"])
    finally:
        if ws is not None:
            try:
                cm.__exit__(None, None, None)
            except Exception:
                pass
        close_session()


# ─── Real-time proof: one unpaused Play all ────────────────────────────────

_REALTIME = {
    "entry_ms": 300, "out_ms": 200, "in_ms": 200, "exit_ms": 150,
    "sustain_ms": 200,
}


def _realtime_manifest() -> dict:
    """Manifest for the unpaused run, computed from the same rules."""
    blank, shown = WAITS["blank"], WAITS["shown"]
    entry = _REALTIME["entry_ms"]
    out_ms, in_ms = _REALTIME["out_ms"], _REALTIME["in_ms"]
    exit_ms = _REALTIME["exit_ms"]
    schedule = []
    t = 0.0
    def add(step, duration):
        nonlocal t
        schedule.append({"step": step, "start_ms": round(t, 3),
                         "duration_ms": round(duration, 3),
                         "end_ms": round(t + duration, 3)})
        t += duration
    add("blank", blank)
    add("entry", entry)
    add("wait", shown)
    pair = out_ms + in_ms
    for name in ("transition-b", "transition-c", "transition-d"):
        add(name, pair + WAITS[name[-1]])
    add("exit", exit_ms + WAITS["exit"])
    add("restore", 0.0)
    return {
        "tolerance_ms": REALTIME_TOL_MS,
        "step_start_ms": {row["step"]: row["start_ms"] for row in schedule},
        "schedule": schedule,
        "total_ms": round(t, 3),
    }


def _realtime_driver() -> str:
    theme = {
        "schema_version": 3, "name": "an14_realtime",
        "animation_scope": "container",
        "canvas": {"width": 1920, "height": 1080,
                   "background": "transparent"},
        "motion": {"in_out": "sequential", "transition": "sequential",
                   "overlap_in_offset_ms": 0,
                   "sustain_when_cloaked": "pause",
                   "deck_steps": "out_in"},
        "containers": [{
            "id": "c1", "type": "verse", "visible": True, "layer": 1,
            "width": "100%", "height": "100%",
            "position": {"anchor": "center"}, "opacity": 1,
            "border": "4px solid #ffffff",
            "blocks": {"body": {"visible": True, "valign": "center",
                                "gap": 12},
                       "text": {"visible": True, "size": 120,
                                "color": "#ffffff", "line_height": 1.2,
                                "text_align": "center", "animation": {
                                    "entry": {
                                        "type": "fade_up",
                                        "duration_ms": _REALTIME["entry_ms"],
                                        "easing": "ease-out"},
                                    "sustain": {
                                        "type": "probe_pulse",
                                        "duration_ms": _REALTIME["sustain_ms"],
                                        "easing": "linear",
                                        "definition": {
                                            "format": 1,
                                            "id": "probe_pulse",
                                            "label": "Pulse",
                                            "role": "sustain",
                                            "elements": ["text"],
                                            "unit": "whole",
                                            "slide_eligible": True,
                                            "tracks": [
                                                {"at": 0, "opacity": 0.6},
                                                {"at": 100,
                                                 "opacity": 1.0}]}},
                                    "transition": {
                                        "out": {
                                            "type": "fade_out",
                                            "duration_ms": _REALTIME["out_ms"],
                                            "easing": "ease-out"},
                                        "in": {
                                            "type": "fade_up",
                                            "duration_ms": _REALTIME["in_ms"],
                                            "easing": "ease-out"}},
                                    "out": {
                                        "type": "fade_out",
                                        "duration_ms": _REALTIME["exit_ms"],
                                        "easing": "ease-out"}}}},
        }],
        "animations": {},
    }
    payload = {
        "action": "display", "kind": "scripture", "book": "John",
        "chapter": "11", "verse": 35, "text": TEXTS["A"],
        "reference": "", "translation": "", "deck_title": "",
        "slots": {"custom": TEXTS["A"]},
        "content_types": content_types.renderer_registry(),
        "theme_data": theme,
    }
    js = r"""
window.__rt = {started: 0, errors: []};
window.__rtRun = function () {
  window.__rt.errors = [];
  const p = __RT_PAYLOAD__;
  function copy(text) {
    const out = JSON.parse(JSON.stringify(p));
    out.text = text; out.slots = {custom: text};
    return out;
  }
  window.__rt.started = performance.now();
  previewPlayAll(copy(__RT_TEXTS__.A), copy(__RT_TEXTS__.B),
                 copy(__RT_TEXTS__.C), copy(__RT_TEXTS__.D),
                 "text", "c1");
  return window.__rt.started;
};
window.__rtState = function () {
  return {now_ms: performance.now() - window.__rt.started,
          state: previewPlayAllState(),
          text: (function () {
            const el = document.getElementById("rc-cont-c1");
            return el ? el.textContent : "";
          })(),
          visible: (function () {
            const el = document.getElementById("rc-cont-c1");
            return el ? !el.classList.contains("hidden") : false;
          })()};
};
window.__run = function () {};
"""
    return (js.replace("__RT_PAYLOAD__", json.dumps(payload))
              .replace("__RT_TEXTS__", json.dumps(TEXTS)))


def test_an14_realtime_proof_one_unpaused_run(tmp_path):
    from tests.harness.webengine import chrome_session
    from websockets.sync.client import connect
    import urllib.request
    from tests.test_a0_no_motion_pixels import Page

    manifest = _realtime_manifest()
    manifest_path = tmp_path / "an14_realtime_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2),
                             encoding="utf-8")
    before = manifest_path.read_text(encoding="utf-8")

    prefix = ("window.__contentTypes = "
              + json.dumps(content_types.renderer_registry()) + ";\n"
              + "var __bg = document.createElement('style');\n"
              + "__bg.textContent = 'html,body{background:#000000 !important;}'"
              + ";\n"
              + "document.head.appendChild(__bg);\n")
    html = _page_html("display/display.js", prefix + _realtime_driver())
    proc, tmp, close_session = chrome_session(window_size=(960, 540))
    ws = None
    try:
        port_file = tmp / "profile" / "DevToolsActivePort"
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and not port_file.exists():
            time.sleep(0.05)
        assert port_file.exists()
        port = port_file.read_text().splitlines()[0]
        targets = json.load(urllib.request.urlopen(
            f"http://127.0.0.1:{port}/json", timeout=5))
        target = next(t for t in targets if t["type"] == "page")
        cm = connect(target["webSocketDebuggerUrl"], open_timeout=10,
                     close_timeout=2)
        ws = cm.__enter__()
        page = Page(ws)
        page.send("Page.enable")
        page.send("Runtime.enable")
        page.send("Emulation.setDefaultBackgroundColorOverride",
                  {"color": {"r": 0, "g": 0, "b": 0, "a": 255}})
        path = tmp_path / "realtime.html"
        path.write_text(html, encoding="utf-8")
        page.send("Page.navigate", {"url": path.as_uri()})
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if page.eval("document.readyState") == "complete":
                break
            time.sleep(0.05)
        time.sleep(0.2)
        wall0 = time.monotonic()
        page.eval("__rtRun()")
        final = None
        deadline = wall0 + 24.0
        while time.monotonic() < deadline:
            final = page.eval("__rtState()")
            if final and final["state"]["active"] is False \
                    and "restore" in final["state"]["events"]:
                break
            time.sleep(0.05)
        wall_elapsed_ms = (time.monotonic() - wall0) * 1000.0
        assert final is not None
        state = final["state"]
        assert state["active"] is False, state
        assert state["events"] == [
            "blank", "entry", "wait", "transition-b", "transition-c",
            "transition-d", "exit", "restore"], state
        # Actual event start and end times from the page timeline against
        # the manifest. Each event ends when the next starts; the last event
        # (restore) ends at the page clock reading when active became false.
        events = state["events"]
        actual = {row["step"]: row["at_ms"] for row in state["timeline"]}
        actual_ends = {}
        for index, step in enumerate(events):
            if index + 1 < len(events):
                actual_ends[step] = actual[events[index + 1]]
            else:
                actual_ends[step] = final["now_ms"]
        tol = manifest["tolerance_ms"]
        rows = {row["step"]: row for row in manifest["schedule"]}
        diffs = {}
        for step in events:
            if step not in rows:
                continue
            row = rows[step]
            start_diff = actual[step] - row["start_ms"]
            end_diff = actual_ends[step] - row["end_ms"]
            diffs[step] = {
                "expected_start_ms": row["start_ms"],
                "actual_start_ms": actual[step],
                "start_diff_ms": round(start_diff, 2),
                "expected_end_ms": row["end_ms"],
                "actual_end_ms": round(actual_ends[step], 2),
                "end_diff_ms": round(end_diff, 2),
            }
            assert abs(start_diff) <= tol, (step, start_diff, tol, diffs)
            assert abs(end_diff) <= tol, (step, end_diff, tol, diffs)
        # Total wall time covers restore + one browser poll.
        total_diff = wall_elapsed_ms - manifest["total_ms"]
        assert abs(total_diff) <= tol + 100, (
            wall_elapsed_ms, manifest["total_ms"])
        assert manifest_path.read_text(encoding="utf-8") == before
        log = {
            "tolerance_ms": tol,
            "manifest": manifest,
            "actual_events_ms": actual,
            "actual_ends_ms": {k: round(v, 2)
                               for k, v in actual_ends.items()},
            "diff": diffs,
            "wall_elapsed_ms": round(wall_elapsed_ms, 2),
            "total_diff_ms": round(total_diff, 2),
        }
        out = tmp_path / "an14_realtime_captured.json"
        out.write_text(json.dumps(log, indent=2), encoding="utf-8")
        assert final["visible"] is True
        assert TEXTS["A"] in final["text"]
    finally:
        if ws is not None:
            try:
                cm.__exit__(None, None, None)
            except Exception:
                pass
        close_session()
