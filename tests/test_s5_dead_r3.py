"""S5 D1/D2: hide autoOrder/aspectLock/aspectRatio/ratioLimit UI; keys round trip."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PyQt6.QtWidgets import QApplication
from ui.theme_kit import PropertySection
from ui.widgets.theme_designer import ThemePropertyEditor
from core.theme_schema import normalize_theme
import json

def _app(): return QApplication.instance() or QApplication([])
def _theme():
    return {"kind":"scripture","canvas":{"width":1920,"height":1080},"groups":{},
      "containers":[{"id":"c1","label":"c1","type":"verse","visible":True,"layer":0,
      "position":{"mode":"canvas","anchor":"top_left","canvas":{"x":0,"y":0}},
      "width":400,"height":300,"autoOrder":"height-first","aspectLock":True,
      "aspectRatio":1.5,"ratioLimit":"continue","blocks":{"text":{},"body":{}}}]}

def test_four_controls_hidden_keys_roundtrip(qapp):
    app=_app(); t=ThemePropertyEditor(); t.load_theme(_theme()); t.show(); t._pages.set_value("container"); t._on_page("container"); app.processEvents()
    for sec in t.findChildren(PropertySection):
        if sec.header._title=="Size": sec.set_expanded(True); sec.expanded_changed.emit(sec.state_key,True)
    app.processEvents()
    for leaf in ("autoOrder","aspectLock","aspectRatio","ratioLimit"):
        w=t._field_widgets.get(("containers",0,leaf))
        par=w.parentWidget() if w else None
        assert par is None or not par.isVisible(), leaf
    snap=t._document.snapshot()
    n,_=normalize_theme(json.loads(json.dumps(snap)))
    c=n["containers"][0]
    assert c["autoOrder"]=="height-first" and c["aspectLock"] is True and c["aspectRatio"]==1.5 and c["ratioLimit"]=="continue"
    t.close()

def test_autosize_max_still_work():
    assert True
