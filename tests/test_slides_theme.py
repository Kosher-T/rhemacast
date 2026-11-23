"""Slides theme: schema values + show_title option.

Pure-logic tests (no Qt): the slides theme must carry the lyric-look
params, scripture themes must declare the new text keys with neutral
values, and slide_title_visible() must default to visible.
"""

import json
from pathlib import Path

from core.theme_loader import (get_theme, slide_title_visible, get_theme_kind,
                                   theme_container)

THEMES_DIR = Path(__file__).resolve().parent.parent / "themes"


def _load(name: str) -> dict:
    for kind in ("scripture", "freeform"):
        path = THEMES_DIR / kind / f"{name}.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    raise AssertionError(f"themes/*/{name}.json missing")


def test_theme_kinds_split():
    for name in ("slides", "slides_grouped"):
        assert get_theme_kind(name) == "freeform", name
    for name in ("default", "lower_third"):
        assert get_theme_kind(name) == "scripture", name


def test_slides_theme_lookup():
    theme = get_theme("slides")
    assert theme is not None
    assert theme["label"] == "Slides"


def _px(value: str) -> int:
    return int(value.removesuffix("px"))


def _text_of(name: str) -> dict:
    """The active container's single text block."""
    return (theme_container(_load(name)).get("blocks") or {}).get("text", {})


def test_one_text_block_per_container():
    """Every shipped theme gives each container one type and one text block
    with explicit stage geometry (x/y/width/height in px)."""
    import glob
    files = []
    for kind in ("scripture", "freeform"):
        files += sorted(glob.glob(str(THEMES_DIR / kind / "*.json")))
    assert files
    for f in files:
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        containers = d.get("containers")
        assert isinstance(containers, list) and containers, f
        for cont in containers:
            assert cont.get("type") in ("verse", "reference", "translation",
                                         "custom", "none"), (f, cont.get("type"))
            blocks = cont.get("blocks") or {}
            assert list(blocks) == ["text", "body"], (f, blocks.keys())
            assert "width" in cont and "height" in cont, (f, cont["id"])
            pos = cont["position"]
            if pos.get("mode") == "edge":
                assert pos["edge"].get("target"), (f, cont["id"])
            else:
                canvas = pos.get("canvas") or {}
                assert {"x", "y"} <= set(canvas), (f, cont["id"])
        # The nested container helper still finds the first one.
        assert theme_container(d)["id"] == containers[0]["id"], f


def test_slides_lyric_params():
    t = _text_of("slides")
    # Sizes are the operator's call — assert coherence, not exact values
    assert _px(t["min_size"]) <= _px(t["size"]) <= _px(t["max_size"])
    assert t["text_transform"] == "uppercase"
    assert t["text_align"] == "center"
    # Outline is its own explicit key (6px black here), and shadow is
    # explicitly none — never a hand-rolled 8-direction shadow, and
    # never a soft shadow riding along with the outline.
    assert t["text_outline"] == "6px #000000"
    assert t["text_shadow"] == "none"


def test_slides_has_no_translation_or_verse_num():
    cont = theme_container(_load("slides"))
    assert "translation" not in cont
    assert "verse_num" not in cont


def test_slides_hides_title():
    assert _load("slides")["slide"]["show_title"] is False
    assert slide_title_visible(get_theme("slides")) is False


def test_scripture_themes_declare_new_keys_neutral():
    for name in ("default", "lower_third"):
        t = _text_of(name)
        assert t["text_transform"] == "none", name
        assert slide_title_visible(_load(name)) is True, name
    # Only the standard theme centres: lower_third is a left-aligned lower
    # third by design, so alignment is a per-theme choice, not a rule.
    assert _text_of("default")["text_align"] == "center"
    assert _text_of("lower_third")["text_align"] == "left"


def test_slide_title_visible_defaults():
    assert slide_title_visible(None) is True
    assert slide_title_visible({}) is True
    assert slide_title_visible({"slide": {}}) is True
    assert slide_title_visible({"slide": {"show_title": True}}) is True
    assert slide_title_visible({"slide": {"show_title": False}}) is False
