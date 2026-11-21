"""Verify the native material through the normal CLI, journal, motion export and a feedback fork."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

from native_strokes import ROOT, SETTINGS
import verify


def digest(data):
    return hashlib.sha256(data).hexdigest()


def crossing_waits(tmp, out):
    study = ROOT / "agent/studies/ridge-crossing.json"
    doc = json.loads(study.read_text())
    split = tmp / "crossing-in-two-waits.json"
    waits = [dict(op="wait", seconds=s) for s in (10, 50)]
    split.write_text(json.dumps(dict(doc, actions=doc["actions"][:-1] + waits)))
    agent = ROOT / "agent"
    box = [46, 61, 131, 150]
    full = {}
    for name, path, revision in (("release", study, 4), ("60s", study, 5), ("split", split, 6)):
        bundle = tmp / f"full-{name}.zip"
        verify.cli(agent, "measure", path, bundle, "--at", revision)
        arrays, entries = verify.contents(bundle)
        full[name] = arrays
        if name == "split":
            continue
        cropped = out / f"crossing-{name}-material.zip"
        verify.cli(agent, "measure", path, cropped, "--at", revision, "--crop", *box)
        local, _ = verify.contents(cropped)
        x, y, w, h = box
        assert all(np.array_equal(local[k], v[y:y+h, x:x+w]) for k, v in arrays.items())
        assert json.loads(entries["metadata.json"])["leveling"] == SETTINGS
    initial, once, twice = (full[n] for n in ("release", "60s", "split"))
    for key in ("bound", "bound_tracer", "occupied", "tooth"):
        assert np.array_equal(initial[key], once[key]) and np.array_equal(once[key], twice[key])
    delta = once["amount"].astype(float) - twice["amount"]
    movement = once["amount"].astype(float) - initial["amount"]
    relative_volume = abs(once["amount"].sum(dtype=float) / twice["amount"].sum(dtype=float) - 1)
    assert relative_volume < 2e-6 and np.max(abs(delta)) < np.max(abs(movement))
    result = dict(crop_xywh=box, waits_seconds=[[60], [10, 50]], fixed_fields=["bound", "bound_tracer", "occupied", "tooth"],
                  max_cell_depth_difference=float(np.max(abs(delta))),
                  max_cell_change_during_single_wait=float(np.max(abs(movement))),
                  rms_depth_difference_on_occupied_cells=float(np.sqrt(np.mean(delta[once["occupied"]]**2))),
                  relative_canvas_volume_difference=float(relative_volume))
    (out / "crossing-waits.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")


def public_checks(tmp, out):
    agent=ROOT/"agent"
    cli=lambda *args, **kwargs: verify.cli(agent,*args,**kwargs)
    # These are the original and changed angle schedules from the earlier artist-feedback experiment.
    studies=ROOT.parents[1]/"work/overnight/feedback-v4"
    actions={k:json.loads((studies/(k+".json")).read_text()) for k in ("original","earlier")}
    original=actions["original"]
    doc=dict(original,leveling=SETTINGS,actions=[])
    blank=tmp/"blank.json"
    blank.write_text(json.dumps(doc))
    db=tmp/"parent.sqlite"
    load=dict(original["actions"][0],tracer=.7,id="charge")
    parent=cli("serve",db,"--study",blank,messages=[load])
    ground=np.array(Image.open(parent[0]["image"]),dtype=float)
    parent_id=parent[-1]["revision_id"]
    result=dict(shared_parent=parent_id,instruction="Turn onto the edge earlier.",artist_preference=None)
    reference_points=np.asarray(original["actions"][1]["points"])
    for name, study in actions.items():
        other=tmp/(name+".sqlite")
        cli("fork",db,1,other)
        stroke=study["actions"][1]
        points=np.asarray(stroke["points"])
        assert np.array_equal(points[:,:4],reference_points[:,:4])
        wait=dict(op="wait",seconds=8,id="rest")
        read=dict(op="measure")
        messages=[dict(stroke,id="turn",if_revision_id=parent_id),wait,read,wait,dict(op="observe")]
        events=cli("serve",other,messages=messages)
        assert all(row["ok"] for row in events) and events[-2]["repeated"]
        material=Path(events[3]["measurement"]).read_bytes()
        expected=Path(events[-1]["image"]).read_bytes()
        reopened=cli("serve",other,messages=[read])
        assert reopened[0]["revision_id"]==events[2]["revision_id"]
        assert Path(reopened[-1]["measurement"]).read_bytes()==material
        after=tmp/(name+"-restarted.json")
        cli("export",other,after)
        dump=tmp/(name+".zip")
        cli("measure",after,dump)
        assert dump.read_bytes()==material
        raw, entries=verify.contents(dump)
        assert entries["appearance.png"]==expected and np.all(raw["tracer"]<=raw["amount"]+1e-6)
        crop=[25,40,335,68]
        crop_path=tmp/(name+"-crop.zip")
        cli("measure",after,crop_path,"--crop",*crop)
        reduced,_=verify.contents(crop_path)
        x,y,w,h=crop
        assert all(np.array_equal(v[y:y+h,x:x+w],reduced[k]) for k,v in raw.items())
        motion=tmp/(name+"-motion")
        final=tmp/(name+"-observed.png")
        cli("render",after,final,"--motion",motion,"--fps",12)
        timeline=json.loads((motion/"timeline.json").read_text())
        wait_frames=[f for f in timeline if f["revision"]==3]
        assert len(wait_frames)>=2 and wait_frames[-1]["time_ms"]==8640
        assert final.read_bytes()==expected==(motion/wait_frames[-1]["file"]).read_bytes()
        assert (motion/wait_frames[0]["file"]).read_bytes()!=expected
        pic=np.array(Image.open(final),dtype=float)
        widths=(abs(pic-ground).max(2)>12).sum(0)
        body=float(np.median(widths[75:125]))
        half=next(int(x) for x in range(125,326) if widths[x:x+8].max()<body*.5)
        (out/(name+"-edge.png")).write_bytes(expected)
        result[name]=dict(half_width_x_px=half,body_width_px=body,measurement_sha256=digest(material),
                          preview_sha256=digest(expected),brush_after_charge=parent[1]["brushes"]["flat"]["load"],
                          wait_frame_times_ms=[f["time_ms"] for f in wait_frames],
                          fork_restart_export_crop_motion_exact=True)
    result["narrowing_earlier_by_px"]=result["original"]["half_width_x_px"]-result["earlier"]["half_width_x_px"]
    assert result["narrowing_earlier_by_px"]>0
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    out=p.parse_args().output
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as directory:
        tmp=Path(directory)
        enabled=public_checks(tmp,out)
        crossing_waits(tmp, out)
        verify.ROOT=ROOT
        compatible=verify.check(tmp,ROOT.parent/"pickup-film/agent")
        fixtures=ROOT.parent/"bristle-paint-v4"
        isolated=tmp/"v4-check"
        shutil.copytree(ROOT/"agent",isolated,ignore=shutil.ignore_patterns("studies","__pycache__","bin"))
        shutil.copytree(fixtures/"studies",isolated/"studies")
        shutil.copyfile(fixtures/"verify.py",isolated/"verify.py")
        subprocess.run([sys.executable,str(isolated/"verify.py"),"--report",str(out.resolve()/"legacy-regression.json")],
                       check=True,stdout=subprocess.DEVNULL)
    (out/"agent-replay.json").write_text(json.dumps(dict(leveling=enabled,legacy=compatible),
                                                  indent=2,allow_nan=False)+"\n")
