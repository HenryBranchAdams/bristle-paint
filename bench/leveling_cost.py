"""Profile the exact resting solver during painting, including its inactive geometry."""
import argparse
from contextlib import contextmanager
import ctypes as ct
import hashlib
import json
from pathlib import Path
import platform
import tempfile
import time
from unittest.mock import patch

import numpy as np
from PIL import Image
from wet_tile import Engine, ROOT, save
import engine

OUT=ROOT/"outputs/paint-physics/evidence/leveling-cost"
BASELINE="ca2035f484c1367195f05d70ab7674dc7d2aaced"
FIELDS=("prepare_s","faces_s","limit_s","transport_s","prepare_box_cells","transport_box_cells","flowing_cells","steps")


@contextmanager
def profile(header):
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder)
        src=root/"bristle.cpp"
        abi='extern "C" void profile_ridge(Engine *e,double *out){std::copy_n(e->ridge.cost,8,out);}'
        src.write_text('#include <chrono>\n'+engine.SOURCE.read_text()+'\n'+abi)
        for h in engine.SOURCE.parent.glob("*.hpp"):
            if h.name!="ridge.hpp":(root/h.name).symlink_to(h)
        edits=[
            ('    int w = 0, h = 0,','    double cost[8]{};\n    static double wall(){return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();}\n    int w = 0, h = 0,'),
            ('            double peak = prepare(canvas, lifetime);','            double t0=wall();\n            double peak = prepare(canvas, lifetime);\n            double t1=wall(); cost[0]+=t1-t0;cost[4]+=double(x1-x0+1)*(y1-y0+1);'),
            ('            if (peak == 0 || !faces())','            bool flowing=peak>0 && faces();\n            double t2=wall();cost[1]+=t2-t1;\n            if (!flowing)'),
            ('            transport(canvas, dt, lifetime);','            double t3=wall();cost[2]+=t3-t2;\n            transport(canvas, dt, lifetime);\n            cost[3]+=wall()-t3;cost[5]+=double(x1-x0+1)*(y1-y0+1);cost[7]++;'),
            ('                moved += outgoing * dx * dx;', '                cost[6]++;\n                moved += outgoing * dx * dx;')]
        for old,new in edits:
            assert header.count(old)==1,old
            header=header.replace(old,new)
        (root/'ridge.hpp').write_text(header)
        with patch.object(engine,'SOURCE',src),patch.object(engine,'ROOT',root),patch.object(engine,'_BINDING',None):
            engine.compile_native(root/"bin"/engine.native_name())
            lib=engine.binding()
            lib.profile_ridge.argtypes=[ct.c_void_p,np.ctypeslib.ndpointer(np.float64,flags="C_CONTIGUOUS")]
            lib.profile_ridge.restype=None
            yield lib


def passage():
    doc=json.loads((ROOT/"studies/artist-flat.json").read_text())
    src=json.loads((ROOT/"bench/fixtures/squall-turning-lip.json").read_text())
    doc["actions"]=src["actions"]
    # Preserve all six path coordinates, pressures, lean, colors and load ranges.
    dx,dy=src["offset_px"]
    for a in doc["actions"]:
        for p in a.get("points",[]):
            p[1]+=dx;p[2]+=dy
    doc["brushes"]=src["brushes"]
    return doc


def fixture(name):
    doc=json.loads((ROOT/"studies/artist-flat.json").read_text())
    # Equal-width and equal-dose pulls, spatially separated on a level support.
    import base64
    g=doc["canvas"]["ground_map"]
    g["height_um_f32le"]=base64.b64encode(bytes(4*g["width"]*g["height"])).decode()
    g["sample_id"]="zero relief"
    load=dict(doc["actions"][0],amount=.7)
    actions=[]
    for dx,dy in ((0,0),(0,65),(300,130)) if name=="separated" else ((0,0),(0,65),(0,130)):
        actions.extend([load,dict(op="stroke",brush=load["brush"],points=[[0,45+dx,60+dy,.3,90],[40,60+dx,60+dy,.68,90],[260,160+dx,60+dy,.68,90],[290,180+dx,60+dy,0,90]])])
    doc["actions"]=actions
    return doc


def snapshot(b):
    return {k:hashlib.sha256(b.surface(k)).hexdigest() for k in
            ("amount","mobile","bound","tracer","mobile_tracer","free_surface_um")}


def dense():
    doc=json.loads((ROOT/"studies/artist-flat.json").read_text())
    load=dict(doc["actions"][0],amount=.9)
    doc["actions"]=[load]
    # Work the same wet patch broadside, edge-on, then turn across it without a reload.
    for y,angle,turn in ((95,90,90),(100,0,0),(106,0,90)):
        doc["actions"].append(dict(op="stroke",brush=load["brush"],points=[
            [0,45,y,.35,angle],[45,64,y,.8,angle],[300,190,y,.8,turn],[360,215,y,0,turn]]))
    return doc


def run(label,header,dense_only=False):
    rows=[]
    with profile(header) as lib:
        for name in (("dense",) if dense_only else ("compact","separated","squall")):
            for active in (False,True):
                doc=dense() if dense_only else passage() if name=="squall" else fixture(name)
                if not active:doc.pop("leveling")
                with Engine(doc) as brush:
                    before=np.zeros(8)
                    actions=doc["actions"]
                    for phase,seq in (("painting",actions),("short wait",[dict(op="wait",seconds=.25)]),
                                      ("longer wait",[dict(op="wait",seconds=60 if dense_only else 2)])):
                        mark=time.perf_counter()
                        for a in seq:brush.apply(a)
                        elapsed=time.perf_counter()-mark
                        after=np.zeros(8);lib.profile_ridge(brush.handle,after)
                        stats=brush.stats()
                        assert abs(stats["balance_error"])<.001
                        image=brush.pixels()
                        rows.append(dict(scene=name,resting=active,phase=phase,elapsed_s=elapsed,
                            parts=dict(zip(FIELDS,(after-before).tolist())),field_digests=snapshot(brush),
                            material_stats=stats,rgb_sha256=hashlib.sha256(image[2]).hexdigest()))
                        if phase=="painting" and name=="squall":
                            im=Image.frombytes("RGB",image[:2],image[2]).crop((84,75,175,224))
                            OUT.mkdir(parents=True,exist_ok=True)
                            im.save(OUT/f"Passage-{'resting' if active else 'fast'}.png")
                        before=after
                print(label,name,active,flush=True)
    if label=="after":
        receipt=OUT/("before-dense.json" if dense_only else "before.json")
        earlier=json.loads(receipt.read_text())["rows"]
        assert len(earlier)==len(rows)
        for old,new in zip(earlier,rows):
            for key in ("scene","resting","phase","field_digests","material_stats","rgb_sha256"):
                assert old[key]==new[key], (name,new["phase"],key)
    save(OUT/f"{label}{'-dense' if dense_only else ''}.json",dict(platform=platform.platform(),header_sha256=hashlib.sha256(header.encode()).hexdigest(),rows=rows))


def authoring_times(repetitions):
    """Time the shipping kernel, without phase timers, exports or observations."""
    from statistics import median
    rows=[]
    for scene in ("squall","dense"):
        for flow in (True,False):
            doc=passage() if scene=="squall" else dense()
            if not flow:
                doc.pop("leveling")
            samples=[]
            for repeat in range(repetitions):
                with Engine(doc) as brush:
                    start=time.perf_counter()
                    for action in doc["actions"]:
                        brush.apply(action)
                    painted=time.perf_counter()
                    brush.apply(dict(op="wait",seconds=.25))
                    start_wait=time.perf_counter()
                    brush.apply(dict(op="wait",seconds=2 if scene=="squall" else 60))
                    end=time.perf_counter()
                    samples.append(dict(paint_s=painted-start,wait_s=end-start_wait))
            rows.append(dict(scene=scene,resting=flow,samples=samples,
                             median_paint_s=median(s["paint_s"] for s in samples),
                             median_wait_s=median(s["wait_s"] for s in samples)))
    save(OUT/"authoring.json",dict(platform=platform.platform(),kernel=engine.NATIVE_ID,rows=rows))


if __name__=="__main__":
    import subprocess
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label",choices=["before","after","authoring"])
    parser.add_argument("--dense",action="store_true")
    a=parser.parse_args()
    if a.label=="authoring":
        authoring_times(3)
        raise SystemExit
    header=(subprocess.check_output(["git","show",BASELINE+":engine/src/ridge.hpp"],cwd=ROOT).decode()
            if a.label=="before" else (engine.SOURCE.parent/"ridge.hpp").read_text())
    run(a.label,header,a.dense)
