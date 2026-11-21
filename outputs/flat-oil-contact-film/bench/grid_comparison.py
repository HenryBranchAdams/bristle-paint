"""Use exactly the same three scans and clean pixels to compare the three simulation grids."""
import numpy as np
from crossings import OLD, OUT, PROTOCOL, ROOT, arrays, clean_window, signal_metrics
from loaded_reference import save
from receivers import donor_maps


def run():
    rows=[]
    for i in PROTOCOL["additional_4x_ids"]:
        scan=arrays(OLD/f"photographs/{i:02d}.npz")
        sims={f"{arm}_{scale}x":arrays(folder/f"{scale}x/{i:02d}.npz")
              for arm,folder in (("before",OLD/"after"),("after",OUT/"contact")) for scale in (1,2,4)}
        for region,lo,hi in (("near",.125,1.),("far",1.,2.)):
            mask,area=clean_window(scan,sims,lo,hi,.04)
            target=np.clip(scan["wake"][mask],0,1)
            measures={}
            for arm,data in (("scan",scan),*sims.items()):
                measure=signal_metrics(data["wake"],mask)
                if arm!="scan":
                    measure["pixel_mae"]=float(abs(target-np.clip(data["wake"][mask],0,1)).mean())
                measures[arm]=measure
            rows.append(dict(mark=i,region=region,scored_samples=int(mask.sum()),common_area=area,readings=measures))
    summary={}
    for region in ("near","far"):
        selected=[r["readings"] for r in rows if r["region"]==region]
        summary[region]={arm:{k:float(np.mean([r[arm][k] for r in selected])) for k in selected[0][arm]}
                         for arm in selected[0]}
    transfers={}
    for arm in ("before","after"):
        records=[]
        for scale in (1,2,4):
            if arm=="before":
                name="prediction.zip" if scale==1 else f"prediction-{scale}x.zip"
                path=ROOT.parent/"flat-oil-charge/evidence/joined-trial"/name
            else:
                path=OUT/f"receivers/{scale}x/prediction.zip"
            maps=donor_maps(path,scale)
            if scale==1:
                one=maps
            records.append(dict(scale=scale,donor_shape_tv_vs_1x=[float(abs(a-b).sum()/2) for a,b in zip(maps,one)]))
        transfers[arm]=records
    save(OUT/"same-pixels-across-grids.json",dict(marks=PROTOCOL["additional_4x_ids"],
        evidence="Scanned and simulated donor-before fields clear at every grid. Every version sees the same pixels.",
        entries=rows,equal_mark_means=summary,manufactured_two_receiver_shape_error=transfers))


if __name__=="__main__":
    run()
