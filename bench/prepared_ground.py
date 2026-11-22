"""Matched flat-brush strokes on a smooth plate, cotton relief, and an effective acrylic ground."""
import base64
import copy
import json

import numpy as np
from PIL import Image, ImageDraw

from ground_coupon import GROUND
from rework_trials import ROOT, Engine, save
from engine import ENGINE_ID,NATIVE_ID
from backings import observe,response
from live_squeeze import EVENT
from material_grid import regrid
from oil_setup import run as operating_check

OUT=ROOT/"outputs/paint-physics/evidence/prepared-ground"
START=ROOT/"studies/oil-flat.json"
PROFILE="Medium cotton / effective acrylic ground 01 / assumed preparation on Figure 5a relief"
RECT=[44,30,168,52]
TAIL=[214,30,30,52]
GESTURE=dict(op="stroke",brush="flat",points=[[0,20,56,.3,90],[55,41,56,.76,90],
                     [395,190,56,.76,90],[495,225,56,.37,90],[550,244,56,0,90]])


def smooth(z,sigma):
    r=int(4*sigma)
    weights=np.exp(-.5*(np.arange(-r,r+1)/sigma)**2)
    weights/=weights.sum()
    for axis in (0,1):
        z=np.apply_along_axis(lambda line:np.convolve(np.pad(line,r,mode="symmetric"),weights,mode="valid"),axis,z)
    return z


def prepare(raw):
    # A 12 um conforming skin and locally leveled filler. The outer surface
    # can bridge a valley while keeping a continuous coat over every crown.
    envelope=smooth(raw,4.)
    lo,hi=-500.,500.
    for _ in range(48):
        mid=(lo+hi)/2
        if np.maximum(12.,envelope+mid-raw).mean()<55: lo=mid
        else: hi=mid
    coat=np.maximum(12.,envelope+(lo+hi)/2-raw)
    noise=smooth(np.random.default_rng(1911).normal(size=raw.shape),1.)
    texture=3.*(noise-noise.mean())/noise.std()
    z=raw+np.maximum(1.,coat+texture)
    return z-z.mean()


def geometry(doc,mode,large=False):
    d=copy.deepcopy(doc)
    w,h=(600,300) if large else (256,112)
    with np.load(GROUND) as f: raw=f["plain_relief_um"].astype(float)
    g=d["canvas"]["ground_map"]
    if mode=="prepared":
        z=prepare(raw)
        g["sample_id"]=PROFILE
    elif mode=="smooth":
        z=np.zeros_like(raw)
        g["sample_id"]="Smooth / uniform zero-height control"
    else:
        z=raw-raw.mean()
        g["sample_id"]="Mean-centered Figure 5a cotton relief / unprepared control"
    z=np.pad(z,((0,max(0,h-z.shape[0])),(0,max(0,w-z.shape[1]))),mode="symmetric")[:h,:w]
    g.update(width=w,height=h,height_um_f32le=base64.b64encode(z.astype("<f4").tobytes()).decode())
    d["canvas"].update(width=w,height=h)
    return d


def case_study(source,case,resting_flow=False):
    doc=copy.deepcopy(source)
    # Disable resting flow for the original equal-relief control. With flow
    # enabled the timed rest changes both relief and workability.
    if not resting_flow:
        doc.pop("leveling",None)
    red=dict(source["actions"][3],amount=.20 if case=="light" else .86)
    pre=[]
    if case in ("wet","set"):
        pre=[source["actions"][0],GESTURE,source["actions"][2]]
        if case=="set": pre.append(dict(op="wait",seconds=13*doc["open_seconds"]))
    doc["actions"]=[*pre,red,GESTURE]
    return doc


def run(source,ground,case,resting_flow=False,*,use_source_ground=False,grid=4):
    doc=case_study(source if use_source_ground else geometry(source,ground),case,resting_flow)
    doc=regrid(doc,grid)
    pre=doc["actions"][:-2]
    red,gesture=doc["actions"][-2:]
    rect,ending=([v*grid//4 for v in crop] for crop in (RECT,TAIL))
    paint_unit_um=doc["canvas"]["ground_map"]["paint_unit_um"]
    x,y,w,h=rect
    def field(b,name): return np.array(b.surface(name,rect),dtype=float).reshape(h,w)
    with Engine(doc) as b:
        for a in pre: b.apply(a)
        original={k:field(b,k) for k in ("amount","ground_um","free_surface_um","firm_surface_um","tracer")}
        b.apply(red)
        initial=b.stats()["brushes"]["flat"]["load"]
        blocks=[]
        b.apply(gesture,transfer_sink=lambda z:blocks.append(bytes(z)),transfer_crop=rect)
        last=b.stats()
        assert abs(last["balance_error"])<4e-6*last["supplied"]
        pw,ph,pixels=b.pixels()
        rgb=Image.frombytes("RGB",(pw,ph),pixels)
        depth=field(b,"amount")
        red_depth=np.maximum(0,depth-field(b,"tracer"))
        free=field(b,"free_surface_um")
        firm=field(b,"firm_surface_um")
        direct=np.zeros_like(depth)
        events=np.frombuffer(b"".join(blocks),dtype=EVENT)
        land=events[events["kind"]!=0]
        np.add.at(direct,(land["y"]-y,land["x"]-x),land["volume"])
        tail=np.asarray(b.surface("amount",ending)).reshape(ending[3],ending[2])
        if use_source_ground:
            donor=last.get("tracer",{})
            canvas=float(np.asarray(b.surface("tracer")).sum(dtype=np.float64)/grid**2)
            donor_error=donor.get("supplied",0.)-donor.get("wiped",0.)-sum(donor.get("on_brushes",{}).values())-canvas
            assert abs(donor_error)<4e-6*max(1.,donor.get("supplied",0.))
    observation=[x,y,ending[0]+ending[2]-x,h]
    pair=observe(doc,crop=observation)
    assert np.array_equal(np.array(pair["amount"]).reshape(h,-1)[:,:w],depth)
    _,remaining=response(pair)
    differences=np.asarray(remaining).reshape(h,-1)
    optical=differences[:,:w]
    tail_optical=differences[:,ending[0]-x:]
    bare=depth<=1e-8
    no_red=red_depth<=1e-6
    z=original["ground_um"]
    def relief(a):
        q=np.percentile(a,[5,95]);return float(q[1]-q[0])
    def correlation(a,b):
        return float(np.corrcoef(a.ravel(),b.ravel())[0,1]) if a.std()>1e-9 and b.std()>1e-9 else None
    obscured=(~bare)&(optical<=.05)
    groups={}
    if z.std()>1e-9:
        for name,sel in (("valleys",z<=np.quantile(z,.25)),("crowns",z>=np.quantile(z,.75))):
            groups[name]=dict(received_direct=float((direct[sel]>0).mean()),mean_red_um=float(paint_unit_um*red_depth[sel].mean()),
                mean_total_um=float(paint_unit_um*depth[sel].mean()),bare=float(bare[sel].mean()))
    row=dict(ground=ground,case=case,roi=rect,initial_load=initial,final_load=last["brushes"]["flat"]["load"],
        stroke=last["last_stroke"],brush_balance_error=last["balance_error"],deposited_at_fraction=float((direct>0).mean()),
        true_gaps=float((depth==0).mean()), positive_below_one_um=float(((depth>0)&(paint_unit_um*depth<1.)).mean()),
        bare=float(bare.mean()),red_present=float((~no_red).mean()),paint_with_backing_visible=float((~bare&(optical>.05)).mean()),
        paint_obscuring_backing=float((~bare&(optical<=.05)).mean()),mean_backing_difference=float(optical.mean()),
        mean_red_um=float(paint_unit_um*red_depth.mean()),mean_total_um=float(paint_unit_um*depth.mean()),
        initial_um=float(paint_unit_um*original["amount"].mean()),
        ground_relief_um=relief(z),free_relief_before_um=relief(original["free_surface_um"]),free_relief_after_um=relief(free),
        firm_relief_before_um=relief(original["firm_surface_um"]),firm_relief_after_um=relief(firm),
        ground_free_correlation=correlation(z,free),
        ground_free_correlation_obscured=correlation(z[obscured],free[obscured]) if obscured.sum()>1 else None,
        terminal=dict(roi=ending,bare=float((tail<=1e-8).mean()),
            true_gaps=float((tail==0).mean()), positive_below_one_um=float(((tail>0)&(paint_unit_um*tail<1.)).mean()),
            paint_with_backing_visible=float(((tail>1e-8)&(tail_optical>.05)).mean()),
            paint_obscuring_backing=float(((tail>1e-8)&(tail_optical<=.05)).mean())),quartiles=groups,material_sha256=pair["state"])
    if use_source_ground:
        row["donor_balance_error"] = donor_error
    return row,rgb


def main():
    source=json.loads(START.read_text())
    OUT.mkdir(exist_ok=True,parents=True)
    prepared=geometry(source,"prepared",large=True)
    save(ROOT/"studies/prepared-oil-flat.json",prepared)
    rows=[]
    plate=Image.new("RGB",(812,766),"white"); draw=ImageDraw.Draw(plate)
    draw.text((10,8),"Same 3 mm flat, red oil and pose  |  native gesture and 2x detail",fill="black")
    for i,case in enumerate(("loaded","light","wet","set")):
        for j,ground in enumerate(("smooth","cotton","prepared")):
            r,im=run(source,ground,case)
            rows.append(r)
            x=j*271+8;y=33+i*181
            draw.text((x,y),f"{ground} / {case}",fill="black")
            plate.paste(im,(x,y+15))
            detail=im.crop((68,43,188,66)).resize((240,46),Image.Resampling.NEAREST)
            plate.paste(detail,(x,y+130))
    for ground in ("smooth","cotton","prepared"):
        loaded,light,wet,fixed=(r for r in rows if r["ground"]==ground)
        assert abs(wet["free_relief_before_um"]-fixed["free_relief_before_um"])<.01
        assert wet["stroke"]["picked_up"]>0 and fixed["stroke"]["picked_up"]==0
    plate.save(OUT/"Surface-comparison.png")
    checks={case:operating_check(case,prepared) for case in ("prepared","wipe after crossing")}
    assert min(checks["prepared"]["strokes"][-1]["donor_in_prints"])>0
    assert checks["wipe after crossing"]["strokes"][-1]["donor_in_prints"]==[0,0]
    save(OUT/"operating-checks.json",checks)
    save(OUT/"support-trials.json",dict(kernel=NATIVE_ID,engine=ENGINE_ID,ordered_actions=GESTURE,
        source_geometry=str(GROUND.relative_to(ROOT)),profile=PROFILE,rows=rows))


if __name__=="__main__":
    main()
