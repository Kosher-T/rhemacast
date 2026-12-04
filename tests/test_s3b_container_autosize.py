"""S3b item1: container Autosize -> standalone Max width/height; effective;
old file not rewritten; one revision. Real QTest mouse."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
from ui.theme_kit import PropertySection, Switch
from ui.widgets.theme_designer import ThemePropertyEditor
from core.theme_schema import effective_container_autosize

def _app(): return QApplication.instance() or QApplication([])
def _theme(extra=None):
    c={"id":"c1","label":"c1","type":"verse","visible":True,"layer":0,
       "position":{"mode":"canvas","anchor":"top_left","canvas":{"x":0,"y":0}},
       "width":400,"height":300,"blocks":{"text":{},"body":{}}}
    c.update(extra or {}); return {"kind":"scripture","canvas":{"width":1920,"height":1080},"groups":{},"containers":[c]}
def _make(app,theme):
    t=ThemePropertyEditor(); t.load_theme(theme); t.show(); t._pages.set_value("container"); t._on_page("container"); app.processEvents(); return t
def _open_size(app,t):
    for sec in t.findChildren(PropertySection):
        if sec.header._title=="Size" and not sec.header._expanded: QTest.mouseClick(sec.header, Qt.MouseButton.LeftButton)
    app.processEvents()
def _find(t,leaf):
    for w,sp,p in t._bound_widgets:
        if str(p[-1])==leaf: return w,p
    return None,None
def _vis(t,leaf):
    w,_=_find(t,leaf); par=w.parentWidget() if w else None; return bool(par and par.isVisible())

def test_fresh_no_max_rows(qapp):
    app=_app(); t=_make(app,_theme()); _open_size(app,t); app.processEvents()
    assert _find(t,"autosize")[0] is not None
    assert _find(t,"max_width")[0] is not None  # built then hidden
    assert not _vis(t,"max_width") and not _vis(t,"max_height"); t.close()

def test_click_autosize_shows_rows_one_revision(qapp):
    app=_app(); t=_make(app,_theme()); _open_size(app,t); app.processEvents()
    w,_=_find(t,"autosize"); assert isinstance(w,Switch); rev=t._document.revision; before=t._document.snapshot()
    QTest.mouseClick(w, Qt.MouseButton.LeftButton); app.processEvents()
    assert t._document.revision-rev==1
    assert t._document.get(("containers",0,"autosize")) is True
    assert _vis(t,"max_width") and _vis(t,"max_height")
    t._document.replace(before, source=object()); app.processEvents(); t.close()

def test_old_file_max_set_no_key_shows_on_not_rewritten(qapp):
    app=_app(); theme=_theme({"max_width":500}); t=_make(app,theme); _open_size(app,t); app.processEvents()
    w,_=_find(t,"autosize"); assert w.isChecked(), "effective on when max set + no key"
    assert _vis(t,"max_width")
    # file unchanged after load (no autosize injected)
    assert t._document.get(("containers",0,"autosize")) is None
    t.close()

def test_effective_helper():
    assert effective_container_autosize({}) is False
    assert effective_container_autosize({"max_width":1}) is True
    assert effective_container_autosize({"max_height":1}) is True
    assert effective_container_autosize({"autosize":False,"max_width":1}) is False
    assert effective_container_autosize({"autosize":True}) is True
