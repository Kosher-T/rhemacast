#!/usr/bin/env python3
"""A7: Kosher's S9 by-hand sequence, driven with real QTest events.

create a container, long text, Autosize on (width grows), Grow order through
all three, Autosize off (returns to nominal, row hides with no orphan label),
on again, Max width edit, Size edit. Ten frames per step; one PASS/FAIL line.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS",
                      "--disable-gpu --no-sandbox --disable-dev-shm-usage")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication, QLineEdit  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)

from frame_capture import Ride, pump, text_of, theme  # noqa: E402
from ui.theme_kit import ChipSelect  # noqa: E402

CID = "hand-test"


def index(r) -> int:
    for i, c in enumerate(r.tab._document.snapshot()["containers"]):
        if c.get("id") == CID:
            return i
    return -1


def box(r, cid=CID):
    raw = r.js(f"""(function(){{
      const el=document.getElementById('rc-cont-{cid}');
      if(!el) return JSON.stringify({{missing:true}});
      const h=el.querySelector('.verse-text');
      return JSON.stringify({{w: el.clientWidth, h: el.clientHeight,
        font: h?parseFloat(getComputedStyle(h).fontSize):null}});}})()""")
    return json.loads(raw or "{}")


def frames(r, cid=CID, count=10, hz=60):
    rows = []
    for _ in range(count):
        pump(int(1000 / hz))
        dom = box(r, cid)
        ov = r.overlay_for(cid) or {}
        rows.append((dom.get("w"), dom.get("h"), ov.get("width"),
                     ov.get("height")))
    ok = all(a is not None and c is not None
             and abs(a - c) <= 0.5 and abs(b - d) <= 0.5
             for a, b, c, d in rows)
    return ok, rows


def widget(r, idx, leaf, panel=None):
    """Exact container path first, then any path under that container."""
    source = (panel or r.panel)._bound_widgets
    exact = loose = None
    for w, _s, p in source:
        t = tuple(p)
        if t == ("containers", idx, leaf):
            exact = w
        elif (len(t) >= 2 and t[0] == "containers" and t[1] == idx
              and t[-1] == leaf):
            loose = w
    return exact or loose


def type_into(field, value):
    edit = field.findChild(QLineEdit)
    QTest.mouseDClick(edit, Qt.MouseButton.LeftButton)
    QTest.keyClick(edit, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClicks(edit, str(value))
    QTest.keyClick(edit, Qt.Key.Key_Return)
    pump(60)


def main() -> int:
    app = QApplication([sys.argv[0]])
    import ui.dialogs as dialogs
    original = dialogs.get_validated_text
    dialogs.get_validated_text = lambda *a, **k: ("Hand test", True)
    results = []
    try:
        r = Ride(theme(autosize=False, text_autosize=False))
        r.show(text_of(12))
        for step in (step_create, step_long_text, step_text_off,
                     step_autosize_on,
                     step_orders, step_autosize_off, step_autosize_on_again,
                     step_max_width, step_size):
            name, ok, detail = step(r)
            results.append((name, ok, detail))
            print(f"{'PASS' if ok else 'FAIL'} {name}: {detail}")
        r.close()
    finally:
        dialogs.get_validated_text = original
    print("\nA7 SUMMARY")
    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'} {name}: {detail}")
    return 0 if all(ok for _n, ok, _d in results) else 1


def step_create(r):
    QTest.mouseClick(r.tab._workspace.strip.add_button,
                     Qt.MouseButton.LeftButton)
    pump(250)
    idx = index(r)
    ok = idx >= 0
    text = None
    if ok:
        r.tab._workspace.set_selected(CID, emit=True)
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
            f"id {CID} at index {idx}, text defaults {text}")


def step_long_text(r):
    resolved = r.tab._preview._resolved_theme(r.tab._document.snapshot())
    r.view.display_verse({"action": "display", "kind": "scripture",
                          "text": text_of(300), "reference": "John 11:35",
                          "translation": "", "theme_data": resolved})
    pump(300)
    data = box(r)
    ok = data.get("h") == 210 and (data.get("font") or 0) < 40
    return ("long text, text autosize on", ok, str(data))


def step_text_off(r):
    idx = index(r)
    panel = r.tab._workspace.text_panel
    switch = widget(r, idx, "autosize", panel=panel)
    assert switch is not None, "no text Autosize switch"
    QTest.mouseClick(switch, Qt.MouseButton.LeftButton)
    pump(250)
    stored = r.tab._document.get(
        ("containers", idx, "blocks", "text", "autosize"))
    data = box(r)
    ok = stored is False and data.get("font") == 40
    return ("text autosize off (font nominal)", ok,
            f"stored {stored}, {data}")


def _row(r, idx, leaf):
    for path, row in r.panel._bound_rows.items():
        if len(path) >= 2 and path[1] == idx and path[-1] == leaf:
            return row
    return None


def step_autosize_on(r):
    idx = index(r)
    r.click("containers", idx, "autosize")
    pump(200)
    stored = r.tab._document.get(("containers", idx, "autosize"))
    good, rows = frames(r)
    dom_w = rows[-1][0]
    default = r.tab._document.get(("containers", idx, "width"))
    order = r.tab._document.get(("containers", idx, "grow_order"))
    ok = (stored is True and order == "height-first"
          and dom_w > (default or 0) and good)
    return ("autosize on: width grows", ok,
            f"stored {stored}, grow_order {order}, width {default} -> "
            f"{dom_w}, overlay {rows[-1][2]}, ten frames agree {good}")


ORDERS = ["width-first", "keep-ratio", "height-first"]


def step_orders(r):
    idx = index(r)
    chips = widget(r, idx, "grow_order")
    detail, ok = [], chips is not None
    for value in ORDERS:
        pos = [o.value for o in chips._options].index(value)
        QTest.mouseClick(chips._chips[pos], Qt.MouseButton.LeftButton)
        pump(250)
        stored = r.tab._document.get(("containers", idx, "grow_order"))
        data = box(r)
        good, rows = frames(r)
        ratio = ((data.get("w") or 0) / data["h"]) if data.get("h") else 0
        detail.append(f"{value}: stored {stored}, {data.get('w')}x"
                      f"{data.get('h')} ratio {ratio:.2f}, frames {good}")
        ok = ok and stored == value and good
        if value == "keep-ratio":
            nominal = r.tab._document.get(("containers", idx, "width"))
            height = r.tab._document.get(("containers", idx, "height"))
            want = nominal / height if height else 0
            ok = ok and abs(ratio - want) <= 0.02
    return ("grow order through all three", ok, " | ".join(detail))


def step_autosize_off(r):
    idx = index(r)
    r.click("containers", idx, "autosize")
    pump(250)
    stored = r.tab._document.get(("containers", idx, "autosize"))
    data = box(r)
    width = r.tab._document.get(("containers", idx, "width"))
    height = r.tab._document.get(("containers", idx, "height"))
    labels = {}
    for leaf in ("grow_order", "max_width", "max_height"):
        row = _row(r, idx, leaf)
        labels[leaf] = (row.isVisible() if row is not None else None)
    orphan = [w for w, _s, p in r.panel._bound_widgets
              if tuple(p)[:2] == ("containers", idx)
              and tuple(p)[-1] in ("grow_order", "max_width", "max_height")
              and w.isVisible()]
    ok = (stored is False
          and abs((data.get("w") or 0) - (width or 0)) <= 0.5
          and abs((data.get("h") or 0) - (height or 0)) <= 0.5
          and all(v is False for v in labels.values()) and not orphan)
    return ("autosize off: nominal, rows hidden", ok,
            f"stored {stored}, box {data.get('w')}x{data.get('h')} = "
            f"{width}x{height}, rows {labels}, orphan controls {orphan}")


def step_autosize_on_again(r):
    idx = index(r)
    r.click("containers", idx, "autosize")
    pump(250)
    data = box(r)
    good, rows = frames(r)
    width = r.tab._document.get(("containers", idx, "width"))
    ok = (r.tab._document.get(("containers", idx, "autosize")) is True
          and (data.get("w") or 0) > (width or 0) and good)
    return ("autosize on again: grows, rows return", ok,
            f"box {data.get('w')}x{data.get('h')}, overlay "
            f"{rows[-1][2]}x{rows[-1][3]}, frames {good}")


def step_max_width(r):
    idx = index(r)
    field = widget(r, idx, "max_width")
    type_into(field, 700)
    pump(200)
    stored = r.tab._document.get(("containers", idx, "max_width"))
    data = box(r)
    good, rows = frames(r)
    ok = stored in (700, "700px") and (data.get("w") or 0) <= 700.5 and good
    return ("max width edit", ok,
            f"stored {stored}, box {data.get('w')}x{data.get('h')}, "
            f"overlay {rows[-1][2]}x{rows[-1][3]}")


def step_size(r):
    idx = index(r)
    panel = r.tab._workspace.text_panel
    field = None
    for w, _sp, path in panel._bound_widgets:
        if tuple(path)[:2] == ("containers", idx) and tuple(path)[-1] == "size":
            field = w
            break
    assert field is not None, "no Size field"
    type_into(field, 30)
    pump(200)
    stored = r.tab._document.get(
        ("containers", idx, "blocks", "text", "size"))
    data = box(r)
    good, rows = frames(r)
    ok = stored in (30, "30px") and good
    return ("size edit", ok,
            f"stored {stored}, font {data.get('font')}, "
            f"box {data.get('w')}x{data.get('h')}")


if __name__ == "__main__":
    raise SystemExit(main())
