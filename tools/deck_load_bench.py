#!/usr/bin/env python3
"""A7: measure opening a large deck through the real UI path.

Records click-to-first-frame, visible rows built, full background load, the
longest main-thread stall (1 ms heartbeat), peak RSS, and where the time goes
(get_deck, the set_deck plan, SlideCard construction). Repeats two decks 20
times for a leak check.

    python tools/deck_load_bench.py
    python tools/deck_load_bench.py --deck 1237 --repeats 20
"""
from __future__ import annotations

import argparse
import json
import os
import resource
import statistics
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS",
                      "--disable-gpu --no-sandbox --disable-dev-shm-usage")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QTimer  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from PyQt6.QtCore import Qt  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
import ui.widgets.display_view  # noqa: F401,E402  (WebEngine pre-import)

_APP = None


def _app():
    global _APP
    _APP = QApplication.instance() or QApplication(["deck-bench"])
    return _APP


def _rss_mb() -> float:
    for line in open("/proc/self/status"):
        if line.startswith("VmRSS"):
            return int(line.split()[1]) / 1024.0
    return 0.0


class Heartbeat:
    """1 ms timer that records the longest gap on the main thread."""

    def __init__(self):
        self.max_gap = 0.0
        self._last = time.perf_counter()
        self._timer = QTimer()
        self._timer.setInterval(1)
        self._timer.timeout.connect(self._tick)

    def _tick(self):
        now = time.perf_counter()
        self.max_gap = max(self.max_gap, (now - self._last) * 1000.0)
        self._last = now

    def start(self):
        self.max_gap = 0.0
        self._last = time.perf_counter()
        self._timer.start()

    def stop(self):
        self._timer.stop()
        self._tick()
        return self.max_gap


def _bench_one(tab, deck, counts):
    from ui.panels.slide_grid_panel import SlideCard

    app = _app()
    grid = tab.preview_grid
    grid.clear()
    app.processEvents()

    original_init = SlideCard.__init__
    card_ms = [0.0]
    card_n = [0]

    def timed_init(self, *args, **kwargs):
        start = time.perf_counter()
        original_init(self, *args, **kwargs)
        card_ms[0] += (time.perf_counter() - start) * 1000.0
        card_n[0] += 1

    SlideCard.__init__ = timed_init
    beat = Heartbeat()
    beat.start()
    start = time.perf_counter()
    try:
        # The real UI path: deck selected -> preview screen -> strip sync.
        tab._on_deck_selected(deck)
        # What the synchronous open built, before any queued slice runs.
        visible = grid._build_pos
        app.processEvents()
        first_frame_ms = (time.perf_counter() - start) * 1000.0
        while grid._build_pos < len(grid._build_jobs):
            app.processEvents()
            if time.perf_counter() - start > 30:
                break
        total_ms = (time.perf_counter() - start) * 1000.0
    finally:
        SlideCard.__init__ = original_init
    stall_ms = beat.stop()
    counts["cards"] += card_n[0]
    counts["card_ms"] += card_ms[0]
    return {"first_frame_ms": round(first_frame_ms, 2),
            "visible_rows": visible,
            "rows_total": len(grid._build_jobs),
            "total_ms": round(total_ms, 2),
            "max_stall_ms": round(stall_ms, 2),
            "card_build_ms": round(card_ms[0], 2),
            "cards": card_n[0]}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--deck", type=int, default=1237)
    parser.add_argument("--deck-b", type=int, default=None,
                        help="second deck for the leak check")
    parser.add_argument("--repeats", type=int, default=20)
    args = parser.parse_args(argv)

    from core.slide_service import get_deck
    from core.schedule_model import ScheduleModel
    from ui.tabs.slides_tab import SlidesTab

    app = _app()
    deck = get_deck(args.deck)
    if deck is None:
        print(json.dumps({"error": f"deck {args.deck} not found"}))
        return 1
    deck_b = get_deck(args.deck_b) if args.deck_b else get_deck(1)
    tab = SlidesTab(schedule_model=ScheduleModel())
    tab.resize(1400, 900)
    tab.show()
    app.processEvents()

    counts = {"cards": 0, "card_ms": 0.0}
    runs = []
    for _ in range(3):
        runs.append(_bench_one(tab, deck, counts))
    print(json.dumps({"deck": {"id": deck["id"], "title": deck["title"],
                               "slides": len(deck.get("slides") or [])},
                      "warm_runs": runs}, indent=2))

    rss_start = _rss_mb()
    all_runs = []
    for i in range(args.repeats):
        target = deck if i % 2 == 0 else deck_b
        if target is None:
            continue
        all_runs.append(_bench_one(tab, target, counts))
    rss_end = _rss_mb()

    def p95(key):
        values = sorted(r[key] for r in all_runs)
        return values[min(len(values) - 1, int(len(values) * 0.95))]

    print(json.dumps({
        "repeats": len(all_runs),
        "first_frame_ms_median": round(statistics.median(
            r["first_frame_ms"] for r in all_runs), 2),
        "first_frame_ms_p95": round(p95("first_frame_ms"), 2),
        "total_ms_median": round(statistics.median(
            r["total_ms"] for r in all_runs), 2),
        "total_ms_p95": round(p95("total_ms"), 2),
        "max_stall_ms_worst": round(max(r["max_stall_ms"] for r in all_runs), 2),
        "rss_before_mb": round(rss_start, 1),
        "rss_after_mb": round(rss_end, 1),
        "rss_growth_mb": round(rss_end - rss_start, 1),
        "peak_rss_kib": resource.getrusage(
            resource.RUSAGE_SELF).ru_maxrss,
        "cards_built": counts["cards"],
        "card_build_ms_total": round(counts["card_ms"], 1),
    }, indent=2))
    tab.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
