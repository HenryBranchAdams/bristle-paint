"""Carry one independent weighing and depth scale through a held pull and two wet prints."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
LAB=ROOT.parent/"paint-physics"
sys.path.insert(0,str(LAB/"bench"))
from trial_checks import observations, write
from trial_resolution import donor_maps, resize
from trial_score import score

EXAMPLE=LAB/"evidence/flat-brush-trials/manufactured"
OUT=ROOT/"evidence/joined-trial"
PREDICT=LAB/"bench/trial_prediction.py"


def run_prediction(design, output):
    subprocess.run([sys.executable,str(PREDICT),str(design),str(output)],check=True)
    with zipfile.ZipFile(output) as z:
        return json.loads(z.read("prediction.json"))


def prepare():
    design=json.loads((EXAMPLE/"design.json").read_text())
    design["engine_release"]="flat-oil-charge"
    material=design["material"]
    design["reservoir_calibration"]=dict(sample_id="manufactured-capacity-weighing",
           brush_id=material["brush_id"],paint_lot=material["paint_lot"],tare_mg=2000,charged_mg=2050)
    cal=design["calibration"]
    del cal["depth_bounds_um"]
    cal.update(fixed_depth_um=40,depth_reference_id="manufactured-film-depth-standard",
               mass_before_mg=100,mass_after_mg=101.6)
    docs={}
    for name,fresh in (("calibration",[16.0]),("straight",[13.5]),("crossing",[38.0,6.0])):
        doc=json.loads((EXAMPLE/design[name]["study"]).read_text())
        doc["charge_calibration"]=dict(base_density_mg_per_mm3=design["density_mg_per_mm3"],
                    donor_density_mg_per_mm3=design["donor_density_mg_per_mm3"],capacity_mm3=dict(flat=40))
        loads=[a for a in doc["actions"] if a["op"]=="load"]
        for a,mass in zip(loads,fresh,strict=True):
            del a["amount"]
            a["mass_mg"]=mass
        if name=="straight":
            loads[0]["tracer"]=.25
        docs[name]=doc
    write(OUT/"development.json",docs["calibration"])
    return design,docs


def guards(design):
    def rejected(modify, phrase):
        obj=copy.deepcopy(design)
        modify(obj)
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            path=Path(tmp)/"design.json"
            for name in ("calibration","straight","crossing"):
                obj[name]["study"]=str((OUT/obj[name]["study"]).resolve())
            write(path,obj)
            target=Path(tmp)/"existing.zip"
            target.write_bytes(b"preserve this result")
            r=subprocess.run([sys.executable,str(PREDICT),str(path),str(target)],capture_output=True,text=True)
            assert r.returncode and phrase in r.stderr, r.stderr
            assert target.read_bytes()==b"preserve this result"
    rejected(lambda d:d["reservoir_calibration"].update(sample_id=d["straight"]["sample_id"]),"distinct physical")
    rejected(lambda d:d["calibration"].update(depth_reference_id=d["crossing"]["landings"][1]["sample_id"]),"distinct physical")
    rejected(lambda d:d["reservoir_calibration"].update(paint_lot="different lot"),"trial brush and base paint lot")
    rejected(lambda d:d["reservoir_calibration"].update(charged_mg=2060),"disagree with the independent weighing")
    rejected(lambda d:d["calibration"].update(depth_bounds_um=[20,60]),"or a fit bracket")
    rejected(lambda d:d.update(engine_release="flat-oil-layers"),"weighed-charge engine")


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    design,docs=prepare()
    records=[]
    for resolution in (1,2,4):
        suffix="" if resolution==1 else f"-{resolution}x"
        design["calibration"]["study"]="development.json"
        for name in ("straight","crossing"):
            doc=resize(copy.deepcopy(docs[name]),resolution)
            design[name]["study"]=name+suffix+".json"
            write(OUT/design[name]["study"],doc)
        path=OUT/("design"+suffix+".json")
        archive=OUT/("prediction"+suffix+".zip")
        write(path,design)
        meta=run_prediction(path,archive)
        if resolution==1:
            obs=observations(OUT,meta)
            straight=meta["straight"]
            obs["straight"]["paint_on_brush_before_mg"]=13.5
            obs["straight"]["paint_on_brush_after_mg"]=straight["predicted_on_brush_after_mg"]+.030
            write(OUT/"observations.json",obs)
            guards(design)
            base_scale=meta["scale"]
        result=score(archive,OUT/"observations.json")
        write(OUT/("score"+suffix+".json"),result)
        s=result["straight"]
        assert result["scale"]==base_scale and base_scale["method"]=="fixed_independent_depth"
        assert abs(base_scale["development_mass_residual_mg"])>.01
        assert set(meta["development_sample_ids"])=={design["calibration"]["sample_id"],"manufactured-capacity-weighing",
                                                    "manufactured-film-depth-standard"}
        before,after=(s["paint_on_brush"][k] for k in ("before","after"))
        assert abs(before["residual_mg"])<.00004 and "initial" in before["role"]
        assert abs(before["predicted_mg"]-after["predicted_mg"]-s["mass"]["predicted_mg"])<.0001
        if resolution==1:
            np.testing.assert_allclose([after["residual_mg"],s["mass"]["residual_mg"],
                s["ridge_profiles"][0]["point_rmse_um"]],[-.030,-.012,2.5],atol=1e-6)
        maps=donor_maps(archive,resolution)
        if resolution==1:
            baseline_maps=maps
        stages=result["crossing"]["landings"]
        assert len(stages)==2 and all(0<r["predicted_donor_mg"]<=r["predicted_net_mg"] for r in stages)
        records.append(dict(resolution=resolution,prediction_sha256=result["prediction_sha256"],
            on_brush_before_mg=before["predicted_mg"],on_brush_after_mg=after["predicted_mg"],
            straight_deposit_mg=s["mass"]["predicted_mg"],timed_profile_rmse_against_fixture_um=s["ridge_profiles"][0]["point_rmse_um"],
            width_mm=[b["predicted_effective_width_mm"] for b in s["width_and_depletion"]["bins"]],
            landing_net_mg=[r["predicted_net_mg"] for r in stages],landing_donor_mg=[r["predicted_donor_mg"] for r in stages],
            donor_shape_tv_vs_1x=[float(.5*np.abs(m-b).sum()) for m,b in zip(maps,baseline_maps)]))
    write(OUT/"checks.json",dict(evidence="Manufactured tared charge, synthetic ground, independently imposed fixed depth and residuals. Numerical replay and scoring checks.",
        capacity_weighing=meta["reservoir_calibration"],depth_um=base_scale["paint_unit_um"],
        development_coupon_residual_mg=base_scale["development_mass_residual_mg"],independent_reference_guards=6,records=records))


if __name__=="__main__":
    main()
