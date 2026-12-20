"""S10 B: group frame follows rendered member growth."""
import json
import os
import re
import shutil
import subprocess
import tempfile

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS",
                      "--disable-gpu --no-sandbox --disable-dev-shm-usage")

from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)

import ui.tabs.theme_designer_tab as tabmod  # noqa: E402
from ui.widgets.theme_designer import container_geometry as geometry  # noqa: E402
from tests.test_highlight_alignment import _PreviewStub  # noqa: E402
from tests.harness.webengine import close_widget  # noqa: E402

ROOT = os.getcwd()
CHROME = shutil.which("google-chrome-stable") or shutil.which("google-chrome")

DRIVER = r"""
window.__errs = [];
window.addEventListener("error", e => window.__errs.push(e.message));
window.__run = async function () {
    applyTheme(window.__th);
    handlePayload({action: "display", theme_data: window.__th,
                   kind: "scripture", text: window.__text,
                   reference: "John 11:35", translation: "",
                   content_types: window.__ct}, true);
    await new Promise(r => setTimeout(r, 100));
    const out = {};
    for (const id of ["rc-cont-c1", "rc-cont-c2", "rc-group-frame-c1"]) {
        const el = document.getElementById(id);
        const b = el ? el.getBoundingClientRect() : null;
        out[id] = el ? {h: el.clientHeight, top: el.offsetTop,
                        rect_h: b ? b.height : null, hidden: el.style.display === "none"} : null;
    }
    const tag = document.createElement("script");
    tag.setAttribute("data-rc", "log"); tag.type = "text/plain";
    tag.textContent = JSON.stringify(out); document.body.appendChild(tag);
};
"""


def _theme():
    return {"schema_version": 2, "kind": "scripture",
            "canvas": {"width": 800, "height": 600}, "groups": {"c1": {"fill": "#ffffff"}},
            "containers": [
                {"id": "c1", "label": "c1", "type": "verse", "visible": True,
                 "layer": 1, "position": {"mode": "canvas", "anchor": "top_left",
                                          "canvas": {"x": 0, "y": 0}},
                 "width": 400, "height": 150, "autosize": True,
                 "max_height": 300,
                 "blocks": {"text": {"size": "60px", "min_size": "20px",
                                     "autosize": True}, "body": {}}},
                {"id": "c2", "label": "c2", "type": "reference", "visible": True,
                 "layer": 0, "position": {"mode": "edge", "anchor": "top",
                                          "edge": {"anchor": "top", "target": "c1",
                                                   "targetPoint": "bottom", "x": 0,
                                                   "y": 0, "unit": "px"}},
                 "width": 400, "height": 100, "blocks": {"reference": {"size": "20px"}}}]}


def _render(text):
    if CHROME is None:
        pytest.skip("no Chrome")
    from tests.harness.display_page import _build_page
    from tests.harness.webengine import run_chrome

    from core import content_types
    th = _theme()
    driver = (DRIVER + "\nwindow.__th = " + json.dumps(th)
              + ";\nwindow.__text = " + json.dumps(text)
              + ";\nwindow.__ct = "
              + json.dumps(content_types.renderer_registry()) + ";\n")
    page_html = _build_page(os.path.join(ROOT, "display/display.js"),
                            theme=th, driver=driver)
    out = run_chrome(page_html, budget_ms=12000, timeout=120)
    found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                       out, re.S)
    assert found, out[:500]
    return json.loads(found[-1])


def test_group_frame_follows_grown_member_and_shrinks():
    short = _render("hello")
    long = _render("lorem ipsum dolor sit amet consectetur " * 12)
    assert short["rc-cont-c1"]["h"] == 150
    assert short["rc-cont-c2"]["h"] == 100
    assert long["rc-cont-c1"]["h"] > 150
    sf = short["rc-group-frame-c1"]
    lf = long["rc-group-frame-c1"]
    sd = short["rc-cont-c1"]
    ld = long["rc-cont-c1"]
    sc2 = short["rc-cont-c2"]
    lc2 = long["rc-cont-c2"]
    assert abs(sf["h"] - (sd["h"] + sc2["h"])) <= 0.5, short
    assert abs(lf["h"] - (ld["h"] + lc2["h"])) <= 0.5, long
    assert abs(lf["h"] - sf["h"]) > 1


# ─── Overlay group boundary follows rendered member rects ─────────────────

def _group_theme():
    """c1 (trunk) on top, c2 tied below it; c3 tied to the GROUP bottom."""
    return {
        "schema_version": 2, "kind": "scripture",
        "canvas": {"width": 800, "height": 600},
        "groups": {"c1": {"padding": 0, "fill": "#ffffff"}},
        "containers": [
            {"id": "c1", "label": "c1", "type": "verse", "visible": True,
             "layer": 0,
             "position": {"mode": "canvas", "anchor": "top_left",
                          "canvas": {"x": 0, "y": 0}},
             "width": 400, "height": 150, "autosize": True,
             "max_height": 300,
             "blocks": {"text": {"size": "60px", "min_size": "20px",
                                 "autosize": True}, "body": {}}},
            {"id": "c2", "label": "c2", "type": "reference", "visible": True,
             "layer": 1,
             "position": {"mode": "edge", "anchor": "top",
                          "edge": {"anchor": "top", "target": "c1",
                                   "targetPoint": "bottom", "targetKind":
                                   "container", "x": 0, "y": 0,
                                   "unit": "px"}},
             "width": 400, "height": 60,
             "blocks": {"reference": {"size": "20px"}}},
            {"id": "c3", "label": "c3", "type": "custom", "visible": True,
             "layer": 2,
             "position": {"mode": "edge", "anchor": "top",
                          "edge": {"anchor": "top", "target": "c1",
                                   "targetPoint": "bottom", "targetKind":
                                   "group", "x": 0, "y": 0, "unit": "px"}},
             "width": 100, "height": 40},
        ]}


@pytest.fixture(autouse=True)
def _close_designer_tabs(monkeypatch):
    """Delete every tab this module builds, real renderer or stub."""
    created = []
    original = tabmod.ThemeDesignerTab

    class _Tracked(original):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            created.append(self)

    monkeypatch.setattr(tabmod, "ThemeDesignerTab", _Tracked)
    yield
    for tab in created:
        close_widget(tab)


def _tab_with_group(qapp, monkeypatch):
    monkeypatch.setattr(tabmod, "ThemePreview", _PreviewStub)
    tab = tabmod.ThemeDesignerTab()
    tab.resize(1400, 900)
    tab.show()
    qapp.processEvents()
    tab._document.replace(_group_theme(), source=object())
    qapp.processEvents()
    return tab


def test_overlay_group_frame_uses_the_rendered_member_height(qapp, monkeypatch):
    theme = _group_theme()
    tab = _tab_with_group(qapp, monkeypatch)
    nominal = tab._workspace._group_scene()["c1"]["rect"]["height"]
    assert abs(nominal - 210) <= 0.5, nominal
    tab._workspace._on_grown_rects({
        "c1": {"x": 0, "y": 0, "width": 400, "height": 300},
        "c2": {"x": 0, "y": 300, "width": 400, "height": 60},
        "c3": {"x": 0, "y": 300, "width": 100, "height": 40},
    })
    qapp.processEvents()
    grown = tab._workspace._group_scene()["c1"]["rect"]["height"]
    assert abs(grown - 360) <= 0.5, grown
    # The rendered boundary is what the Stage hands to group points/ropes.
    boxes = {b.id: b for b in tab._workspace._boxes()}
    assert abs(grown - (boxes["c1"].height + boxes["c2"].height)) <= 0.5
    tab.close()


def test_group_box_points_and_tie_follow_the_grown_bottom(qapp, monkeypatch):
    tab = _tab_with_group(qapp, monkeypatch)
    tab._workspace._on_grown_rects({
        "c1": {"x": 0, "y": 0, "width": 400, "height": 300},
        "c2": {"x": 0, "y": 300, "width": 400, "height": 60},
        "c3": {"x": 0, "y": 300, "width": 100, "height": 40},
    })
    qapp.processEvents()
    stage = tab._workspace.canvas
    stage.set_scene(tab._workspace._boxes(),
                    tab._document.snapshot()["containers"], "",
                    {}, tab._workspace._group_scene())
    group = stage.surface._group_box_for("c1")
    assert abs(group["height"] - 360) <= 0.5, group
    # The dependent tie rides the grown member's bottom, the group frame
    # spans the union, and the stored trunk height is never rewritten.
    boxes = {b.id: b for b in tab._workspace._boxes()}
    assert abs(boxes["c3"].y - (boxes["c1"].y + boxes["c1"].height)) <= 0.5
    assert abs(boxes["c2"].y - (boxes["c1"].y + boxes["c1"].height)) <= 0.5
    assert abs(tab._document.get(("containers", 0, "height")) - 150) <= 0.01
    tab.close()


# ─── Nested groups, anchors, pins, shrink, idle ───────────────────────────

def _nested_theme():
    """t on top, b tied below t, nb tied below b: t and b are both groups."""
    def text(cid, kind, layer, target=None, size="20px"):
        c = {"id": cid, "label": cid, "type": kind, "visible": True,
             "layer": layer, "width": 400, "height": 80,
             "blocks": {"text": {"size": size}}}
        if target is None:
            c["position"] = {"mode": "canvas", "anchor": "top_left",
                             "canvas": {"x": 0, "y": 0}}
            c["height"] = 150
            c["autosize"] = True
            c["max_height"] = 500
        else:
            c["position"] = {"mode": "edge", "anchor": "top",
                             "edge": {"anchor": "top", "target": target,
                                      "targetPoint": "bottom", "x": 0, "y": 0,
                                      "unit": "px"}}
        return c

    return {
        "schema_version": 2, "kind": "scripture",
        "canvas": {"width": 800, "height": 600},
        "groups": {"t": {"padding": 2, "fill": "#ffffff"},
                   "b": {"padding": 2, "fill": "#ffffff"}},
        "containers": [text("t", "verse", 0), text("b", "verse", 1, "t"),
                       text("nb", "reference", 2, "b")]}


def _nested_tab(qapp, monkeypatch):
    monkeypatch.setattr(tabmod, "ThemePreview", _PreviewStub)
    tab = tabmod.ThemeDesignerTab()
    tab.resize(1400, 900)
    tab.show()
    qapp.processEvents()
    tab._document.replace(_nested_theme(), source=object())
    qapp.processEvents()
    return tab


def test_nested_group_frames_use_the_rendered_boundaries(qapp, monkeypatch):
    tab = _nested_tab(qapp, monkeypatch)
    painted = {
        "t": {"x": 0, "y": 0, "width": 400, "height": 300},
        "b": {"x": 0, "y": 300, "width": 400, "height": 80},
        "nb": {"x": 0, "y": 380, "width": 400, "height": 40},
    }
    tab._workspace._on_grown_rects(painted)
    qapp.processEvents()
    scene = tab._workspace._group_scene()
    outer = scene["t"]["rect"]
    inner = scene["b"]["rect"]
    assert abs(outer["y"] - (-2)) <= 0.01, outer
    assert abs(outer["height"] - (420 + 4)) <= 0.01, outer
    assert abs(inner["y"] - 298) <= 0.01, inner
    assert abs(inner["height"] - (120 + 4)) <= 0.01, inner
    # Nested frame ends with its own last member, not the outer frame.
    assert abs(inner["y"] + inner["height"] - 422) <= 0.01, inner
    tab.close()


def test_group_frame_follows_the_member_anchor_and_stays_pinned(
        qapp, monkeypatch):
    tab = _nested_tab(qapp, monkeypatch)
    nominal = tab._workspace._group_scene()["t"]["rect"]
    pinned_bottom = nominal["y"] + nominal["height"]
    # Bottom anchored member grows upward by 120: every painted rect moves
    # up with the same amount and the pinned bottom must not move.
    tab._workspace._on_grown_rects({
        "t": {"x": 0, "y": -120, "width": 400, "height": 270},
        "b": {"x": 0, "y": 150, "width": 400, "height": 80},
        "nb": {"x": 0, "y": 230, "width": 400, "height": 80},
    })
    qapp.processEvents()
    grown = tab._workspace._group_scene()["t"]["rect"]
    assert abs((grown["y"] + grown["height"])
               - pinned_bottom) <= 0.01, (grown, pinned_bottom)
    assert abs(grown["height"] - (nominal["height"] + 120)) <= 0.01
    tab.close()


def test_group_frame_shrinks_back_and_stored_values_never_move(
        qapp, monkeypatch):
    tab = _nested_tab(qapp, monkeypatch)
    nominal = dict(tab._workspace._group_scene()["t"]["rect"])
    stored = tab._document.get(("containers", 0, "height"))
    tab._workspace._on_grown_rects({
        "t": {"x": 0, "y": 0, "width": 400, "height": 300},
        "b": {"x": 0, "y": 300, "width": 400, "height": 80},
        "nb": {"x": 0, "y": 380, "width": 400, "height": 40},
    })
    qapp.processEvents()
    assert tab._workspace._group_scene()["t"]["rect"]["height"] > \
        nominal["height"]
    # Shrink: the renderer reports the nominal heights again.
    tab._workspace._on_grown_rects({})
    qapp.processEvents()
    back = tab._workspace._group_scene()["t"]["rect"]
    assert abs(back["y"] - nominal["y"]) <= 0.01, (back, nominal)
    assert abs(back["height"] - nominal["height"]) <= 0.01, (back, nominal)
    assert tab._document.get(("containers", 0, "height")) == stored
    tab.close()


def test_idle_60_frames_do_no_work(qapp, monkeypatch):
    tab = _nested_tab(qapp, monkeypatch)
    painted = {
        "t": {"x": 0, "y": 0, "width": 400, "height": 300},
        "b": {"x": 0, "y": 300, "width": 400, "height": 80},
        "nb": {"x": 0, "y": 380, "width": 400, "height": 40},
    }
    tab._workspace._on_grown_rects(painted)
    qapp.processEvents()
    calls = {"sync": 0, "scene": 0}
    real_sync = tab._workspace._sync_canvas
    real_scene = tab._workspace._group_scene

    def counting_sync():
        calls["sync"] += 1
        return real_sync()

    def counting_scene():
        calls["scene"] += 1
        return real_scene()

    monkeypatch.setattr(tab._workspace, "_sync_canvas", counting_sync)
    monkeypatch.setattr(tab._workspace, "_group_scene", counting_scene)
    before = tab._workspace._overlay_update_count
    for _ in range(60):
        tab._workspace._on_grown_rects(dict(painted))
    qapp.processEvents()
    assert calls == {"sync": 0, "scene": 0}, calls
    assert tab._workspace._overlay_update_count == before
    tab.close()


def test_top_center_bottom_anchored_growth_keeps_its_pin(qapp, monkeypatch):
    tab = _nested_tab(qapp, monkeypatch)
    nominal = dict(tab._workspace._group_scene()["t"]["rect"])
    base = {
        "t": {"x": 0, "y": 0, "width": 400, "height": 150},
        "b": {"x": 0, "y": 150, "width": 400, "height": 80},
        "nb": {"x": 0, "y": 230, "width": 400, "height": 80},
    }
    growth = 120
    cases = {
        "top": (0, growth),
        "center": (-growth / 2, growth),
        "bottom": (-growth, growth),
    }
    for pin, (shift, extra) in cases.items():
        painted = {}
        for cid, rect in base.items():
            follow = extra if cid != "t" else 0  # dependents ride the new bottom
            painted[cid] = {"x": rect["x"],
                            "y": rect["y"] + shift + follow,
                            "width": rect["width"],
                            "height": rect["height"] + (
                                extra if cid == "t" else 0)}
        tab._workspace._on_grown_rects(painted)
        qapp.processEvents()
        grown = tab._workspace._group_scene()["t"]["rect"]
        ax, ay = {"top": (0, 0), "center": (0.5, 0.5),
                  "bottom": (0, 1.0)}[pin]
        want_x = nominal["x"] + ax * nominal["width"]
        want_y = nominal["y"] + ay * nominal["height"]
        got_x = grown["x"] + ax * grown["width"]
        got_y = grown["y"] + ay * grown["height"]
        assert abs(got_x - want_x) <= 0.01, (pin, grown, nominal)
        assert abs(got_y - want_y) <= 0.01, (pin, grown, nominal)
        assert abs(grown["height"] - (nominal["height"] + extra)) <= 0.01
    tab.close()


def test_fewer_than_two_rendered_members_mean_no_frame():
    scene = {
        "a": {"x": 0.0, "y": 0.0, "width": 100.0, "height": 100.0},
        "b": {"x": 0.0, "y": 100.0, "width": 100.0, "height": 100.0},
    }
    layout = {"box_ids": ["a", "b"], "pad": 2.0,
              "box": {"x": -2.0, "y": -2.0, "width": 104.0,
                      "height": 204.0}}
    assert geometry.group_rect_from_scene(
        scene, layout, "a", use_scene=True, exclude={"b": True}) is None
    result = geometry.group_rect_from_scene(
        scene, layout, "a", use_scene=True, exclude={"c": True})
    assert result is not None
    assert abs(result["height"] - 204.0) <= 0.01, result


def test_content_empty_member_matches_the_renderer_frame(qapp, monkeypatch):
    """Renderer + overlay agree when a member renders nothing."""
    tab = tabmod.ThemeDesignerTab()
    tab.resize(1200, 800)
    tab.show()
    qapp.processEvents()
    theme = {
        "schema_version": 2, "kind": "scripture",
        "canvas": {"width": 800, "height": 600}, "groups": {"t": {"padding": 0}},
        "containers": [
            {"id": "t", "label": "t", "type": "verse", "visible": True,
             "layer": 0, "width": 400, "height": 150,
             "position": {"mode": "canvas", "anchor": "top_left",
                          "canvas": {"x": 0, "y": 0}},
             "blocks": {"text": {"size": "20px"}, "body": {}}},
            {"id": "b", "label": "b", "type": "reference", "visible": True,
             "layer": 1, "width": 400, "height": 100,
             "position": {"mode": "edge", "anchor": "top",
                          "edge": {"anchor": "top", "target": "t",
                                   "targetPoint": "bottom", "x": 0, "y": 0,
                                   "unit": "px"}},
             "blocks": {"text": {"size": "20px"}}}]}
    tab._document.replace(theme, source=object())
    qapp.processEvents()

    view = tab._preview._view
    deadline = 10.0
    import time
    start = time.time()
    while time.time() - start < deadline and not view._page_ready:
        qapp.processEvents()
    resolved = tab._preview._resolved_theme(tab._document.snapshot())
    view.display_verse({"action": "display", "kind": "scripture",
                       "text": "short", "reference": "", "translation": "",
                       "theme_data": resolved})

    def pump(ms=200):
        import time as _t
        end = _t.time() + ms / 1000
        while _t.time() < end:
            qapp.processEvents()
            _t.sleep(0.001)

    pump(400)
    if hasattr(tab._preview, "request_grown_rects"):
        tab._preview.request_grown_rects()
        pump(200)
    # Renderer: no `rc-group-frame-t`, because `b` renders nothing and `t`
    # alone is not a group member. But `b` is still in `_nestedGroups`, so
    # filtering leaves `t` + rendered `b`... confirm against the renderer
    # output rather than guessing.
    # The renderer publishes `_currentEmpty` in `reportGrownRects`.
    loop2 = __import__("PyQt6.QtCore", fromlist=["QEventLoop"]).QEventLoop()
    box = {}
    view.page().runJavaScript("reportGrownRects()",
                              lambda v: (box.update(v=v), loop2.quit()))
    __import__("PyQt6.QtCore", fromlist=["QTimer"]).QTimer.singleShot(
        4000, loop2.quit)
    loop2.exec()
    rendered = __import__("json").loads(box.get("v") or "{}")
    print("renderer empty", rendered.get("empty"))
    print("workspace empty", tab._workspace._renderer_empty)
    print("overlay", tab._workspace._group_scene().get("t"))
    rendered_frame = None
    loop3 = __import__("PyQt6.QtCore", fromlist=["QEventLoop"]).QEventLoop()
    box3 = {}
    view.page().runJavaScript(
        "JSON.stringify(!!document.getElementById('rc-group-frame-t'))",
        lambda v: (box3.update(v=v), loop3.quit()))
    __import__("PyQt6.QtCore", fromlist=["QTimer"]).QTimer.singleShot(
        4000, loop3.quit)
    loop3.exec()
    rendered_frame = __import__("json").loads(box3.get("v") or "false")
    overlay_present = tab._workspace._group_scene().get("t") is not None
    print("rendered frame", rendered_frame, "overlay present", overlay_present)
    assert rendered_frame == overlay_present, (rendered_frame, overlay_present)
    tab.close()
