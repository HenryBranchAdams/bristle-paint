"""Fork the wet passage before reworking and compare both physical-coupon readouts."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from rework_trials import Engine, NATIVE_ID, OUT, ROOT, save, study
from engine import config_of


def cli(*args,requests=()):
    p=subprocess.run([sys.executable,str(ROOT/"paint.py"),*map(str,args)],
                     input="".join(json.dumps(r)+"\n" for r in requests),text=True,capture_output=True,check=True)
    return [json.loads(line) for line in p.stdout.splitlines()]


def fork_check(folder):
    shallow,labels=study(2,"shallow",True)
    deep,_=study(2,"deep",True)
    first=labels.index("rework underpaint")
    assert shallow["actions"][:first]==deep["actions"][:first]
    q={"op":"quit"}
    common=folder/"common.json"
    save(common,dict(deep,actions=deep["actions"][:first]))
    db=folder/"wet.sqlite"
    origin=cli("serve",db,"--study",common,requests=[q])[0]
    records={}
    for name,doc in (("shallow",shallow),("deep",deep)):
        branch=folder/(name+".sqlite")
        cli("fork",db,first,branch)
        edits=[dict(a,id=f"{name}-{idx}",if_revision=idx) for idx,a in enumerate(doc["actions"][first:],first)]
        replies=cli("serve",branch,requests=[*edits,edits[-1],{"op":"observe"},q])
        assert all(r["ok"] for r in replies) and replies[-3]["repeated"]
        end=replies[-2]
        exported=folder/(name+".json")
        cli("export",branch,exported)
        # A journal stores the validated configuration, including physical units
        # inherited from the ground map. Its editable gestures must be exact.
        assert json.loads(exported.read_bytes()) == dict(config_of(doc), actions=doc["actions"])
        reference=cli("render",exported,folder/(name+".png"))[0]
        assert hashlib.sha256(Path(end["image"]).read_bytes()).hexdigest()==reference["image_sha256"]
        records[name]=dict(revision_id=end["revision_id"],image_sha256=reference["image_sha256"])
    assert records["shallow"]!=records["deep"]
    return dict(parent_revision=first,parent_id=origin["revision_id"],branches=records)


def run():
    with tempfile.TemporaryDirectory() as t:
        forks=fork_check(Path(t))
    conditions=(("Earlier · deep pass","deep",False),("Shallow rework","shallow",True),
                ("Deep rework","deep",True),("Set undercoat","set",True))
    maps=[]
    for _,case,rework in conditions:
        doc,_=study(2,case,rework)
        with Engine(doc) as b:
            for a in doc["actions"]: b.apply(a)
            scale=b.charge["donor_density_mg_per_mm3"]*doc["canvas"]["ground_map"]["paint_unit_um"]
            maps.append([np.asarray(b.surface("tracer",[i*150,0,150,150])).reshape(150,150)*scale for i in (1,2)])
    pool=np.concatenate([a[a>0] for pair in maps for a in pair])
    vmax=float(np.quantile(pool,.99))
    fig,axes=plt.subplots(2,4,figsize=(10.7,5.85),layout="constrained")
    fig.suptitle("Blue lifted through two fresh red passes",fontsize=20,fontweight="bold")
    for col,(name,case,rework) in enumerate(conditions):
        for row,data in enumerate(maps[col]):
            ax=axes[row,col]
            im=ax.imshow(data,cmap="Blues",vmin=0,vmax=vmax,interpolation="nearest",extent=(0,15,15,0))
            # All coupons span 15 mm, sampled at 0.1 mm per pixel.
            micrograms=float(data.sum(dtype=float)*.01)
            title=(name+"\n") if row==0 else ""
            ax.set_title(title+f"{micrograms:.2f} µg donor",fontsize=11)
            ax.set_xticks([]);ax.set_yticks([])
            if col==0: ax.set_ylabel(("First print","Second print")[row],fontsize=12)
            for edge in ax.spines.values(): edge.set_color("#bbc3c8")
    bar=fig.colorbar(im,ax=axes,location="bottom",shrink=.64,pad=.025,extend="max",aspect=48)
    bar.set_label("Simulated blue deposit (µg/mm²)  ·  same scale on every 15 mm coupon")
    fig.savefig(OUT/"Two-prints.png",dpi=145)
    plt.close(fig)
    save(OUT/"stroke-forks.json",dict(kernel=NATIVE_ID,**forks,
         color_scale_max_ug_per_mm2=vmax,scale_definition="99th percentile of the pooled positive samples"))


if __name__=="__main__":
    run()
