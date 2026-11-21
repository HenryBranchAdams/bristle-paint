"""Check transfer of the partly loaded model to fully charged physical reference studies."""
import argparse
import json
from pathlib import Path
import sys
import tempfile

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
OLD=ROOT.parent/"flat-oil-feed"
sys.path.insert(0,str(ROOT/"agent"))
import engine
sys.path.insert(1,str(OLD/"bench"))
from experiment import COLOR, DESIGN, PREVIOUS, Pair, archive, arrays, fitted, loaded_replay, save, smudges, study
from independent import physical_release, robot_depletion


def check_oils(scale):
    fit=fitted()
    feed=json.loads((OLD/"evidence/discharge-fit.json").read_text())["selected"]
    ids=DESIGN["crossing_ids"] if scale==2 else DESIGN["scale_examples"]
    with archive() as z, tempfile.TemporaryDirectory() as temp:
        for i in ids:
            pair=Pair(z,i,fit["source_widths"])
            doc=study(pair,fit,scale,feed)
            for a in doc["actions"]:
                if a["op"]=="load":
                    assert a["amount"]==1
                    a["tip_fraction"]=1
            colors=json.loads((PREVIOUS/f"evidence/contact/{scale}x/{i:02d}.json").read_text())
            loaded_replay.run(engine,z,i,scale,"tip",fit,study=doc,output=Path(temp),color_reference=colors)
            before=arrays(OLD/f"evidence/discharge/{scale}x/{i:02d}.npz")
            now=arrays(Path(temp)/f"tip/{scale}x/{i:02d}.npz")
            for key in before:
                np.testing.assert_array_equal(now[key],before[key])
    save(ROOT/f"evidence/oil-{scale}x.json",dict(kernel=engine.NATIVE_ID,marks=ids,scale=scale,
         exact_fields=list(before),tip_fraction=1,source="https://gfx.cs.princeton.edu/pubs/Lu_2013_RPW/index.php"))
    print(f"All six fields reproduced at {scale}x for {len(ids)} oil marks")


def check_robot():
    phys=ROOT.parent/"paint-physics"
    spec=json.loads((phys/"bench/robot-depletion-protocol.json").read_text())
    old=json.loads((OLD/"evidence/four-pull-result.json").read_text())
    feed=json.loads((OLD/"evidence/development.json").read_text())["selected"]
    _,bins,stocks=robot_depletion.proxy(spec,study_settings=dict(wet_exchange="film_split",brush_feed=feed),
                                       relative=False,tip_fraction=1)
    np.testing.assert_array_equal(bins,old["modes"]["after"]["raw_profile"])
    np.testing.assert_array_equal(stocks,old["modes"]["after"]["stocks_remaining"])
    save(ROOT/"evidence/robot.json",dict(kernel=engine.NATIVE_ID,tip_fraction=1,all_80_bins_exact=True,
                                        initial_fraction=spec["native_proxy"]["initial_load"]))
    print("Four successive photographed reference pulls compared at all 80 stations")


def check_weighed():
    protocol=json.loads((physical_release.HERE/"release-protocol.json").read_text())["flat"]
    fit=json.loads((OLD/"evidence/discharge-fit.json").read_text())
    feed=fit["selected"]["by_brush"]["donor"]
    _,heads=physical_release.flat_table(protocol)
    trials=fit["measurements"][str(feed["wet_length_widths"])]
    rows=[]
    for name,head in trials.items():
        for case in head["scenarios"]:
            _,reading=physical_release.retrace(heads[name],case["travel_widths"],case["pressure"],
                           protocol["native_sensitivity"],study_settings=dict(wet_exchange="film_split",brush_feed=feed),
                           tip_fraction=1.)
            before=case["released_g"]
            after=reading["canvas_g_after_load_and_each_pass"][-1]
            np.testing.assert_allclose(after,before,rtol=3e-6)
            rows.append(dict(head=name,pressure=case["pressure"],travel_widths=case["travel_widths"],
                             before_g=before,tip_first_g=after))
    save(ROOT/"evidence/weighed.json",dict(kernel=engine.NATIVE_ID,tip_fraction=1,rows=rows))
    print("Three measured charges across 18 pressure and travel cases")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("case",choices=("oil","robot","weighed"))
    p.add_argument("--scale",type=int,choices=(1,2,4),default=2)
    p.add_argument("--archive",type=Path)
    a=p.parse_args()
    if a.archive:
        smudges.ARCHIVE=a.archive
    if a.case=="oil":
        check_oils(a.scale)
    elif a.case=="robot":
        check_robot()
    else:
        check_weighed()
