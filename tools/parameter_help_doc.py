#!/usr/bin/env python3
"""Generate docs/parameter_help.md from the one help catalog.

Builds the real Theme Designer panels offscreen (left property panel on every
page, the Stage text panel, and the Animations panel with both Animate chips),
collects every PropertyRow with its pane, label and help key, and writes a
reviewable table. Never edit the generated doc by hand.

    python tools/parameter_help_doc.py
    python tools/parameter_help_doc.py --check   # exit 1 when the doc is stale
"""
from __future__ import annotations

import argparse
import copy
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

OUT = ROOT / "docs" / "parameter_help.md"

#: Out of scope: the Effects section keeps its tooltips untouched.
EFFECTS_PREFIXES = (
    "containers.box_shadow", "containers.backdrop_filter",
    "blocks.text.text_shadow", "blocks.text.text_outline",
    "groups.shadow", "groups.backdrop",
)

#: Key prefix -> (pane, section) for the generated table.
SECTIONS = (
    ("canvas.", "Canvas", "Canvas"),
    ("slide.", "Canvas", "Slide options"),
    ("containers.position", "Container", "Position"),
    ("groups.position", "Group", "Position"),
    ("containers.identity", "Container", "Identity"),
    ("containers.type", "Container", "Identity"),
    ("containers.slot", "Container", "Identity"),
    ("containers.show_verse", "Container", "Identity"),
    ("containers.visible", "Container", "Visibility"),
    ("containers.layer", "Container", "Visibility"),
    ("containers.opacity", "Container", "Visibility"),
    ("containers.width", "Container", "Size"),
    ("containers.height", "Container", "Size"),
    ("containers.overflow", "Container", "Size"),
    ("containers.autosize", "Container", "Size"),
    ("containers.grow_order", "Container", "Size"),
    ("containers.max_", "Container", "Size"),
    ("containers.container_background", "Container", "Fill"),
    ("containers.background", "Container", "Border"),
    ("containers.border", "Container", "Border"),
    ("blocks.text.verse_num", "Text", "Verse numbers"),
    ("blocks.text.margin", "Text", "Box"),
    ("blocks.text.padding", "Text", "Box"),
    ("blocks.body", "Text", "Layout"),
    ("blocks.text", "Text", "Text"),
    ("groups.pick", "Group", "Group"),
    ("groups.group_", "Group", "Share background"),
    ("groups.", "Group", "Group"),
    ("animate", "Animations", "Animate"),
    ("motion.", "Animations", "Motion"),
    ("border.draw.", "Animations", "Border draw"),
    ("animation_phase.", "Animations", "Phase cards"),
    ("animation_param.", "Animations", "Typewriter"),
    ("split.", "Animations", "Split"),
)


def section_for(key: str) -> tuple[str, str]:
    for prefix, pane, section in SECTIONS:
        if key == prefix or key.startswith(prefix):
            return pane, section
    return "Other", "Other"


def _theme() -> dict:
    from core import theme_schema

    theme = copy.deepcopy(theme_schema.SAFE_THEME)
    theme["name"] = "an2"
    main = theme["containers"][0]
    main["id"] = "verse"
    main["type"] = "verse"
    main["border"] = "2px solid #ffffff"
    main["blocks"]["text"]["animation"] = {"entry": "fade_up"}
    member = copy.deepcopy(main)
    member["id"] = "translation"
    member["type"] = "translation"
    member["position"] = {
        "mode": "edge", "anchor": "top_left",
        "edge": {"anchor": "top_left", "target": "verse",
                 "targetPoint": "top_left", "x": 0, "y": 120,
                 "unit": "px"},
    }
    theme["containers"].append(member)
    return theme


def _open_all(widget) -> None:
    from ui.theme_kit import PropertySection
    from ui.theme_kit.param_group import ParamGroup

    for _ in range(8):
        changed = False
        for section in widget.findChildren(PropertySection):
            if not section.is_expanded():
                # set_expanded() alone does not emit expanded_changed, and
                # several bodies are built on that signal.
                section.header.setChecked(True)
                section._on_toggled(True)
                changed = True
        for group in widget.findChildren(ParamGroup):
            if not group.is_expanded():
                group.set_expanded(True, notify=True)
                changed = True
        if not changed:
            return


def _rows(widget) -> list:
    from ui.theme_kit import PropertyRow

    rows = []
    for row in widget.findChildren(PropertyRow):
        if row.parent() is None:
            continue
        if not row.isVisibleTo(widget):
            # A row hidden by another setting needs no help: the operator
            # cannot hover it.
            continue
        key = row.help_key()
        if any(key == prefix or key.startswith(prefix + ".")
               for prefix in EFFECTS_PREFIXES):
            continue
        rows.append(row)
    return rows


def _editor_rows(qapp, document) -> list:
    from ui.widgets.theme_designer.property_editor import ThemePropertyEditor

    rows = []
    left = ThemePropertyEditor()
    left.bind_document(document)
    left.set_selected_container("verse")
    for page in ("canvas", "container", "group"):
        left._pages.set_value(page, emit=True)
        qapp.processEvents()
        _open_all(left)
        qapp.processEvents()
        rows.extend(_rows(left))
    text = ThemePropertyEditor(text_only=True)
    text.bind_document(document)
    text.set_selected_container("verse")
    qapp.processEvents()
    _open_all(text)
    qapp.processEvents()
    rows.extend(_rows(text))
    left.deleteLater()
    text.deleteLater()
    qapp.processEvents()
    return rows


def _animation_rows(qapp, document) -> list:
    from core import animation_elements
    from ui.widgets.theme_designer.animation_panel import AnimationPanel

    panel = AnimationPanel()
    panel.bind_document(document)
    qapp.processEvents()
    rows = []
    for element in animation_elements.element_ids():
        panel.select_element(element)
        qapp.processEvents()
        _open_all(panel)
        qapp.processEvents()
        rows.extend(_rows(panel))
    panel.deleteLater()
    qapp.processEvents()
    return rows


def collect(qapp) -> list:
    """Every row of the real panels, in build order, deduplicated by key."""
    from ui.widgets.theme_designer.document import ThemeDocument

    document = ThemeDocument(_theme())
    rows = _editor_rows(qapp, document) + _animation_rows(qapp, document)
    seen = set()
    out = []
    for row in rows:
        key = row.help_key()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(row)
    return out


def render(qapp) -> str:
    from ui.theme_kit import parameter_help

    rows = collect(qapp)
    lines = [
        "# Parameter help",
        "",
        "Generated from the one help catalog by `tools/parameter_help_doc.py`.",
        "Do not edit this file by hand; edit `ui/theme_kit/parameter_help.py`",
        "or the registry entry the key reads, then regenerate.",
        "",
        f"{len(rows)} parameter keys.",
        "",
        "| Pane | Section | Label | Theme path | Help |",
        "|---|---|---|---|---|",
    ]
    for row in rows:
        key = row.help_key()
        pane, section = section_for(key)
        help_text = parameter_help.tooltip(key).replace("|", "\\|")
        help_text = help_text.replace("\n", "<br>")
        lines.append(f"| {pane} | {section} | {row.label()} | `{key}` | "
                     f"{help_text} |")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true",
                        help="fail when the checked-in doc is stale")
    args = parser.parse_args(argv)
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(["parameter-help-doc"])
    text = render(app)
    if args.check:
        current = OUT.read_text() if OUT.exists() else ""
        if current != text:
            print("docs/parameter_help.md is stale", file=sys.stderr)
            return 1
        print("docs/parameter_help.md is current")
        return 0
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
