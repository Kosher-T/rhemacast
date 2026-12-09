#!/usr/bin/env python3
"""Phase 7: frame protocol and operator flow for autosize polish."""
from __future__ import annotations

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PyQt6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from tools.frame_capture import Ride, frame_table, pump  # noqa: E402
from tools.polish_autosize_measure import _theme, _text  # noqa: E402


def scenario(title, mk, action, hz):
    r = Ride(mk)
    r.panel._pages.set_value("text")
    r.panel._on_page("text")
    pump(20)
    r.show(_text(400))
    pump(60)
    rows, ok = frame_table(r, lambda: action(r), hz=hz,
                           name="polish_autosize_" + title, monotonic=False)
    r.close()
    return ok


def operator_flow():
    r = Ride(_theme(ca=False, ta=True))
    r.panel._pages.set_value("text")
    r.panel._on_page("text")
    pump(20)
    r.show(_text(400))
    pump(60)

    def step(label, ok, detail):
        print(("PASS " if ok else "FAIL ") + label + ": " + str(detail))

    base = r.snap()
    step("shown window preview ready", base.get("h") is not None, base)

    r.panel._pages.set_value("container")
    r.panel._on_page("container")
    pump(10)
    switch = r.widget("containers", 0, "autosize")
    switch.set_value(True, emit=True)
    pump(120)
    on = r.snap()
    step("container autosize on grows box", on["h"] > base["h"],
         f"{base['h']} -> {on['h']}")

    switch.set_value(False, emit=True)
    pump(120)
    off = r.snap()
    step("container autosize off restores box", abs(off["h"] - base["h"]) <= 0.5,
         f"{off['h']} vs {base['h']}")

    r.panel._pages.set_value("text")
    r.panel._on_page("text")
    pump(10)
    tswitch = r.widget("containers", 0, "blocks", "text", "autosize")
    tswitch.set_value(False, emit=True)
    pump(120)
    nof = r.snap()
    step("text autosize off keeps nominal font", nof["font"] == 60, nof)

    tswitch.set_value(True, emit=True)
    pump(120)
    onf = r.snap()
    floor = r.tab._document.get(
        ("containers", 0, "blocks", "text", "min_size"))
    step("text autosize on captures size as floor",
         str(floor).startswith("60") and onf["font"] == 60,
         f"min_size={floor} font={onf['font']}")

    size = r.widget("containers", 0, "blocks", "text", "size")
    size.set_value(90, emit=True)
    pump(120)
    edit = r.snap()
    step("size edit reaches preview", edit.get("h") is not None, edit)
    step("stored value matches edit",
         r.tab._document.get(("containers", 0, "blocks", "text", "size")) == 90,
         r.tab._document.get(("containers", 0, "blocks", "text", "size")))

    r.close()


def main():
    results = {}
    def turn_container_on(r):
        r.panel._pages.set_value("container")
        r.panel._on_page("container")
        pump(10)
        r.widget("containers", 0, "autosize").set_value(True, emit=True)

    def turn_text_on(r):
        r.panel._pages.set_value("text")
        r.panel._on_page("text")
        pump(10)
        r.widget("containers", 0, "blocks", "text", "autosize").set_value(
            True, emit=True)

    for hz in (60, 30):
        results[f"growth-{hz}"] = scenario(
            "growth", _theme(ca=False, ta=False), turn_container_on, hz)
        results[f"shrink-{hz}"] = scenario(
            "shrink", _theme(ca=False, ta=False), turn_text_on, hz)
    print("\nFRAME SUMMARY", results)
    print("\nOPERATOR FLOW")
    operator_flow()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
