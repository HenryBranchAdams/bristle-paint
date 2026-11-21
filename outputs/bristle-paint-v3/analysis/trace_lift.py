"""Read real hair-tip positions during the saved crossing with a temporary instrumented kernel."""
import argparse
import ctypes as ct
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

SHIM = r'''
#include "bristle.cpp"
extern "C" void read_contacts(Engine *e, int brush, float *dst) {
    for (const Hair &a : e->brushes[brush].hairs) {
        *dst++ = a.x;
        *dst++ = a.y;
        *dst++ = a.down ? 1.f : 0.f;
    }
}
'''
TIMES = (846, 945, 1020, 1110, 1150, 1185)


def percentile(values, fraction):
    ordered = sorted(values)
    index = fraction * (len(ordered)-1)
    low = int(index)
    return ordered[low] + (ordered[math.ceil(index)]-ordered[low]) * (index-low)


def record(root, tag):
    spec = importlib.util.spec_from_file_location("sampled_paint_engine", root/"engine.py")
    engine = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(engine)
    document = json.loads((root/"studies/wet-crossing-canvas.json").read_text())
    action = document["actions"][-1]
    with tempfile.TemporaryDirectory() as temp:
        directory = Path(temp)
        source = directory/"read_contacts.cpp"
        source.write_text(SHIM)
        (directory/"bin").mkdir()
        output = directory/"bin"/engine.native_name()
        compiler = os.environ.get("CXX") or shutil.which("c++")
        mode = "-dynamiclib" if sys.platform=="darwin" else "-shared"
        subprocess.run([compiler,"-O3","-std=c++17","-fno-fast-math","-ffp-contract=off","-fPIC",mode,
                        "-I",str(root/"src"),str(source),"-o",str(output)],check=True)
        engine.ROOT = directory
        with engine.Engine(document) as brush:
            for command in document["actions"][:-1]:
                brush.apply(command)
            key = brush.brushes["flat"]
            size = brush.stats()["brushes"]["flat"]["hairs"]
            data = (ct.c_float * (3*size))()
            read = brush.lib.read_contacts
            read.argtypes = [ct.c_void_p,ct.c_int,ct.POINTER(ct.c_float)]
            read.restype = None
            best = {}

            def observe(ms):
                candidates = [goal for goal in TIMES if abs(goal-ms)<8 and
                              (goal not in best or abs(goal-ms)<abs(goal-best[goal][0]))]
                if not candidates:
                    return
                read(brush.handle,key,data)
                points = [[i,round(data[3*i],5),round(data[3*i+1],5)]
                          for i in range(size) if data[3*i+2]>.5]
                for goal in candidates:
                    best[goal] = (ms,points)

            brush.apply(action, observer=observe, interval_ms=.1)
            digest = hashlib.sha256(engine.png(brush.pixels())).hexdigest()
    records = []
    for goal in TIMES:
        ms,points = best[goal]
        first, last = next((a,b) for a,b in zip(action["points"],action["points"][1:]) if a[0] <= ms+1e-7 and ms <= b[0]+1e-7)
        dx,dy = last[1]-first[1],last[2]-first[2]
        length = math.hypot(dx,dy)
        projection = [(-dy*x+dx*y)/length for _,x,y in points]
        pressure = first[3] + (last[3]-first[3])*(ms-first[0])/(last[0]-first[0])
        width = percentile(projection,.9)-percentile(projection,.1) if projection else 0.
        records.append(dict(target_ms=goal,sample_ms=round(ms,4),pressure=round(pressure,5),
                            direction=[dx,dy],touching=len(points),central_80_width_px=round(width,4),
                            tip_id_x_y=points))
    return dict(renderer=tag,kernel=engine.NATIVE_ID,final_png_sha256=digest,records=records)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine",type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument("--label",default="candidate")
    parser.add_argument("--out",required=True,type=Path)
    args=parser.parse_args()
    result=record(args.engine.resolve(),args.label)
    args.out.write_text(json.dumps(result,separators=(",",":"))+"\n")
    for row in result["records"]:
        print(row["sample_ms"],row["pressure"],row["touching"],row["central_80_width_px"])
