"""Reenact identical wrist instructions, loads and postures under matched lamps."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import resource
import time

from bristle_paint import Impasto
from bristle_paint.impasto import _FORMAT, _LEGACY, _V2
from .easel import LIGHT, RAKE, BACK


def unpack(path):
    if path.suffix==".gz":
        return json.loads(gzip.decompress(path.read_bytes()))
    return json.loads(path.read_bytes())


def replay(source,mode,out,size=None,common=False,*,scale=None,prior=None,details=False):
    src=unpack(source)
    old=src["format"] if src["format"] in (_LEGACY,_V2) else _V2
    if prior is not None:
        old=f"bristle-impasto-v{prior}"
    if scale is not None:
        src["setup"]["scale"]=scale
    v=_FORMAT if mode=="new" else old
    # A motion that did not yet exist cannot be translated by recolouring
    # a stroke. Only compare the common vocabulary, dropping the same
    # gestures from BOTH reenactments. This switch must be explicit.
    unique={"skim","lay","comb","press","fold"} if old in (_LEGACY,_V2) else set()
    removed=[i for i,a in enumerate(src["actions"]) if a["op"] in unique]
    if removed and not common:
        raise ValueError(f"{source}: {len(removed)} new-only actions. Use --common for the paired ablation.")
    actions=[a for a in src["actions"] if a["op"] not in unique]
    key=hashlib.sha256(json.dumps([src["setup"],actions],sort_keys=True).encode()).hexdigest()
    out=out/source.stem.removesuffix(".json")/mode
    out.mkdir(exist_ok=True,parents=True)
    start=time.perf_counter()
    print("start",source,mode, v,len(actions),key,flush=True)
    with Impasto.replay(dict(src,format=v,actions=[])) as p:
        for i in range(0,len(actions),128):
            p._play(actions[i:i+128])
            if i%512==0 or i+128>=len(actions):
                print(p.revision,round(time.perf_counter()-start,3),
                      resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024,flush=True)
        duration=time.perf_counter()-start
        ledger=p.stats()
        ledger.pop("brushes",None)
        assert abs(ledger["balance_error"])<max(.00005,.00003*ledger["supplied"])
        fields={}
        for name in ("free_surface_um","wet_um","dry_um"):
            fields[name]=hashlib.sha256(p.surface(name)).hexdigest()
        with p.plate() as plate:
            for lighting,options in (("room",LIGHT),("left",RAKE),("right",BACK)):
                display={} if size is None else dict(size=(size,round(size*p.height/p.width)),aa=2)
                plate.render(out/(lighting+".png"),**options,**display)
                if details:
                    # A grid fixed before viewing. Sample every quarter, including quiet ones.
                    for iy in range(2):
                        for ix in range(2):
                            w,h=p.width//5,p.height//5
                            box=((1+2*ix)*p.width//4-w//2,(1+2*iy)*p.height//4-h//2,w,h)
                            plate.render(out/f"{lighting}-{ix}{iy}.png",crop=box,**options)
        data=dict(source=source.name,version=v,removed=removed,actions=len(actions),journal_key=key,
                  material=fields,ledger=ledger,pitch=p.pitch_um,paint_seconds=duration,
                  total_seconds=time.perf_counter()-start,peak_process_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024)
    (out/"reading.json").write_text(json.dumps(data,indent=2)+"\n")
    print(out,round(duration,2),"s",round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,2),"MiB",flush=True)
    return data


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("journal",type=Path,nargs="+")
    cli.add_argument("--mode",choices=("old","new","both"),default="both")
    cli.add_argument("--out",type=Path,default=Path("work/voice/comparisons"))
    cli.add_argument("--size",type=int)
    cli.add_argument("--common",action="store_true")
    cli.add_argument("--prior",type=int,choices=(1,2,3))
    cli.add_argument("--scale",type=int)
    cli.add_argument("--details",action="store_true")
    a=cli.parse_args()
    for path in a.journal:
        readings=[replay(path,mode,a.out,a.size,a.common,scale=a.scale,prior=a.prior,details=a.details)
                  for mode in (("old","new") if a.mode=="both" else [a.mode])]
        assert len({d["journal_key"] for d in readings})==1


if __name__=="__main__":
    main()
