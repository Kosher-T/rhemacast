#!/usr/bin/env python3
"""S7e: measure an em font-size render in a shown QtWebEngine preview.

`python tools/s7e_em_timing.py`
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS",
                      "--disable-gpu --no-sandbox --disable-dev-shm-usage")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from PyQt6.QtWidgets import QApplication  # noqa: E402

from frame_capture import Ride, pump  # noqa: E402
from s7e_em_probe import theme_for  # noqa: E402


def main() -> int:
    app = QApplication([sys.argv[0]])
    rows = []
    for _ in range(5):
        r = Ride(theme_for("size", "2em"))
        start = time.perf_counter()
        r.show("X", wait=False)
        pump(20)
        ui_ms = (time.perf_counter() - start) * 1000
        raw = r.js("""(function(){
          const h = document.querySelector('[data-rc-content=verse]');
          return JSON.stringify(h ? getComputedStyle(h).fontSize : null);
        })()""")
        preview_ms = (time.perf_counter() - start) * 1000
        rows.append((ui_ms, preview_ms))
        r.close()
    print("em font-size render:",
          ", ".join(f"ui {u:.1f} preview {p:.1f}" for u, p in rows),
          "font", raw)
    ordered = sorted(rows)
    print(f"median UI {ordered[len(rows)//2][0]:.1f} ms, "
          f"median preview {ordered[len(rows)//2][1]:.1f} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
