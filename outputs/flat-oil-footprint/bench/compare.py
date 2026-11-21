"""Measure registered mark differences and isolate the effect of sampling each stroke on a finer grid."""
import itertools
import json
import math

import numpy as np
from interchange import PREVIOUS, ROOT, engine, save
from pickup_shape import compare

E=ROOT/"evidence"


def coarse(field, scale):
    h,w=field.shape
    return field.astype(float).reshape(h//scale,scale,w//scale,scale).mean((1,3))


def unit(a):
    return a/a.sum()


def tv(a,b):
    return float(.5*np.abs(unit(a)-unit(b)).sum())


def decompose(maps, stages):
    # Each signed contribution is the average change when that stage goes fine,
    # considering all possible orders in which the other stages can go fine.
    ordered=list(itertools.permutations(range(stages)))
    parts=np.zeros((stages,75,75),dtype=float)
    shifts=[{} for _ in range(stages)]
    for order in ordered:
        choices=["1"]*stages
        for step in order:
            before="".join(choices)
            choices[step]="4"
            after="".join(choices)
            delta=unit(maps[after])-unit(maps[before])
            parts[step]+=delta/len(ordered)
            shifts[step][before+"-"+after]=.5*float(abs(delta).sum())
    signed=unit(maps["4"*stages])-unit(maps["1"*stages])
    assert np.allclose(parts.sum(0),signed,atol=1e-14,rtol=0)
    aligned=.5*(parts*np.sign(signed)).sum((1,2))
    amount=.5*abs(signed).sum()
    assert math.isclose(aligned.sum(),amount,abs_tol=2e-15)
    return dict(total_variation=float(amount),one_stage_changes=shifts,
                signed_contributions_to_net_variation=aligned.tolist(),
                shares_of_net_difference=(aligned/amount).tolist()),parts


def inspect(folder, is_center):
    audit=json.loads((folder/"exchange.json").read_text())
    with np.load(folder/"donor.npz") as f:
        maps={k:coarse(f[k],int(k.split("_")[0][-1])) for k in f}
    with np.load(folder/"hairs.npz") as f:
        vals={k:f[k][:,[7,9,11,13]].astype(float) for k in f}
        assert np.array_equal(f["1"][:,:2], f["4"][:,:2])
        across=f["1"][:,0]
    output=dict(kernel=audit["kernel"],max_abs_ledger_errors={
        key:max(abs(row[key]) for row in audit["cases"].values()) for key in ("paint_error","donor_error")})
    traces={}
    for stage in (1,2,3):
        lo,hi=vals["1"*stage],vals["4"*stage]
        output[f"hair_stores_{stage}"]=dict(coarse_total=float(lo.sum()),fine_total=float(hi.sum()),
           distribution_across_hairs=tv(lo.sum(axis=1),hi.sum(axis=1)),distribution_by_hair_and_store=tv(lo,hi))
        traces[f"across_{stage}"]=np.column_stack([across,lo.sum(1),hi.sum(1)])
    ledger_folder=PREVIOUS/"evidence/graph-faces" if is_center else E/"current/gestures"
    for r in (1,2,4):
        path=ledger_folder/f"landings-{r}x.json"
        if not path.exists():
            # The gesture suite checkpoints whole completed cases before the overnight dry control.
            path=ledger_folder/f"landings-{r}x.partial.json"
        normal=json.loads(path.read_text())["cases"]["wet"][-1]
        key=str(r)*3
        assert abs(normal["first_landing"]-maps[key+"_first_final"].sum())<2e-10
        assert abs(normal["second_landing"]-maps[key].sum())<2e-10
        assert abs(normal["remaining_brush"]-audit["cases"][key]["remaining_brush"])<2e-8
    for n,label in ((2,"first"),(3,"second")):
        data,parts=decompose(maps,n)
        output[label]=data
        traces[label+"_stage_deltas"]=parts
        for r in (1,2,4):
            traces[label+f"_{r}x"]=maps[str(r)*n]
        data["coarse_and_fine"]=compare(maps["1"*n],maps["4"*n],.2)
        data["two_and_four_on_same_200um_grid"]=tv(maps["2"*n],maps["4"*n])
        if n==2:
            data["after_second_print"]=compare(maps["111_first_final"],maps["444_first_final"],.2)
    return output,traces


def main():
    baseline,bc=inspect(E/"center",True)
    area,ac=inspect(E/"current/exchange",False)
    assert area["kernel"]==engine.NATIVE_ID
    changes={f"{label}-{r}x":compare(bc[label+f"_{r}x"],ac[label+f"_{r}x"],.2)
             for label in ("first","second") for r in (1,2,4)}
    old,new=(json.loads((E/"current/smudges"/name).read_text()) for name in ("center-1x.json","all-1x.json"))
    physical={}
    assert len(old)==len(new)==12 and all(r["kernel"]==engine.NATIVE_ID for r in old+new)
    assert [r["mark"] for r in old]==[r["mark"] for r in new]==list(range(12))
    for name,rows in (("center",old),("cell_integral",new)):
        physical[name]=dict(mean_absolute_width_error=float(np.mean([abs(i["width"]-i["observed_width"]) for i in rows])),
                mean_near_profile_error=float(np.mean([i["near_error"] for i in rows])),
                extra_visible=sum(i["extra_samples"] for i in rows),missed_visible=sum(i["missed_samples"] for i in rows))
    physical["individual"]=[dict(mark=i["mark"],observed=i["observed_width"],center=j["width"],
        cell_integral=i["width"],center_near=j["near_error"],cell_integral_near=i["near_error"]) for j,i in zip(old,new)]
    save(E/"attribution.json",dict(center=baseline,cell_integral=area,changes_at_matching_grid=changes,
                                   physical_smudges=physical))
    np.savez_compressed(E/"registered-distributions.npz",**{"center_"+k:v for k,v in bc.items()},
                        **{"area_"+k:v for k,v in ac.items()})


if __name__=="__main__":
    main()
