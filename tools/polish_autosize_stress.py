#!/usr/bin/env python3
"""Phase 6 stress cases for autosize edits. One file, one process."""
from __future__ import annotations

import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import resource  # noqa: E402
from PyQt6.QtWidgets import QApplication, QApplication as _QA  # noqa: E402

app = _QA.instance() or _QA(sys.argv)

from tools.frame_capture import Ride, pump  # noqa: E402
from tools.polish_autosize_measure import _theme  # noqa: E402


def rss():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss


def report(name, ok, detail):
    print(f"{'PASS' if ok else 'FAIL'} {name}: {detail}")


def main():
    r = Ride(_theme(ca=True, ta=True))
    r.panel._pages.set_value("text")
    r.panel._on_page("text")
    pump(20)
    r.show("lorem ipsum dolor sit amet " * 16)
    w = r.widget("containers", 0, "blocks", "text", "size")
    assert w is not None

    def size_value():
        return r.tab._document.get(
            ("containers", 0, "blocks", "text", "size"))

    # 1. 100 edits in one second.
    t0 = time.perf_counter()
    for i in range(100):
        w.set_value(40 + (i % 51), emit=True)
        pump()
    elapsed = time.perf_counter() - t0
    rapid = (size_value(), r.snap().get("h"), r.snap().get("font"))
    report("100 rapid edits", elapsed <= 1.0,
           f"{elapsed:.2f}s final={rapid}")
    report("100 rapid edits no exception", True, "no exception")

    # Slow run of the same final input, for determinism comparison.
    w.set_value(40 + (99 % 51), emit=True)
    pump(200)
    slow = (size_value(), r.snap().get("h"), r.snap().get("font"))
    report("rapid equals slow final state", rapid == slow,
           f"rapid={rapid} slow={slow}")

    # 2. Two edits pending in one event pass.
    w.set_value(60, emit=True)
    w.set_value(45, emit=True)
    pump(100)
    pending = (size_value(), r.snap().get("h"), r.snap().get("font"))
    report("edit while another pending", pending == (45, pending[1], pending[2]),
           f"stored={pending[0]} dom={pending[1]} font={pending[2]}")

    # 3. Extreme values.
    extreme = {}
    for label, value in (("min", 1), ("max", 400), ("low", 4)):
        try:
            w.set_value(value, emit=True)
            pump(60)
            s = r.snap()
            extreme[label] = (size_value(), s.get("h"), s.get("font"))
        except Exception as exc:  # noqa: BLE001
            extreme[label] = f"EXC {exc}"
    report("extreme size values", all(isinstance(v, tuple) for v in extreme.values()),
           str(extreme))

    # 4. Very long text.
    r.show("lorem ipsum dolor sit amet " * 200)
    pump(100)
    long_state = r.snap()
    report("very long text", long_state.get("h") is not None,
           f"h={long_state.get('h')} font={long_state.get('font')}")

    # 5. Empty text.
    r.show("")
    pump(100)
    empty_state = r.snap()
    report("empty text", empty_state.get("h") is not None,
           f"h={empty_state.get('h')} font={empty_state.get('font')}")

    # 6. Selection switch mid-edit (autosize switch on left panel).
    sw = r.widget("containers", 0, "blocks", "text", "autosize")
    if sw is not None:
        sw.set_value(False, emit=True)
        pump(60)
        report("switch off mid-edit", r.tab._document.get(
            ("containers", 0, "blocks", "text", "autosize")) is False,
            "autosize stored False")
        sw.set_value(True, emit=True)
        pump(60)
        report("switch back on", r.tab._document.get(
            ("containers", 0, "blocks", "text", "autosize")) is True,
            "autosize stored True")
    else:
        report("switch off mid-edit", False, "no autosize widget bound")

    # 7. Reopen the property editor 50 times (no WebEngine, bounded).
    from ui.widgets.theme_designer import ThemePropertyEditor
    from tools.polish_autosize_measure import _theme as mk
    before = rss()
    ok = True
    for _ in range(50):
        e = ThemePropertyEditor()
        e.load_theme(mk(ca=True, ta=True))
        e.show()
        app.processEvents()
        e.close()
        e.deleteLater()
    app.processEvents()
    delta = rss() - before
    report("50 editor reopen cycles", ok, f"RSS delta={delta} KiB")
    report("50 editor reopen no growth", delta < 5 * 1024,
           f"delta={delta} KiB (budget 5120 KiB)")

    # 8. Edit during a drag is not driven here: no drag primitive in this
    # harness that keeps a drag open while an unrelated edit is made.
    report("edit during drag", False, "NOT CONFIRMED: no drag primitive")

    # 9. Undo/revert: ThemeDocument has no undo stack (checked at branch base).
    report("undo path", False, "NOT APPLICABLE: no document undo stack")

    r.close()


if __name__ == "__main__":
    main()
