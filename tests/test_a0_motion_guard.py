"""Guard: the display renderers may only move through theme-driven paths.

Scans both JS copies for the mechanisms that can make something change over
time (rAF, timers, WAAPI, inline CSS animation/transition, injected
keyframes). Every hit must be on the explicit allowlist below with a reason;
a new hit fails with the rule spelled out. A hit inside a nested helper is
attributed to the nearest top-level function (the file declares them at
column 0).

The runtime half of the same rule is standing too:
tests/test_a0_no_motion_dom.py (no animations, no transitions, no stray rAF or
timer, a stable DOM after the first frame) and
tests/test_a0_no_motion_pixels.py (real frame captures: a hard cut is one
frame, a real fade is many).

The audit behind the allowlist is docs/A0_animation_audit.md.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RENDERERS = ["display/display.js", "ui/widgets/display_view.py"]

MECHANISMS = {
    "rAF": re.compile(r"requestAnimationFrame\s*\("),
    "setTimeout": re.compile(r"\bsetTimeout\s*\("),
    "setInterval": re.compile(r"\bsetInterval\s*\("),
    "WAAPI": re.compile(r"\.animate\s*\("),
    "inline animation": re.compile(r"\.style\.animation\s*="),
    "inline transition": re.compile(r"\.style\.transition\w*\s*="),
    "keyframes": re.compile(r"@keyframes"),
}

_TOP_LEVEL = re.compile(r"^(?:async\s+)?function\s+([\w$]+)|^const\s+([\w$]+)\s*=")

#: Explicit allowlist: top-level function -> (mechanisms, why).
#: "theme" entries play motion the theme asked for; "not motion" entries are
#: scheduling, layout or network work that never interpolates a visual.
ALLOWED = {
    "connect": ({"setTimeout"},
                "not motion: WebSocket reconnect"),
    "_scheduleBorderShadowSync": ({"rAF"},
                                  "not motion: one-shot layout sync"),
    "_rcStartHeartbeat": ({"setInterval"},
                          "not motion: preview idle repaint"),
    "_rcTick": ({"rAF"}, "not motion: preview paint coalescing"),
    "_rcWake": ({"rAF"}, "not motion: preview paint coalescing"),
    "applyThemeNow": ({"rAF"}, "not motion: preview paint coalescing"),
    "refreshPayload": ({"rAF"}, "not motion: waits two frames for a refresh"),
    "refreshClear": ({"rAF"}, "not motion: waits two frames for a refresh"),
    "_injectAnimStyle": ({"keyframes"},
                         "theme: v1 raw payload fallback only"),
    "_applyAnimation": ({"inline animation"},
                        "theme: v1 raw payload fallback only"),
    "_playReveal": ({"rAF", "setTimeout", "setInterval"},
                    "theme: reveal (typewriter) ticks, finish and cursor blink"),
    "_playElementAnimation": ({"WAAPI"}, "theme: resolved keyframes"),
    "_applyBorderDrawOverlay": ({"WAAPI", "setTimeout"},
                                "theme: border draw and its cleanup"),
    "_runOverlapPair": ({"setTimeout"}, "theme: overlap offset and finish"),
    "_runExitAnimation": ({"setTimeout"}, "theme: exit phase gate"),
    "_scheduleSustain": ({"setTimeout"}, "theme: sustain delay"),
    "handlePayload": ({"setTimeout", "inline animation"},
                      "theme: in phase gate and v1 clear"),
    "_previewDoneAfter": ({"setTimeout"},
                          "theme: designer preview replay"),
    "previewReplay": ({"setTimeout"}, "theme: designer preview replay"),
    "_previewLoopStep": ({"setTimeout"},
                         "theme: designer preview focused-phase loop (AN7)"),
    "_previewLoopTransition": ({"setTimeout"},
                               "theme: designer preview transition pair (AN7)"),
    "_playAllFilter": ({"setTimeout"},
                       "theme: designer preview Play All filters (AN7)"),
    "_playAllRun": ({"setTimeout"},
                    "theme: designer preview Play All steps (AN7)"),
}


def _renderer_js(rel_path: str) -> str:
    src = (ROOT / rel_path).read_text(encoding="utf-8")
    if rel_path.endswith(".py"):
        html = src.split('_DISPLAY_HTML = r"""', 1)[1].split('"""', 1)[0]
        return "\n".join(re.findall(r"<script>(.*?)</script>", html, re.S))
    return src


def _hits(rel_path: str, js: str = ""):
    lines = (js or _renderer_js(rel_path)).splitlines()
    owner = ""
    for index, line in enumerate(lines):
        found = _TOP_LEVEL.match(line)
        if found:
            owner = found.group(1) or found.group(2)
        stripped = line.strip()
        if stripped.startswith(("//", "*", "/*")):
            continue
        for name, pattern in MECHANISMS.items():
            if pattern.search(line):
                yield owner, name, index + 1, stripped


def _problems(renderer, js=""):
    problems = []
    for owner, mechanism, line, text in _hits(renderer, js):
        allowed = ALLOWED.get(owner)
        if allowed is not None and mechanism in allowed[0]:
            continue
        where = f"an allowlisted entry point" if allowed else "no allowlist"
        problems.append(
            f"{renderer}:{line} [{mechanism}] in {owner or '<module>'}: {text}"
            f"\n    ({where} covers this mechanism)")
    return problems


@pytest.mark.parametrize("renderer", RENDERERS)
def test_only_allowlisted_entry_points_can_move_the_display(renderer):
    problems = _problems(renderer)
    assert not problems, (
        "The display renderers may only move what the theme asks for.\n"
        "Every rAF, timer, WAAPI call, inline CSS animation/transition or "
        "injected keyframe must either play a theme value (a theme-driven "
        "entry point) or be provably not motion, and both must be listed in "
        "ALLOWED in this test with a reason.\n"
        "If this hit is real motion, remove it or make it theme-driven "
        "(docs/A0_animation_audit.md). If it is not motion, add it to "
        "ALLOWED with a one-line reason.\n\n" + "\n".join(problems))


@pytest.mark.parametrize("renderer", RENDERERS)
def test_the_guard_flags_an_injected_hit(renderer):
    """A guard that cannot fail proves nothing."""
    js = (_renderer_js(renderer)
          + "\nfunction sneaky() { setTimeout(function () {}, 10); }\n")
    problems = _problems(renderer, js)
    assert problems and any("sneaky" in row for row in problems), problems


@pytest.mark.parametrize("renderer", RENDERERS)
def test_the_allowlist_has_no_stale_entries(renderer):
    """Every allowlist entry still names a real hit (keeps it honest)."""
    seen = {(owner, mechanism) for owner, mechanism, _line, _text
            in _hits(renderer)}
    stale = [(owner, mechanism) for owner, (mechanisms, _why)
             in ALLOWED.items() for mechanism in mechanisms
             if (owner, mechanism) not in seen]
    # The two copies are the same code, so the same entries are live in both.
    assert stale == [], stale
