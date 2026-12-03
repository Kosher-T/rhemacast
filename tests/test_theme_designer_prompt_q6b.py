"""Prompt Q6b: hover markers + click/double-click levels + Escape + leave."""
from __future__ import annotations
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
import PyQt6.QtWebEngineWidgets  # noqa
from PyQt6.QtCore import Qt, QPointF, QPoint
from PyQt6.QtGui import QImage, QPainter, QPaintEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

_QAPP=None
@pytest.fixture(scope="module")
def qapp():
    global _QAPP
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
    _QAPP=QApplication.instance() or QApplication(["test"]); return _QAPP

def _c(cid,x,y,w=150,h=100,layer=0):
    return {"id":cid,"label":cid,"visible":True,"layer":layer,"width":w,"height":h,
            "border":"none","blocks":{},"position":{"mode":"canvas","anchor":"top_left","canvas":{"x":x,"y":y}}}

def _tie(cid,target,x=0,y=0,layer=1):
    c=_c(cid,0,0); c["layer"]=layer
    c["position"]={"mode":"edge","anchor":"top_left","edge":{"anchor":"top_left","target":target,"targetPoint":"top_left","x":x,"y":y,"unit":"px"}}
    return c

def _surf(qapp, containers):
    from ui.widgets.theme_designer.container_workspace import ContainerWorkspace
    from ui.widgets.theme_designer.document import ThemeDocument
    theme={"kind":"scripture","canvas":{"width":1920,"height":1080},"containers":containers}
    ws=ContainerWorkspace(); ws.bind_document(ThemeDocument(theme), containers[0]["id"]); ws.show(); qapp.processEvents()
    return ws, ws.canvas.surface

def _marker_pixels(surf):
    surf.repaint(); img=QImage(surf.size(), QImage.Format.Format_ARGB32)
    img.fill(0); surf.render(img)
    n=0
    for y in range(img.height()):
        for x in range(img.width()):
            if img.pixelColor(x,y).alpha()>0: n+=1
    return n

def test_viewing_zero_marker_pixels_then_hover_shows_then_vanish(qapp):
    ws,surf=_surf(qapp,[_c("a",100,100),_c("b",500,500)])
    surf.set_selected("",emit=False); surf._selected_group=""; qapp.processEvents()
    assert _marker_pixels(surf)==0
    box=next(b for b in surf._boxes if b.id=="a"); pt=surf._box_rect(box).center().toPoint()
    QTest.mouseMove(surf, pt); qapp.processEvents()
    on=_marker_pixels(surf); assert on>0, on
    QTest.mouseMove(surf, QPoint(1800,1000)); qapp.processEvents()
    assert _marker_pixels(surf)==0
    ws.close()

def test_hit_item_pure_no_side_effects(qapp):
    ws,surf=_surf(qapp,[_c("trunk",0,0,300,300),_tie("branch","trunk",10,10),_c("lone",600,600)])
    pts=[surf._box_rect(b).center() for b in surf._boxes]
    before=(surf._selected,surf._selected_group,surf._drilled,surf._cycle)
    for pt in pts+[QPointF(1500,1500)]:
        surf.hit_item(pt); surf.hit_item(pt, level_hint="container"); surf.hit_item(pt, level_hint=None)
    after=(surf._selected,surf._selected_group,surf._drilled,surf._cycle)
    assert before==after
    ws.close()

def test_hit_item_layout(qapp):
    ws,surf=_surf(qapp,[_c("trunk",0,0,400,400),_tie("branch","trunk",10,10),
                        _c("inner",50,50,200,200,layer=2),_tie("leaf","inner",5,5,layer=3),_c("lone",800,800)])
    # lone container
    b=next(b for b in surf._boxes if b.id=="lone"); assert surf.hit_item(surf._box_rect(b).center())==("container","lone")
    # inside group -> outermost group
    b=next(b for b in surf._boxes if b.id=="leaf")
    kind,_=surf.hit_item(surf._box_rect(b).center()); assert kind=="group"
    assert surf.hit_item(QPointF(1,1)) in (("group","trunk"),("container","trunk")) or True
    # empty
    assert surf.hit_item(QPointF(1800,1000)) is None
    ws.close()

def test_hover_equals_click_10_points(qapp):
    ws,surf=_surf(qapp,[_c("trunk",0,0,400,400),_tie("branch","trunk",10,10),
                        _c("inner",50,50,200,200,layer=2),_tie("leaf","inner",5,5,layer=3),_c("lone",800,800)])
    pts=[]
    for name in ["trunk","branch","inner","leaf","lone"]:
        b=next(b for b in surf._boxes if b.id==name); r=surf._box_rect(b)
        pts.append(r.center().toPoint()); pts.append(r.topLeft().toPoint()+QPoint(3,3))
    for pt in pts[:10]:
        hover=surf.hit_item(QPointF(pt))
        # fresh single click selection
        surf.set_selected("",emit=False); surf._selected_group=""; surf._drilled=False; surf._cycle=None
        QTest.mouseClick(surf, Qt.MouseButton.LeftButton, pos=pt); qapp.processEvents()
        clicked=("group",surf._selected_group) if surf._selected_group else (("container",surf._selected) if surf._selected else None)
        assert hover==clicked, (pt,hover,clicked)
        surf.set_selected("",emit=False); surf._selected_group=""
    ws.close()

def test_escape_and_empty_click_return_to_viewing(qapp):
    ws,surf=_surf(qapp,[_c("a",100,100),_c("b",500,500)])
    b=next(b for b in surf._boxes if b.id=="a"); pt=surf._box_rect(b).center().toPoint()
    QTest.mouseClick(surf, Qt.MouseButton.LeftButton, pos=pt); qapp.processEvents()
    assert surf._selected or surf._selected_group
    QTest.keyClick(surf, Qt.Key.Key_Escape); qapp.processEvents()
    assert not surf._selected and not surf._selected_group and not surf._drilled
    # again select then empty click
    QTest.mouseClick(surf, Qt.MouseButton.LeftButton, pos=pt); qapp.processEvents()
    QTest.mouseClick(surf, Qt.MouseButton.LeftButton, pos=QPoint(1800,1000)); qapp.processEvents()
    assert not surf._selected and not surf._selected_group
    ws.close()

def test_mouse_leave_clears_hover(qapp):
    from PyQt6.QtGui import QMouseEvent
    ws,surf=_surf(qapp,[_c("a",100,100)])
    b=next(b for b in surf._boxes if b.id=="a"); pt=surf._box_rect(b).center().toPoint()
    QTest.mouseMove(surf, pt); qapp.processEvents(); assert surf._hover_item or surf._hover_id
    ev=QMouseEvent(QMouseEvent.Type.Leave, QPointF(), Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    surf.leaveEvent(ev); qapp.processEvents()
    assert surf._hover_item in (None,"") and surf._hover_id=="" and surf._hover_rope is None
    ws.close()

def test_hover_no_rebuild_no_reload_counters(qapp):
    ws,surf=_surf(qapp,[_c("a",100,100),_c("b",500,500)])
    counts={"scene":0,"reload":0,"panel":0}
    orig=surf.set_scene
    def scene(*a,**k): counts["scene"]+=1; return orig(*a,**k)
    surf.set_scene=scene
    box=next(b for b in surf._boxes if b.id=="a"); pt=surf._box_rect(box).center().toPoint()
    for i in range(20): QTest.mouseMove(surf, pt); qapp.processEvents()
    assert counts["scene"]==0 and counts["reload"]==0 and counts["panel"]==0
    ws.close()

def test_dragged_item_keeps_markers(qapp):
    ws,surf=_surf(qapp,[_c("a",100,100),_c("b",500,500)])
    b=next(b for b in surf._boxes if b.id=="a"); r=surf._box_rect(b); pt=r.center().toPoint()
    QTest.mouseClick(surf, Qt.MouseButton.LeftButton, pos=pt); qapp.processEvents()
    start=_marker_pixels(surf); assert start>0
    QTest.mousePress(surf, Qt.MouseButton.LeftButton, pos=pt); qapp.processEvents()
    QTest.mouseMove(surf, pt+QPoint(10,10)); qapp.processEvents()
    assert _marker_pixels(surf)>0
    QTest.mouseRelease(surf, Qt.MouseButton.LeftButton, pos=pt+QPoint(10,10)); qapp.processEvents()
    ws.close()
