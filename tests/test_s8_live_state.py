"""S8: live state, container growth, row hiding. Failing-first tests.

Every test uses a shown ThemeDesignerTab with a real QWebEngine preview and
real QTest mouse / key events. Measurements are printed before asserting so a
failure names the numbers.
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

from ui.theme_kit import PropertyRow, Switch  # noqa: E402
from ui.widgets.theme_designer import container_geometry as geometry  # noqa: E402
import ui.tabs.theme_designer_tab as tabmod  # noqa: E402
from tests.harness.webengine import close_widget, wait_until  # noqa: E402

WRAP = "lorem ipsum dolor sit amet consectetur "


def text_of(n: int) -> str:
    return (WRAP * ((n // len(WRAP)) + 1))[:n]


def theme(*, autosize=True, order="font-first", text_autosize=True,
          height=150, max_height=300, size="60px", min_size="20px",
          anchor="top_left", y=0):
    text = {"size": size, "min_size": min_size, "autosize": text_autosize,
            "autosize_order": order, "color": "#ff0000",
            "font_family": "sans-serif", "line_height": 1.2}
    c1 = {"id": "c1", "label": "c1", "type": "verse", "visible": True,
          "layer": 10,
          "position": {"mode": "canvas", "canvas": anchor},
          "width": 400, "height": height,
          "blocks": {"text": text, "body": {}}}
    if autosize is not None:
        c1["autosize"] = autosize
    if max_height is not None:
        c1["max_height"] = max_height
    c2 = {"id": "c2", "label": "c2", "type": "custom", "visible": True,
          "layer": 0,
          "position": {"mode": "canvas", "anchor": "bottom_left",
                       "canvas": {"x": 0, "y": 0}},
          "width": 300, "height": 60}
    return {"schema_version": 2, "name": "s8", "kind": "scripture",
            "canvas": {"width": 800, "height": 600}, "groups": {},
            "containers": [c1, c2]}


def pump(ms=20):
    app = QApplication.instance()
    QTest.qWait(ms)
    app.processEvents()


class Tab:
    """One shown designer tab with a real preview page."""

    def __init__(self, qapp, monkeypatch, data):
        self.tab = tabmod.ThemeDesignerTab()
        self.tab.resize(1500, 950)
        self.tab.show()
        qapp.processEvents()
        self.tab._document.replace(data, source=object())
        qapp.processEvents()
        self.view = self.tab._preview._view
        wait_until(lambda: self.view._page_ready, timeout=25,
                   message="preview page never loaded (loadFinished)")
        self.panel = self.tab._properties_panel
        self.panel._pages.set_value("container")
        self.panel._on_page("container")
        qapp.processEvents()

    def close(self):
        self.tab.close()
        pump(20)

    # ── preview content ────────────────────────────────────────────────────
    def show(self, text, reference="John 11:35"):
        resolved = self.tab._preview._resolved_theme(
            self.tab._document.snapshot())
        from core import content_types
        self.view.display_verse({
            "action": "display", "kind": "scripture", "text": text,
            "reference": reference, "translation": "",
            "content_types": content_types.renderer_registry(),
            "theme_data": resolved})
        pump(350)

    # ── document / overlay ─────────────────────────────────────────────────
    def stored(self, key="height"):
        return self.tab._document.get(("containers", 0, key))

    def resolved_h(self):
        c = self.tab._document.snapshot()["containers"]
        return geometry.resolve_scene(c, (800.0, 600.0))["c1"]["height"]

    def overlay(self):
        surf = self.tab._workspace.canvas.surface
        zoom = getattr(surf, "_zoom", 1.0)
        for box in self.tab._workspace._boxes():
            if box.id == "c1":
                r = surf._box_rect(box)
                return (r.x() / zoom, r.y() / zoom,
                        r.width() / zoom, r.height() / zoom)
        return None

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

    def dom(self):
        return self.js("""(function(){
          const el = document.getElementById('rc-cont-c1');
          if (!el) return {missing: true};
          const h1 = el.querySelector('.verse-text');
          const s = _sceneRect({id: 'c1'});
          return {h: el.clientHeight, off: el.offsetHeight,
                  scene_h: s ? s.height : null,
                  scene_y: s ? s.top : null,
                  font: h1 ? parseFloat(getComputedStyle(h1).fontSize) : null,
                  color: h1 ? getComputedStyle(h1).color : null,
                  text: h1 ? h1.textContent.length : null};})()""")

    @staticmethod
    def _flat(path):
        if len(path) == 1 and isinstance(path[0], (tuple, list)):
            return tuple(path[0])
        return tuple(path)

    def widget(self, *path):
        path = self._flat(path)
        for w, _spec, p in self.panel._bound_widgets:
            if tuple(p) == tuple(path):
                return w
        return None

    def row(self, widget):
        node = widget
        while node is not None and not isinstance(node, PropertyRow):
            node = node.parentWidget()
        return node

    def row_visible(self, *path):
        w = self.widget(*path)
        assert w is not None, f"no widget for {path}"
        r = self.row(w)
        assert r is not None, f"no PropertyRow for {path}"
        return r.isVisible()

    def click(self, *path):
        w = self.widget(*path)
        assert w is not None, f"no widget for {path}"
        QTest.mouseClick(w, Qt.MouseButton.LeftButton)
        pump(20)

    def grow_frames(self, frames=10, hz=60):
        out = []
        for _ in range(frames):
            pump(int(1000 / hz))
            out.append(self.overlay())
        return out


@pytest.fixture
def make_tab(qapp, monkeypatch):
    tabs = []

    def _make(data):
        t = Tab(qapp, monkeypatch, data)
        tabs.append(t)
        return t
    yield _make
    for t in tabs:
        close_widget(t.tab)


# ─────────────────────────── T1: G1/G2 ─────────────────────────────────────
def test_t1_container_growth_text_autosize_off(qapp, make_tab):
    t = make_tab(theme(autosize=False, text_autosize=False))
    t.show(text_of(300))
    print("\nT1 before: stored", t.stored(), "dom", t.dom(), "overlay", t.overlay())
    t.click(("containers", 0, "autosize"))
    frames = t.grow_frames()
    dom = t.dom()
    ov = t.overlay()
    print("T1 after: stored", t.stored(), "authosize",
          t.tab._document.get(("containers", 0, "autosize")))
    print("T1 dom", dom, "overlay", ov, "resolved", t.resolved_h())
    print("T1 overlay frames", [f[3] if f else None for f in frames])
    print("T1 debug attempts", getattr(t.view, "_grown_attempt", None),
          "updates", t.tab._workspace._overlay_update_count,
          "painted", getattr(t.tab._workspace, "_painted_rects", None))
    assert dom["h"] > 150, f"container never grew: {dom}"
    assert dom["font"] == pytest.approx(60, abs=0.6), dom
    assert ov is not None and abs(ov[3] - dom["h"]) <= 0.5, (ov, dom)


# ─────────────────────────── T2: G3 font-first ─────────────────────────────
def test_t2_font_first_shrinks_then_grows(qapp, make_tab):
    t = make_tab(theme(autosize=False, text_autosize=True, order="font-first"))
    t.show(text_of(300))
    t.click(("containers", 0, "autosize"))
    t.grow_frames()
    dom = t.dom()
    ov = t.overlay()
    print("\nT2 dom", dom, "overlay", ov)
    assert dom["font"] == pytest.approx(20, abs=0.6), dom
    assert dom["h"] > 150, "font-first must grow after reaching min"
    assert ov is not None and abs(ov[3] - dom["h"]) <= 0.5, (ov, dom)


# ─────────────────────────── T3: G4 container-first ────────────────────────
def test_t3_container_first_grows_at_nominal(qapp, make_tab):
    t = make_tab(theme(autosize=False, text_autosize=True,
                       order="container-first"))
    t.show(text_of(300))
    t.click(("containers", 0, "autosize"))
    t.grow_frames()
    dom = t.dom()
    ov = t.overlay()
    print("\nT3 dom", dom, "overlay", ov)
    assert dom["h"] > 150, f"container-first never grew: {dom}"
    assert ov is not None and abs(ov[3] - dom["h"]) <= 0.5, (ov, dom)


# ─────────────────────────── T4: G5 autosize off ───────────────────────────
def test_t4_container_autosize_off_never_grows(qapp, make_tab):
    t = make_tab(theme(autosize=False, text_autosize=False))
    t.show(text_of(300))
    t.click(("containers", 0, "autosize"))   # on
    t.grow_frames()
    t.click(("containers", 0, "autosize"))   # off
    frames = t.grow_frames()
    dom = t.dom()
    ov = t.overlay()
    print("\nT4 stored", t.stored(), "dom", dom, "overlay", ov)
    print("T4 overlay frames", [f[3] if f else None for f in frames])
    assert t.stored() == 150, t.stored()
    assert dom["h"] == 150, dom
    assert ov is not None and abs(ov[3] - 150) <= 0.5, ov


# ─────────────────────────── T5: G7 anchors ────────────────────────────────
@pytest.mark.parametrize("anchor,edge", [
    ({"aligned": "top", "anchor": "top", "offsets": True, "x": 0, "y": 100},
     "top"),
    ({"aligned": "center", "anchor": "center"}, "center"),
    ({"aligned": "bottom", "anchor": "bottom", "offsets": True,
      "x": 0, "y": 100}, "bottom")])
def test_t5_pinned_edge_does_not_move(qapp, make_tab, anchor, edge):
    t = make_tab(theme(autosize=True, text_autosize=False, anchor=anchor,
                       y=100))
    t.show(text_of(12))
    before = t.js("JSON.stringify(_sceneRect({id:'c1'}))")
    before = json.loads(before) if before else {}
    t.show(text_of(300))
    t.grow_frames()
    after = json.loads(t.js("JSON.stringify(_sceneRect({id:'c1'}))"))
    print(f"\nT5 {edge}: before {before} after {after}")

    def pinned(r):
        if edge == "top":
            return r["top"]
        if edge == "bottom":
            return r["top"] + r["height"]
        return r["top"] + r["height"] / 2
    assert after["height"] > before["height"], (before, after)
    assert abs(pinned(after) - pinned(before)) <= 0.01, (before, after)
    ov = t.overlay()
    assert ov is not None and abs(ov[3] - after["height"]) <= 0.5, (ov, after)


# ─────────────────────────── T6: G8 shrink ─────────────────────────────────
def test_t6_deleting_text_shrinks_back_to_nominal(qapp, make_tab):
    t = make_tab(theme(autosize=True, text_autosize=False))
    t.show(text_of(300))
    grown = t.dom()
    t.show(text_of(12))
    t.grow_frames()
    shrunk = t.dom()
    ov = t.overlay()
    print("\nT6 grown", grown, "shrunk", shrunk, "overlay", ov)
    assert grown["h"] > 150, grown
    assert shrunk["h"] == 150, shrunk
    assert ov is not None and abs(ov[3] - 150) <= 0.5, ov


# ─────────────────────────── T7: width/height panel edit ───────────────────
def test_t7_panel_height_edit_moves_overlay_without_focus_change(qapp, make_tab):
    t = make_tab(theme(autosize=False))
    t.show(text_of(40))
    field = t.widget("containers", 0, "height").findChild(QLineEdit)
    assert field is not None
    QTest.mouseDClick(field, Qt.MouseButton.LeftButton)
    QTest.keyClick(field, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClicks(field, "120")
    QTest.keyClick(field, Qt.Key.Key_Return)
    pump(30)
    frames = t.grow_frames(4)
    ov = t.overlay()
    print("\nT7 stored", t.stored(), "overlay", ov,
          "frames", [f[3] if f else None for f in frames])
    assert abs(float(t.stored()) - 120) <= 0.6, t.stored()
    assert ov is not None and abs(ov[3] - 120) <= 0.5, ov


# ─────────────────────────── T8: toggle / order / size ─────────────────────
def test_t8_toggle_order_size_move_overlay(qapp, make_tab):
    t = make_tab(theme(autosize=False, text_autosize=True))
    t.show(text_of(300))
    t.click(("containers", 0, "autosize"))
    t.grow_frames()
    dom = t.dom()
    ov = t.overlay()
    print("\nT8 autosize on: dom", dom, "overlay", ov)
    assert ov is not None and abs(ov[3] - dom["h"]) <= 0.5, (ov, dom)


# ─────────────────────────── T9: new container ─────────────────────────────
def test_t9_new_container_matches_edited_container(qapp, make_tab,
                                                   monkeypatch):
    import ui.dialogs as dialogs
    monkeypatch.setattr(dialogs, "get_validated_text",
                        lambda *a, **k: ("Lower third", True))
    from core import theme_schema as schema
    resolved, _report = schema.normalize_theme(theme(autosize=True,
                                                     text_autosize=True),
                                               kind="scripture")
    t = make_tab(resolved)
    edited = json.loads(json.dumps(t.tab._document.snapshot()["containers"][0]))
    # The real UI action: the strip's + button -> prompt_add_container.
    QTest.mouseClick(t.tab._workspace.strip.add_button, Qt.MouseButton.LeftButton)
    pump(400)
    ids = [c.get("id") for c in t.tab._document.snapshot()["containers"]]
    assert "lower-third" in ids, ids
    new = [c for c in t.tab._document.snapshot()["containers"]
           if c.get("id") == "lower-third"][0]
    def key_paths(node, prefix=()):
        out = set()
        if isinstance(node, dict):
            for key, value in node.items():
                out.add(prefix + (str(key),))
                out |= key_paths(value, prefix + (str(key),))
        return out

    old_keys, new_keys = key_paths(edited), key_paths(new)
    missing = sorted(old_keys - new_keys)
    extra = sorted(new_keys - old_keys)
    value_diffs = {k: (edited.get(k), new.get(k)) for k in sorted(set(edited))
                   if k != "blocks" and edited.get(k) != new.get(k)}
    print("\nT9 new container keys", len(new_keys), "edited", len(old_keys))
    print("T9 missing on new", missing, "extra on new", extra)
    print("T9 top-level value diffs", json.dumps(value_diffs,
                                                 sort_keys=True, default=str))
    assert not missing, missing


# ─────────────────────────── T10: B4 rows ──────────────────────────────────
def test_t10_container_autosize_hides_whole_rows(qapp, make_tab):
    t = make_tab(theme(autosize=False))
    t.show(text_of(40))
    vis_off = {leaf: t.row_visible("containers", 0, leaf)
               for leaf in ("max_width", "max_height")}
    t.click(("containers", 0, "autosize"))
    vis_on = {leaf: t.row_visible("containers", 0, leaf)
              for leaf in ("max_width", "max_height")}
    print("\nT10 rows off", vis_off, "on", vis_on)
    assert vis_off == {"max_width": False, "max_height": False}, vis_off
    assert vis_on == {"max_width": True, "max_height": True}, vis_on


# ─────────────────────────── T11: every conditional row ────────────────────
def test_t11_text_autosize_rows(qapp, make_tab):
    t = make_tab(theme(autosize=False, text_autosize=True))
    t.show(text_of(40))
    panel = t.panel
    panel._pages.set_value("text")
    panel._on_page("text")
    pump(30)
    vis_on = {leaf: t.row_visible("containers", 0, "blocks", "text", leaf)
              for leaf in ("min_size", "autosize_order")}
    t.click(("containers", 0, "blocks", "text", "autosize"))
    vis_off = {leaf: t.row_visible("containers", 0, "blocks", "text", leaf)
               for leaf in ("min_size", "autosize_order")}
    print("\nT11 text rows on", vis_on, "off", vis_off)
    assert vis_on == {"min_size": True, "autosize_order": True}, vis_on
    assert vis_off == {"min_size": False, "autosize_order": False}, vis_off


# ─────────────────────────── T12: idle ─────────────────────────────────────
def test_t12_idle_frames_do_no_work(qapp, make_tab):
    t = make_tab(theme(autosize=True))
    t.show(text_of(300))
    updates = []
    original = t.tab._workspace._on_canvas_preview
    t.tab._workspace._on_canvas_preview = (
        lambda *a, **k: (updates.append(a), original(*a, **k))[1])
    before = t.js("JSON.stringify({fit: window._rcFitSearchCount||0,"
                  "stats: previewRenderStats()})")
    for _ in range(60):
        pump(16)
    after = t.js("JSON.stringify({fit: window._rcFitSearchCount||0,"
                 "stats: previewRenderStats()})")
    b, a = json.loads(before), json.loads(after)
    print("\nT12 before", b, "after", a, "overlay updates", len(updates))
    assert a["fit"] - b["fit"] == 0, (b, a)
    assert a["stats"]["activePaints"] == b["stats"]["activePaints"], (b, a)
    assert not updates, updates
