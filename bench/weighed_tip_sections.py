"""Predict which matched brush charges can distinguish the wet-tip laws on a straight pull."""
import argparse
import json
from pathlib import Path

import numpy as np

from flick_sections import OUT, gaussian, rms
from lift_gesture_replay import receiver_actions
from live_squeeze import EVENT
from prepared_ground import geometry
from support_handoff import check_ledger, surface
from wet_tile import Engine, NATIVE_ID, ROOT, save
from material_grid import regrid


def document():
    base=json.loads((ROOT/"studies/artist-flat.json").read_text())
    base.pop("bundle_contact",None)  # Original weighed-tip study configuration.
    base.pop("wet_tip_shape",None)
    base["charge_calibration"]=dict(base_density_mg_per_mm3=1.25,donor_density_mg_per_mm3=1.25)
    return base


def gestures(doc, inside, coat, delay):
    actions=[dict(op="load",brush="flat",mass_mg=2.,tip_fraction=inside,coat_fraction=coat,
                  color="#dfc2b3",tracer=1)]
    if delay:
        actions.append(dict(op="wait",seconds=delay))
    stroke=dict(op="stroke",brush="flat",points=[
        [0,125,32,0,0],[80,125,32,.65,0],[550,125,220,.65,0],[630,125,236,0,0]])
    return actions,stroke,receiver_actions(doc)


def run(doc, inside, coat, law, delay, grid=4):
    if law:
        doc=dict(doc,wet_tip_shape="exterior_fraction")
    initial,stroke,receivers=gestures(doc,inside,coat,delay)
    ratio=grid/4
    def rect(x,y,w,h):
        return tuple(int(z*ratio) for z in (x,y,w,h))
    if grid!=4:
        doc=regrid(dict(doc,actions=[*initial,stroke,*receivers]),grid)
        stroke=doc["actions"][-3]
        receivers=doc["actions"][-2:]
    with Engine(doc) as b:
        for action in initial: b.apply(action)
        inventory=b.brush_inventory("flat")["stores"]
        mass=sum(z["total_mg"] for z in inventory.values())
        assert abs(mass-2)<.00001
        events=[]
        b.apply(stroke,transfer_sink=lambda block:events.append(bytes(block)),transfer_crop=rect(65,32,120,172))
        selected=np.frombuffer(b"".join(events),EVENT)
        sections={}
        for label,lo,hi in (("early",48,68),("middle",110,140),("late",175,195)):
            tips=selected[(selected["kind"]==1)&(selected["y"]>=lo*ratio)&(selected["y"]<hi*ratio)]
            # A separate centroid per hair and row avoids counting lateral wandering
            # as extra tip breadth. Combine the variances using transferred volume.
            strata,inverse=np.unique(np.column_stack((tips["first_hair"],tips["y"])),axis=0,return_inverse=True)
            q=np.bincount(inverse,weights=tips["volume"])
            center=np.bincount(inverse,weights=tips["x"]*tips["volume"])/q
            spread=np.average((tips["x"]-center[inverse])**2,weights=tips["volume"])**.5
            depth=surface(b,"amount",rect(106,lo,38,hi-lo))*40
            sections[label]=dict(y_range=[lo,hi],hair_row_bins=len(strata),tip_rms_radius_mm=spread*.05/ratio,
                                 body_mean_um=float(depth.mean()),transverse_fine_um=rms(np.stack([row-gaussian(row,3.*ratio) for row in depth])))
        stock=b.stats()["brushes"]["flat"]["load"]
        scale=b.volume_unit_mm3*1.25
        prints=[]
        error=check_ledger(b)[1]
        for a in receivers:
            old=b.canvas_amount()
            b.apply(a)
            prints.append((b.canvas_amount()-old)*scale)
            error=max(error,check_ledger(b)[1])
        return dict(pitch_um=50/ratio,tip_fraction=inside,coat_fraction=coat,delay_s=delay,
            model="exterior fraction" if law else "earlier",initial_mg=mass,
            initial_stores_mg={k:z["total_mg"] for k,z in inventory.items()},
            sections=sections,post_stroke_mg=stock*scale,
            clean_prints_mg=prints,ledger_error=error)


def main():
    base=document()
    rows=[]
    for support in ("smooth","prepared"):
        doc=geometry(base,support,True)
        for inside in (.2,1.):
            for coat in (.05,.4):
                for delay in (0,.16):
                    pair=[run(doc,inside,coat,law,delay) for law in (False,True)]
                    assert pair[0]["initial_stores_mg"]==pair[1]["initial_stores_mg"]
                    rows.extend(dict(support=support,**row) for row in pair)
    for grid in (2,8):
        for law in (False,True):
            rows.append(dict(support="prepared",**run(doc,1.,.4,law,0.,grid)))
    save(OUT/"matched-charges.json",dict(kernel=NATIVE_ID,nominal_speed_mm_s=20.,
         entry_pressure=.65,charge_mg=2.,assumed_density_mg_mm3=1.25,rows=rows))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export",type=Path,help="export the immediate, tip-first 40% exterior trial")
    args=parser.parse_args()
    if args.export:
        doc=geometry(document(),"prepared",True)
        initial,stroke,receivers=gestures(doc,1.,.4,0.)
        save(args.export,dict(doc,wet_tip_shape="exterior_fraction",actions=[*initial,stroke,*receivers]))
    else:
        main()
