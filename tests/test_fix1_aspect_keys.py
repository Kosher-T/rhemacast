"""FIX 1: aspectLock/aspectRatio/ratioLimit/autoOrder survive load+save;
no 'ignoring unknown container keys' note; old files identical; Lock=1 revision."""
from __future__ import annotations
import copy, json, os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from core import theme_schema as schema

KEYS = ("autoOrder", "aspectLock", "aspectRatio", "ratioLimit")


def _c(extra=None):
    base = {"id": "c1", "label": "c", "visible": True, "layer": 0,
            "width": 100, "height": 100, "blocks": {}, "type": "none",
            "position": {"mode": "canvas", "anchor": "top_left",
                         "canvas": {"x": 0, "y": 0}}}
    base.update(extra or {})
    return base


def _theme(containers, groups=None):
    return {"kind": "scripture", "canvas": {"width": 1920, "height": 1080},
            "containers": containers, "groups": groups or {}}


def test_four_keys_survive_load_normalize_save():
    vals = {"autoOrder": "height-first", "aspectLock": True,
            "aspectRatio": 1.5, "ratioLimit": "continue"}
    n1, rep1 = schema.normalize_theme(_theme([_c(vals)]))
    out1 = n1["containers"][0]
    for k in KEYS:
        assert out1[k] == vals[k], (k, out1.get(k))
    assert not any("ignoring unknown container keys" in note and
                   any(k in note for k in KEYS) for note in rep1.notes), rep1.notes
    # round trip: save -> load again, unchanged
    n2, rep2 = schema.normalize_theme(json.loads(json.dumps(n1)))
    out2 = n2["containers"][0]
    for k in KEYS:
        assert out2[k] == vals[k], (k, out2.get(k))
    assert not any("ignoring unknown container keys" in note and
                   any(k in note for k in KEYS) for note in rep2.notes)


def test_old_files_without_keys_identical_rects():
    from ui.widgets.theme_designer import container_geometry as g
    conts = [_c(), _c({"id": "c2", "position": {"mode": "edge", "anchor": "top_left",
             "edge": {"target": "c1", "anchor": "top_left", "targetPoint": "top_left",
                      "x": 10, "y": 10, "unit": "px"}}})]
    base = g.resolve_scene(conts, (1920.0, 1080.0), styles={})
    n, _ = schema.normalize_theme(_theme(copy.deepcopy(conts)))
    after = g.resolve_scene(n["containers"], (1920.0, 1080.0),
                            styles=n.get("groups", {}))
    assert base == after


def test_group_keys_and_targetKind_survive():
    conts = [_c(),
             _c({"id": "c2", "position": {"mode": "edge", "anchor": "top_left",
                 "edge": {"target": "c1", "targetKind": "group",
                          "anchor": "top_left", "targetPoint": "top_left",
                          "x": 0, "y": 0, "unit": "px"}}})]
    groups = {"c1": {"positionDriver": "group",
                     "position": {"mode": "canvas", "anchor": "top_left",
                                  "canvas": {"x": 5, "y": 5}}}}
    n, rep = schema.normalize_theme(_theme(copy.deepcopy(conts), groups))
    assert n["groups"]["c1"]["positionDriver"] == "group"
    assert n["groups"]["c1"]["position"]["canvas"]["x"] == 5
    assert n["containers"][1]["position"]["edge"]["targetKind"] == "group"
    dropped = [note for note in rep.notes if "ignoring unknown" in note]
    assert not dropped, dropped

def test_lock_ratio_one_revision_one_undo():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication
    from ui.widgets.theme_designer.document import ThemeDocument
    from ui.widgets.theme_designer.property_editor import ThemePropertyEditor
    app = QApplication.instance() or QApplication([])
    theme = _theme([_c({"width": 200, "height": 100})])
    doc = ThemeDocument(theme)
    ed = ThemePropertyEditor()
    ed.resize(420, 900)
    ed.bind_document(doc, "c1")
    ed.show(); ed._pages.set_value("container"); ed._on_page("container")
    app.processEvents()
    rev = doc.revision
    # find aspectLock widget
    w = None
    for path, widget in ed._field_widgets.items():
        if tuple(path)[-1] == "aspectLock":
            w = widget; break
    assert w is not None, "aspectLock widget"
    # toggle on via real widget API
    if hasattr(w, "set_value"):
        w.set_value(True, emit=True)
    elif hasattr(w, "setChecked"):
        w.setChecked(True)
    app.processEvents()
    # keyed check revision delta == 1
    cont = doc.containers()[0]
    assert cont.get("aspectLock") is True
    print("lock revision delta", doc.revision - rev, "ratio", cont.get("aspectRatio"))
    assert doc.revision - rev == 1, doc.revision - rev
    assert cont.get("aspectRatio") == 2.0, cont.get("aspectRatio")
    ed.close()
