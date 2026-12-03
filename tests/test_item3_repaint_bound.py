"""S2 ITEM 3.4: one edit repaints only bound rows; time budget generous."""
import os, time, statistics
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QEvent, QObject
from ui.widgets.theme_designer import ThemePropertyEditor
from ui.theme_kit import PropertySection

def _app(): return QApplication.instance() or QApplication([])

def _mk(cid,x=0):
    return {"id":cid,"label":cid,"type":"verse","visible":True,"layer":0,"opacity":1.0,
      "position":{"mode":"canvas","anchor":"top_left","canvas":{"x":x,"y":0}},
      "width":400,"height":300,"blocks":{"text":{"size":"44px"},"body":{}}}

def _theme():
    return {"kind":"scripture","canvas":{"width":1920,"height":1080},"groups":{},
      "containers":[_mk("c1"),_mk("c2",100)]}

def _open_all(app,t):
    for sec in t.findChildren(PropertySection):
        if not sec.header._expanded: sec.set_expanded(True); sec.expanded_changed.emit(sec.state_key,True)
    app.processEvents()

class PaintFilter(QObject):
    def __init__(self): super().__init__(); self.widgets=set(); self.count=0
    def eventFilter(self, obj, ev):
        if ev.type()==QEvent.Type.Paint: self.widgets.add(id(obj)); self.count+=1
        return False

def test_edit_repaints_bounded(qapp):
    app=_app(); t=ThemePropertyEditor(text_only=True); t.load_theme(_theme()); t.show(); app.processEvents(); _open_all(app,t)
    size=None
    for w,spec,path in t._bound_widgets:
        if str(path[-1])=="size" and "blocks.text" in ".".join(map(str,path)): size=w; break
    assert size is not None
    size.set_value("44px", emit=True); app.processEvents()
    rebuilds=[0]; orig=t._rebuild
    def counted(): rebuilds[0]+=1; return orig()
    t._rebuild=counted
    f=PaintFilter(); app.installEventFilter(f); app.processEvents(); f.widgets=set(); f.count=0; rebuilds[0]=0
    start=time.perf_counter(); size.set_value("45px", emit=True); app.processEvents(); app.processEvents(); elapsed=(time.perf_counter()-start)*1000
    app.removeEventFilter(f)
    N=12; MARGIN=6
    assert len(f.widgets) <= N+MARGIN, len(f.widgets)
    assert f.count <= N+MARGIN+4, f.count
    assert rebuilds[0]==0, rebuilds[0]  # keyed; no panel rebuild
    assert elapsed < 20*4, elapsed  # generous 4x budget vs ~20ms target
    t.close()
