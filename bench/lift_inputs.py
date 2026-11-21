"""Separate the initial charge and lift distance on thick-oil pulls at a fixed brush width."""
import argparse
import copy
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image,ImageDraw,ImageFont
from matplotlib import font_manager
from live_squeeze import EVENT
from engine import HAIR_FIELDS,TRANSFER_KINDS,config_of
from pose_clock import taper_stroke
from thick_oil_pulls import (Engine,NATIVE_ID,PROTOCOL as OLD,experiment,fit,prepare_mark,
                             rgb_samples,save,score,smudges)
from rework_trials import ROOT

OUT=ROOT/"outputs/paint-physics/evidence/lift-inputs"
PLAN=Path(__file__).with_name("fixtures")/"lift-inputs.json"


def gesture(base,amount,widths):
    doc=copy.deepcopy(base)
    doc["wet_rework"].update(squeeze_depth=.25,squeeze_routing="pressure")
    load,stroke=doc["actions"]
    load["amount"]=amount
    if widths:
        doc["actions"][1],_=taper_stroke(stroke,config_of(doc),widths,.85)
    return doc


def render(doc,samples,q,parameters,trace):
    paper=np.array(parameters["paper"])
    denom=max(abs(np.array(parameters["pigment"])-paper))
    load,stroke=doc["actions"]
    duration=stroke['points'][-1][0]
    poses=np.array(stroke["points"])
    trace_rows=[]
    totals=np.zeros((2,len(TRANSFER_KINDS)))
    thresholds=iter((.75,.91,.95,.98,1.))
    target=next(thresholds)
    with Engine(doc) as b:
        b.apply(load)
        initial=b.brush_inventory("flat")["stores"]
        def observe(ms):
            nonlocal target
            if ms/duration<target-1e-7: return
            hairs=np.asarray(b.hair_states("flat")).reshape((-1,len(HAIR_FIELDS)))
            down=hairs[:,4]>0
            force=(hairs[:,4]==1)
            j=min(len(poses)-1,max(1,int(np.searchsorted(poses[:,0],ms))))
            direction=poses[j,1:3]-poses[j-1,1:3]
            tangent=direction/np.linalg.norm(direction)
            normal=np.array([-tangent[1],tangent[0]])
            centers=hairs[force,2:4]@normal
            radii=hairs[force,5]
            breadth=(float((centers+radii).max()-(centers-radii).min())/doc["brushes"]["flat"]) if len(centers) else 0.
            trace_rows.append(dict(fraction=ms/duration,pressed_widths=breadth,
                input_pressure=float(np.interp(ms,poses[:,0],poses[:,3])),pressed=int(force.sum()), touching=int(down.sum()),
                hairs=len(hairs),tip=float(hairs[:,6].sum()),contact_tip=float(hairs[down,6].sum()),
                skin=float(hairs[:,10].sum()),belly=float(hairs[:,8].sum())))
            target=next(thresholds,2.)
        def events(buffer):
            ev=np.frombuffer(buffer,dtype=EVENT)
            for i,mask in enumerate((ev["ms"]<duration*.91, ev["ms"]>=duration*.91)):
                totals[i]+=np.bincount(ev["kind"][mask],weights=ev["volume"][mask],minlength=len(TRANSFER_KINDS))
        if trace:
            b.apply(stroke,observer=observe,interval_ms=.5,transfer_sink=events)
        else: b.apply(stroke)
        w,h,rgb=b.pixels()
        frame=np.asarray(Image.frombytes("RGB",(w,h),rgb))
        scores=score(rgb_samples(frame,samples),q,paper,denom)
        depth=np.asarray(b.surface("amount")).reshape(h,w)
        sites=np.floor(samples[q>=.91]).astype(int)
        depth=depth[sites[:,:,1],sites[:,:,0]]
        st=b.stats()
        assert abs(st["balance_error"]) < 4e-6*max(1,st["supplied"])
        info=dict(initial_volume=st['supplied'],balance_error=st["balance_error"],
                  ending_bare=float((depth==0).mean()),ending_mean_depth=float(depth.mean()))
        if trace:
            info.update(initial_stores={k:v['native_volume'] for k,v in initial.items()},samples=trace_rows,
                        transfer=[dict(zip(TRANSFER_KINDS,map(float,row))) for row in totals])
            np.testing.assert_allclose(totals[:,1:].sum(),st["last_stroke"]["deposited"],rtol=1e-5)
    return scores,info,Image.fromarray(frame)


def trial(z,source,p,params,mark,conditions,trace=False,collect=False):
    doc,center,length,q,samples,low=prepare_mark(z,p,params,mark,source)
    paper=np.array(params["paper"])
    ref=score(rgb_samples(source,samples),q,paper,max(abs(np.array(params["pigment"])-paper)))
    pixel=p['native_units_per_source_pixel']*p['scale']
    rows=[];tiles=[]
    cx,cy=np.rint(center[-1]).astype(int)
    box=(cx-52,cy-52,cx+52,cy+52)
    if collect: tiles.append(Image.fromarray(source.astype("uint8")).crop(box))
    for amount,lift in conditions:
        active=gesture(doc,amount,lift)
        measured,receipt,frame=render(active,(samples-low)*pixel,q,params,trace)
        error={reg:{k:abs(v-ref[reg][k]) for k,v in values.items()} for reg,values in measured.items()}
        rows.append(dict(load=amount,lift=lift,score=measured,error=error,**receipt))
        if collect:
            tiles.append(frame.transform((104,104),Image.Transform.AFFINE,
                (pixel,0,(box[0]-low[0])*pixel,0,pixel,(box[1]-low[1])*pixel),Image.Resampling.BILINEAR))
            if mark==5:
                name="baseline" if len(rows)==1 else "revised"
                save(OUT/(name+".json"),active)
    return dict(mark=mark,reference=ref,length_source_px=float(length[-1]),trials=rows),tiles


def summary(rows,i):
    return {region:{k:float(np.mean([r['trials'][i]['error'][region][k] for r in rows]))
                    for k in ('mean','pale')} for region in ('body','ending')}


def main(raw,phase):
    plan=json.loads(PLAN.read_text());p=json.loads(OLD.read_text())
    sources=(PLAN, OLD, Path(__file__), Path(__file__).with_name("thick_oil_pulls.py"),
             ROOT/"engine/pose_clock.py")
    sig=hashlib.sha256(b"".join(hashlib.sha256(path.read_bytes()).digest() for path in sources)).hexdigest()
    smudges.ARCHIVE=raw
    with experiment.archive() as z:
        source=np.asarray(smudges.read_image(z,p['group']+".png","RGB"),dtype=float)
        params=fit(z,p,source)
        if phase=="fit":
            conditions=[(a,b) for a in plan['loads'] for b in plan['minimum_lift_widths']]
            rows=[trial(z,source,p,params,i,conditions,trace=True)[0] for i in plan['development']]
            scores=[summary(rows,i) for i in range(len(conditions))]
            obj=[np.mean([v for region in row.values() for v in region.values()]) for row in scores]
            best=int(np.argmin(obj))
            save(OUT/"fit.json",dict(kernel=NATIVE_ID,protocol=sig,source_width_color=params,rows=rows,
                                     summary=scores,objective=obj,conditions=conditions,selected=conditions[best]))
        else:
            frozen=json.loads((OUT/"fit.json").read_text())
            assert frozen["kernel"]==NATIVE_ID and frozen["protocol"]==sig and frozen["source_width_color"]==params
            marks=plan["reserved" if phase=="predict" else "previously_examined"]
            pair=[(1,0),tuple(frozen["selected"])]
            result=[trial(z,source,p,params,i,pair,trace=True,collect=phase=="predict") for i in marks]
            rows=[r[0] for r in result]
            save(OUT/(phase+".json"),dict(kernel=NATIVE_ID,protocol=sig,selected=pair[1],rows=rows,
                                          baseline=summary(rows,0),revised=summary(rows,1)))
            if phase=="predict":
                plate=Image.new("RGB",(515,480),"#f8f7f3");draw=ImageDraw.Draw(plate)
                font=lambda n:ImageFont.truetype(font_manager.findfont("DejaVu Sans"),n)
                draw.text((16,10),"Three thick-oil endings",font=font(24),fill="#192f34")
                for x,label in zip((64,216,368),("Physical oil","Original lift","Revised inputs")):
                    draw.text((x,52),label,font=font(15),fill="#243b40")
                for j,(row,tiles) in enumerate(result):
                    y=83+j*132
                    draw.text((16,y+40),str(row["mark"]),font=font(16),fill="#243b40")
                    for k,im in enumerate(tiles):plate.paste(im,(64+k*152,y))
                plate.save(OUT/"Reserved-lifts.png")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("archive",type=Path)
    p.add_argument("phase",choices=("fit","predict","previous"))
    a=p.parse_args();main(a.archive,a.phase)
