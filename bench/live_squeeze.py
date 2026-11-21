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


def add_print_gaps(doc, scale, gap):
    # Retain each 15 mm coupon's original cells. Insert bare-margin columns
    # between them so material pushed off the source cannot count as a print.
    canvas=doc["canvas"]
    g=canvas["ground_map"]
    h=np.frombuffer(base64.b64decode(g["height_um_f32le"]),dtype="<f4").reshape(g["height"],g["width"])
    extra,remainder=divmod(gap*g["width"]*scale,canvas["width"])
    if remainder: raise ValueError("coupon gap must span a whole number of ground samples")
    cells=np.split(h,3,axis=1)
    wide=np.concatenate([np.pad(a,((0,0),(0,extra)),mode="edge") for a in cells[:2]]+[cells[2]],axis=1)
    g.update(width=wide.shape[1],height_um_f32le=base64.b64encode(wide.tobytes()).decode())
    canvas["width"]+=2*gap*scale
    for offset,action in enumerate([a for a in doc["actions"] if a["op"]=="stroke"][-2:],1):
        for point in action["points"]:
            point[1]+=offset*gap*scale
    return ((75+gap)*scale,2*(75+gap)*scale)


def run(scale, case, depth, leveling=False, margins=False, routing=None, destination=OUT, print_gap=0, after_crossing=None, after_prints=None):
    doc,labels=study(scale,case if case in ("set","absent","shallow","wiped") else "deep",True)
    if margins:
        add_side_margins(doc,scale)
    if print_gap:
        add_print_gaps(doc,scale,print_gap)
    start=labels.index("rework underpaint")
    doc["brushes"]["receiver"]=doc["brushes"]["flat"]
    doc["charge_calibration"]["capacity_mm3"]["receiver"]=40
    if depth is not None:
        doc["wet_rework"]={**doc["wet_rework"],"squeeze_depth":{"by_brush":{"receiver":depth}}}
    if routing is not None:
        doc["wet_rework"]["squeeze_routing"]=routing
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
        if after_crossing is not None:
            after_crossing(b)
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
        # Integrate signed transfers before measuring positive gains. A single
        # 0.2 mm observation grid makes the nonlinear statistic comparable.
        common=difference.reshape(2,h//scale,scale,w//scale,scale).mean(axis=(2,4))
        volumes["common_pitch_mm"]=.2
        volumes["common_positive_mm3"]=float(np.maximum(common[0],0).sum()*b.volume_unit_mm3)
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
            # Integrate fractional cell areas where a physical band cuts a pixel.
            # This lets the same bristle envelope be measured at any render scale.
            bands={"front":(mid["right"],mid["low"],mid["right"]+1/pitch,mid["high"]),
                   "side_low":(mid["left"],mid["low"]-1/pitch,mid["right"],mid["low"]),
                   "side_high":(mid["left"],mid["high"],mid["right"],mid["high"]+1/pitch)}
            area_regions={}
            for name,(x0,y0,x1,y1) in bands.items():
                dx=np.clip(np.minimum(x+.5,x1)-np.maximum(x-.5,x0),0,1)
                dy=np.clip(np.minimum(y+.5,y1)-np.maximum(y-.5,y0),0,1)
                fraction=dx*dy
                area_regions[name]=dict(area_mm2=float(fraction.sum()*pitch**2),
                    volume_mm3=float(np.sum(partial[0]*fraction)*units))
            volumes["at_crossing"]["area_regions"]=area_regions
            volumes["at_crossing"]["envelope_mm"]=[float(mid[k]*pitch) for k in ("left","low","right","high")]
        for action in doc["actions"][start+1:]:
            b.apply(action)
        factor=units*b.charge["donor_density_mg_per_mm3"]*1000
        blue=plane("tracer")
        def coupons(field):
            return [float(field[:,x:x+75*scale].sum()*factor) for x in ((75+print_gap)*scale,2*(75+print_gap)*scale)]
        prints=coupons(blue)
        if after_prints is not None:
            after_prints(b,blue,factor)
        initial_prints=coupons(after[1])
        if print_gap:
            assert max(initial_prints)<1e-8, initial_prints
        ending=b.weigh()
        assert max(abs(x) for state in (ledger,ending) for x in state["balance_error"].values())<.00003
        assert abs(volumes["net_mm3"])<3e-5 and abs(volumes["tagged_net_mm3"])<3e-5
        if mid: assert abs(volumes["at_crossing"]["residual_mm3"])<3e-5
        if case in ("absent","set","wiped","wait","air"):
            assert max(prints)<1e-5,(case,initial_prints,prints)
        if not leveling and depth in (None,0):
            assert volumes["signed_gain_mm3"]<3e-5
        if not leveling and depth and case=="deep":
            assert volumes["signed_gain_mm3"]>1e-4
        if depth and case in ("air","wait"):
            assert gross.get("displaced_volume",0)==0, (case,gross)
        if depth and case=="absent":
            assert gross["displaced_volume"]>0 and gross["displaced_donor"]==0
        record=dict(case=case,depth=depth,leveling=leveling,side_margins=margins,print_gap_mm=print_gap*.2,before_prints_blue_ug=initial_prints,source_sha256=signature,gross=gross,residual=volumes,
                    brush_after=ledger["brushes"]["receiver"],prints_blue_ug=prints,final_ledger=ending,
                    final_image=hashlib.sha256(png(b.pixels())).hexdigest())
        if scale==2 and case=="deep" and depth in (0,.25) and not leveling and not margins:
            stem="enabled" if depth else "zero"
            save(destination/(stem+".json"),doc)
            np.savez_compressed(destination/(stem+"-fields.npz"),before=before,after=after,residual=difference,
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
