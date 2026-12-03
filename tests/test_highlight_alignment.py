"""Prompt M alignment harness (real mouse sequences + real display.js rects).

The Qt side is the real ThemeDesignerTab driven with QTest mouse events; the
renderer side is the real display.js page driven in headless Chrome, which is
the only viable renderer in this headless environment (QtWebEngine aborts).
Both are fed the same per-frame theme snapshot and the same host pixel size,
and rects are compared in screen/CSS pixels via getBoundingClientRect.
"""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import QPoint, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication, QWidget  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
from PyQt6 import QtWebEngineWidgets  # noqa: F401,E402

from ui.tabs import theme_designer_tab as tab_module  # noqa: E402

CHROME = (shutil.which("google-chrome-stable") or shutil.which("google-chrome")
          or shutil.which("chromium") or shutil.which("chromium-browser"))
_QAPP = None

PROBE = r"""
window.__errs = [];
window.addEventListener("error", function (e) { window.__errs.push(e.message); });
window.__RC_PREVIEW = true;
window.__run = async function () {
  const frames = window.__frames;
  const log = [];
  const st = document.getElementById("stage");
  const stRect = st ? st.getBoundingClientRect() : null;
  log.push({meta: {iw: window.innerWidth, ih: window.innerHeight,
                   dpr: window.devicePixelRatio,
                   stage: stRect ? {left: stRect.left, top: stRect.top,
                                    width: stRect.width, height: stRect.height} : null,
                   style: st ? st.style.transform : ""}});
  for (let i = 0; i < frames.length; i++) {
    applyTheme(frames[i].theme);
    handlePayload({action: "display", theme_data: frames[i].theme,
                   text: "Jesus wept.", reference: "John 11:35",
                   translation: "Jesus wept."});
    await new Promise(function (r) { setTimeout(r, 40); });
    const rects = {};
    frames[i].ids.forEach(function (id) {
      const el = document.getElementById("rc-cont-" + id);
      if (!el) { rects[id] = null; return; }
      const b = el.getBoundingClientRect();
      rects[id] = {left: b.left, top: b.top,
                   width: b.width, height: b.height,
                   scene: _sceneRect({id: id})};
    });
    (frames[i].groups || []).forEach(function (gid) {
      const el = document.getElementById("rc-group-frame-" + gid);
      if (!el) { rects["group:" + gid] = null; return; }
      const b = el.getBoundingClientRect();
      rects["group:" + gid] = {left: b.left, top: b.top,
                               width: b.width, height: b.height};
    });
    log.push(rects);
  }
  const tag = document.createElement("script");
  tag.type = "text/plain";
  tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify({log: log, errs: window.__errs});
  document.body.appendChild(tag);
};
"""


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication([])
    return _QAPP


class _PreviewStub(QWidget):
    """Headless stand-in: the real renderer is sampled through Chrome."""

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.theme = {}

    def apply_theme(self, theme):
        self.theme = copy.deepcopy(theme)

    def set_verse(self, sample_id):
        pass


def _tab(qapp, monkeypatch, zoom=0.4):
    monkeypatch.setattr(tab_module, "ThemePreview", _PreviewStub)
    tab = tab_module.ThemeDesignerTab()
    tab.resize(1400, 900)
    if zoom is not None:
        tab._workspace.canvas.set_zoom(zoom)
    tab.show()
    qapp.processEvents()
    return tab


def renderer_rects(script_path, frames, host_size, *, dpr=1):
    from tests.test_theme_v2_animation_runtime import _build_page

    base = frames[0]["theme"]
    driver = PROBE + "\nwindow.__frames = " + json.dumps(frames) + ";\n"
    page_html = _build_page(script_path, theme=base, driver=driver)
    tmp = Path(tempfile.mkdtemp(prefix="rc-highlight-"))
    try:
        page = tmp / "page.html"
        page.write_text(page_html)
        out = subprocess.run(
            [CHROME, "--headless=new", "--disable-gpu", "--no-sandbox",
             # headless Chrome subtracts ~143 px of chrome from the requested
             # height; add it so the page viewport matches the Qt host pixel
             # size exactly.
             f"--window-size={int(host_size[0])},{int(host_size[1]) + 143}",
             f"--force-device-scale-factor={dpr}",
             f"--user-data-dir={tmp / 'profile'}", "--no-first-run",
             "--virtual-time-budget=12000", "--dump-dom", page.as_uri()],
            capture_output=True, text=True, timeout=180).stdout
        found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                           out, re.S)
        assert found, f"renderer produced no log: {out[:600]}"
        data = json.loads(found[-1])
        assert data["errs"] == [], data["errs"]
        print("RENDERER META", data["log"][0].get("meta"), flush=True)
        return data["log"][1:]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def overlay_rect(surface, cid):
    box = next((item for item in surface._boxes if item.id == cid), None)
    if box is None:
        return None
    rect = surface._box_rect(box)
    return {"left": rect.left(), "top": rect.top(),
            "width": rect.width(), "height": rect.height()}


def alignment_error(overlay, renderer):
    if overlay is None or renderer is None:
        return float("inf")
    return max(abs(float(overlay[key]) - float(renderer[key]))
               for key in ("left", "top", "width", "height"))


def _surface(tab):
    return tab._workspace.canvas.surface


def _point(tab, cid):
    box = next(item for item in _surface(tab)._boxes if item.id == cid)
    return _surface(tab)._box_rect(box).center().toPoint()


def _drag(tab, cid, steps, *, handle=None, on_frame=None):
    surf = _surface(tab)
    point = _point(tab, cid)
    if handle is not None:
        box = next(item for item in surf._boxes if item.id == cid)
        point = surf._handle_rects(box)[handle].center().toPoint()
    frames = []

    def sample():
        frames.append((copy.deepcopy(tab._workspace._theme),
                       overlay_rect(surf, cid), time.perf_counter()))
        if on_frame is not None:
            on_frame()

    sample()
    QTest.mousePress(surf, Qt.MouseButton.LeftButton, pos=point)
    app = QApplication.instance()
    app.processEvents()
    for dx, dy in steps:
        QTest.mouseMove(surf, QPoint(point.x() + dx, point.y() + dy))
        app.processEvents()
        sample()
    QTest.mouseRelease(surf, Qt.MouseButton.LeftButton,
                       pos=QPoint(point.x() + steps[-1][0],
                                  point.y() + steps[-1][1]))
    app.processEvents()
    sample()
    return frames


def _host_size(tab):
    return (tab._workspace.canvas._host.width(),
            tab._workspace.canvas._host.height())


def _compare(tab, cid, frames, label):
    if CHROME is None:
        pytest.skip("no Chrome/Chromium")
    ids = [cid]
    probe = [{"theme": theme, "ids": ids} for theme, _o, _t in frames]
    rendered = renderer_rects("display/display.js", probe, _host_size(tab))
    print("renderer meta:", probe[0]["theme"].get("name"), None)
    for i, ((_th, o, _t), r) in enumerate(zip(frames, rendered)):
        print("FRAME", i, "overlay", o, "renderer", r.get(cid), flush=True)
    errors = [alignment_error(o, r.get(cid))
              for (_th, o, _t), r in zip(frames, rendered)]
    times = [(frames[i][2] - frames[i - 1][2]) * 1000.0
             for i in range(1, len(frames))]
    # The final interval contains the release commit (one document revision
    # and a panel update), not a drag frame; report it separately below.
    move_times = times[:-1]
    ordered = sorted(move_times)
    median = ordered[len(ordered) // 2]
    p95 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))]
    print(f"{label}: errors {[round(e, 2) for e in errors]}; "
          f"move ms median {median:.1f}, p95 {p95:.1f}; "
          f"release {times[-1]:.1f}; all {[round(v,1) for v in times]}")
    assert median <= 8.0, (label, median)
    assert p95 <= 16.0, (label, p95)
    return errors, times


def test_baseline_move_alignment(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    surf = _surface(tab)
    box = next(item for item in surf._boxes if item.id == "verse")
    QTest.mouseClick(surf, Qt.MouseButton.LeftButton,
                     pos=surf._box_rect(box).center().toPoint())
    qapp.processEvents()
    artifacts = Path("tests/artifacts/highlight")
    artifacts.mkdir(parents=True, exist_ok=True)
    tab.grab().save(str(artifacts / "rest.png"))
    frames = _drag(tab, "verse", [(4 * i, 2 * i) for i in range(1, 6)])
    tab.grab().save(str(artifacts / "mid_drag.png"))
    errors, times = _compare(tab, "verse", frames, "baseline move")
    assert max(errors) <= 1.0, errors
    tab.close()


def _multi_compare(tab, cids, frames, label, *, dpr=1):
    if CHROME is None:
        pytest.skip("no Chrome/Chromium")
    probe = [{"theme": theme, "ids": cids} for theme, _o, _t in frames]
    rendered = renderer_rects("display/display.js", probe, _host_size(tab),
                              dpr=dpr)
    worst = 0.0
    for cid in cids:
        errors = [alignment_error(o, r.get(cid))
                  for (_th, o, _t), r in zip(frames, rendered)]
        worst = max(worst, max(errors))
    print(f"{label}: worst error {worst:.2f} px")
    return worst


def test_alignment_moves_resizes_and_groups(qapp, monkeypatch):
    for dpr in (1, 2):
        for zoom in (0.3, 0.5):
            tab = _tab(qapp, monkeypatch, zoom=zoom)
            surf = _surface(tab)
            box = next(item for item in surf._boxes if item.id == "verse")
            QTest.mouseClick(surf, Qt.MouseButton.LeftButton,
                             pos=surf._box_rect(box).center().toPoint())
            qapp.processEvents()
            frames = _drag(tab, "verse", [(3 * i, i) for i in range(1, 5)])
            assert _multi_compare(tab, ["verse"], frames,
                                  f"move dpr{dpr} zoom{zoom}", dpr=dpr) <= 1.0

            for handle in ("nw", "n", "ne", "e", "se", "s", "sw", "w"):
                frames = _drag(tab, "verse", [(2 * i, i) for i in range(1, 4)],
                               handle=handle)
                assert _multi_compare(tab, ["verse"], frames,
                                      f"resize {handle} dpr{dpr} zoom{zoom}",
                                      dpr=dpr) <= 1.0
            tab.close()


def test_undo_escape_and_click_are_zero_or_one_steps(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    surf = _surface(tab)
    document = tab._document
    box = next(item for item in surf._boxes if item.id == "verse")
    QTest.mouseClick(surf, Qt.MouseButton.LeftButton,
                     pos=surf._box_rect(box).center().toPoint())
    qapp.processEvents()
    before = document.revision
    QTest.mouseClick(surf, Qt.MouseButton.LeftButton,
                     pos=surf._box_rect(box).center().toPoint())
    qapp.processEvents()
    assert document.revision == before

    point = surf._box_rect(box).center().toPoint()
    QTest.mousePress(surf, Qt.MouseButton.LeftButton, pos=point)
    for step in (2, 6, 12):
        QTest.mouseMove(surf, QPoint(point.x() + step, point.y()))
        qapp.processEvents()
    QTest.keyClick(surf, Qt.Key.Key_Escape)
    qapp.processEvents()
    assert document.revision == before

    QTest.mousePress(surf, Qt.MouseButton.LeftButton, pos=point)
    for step in (4, 8, 12):
        QTest.mouseMove(surf, QPoint(point.x() + step, point.y()))
        qapp.processEvents()
    QTest.mouseRelease(surf, Qt.MouseButton.LeftButton,
                       pos=QPoint(point.x() + 12, point.y()))
    qapp.processEvents()
    assert document.revision == before + 1
    tab.close()


def test_no_drift_after_200_steps(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    surf = _surface(tab)
    box = next(item for item in surf._boxes if item.id == "verse")
    QTest.mouseClick(surf, Qt.MouseButton.LeftButton,
                     pos=surf._box_rect(box).center().toPoint())
    qapp.processEvents()
    point = surf._box_rect(box).center().toPoint()
    before = overlay_rect(surf, "verse")
    QTest.mousePress(surf, Qt.MouseButton.LeftButton, pos=point)
    steps = [1] * 100 + [-1] * 100
    for index, delta in enumerate(steps):
        QTest.mouseMove(surf, QPoint(point.x() + delta, point.y()))
        qapp.processEvents()
    QTest.mouseRelease(surf, Qt.MouseButton.LeftButton, pos=point)
    qapp.processEvents()
    after = overlay_rect(surf, "verse")
    assert alignment_error(before, after) <= 0.5
    tab.close()


GROUP_THEME = {
    "schema_version": 2, "name": "group_align", "kind": "scripture",
    "canvas": {"width": 1920, "height": 1080},
    "containers": [
        {"id": "a", "label": "A", "visible": True, "layer": 2,
         "width": 300, "height": 200, "border": "none", "blocks": {},
         "position": {"mode": "canvas", "canvas": {"aligned": None,
                      "anchor": "top_left", "x": 200, "y": 200}}},
        {"id": "b", "label": "B", "visible": True, "layer": 1,
         "width": 200, "height": 100, "border": "none", "blocks": {},
         "position": {"mode": "edge", "edge": {"anchor": "top_left",
                      "edge": "left", "d": 40, "unit": "px",
                      "target": "a", "targetPoint": "top_right",
                      "axis": "x"}}},
    ],
    "groups": {"a": {"fill": "rgba(34,211,238,0.1)"}},
    "animations": {},
}


def _group_overlay(surface, trunk):
    rect = surface._group_rect(trunk)
    if rect is None:
        return None
    return {"left": rect.left(), "top": rect.top(),
            "width": rect.width(), "height": rect.height()}


def test_group_and_branch_highlights_share_the_frame(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    tab._document.replace(copy.deepcopy(GROUP_THEME), source=tab)
    qapp.processEvents()
    surf = _surface(tab)
    group_rect = surf._group_rect("a")
    point = group_rect.center().toPoint()
    QTest.mouseClick(surf, Qt.MouseButton.LeftButton, pos=point)
    qapp.processEvents()
    frames = []
    for step in (3, 6, 9):
        QTest.mousePress(surf, Qt.MouseButton.LeftButton, pos=point)
        qapp.processEvents()
        for delta in (1, 2, 3):
            QTest.mouseMove(surf, QPoint(point.x() + step + delta,
                                         point.y() + delta))
            qapp.processEvents()
        frames.append((copy.deepcopy(tab._workspace._theme),
                       {"a": overlay_rect(surf, "a"),
                        "b": overlay_rect(surf, "b"),
                        "group:a": _group_overlay(surf, "a")},
                       time.perf_counter()))
        QTest.mouseRelease(surf, Qt.MouseButton.LeftButton,
                           pos=QPoint(point.x() + step + 3,
                                      point.y() + 3))
        qapp.processEvents()
    if CHROME is None:
        pytest.skip("no Chrome/Chromium")
    probe = [{"theme": theme, "ids": ["a", "b"], "groups": ["a"]}
             for theme, _o, _t in frames]
    rendered = renderer_rects("display/display.js", probe, _host_size(tab))
    for key in ("a", "b", "group:a"):
        errors = [alignment_error(o[key], r.get(key))
                  for (_th, o, _t), r in zip(frames, rendered)]
        assert max(errors) <= 1.0, (key, errors)
    tab.close()


def test_min_max_and_no_flip(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    surf = _surface(tab)
    document = tab._document
    box = next(item for item in surf._boxes if item.id == "verse")
    document.set(("containers", 0, "min_width"), "200px", source=None)
    qapp.processEvents()
    QTest.mouseClick(surf, Qt.MouseButton.LeftButton,
                     pos=surf._box_rect(box).center().toPoint())
    qapp.processEvents()
    handle = surf._handle_rects(box)["e"].center().toPoint()
    QTest.mousePress(surf, Qt.MouseButton.LeftButton, pos=handle)
    for delta in (-100, -800, -1600):
        QTest.mouseMove(surf, QPoint(handle.x() + delta, handle.y()))
        qapp.processEvents()
        rect = overlay_rect(surf, "verse")
        assert rect["width"] >= 200.0 * surf.zoom(), rect
    QTest.mouseRelease(surf, Qt.MouseButton.LeftButton,
                       pos=QPoint(handle.x() - 1600, handle.y()))
    qapp.processEvents()
    stored = document.container("verse")
    assert float(str(stored["width"]).rstrip("px")) >= 200.0
    tab.close()


def test_selection_settle_is_fast_without_rebuilding(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    surf = _surface(tab)
    # Warm-up selection: the first selection builds the Container and Text
    # pages; AGENTS.md discards one warm-up run before timing.
    warm = next(item for item in surf._boxes if item.id == "reference")
    QTest.mouseClick(surf, Qt.MouseButton.LeftButton,
                     pos=surf._box_rect(warm).center().toPoint())
    qapp.processEvents()
    box = next(item for item in surf._boxes if item.id == "verse")
    from ui.widgets.theme_designer.property_editor import ThemePropertyEditor
    rebuilds = []
    original = ThemePropertyEditor._rebuild

    def spy(panel):
        rebuilds.append(panel)
        return original(panel)

    monkeypatch.setattr(ThemePropertyEditor, "_rebuild", spy)
    started = time.perf_counter()
    QTest.mouseClick(surf, Qt.MouseButton.LeftButton,
                     pos=surf._box_rect(box).center().toPoint())
    qapp.processEvents()
    elapsed = (time.perf_counter() - started) * 1000.0
    assert elapsed < 50.0, elapsed
    assert rebuilds == [], [getattr(p, "_text_only", None) for p in rebuilds]
    tab.close()


def test_highlight_colours_and_sizes(qapp, monkeypatch):
    tab = _tab(qapp, monkeypatch)
    tab._document.replace(copy.deepcopy(GROUP_THEME), source=tab)
    qapp.processEvents()
    surf = _surface(tab)
    # FIX1/Q6: viewing mode paints nothing; hover first (read-only) so the
    # passive outlines render. (Do not sample a cleared/unselected surface.)
    surf.set_selected("")
    surf.set_selected_group("")
    surf._hover_item = ("container", "b"); surf._hover_id = "b"
    qapp.processEvents()

    def pixel(image, x, y):
        colour = image.pixelColor(int(x), int(y))
        return (colour.red(), colour.green(), colour.blue())

    image = surf.grab().toImage()
    box = next(item for item in surf._boxes if item.id == "b")
    rect = surf._box_rect(box)
    # B's left edge is inside the group box, so the grey container outline
    # is sampled without the cyan group outline on top of it.
    print("PIX passive", pixel(image, rect.left(), rect.top() + rect.height() / 4), flush=True)
    assert all(abs(v - w) <= 2 for v, w in zip(
        pixel(image, rect.left(), rect.top() + rect.height() / 4),
        (138, 138, 138)))

    anchor_box = next(item for item in surf._boxes if item.id == "a")
    point = surf._box_rect(anchor_box).center().toPoint()
    QTest.mouseClick(surf, Qt.MouseButton.LeftButton, pos=point)
    qapp.processEvents()
    assert surf.selected_group() == "a"
    image = surf.grab().toImage()
    group = surf._group_rect("a")
    assert all(abs(v - w) <= 2 for v, w in zip(
        pixel(image, group.center().x() + 3, group.center().y()),
        (34, 211, 238)))

    QTest.mouseDClick(surf, Qt.MouseButton.LeftButton, pos=point)
    qapp.processEvents()
    assert surf.selected_id() == "a"
    image = surf.grab().toImage()
    box = next(item for item in surf._boxes if item.id == "a")
    rect = surf._box_rect(box)
    assert all(abs(v - w) <= 2 for v, w in zip(
        pixel(image, rect.left(), rect.top() + rect.height() / 4),
        (139, 92, 246)))
    assert all(abs(v - w) <= 2 for v, w in zip(
        pixel(image, rect.left(), rect.top()), (255, 255, 255)))
    tab.close()
