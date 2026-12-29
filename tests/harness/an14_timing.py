"""AN14 item 5: deterministic timing manifest and controlled clock.

The manifest is computed from phase durations and easing only, before any
capture runs. Captured computed styles and pixels are compared against it and
never written back into it.
"""

from __future__ import annotations

import copy
import math

FPS = 60
FRAME_MS = 1000.0 / FPS
EASE_OUT = (0.16, 1.0, 0.3, 1.0)

DURATIONS = {
    "entry": 900,
    "tour": 600,
    "tin": 600,
    "exit": 450,
    "sustain": 400,
}
OVERLAP_OFFSET = 300
TEXTS = {"A": "AAAA", "B": "BBBBBB", "C": "CCCCCCCC", "D": "DDDDDDDDDD"}
WAITS = {
    "blank": 1000,
    "shown": 2000,
    "b": 2000,
    "c": 2000,
    "d": 2000,
    "exit": 2000,
}


def ease(progress: float, name: str = "ease-out") -> float:
    p = max(0.0, min(1.0, float(progress)))
    if name == "linear":
        return p
    if name != "ease-out":
        raise ValueError(name)
    x1, y1, x2, y2 = EASE_OUT
    lo, hi = 0.0, 1.0
    for _ in range(80):
        t = (lo + hi) / 2.0
        x = 3 * (1 - t) ** 2 * t * x1 + 3 * (1 - t) * t * t * x2 + t ** 3
        if x < p:
            lo = t
        else:
            hi = t
    t = (lo + hi) / 2.0
    return 3 * (1 - t) ** 2 * t * y1 + 3 * (1 - t) * t * t * y2 + t ** 3


def _fade_in(duration: int, easing: str = "ease-out") -> dict:
    return {"type": "fade_in", "duration_ms": duration, "easing": easing}


def _fade_out(duration: int, easing: str = "ease-out") -> dict:
    return {"type": "fade_out", "duration_ms": duration, "easing": easing}


def _fade_up(duration: int, easing: str = "ease-out") -> dict:
    return {"type": "fade_up", "duration_ms": duration, "easing": easing}


def _pulse(duration: int = DURATIONS["sustain"]) -> dict:
    return {
        "type": "probe_pulse", "duration_ms": duration, "easing": "linear",
        "definition": {
            "format": 1, "id": "probe_pulse", "label": "Pulse",
            "role": "sustain", "elements": ["text"], "unit": "whole",
            "slide_eligible": True,
            "tracks": [{"at": 0, "opacity": 0.6},
                       {"at": 100, "opacity": 1.0}],
        },
    }


def _typewriter(duration: int) -> dict:
    return {"type": "typewriter", "duration_ms": duration,
            "easing": "linear", "reveal": "char", "fade_ms": 120}


def _theme(scope: str, order: str, slots: dict) -> dict:
    motion = {"in_out": "sequential", "transition": order,
              "overlap_in_offset_ms": OVERLAP_OFFSET,
              "sustain_when_cloaked": "pause", "deck_steps": "out_in"}
    containers = [{
        "id": "c1", "type": "verse", "visible": True, "layer": 1,
        "width": "100%", "height": "100%", "position": {"anchor": "center"},
        "opacity": 1, "border": "0px solid #ffffff",
        "blocks": {"body": {"visible": True, "valign": "center", "gap": 12},
                   "text": {"visible": True, "size": 120,
                            "color": "#ffffff", "line_height": 1.2,
                            "text_align": "center", "animation": slots}},
    }]
    theme = {
        "schema_version": 3, "name": "an14_proof_" + scope + "_" + order,
        "animation_scope": scope,
        "canvas": {"width": 1920, "height": 1080,
                   "background": "transparent"},
        "motion": motion,
        "containers": containers,
        "animations": {},
    }
    if scope == "slide":
        theme["containers"][0]["blocks"]["text"].pop("animation", None)
        theme["slide_animation"] = slots
    return theme


def scenario_configs() -> dict:
    """Theme and payloads per scenario. Shared by manifest and page driver."""
    configs: dict = {}
    for scope in ("container", "slide"):
        for order in ("sequential", "overlap"):
            if scope == "container":
                slots = {
                    "entry": _fade_up(DURATIONS["entry"]),
                    "sustain": _pulse(),
                    "transition": {
                        "out": _fade_out(DURATIONS["tour"]),
                        "in": _fade_up(DURATIONS["tin"]),
                    },
                    "out": _fade_out(DURATIONS["exit"]),
                }
            else:
                slots = {
                    "entry": _fade_in(DURATIONS["entry"]),
                    "sustain": _pulse(),
                    "transition": {
                        "out": _fade_out(DURATIONS["tour"]),
                        "in": _fade_in(DURATIONS["tin"]),
                    },
                    "out": _fade_out(DURATIONS["exit"]),
                }
            theme = _theme(scope, order, slots)
            configs[f"{scope}_{order}"] = {
                "scope": scope, "order": order, "none": False,
                "reveal": False, "theme": theme,
                "texts": TEXTS,
            }
    none_slots = {"entry": None, "sustain": None,
                  "transition": {"out": None, "in": None}, "out": None}
    configs["all_none"] = {
        "scope": "container", "order": "sequential", "none": True,
        "reveal": False,
        "theme": _theme("container", "sequential", copy.deepcopy(none_slots)),
        "texts": TEXTS,
    }
    reveal_slots = {
        "entry": _typewriter(DURATIONS["entry"]),
        "sustain": None,
        "transition": {"out": None, "in": None},
        "out": None,
    }
    configs["container_reveal"] = {
        "scope": "container", "order": "sequential", "none": False,
        "reveal": True,
        "theme": _theme("container", "sequential", reveal_slots),
        "texts": {"A": "REVEALED", "B": TEXTS["B"], "C": TEXTS["C"],
                  "D": TEXTS["D"]},
    }
    return configs


def _sustain_opacity(elapsed_ms: float) -> float:
    dur = DURATIONS["sustain"]
    progress = (max(0.0, elapsed_ms) % dur) / dur
    return 0.6 + 0.4 * ease(progress, "linear")


def _transform(opacity: float, y: float | None = None) -> str:
    if y is None or abs(y) < 1e-9:
        return "none"
    return f"matrix(1, 0, 0, 1, 0, {y:.4f})"


def _frame_entry(phase: str, role: str, t_ms: float, phase_ms: float,
                 content: str, selector: str, opacity: float,
                 transform: str, *, visible: bool = True,
                 pixel_opacity: float | None = None,
                 reveal_count: int | None = None,
                 reveal_total: int | None = None) -> dict:
    return {
        "kind": "phase", "phase": phase, "role": role,
        "time_ms": round(t_ms, 4),
        "frame": int(math.floor(t_ms * FPS / 1000.0 + 1e-9)) + 1,
        "phase_ms": round(phase_ms, 4),
        "content": content, "selector": selector,
        "expected": {
            "opacity": round(opacity, 5),
            "transform": transform,
            "visible": bool(visible),
            "pixel_opacity": round(
                opacity if pixel_opacity is None else pixel_opacity, 5),
            "reveal_visible": reveal_count,
            "reveal_total": reveal_total,
        },
    }


def _wait_entry(label: str, t_ms: float, content: str, selector: str,
                opacity: float, transform: str = "none", *,
                visible: bool = True, pixel_opacity: float | None = None) -> dict:
    return {
        "kind": "wait", "phase": "wait_" + label, "role": "wait-sample",
        "time_ms": round(t_ms, 4),
        "frame": int(math.floor(t_ms * FPS / 1000.0 + 1e-9)) + 1,
        "phase_ms": round(t_ms, 4),
        "content": content, "selector": selector,
        "expected": {
            "opacity": round(opacity, 5),
            "transform": transform,
            "visible": bool(visible),
            "pixel_opacity": round(
                opacity if pixel_opacity is None else pixel_opacity, 5),
            "reveal_visible": None,
            "reveal_total": None,
        },
    }


def _phase_frames(entries: list, phase: str, content: str, selector: str,
                  start: float, duration: float, fn, *,
                  reveal_text: str | None = None, include_last: bool = True):
    roles = (("first", 0.0), ("quarter", 0.25), ("middle", 0.5),
             ("three-quarter", 0.75))
    if include_last:
        roles = roles + (("last", 1.0),)
    total = (len([c for c in reveal_text if not c.isspace()])
             if reveal_text is not None else None)
    for role, p in roles:
        ms = duration * p
        opacity, transform, visible, pixel, reveal = fn(p)
        entries.append(_frame_entry(
            phase, role, start + ms, ms, content, selector, opacity,
            transform, visible=visible, pixel_opacity=pixel,
            reveal_count=reveal, reveal_total=total))
    return roles


def _reveal_count(text: str, elapsed_ms: float, spread_ms: float) -> int:
    # Fade reveal: unit i starts at i * D / (N - 1) and counts as shown
    # once its start has passed (opacity > 0). Whitespace is not a unit.
    units = [c for c in text if not c.isspace()]
    n = len(units)
    if n == 0:
        return 0
    if n == 1:
        return 1 if elapsed_ms > 0 else 0
    return sum(1 for i in range(n) if i * spread_ms / (n - 1) < elapsed_ms)


def _scenario_manifest(name: str, cfg: dict, configs: dict) -> dict:
    scope = cfg["scope"]
    order = cfg["order"]
    none = cfg["none"]
    reveal = cfg["reveal"]
    texts = cfg["texts"]
    target = "#stage" if scope == "slide" else "#rc-cont-c1 .verse-text"
    hidden_selector = "#stage" if scope == "slide" else "#rc-cont-c1"
    if reveal:
        target = "#rc-cont-c1 .verse-text"

    # A reveal runs Duration plus its fade time (120 ms here).
    entry_dur = 0 if none else DURATIONS["entry"] + (120 if reveal else 0)
    entry_start = float(WAITS["blank"])
    wait1_start = entry_start + entry_dur
    t_b = wait1_start + WAITS["shown"]

    def pair(start: float):
        if none:
            out_dur = in_dur = 0
            out_start = in_start = start
            end = start
        else:
            out_dur = DURATIONS["tour"] if not reveal else 0
            in_dur = DURATIONS["tin"] if not reveal else 0
            out_start = start
            if order == "overlap" and out_dur:
                in_start = start + OVERLAP_OFFSET
                end = max(start + out_dur, in_start + in_dur)
            else:
                in_start = start + out_dur
                end = in_start + in_dur
        return out_start, out_dur, in_start, in_dur, end

    out_b, out_dur_b, in_b, in_dur_b, end_b = pair(t_b)
    wait_b_start = end_b
    t_c = wait_b_start + WAITS["b"]
    out_c, out_dur_c, in_c, in_dur_c, end_c = pair(t_c)
    wait_c_start = end_c
    t_d = wait_c_start + WAITS["c"]
    out_d, out_dur_d, in_d, in_dur_d, end_d = pair(t_d)
    wait_d_start = end_d
    t_exit = wait_d_start + WAITS["d"]
    exit_dur = 0 if (none or reveal) else DURATIONS["exit"]
    exit_start = t_exit
    wait_exit_start = exit_start + exit_dur
    restore_t = wait_exit_start + WAITS["exit"]

    entries: list = []
    schedule = [
        {"step": "blank", "start_ms": 0, "duration_ms": WAITS["blank"]},
        {"step": "entry", "start_ms": entry_start, "duration_ms": entry_dur},
        {"step": "wait", "start_ms": wait1_start,
         "duration_ms": WAITS["shown"]},
        {"step": "transition-b", "start_ms": t_b,
         "duration_ms": out_dur_b + in_dur_b if order == "sequential"
         else (max(out_dur_b, OVERLAP_OFFSET + in_dur_b)
               if out_dur_b else 0)},
        {"step": "transition-c", "start_ms": t_c,
         "duration_ms": out_dur_c + in_dur_c if order == "sequential"
         else (max(out_dur_c, OVERLAP_OFFSET + in_dur_c)
               if out_dur_c else 0)},
        {"step": "transition-d", "start_ms": t_d,
         "duration_ms": out_dur_d + in_dur_d if order == "sequential"
         else (max(out_dur_d, OVERLAP_OFFSET + in_dur_d)
               if out_dur_d else 0)},
        {"step": "exit", "start_ms": exit_start, "duration_ms": exit_dur},
        {"step": "restore", "start_ms": restore_t, "duration_ms": 0},
    ]
    for row in schedule:
        row["start_ms"] = round(row["start_ms"], 4)
        row["duration_ms"] = round(row["duration_ms"], 4)
        row["end_ms"] = round(row["start_ms"] + row["duration_ms"], 4)

    def add_transition(prefix: str, start: float, out_start: float,
                       out_dur: float, in_start: float, in_dur: float,
                       old_text: str, new_text: str):
        if out_dur <= 0 and in_dur <= 0:
            return
        out_selector = target
        if scope == "slide":
            out_selector = (".rc-overlap-layer"
                            if order == "overlap" and out_dur else "#stage")
        else:
            out_selector = (".rc-overlap-layer .verse-text"
                            if order == "overlap" and out_dur
                            else target)
        in_selector = target
        if out_dur > 0:
            _phase_frames(
                entries, f"transition-{prefix}-out", old_text,
                out_selector, out_start, out_dur,
                lambda p: (1.0 - ease(p), "none", True,
                           1.0 - ease(p), None))
        if in_dur > 0:
            if scope == "slide":
                fn = lambda p: (ease(p), "none", True, ease(p), None)
            else:
                fn = lambda p: (ease(p),
                                _transform(ease(p), 20.0 * (1.0 - ease(p))),
                                True, ease(p), None)
            _phase_frames(entries, f"transition-{prefix}-in", new_text,
                          in_selector, in_start, in_dur, fn)

    # Entry phase.
    if entry_dur > 0:
        if reveal:
            # The proof payload renders verse 35, so the reveal text is the
            # verse number prefix plus the content.
            reveal_full = "35 " + texts["A"]

            def entry_fn(p):
                return (1.0, "none", True, 1.0,
                        _reveal_count(reveal_full, p * entry_dur,
                                      DURATIONS["entry"]))
            _phase_frames(entries, "entry", texts["A"], target, entry_start,
                          entry_dur, entry_fn, reveal_text=reveal_full)
        elif scope == "slide":
            _phase_frames(
                entries, "entry", texts["A"], target, entry_start,
                entry_dur,
                lambda p: (ease(p), "none", True, ease(p), None))
        else:
            _phase_frames(
                entries, "entry", texts["A"], target, entry_start,
                entry_dur,
                lambda p: (ease(p),
                           _transform(ease(p), 20.0 * (1.0 - ease(p))),
                           True, ease(p), None))

    # Transition phases B, C, D.
    add_transition("b", t_b, out_b, out_dur_b, in_b, in_dur_b,
                   texts["A"], texts["B"])
    add_transition("c", t_c, out_c, out_dur_c, in_c, in_dur_c,
                   texts["B"], texts["C"])
    add_transition("d", t_d, out_d, out_dur_d, in_d, in_dur_d,
                   texts["C"], texts["D"])

    # Exit phase.
    if exit_dur > 0:
        _phase_frames(
            entries, "exit", texts["D"], target, exit_start, exit_dur,
            lambda p: (1.0 - ease(p), "none", True, 1.0 - ease(p), None))

    # One sample inside each wait.
    blank_opacity = 1.0 if scope == "slide" else 0.0
    blank_selector = hidden_selector
    entries.append(_wait_entry(
        "blank", WAITS["blank"] / 2.0, texts["A"], blank_selector,
        blank_opacity, visible=False, pixel_opacity=0.0))

    # Sustain samples: the new Sustain starts at Entry for the shown wait,
    # and at target arrival (incoming start sequential, transition start
    # overlap) for transition waits.
    sustain_active = not none and not reveal
    shown_opacity = (_sustain_opacity(
        entry_dur + WAITS["shown"] / 2.0) if sustain_active else 1.0)
    entries.append(_wait_entry(
        "shown", wait1_start + WAITS["shown"] / 2.0, texts["A"], target,
        shown_opacity, pixel_opacity=shown_opacity))

    for label, wstart, t_pair, out_start, out_dur, in_start, in_dur, text in (
        ("b", wait_b_start, t_b, out_b, out_dur_b, in_b, in_dur_b,
         texts["B"]),
        ("c", wait_c_start, t_c, out_c, out_dur_c, in_c, in_dur_c,
         texts["C"]),
        ("d", wait_d_start, t_d, out_d, out_dur_d, in_d, in_dur_d,
         texts["D"]),
    ):
        sample_t = wstart + WAITS[label] / 2.0
        if sustain_active:
            slot_start = out_start if order == "overlap" else in_start
            op = _sustain_opacity(sample_t - slot_start)
        else:
            op = 1.0
        entries.append(_wait_entry(
            label, sample_t, text, target, op, pixel_opacity=op))

    entries.append(_wait_entry(
        "exit", wait_exit_start + WAITS["exit"] / 2.0, texts["D"],
        hidden_selector, 0.0, visible=False, pixel_opacity=0.0))

    # Pixel expectation for overlap phase frames includes both layers.
    if order == "overlap" and not none and not reveal:
        pairs = (("b", t_b, out_b, out_dur_b, in_b, in_dur_b),
                 ("c", t_c, out_c, out_dur_c, in_c, in_dur_c),
                 ("d", t_d, out_d, out_dur_d, in_d, in_dur_d))
        for entry in entries:
            if entry["kind"] != "phase":
                continue
            t = entry["time_ms"]
            for letter, pair_start, out_start, out_dur, in_start, in_dur in pairs:
                if not entry["phase"].startswith("transition-" + letter):
                    continue
                o = 0.0
                if out_dur and out_start <= t <= out_start + out_dur + 1e-6:
                    o = 1.0 - ease((t - out_start) / out_dur)
                i = 0.0
                if in_dur and in_start <= t <= in_start + in_dur + 1e-6:
                    i = ease((t - in_start) / in_dur)
                if scope == "slide":
                    # Slide phases animate #stage itself. Before the incoming
                    # start the new Sustain is the stage opacity under the
                    # outgoing overlap layer; the incoming phase replaces it.
                    if in_dur and t >= in_start - 1e-6:
                        pixel = i
                    else:
                        pixel = o * _sustain_opacity(t - pair_start)
                else:
                    pixel = max(o, i)
                entry["expected"]["pixel_opacity"] = round(pixel, 5)

    if scope == "slide":
        for item in entries:
            if item["selector"] == "#stage":
                item["expected"]["transform"] = "layout-unchanged"
    if reveal:
        # Reveal controls character visibility, not element opacity. Brightest
        # pixel depends on glyph coverage; ink growth is the pixel proof.
        for item in entries:
            if item["expected"].get("reveal_visible") is not None:
                item["expected"]["pixel_opacity"] = None
    entries.sort(key=lambda item: (round(item["time_ms"], 4),
                                   0 if item["role"] == "last" else 1,
                                   item["phase"], item["role"]))
    return {
        "scope": scope, "order": order, "none": none, "reveal": reveal,
        "target": target, "hidden_selector": hidden_selector,
        "texts": texts, "phase_durations": {
            "entry": entry_dur, "transition_out": DURATIONS["tour"] if not none and not reveal else 0,
            "transition_in": DURATIONS["tin"] if not none and not reveal else 0,
            "exit": exit_dur, "sustain": DURATIONS["sustain"],
            "overlap_in_offset_ms": OVERLAP_OFFSET if order == "overlap" else 0,
        },
        "schedule": schedule,
        "entries": entries,
    }


def build_manifest() -> dict:
    configs = scenario_configs()
    scenarios = {name: _scenario_manifest(name, cfg, configs)
                 for name, cfg in configs.items()}
    example = []
    for frame, t_ms in ((1, 0.0), (28, 450.0), (55, 900.0)):
        progress = t_ms / 900.0
        eased = ease(progress)
        example.append({
            "frame": frame, "time_ms": t_ms, "progress": progress,
            "easing": "ease-out",
            "cubic_bezier": list(EASE_OUT),
            "opacity": round(eased, 5),
            "transform": _transform(eased, 20.0 * (1.0 - eased)),
        })
    return {
        "fps": FPS,
        "frame_time_ms": round(FRAME_MS, 6),
        "frame_index": "floor(time_ms * fps / 1000) + 1",
        "easing_table": {"ease-out": {"cubic_bezier": list(EASE_OUT)},
                         "linear": {"cubic_bezier": [0, 0, 1, 1]}},
        "entry_900ms_fade_example": example,
        "durations_ms": DURATIONS,
        "waits_ms": WAITS,
        "overlap_in_offset_ms": OVERLAP_OFFSET,
        "texts": TEXTS,
        "scenarios": scenarios,
    }


# ─── Page-side controlled clock and scenario runner ────────────────────────

CONTROLLED_CLOCK_DRIVER = r"""
window.__clockErrs = window.__clockErrs || [];
window.__clock = { now: 100000, seq: 1, timers: new Map(),
                   rafs: new Map(), anims: [] };
let _clockNow = window.__clock.now;
let _clockHold = false;
let _clockSeq = window.__clock.seq;
const _clockTimers = window.__clock.timers;
const _clockRafs = window.__clock.rafs;
const _clockAnims = window.__clock.anims;

window.setTimeout = function (fn, ms) {
  const id = _clockSeq++;
  _clockTimers.set(id, {at: _clockNow + Math.max(0, Number(ms) || 0),
                        fn: fn, every: 0});
  return id;
};
window.setInterval = function (fn, ms) {
  const id = _clockSeq++;
  const every = Math.max(1, Number(ms) || 1);
  _clockTimers.set(id, {at: _clockNow + every, fn: fn, every: every});
  return id;
};
window.clearTimeout = window.clearInterval = function (id) {
  _clockTimers.delete(id);
};
window.requestAnimationFrame = function (fn) {
  const id = _clockSeq++;
  _clockRafs.set(id, fn);
  return id;
};
window.cancelAnimationFrame = function (id) { _clockRafs.delete(id); };
try {
  performance.now = function () { return _clockNow; };
} catch (e) { window.__clockErrs.push(String(e)); }

const __origAnimate = Element.prototype.animate;
Element.prototype.animate = function (frames, opts) {
  const anim = __origAnimate.call(this, frames, opts);
  try { anim.pause(); } catch (e) {}
  const delay = Number(opts && opts.delay) || 0;
  const dur = Number(opts && opts.duration) || 0;
  const iter = (opts && opts.iterations === Infinity) ? Infinity
      : (Number(opts && opts.iterations) || 1);
  const total = (delay + dur) * iter;
  _clockAnims.push({anim: anim, born: _clockNow, total: total,
                    el: this});
  return anim;
};

function __clockRunTimers(limit, strict) {
  let guard = 0;
  while (guard++ < 10000) {
    let bestId = null, best = null;
    _clockTimers.forEach(function (t, id) {
      if (strict ? (t.at < limit - 1e-6) : (t.at <= limit + 1e-6)) {
        if (!best || t.at < best.at) { best = t; bestId = id; }
      }
    });
    if (!best) return;
    if (best.every) best.at += best.every; else _clockTimers.delete(bestId);
    try { best.fn(); } catch (e) { window.__clockErrs.push("timer: " + e); }
  }
}
function __clockRunRafs(stamp) {
  const due = Array.from(_clockRafs.entries());
  _clockRafs.clear();
  due.forEach(function (pair) {
    try { pair[1](stamp); } catch (e) { window.__clockErrs.push("raf: " + e); }
  });
}
function __clockSeekAnims() {
  _clockAnims.forEach(function (item) {
    const anim = item.anim;
    if (!anim || anim.playState === "idle") return;
    const elapsed = _clockNow - item.born;
    try {
      if (isFinite(item.total)) {
        if (elapsed >= item.total) {
          if (_clockHold) {
            // Hold the last frame of a phase just before its cleanup.
            anim.currentTime = Math.max(0, item.total - 0.001);
          } else {
            anim.currentTime = item.total;
            if (anim.playState === "paused") anim.finish();
          }
        } else {
          anim.currentTime = Math.max(0, elapsed);
        }
      } else {
        anim.currentTime = Math.max(0, elapsed);
      }
    } catch (e) {}
  });
}
window.__clockNow = function () { return _clockNow; };
window.__clockSeek = function (target, holdTarget) {
  _clockHold = !!holdTarget;
  if (!holdTarget) {
    // Flush timers held at the previous last-frame boundary at the same
    // instant, before the clock advances to a later frame.
    __clockRunTimers(_clockNow, false);
    __clockRunRafs(_clockNow);
  }
  if (target > _clockNow + 1e-9) {
    while (_clockNow < target - 1e-6) {
      const next = Math.min(target, _clockNow + (1000 / 60));
      _clockNow = next;
      const atEnd = Math.abs(_clockNow - target) <= 1e-6;
      __clockRunTimers(_clockNow, !!(atEnd && holdTarget));
      __clockRunRafs(_clockNow);
      __clockSeekAnims();
    }
  } else if (!holdTarget) {
    __clockSeekAnims();
  }
  return _clockNow;
};
window.__clockReset = function () {
  _clockTimers.clear();
  _clockRafs.clear();
  _clockAnims.length = 0;
  _clockNow = 100000;
  return _clockNow;
};
window.__startProofScenario = function (name) {
  if (window.previewPlayAllStop) previewPlayAllStop();
  if (window.previewLoopStop) previewLoopStop();
  window.__clockReset();
  const cfg = window.__scenarioConfigs[name];
  const theme = JSON.parse(JSON.stringify(cfg.theme));
  function payload(text) {
    return {action: "display", kind: "scripture", book: "John",
            chapter: "11", verse: 35, text: text, reference: "",
            translation: "", deck_title: "", slots: {custom: text},
            content_types: window.__contentTypes, theme_data: theme};
  }
  const A = payload(cfg.texts.A), B = payload(cfg.texts.B),
        C = payload(cfg.texts.C), D = payload(cfg.texts.D);
  previewPlayAll(A, B, C, D, "text", "c1");
  return {start: window.__clockNow(), state: previewPlayAllState()};
};
window.__captureProof = function (selector) {
  const el = document.querySelector(selector);
  if (!el) return {found: false};
  const cs = getComputedStyle(el);
  const stage = document.getElementById("stage");
  const stageRect = stage ? stage.getBoundingClientRect() : null;
  const revealSpans = document.querySelectorAll('[data-rc-tw-unit="1"]');
  let shown = 0;
  revealSpans.forEach(function (span) {
    if (parseFloat(span.style.opacity || "0") > 0) shown++;
  });
  return {
    found: true,
    opacity: parseFloat(cs.opacity),
    transform: cs.transform,
    visibility: cs.visibility,
    text: el.textContent,
    rect: (function () {
      const r = el.getBoundingClientRect();
      return {x: r.left, y: r.top, w: r.width, h: r.height};
    })(),
    stage_scale: stageRect ? stageRect.width / 1920 : 1,
    reveal_visible: revealSpans.length ? shown : null,
    reveal_total: revealSpans.length ? revealSpans.length : null,
    playState: previewPlayAllState()
  };
};
window.__scenarioConfigs = __SCENARIO_CONFIGS__;
"""


def controlled_driver(configs: dict | None = None) -> str:
    import json

    configs = configs if configs is not None else scenario_configs()
    return CONTROLLED_CLOCK_DRIVER.replace(
        "__SCENARIO_CONFIGS__", json.dumps(configs, separators=(",", ":")))
