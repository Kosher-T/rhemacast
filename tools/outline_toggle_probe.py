#!/usr/bin/env python3
"""Measure the Outline toggle click and print the row's geometry.

Shown `ThemePropertyEditor`, real QTest mouse click on the Outline switch,
one frame of event processing. Prints input-to-settled milliseconds, the
stored value, and the y positions of the Outline label, switch and reset
glyph. A screenshot of the Effects section is saved for visual evidence.

`python tools/outline_toggle_probe.py [output.png]`
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)

from ui.theme_kit import PropertySection, Switch  # noqa: E402
from ui.widgets.theme_designer import ThemePropertyEditor  # noqa: E402


def theme() -> dict:
    return {"schema_version": 2, "kind": "scripture",
            "canvas": {"width": 800, "height": 600}, "groups": {},
            "containers": [{
                "id": "c1", "label": "c1", "type": "verse", "visible": True,
                "layer": 1,
                "position": {"mode": "canvas", "anchor": "top_left",
                             "canvas": {"x": 0, "y": 0}},
                "width": 400, "height": 150,
                "blocks": {"text": {"size": "40px", "text_outline": "none"},
                           "body": {}}}]}


def main() -> int:
    app = QApplication.instance() or QApplication([sys.argv[0]])
    editor = ThemePropertyEditor()
    editor.load_theme(theme())
    editor.resize(260, 900)
    editor.show()
    editor._pages.set_value("text")
    editor._on_page("text")
    for section in editor.findChildren(PropertySection):
        if section.header._title == "Effects" and not section.is_expanded():
            QTest.mouseClick(section.header, Qt.MouseButton.LeftButton)
    app.processEvents()
    app.processEvents()

    field = None
    row = None
    for widget, spec, path in editor._bound_widgets:
        if path and path[-1] == "text_outline":
            field = widget
            row = widget.parentWidget()
            while row is not None and not hasattr(row, "_label_row"):
                row = row.parentWidget()
            break
    assert field is not None and row is not None, "outline row not found"
    switch = row.findChild(Switch)
    assert switch is not None

    label = row._label
    reset = row._reset
    switch_global = switch.mapToGlobal(switch.rect().center())
    label_global = label.mapToGlobal(label.rect().center())
    reset_global = reset.mapToGlobal(reset.rect().center())
    print("before:", {"label_y": label_global.y(),
                      "switch_y": switch_global.y(),
                      "reset_y": reset_global.y(),
                      "value": field.value()})

    start = time.perf_counter()
    QTest.mouseClick(switch, Qt.MouseButton.LeftButton)
    app.processEvents()
    app.processEvents()
    elapsed = (time.perf_counter() - start) * 1000
    label_global = label.mapToGlobal(label.rect().center())
    switch_global = switch.mapToGlobal(switch.rect().center())
    print(f"toggle: input-to-settled {elapsed:.2f} ms",
          {"label_y": label_global.y(), "switch_y": switch_global.y(),
           "value": field.value()})

    section = next(s for s in editor.findChildren(PropertySection)
                   if s.header._title == "Effects")
    out = sys.argv[1] if len(sys.argv) > 1 else "/tmp/outline_toggle.png"
    section.grab().save(out)
    print("screenshot", out)
    editor.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
