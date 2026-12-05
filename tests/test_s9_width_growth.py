"""S9: container width growth and Grow order. Failing-first tests.

Every test drives a shown ThemeDesignerTab with a real QWebEngine preview and
real QTest mouse / key events. Numbers are printed before every assert, so a
failure names the measured value.

Fixture (prompt S9): nominal W 600, H 150, max 900 x 300, font 60, min 20.
The text Autosize switch decides whether the font may shrink; the container
Autosize switch decides whether the box may grow.
"""
import json
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS",
                      "--disable-gpu --no-sandbox --disable-dev-shm-usage")

import pytest
from PyQt6.QtCore import Qt, QEventLoop, QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLineEdit

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)

from ui.theme_kit import PropertyRow  # noqa: E402
from ui.widgets.theme_designer import container_geometry as geometry  # noqa: E402
import ui.tabs.theme_designer_tab as tabmod  # noqa: E402

WRAP = "lorem ipsum dolor sit amet consectetur "
NOMINAL_W = 600
NOMINAL_H = 150
MAX_W = 900
MAX_H = 300
FONT = 60
MIN_FONT = 20


def text_of(n: int) -> str:
    return (WRAP * ((n // len(WRAP)) + 1))[:n]


def theme(*, autosize=True, grow_order="height-first", text_autosize=False,
          width=NOMINAL_W, height=NOMINAL_H, max_width=MAX_W,
          max_height=MAX_H, anchor="top_left", size=FONT, min_size=MIN_FONT):
    text = {"size": f"{size}px", "min_size": f"{min_size}px",
            "autosize": text_autosize, "autosize_order": "font-first",
            "color": "#ff0000", "font_family": "sans-serif",
            "line_height": 1.2}
    c1 = {"id": "c1", "label": "c1", "type": "verse", "visible": True,
          "layer": 10,
          "position": {"mode": "canvas",
                       "canvas": {"aligned": anchor, "anchor": anchor,
                                  "offsets": True, "x": 0, "y": 0}},
          "width": width, "height": height,
          "blocks": {"text": text, "body": {}}}
    if autosize is not None:
        c1["autosize"] = autosize
    if max_width is not None:
        c1["max_width"] = max_width
    if max_height is not None:
        c1["max_height"] = max_height
    if grow_order is not None:
        c1["grow_order"] = grow_order
    c2 = {"id": "c2", "label": "c2", "type": "custom", "visible": True,
          "layer": 0,
          "position": {"mode": "canvas", "anchor": "bottom_left",
                       "canvas": {"x": 0, "y": 0}},
          "width": 300, "height": 60}
    # Two containers: the multi-container render path owns _fitPanelText.
    return {"schema_version": 2, "name": "s9", "kind": "scripture",
            "canvas": {"width": 1200, "height": 800}, "groups": {},
            "containers": [c1, c2]}


def pump(ms=20):
    app = QApplication.instance()
    QTest.qWait(ms)
    app.processEvents()


SNAP_JS = """(function(){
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
  return JSON.stringify({
    w: el.clientWidth, h: el.clientHeight,
    scene_w: s ? s.width : null, scene_h: s ? s.height : null,
    scene_x: s ? s.left : null, scene_y: s ? s.top : null,
    font: h1 ? parseFloat(getComputedStyle(h1).fontSize) : null,
    overflow: need != null ? need > target + 0.5 : null,
    chars: h1 ? h1.textContent.length : null});})()"""


class Tab:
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

    def show(self, text, reference="John 11:35"):
        resolved = self.tab._preview._resolved_theme(
            self.tab._document.snapshot())
        self.view.display_verse({
            "action": "display", "kind": "scripture", "text": text,
            "reference": reference, "translation": "",
            "theme_data": resolved})
        pump(400)

    # ── numbers ────────────────────────────────────────────────────────────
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

    def snap(self):
        raw = self.js(SNAP_JS)
        return json.loads(raw) if raw else {"missing": True}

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
                        "width": r.width() / zoom, "height": r.height() / zoom}
        return None

    def box(self):
        s = self.snap()
        ov = self.overlay() or {}
        res = self.resolved()
        return {"stored_w": self.stored("width"),
                "stored_h": self.stored("height"),
                "dom_w": s.get("w"), "dom_h": s.get("h"),
                "overlay_w": round(ov.get("width", 0), 2),
                "overlay_h": round(ov.get("height", 0), 2),
                "resolved_w": round(float(res["width"]), 2),
                "resolved_h": round(float(res["height"]), 2),
                "font": s.get("font"), "overflow": s.get("overflow"),
                "left": s.get("scene_x"), "top": s.get("scene_y")}

    def frames(self, n=10, hz=60):
        out = []
        for _ in range(n):
            pump(int(1000 / hz))
            out.append(self.box())
        return out

    def print_frames(self, rows, label):
        print(f"\n{label}")
        print(f"{'i':>2} {'stW':>5} {'stH':>5} {'domW':>6} {'domH':>6} "
              f"{'ovW':>6} {'ovH':>6} {'resW':>6} {'resH':>6} "
              f"{'font':>5} {'over':>5}")
        for i, r in enumerate(rows):
            print(f"{i:>2} {r['stored_w']:>5} {r['stored_h']:>5} "
                  f"{str(r['dom_w']):>6} {str(r['dom_h']):>6} "
                  f"{r['overlay_w']:>6} {r['overlay_h']:>6} "
                  f"{r['resolved_w']:>6} {r['resolved_h']:>6} "
                  f"{str(r['font']):>5} {str(r['overflow']):>5}")

    # ── panel ──────────────────────────────────────────────────────────────
    def widget(self, *path):
        path = path[0] if (len(path) == 1 and isinstance(path[0], tuple)) \
            else path
        for w, _spec, p in self.panel._bound_widgets:
            if tuple(p) == tuple(path):
                return w
        return None

    def row(self, *path):
        node = self.widget(*path)
        if node is None:
            return None
        while node is not None and not isinstance(node, PropertyRow):
            node = node.parentWidget()
        return node

    def click(self, *path):
        w = self.widget(*path)
        assert w is not None, f"no widget for {path}"
        QTest.mouseClick(w, Qt.MouseButton.LeftButton)
        pump(30)

    def click_chip(self, path, index):
        sel = self.widget(path)
        assert sel is not None, f"no widget for {path}"
        chip = sel._chips[index]
        QTest.mouseClick(chip, Qt.MouseButton.LeftButton)
        pump(30)

    def edit(self, path, value):
        field = self.widget(path)
        assert field is not None, f"no widget for {path}"
        edit = field.findChild(QLineEdit)
        QTest.mouseDClick(edit, Qt.MouseButton.LeftButton)
        QTest.keyClick(edit, Qt.Key.Key_A,
                       Qt.KeyboardModifier.ControlModifier)
        QTest.keyClicks(edit, str(value))
        QTest.keyClick(edit, Qt.Key.Key_Return)
        pump(30)

    def type_text(self, text):
        """Replace the shown verse through the real payload path."""
        self.show(text)


@pytest.fixture
def make_tab(qapp):
    tabs = []

    def _make(data):
        t = Tab(data)
        tabs.append(t)
        return t
    yield _make
    for t in tabs:
        try:
            t.close()
        except RuntimeError:
            pass


# ─────────────────────────────── T1 height-first ───────────────────────────
def test_t1_height_first_grows_height_then_width(qapp, make_tab):
    t = make_tab(theme(autosize=False, grow_order="height-first",
                       text_autosize=False))
    t.show(text_of(80))
    before = t.box()
    print("\nT1 before:", before)
    t.click(("containers", 0, "autosize"))
    rows = t.frames(10)
    t.print_frames(rows, "T1 height-first, text Autosize off, 80 chars")
    final = rows[-1]
    print(f"T1 final dom {final['dom_w']}x{final['dom_h']} "
          f"font {final['font']} overflow {final['overflow']}")
    assert final["dom_h"] > NOMINAL_H, (
        f"height did not grow: {before['dom_h']} -> {final['dom_h']}")
    assert final["dom_w"] > NOMINAL_W, (
        "T1 width never grew: at max height the box must widen to the "
        f"smallest fitting width, measured {final['dom_w']} "
        f"(max {MAX_W}), overflow {final['overflow']}")
    assert final["dom_w"] <= MAX_W and final["dom_h"] <= MAX_H
    assert [r["stored_w"] for r in rows] == [NOMINAL_W] * len(rows)
    assert [r["stored_h"] for r in rows] == [NOMINAL_H] * len(rows)


# ─────────────────────────────── T2 width-first ────────────────────────────
def test_t2_width_first_grows_width_before_height(qapp, make_tab):
    t = make_tab(theme(autosize=False, grow_order="width-first",
                       text_autosize=False))
    t.show(text_of(40))
    print("\nT2 before:", t.box())
    t.click(("containers", 0, "autosize"))
    rows = t.frames(10)
    t.print_frames(rows, "T2 width-first, text Autosize off, 40 chars")
    final = rows[-1]
    print(f"T2 final dom {final['dom_w']}x{final['dom_h']} "
          f"font {final['font']} overflow {final['overflow']}")
    assert final["dom_w"] > NOMINAL_W, (
        "T2 width never grew: width-first must widen to the smallest width "
        f"that fits at height {NOMINAL_H}, measured {final['dom_w']}")
    bad = [r for r in rows if r["dom_w"] < final["dom_w"]
           and abs(r["dom_h"] - NOMINAL_H) > 0.5]
    assert not bad, f"height moved before width reached its value: {bad}"
    assert abs(final["dom_h"] - NOMINAL_H) <= 0.5, (
        f"T2 height should stay {NOMINAL_H}, measured {final['dom_h']}")


# ─────────────────────────────── T3 keep-ratio ─────────────────────────────
def test_t3_keep_ratio_keeps_w_over_h(qapp, make_tab):
    t = make_tab(theme(autosize=False, grow_order="keep-ratio",
                       text_autosize=False))
    t.show(text_of(120))
    print("\nT3 before:", t.box())
    t.click(("containers", 0, "autosize"))
    rows = t.frames(10)
    t.print_frames(rows, "T3 keep-ratio, text Autosize off, 120 chars")
    final = rows[-1]
    ratio = NOMINAL_W / NOMINAL_H
    measured = final["dom_w"] / final["dom_h"] if final["dom_h"] else 0
    print(f"T3 ratio nominal {ratio:.3f} measured {measured:.3f} "
          f"final {final['dom_w']}x{final['dom_h']}")
    assert final["dom_w"] > NOMINAL_W and final["dom_h"] > NOMINAL_H, (
        f"keep-ratio never grew: {final['dom_w']}x{final['dom_h']}")
    for r in rows:
        got = r["dom_w"] / r["dom_h"] if r["dom_h"] else 0
        assert abs(got - ratio) <= 0.02, (
            f"frame {r} ratio {got:.3f} != {ratio:.3f}")
    limit = min(MAX_W / NOMINAL_W, MAX_H / NOMINAL_H)
    print(f"T3 growth limit s<= {limit:.3f} -> "
          f"{NOMINAL_W * limit:.1f}x{NOMINAL_H * limit:.1f}")
    assert final["dom_w"] <= MAX_W + 0.5 and final["dom_h"] <= MAX_H + 0.5
    hit = [a for a in ("w", "h") if abs(
        final["dom_w" if a == "w" else "dom_h"]
        - (MAX_W if a == "w" else MAX_H)) <= 1.0]
    assert hit, f"keep-ratio did not stop at a limit: {final}"


# ──────────────────────── T4 text Autosize ON, six cases ───────────────────
@pytest.mark.parametrize("text_order", ["font-first", "container-first"])
@pytest.mark.parametrize("grow_order", ["height-first", "width-first",
                                        "keep-ratio"])
def test_t4_text_autosize_on_six_cases(qapp, make_tab, text_order,
                                       grow_order):
    data = theme(autosize=False, grow_order=grow_order, text_autosize=True)
    data["containers"][0]["blocks"]["text"]["autosize_order"] = text_order
    t = make_tab(data)
    t.show(text_of(120))
    print(f"\nT4 {text_order}/{grow_order} before:", t.box())
    t.click(("containers", 0, "autosize"))
    rows = t.frames(10)
    t.print_frames(rows, f"T4 {text_order} / {grow_order}, 120 chars")
    final = rows[-1]
    grew_w = final["dom_w"] > NOMINAL_W + 0.5
    grew_h = final["dom_h"] > NOMINAL_H + 0.5
    print(f"T4 {text_order}/{grow_order}: font {final['font']} "
          f"box {final['dom_w']}x{final['dom_h']} "
          f"grew w={grew_w} h={grew_h}")
    assert final["font"] <= FONT + 0.01, "font must never exceed nominal"
    if text_order == "font-first":
        if final["font"] > MIN_FONT + 0.01:
            # The largest fitting font at the nominal box was found, so the
            # box must not have grown.
            assert not (grew_w or grew_h), (
                f"font-first grew the box although font {final['font']} fits")
    if grow_order == "keep-ratio":
        ratio = NOMINAL_W / NOMINAL_H
        got = final["dom_w"] / final["dom_h"] if final["dom_h"] else 0
        print(f"T4 keep-ratio measured {got:.3f} vs {ratio:.3f}")
        assert abs(got - ratio) <= 0.02, (got, ratio)
    if grow_order == "width-first":
        assert grew_w or final["overflow"] is False, (
            "width-first never widened at height 150")


# ───────────────────────────── T5 Autosize off: no growth ──────────────────
def test_t5_autosize_off_never_grows(qapp, make_tab):
    t = make_tab(theme(autosize=False, text_autosize=False))
    t.show(text_of(300))
    rows = t.frames(10)
    t.print_frames(rows, "T5 Autosize off, text Autosize off, 300 chars")
    final = rows[-1]
    assert abs(final["dom_w"] - NOMINAL_W) <= 0.5, final
    assert abs(final["dom_h"] - NOMINAL_H) <= 0.5, final
    assert abs(final["overlay_w"] - NOMINAL_W) <= 0.5, final
    assert abs(final["overlay_h"] - NOMINAL_H) <= 0.5, final
    assert final["overflow"] is True, "the long text should overflow"


# ─────────────────────────────── T6 anchors and pins ───────────────────────
ANCHORS = ["top_left", "top", "top_right", "center", "bottom_left", "bottom"]


@pytest.mark.parametrize("anchor", ANCHORS)
def test_t6_pinned_point_holds(qapp, make_tab, anchor):
    t = make_tab(theme(autosize=False, grow_order="keep-ratio",
                       text_autosize=False, anchor=anchor))
    t.show(text_of(200))
    before = t.box()
    print(f"\nT6 {anchor} before:", before)
    t.click(("containers", 0, "autosize"))
    rows = t.frames(10)
    t.print_frames(rows, f"T6 anchor {anchor}, keep-ratio, 200 chars")
    final = rows[-1]
    grew = (final["dom_w"] > NOMINAL_W + 0.5
            or final["dom_h"] > NOMINAL_H + 0.5)
    print(f"T6 {anchor} grew={grew} box {final['dom_w']}x{final['dom_h']}")
    assert grew, f"{anchor}: no growth to test the pin with"
    assert final["dom_w"] > NOMINAL_W + 0.5, (
        f"{anchor}: keep-ratio must widen too, measured {final['dom_w']}")
    fx = 0.0 if "left" in anchor else (1.0 if "right" in anchor else 0.5)
    fy = 0.0 if "top" in anchor else (1.0 if "bottom" in anchor else 0.5)
    pin_before = (before["left"] + fx * before["dom_w"],
                  before["top"] + fy * before["dom_h"])
    pin_after = (final["left"] + fx * final["dom_w"],
                 final["top"] + fy * final["dom_h"])
    print(f"T6 {anchor} pin {pin_before} -> {pin_after}")
    assert abs(pin_after[0] - pin_before[0]) <= 0.01, (pin_before, pin_after)
    assert abs(pin_after[1] - pin_before[1]) <= 0.01, (pin_before, pin_after)


# ─────────────────────────────── T7 width oracle ───────────────────────────
ORACLE_LENGTHS = [10, 20, 40, 60, 80, 100, 150, 200, 300, 400]

ORACLE_SCAN = """(function(lengths, W, maxW, H){
  const el = document.getElementById('rc-cont-c1');
  if (!el) return JSON.stringify({missing: true});
  const h1 = el.querySelector('.verse-text');
  const ref = el.querySelector('.verse-ref');
  const wrap = "lorem ipsum dolor sit amet consectetur ";
  function textOf(n) { return (wrap.repeat(Math.ceil(n / wrap.length) + 1)).slice(0, n); }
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
  const out = [];
  lengths.forEach(function(n){
    h1.textContent = textOf(n);
    let smallest = null;
    let needAtNominal = null;
    for (let w = W; w <= maxW; w += 1) {
      el.style.width = w + 'px';
      const v = need();
      if (w === W) needAtNominal = v;
      if (smallest == null && v <= H) smallest = w;
    }
    out.push({length: n, smallest: smallest || maxW,
              need_at_nominal: needAtNominal});
  });
  el.style.width = keepW; el.style.height = keepH;
  return JSON.stringify(out);})"""


def test_t7_width_oracle_within_one_px(qapp, make_tab):
    t = make_tab(theme(autosize=False, grow_order="height-first",
                       text_autosize=False))
    t.show(text_of(10))
    t.click(("containers", 0, "autosize"))
    oracle = json.loads(t.js(
        f"({ORACLE_SCAN})({json.dumps(ORACLE_LENGTHS)}, {NOMINAL_W}, "
        f"{MAX_W}, {MAX_H})"))
    print("\nT7 oracle (1 px scan in the page, height fixed at 300):")
    print(f"{'len':>5} {'need@600':>9} {'oracle_w':>9} "
          f"{'impl_w':>7} {'delta':>6} {'impl_h':>7} {'over':>5}")
    rows = []
    for item in oracle:
        t.show(text_of(item["length"]))
        frames = t.frames(3)
        got = frames[-1]
        delta = got["dom_w"] - item["smallest"]
        rows.append((item["length"], item["need_at_nominal"],
                     item["smallest"], got["dom_w"], delta, got["dom_h"],
                     got["overflow"]))
        print(f"{item['length']:>5} {item['need_at_nominal']:>9} "
              f"{item['smallest']:>9} {got['dom_w']:>7} {delta:>6} "
              f"{got['dom_h']:>7} {str(got['overflow']):>5}")
    bad = [r for r in rows if abs(r[4]) > 1.0]
    print(f"T7 mismatches beyond 1 px: {bad}")
    assert not bad, f"T7 width differs from the page oracle by >1 px: {bad}"


# ─────────────────────────────── T8 panel rows ─────────────────────────────
def test_t8_grow_order_row_follows_autosize(qapp, make_tab):
    t = make_tab(theme(autosize=False, text_autosize=False))
    t.show(text_of(10))
    leaves = ["autosize", "grow_order", "max_width", "max_height"]
    print("\nT8 rows with container Autosize off:")
    for leaf in leaves:
        row = t.row(("containers", 0, leaf))
        print(f"  {leaf:>11}: row={'yes' if row else 'NO'} "
              f"visible={row.isVisible() if row else None}")
    assert t.row(("containers", 0, "grow_order")) is not None, (
        "Grow order row does not exist (S5 only hid the old Grows row)")
    for leaf in ("grow_order", "max_width", "max_height"):
        row = t.row(("containers", 0, leaf))
        assert not row.isVisible(), f"{leaf} row still visible with Autosize off"
    assert t.row(("containers", 0, "autosize")).isVisible()
    t.click(("containers", 0, "autosize"))
    pump(60)
    print("T8 rows with container Autosize on:")
    for leaf in leaves:
        row = t.row(("containers", 0, leaf))
        print(f"  {leaf:>11}: visible={row.isVisible() if row else None}")
    for leaf in leaves:
        assert t.row(("containers", 0, leaf)).isVisible(), leaf
    # Panel order: Autosize, Grow order, Max width, Max height.
    order = [w for w in t.panel._page_rows
             if any(w is t.row(("containers", 0, leaf)) for leaf in leaves)]
    labels = [row.label.text() if hasattr(row, "label") else "" for row in order]
    print("T8 row order:", labels)
    assert labels == ["Autosize", "Grow order", "Max width",
                      "Max height"], labels
    # One click, one revision.
    rev = t.tab._document.revision
    t.click_chip(("containers", 0, "grow_order"), 1)
    pump(60)
    print("T8 revision delta:", t.tab._document.revision - rev,
          "stored:", t.stored("grow_order"))
    assert t.tab._document.revision - rev == 1, "one revision per click"
    assert t.stored("grow_order") == "width-first"


# ─────────────────────────────── T9 idle ───────────────────────────────────
def test_t9_idle_has_no_searches(qapp, make_tab):
    t = make_tab(theme(autosize=False, grow_order="keep-ratio",
                       text_autosize=False))
    t.show(text_of(200))
    t.click(("containers", 0, "autosize"))
    t.frames(6)
    before = json.loads(t.js(
        "JSON.stringify({fit: window._rcFitSearchCount||0,"
        " serial: window._rcPaintSerial||0, dirty: !!window._rcDirty})"))
    overlay_before = t.overlay()
    overlay_changes = 0
    prev = t.box()
    for _ in range(60):
        pump(16)
        cur = t.box()
        if any(cur[k] != prev[k] for k in ("dom_w", "dom_h", "overlay_w",
                                           "overlay_h", "resolved_w",
                                           "resolved_h", "font")):
            overlay_changes += 1
        prev = cur
    after = json.loads(t.js(
        "JSON.stringify({fit: window._rcFitSearchCount||0,"
        " serial: window._rcPaintSerial||0, dirty: !!window._rcDirty})"))
    print("\nT9 idle before:", before, "after:", after,
          "changes over 60 frames:", overlay_changes)
    assert after["fit"] == before["fit"], (
        f"{after['fit'] - before['fit']} fit searches over 60 idle frames")
    assert after["serial"] == before["serial"], "idle frames repainted"
    assert overlay_changes == 0, f"{overlay_changes} overlay updates while idle"
    assert t.overlay() == overlay_before, "overlay moved while idle"
    last = t.box()
    ov = t.overlay()
    print(f"T9 overlay {ov} vs dom {last['dom_w']}x{last['dom_h']}")
    assert abs(ov["width"] - last["dom_w"]) <= 0.5
    assert abs(ov["height"] - last["dom_h"]) <= 0.5


# ─────────────────────────────── T10 shrink ────────────────────────────────
def test_t10_shrink_returns_to_nominal(qapp, make_tab):
    t = make_tab(theme(autosize=False, grow_order="height-first",
                       text_autosize=False))
    t.show(text_of(200))
    t.click(("containers", 0, "autosize"))
    grown = t.frames(6)[-1]
    print("\nT10 grown:", grown)
    assert grown["dom_w"] > NOMINAL_W or grown["dom_h"] > NOMINAL_H, (
        f"nothing grew, so shrink is untestable: {grown}")
    t.show(text_of(4))
    rows = t.frames(10)
    t.print_frames(rows, "T10 after deleting characters (4 chars)")
    final = rows[-1]
    print(f"T10 final {final['dom_w']}x{final['dom_h']} "
          f"nominal {NOMINAL_W}x{NOMINAL_H}")
    assert abs(final["dom_w"] - NOMINAL_W) <= 0.5, final
    assert abs(final["dom_h"] - NOMINAL_H) <= 0.5, final
    assert [r["stored_w"] for r in rows] == [NOMINAL_W] * len(rows)
    assert [r["stored_h"] for r in rows] == [NOMINAL_H] * len(rows)
