"""Verify a frozen normal-force fit on separate manufactured specimens."""

from argparse import ArgumentParser
from base64 import b64encode
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
from statistics import mean, stdev
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/"engine"))
from engine import Engine

import contact_trials
from successive_pull_checks import fixture
from trial_checks import write
import trial_score


STIFFNESS = .42
TIMING = dict(sample_ms=5.,maximum_offset_ms=2.)
PREDICT = Path(__file__).with_name("trial_prediction.py")


def freeze(folder,design,name):
    path = folder/f"{name}.json"
    bundle = folder/f"{name}.zip"
    write(path,design)
    run = subprocess.run([sys.executable,str(PREDICT),str(path),str(bundle)],capture_output=True,text=True)
    if run.returncode!=0:
        raise ValueError(run.stderr)
    with ZipFile(bundle) as archive:
        meta = json.loads(archive.read("prediction.json"))
    return bundle,meta


def training(folder,design):
    study = json.loads((folder/design["straight"]["study"]).read_bytes())
    ground = study["canvas"]["ground_map"]
    canvas = study["canvas"]
    scan = "force-development-ground"
    ground.update(sample_id=scan,datum_um=0,
                  height_um_f32le=b64encode(bytes(4*ground["width"]*ground["height"])).decode())
    x,y = canvas["width"]/2,canvas["height"]/2
    points = [[0,x,y,0,90],[60,x,y,.2,90],[120,x,y,.48,90],
              [180,x,y,.84,90],[240,x,y,.84,90],[315,x,y,0,90]]
    tool = design["brush"]
    action = dict(op="stroke",brush=tool,points=points)
    study["actions"] = [action]
    with Engine(study) as brush:
        tip_heights = np.asarray(brush.tip_profile(tool))[:,1]/1000
        pitch = ground["mm_per_unit"]/brush.pixels_per_unit
        trace = contact_trials.apply(brush,action,tool,pitch,dict(TIMING,include_normal_overlap=True))
        assert brush.firm_overlap_mm(tool)==0 and brush.canvas_amount()==0
    times = trace["firm_contact"][:,0]
    pressure = np.interp(times,np.asarray(points)[:,0],np.asarray(points)[:,3])
    overlaps = np.maximum(0,pressure[:,None]*ground["full_indent_um"]/1000-tip_heights).sum(axis=1)
    np.testing.assert_allclose(overlaps,trace["firm_overlap_mm"],atol=3e-6,rtol=0.)
    assert any(overlaps==0) and any(overlaps>0)
    rows = [dict(stroke_ms=-30.,normal_force_n=10.)]
    middle = len(times)//2
    for i,(time,overlap) in enumerate(zip(times,overlaps)):
        force = float(overlap*STIFFNESS)
        if i==middle:
            rows.extend([dict(stroke_ms=float(time-.1),normal_force_n=force-.02),
                         dict(stroke_ms=float(time+.1),normal_force_n=force+.02)])
        else:
            rows.append(dict(stroke_ms=float(time),normal_force_n=force))
    capture = dict(format="bristle-contact-observations/1",basis="firm_tip_centers",time_origin="start_of_stroke",
                   sample_id="independent-normal-press",ground_scan_id=scan,brush_id=design["material"]["brush_id"],
                   support_id="smooth",frames=rows)
    write(folder/"normal-press.json",study)
    write(folder/"normal-development-capture.json",capture)
    options = dict(sample_id=capture["sample_id"],ground_scan_id=scan,support_id="smooth",study="normal-press.json",
                   capture="normal-development-capture.json",release_revision=1,contact_trace=TIMING)
    return options,len(times),float(np.max(np.abs(overlaps-trace["firm_overlap_mm"])))


def force_captures(folder,bundle,meta):
    runs, means = [], []
    with ZipFile(bundle) as archive:
        for run_index,run in enumerate(meta["successive_pulls"]):
            pulls, measured = [], []
            offset = (.035,.075,.045)[run_index]
            for pull in run["pulls"]:
                with np.load(BytesIO(archive.read(pull["member"])),allow_pickle=False) as history:
                    times = history["firm_contact"][:,0]
                    overlaps = history["firm_overlap_mm"]
                    indices = np.flatnonzero(overlaps>0)
                    first,middle,last = indices[0],indices[len(indices)//2],indices[-1]
                    assert overlaps[-1]==0 and first<middle<last
                    force = overlaps[[first,middle,last]]*STIFFNESS+offset
                    frames = [dict(stroke_ms=-30.,normal_force_n=12.)]
                    frames.extend(dict(stroke_ms=float(times[i]),normal_force_n=float(v))
                                  for i,v in zip((first,middle,last),force))
                    frames.append(dict(stroke_ms=float(times[-1])))
                sample = pull["sample_id"]
                capture = dict(format="bristle-contact-observations/1",basis="firm_tip_centers",
                    time_origin="start_of_stroke",sample_id=sample,ground_scan_id=run["ground_scan_id"],
                    brush_id=meta["material"]["brush_id"],paint_lot=meta["material"]["paint_lot"],
                    support_id=run["support_id"],frames=frames)
                name = f"{sample}-forces.json"
                write(folder/name,capture)
                measured.append(float(force.mean()))
                pulls.append(dict(sample_id=sample,registered_contact=name))
            runs.append({**{k:run[k] for k in ("sample_id","support_id","condition_id","ground_scan_id")},"pulls":pulls})
            means.append(measured)
    return dict(format="flat-brush-observations/1",material=meta["material"],successive_pulls=runs),means


def verify(folder):
    design = fixture(folder)
    for run in design["successive_pulls"]:
        path = folder/run["study"]
        study = json.loads(path.read_bytes())
        for pull in run["pulls"]:
            pull.setdefault("contact_trace",TIMING)
            points = study["actions"][pull["release_revision"]-1]["points"]
            time,x,y,pressure,*orientation = points[-1]
            if pressure>0:
                # Allow the wide synthetic flat to fan out inside its own coupon.
                x -= .30*study["brushes"][design["brush"]]
                points[-1][1] = x
                points.append([time+40.,x,y,0.,*orientation])
        write(path,study)
    plain_path,plain = freeze(folder,design,"without-force")
    spec,poses,error = training(folder,design)
    design["normal_force_calibration"] = spec
    bundle,meta = freeze(folder,design,"with-force")
    assert freeze(folder,design,"repeated-freeze")[0].read_bytes()==bundle.read_bytes()
    fit = meta["normal_force_calibration"]
    np.testing.assert_allclose(fit["normal_stiffness_n_per_mm"],STIFFNESS,atol=2e-7,rtol=0.)
    assert fit["matched_native_poses"]==poses and fit["force_readings"]==poses+1
    assert fit["development_rmse_n"]<1e-6 and spec["sample_id"] in meta["development_sample_ids"]
    for name in ("straight","crossing"):
        assert meta[name]==plain[name]
    with ZipFile(plain_path) as original, ZipFile(bundle) as measured:
        for member in meta["member_sha256"]:
            if not member.startswith("sequence-"):
                assert original.read(member)==measured.read(member)
                continue
            with (np.load(BytesIO(original.read(member)),allow_pickle=False) as before,
                  np.load(BytesIO(measured.read(member)),allow_pickle=False) as after):
                assert set(after.files)==set(before.files)|{"firm_overlap_mm"}
                for key in before.files:
                    np.testing.assert_array_equal(before[key],after[key])
    captures,means = force_captures(folder,bundle,meta)
    observations = folder/"force-observations.json"
    write(observations,captures)
    rows = trial_score.score(bundle,observations)["successive_pulls"]
    scored = []
    for run,offset in zip(rows["runs"],(.035,.075,.045)):
        results = []
        for pull in run["pulls"]:
            contact = pull["contact"]
            assert contact["unmatched"]==1 and contact["matched"]==4
            final = contact["frames"][-1]
            assert final["predicted_normal_force_n"]==0 and "normal_force_residual_n" not in final
            result = contact["normal_force_prediction"]
            assert result["pairs"]==3
            np.testing.assert_allclose([result["bias_n"],result["rmse_n"]],[-offset,offset],atol=1e-6,rtol=0.)
            results.append(result)
        scored.append(dict(sample_id=run["sample_id"],pulls=results))
    repeat = rows["repeat_contact"][0]
    assert repeat["support_id"]=="prepared"
    for i,stage in enumerate(repeat["pulls"]):
        values = [means[0][i],means[1][i]]
        force = stage["normal_force_n"]
        assert force["n"]==2
        np.testing.assert_allclose([force["mean_n"],force["repeat_sd_n"],force["mean_residual_n"]],
                                   [mean(values),stdev(values),-.055],atol=1e-6,rtol=0.)
    invalid = deepcopy(design)
    invalid["normal_force_calibration"]["sample_id"] = meta["successive_pulls"][0]["pulls"][0]["sample_id"]
    try:
        freeze(folder,invalid,"non-independent-fit")
    except ValueError as exc:
        assert "distinct physical identities" in str(exc)
    else:
        raise AssertionError("the held specimen was accepted for force calibration")
    return dict(evidence="manufactured analytical force and synthetic held observations",kernel=meta["kernel"],
                fit=fit,maximum_overlap_error_mm=error,held=scored,prepared_repeats=repeat,
                all_original_prediction_arrays_exact=True,exact_repeated_freeze=True,
                held_calibration_identity_rejected=True)


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        write(args.output,verify(Path(temp)))
