"""Freeze an active-engine straight, crossing and two-print prediction using one calibration."""
import argparse
import json
import subprocess
import sys
import zipfile
from rework_trials import DIP, NATIVE_ID, OUT, REWORK, ROOT, save

PHYSICS=ROOT/"outputs/paint-physics"
sys.path.insert(1,str(PHYSICS/"bench"))
from trial_score import score


def run(scale):
    old=DIP/f"evidence/joined/{scale}x"
    new=OUT/f"joined/{scale}x"
    design=json.loads((old/"design.json").read_text())
    design["engine_release"]="engine"
    for stage in ("calibration","straight","crossing"):
        name=design[stage]["study"]
        doc=json.loads((old/name).read_text())
        save(new/name,dict(doc,wet_rework=REWORK))
    save(new/"design.json",design)
    pack=new/"prediction.zip"
    subprocess.run([sys.executable,str(PHYSICS/"bench/trial_prediction.py"),str(new/"design.json"),str(pack)],
                   check=True,stdout=subprocess.DEVNULL)
    with zipfile.ZipFile(pack) as f:
        view=json.loads(f.read("prediction.json"))
    assert view["kernel"]==NATIVE_ID and view["common_settings"]["wet_rework"]==REWORK
    truth=ROOT/"outputs/flat-oil-charge/evidence/joined-trial/observations.json"
    modes={}
    for mode,p in (("prior",old/"prediction.zip"),("wet",pack)):
        r=score(p,truth)
        modes[mode]=dict(straight_mg=r["straight"]["mass"]["predicted_mg"],donor_prints_mg=[
                       x["predicted_donor_mg"] for x in r["crossing"]["landings"]])
    save(new/"result.json",dict(kernel=NATIVE_ID,scale=scale,modes=modes,
         status="Numerical joined trial. Independent real mass, timed relief and donor assays for this oil and ground remain open."))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scale",type=int,choices=(1,2,4))
    run(p.parse_args().scale)
