#!/usr/bin/env python3
"""Measure the Decks preview-queue double click (push to live).

Drives the real SlidesTab with QTest events and counts the work one push
does: live-strip deck rebuilds, theme resolutions and deep copies, payload
builds, and the wall time to the handler returning plus events drained.
Run with ``--profile`` for the top cumulative costs.

    python tools/preview_push_measure.py [--slides 100] [--profile]
"""
from __future__ import annotations

import argparse
import cProfile
import io
import os
import pstats
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
from PyQt6 import QtWebEngineWidgets  # noqa: F401,E402


def build(slides: int):
    import core.database as db
    import tempfile
    db.DB_PATH = str(Path(tempfile.mkdtemp()) / "app.db")
    db.init_db()
    from core.schedule_model import ScheduleModel
    from core.slide_service import create_deck, get_deck
    from ui.tabs.slides_tab import SlidesTab
    raw = "# Perf\n\n\n" + "\n\n\n".join(f"line {i}" for i in range(slides))
    create_deck(raw)
    tab = SlidesTab(schedule_model=ScheduleModel())
    tab.resize(1400, 900)
    tab.show()
    QApplication.instance().processEvents()
    deck = get_deck(1)
    tab.preview_grid.set_deck(deck, select_index=0)
    tab.live_grid.set_deck(deck, select_index=0)
    QApplication.instance().processEvents()
    return tab


def instrument(tab):
    counts = Counter()
    from core import theme_loader
    from ui.panels.slide_grid_panel import SlideGridPanel

    original_set_deck = SlideGridPanel.set_deck
    original_resolve = theme_loader.resolve_theme
    original_build = type(tab)._build_payload

    def set_deck(self, *args, **kwargs):
        label = self._header.text().split(" ")[0] or "?"
        counts["set_deck:" + label] += 1
        return original_set_deck(self, *args, **kwargs)

    def resolve(name, fallback=None):
        counts["resolve_theme"] += 1
        return original_resolve(name, fallback)

    def build_payload(self, *args, **kwargs):
        counts["_build_payload"] += 1
        return original_build(self, *args, **kwargs)

    SlideGridPanel.set_deck = set_deck
    theme_loader.resolve_theme = resolve
    type(tab)._build_payload = build_payload

    def restore():
        SlideGridPanel.set_deck = original_set_deck
        theme_loader.resolve_theme = original_resolve
        type(tab)._build_payload = original_build

    return counts, restore


def one_push(tab, index: int) -> float:
    card = tab.preview_grid._card_at(index)
    assert card is not None, index
    started = time.perf_counter()
    QTest.mouseDClick(card, Qt.MouseButton.LeftButton)
    QApplication.instance().processEvents()
    return (time.perf_counter() - started) * 1000.0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--slides", type=int, default=100)
    parser.add_argument("--repeats", type=int, default=30)
    parser.add_argument("--profile", action="store_true")
    args = parser.parse_args()
    app = QApplication.instance() or QApplication(["measure"])
    tab = build(args.slides)
    counts, restore = instrument(tab)
    try:
        one_push(tab, 0)  # warm up
        counts.clear()
        if args.profile:
            profiler = cProfile.Profile()
            profiler.enable()
        times = [one_push(tab, i % 5 + 1) for i in range(args.repeats)]
        if args.profile:
            profiler.disable()
            stream = io.StringIO()
            pstats.Stats(profiler, stream=stream).sort_stats(
                "cumulative").print_stats(25)
            print(stream.getvalue())
        print(f"slides={args.slides} repeats={args.repeats}")
        print(f"first={times[0]:.2f} ms  median={statistics.median(times):.2f} ms"
              f"  p95={sorted(times)[int(len(times) * 0.95) - 1]:.2f} ms"
              f"  max={max(times):.2f} ms")
        for key, value in sorted(counts.items()):
            print(f"  {key}: {value} ({value / args.repeats:.2f} per push)")
    finally:
        restore()
        tab.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
