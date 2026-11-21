"""Verify the pressure plane, journal/fork replay, compatibility, and option validation."""
import argparse
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"agent"))
import engine


def cli(*args, messages=(), accepted=True):
    result = subprocess.run([sys.executable,str(ROOT/"agent/paint.py"),*map(str,args)],capture_output=True,text=True,
        input="".join(json.dumps(item)+"\n" for item in messages))
    if accepted and result.returncode:
        raise RuntimeError(result.stderr)
    if not accepted and not result.returncode:
        raise AssertionError("malformed configuration accepted")
    return [json.loads(line) for line in result.stdout.splitlines()] if accepted else []


def check_scan_pipeline(tmp,source,direct):
    # Use a synthetic scan of a real native deposit to exercise the public
    # exporters and coordinate/time conventions without assigning it to a real brush.
    research=ROOT.parent/"paint-physics/bench"
    predicted=tmp/"registered-prediction.npz"
    subprocess.run([sys.executable,str(ROOT/"bench/predict_profiles.py"),str(source),str(predicted),
                    "--sample-id","registered-test","--times-s","0","1","4"],check=True)
    with np.load(predicted) as p,zipfile.ZipFile(direct) as a:
        fields=p["paint_height_um"]
        times=p["model_time_s"]
        load=lambda key: np.load(io.BytesIO(a.read(key+".npy")),allow_pickle=False)
        ground=load("ground_um").astype(float)
        assert np.array_equal(fields[0],40*load("amount"))
        pitch=p["pitch_xy_mm"].tolist()
    h,w=ground.shape
    painted=ground.copy()
    assigned=np.zeros((h,w),dtype=bool); assigned[36:39,3:-3]=True
    for row,col in zip(*np.nonzero(assigned)):
        t=4*(col/(w-1) if row!=37 else 1-col/(w-1))
        painted[row,col]+=np.interp(t,times,fields[:,row,col])
    xy=np.array([[0,0],[w-1,0],[w-1,h-1],[0,h-1]],dtype=float)
    data=tmp/"scans.npz"
    np.savez(data,ground_um=ground,painted_um=painted,stationary_reference=~assigned,coupon=assigned,
             painted_fiducials_xy=xy,ground_fiducials_xy=xy)
    meta=tmp/"specimen.json"
    meta.write_text(json.dumps(dict(sample_id="registered-test",brush_id="native-flat",paint_lot="numerical",
        support_id="scanned-cotton",phase="release",time_origin="end_of_stroke",elapsed_since_release_s=2,
        painted_pitch_xy_mm=pitch,sections=[36,37,38],section_windows_s={
            "36":dict(start=0,end=4,sweep="uniform_x_increasing"),
            "37":dict(start=0,end=4,sweep="uniform_x_decreasing"),"38":dict(start=0,end=4)})))
    capture=tmp/"paired.zip";score=tmp/"score.json"
    subprocess.run([sys.executable,str(research/"capture_pair.py"),"measure",str(data),str(meta),str(capture)],check=True)
    subprocess.run([sys.executable,str(research/"score_profile.py"),"compare",str(capture),str(predicted),str(score)],check=True)
    stats=json.loads(score.read_text())["summary"]
    assert stats["point_rmse_um"]<1e-8 and stats["window_mae_outside_um"]<1e-8
    assert stats["counts"]["point"]==2*(w-6) and stats["counts"]["window"]==w-6
    return stats


def run(tmp):
    from series import coupons
    from curvature import curvatures
    source = ROOT/"evidence/graph-faces/scanned-pull.json"
    doc = json.loads(source.read_text())
    with engine.Engine(doc) as brush:
        for action in doc["actions"]:
            brush.apply(action)
        before = brush.stats(),brush.pixels(),brush.surface("amount")
        height = coupons.plane(brush,"ground_um")/40 + coupons.plane(brush,"amount")
        k = curvatures(np.pad(height*.2,3,mode="edge"),1.)[1][3:-3,3:-3]/.2
        p = coupons.plane(brush,"ridge_pressure")
        error = float(abs(p-k).max())
        assert error < 3e-5
        assert np.array_equal(p[8:19,3:12],np.asarray(brush.surface("ridge_pressure",(3,8,9,11))).reshape(11,9))
        assert before == (brush.stats(),brush.pixels(),brush.surface("amount"))
    direct, cropped, png = tmp/"direct.zip", tmp/"crop.zip", tmp/"direct.png"
    cli("measure",source,direct)
    cli("measure",source,cropped,"--crop",3,8,9,11)
    cli("render",source,png)
    with zipfile.ZipFile(direct) as a, zipfile.ZipFile(cropped) as b:
        planes = [name for name in a.namelist() if name.endswith(".npy")]
        for name in planes:
            read = lambda z: np.load(io.BytesIO(z.read(name)),allow_pickle=False)
            assert np.array_equal(read(a)[8:19,3:12],read(b))
        assert a.read("appearance.png")==png.read_bytes()
        assert "ridge_pressure.npy" in planes
    db, fork = tmp/"journal.sqlite", tmp/"fork.sqlite"
    cli("serve",db,"--study",source)
    response = cli("serve",db,messages=[dict(op="measure")])
    assert Path(response[-1]["measurement"]).read_bytes()==direct.read_bytes()
    cli("fork",db,len(doc["actions"])-1,fork)
    cli("serve",fork,messages=[dict(doc["actions"][-1],id="same-pull")])
    exported = tmp/"exported.json"
    cli("export",fork,exported)
    fork_bundle = tmp/"fork.zip"
    cli("measure",exported,fork_bundle)
    assert fork_bundle.read_bytes()==direct.read_bytes()
    malformed = tmp/"invalid.json"
    original = direct.read_bytes()
    tests = [dict(curvature="other"),dict(step_control="other"),dict(depth_to_length=None),
             dict(depth_to_length=.1),dict(timestep_fraction=0),dict(timestep_fraction=1.1),
             dict(curvature="small_slope",depth_to_length=.2)]
    for changed in tests:
        bad=deepcopy(doc)
        bad["leveling"].update(changed)
        malformed.write_text(json.dumps(bad))
        cli("measure",malformed,direct,accepted=False)
        assert direct.read_bytes()==original
    automatic = deepcopy(doc)
    del automatic["leveling"]["depth_to_length"]
    assert engine.config_of(automatic) == engine.config_of(doc)
    del automatic["canvas"]["ground_map"]
    malformed.write_text(json.dumps(automatic))
    cli("measure",malformed,direct,accepted=False)
    assert direct.read_bytes()==original
    automatic["leveling"]["depth_to_length"] = .2
    with engine.Engine(automatic) as plain:
        assert len(plain.surface("ridge_pressure"))==plain.width*plain.height
    scan=check_scan_pipeline(tmp,source,direct)
    return dict(kernel=engine.NATIVE_ID,engine=engine.ENGINE_ID,bundle_sha256=hashlib.sha256(original).hexdigest(),
        independent_pressure_max_abs=error,read_only=True,cropped_planes=planes,fork_restart_bytes_equal=True,
        invalid_inputs_preserving_output=len(tests)+1,ground_derives_physical_slope=True,unmapped_explicit_ratio=True,
        native_to_synthetic_scanner=scan)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--legacy",type=int,choices=(1,2,4))
    legacy=parser.parse_args().legacy
    if legacy:
        sys.path.insert(1,str(ROOT.parent/"flat-oil-ground/bench"))
        import unmapped
        unmapped.run(ROOT/"evidence",legacy)
    else:
        with tempfile.TemporaryDirectory() as folder:
            result=run(Path(folder))
        (ROOT/"evidence/journal-controls.json").write_text(json.dumps(result,indent=2)+"\n")
