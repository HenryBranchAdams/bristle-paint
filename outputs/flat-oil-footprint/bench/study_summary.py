"""Summarize A–F, the per-bristle donor traces, ground controls and agent edits at their original pitches."""
import json
import numpy as np
from interchange import ROOT, PREVIOUS, engine, save
from compare import coarse, tv, unit

E=ROOT/"evidence"


def read(path):
    return json.loads(path.read_text())


def gestures(folder, scale):
    expected=engine.NATIVE_ID if folder==E/"current/gestures" else "942567a9914627d4"
    def group(which):
        evidence=read(folder/f"{which}-{scale}x.json")
        assert evidence["kernel"]==expected and evidence["scale"]==scale
        return evidence
    pulls=group("pulls")
    steady=pulls["pulls"]["plain"]
    lift=pulls["contacts"]["pressure_and_lift"]["samples"]
    turn=pulls["contacts"]["turn_and_reversal"]["samples"]
    # Given the recorded reversal, compare the centroid with the handle at each time.
    times=np.array([0,180,330,530,760,910])
    handle=np.array([[9,39],[27,39],[41,39],[49,26],[26,31],[19,35]])
    t=np.array([p[0] for p in turn if p[1]>0])
    center=np.array([p[3:5] for p in turn if p[1]>0],dtype=float)*.2/scale
    pose=np.column_stack([np.interp(t,times,handle[:,c]) for c in (0,1)])*.2
    run=group("depletion")["no_reload"]
    land=group("landings")["cases"]
    rest=group("rest")["rest"]
    result=dict(A_steady={k:steady[k] for k in ("paint_on_canvas","mean_pressed_tips","occupied_fraction",
        "fraction_at_least_one_assumed_um","crest_quartile_donor_fraction","valley_quartile_donor_fraction")},
        B_lift=dict(peak_pressed=max(r[1] for r in lift),final_pressed=lift[-1][1],
                    last_sample_with_pressed_ms=max(r[0] for r in lift if r[1]>0)),
        C_reversal=dict(peak_pressed=max(r[1] for r in turn),final_pressed=turn[-1][1],
                    rms_contact_center_to_handle_mm=float(np.sqrt(np.mean(np.sum((center-pose)**2,axis=1))))),
        D_depletion={k:run[k] for k in ("deposit_per_15mm","occupied_fraction_in_central_8mm","remaining_brush")},
        E_crossing={k:[v[-1]["first_landing"],v[-1]["second_landing"]] for k,v in land.items()},
        F_rest=[{k:r[k] for k in ("elapsed_s","rms_wet_slope","section_max","paint_on_canvas","paint_error")} for r in rest])
    assert result["B_lift"]["final_pressed"]==result["C_reversal"]["final_pressed"]==0
    for c in ("absent","wipe","set"): assert result["E_crossing"][c]==[0,0]
    for c in ("wet","skim"): assert min(result["E_crossing"][c])>0
    return result


def trace_results():
    folder=E/"current/traces"
    result={}
    for mode,checkpoint in (("center",E/"center"),("cell_integral",E/"current/exchange")):
        with np.load(checkpoint/"hairs.npz") as observed:
            grids={}
            for scale in (1,4):
                with np.load(folder/f"{mode}-{scale}x.npz") as f:
                    ledgers={}
                    for n,stage in enumerate(("crossing","first","second"),1):
                        assert np.array_equal(observed[str(scale)*n],f[stage+"_after"])
                        counts=f[stage]
                        ledgers[stage]=counts.sum((1,2)).tolist()
                    grids[scale]={k:f[k] for k in ("first","second")}
                result[f"{mode}-{scale}x"]=dict(gross_donor_by_kind=ledgers,
                                                matches_all_hair_stores_in_untraced_replay=True)
        for stage in ("first","second"):
            # Mass accepted minus donor picked up again the same stroke, before ridge relaxation.
            net=[a[1:].sum(axis=0)-a[0] for a in [grids[1][stage],grids[4][stage]]]
            projected=[i.sum(0) for i in net]
            # A hair can lose or gain paint locally, so normalize by *total* net landings.
            by_row=unit(projected[0])-unit(projected[1])
            worst=int(np.argmax(np.abs(by_row)))
            release_delta=net[0]/net[0].sum()-net[1]/net[1].sum()
            ids=np.argsort(-abs(release_delta[:,worst]))[:5]
            result[f"{mode}-{stage}"]=dict(net_in_crosswise_bins_tv=float(abs(by_row).sum()*.5),
                largest_signed_bin=dict(row=worst,y_interval_mm=[.2*worst,.2*(worst+1)],
                    normalized_coarse_minus_fine=float(by_row[worst]),
                    contributing_hair_ordinals_or_shared=ids.tolist(),
                    signed_donor_fraction=release_delta[ids,worst].tolist()))
    return result


def terrain():
    result={}
    for tag in ("flat","smoothed","measured"):
        arrays={}
        for r in (1,4):
            if tag=="measured":
                key=str(r)*3
                with np.load(E/"current/exchange/donor.npz") as f:
                    arrays[r]=(coarse(f[key+"_first_final"],r),coarse(f[key],r))
            else:
                folder=E/"current/terrain"
                with np.load(folder/f"{tag}-{r}x.npz") as f:
                    arrays[r]=tuple(coarse(f[k],r) for k in ("first","second"))
        result[tag]={k:dict(tv=tv(arrays[1][i],arrays[4][i]),
                            fine_vs_coarse_amount=float(arrays[4][i].sum()/arrays[1][i].sum()-1))
                     for i,k in enumerate(("first","second"))}
    return result


def main():
    result={}
    for r in (1,2,4):
        old=gestures(PREVIOUS/"evidence/graph-faces",r)
        new=gestures(E/"current/gestures",r)
        public=read(E/f"current/feedback-{r}x.json")
        stripe={}
        for n in (8,16):
            source=ROOT.parent/"flat-oil-transfer/evidence/current/stripe-transfer"
            def stripe_case(folder):
                record=read(folder/f"{n}-bands-{r}x.json")
                return dict(variation_retained={s:record["stages"][s]["fraction_of_source_modulation"]
                    for s in ("crossing","first","second")},color_and_bulk_identical=record["appearance_and_amount_identical"],
                    max_tracer_complement_error=record["max_complement_error"])
            stripe[str(n)]=dict(center=stripe_case(source),cell_integral=stripe_case(E/"current/stripes"))
        result[str(r)]=dict(center=old,cell_integral=new,labels=stripe,
            earlier_edge_turn_mm=public["narrowing_advance_mm"],
            fork_restart_exact=all(public[k]["restart_exact"] for k in ("original","earlier")))
    save(E/"stroke-suite.json",dict(kernel=engine.NATIVE_ID,grids=result,trace_kinds=engine.TRANSFER_KINDS,
                                   traces=trace_results(),relief_bandwidth=terrain()))


if __name__=="__main__":
    main()
