"""Separate native surface displacement from pickup and deposit on a replayed crossing."""
import argparse
import base64
import hashlib
import json

import numpy as np
from rework_trials import DIP, Engine, NATIVE_ID, ROOT, gestures, save, study
from engine import ENGINE_ID, HAIR_FIELDS, TRANSFER_FLOATS, TRANSFER_INTS, png

OUT=ROOT/"outputs/paint-physics/evidence/live-squeeze"
EVENT=np.dtype([(k,"=f8") for k in TRANSFER_FLOATS]+[(k,"=i4") for k in TRANSFER_INTS])


def add_side_margins(doc, scale):
    # Preserve the prepared stroke in the middle. Reflect the synthetic bare
    # texture for an extra 5 mm on either side so both flank bands fit.
    margin=25
    canvas=doc["canvas"]
    ground=canvas["ground_map"]
    heights=np.frombuffer(base64.b64decode(ground["height_um_f32le"]),dtype="<f4").reshape(ground["height"],ground["width"])
    extended=np.pad(heights,((margin,margin),(0,0)),mode="reflect")
    ground.update(height=extended.shape[0], height_um_f32le=base64.b64encode(extended.tobytes()).decode(),
                  sample_id="analytic-scan-crossing-with-side-margins")
    canvas["height"]+=2*margin*scale
    for action in doc["actions"]:
        for point in action.get("points",[]):
            point[2]+=margin*scale


def run(scale, case, depth, leveling=False, margins=False):
    doc,labels=study(scale,case if case in ("set","absent","shallow","wiped") else "deep",True)
    if margins:
        add_side_margins(doc,scale)
    start=labels.index("rework underpaint")
    doc["brushes"]["receiver"]=doc["brushes"]["flat"]
    doc["charge_calibration"]["capacity_mm3"]["receiver"]=40
    if depth is not None:
        doc["wet_rework"]={**doc["wet_rework"],"squeeze_depth":{"by_brush":{"receiver":depth}}}
    if leveling:
        doc["leveling"]=json.loads((DIP/f"evidence/joined/{scale}x/crossing.json").read_text())["leveling"]
    for action in doc["actions"][start:]:
        action["brush"]="receiver"
    stroke=doc["actions"][start]
    duration=stroke["points"][-1][0]
    if case in ("wait","air"):
        if case=="wait":
            doc["actions"][start]=dict(op="wait",seconds=duration/1000)
        else:
            for p in stroke["points"]: p[3]=0
    with Engine(doc) as b:
        w,h=b.width,b.height
        pitch=.2/scale
        def plane(name):
            return np.asarray(b.surface(name),dtype=float).reshape(h,w)
        def material():
            return np.stack((plane("amount"),plane("tracer")))
        for action in doc["actions"][:start]: b.apply(action)
        before=material()
        signature=hashlib.sha256(before.tobytes()).hexdigest()
        mid={}
        def observe(ms):
            if mid or ms<duration*.48: return
            hairs=np.asarray(b.hair_states("receiver")).reshape(-1,len(HAIR_FIELDS))
            down=hairs[np.isin(hairs[:,4],(1,3))]
            if len(down):
                mid.update(ms=ms, material=material(), left=(down[:,2]-down[:,5]).min(),
                           right=(down[:,2]+down[:,5]).max(), low=(down[:,3]-down[:,5]).min(),
                           high=(down[:,3]+down[:,5]).max())
        blocks=[]
        if case=="wait":
            b.apply(doc["actions"][start])
        else:
            b.apply(stroke, observer=observe, interval_ms=4, transfer_sink=lambda block:blocks.append(bytes(block)))
        after=material()
        ledger=b.weigh()
        gross=b.stats()["last_stroke"] if case!="wait" else {}
        events=np.frombuffer(b"".join(blocks),dtype=EVENT)
        def residual(final, selected):
            by_brush=np.zeros_like(before)
            pos=selected["y"]*w+selected["x"]
            sign=np.where(selected["kind"]==0,-1,1)*scale**2
            for k,field in enumerate(("volume","donor")):
                np.add.at(by_brush[k].ravel(),pos,sign*selected[field])
            return final-before-by_brush
        difference=residual(after,events)
        units=b.volume_unit_mm3/scale**2
        volumes=dict(net_mm3=float(difference[0].sum()*units),signed_gain_mm3=float(np.maximum(difference[0],0).sum()*units),
                     tagged_net_mm3=float(difference[1].sum()*units))
        if mid:
            # Restrict the field to a physical 1 mm immediately outside the current tips.
            partial=residual(mid["material"],events[events["ms"]<=mid["ms"]+1e-7])
            y,x=np.mgrid[:h,:w]+.5
            along=(x>=mid["left"]) & (x<=mid["right"])
            masks=dict(front=(x>=mid["right"]) & (x<mid["right"]+1/pitch) & (y>=mid["low"]) & (y<=mid["high"]),
                       side_low=along & (y>=mid["low"]-1/pitch) & (y<mid["low"]),
                       side_high=along & (y>mid["high"]) & (y<=mid["high"]+1/pitch))
            volumes["at_crossing"]=dict(ms=mid["ms"],residual_mm3=float(partial[0].sum()*units),
                regions={name:dict(cells=int(m.sum()),volume_mm3=float(partial[0,m].sum()*units),
                    blue_ug=float(partial[1,m].sum()*units*b.charge["donor_density_mg_per_mm3"]*1000))
                    for name,m in masks.items()})
        for action in doc["actions"][start+1:]:
            b.apply(action)
        factor=units*b.charge["donor_density_mg_per_mm3"]*1000
        blue=plane("tracer")
        prints=[float(blue[:,i*75*scale:(i+1)*75*scale].sum()*factor) for i in (1,2)]
        ending=b.weigh()
        assert max(abs(x) for state in (ledger,ending) for x in state["balance_error"].values())<.00003
        assert abs(volumes["net_mm3"])<3e-5 and abs(volumes["tagged_net_mm3"])<3e-5
        if mid: assert abs(volumes["at_crossing"]["residual_mm3"])<3e-5
        if case in ("absent","set","wiped","wait","air"):
            assert max(prints)<1e-5
        if not leveling and depth in (None,0):
            assert volumes["signed_gain_mm3"]<3e-5
        if not leveling and depth and case=="deep":
            assert volumes["signed_gain_mm3"]>1e-4
        if depth and case in ("air","wait"):
            assert gross.get("displaced_volume",0)==0, (case,gross)
        if depth and case=="absent":
            assert gross["displaced_volume"]>0 and gross["displaced_donor"]==0
        record=dict(case=case,depth=depth,leveling=leveling,side_margins=margins,source_sha256=signature,gross=gross,residual=volumes,
                    brush_after=ledger["brushes"]["receiver"],prints_blue_ug=prints,final_ledger=ending,
                    final_image=hashlib.sha256(png(b.pixels())).hexdigest())
        if scale==2 and case=="deep" and depth in (0,.25) and not leveling and not margins:
            stem="enabled" if depth else "zero"
            save(OUT/(stem+".json"),doc)
            np.savez_compressed(OUT/(stem+"-fields.npz"),before=before,after=after,residual=difference,
                                mid_residual=partial,mid_height=mid["material"][0])
        return record


def suite(scale):
    pairs=[("deep",depth,False) for depth in (None,0,.125,.25,.5)]
    pairs += [(case,.25,False) for case in ("shallow","set","wiped","absent","wait","air")]
    if scale==2:
        pairs += [(c,depth,True) for c in ("deep","wait") for depth in (0,.25)]
    rows=[run(scale,*p) for p in pairs]
    for group in ({r["leveling"] for r in rows}):
        assert len({r["source_sha256"] for r in rows if r["case"]=="deep" and r["leveling"]==group})==1
    extended=[run(scale,"deep",d,margins=True) for d in (0,.25)]
    assert len({r["source_sha256"] for r in extended})==1
    assert all(region["cells"] for r in extended for region in r["residual"]["at_crossing"]["regions"].values())
    save(OUT/f"margins-{scale}x.json",extended)
    save(OUT/f"crossing-{scale}x.json",dict(engine=ENGINE_ID,kernel=NATIVE_ID,rows=rows))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scale",type=int,choices=(1,2,4))
    p.add_argument("group",nargs="?",default="crossing",choices=("crossing","strokes","controls","rest","depths"))
    args=p.parse_args()
    if args.group=="crossing":
        suite(args.scale)
    elif args.group=="depths":
        depths=(0,1e-8,1e-5,.001,.01,.05,.125,.25)
        save(OUT/f"depths-{args.scale}x.json",[run(args.scale,"deep",d,True) for d in depths])
    else:
        gestures(args.scale,args.group,destination=OUT,rework={"full_contact_depth":.75,"squeeze_depth":.25})
