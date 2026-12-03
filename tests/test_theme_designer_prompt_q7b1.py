"""Q7b-1 group-box targets (Python resolver only)."""
from __future__ import annotations
import os; os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from ui.widgets.theme_designer import container_geometry as g
CANVAS=(1920.0,1080.0)
def _c(cid,x,y,w=150,h=100,layer=0):
    return {"id":cid,"label":cid,"visible":True,"layer":layer,"width":w,"height":h,"border":"none","blocks":{},"position":{"mode":"canvas","anchor":"top_left","canvas":{"x":x,"y":y}}}
def _tie(cid,t,x=0,y=0,layer=1,kind=None,tp="top_left",anchor="top_left",w=150,h=100):
    c=_c(cid,0,0,w,h,layer); e={"anchor":anchor,"target":t,"targetPoint":tp,"x":x,"y":y,"unit":"px"}
    if kind: e["targetKind"]=kind
    c["position"]={"mode":"edge","anchor":anchor,"edge":e}; return c

def test_container_tied_to_group_box():
    trunk=_c("trunk",100,100,200,200); branch=_tie("branch","trunk",10,10)
    lone=_tie("lone","trunk",5,5,kind="group",tp="bottom_right",layer=3)
    sc=g.resolve_scene([trunk,branch,lone],CANVAS,styles={})
    # group padded box (100,100,210,210) bottom_right + (5,5)
    assert abs(sc["lone"]["x"]-305)<0.01 and abs(sc["lone"]["y"]-305)<0.01

def test_container_target_unchanged_when_kind_absent():
    trunk=_c("trunk",100,100,200,200); branch=_tie("branch","trunk",10,10)
    a=_tie("a","trunk",0,0,layer=3); b=_tie("a","trunk",0,0,kind="container",layer=3)
    s1=g.resolve_scene([trunk,branch,a],CANVAS,styles={})["a"]; s2=g.resolve_scene([trunk,branch,b],CANVAS,styles={})["a"]
    assert s1==s2

def test_no_own_position_identical_to_today():
    trunk=_c("trunk",50,50,200,200); branch=_tie("branch","trunk",10,10)
    assert g.resolve_scene([trunk,branch],CANVAS,styles={})==g.resolve_scene([trunk,branch],CANVAS,styles={"trunk":{"positionDriver":"trunk"}})
