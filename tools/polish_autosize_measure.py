#!/usr/bin/env python3
"""Phase 3/7 measurements for the autosize polish run.

Subcommands run one at a time to stay inside the memory budget:
  chrome   60 synchronous edits on real display.js, work counts
  cdp      same edits under CDP CPU throttling at 4x and 6x
  qt       shown Theme Designer, 60 edits, idle frames, RSS, determinism

No behavior is changed by this tool.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import statistics
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.test_theme_v2_animation_runtime import _build_page  # noqa: E402
from tests.harness.webengine import run_chrome, chrome_session  # noqa: E402

WRAP = "lorem ipsum dolor sit amet consectetur "


def _text(n: int) -> str:
    return (WRAP * ((n // len(WRAP)) + 1))[:n]


def _theme(*, ca=True, ta=True):
    c = {"id": "c1", "label": "c1", "type": "verse", "visible": True, "layer": 1,
         "position": {"mode": "canvas", "anchor": "top_left",
                      "canvas": {"x": 0, "y": 0}},
         "width": 600, "height": 150, "max_width": 600, "max_height": 300,
         "autosize": ca,
         "blocks": {"text": {"size": "60px", "min_size": "20px",
                             "autosize": ta, "font_family": "sans-serif",
                             "line_height": 1.2, "color": "#111111"},
                    "body": {}}}
    c2 = {"id": "c2", "label": "c2", "type": "reference", "visible": True,
          "layer": 0, "position": {"mode": "canvas", "anchor": "bottom_left",
          "canvas": {"x": 0, "y": 0}},
          "width": 300, "height": 60, "blocks": {"reference": {"size": "20px"}}}
    return {"schema_version": 2, "name": "measure", "kind": "scripture",
            "canvas": {"width": 800, "height": 600}, "groups": {},
            "containers": [c, c2]}


CHROME_DRIVER = r"""
window.__errs = [];
window.addEventListener("error", function (e) { window.__errs.push(String(e.message)); });
window.__RC_PREVIEW = true;
window.__run = async function () {
  const times = [], fits = [], paints = [];
  const edit = JSON.parse(JSON.stringify(window.__measure_theme));
  for (let i = 0; i < 61; i++) {
    edit.containers[0].blocks.text.size = (40 + (i % 51)) + "px";
    applyTheme(edit);
    window._rcFitSearchCount = 0;
    const s0 = window._rcPaintSerial || 0;
    const t0 = performance.now();
    handlePayload({action: "display", theme_data: edit, kind: "scripture",
                   text: window.__measure_text, reference: "John 11:35",
                   translation: ""}, true);
    const el = document.getElementById("rc-cont-c1");
    if (el) el.clientHeight;
    times.push(performance.now() - t0);
    fits.push(window._rcFitSearchCount || 0);
    paints.push((window._rcPaintSerial || 0) - s0);
    await new Promise(function (r) { setTimeout(r, 16); });
  }
  const tag = document.createElement("script"); tag.type = "text/plain";
  tag.setAttribute("data-rc", "log");
  tag.textContent = JSON.stringify({times: times, fits: fits,
                                    paints: paints, errs: window.__errs});
  document.body.appendChild(tag);
};
"""


def _configs():
    return [
        ("text-on-container-on", dict(ca=True, ta=True)),
        ("text-on-container-off", dict(ca=False, ta=True)),
        ("text-off-container-on", dict(ca=True, ta=False)),
        ("text-off-container-off", dict(ca=False, ta=False)),
    ]


def _stats(times):
    ordered = sorted(times[1:])
    return (times[0],
            statistics.median(ordered),
            ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))])


def cmd_chrome():
    print("CHROME 60 nominal-size edits, real display.js, offscreen harness")
    print("config\tfirst_ms\tmedian_ms\tp95_ms\tfit_total\tpaint_total")
    for name, kw in _configs():
        th = _theme(**kw)
        driver = (CHROME_DRIVER
                  + "\nwindow.__measure_theme = " + json.dumps(th) + ";\n"
                  + "window.__measure_text = " + json.dumps(_text(400)) + ";\n")
        page = _build_page(str(ROOT / "display/display.js"), theme=th,
                           driver=driver)
        tmp = Path(tempfile.mkdtemp(prefix="measure-chrome-"))
        try:
            out = run_chrome(page, window_size=(800, 743), budget_ms=20000,
                             timeout=180, dump=True,
                             extra_args=["--window-size=800,743", "--dump-dom"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>',
                           out, re.S)
        assert found, f"no log for {name}"
        data = json.loads(found[-1])
        assert data["errs"] == [], data["errs"]
        first, median, p95 = _stats(data["times"])
        print(f"{name}\t{first:.2f}\t{median:.2f}\t{p95:.2f}\t"
              f"{sum(data['fits'])}\t{sum(data['paints'])}")


CDP_DRIVER = r"""
window.__errs = [];
window.addEventListener("error", function (e) { window.__errs.push(String(e.message)); });
window.__RC_PREVIEW = true;
window.__cdpRun = async function () {
  const times = [], fits = [], paints = [];
  const edit = JSON.parse(JSON.stringify(window.__measure_theme));
  for (let i = 0; i < 61; i++) {
    edit.containers[0].blocks.text.size = (40 + (i % 51)) + "px";
    applyTheme(edit);
    window._rcFitSearchCount = 0;
    const s0 = window._rcPaintSerial || 0;
    const t0 = performance.now();
    handlePayload({action: "display", theme_data: edit, kind: "scripture",
                   text: window.__measure_text, reference: "John 11:35",
                   translation: ""}, true);
    const el = document.getElementById("rc-cont-c1");
    if (el) el.clientHeight;
    times.push(performance.now() - t0);
    fits.push(window._rcFitSearchCount || 0);
    paints.push((window._rcPaintSerial || 0) - s0);
    await new Promise(function (r) { setTimeout(r, 16); });
  }
  return JSON.stringify({times: times, fits: fits, paints: paints,
                         errs: window.__errs});
};
"""


def cmd_cdp():
    """CDP CPU throttling at 4x and 6x via Chrome DevTools Protocol."""
    import urllib.request
    from websockets.sync.client import connect

    th = _theme(ca=True, ta=True)
    script = ("window.__measure_theme = " + json.dumps(th) + ";\n"
              + "window.__measure_text = " + json.dumps(_text(400)) + ";\n"
              + CDP_DRIVER
              + "\nreturn await window.__cdpRun();")
    script = "(async function () {\n" + script + "\n})()"

    page = _build_page(str(ROOT / "display/display.js"), theme=th, driver="")
    print("CDP CPU throttling, 60 edits, text autosize on + container autosize on")
    print("NOTE: CDP rate is an approximation of a 1.2 GHz target, not a measurement.")
    for rate in (4, 6):
        proc, tmp, close = chrome_session(window_size=(800, 743))
        try:
            port_file = tmp / "profile" / "DevToolsActivePort"
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline and not port_file.exists():
                time.sleep(0.05)
            assert port_file.exists(), "DevToolsActivePort never appeared"
            port = port_file.read_text().splitlines()[0]
            targets = json.load(urllib.request.urlopen(
                f"http://127.0.0.1:{port}/json", timeout=5))
            page_target = next(t for t in targets if t["type"] == "page")
            with connect(page_target["webSocketDebuggerUrl"],
                         open_timeout=10, close_timeout=2) as ws:
                counter = [0]

                def send(method, params=None):
                    counter[0] += 1
                    mid = counter[0]
                    ws.send(json.dumps({"id": mid, "method": method,
                                        "params": params or {}}))
                    while True:
                        msg = json.loads(ws.recv(timeout=180))
                        if msg.get("id") == mid:
                            if "error" in msg:
                                raise RuntimeError(msg["error"])
                            return msg.get("result", {})

                send("Page.enable")
                send("Runtime.enable")
                page_url = tmp / "measure.html"
                page_url.write_text(page, encoding="utf-8")
                send("Page.navigate", {"url": page_url.as_uri()})
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline:
                    r = send("Runtime.evaluate", {
                        "expression": "document.readyState",
                        "returnByValue": True})
                    if r.get("result", {}).get("value") == "complete":
                        break
                    time.sleep(0.1)
                send("Emulation.setCPUThrottlingRate", {"rate": rate})
                result = send("Runtime.evaluate", {
                    "expression": script, "awaitPromise": True,
                    "returnByValue": True})
                value = result["result"].get("value")
                assert value, f"no CDP result at rate {rate}: {result}"
                data = json.loads(value)
                assert data["errs"] == [], data["errs"]
                first, median, p95 = _stats(data["times"])
                print(f"rate={rate}x\tfirst_ms={first:.2f}\t"
                      f"median_ms={median:.2f}\tp95_ms={p95:.2f}\t"
                      f"fit_total={sum(data['fits'])}\t"
                      f"paint_total={sum(data['paints'])}")
        finally:
            close()


def cmd_qt():
    import resource
    from PyQt6.QtCore import QObject, Qt, QTimer
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication, QWidget

    app = QApplication.instance() or QApplication(sys.argv)
    from tools.frame_capture import Ride, pump

    def rss():
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

    r = Ride(_theme(ca=True, ta=True))
    r.panel._pages.set_value("text")
    r.panel._on_page("text")
    pump(20)
    before_rss = rss()
    text = _text(400)
    r.show(text)
    widget = r.widget("containers", 0, "blocks", "text", "size")
    assert widget is not None, "no size widget"

    def paint_serial():
        return r.js("window._rcPaintSerial||0") or 0

    def fit_count():
        return r.js("window._rcFitSearchCount||0") or 0

    model_ms, frame_ms, dom_ms, overlay_ms = [], [], [], []
    last_snap, last_overlay = None, None
    for i in range(60):
        v = 40 + (i % 51)
        t0 = time.perf_counter()
        widget.set_value(v, emit=True)
        pump()
        model_ms.append((time.perf_counter() - t0) * 1000)
        QTest.qWait(16)
        frame_ms.append((time.perf_counter() - t0) * 1000)
        last_snap = r.snap()
        dom_ms.append((time.perf_counter() - t0) * 1000)
        last_overlay = r.overlay()
        overlay_ms.append((time.perf_counter() - t0) * 1000)

    def show_ms(label, values):
        first, median, p95 = _stats(values)
        print(f"QT {label}: first={first:.2f} ms, median={median:.2f} ms, "
              f"p95={p95:.2f} ms")

    show_ms("input to model", model_ms)
    show_ms("input to one 60 Hz frame", frame_ms)
    show_ms("input to DOM read", dom_ms)
    show_ms("input to overlay match", overlay_ms)
    print(f"QT overlay agreement: dom_h={last_snap.get('h')} "
          f"overlay_h={last_overlay.get('height') if last_overlay else None} "
          f"font={last_snap.get('font')}")

    serial0, fit0 = paint_serial(), fit_count()
    for _ in range(60):
        pump(16)
    print(f"QT idle 60 frames: paint_delta={paint_serial()-serial0} "
          f"fit_delta={fit_count()-fit0}")

    widgets = len(r.tab.findChildren(QWidget))
    objects = len(r.tab.findChildren(QObject))
    children = len(r.view.findChildren(QObject))
    print(f"QT live objects: widgets={widgets} qobjects={objects} "
          f"webengine_children={children}")

    # RSS over 200 edits, measured from a clean point after the 60-edit loop.
    rss_start = rss()
    for _ in range(200):
        widget.set_value(40 + (_ % 51), emit=True)
        pump()
    rss_after = rss()
    print(f"QT RSS 200 edits: before={rss_start} KiB after={rss_after} KiB "
          f"delta={rss_after-rss_start} KiB")
    print(f"QT RSS at start of run={before_rss} KiB")

    # Determinism: state only, no serials and no JS round-trip counters.
    results = []
    for _ in range(50):
        widget.set_value(60, emit=True)
        pump(30)
        s = r.snap()
        results.append((r.stored(), s.get("h"), s.get("font")))
    print("QT determinism 50 identical:", len(set(results)) == 1,
          "distinct:", len(set(results)))
    varied = []
    for _ in range(50):
        widget.set_value(60, emit=True)
        QTest.qWait(_ % 31)
        pump()
        s = r.snap()
        varied.append((r.stored(), s.get("h"), s.get("font")))
    print("QT determinism 50 varied 0-30ms:", len(set(varied)) == 1,
          "distinct:", len(set(varied)))
    r.close()


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "chrome"
    {"chrome": cmd_chrome, "cdp": cmd_cdp, "qt": cmd_qt}[cmd]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
