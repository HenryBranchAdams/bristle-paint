"""Test analytic half-contact, rectangular source cells, registered height, defaults and replay."""
import ctypes as ct
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

import numpy as np
from replays import EVIDENCE, GROUND, PREVIOUS, ROOT, coupons, engine, save, settings


def source_fixture(tmp):
    libpath=tmp/engine.native_name()
    subprocess.run([os.environ.get("CXX","c++"),"-std=c++17","-O3","-fno-fast-math","-ffp-contract=off",
                    "-fPIC","-dynamiclib" if sys.platform=="darwin" else "-shared",
                    str(ROOT/"bench/contact_control.cpp"),"-o",str(libpath)],check=True)
    probe=ct.CDLL(str(libpath)).sample_contact
    fptr=ct.POINTER(ct.c_float)
    dptr=ct.POINTER(ct.c_double)
    probe.argtypes=[fptr,*([ct.c_int]*4),*([ct.c_double]*3),ct.c_int,ct.c_int,*([ct.c_double]*5),ct.c_int,dptr]
    probe.restype=ct.c_int
    rng=np.random.default_rng(20261120)
    datum=4000.
    rows=[]
    for case in ("half","rectangular","mixed_pitch","clamped_edge","saturated","open_gap"):
        nx,ny,w,h=(4,4,1,1) if case=="half" else ((11,2,5,3) if case=="mixed_pitch" else (13,9,4,5))
        z=rng.integers(-140,151,(ny,nx)).astype("<f4")
        col,row=(0,0) if case in ("half","clamped_edge") else (2,1)
        if case=="half":
            z[:,:2]=100; z[:,2:]=-100
        z+=datum
        x,y=(col+.5,row+.5) if case=="half" else (col+.35,row+.68)
        if case=="clamped_edge": x=-.06; y=.30
        zero={"saturated":-300.,"open_gap":200.}.get(case,-30.)
        span=60.;ra,rb=(.46,.46) if case=="half" else (.82,.34)
        angle=.53
        # Midpoint integration, with no native ellipse or source-overlap routine.
        # Compute inside each source rectangle separately to avoid aliasing the step edges.
        for power in (1,2):
            sums=np.zeros(4)
            for v in range(ny):
                y0=max(row,v*h/ny);y1=min(row+1,(v+1)*h/ny)
                if y0>=y1: continue
                yy=(y0+(np.arange(300)+.5)/300*(y1-y0))[:,None]-y
                for u in range(nx):
                    x0=max(col,u*w/nx);x1=min(col+1,(u+1)*w/nx)
                    if x0>=x1: continue
                    xx=(x0+(np.arange(300)+.5)/300*(x1-x0))[None,:]-x
                    along=xx*np.cos(angle)+yy*np.sin(angle)
                    across=yy*np.cos(angle)-xx*np.sin(angle)
                    disk=np.maximum(0,1-(along/ra)**2-(across/rb)**2)**power
                    tent=np.maximum(0,1-abs(xx))*np.maximum(0,1-abs(yy))
                    area=(x1-x0)*(y1-y0)
                    gate=np.clip((float(z[v,u])-datum-zero)/span,0,1)
                    sums+=area*np.array([disk.mean(),disk.mean()*gate,tent.mean(),tent.mean()*gate])
            out=np.zeros(5)
            assert probe(z.ctypes.data_as(fptr),nx,ny,w,h,datum,x,y,col,row,ra,rb,angle,zero,span,power,
                         out.ctypes.data_as(dptr))
            uv=[np.clip(s*n/m-.5,0,n-1) for s,n,m in ((x,nx,w),(y,ny,h))]
            u,v=uv;i,j=int(u),int(v);fx,fy=u-i,v-j
            val=sum(float(z[min(ny-1,j+dj),min(nx-1,i+di)])*(fx if di else 1-fx)*(fy if dj else 1-fy)
                    for dj in (0,1) for di in (0,1))-datum
            expected=np.array([sums[1]/sums[0],sums[3]/sums[2],val+10,val+30])
            errors=abs(out[:4]-expected)
            assert max(errors[:2])<3e-5 and max(errors[2:])<7e-5,(case,out,expected)
            if case=="half": assert out[0]==out[1]==.5 and out[4]==0
            rows.append(dict(case=case,power=power,weighted_support=float(out[0]),tent_support=float(out[1]),
                             max_support_error=float(max(errors[:2])),max_height_error_um=float(max(errors[2:]))))
    return rows


def cli(root,*args,messages=(),success=True):
    p=subprocess.run([sys.executable,str(root/"agent/paint.py"),*map(str,args)],capture_output=True,text=True,
        input="".join(json.dumps(m)+"\n" for m in messages))
    if (p.returncode==0)!=success: raise RuntimeError(p.stderr)
    return [json.loads(x) for x in p.stdout.splitlines()] if success else p.stderr


def fields(path):
    with zipfile.ZipFile(path) as z:
        return {k:hashlib.sha256(z.read(k)).hexdigest() for k in z.namelist() if k!="metadata.json"}


def public(tmp):
    with np.load(GROUND/"evidence/cotton-grounds.npz") as source:
        z=source["plain_relief_um"]
    coupons.SETTINGS=settings("graph","faces")
    def measure(root,doc,tag):
        fn=tmp/(tag+".json");fn.write_text(json.dumps(doc))
        out=tmp/(tag+".zip");cli(root,"measure",fn,out)
        return fields(out),out,fn
    results={}
    for name,scale in (("equal_pitch",4),("finer_source",1)):
        doc=coupons.document(z,"plain",scale,[coupons.load(.14),coupons.pull()])
        doc["footprint"]="cell_integral"
        old,_,_=measure(PREVIOUS,doc,name+"-before")
        new,_,_=measure(ROOT,doc,name+"-default")
        assert old==new
        doc["canvas"]["ground_map"]["contact_sampling"]="source_area"
        opted,archive,study=measure(ROOT,doc,name+"-source")
        assert (old==opted)==(name=="equal_pitch")
        results[name]=dict(default_matches_predecessor=(old==new),changed_planes=[k for k in old if old[k]!=opted[k]])
        if name=="finer_source":
            db=tmp/"direct.sqlite";fork=tmp/"fork.sqlite"
            cli(ROOT,"serve",db,"--study",study)
            def replay(db):
                measurement=cli(ROOT,"serve",db,messages=[dict(op="measure")])[-1]
                assert Path(measurement["measurement"]).read_bytes()==archive.read_bytes()
            replay(db)
            cli(ROOT,"fork",db,len(doc["actions"])-1,fork)
            cli(ROOT,"serve",fork,messages=[dict(doc["actions"][-1],id="same-pull")])
            replay(fork)
            doc["canvas"]["ground_map"]["contact_sampling"]="unknown"
            study.write_text(json.dumps(doc))
            assert "contact_sampling" in cli(ROOT,"measure",study,tmp/"bad.zip",success=False)
    return dict(examples=results,journal_restart_and_fork_match_direct=True,invalid_mode_rejected=True)


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as folder:
        tmp=Path(folder)
        report=dict(kernel=engine.NATIVE_ID,manufactured_contact=source_fixture(tmp),public=public(tmp))
        save(EVIDENCE/"controls.json",report)
