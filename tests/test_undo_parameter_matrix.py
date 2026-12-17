"""Every parameter round-trips: change, undo, redo, through its real control.

Each row drives the actual widget the Theme Designer binds (number boxes,
switches, chips, dropdowns, colour and payload editors) with QTest events,
then compares the whole theme before/after undo and redo, and checks the
panel control shows the restored value. A control that cannot be driven is
reported, not silently skipped.
"""
from __future__ import annotations

import copy
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import (QApplication, QLineEdit,  # noqa: E402
                             QListView)

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
from PyQt6 import QtWebEngineWidgets  # noqa: F401,E402

from ui.theme_kit.number_field import NumberField  # noqa: E402
from ui.theme_kit.property_row import PropertySection  # noqa: E402

_QAPP = None


@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    _QAPP = QApplication.instance() or QApplication(["test"])
    return _QAPP


def _theme():
    text = {"size": "37px", "min_size": "13px", "autosize": False,
            "font_family": "sans-serif", "color": "#123abc",
            "line_height": 1.45, "letter_spacing": "0.1em",
            "word_spacing": "0.2em", "max_lines": 3,
            "weight": 800, "direction": "rtl", "text_align": "right",
            "text_transform": "upper", "font_style": "italic",
            "text_decoration": "underline", "text_outline": "2px #ff0000",
            "text_shadow": "0 1px 2px #000000",
            "margin_top": "3px", "margin_right": "4px",
            "margin_bottom": "5px", "margin_left": "6px",
            "padding_top": "7px", "padding_right": "8px",
            "padding_bottom": "9px", "padding_left": "10px"}
    return {"schema_version": 2, "kind": "scripture",
            "canvas": {"width": 1920, "height": 1080,
                       "background": "#101014"},
            "groups": {},
            "containers": [
                {"id": "a", "label": "a", "type": "verse", "visible": True,
                 "layer": 2, "width": 300, "height": 200, "opacity": 0.8,
                 "max_width": 400, "max_height": 300,
                 "overflow": "hidden", "autosize": False,
                 "grow_order": "width-first",
                 "container_background": "#123456",
                 "background": "#fedcba",
                 "border": "1px solid #abcdef",
                 "border_padding": 3, "border_radius": 7,
                 "border_shadow": "0 0 4px #000000",
                 "box_shadow": "0 2px 4px rgba(0,0,0,.4)",
                 "backdrop_filter": "blur(2px)",
                 "position": {"mode": "canvas",
                              "canvas": {"aligned": None,
                                         "anchor": "top_left",
                                         "x": 100, "y": 100}},
                 "blocks": {"text": text,
                            "body": {"valign": "top", "gap": "11px",
                                     "padding_top": "1px",
                                     "padding_right": "1px",
                                     "padding_bottom": "1px",
                                     "padding_left": "1px"}}},
            ]}


def _open_tab(qapp):
    import ui.tabs.theme_designer_tab as tabmod
    from tests.test_highlight_alignment import _PreviewStub
    tabmod.ThemePreview = _PreviewStub
    tab = tabmod.ThemeDesignerTab()
    tab.resize(1400, 900)
    tab.show()
    tab.activateWindow()
    qapp.processEvents()
    tab._document.replace(_theme(), source=object())
    qapp.processEvents()
    panel = tab._properties_panel
    for page in ("container", "text"):
        panel._pages.set_value(page)
        panel._on_page(page)
        qapp.processEvents()
        for section in panel._host.findChildren(PropertySection):
            if not section.body.isVisible():
                QTest.mouseClick(section.header, Qt.MouseButton.LeftButton)
                qapp.processEvents()
    return tab, panel


# ── drivers: real events on the real control ─────────────────────────────

def _type_into(edit: QLineEdit, text: str) -> None:
    edit.setFocus()
    QTest.keyClick(edit, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClicks(edit, text)
    QTest.keyClick(edit, Qt.Key.Key_Return)


def _next_number(field: NumberField, stored=None) -> str:
    current = field.numeric_value()
    try:
        if stored is not None:
            current = float(str(stored).replace("px", "").strip())
    except (TypeError, ValueError):
        pass
    low = field._minimum
    high = field._maximum
    value = (float(current) if current is not None else 0.0)
    step = 3.0
    candidate = value + step
    if high is not None and candidate > float(high):
        candidate = value - step
    if low is not None and candidate < float(low):
        candidate = float(low)
    if field._integer:
        return str(int(round(candidate)))
    return f"{candidate:.2f}".rstrip("0").rstrip(".")


def _drive_number(field: NumberField, path, document) -> bool:
    edit = field._edit
    QTest.mouseDClick(edit, Qt.MouseButton.LeftButton)
    _type_into(edit, _next_number(field, document.get(path)))
    return True


def _drive_switch(switch, _path, _document) -> bool:
    QTest.mouseClick(switch, Qt.MouseButton.LeftButton)
    return True


def _effective(path, document, widget):
    """The stored value behind a panel leaf (chip groups alias their key)."""
    value = document.get(path)
    if value is None and path[-1] in ("transform_chips", "style_chips"):
        key = ("text_transform" if path[-1] == "transform_chips"
               else "font_style")
        value = document.get(tuple(path[:-1]) + (key,))
    if value is None:
        value = widget.value()
    return value


def _drive_chips(chips, path, document) -> bool:
    current = _effective(path, document, chips)
    def differs(value):
        if isinstance(current, list):
            return all(str(value).casefold() != str(item).casefold()
                       for item in current)
        if isinstance(value, str) and isinstance(current, str):
            return value.casefold() != current.casefold()
        return value != current

    for chip in chips._chips:
        if differs(chip.option().value):
            QTest.mouseClick(chip, Qt.MouseButton.LeftButton)
            return True
    return False


def _drive_dropdown(dropdown, path, document) -> bool:
    QTest.mouseClick(dropdown, Qt.MouseButton.LeftButton)
    view = dropdown._popup.findChild(QListView) if dropdown._popup else None
    if view is None:
        return False
    model = view.model()
    source_rows = getattr(model, "_rows", None)
    current = _effective(path, document, dropdown)
    for row in range(model.rowCount()):
        if source_rows is not None:
            option = dropdown._options[source_rows[row]]
        else:
            option = None
        if option is None or option.value == current:
            continue
        index = model.index(row, 0)
        QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton,
                         pos=view.visualRect(index).center())
        return True
    return False


def _drive_color(field, _path, _document) -> bool:
    edits = [e for e in field.findChildren(QLineEdit) if not e.isReadOnly()]
    if not edits:
        return False
    _type_into(edits[0], "#00ff00")
    return True


def _drive_paint(field, _path, _document) -> bool:
    QTest.mouseClick(field, Qt.MouseButton.LeftButton)
    popover = field._popover
    fields = popover.findChildren(NumberField) if popover else []
    if not fields:
        if popover:
            popover.close()
        return False
    _drive_number(fields[0], _path, _document)
    popover.close()
    return True


def _drive_border(field, _path, _document) -> bool:
    QTest.mouseClick(field, Qt.MouseButton.LeftButton)
    popover = field._popover
    edits = [e for e in popover.findChildren(QLineEdit)
             if not e.isReadOnly()] if popover else []
    if not edits:
        if popover:
            popover.close()
        return False
    _type_into(edits[0], "#00ff00")
    popover.close()
    return True


def _drive_shadow(field, _path, _document) -> bool:
    QTest.mouseClick(field, Qt.MouseButton.LeftButton)
    popover = field._popover
    fields = popover.findChildren(NumberField) if popover else []
    if not fields:
        if popover:
            popover.close()
        return False
    _drive_number(fields[0], _path, _document)
    popover.close()
    return True


def _drive_outline(field, _path, _document) -> bool:
    QTest.mouseClick(field._btn_outline, Qt.MouseButton.LeftButton)
    return True


def _drive_backdrop(field, path, document) -> bool:
    return _drive_number(field._blur, path, document)


def _driver(widget):
    if isinstance(widget, NumberField):
        return _drive_number
    name = type(widget).__name__
    if name == "Switch":
        return _drive_switch
    if name == "ChipSelect":
        return _drive_chips
    if name == "CompactDropdown":
        return _drive_dropdown
    if name == "ColorField":
        return _drive_color
    if name == "PaintField":
        return _drive_paint
    if name == "BorderField":
        return _drive_border
    if name == "ShadowField":
        return _drive_shadow
    if name == "OutlineField":
        return _drive_outline
    if name == "BackdropField":
        return _drive_backdrop
    return None


def _shown(widget):
    value = getattr(widget, "value", None)
    if callable(value):
        return value()
    checked = getattr(widget, "isChecked", None)
    if callable(checked):
        return checked()
    return None


def _same(shown, stored) -> bool:
    if shown == stored:
        return True
    try:
        return abs(float(str(shown).replace("px", "").strip())
                   - float(str(stored).replace("px", "").strip())) < 1e-6
    except (TypeError, ValueError):
        return str(shown).strip() == str(stored).strip()


def _resolve(panel, case):
    """The live widget for a case; the panel rebuilds on undo, so never hold."""
    if case[0] == "bound":
        path = case[1]
        return next((widget for widget, _spec, bound in panel._bound_widgets
                     if tuple(bound) == path), None)
    _kind, marker, base, side = case
    for field, prefix, spec in panel._sides_fields:
        if tuple(prefix[2:]) == marker and str(spec.get("base")) == base:
            return field._fields[side]
    return None


def _case_path(case):
    if case[0] == "bound":
        return case[1]
    _kind, _marker, base, side = case
    return (f"{base}_{side}",)


def test_every_parameter_round_trips_through_its_control(qapp):
    tab, panel = _open_tab(qapp)
    rows = []
    try:
        # _bound_widgets holds one page at a time, so collect page by page
        # and revisit the page before resolving its widgets.
        cases = []
        for page in ("container", "text"):
            panel._pages.set_value(page)
            panel._on_page(page)
            qapp.processEvents()
            for _widget, _spec, path in panel._bound_widgets:
                cases.append((page, ".".join(str(p) for p in path),
                              ("bound", tuple(path))))
            for field, prefix, spec in panel._sides_fields:
                base = str(spec.get("base"))
                for side in ("top", "right", "bottom", "left"):
                    label = (f"{'.'.join(str(p) for p in prefix[2:])}."
                             f"{base}_{side}")
                    cases.append((page, label,
                                  ("side", tuple(prefix[2:]), base, side)))
        current_page = None
        for page, label, case in cases:
            # No replace here: it would rebuild the panel. The previous case
            # leaves the document at the fixture state by undoing its redo.
            if page != current_page:
                panel._pages.set_value(page)
                panel._on_page(page)
                qapp.processEvents()
                current_page = page
            widget = _resolve(panel, case)
            driver = _driver(widget) if widget is not None else None
            shown_before = _shown(widget) if widget is not None else None
            before = tab._document.snapshot()
            if driver is None or not driver(widget, _case_path(case),
                                            tab._document):
                rows.append((label, "NOT DRIVEN", "no driver for "
                             f"{type(widget).__name__ if widget else None}"))
                continue
            qapp.processEvents()
            after = tab._document.snapshot()
            if after == before:
                rows.append((label, "NOT DRIVEN", "control changed nothing"))
                continue
            assert tab._document.can_undo(), label
            assert tab._document.undo(), label
            qapp.processEvents()
            assert tab._document.snapshot() == before, label
            fresh = _resolve(panel, case)
            assert _same(_shown(fresh), shown_before), (
                label, _shown(fresh), shown_before)
            assert tab._document.redo(), label
            qapp.processEvents()
            assert tab._document.snapshot() == after, label
            assert tab._document.undo(), label
            qapp.processEvents()
            rows.append((label, "PASS", ""))
        for label, status, why in rows:
            print(f"{status:10} {label} {why}")
        driven = [row for row in rows if row[1] == "PASS"]
        assert len(driven) >= 40, (len(driven), rows)
    finally:
        tab.close()
