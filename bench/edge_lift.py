"""Follow a flat's last wet contacts as it lifts level or onto one corner."""
import argparse
import ctypes as ct
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from press_impression import Engine, ROOT, action, geometry, save
from engine import HAIR_FIELDS, TRANSFER_KINDS
from film_view import FilmView
from flick_body import RECT
from flick_optics import color_text, contrast, filmed, score, signature, widths
from flick_tracks import read_tracks
from lift_gesture_replay import receiver_actions
from live_squeeze import EVENT
from pose_clock import shape_lift
from relief_displacement import kernel

OUT = ROOT/"outputs/paint-physics/evidence/edge-lift"
PINK = ROOT/"outputs/paint-physics/evidence/flick-optics/flick-pink.json"
HOOK = "float(p.lean) * a.u * .56f"


def build():
    # A tilted plane can be referenced at its center or its lower edge. Only
    # the local indentation changes. Keep the pressure clock and handle path.
    src = (ROOT/"engine/src/bristle.cpp").read_text()
    raw = "float(p.lean)*a.u*.56f"
    broad = "float(p.lean) * center / std::max(1.f, root_scale) * .56f"
    old = src
    src = src.replace(" - "+HOOK, " - edge_offset(float(p.lean),a.u)")
    src = src.replace(" + "+HOOK, " + edge_offset(float(p.lean),a.u)")
    src = src.replace("+"+raw,"+edge_offset(float(p.lean),a.u)")
    src = src.replace(broad,"edge_offset(float(p.lean),center/std::max(1.f,root_scale))")
    assert src.count("edge_offset(")==6 and src!=old
    # Keep traced events and public state available in both branches.
    before = old[old.index("    void wet_bundles"):old.index("    void stroke(")]
    after = src[src.index("    void wet_bundles"):src.index("    void stroke(")]
    return kernel('extern "C" void set_edge_probe(int origin,int fine){edge_origin=origin;edge_refine=fine;}',[
        ("struct Tables {","""static int edge_origin=0,edge_refine=1;
float edge_offset(float lean,float root) {
    return .56f*(lean*root-(edge_origin ? std::abs(lean) : 0.f));
}
struct Tables {"""),(before,after),("ceil(sweep / .72)","ceil(sweep / (.72/edge_refine))"),
        ("ceil(travel / .78f)","ceil(travel / (.78f/edge_refine))")])


def gesture(lean, early, corner_shift_px=0):
    stroke=action("filmed","moving")
    start,full=(463,496) if early else (496,529)
    # This filmed fixture has a horizontal ferrule throughout. Move its
    # center toward -x as the positive-x corner takes over the drawn line.
    points = []
    for ms, x, y, pressure, angle in stroke["points"]:
        assert angle == 0
        ramp = float(np.clip((ms-start)/(full-start), 0, 1))
        points.append([ms, x-corner_shift_px*ramp, y, pressure, angle, lean*ramp])
    stroke["points"] = points
    return stroke


def run(lib, doc, before, observed, axis, peak, lean, early, edge, fine=1, exponent=1, corner_shift_px=0, measure_overlap=False):
    target=np.zeros_like(observed,bool)
    target[89:133,45:181]=observed[89:133,45:181]>=.1*peak
    last=target.copy()
    last[:118]=False
    y,x=np.indices(observed.shape)
    coat=np.zeros((*observed.shape,3),bool)
    visits=[]
    events=[]
    held=[]
    stroke,_=shape_lift(gesture(lean,early,corner_shift_px),doc,99,exponent)
    with Engine(doc) as b:
        view=FilmView(b,PINK,[doc["actions"][3],stroke])
        b.apply(doc["actions"][3])
        def snap(ms):
            if ms==463:
                held.append(signature(b))
                lib.set_edge_probe(edge,fine)
            if ms<463: return
            hairs=np.asarray(b.hair_states("flat")).reshape(-1,len(HAIR_FIELDS))
            active=np.flatnonzero(hairs[:,4])
            for j in active:
                _,_,hx,hy,kind,r=hairs[j,:6]
                # Right-endpoint samples of each tip disk, in source pixels.
                x0,y0=max(0,int(hx-r)),max(0,int(hy-r))
                x1,y1=min(RECT[2],int(hx+r)+1),min(RECT[3],int(hy+r)+1)
                if x1<=x0 or y1<=y0: continue
                k=np.s_[y0:y1,x0:x1]
                coat[k+(int(kind)-1,)] |= (x[k]+.5-hx)**2+(y[k]+.5-hy)**2<=r*r
            visits.append((ms,hairs.copy()))
        b.apply(stroke,observer=snap,interval_ms=.1,transfer_sink=lambda q:events.append(bytes(q)))
        lib.set_edge_probe(0,1)
        assert len(held)==1
        w,h,rgb=view.pixels()
        image=Image.frombytes("RGB",(w,h),bytes(rgb)).crop((0,0,*RECT[2:]))
        sig=contrast(before,np.asarray(image),axis)
        visible=sig>=.1*peak
        material=np.asarray(b.surface("amount",RECT)).reshape(sig.shape)
        e=np.frombuffer(b"".join(events),dtype=EVENT)
        counts=[]
        for name,region in (("tail",target),("last rows",last)):
            direct=e[region[e["y"],e["x"]]]
            transfer=np.zeros(len(TRANSFER_KINDS))
            np.add.at(transfer,direct["kind"],direct["volume"])
            writers=np.zeros((len(visits[0][1]),len(TRANSFER_KINDS)))
            np.add.at(writers,(direct["first_hair"],direct["kind"]),direct["volume"])
            counts.append(dict(region=name,sites=int(region.sum()),visible=int((region&visible).sum()),
                   material=int((region&(material>1e-7)).sum()),solid=int((region&coat[:,:,0]).sum()),
                   wet_only=int((region&~coat[:,:,0]&coat[:,:,1:].any(axis=2)).sum()),
                   paint=float(material[region].sum(dtype=float)/doc["canvas"]["pixels_per_unit"]**2),exchange=transfer.tolist(),
                   first_hair_by_route=writers.tolist()))
        last_contacts=[]
        for j in range(len(visits[0][1])):
            contact=[(ms,hairs[j]) for ms,hairs in visits if hairs[j,4]]
            if not contact: continue
            ms,hair=contact[-1]
            last_contacts.append(dict(hair=j,ms=ms,root=float(hair[0]),xy=hair[2:4].tolist(),kind=int(hair[4]),
                                stores=hair[6::2].tolist(),last_solid_ms=max((t for t,a in contact if a[4]==1),default=None)))
        s=b.stats()
        printed=s["last_stroke"]["deposited"]-s["last_stroke"]["picked_up"]
        prints=[]
        for nxt in receiver_actions(doc):
            bed=np.asarray(b.surface("amount")).reshape(b.height,b.width)
            def clean(q):
                ev=np.frombuffer(q,dtype=EVENT)
                assert not bed[ev["y"],ev["x"]].any()
            b.apply(nxt,transfer_sink=clean)
            s=b.stats()
            prints.append(s["last_stroke"]["deposited"]-s["last_stroke"]["picked_up"])
            tr=s["tracer"]
            assert max(abs(s["balance_error"]),abs(tr["supplied"]-tr["wiped"]-
                       tr["on_brushes"]["flat"]-b.lib.bp_canvas_donor(b.handle)))<.001
        penultimate_ms,penultimate_hairs=visits[-2]
        centerlines=[]
        for row in (95,105,115,120,125,130):
            ref=np.flatnonzero(target[row])
            model=np.flatnonzero(visible[row,45:181])+45
            centerlines.append(dict(y=row,observed=ref.tolist(),model=model.tolist()))
        overlap = {}
        if measure_overlap:
            pairs_ms = overlap_ms = 0.
            for (previous, _), (ms, hairs) in zip(visits, visits[1:]):
                active = (hairs[:-1,4] != 0) & (hairs[1:,4] != 0)
                gap = np.linalg.norm(np.diff(hairs[:,2:4],axis=0),axis=1) - hairs[:-1,5] - hairs[1:,5]
                pairs_ms += (ms-previous)*int(active.sum())
                overlap_ms += (ms-previous)*int((active & (gap < 0)).sum())
            overlap = dict(active_pair_ms=pairs_ms, overlapping_pair_ms=overlap_ms)
        return dict(**overlap,lean=lean,start_ms=463 if early else 496,origin="edge" if edge else "center",
                    refine=fine,exponent=exponent,pre_edit=held[0],last_sample_before_lift=penultimate_ms,
                    centerlines=centerlines,
                    active_before_lift=int((penultimate_hairs[:,4]!=0).sum()),by_hair=last_contacts,
                    regions=counts,tracks=read_tracks(sig[8:146,45:181],peak),width_errors=widths(sig,observed,peak),
                    visible_outside_tail=int((visible[89:133,45:181]&~target[89:133,45:181]).sum()),
                    printed=printed,prints=prints),image


def main(video):
    _,_,_,_,real,paper,paint,observed=filmed(video)
    source=json.loads((ROOT/"studies/contact-clock-flat.json").read_text())
    rows=[]
    peak=score(observed)["peak95"]
    plate=Image.new("RGB",(5*207,2*248),"#f6f3ec")
    pen=ImageDraw.Draw(plate)
    def panel(pic,col,row,title):
        x,y=col*207+4,row*248+3
        pen.text((x,y),title,fill="black")
        plate.paste(pic,(x,y+17))
        plate.paste(pic.crop((65,90,150,119)).resize((170,58),Image.Resampling.NEAREST),(x,y+181))
    with build() as lib:
        lib.set_edge_probe.argtypes=[ct.c_int,ct.c_int]
        lib.set_edge_probe.restype=None
        for support in ("prepared","smooth"):
            doc=geometry(source,support,True)
            doc["brushes"]["flat"]=50
            doc["canvas"]["paper"]=color_text(paper)
            with Engine(doc) as b:
                blank=np.array(Image.frombytes("RGB",RECT[2:],b.pixels(RECT)[2]))
            for j,load in enumerate((.2,.86)):
                panel(Image.fromarray(real),0,j,f"Filmed / model row {load:.0%}")
                doc["actions"][3].update(amount=load,color=color_text(paint),tracer=1)
                cases=[(0,False,0,1)]
                cases.extend((lean,early,edge,1) for lean in (-.75,.75) for early in (False,True) for edge in (0,1))
                if load==.86: cases.extend((lean,False,edge,2) for lean,edge in ((0,0),(-.75,0),(-.75,1),(.75,1)))
                cases=[(*case,1) for case in cases]
                cases.extend((lean,False,0,1,exponent) for lean in (-.75,0,.75) for exponent in (2,4))
                for lean,early,edge,fine,exponent in cases:
                    r,pic=run(lib,doc,blank,observed,paint-paper,peak,lean,early,edge,fine,exponent)
                    rows.append(dict(support=support,load=load,**r))
                    if support=="prepared" and not early and fine==1 and exponent==1:
                        col={(0,0):1,(-.75,0):2,(-.75,1):3,(.75,1):4}.get((lean,edge))
                        if col: panel(pic,col,j,["","Level","Lean left / center","Lean left / edge","Lean right / edge"][col])
                assert len({r["pre_edit"] for r in rows if r["support"]==support and r["load"]==load})==1
    save(OUT/"flicks.json",dict(routes=TRANSFER_KINDS,regions="Observed faint sites y=89..132, then y=118..132",
         observed=read_tracks(observed[8:146,45:181],peak),rows=rows))
    plate.save(OUT/"Corner-lift.png")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("video",type=Path)
    main(p.parse_args().video)
