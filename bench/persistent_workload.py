"""Time the public recommended oil journal, continued from two loads through wet crossings and prints."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import zipfile

import numpy as np

from PIL import Image

from wet_tile import ROOT,NATIVE_ID,save

OUT=ROOT/"outputs/paint-physics/evidence/handling-workload"


def shifted(action,dx=0,dy=0):
    return dict(action,points=[[t,x+dx,y+dy,*pose] for t,x,y,*pose in action["points"]])


def handling(d):
    blue,vertical,wipe,red,cross,print1,print2,long=d["actions"]
    # The right two receiver lanes are untouched after each donor pass until
    # their corresponding prints. The later returns deliberately revisit wet paint.
    return [blue,vertical,shifted(vertical,60),shifted(vertical,120),shifted(vertical,180),
            dict(op="wait",seconds=.4),wipe,red,cross,shifted(print1,60,-98),shifted(print2,0,80),
            shifted(cross,0,42),print1,print2,dict(op="wait",seconds=.8),long,
            shifted(cross,25,68),shifted(long,-135,-15)]


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def measured(args,requests,folder):
    # A separate child per CLI phase gives a per-process high-water mark.
    # Files avoid pipe backpressure with long sequences and verbose ledgers.
    with (folder/"input").open("w+") as inp,(folder/"out").open("w+") as out,(folder/"err").open("w+") as err:
        for msg in requests: inp.write(json.dumps(msg)+"\n")
        inp.seek(0)
        start=time.perf_counter()
        with subprocess.Popen([sys.executable,str(ROOT/"paint.py"),*map(str,args)],stdin=inp,stdout=out,stderr=err) as proc:
            _,status,usage=os.wait4(proc.pid,0)
            proc.returncode=os.waitstatus_to_exitcode(status)
        wall=time.perf_counter()-start
        if proc.returncode:
            err.seek(0)
            raise RuntimeError(err.read())
        out.seek(0)
        responses=[json.loads(line) for line in out]
    for r in responses:
        if r.get("ok") is False: raise ValueError(r)
    return responses,dict(wall_s=wall,user_s=usage.ru_utime,system_s=usage.ru_stime,
                          peak_rss_mib=usage.ru_maxrss/(1024**2 if sys.platform=="darwin" else 1024))


def execute(folder,starter,actions):
    db=folder/"painting.sqlite";branch=folder/"fork.sqlite";export=folder/"painting.json"
    quit_req={"op":"quit"}
    requests=[]; op_index={}; stroke_rows=[]
    for i,a in enumerate(actions,1):
        msg=dict(a,id=f"act-{i}",if_revision=i-1)
        if a["op"]=="stroke": msg.update(view_divisor=4)
        op_index[i]=len(requests)+1
        requests.append(msg)
        if i in (5,9,14):
            requests.append({"op":"inventory","brush":"flat"})
        if i in (11,17):
            requests.append({"op":"observe","crop":[70,62,96,72]})
    requests.extend([{"op":"measure"},{"op":"observe"},quit_req])
    rows,live=measured(["serve",db,"--oil"],requests,folder)
    assert rows[0]["revision"]==0
    previous=None
    for i,a in enumerate(actions,1):
        r=rows[op_index[i]]
        assert r["revision"]==i
        if a["op"]=="stroke":
            with Image.open(r["image"]) as im: assert im.size==(150,75)
            tag=r["tracer"]
            stroke_rows.append(dict(revision=i,deposited=r["last_stroke"]["deposited"],
               picked_up=r["last_stroke"]["picked_up"],donor_picked=tag["last_picked_up"],
               donor_delivered=tag["last_deposited"],remaining=r["brushes"]["flat"]["load"],
               balance=r["balance_error"]))
        previous=r
    observed=rows[-2]
    assert abs(observed["balance_error"])<.001
    with zipfile.ZipFile(rows[-3]["measurement"]) as archive:
        native_area=1/starter["canvas"]["pixels_per_unit"]**2
        def total(field):
            with archive.open(field+".npy") as raw:
                return np.load(raw,allow_pickle=False).sum(dtype=float)*native_area
        donor_canvas=float(total("tracer"))
        paint_canvas=float(total("amount"))
    tag=observed["tracer"]
    donor_error=tag["supplied"]-tag["wiped"]-sum(tag["on_brushes"].values())-donor_canvas
    assert abs(donor_error)<.001 and abs(paint_canvas-observed["on_paper"])<.001
    for i in (11,17):
        with Image.open(rows[op_index[i]+1]["image"]) as im:
            assert im.size==(96,72)
    assert any(abs(s["picked_up"])>.1 for s in stroke_rows if s["revision"]>=9)
    for rev in (10,11):
        item=next(s for s in stroke_rows if s["revision"]==rev)
        assert item["donor_delivered"]>0 and item["donor_picked"]==0,item
    reopened,reopen=measured(["serve",db],[{"op":"observe"},quit_req],folder)
    assert reopened[1]==observed and reopened[0]["revision_id"]==previous["revision_id"]
    _,export_time=measured(["export",db,export],[],folder)
    exported=json.loads(export.read_text())
    from engine import config_of
    assert config_of(exported)==config_of(starter) and exported["actions"]==actions
    flat=folder/"from-export.png"
    rendered,replay=measured(["render",export,flat],[],folder)
    assert digest(observed["image"])==digest(flat)==rendered[0]["image_sha256"]
    with Image.open(flat) as im: assert im.size==(600,300)
    _,fork=measured(["fork",db,9,branch],[],folder)
    r,fork_next=measured(["serve",branch],[dict(actions[9],id="print",if_revision=9,view_divisor=4),quit_req],folder)
    assert r[1]["revision_id"]==rows[op_index[10]]["revision_id"]
    assert digest(r[1]["image"])==digest(rows[op_index[10]]["image"])
    return dict(live=live,reopen_and_observe=reopen,export_journal=export_time,
        full_render_from_export=replay,fork_through_crossing=fork,reopen_fork_and_print=fork_next,
        revision=previous["revision_id"],image_sha256=digest(flat),fork_print_revision=r[1]["revision_id"],
        journal_bytes=db.stat().st_size,strokes=stroke_rows,donor_on_canvas=donor_canvas,donor_error=donor_error,
        reservoir_checks={i:rows[op_index[i]+1]["stores"] for i in (5,9,14)},ledger={k:observed[k] for k in ("supplied","on_paper","wiped","brushes","tracer","balance_error","time_seconds")}),flat


def main(repeats):
    starter=json.loads((ROOT/"studies/artist-flat.json").read_text())
    actions=handling(starter)
    OUT.mkdir(parents=True,exist_ok=True)
    runs=[]
    for i in range(repeats):
        with TemporaryDirectory() as tmp:
            result,flat=execute(Path(tmp),starter,actions)
            if i==0:shutil.copyfile(flat,OUT/"Final.png")
            runs.append(result)
    assert len({r["revision"] for r in runs})==len({r["image_sha256"] for r in runs})==1
    save(OUT/"handling.json",dict(starter,actions=actions))
    with TemporaryDirectory() as tmp:
        builds,_=measured(["build"],[],Path(tmp))
    build=builds[0]["id"]
    save(OUT/"timings.json",dict(kernel=NATIVE_ID,build=build,platform=platform.platform(),processor=platform.machine(),
        python=platform.python_version(),grid_wh=[600,300],cell_um=50,stroke_previews_wh=[150,75],
        preview_divisor=4,charges=2,wait_seconds=[.4,.8],actions=len(actions),runs=runs))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats",type=int,default=1)
    args=parser.parse_args()
    if args.repeats<1: parser.error("positive repeat count required")
    main(args.repeats)
