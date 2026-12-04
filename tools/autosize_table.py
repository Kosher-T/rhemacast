#!/usr/bin/env python3
"""S4a0 Item1/2: print CURRENT (shrink-only) renderer baseline table.

Reuses tests.test_theme_v2_animation_runtime._build_page. Headless Chrome
google-chrome-stable --headless=new --no-sandbox. No renderer edits.
"""
from __future__ import annotations
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.test_theme_v2_animation_runtime import _build_page  # noqa: E402

CHROME = shutil.which("google-chrome-stable") or shutil.which("google-chrome")
LENGTHS = [5, 10, 20, 40, 60, 100, 150, 200, 300, 400]
HOST = (800, 600)

DRIVER = r"""
window.__errs = [];
window.__RC_PREVIEW = true;
window.__run = async function () {
  const out = [];
  const lengths = __LENGTHS__;
  for (let i = 0; i < lengths.length; i++) {
    const L = lengths[i];
    const text = new Array(L + 1).join("x");
    const theme = {
      kind: "scripture",
      canvas: { width: 800, height: 600, background: "transparent" },
      groups: {},
      containers: [{
        id: "c1", label: "c1", type: "verse", visible: true, layer: 0,
        position: { mode: "canvas", anchor: "top_left", canvas: { x: 0, y: 0 } },
        width: 600, height: 300, autosize: true,
        blocks: { text: { size: "60px", min_size: "20px", autosize: true,
                          font_family: "sans-serif" }, body: {} }
      }]
    };
    applyTheme(theme);
    handlePayload({ action: "display", theme_data: theme, text: text,
                    reference: "", translation: "" });
    await new Promise(function (r) { setTimeout(r, 60); });
    const el = document.getElementById("rc-cont-c1");
    const ids = Array.prototype.slice.call(document.querySelectorAll("[id^=rc-cont]")).map(function(n){return n.id;});
    window.__dbg = (window.__dbg||[]).concat({L:L, ids: ids.slice(0,4), hasEl:!!el, body: document.body ? document.body.innerHTML.length : -1, stage: !!document.getElementById("stage")});
    const h1 = el ? el.querySelector(".verse-text") : null;
    const cs = h1 ? getComputedStyle(h1) : null;
    const fontPx = cs ? parseFloat(cs.fontSize) : null;
    const rect = el ? el.getBoundingClientRect() : { height: null };
    const pad = el ? (parseFloat(getComputedStyle(el).paddingTop) || 0) +
                     (parseFloat(getComputedStyle(el).paddingBottom) || 0) : 0;
    const need = h1 ? h1.offsetHeight : 0;
    const overflow = (need + pad) > (rect.height + 0.5);
    out.push({ length: L, font_px: fontPx,
               container_height_px: rect.height, overflow: overflow });
  }
  const pre = document.createElement("script");
  pre.setAttribute("data-rc", "log");
  pre.textContent = JSON.stringify({ errs: window.__errs, rows: out, dbg: window.__dbg });
  document.body.appendChild(pre);
};
""".replace("__LENGTHS__", json.dumps(LENGTHS))


def main() -> int:
    if not CHROME:
        print("NOT DONE: no google-chrome-stable/google-chrome on PATH")
        return 2
    base = {"kind": "scripture", "canvas": {"width": 800, "height": 600},
            "groups": {}, "containers": []}
    tmp = Path(tempfile.mkdtemp(prefix="s4a0-"))
    page = tmp / "page.html"
    page.write_text(_build_page(str(ROOT / "display" / "display.js"),
                                theme=base, driver=DRIVER))
    cmd = [CHROME, "--headless=new", "--disable-gpu", "--no-sandbox",
           f"--window-size={HOST[0]},{HOST[1] + 143}",
           f"--user-data-dir={tmp / 'profile'}", "--no-first-run",
           "--virtual-time-budget=12000", "--dump-dom", page.as_uri()]
    print("COMMAND", " ".join(cmd))
    try:
        out = subprocess.run(cmd, capture_output=True, text=True,
                             timeout=180).stdout
    except Exception as exc:
        print(f"NOT DONE: chrome run failed: {exc!r}")
        shutil.rmtree(tmp, ignore_errors=True)
        return 3
    found = re.findall(r'<script[^>]*data-rc="log"[^>]*>(.*?)</script>', out, re.S)
    shutil.rmtree(tmp, ignore_errors=True)
    if not found:
        print("NOT DONE: renderer produced no log; out=" + out[:400])
        return 4
    data = json.loads(found[-1])
    print("errs", data.get("errs")); print("dbg", data.get("dbg"))
    print("length\tfont_px\tcontainer_height_px\toverflow")
    for r in data["rows"]:
        print(f"{r['length']}\t{r['font_px']}\t{r['container_height_px']}\t{'yes' if r['overflow'] else 'no'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
