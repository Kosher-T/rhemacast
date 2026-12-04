"""S3b item2: caption; lazy min_size + Resize order; switch states."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
from ui.theme_kit import PropertySection, Switch
from ui.widgets.theme_designer import ThemePropertyEditor

def _app(): return QApplication.instance() or QApplication([])
def _theme(autosize=None, order=None):
    t={}; 
    if autosize is not None: t["autosize"]=autosize
    if order is not None: t["autosize_order"]=order
    return {"kind":"scripture","canvas":{"width":1920,"height":1080},"groups":{},
      "containers":[{"id":"c1","label":"c1","type":"verse","visible":True,"layer":0,
      "position":{"mode":"canvas","anchor":"top_left","canvas":{"x":0,"y":0}},
      "width":400,"height":300,"blocks":{"text":t,"body":{}}}]}
def _make(app,theme):
    t=ThemePropertyEditor(text_only=True); t.load_theme(theme); t.show(); app.processEvents(); return t
def _open_font(app,t):
    for sec in t.findChildren(PropertySection):
        if sec.header._title=="Font" and not sec.header._expanded: QTest.mouseClick(sec.header,Qt.MouseButton.LeftButton)
    app.processEvents()
def _has(t,leaf):
    return any(str(p[-1])==leaf for _w,_s,p in t._bound_widgets)

def test_caption_follows_choice(qapp):
    app=_app(); t=_make(app,_theme(True,"font-first")); _open_font(app,t); app.processEvents()
    t._refresh_autosize(("containers",0,"blocks","text")); app.processEvents()
    cap=t._autosize_caption; assert cap is not None
    assert "Font shrinks first." in cap.text(), cap.text()
    t.close()

def test_lazy_off_not_built_on_built(qapp):
    app=_app(); t=_make(app,_theme(False)); _open_font(app,t); app.processEvents()
    # not built when off
    assert not any(str(p[-1])=="autosize_order" for _w,_s,p in t._bound_widgets)
    w=None
    for ww,sp,p in t._bound_widgets:
        if str(p[-1])=="autosize": w=ww; break
    assert isinstance(w,Switch)
    QTest.mouseClick(w,Qt.MouseButton.LeftButton); app.processEvents()
    assert any(str(p[-1])=="autosize_order" for _w,_s,p in t._bound_widgets); t.close()
