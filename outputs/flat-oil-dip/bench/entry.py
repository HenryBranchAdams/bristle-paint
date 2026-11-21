"""Infer receiver preparation from only the approach, then score the uninspected downstream pixels."""
import json
from pathlib import Path
import tempfile
import numpy as np
from preparation import OUT, donor_selection, engine, experiment, study
from paired import trial

DESIGN=Path(__file__).with_name("entry-design.json")


def replay(pair,fit,fraction):
    return dict(study(pair,fit,2,donor_selection(),fraction),wet_exchange="coated_contact")


def fit_entry(pair,fit,options):
    axial=np.flatnonzero(pair.incoming.any(axis=1))
    if axial.size<6:
        raise ValueError("this capture has too little clean incoming travel")
    observed=experiment.smudges.sample(pair.photo[:,:,1].astype(float),pair.wake_xy)
    bare=experiment.smudges.sample(pair.back.astype(float),pair.wake_xy)==0
    red=fit["palette_srgb"][1][1]
    def bins(signal,paper):
        contrast=(paper-signal)/(paper-red)
        return np.array([contrast[t][mask].mean() for t,mask in masks])
    masks=[]
    for t in np.array_split(axial,3):
        for lo,hi in zip((-.5,-.3,-.1,.1,.3),(-.3,-.1,.1,.3,.51)):
            mask=(experiment.ACROSS>=lo)&(experiment.ACROSS<hi)&np.isfinite(observed[t])&bare[t]
            if mask.sum()>=8:
                masks.append((t,mask))
    target=bins(observed,pair.paper[1])
    scores={}
    for f in options:
        doc=replay(pair,fit,f)
        with engine.Engine(doc) as b:
            blank=experiment.registered_frame(b,pair,2)
            paper=float(np.median(blank[:,:,1]))
            for a in doc["actions"][1:]:
                b.apply(a)
            green=experiment.registered_frame(b,pair,2)[:,:,1]
        samples=experiment.smudges.sample(green.astype(float),pair.wake_xy)
        scores[str(f)]=float(np.mean((bins(samples,paper)-target)**2))
    return dict(incoming_stations=len(axial),bins=len(masks),entry_mse=scores,chosen=min(options,key=lambda f:scores[str(f)]))


def run():
    spec=json.loads(DESIGN.read_text())
    fit=experiment.fitted()
    ids=spec["reserved_red_marks"]+spec["regression_marks"]
    with experiment.archive() as archive:
        selections={i:dict(mark=i,**fit_entry(experiment.Pair(archive,i,fit["source_widths"]),fit,spec["options"])) for i in ids}
        experiment.save(OUT/"red-entry-choices.json",dict(kernel=engine.NATIVE_ID,design_sha256=experiment.sha(DESIGN),
                                                          rows=list(selections.values())))
        reserve=[]
        for i in spec["reserved_red_marks"]:
            f=selections[i]["chosen"]
            r=trial(archive,i,fit,sorted({0,f}),candidate=replay)
            reserve.append(dict(mark=i,fraction=f,before=r["lengths"]["0"]["wake_mse"],after=r["lengths"][str(f)]["wake_mse"]))
        rows=[]
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            for i in spec["regression_marks"]:
                chosen=selections[i]["chosen"]
                old=experiment.arrays(OUT/f"film/2x/{i:02d}.npz")
                real=experiment.arrays(experiment.COLOR/f"evidence/loaded-crossings/photographs/{i:02d}.npz")
                new=old
                if chosen:
                    pair=experiment.Pair(archive,i,fit["source_widths"])
                    chips=json.loads((experiment.PREVIOUS/f"evidence/contact/2x/{i:02d}.json").read_text())
                    experiment.loaded_replay.run(engine,archive,i,2,"entry",fit,study=replay(pair,fit,chosen),
                                                  output=folder,color_reference=chips)
                    new=experiment.arrays(folder/f"entry/2x/{i:02d}.npz")
                row=dict(mark=i,chosen=chosen)
                for label,lo,hi in (("near",.125,1.),("far",1.,2.)):
                    mask,_=experiment.clean_window(real,dict(before=old,after=new),lo,hi,.04)
                    target=np.clip(real["wake"][mask],0,1)
                    row[label]={k:float(abs(np.clip(v["wake"][mask],0,1)-target).mean()) for k,v in (("before",old),("after",new))}
                rows.append(row)
    means={s:{k:float(np.mean([r[s][k] for r in rows])) for k in ("before","after")} for s in ("near","far")}
    means["reserved_wake_rms"]={k:float(np.sqrt(np.mean([r[k] for r in reserve]))) for k in ("before","after")}
    experiment.save(OUT/"red-entry-test.json",dict(kernel=engine.NATIVE_ID,rows=rows,reserved=reserve,means=means,
                                                  inputs_sha256=experiment.sha(OUT/"red-entry-choices.json")))
    print(means,flush=True)


if __name__=="__main__":
    run()
