"""Q7b-2: cycle through group targets + nested own-position rule."""
from __future__ import annotations
import os; os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from core import theme_schema as schema
from ui.widgets.theme_designer import container_geometry as g
def _c(cid,x=0,y=0,w=150,h=100,layer=0): return {"id":cid,"label":cid,"visible":True,"layer":layer,"width":w,"height":h,"border":"none","blocks":{},"position":{"mode":"canvas","anchor":"top_left","canvas":{"x":x,"y":y}}}
def _tie(cid,t,x=0,y=0,layer=1,kind=None,tp="top_left"):
    c=_c(cid,0,0,150,100,layer); e={"anchor":"top_left","target":t,"targetPoint":tp,"x":x,"y":y,"unit":"px"}
    if kind: e["targetKind"]=kind
    c["position"]={"mode":"edge","anchor":"top_left","edge":e}; return c

def test_member_tied_to_own_group_box_rejected():
    trunk=_c("trunk",0,0,200,200); m=_tie("m","trunk",kind="group")
    assert g.tie_cycle_reason([trunk,m],"m","trunk",target_kind="group")

def test_A_to_B_box_with_member_tied_to_A_rejected():
    A=_c("A"); B=_c("B",300,0,200,200); bmem=_tie("bmem","B",10,10)
    conts=[_tie("A","B",kind="group"),B,_tie("bmem","B",10,10)]  # A->B box + bmem->A
    assert g.tie_cycle_reason(conts,"A","B",target_kind="group")

def test_group_tied_to_containing_group_rejected():
    t=_c("t",0,0,200,200); br=_tie("br","t",10,10)
    assert g.tie_cycle_reason([t,br],"t","t",target_kind="group")
    assert g.tie_cycle_reason([t,br],"br","t",target_kind="group")

def test_plain_convoy_and_two_convoys_pass():
    t=_c("t",0,0,200,200); br=_tie("br","t",10,10)
    assert not g.tie_cycle_reason([t,br],"br","t")
    c1=_c("c1",0,0,100,100); c1b=_tie("c1b","c1",5,5); c2=_c("c2",500,500,100,100); c2b=_tie("c2b","c2",5,5)
    assert not g.tie_cycle_reason([c1,c1b,c2,c2b],"c1b","c2",target_kind="group")

def test_legal_targets_consistent_with_checker():
    A=_c("A"); B=_c("B",300,0,200,200); bmem=_tie("bmem","B",10,10)
    conts=[A,B,bmem]
    shown={t["id"] for t in g.legal_targets(conts,{},"A")}
    for t in g.legal_targets(conts,{},"A"):
        kind=t["kind"]; assert not g.tie_cycle_reason(conts,"A",t["id"],target_kind=kind),t
    # rejected ones not shown
    assert "A" not in shown

def test_nested_own_position_inner_ignored_soft():
    def _tiec(cid,t,layer,w=100,h=100):
        c=_c(cid,0,0,w,h,layer); c["position"]={"mode":"edge","anchor":"top_left","edge":{"anchor":"top_left","target":t,"targetPoint":"top_left","x":0,"y":0,"unit":"px"}}; return c
    theme={"kind":"scripture","canvas":{"width":1920,"height":1080},
      "containers":[_c("o",0,0,400,400),_tiec("i","o",2,200,200),_tie("y","i",layer=3),_tie("x","o",layer=1)],
      "groups":{"o":{"positionDriver":"group","position":{"mode":"canvas","anchor":"top_left","canvas":{"x":0,"y":0}}},
                "i":{"positionDriver":"group","position":{"mode":"canvas","anchor":"top_left","canvas":{"x":9,"y":9}}}}}
    n,rep=schema.normalize_theme(theme)
    assert n["groups"]["o"]["positionDriver"]=="group" and n["groups"]["i"]["positionDriver"]=="trunk"
    assert any("nested" in w.lower() for w in rep.warnings)
