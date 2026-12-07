#!/usr/bin/env python3
"""S10: Kosher's by-hand sequence for the text outline and group frames.

Shown Theme Designer tab with a real QWebEngine preview, driven with real
QTest mouse and keyboard events. Every step prints one PASS/FAIL line and the
ten frames it measured.

`python tools/s10_handtest.py`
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
from PyQt6.QtWidgets import QApplication, QLineEdit, QSpinBox  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)

from frame_capture import pump, text_of  # noqa: E402
from s10_group_frames import GroupRide, group_theme  # noqa: E402
from ui.theme_kit import ColorField, Switch  # noqa: E402

CID = "c1"


def _field(r, leaf):
    for w, _spec, path in r.tab._workspace.text_panel._bound_widgets:
        if path and tuple(path)[-1] == leaf:
            return w
    return None


def _outline(r):
    return r.tab._document.get(("containers", 0, "blocks", "text",
                                "text_outline"))


def _box(r, cid=CID):
    raw = r.js(f"""(function(){{
      const el = document.getElementById('rc-cont-{cid}');
      if (!el) return JSON.stringify({{missing: true}});
      const h = el.querySelector('.verse-text');
      return JSON.stringify({{h: el.clientHeight, w: el.clientWidth,
        font: h ? parseFloat(getComputedStyle(h).fontSize) : null}});}})()""")
    return json.loads(raw or "{}")


def _stroke(r):
    raw = r.js("""(function(){
      const h1 = document.querySelector('#rc-cont-c1 .verse-text');
      if (!h1) return JSON.stringify({missing: true});
      const svg = h1.querySelector('svg');
      const stroke = h1.querySelector('text[aria-hidden=true]') ||
        (svg ? svg.querySelector('text[fill=none][stroke]') : null);
      const span = stroke ? (stroke.querySelector('tspan') || stroke) : null;
      const fill = stroke ? stroke.nextElementSibling : null;
      const fillSpan = fill ? (fill.querySelector('tspan') || fill) : null;
      return JSON.stringify({
        svg: !!svg,
        width: span ? span.getAttribute('stroke-width') : null,
        color: span ? span.getAttribute('stroke') : null,
        fill: fillSpan ? fillSpan.getAttribute('fill') : null,
        errs: window.__errs || []});
    })()""")
    return json.loads(raw or "{}")


def _frames(r, count=10, hz=60):
    rows = []
    for _ in range(count):
        pump(int(1000 / hz))
        rows.append({
            "dom": (_box(r).get("h")),
            "group": (r.group_dom(CID) or {}).get("h"),
            "overlay": round(r.group_overlay(CID)["height"], 2),
            "stored": r.group_stored(),
            "stroke": _stroke(r).get("width"),
            "errs": _stroke(r).get("errs"),
        })
    return rows


def _print_frames(rows):
    header = (f"    {'#':>2} {'dom':>5} {'group':>6} {'overlay':>8} "
              f"{'stored':>6} {'stroke':>6}")
    print(header)
    for i, row in enumerate(rows):
        print(f"    {i:>2} {str(row['dom']):>5} {str(row['group']):>6} "
              f"{str(row['overlay']):>8} {str(row['stored']):>6} "
              f"{str(row['stroke']):>6}")


def _settled(rows):
    return all(
        row["group"] is not None and row["errs"] == []
        and abs(row["group"] - row["overlay"]) <= 0.5
        for row in rows)


def step_outline_on(r):
    enabled = _field(r, "text_outline").findChild(Switch)
    before = r.tab._document.revision
    QTest.mouseClick(enabled, Qt.MouseButton.LeftButton)
    pump(250)
    rev = r.tab._document.revision - before
    value = _outline(r)
    ok = value == "1px #000000" and rev == 1
    print(f"    stored {value!r}, revisions {rev}")
    return ("outline on", ok, f"{value!r}, {rev} revision")


def step_outline_width(r):
    field = _field(r, "text_outline")
    width = field.findChild(QSpinBox)
    before = r.tab._document.revision
    width.setFocus()
    QTest.keyClick(width, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClicks(width, "6")
    QTest.keyClick(width, Qt.Key.Key_Return)
    pump(250)
    rev = r.tab._document.revision - before
    value = _outline(r)
    ok = value == "6px #000000" and rev == 1
    print(f"    stored {value!r}, revisions {rev}")
    return ("outline width 6 px", ok, f"{value!r}, {rev} revision")


def step_outline_color(r):
    field = _field(r, "text_outline")
    color = field.findChild(ColorField)
    edit = color.findChild(QLineEdit)
    before = r.tab._document.revision
    edit.setFocus()
    QTest.keyClick(edit, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClicks(edit, "#ffffff")
    QTest.keyClick(edit, Qt.Key.Key_Return)
    pump(250)
    rev = r.tab._document.revision - before
    value = _outline(r)
    ok = value == "6px #ffffff" and rev == 1
    print(f"    stored {value!r}, revisions {rev}")
    return ("outline color #ffffff", ok, f"{value!r}, {rev} revision")


def step_outline_render(r):
    # Wait for the preview frame before the ten frame read.
    pump(400)
    rows = _frames(r)
    _print_frames(rows)
    stroke = _stroke(r)
    print(f"    rendered stroke {stroke}")
    ok = (stroke.get("svg") is True and stroke.get("width") == "12"
          and stroke.get("color") == "#ffffff" and _settled(rows)
          and not stroke.get("errs"))
    return ("outline rendered 6 px as 12 px stroke", ok,
            f"width {stroke.get('width')}, color {stroke.get('color')}")


def _grow_step(r, hz):
    r.show(text_of(600), wait=False)
    rows = _frames(r, hz=hz)
    _print_frames(rows)
    stored = {row["stored"] for row in rows}
    ok = (_settled(rows) and stored == {150}
          and (rows[0]["dom"] or 0) > 150)
    return (f"group frame follows growth at {hz} Hz", ok,
            f"stored {sorted(stored)}, overlay {rows[-1]['overlay']}")


def step_growth_60(r):
    return _grow_step(r, 60)


def step_growth_30(r):
    return _grow_step(r, 30)


def step_idle(r):
    before_serif = r.serif()
    before_updates = r.tab._workspace._overlay_update_count
    heights = []
    for _ in range(60):
        pump(int(1000 / 60))
        overlay = r.group_overlay(CID)
        heights.append(round(float(overlay["height"]), 3))
    after_serif = r.serif()
    moved = len(set(heights)) > 1
    updates = r.tab._workspace._overlay_update_count - before_updates
    ok = (after_serif.get("fits") == before_serif.get("fits")
          and updates == 0 and not moved)
    print(f"    fits {before_serif.get('fits')} -> {after_serif.get('fits')}, "
          f"overlay updates {updates}, height stable {not moved}")
    return ("idle 60 frames do no work", ok,
            f"updates {updates}, heights {sorted(set(heights))}")


def main() -> int:
    app = QApplication([sys.argv[0]])
    results = []
    r = GroupRide(group_theme())
    r.show(text_of(20))
    pump(300)
    for step in (step_outline_on, step_outline_width, step_outline_color,
                 step_outline_render, step_growth_60, step_growth_30,
                 step_idle):
        name, ok, detail = step(r)
        results.append((name, ok, detail))
        print(f"{'PASS' if ok else 'FAIL'} {name}: {detail}")
    r.close()

    print("\nS10 SUMMARY")
    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'} {name}: {detail}")
    return 0 if all(ok for _n, ok, _d in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
