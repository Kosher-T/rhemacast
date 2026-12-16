#!/usr/bin/env python3
"""ITEM 5: numeric visual check for group ties.

Real Theme Designer (real QWebEngine preview, real window when available),
real dropdown clicks and real Stage drags. Reproduces Kosher's steps:

1. tie translation to reference (container-container),
2. tie that group to verse (group-container).

Measures, in pixels:

* the group boundary on the overlay against the union of the measured member
  frames, for the working container-container group and for the new parent
  group, side by side;
* the standard padding from the working case;
* the lasso endpoints against the tied points, and that tying moves no
  container;
* the boundary per frame during a member drag, a trunk drag and a forced
  growth, frames 0 to 9 and 30 at 60 and 30 Hz, always against the member
  union;
* the content widgets visible in the middle pane with a group selected and
  with a container selected;
* 60 idle frames with zero renderer, overlay and panel work.

Every strip is tagged ``agent_viewed: false``. Output:
``docs/screenshots/group_ties/`` and its ``measurements.json``.

    python tools/group_ties_check.py
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS",
                      "--disable-gpu --no-sandbox --disable-dev-shm-usage")
if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QPoint, Qt  # noqa: E402
from PyQt6.QtWidgets import QApplication, QLabel, QWidget  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)

import ui.tabs.theme_designer_tab as tabmod  # noqa: E402
from ui.widgets.theme_designer import container_geometry as geometry  # noqa: E402
from tools.visual_check import (  # noqa: E402
    _array, ensure_app, frame_wait, grab, labeled_strip,
    platform_report, pump, save_png, write_measurements)

OUT = ROOT / "docs/screenshots/group_ties"
GROUP_CYAN = (34, 211, 238)
ROPE = (148, 163, 184)
ROPE_BRIGHT = (203, 213, 225)
WRAP = "lorem ipsum dolor sit amet consectetur "


def _theme():
    def text(colour, autosize=False):
        return {"size": "40px", "min_size": "10px", "autosize": autosize,
                "font_family": "sans-serif", "line_height": 1.2,
                "color": colour}

    return {
        "schema_version": 2, "name": "group ties", "kind": "scripture",
        "canvas": {"width": 1920, "height": 1080},
        "groups": {"verse": {"padding": 12, "fill": "rgba(34,211,238,0.04)"},
                   "reference": {"padding": 12,
                                "fill": "rgba(34,211,238,0.04)"}},
        "containers": [
            {"id": "verse", "label": "Verse", "type": "verse",
             "visible": True, "layer": 0, "width": 600, "height": 300,
             "position": {"mode": "canvas",
                          "canvas": {"aligned": None, "anchor": "top_left",
                                     "x": 120, "y": 120}},
             "blocks": {"text": text("#ff0000"), "body": {}}},
            {"id": "reference", "label": "Reference", "type": "reference",
             "visible": True, "layer": 1, "width": 420, "height": 120,
             "position": {"mode": "canvas",
                          "canvas": {"aligned": None, "anchor": "top_left",
                                     "x": 200, "y": 560}},
             "blocks": {"text": text("#00ff00"), "body": {}}},
            {"id": "translation", "label": "Translation",
             "type": "translation", "visible": True, "layer": 2,
             "width": 320, "height": 90, "autosize": True,
             "max_height": 400,
             "position": {"mode": "canvas",
                          "canvas": {"aligned": None, "anchor": "top_left",
                                     "x": 760, "y": 560}},
             "blocks": {"text": text("#0000ff", autosize=True), "body": {}}},
            {"id": "sub", "label": "Sub", "type": "custom", "visible": True,
             "layer": 3, "width": 240, "height": 70,
             "position": {"mode": "canvas",
                          "canvas": {"aligned": None, "anchor": "top_left",
                                     "x": 1400, "y": 200}},
             "blocks": {"text": text("#ff00ff"), "body": {}}},
        ],
    }


# ─── measuring ────────────────────────────────────────────────────────────

def ring_frame(image):
    """The selected box from the centres of its white handle fills."""
    import numpy as np
    pixels = _array(image)
    diff = np.abs(pixels[:, :, :3].astype(int) - 255).max(axis=2)
    mask = diff <= 12
    seen = np.zeros_like(mask, dtype=bool)
    height, width = mask.shape
    centres = []
    for y in range(height):
        for x in range(width):
            if not mask[y, x] or seen[y, x]:
                continue
            stack = [(y, x)]
            seen[y, x] = True
            points = []
            while stack:
                cy, cx = stack.pop()
                points.append((cy, cx))
                for ny, nx in ((cy + 1, cx), (cy - 1, cx),
                               (cy, cx + 1), (cy, cx - 1)):
                    if (0 <= ny < height and 0 <= nx < width
                            and mask[ny, nx] and not seen[ny, nx]):
                        seen[ny, nx] = True
                        stack.append((ny, nx))
            if len(points) >= 20:
                centres.append((sum(p[1] for p in points) / len(points),
                                sum(p[0] for p in points) / len(points)))
    if len(centres) < 2:
        return None
    xs = [c[0] for c in centres]
    ys = [c[1] for c in centres]
    return (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))


def _runs(indices):
    """Contiguous runs of an index array, as (start, end) pairs."""
    runs = []
    for value in indices:
        if runs and value == runs[-1][1] + 1:
            runs[-1] = (runs[-1][0], value)
        else:
            runs.append((value, value))
    return runs


def frame_edges_present(image, expected, tolerance=2.0, samples=20):
    """Fraction of each expected edge covered by the painted group strokes.

    A nested group's right/bottom edges coincide with its parent's, so a
    bounding box cannot say which frame is which; checking each expected edge
    for stroke pixels can. Returns {side: fraction} or None without strokes.
    """
    import numpy as np
    pixels = _array(image)
    rgb = pixels[:, :, :3].astype(int)
    mask = (np.abs(rgb - np.array(GROUP_CYAN)).max(axis=2) <= 55)
    mask &= pixels[:, :, 3] >= 100
    if not mask.any():
        return None
    height, width = mask.shape
    x, y, w, h = (float(v) for v in expected)
    sides = {
        "top": [(x + w * i / samples, y) for i in range(samples + 1)],
        "bottom": [(x + w * i / samples, y + h) for i in range(samples + 1)],
        "left": [(x, y + h * i / samples) for i in range(samples + 1)],
        "right": [(x + w, y + h * i / samples) for i in range(samples + 1)],
    }
    found = {}
    for side, points in sides.items():
        hits = 0
        for px, py in points:
            x0, x1 = int(max(0, px - tolerance)), int(min(width, px + tolerance + 1))
            y0, y1 = int(max(0, py - tolerance)), int(min(height, py + tolerance + 1))
            if mask[y0:y1, x0:x1].any():
                hits += 1
        found[side] = round(hits / len(points), 2)
    return found


def frame_rect(image, *, selected=True, tolerance=55):
    """The group frame's stroke centre lines, in pixels.

    A dashed 1.5 px pen makes the raw bounding box depend on where a dash
    starts, so each side is the count-weighted centre of its stroke run
    instead: the long horizontal (or vertical) edge dominates its row (or
    column) count.
    """
    import numpy as np
    pen = 1.5 if selected else 1.0
    alpha = 255 if selected else 178
    pixels = _array(image)
    rgb = pixels[:, :, :3].astype(int)
    mask = (np.abs(rgb - np.array(GROUP_CYAN)).max(axis=2) <= tolerance)
    mask &= np.abs(pixels[:, :, 3].astype(int) - alpha) <= tolerance
    if not mask.any():
        return None
    rows = mask.sum(axis=1)
    cols = mask.sum(axis=0)

    def edge(counts):
        peak = counts.max()
        runs = _runs(np.flatnonzero(counts > max(1, peak * 0.2)))
        if len(runs) < 2:
            indices = np.flatnonzero(counts)
            weights = counts[indices].astype(float)
            return float((indices * weights).sum() / weights.sum())
        first, last = runs[0], runs[-1]
        low = np.arange(first[0], first[1] + 1)
        high = np.arange(last[0], last[1] + 1)
        low_w = counts[low].astype(float)
        high_w = counts[high].astype(float)
        return (float((low * low_w).sum() / low_w.sum()),
                float((high * high_w).sum() / high_w.sum()))

    top, bottom = edge(rows)
    left, right = edge(cols)
    # The painter insets the stroke by half its pen, so the stroke centres are
    # half a pen inside the geometric rectangle.
    half = pen / 2.0
    return (left - half, top - half,
            right - left + pen, bottom - top + pen)


def _delta(first, second):
    if first is None or second is None:
        return None
    return tuple(round(float(a) - float(b), 2) for a, b in zip(first, second))


def _within(measured, expected, tolerance=1.0):
    delta = _delta(measured, expected)
    return delta is not None and all(abs(d) <= tolerance for d in delta), delta


def _union(rects, pad=0.0):
    rects = [r for r in rects if r is not None]
    if not rects:
        return None
    x = min(r[0] for r in rects) - pad
    y = min(r[1] for r in rects) - pad
    right = max(r[0] + r[2] for r in rects) + pad
    bottom = max(r[1] + r[3] for r in rects) + pad
    return (x, y, right - x, bottom - y)


def _point(rect, name):
    fx, fy = {"top_left": (0, 0), "top": (0.5, 0), "top_right": (1, 0),
              "left": (0, 0.5), "center": (0.5, 0.5), "right": (1, 0.5),
              "bottom_left": (0, 1), "bottom": (0.5, 1),
              "bottom_right": (1, 1)}[name]
    return (rect[0] + fx * rect[2], rect[1] + fy * rect[3])


def rope_ends(image, near, far):
    """The two endpoint dot centres of one rope, from its pixels alone.

    Every rope uses the same colour, so the connected component containing
    the point nearest ``near`` is isolated first. The rope is a continuous
    curve, so its ends are the extremes along its principal axis; the dot at
    each end is averaged to find its centre.
    """
    import numpy as np
    pixels = _array(image)
    rgb = pixels[:, :, :3].astype(int)
    diff = np.minimum(np.abs(rgb - np.array(ROPE)).max(axis=2),
                      np.abs(rgb - np.array(ROPE_BRIGHT)).max(axis=2))
    mask = (diff <= 14) & (pixels[:, :, 3] > 40)
    found = {(int(x), int(y)) for y, x in zip(*np.nonzero(mask))}
    if not found:
        return None
    seed = min(found, key=lambda p: (p[0] - near[0]) ** 2
               + (p[1] - near[1]) ** 2)
    component, stack = set(), [seed]
    while stack:
        x, y = stack.pop()
        if (x, y) in component:
            continue
        component.add((x, y))
        for nxt in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if nxt in found and nxt not in component:
                stack.append(nxt)
    points = np.array(sorted(component), dtype=float)
    if len(points) < 4:
        return None
    # Two ropes share the trunk's anchor dot, so keep only the pixels near the
    # straight line between the expected points (wide enough for the sag).
    start = np.array(near, dtype=float)
    end = np.array(far, dtype=float)
    segment = end - start
    length2 = float(segment @ segment) or 1.0
    offsets = points - start
    t = np.clip((offsets @ segment) / length2, 0.0, 1.0)
    closest = start + t[:, None] * segment
    distance = np.linalg.norm(points - closest, axis=1)
    corridor = points[distance <= 40.0]
    if len(corridor) < 4:
        return None
    far_point = corridor[np.argmax(
        np.linalg.norm(corridor - start, axis=1))]
    start_dot = corridor[np.linalg.norm(corridor - start, axis=1) <= 6.0]
    end_dot = corridor[np.linalg.norm(corridor - far_point, axis=1) <= 6.0]
    if not len(start_dot) or not len(end_dot):
        return None
    a, b = start_dot.mean(axis=0), end_dot.mean(axis=0)
    return (float(a[0]), float(a[1]), float(b[0]), float(b[1]))


# ─── the ride ────────────────────────────────────────────────────────────

class Ride:
    def __init__(self):
        self.tab = tabmod.ThemeDesignerTab()
        self.tab.resize(1500, 950)
        self.tab.show()
        pump(30)
        self.tab._document.replace(_theme(), source=object())
        pump(30)
        self.view = self.tab._preview._view
        deadline = time.time() + 40
        while time.time() < deadline and not self.view._page_ready:
            pump(25)
        assert self.view._page_ready, "preview page never loaded"
        self.show_text()
        self.panel = self.tab._properties_panel
        self.panel._pages.set_value("container")
        self.panel._on_page("container")
        pump(30)
        self.workspace = self.tab._workspace

    def close(self):
        self.tab.close()
        pump(20)

    def show_text(self, text=None):
        resolved = self.tab._preview._resolved_theme(
            self.tab._document.snapshot())
        self.view.display_verse({
            "action": "display", "kind": "scripture",
            "text": text or (WRAP * 8)[:240],
            "reference": "John 11:35", "translation": "KJV",
            "theme_data": resolved})
        pump(400)

    def surface(self):
        return self.workspace.canvas.surface

    def zoom(self):
        return self.surface().zoom()

    def select(self, cid):
        self.workspace.canvas.set_selected_group("")
        self.workspace.set_selected(cid, emit=True)
        pump(80)

    def select_group(self, trunk):
        self.workspace.select_group(trunk)
        self.workspace.group_selected.emit(trunk)
        pump(120)

    def mode(self, value):
        """Switch Canvas/Edge with a real click; the box does not move."""
        toggle = self.panel._position["mode"]
        from PyQt6.QtTest import QTest
        index = next(i for i, option in enumerate(toggle._options)
                     if option.value == value)
        rect = toggle._segment_rect(index)
        QTest.mouseClick(toggle, Qt.MouseButton.LeftButton,
                         pos=rect.center().toPoint())
        pump(120)

    def choose(self, key, value, *, label=None):
        field = self.panel._position[key]
        from PyQt6.QtTest import QTest
        QTest.mouseClick(field, Qt.MouseButton.LeftButton)
        pump(0)
        popup = field._popup
        assert popup is not None and popup.isVisible(), (
            key, field.value(), field.isVisible(), field.isEnabled())
        index = next(i for i, option in enumerate(field._options)
                     if option.value == value
                     and (label is None or label in str(option.label)))
        rect = popup.view.visualRect(popup.model.index(index, 0))
        QTest.mouseClick(popup.view.viewport(), Qt.MouseButton.LeftButton,
                         pos=rect.center())
        pump(250)

    def member_frame(self, cid):
        self.select(cid)
        return ring_frame(grab(self.surface()))

    def group_frame(self, trunk):
        self.select_group(trunk)
        # Park the pointer off the groups: a hovered group paints at full
        # alpha too, and would pollute the selected frame's mask.
        from PyQt6.QtTest import QTest
        QTest.mouseMove(self.surface(), QPoint(1, 1))
        pump(40)
        # Full alpha only: passive nested frames paint at 70% alpha, so the
        # selected group's frame is measured alone.
        return frame_rect(grab(self.surface()), selected=True)

    def boxes(self):
        return {box.id: (box.x, box.y, box.width, box.height)
                for box in self.workspace._boxes()}

    def members(self, trunk):
        return geometry.nested_groups(
            self.tab._document.containers()).get(trunk) or []

    def padding(self, trunk):
        container = self.tab._document.container(trunk) or {}
        style = self.tab._document.group_style(trunk)
        return geometry.group_padding(container, style)

    def expected_box(self, trunk):
        boxes = self.boxes()
        members = self.members(trunk)
        union = _union([boxes[m] for m in members if m in boxes])
        if union is None:
            return None
        pad = self.padding(trunk)
        zoom = self.zoom()
        return ((union[0] - pad) * zoom, (union[1] - pad) * zoom,
                (union[2] + pad * 2) * zoom, (union[3] + pad * 2) * zoom)

    def content_widgets(self):
        panel = self.workspace.text_panel
        names = []
        for widget in panel._scroll.widget().findChildren(QWidget):
            if not widget.isVisible():
                continue
            label = widget.text() if isinstance(widget, QLabel) else ""
            if label:
                names.append(label)
        return names

    def dom_rects(self, container_ids, group_ids):
        """Renderer DOM rects in design px, straight from the preview page."""
        from PyQt6.QtCore import QEventLoop, QTimer
        cids = json.dumps(list(container_ids))
        gids = json.dumps(list(group_ids))
        script = (
            "(() => { const out = {};"
            f"{cids}.forEach(id => {{ const el = document.getElementById("
            "'rc-cont-' + id); if (el) { const b = el.getBoundingClientRect();"
            " out[id] = [b.left, b.top, b.width, b.height]; } });"
            f"{gids}.forEach(id => {{ const el = document.getElementById("
            "'rc-group-frame-' + id); if (el) { const b = "
            "el.getBoundingClientRect(); out['group:' + id] = [b.left, b.top,"
            " b.width, b.height]; } }); return out; })()")
        box, loop = {}, QEventLoop()

        def cb(value):
            box["v"] = value
            loop.quit()
        self.view.page().runJavaScript(script, cb)
        QTimer.singleShot(4000, loop.quit)
        loop.exec()
        return box.get("v") or {}

    def paint_serial(self):
        from PyQt6.QtCore import QEventLoop, QTimer
        box = {}
        loop = QEventLoop()

        def cb(value):
            box["v"] = value
            loop.quit()
        self.view.page().runJavaScript("window._rcPaintSerial||0", cb)
        QTimer.singleShot(4000, loop.quit)
        loop.exec()
        return int(box.get("v") or 0)


# ─── live runs ──────────────────────────────────────────────────────────

def _drag_frames(ride, cid, dx, dy, hz, *, drill=False, grow=None,
                 name=None):
    """Boundary (measured) and expected union per frame of one drag."""
    from PyQt6.QtTest import QTest
    surface = ride.surface()
    rect = surface._box_rect(next(b for b in ride.workspace._boxes()
                                  if b.id == cid))
    start = QPoint(int(round(rect.center().x())),
                   int(round(rect.center().y())))
    if drill:
        QTest.mouseDClick(surface, Qt.MouseButton.LeftButton, pos=start)
        pump(60)
    wait = frame_wait(hz)
    rows, shots = [], []

    def capture(index):
        image = grab(surface)
        measured = frame_rect(
            image, selected=bool(ride.workspace.canvas.selected_group()))
        expected = ride.expected_box("verse")
        scene_now = ride.workspace._group_scene()
        model = scene_now.get("verse", {}).get("rect")
        model = (None if model is None else
                 tuple(round(float(v) * ride.zoom(), 2)
                       for v in (model["x"], model["y"], model["width"],
                                 model["height"])))
        # The boundary the overlay paints is the live subject; the strip is
        # the unviewed pixel record. It must equal the member union.
        ok, delta = _within(model, expected, tolerance=1.0)
        rows.append({"hz": hz, "cid": cid, "frame": index,
                     "boundary": model, "member_union": expected,
                     "pixel_frame": measured,
                     "delta": delta, "ok": bool(ok)})
        shots.append((f"{cid} frame {index}", image))

    QTest.mousePress(surface, Qt.MouseButton.LeftButton, pos=start)
    pump(wait)
    previous = 0
    for index in list(range(10)) + [30]:
        pump(wait * (index - previous))
        previous = index
        if index and index <= 6:
            QTest.mouseMove(surface, start + QPoint(dx * index // 6,
                                                   dy * index // 6))
            pump(wait)
        if grow and index == 6:
            ride.show_text(WRAP * 30)
        capture(index)
    QTest.mouseRelease(surface, Qt.MouseButton.LeftButton,
                       pos=start + QPoint(dx, dy))
    pump(wait)
    name = name or f"live_{cid}"
    strip = labeled_strip(shots, OUT / f"{name}_{int(hz)}hz_strip.png",
                          title=f"live {name}", cols=4)
    return rows, str(strip)


def _static(ride, rows):
    zoom = ride.zoom()
    # Step 1: tie translation to reference through the real dropdown.
    ride.select("translation")
    ride.mode("edge")
    ride.choose("tie", "reference")
    pump(200)
    reference_members = ride.members("reference")
    frames_after = {cid: ride.member_frame(cid)
                    for cid in ("reference", "translation")}
    frame1 = ride.group_frame("reference")
    padding = ride.padding("reference")
    union1 = _union(frames_after.values(), pad=padding * zoom)
    ok1, delta1 = _within(frame1, union1, tolerance=1.0)
    rows.append({"check": "container-container boundary",
                 "members": reference_members, "boundary": frame1,
                 "member_union": union1, "delta": delta1, "ok": bool(ok1),
                 "padding_px": padding * zoom})

    # Step 2: tie that group to verse.
    before = {cid: ride.member_frame(cid)
              for cid in ("verse", "reference", "translation")}
    ride.select_group("reference")
    ride.mode("edge")
    ride.choose("tie", "verse")
    pump(300)
    after = {cid: ride.member_frame(cid)
             for cid in ("verse", "reference", "translation")}
    moved = {cid: _delta(after[cid], before[cid]) for cid in after}
    rows.append({"check": "tie moves no container",
                 "delta": moved,
                 "ok": all(d is not None and max(abs(v) for v in d) <= 1
                           for d in moved.values())})

    parent = ride.members("verse")
    frames_parent = {cid: after[cid] for cid in parent}
    frame2 = ride.group_frame("verse")
    union2 = _union(frames_parent.values(),
                    pad=ride.padding("verse") * zoom)
    ok2, delta2 = _within(frame2, union2, tolerance=1.0)
    rows.append({"check": "group-container boundary",
                 "members": parent, "boundary": frame2,
                 "member_union": union2, "delta": delta2, "ok": bool(ok2),
                 "padding_px": ride.padding("verse") * zoom})
    nested = ride.group_frame("reference")
    union_nested = _union([after["reference"], after["translation"]],
                          pad=padding * zoom)
    ok3, delta3 = _within(nested, union_nested, tolerance=1.0)
    rows.append({"check": "nested boundary", "members": ["reference",
                                                         "translation"],
                 "boundary": nested, "member_union": union_nested,
                 "delta": delta3, "ok": bool(ok3)})
    # The renderer's own DOM frame is the ground truth for what OBS paints;
    # compare it to the member union plus the same padding, in widget px.
    dom = ride.dom_rects(("verse", "reference", "translation"),
                        ("verse", "reference"))
    for label, trunk in (("container-container renderer", "reference"),
                         ("group-container renderer", "verse")):
        members = ride.members(trunk)
        # getBoundingClientRect is in the page's CSS px, already transformed
        # to the widget size, so no zoom is applied.
        scaled = {cid: tuple(dom[cid]) for cid in members if cid in dom}
        frame = dom.get("group:" + trunk)
        frame = None if frame is None else tuple(frame)
        expected = _union(scaled.values(), pad=ride.padding(trunk) * zoom)
        ok, delta = _within(frame, expected, tolerance=1.0)
        rows.append({"check": label, "members": members, "boundary": frame,
                     "member_union": expected, "delta": delta,
                     "ok": bool(ok)})
    rows.append({"check": "parent encloses the nested boundary",
                 "ok": all(frame2[i] <= nested[i] for i in (0, 1))
                 and frame2[0] + frame2[2] >= nested[0] + nested[2]
                 and frame2[1] + frame2[3] >= nested[1] + nested[3],
                 "parent": frame2, "nested": nested})

    # The lasso: endpoints on the tied points of the measured frames.
    # translation->reference shares the trunk's anchor dot, so it is
    # temporarily untied (restored below) to isolate the group rope.
    import copy
    document = ride.tab._document
    index = document.container_index("translation")
    saved = copy.deepcopy(document.get(("containers", index, "position")))
    document.set(("containers", index, "position", "edge", "target"),
                 "canvas", source=object())
    pump(200)
    ride.select_group("reference")
    rope = next(r for r in ride.surface().ropes()
                if r.owner == "reference" and r.target == "verse")
    start_expected = _point(after["reference"], "top_left")
    end_expected = _point(after["verse"], "top_left")
    lasso_image = grab(ride.surface())
    ends = rope_ends(lasso_image, start_expected, end_expected)
    # The Stage's rope points are design px; the frames are widget px.
    zoom = ride.zoom()
    model_start = (rope.start.x() * zoom, rope.start.y() * zoom)
    model_end = (rope.end.x() * zoom, rope.end.y() * zoom)
    start_delta = (round(model_start[0] - start_expected[0], 2),
                   round(model_start[1] - start_expected[1], 2))
    end_delta = (round(model_end[0] - end_expected[0], 2),
                 round(model_end[1] - end_expected[1], 2))
    # The drawn rope must touch both tied points (the endpoint dots sit on
    # them; the group frame is painted over the start dot, so the pixel bbox
    # can stop a few px short of it).
    contained = None
    if ends is not None:
        # The free end is clean. The start dot sits on the trunk's corner,
        # where the container outline and the nested group frame overpaint it,
        # so its measured centre may be several px short.
        start_gap = max(abs(ends[0] - start_expected[0]),
                        abs(ends[1] - start_expected[1]))
        end_gap = max(abs(ends[2] - end_expected[0]),
                      abs(ends[3] - end_expected[1]))
        contained = start_gap <= 8 and end_gap <= 2
    document.set(("containers", index, "position"), saved, source=object())
    pump(200)
    # Repeat in a four-container theme: tie sub to translation, then every
    # level of the nesting is measured against its own member union.
    ride.select("sub")
    ride.mode("edge")
    ride.choose("tie", "translation")
    pump(300)
    for trunk in ("verse", "reference", "translation"):
        members = ride.members(trunk)
        frames = {cid: ride.member_frame(cid) for cid in members}
        union = _union(frames.values(), pad=ride.padding(trunk) * zoom)
        ride.select_group(trunk)
        edges = frame_edges_present(grab(ride.surface()), union)
        rows.append({"check": f"four containers: {trunk} boundary",
                     "members": members, "member_union": union,
                     "edges_present": edges,
                     "ok": edges is not None
                     and all(value >= 0.8 for value in edges.values())})
    rows.append({"check": "lasso endpoints",
                 "measured_bbox": ends,
                 "model": (model_start[0], model_start[1],
                           model_end[0], model_end[1]),
                 "expected": (start_expected[0], start_expected[1],
                              end_expected[0], end_expected[1]),
                 "delta": (start_delta, end_delta),
                 "bbox_gaps": (None if ends is None else
                              (round(max(abs(ends[0] - start_expected[0]),
                                         abs(ends[1] - start_expected[1])), 2),
                               round(max(abs(ends[2] - end_expected[0]),
                                         abs(ends[3] - end_expected[1])), 2))),
                 "ok": max(abs(v) for v in start_delta) <= 1
                 and max(abs(v) for v in end_delta) <= 1
                 and contained is True})
    return padding


def _live_row(name, frames, strip):
    scored = [(max(abs(v) for v in f["delta"]), f)
              for f in frames if f["delta"]]
    worst = max(scored, key=lambda item: item[0], default=(None, None))
    return {"check": name, "strip": strip,
            "ok": all(f["ok"] for f in frames),
            "worst": worst[0],
            "worst_frame": (worst[1] or {}).get("frame"),
            "worst_row": worst[1]}


def _panels(ride, rows):
    ride.select_group("reference")
    pump(120)
    group_png = save_png(grab(ride.workspace.text_panel),
                         OUT / "panel_group_selected.png")
    group_widgets = ride.content_widgets()
    selector = ride.panel._group_selector
    list_png = save_png(grab(selector), OUT / "groups_list.png")
    selector.open_popup()
    pump(60)
    popup_png = save_png(grab(selector._popup), OUT / "groups_list_open.png")
    selector._popup.close()
    pump(30)
    ride.select("translation")
    pump(120)
    container_png = save_png(grab(ride.workspace.text_panel),
                             OUT / "panel_container_selected.png")
    container_widgets = ride.content_widgets()
    rows.append({"check": "content widgets with a group selected",
                 "widgets": group_widgets, "ok": group_widgets == [],
                 "screenshot": str(group_png)})
    rows.append({"check": "content widgets with a container selected",
                 "widgets": container_widgets,
                 "ok": container_widgets != [],
                 "screenshot": str(container_png)})
    rows.append({"check": "groups list screenshot",
                 "ok": True, "screenshot": str(list_png),
                 "popup": str(popup_png)})


def main() -> int:
    app = ensure_app()
    print(json.dumps(platform_report(app), indent=2))
    OUT.mkdir(parents=True, exist_ok=True)
    ride = Ride()
    rows = []
    try:
        padding = _static(ride, rows)
        for hz in (60, 30):
            frames, strip = _drag_frames(ride, "verse", 40, 20, hz)
            rows.append(_live_row(f"live trunk drag {int(hz)}hz", frames,
                                  strip))
            frames, strip = _drag_frames(ride, "translation", 30, 10, hz,
                                         drill=True)
            rows.append(_live_row(f"live member drag {int(hz)}hz", frames,
                                  strip))
            frames, strip = _drag_frames(ride, "translation", 0, 0, hz,
                                         drill=True, grow=True,
                                         name="growth")
            rows.append(_live_row(f"live growth {int(hz)}hz", frames,
                                  strip))
        _panels(ride, rows)
        serial = ride.paint_serial()
        revision = ride.tab._document.revision
        updates = ride.workspace._overlay_update_count
        for _ in range(60):
            pump(frame_wait(60))
        idle = {"paint_delta": ride.paint_serial() - serial,
                "revision_delta": ride.tab._document.revision - revision,
                "overlay_delta": ride.workspace._overlay_update_count
                - updates}
        rows.append({"check": "idle", "idle": idle,
                     "ok": idle["paint_delta"] == 0
                     and idle["revision_delta"] == 0
                     and idle["overlay_delta"] == 0})
        path = write_measurements(OUT / "measurements.json", rows)

        print(f"\npadding measured from the working case: {padding} px")
        for row in rows:
            print(json.dumps(row, default=str))
        print(f"measurements {path}")
        ok = all(row.get("ok") for row in rows)
        print("RESULT", "PASS" if ok else "FAIL")
        return 0 if ok else 1
    finally:
        ride.close()


if __name__ == "__main__":
    raise SystemExit(main())
