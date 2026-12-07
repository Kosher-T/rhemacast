#!/usr/bin/env python3
"""S9 frames: T1-T6 at 60 and 30 Hz, Pillow strips, oracle, timings.

Runs the production ThemeDesignerTab with a real QWebEngine preview on the
offscreen platform (the web view paints). One frame step is one wait of
1000/hz, so the same code runs at 60 Hz and 30 Hz.

    python tools/frame_s9.py            # tables + strips + oracle + timings
    python tools/frame_s9.py --frames   # tables and strips only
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

from PIL import Image, ImageDraw  # noqa: E402
from PyQt6.QtCore import QEventLoop, QTimer, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication, QLineEdit  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)

import ui.tabs.theme_designer_tab as tabmod  # noqa: E402
from ui.widgets.theme_designer import container_geometry as geometry  # noqa: E402

WRAP = "lorem ipsum dolor sit amet consectetur "
SHOTS = ROOT / "docs/screenshots/s9"
NOMINAL_W, NOMINAL_H = 600, 150
MAX_W, MAX_H = 900, 300
FONT, MIN_FONT = 60, 20
FRAMES, SETTLE = 10, 30
SHOT_FRAMES = (0, 1, 2, 5, 9, SETTLE)
LENGTHS = [10, 20, 40, 60, 80, 100, 150, 200, 300, 400]


def text_of(n: int) -> str:
    return (WRAP * ((n // len(WRAP)) + 1))[:n]


def theme(*, autosize=False, grow_order="height-first", text_autosize=False,
          text_order="font-first", anchor="top_left", width=NOMINAL_W,
          height=NOMINAL_H, max_width=MAX_W, max_height=MAX_H):
    text = {"size": f"{FONT}px", "min_size": f"{MIN_FONT}px",
            "autosize": text_autosize, "autosize_order": text_order,
            "color": "#ff0000", "font_family": "sans-serif",
            "line_height": 1.2}
    c1 = {"id": "c1", "label": "c1", "type": "verse", "visible": True,
          "layer": 10,
          "position": {"mode": "canvas",
                       "canvas": {"aligned": anchor, "anchor": anchor,
                                  "offsets": True, "x": 0, "y": 0}},
          "width": width, "height": height, "autosize": autosize,
          "grow_order": grow_order,
          "blocks": {"text": text, "body": {}}}
    if max_width is not None:
        c1["max_width"] = max_width
    if max_height is not None:
        c1["max_height"] = max_height
    c2 = {"id": "c2", "label": "c2", "type": "custom", "visible": True,
          "layer": 0,
          "position": {"mode": "canvas",
                       "canvas": {"aligned": "bottom_left"}},
          "width": 300, "height": 60}
    return {"schema_version": 2, "name": "s9", "kind": "scripture",
            "canvas": {"width": 1200, "height": 800}, "groups": {},
            "containers": [c1, c2]}


def pump(ms=0):
    app = QApplication.instance()
    if ms:
        QTest.qWait(ms)
    app.processEvents()


SNAP = """(function(){
  const el = document.getElementById('rc-cont-c1');
  if (!el) return JSON.stringify({missing: true});
  const h1 = el.querySelector('.verse-text');
  const ref = el.querySelector('.verse-ref');
  const cs = getComputedStyle(el);
  const pad = (parseFloat(cs.paddingTop) || 0) + (parseFloat(cs.paddingBottom) || 0);
  const target = Math.max(1, el.clientHeight - pad);
  const m = h1 ? (parseInt(getComputedStyle(h1).marginBottom) || 0) : 0;
  const gap = parseFloat(cs.rowGap) || 0;
  const need = h1 ? h1.offsetHeight + m + (ref ? ref.offsetHeight : 0)
        + (ref ? gap : 0) : null;
  const s = (typeof _sceneRect === 'function') ? _sceneRect({id: 'c1'}) : null;
  return JSON.stringify({w: el.clientWidth, h: el.clientHeight,
    left: s ? s.left : null, top: s ? s.top : null,
    font: h1 ? parseFloat(getComputedStyle(h1).fontSize) : null,
    overflow: need != null ? need > target + 0.5 : null});})()"""


class Ride:
    def __init__(self, data):
        self.tab = tabmod.ThemeDesignerTab()
        self.tab.resize(1500, 950)
        self.tab.show()
        pump(30)
        self.tab._document.replace(data, source=object())
        pump(30)
        self.view = self.tab._preview._view
        deadline = time.time() + 25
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

    def js(self, expr):
        box = {}
        loop = QEventLoop()

        def cb(value):
            box["v"] = value
            loop.quit()
        self.view.page().runJavaScript(expr, cb)
        QTimer.singleShot(6000, loop.quit)
        loop.exec()
        return box.get("v")

    def show(self, text, wait=350):
        resolved = self.tab._preview._resolved_theme(
            self.tab._document.snapshot())
        self.view.display_verse({
            "action": "display", "kind": "scripture", "text": text,
            "reference": "John 11:35", "translation": "",
            "theme_data": resolved})
        if wait:
            pump(wait)

    def stored(self, key):
        return self.tab._document.get(("containers", 0, key))

    def resolved(self):
        c = self.tab._document.snapshot()["containers"]
        return geometry.resolve_scene(c, (1200.0, 800.0))["c1"]

    def overlay(self):
        surf = self.tab._workspace.canvas.surface
        zoom = getattr(surf, "_zoom", 1.0)
        for box in self.tab._workspace._boxes():
            if box.id == "c1":
                r = surf._box_rect(box)
                return {"left": r.x() / zoom, "top": r.y() / zoom,
                        "width": r.width() / zoom,
                        "height": r.height() / zoom}
        return {}

    def record(self, index, shots):
        s = json.loads(self.js(SNAP) or "{}")
        ov = self.overlay()
        res = self.resolved()
        if index in SHOT_FRAMES:
            shots.append((index, self.tab._workspace.canvas.grab().toImage()))
        return {"i": index, "sw": self.stored("width"),
                "sh": self.stored("height"),
                "dw": s.get("w"), "dh": s.get("h"),
                "ow": round(ov.get("width", 0), 2),
                "oh": round(ov.get("height", 0), 2),
                "rw": round(float(res["width"]), 2),
                "rh": round(float(res["height"]), 2),
                "font": s.get("font"), "over": s.get("overflow"),
                "left": s.get("left"), "top": s.get("top")}

    def light(self):
        s = json.loads(self.js(SNAP) or "{}")
        ov = self.overlay()
        return {"w": s.get("w"), "h": s.get("h"),
                "ow": ov.get("width"), "oh": ov.get("height")}

    def widget(self, *path):
        if len(path) == 1 and isinstance(path[0], (tuple, list)):
            path = tuple(path[0])
        for w, _spec, p in self.panel._bound_widgets:
            if tuple(p) == tuple(path):
                return w
        return None

    def click(self, *path):
        w = self.widget(*path)
        assert w is not None, path
        QTest.mouseClick(w, Qt.MouseButton.LeftButton)
        pump(20)

    def chip(self, path, index):
        sel = self.widget(path)
        assert sel is not None, path
        QTest.mouseClick(sel._chips[index], Qt.MouseButton.LeftButton)
        pump(20)

    def edit(self, path, value):
        field = self.widget(*path)
        assert field is not None, path
        edit = field.findChild(QLineEdit)
        QTest.mouseDClick(edit, Qt.MouseButton.LeftButton)
        QTest.keyClick(edit, Qt.Key.Key_A,
                       Qt.KeyboardModifier.ControlModifier)
        QTest.keyClicks(edit, str(value))
        QTest.keyClick(edit, Qt.Key.Key_Return)
        pump(20)


def make_strip(shots, name, hz):
    SHOTS.mkdir(parents=True, exist_ok=True)
    cols, cell_w, cell_h = 3, 400, 300
    rows = (len(shots) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cell_w, rows * (cell_h + 20)),
                      (16, 16, 20))
    draw = ImageDraw.Draw(sheet)
    for n, (index, qimage) in enumerate(shots):
        qimage = qimage.scaled(cell_w, cell_h,
                               Qt.AspectRatioMode.KeepAspectRatio,
                               Qt.TransformationMode.SmoothTransformation)
        qimage = qimage.convertToFormat(qimage.Format.Format_RGB32)
        ptr = qimage.bits()
        ptr.setsize(qimage.sizeInBytes())
        tile = Image.frombuffer("RGBA", (qimage.width(), qimage.height()),
                                bytes(ptr), "raw", "BGRA", 0, 1).convert("RGB")
        x = (n % cols) * cell_w
        y = (n // cols) * (cell_h + 20)
        sheet.paste(tile, (x, y + 20))
        draw.text((x + 6, y + 4), f"frame {index}", fill=(240, 240, 240))
    path = SHOTS / f"{name}_{hz}hz_strip.png"
    sheet.save(path)
    return path


def frame_table(ride, name, action, hz):
    period = int(1000 / hz)
    action()
    shots = []
    rows = [ride.record(0, shots)]
    for i in range(1, FRAMES):
        pump(period)
        rows.append(ride.record(i, shots))
    for _ in range(SETTLE - FRAMES + 1):
        pump(period)
    rows.append(ride.record(SETTLE, shots))
    strip = make_strip(shots, name, hz)
    print(f"\n{name} @ {hz} Hz   ({strip.name})")
    print(f"{'frame':>5} {'st_w':>5} {'st_h':>5} {'dom_w':>6} {'dom_h':>6} "
          f"{'ov_w':>7} {'ov_h':>7} {'res_w':>6} {'res_h':>6} "
          f"{'font':>5} {'over':>5}")
    for r in rows:
        print(f"{r['i']:>5} {r['sw']:>5} {r['sh']:>5} {str(r['dw']):>6} "
              f"{str(r['dh']):>6} {r['ow']:>7} {r['oh']:>7} "
              f"{r['rw']:>6} {r['rh']:>6} {str(r['font']):>5} "
              f"{str(r['over']):>5}")
    gate = 2 if hz == 60 else 3
    g = rows[min(gate, len(rows) - 1)]
    last = rows[-1]
    checks = [
        ("stored never changes",
         len({(r["sw"], r["sh"]) for r in rows}) == 1),
        (f"dom = overlay at frame {gate} (<=0.5 px)",
         abs((g["dw"] or 0) - g["ow"]) <= 0.5
         and abs((g["dh"] or 0) - g["oh"]) <= 0.5),
        ("frame 30 = frame 9",
         abs((last["dw"] or 0) - (rows[9]["dw"] or 0)) <= 0.5
         and abs((last["dh"] or 0) - (rows[9]["dh"] or 0)) <= 0.5),
        ("dom_w monotonic",
         all(b["dw"] >= a["dw"] for a, b in zip(rows, rows[1:]))),
        ("dom_h monotonic",
         all(b["dh"] >= a["dh"] for a, b in zip(rows, rows[1:]))),
        ("no overshoot w", all(r["dw"] <= last["dw"] + 0.5 for r in rows)),
        ("no overshoot h", all(r["dh"] <= last["dh"] + 0.5 for r in rows)),
        ("resolved = stored (nominal)",
         all(abs(r["rw"] - r["sw"]) <= 0.01 and abs(r["rh"] - r["sh"]) <= 0.01
             for r in rows)),
    ]
    for label, ok in checks:
        print(("PASS " if ok else "FAIL ") + label)
    return all(ok for _l, ok in checks)


SCENARIOS = [
    ("T1_height_first", dict(grow_order="height-first"), 80, True),
    ("T2_width_first", dict(grow_order="width-first"), 40, True),
    ("T3_keep_ratio", dict(grow_order="keep-ratio"), 120, True),
    ("T4a_font_first_height_first",
     dict(grow_order="height-first", text_autosize=True), 120, True),
    ("T4b_font_first_width_first",
     dict(grow_order="width-first", text_autosize=True), 120, True),
    ("T4c_font_first_keep_ratio",
     dict(grow_order="keep-ratio", text_autosize=True), 120, True),
    ("T4d_container_first_height_first",
     dict(grow_order="height-first", text_autosize=True,
          text_order="container-first"), 120, True),
    ("T4e_container_first_width_first",
     dict(grow_order="width-first", text_autosize=True,
          text_order="container-first"), 120, True),
    ("T4f_container_first_keep_ratio",
     dict(grow_order="keep-ratio", text_autosize=True,
          text_order="container-first"), 120, True),
    ("T5_autosize_off", dict(), 300, False),
]

ANCHORS = ["top_left", "top", "top_right", "center", "bottom_left", "bottom"]

ORACLE = """(function(W, maxW, H){
  const el = document.getElementById('rc-cont-c1');
  const h1 = el.querySelector('.verse-text');
  const ref = el.querySelector('.verse-ref');
  function need() {
    const cs = getComputedStyle(el);
    const pad = (parseFloat(cs.paddingTop) || 0)
              + (parseFloat(cs.paddingBottom) || 0);
    const m = parseInt(getComputedStyle(h1).marginBottom) || 0;
    const gap = parseFloat(cs.rowGap) || 0;
    return pad + h1.offsetHeight + m + (ref ? ref.offsetHeight : 0)
         + (ref ? gap : 0);
  }
  const keepW = el.style.width, keepH = el.style.height;
  el.style.height = H + 'px';
  let smallest = null, needAtNominal = null;
  for (let w = W; w <= maxW; w += 1) {
    el.style.width = w + 'px';
    const v = need();
    if (w === W) needAtNominal = v;
    if (smallest == null && v <= H) smallest = w;
  }
  el.style.width = keepW; el.style.height = keepH;
  return JSON.stringify({smallest: smallest || maxW,
                         need_at_nominal: needAtNominal});})"""


def oracle_run():
    ride = Ride(theme(grow_order="height-first"))
    print("\nORACLE (1 px scan in the page, height fixed at 300)")
    print(f"{'len':>5} {'need@600':>9} {'oracle':>7} {'impl_w':>7} "
          f"{'delta':>6} {'impl_h':>7}")
    bad = 0
    for n in LENGTHS:
        ride.show(text_of(n))
        item = json.loads(ride.js(f"({ORACLE})({NOMINAL_W}, {MAX_W}, {MAX_H})"))
        ride.click(("containers", 0, "autosize"))
        pump(60)
        row = ride.record(9, [])
        ride.click(("containers", 0, "autosize"))
        delta = row["dw"] - item["smallest"]
        bad += abs(delta) > 1
        print(f"{n:>5} {item['need_at_nominal']:>9} {item['smallest']:>7} "
              f"{row['dw']:>7} {delta:>6} {row['dh']:>7}")
    ride.close()
    print("ORACLE PASS" if not bad else f"ORACLE FAIL ({bad} beyond 1 px)")
    return bad == 0


def length_tables():
    print("\nFINAL SIZE FOR 10 TEXT LENGTHS (text Autosize on)")
    for order in ("height-first", "width-first", "keep-ratio"):
        for text_order in ("font-first", "container-first"):
            ride = Ride(theme(grow_order=order, text_autosize=True,
                              text_order=text_order))
            ride.click(("containers", 0, "autosize"))
            print(f"\n{order} / {text_order}")
            print(f"{'len':>5} {'w':>7} {'h':>7} {'font':>6} {'over':>5}")
            for n in LENGTHS:
                ride.show(text_of(n), wait=250)
                row = ride.record(9, [])
                print(f"{n:>5} {row['dw']:>7} {row['dh']:>7} "
                      f"{str(row['font']):>6} {str(row['over']):>5}")
            ride.close()
    return True


def timing_run(count=60):
    ride = Ride(theme(grow_order="height-first", text_autosize=True))
    ride.show(text_of(60))
    text_panel = ride.tab._workspace.text_panel

    def wait_until(predicate, limit=0.6):
        start = time.perf_counter()
        while (time.perf_counter() - start) < limit:
            if predicate():
                return (time.perf_counter() - start) * 1000
            pump(1)
        return (time.perf_counter() - start) * 1000

    def report(label, values):
        ordered = sorted(values) or [0.0]
        p95 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))]
        print(f"TIMING {label}: first {values[0]:.1f} ms, "
              f"median {ordered[len(ordered) // 2]:.1f} ms, "
              f"p95 {p95:.1f} ms")

    size_field = next(w for w, _s, p in text_panel._bound_widgets
                      if tuple(p)[-1] == "size" and tuple(p)[0] == "containers")
    edit = size_field._edit
    model, dom = [], []
    for i in range(count):
        value = 30 + (i % 40)
        rev = ride.tab._document.revision
        serial = ride.js("window._rcPaintSerial||0") or 0
        QTest.mouseDClick(edit, Qt.MouseButton.LeftButton)
        QTest.keyClick(edit, Qt.Key.Key_A,
                       Qt.KeyboardModifier.ControlModifier)
        QTest.keyClicks(edit, str(value))
        QTest.keyClick(edit, Qt.Key.Key_Return)
        model.append(wait_until(lambda: ride.tab._document.revision != rev))
        dom.append(wait_until(
            lambda: (ride.js("window._rcPaintSerial||0") or 0) > serial))
    report("Size edit to model", model)
    report("Size edit to page paint", dom)

    chips = ride.widget(("containers", 0, "grow_order"))
    model_o, overlay_o = [], []
    for i in range(count):
        rev = ride.tab._document.revision
        QTest.mouseClick(chips._chips[i % 3], Qt.MouseButton.LeftButton)
        model_o.append(wait_until(lambda: ride.tab._document.revision != rev))
        overlay_o.append(wait_until(
            lambda: (lambda d: d["ow"] is not None
                     and abs(d["ow"] - d["w"]) <= 0.5
                     and abs(d["oh"] - d["h"]) <= 0.5)(ride.light())))
    report("Grow order click to model", model_o)
    report("Grow order click to overlay match", overlay_o)

    model_m, overlay_m = [], []
    for i in range(count):
        rev = ride.tab._document.revision
        ride.edit(("containers", 0, "max_width"), 700 + (i % 200))
        model_m.append(wait_until(lambda: ride.tab._document.revision != rev))
        overlay_m.append(wait_until(
            lambda: (lambda d: d["ow"] is not None
                     and abs(d["ow"] - d["w"]) <= 0.5)(ride.light())))
    report("Max width edit to model", model_m)
    report("Max width edit to overlay match", overlay_m)
    ride.close()


def main() -> int:
    app = QApplication([sys.argv[0]])
    frames_only = "--frames" in sys.argv
    ok = True
    for name, kwargs, chars, grow in SCENARIOS:
        for hz in (60, 30):
            ride = Ride(theme(**kwargs))
            ride.show(text_of(chars), wait=300)
            action = ((lambda r=ride: r.click(("containers", 0, "autosize")))
                      if grow else (lambda: None))
            ok &= frame_table(ride, name, action, hz)
            ride.close()
    for anchor in ANCHORS:
        for hz in (60, 30):
            name = f"T6_{anchor}"
            ride = Ride(theme(grow_order="keep-ratio", anchor=anchor))
            ride.show(text_of(200), wait=300)
            ok &= frame_table(
                ride, name,
                lambda r=ride: r.click(("containers", 0, "autosize")), hz)
            ride.close()
    if not frames_only:
        ok &= oracle_run()
        length_tables()
        timing_run()
    print("\nFRAMES SUMMARY:", "ALL PASS" if ok else "SOME FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
