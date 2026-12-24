"""Pixel proof that a displayed slide is a hard cut unless the theme moves it.

Drives the real page in headless Chrome over the DevTools protocol and captures
viewport screenshots on demand, so a change can be followed frame by frame. A
theme with no animation must paint the change once and then produce identical
frames; one real animation must produce frames that differ. The same capture
proves a live parameter edit is final on the next painted frame.
"""
from __future__ import annotations

import base64
import copy
import io
import json
import shutil
import time
import urllib.request

import pytest
from PIL import Image, ImageChops

from tests.test_a0_no_motion_dom import MOVING_THEME, NO_KEYS_THEME
from tests.harness.display_page import _build_page

CHROME = shutil.which("google-chrome-stable") or shutil.which("google-chrome")

DRIVER = r"""
window.__payload = function (p) {
  handlePayload({action: "display", kind: "scripture",
                 content_types: window.__contentTypes,
                 theme_data: window.__theme, ...p});
};
// A test backdrop: the OBS page is transparent and its text is white, so a
// white screenshot would hide every change.
document.documentElement.style.background = "#000000";
document.body.style.background = "#000000";
window.__run = function () {};
"""


class Page:
    """One CDP page: evaluate, wait, screenshot."""

    def __init__(self, websocket):
        self.ws = websocket
        self._id = 0

    def send(self, method, params=None):
        self._id += 1
        mid = self._id
        self.ws.send(json.dumps({"id": mid, "method": method,
                                "params": params or {}}))
        while True:
            message = json.loads(self.ws.recv(timeout=180))
            if message.get("id") == mid:
                if "error" in message:
                    raise RuntimeError(message["error"])
                return message.get("result", {})

    def eval(self, expression):
        result = self.send("Runtime.evaluate", {
            "expression": expression, "returnByValue": True})
        return result.get("result", {}).get("value")

    def wait(self, seconds):
        time.sleep(seconds)

    def shot(self) -> Image.Image:
        data = self.send("Page.captureScreenshot", {"format": "png"})["data"]
        return Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")

    def animations(self) -> int:
        return int(self.eval("document.getAnimations().length") or 0)


class Session:
    def __init__(self, page_html, tmp_path):
        self.page_html = page_html
        self.tmp_path = tmp_path

    def __enter__(self):
        from tests.harness.webengine import chrome_session
        from websockets.sync.client import connect
        self._proc, self._tmp, self._close = chrome_session(
            window_size=(960, 540))
        port_file = self._tmp / "profile" / "DevToolsActivePort"
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and not port_file.exists():
            time.sleep(0.05)
        assert port_file.exists(), "DevToolsActivePort never appeared"
        port = port_file.read_text().splitlines()[0]
        targets = json.load(urllib.request.urlopen(
            f"http://127.0.0.1:{port}/json", timeout=5))
        target = next(t for t in targets if t["type"] == "page")
        self._connect = connect(target["webSocketDebuggerUrl"],
                                open_timeout=10, close_timeout=2)
        self.ws = self._connect.__enter__()
        self.page = Page(self.ws)
        self.page.send("Page.enable")
        self.page.send("Runtime.enable")
        path = self.tmp_path / "page.html"
        path.write_text(self.page_html, encoding="utf-8")
        self.page.send("Page.navigate", {"url": path.as_uri()})
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if self.page.eval("document.readyState") == "complete":
                break
            time.sleep(0.1)
        self.page.wait(0.4)
        return self.page

    def __exit__(self, *exc):
        try:
            self._connect.__exit__(*exc)
        finally:
            self._close()


def _page_html(theme, renderer="display/display.js"):
    from core import content_types

    prefix = ("window.__contentTypes = "
              + json.dumps(content_types.renderer_registry()) + ";\n")
    return _build_page(renderer, theme=copy.deepcopy(theme),
                       driver=prefix + DRIVER)


def _diff(a, b) -> int:
    """How many pixels changed between two frames."""
    box = ImageChops.difference(a, b)
    if box.getbbox() is None:
        return 0
    count = 0
    for r, g, b in box.getdata():
        if r or g or b:
            count += 1
    return count


def _first_change(base, frames):
    for index, frame in enumerate(frames):
        if _diff(base, frame) > 0:
            return index
    return None


def _assert_hard_cut(base, frames, what):
    first = _first_change(base, frames)
    assert first is not None, f"{what} never painted"
    settled = frames[first]
    for index in range(first + 1, len(frames)):
        assert _diff(settled, frames[index]) == 0, (
            f"{what}: frame {index} still differs from frame {first}")


@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium available")
def test_a_slide_change_is_one_frame_and_then_still(tmp_path):
    with Session(_page_html(NO_KEYS_THEME), tmp_path) as page:
        page.eval('__payload({text: "Jesus wept.", reference: "John 11:35",'
                  ' translation: "KJV"})')
        page.wait(0.3)
        assert page.animations() == 0
        before = page.shot()
        page.eval('__payload({text: "The Lord is my shepherd.",'
                  ' reference: "Psalm 23:1", translation: "KJV"})')
        frames = [page.shot() for _ in range(20)]
        assert page.animations() == 0
        _assert_hard_cut(before, frames, "slide change")


@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium available")
def test_a_parameter_edit_is_final_on_the_next_frame(tmp_path):
    with Session(_page_html(NO_KEYS_THEME), tmp_path) as page:
        page.eval('__payload({text: "Jesus wept.", reference: "John 11:35",'
                  ' translation: "KJV"})')
        page.wait(0.3)
        before = page.shot()
        page.eval('window.__theme.containers[0].blocks.text.size = 96;'
                  ' scheduleThemeApply(window.__theme);')
        frames = [page.shot() for _ in range(20)]
        assert page.animations() == 0
        _assert_hard_cut(before, frames, "font-size edit")


@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium available")
def test_the_same_capture_detects_a_real_fade(tmp_path):
    """Sanity: a 500 ms entry fade must produce frames that differ."""
    with Session(_page_html(MOVING_THEME), tmp_path) as page:
        page.eval('__payload({text: "Jesus wept.", reference: "John 11:35",'
                  ' translation: "KJV"})')
        assert page.animations() >= 1
        frames = [page.shot() for _ in range(12)]
        diffs = [_diff(frames[i], frames[i + 1]) for i in range(len(frames) - 1)]
        assert sum(1 for value in diffs if value > 0) >= 2, diffs
