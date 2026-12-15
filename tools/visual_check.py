#!/usr/bin/env python3
"""Numeric visual checks for the Theme Designer Stage.

An agent cannot view images, so a visual check must produce numbers: this
module captures widgets as images, measures bounding boxes in pixels, compares
them to an expected rectangle with a 1 px tolerance, writes a JSON of the
measurements, and tiles frames into labelled strips. Every strip is tagged
``agent_viewed: false`` (in its label and in a JSON sidecar) so a human knows
which images still need their eyes.

Mouse input goes through real QTest events on the target widget, never through
model setters: the bugs this harness checks live in the event path.

    python tools/visual_check.py --self-test

The self-test paints a known rectangle into an image and measures it back
within 1 px, so a broken measuring helper fails before it can pass a render.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Iterable, Optional, Sequence

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtGui import QColor, QFont, QImage, QPainter
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QWidget

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "docs/screenshots/visual_check"

#: Frame indices a strip always carries: the first ten frames plus frame 30.
FRAME_INDICES = tuple(range(10)) + (30,)


# ─── platform ─────────────────────────────────────────────────────────────

def platform_report(app: Optional[QApplication] = None) -> dict:
    """What this machine offers for a visual check, and what Qt is using.

    ``xvfb``: an Xvfb runner is on PATH. ``real_window``: a display server is
    reachable. ``qt_platform``: the platform the running app actually uses
    (``offscreen`` means a shown offscreen window, still paintable).
    """
    return {
        "xvfb": bool(shutil.which("xvfb-run") or shutil.which("Xvfb")),
        "real_window": bool(os.environ.get("DISPLAY")
                            or os.environ.get("WAYLAND_DISPLAY")),
        "display": os.environ.get("DISPLAY", ""),
        "wayland": os.environ.get("WAYLAND_DISPLAY", ""),
        "qt_platform": (app or QApplication.instance()).platformName()
        if (app or QApplication.instance()) is not None
        else os.environ.get("QT_QPA_PLATFORM", "(default)"),
    }


_APP: Optional[QApplication] = None


def ensure_app(argv: Optional[Sequence[str]] = None) -> QApplication:
    """One QApplication for the process; offscreen only when no display."""
    global _APP
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        app = QApplication(list(argv or [sys.argv[0]]))
    _APP = app
    return app


def pump(ms: int = 0) -> None:
    app = QApplication.instance()
    if ms:
        QTest.qWait(ms)
    if app is not None:
        app.processEvents()


# ─── capture ──────────────────────────────────────────────────────────────

def grab(widget: QWidget) -> QImage:
    """A widget's current pixels, normalised for measuring."""
    return widget.grab().toImage().convertToFormat(
        QImage.Format.Format_RGBA8888)


def save_png(image: QImage, path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not image.save(str(path)):
        raise RuntimeError(f"could not save {path}")
    return path


def canvas_and_overlay(stage) -> tuple[QImage, QImage]:
    """The rendered canvas and the editing overlay of one Stage."""
    return grab(stage.renderer()), grab(stage.surface)


# ─── measuring ────────────────────────────────────────────────────────────

def _array(image: QImage):
    import numpy as np
    image = image.convertToFormat(QImage.Format.Format_RGBA8888)
    width, height = image.width(), image.height()
    line = image.bytesPerLine()
    raw = np.frombuffer(image.constBits().asstring(image.sizeInBytes()),
                        dtype=np.uint8)
    return raw.reshape(height, line)[:, :width * 4].reshape(
        height, width, 4)


def bbox_of_color(image: QImage, colour, tolerance: int = 0
                  ) -> Optional[tuple[int, int, int, int]]:
    """(x, y, w, h) of every pixel within ``tolerance`` of ``colour``.

    ``colour`` is an (r, g, b) or (r, g, b, a) tuple. Returns None when no
    pixel matches. Alpha is compared only when the colour carries it.
    """
    import numpy as np
    pixels = _array(image)
    wanted = tuple(int(v) for v in colour)
    rgb = pixels[:, :, :3]
    diff = np.abs(rgb.astype(int) - np.array(wanted[:3])).max(axis=2)
    mask = diff <= int(tolerance)
    if len(wanted) > 3:
        mask &= np.abs(pixels[:, :, 3].astype(int) - wanted[3]) <= int(tolerance)
    rows = np.any(mask, axis=1)
    cols = np.any(mask, axis=0)
    if not rows.any() or not cols.any():
        return None
    ys = np.flatnonzero(rows)
    xs = np.flatnonzero(cols)
    return (int(xs[0]), int(ys[0]),
            int(xs[-1] - xs[0] + 1), int(ys[-1] - ys[0] + 1))


def bbox_non_background(image: QImage, background=None,
                        tolerance: int = 0
                        ) -> Optional[tuple[int, int, int, int]]:
    """(x, y, w, h) of pixels that differ from ``background``.

    Default background is the top-left pixel. Fully transparent pixels are
    always background.
    """
    import numpy as np
    pixels = _array(image)
    if background is None:
        background = tuple(int(v) for v in pixels[0, 0])
    wanted = tuple(int(v) for v in background)
    diff = np.abs(pixels[:, :, :3].astype(int)
                  - np.array(wanted[:3])).max(axis=2)
    mask = (diff > int(tolerance)) & (pixels[:, :, 3] > 0)
    if len(wanted) > 3:
        mask &= np.abs(pixels[:, :, 3].astype(int) - wanted[3]) > int(tolerance)
    rows = np.any(mask, axis=1)
    cols = np.any(mask, axis=0)
    if not rows.any() or not cols.any():
        return None
    ys = np.flatnonzero(rows)
    xs = np.flatnonzero(cols)
    return (int(xs[0]), int(ys[0]),
            int(xs[-1] - xs[0] + 1), int(ys[-1] - ys[0] + 1))


def compare_rect(measured: Optional[Sequence[float]],
                 expected: Sequence[float], tolerance: float = 1.0) -> dict:
    """Compare a measured (x, y, w, h) to an expected one.

    ``ok`` requires every component within ``tolerance`` (1 px by default).
    """
    expected = tuple(float(v) for v in expected)
    if measured is None:
        return {"ok": False, "measured": None, "expected": expected,
                "delta": None}
    measured = tuple(float(v) for v in measured)
    delta = tuple(round(m - e, 3) for m, e in zip(measured, expected))
    return {"ok": all(abs(d) <= float(tolerance) for d in delta),
            "measured": measured, "expected": expected, "delta": delta,
            "tolerance": float(tolerance)}


def measure_frame(image: QImage, expected: Sequence[float],
                  colour=(139, 92, 246), tolerance: int = 24,
                  px_tolerance: float = 1.0) -> dict:
    """Bounding box of the selection ring colour against an expected rect."""
    return compare_rect(bbox_of_color(image, colour, tolerance),
                        expected, px_tolerance)


def write_measurements(path: Path, rows: Iterable[dict]) -> Path:
    """One JSON of every measurement, plus a pass/fail count."""
    rows = list(rows)
    payload = {
        "agent_viewed": False,
        "checks": rows,
        "passed": sum(1 for row in rows if row.get("ok")),
        "failed": sum(1 for row in rows if not row.get("ok")),
    }
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


# ─── strips ──────────────────────────────────────────────────────────────

def labeled_strip(shots: Sequence[tuple[str, QImage]], path: Path,
                  title: str = "", *, cols: int = 4,
                  cell: tuple[int, int] = (320, 240)) -> Path:
    """Tile frames with their labels; every strip says agent_viewed: false.

    A JSON sidecar next to the PNG repeats the tag so a machine can check it.
    """
    if not shots:
        raise ValueError("a strip needs at least one frame")
    cell_w, cell_h = cell
    rows = (len(shots) + cols - 1) // cols
    sheet = QImage(cols * cell_w, rows * (cell_h + 34),
                   QImage.Format.Format_RGB32)
    sheet.fill(QColor("#101014"))
    painter = QPainter(sheet)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.setPen(QColor("#ffffff"))
    painter.setFont(QFont("Sans Serif", 9))
    for index, (label, image) in enumerate(shots):
        x = (index % cols) * cell_w
        y = (index // cols) * (cell_h + 34)
        scaled = image.scaled(cell_w, cell_h,
                              Qt.AspectRatioMode.KeepAspectRatio,
                              Qt.TransformationMode.SmoothTransformation)
        painter.drawImage(x, y + 30, scaled)
        painter.drawText(x + 6, y + 13, str(label))
        painter.drawText(x + 6, y + 25, "agent_viewed: false")
    painter.end()
    path = save_png(sheet, path)
    if title:
        path = path.with_suffix(".json")
        path.write_text(json.dumps(
            {"strip": str(path.with_suffix(".png")), "title": title,
             "agent_viewed": False,
             "frames": [label for label, _image in shots]}, indent=2),
            encoding="utf-8")
    return path.with_suffix(".png")


def frame_wait(hz: float) -> int:
    return max(1, int(round(1000.0 / float(hz))))


# ─── input ────────────────────────────────────────────────────────────────

def mouse_drag(widget: QWidget, start: QPoint, end: QPoint, *,
               steps: int = 10, hz: Optional[float] = None,
               on_frame=None) -> None:
    """Press, move and release with real QTest events at widget coordinates.

    ``on_frame(index, position)`` runs after each move event, so a caller can
    capture a frame or a measurement without touching the drag code.
    """
    wait = frame_wait(hz) if hz else 0
    QTest.mousePress(widget, Qt.MouseButton.LeftButton, pos=start)
    pump(wait)
    for step in range(1, int(steps) + 1):
        point = QPoint(
            int(round(start.x() + (end.x() - start.x()) * step / steps)),
            int(round(start.y() + (end.y() - start.y()) * step / steps)))
        QTest.mouseMove(widget, point)
        pump(wait)
        if on_frame is not None:
            on_frame(step, point)
    QTest.mouseRelease(widget, Qt.MouseButton.LeftButton, pos=end)
    pump(wait)


def drag_strips(widget: QWidget, start: QPoint, end: QPoint, out_dir: Path,
                name: str, *, hz: float = 60.0,
                indices: Sequence[int] = FRAME_INDICES) -> list[Path]:
    """Strips for frames 0 to 9 and 30 around a drag start and a drag end.

    One strip per phase per rate. Frames are grabbed after the frame wait, so
    the same code runs at 60 Hz and 30 Hz.
    """
    out_dir = Path(out_dir)
    wait = frame_wait(hz)
    frames: list[tuple[str, QImage]] = []

    def grab_indices(phase: str) -> None:
        for index in indices:
            if index:
                pump(wait * index if index <= 9 else wait * (index - 9))
            frames.append((f"{phase} frame {index}", grab(widget)))

    QTest.mousePress(widget, Qt.MouseButton.LeftButton, pos=start)
    pump(wait)
    grab_indices("start")
    for step in range(1, 7):
        point = QPoint(int(round(start.x() + (end.x() - start.x()) * step / 6)),
                       int(round(start.y() + (end.y() - start.y()) * step / 6)))
        QTest.mouseMove(widget, point)
        pump(wait)
    QTest.mouseRelease(widget, Qt.MouseButton.LeftButton, pos=end)
    pump(wait)
    grab_indices("end")
    paths = []
    for phase in ("start", "end"):
        shots = [shot for shot in frames if shot[0].startswith(phase)]
        paths.append(labeled_strip(
            shots, out_dir / f"{name}_{phase}_{int(hz)}hz_strip.png",
            title=f"{name} {phase}", cols=4))
    return paths


# ─── self-test ───────────────────────────────────────────────────────────

def self_test(out_dir: Path = SHOTS) -> dict:
    """A known rectangle must be measured back within 1 px."""
    ensure_app()
    image = QImage(200, 150, QImage.Format.Format_RGBA8888)
    image.fill(QColor("#101014"))
    painter = QPainter(image)
    painter.fillRect(20, 30, 80, 40, QColor("#ff0000"))
    painter.end()

    expected = (20, 30, 80, 40)
    by_colour = compare_rect(bbox_of_color(image, (255, 0, 0)), expected)
    non_bg = compare_rect(
        bbox_non_background(image, background=(16, 16, 20)), expected)
    strip = labeled_strip(
        [("frame 0", image), ("frame 1", image)],
        Path(out_dir) / "self_test_strip.png", title="harness self test")
    sidecar = json.loads(strip.with_suffix(".json").read_text())
    report = {"colour": by_colour, "non_background": non_bg,
              "strip": str(strip), "strip_agent_viewed":
              sidecar.get("agent_viewed")}
    print(json.dumps(report, indent=2))
    if not (by_colour["ok"] and non_bg["ok"]
            and sidecar.get("agent_viewed") is False):
        raise SystemExit("visual_check self-test FAILED")
    print("visual_check self-test PASSED")
    return report


def main(argv: Optional[Sequence[str]] = None) -> int:
    argv = list(argv if argv is not None else sys.argv[1:])
    if "--self-test" in argv:
        self_test()
        return 0
    print(json.dumps(platform_report(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
