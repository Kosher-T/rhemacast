#!/usr/bin/env python3
"""S8 frame protocol: real Theme Designer window, per-frame numbers, strips.

Runs the production ThemeDesignerTab with a real QWebEngine preview on the
offscreen platform (the web view paints; grab() is not blank). Frame step is
one wait of 1000/hz, so the same code runs at 60 Hz and 30 Hz and lag shows
up as a different frame index.

Per frame it records stored height, the Python resolved rect, the DOM height,
the Qt overlay rect (_box_rect / zoom), font px, color and text overflow, and
saves the canvas grab. Strips are tiled with Qt (no Pillow dependency).

    python tools/frame_capture.py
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

from PyQt6.QtCore import QEventLoop, QTimer, Qt  # noqa: E402
from PyQt6.QtGui import QColor, QFont, QImage, QPainter  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)

import ui.tabs.theme_designer_tab as tabmod  # noqa: E402
from core import theme_schema as schema  # noqa: E402
from ui.widgets.theme_designer import container_geometry as geometry  # noqa: E402

WRAP = "lorem ipsum dolor sit amet consectetur "
SHOTS = ROOT / "docs/screenshots/s8"
FRAMES = 10
SETTLE = 30


def text_of(n: int) -> str:
    return (WRAP * ((n // len(WRAP)) + 1))[:n]


def theme(*, autosize=True, order="font-first", text_autosize=True,
          height=150, max_height=300, size="60px", min_size="20px",
          position=None, color="#ff0000", width=600):
    text = {"size": size, "min_size": min_size, "autosize": text_autosize,
            "autosize_order": order, "color": color,
            "font_family": "sans-serif", "line_height": 1.2}
    c1 = {"id": "c1", "label": "c1", "type": "verse", "visible": True,
          "layer": 10,
          "position": position or {"mode": "canvas",
                                   "canvas": {"aligned": "top_left",
                                              "x": 0, "y": 0}},
          "width": width, "height": height,
          "blocks": {"text": text, "body": {}}}
    if autosize is not None:
        c1["autosize"] = autosize
    if max_height is not None:
        c1["max_height"] = max_height
    c2 = {"id": "c2", "label": "c2", "type": "custom", "visible": True,
          "layer": 0,
          "position": {"mode": "canvas",
                       "canvas": {"aligned": "bottom_left"}},
          "width": 300, "height": 60}
    return {"schema_version": 2, "name": "s8", "kind": "scripture",
            "canvas": {"width": 800, "height": 600}, "groups": {},
            "containers": [c1, c2]}


def pump(ms=0):
    app = QApplication.instance()
    if ms:
        QTest.qWait(ms)
    app.processEvents()


class Ride:
    def __init__(self, data):
        self.tab = tabmod.ThemeDesignerTab()
        self.tab.resize(1500, 950)
        self.tab.show()
        pump(30)
        self.tab._document.replace(data, source=object())
        pump(30)
        self.view = self.tab._preview._view
        deadline = time.time() + 20
        while time.time() < deadline and not self.view._page_ready:
            pump(20)
        assert self.view._page_ready, "preview page never loaded"
        self.panel = self.tab._properties_panel
        self.panel._pages.set_value("container")
        self.panel._on_page("container")
        pump(20)

    def close(self):
        self.tab.close()
        pump(20)

    def show(self, text, *, wait=True):
        resolved = self.tab._preview._resolved_theme(
            self.tab._document.snapshot())
        self.view.display_verse({
            "action": "display", "kind": "scripture", "text": text,
            "reference": "John 11:35", "translation": "",
            # A custom container shows the body through its slot, never
            # through the verse text field.
            "slots": {"custom": text, "custom_2": "John 11:35"},
            "theme_data": resolved})
        if wait:
            pump(400)

    def js(self, expr):
        box = {}
        loop = QEventLoop()

        def cb(value):
            box["v"] = value
            loop.quit()
        self.view.page().runJavaScript(expr, cb)
        QTimer.singleShot(4000, loop.quit)
        loop.exec()
        return box.get("v")

    def snap(self):
        raw = self.js("""(function(){
          const el = document.getElementById('rc-cont-c1');
          if (!el) return JSON.stringify({missing: true});
          const h1 = el.querySelector('.verse-text');
          const cs = getComputedStyle(el);
          const pad = (parseFloat(cs.paddingTop) || 0)
                    + (parseFloat(cs.paddingBottom) || 0);
          const target = Math.max(1, el.clientHeight - pad);
          const m = h1 ? (parseInt(getComputedStyle(h1).marginBottom) || 0) : 0;
          const gap = parseFloat(cs.rowGap) || 0;
          const need = h1 ? h1.offsetHeight + m + (h1 && el.querySelector('.verse-ref')
              ? el.querySelector('.verse-ref').offsetHeight + gap : 0) : null;
          return JSON.stringify({h: el.clientHeight,
            font: h1 ? parseFloat(getComputedStyle(h1).fontSize) : null,
            color: h1 ? getComputedStyle(h1).color : null,
            overflow: need != null ? need > target + 0.5 : null});})()""")
        return json.loads(raw) if raw else {"missing": True}

    def stored(self):
        return self.tab._document.get(("containers", 0, "height"))

    def resolved(self):
        c = self.tab._document.snapshot()["containers"]
        return geometry.resolve_scene(c, (800.0, 600.0))["c1"]

    def overlay(self):
        surf = self.tab._workspace.canvas.surface
        zoom = getattr(surf, "_zoom", 1.0)
        for box in self.tab._workspace._boxes():
            if box.id == "c1":
                r = surf._box_rect(box)
                return {"left": r.x() / zoom, "top": r.y() / zoom,
                        "width": r.width() / zoom, "height": r.height() / zoom}
        return None

    def overlay_for(self, cid):
        surf = self.tab._workspace.canvas.surface
        zoom = getattr(surf, "_zoom", 1.0)
        for box in self.tab._workspace._boxes():
            if box.id == cid:
                r = surf._box_rect(box)
                return {"left": r.x() / zoom, "top": r.y() / zoom,
                        "width": r.width() / zoom, "height": r.height() / zoom}
        return None

    def widget(self, *path):
        for w, _spec, p in self.panel._bound_widgets:
            if tuple(p) == tuple(path):
                return w
        return None

    def click(self, *path):
        w = self.widget(*path)
        assert w is not None, path
        QTest.mouseClick(w, Qt.MouseButton.LeftButton)
        pump(0)

    def edit_height(self, value):
        from PyQt6.QtWidgets import QLineEdit
        field = self.widget("containers", 0, "height").findChild(QLineEdit)
        QTest.mouseDClick(field, Qt.MouseButton.LeftButton)
        QTest.keyClick(field, Qt.Key.Key_A,
                       Qt.KeyboardModifier.ControlModifier)
        QTest.keyClicks(field, str(value))
        QTest.keyClick(field, Qt.Key.Key_Return)
        pump(0)


def frame_table(ride, action, *, hz=60, name="scenario", monotonic=True):
    period = int(1000 / hz)
    action()
    rows = []
    shots = []
    rows.append(record(ride, 0, shots))
    for i in range(1, FRAMES):
        pump(period)
        rows.append(record(ride, i, shots))
    for _ in range(SETTLE - FRAMES + 1):
        pump(period)
    rows.append(record(ride, SETTLE, shots))
    strip_path = make_strip(shots, name, hz)
    print(f"\n{name} @ {hz} Hz   ({strip_path.name})")
    print(f"{'frame':>5} {'stored':>8} {'resolved':>9} {'dom_h':>7} "
          f"{'overlay':>8} {'font':>6} {'color':>18} {'over':>5}")
    for row in rows:
        print(f"{row['i']:>5} {row['stored']:>8} {row['resolved']:>9} "
              f"{row['dom']:>7} {row['overlay']:>8} {row['font']:>6} "
              f"{row['color']:>18} {str(row['overflow']):>5}")
    checks = []
    settle = rows[-1]
    gate = 2 if hz == 60 else 3
    gate_row = rows[min(gate, len(rows) - 1)]
    ok = (abs((gate_row["dom"] or 0) - (gate_row["overlay"] or 0)) <= 0.5
          and abs((gate_row["dom"] or 0) - (settle["dom"] or 0)) <= 0.5)
    checks.append(("L1/L2 by frame %d dom=overlay=settle" % gate, ok))
    # The Python resolver knows stored geometry only; growth is a renderer
    # fact. It must equal the stored height on every frame, never the DOM.
    checks.append(("resolved == stored (nominal)", all(
        abs((r["resolved"] or 0) - float(r["stored"] or 0)) <= 0.01
        for r in rows)))
    heights = [r["dom"] for r in rows]
    if monotonic:
        mono = all(b >= a for a, b in zip(heights, heights[1:]))
        checks.append(("L2 dom_h monotonic", mono))
    checks.append(("stored never changes",
                   len({r["stored"] for r in rows}) == 1))
    checks.append(("frame 30 == frame 9",
                   abs((rows[-1]["dom"] or 0) - (rows[9]["dom"] or 0)) <= 0.5))
    for label, value in checks:
        print(("PASS " if value else "FAIL ") + label)
    return rows, all(v for _l, v in checks)


def record(ride, index, shots):
    dom = ride.snap()
    ov = ride.overlay()
    res = ride.resolved()
    if index in (0, 1, 2, 5, 9, SETTLE):
        img = ride.tab._workspace.canvas.grab().toImage()
        shots.append((index, img.copy()))
    return {"i": index, "stored": ride.stored(),
            "resolved": round(float(res["height"]), 2),
            "dom": dom.get("h"), "overlay": round(ov["height"], 2)
            if ov else None,
            "font": dom.get("font"), "color": dom.get("color"),
            "overflow": dom.get("overflow")}


def make_strip(shots, name, hz):
    SHOTS.mkdir(parents=True, exist_ok=True)
    cols = 4
    cell_w, cell_h = 320, 240
    rows = (len(shots) + cols - 1) // cols
    sheet = QImage(cols * cell_w, rows * (cell_h + 18), QImage.Format.Format_RGB32)
    sheet.fill(QColor("#101014"))
    painter = QPainter(sheet)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.setPen(QColor("#ffffff"))
    painter.setFont(QFont("Sans Serif", 10))
    for n, (index, img) in enumerate(shots):
        x = (n % cols) * cell_w
        y = (n // cols) * (cell_h + 18)
        scaled = img.scaled(cell_w, cell_h, Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation)
        painter.drawImage(x, y + 18, scaled)
        painter.drawText(x + 6, y + 14, f"frame {index}")
    painter.end()
    path = SHOTS / f"{name}_{hz}hz_strip.png"
    sheet.save(str(path))
    return path


def lag_probe(hz, label, make_action, base_text=text_of(12)):
    r = Ride(theme(autosize=True, text_autosize=False))
    r.show(base_text)
    base_h = r.snap()["h"]
    period = int(1000 / hz)
    make_action(r)
    first_dom = None
    first_match = None
    for i in range(12):
        pump(period)
        dom = r.snap()["h"]
        ok = r.overlay()
        ov_h = (ok or {}).get("height")
        if first_dom is None and dom != base_h:
            first_dom = i
        if (first_dom is not None and ov_h is not None
                and abs(ov_h - dom) <= 0.5 and first_match is None):
            first_match = i
            break
    r.close()
    gate = 2 if hz == 60 else 3
    print(f"LAG {label} @ {hz} Hz: first dom change frame {first_dom}, "
          f"overlay matched frame {first_match} "
          f"({'PASS' if first_match is not None and first_match <= gate else 'FAIL'} "
          f"gate {gate})")
    return first_match is not None and first_match <= gate


def timing_run(count=60):
    from PyQt6.QtWidgets import QLineEdit
    r = Ride(theme(autosize=True, text_autosize=True, size="60px"))
    r.show(text_of(60))
    text_panel = r.tab._workspace.text_panel
    field = next(w for w, _sp, p in text_panel._bound_widgets
                 if tuple(p)[-1] == "size")
    edit = field._edit
    assert edit is not None, "no Size field"

    def wait_until(predicate, limit=1.0):
        start = time.perf_counter()
        while (time.perf_counter() - start) < limit:
            if predicate():
                return (time.perf_counter() - start) * 1000
            pump(1)
        return (time.perf_counter() - start) * 1000

    model, dom = [], []
    for i in range(count):
        value = 30 + (i % 40)
        rev = r.tab._document.revision
        serial = r.js("window._rcPaintSerial||0") or 0
        t0 = time.perf_counter()
        QTest.mouseDClick(edit, Qt.MouseButton.LeftButton)
        QTest.keyClick(edit, Qt.Key.Key_A,
                       Qt.KeyboardModifier.ControlModifier)
        QTest.keyClicks(edit, str(value))
        QTest.keyClick(edit, Qt.Key.Key_Return)
        model.append(wait_until(lambda: r.tab._document.revision != rev))
        # Autosize may shrink the rendered font below the typed Size, so wait
        # for the page to paint this edit (paint serial), not for font == size.
        dom.append(wait_until(lambda: (r.js("window._rcPaintSerial||0")
                                       or 0) > serial, 0.5))
    toggles_model, toggles_overlay = [], []
    switch = r.widget("containers", 0, "autosize")
    for i in range(count):
        rev = r.tab._document.revision
        t0 = time.perf_counter()
        QTest.mouseClick(switch, Qt.MouseButton.LeftButton)
        toggles_model.append(
            wait_until(lambda: r.tab._document.revision != rev))
        toggles_overlay.append(wait_until(
            lambda: (lambda o, d: o is not None
                     and abs(o["height"] - d.get("h", -999)) <= 0.5)(
                         r.overlay(), r.snap()), 0.5))
    def report(label, values):
        ordered = sorted(values[1:]) or values
        p95 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))]
        print(f"TIMING {label}: first {values[0]:.1f} ms, "
              f"median {ordered[len(ordered)//2]:.1f} ms, "
              f"p95 {p95:.1f} ms")
    report("size edit to model", model)
    report("size edit to preview DOM", dom)
    report("autosize toggle to model", toggles_model)
    report("autosize toggle to overlay match", toggles_overlay)
    r.close()
    return 0


def main() -> int:
    app = QApplication([sys.argv[0]])
    results = {}
    if "--timing" in sys.argv:
        return timing_run()

    if "--lag" in sys.argv:
        ok = True
        for hz in (60, 30):
            ok &= lag_probe(hz, "content grow",
                            lambda r: r.show(text_of(300), wait=False))
            ok &= lag_probe(hz, "panel height edit",
                            lambda r: r.edit_height(120))
        print("LAG RESULTS", "PASS" if ok else "FAIL")
        return 0 if ok else 1

    for hz in (60, 30):
        # V1: autosize on, text autosize off.
        r = Ride(theme(autosize=True, text_autosize=False))
        r.show(text_of(12))
        _, ok = frame_table(r, lambda: r.show(text_of(300), wait=False), hz=hz,
                            name="v1_grow_300", monotonic=True)
        results[f"V1@{hz}"] = ok
        r.close()

        # V4: autosize off, long text.
        r = Ride(theme(autosize=False, text_autosize=False))
        r.show(text_of(12))
        _, ok = frame_table(r, lambda: r.show(text_of(300), wait=False), hz=hz,
                            name="v4_off_300", monotonic=False)
        results[f"V4@{hz}"] = ok
        r.close()

        # V2/V3: both orders, lengths 40 / 100 / 400.
        for order in ("font-first", "container-first"):
            for length in (40, 100, 400):
                r = Ride(theme(autosize=True, text_autosize=True,
                               order=order))
                r.show(text_of(12))
                _, ok = frame_table(
                    r, lambda n=length: r.show(text_of(n), wait=False), hz=hz,
                    name=f"{'v2' if order == 'font-first' else 'v3'}_"
                         f"{order.split('-')[0]}_{length}",
                    monotonic=True)
                results[f"{order}/{length}@{hz}"] = ok
                r.close()

        # V8: anchors.
        for edge, pos in (
                ("top", {"mode": "canvas",
                         "canvas": {"aligned": "top", "anchor": "top",
                                    "offsets": True, "x": 0, "y": 100}}),
                ("center", {"mode": "canvas",
                            "canvas": {"aligned": "center",
                                       "anchor": "center"}}),
                ("bottom", {"mode": "canvas",
                            "canvas": {"aligned": "bottom",
                                       "anchor": "bottom",
                                       "offsets": True, "x": 0, "y": 100}})):
            r = Ride(theme(autosize=True, text_autosize=False, position=pos))
            r.show(text_of(12))
            before = r.js("JSON.stringify(_sceneRect({id:'c1'}))")
            before = json.loads(before)
            _, ok = frame_table(
                r, lambda: r.show(text_of(300), wait=False), hz=hz,
                name=f"v8_{edge}", monotonic=True)
            after = json.loads(r.js("JSON.stringify(_sceneRect({id:'c1'}))"))
            def pin(rect):
                if edge == "top":
                    return rect["top"]
                if edge == "bottom":
                    return rect["top"] + rect["height"]
                return rect["top"] + rect["height"] / 2
            pinned = abs(pin(after) - pin(before)) <= 0.01
            print(("PASS " if pinned else "FAIL ")
                  + f"G7 {edge} pinned edge before={pin(before)} "
                    f"after={pin(after)}")
            results[f"anchor/{edge}@{hz}"] = ok and pinned
            r.close()

    # V7: panel edit, 60 Hz only (overlay vs DOM).
    r = Ride(theme(autosize=False))
    r.show(text_of(12))
    _, ok = frame_table(r, lambda: r.edit_height(120), hz=60,
                        name="v7_panel_height", monotonic=False)
    results["V7@60"] = ok
    r.close()

    # V5: a new container through the strip + button.
    import ui.dialogs as dialogs
    original = dialogs.get_validated_text
    dialogs.get_validated_text = lambda *a, **k: ("Lower third", True)
    try:
        r = Ride(theme(autosize=True))
        QTest.mouseClick(r.tab._workspace.strip.add_button,
                         Qt.MouseButton.LeftButton)
        pump(300)
        new = [c for c in r.tab._document.snapshot()["containers"]
               if c.get("id") == "lower-third"][0]
        edited = r.tab._document.snapshot()["containers"][0]
        print("\nV5 new container", json.dumps({
            k: new.get(k) for k in ("type", "autosize", "max_height")}))
        print("V5 new text block", json.dumps(new["blocks"]["text"]))
        print("V5 edited keys", len(_paths(edited)), "new keys",
              len(_paths(new)),
              "missing", sorted(_paths(edited) - _paths(new)))
        # Select the new container and show a short sample: frame 0 values.
        r.tab._workspace.set_selected("lower-third", emit=True)
        pump(150)
        # Real click on the Verse chip, exactly as the operator switches type.
        idx = next(i for i, c in enumerate(r.tab._document.snapshot()["containers"])
                   if c.get("id") == "lower-third")
        from ui.theme_kit import ChipSelect
        pills = next(c for c in r.panel.findChildren(ChipSelect)
                     if {"verse", "none", "custom"} <=
                     {o.value for o in c._options})
        verse = next(c for c in pills._chips
                     if c.option().value == "verse")
        QTest.mouseClick(verse, Qt.MouseButton.LeftButton)
        pump(250)
        new = r.tab._document.snapshot()["containers"][idx]
        resolved = r.tab._preview._resolved_theme(r.tab._document.snapshot())
        r.view.display_verse({"action": "display", "kind": "scripture",
                              "text": "35 Jesus wept.", "reference": "John 11:35",
                              "translation": "", "theme_data": resolved})
        pump(400)
        dom = r.js("""(function(){
          const el = document.getElementById('rc-cont-lower-third');
          const h1 = el ? el.querySelector('.verse-text') : null;
          return JSON.stringify({font: h1 ? parseFloat(getComputedStyle(h1).fontSize) : null,
            color: h1 ? getComputedStyle(h1).color : null});})()""")
        print("V5 new container DOM at rest", dom)
        print("V5 stored text size", new["blocks"]["text"]["size"],
              "color", new["blocks"]["text"]["color"],
              "autosize", new["blocks"]["text"]["autosize"],
              "container autosize", new.get("autosize"))
        results["V5"] = True
        r.close()
    finally:
        dialogs.get_validated_text = original

    # V6: row hiding grabs (left pane).
    r = Ride(theme(autosize=False))
    r.show(text_of(40))
    off = SHOTS / "v6_rows_off.png"
    r.tab._properties_panel.grab().save(str(off))
    r.click("containers", 0, "autosize")
    pump(200)
    on = SHOTS / "v6_rows_on.png"
    r.tab._properties_panel.grab().save(str(on))
    print(f"\nV6 off {off}\nV6 on {on}")
    results["V6"] = True
    r.close()

    # V9: no text field exists in the designer; drive the payload path.
    r = Ride(theme(autosize=True, text_autosize=False))
    base = text_of(20)
    r.show(base)
    ok = True
    last = r.snap()["h"]
    for ch in "abcdefghij":
        r.show(base + ch)
        pump(17)
        now = r.snap()
        ov = r.overlay()
        same = abs((ov or {}).get("height", -1) - now["h"]) <= 0.5
        ok = ok and same
        print(f"V9 char {ch!r}: dom {now['h']} overlay "
              f"{(ov or {}).get('height')} {'PASS' if same else 'FAIL'}")
    print("V9 (no text field in the designer; payload path used)")
    results["V9"] = ok
    r.close()

    # V10: Ctrl+Z after a growth-causing toggle.
    r = Ride(theme(autosize=False, text_autosize=False))
    r.show(text_of(300))
    r.click("containers", 0, "autosize")
    pump(400)
    grown_h = r.snap()["h"]
    from PyQt6.QtWidgets import QLineEdit
    focus = r.widget("containers", 0, "max_height")
    edit = focus.findChild(QLineEdit)
    QTest.mouseClick(edit, Qt.MouseButton.LeftButton)
    QTest.keyClick(edit, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    pump(300)
    after = r.snap()["h"]
    print(f"\nV10 NO document undo (ThemeDocument has no undo stack); "
          f"Ctrl+Z after growth: before {grown_h} after {after} "
          f"autosize {r.tab._document.get(('containers', 0, 'autosize'))}")
    results["V10"] = after != grown_h
    r.close()

    print("\nRESULTS", json.dumps(results, indent=2))
    return 0 if all(results.values()) else 1


def _paths(node, prefix=()):
    out = set()
    if isinstance(node, dict):
        for key, value in node.items():
            out.add(prefix + (str(key),))
            out |= _paths(value, prefix + (str(key),))
    return out


if __name__ == "__main__":
    raise SystemExit(main())
