"""Check depth identifiability when the supplied brush dose is a known input."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"evidence/joined-trial"
PREDICT=ROOT.parent/"paint-physics/bench/trial_prediction.py"


def save(p,data):
    p.write_text(json.dumps(data,indent=2)+"\n")


def run():
    design=json.loads((BASE/"design.json").read_text())
    with zipfile.ZipFile(BASE/"prediction.zip") as z:
        measured=json.loads(z.read("prediction.json"))["scale"]
    for k in ("calibration","straight","crossing"):
        design[k]["study"]=str((BASE/design[k]["study"]).resolve())
    cal=design["calibration"]
    del cal["fixed_depth_um"],cal["depth_reference_id"]
    cal.update(depth_bounds_um=[20,70],mass_after_mg=cal["mass_after_mg"]+measured["development_mass_residual_mg"])
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        manifest=folder/"design.json"
        archive=folder/"prediction.zip"
        def invoke():
            return subprocess.run([sys.executable,str(PREDICT),str(manifest),str(archive)],text=True,capture_output=True)
        save(manifest,design)
        result=invoke()
        assert result.returncode==0,result.stderr
        with zipfile.ZipFile(archive) as z:
            meta=json.loads(z.read("prediction.json"))
        depth=meta["scale"]["paint_unit_um"]
        assert abs(depth-40)<.001 and len(meta["fit_trials"])>2
        earlier=archive.read_bytes()
        blank=json.loads(Path(cal["study"]).read_text())
        for p in blank["actions"][-1]["points"]:
            p[3]=0
        save(folder/"no-contact.json",blank)
        insensitive=copy.deepcopy(design)
        insensitive["calibration"]["study"]="no-contact.json"
        save(manifest,insensitive)
        failed=invoke()
        assert failed.returncode and "depth is unidentifiable" in failed.stderr and archive.read_bytes()==earlier
    save(ROOT/"evidence/depth-controls.json",dict(manufactured_depth_um=40,recovered_depth_um=depth,
         development_residual_mg=meta["scale"]["development_mass_residual_mg"],development_trials=len(meta["fit_trials"]),
         unchanged_prediction_on_unidentifiable_fit=True))


if __name__=="__main__":
    run()
