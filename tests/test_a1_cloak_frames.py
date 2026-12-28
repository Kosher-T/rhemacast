"""A1: cloak blanks the real display surface and keeps it blank.

Real frames over CDP on the shipped renderer: after the cloak the next
captured frame is the blank frame, every sampled frame while cloaked is
identical to it (even if a display payload bypasses the tab gate), decloak
shows the current payload settled, and an exit ends fully blank with no
residue before In brings the content back.
"""
from __future__ import annotations

import copy
import shutil

import pytest

from tests.test_a0_no_motion_dom import NO_KEYS_THEME
from tests.test_a0_no_motion_pixels import Session, _diff, _page_html

CHROME = shutil.which("google-chrome-stable") or shutil.which("google-chrome")

ANIM_THEME = copy.deepcopy(NO_KEYS_THEME)
ANIM_THEME["containers"][0]["blocks"]["text"]["animation"] = {
    "entry": "fade_in", "out": "fade_out"}
ANIM_THEME["animations"] = {
    "fade_in": {"type": "fade_in", "duration_ms": 300, "easing": "linear",
                "keyframes": [{"at": 0, "opacity": 0},
                              {"at": 100, "opacity": "base"}]},
    "fade_out": {"type": "fade_out", "duration_ms": 300, "easing": "linear",
                 "keyframes": [{"at": 0, "opacity": "base"},
                               {"at": 100, "opacity": 0}]},
}


def _frames(page, count=10, wait=0.016):
    frames = []
    for _ in range(count):
        page.wait(wait)
        frames.append(page.shot())
    return frames


def _all_equal(reference, frames):
    return [_diff(reference, frame) for frame in frames]


@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium available")
def test_cloak_blanks_and_never_shows_content(tmp_path):
    with Session(_page_html(NO_KEYS_THEME), tmp_path) as page:
        page.eval('__payload({text: "Jesus wept.", reference: "John 11:35",'
                  ' translation: "KJV"})')
        page.wait(0.2)
        content = page.shot()
        page.eval('handlePayload({action: "cloak"})')
        page.wait(0.05)
        blank = page.shot()
        assert _diff(content, blank) > 0, "the cloak painted nothing"
        assert _all_equal(blank, _frames(page)) == [0] * 10, (
            "a frame while cloaked is not blank")
        # Even a payload that bypasses the tab gate must not show.
        page.eval('__payload({text: "Behind the blanket.", reference: "X 1:1",'
                  ' translation: "KJV"})')
        assert _all_equal(blank, _frames(page, 5)) == [0] * 5, (
            "a push under the cloak reached the screen")
        page.eval('handlePayload({action: "uncloak", reveal: true})')
        page.wait(0.1)
        revealed = page.shot()
        assert _diff(blank, revealed) > 0
        assert _diff(revealed, content) > 0, "uncloak must show the newest"


@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium available")
def test_exit_ends_blank_and_in_returns(tmp_path):
    with Session(_page_html(ANIM_THEME), tmp_path) as page:
        page.eval('__payload({text: "Jesus wept.", reference: "John 11:35",'
                  ' translation: "KJV"})')
        page.wait(0.6)
        content = page.shot()
        page.eval('handlePayload({action: "out"})')
        page.wait(0.6)  # past the 300 ms exit
        blank = page.shot()
        assert _diff(content, blank) > 0, "the exit painted nothing"
        # No residue: the screen stays blank, frame after frame.
        assert _all_equal(blank, _frames(page, 5)) == [0] * 5
        page.eval('handlePayload({action: "in"})')
        page.wait(0.6)
        back = page.shot()
        assert _diff(blank, back) > 0, "In did not bring the content back"


@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium available")
def test_cloak_during_entry_blanks_at_once(tmp_path):
    with Session(_page_html(ANIM_THEME), tmp_path) as page:
        page.eval('__payload({text: "Jesus wept.", reference: "John 11:35",'
                  ' translation: "KJV"})')
        page.wait(0.05)  # mid entry
        page.eval('handlePayload({action: "cloak"})')
        page.wait(0.05)
        blank = page.shot()
        assert _all_equal(blank, _frames(page, 5)) == [0] * 5, (
            "the entry kept painting behind the cloak")


@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium available")
def test_a_push_after_decloak_to_blank_shows_content(tmp_path):
    """Cloak, Out behind it, decloak to blank, then override with a push.

    The button flips to In in the tab, so the screen must show the payload:
    the blank is a state, not a one-way trip.
    """
    with Session(_page_html(ANIM_THEME), tmp_path) as page:
        page.eval('__payload({text: "Jesus wept.", reference: "John 11:35",'
                  ' translation: "KJV"})')
        page.wait(0.6)
        page.eval('handlePayload({action: "cloak"})')
        page.wait(0.05)
        blank = page.shot()
        # Out behind the cloak: the tab accepts it and sends nothing.
        page.eval('handlePayload({action: "uncloak", reveal: false})')
        page.wait(0.05)
        page.eval('__payload({text: "The Lord is my shepherd.",'
                  ' reference: "Psalm 23:1", translation: "KJV"})')
        page.wait(0.6)
        after = page.shot()
        assert _diff(blank, after) > 0, "the push after decloak stayed blank"


@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium available")
def test_in_after_decloak_to_blank_replays_entry(tmp_path):
    with Session(_page_html(ANIM_THEME), tmp_path) as page:
        page.eval('__payload({text: "Jesus wept.", reference: "John 11:35",'
                  ' translation: "KJV"})')
        page.wait(0.6)
        page.eval('handlePayload({action: "cloak"})')
        page.wait(0.05)
        page.eval('handlePayload({action: "uncloak", reveal: false})')
        page.wait(0.05)
        blank = page.shot()
        page.eval('handlePayload({action: "in"})')
        page.wait(0.6)
        back = page.shot()
        assert _diff(blank, back) > 0, "In after decloak to blank did nothing"


# ─── AN13: A1 guarantees under slide-wide animation scope ──────────────────

SLIDE_ANIM_THEME = copy.deepcopy(ANIM_THEME)
SLIDE_ANIM_THEME["schema_version"] = 3
SLIDE_ANIM_THEME["animation_scope"] = "slide"
SLIDE_ANIM_THEME["containers"][0]["blocks"]["text"].pop("animation", None)
SLIDE_ANIM_THEME["slide_animation"] = {
    "entry": {"type": "fade_in", "duration_ms": 300, "easing": "linear"},
    "out": {"type": "fade_out", "duration_ms": 300, "easing": "linear"},
}


@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium available")
def test_cloak_during_slide_entry_blanks_at_once(tmp_path):
    with Session(_page_html(SLIDE_ANIM_THEME), tmp_path) as page:
        page.eval('__payload({text: "Jesus wept.", reference: "John 11:35",'
                  ' translation: "KJV"})')
        page.wait(0.05)  # mid slide entry
        page.eval('handlePayload({action: "cloak"})')
        page.wait(0.05)
        blank = page.shot()
        assert _all_equal(blank, _frames(page, 5)) == [0] * 5, (
            "the slide entry kept painting behind the cloak")


@pytest.mark.skipif(CHROME is None, reason="no Chrome/Chromium available")
def test_slide_exit_ends_blank_and_in_returns(tmp_path):
    with Session(_page_html(SLIDE_ANIM_THEME), tmp_path) as page:
        page.eval('__payload({text: "Jesus wept.", reference: "John 11:35",'
                  ' translation: "KJV"})')
        page.wait(0.6)
        content = page.shot()
        page.eval('handlePayload({action: "out"})')
        page.wait(0.6)
        blank = page.shot()
        assert _diff(content, blank) > 0, "the slide exit painted nothing"
        assert _all_equal(blank, _frames(page, 5)) == [0] * 5
        page.eval('handlePayload({action: "in"})')
        page.wait(0.6)
        back = page.shot()
        assert _diff(blank, back) > 0, "In did not bring the content back"
