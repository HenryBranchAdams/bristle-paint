"""Replay paired oil scans with the fixed approved colors, then score clean, common regions."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
COLOR=ROOT.parent/"flat-oil-color-texture"
OUT=ROOT/"evidence"
sys.path.insert(0,str(ROOT/"agent"))
import engine
sys.path.insert(1,str(COLOR/"bench"))
import loaded_replay
from loaded_reference import archive, fitted, save
from loaded_results import arrays, clean_window, signal_metrics

PROTOCOL=json.loads(Path(__file__).with_name("comparison.json").read_text())
OLD=COLOR/"evidence/loaded-crossings"
make_original=loaded_replay.gesture


def replay(scale):
    fit=fitted()
    ids=PROTOCOL["ids"] if scale<4 else PROTOCOL["additional_4x_ids"]
    assert ids==(fit["reserved_ids"] if scale<4 else loaded_replay.PROTOCOL["first_registration_examples"])
    loaded_replay.OUT=OUT
    assert engine.ROOT==ROOT/"agent"
    with archive() as z:
        for i in ids:
            def gesture(size,paths,fit,scale):
                doc=make_original(size,paths,fit,scale)
                raw=(json.dumps(doc,separators=(",",":"),sort_keys=True)+"\n").encode()
                receipt=json.loads((OLD/f"after/{scale}x/{i:02d}.json").read_bytes())
                assert hashlib.sha256(raw).hexdigest()==receipt["study_sha256"]
                doc["wet_exchange"]="film_split"
                if i==14 and scale==2:
                    save(OUT/"wet-crossing-14.json",doc)
                return doc
            loaded_replay.gesture=gesture
            loaded_replay.run(engine,z,i,scale,"contact",fit)
    print(f"{len(ids)} matched crossings with donor-free controls at {scale}x",flush=True)


def compare(scale):
    ids=PROTOCOL["ids"] if scale<4 else PROTOCOL["additional_4x_ids"]
    results=[]
    for i in ids:
        real=arrays(OLD/f"photographs/{i:02d}.npz")
        before=arrays(OLD/f"after/{scale}x/{i:02d}.npz")
        after=arrays(OUT/f"contact/{scale}x/{i:02d}.npz")
        # A single hue can recontact its own fresh paint where the path doubles back.
        deltas={k:float(np.nanmax(abs(before[k]-after[k]))) for k in ("prior","pull","no_donor")}
        receipt=json.loads((OUT/f"contact/{scale}x/{i:02d}.json").read_text())
        assert receipt["donor_free_control_tracer"]==0
        r=dict(mark=i,independent_control_max_differences=deltas)
        for name,lo,hi in (("near",.125,1.),("far",1.,2.)):
            mask,area=clean_window(real,dict(before=before,after=after),lo,hi,.04)
            region=dict(common_area=area)
            for mode,fields in (("scan",real),("before",before),("after",after)):
                measures=signal_metrics(fields["wake"],mask)
                if mode!="scan":
                    measures["blue_pixel_mae"]=float(abs(np.clip(fields["wake"][mask],0,1)-np.clip(real["wake"][mask],0,1)).mean())
                    measures["donor_fraction_of_deposit"]=float(fields["tracer"][mask].sum()/fields["amount"][mask].sum())
                    measures["isolated_receiver_signal"]=float(np.clip(fields["no_donor"][mask],0,1).mean())
                region[mode]=measures
            r[name]=region
        results.append(r)
    summary={}
    for name in ("near","far"):
        avg={mode:{k:float(np.mean([r[name][mode][k] for r in results])) for k in results[0][name][mode]}
             for mode in ("scan","before","after")}
        avg["improved_pixel_mae"]=sum(r[name]["after"]["blue_pixel_mae"]<r[name]["before"]["blue_pixel_mae"] for r in results)
        summary[name]=avg
    save(OUT/f"score-{scale}x.json",dict(kernel=engine.NATIVE_ID,marks=len(ids),rows=results,summary=summary,
         ordinary_color_model_fixed=True,isolated_receiver_donor_material=0))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scale",type=int,choices=[1,2,4])
    p.add_argument("--score-saved",action="store_true")
    a=p.parse_args()
    if not a.score_saved:
        replay(a.scale)
    compare(a.scale)
