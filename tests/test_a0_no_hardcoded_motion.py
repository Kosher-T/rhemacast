"""The display CSS may not declare motion the theme cannot drive.

Every moving thing on a displayed slide is authored by the theme and played by
the renderer's animation engine. A CSS `animation` or `@keyframes` rule in the
display stylesheet would run on its own, with no theme value to turn it off,
so the audit (docs/A0_animation_audit.md) requires the stylesheets to be
static. A hard cut is the only unrequested change allowed.

This is the first guard; the renderer-wide scan (JS included) is in
tests/test_a0_motion_guard.py.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _embedded_css() -> str:
    src = (ROOT / "ui/widgets/display_view.py").read_text(encoding="utf-8")
    html = src.split('_DISPLAY_HTML = r"""', 1)[1].split('"""', 1)[0]
    found = re.findall(r"<style>(.*?)</style>", html, re.S)
    assert found, "no embedded <style> in DisplayView"
    return "\n".join(found)


def _standalone_css() -> str:
    return (ROOT / "display/themes.css").read_text(encoding="utf-8")


@pytest.mark.parametrize("name,read", [
    ("display/themes.css", _standalone_css),
    ("DisplayView embedded CSS", _embedded_css),
])
def test_display_css_declares_no_unthemed_motion(name, read):
    css = read()
    keyframes = re.findall(r"@keyframes\s+([\w-]+)", css)
    assert keyframes == [], (
        f"{name} declares @keyframes {keyframes}: CSS motion runs without a "
        "theme value to switch it off. Theme motion goes through the "
        "renderer's animation engine instead.")
    animations = re.findall(r"^\s*animation\s*:\s*([^;]+);", css, re.M)
    assert animations == [], (
        f"{name} declares animation {animations}: it would move with no "
        "theme asking for it.")
    transitions = [value for value in re.findall(
        r"^\s*transition\s*:\s*([^;]+);", css, re.M)
        if value.strip() != "none"]
    assert transitions == [], (
        f"{name} declares transition {transitions}: a parameter edit would "
        "slide to its new value instead of being final on the next frame.")
