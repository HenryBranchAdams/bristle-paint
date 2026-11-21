"""Check the completed six gestures against the earlier release and summarize their raw receipts."""
import json
from pathlib import Path
import numpy as np
from series import ROOT, GROUND, engine, save

E=ROOT/"evidence"


def read(p):
    return json.loads(p.read_text())


def run():
    reports={}
    old_dir=GROUND/"evidence/runs"
    for scale in (1,2,4):
        def read_case(directory,case):
            return read(directory/f"{case}-{scale}x.json")
        before,after=[{k:read_case(p,k) for k in ("pulls","depletion","landings","rest")}
                      for p in (old_dir,E/"graph-faces")]
        assert all(r["kernel"]==engine.NATIVE_ID for r in after.values())
        assert all(r["kernel"]!=engine.NATIVE_ID for r in before.values())
        # Exercise the old pressure/time settings on the new binary too.
        baseline=read_case(E/"small-peak","rest")["rest"]
        geometry=after["rest"]["rest"]
        legacy=before["rest"]["rest"]
        for old,r in zip(legacy,baseline,strict=True):
            assert old["wet_free_surface_rms_slope"]==r["rms_wet_slope"]
        with np.load(E/f"small-peak/rest-{scale}x.npz") as a, np.load(E/f"graph-faces/rest-{scale}x.npz") as b:
            assert np.array_equal(a["ground_um"],b["ground_um"])
            for t,prior in zip((0,10,60),legacy,strict=True):
                assert np.array_equal(a[f"amount_{t}"][:,37*scale],prior["section_depth"])
            diff=b["amount_60"].astype(float)-a["amount_60"]
            l1=float(abs(diff).sum()/a["amount_60"].sum(dtype=float))
            worst=float(abs(diff[:,37*scale]).max()*40)
        landings={}
        for case in ("wet","skim","absent","wipe","set"):
            amounts=[[r["landings"]["cases"][case][-1][s] for s in ("first_landing","second_landing")]
                     for r in (before,after)]
            if case in ("wet","skim"): assert np.min(amounts)>0
            else: assert np.max(np.abs(amounts))==0
            landings[case]=dict(earlier=amounts[0],current=amounts[1])
        forks=read_case(E,"edge-feedback")
        jitter=read_case(E,"clock")
        branches=("graph-faces-1 vs graph-faces-0.25","graph-faces-0.5 vs graph-faces-0.25")
        assert jitter["comparisons"][branches[1]]["relative_l1"]<jitter["comparisons"][branches[0]]["relative_l1"]
        assert read_case(E,"unmapped")["identical_all_checkpoint_fields"]
        checks=after["pulls"]["contacts"]
        records=[*after["pulls"]["pulls"].values(),*(r["ledger"] for r in checks.values()),
                 after["depletion"]["no_reload"],*geometry,*(r for c in after["landings"]["cases"].values() for r in c)]
        reports[str(scale)]=dict(
            A_crest_quartile_fraction=after["pulls"]["pulls"]["plain"]["crest_quartile_donor_fraction"],
            B_lift_samples=len(checks["pressure_and_lift"]["samples"]),
            C_turn_samples=len(checks["turn_and_reversal"]["samples"]),
            D_deposit_per_15mm=after["depletion"]["no_reload"]["deposit_per_15mm"],
            E_two_landings=landings,
            F=dict(release_slope_earlier_new=[baseline[0]["rms_wet_slope"],geometry[0]["rms_wet_slope"]],
                   final_slope_earlier_new=[baseline[-1]["rms_wet_slope"],geometry[-1]["rms_wet_slope"]],
                   steps_through_60s_earlier_new=[baseline[-1]["steps"],geometry[-1]["steps"]],
                   cpu_s_earlier_new=[baseline[-1]["cpu_s"],geometry[-1]["cpu_s"]],
                   final_depth_relative_l1=l1,largest_section_difference_assumed_um=worst,
                   rest_volume_relative_drift=float(abs(geometry[-1]["paint_on_canvas"]/geometry[0]["paint_on_canvas"]-1))),
            largest_paint_ledger_error=max(abs(r["paint_error"]) for r in records),
            largest_donor_ledger_error=max(abs(r["donor_error"]) for r in records),
            earlier_angle_edit_mm=forks["narrowing_advance_mm"],
            earlier_deposit_sections_exact=True,legacy_gestures_exact=True)
    return dict(kernel=engine.NATIVE_ID,coupons=reports)


if __name__=="__main__":
    save(E/"stroke-summary.json",run())
