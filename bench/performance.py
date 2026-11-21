"""Time actual public render, journal creation, branch and replay in isolated processes."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import resource
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"engine"))
from engine import ENGINE_ID,NATIVE_ID
import paint


def phase(name,folder):
    document=json.loads((folder/"study.json").read_bytes())
    db=folder/"session.sqlite"
    fork=folder/"revision.sqlite"
    end=len(document["actions"])
    before=end-2
    start=time.perf_counter()
    result={}
    if name=="render":
        image=folder/"render.png"
        receipt=paint.render(document,image)
        result["pixel_file_sha256"]=receipt["image_sha256"]
    elif name=="journal":
        paint.new_session(db,document)
        result["journal_bytes"]=db.stat().st_size
    elif name=="fork":
        paint.fork(db,before,fork)
        result["copied_revisions"]=before
    else:
        session=paint.Session(fork)
        try:
            session.sync()
            for action in document["actions"][before:]:
                session.handle(dict(action,id="benchmark-"+str(session.revision+1),if_revision=session.revision))
            observed=session.handle({"op":"observe"})
            digest=hashlib.sha256(Path(observed["image"]).read_bytes()).hexdigest()
            result=dict(revision=session.revision,pixel_file_sha256=digest)
        finally:
            session.close()
    elapsed=time.perf_counter()-start
    rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return dict(seconds=elapsed,peak_rss_mib=rss/(1024**2 if platform.system()=="Darwin" else 1024),**result)


def resized(doc,divisor):
    if divisor==1:
        return doc
    c=doc["canvas"]
    for k in ("width","height"):
        c[k]//=divisor
    doc["brushes"]={k:x/divisor for k,x in doc["brushes"].items()}
    for a in doc["actions"]:
        for p in a.get("points",()):
            p[1]/=divisor
            p[2]/=divisor
    return doc


def benchmark():
    sample=Path(__file__).with_name("fixtures")/"session-sample.json"
    rows=[]
    for divisor in (2,1):
        doc=resized(json.loads(sample.read_bytes()),divisor)
        with tempfile.TemporaryDirectory() as scratch:
            folder=Path(scratch)
            (folder/"study.json").write_text(json.dumps(doc))
            stages={}
            for name in ("render","journal","fork","replay"):
                sub=subprocess.run([sys.executable,__file__,"--phase",name,str(folder)],stdout=subprocess.PIPE,text=True,check=True)
                stages[name]=json.loads(sub.stdout)
            assert stages["render"]["pixel_file_sha256"]==stages["replay"]["pixel_file_sha256"]
        rows.append(dict(width=doc["canvas"]["width"],height=doc["canvas"]["height"],actions=len(doc["actions"]),
                         strokes=sum(a["op"]=="stroke" for a in doc["actions"]),stages=stages))
    return dict(kernel=NATIVE_ID,engine=ENGINE_ID,platform=platform.platform(),python=sys.version.split()[0],
                input_sha256=hashlib.sha256(sample.read_bytes()).hexdigest(),runs=rows,
                conditions="One fresh process per timed phase, compiled kernel already present. Fork copies all but the final two actions. Replay reconstructs the branch and submits those actions through the real journal, including previews. Peak RSS covers Python and the kernel. These sessions use wet contact and buried layers, without idle ridge leveling.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--phase",choices=("render","journal","fork","replay"))
    p.add_argument("path",type=Path)
    args=p.parse_args()
    if args.phase:
        print(json.dumps(phase(args.phase,args.path)))
    else:
        args.path.write_text(json.dumps(benchmark(),indent=2)+"\n")
