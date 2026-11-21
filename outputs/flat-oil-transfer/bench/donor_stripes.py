"""Follow a transverse pattern of passive donor paint through pickup and two clean landings."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"agent"))
from engine import Engine, NATIVE_ID, png
sys.path.insert(0,str(ROOT.parent/"flat-oil-engine/bench"))
from native_strokes import ledger

WIDTH = 36
SETTINGS=json.loads((ROOT/"agent/studies/ridge-crossing.json").read_text())["leveling"]
WINDOWS = {"source":(70,91,95),"crossing":(123,147,95),"first":(230,258,58),"second":(230,258,156)}


def rail(which, start, end, y, pressure):
    return dict(op="stroke",brush=which,
                points=[[0,start,y,0,90],[45,start+.08*(end-start),y,pressure,90],
                        [310,start+.88*(end-start),y,pressure,90],[355,end,y,0,90]])


def study(bands, label, scale, skim):
    actions=[]
    for i in range(bands):
        flag = 1 if label=="all" else int((i%2==0)==(label=="striped"))
        actions.append(dict(op="load",brush="source",range=[i/bands,(i+1)/bands],feather=0,
                            amount=.9,color="#2a44a5",tracer=flag))
    strokes=[rail("source",28,108,95,.85)]
    if skim:
        strokes.extend([dict(op="load",brush="skim",amount=skim,color="#cfa958"),rail("skim",28,108,95,.65)])
    strokes.extend([dict(op="wipe",brush="receiving"),rail("receiving",68,189,95,.84),
                    rail("receiving",212,369,58,.72),rail("receiving",212,369,156,.72)])
    for action in strokes:
        for vertex in action.get("points",[]):
            vertex[1]*=scale
            vertex[2]*=scale
    return dict(format="bristle-paint/1",seed=845,open_seconds=18,leveling=SETTINGS,
        canvas=dict(width=400*scale,height=195*scale,pixels_per_unit=scale,support="primed_canvas",paper="#eee9da"),
        brushes={name:WIDTH*scale for name in ("source","skim","receiving")},actions=actions+strokes)


def collect(doc,scale):
    latest={}
    received=iter(("crossing","first","second"))
    with Engine(doc) as e:
        for action in doc["actions"]:
            e.apply(action)
            if action["op"]!="stroke" or action["brush"]=="skim":
                continue
            name="source" if action["brush"]=="source" else next(received)
            a,b,y=WINDOWS[name]
            width=b-a
            depth=45
            crop=[a*scale,(y-depth//2)*scale,width*scale,depth*scale]
            def plane(field):
                values=np.asarray(e.surface(field,crop),dtype=float).reshape(depth,scale,width,scale)
                return values.mean(axis=(1,3))
            stats=ledger(e)
            latest[name]=dict(tracer=plane("tracer"),amount=plane("amount"),
                              color=hashlib.sha256(png(e.pixels(crop))).hexdigest(),
                              brush=stats["tracer"]["on_brushes"]["receiving"],
                              mass_balance=stats["paint_balance_error"],tag_balance=stats["tracer_balance_error"])
    return latest


def run(bands,scale,skim,out):
    candidates={label:collect(study(bands,label,scale,skim),scale) for label in ("all","striped","complement")}
    uniform=candidates["all"]
    striped=candidates["striped"]
    complement=candidates["complement"]
    residuals=[]
    rows=[]
    summaries={}
    y=np.arange(45)-22+.5
    common=abs(y)<.375*WIDTH
    for name in WINDOWS:
        weight=uniform[name]["tracer"].sum(axis=1)
        common &= weight>weight.max()*.01
    assert common.sum()>=12
    tracks={}
    for name in WINDOWS:
        a,b,c=(v[name] for v in (uniform,striped,complement))
        assert a["color"]==b["color"]==c["color"] and np.array_equal(a["amount"],b["amount"]) and np.array_equal(a["amount"],c["amount"])
        residual=float(abs(a["tracer"]-b["tracer"]-c["tracer"]).max())
        assert residual<3e-5 and abs(a["brush"]-b["brush"]-c["brush"])<.03
        residuals.append(residual)
        available=a["tracer"].sum(axis=1)
        tagged=b["tracer"].sum(axis=1)
        fraction=np.divide(tagged,available,out=np.zeros_like(tagged),where=available>0)
        assert fraction.max()<1.0001 and fraction.min()>=0
        tracks[name]=fraction[common]
        sd=float(tracks[name].std())
        if name=="source":
            source=tracks[name]
            source_sd=sd
        summaries[name]=dict(rms_modulation=sd, fraction_of_source_modulation=sd/source_sd,
            correlation_to_source=float(np.corrcoef(source,tracks[name])[0,1]),
            common_rows=int(common.sum()), all_donor_in_window=float(available.sum()),
            striped_donor_in_window=float(tagged.sum()),max_complement_error=residual,paint_balance_error=b["mass_balance"],
            tagged_material_on_receiver=b["brush"],tag_balance_error=b["tag_balance"])
        rows.extend(dict(stage=name,across_material_units=float(yi),donor_all=float(ai),donor_striped=float(bi),
                         tagged_fraction=float(fi) if ai>0 else "",included=bool(inside))
                    for yi,ai,bi,fi,inside in zip(y,available,tagged,fraction,common))
    key=f"{bands}-bands-{scale}x"+("-skim" if skim else "")
    out.mkdir(parents=True,exist_ok=True)
    with (out/(key+".csv")).open("w",newline="") as stream:
        table=csv.DictWriter(stream,fieldnames=list(rows[0]))
        table.writeheader()
        table.writerows(rows)
    (out/(key+".json")).write_text(json.dumps(dict(kernel=NATIVE_ID,scale=scale,bands=bands,skim_load=skim,
        nominal_band_fraction_of_brush_width=1/bands,windows_xy_material=WINDOWS,stages=summaries,
        appearance_and_amount_identical=True,max_complement_error=max(residuals)),indent=2,allow_nan=False)+"\n")
    if bands==8 and scale==1 and not skim:
        (out/"striped-gesture.json").write_text(json.dumps(study(bands,"striped",scale,skim),indent=2)+"\n")


def figure(out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(1,2,figsize=(10,4.05),sharey=True)
    for ax,bands in zip(axes,(8,16)):
        with (out/f"{bands}-bands-4x.csv").open(newline="") as stream:
            rows=list(csv.DictReader(stream))
        for stage,name,color in (("source","Original donor","#414743"),("crossing","Just past pickup","#bf612f"),
                                 ("second","Second landing","#3971a3")):
            selected=[r for r in rows if r["stage"]==stage and r["included"]=="True"]
            ax.plot([float(r["across_material_units"])/WIDTH for r in selected],
                    [float(r["tagged_fraction"]) for r in selected],label=name,color=color,lw=1.9)
        ax.set_title(f"{bands} bands across the flat",loc="left",fontsize=13)
        ax.set_xlabel("Across the brush (fraction of its width)")
        ax.spines[["top","right"]].set_visible(False)
        ax.grid(axis="y",alpha=.15)
    axes[0].set(ylabel="Tagged fraction of donor paint",ylim=(0,1.03))
    fig.legend(*axes[0].get_legend_handles_labels(),loc="lower center",bbox_to_anchor=(.50,.06),
               ncol=3,frameon=False,fontsize=9)
    fig.suptitle("Which donor stripes reach the second landing?",x=.075,ha="left",fontsize=16,weight="bold")
    fig.subplots_adjust(left=.075,right=.98,top=.80,bottom=.29,wspace=.19)
    fig.text(.075,.025,"4× native replay. All three labelings have identical paint amounts and rendered appearance. The passive tag identifies the donor.",fontsize=8.7)
    fig.savefig(out/"Stripe-retention.png",dpi=160,facecolor="white")
    plt.close(fig)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--scale",choices=(1,2,4),type=int)
    mode.add_argument("--figure",action="store_true")
    parser.add_argument("--bands",choices=(8,16),nargs="+",type=int,default=(8,16))
    parser.add_argument("--thin-coat",action="store_true")
    a=parser.parse_args()
    if a.figure:
        figure(a.output)
    else:
        for bands in a.bands:
            run(bands,a.scale,.0225 if a.thin_coat else 0.,a.output)
