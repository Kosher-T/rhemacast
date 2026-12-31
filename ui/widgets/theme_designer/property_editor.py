"""Schema-driven property editor for the Theme Designer (Stage 2).

The editor is property-agnostic: every row is described by a small spec and
built from ``ui.theme_kit`` widgets. Defaults are never re-declared — the
editor renders a snapshot and lets ``normalize_theme`` judge every value. It
requests path edits through the tab-owned ``ThemeDocument`` and keeps a
read-only copy for its controls, so keys the UI does not manage survive load
and save untouched.

Stage 3 integration points are marked ``STAGE 3``: animation slots, split and
the container canvas geometry editor are not built here.
"""

from __future__ import annotations

import copy
import re
from typing import Any, Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QHBoxLayout, QLabel, QPushButton, QScrollArea, QSpinBox, QVBoxLayout,
    QWidget,
)

from core import content_types
from core import theme_schema as schema
from core.theme_shared import load_family
from ui import tokens
from ui.scrollbars import reserve_scrollbar_lane
from ui.theme_kit import (
    AnchorPicker, BackdropField, BlockTabBar, BorderField, ChipSelect,
    ChoiceOption, ColorField, CompactDropdown, FourSideField, IconButton,
    InlineMessage, NumberField, PaintField, ParamGroup, PropertyRow,
    PropertySection, SegmentedToggle, ShadowField, SplitEditor, SvgIcon,
    Switch, TextInput, panel_state,
)
from ui.theme_kit.paint_field import paint_mode
from ui.theme_kit.panel_layout import PANEL_PAD
from ui.widgets.theme_designer import container_geometry as geometry
from ui.widgets.theme_designer.document import ThemeDocument

_PX_RE = re.compile(r"^(-?\d+(?:\.\d+)?)\s*px$", re.I)

def _stroke_icon(body: str) -> SvgIcon:
    """Wrap SVG body shapes in one stroke icon using currentColor."""
    return SvgIcon(
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
        + body + '</svg>')


# Single-select alignment icons; labels live on ChoiceOption.
_ALIGN_ICONS = {
    "left": _stroke_icon(
        '<line x1="3" y1="6" x2="17" y2="6"/>'
        '<line x1="3" y1="12" x2="21" y2="12"/>'
        '<line x1="3" y1="18" x2="17" y2="18"/>'),
    "center": _stroke_icon(
        '<line x1="6" y1="6" x2="18" y2="6"/>'
        '<line x1="3" y1="12" x2="21" y2="12"/>'
        '<line x1="6" y1="18" x2="18" y2="18"/>'),
    "right": _stroke_icon(
        '<line x1="7" y1="6" x2="21" y2="6"/>'
        '<line x1="3" y1="12" x2="21" y2="12"/>'
        '<line x1="7" y1="18" x2="21" y2="18"/>'),
    "justify": _stroke_icon(
        '<line x1="3" y1="6" x2="21" y2="6"/>'
        '<line x1="3" y1="12" x2="21" y2="12"/>'
        '<line x1="3" y1="18" x2="21" y2="18"/>'),
}

# Single-select text direction icons; LTR/RTL values stay unchanged.
_DIRECTION_ICONS = {
    "ltr": _stroke_icon(
        '<path d="M4 6h12M4 12h10M4 18h12"/>'
        '<path d="M17 12l3-3v6z" fill="currentColor" stroke="none"/>'),
    "rtl": _stroke_icon(
        '<path d="M8 6h12M10 12h10M8 18h12"/>'
        '<path d="M7 12L4 9v6z" fill="currentColor" stroke="none"/>'),
}

# Single-select text decoration icons; stored text_decoration values stay unchanged.
_DECORATION_ICONS = {
    "none": SvgIcon(
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.8" stroke-linecap="round">'
        '<circle cx="12" cy="12" r="8"/>'
        '<path d="M7 7l10 10"/></svg>'),
    "underline": SvgIcon(
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M8 5v6a4 4 0 0 0 8 0V5"/><path d="M6 19h12"/></svg>'),
    "line-through": SvgIcon(
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M4 12h16"/><path d="M8 6a4 4 0 0 1 8 0"/>'
        '<path d="M8 18a4 4 0 0 0 8 0"/></svg>'),
}

#: Control kinds that sit under their label instead of beside it. At 240 px
#: their content does not fit the shared value column and the label reads as
#: the field's name (docs/PANEL_ORGANIZATION.md §2).
_STACKED_KINDS = frozenset({
    "border", "color", "enum", "font", "outline", "paint", "shadow",
    "shadow_no_shared", "text",
})

#: Container size leaves: preferred size and the bounds around it.
_SIZE_LEAVES = ("width", "max_width", "height", "max_height")

#: Tooltip on the preferred-size rows.
_PREFERRED_SIZE_HINT = "Preferred size. Kept between Min and Max."

#: "No override" for optional arguments whose real value may be ``None``.
_UNSET = object()


# ─── helpers ────────────────────────────────────────────────────────────────


def _palette_pairs() -> list[tuple[str, str]]:
    family = load_family("palettes") or {}
    colors = family.get("colors") if isinstance(family, dict) else {}
    if not isinstance(colors, dict):
        return []
    return [(str(k), str(v)) for k, v in colors.items()
            if isinstance(v, str) and not v.startswith("@")]


def _shared_names(family: str) -> list[str]:
    data = load_family(family) or {}
    entries = data.get(family) if isinstance(data, dict) else {}
    return sorted(entries) if isinstance(entries, dict) else []


def _length_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        return f"{value:g}px"
    return str(value)


def _length_doc(text: Any) -> Any:
    raw = str(text or "").strip()
    if not raw:
        return None
    match = _PX_RE.match(raw)
    if match:
        number = float(match.group(1))
        return int(number) if number.is_integer() else number
    return raw

def _length_px(value: Any) -> Optional[float]:
    parsed = schema.parse_length(value)
    return float(parsed) if isinstance(parsed, (int, float)) else None


def _size_number(value: float) -> Any:
    """A pixel size as the document stores it: int when whole."""
    number = float(value)
    return int(number) if number.is_integer() else number


def _clean_number(value: Any) -> Any:
    """A position coordinate rounded once, the way the canvas displays it."""
    try:
        number = round(float(value or 0.0), 2)
    except (TypeError, ValueError):
        number = 0.0
    return int(number) if float(number).is_integer() else number


_OUTLINE_RE = re.compile(
    r"^(\d+)px\s+(#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?)$",
    re.IGNORECASE)


def _canonical_hex(value: Any) -> Optional[str]:
    raw = "" if value is None else str(value).strip()
    if re.fullmatch(r"#[0-9a-fA-F]{3}", raw):
        return "#" + "".join(ch + ch for ch in raw[1:]).lower()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", raw):
        return raw.lower()
    return None


class OutlineField(QWidget):
    """Structured text outline matching Lite Designer: off / px + hex color.

    Signals
        changed(object) — a committed canonical ``"Npx #rrggbb"`` or ``"none"``.
        preview(object) — a live value while the color popover drags; no
            revision is written until the drag commits.
    """

    changed = pyqtSignal(object)
    preview = pyqtSignal(object)

    def __init__(self, value: Any = "none", *,
                 palette: Any = (), parent=None):
        super().__init__(parent)
        from core.constants import OUTLINE_MAX_PX, OUTLINE_MIN_PX

        self._min_px = OUTLINE_MIN_PX
        self._max_px = OUTLINE_MAX_PX
        self._value = "none"
        #: The value the store holds. ``_value`` also carries an in-flight
        #: drag value, so it cannot answer "did this commit change anything?".
        self._committed_value = "none"
        self._remembered_width = OUTLINE_MIN_PX
        self._remembered_color = "#000000"

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self._btn_outline = Switch(False, parent=self)
        self._btn_outline.setAccessibleName("Outline")
        row.addWidget(self._btn_outline)

        self._outline_size = QSpinBox(self)
        self._outline_size.setRange(OUTLINE_MIN_PX, OUTLINE_MAX_PX)
        self._outline_size.setSuffix(" px")
        self._outline_size.setToolTip(
            f"Outline thickness ({OUTLINE_MIN_PX}-{OUTLINE_MAX_PX} px)")
        self._outline_size.setMaximumWidth(76)
        # Typed digits must land as one edit, not one revision per keystroke.
        self._outline_size.setKeyboardTracking(False)
        row.addWidget(self._outline_size)

        self._outline_color = ColorField(
            self._remembered_color, palette=palette, keywords=(),
            nullable=False, alpha=False, parent=self)
        self._outline_color.setAccessibleName("Outline color")
        row.addWidget(self._outline_color, 1)

        self._btn_outline.changed.connect(self._on_enabled)
        self._outline_size.valueChanged.connect(self._on_width_changed)
        self._outline_size.editingFinished.connect(self._on_width_finished)
        self._outline_color.changed.connect(self._on_color_changed)
        self._outline_color.preview.connect(self._on_color_preview)
        self.set_value(value)

    def switch(self) -> Switch:
        """Detach the toggle for a PropertyRow's label line.

        The field keeps its signals and value binding; only the parent and
        layout slot move. Call once, before the row is shown.
        """
        layout = self.layout()
        if layout is not None:
            layout.removeWidget(self._btn_outline)
        self._btn_outline.setParent(None)
        return self._btn_outline

    def value(self) -> str:
        return self._value

    def set_value(self, value: Any, *, emit: bool = False) -> None:
        raw = "" if value is None else str(value).strip()
        lowered = raw.lower()
        on = lowered not in ("", "none", "off")
        width = self._remembered_width
        color = self._remembered_color
        if on:
            m = _OUTLINE_RE.match(raw)
            if m:
                width = max(self._min_px, min(self._max_px, int(m.group(1))))
                color = _canonical_hex(m.group(2)) or color
            else:
                on = False
        if on:
            serialized = f"{width}px {color}"
            self._remembered_width = width
            self._remembered_color = color
        else:
            serialized = "none"
        previous = self._value
        self._value = serialized
        self._committed_value = serialized
        self._sync_controls(on, width, color)
        if emit and serialized != previous:
            self.changed.emit(serialized)

    def _sync_controls(self, on: bool, width: int, color: str) -> None:
        self._btn_outline.set_value(on)
        self._outline_size.blockSignals(True)
        self._outline_size.setValue(width)
        self._outline_size.blockSignals(False)
        self._outline_color.set_value(color)
        self._outline_size.setVisible(on)
        self._outline_color.setVisible(on)

    def _serialized(self) -> str:
        if not self._btn_outline.value():
            return "none"
        width = max(self._min_px, min(self._max_px, self._outline_size.value()))
        color = _canonical_hex(self._outline_color.value())
        if color is None:
            color = self._remembered_color
        return f"{width}px {color}"

    def _emit(self) -> None:
        serialized = self._serialized()
        if serialized == self._committed_value:
            return
        if serialized != "none":
            self._remembered_width = self._outline_size.value()
            self._remembered_color = (_canonical_hex(self._outline_color.value())
                                      or self._remembered_color)
        self._value = serialized
        self._committed_value = serialized
        self.changed.emit(serialized)

    def _on_enabled(self, on: bool) -> None:
        self._outline_size.setVisible(on)
        self._outline_color.setVisible(on)
        if on:
            self._sync_controls(True, self._remembered_width,
                                self._remembered_color)
        else:
            color = _canonical_hex(self._outline_color.value())
            if color:
                self._remembered_color = color
            self._remembered_width = self._outline_size.value()
        self._emit()

    def _on_width_changed(self, _value: int) -> None:
        # Keyboard tracking is off, so typed digits arrive once, on commit.
        self._emit()

    def _on_width_finished(self) -> None:
        self._emit()

    def _on_color_changed(self, _value: Any = None) -> None:
        self._emit()

    def _on_color_preview(self, _value: Any = None) -> None:
        # In-flight color drag: publish paint only, write no revision.
        serialized = self._serialized()
        if serialized == self._value:
            return
        self._value = serialized
        self.preview.emit(serialized)


def _widget_value(widget: Any) -> Any:
    for name in ("value", "values", "text", "currentText"):
        method = getattr(widget, name, None)
        if callable(method):
            try:
                return method()
            except TypeError:
                continue
    checked = getattr(widget, "isChecked", None)
    return checked() if callable(checked) else None


def _connect(widget: Any, handler) -> None:
    """WHAT: wire a widget's commit signal only.

    WHY: one committed edit gets one document write, not one per keystroke.
    RULES: checks `changed`, then `textChanged`; never `preview`. Live values
    are wired separately by `_bind`.
    INVARIANT: a widget with neither signal stays unconnected.
    SEE: docs/POLISH_margin_padding_live_preview.md (inventory rows 5-10).
    """
    signal = getattr(widget, "changed", None)
    if signal is None:
        signal = getattr(widget, "textChanged", None)
    if signal is not None:
        signal.connect(handler)


def _report_items(report: Any) -> list:
    for name in ("items", "messages", "entries", "warnings", "notes"):
        value = getattr(report, name, None)
        if isinstance(value, (list, tuple)):
            return list(value)
    return []


def _option(value: str) -> ChoiceOption:
    return ChoiceOption(value, str(value).replace("_", " ").title())


# ─── specs ──────────────────────────────────────────────────────────────────

CANVAS_SPECS = [
    {"path": ("width",), "label": "Width", "kind": "int", "step": 10},
    {"path": ("height",), "label": "Height", "kind": "int", "step": 10},
    {"path": ("background",), "label": "Background", "kind": "paint",
     "full": True},
]

#: The verse display's sub-style, on the verse container's text block.
#: Verse numbers are styling, not a container (docs §4.2.1).
VERSE_NUM_SPECS = [
    {"path": ("verse_num", "mode"), "label": "Mode", "kind": "enum",
     "options": schema.VERSE_MODES},
    {"path": ("verse_num", "font_family"), "label": "Font",
     "kind": "font_family"},
    {"path": ("verse_num", "size"), "label": "Size", "kind": "length",
     "units": ["px", "em"]},
    {"path": ("verse_num", "weight"), "label": "Weight", "kind": "int",
     "step": 100},
    {"path": ("verse_num", "opacity"), "label": "Opacity",
     "kind": "opacity"},
    {"path": ("verse_num", "color"), "label": "Color", "kind": "color"},
    {"path": ("verse_num", "line_height"), "label": "Line height",
     "kind": "float", "step": 0.05},
    {"path": ("verse_num", "vertical_align"), "label": "V align",
     "kind": "enum", "options": schema.VERTICAL_ALIGNS},
    {"path": ("verse_num", "margin_right"), "label": "Margin right",
     "kind": "length", "units": ["px", "em"]},
]

#: Container keys edited by builders rather than by a spec row.
_BUILDER_LEAVES = ("position", "mode", "canvas", "edge", "type", "slot",
                   "show_verse_numbers", "group_background", "group_padding",
                   "group_padding_px")


#: The Effects section is out of scope for parameter help and keeps the tip it
#: had before AN2.
_EFFECTS_HELP_PREFIXES = (
    "containers.box_shadow", "containers.backdrop_filter",
    "blocks.text.text_shadow", "blocks.text.text_outline",
    "groups.shadow", "groups.backdrop",
)


def _keep_effects_tip(row, key: str) -> None:
    if any(key == prefix or key.startswith(prefix + ".")
           for prefix in _EFFECTS_HELP_PREFIXES):
        row.set_echo_label_tooltip(True)


def help_key_for(prefix, spec: dict) -> str:
    """The catalog key for one row: a theme path without the container index.

    ``containers.0.border.radius`` -> ``containers.border.radius``;
    ``containers.0.blocks.text.max_lines`` -> ``blocks.text.max_lines``;
    a sides row uses its base name (``blocks.text.margin``).
    """
    parts = [str(part) for part in prefix if not isinstance(part, int)]
    if "blocks" in parts:
        parts = parts[parts.index("blocks"):]
    elif parts[:1] in (["containers"], ["groups"], ["canvas"]):
        parts = parts[:1]
    elif parts[:1] == ["slide"]:
        parts = parts[:1]
    path = spec.get("path") or ()
    if spec.get("kind") == "sides":
        leaf = str(spec.get("base") or "")
    elif path:
        leaf = ".".join(str(part) for part in path)
    else:
        leaf = str(spec.get("label") or "").strip().lower().replace(" ", "_")
    return ".".join(parts + ([leaf] if leaf else []))

CONTAINER_LAYOUT = [
    {"group": "Identity", "state_key": "identity", "rows": [
        # The selector is also the rename surface: the stored `label` stays in
        # the document (the canvas badge reads it) but is no longer a row of
        # its own — it only repeated the id.
        {"kind": "container_identity"},
        # What rides in this container: five pills, a slot for custom, the
        # verse-number switch for verse, a note for none.
        {"kind": "content_type"},
        {"kind": "note",
         "text": "Kind is authoring metadata. Rendering uses Visible, not "
                 "Kind."},
    ]},
    {"group": "Visibility", "state_key": "visibility", "rows": [
        {"path": ("visible",), "label": "Visible", "kind": "bool"},
        {"path": ("layer",), "label": "Layer", "kind": "int"},
        {"path": ("opacity",), "label": "Opacity", "kind": "opacity"},
    ]},
    {"group": "Size", "state_key": "size", "rows": [
        {"path": ("width",), "label": "Width", "kind": "length",
         "units": ["px", "%"], "keywords": ("auto",), "placeholder": "auto",
         "state_key": "size.width", "expanded": False},
        {"path": ("height",), "label": "Height", "kind": "length",
         "units": ["px", "%"], "keywords": ("auto",), "placeholder": "auto",
         "state_key": "size.height", "expanded": False},
        {"path": ("overflow",), "label": "Overflow", "kind": "enum",
         "options": schema.OVERFLOWS, "chips": True},
        # S3b: container autosize; standalone Max width/height under it
        # (moved out of Width/Height subs); shown when on; effective value;
        # not rewritten; no layout math change. Reuses max_width/max_height.
        {"path": ("autosize",), "label": "Autosize", "kind": "bool"},
        # S9: one single-select ChipSelect; the caption under the row follows
        # the choice (docs/PANEL_ORGANIZATION.md, Auto size).
        {"path": ("grow_order",), "label": "Grow order", "kind": "enum",
         "options": ("height-first", "width-first", "keep-ratio"),
         "labels": ("Height first", "Width first", "Keep ratio"),
         "chips": True, "force_chips": True},
        {"kind": "note", "text": "", "id": "grow_caption"},
        {"path": ("max_width",), "label": "Max width", "kind": "length",
         "units": ["px", "%"], "nullable": True, "placeholder": "Unset"},
        {"path": ("max_height",), "label": "Max height", "kind": "length",
         "units": ["px", "%"], "nullable": True, "placeholder": "Unset"},

    ]},
    # Position is a compound control (mode switch, pin grid, pin fields), so it
    # builds its own rows instead of naming one spec per key. Same tier rules:
    # inline controls sit in the shared value column, wide ones span the row.
    # Prompt O: every group control (including Share background and the group
    # position) lives on the Group page, never here.
    {"group": "Position", "state_key": "position", "builder": "position"},
    {"group": "Fill", "state_key": "fill", "rows": [
        {"path": ("container_background",), "label": "Container bg",
         "kind": "paint", "full": True},
    ]},
    {"group": "Border", "state_key": "border", "rows": [
        {"path": ("border",), "label": "Border", "kind": "border",
         "full": True, "state_key": "border.options", "expanded": True,
         "sub": [
             # The border layer always exists: Fill, Pad, Radius and the border
             # shadow change the render even when no outline is stroked, so
             # "Border = none" never disables them (docs/PANEL_ORGANIZATION.md
             # §3, decisions 1 and 2 of round 3).
             {"path": ("background",), "label": "Fill", "kind": "paint",
              "full": True},
             {"path": ("border_padding",), "label": "Pad", "kind": "length",
              "units": ["px"]},
             {"path": ("border_radius",), "label": "Radius", "kind": "length",
              "units": ["px"], "nullable": True},
             {"path": ("border_shadow",), "label": "Border shadow",
              "kind": "shadow", "full": True},
         ]},
    ]},
    {"group": "Effects", "state_key": "effects", "rows": [
        # Exactly one of the two shadows is painted: the container shadow owns
        # a filled rectangle, the border shadow owns the border shape. The
        # hidden row keeps its stored value (docs §3, decision 3).
        {"path": ("box_shadow",), "label": "Shadow", "kind": "shadow",
         "full": True},
        # Stacked: the blur field is wide, and keeping it on its own line
        # leaves the shared label column at the width of the short rows.
        {"path": ("backdrop_filter",), "label": "Backdrop",
         "kind": "backdrop", "full": True},
    ]},
]

# A group has no text and no Size: the box is the union of its visible
# members plus padding. Paint rows are the group's own style, not the trunk's
# shared background (which keeps its old meaning for older files).
GROUP_LAYOUT = [
    # Prompt O: the group selector sits above every section, so the page can
    # switch groups without leaving it.
    {"group": "Group", "state_key": "group.pick", "rows": [
        {"kind": "group_selector"},
    ]},
    {"group": "Identity", "state_key": "group.identity", "rows": [
        {"path": ("name",), "label": "Name", "kind": "text"},
    ]},
    {"group": "Visibility", "state_key": "group.visibility", "rows": [
        {"path": ("visible",), "label": "Visible", "kind": "bool"},
    ]},
    {"group": "Layer", "state_key": "group.layer", "rows": [
        {"path": ("layer",), "label": "Layer", "kind": "int"},
    ]},
    {"group": "Opacity", "state_key": "group.opacity", "rows": [
        {"path": ("opacity",), "label": "Opacity", "kind": "opacity"},
    ]},
    {"group": "Fill", "state_key": "group.fill", "rows": [
        {"path": ("fill",), "label": "Fill", "kind": "paint", "full": True},
    ]},
    {"group": "Border", "state_key": "group.border", "rows": [
        {"path": ("border",), "label": "Border", "kind": "border",
         "full": True},
    ]},
    {"group": "Effects", "state_key": "group.effects", "rows": [
        {"path": ("shadow",), "label": "Shadow", "kind": "shadow",
         "full": True},
        {"path": ("backdrop",), "label": "Backdrop", "kind": "backdrop",
         "full": True},
    ]},
    {"group": "Padding", "state_key": "group.padding", "rows": [
        {"path": ("padding",), "label": "Padding", "kind": "length",
         "units": ["px"]},
    ]},
    # Share background is stored on the trunk container (`group_background`,
    # `group_padding`, `group_padding_px`) and moved here from the container
    # Position section (Prompt O); the paths are unchanged.
    {"group": "Share background", "state_key": "group.share",
     "builder": "group_background"},
    {"group": "Position", "state_key": "group.position",
     "builder": "group_position"},
]


def _flatten_layout(layout: list[dict]) -> list[dict]:
    """Every spec in a tiered layout, parents before their subparameters."""
    flat: list[dict] = []
    for entry in layout:
        for spec in entry.get("rows") or []:
            flat.append(spec)
            flat.extend(spec.get("sub") or [])
    return flat


#: Flat view of the container page. Paths, limits and validation read this;
#: only the layout tree above decides where a row sits.
CONTAINER_SPECS = _flatten_layout(CONTAINER_LAYOUT)
GROUP_SPECS = _flatten_layout(GROUP_LAYOUT)

_COMMON_BLOCK = [
    {"path": ("visible",), "label": "Visible", "kind": "bool"},
    {"path": ("color",), "label": "Color", "kind": "color"},
    {"path": ("font_family",), "label": "Font", "kind": "font_family"},
    {"path": ("size",), "label": "Size", "kind": "length",
     "units": ["px", "em"]},
    {"path": ("min_size",), "label": "Min size", "kind": "length",
     "units": ["px"]},
    {"path": ("weight",), "label": "Weight", "kind": "int", "step": 100},
    {"path": ("line_height",), "label": "Line height", "kind": "float",
     "step": 0.05},
    {"path": ("letter_spacing",), "label": "Letter space", "kind": "length",
     "units": ["px", "em"]},
    {"path": ("word_spacing",), "label": "Word space", "kind": "length",
     "units": ["px", "em"]},
    {"path": ("text_shadow",), "label": "Shadow", "kind": "shadow_no_shared",
     "full": True},
    {"path": ("text_outline",), "label": "Outline", "kind": "outline",
     "full": True},
    {"path": ("transform_chips",), "label": "Transform",
     "kind": "transform_chips"},
    {"path": ("text_align",), "label": "Align", "kind": "enum",
     "options": schema.TEXT_ALIGNS,
     "labels": ("Left", "Center", "Right", "Justify"),
     "force_chips": True, "icons_only": True, "icons": _ALIGN_ICONS},
    {"path": ("style_chips",), "label": "Style", "kind": "style_chips"},
    {"path": ("text_decoration",), "label": "Decoration", "kind": "enum",
     "options": schema.TEXT_DECORATIONS,
     "labels": ("None", "Underline", "Strikethrough"),
     "force_chips": True, "icons_only": True,
     "icons": _DECORATION_ICONS},
    {"path": ("opacity",), "label": "Opacity", "kind": "opacity"},
    {"path": ("max_lines",), "label": "Max lines", "kind": "int_null"},
    {"path": ("direction",), "label": "Direction", "kind": "enum",
     "options": schema.DIRECTIONS, "labels": ("LTR", "RTL"),
     "force_chips": True, "icons_only": True, "icons": _DIRECTION_ICONS},
    {"path": (), "label": "Margins", "kind": "sides", "base": "margin",
     "template": "margin_{side}", "linked": False, "minimum": -400,
     "maximum": 400, "units": ["px", "em"]},
    {"path": (), "label": "Padding", "kind": "sides", "base": "padding",
     "template": "padding_{side}", "linked": True, "minimum": 0,
     "maximum": 400, "units": ["px"]},
]


def _text_spec_key(spec: dict) -> str:
    """Stable key for grouping a text-page spec (sides keyed by base)."""
    if spec.get("kind") == "sides":
        return str(spec.get("base", ""))
    return ".".join(str(p) for p in spec.get("path", ()))


# S1: proposed grouping of the text page. (title, state_key, leaves, expanded)
# Leaves match _text_spec_key; every block_specs("text") row appears once.
TEXT_SECTIONS = [
    ("Font", "text.font",
     ("font_family", "size", "autosize", "min_size", "autosize_order",
      "", "weight", "style_chips"), True),
    ("Color", "text.color", ("color",), False),
    ("Spacing", "text.spacing",
     ("line_height", "letter_spacing", "word_spacing", "max_lines"), False),
    ("Text style", "text.style",
     ("transform_chips", "text_align", "text_decoration", "direction"), False),
    ("Effects", "text.effects", ("text_shadow", "text_outline"), False),
    ("Box", "text.box", ("margin", "padding"), False),
]


def block_specs(block: str) -> list[dict]:
    if block == "body":
        return [
            {"kind": "note",
             "text": "The container Visible switch hides this panel. Body "
                     "visible is preserved but not rendered."},
            {"path": ("valign",), "label": "Align", "kind": "enum",
             "options": schema.VALIGNS, "chips": True},
            {"path": ("gap",), "label": "Gap", "kind": "length",
             "units": ["px"]},
            {"path": (), "label": "Padding", "kind": "sides",
             "base": "padding", "template": "padding_{side}", "linked": True,
             "minimum": 0, "maximum": 400, "units": ["px"]},
        ]
    specs = list(_COMMON_BLOCK)
    if block == "text":
        # S6a: text visibility/opacity and max_size removed; min_size is
        # built here, once, inside the autosize group (not in _COMMON_BLOCK).
        specs = [sp for sp in specs
                 if sp.get("path") not in (("visible",), ("opacity",),
                                           ("min_size",))]
        at = next((i for i, sp in enumerate(specs)
                   if sp.get("path") == ("size",)), 0) + 1
        specs.insert(at, {"path": ("autosize",), "label": "Autosize",
                          "kind": "bool"})
        specs.insert(at + 1, {"path": ("min_size",), "label": "Min size",
                              "kind": "length", "units": ["px"]})
        specs.insert(at + 2, {"path": ("autosize_order",),
                              "label": "Resize order",
                              "kind": "enum",
                              "options": ("font-first", "container-first"),
                              "chips": True,
                              "labels": ("Font first", "Container first")})
        specs.insert(at + 3, {"kind": "note", "text": "",
                              "id": "autosize_caption"})
    if block in ("reference", "title"):
        specs.insert(1, {"path": ("position",), "label": "Position",
                         "kind": "enum",
                         "options": schema.REFERENCE_POSITIONS,
                         "chips": True})
    if block == "translation":
        specs = [
            {"path": ("visible",), "label": "Visible", "kind": "bool"},
            {"path": ("position",), "label": "Position", "kind": "enum",
             "options": schema.TRANSLATION_POSITIONS},
            {"path": ("color",), "label": "Color", "kind": "color"},
            {"path": ("margin_left",), "label": "Margin left",
             "kind": "length", "units": ["px", "em"]},
        ] + [s for s in _COMMON_BLOCK
             if s["path"] in (("font_family",), ("size",), ("weight",),
                              ("line_height",), ("letter_spacing",),
                              ("transform_chips",), ("style_chips",),
                              ("text_align",))]
    if block == "verse_num":
        specs = [
            {"path": ("visible",), "label": "Visible", "kind": "bool"},
            {"path": ("mode",), "label": "Mode", "kind": "enum",
             "options": schema.VERSE_MODES, "chips": True},
            {"kind": "note",
             "text": "Position is not supported by the renderer. The stored "
                     "value is preserved."},
            {"path": ("vertical_align",), "label": "V align", "kind": "enum",
             "options": schema.VERTICAL_ALIGNS},
            {"path": ("margin_right",), "label": "Margin right",
             "kind": "length", "units": ["px", "em"]},
            {"path": ("size",), "label": "Size", "kind": "length",
             "units": ["px", "em"]},
            {"path": ("weight",), "label": "Weight", "kind": "int",
             "step": 100},
            {"path": ("opacity",), "label": "Opacity", "kind": "opacity"},
            {"path": ("line_height",), "label": "Line height",
             "kind": "float", "step": 0.05},
            {"path": ("color",), "label": "Color", "kind": "color"},
            {"path": ("font_family",), "label": "Font", "kind": "font_family"},
        ]
    # Block enum rows use the compact dropdown: at 240 px even two chips
    # clip their labels, and these options are words, not short tokens.
    return [{k: v for k, v in spec.items() if k != "chips"}
            for spec in specs]


# ─── identity control ───────────────────────────────────────────────────────


class _InlineIdEdit(TextInput):
    """TextInput that reports Esc instead of leaving it to the focus path."""

    cancelled = pyqtSignal()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class _ContainerIdentity(QWidget):
    """Container selector with an inline rename of the selected id.

    The control owns layout and edit mode only: it never decides whether an id
    is acceptable. The editor validates, then calls :meth:`end_rename` or
    :meth:`show_error`, so the rule lives in ``ThemeDocument``.

    Signals
        picked(str)           — another container was chosen.
        rename_requested(str) — an id was submitted (Enter or focus loss).
    """

    picked = pyqtSignal(str)
    rename_requested = pyqtSignal(str)

    def __init__(self, ids: list[str], current: str, parent=None):
        super().__init__(parent)
        self._editing = False
        self._current = str(current)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(tokens.SPACE_4)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(tokens.SPACE_4)
        self.picker = CompactDropdown(
            [ChoiceOption(value, value) for value in ids], current)
        self.picker.changed.connect(self._on_pick)
        row.addWidget(self.picker, 1)
        self._rename = IconButton(
            text="Rename", tooltip="Rename this container id",
            accessible_name="Rename container")
        self._rename.clicked.connect(self._on_rename_clicked)
        row.addWidget(self._rename, 0)
        layout.addLayout(row)

        self._edit = _InlineIdEdit(
            "", placeholder="new-id",
            max_length=schema.CONTAINER_ID_MAX_LENGTH)
        self._edit.changed.connect(self._on_submitted)
        self._edit.cancelled.connect(self.end_rename)
        self._edit.hide()
        layout.addWidget(self._edit)

        self._message = InlineMessage("", "danger")
        self._message.hide()
        layout.addWidget(self._message)

    def set_current(self, current: str) -> None:
        """Follow another selected container without emitting a pick."""
        self._current = str(current)
        if not self._editing:
            self.picker.set_value(self._current)

    # ── edit mode ───────────────────────────────────────────────────────────
    def is_editing(self) -> bool:
        return self._editing

    def begin_rename(self) -> None:
        self._editing = True
        self._message.hide()
        self._edit.set_state("neutral")
        self._edit.setText(self._current)
        self._edit.show()
        self._edit.setFocus()
        self._edit.selectAll()
        self._rename.setText("Cancel")

    def end_rename(self) -> None:
        self._editing = False
        self._edit.setText(self._current)
        self._edit.hide()
        self._message.hide()
        self._rename.setText("Rename")

    def show_error(self, reason: str) -> None:
        text = str(reason or "")
        self._message.setText(text)
        self._message.setVisible(bool(text))
        self._edit.set_state("error" if text else "neutral", text)

    # ── signals ─────────────────────────────────────────────────────────────
    def _on_pick(self, value: str) -> None:
        self._current = str(value)
        self.picked.emit(self._current)

    def _on_rename_clicked(self) -> None:
        if self._editing:
            self.end_rename()
        else:
            self.begin_rename()

    def _on_submitted(self, text: str) -> None:
        if not self._editing:
            return
        self.rename_requested.emit(str(text))


# ─── editor ─────────────────────────────────────────────────────────────────


class ThemePropertyEditor(QWidget):
    """Edits the raw v2 theme document with schema-aware controls."""

    theme_changed = pyqtSignal(dict)
    #: Request only: the Designer tab owns the actual selected container.
    container_selected = pyqtSignal(str)
    #: Request only: the Group page's own dropdown chose another trunk.
    group_selected = pyqtSignal(str)
    #: Request only: the Animations panel target follows this block.
    block_selected = pyqtSignal(str)

    def __init__(self, parent=None, *, text_only: bool = False):
        super().__init__(parent)
        # The Stage's right bar mounts a second instance in text-only mode:
        # one text style for the selected container, with the Body block
        # folded in under Layout. The barrel keeps the same document and the
        # same row builders, so the two panels cannot drift.
        self._text_only = bool(text_only)
        self._empty = False
        #: A group is selected: the content page is hidden, not rebuilt, so
        #: going back to a container restores every row exactly as it was.
        self._content_hidden = False
        self._document: Optional[ThemeDocument] = None
        self._doc: dict = {}
        #: The renderer's painted rects (design px), overlay-only. Never
        #: written to the document; preservation uses them so a point change
        #: keeps the box exactly where it is painted (grown state included).
        self._painted_rects: dict[str, tuple] = {}
        #: Members the renderer paints nothing for, forwarded with the rects.
        self._renderer_empty: dict[str, bool] = {}
        self._container_index = 0
        self._selected_group = ""
        self._block = "text"
        self._loaded = False
        self._loading = True
        self._palette = _palette_pairs()
        self._borders = _shared_names("borders")
        self._shadows = _shared_names("shadows")
        #: Path → numeric control, for wiring sibling limits after a rebuild.
        self._field_widgets: dict[tuple, QWidget] = {}

        root = QVBoxLayout(self)
        # PANEL_PAD is the grid origin the tiered page counts from: a Tier-1
        # heading starts at x=8 and its text sits one gutter right of that.
        # Everything below reads ui.theme_kit.panel_layout, never these numbers.
        root.setContentsMargins(PANEL_PAD, 8, PANEL_PAD, 8)
        root.setSpacing(6)
        choices = [ChoiceOption("canvas", "Canvas"),
                   ChoiceOption("container", "Container"),
                   ChoiceOption("group", "Group")]
        self._pages = SegmentedToggle(choices, "canvas")
        self._pages.changed.connect(self._on_page)
        root.addWidget(self._pages)
        if self._text_only:
            # No page switch: this panel always shows the selected
            # container's text style.
            self._pages.hide()

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        # The lane is reserved and painted here too, not only by the app-wide
        # filter and stylesheet: at 240 px the difference between the token's
        # 8 px bar and the platform default (14 px) is the difference between
        # the block page reflowing and growing a horizontal bar, so the panel
        # has to behave the same in a bare test app as it does at runtime.
        reserve_scrollbar_lane(self._scroll, horizontal=False)
        self._scroll.setStyleSheet(
            "QScrollArea, QWidget { background: transparent; }"
            + tokens.scrollbar_qss())
        self._host = QWidget(self._scroll)
        self._layout = QVBoxLayout(self._host)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(6)
        self._scroll.setWidget(self._host)
        root.addWidget(self._scroll, 1)

        self._note = QLabel("")
        self._note.setWordWrap(True)
        self._note.setStyleSheet(f"color: {tokens.WARNING}; font-size: 11px;")
        root.addWidget(self._note)

        self._loading = False
        self._rebuild()

    # ── public API ──────────────────────────────────────────────────────────
    def bind_document(self, document: ThemeDocument,
                      selected_id: Optional[str] = None) -> None:
        """Share the tab's document; this panel only renders and requests edits."""
        if self._document is document:
            self._load_snapshot(document.snapshot(), selected_id)
            return
        if self._document is not None:
            try:
                self._document.changed.disconnect(self._on_document_changed)
                self._document.replaced.disconnect(self._on_document_replaced)
            except (TypeError, RuntimeError):
                pass
        self._document = document
        document.changed.connect(self._on_document_changed)
        document.replaced.connect(self._on_document_replaced)
        self._load_snapshot(document.snapshot(), selected_id, first=True)

    def load_theme(self, theme: dict, selected_id: Optional[str] = None) -> None:
        """Standalone load (tests); the tab uses ``bind_document`` instead."""
        if self._document is None:
            self.bind_document(ThemeDocument(theme), selected_id)
            return
        self._loading = True
        try:
            self._document.replace(
                theme if isinstance(theme, dict) else {}, source=self)
            self._load_snapshot(self._document.snapshot(), selected_id)
        finally:
            self._loading = False

    def set_painted_rects(self, rects: Optional[dict]) -> None:
        """The renderer's painted rects, as the Stage already stores them.

        Overlay-only: they never enter the document. A point change solves
        against them so the box stays where it is painted, grown state
        included, instead of only where the nominal layout puts it.
        """
        clean: dict[str, tuple] = {}
        for cid, shape in (rects or {}).items():
            if isinstance(shape, (tuple, list)) and len(shape) == 4:
                try:
                    clean[str(cid)] = tuple(float(v) for v in shape)
                except (TypeError, ValueError):
                    continue
        self._painted_rects = clean

    def set_renderer_empty(self, empty: Optional[dict]) -> None:
        """Members the renderer paints nothing for, as the Stage knows them.

        Overlay-only, like the painted rects: the group box must match the
        frame the operator sees.
        """
        self._renderer_empty = ({str(k): bool(v) for k, v in empty.items()}
                                if isinstance(empty, dict) else {})

    def preview_snapshot(self, theme: dict) -> None:
        """A live drag frame: update Position fields in place, no writes.

        The Stage previews geometry without a document write, so the X/Y
        boxes would otherwise wait for the release. Only bound values are
        set (``emit=False``); no row is created or destroyed.
        """
        if self._loading or not self._loaded or self._position is None:
            return
        if not isinstance(theme, dict):
            return
        self._doc = copy.deepcopy(theme)
        self._loading = True
        try:
            self._sync_position()
        finally:
            self._loading = False

    def _load_snapshot(self, theme: dict,
                       selected_id: Optional[str] = None,
                       *, first: Optional[bool] = None) -> None:
        """Load a read-model snapshot without resetting the visible page."""
        first = (not self._loaded) if first is None else first
        current = self.container_id()
        self._empty = False
        self._loading = True
        try:
            self._doc = copy.deepcopy(theme) if isinstance(theme, dict) else {}
            ids = self._container_ids()
            wanted = selected_id if selected_id in ids else (
                current if current in ids else (ids[0] if ids else ""))
            self._container_index = ids.index(wanted) if wanted in ids else 0
            allowed = list(schema.BLOCK_IDS)
            if first or self._block not in allowed:
                self._block = "text" if "text" in allowed else (
                    allowed[0] if allowed else "body")
            self._loaded = True
        finally:
            self._loading = False
        self._rebuild()

    def _on_document_changed(self, _paths, source) -> None:
        """Refresh bound widgets after a document edit, without rebuilding.

        WHAT: rebind only the rows whose stored path changed; keep the visible
        page, selection and row visibility exactly as they were.
        WHY: the left panel and the stage text panel share one document. A leaf
        edit in one used to rebuild the other from scratch, recreating about
        twenty widgets and growing RSS on every keystroke.
        RULES: position edits rebind Position rows, group edits rebind group
        rows, autosize leaf edits rebind those leaves, and `text_align`
        rebinds that chip group; structural edits still rebuild the page. Edits made by this editor are ignored.
        INVARIANT: stored values, revision counts and row visibility are
        unchanged; rebinding uses emit=False and is idempotent.
        PERF: one snapshot and one pass over bound widgets; zero new widgets.
        SEE: tests/test_polish_autosize_characterization.py;
        tests/test_s7b_min_model.py; tests/test_polish_justify_alignment.py.
        """
        if source is self:
            return
        if self._loading:
            return
        if self._loaded and all(
                len(path) >= 3 and path[0] == "containers"
                and path[2] == "position"
                for path in (_paths or ())):
            # A position edit (a drag commit, a tie, an offset) changes one
            # container's position object: rebind the Position rows only.
            # Rebuilding the whole page here made every other bound editor
            # recreate ~30 widgets for one number.
            self._doc = self._document.snapshot()
            self._loading = True
            try:
                self._sync_position()
            finally:
                self._loading = False
            # A tie can create or remove a group entry, so the list follows in
            # the same revision.
            self._sync_group_selector()
            return
        if self._page() == "group" and self._loaded:
            # Keyed rebind: a group edit changes one style row, so only that
            # bound widget is refreshed. The page is not rebuilt.
            self._doc = self._document.snapshot()
            if self._selected_group not in self.document_group_ids():
                self._selected_group = ""
            self._loading = True
            try:
                for widget, spec, path in self._bound_widgets:
                    if tuple(path)[:1] == ("groups",):
                        self._set_widget_value(widget, spec, self._get(path))
            finally:
                self._loading = False
            self._sync_group_selector()
            return
        if self._loaded and (_paths or ()) and all(
                self._is_keyed_rebind_leaf(path) for path in _paths):
            # WHAT: rebind autosize + Justify leaves on the other editor.
            # WHY: the stage text panel used to recreate ~20 widgets for one edit.
            # RULES: only keyed leaves are eligible; any other path rebuilds.
            # INVARIANT: value, revision, rendered output + visibility unchanged;
            #       rebinding never emits a write.
            # PERF: one snapshot, one keyed pass, zero newly created widgets.
            # SEE: tests/test_polish_autosize_characterization.py;
            #       tests/test_polish_justify_alignment.py.
            self._doc = self._document.snapshot()
            wanted = {tuple(path) for path in _paths}
            prefixes = set()
            for path in _paths:
                p = tuple(path)
                if len(p) >= 5 and p[2] == "blocks" and p[3] == "text":
                    prefixes.add(p[:4])
                elif len(p) == 3 and p[0] == "containers":
                    prefixes.add(p[:2])
            self._loading = True
            try:
                for widget, spec, path in self._bound_widgets:
                    if tuple(path) in wanted:
                        self._set_widget_value(widget, spec, self._get(path))
                for prefix in prefixes:
                    self._refresh_autosize(prefix)
            finally:
                self._loading = False
            return
        self._load_snapshot(self._document.snapshot())

    @staticmethod
    def _is_keyed_rebind_leaf(path) -> bool:
        """True when a leaf can rebind without rebuilding the page.

        WHAT: includes existing autosize keys plus Text style `text_align`.
        WHY: discrete style edits, including Justify, should update one chip,
        not recreate every Font, Box, Effects and Layout widget.
        RULES: only a single rendered value changes; structure still rebuilds.
        INVARIANT: emitted value and revision count are identical.
        PERF: one keyed pass over bound widgets; zero newly created widgets.
        SEE: tests/test_polish_justify_alignment.py.
        """
        p = tuple(path)
        return (ThemePropertyEditor._is_autosize_leaf(p)
                or (len(p) == 5 and p[0] == "containers"
                    and p[2] == "blocks" and p[3] == "text"
                    and p[4] == "text_align"))

    @staticmethod
    def _is_autosize_leaf(path) -> bool:
        """True for a stored autosize leaf path; all other paths rebuild.

        WHAT: classify a changed path as an autosize subparameter leaf.
        WHY: a keyed rebind is only safe when no structure or unrelated row
        can change.
        RULES: text leaves are size, min_size, autosize, autosize_order and
        max_lines; container leaves are autosize, grow_order, max_width and
        max_height, each directly under containers[i].
        INVARIANT: pure function of the path, no document access.
        PERF: constant-time membership tests.
        SEE: docs/POLISH_autosize_interaction.md.
        """
        p = tuple(path)
        if len(p) == 5 and p[0] == "containers" and p[2] == "blocks" \
                and p[3] == "text":
            return p[4] in ("size", "min_size", "autosize", "autosize_order",
                            "max_lines")
        if len(p) == 3 and p[0] == "containers":
            return p[2] in ("autosize", "grow_order", "max_width", "max_height")
        return False

    def _on_document_replaced(self, source) -> None:
        if self._loading:
            return
        self._painted_rects = {}
        self._load_snapshot(self._document.snapshot())

    def get_theme(self) -> dict:
        if self._document is not None:
            return self._document.snapshot()
        return copy.deepcopy(self._doc)

    def set_field(self, dotted: str, value: Any) -> None:
        """Programmatic edit (tests, presets, Stage 3 hooks)."""
        path = tuple(int(part) if part.isdigit() else part
                     for part in str(dotted).split("."))
        self._write(path, value)
        self._after_edit(path[-1] if path else "")

    def field_paths(self) -> list[str]:
        return [".".join(str(part) for part in path)
                for path in self._current_paths()]

    def show_empty(self) -> None:
        """Show that the Stage has no selection (empty-canvas click)."""
        self._empty = True
        self._rebuild()

    def content_hidden(self) -> bool:
        return bool(self._content_hidden)

    def set_content_hidden(self, hidden: bool) -> None:
        """Hide every content parameter for a group selection, no rebuild.

        The page keeps its built rows and values; only the scroll content's
        visibility changes, so selecting a container again restores the exact
        same rows (Prompt P3 item 3).
        """
        hidden = bool(hidden)
        if hidden == self._content_hidden:
            return
        self._content_hidden = hidden
        self._scroll.setVisible(not hidden)

    def container_id(self) -> str:
        if self._empty:
            return ""
        containers = self._containers()
        if 0 <= self._container_index < len(containers):
            container = containers[self._container_index]
            if isinstance(container, dict):
                return str(container.get("id", ""))
        return ""

    def set_selected_container(self, container_id: str) -> None:
        """Follow the tab's single selection without emitting it back."""
        if not container_id:
            self.show_empty()
            return
        for index, container in enumerate(self._containers()):
            if isinstance(container, dict) and \
                    str(container.get("id", "")) == container_id:
                was_empty = self._empty
                self._empty = False
                if index == self._container_index and not was_empty:
                    return
                if (not was_empty and self._text_prefixes
                        and (self._text_only or self._page() == "text")):
                    # Prompt J: the text page is built once; only the values
                    # and type-specific row visibility change.
                    self._rebind_text(index)
                    return
                if (not was_empty and not self._text_only
                        and self._page() == "container"
                        and self._container_prefixes
                        and self._container_structure(index)
                        == self._container_structure(self._container_index)):
                    self._rebind_container(index)
                    return
                self._container_index = index
                if self._text_only or self._page() == "container":
                    self._rebuild()
                return

    def set_selected_group(self, trunk_id: str) -> None:
        """Open the Group panel for a trunk, without emitting a selection.

        The panel is keyed by trunk id: renaming a container rewrites the
        stored style key, so this selection stays valid across a rename.
        """
        trunk = str(trunk_id or "")
        if trunk not in self.document_group_ids():
            trunk = ""
        if trunk == self._selected_group:
            return
        self._selected_group = trunk
        if self._page() == "group":
            if not trunk:
                self._pages.set_value("container")
                self._on_page("container")
                return
            # The group page's rows are built once. Selection repoints the
            # mutable group prefix and re-reads each bound value in place.
            self._loading = True
            try:
                for prefix in self._container_prefixes:
                    if prefix[:1] == ["groups"]:
                        prefix[1] = trunk
                for widget, spec, path in self._bound_widgets:
                    if tuple(path)[:1] == ("groups",):
                        path[1] = trunk
                        self._set_widget_value(widget, spec, self._get(path))
                # Share background is stored on the trunk container, so its
                # mutable prefix follows the group selection too (Prompt O).
                index = self._trunk_index()
                if self._group_bg is not None and index is not None:
                    self._group_bg["prefix"][1] = int(index)
                # The Position section edits the selected group's trunk; keep
                # that pointer in step or an edit lands on the old trunk.
                self._position_group_trunk = trunk
                if self._position is not None:
                    self._sync_position()
            finally:
                self._loading = False
            self._sync_group_background()
            self._sync_group_selector()

    def document_group_ids(self) -> list[str]:
        if self._document is not None:
            return self._document.group_ids()
        from ui.widgets.theme_designer import container_geometry as geometry
        groups = geometry.nested_groups(self._containers())
        return [trunk for trunk, members in groups.items() if len(members) > 1]

    def _trunk_index(self) -> Optional[int]:
        """The container index of the selected group's trunk."""
        trunk = str(self._selected_group or "")
        for index, container in enumerate(self._containers()):
            if isinstance(container, dict) \
                    and str(container.get("id", "")) == trunk:
                return index
        return None

    def _add_group_selector(self, section: PropertySection) -> None:
        """A dropdown of every group, so the page can switch without leaving."""
        selector = CompactDropdown([], self._selected_group, variant="field")
        row = PropertyRow("Group", selector, label_width=76, full_width=True)
        row.set_help_key("groups.pick")
        row.set_disclosure(False, reserve=True)
        section.add_row(row)
        self._group_selector = selector
        selector.changed.connect(self._on_group_selector_changed)
        self._sync_group_selector()

    def _sync_group_selector(self) -> None:
        selector = self._group_selector
        if selector is None:
            return
        options = []
        for trunk in self.document_group_ids():
            # Prompt Q4/B: clear name from the trunk's display name; no
            # repeated "name · trunk". Group style stays keyed by trunk id;
            # stored data is not changed.
            options.append(ChoiceOption(trunk, self._group_display_name(trunk)))
        value = self._selected_group
        if value and value not in [option.value for option in options]:
            options.append(ChoiceOption(value, value))
        selector.set_options(options, value=value)

    def _group_display_name(self, trunk: str) -> str:
        style = self._group_style(trunk)
        style_name = str(style.get("name") or "").strip()
        trunk_label = trunk
        for container in self._containers():
            if isinstance(container, dict) and \
                    str(container.get("id", "")) == str(trunk):
                trunk_label = str(container.get("label") or
                                  container.get("name") or trunk)
                break
        # A stored group name that is just the trunk id is not a clear name.
        base = style_name if (style_name and style_name != str(trunk)) \
            else trunk_label
        if base.lower().endswith("group"):
            return base
        return f"{base} group"

    def _on_group_selector_changed(self, trunk: str) -> None:
        if self._loading:
            return
        trunk = str(trunk or "")
        if not trunk or trunk == self._selected_group:
            return
        self.set_selected_group(trunk)
        self.group_selected.emit(trunk)

    def selected_block(self) -> str:
        return self._block

    def set_selected_block(self, block: str) -> None:
        """Follow the Animations panel target.

        There is no Blocks page any more; the text style lives in the Stage's
        bar. The target is still remembered for the animation panel's own
        path, but it never moves this panel.
        """
        allowed = list(schema.BLOCK_IDS)
        if block not in allowed:
            return
        self._block = block

    # ── document access ─────────────────────────────────────────────────────
    def _container_ids(self) -> list[str]:
        return [str(c.get("id", "")) for c in self._containers()
                if isinstance(c, dict)]

    def _containers(self) -> list:
        containers = self._doc.get("containers")
        if isinstance(containers, list):
            return containers
        if isinstance(containers, dict):
            return list(containers.values())
        return []

    def _container(self) -> dict:
        containers = self._doc.setdefault("containers", [])
        if not isinstance(containers, list):
            containers = []
            self._doc["containers"] = containers
        while len(containers) <= self._container_index:
            containers.append({"id": "main", "blocks": {}})
        if not isinstance(containers[self._container_index], dict):
            containers[self._container_index] = {"id": "main", "blocks": {}}
        return containers[self._container_index]

    def _get(self, path: tuple) -> Any:
        node: Any = self._doc
        for key in path:
            if isinstance(key, int):
                if not isinstance(node, list) or key >= len(node):
                    return None
                node = node[key]
            else:
                if not isinstance(node, dict):
                    return None
                node = node.get(key)
        return node

    def _write(self, path: tuple, value: Any) -> None:
        if not path:
            return
        if self._document is not None:
            self._document.set(tuple(path), value, source=self)
            self._doc = self._document.snapshot()
            return
        if path[0] == "containers" and len(path) >= 2:
            self._container()
        node: Any = self._doc
        for key in path[:-1]:
            if isinstance(key, int):
                if not isinstance(node, list):
                    return
                while len(node) <= key:
                    node.append({})
                node = node[key]
            else:
                if not isinstance(node, dict):
                    return
                child = node.get(key)
                if child is None:
                    child = {}
                    node[key] = child
                elif not isinstance(child, (dict, list)):
                    child = {}
                    node[key] = child
                node = child
        leaf = path[-1]
        if isinstance(node, dict):
            if value is None:
                node.pop(leaf, None)
            else:
                node[leaf] = value

    # ── page building ───────────────────────────────────────────────────────
    def _prefix(self) -> tuple:
        if self._page() == "canvas":
            return ("canvas",)
        if self._page() == "group":
            return ("groups", self._selected_group)
        if self._page() == "container":
            return ("containers", self._container_index)
        return ("containers", self._container_index, "blocks", "text")

    def _page(self) -> str:
        if self._text_only:
            return "text"
        return self._pages.value() or "canvas"

    def _on_page(self, _value: str) -> None:
        self._rebuild()

    def _rebuild(self) -> None:
        while self._layout.count():
            item = self._layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                # deleteLater alone leaves the old page parented and visible
                # until the event loop deletes it, so it paints over the new
                # page. Unparent and hide now, delete afterwards.
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        self._field_widgets = {}
        #: Rows this page built. Alignment uses this registry so nested
        #: subparameters share the page grid without reaching into widgets
        #: another editor owns (SplitEditor). Filtered to the mounted rows.
        self._page_rows: list[PropertyRow] = []
        #: Shadow row → which of the two it is. Exactly one is visible at a
        #: time, following the container background (docs §3, decision 3).
        self._shadow_rows: dict[str, PropertyRow] = {}
        #: The Position section's controls; None when that page is not mounted.
        self._position: Optional[dict] = None
        #: Container size leaves → field and row, for the Min/Max/Width rules.
        self._size_fields: dict[str, NumberField] = {}
        self._size_rows: dict[str, PropertyRow] = {}
        self._identity: Optional[_ContainerIdentity] = None
        self._type_pills = None
        self._type_controls = {}
        self._group_bg: Optional[dict] = None
        self._group_selector: Optional[Any] = None
        #: Text page only: mutable bindings rebound on selection (Prompt J).
        self._bound_paths: list[list] = []
        self._bound_widgets: list[tuple[QWidget, dict, list]] = []
        self._bound_rows: dict[tuple, QWidget] = {}
        self._sides_fields: list[tuple[Any, Any, dict]] = []
        self._text_prefixes: list[list] = []
        self._container_prefixes: list[list] = []
        self._type_pills: Optional[Any] = None
        self._type_controls: dict[str, Any] = {}
        self._text_verse_section: Optional[PropertySection] = None
        self._text_none_note: Optional[QLabel] = None
        self._text_split_section: Optional[PropertySection] = None
        self._autosize_caption = None
        self._grow_caption: Optional[QLabel] = None
        self._autosize_section: Optional[PropertySection] = None
        self._split_editor: Optional[SplitEditor] = None
        self._split_prefix: Optional[list] = None
        self._split_builder: Optional[Any] = None
        page = self._page()
        if self._empty:
            self._layout.addWidget(self._note_label(
                "No container selected. Click one on the Stage or in the "
                "containers list."))
        elif page == "canvas":
            self._add_specs(CANVAS_SPECS, ("canvas",))
            self._add_slide_options()
        elif page == "container":
            prefix = ["containers", self._container_index]
            self._container_prefixes = [prefix]
            self._add_container_layout(CONTAINER_LAYOUT, prefix)
            self._wire_size_fields(prefix)
            self._refresh_container_shadow_state()
        elif page == "group":
            prefix = ["groups", self._selected_group]
            self._container_prefixes = [prefix]
            self._add_container_layout(GROUP_LAYOUT, prefix, panel="group")
        else:
            self._build_text_page()
        self._layout.addStretch(1)
        self._layout.activate()
        self._align_page_rows()
        self._refresh_size_markers()
        self._note.setText(self._content_warnings())

    def _build_text_page(self) -> None:
        """The Stage bar's text style for the selected container.

        Built once for every content type, with the type-specific rows
        hidden, so selecting another container only rebinds values (Prompt J).
        The Body block has no place of its own: its layout values (align, gap,
        padding) move under *Layout* here and keep their stored paths
        (``blocks.body.*``), so no file migration is involved.
        """
        prefix = ["containers", self._container_index, "blocks", "text"]
        self._text_prefixes.append(prefix)
        self._text_none_note = self._note_label(
            "This container shows no text. The stored text style is "
            "kept and returns when the type changes.")
        self._layout.addWidget(self._text_none_note)
        # S1: text parameters grouped into collapsible PropertySections,
        # same component/behaviour as the left pane. No row is added or
        # dropped; only which section it sits in changes.
        text_specs = block_specs("text")
        used = set()
        for title, key, leaves, expanded in TEXT_SECTIONS:
            specs = [s for s in text_specs if _text_spec_key(s) in leaves]
            used.update(id(s) for s in specs)
            if key == "text.box":
                boxed = []
                for original in specs:
                    spec = copy.deepcopy(original)
                    if spec.get("kind") == "sides":
                        spec["minimum"] = 0
                        spec["maximum"] = 200
                        if spec.get("base") == "padding":
                            spec["units"] = ["px"]
                        else:
                            spec["units"] = ["px", "em"]
                    boxed.append(spec)
                specs = boxed
            sec = self._add_text_section(title, key, specs, prefix, expanded)
            if key == "text.font":
                self._autosize_section = sec
                self._autosize_specs = specs
        leftovers = [s for s in text_specs if id(s) not in used
                     and s["kind"] != "note"]
        if leftovers:  # safety: never silently drop a row
            self._add_text_section("Other", "text.other", leftovers, prefix,
                                   False)
        if "text" in schema.SPLIT_BLOCKS:
            self._add_split_editor(prefix)
        self._add_text_layout_section()
        # Verse numbers are a sub-style of the verse text. It is built for
        # every content type and hidden when the type is not `verse`, so a
        # verse -> translation selection needs no rebuild.
        verse_expanded = panel_state.is_open(
            "container", "Verse numbers", default=True)
        section = PropertySection("Verse numbers", state_key="Verse numbers",
                                  expanded=verse_expanded)
        section.expanded_changed.connect(self._on_group_toggled)
        verse_built = [False]

        def build_verse() -> None:
            if verse_built[0]:
                return
            verse_built[0] = True
            for spec in VERSE_NUM_SPECS:
                self._add_container_item(section, spec, prefix)

        if verse_expanded:
            build_verse()
        else:
            section.expanded_changed.connect(
                lambda _k, is_open: build_verse() if is_open else None)
        self._layout.addWidget(section)
        self._text_verse_section = section
        self._sync_text_type_rows()

    def _add_text_section(self, title: str, key: str, specs: list,
                          prefix: list, expanded_default: bool) -> PropertySection:
        """S1: one collapsible PropertySection; rows built lazily on open.

        Reuses the left pane's section component; open/closed state is
        remembered per section key (panel_state) across containers/tabs.
        """
        expanded = panel_state.is_open("container", key,
                                       default=expanded_default)
        section = PropertySection(title, state_key=key, expanded=expanded)
        section.expanded_changed.connect(self._on_group_toggled)
        built = [False]

        def build() -> None:
            if built[0]:
                return
            built[0] = True
            self._add_specs(specs, prefix, section=section)

        if expanded:
            build()
        else:
            section.expanded_changed.connect(
                lambda _k, is_open: build() if is_open else None)
        self._layout.addWidget(section)
        return section

    def _sync_text_type_rows(self) -> None:
        """Show the rows that belong to the selected container's type.

        The page is uniform on purpose (Prompt J): verse has a Verse numbers
        section, `none` hides every style row, and every other type shows the
        same rows. Keeping this in one place means selection never rebuilds.
        The Verse numbers section is also gated on the container's
        `show_verse_numbers` switch (absent means on), so its rows only
        appear when the number itself is shown.
        """
        content_type = str(self._get(
            ("containers", self._container_index, "type"))
            or schema.CONTENT_TYPE_DEFAULT)
        spec = content_types.get_or_none(content_type)
        is_none = spec.box_only
        if self._text_none_note is not None:
            self._text_none_note.setVisible(is_none)
        for index in range(self._layout.count()):
            widget = self._layout.itemAt(index).widget()
            if widget is None or widget is self._text_none_note:
                continue
            widget.setVisible(not is_none)
        if self._text_verse_section is not None:
            verse_on = self._get(
                ("containers", self._container_index, "show_verse_numbers"))
            self._text_verse_section.setVisible(
                not is_none and spec.verse_numbers
                and (True if verse_on is None else bool(verse_on)))
        self._refresh_autosize(("containers", self._container_index,
                                "blocks", "text"))

    def _rebind_text(self, index: int) -> None:
        """Point the existing text rows at another container (no rebuild)."""
        if not self._text_prefixes:
            return
        previous_index = self._container_index
        self._loading = True
        try:
            self._container_index = int(index)
            for prefix in self._text_prefixes:
                prefix[1] = self._container_index
            for path in self._bound_paths:
                if len(path) > 1 and path[0] == "containers":
                    path[1] = self._container_index
            if previous_index != self._container_index:
                # Keep keyed row registration on the selected container.
                for key in list(self._bound_rows):
                    if (len(key) > 1 and key[0] == "containers"
                            and key[1] == previous_index):
                        self._bound_rows[(key[0], self._container_index,
                                          *key[2:])] = self._bound_rows.pop(key)
            for widget, spec, path in self._bound_widgets:
                self._set_widget_value(widget, spec, self._get(path))
            for widget, prefix, spec in self._sides_fields:
                self._reload_sides(widget, prefix, spec)
            self._sync_text_type_rows()
            self._sync_text_split()
            self._note.setText(self._content_warnings())
        finally:
            self._loading = False
        if previous_index != self._container_index:
            self._align_page_rows()

    def _container_structure(self, index: int) -> tuple[bool, bool]:
        """Rows that are conditional on group membership, not values.

        A shared-background member replaces its paint rows with a note and a
        group root gains group-background rows, so those selections still
        rebuild. Everything else in the container page is uniform.
        """
        containers = self._containers()
        if not (0 <= index < len(containers)) or not isinstance(
                containers[index], dict):
            return (False, False)
        cid = str(containers[index].get("id", ""))
        # Group-background rows are built (hidden) for every container, so
        # only a shared-background member's note substitutes for paint rows.
        return (bool(self._shared_root_for(cid)), False)

    def _rebind_container(self, index: int) -> None:
        """Point the existing container rows at another container."""
        previous = self._container_index
        self._loading = True
        try:
            self._container_index = int(index)
            for prefix in self._container_prefixes:
                prefix[1] = self._container_index
            for path in self._bound_paths:
                if len(path) > 1 and path[0] == "containers":
                    path[1] = self._container_index
            for widget, spec, path in self._bound_widgets:
                if spec.get("kind") == "bool" and tuple(spec.get("path", ())) == ("autosize",):
                    self._set_widget_value(widget, spec,
                                           bool((self._get(tuple(path)[:-1]) or {}).get("autosize")))
                else:
                    self._set_widget_value(widget, spec, self._get(path))
            if self._identity is not None:
                self._identity.set_current(self.container_id())
            self._sync_type_block()
            self._sync_position()
            self._sync_group_background()
            self._refresh_container_shadow_state()
            self._refresh_size_markers()
            self._note.setText(self._content_warnings())
        finally:
            self._loading = False
        if previous != self._container_index:
            self._align_page_rows()

    def _make_font_dropdown(self, initial: str) -> QWidget:
        widget = CompactDropdown([], None, searchable=True)
        self._set_font_value(widget, initial)
        return widget

    def _set_font_value(self, widget: QWidget, initial: str) -> None:
        """Select first family; add '(not installed)' extra; never rewrite.

        INTENDED: `inherit` is a real stored value for sub-styles such as the
        verse number, so it gets a plain Inherit choice instead of the
        '(not installed)' label. Other families keep the existing behavior.
        """
        first, tail = _font_stack_parts(initial)
        widget._font_tail = tail  # fallback tail preserved on pick
        widget._font_original = initial
        installed = _installed_families()
        options = []
        if str(first or "").strip().lower() == "inherit":
            options.append(ChoiceOption("inherit", "Inherit"))
        elif first and first not in installed:
            options.append(ChoiceOption(first, first + " (not installed)"))
        options.extend(ChoiceOption(fam, fam) for fam in installed)
        widget.set_options(options, value=first or None, emit=False)

    def _set_widget_value(self, widget: QWidget, spec: dict,
                          initial: Any) -> None:
        """Load one bound widget without emitting a change.

        WHAT: show a stored value in its editor control.
        WHY: keyed rebinds and page loads must not write the document back.
        RULES: each spec kind has one conversion; emit=False on set_value.
        INVARIANT: applying the same value twice gives the same control state
        and emits no change signal.
        PERF: one conversion and one setter call per widget; no rebuild.
        SEE: tests/test_polish_autosize_characterization.py;
        docs/POLISH_autosize_interaction.md.
        """
        kind = spec["kind"]
        if kind == "style_chips":
            widget.set_value(list(initial or ()))
            return
        if kind == "transform_chips":
            widget.set_value(str(initial or "original").lower())
            return
        if initial is None and kind == "float":
            initial = self._float_default(spec)
        if kind in ("int", "float"):
            value = initial
        elif kind in ("length", "length_null"):
            value = _length_text(initial)
        elif kind == "bool":
            leaf = str(spec.get("path", [""])[-1] or "")
            value = (schema.effective_visible(initial) if leaf == "visible"
                     else bool(initial))
        elif kind == "opacity":
            value = round(schema.effective_opacity(initial) * 100)
        elif kind == "enum":
            options = spec.get("options") or []
            value = initial if initial in options else (
                options[0] if options else "")
        elif kind in ("text", "font"):
            value = str(initial or "")
        elif kind == "outline":
            value = str(initial or "none")
        elif kind in ("border", "shadow", "shadow_no_shared", "backdrop"):
            value = initial or "none"
        elif kind in ("color", "paint"):
            value = str(initial or "")
        else:
            value = initial
        if kind == "font_family":
            self._set_font_value(widget, str(initial or ""))
            return
        if hasattr(widget, "set_value"):
            try:
                widget.set_value(value, emit=False)
            except TypeError:
                widget.set_value(value)
        elif hasattr(widget, "setText"):
            widget.setText(str(value))

    def _sync_text_split(self) -> None:
        """Keep the lazy Split editor aligned with the selected container."""
        section = self._text_split_section
        prefix = self._split_prefix
        if section is None or prefix is None:
            return
        split = self._split_value(prefix)
        section.set_expanded(isinstance(split, dict))
        if isinstance(split, dict) and self._split_editor is None:
            if self._split_builder is not None:
                self._split_builder()
            return
        if self._split_editor is not None:
            self._split_editor.set_value(split if isinstance(split, dict)
                                        else None)

    def _add_text_layout_section(self) -> None:
        """Body's align/gap, folded into the text style.

        The rows read and write ``blocks.body.*`` exactly as before; only the
        place they are shown changed. The text box is what they position, so
        they belong with the text. Box padding lives in Box.
        """
        prefix = ["containers", self._container_index, "blocks", "body"]
        self._text_prefixes.append(prefix)
        expanded = panel_state.is_open("container", "Layout", default=True)
        section = PropertySection("Layout", state_key="Layout",
                                  expanded=expanded)
        section.expanded_changed.connect(self._on_group_toggled)
        specs = [spec for spec in block_specs("body")
                 if spec["kind"] != "note"
                 and not (spec["kind"] == "sides"
                          and spec.get("base") == "padding")]
        built = [False]

        def build() -> None:
            if built[0]:
                return
            built[0] = True
            self._add_specs(specs, prefix, section=section)
            section.add_widget(self._note_label(
                "Align places the text inside the container."))

        if expanded:
            build()
        else:
            section.expanded_changed.connect(
                lambda _k, is_open: build() if is_open else None)
        self._layout.addWidget(section)

    def _align_page_rows(self) -> None:
        """Align the page's rows to the widest label, nesting included."""
        rows = []
        for row in self._page_rows:
            try:
                if row.parent() is not None and not row._full_width:
                    rows.append(row)
            except RuntimeError:
                # A rebuilt page deleted the underlying widget.
                continue
        self._page_rows = rows
        if not rows:
            return
        width = max(row.required_label_width() for row in rows)
        for row in rows:
            row.set_label_column_width(width)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._align_page_rows()

    def _add_split_editor(self, prefix: list) -> None:
        block = self._get(prefix)
        animation = block.get("animation") if isinstance(block, dict) else None
        split = animation.get("split") if isinstance(animation, dict) else None
        expanded = isinstance(split, dict)
        section = PropertySection("Split", expanded=expanded)
        self._layout.addWidget(section)
        self._text_split_section = section
        self._split_prefix = prefix

        def build() -> None:
            """Construct the editor on first expand (Prompt J lazy body)."""
            if self._split_editor is not None:
                return
            self._split_built_for = self._container_index
            value = self._split_value(prefix)
            editor = SplitEditor(
                value, palette=self._palette,
                defaults=schema.split_defaults(),
                unit_labels=("First line", "Rest"),
            )
            editor.changed.connect(
                lambda new, p=prefix: self._write_split(p, new))
            section.add_widget(editor)
            self._split_editor = editor

        def on_expanded(_key: str, is_open: bool) -> None:
            if is_open:
                build()
            self._on_group_toggled(_key, is_open)

        section.expanded_changed.connect(on_expanded)
        self._split_builder = build
        if expanded:
            build()

    def _split_value(self, prefix: list) -> Any:
        block = self._get(prefix)
        animation = block.get("animation") if isinstance(block, dict) else None
        split = animation.get("split") if isinstance(animation, dict) else None
        return split if isinstance(split, dict) else None

    def _write_split(self, prefix: tuple, value: Any) -> None:
        block = (self._document.get(prefix) if self._document is not None
                 else self._get(prefix))
        if not isinstance(block, dict):
            return
        animation = copy.deepcopy(block.get("animation"))
        if not isinstance(animation, dict):
            animation = {}
        if value is None:
            animation.pop("split", None)
        else:
            current = animation.get("split")
            unknown = {}
            if isinstance(current, dict):
                unknown = {key: item for key, item in current.items()
                           if key not in ("by", "stagger_ms", "first", "rest",
                                          "look")}
            animation["split"] = {**unknown, **dict(value)}
        self._write([*prefix, "animation"], animation or None)
        self._after_edit("split")

    # ── container page (tiered) ────────────────────────────────────────────
    # Tier 1 headings are PropertySections, Tier 2 parameters are rows and
    # Tier 3 subparameters live in a ParamGroup body. The rules are in
    # docs/PANEL_ORGANIZATION.md; this builder only follows the spec tree.
    def _add_container_layout(self, layout: list[dict], prefix: tuple, *,
                              panel: str = "container") -> None:
        for entry in layout:
            key = str(entry.get("state_key") or entry["group"])
            section = PropertySection(
                entry["group"], state_key=key, tiered=True,
                expanded=panel_state.is_open(panel, key,
                                             default=entry.get("expanded",
                                                               True)))
            if panel == "group":
                section.expanded_changed.connect(
                    self._on_group_panel_toggled)
            else:
                section.expanded_changed.connect(self._on_group_toggled)
            if entry.get("builder") == "position":
                self._add_position_rows(section, prefix)
            elif entry.get("builder") == "group_position":
                # C1: shared Position builder, group subject (was
                # _add_group_position_rows).
                self._add_position_rows(section, prefix, subject="group",
                                        trunk=str(self._selected_group or ""))
            elif entry.get("builder") == "group_background":
                self._add_group_background_rows(section, self._trunk_index())
            for spec in entry.get("rows") or []:
                self._add_container_item(section, spec, prefix)
            self._layout.addWidget(section)

    def _add_container_item(self, section: PropertySection, spec: dict,
                            prefix: tuple) -> None:
        kind = spec["kind"]
        if kind == "note":
            note = self._note_label(spec.get("text", ""))
            section.add_widget(note)
            if spec.get("id") == "grow_caption":
                self._grow_caption = note
            return
        if kind == "container_identity":
            row = self._identity_row()
            row.set_disclosure(False, reserve=True)
            section.add_row(row)
            return
        if kind == "content_type":
            self._add_type_block(section, prefix)
            return
        if kind == "group_selector":
            self._add_group_selector(section)
            return
        # A member of a group that shares its background paints none of its
        # own: say where the look comes from instead of offering dead controls
        # (docs/PANEL_ORGANIZATION.md, round 7).
        leaf_name = str(spec["path"][-1]) if spec.get("path") else ""
        share_root = ("" if self._page() == "group"
                      else self._shared_root_for(self.container_id()))
        if share_root and leaf_name in ("container_background", "border",
                                        "box_shadow", "backdrop_filter"):
            section.add_widget(self._note_label(
                f"Background comes from {share_root}, which shares it across "
                "the group."))
            return

        path = self._joined_path(prefix, spec["path"])
        initial = self._get(path)
        if initial is None and kind == "float":
            initial = self._float_default(spec)
        if kind == "bool" and spec["path"] == ("autosize",):
            # S3b: container autosize shows EFFECTIVE value; not rewritten.
            initial = bool((self._get(prefix) or {}).get("autosize"))
        widget = self._make(spec, initial, path)
        if widget is None:
            return
        row = PropertyRow(spec["label"], widget, label_width=76,
                          full_width=self._stacked(spec, widget))
        row.set_help_key(help_key_for(prefix, spec))
        _keep_effects_tip(row, row.help_key())
        if isinstance(widget, OutlineField):
            row.set_reset_above(True)
            row.add_label_control(widget.switch())
        self._bind(widget, path, spec)
        self._field_widgets[tuple(path)] = widget
        if isinstance(widget, NumberField):
            self._field_widgets[tuple(path)] = widget
        leaf = str(spec["path"][-1])
        if leaf in _SIZE_LEAVES:
            self._size_rows[leaf] = row

        sub = spec.get("sub") or []
        if sub:
            state_key = str(spec.get("state_key")
                            or ".".join(str(part) for part in spec["path"]))
            group = ParamGroup(
                row, state_key=state_key,
                expanded=panel_state.is_open(
                    "container", state_key,
                    default=bool(spec.get("expanded", False))))
            group.expanded_changed.connect(self._on_group_toggled)
            for child in sub:
                self._add_container_sub(group, child, prefix)
            section.add_widget(group)
        else:
            # Keep the empty chevron gutter so every parameter label starts
            # at the same x (docs/PANEL_ORGANIZATION.md §2).
            row.set_disclosure(False, reserve=True)
            section.add_row(row)
        if not row._full_width:
            self._page_rows.append(row)
        self._register_container_row(row, leaf, path)

    def _add_container_sub(self, group: ParamGroup, spec: dict,
                           prefix: tuple) -> None:
        path = self._joined_path(prefix, spec["path"])
        widget = self._make(spec, self._get(path), path)
        if widget is None:
            return
        row = PropertyRow(spec["label"], widget, label_width=76,
                          full_width=self._stacked(spec, widget))
        row.set_help_key(help_key_for(prefix, spec))
        _keep_effects_tip(row, row.help_key())
        if isinstance(widget, OutlineField):
            row.set_reset_above(True)
            row.add_label_control(widget.switch())
        group.add_row(row)
        row.set_disclosure(False, reserve=True)
        self._bind(widget, path, spec)
        self._field_widgets[tuple(path)] = widget
        if isinstance(widget, NumberField):
            self._field_widgets[tuple(path)] = widget
        leaf = str(spec["path"][-1])
        if leaf in _SIZE_LEAVES:
            self._size_rows[leaf] = row
        if not row._full_width:
            self._page_rows.append(row)
        self._register_container_row(row, leaf, path)

    @staticmethod
    def _stacked(spec: dict, widget: QWidget) -> bool:
        """Whether the control sits under its label (docs §2, alignment).

        Number fields and small toggles stay in the shared value column;
        dropdowns, colour/paint boxes, text inputs and the compound border,
        shadow and identity controls need the whole width.
        """
        return bool(spec.get("full", False)) or isinstance(widget, ChipSelect) \
            or spec["kind"] in _STACKED_KINDS

    def _identity_row(self) -> PropertyRow:
        ids = self._container_ids() or ["main"]
        index = min(max(self._container_index, 0), len(ids) - 1)
        control = _ContainerIdentity(ids, ids[index])
        control.picked.connect(self._on_container_pick)
        control.rename_requested.connect(self._on_container_rename)
        self._identity = control
        row = PropertyRow("Container", control, label_width=76,
                          full_width=True)
        row.set_help_key("containers.identity")
        return row

    # ── content type (round 7) ──────────────────────────────────────────────
    def _add_type_block(self, section: PropertySection, prefix: list) -> None:
        """The five type pills and every type-specific row, built once.

        All three variants are built once and only the chosen one is shown,
        so selecting another container never rebuilds this block (Prompt J).
        One small block: every option is visible, the chosen pill is lit and
        the others are dimmed. At the 240 px sidebar the five labels wrap to
        two rows inside the same block (ChipSelect's own flow layout); there
        is no dropdown and no popover.
        """
        current = content_types.get_or_none(str(
            self._get(self._joined_path(prefix, ("type",)))
            or schema.CONTENT_TYPE_DEFAULT)).id
        # The registry is the only list: a type registered later appears
        # here with no edit to this file.
        pills = ChipSelect(
            [ChoiceOption(spec.id, spec.label)
             for spec in content_types.all_types()], current)
        pills.set_accessible_label("Container type")
        self._type_pills = pills
        row = PropertyRow("Type", pills, label_width=76, full_width=True)
        row.set_help_key("containers.type")
        row.set_disclosure(False, reserve=True)
        section.add_row(row)
        _connect(pills, lambda *_a: self._on_content_type_changed(
            str(_widget_value(pills) or "")))

        holder = QWidget(section)
        holder_layout = QVBoxLayout(holder)
        holder_layout.setContentsMargins(0, 0, 0, 0)
        holder_layout.setSpacing(6)
        slot_path = self._joined_path(prefix, ("slot",))
        edit = TextInput(str(self._get(slot_path) or schema.SLOT_DEFAULT))
        slot_row = PropertyRow("Slot", edit, label_width=76, full_width=True)
        slot_row.set_help_key("containers.slot")
        slot_row.set_disclosure(False, reserve=True)
        holder_layout.addWidget(slot_row)
        _connect(edit, lambda *_a: self._write_and_refresh(
            slot_path, str(_widget_value(edit) or "").strip()
            or schema.SLOT_DEFAULT, "slot"))
        slot_note = self._note_label(
            "The operator text slot this container shows. Two custom "
            "containers can name different slots.")
        holder_layout.addWidget(slot_note)

        verse_path = self._joined_path(prefix, ("show_verse_numbers",))
        stored = self._get(verse_path)
        switch = Switch(True if stored is None else bool(stored))
        verse_row = PropertyRow("Verse nums", switch, label_width=76)
        verse_row.set_help_key("containers.show_verse_numbers")
        verse_row.set_disclosure(False, reserve=True)
        holder_layout.addWidget(verse_row)
        _connect(switch, lambda *_a: self._write_and_refresh(
            verse_path, bool(_widget_value(switch)), "show_verse_numbers"))
        verse_note = self._note_label(
            "Verse number styling is part of the verse text: Text tab, "
            "Verse numbers section.")
        holder_layout.addWidget(verse_note)

        none_note = self._note_label(
            "This container shows no text. Its background, border, "
            "shadow, position and group still render.")
        holder_layout.addWidget(none_note)
        self._type_controls = {
            "slot_row": slot_row, "slot_note": slot_note, "slot": edit,
            "verse_row": verse_row, "verse_note": verse_note,
            "verse": switch, "none_note": none_note,
        }
        section.add_widget(holder)
        self._sync_type_block()

    def _sync_type_block(self) -> None:
        """Show the chosen type's rows and reload their values."""
        controls = self._type_controls
        if self._type_pills is None or not controls:
            return
        prefix = self._container_prefixes[0] if self._container_prefixes \
            else ["containers", self._container_index]
        current = content_types.get_or_none(str(
            self._get(self._joined_path(prefix, ("type",)))
            or schema.CONTENT_TYPE_DEFAULT))
        self._type_pills.set_value(current.id)
        controls["slot_row"].setVisible(current.slot)
        controls["slot_note"].setVisible(current.slot)
        controls["verse_row"].setVisible(current.verse_numbers)
        controls["verse_note"].setVisible(current.verse_numbers)
        controls["none_note"].setVisible(current.box_only)
        controls["slot"].setText(str(
            self._get(self._joined_path(prefix, ("slot",)))
            or schema.SLOT_DEFAULT))
        stored = self._get(self._joined_path(
            prefix, ("show_verse_numbers",)))
        controls["verse"].set_value(True if stored is None else bool(stored))

    def _write_and_refresh(self, path: tuple, value: Any, key: str) -> None:
        """One document write, then the editor's usual validation refresh."""
        if self._loading:
            return
        self._write(path, value)
        self._after_edit(key)

    def _on_content_type_changed(self, value: str) -> None:
        """Type is one undo step and never touches style or position."""
        if self._loading:
            return
        value = content_types.get_or_none(value).id
        path = ("containers", self._container_index, "type")
        if self._get(path) == value:
            return
        self._write(path, value)
        self._after_edit("type")
        self._sync_type_block()

    def _content_warnings(self) -> str:
        """Say when the theme carries no container for a content type.

        Only the types the Scripture payload provides warn: `none` is a
        decision, and custom slots are the operator's to fill.
        """
        types = {str(c.get("type") or content_types.NONE)
                 for c in self._containers() if isinstance(c, dict)}
        missing = [spec.label for spec in content_types.provided_by(
            content_types.SCRIPTURE) if spec.id not in types]
        if not missing:
            return ""
        noun = "container" if len(missing) == 1 else "containers"
        return ("This theme has no " + noun + " for " + ", ".join(missing)
                + ".")

    def _shared_root_for(self, container_id: str) -> str:
        """The group root whose shared background covers this container.

        Empty for the root itself (it authors the mat) and for any container
        outside a group that shares its background.
        """
        cid = str(container_id or "")
        if not cid:
            return ""
        containers = self._containers()
        members = geometry.group_members(containers, cid)
        if len(members) <= 1 or members[0] == cid:
            return ""
        root = next((c for c in containers
                     if isinstance(c, dict)
                     and str(c.get("id", "")) == members[0]), None)
        if isinstance(root, dict) and root.get("group_background") is True:
            return members[0]
        return ""

    def _add_group_background_rows(self, section: PropertySection,
                                   trunk_index: Optional[int] = None) -> None:
        """Share the group's look, with optional padding.

        Prompt O: the controls moved from the container Position section to the
        Group page, but the values are still stored on the **trunk container**
        (``group_background``, ``group_padding``, ``group_padding_px``), so no
        file migration is involved. ``trunk_index`` is the mutable container
        index the group page currently points at.
        """
        if trunk_index is not None:
            prefix = ["containers", int(trunk_index)]
        else:
            prefix = (self._container_prefixes[0]
                      if self._container_prefixes else list(self._prefix()))
        share = Switch(bool(self._get(
            self._joined_path(prefix, ("group_background",)))))
        stored_pad = self._get(
            self._joined_path(prefix, ("group_padding",)))
        pad = Switch(False if stored_pad is None else bool(stored_pad))
        value = self._get(
            self._joined_path(prefix, ("group_padding_px",)))
        pad_px = NumberField(
            schema.GROUP_PADDING_DEFAULT if value is None else value,
            integer=True, minimum=0, maximum=400, label="Group padding")

        share_row = PropertyRow("Share background", share, label_width=76)
        pad_row = PropertyRow("Padding", pad, label_width=76, full_width=True)
        px_row = PropertyRow("Pad px", pad_px, label_width=76)
        share_row.set_help_key("groups.group_background")
        pad_row.set_help_key("groups.group_padding")
        px_row.set_help_key("groups.group_padding_px")
        for row in (share_row, pad_row, px_row):
            row.set_disclosure(False, reserve=True)
            section.add_row(row)
        self._page_rows.append(share_row)
        self._page_rows.append(pad_row)
        self._page_rows.append(px_row)
        self._group_bg = {
            "prefix": prefix, "share": share, "pad": pad, "px": pad_px,
            "share_row": share_row, "pad_row": pad_row, "px_row": px_row,
        }

        def sync_visible() -> None:
            # On the Group page the selected trunk always has members.
            on = bool(share.value())
            pad_row.setVisible(on)
            px_row.setVisible(on and bool(pad.value()))

        def on_share(checked: bool) -> None:
            self._write_and_refresh(
                self._joined_path(prefix, ("group_background",)),
                bool(checked), "group_background")
            sync_visible()

        def on_pad(checked: bool) -> None:
            self._write_and_refresh(
                self._joined_path(prefix, ("group_padding",)),
                bool(checked), "group_padding")
            sync_visible()

        def on_px(*_a) -> None:
            number = pad_px.numeric_value()
            self._write_and_refresh(
                self._joined_path(prefix, ("group_padding_px",)),
                None if number is None else int(number), "group_padding_px")

        _connect(share, on_share)
        _connect(pad, on_pad)
        _connect(pad_px, on_px)
        sync_visible()
        return sync_visible

    def _sync_group_background(self) -> None:
        controls = self._group_bg
        if controls is None:
            return
        prefix = controls["prefix"]
        controls["share"].set_value(bool(self._get(
            self._joined_path(prefix, ("group_background",)))))
        stored_pad = self._get(self._joined_path(prefix, ("group_padding",)))
        controls["pad"].set_value(
            False if stored_pad is None else bool(stored_pad))
        value = self._get(self._joined_path(prefix, ("group_padding_px",)))
        controls["px"].set_value(
            schema.GROUP_PADDING_DEFAULT if value is None else value)
        on = bool(controls["share"].value())
        controls["pad_row"].setVisible(on)
        controls["px_row"].setVisible(on and bool(controls["pad"].value()))

    def _note_label(self, text: str) -> QLabel:
        note = QLabel(str(text))
        note.setWordWrap(True)
        note.setStyleSheet(
            f"color: {tokens.TEXT_MUTED}; font-size: 11px; "
            "background: transparent;")
        return note

    def _on_group_toggled(self, state_key: str, expanded: bool) -> None:
        """Remember a heading or disclosure state in the saved UI state."""
        panel_state.remember("container", state_key, expanded)

    def _on_group_panel_toggled(self, state_key: str, expanded: bool) -> None:
        panel_state.remember("group", state_key, expanded)

    def _register_container_row(self, row: PropertyRow, leaf: str,
                                path: Any = None) -> None:
        """Remember the rows whose visibility follows another control.

        S8: the row itself is what conditional switches hide, so it must be
        reachable by path. Falling back to the control's parent hid the box
        and left its label behind.
        """
        if path is not None:
            self._bound_rows[tuple(path)] = row
        role = {"box_shadow": "container", "border_shadow": "border"}.get(leaf)
        if role:
            self._shadow_rows[role] = row

    # ── Position (pin model) ────────────────────────────────────────────────
    # One pin per container: a point of its own box, placed on the canvas. The
    # rules are in docs/PANEL_ORGANIZATION.md §3; the arithmetic lives in
    # container_geometry (Python) and _modelPosition (both JS renderers).
    # Prompt Q4/D: nine-point labels identical to `_CANVAS_POINT_LABELS`.
    _POINT_LABELS = (
        ("top_left", "Top left"), ("top", "Top center"),
        ("top_right", "Top right"), ("left", "Middle left"),
        ("center", "Center"), ("right", "Middle right"),
        ("bottom_left", "Bottom left"), ("bottom", "Bottom center"),
        ("bottom_right", "Bottom right"),
    )
    #: Prompt O: the nine canvas targets, named in full for the Edge controls.
    #: Order is fixed: Top left, Top center, Top right, Middle left, Center,
    #: Middle right, Bottom left, Bottom center, Bottom right.
    _CANVAS_POINT_LABELS = (
        ("top_left", "Top left"), ("top", "Top center"),
        ("top_right", "Top right"), ("left", "Middle left"),
        ("center", "Center"), ("right", "Middle right"),
        ("bottom_left", "Bottom left"), ("bottom", "Bottom center"),
        ("bottom_right", "Bottom right"),
    )
    _EDGE_LABELS = (("top", "Top"), ("bottom", "Bottom"),
                    ("left", "Left"), ("right", "Right"))

    def _add_position_rows(self, section: PropertySection,
                           prefix: tuple, subject: str = "container",
                           trunk: str = "") -> None:
        """Q7c-1: shared Position builder; `subject`="container"|"group"."""
        """Mode switch, align grid, canvas target and pin coordinates.

        Canvas mode (Prompt O): the Align grid alone names the canvas point
        **and** the matching container point, so there is no second Point
        dropdown. Edge mode with a canvas target names a nine-point canvas
        point plus X/Y; Edge mode with a container target is the tie. The
        section writes ``position.mode``/``canvas``/``edge`` as one object, so
        every edit — including a mode switch — is a single change.
        """
        mode = SegmentedToggle([ChoiceOption("canvas", "Canvas"),
                                ChoiceOption("edge", "Edge")], "canvas")
        grid = AnchorPicker("top_left", allow_fill=False, dormant=True,
                            accessible_name="Align position")
        point = CompactDropdown(
            [ChoiceOption(value, label)
             for value, label in self._CANVAS_POINT_LABELS],
            "top_left", variant="field")
        canvas_point = CompactDropdown(
            [ChoiceOption(value, label)
             for value, label in self._CANVAS_POINT_LABELS],
            "top_left", variant="field")
        low, high = schema.POSITION_LIMITS
        x_field = NumberField(0, minimum=low, maximum=high, step=1,
                              label="Pin x")
        y_field = NumberField(0, minimum=low, maximum=high, step=1,
                              label="Pin y")
        # Tie rows (Prompt P/Q4): target is canvas or another container;
        # `targetPoint` is the point on the target; X/Y carry both axes.
        tie = CompactDropdown(
            [ChoiceOption(schema.POSITION_TARGET_DEFAULT, "Canvas")],
            schema.POSITION_TARGET_DEFAULT, variant="field")
        target_point = CompactDropdown(
            [ChoiceOption(value, label) for value, label in self._POINT_LABELS],
            "top_left", variant="field")
        marker = self._note_label("")

        rows: dict[str, PropertyRow] = {}

        def add(label: str, control: QWidget, *, full: bool = False,
                key: str) -> None:
            row = PropertyRow(label, control, label_width=76,
                              full_width=full)
            row.set_help_key(
                ("groups" if subject == "group" else "containers")
                + ".position." + key)
            # Keep the empty chevron gutter so labels share one left edge.
            row.set_disclosure(False, reserve=True)
            section.add_row(row)
            if not full:
                self._page_rows.append(row)
            rows[key] = row

        add("Mode", mode, full=True, key="mode")
        # A note, not a control: it has no row chrome and never takes width
        # from the fields (docs/PANEL_ORGANIZATION.md §2).
        section.add_widget(marker)
        add("Tie to", tie, full=True, key="tie")
        add("Align", grid, key="align")
        add("Point", point, full=True, key="point")
        add("Canvas point", canvas_point, full=True, key="canvas_point")
        add("X", x_field, key="x")
        add("Y", y_field, key="y")
        add("Target point", target_point, full=True, key="target_point")

        self._position_subject = subject
        self._position_group_trunk = trunk
        self._position = {"mode": mode, "grid": grid, "point": point,
                          "canvas_point": canvas_point, "x": x_field,
                          "y": y_field, "tie": tie,
                          "target_point": target_point,
                          "marker": marker, "rows": rows, "section": section}
        mode.changed.connect(self._on_position_mode)
        grid.activated.connect(self._on_position_align)
        point.changed.connect(self._on_position_point)
        canvas_point.changed.connect(self._on_position_canvas_point)
        tie.changed.connect(self._on_position_tie)
        target_point.changed.connect(self._on_position_target_point)
        x_field.changed.connect(lambda value: self._on_position_xy("x", value))
        y_field.changed.connect(lambda value: self._on_position_xy("y", value))
        for field in (x_field, y_field):
            field.preview.connect(self._preview_position)
        self._sync_position()

    def _canvas_extents(self) -> tuple[float, float]:
        return (schema.canvas_axis(self._doc, "width"),
                schema.canvas_axis(self._doc, "height"))

    def _group_box_state(self) -> Optional[dict]:
        """The group's virtual box: its rect and canvas nine-point payload.

        A group has no stored position any more, so the Canvas grid is derived
        from the resolved (painted when known) group box: the cell whose point
        coincides with the matching canvas point, else a top-left pin.
        """
        trunk = self._position_container_id()
        containers = [c for c in self._containers() if isinstance(c, dict)]
        canvas_size = self._canvas_extents()
        styles = self._styles()
        scene = geometry.resolve_scene(containers, canvas_size, styles=styles)
        for cid, shape in self._painted_rects.items():
            scene[cid] = {"x": shape[0], "y": shape[1],
                          "width": shape[2], "height": shape[3]}
        layout = geometry.any_group_layout(containers, canvas_size, trunk,
                                           styles=styles)
        # INVARIANT: the same frame the Stage draws: renderer-empty members
        # are excluded, forwarded by the tab with the painted rects.
        rect = geometry.group_rect_from_scene(
            scene, layout, trunk, use_scene=True,
            exclude=self._renderer_empty)
        if rect is None:
            return None
        payload = None
        stored = self._group_style(trunk).get("canvas")
        if isinstance(stored, dict) and stored:
            origin = geometry.resolve_origin(
                {"mode": "canvas", "canvas": stored}, float(rect["width"]),
                float(rect["height"]), canvas_size)
            # The stored referent is the truth only while the box is where it
            # says: a drag of the group (not the grid) makes it stale, and the
            # derived state below takes over.
            if abs(origin[0] - float(rect["x"])) <= 1.0 \
                    and abs(origin[1] - float(rect["y"])) <= 1.0:
                payload = dict(stored)
        if payload is None:
            payload = {"aligned": None, "anchor": "top_left",
                       "x": _clean_number(rect["x"]),
                       "y": _clean_number(rect["y"])}
            for point in geometry.FRACTIONS:
                fx, fy = geometry.fractions(point)
                px = float(rect["x"]) + fx * float(rect["width"])
                py = float(rect["y"]) + fy * float(rect["height"])
                if abs(px - fx * canvas_size[0]) <= 0.5 \
                        and abs(py - fy * canvas_size[1]) <= 0.5:
                    payload.update({"aligned": point, "anchor": point,
                                    "offsets": True, "x": 0, "y": 0})
                    break
        return {"rect": rect, "width": float(rect["width"]),
                "height": float(rect["height"]), "canvas": payload}

    def _write_group_box(self, canvas: dict) -> None:
        """Store the group referent and put the group box on it, one revision.

        The referent (``groups.<trunk>.canvas``) is the group's equivalent of
        a container's ``position.canvas``: the grid and X/Y read it back. The
        box is placed by translating the trunk, so members keep their geometry.
        """
        state = self._group_box_state()
        if state is None or self._document is None:
            return
        trunk = self._position_container_id()
        index = self._index_of(trunk)
        canvas_size = self._canvas_extents()
        origin_x, origin_y = geometry.resolve_origin(
            {"mode": "canvas", "canvas": canvas}, state["width"],
            state["height"], canvas_size)
        edits = [(("groups", trunk, "canvas"), dict(canvas))]
        delta_x = origin_x - float(state["rect"]["x"])
        delta_y = origin_y - float(state["rect"]["y"])
        if index >= 0 and (abs(delta_x) >= 0.01 or abs(delta_y) >= 0.01):
            # Position only: the trunk moves, every member follows its tie.
            container = copy.deepcopy(self._position_container())
            geometry.apply_position(
                container, float(state["rect"]["x"]) + delta_x,
                float(state["rect"]["y"]) + delta_y, canvas_size,
                self._containers())
            edits.append((("containers", index, "position"),
                          container.get("position")))
        self._document.set_many(edits, source=self)
        self._doc = self._document.snapshot()
        if self._painted_rects and (delta_x or delta_y):
            # The renderer's rects are one paint old. A move shifts every member
            # by the same delta, so the local copy is shifted too: the stored
            # referent then validates against the box we just placed, instead
            # of showing the previous cell for one click.
            self._painted_rects = {
                cid: (shape[0] + delta_x, shape[1] + delta_y,
                      shape[2], shape[3])
                for cid, shape in self._painted_rects.items()}
        self._after_edit("position")

    def _position_container_id(self) -> str:
        """The container the Position section edits.

        A group is edited through its lead container (its trunk): the one tie
        tree places the group, so there is no second payload to keep in sync.
        """
        if getattr(self, "_position_subject", "container") == "group":
            return str(self._position_group_trunk or self._selected_group
                       or self.container_id())
        return self.container_id()

    def _index_of(self, container_id: str) -> int:
        for index, container in enumerate(self._containers()):
            if isinstance(container, dict) and \
                    str(container.get("id", "")) == str(container_id):
                return index
        return -1

    def _position_container(self) -> dict:
        index = self._index_of(self._position_container_id())
        if index < 0:
            return {}
        container = self._get(("containers", index))
        return container if isinstance(container, dict) else {}

    def _pos_prefix(self) -> tuple:
        return ("containers", self._index_of(self._position_container_id()),
                "position")

    def _position_payload(self) -> dict:
        position = self._position_container().get("position")
        return dict(position) if isinstance(position, dict) else {}

    def _styles(self) -> dict:
        """The document's group styles (empty when none are stored)."""
        if self._document is not None:
            return self._document.groups()
        groups = self._doc.get("groups")
        return groups if isinstance(groups, dict) else {}

    def _group_style(self, trunk: str) -> dict:
        style = self._styles().get(str(trunk or ""))
        return style if isinstance(style, dict) else {}

    def _position_state(self) -> dict:
        """Active mode, both payloads, the live rectangle, for the controls.

        Legacy positions have no payload: they are presented as a top-left pin
        at the rectangle they render today. Nothing is stored until an edit.
        A group subject reads its trunk container, the only payload a group
        has.
        """
        container = self._position_container()
        canvas_size = self._canvas_extents()
        containers = [c for c in self._containers() if isinstance(c, dict)]
        container_id = str(container.get("id", ""))
        styles = self._styles()
        errors: dict = {}
        scene = (geometry.resolve_scene(containers, canvas_size, styles=styles,
                                        errors=errors)
                 if containers else {})
        rect = (scene.get(container_id)
                or geometry.container_rect(container, canvas_size))
        position = container.get("position")
        model = geometry.position_model(position)
        if model is not None:
            canvas = dict(model.get("canvas") or {})
            edge = dict(model.get("edge") or {})
            mode = str(model.get("mode") or "canvas")
        else:
            canvas = {"aligned": None, "anchor": "top_left",
                      "x": _clean_number(rect["x"]),
                      "y": _clean_number(rect["y"])}
            edge = {"anchor": "top_left", "edge": "left",
                    "d": _clean_number(rect["x"]), "unit": "px",
                    "target": schema.POSITION_TARGET_DEFAULT}
            mode = "canvas"
        canvas.setdefault("aligned", None)
        canvas.setdefault("anchor", "top_left")
        canvas.setdefault("x", 0)
        canvas.setdefault("y", 0)
        edge.setdefault("anchor", "top_left")
        edge.setdefault("edge", "left")
        edge.setdefault("d", 0)
        edge.setdefault("unit", "px")
        edge.setdefault("target", schema.POSITION_TARGET_DEFAULT)
        target = str(edge.get("target") or schema.POSITION_TARGET_DEFAULT)
        tied = mode == "edge" and target != schema.POSITION_TARGET_DEFAULT
        return {"mode": mode, "canvas": canvas, "edge": edge, "rect": rect,
                "width": float(rect["width"]),
                "height": float(rect["height"]),
                "id": container_id, "containers": containers, "scene": scene,
                "count": len(containers), "target": target, "tied": tied,
                "targetPoint": (edge.get("targetPoint")
                                or edge.get("anchor") or "top_left"),
                "axis": str(edge.get("axis") or "x"),
                "tie_error": errors.get(container_id, "")}

    def _apply_position_locks(self, ui: dict, state: dict) -> None:
        """Quiet caption for a group subject; nothing is locked any more.

        A group is positioned through its lead container, so the rows are the
        container's rows and stay enabled.
        """
        subject = getattr(self, "_position_subject", "container")
        caption = ("Positions the group frame; X and Y describe the frame."
                   if subject == "group" else "")
        if caption and (ui["marker"].text() == ""
                        or not ui["marker"].isVisible()):
            ui["marker"].setText(caption)
            ui["marker"].setVisible(True)

    def _tie_target_rect(self, state: dict,
                         target: str) -> Optional[dict]:
        """The rect the resolver uses for a tie target.

        A container target is its scene rect; a group target is the padded
        group box, built from the same scene and the same group layout the
        Stage uses. The renderer's painted rects win when present, so the
        inverse solves against the box that is actually painted.
        """
        target = str(target or "")
        scene = dict(state["scene"])
        for cid, shape in self._painted_rects.items():
            scene[cid] = {"x": shape[0], "y": shape[1],
                          "width": shape[2], "height": shape[3]}
        if str(state["edge"].get("targetKind") or "container") == "group":
            containers = state["containers"]
            canvas = self._canvas_extents()
            layout = geometry.any_group_layout(containers, canvas, target,
                                               styles=self._styles())
            return geometry.group_rect_from_scene(
                scene, layout, target, use_scene=True)
        return scene.get(target)

    def _preserved_rect(self, state: dict) -> dict:
        """The rect a preserving edit must keep: painted when known."""
        shape = self._painted_rects.get(str(state["id"]))
        if shape is None:
            return state["rect"]
        return {"x": shape[0], "y": shape[1],
                "width": shape[2], "height": shape[3]}

    def _write_position(self, *, canvas: Optional[dict] = None,
                        edge: Optional[dict] = None,
                        mode: Optional[str] = None,
                        preserve: bool = False) -> None:
        """Write the whole position object: one path, one change.

        ``preserve`` is for a control that changes what X/Y mean (my point,
        tie to, target, mode, canvas point): the container's current resolved
        rect is kept and X/Y are recalculated through
        :func:`geometry.position_from_rect`, the inverse of the one resolver.
        The tie target is re-pinned in the same revision when the tie changed
        its placement, so no container moves.
        """
        state = self._position_state()
        position = self._position_payload()
        position["mode"] = mode or str(position.get("mode") or "canvas")
        position["canvas"] = dict(state["canvas"] if canvas is None else canvas)
        position["edge"] = dict(state["edge"] if edge is None else edge)
        if preserve:
            target = str(position["edge"].get("target")
                         or schema.POSITION_TARGET_DEFAULT)
            target_rect = None
            if target != schema.POSITION_TARGET_DEFAULT:
                target_rect = self._tie_target_rect(state, target)
            position = geometry.position_from_rect(
                position, self._preserved_rect(state), self._canvas_extents(),
                target_rect=target_rect)
        pos_prefix = self._pos_prefix()
        edits = [(pos_prefix, position)]
        if preserve:
            edits.extend(self._target_repin(state, position))
        if self._document is not None:
            self._document.set_many(edits, source=self)
            self._doc = self._document.snapshot()
        else:
            for path, value in edits:
                self._write(path, value)
        self._after_edit("position")

    def _target_repin(self, state: dict, position: dict) -> list[tuple]:
        """Keep the tie target where it renders when the tie changes it.

        A lone container with group padding is placed by its padded mat; the
        moment a tie gives it a branch it is a trunk placed by its own box, so
        it would move by the padding. The target is re-pinned in the same
        revision, so creating or removing a tie moves no container.
        """
        edge = position.get("edge")
        target_id = str((edge or {}).get("target") or "")
        if not target_id or target_id == schema.POSITION_TARGET_DEFAULT:
            return []
        source_index = self._index_of(str(state["id"]))
        target_index = self._index_of(target_id)
        if target_index < 0 or target_index == source_index:
            return []
        old = state["scene"].get(target_id)
        if old is None:
            return []
        simulated = copy.deepcopy(self._containers())
        simulated[source_index]["position"] = copy.deepcopy(position)
        canvas = self._canvas_extents()
        new_scene = geometry.resolve_scene(simulated, canvas,
                                           styles=self._styles())
        now = new_scene.get(target_id)
        if now is None or all(
                abs(float(now[key]) - float(old[key])) <= 0.01
                for key in ("x", "y", "width", "height")):
            return []
        container = simulated[target_index]
        geometry.apply_position(container, float(old["x"]), float(old["y"]),
                                canvas, simulated)
        return [(("containers", target_index, "position"),
                 copy.deepcopy(container.get("position")))]

    def _sync_position(self) -> None:
        ui = self._position
        if ui is None:
            return
        state = self._position_state()
        canvas, edge = state["canvas"], state["edge"]
        mode = state["mode"]
        aligned = canvas.get("aligned")
        offset_mode = bool(canvas.get("offsets"))
        tied = bool(state["tied"])
        on_canvas = mode == "canvas"
        edge_canvas = mode == "edge" and not tied
        ui["mode"].set_value(mode)
        # The highlight is the stored referent, exactly like a container: no
        # cell for a free pin, the clicked cell after a placement.
        ui["grid"].set_value(aligned if aligned in geometry.FRACTIONS else "")
        # Canvas mode hides the Point control (Prompt O): the grid names both
        # points. Edge mode still reads `edge.anchor`.
        ui["point"].set_value(str(
            (edge.get("anchor") if not on_canvas else canvas.get("anchor"))
            or "top_left"))
        point_name, edge_x, edge_y = geometry.edge_canvas_values(
            edge, self._canvas_extents())
        ui["canvas_point"].set_value(str(point_name))
        if edge_canvas:
            # INTENDED: a group subject speaks group offsets here too, so
            # switching the tie target to Canvas does not change what X/Y
            # mean on the same page. The stored payload stays trunk based.
            _delta = self._group_pin_delta(
                state, str(edge.get("anchor") or "top_left"))
            shown_x, shown_y = edge_x + _delta[0], edge_y + _delta[1]
        elif aligned in geometry.FRACTIONS and not offset_mode:
            # A pre-Prompt-N aligned pin is derived from the canvas, so the
            # fields show where it sits now and follow a canvas resize
            # (docs §3). Offset payloads show the offsets themselves.
            ax, ay = geometry.fractions(aligned)
            width_total, height_total = self._canvas_extents()
            shown_x, shown_y = ax * width_total, ay * height_total
        else:
            shown_x, shown_y = canvas.get("x"), canvas.get("y")
        ui["x"].set_value(_clean_number(shown_x))
        ui["y"].set_value(_clean_number(shown_y))
        if tied:
            _scene_target = state["scene"].get(state["target"]) or {}
            _off_x, _off_y = geometry.tie_offsets(edge, _scene_target)
            _delta = self._group_pin_delta(
                state, str(edge.get("anchor") or "top_left"))
            ui["x"].set_value(_clean_number(_off_x + _delta[0]))
            ui["y"].set_value(_clean_number(_off_y + _delta[1]))
        if getattr(self, "_position_subject", "container") == "group" \
                and on_canvas:
            # The group's grid and offsets describe its virtual box, not the
            # trunk inside it.
            group = self._group_box_state()
            if group is not None:
                shown = group["canvas"]
                cell = shown.get("aligned")
                ui["grid"].set_value(cell if cell in geometry.FRACTIONS else "")
                ui["x"].set_value(_clean_number(shown.get("x")))
                ui["y"].set_value(_clean_number(shown.get("y")))
                canvas = shown
                aligned = canvas.get("aligned")
                offset_mode = bool(canvas.get("offsets"))
        rows = ui["rows"]
        rows["align"].setVisible(on_canvas)
        rows["point"].setVisible(not on_canvas)
        rows["canvas_point"].setVisible(edge_canvas)
        xy_visible = on_canvas or edge_canvas or tied
        rows["x"].setVisible(xy_visible)
        rows["y"].setVisible(xy_visible)
        # Caption only when it fits the shared label column; otherwise the
        # tooltip carries the sign convention (Prompt N).
        metrics = ui["x"].fontMetrics()
        caption_ok = max(metrics.horizontalAdvance("Offset X"),
                         metrics.horizontalAdvance("Offset Y")) <= 84
        labelled = offset_mode and on_canvas
        rows["x"].set_label(
            ("Offset X" if caption_ok else "X") if labelled else "X")
        rows["y"].set_label(
            ("Offset Y" if caption_ok else "Y") if labelled else "Y")
        hint = ("Offset from the canvas anchor; positive points inward"
                if labelled else "")
        ui["x"].setToolTip(hint)
        ui["y"].setToolTip(hint)
        # D1: legal targets only (exclusions enforced), groups listed;
        # `targetKind:"group"` stores trunk id. Single checker.
        options = [ChoiceOption(schema.POSITION_TARGET_DEFAULT, "Canvas")]
        legal = geometry.legal_targets(state["containers"], self._styles(),
                                       state["id"])
        for opt in legal:
            options.append(ChoiceOption(opt["id"], opt["label"]))
        target = state["target"]
        if target != schema.POSITION_TARGET_DEFAULT \
                and target not in [option.value for option in options]:
            # D1: a stored group target that stops being a group (or a
            # dangling target) stays visible so the marker has a subject;
            # rejected ones are excluded by legal_targets.
            stored_kind = "group"
            options.append(ChoiceOption(
                target, target,
                disabled_reason="not a legal target"))
        ui["tie"].set_options(options, value=target)
        ui["target_point"].set_value(str(state["targetPoint"]))
        ui["marker"].setText(
            "Tie not applied: " + state["tie_error"] if state["tie_error"]
            else "")
        ui["marker"].setVisible(bool(state["tie_error"]))
        rows["tie"].setVisible(not on_canvas and state["count"] > 1)
        rows["point"].set_label("My point" if tied else "Point")
        rows["target_point"].setVisible(tied)
        # Prompt P: no Direction toggle; X/Y cover both axes.
        self._apply_position_locks(ui, state)

    def _group_pin_delta(self, state: dict,
                         anchor: str) -> tuple[float, float]:
        """WHAT: the group point minus the trunk point for one anchor.

        WHY: a group tie is stored on the trunk, but the operator positions
        the group frame. The stored offset is trunk based; the X/Y boxes and
        the rope speak group based. This delta converts between them.
        RULES: zero for a container subject or when no group box resolves.
        Uses the same painted-when-known rects as the Stage.
        INVARIANT: the stored payload never changes because of this; it is a
        display and input conversion only.
        PERF: one group box resolve per call, on the edit path only.
        SEE: tests/test_group_tie_anchors.py.
        """
        if getattr(self, "_position_subject", "container") != "group":
            return (0.0, 0.0)
        group = self._group_box_state()
        if group is None:
            return (0.0, 0.0)
        fx, fy = geometry.fractions(anchor)
        rect = group["rect"]
        gx = float(rect["x"]) + fx * float(rect["width"])
        gy = float(rect["y"]) + fy * float(rect["height"])
        trunk = self._preserved_rect(state)
        cx = float(trunk["x"]) + fx * float(trunk["width"])
        cy = float(trunk["y"]) + fy * float(trunk["height"])
        return (gx - cx, gy - cy)

    def _position_pin(self, state: dict, anchor: str = "") -> tuple[float, float]:
        """The pin this container's position rule moves.

        Prompt O: a container's position places **its own box**, so the pin is
        always a point of this container's rectangle. The group box is derived
        by the resolver and is never positioned from here. The Group page
        shows the group-equivalent offsets through `_group_pin_delta`.
        """
        ax, ay = geometry.fractions(
            anchor or (state["edge"] if state["mode"] == "edge"
                       else state["canvas"]).get("anchor") or "top_left")
        rect = state["rect"]
        return (float(rect["x"]) + ax * state["width"],
                float(rect["y"]) + ay * state["height"])

    def _on_position_mode(self, mode: str) -> None:
        """Switch modes without moving the pin.

        Both payloads stay in the document, so switching back restores what
        the other mode held. The new mode is seeded from the rendered pin, so
        canvas → edge keeps x and edge → canvas keeps both axes.
        """
        if self._loading or self._position is None:
            return
        state = self._position_state()
        if mode == state["mode"]:
            return
        canvas = dict(state["canvas"])
        edge = dict(state["edge"])
        anchor = (canvas.get("anchor") if mode == "edge"
                  else edge.get("anchor")) or "top_left"
        pin_x, pin_y = self._position_pin(state, anchor)
        if mode == "edge":
            if str(edge.get("target") or schema.POSITION_TARGET_DEFAULT) \
                    != schema.POSITION_TARGET_DEFAULT:
                # A stored tie still owns the placement; switching back to
                # Edge restores it instead of reseeding from the canvas pin.
                self._write_position(edge=edge, mode="edge", preserve=True)
                return
            # Prompt O: seed the shared nine-point shape so the box does not
            # move — the top-left canvas point plus the pin's own coordinates.
            # The old four-edge keys are dropped, never left stale beside it.
            edge.pop("edge", None)
            edge.pop("d", None)
            edge.update({"anchor": anchor, "canvasPoint": "top_left",
                         "x": _clean_number(pin_x),
                         "y": _clean_number(pin_y), "unit": "px",
                         "target": schema.POSITION_TARGET_DEFAULT})
        else:
            # Canvas mode keeps the canvas anchor; x/y become signed offsets
            # that place the pin exactly where the box is now (Prompt N).
            canvas["anchor"] = anchor
            aligned = canvas.get("aligned")
            if aligned in geometry.FRACTIONS:
                alx, aly = geometry.fractions(aligned)
                width_total, height_total = self._canvas_extents()
                canvas["offsets"] = True
                canvas["x"] = _clean_number(
                    (pin_x - alx * width_total) * geometry.offset_sign(alx))
                canvas["y"] = _clean_number(
                    (pin_y - aly * height_total) * geometry.offset_sign(aly))
            else:
                canvas["x"] = _clean_number(pin_x)
                canvas["y"] = _clean_number(pin_y)
        self._write_position(canvas=canvas, edge=edge, mode=mode,
                             preserve=True)

    def _on_position_align(self, point: str) -> None:
        """The 3×3 grid names the canvas point **and** the matching box point.

        Prompt O removed the separate Point dropdown from Canvas mode, so one
        click sets both. Offsets start at zero, which is what makes the two
        points coincide. An older file whose stored point differed keeps
        rendering exactly as it did until this edit lands.

        A group is a box of its own: its grid uses the nine virtual group
        points and translates the trunk to put the group box there.
        """
        if self._loading:
            return
        # One path for both subjects: build the same referent payload, then
        # place it. A container is placed by the payload itself; a group also
        # moves its trunk so the group box lands on the cell.
        if getattr(self, "_position_subject", "container") == "group":
            state = self._group_box_state()
            if state is None:
                return
            canvas = dict(state["canvas"])
        else:
            canvas = dict(self._position_state()["canvas"])
        canvas.update({"aligned": point, "anchor": point, "offsets": True,
                       "x": 0, "y": 0})
        if getattr(self, "_position_subject", "container") == "group":
            self._write_group_box(canvas)
        else:
            # The click places the box point on the cell, exactly.
            self._write_position(canvas=canvas, mode="canvas")

    def _on_position_point(self, point: str) -> None:
        """Choosing the pin sets the container point (Edge) or the box point."""
        if self._loading:
            return
        state = self._position_state()
        if state["mode"] == "edge":
            edge = dict(state["edge"])
            edge["anchor"] = point
            self._write_position(edge=edge, mode="edge", preserve=True)
            return
        canvas = dict(state["canvas"])
        canvas["anchor"] = point
        # An old aligned payload carries no offsets marker; adopt one at zero
        # so the (stale) stored x/y cannot jump the box when the marker lands.
        if canvas.get("aligned") in geometry.FRACTIONS \
                and not canvas.get("offsets"):
            canvas.update({"offsets": True, "x": 0, "y": 0})
        self._write_position(canvas=canvas, mode="canvas")

    def _on_position_canvas_point(self, point: str) -> None:
        """Edge mode: move the pin to another of the nine canvas points.

        The offsets are kept, so the box keeps its distance from the chosen
        point (Prompt O). The canvas point is stored even for a payload that
        still uses the old four-edge shape, which then stops using it.
        """
        if self._loading:
            return
        state = self._position_state()
        if state["mode"] != "edge":
            return
        edge = dict(state["edge"])
        _name, offset_x, offset_y = geometry.edge_canvas_values(
            edge, self._canvas_extents())
        edge.pop("edge", None)
        edge.pop("d", None)
        edge.update({"canvasPoint": str(point or "top_left"),
                     "x": _clean_number(offset_x),
                     "y": _clean_number(offset_y)})
        self._write_position(edge=edge, mode="edge", preserve=True)

    def _on_position_xy(self, axis: str, value: Any) -> None:
        """Editing a coordinate edits an offset; the target point stays."""
        if self._loading:
            return
        state = self._position_state()
        if getattr(self, "_position_subject", "container") == "group" \
                and state["mode"] == "canvas":
            group = self._group_box_state()
            if group is None:
                return
            canvas = dict(group["canvas"])
            canvas[axis] = _clean_number(value)
            self._write_group_box(canvas)
            return
        if state["mode"] == "edge":
            edge = dict(state["edge"])
            if state["tied"]:
                # Prompt P: a container tie has X and Y in screen direction;
                # pin = target point + (X, Y). `d`/`axis` are dropped, never
                # converted to a canvas target, and no point ever moves.
                off_x, off_y = geometry.tie_offsets(edge, state["scene"].get(
                    state["target"]) or {})
                delta = self._group_pin_delta(
                    state, str(edge.get("anchor") or "top_left"))
                edge.pop("d", None)
                edge["x"] = _clean_number(off_x)
                edge["y"] = _clean_number(off_y)
                edge[axis] = _clean_number(
                    float(value) - (delta[0] if axis == "x" else delta[1]))
                self._write_position(edge=edge, mode="edge")
                return
            point, offset_x, offset_y = geometry.edge_canvas_values(
                edge, self._canvas_extents())
            delta = self._group_pin_delta(
                state, str(edge.get("anchor") or "top_left"))
            edge.pop("edge", None)
            edge.pop("d", None)
            edge["canvasPoint"] = point
            edge["x"] = _clean_number(offset_x)
            edge["y"] = _clean_number(offset_y)
            edge[axis] = _clean_number(
                float(value) - (delta[0] if axis == "x" else delta[1]))
            self._write_position(edge=edge, mode="edge")
            return
        canvas = dict(state["canvas"])
        if canvas.get("aligned") in geometry.FRACTIONS \
                and not canvas.get("offsets"):
            canvas.update({"offsets": True, "x": 0, "y": 0})
        canvas[axis] = _clean_number(value)
        self._write_position(canvas=canvas, mode="canvas")

    def _on_position_tie(self, target: str) -> None:
        """Point the tie at the canvas or another container.

        Canvas → container seeds the tie so the box does not jump along x: the
        anchor stays, the target point takes the same name, the axis is x, and
        d closes the gap to that point. The y position may move. Container →
        canvas keeps the stored canvas ``edge`` payload, so switching back
        restores it.
        """
        if self._loading or self._position is None:
            return
        state = self._position_state()
        target = str(target or schema.POSITION_TARGET_DEFAULT)
        if target == state["target"]:
            return
        edge = dict(state["edge"])
        if target == schema.POSITION_TARGET_DEFAULT:
            edge["target"] = schema.POSITION_TARGET_DEFAULT
            self._write_position(edge=edge, mode="edge", preserve=True)
            return
        # Q7c-3: group-box target (`targetKind=="group"`); `legal_targets`.
        kind = "group"
        for opt in geometry.legal_targets(state["containers"], self._styles(), state["id"]):
            if opt["id"] == target and opt["kind"] == "group":
                kind = "group"; break
        else:
            kind = "container"
        if geometry.tie_cycle_reason(state["containers"], state["id"], target, target_kind=kind):
            self._sync_position(); return
        edge["targetKind"] = kind
        target_rect = state["scene"].get(target)
        if target_rect is None:
            self._sync_position()
            return
        anchor = str(edge.get("anchor") or "top_left")
        pin_x, pin_y = self._position_pin(state, anchor)
        tx, ty = geometry.fractions(anchor)
        point_x = float(target_rect["x"]) + tx * float(target_rect["width"])
        point_y = float(target_rect["y"]) + ty * float(target_rect["height"])
        # Prompt P: seed X and Y so nothing jumps; `d`/`axis` are not written.
        edge.pop("d", None)
        edge.update({"target": target, "targetPoint": anchor,
                     "anchor": anchor, "unit": "px",
                     "x": _clean_number(pin_x - point_x),
                     "y": _clean_number(pin_y - point_y)})
        self._write_position(edge=edge, mode="edge", preserve=True)

    def _on_position_target_point(self, point: str) -> None:
        if self._loading or self._position is None:
            return
        edge = dict(self._position_state()["edge"])
        edge["targetPoint"] = str(point or "top_left")
        self._write_position(edge=edge, mode="edge", preserve=True)

    def _on_position_edge(self, edge_name: str) -> None:
        if self._loading:
            return
        edge = dict(self._position_state()["edge"])
        edge["edge"] = str(edge_name or "left")
        self._write_position(edge=edge, mode="edge", preserve=True)

    def _preview_position(self, *_args) -> None:
        """Follow a drag without committing it (document preview only)."""
        ui = self._position
        if ui is None or self._loading or self._document is None:
            return
        state = self._position_state()
        canvas = dict(state["canvas"])
        edge = dict(state["edge"])
        if str(ui["mode"].value() or "canvas") == "edge":
            if state["tied"]:
                # Prompt P: preview both axes from the X/Y boxes; `d`/`axis`
                # are not written.
                off_x, off_y = geometry.tie_offsets(edge, state["scene"].get(
                    state["target"]) or {})
                delta = self._group_pin_delta(
                    state, str(edge.get("anchor") or "top_left"))
                edge.pop("d", None)
                edge["x"] = _clean_number(off_x)
                edge["y"] = _clean_number(off_y)
                edge["x"] = _clean_number(
                    float(ui["x"].numeric_value()) - delta[0])
                edge["y"] = _clean_number(
                    float(ui["y"].numeric_value()) - delta[1])
            else:
                point_name, _x, _y = geometry.edge_canvas_values(
                    edge, self._canvas_extents())
                delta = self._group_pin_delta(
                    state, str(edge.get("anchor") or "top_left"))
                edge["canvasPoint"] = point_name
                edge["x"] = _clean_number(
                    float(ui["x"].numeric_value()) - delta[0])
                edge["y"] = _clean_number(
                    float(ui["y"].numeric_value()) - delta[1])
        else:
            canvas["x"] = _clean_number(ui["x"].numeric_value())
            canvas["y"] = _clean_number(ui["y"].numeric_value())
            canvas["aligned"] = None
        position = self._position_payload()
        position.update({"mode": str(ui["mode"].value() or "canvas"),
                         "canvas": canvas, "edge": edge})
        self._document.preview(self._prefix() + ("position",), position,
                               source=self)

    def _refresh_container_shadow_state(self, background: Any = _UNSET) -> None:
        """Show the shadow of what is actually visible (docs §3, decision 3).

        A container background is a rectangle, so it owns the container
        shadow; without one, the border shape owns the shadow. The hidden row
        keeps its stored value, so switching the fill back restores it.

        ``background`` overrides the document for the in-flight paint drag; the
        preview path never writes ``self._doc``, so it must pass its value.
        """
        if self._page() != "container":
            return
        if background is _UNSET:
            background = self._get(("containers", self._container_index,
                                    "container_background"))
        filled = paint_mode(background) != "none"
        for role, show in (("container", filled), ("border", not filled)):
            row = self._shadow_rows.get(role)
            if row is None:
                continue
            try:
                row.setVisible(show)
            except RuntimeError:
                # The page was rebuilt; the registry is replaced there.
                continue

    def _on_container_pick(self, value: str) -> None:
        self.container_selected.emit(str(value))

    def _on_container_rename(self, new_id: str) -> None:
        """Validate a typed id, rename in one write, then rebuild the page."""
        control = self._identity
        document = self._document
        old = self.container_id()
        if control is None or document is None or not old:
            return
        ok, reason = document.validate_container_id(new_id, ignore=old)
        if not ok:
            control.show_error(reason)
            return
        renamed = document.rename_container(old, new_id, source=self)
        if not renamed:
            control.show_error("That id is already used.")
            return
        self._doc = document.snapshot()
        self._container_index = document.container_index(renamed)
        self._rebuild()
        self.theme_changed.emit(self.get_theme())
        self.container_selected.emit(renamed)

    def _add_block_bar(self) -> None:
        allowed = list(schema.BLOCK_IDS)
        if self._block not in allowed:
            self._block = allowed[0] if allowed else "body"
        bar = BlockTabBar([(b, b.replace("_", " ").title())
                           for b in allowed], self._block)
        bar.selected.connect(self._on_block)
        self._layout.addWidget(bar)

    def _on_block(self, value: str) -> None:
        value = str(value or "")
        if value == self._block:
            return
        self._block = value
        self._rebuild()
        self.block_selected.emit(value)

    def _add_slide_options(self) -> None:
        """Show-title is the only slide switch, so it lives on the Canvas page."""
        slide = self._doc.get("slide")
        current = True
        if isinstance(slide, dict):
            current = bool(slide.get("show_title", True))
        switch = Switch(current)
        switch.changed.connect(self._on_show_title_changed)
        self._show_title_switch = switch
        section = PropertySection("Freeform slide", expanded=True)
        title_row = PropertyRow("Show title", switch, label_width=76)
        title_row.set_help_key("slide.show_title")
        section.add_row(title_row)
        note = QLabel("When off, the reference line is hidden on slide payloads.")
        note.setWordWrap(True)
        note.setStyleSheet(
            f"color: {tokens.TEXT_MUTED}; font-size: 11px; background: transparent;")
        section.add_widget(note)
        self._layout.addWidget(section)

    def _on_show_title_changed(self, checked: bool) -> None:
        if self._loading:
            return
        if self._document is not None:
            self._document.set(("slide", "show_title"), bool(checked),
                               source=self)
            self._doc = self._document.snapshot()
        else:
            self._write(("slide", "show_title"), bool(checked))
        self._after_edit("show_title")

    def _current_paths(self) -> list[tuple]:
        prefix = self._prefix()
        if self._page() == "canvas":
            specs = CANVAS_SPECS
        elif self._page() == "container":
            specs = CONTAINER_SPECS
        elif self._page() == "group":
            specs = GROUP_SPECS
        elif self._page() == "text":
            specs = block_specs("text")
        else:
            specs = []
        paths: list[tuple] = []
        if self._page() == "container":
            # The Position section builds its rows itself; its three keys are
            # still part of what this page edits.
            paths.extend(prefix + ("position", key)
                         for key in ("mode", "canvas", "edge"))
            # Keys the container page edits from a builder rather than from a
            # spec row (type, slot, group background).
            paths.extend(
                prefix + (key,) for key in _BUILDER_LEAVES
                if key not in ("position", "mode", "canvas", "edge"))
        elif self._page() == "group":
            # The Group page's Position section edits the trunk container, so
            # its paths are the container's, not the group style's.
            index = self._trunk_index()
            if index is not None:
                paths.extend(("containers", index, "position", key)
                             for key in ("mode", "canvas", "edge"))
        for spec in specs:
            if spec["kind"] == "note" or "path" not in spec:
                continue
            if spec["kind"] == "sides":
                base = str(spec["base"])
                template = str(spec.get("template", base + "_{side}"))
                paths.append(prefix + (base,))
                paths.extend(prefix + (template.format(side=side),)
                             for side in ("top", "right", "bottom", "left"))
            else:
                paths.append(prefix + tuple(spec["path"]))
        if self._page() == "text":
            content_type = content_types.get_or_none(self._get(
                ("containers", self._container_index, "type")))
            if content_type.verse_numbers:
                paths.extend(prefix + tuple(spec["path"])
                             for spec in VERSE_NUM_SPECS)
            body = ("containers", self._container_index, "blocks", "body")
            paths.extend(body + (key,) for key in ("valign", "gap",
                                                   "padding"))
        return paths

    def _wire_size_fields(self, prefix: tuple) -> None:
        """Collect the size fields and give the preferred rows their hint.

        Min/Max are not bound to each other with limit providers any more: a
        provider clamps the field being edited, which cannot express "raising
        Min raises Max". Each edit decides what it moves (``_size_edits``).
        """
        for leaf in _SIZE_LEAVES:
            widget = self._field_widgets.get(
                tuple(self._joined_path(prefix, (leaf,))))
            if isinstance(widget, NumberField):
                self._size_fields[leaf] = widget
        for leaf in ("width", "height"):
            row = self._size_rows.get(leaf)
            if row is not None:
                row.set_label_tooltip(_PREFERRED_SIZE_HINT)

    def _size_numbers(self, axis: str) -> tuple[Optional[float], ...]:
        """(preferred, min, max) for one axis as pixels, or ``None`` each.

        Only same-unit values are comparable: ``auto``, unset and percent
        fields stay out of the comparison instead of being converted against
        a canvas the operator may not be thinking about.
        """
        def value(leaf: str) -> Optional[float]:
            field = self._size_fields.get(leaf)
            if field is None or field.keyword():
                return None
            number = field.numeric_value()
            if number is None or field.unit() != "px":
                return None
            return float(number)

        return value(axis), value(f"min_{axis}"), value(f"max_{axis}")

    def _rendered_size(self, axis: str) -> Optional[float]:
        """The size the renderer will use, given Min/Max."""
        preferred, low, high = self._size_numbers(axis)
        if preferred is None:
            return None
        if low is not None:
            preferred = max(preferred, low)
        if high is not None:
            preferred = min(preferred, high)
        return preferred

    def _size_edits(self, leaf: str, path: tuple,
                    widget: NumberField) -> list[tuple[tuple, Any]]:
        """The writes one size edit implies, the clamped value first."""
        prefix = path[:-1]
        axis = "width" if leaf.endswith("width") else "height"
        low_leaf, high_leaf = f"min_{axis}", f"max_{axis}"
        preferred, low, high = self._size_numbers(axis)
        edits: list[tuple[tuple, Any]] = [(path, _length_doc(widget.value()))]
        if leaf == low_leaf and low is not None and high is not None \
                and low > high:
            # Raising Min raises Max instead of clamping Min back.
            self._set_size_widget(self._size_fields[high_leaf], low)
            edits.append((self._joined_path(prefix, (high_leaf,)),
                          _size_number(low)))
        elif leaf == high_leaf and low is not None and high is not None \
                and high < low:
            # Lowering Max lowers Min.
            self._set_size_widget(self._size_fields[low_leaf], high)
            edits.append((self._joined_path(prefix, (low_leaf,)),
                          _size_number(high)))
        elif leaf == axis:
            rendered = self._rendered_size(axis)
            if rendered is not None and preferred is not None \
                    and rendered != preferred:
                self._set_size_widget(widget, rendered)
                edits[0] = (path, _size_number(rendered))
        return edits

    def _write_size(self, leaf: str, path: tuple,
                    widget: NumberField) -> None:
        edits = self._size_edits(leaf, path, widget)
        if self._document is not None:
            self._document.set_many(edits, source=self)
            self._doc = self._document.snapshot()
        else:
            for edit_path, value in edits:
                self._write(edit_path, value)
        self._after_edit(leaf)

    @staticmethod
    def _set_size_widget(field: NumberField, value: float) -> None:
        field.set_value(f"{value:g}px", emit=False)

    def _refresh_size_markers(self) -> None:
        """Say where a preferred size will actually render.

        Loading never rewrites the document. When Min/Max push Width or Height
        somewhere else, the authored value stays and the row carries the
        marker "Renders as <value>" instead.
        """
        prefix = list(self._container_prefixes[0]) if self._container_prefixes else None
        if self._page() != "container":
            return
        for axis in ("width", "height"):
            row = self._size_rows.get(axis)
            if row is None:
                continue
            preferred, _low, _high = self._size_numbers(axis)
            rendered = self._rendered_size(axis)
            if rendered is None or preferred is None or rendered == preferred:
                row.set_warning("")
            else:
                row.set_warning(f"Renders as {rendered:g}px")
        if self._container_prefixes:
            self._refresh_autosize(tuple(self._container_prefixes[0]))

    def _add_autosize_caption(self, section, prefix) -> None:
        """Create the one-line caption for text Autosize.

        WHAT: a note reading "Font shrinks first." or "Container grows first.".
        WHY: the operator must see which side of the resize order moves first.
        RULES: one caption per editor, created on the first switch-on.
        INVARIANT: the same prefix and order give the same note.
        SEE: docs/PANEL_ORGANIZATION.md:623-625.
        """
        cap = self._note_label("")
        cap.setObjectName("autosize_caption")
        section.add_widget(cap)
        self._autosize_caption = cap

    def _refresh_autosize(self, prefix) -> None:
        """Keyed visibility of autosize subparameters; no rebuild.

        WHAT: show min_size and Resize order only while text Autosize is on;
        show grow_order, max_width and max_height only while container Autosize
        is on.
        WHY: a subparameter is meaningless while its switch is off, and building
        those rows early costs a panel rebuild on first open.
        RULES: text Autosize defaults on, container Autosize defaults off; rows
        are hidden, not deleted; the container caption tracks grow_order.
        INVARIANT: calling twice with the same theme gives the same visibility.
        PERF: lazy build on first switch-on; one pass over bound widgets.
        SEE: docs/PANEL_ORGANIZATION.md:623-625;
        tests/test_s8_live_state.py::test_t11_text_autosize_rows;
        tests/test_s3b_autosize_order.py;
        tests/test_polish_autosize_characterization.py::test_char_panel_rows_hidden_when_text_autosize_off.
        """
        prefix = tuple(prefix)
        obj = self._get(prefix) if isinstance(self._get(prefix), dict) else {}
        is_text = (len(prefix) >= 1 and prefix[-1] == "text")
        if is_text:
            on = bool(obj.get("autosize", True))
            leaves = ("min_size", "autosize_order")
        else:
            on = bool(obj.get("autosize"))
            leaves = ("grow_order", "max_width", "max_height")
        wants = {prefix + (leaf,) for leaf in leaves}
        if is_text and on and self._autosize_section is not None and not getattr(self, "_adding_autosize", False):
            self._adding_autosize = True
            built = {tuple(p) for _w, _s, p in self._bound_widgets}
            adds = []
            order_spec = {"path": ("autosize_order",), "label": "Resize order",
                          "kind": "enum", "options": ("font-first", "container-first"),
                          "chips": True, "labels": ("Font first", "Container first")}
            min_spec = next((sp for sp in getattr(self, "_autosize_specs", [])
                             if sp.get("path") == ("min_size",)),
                            {"path": ("min_size",), "label": "Min size",
                             "kind": "length", "units": ["px"]})
            if prefix + ("autosize_order",) not in built and                     not any(tuple(p) == prefix + ("autosize_order",) for _w, _s, p in self._bound_widgets):
                adds.append(order_spec)
            if adds:
                self._add_specs(adds, list(prefix), section=self._autosize_section)
                if self._autosize_caption is None:
                    self._add_autosize_caption(self._autosize_section, prefix)
            self._adding_autosize = False
        for w, _spec, path in list(self._bound_widgets):
            if tuple(path) not in wants:
                continue
            row = self._bound_rows.get(tuple(path))
            if row is None:
                row = w.parentWidget() or w
            row.setVisible(on)
        if not is_text and self._grow_caption is not None:
            captions = {
                "height-first": "Height first: grows taller, then wider.",
                "width-first": "Width first: grows wider, then taller.",
                "keep-ratio": "Keep ratio: grows both together.",
            }
            order = str(obj.get("grow_order") or "height-first")
            self._grow_caption.setText(captions.get(order, "") if on else "")
            self._grow_caption.setVisible(on)
        if is_text and getattr(self, "_autosize_caption", None) is not None:
            order = obj.get("autosize_order", "font-first")
            cap = ("Font shrinks first." if order == "font-first"
                   else "Container grows first.")
            self._autosize_caption.setText(cap if on else "")
            self._autosize_caption.setVisible(on)

    def _add_specs(self, specs: list[dict], prefix: tuple,
                   section: Optional[PropertySection] = None) -> None:
        target = section if section is not None else self._layout
        for spec in specs:
            if spec["kind"] == "note":
                note = self._note_label(spec.get("text", ""))
                if hasattr(target, "add_widget"):
                    target.add_widget(note)
                else:
                    target.addWidget(note)
                if spec.get("id") == "autosize_caption":
                    self._autosize_caption = note
                continue
            if spec["kind"] == "sides":
                self._add_sides(spec, prefix, section=section)
                continue
            path = self._joined_path(prefix, spec["path"])
            initial = self._get(path)
            if spec["kind"] == "style_chips":
                block = self._get(tuple(prefix)) or {}
                initial = []
                if (block.get("weight") or 0) >= 600:
                    initial.append("Bold")
                if block.get("font_style") == "italic":
                    initial.append("Italic")
            elif spec["kind"] == "transform_chips":
                initial = (self._get(tuple(prefix)) or {}).get(
                    "text_transform", "original")
            if initial is None and spec["kind"] == "float":
                initial = self._float_default(spec)
            widget = self._make(spec, initial, path)
            if widget is None:
                continue
            chips = isinstance(widget, ChipSelect)
            row = PropertyRow(spec["label"], widget, label_width=76,
                              full_width=spec.get("full", False) or chips)
            row.set_help_key(help_key_for(prefix, spec))
            _keep_effects_tip(row, row.help_key())
            if isinstance(widget, OutlineField):
                row.set_reset_above(True)
                row.add_label_control(widget.switch())
            if section is not None:
                row.set_disclosure(False, reserve=True)
                section.add_row(row)
            else:
                target.addWidget(row)
            if not row._full_width:
                self._page_rows.append(row)
            if isinstance(path, list):
                self._bound_rows[tuple(path)] = row
            self._bind(widget, path, spec)
            if isinstance(widget, NumberField):
                self._field_widgets[tuple(path)] = widget
            if tuple(path) == ("canvas", "background"):
                # The reset glyph restores the schema default through the same
                # document write every other background edit uses.
                row.reset_requested.connect(
                    lambda _checked=False, target=path, control=widget:
                    self._reset_paint(target, control))

    def _add_sides(self, spec: dict, prefix: tuple,
                   section: Optional[PropertySection] = None) -> None:
        """Bind four side fields; Box emits every per-side px/em value.

        WHAT: show stored per-side lengths and emit a keyed edit per side.
        WHY: renderer reads per-side values, and partial emits can leave stale
        sides in an existing document.
        RULES: linked synchronization writes all four in one revision;
        unlinked edits change only the edited side. Box supplies all four
        current per-side values and ThemeDocument suppresses unchanged keys;
        Box uses 0 for unset sides. Box margins accept px/em; Box padding is
        px; rendered insets clamp 0..200 px. Non-Box callers keep output.
        INVARIANT: no unrelated section, stored value or renderer rect changes.
        PERF: commit writes once on release; `preview` publishes keyed side
        values through one `ThemeDocument.preview_many` emit per drag step,
        coalesced by the tab to one frame publish; zero panel rebuilds.
        SEE: tests/test_refine_box.py::test_link_on_off_edits_and_revision;
        tests/test_polish_margin_padding_live_preview.py;
        docs/POLISH_margin_padding_live_preview.md (inventory rows 3,9,10).
        """
        base = str(spec["base"])
        template = str(spec.get("template", base + "_{side}"))
        is_box_sides = (base in ("margin", "padding")
                        and len(prefix) >= 4
                        and prefix[0] == "containers"
                        and prefix[2] == "blocks" and prefix[3] == "text")
        units = list(spec.get("units", ["px"]))
        minimum = float(spec.get("minimum", 0))
        maximum = float(spec.get("maximum", 400))
        step = float(spec.get("step", 1))
        unit_ranges = {name: (minimum, maximum, step) for name in units}
        if base == "margin" and "em" in units:
            side_path = self._joined_path(prefix, (template.format(
                base=base, side="top"),))
            em_ref = max(1.0, schema.em_reference(self._doc, side_path))
            unit_ranges["em"] = (0.0, max(0.0, 200.0 / em_ref), step)
        values: dict = {}
        for name, value in ((base, self._get(
                                self._joined_path(prefix, (base,)))),
                            *((side, self._get(self._joined_path(
                                prefix, (template.format(side=side),))))
                              for side in ("top", "right", "bottom", "left"))):
            values[name] = _length_text(value)
            if is_box_sides and not values[name]:
                values[name] = "0px"
        widget = FourSideField(
            values, base_key=base, side_template=template,
            linked=bool(spec.get("linked", True)),
            units=units, minimum=minimum, maximum=maximum, step=step,
            unit_ranges=unit_ranges)
        row = PropertyRow(spec["label"], widget, label_width=76,
                          full_width=True)
        row.set_help_key(help_key_for(prefix, spec))
        _keep_effects_tip(row, row.help_key())
        if section is not None:
            row.set_disclosure(False, reserve=True)
            section.add_row(row)
        else:
            self._layout.addWidget(row)

        self._sides_fields.append((widget, prefix, spec))

        def changed(*_args) -> None:
            if self._loading:
                return
            out = widget.value() or {}
            if is_box_sides and hasattr(widget, "_fields"):
                # Box stores per-side px values; renderer reads no base alias.
                out = {
                    template.format(base=base, side=side):
                        (widget._fields[side].value()
                         if widget._fields[side].value() is not None else 0)
                    for side in ("top", "right", "bottom", "left")
                }
            edits = [(self._joined_path(prefix, (key,)), _length_doc(value))
                     for key, value in out.items()]
            if self._document is not None:
                self._document.set_many(edits, source=self)
                self._doc = self._document.snapshot()
            else:
                for path, value in edits:
                    self._write(path, value)
            self._after_edit(base)

        _connect(widget, changed)

        def previewed(*_args) -> None:
            """WHAT: publish in-flight side values during a scrub.

            WHY: the preview must follow the pointer before LMB release.
            RULES: same keyed per-side values as `changed`, but through
            `ThemeDocument.preview_many`; no snapshot, validation, normalize
            or panel rebuild, and no `theme_changed` emit.
            INVARIANT: the later commit writes the same values; applying a
            no-op step emits nothing.
            PERF: one document emit per drag step; the tab coalesces to one
            frame publish; zero widgets created.
            SEE: tests/test_polish_margin_padding_live_preview.py::
            test_box_margin_drag_publishes_before_release.
            """
            if self._loading:
                return
            out = widget.value() or {}
            if is_box_sides and hasattr(widget, "_fields"):
                out = {
                    template.format(base=base, side=side):
                        (widget._fields[side].value()
                         if widget._fields[side].value() is not None else 0)
                    for side in ("top", "right", "bottom", "left")
                }
            edits = [(self._joined_path(prefix, (key,)), _length_doc(value))
                     for key, value in out.items()]
            if self._document is not None:
                self._document.preview_many(edits, source=self)
            else:
                for path, value in edits:
                    self._write(path, value)

        live = getattr(widget, "preview", None)
        if live is not None and hasattr(live, "connect"):
            live.connect(previewed)

    def _reload_sides(self, widget: Any, prefix: Any, spec: dict) -> None:
        """Reload a FourSideField from another container without signalling."""
        base = str(spec["base"])
        template = str(spec.get("template", base + "_{side}"))
        values = {base: _length_text(
            self._get(self._joined_path(prefix, (base,))))}
        for side in ("top", "right", "bottom", "left"):
            values[side] = _length_text(self._get(
                self._joined_path(prefix, (template.format(side=side),))))
        try:
            widget.set_value(values, emit=False)
        except TypeError:
            widget.set_value(values)

    # ── widgets ─────────────────────────────────────────────────────────────
    def _float_default(self, spec: dict) -> float:
        """Effective default for an absent float, never a false zero.

        The panel edits the raw document, so a missing key used to display 0
        even though the schema renders 1 for opacity and 1.2 for line height.
        """
        explicit = spec.get("default")
        if isinstance(explicit, (int, float)) and not isinstance(explicit, bool):
            return float(explicit)
        key = spec["path"][-1] if spec["path"] else ""
        if self._page() == "text":
            value = schema.block_defaults("text").get(key)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                return float(value)
        return 0.0

    def _converter(self, total: float, path=()):
        """Unit converter with the renderer's em reference for this path."""
        em_ref = schema.em_reference(self._doc, path)
        return lambda value, old, new: schema.convert_length(
            value, old, new, total, em_ref=em_ref)

    def _length_limits(self, leaf: str, units: list[str], path=()):
        """Per-mode ranges for a length field, canvas-aware for px/%."""
        if "px" in units and "%" in units:
            axis = "height" if "height" in leaf else "width"
            total = schema.canvas_axis(self._doc, axis)
            if leaf in ("width", "height") or leaf.startswith(
                    ("min_", "max_")):
                return schema.size_limits(total), self._converter(total, path)
            return schema.offset_limits(total), self._converter(total, path)
        ranges = schema.limits_for(leaf)
        if ranges:
            narrowed = {unit: ranges[unit] for unit in units
                        if unit in ranges}
            return (narrowed or ranges), self._converter(0.0, path)
        return None, None

    def _make(self, spec: dict, initial: Any,
              path: tuple = ()) -> Optional[QWidget]:
        kind = spec["kind"]
        leaf = spec["path"][-1] if spec["path"] else ""
        if kind in ("int", "int_null"):
            ranges = schema.limits_for(leaf)
            return NumberField(
                "" if initial is None else initial,
                integer=True, step=spec.get("step", 1),
                nullable=(kind == "int_null"),
                unit_ranges=ranges,
                placeholder="Default")
        if kind == "float":
            ranges = schema.limits_for(leaf)
            return NumberField(0.0 if initial is None else initial,
                               step=spec.get("step", 0.1),
                               unit_ranges=ranges)
        if kind == "number":
            # e.g. aspectRatio: numeric, central bounds, no units.
            lo = spec.get("minimum"); hi = spec.get("maximum")
            return NumberField(0.0 if initial is None else initial,
                               step=spec.get("step", 0.1),
                               minimum=lo, maximum=hi,
                               unit_ranges=schema.limits_for(leaf))
        if kind in ("length", "length_null"):
            units = list(spec.get("units", ["px", "em"]))
            ranges, converter = self._length_limits(leaf, units, path)
            placeholder = spec.get("placeholder") or (
                "Default" if kind == "length_null" else "Inherit")
            return NumberField(
                _length_text(initial), units=units,
                nullable=True,
                keywords=spec.get("keywords", ()),
                unit_ranges=ranges, unit_converter=converter,
                placeholder=placeholder)
        if kind == "bool":
            # S2: a Visible switch shows the EFFECTIVE state; absent key =
            # renderer draws it = on. Other bools default off when absent.
            if leaf == "visible":
                return Switch(schema.effective_visible(initial))
            return Switch(bool(initial))
        if kind == "opacity":
            # S2: integer percent 0..100 + "%", stored 0..1 rounded 2 on
            # write; effective opacity when key absent; clamp; no popup.
            return NumberField(
                round(schema.effective_opacity(initial) * 100),
                minimum=0, maximum=100, integer=True, step=1,
                suffix="%")
        if kind == "enum":
            raw_options = list(spec["options"])
            labels = spec.get("labels")
            if spec.get("icons_only"):
                icons = spec.get("icons") or {}
                options = []
                for i, value in enumerate(raw_options):
                    label = labels[i] if labels else str(value)
                    options.append(ChoiceOption(
                        value, label, icon=icons.get(value),
                        tooltip=label))
            else:
                options = ([ChoiceOption(v, labels[i])
                            for i, v in enumerate(raw_options)]
                           if labels else [_option(v) for v in raw_options])
            current = initial if initial in raw_options else (
                raw_options[0] if raw_options else "")
            # Chips need room: at 240 px the control column is ~112 px, so
            # only short option sets stay as chips (rendered full-width by
            # _add_specs); everything else uses the compact dropdown.
            short = sum(len(option.label) for option in options) <= 18
            if spec.get("force_chips") is True:
                return ChipSelect(options, current,
                                  icons_only=bool(spec.get("icons_only")))
            if spec.get("chips") is True and len(options) <= 3 and short:
                return ChipSelect(options, current,
                                  icons_only=bool(spec.get("icons_only")))
            return CompactDropdown(options, current)
        if kind == "color":
            return ColorField(str(initial or ""), palette=self._palette,
                              keywords=("inherit", "currentColor"))
        if kind == "paint":
            return PaintField(str(initial or ""), palette=self._palette)
        if kind == "border":
            return BorderField(initial or "none",
                               shared_options=self._borders,
                               palette=self._palette)
        if kind in ("shadow", "shadow_no_shared"):
            allow = kind == "shadow"
            return ShadowField(initial or "none",
                               shared_options=self._shadows if allow else (),
                               palette=self._palette, allow_shared=allow,
                               structured=True)
        if kind == "backdrop":
            return BackdropField(initial if initial is not None else "none")
        if kind == "outline":
            return OutlineField(initial or "none", palette=self._palette,
                                parent=None)
        if kind in ("text", "font"):
            return TextInput(str(initial or ""))
        if kind == "font_family":
            return self._make_font_dropdown(str(initial or ""))
        if kind == "style_chips":
            return ChipSelect(("Bold", "Italic"),
                              list(initial or ()), multi=True)
        if kind == "transform_chips":
            return ChipSelect(("Upper", "Lower", "Title", "Sentence",
                               "Original"), initial or "original")
        return None

    @staticmethod
    def _joined_path(prefix: Any, relative: Any) -> Any:
        """Keep text bindings mutable, every other page a tuple."""
        if isinstance(prefix, list):
            return [*prefix, *tuple(relative)]
        return tuple(prefix) + tuple(relative)

    def _bind(self, widget: QWidget, path: Any, spec: dict) -> None:
        """WHAT: bind commit writes and live preview values for a control.

        WHY: the preview must follow a drag before LMB release.
        RULES: commits write the document and run validation; `preview`
        publishes in-flight values through `ThemeDocument.preview`. Autosize
        and size rules apply on the commit path only.
        INVARIANT: one revision per commit; live publishes coalesce per frame.
        PERF: one keyed publish per drag burst, zero panel rebuilds.
        SEE: tests/test_theme_designer_live_preview.py;
        tests/test_theme_designer_stage2.py::test_live_paint_value_is_written_without_being_a_commit.
        """
        if isinstance(path, list):
            # Prompt J: text-page bindings stay mutable so a selection can
            # repoint them at another container index without rebuilding.
            self._bound_paths.append(path)
            self._bound_widgets.append((widget, spec, path))

        def changed(*_args) -> None:
            if self._loading:
                return
            if spec.get("kind") in ("style_chips", "transform_chips"):
                prefix = tuple(path[:-1])
                value = widget.value()
                edits = []
                if spec["kind"] == "style_chips":
                    values = [str(v) for v in (value or ())]
                    edits = [
                        (prefix + ("weight",), 700 if "Bold" in values else 400),
                        (prefix + ("font_style",),
                         "italic" if "Italic" in values else "normal"),
                    ]
                else:
                    edits = [(prefix + ("text_transform",),
                              str(value).lower())]
                if self._document is not None:
                    self._document.set_many(edits, source=self)
                    self._doc = self._document.snapshot()
                if spec["kind"] == "style_chips":
                    for widget2, spec2, path2 in list(self._bound_widgets):
                        leaf = tuple(path2)[-1]
                        if leaf in ("weight", "font_style"):
                            self._set_widget_value(
                                widget2, spec2,
                                self._get(tuple(path2)))
                self._after_edit(str(path[-1]))
                return
            leaf = str(path[-1])
            if leaf in _SIZE_LEAVES and self._page() == "container":
                # Size fields cannot be written alone: Min, Max and the
                # preferred value move each other (docs §2, size semantics).
                self._write_size(leaf, path, widget)
                return
            value = self._doc_value(spec, widget)
            # WHAT: apply the two autosize-only rules after a text panel edit.
            # WHY: keep nominal size at the shrink floor, and capture the size
            #       as the floor in the same revision as the switch-on edit.
            # RULES: clamp only while blocks.text.autosize is true; switch-on
            #        writes autosize and min_size together, one undo step.
            # INVARIANT: an autosize-off edit never changes min_size.
            # INTENDED: tests/test_s7b_min_model.py pins both behaviors.
            # SEE: tests/test_s7b_min_model.py; tests/test_s6a_clamping.py;
            #       tests/test_polish_autosize_characterization.py::
            #       test_char_panel_switch_on_captures_size_in_one_revision,
            #       ::test_char_panel_clamp_only_while_on.
            if (self._page() == "text" and leaf in ("size", "min_size")
                    and len(path) >= 3
                    and bool(self._get(tuple(path[:-1]) + ("autosize",)))):
                # S6a A2: nominal Size >= Min size. Clamp before the single
                # document write so the edit is one revision / one undo step.
                other = "min_size" if leaf == "size" else "size"
                limit = _length_px(self._get(tuple(path[:-1]) + (other,)))
                current = _length_px(value)
                if limit is not None and current is not None:
                    if leaf == "size":
                        current = max(current, limit)
                    else:
                        current = min(current, limit)
                    clamped = int(current) if current.is_integer() else current
                    if clamped != _length_px(value):
                        value = clamped
                        widget.set_value(clamped)
            # Switching text Autosize on writes only the switch: capturing
            # Size as Min size made the floor equal the current font, so the
            # toggle could not change what is rendered until Min size was
            # edited. The switch is now visible on the next painted frame.
            self._write(path, value)
            self._after_edit(leaf)

        _connect(widget, changed)

        # Live values (plane/hue/alpha drags, typing, sliders) land in the
        # document immediately so the preview follows the pointer. Committed
        # edits still go through `changed` for validation and the save path.
        live = getattr(widget, "preview", None)
        if live is not None and hasattr(live, "connect"):
            live.connect(lambda *_a: self._preview_value(path, spec, widget))

    def _preview_value(self, path: tuple, spec: dict,
                       widget: QWidget) -> None:
        """WHAT: show the current drag value on the preview immediately.

        WHY: the operator sees the result while the pointer moves.
        RULES: writes only through `ThemeDocument.preview`; skips validation,
        normalization and panel rebuilds until the commit.
        INVARIANT: the later commit writes the same value again, so no edit is
        lost when a frame fires late.
        PERF: one document write per frame burst, coalesced by the tab timer.
        SEE: tests/test_theme_designer_live_preview.py;
        docs/POLISH_margin_padding_live_preview.md (inventory rows 7,8).
        """
        if self._loading:
            return
        value = self._doc_value(spec, widget)
        if self._document is not None:
            self._document.preview(path, value, source=self)
        else:
            self._write(path, value)
        # A live paint drag can flip which shadow is visible before it commits,
        # and the preview does not touch the document snapshot this reads.
        self._refresh_container_shadow_state(
            value if path and path[-1] == "container_background" else _UNSET)

    def _doc_value(self, spec: dict, widget: QWidget) -> Any:
        kind = spec["kind"]
        if kind in ("style_chips", "transform_chips"):
            return widget.value()
        if kind in ("int", "float"):
            number = widget.numeric_value()
            if number is None:
                return None
            return int(number) if kind == "int" else float(number)
        if kind in ("length", "length_null"):
            return _length_doc(widget.value())
        if kind == "bool":
            return bool(_widget_value(widget))
        if kind == "opacity":
            # integer percent 0..100 -> stored 0..1, rounded to two decimals,
            # clamped; non-numeric reverts (widget never emits it).
            number = widget.numeric_value()
            if number is None:
                return None
            number = max(0.0, min(100.0, float(number)))
            return round(number / 100.0, 2)
        if kind in ("border", "shadow", "shadow_no_shared", "backdrop"):
            return widget.value()
        if kind == "outline":
            return widget.value()
        if kind == "font_family":
            family = _widget_value(widget)
            # INTENDED: `inherit` is stored verbatim for sub-styles such as
            # the verse number; a stack would change its meaning.
            if str(family or "").strip().lower() == "inherit":
                return "inherit"
            return _build_font_stack(family,
                                     getattr(widget, "_font_tail", ""))
        value = _widget_value(widget)
        if value is None or str(value).strip() == "":
            return None
        return str(value)

    def _reset_paint(self, path: tuple, widget: QWidget) -> None:
        """Reset the canvas background to the schema default in one write."""
        default = schema.SAFE_THEME.get("canvas", {}).get("background",
                                                         "transparent")
        setter = getattr(widget, "set_value", None)
        if callable(setter):
            setter(default)
        if self._document is not None:
            self._document.set(path, default, source=self)
            self._doc = self._document.snapshot()
        else:
            self._write(path, default)
        self._after_edit(str(path[-1]))

    # ── validation ──────────────────────────────────────────────────────────
    def _after_edit(self, key: str) -> None:
        if self._document is not None:
            self._doc = self._document.snapshot()
        if self._page() == "text":
            self._refresh_autosize(("containers", self._container_index,
                                    "blocks", "text"))
        elif self._page() == "container":
            self._refresh_autosize(("containers", self._container_index))
        try:
            # normalize_theme deep-copies its input itself; a second copy here
            # doubled the cost of every committed edit.
            _, report = schema.normalize_theme(self._doc)
            items = _report_items(report)
        except Exception:  # never let a report crash the editor
            items = []
        message = ""
        for item in items:
            path = str(getattr(item, "path", ""))
            if key and key in path:
                message = str(getattr(item, "message", item))
                break
        if not message and items:
            message = str(getattr(items[0], "message", items[0]))
        if not message:
            message = self._content_warnings()
        self._note.setText(message)
        self._refresh_container_shadow_state()
        self._refresh_size_markers()
        self._sync_position()
        if self._page() == "group":
            # A tie from this page can create or remove a group entry.
            self._sync_group_selector()
        self.theme_changed.emit(self.get_theme())


def _font_stack_parts(value: str) -> tuple[str, str]:
    """(first_family, tail) of a CSS font stack. Quotes stripped from first."""
    value = (value or "").strip()
    if not value:
        return "", ""
    # split on first top-level comma (not inside quotes)
    quote = None
    for i, ch in enumerate(value):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
        elif ch == ",":
            first = value[:i].strip()
            tail = value[i + 1:].strip()
            break
    else:
        first = value
        tail = ""
    if len(first) >= 2 and first[0] in "'\"" and first[-1] == first[0]:
        first = first[1:-1].strip()
    return first, tail


def _quote_family(family: str) -> str:
    if not family:
        return family
    if any(c.isspace() for c in family) or "," in family:
        return "'" + family.replace("'", "") + "'"
    return family


def _build_font_stack(family: Any, tail: str) -> str:
    """Picked family first; keep existing fallback tail (or sans-serif)."""
    fam = str(family or "").strip()
    # strip a trailing marker if a "(not installed)" label slipped through
    fam = fam.replace(" (not installed)", "").strip()
    if len(fam) >= 2 and fam[0] in "'\"" and fam[-1] == fam[0]:
        fam = fam[1:-1].strip()
    head = _quote_family(fam)
    tail = (tail or "").strip()
    return f"{head}, {tail}" if tail else f"{head}, sans-serif"


_font_families_cache: Optional[list[str]] = None


def _installed_families() -> list[str]:
    """Installed font families, de-duplicated, sorted, no @/hidden. Built
    once per session and cached."""
    global _font_families_cache
    if _font_families_cache is not None:
        return list(_font_families_cache)
    from PyQt6.QtGui import QFontDatabase
    try:
        raw = QFontDatabase.families()
    except Exception:
        raw = []
    seen = set()
    fams = []
    for fam in raw:
        name = str(fam).strip()
        if not name or name.startswith("@"):
            continue
        key = name.casefold()
        if key in seen:
            continue
        seen.add(key)
        fams.append(name)
    fams.sort(key=str.casefold)
    _font_families_cache = fams
    return list(fams)
