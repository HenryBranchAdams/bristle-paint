"""Compare fixed-time, registered donor profiles and audit the held replays."""
import argparse
from itertools import permutations
import json
import math

import numpy as np
from replays import EVIDENCE as OUT, PREVIOUS, engine, save

OLD=PREVIOUS/"evidence/current"
SCALES=(1,2,4)
MODES=("cell","source_tip","source_area")


def read(path):
    return json.loads(path.read_text())


def maps(terrain,mode,s):
    if mode!="cell" and s==4: mode="source_area"
    if mode=="cell" and terrain=="cotton":
        key=str(s)*3
        with np.load(OLD/"exchange/donor.npz") as z:
            return [z[key+"_first_final"],z[key]]
    path=(OLD/"terrain"/f"{terrain}-{s}x.npz" if mode=="cell" else OUT/"crossing"/f"{terrain}-{mode}-{s}x.npz")
    if mode=="cell" and terrain!="cotton" and s==2:
        path=OUT/"predecessor"/f"{terrain}-{s}x.npz"
    with np.load(path) as z:
        return [z["first"],z["second"]]


def contracted(a,factor):
    h,w=a.shape
    return a.astype(float).reshape(h//factor,factor,w//factor,factor).mean((1,3))


def profile(a,b):
    ma,mb=a.sum(),b.sum()
    pa,pb=a/ma,b/mb
    return dict(coarse_mass=float(ma),fine_mass=float(mb),mass_bias_percent=float(100*(ma/mb-1)),
                shape_difference_percent=float(50*np.abs(pa-pb).sum()))


def crossings():
    out={}
    for terrain in ("cotton","smoothed","flat"):
        target=maps(terrain,"cell",4)
        assert all(np.array_equal(a,b) for a,b in zip(target,maps(terrain,"source_area",4)))
        results={}
        for mode in MODES:
            results[mode]={}
            for s in (1,2):
                observed=maps(terrain,mode,s)
                if terrain=="flat":
                    assert all(np.array_equal(a,b) for a,b in zip(observed,maps(terrain,"cell",s)))
                keys=("first","second")
                common={k:profile(contracted(a,s),contracted(b,4)) for k,a,b in zip(keys,observed,target)}
                local={k:profile(a.astype(float)/s**2,contracted(b,4//s)/s**2) for k,a,b in zip(keys,observed,target)}
                results[mode][str(s)]=dict(common_200um=common,at_coarser_native_pitch=local)
        out[terrain]=results
    save(OUT/"crossing-scores.json",dict(kernel=engine.NATIVE_ID,comparison="coarse minus shared 4x at 2.2 seconds",
         flat_equals_predecessor_at_all_scales=True,fine_equals_predecessor_on_all_surfaces=True,results=out))


def exchanges():
    def decompose(maps,stage_count):
        net=maps["4"*stage_count].sum()-maps["1"*stage_count].sum()
        weights=np.zeros(stage_count)
        moves=np.zeros((stage_count,75,75))
        for order in permutations(range(stage_count)):
            path=["1"]*stage_count
            for i in order:
                a=maps["".join(path)];path[i]="4";b=maps["".join(path)]
                weights[i]+=(b.sum()-a.sum())/math.factorial(stage_count)
                moves[i]+=(b/b.sum()-a/a.sum())/math.factorial(stage_count)
        assert abs(weights.sum()-net)<1e-8
        total=moves.sum(axis=0)
        assert np.allclose(total,maps["4"*stage_count]/maps["4"*stage_count].sum()-
                           maps["1"*stage_count]/maps["1"*stage_count].sum(),rtol=0,atol=1e-14)
        return dict(fine_minus_coarse_mass=float(net),mass_contribution_in_units=weights.tolist(),
                    signed_shape_contribution_pp=(50*(moves*np.sign(total)).sum((1,2))).tolist())
    results={}
    for mode in MODES:
        directory=OLD/"exchange" if mode=="cell" else OUT/"swap"/mode
        with np.load(directory/"donor.npz") as z:
            fields={k:contracted(z[k],int(k[-1])) for k in z if k.isdigit()}
            check=maps("cotton",mode,1)
            assert np.array_equal(check[0],z["111_first_final"]) and np.array_equal(check[1],z["111"])
            assert np.array_equal(z["444"],maps("cotton",mode,4)[1])
        with np.load(directory/"hairs.npz") as z:
            stores={}
            for k in (1,2,3):
                a,b=(z[ch*k][:,[7,9,11,13]] for ch in ("1","4"))
                stores[k]=dict(coarse_donor=float(a.sum()),fine_donor=float(b.sum()),
                               coarse_minus_fine_by_store=(a-b).sum(axis=0).tolist())
        results[mode]=dict(first=decompose(fields,2),second=decompose(fields,3),remaining_on_brush=stores)
    save(OUT/"stage-attribution.json",dict(kernel=engine.NATIVE_ID,stage_order=["crossing","first landing","second landing"],
        store_order=["tip","belly","skin","pocket"],diagonals_equal_ordinary_replays=True,results=results))


def compact(folder,s):
    get=lambda key:read(folder/f"{key}-{s}x.json")
    pull=get("pulls");a=pull["pulls"]["plain"]
    lift=pull["contacts"]["pressure_and_lift"]["samples"]
    turn=pull["contacts"]["turn_and_reversal"]["samples"]
    deplete=get("depletion")["no_reload"]
    cases=get("landings")["cases"];rest=get("rest")["rest"]
    ends={name:[hist[-1]["first_landing"],hist[-1]["second_landing"]] for name,hist in cases.items()}
    assert all(v==[0,0] for k,v in ends.items() if k in ("absent","wipe","set"))
    assert all(min(ends[k])>0 for k in ("wet","skim"))
    assert lift[-1][1]==turn[-1][1]==0
    return dict(A=dict(steady_paint_units=a["paint_on_canvas"],occupied=a["occupied_fraction"],
                       pressed_tips=a["mean_pressed_tips"],share_on_highest_quartile=a["crest_quartile_donor_fraction"]),
                B=dict(last_pressed_ms=max(r[0] for r in lift if r[1]),final_pressed=lift[-1][1]),
                C=dict(peak_pressed=max(r[1] for r in turn),final_pressed=turn[-1][1]),
                D=dict(tiles=deplete["deposit_per_15mm"],positive_depth_fraction=deplete["occupied_fraction_in_central_8mm"]),
                E=ends,F=[{k:r[k] for k in ("elapsed_s","rms_wet_slope","section_max","paint_on_canvas")} for r in rest])


def suites():
    new=OUT/"gestures/source_area";old=OLD/"gestures"
    # All physical fields of the entire fine-grid suite must match, excluding kernel IDs and CPU time.
    def physical(v):
        if isinstance(v,dict): return {k:physical(x) for k,x in v.items() if k not in ("cpu_s","kernel")}
        if isinstance(v,list): return [physical(x) for x in v]
        return v
    for group in ("pulls","landings","rest","depletion"):
        a,b=(physical(read(p/f"{group}-4x.json")) for p in (new,old))
        assert a==b,group
    with np.load(new/"rest-4x.npz") as a,np.load(old/"rest-4x.npz") as b:
        assert a.files==b.files and all(np.array_equal(a[k],b[k]) for k in a)
    result={mode:{s:compact(folder,s) for s in SCALES} for mode,folder in (("cell",old),("source_area",new))}
    save(OUT/"strokes-A-F.json",dict(kernel=engine.NATIVE_ID,common_4x_results_exact=True,results=result))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("report",choices=["crossings","exchanges","suites"])
    {"crossings":crossings,"exchanges":exchanges,"suites":suites}[p.parse_args().report]()
