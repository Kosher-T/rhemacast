"""S2 ITEM 1: Visible + Opacity read/write truth. Real Qt + QTest."""
from __future__ import annotations
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLineEdit
from ui.theme_kit import PropertySection, Switch
from ui.theme_kit.number_field import NumberField
from ui.widgets.theme_designer import ThemePropertyEditor
from core.theme_schema import effective_visible, effective_opacity

def _app():
    app = QApplication.instance() or QApplication([]); return app

def _theme(container_extra=None, text_extra=None, group=None):
    c = {"id":"c1","label":"c1","type":"verse","visible":True,"layer":0,
         "position":{"mode":"canvas","anchor":"top_left","canvas":{"x":0,"y":0}},
         "width":400,"height":300,"blocks":{"text":{},"body":{}}}
    if container_extra is not None:
        c.update(container_extra)
    if text_extra is not None:
        c["blocks"]["text"].update(text_extra)
    return {"kind":"scripture","canvas":{"width":1920,"height":1080},
            "groups": group or {}, "containers":[c]}

def _make(app, theme, page="container", selected=None):
    t=ThemePropertyEditor(); t.load_theme(theme, selected); t.show()
    t._pages.set_value(page); t._on_page(page); app.processEvents(); return t

def _open_all(app, t):
    for sec in t.findChildren(PropertySection):
        if not sec.header._expanded:
            QTest.mouseClick(sec.header, Qt.MouseButton.LeftButton)
    app.processEvents()

def _find(t, leaf, contains=None):
    for w,spec,path in t._bound_widgets:
        if str(path[-1])==leaf and (contains is None or contains in ".".join(map(str,path))):
            return w,path
    return None,None

# shared helpers
def test_shared_helpers_absent():
    assert effective_visible({}) is True and effective_visible({"visible":False}) is False
    assert effective_opacity({})==1.0 and effective_opacity({"opacity":0.33})==0.33
    assert effective_opacity({"opacity":5})==1.0 and effective_opacity(None)==1.0

def test_container_visible_absent_on(qapp):
    app=_app(); t=_make(app,_theme({"visible":None})); _open_all(app,t)
    w,_=_find(t,"visible","containers.0"); assert isinstance(w,Switch); assert w.isChecked(); t.close()

def test_container_visible_false_off(qapp):
    app=_app(); t=_make(app,_theme({"visible":False})); _open_all(app,t)
    w,_=_find(t,"visible","containers.0"); assert not w.isChecked(); t.close()

def test_text_visible_absent_on(qapp):
    app=_app(); t=_make(app,_theme(),page="text",selected="c1")
    _open_all(app,t)
    w,_=_find(t,"visible","blocks.text"); assert w is not None and w.isChecked(); t.close()

def test_opacity_absent_100(qapp):
    app=_app(); t=_make(app,_theme({"opacity":None})); _open_all(app,t)
    w,_=_find(t,"opacity","containers.0"); assert isinstance(w,NumberField); assert w.numeric_value()==100; t.close()

def test_opacity_percent_stored_roundtrip(qapp):
    app=_app(); t=_make(app,_theme({"opacity":0.5})); _open_all(app,t)
    w,_=_find(t,"opacity","containers.0"); assert w.numeric_value()==50
    w.set_value(33, emit=True); app.processEvents()
    assert t._document.get(("containers",0,"opacity"))==0.33, t._document.get(("containers",0,"opacity"))
    # Stage preview reads the same stored value the renderer uses.
    assert effective_opacity(t._document.snapshot()["containers"][0])==0.33
    t.close()

def test_opacity_clamp_150(qapp):
    app=_app(); t=_make(app,_theme({"opacity":1.0})); _open_all(app,t)
    w,_=_find(t,"opacity","containers.0"); w.set_value(150, emit=True); app.processEvents()
    assert w.numeric_value()==100 and t._document.get(("containers",0,"opacity"))==1.0; t.close()

def test_opacity_undo_restores(qapp):
    app=_app(); t=_make(app,_theme({"opacity":0.5})); _open_all(app,t)
    snap=t._document.snapshot()
    w,_=_find(t,"opacity","containers.0"); before=w.numeric_value(); w.set_value(10, emit=True); app.processEvents()
    t._document.replace(snap, source=object()); app.processEvents(); _open_all(app,t)
    w,_=_find(t,"opacity","containers.0"); assert w.numeric_value()==before, (w.numeric_value(),before); t.close()
