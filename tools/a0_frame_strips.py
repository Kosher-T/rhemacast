#!/usr/bin/env python3
"""Frame strips for A0: a hard cut versus one real animation.

Captures the real page in headless Chrome over CDP and saves labelled strips
(baseline, +1, +2, +5, +20 frames after a slide change) for the no-animation
theme and for one 500 ms entry fade, plus the numeric frame-diff table.

Every strip is written with ``agent_viewed: false``: this deployment cannot
report image content, only the numbers.

    python tools/a0_frame_strips.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PyQt6.QtGui import QImage  # noqa: E402

from tools.visual_check import ensure_app, labeled_strip  # noqa: E402
from tests.test_a0_no_motion_dom import MOVING_THEME, NO_KEYS_THEME  # noqa: E402
from tests.test_a0_no_motion_pixels import Session, _diff, _page_html  # noqa: E402

SHOTS = ROOT / "docs/screenshots/a0_motion"
#: Frames to keep after the change, by elapsed ms since the first change.
WANTED_MS = (16, 32, 80, 320)


def _qimage(pil) -> QImage:
    """A PIL frame as a QImage (the strip helper paints Qt images)."""
    rgb = pil.convert("RGB")
    data = rgb.tobytes()
    image = QImage(data, rgb.width, rgb.height, rgb.width * 3,
                   QImage.Format.Format_RGB888)
    return image.copy()


def _capture(scenario: str, theme: dict, change_js: str, rows: list) -> None:
    import tempfile
    SHOTS.mkdir(parents=True, exist_ok=True)
    with Session(_page_html(theme), Path(tempfile.mkdtemp())) as page:
        if scenario == "fade":
            page.eval('__payload({text: "Jesus wept.",'
                      ' reference: "John 11:35", translation: "KJV"})')
            baseline = page.shot()
            started = time.monotonic()
        else:
            page.eval('__payload({text: "Jesus wept.",'
                      ' reference: "John 11:35", translation: "KJV"})')
            page.wait(0.3)
            baseline = page.shot()
            page.eval(change_js)
            started = time.monotonic()
        frames = []
        while len(frames) < 32:
            frames.append(((time.monotonic() - started) * 1000.0, page.shot()))
            time.sleep(1 / 60)
        first = next((i for i, (_t, f) in enumerate(frames)
                      if _diff(baseline, f) > 0), None)
        assert first is not None, scenario
        kept = [("baseline", _qimage(baseline))]
        for wanted in WANTED_MS:
            index = min(range(first + 1, len(frames)),
                        key=lambda i: abs(frames[i][0] - frames[first][0]
                                          - wanted))
            elapsed, frame = frames[index]
            kept.append((f"+{elapsed - frames[first][0]:.0f} ms",
                         _qimage(frame)))
            rows.append({
                "scenario": scenario,
                "wanted_ms": wanted,
                "elapsed_ms": round(elapsed - frames[first][0], 1),
                "diff_from_first_frame": _diff(frames[first][1], frame),
            })
        labeled_strip(kept, SHOTS / f"{scenario}.png",
                      title=f"A0 {scenario}", cols=5)


def main() -> int:
    ensure_app()
    rows: list = []
    _capture("hard_cut", NO_KEYS_THEME,
             '__payload({text: "The Lord is my shepherd.",'
             ' reference: "Psalm 23:1", translation: "KJV"})', rows)
    _capture("fade", MOVING_THEME, "", rows)
    SHOTS.mkdir(parents=True, exist_ok=True)
    (SHOTS / "measurements.json").write_text(json.dumps(
        {"agent_viewed": False, "frames": rows}, indent=2), encoding="utf-8")
    for row in rows:
        print(row)
    print("strips (agent_viewed false):", SHOTS)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
