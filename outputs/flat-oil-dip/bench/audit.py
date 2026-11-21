"""Check the published evidence from saved files, including mass and fixed-gesture resolution."""
import json
import numpy as np
from preparation import OUT, PLAN_DATA, TIP, donor_selection, engine, experiment


def read(path):
    return json.loads(path.read_text())


def run():
    selected=donor_selection()
    scales={}
    for n in (1,2,4):
        new=OUT/f"coated-contact/gestures/{n}x"
        old=TIP/f"evidence/gestures/{n}x"
        modes={}
        for group in ("strokes","controls","rest"):
            now,prior=read(new/(group+".json")),read(old/(group+".json"))
            assert now["kernel"]==engine.NATIVE_ID and now["wet_exchange"]=="coated_contact"
            assert now["load_coat_fraction"]==selected
            assert [r["gesture"] for r in now["rows"]]==[r["gesture"] for r in prior["rows"]]
            for a,b in zip(prior["rows"],now["rows"]):
                np.testing.assert_allclose(a["starting_load"],b["starting_load"],rtol=3e-7)
                name=b["gesture"]
                modes[name]={}
                for k,r in (("before",a),("after",b)):
                    brief=dict(deposited=r["paint_on_canvas"],balance_error=r["paint_error"],donor_error=r["donor_error"])
                    if name.startswith("E-"):
                        vals=r["donor_two_landings"]
                        assert (min(vals)>0) if name in ("E-wet","E-skim") else (max(vals)<1e-7)
                        brief["landings"]=vals
                    if name.startswith("D-"):
                        brief["depletion"]=r["deposit_per_15mm"]
                    if name.startswith("F-"):
                        brief["rest"]=[{f:h[f] for f in ("seconds","mass","peak")} for h in r["wet_relief"]]
                    modes[name][k]=brief
                assert max(abs(b["paint_error"]),abs(b["donor_error"]))<=2e-6*b["starting_load"]
        assert set(modes)=={"A-straight","B-lift","C-turn","D-depletion","E-wet","E-skim","E-wipe","E-set","E-absent","F-60s"}
        joined=read(OUT/f"joined/{n}x/result.json")
        d=read(OUT/f"film-crossings-{n}x.json")
        assert d["kernel"]==joined["kernel"]==engine.NATIVE_ID and d["original_six_fields_reproduced"]
        trio=[r for r in d["rows"] if r["mark"] in PLAN_DATA["scale_marks"]]
        scales[n]=dict(gestures=modes,joined=joined["modes"],example_marks=PLAN_DATA["scale_marks"],
            examples_blue={field:{k:float(np.mean([r[field]["blue"][k] for r in trio])) for k in ("scan","before","after")}
                           for field in ("near","far")})
    complete=read(OUT/"film-crossings-2x.json")
    for file in ("fit","donor-fit","independent-release","loading-controls","pickup-and-color","swatches/results",
                 "red-entry-choices","red-entry-test"):
        assert read(OUT/(file+".json"))["kernel"]==engine.NATIVE_ID
    for r in complete["rows"]:
        assert r["mark"] in PLAN_DATA["regression_marks"]
    wins={k:sum(r[k]["mae"]["after"]<r[k]["mae"]["before"] for r in complete["rows"]) for k in ("near","far")}
    wins["unmixed_blue"]=sum(r["donor_rms"]["after"]<r["donor_rms"]["before"] for r in complete["rows"])
    ex=read(OUT/"weave.json")["means"]
    result=dict(kernel=engine.NATIVE_ID,marks=len(complete["rows"]),lower_error_marks=wins,oil_means=complete["means"],
                mesh={k:v["mesh_rms"] for k,v in ex.items()},scales=scales)
    experiment.save(OUT/"validation.json",result)
    print(f'{len(complete["rows"])} oil scans, A–F at three scales, four crossing controls, two coupons and saved color checks passed.')


if __name__=="__main__":
    run()
