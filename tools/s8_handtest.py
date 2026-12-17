#!/usr/bin/env python3
"""A7: the by-hand sequence Kosher runs, driven with real QTest events.

create a container, long text, Autosize on/off/on, order, Size, drag a handle,
Ctrl+Z. Ten frames after each step; one PASS/FAIL line per step.
"""
from __future__ import annotations

import copy
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS",
                      "--disable-gpu --no-sandbox --disable-dev-shm-usage")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QPoint, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)

from frame_capture import Ride, pump, text_of, theme  # noqa: E402
from ui.theme_kit import ChipSelect  # noqa: E402


def frames_agree(r, cid, count=10, hz=60):
    """Ten frames: every frame's dom height vs the overlay height."""
    period = int(1000 / hz)
    rows = []
    for _ in range(count):
        pump(period)
        dom = r.js(f"""(function(){{const el=document.getElementById('rc-cont-{cid}');
          return el ? el.clientHeight : null;}})()""")
        ov = (r.overlay_for(cid) or {}).get("height")
        rows.append((dom, ov))
    good = [i for i, (d, o) in enumerate(rows)
            if d is not None and o is not None and abs(d - o) <= 0.5]
    return good, rows


def main():
    app = QApplication([sys.argv[0]])
    import ui.dialogs as dialogs
    original = dialogs.get_validated_text
    dialogs.get_validated_text = lambda *a, **k: ("Hand test", True)
    results = []
    try:
        r = Ride(theme(autosize=False, text_autosize=False))
        r.show(text_of(12))
        for step in (step_create, step_long_text, step_text_off,
                     lambda x: step_autosize(x, True),
                     lambda x: step_autosize(x, False),
                     lambda x: step_autosize(x, True),
                     step_order, step_size, step_drag, step_undo):
            results.append(step(r))
            name, ok, detail = results[-1]
            print(f"{'PASS' if ok else 'FAIL'} {name}: {detail}")
        r.close()
    finally:
        dialogs.get_validated_text = original
    print("\nA7 SUMMARY")
    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'} {name}: {detail}")
    return 0 if all(ok for _n, ok, _d in results) else 1


def _cid():
    return "hand-test"


def _index(r):
    for i, c in enumerate(r.tab._document.snapshot()["containers"]):
        if c.get("id") == _cid():
            return i
    return -1


def step_create(r):
    QTest.mouseClick(r.tab._workspace.strip.add_button,
                     Qt.MouseButton.LeftButton)
    pump(250)
    idx = _index(r)
    ok = idx >= 0
    text = None
    if ok:
        r.tab._workspace.set_selected(_cid(), emit=True)
        pump(150)
        pills = next(c for c in r.panel.findChildren(ChipSelect)
                     if {"verse", "none", "custom"} <=
                     {o.value for o in c._options})
        verse = next(c for c in pills._chips
                     if c.option().value == "verse")
        QTest.mouseClick(verse, Qt.MouseButton.LeftButton)
        pump(150)
        text = r.tab._document.get(("containers", idx, "blocks", "text")) or {}
        ok = text.get("size") == 40 and text.get("color") == "#f8fafc"
    return ("create container", ok,
            f"index {idx}, text defaults {text if idx >= 0 else None}")


def _show_new(r, text):
    resolved = r.tab._preview._resolved_theme(r.tab._document.snapshot())
    r.view.display_verse({"action": "display", "kind": "scripture",
                          "text": text, "reference": "John 11:35",
                          "translation": "", "theme_data": resolved})


def step_long_text(r):
    _show_new(r, text_of(300))
    pump(300)
    dom = r.js(f"""(function(){{const el=document.getElementById('rc-cont-{_cid()}');
      const h=el?el.querySelector('.verse-text'):null;
      return JSON.stringify({{h: el?el.clientHeight:null,
        font: h?parseFloat(getComputedStyle(h).fontSize):null,
        color: h?getComputedStyle(h).color:null}});}})()""")
    data = json.loads(dom)
    # Text Autosize defaults to on for a new container, so font-first shrinks.
    ok = data.get("h") == 210 and data.get("font") and data["font"] < 40
    return ("long text (text autosize on)", ok, str(data))


def step_text_off(r):
    idx = _index(r)
    panel = r.tab._workspace.text_panel
    switch = next(w for w, _s, p in panel._bound_widgets
                  if tuple(p) == ("containers", idx, "blocks",
                                  "text", "autosize"))
    QTest.mouseClick(switch, Qt.MouseButton.LeftButton)
    pump(250)
    stored = r.tab._document.get(
        ("containers", idx, "blocks", "text", "autosize"))
    data = json.loads(r.js(f"""(function(){{const el=document.getElementById('rc-cont-{_cid()}');
      const h=el?el.querySelector('.verse-text'):null;
      return JSON.stringify({{h: el?el.clientHeight:null,
        font: h?parseFloat(getComputedStyle(h).fontSize):null}});}})()"""))
    ok = stored is False and data.get("font") == 40 and data.get("h") == 210
    return ("text autosize off", ok, f"stored {stored}, {data}")


def step_autosize(r, on):
    idx = _index(r)
    r.click("containers", idx, "autosize")
    pump(200)
    stored = r.tab._document.get(("containers", idx, "autosize"))
    good, rows = frames_agree(r, _cid())
    dom = rows[-1][0]
    grown = dom > 210 if on else dom == 210
    ok = stored is on and grown and bool(good) and good[0] <= 2
    return (f"autosize {'on' if on else 'off'}", ok,
            f"stored {stored}, dom {dom}, overlay {rows[-1][1]}, "
            f"agree frames {good}")


def step_order(r):
    idx = _index(r)
    panel = r.tab._workspace.text_panel
    order_w = next(w for w, _s, p in panel._bound_widgets
                   if tuple(p)[-1] == "autosize_order")
    QTest.mouseClick(order_w, Qt.MouseButton.LeftButton)
    pump(150)
    from PyQt6.QtWidgets import QListView
    view = order_w._popup.findChild(QListView)
    target = next(i for i, o in enumerate(order_w._options)
                  if o.value == "container-first")
    rect = view.visualRect(view.model().index(target, 0))
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton,
                     pos=rect.center())
    pump(300)
    stored = r.tab._document.get(
        ("containers", idx, "blocks", "text", "autosize_order"))
    good, rows = frames_agree(r, _cid())
    ok = stored == "container-first" and rows[-1][0] > 210
    return ("order container-first", ok,
            f"stored {stored}, dom {rows[-1][0]}, overlay {rows[-1][1]}, "
            f"agree frames {good}")


def step_size(r):
    idx = _index(r)
    panel = r.tab._workspace.text_panel
    field = next(w for w, _s, p in panel._bound_widgets
                 if tuple(p) == ("containers", idx, "blocks", "text", "size"))
    edit = field._edit
    QTest.mouseDClick(edit, Qt.MouseButton.LeftButton)
    QTest.keyClick(edit, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    r._size_before = r.tab._document.get(
        ("containers", idx, "blocks", "text", "size"))
    QTest.keyClicks(edit, "40")
    QTest.keyClick(edit, Qt.Key.Key_Return)
    pump(300)
    stored = r.tab._document.get(("containers", idx, "blocks", "text", "size"))
    good, rows = frames_agree(r, _cid())
    ok = stored == 40 and bool(good)
    return ("edit Size 40", ok,
            f"stored {stored}, dom {rows[-1][0]}, overlay {rows[-1][1]}, "
            f"agree frames {good}")


def step_drag(r):
    surf = r.tab._workspace.canvas.surface
    box = next(b for b in r.tab._workspace._boxes() if b.id == _cid())
    zoom = getattr(surf, "_zoom", 1.0)
    rect = surf._box_rect(box)
    center = rect.center()
    before = copy.deepcopy(
        r.tab._document.get(("containers", _index(r), "position")))
    center = QPoint(int(center.x()), int(center.y()))
    QTest.mousePress(surf, Qt.MouseButton.LeftButton, pos=center)
    for step in range(1, 6):
        QTest.mouseMove(surf, center + QPoint(-4 * step, -2 * step))
        pump(10)
    QTest.mouseRelease(surf, Qt.MouseButton.LeftButton,
                       pos=center + QPoint(-20, -10))
    pump(250)
    after = copy.deepcopy(r.tab._document.get(
        ("containers", _index(r), "position")))
    before_x = before.get("canvas", {}).get("x")
    after_x = after.get("canvas", {}).get("x")
    print(f"DRAG release x {before_x} -> {after_x}")
    good, rows = frames_agree(r, _cid())
    moved = before_x != after_x
    ok = moved and bool(good)
    return ("drag a handle", ok,
            f"position changed {moved}, dom {rows[-1][0]}, "
            f"overlay {rows[-1][1]}, agree frames {good}")


def step_undo(r):
    idx = _index(r)
    size_path = ("containers", idx, "blocks", "text", "size")
    position_path = ("containers", idx, "position")
    before_position = copy.deepcopy(r.tab._document.get(position_path))
    before_size = r.tab._document.get(size_path)
    surf = r.tab._workspace.canvas.surface
    surf.setFocus()
    QTest.keyClick(surf, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    pump(300)
    after_position = copy.deepcopy(r.tab._document.get(position_path))
    after_size = r.tab._document.get(size_path)
    after_first = r.tab._document.snapshot()
    QTest.keyClick(surf, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    pump(300)
    final_position = copy.deepcopy(r.tab._document.get(position_path))
    final_size = r.tab._document.get(size_path)
    after_second = r.tab._document.snapshot()
    # The last action is the drag, so the first undo restores the position and
    # leaves the size alone. The second undo reaches the Size step (or, when
    # 40 was already stored, the step before it) and never moves the position.
    size_before_step = getattr(r, "_size_before", before_size)
    # before_position is the post-drag value: the first undo must leave it.
    first_ok = after_position != before_position and after_size == 40
    second_ok = (final_position == after_position
                 and final_size == size_before_step
                 and after_second != after_first)
    ok = first_ok and second_ok
    return ("Ctrl+Z after drag (position, then size)", ok,
            f"position {before_position.get('canvas', {}).get('x')} -> "
            f"{after_position.get('canvas', {}).get('x')} -> "
            f"{final_position.get('canvas', {}).get('x')}, "
            f"size {before_size} -> {after_size} -> {final_size} "
            f"(pre-step {size_before_step})")


if __name__ == "__main__":
    raise SystemExit(main())
