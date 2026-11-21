"""Apply grazing release throughout the whole gesture on six archived oils and a wet crossing."""
import argparse
import ctypes as ct
import json
from pathlib import Path

import numpy as np

from grazing_coat import build,OUT,ROOT,geometry,save
from lift_gesture_replay import receiver_actions
from lift_supply_oils import main as oil_endings
from rework_trials import Engine
from live_squeeze import EVENT


def main(archive):
    names=("starter","full wet length","quarter wet length")
    for mode in (1,2):
        oil_endings(archive,factory=build,modes=names,active_mode=mode,out=OUT/f"oil-{mode}")
    doc0=json.loads((ROOT/"studies/artist-oil.json").read_text())
    rows=[]
    with build() as lib:
        lib.grazing_settings.argtypes=[ct.c_int,ct.c_double,ct.c_int]
        for support in ("smooth","prepared"):
            doc=geometry(doc0,support,True)
            for mode in (0,1,2):
                for refine in (1,4):
                    with Engine(doc) as b:
                        lib.grazing_settings(0,200,refine)
                        # Reuse the same initial blue donor and red charge at matched sampling.
                        for a in doc["actions"][:4]: b.apply(a)
                        before=b.canvas_amount()
                        lib.grazing_settings(mode,200,refine)
                        b.apply(doc["actions"][4])
                        cross=b.stats()
                        blue=cross["tracer"]["on_brushes"]["flat"]
                        prints=[]
                        # The two receiver gestures also use the candidate contact law.
                        for a in receiver_actions(doc):
                            bed=np.asarray(b.surface("amount")).reshape(b.height,b.width)
                            def clean(chunk):
                                e=np.frombuffer(chunk,dtype=EVENT)
                                assert not bed[e["y"],e["x"]].any()
                            b.apply(a,transfer_sink=clean)
                            s=b.stats()
                            prints.append(s["tracer"]["last_deposited"]-s["tracer"]["last_picked_up"])
                        held=s["tracer"]["on_brushes"]["flat"]
                        tr=s["tracer"]
                        err=tr["supplied"]-tr["wiped"]-held-b.lib.bp_canvas_donor(b.handle)
                        assert max(abs(s["balance_error"]),abs(err),abs(blue-sum(prints)-held))<.003
                        rows.append(dict(support=support,mode=mode,refine=refine,donor_bed=before,
                                 crossing_deposit=cross["last_stroke"]["deposited"],
                                 blue_at_lift=blue,blue_prints=prints,remaining=held,mass_error=s["balance_error"],tag_error=err))
    save(OUT/"crossing.json",dict(rows=rows))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    main(p.parse_args().archive)
