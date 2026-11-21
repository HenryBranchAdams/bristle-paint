"""Separate missed contact from faint wet film, and vary one unknown input at a time."""
import copy
import json
import numpy as np

from crossings import OLD, OUT, PROTOCOL, archive, arrays, clean_window, engine, fitted, make_original
from loaded_reference import ACROSS, PAD, Pair, locations, optical_blue, rgb_samples, save, smudges


def run():
    cases=("recorded_proxy","later_lift","earlier_lift","double_receiver_charge")
    measures={k:[] for k in cases}
    fit=fitted()
    with archive() as z:
        for i in PROTOCOL["ids"]:
            p=Pair(z,i,fit["source_widths"])
            doc=make_original(p.size,p.paths,fit,2)
            doc["wet_exchange"]="film_split"
            native_rect=[2*v for v in [PAD,PAD,*p.size]]
            fields=arrays(OUT/f"contact/2x/{i:02d}.npz")
            photo=arrays(OLD/f"photographs/{i:02d}.npz")
            receipt=json.loads((OUT/f"contact/2x/{i:02d}.json").read_bytes())
            paper,red,blue=[np.array(receipt[k]) for k in ("paper","receiver","donor")]
            dark=min(np.max(abs(red-paper)),np.max(abs(blue-paper)))
            t,xy=locations(p.paths[1],ACROSS)
            progress=t*p.paths[1][2]/p.paths[1][1][-1]
            end=((progress>=.91)[:,None] & (abs(ACROSS)<.3) & (photo["foundation"]<.01) &
                 (photo["before"]<.04) & (fields["prior"]==0) & np.isfinite(fields["wake"]))
            far,_=clean_window(photo,{"primary":fields},1,2,.04)
            for variant in cases:
                setup=copy.deepcopy(doc)
                if variant in ("later_lift","earlier_lift"):
                    pts=setup["actions"][-1]["points"]
                    span=.03 if variant=="later_lift" else .18
                    for pose in pts:
                        frac=pose[0]/pts[-1][0]
                        pose[3]=round(.85*min(1,frac/.055,(1-frac)/span),4)
                if variant=="double_receiver_charge":
                    # This arbitrary unit conversion cancels in the capacity ratio.
                    # It supplies no physical scale for the scanned paintings.
                    setup["charge_calibration"]=dict(mm_per_unit=1,paint_unit_um=1,base_density_mg_per_mm3=1)
                    with engine.Engine(setup) as fresh:
                        capacity=fresh.weigh()["brushes"]["receiver"]["internal_capacity_mm3"]
                    setup["charge_calibration"]["capacity_mm3"]=dict(receiver=2*capacity)
                with engine.Engine(setup) as brush:
                    for action in setup["actions"]:
                        brush.apply(action)
                    rgb=smudges.raster(brush,[PAD,PAD,*p.size],2)
                    depth=np.asarray(brush.surface("amount",native_rect)).reshape(p.size[1],2,p.size[0],2)
                    covered=(depth>0).mean(axis=(1,3))
                    fraction=smudges.sample(covered,xy)
                    optical=np.max(abs(rgb_samples(rgb,xy)-paper),axis=2)/dark
                    donor=smudges.sample(optical_blue(rgb,paper,red,blue),xy)
                    mass=brush.stats()
                assert abs(mass["balance_error"])<4e-6*mass["supplied"]
                measures[variant].append(dict(mark=i,end_visible_ground=float((optical[end]<.12).mean()),
                    end_area_without_any_deposited_paint=float((1-fraction[end]).mean()),
                    downstream_blue=float(np.clip(donor[far],0,1).mean()),
                    supplied_volume_units=mass["supplied"],returned_receiver_volume_units=mass["brushes"]["receiver"]["load"]))
    averages={k:{field:float(np.mean([r[field] for r in rows])) for field in rows[0] if field!="mark"}
              for k,rows in measures.items()}
    save(OUT/"ending-sensitivity.json",dict(evidence="Numerical one-input perturbations after the fixed comparison. The actual lift history and brush weights in the scans were not measured.",
         primary_lift_fraction=.09,later_lift_fraction=.03,earlier_lift_fraction=.18,
         increased_receiver_capacity_and_dose_factor=2,mean_across_13=averages,rows=measures))


if __name__=="__main__":
    run()
