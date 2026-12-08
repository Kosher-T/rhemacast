#!/usr/bin/env python3
"""Measure the Outline toggle in a shown tab, to UI settled and preview.

`python tools/outline_toggle_preview_probe.py`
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

from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)

from frame_capture import Ride, pump, theme, text_of  # noqa: E402
from ui.theme_kit import PropertySection, Switch  # noqa: E402


def main() -> int:
    app = QApplication([sys.argv[0]])
    r = Ride(theme())
    r.show(text_of(20))
    panel = r.tab._workspace.text_panel
    panel._pages.set_value("text")
    panel._on_page("text")
    app.processEvents()
    for section in panel.findChildren(PropertySection):
        if section.header._title == "Effects" and not section.is_expanded():
            QTest.mouseClick(section.header, Qt.MouseButton.LeftButton)
    app.processEvents()
    field = next(w for w, _s, p in panel._bound_widgets
                 if p and p[-1] == "text_outline")
    row = field.parentWidget()
    while row is not None and not hasattr(row, "_label_row"):
        row = row.parentWidget()
    assert row is not None
    switch = row.findChild(Switch)
    assert switch is not None

    start = time.perf_counter()
    QTest.mouseClick(switch, Qt.MouseButton.LeftButton)
    app.processEvents()
    app.processEvents()
    ui_ms = (time.perf_counter() - start) * 1000
    value = r.tab._document.get(("containers", 0, "blocks", "text",
                                 "text_outline"))

    def stroke_ready() -> bool:
        raw = r.js("""(function(){
          const h = document.querySelector('#rc-cont-c1 .verse-text');
          const el = h && h.querySelector('text[aria-hidden=true]');
          return JSON.stringify(!!el);})()""")
        return bool(json.loads(raw)) if raw else False

    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and not stroke_ready():
        pump(10)
    preview_ms = (time.perf_counter() - start) * 1000
    print(f"Outline toggle: UI settled {ui_ms:.2f} ms, "
          f"preview stroke {preview_ms:.2f} ms, stored {value}")
    r.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
