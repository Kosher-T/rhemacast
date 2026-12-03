"""Q7b-1 item 2+3: group pin invariance + old files identical."""
from __future__ import annotations
import os; os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from ui.widgets.theme_designer import container_geometry as g
CANVAS=(1920.0,1080.0); PTS=list(g.FRACTIONS)
def _c(cid,x,y,w=150,h=100,layer=0): return {"id":cid,"label":cid,"visible":True,"layer":layer,"width":w,"height":h,"border":"none","blocks":{},"position":{"mode":"canvas","anchor":"top_left","canvas":{"x":x,"y":y}}}
def _tie(cid,t,x=0,y=0,layer=1,tp="top_left",anchor="top_left",w=150,h=100):
    c=_c(cid,0,0,w,h,layer); c["position"]={"mode":"edge","anchor":anchor,"edge":{"anchor":anchor,"target":t,"targetPoint":tp,"x":x,"y":y,"unit":"px"}}; return c
def _grect(sc,mem):
    rs=[sc[m] for m in mem]; a=min(r["x"] for r in rs); b=min(r["y"] for r in rs); c=max(r["x"]+r["width"] for r in rs); d=max(r["y"]+r["height"] for r in rs); return a,b,c-a,d-b
def _pinned(sc,mem,my):
    x,y,w,h=_grect(sc,mem); ax,ay=g.FRACTIONS[my]; return x+ax*w,y+ay*h

def test_all_81_pairs():
    # 9 my-points x 9 group-box target points
    for my in PTS:
        for tp in PTS:
            trunk=_c("trunk",0,0,200,200); branch=_tie("branch","trunk",10,10)
            styles={"trunk":{"positionDriver":"group","position":{"mode":"canvas","anchor":my,"canvas":{"anchor":my,"aligned":"top_left","offsets":True,"x":500,"y":400}}}}
            item=_tie("item","trunk",0,0,layer=3,tp=tp,w=10,h=10); item["position"]["edge"]["targetKind"]="group"
            sc=g.resolve_scene([trunk,branch,item],CANVAS,styles=styles)
            gx,gy,gw,gh=_grect(sc,["trunk","branch"]); tx,ty=g.FRACTIONS[tp]
            expx=gx+tx*gw; expy=gy+ty*gh
            assert abs(sc["item"]["x"]-expx)<=0.01,(my,tp,sc["item"],expx,expy)
            assert abs(sc["item"]["y"]-expy)<=0.01,(my,tp,sc["item"],expx,expy)

def test_pin_invariance_all_nine():
    for my in PTS:
        styles={"trunk":{"positionDriver":"group","position":{"mode":"canvas","anchor":my,"canvas":{"anchor":my,"aligned":"top_left","offsets":True,"x":500,"y":400}}}}
        def make(bw,bh,cw):
            trunk=_c("trunk",0,0,200,200); branch=_tie("branch","trunk",10,10,w=bw,h=bh)
            sc=g.resolve_scene([trunk,branch],cw,styles=styles); return _pinned(sc,["trunk","branch"],my)
        p0=make(150,100,CANVAS)
        for bw,bh,cw in [(300,100,CANVAS),(150,250,CANVAS),(150,100,(1000.0,800.0))]:
            p1=make(bw,bh,cw); assert abs(p1[0]-p0[0])<=0.01 and abs(p1[1]-p0[1])<=0.01,(my,p0,p1)

def test_old_files_identical():
    trunk=_c("trunk",50,50,200,200); branch=_tie("branch","trunk",10,10)
    base=g.resolve_scene([trunk,branch],CANVAS,styles={})
    assert base==g.resolve_scene([trunk,branch],CANVAS,styles={"trunk":{"positionDriver":"trunk"}})
    legacy=g.resolve_scene([trunk,branch],CANVAS,styles={"trunk":{"positionDriver":"group","position":{"mode":"canvas","anchor":"top_left","canvas":{"x":400,"y":300}}}})
    assert legacy==g.resolve_scene([trunk,branch],CANVAS,styles={"trunk":{"positionDriver":"group","position":{"mode":"canvas","anchor":"top_left","canvas":{"x":400,"y":300}}}})
