"""Summarize the completed A–F runs and reconstruct the top of the resting midpoint."""
import json

import numpy as np

from flick_section_suite import OUT, Engine, NATIVE_ID, save
from gestures import controls, roadmap


def ground_section(scale):
    # The archived A–F run sets area sampling for all three groups.
    with np.load(roadmap.GROUND/"evidence/cotton-grounds.npz") as ground:
        _, doc, _ = next(case for case in controls(scale,ground["plain_relief_um"]) if case[0]=="F-60s")
    mapped = doc["canvas"]["ground_map"]
    mapped.update(contact_sampling="source_area",tuft_surface="firm_at_touchdown")
    with Engine(doc) as brush:
        x = brush.width//2
        ground = np.asarray(brush.surface("ground_um",(x,0,1,brush.height)))
        pitch = mapped["mm_per_unit"]/brush.pixels_per_unit
    return ground,mapped["paint_unit_um"],pitch,(x+.5)*pitch


def span(values):
    return float(np.ptp(np.percentile(values,[5,95])))


def main():
    report=[]
    for scale in (1,2,4):
        raw=json.loads((OUT/f"suite-{scale}x.json").read_text())
        assert raw["kernel"]==NATIVE_ID and raw["scale"]==scale
        ground,depth_um,pitch,x=ground_section(scale)
        for model in ("starter","exterior fraction"):
            cases={row["gesture"]:row for group in raw["groups"] if group["model"]==model
                   for row in group["results"]["rows"]}
            assert set(cases)=={"A-straight","B-lift","C-turn","D-depletion","E-wet","E-skim",
                                "E-wipe","E-absent","E-set","F-60s"}
            for label in ("E-wipe","E-absent","E-set"):
                assert max(map(abs,cases[label]["donor_two_landings"]))<1e-7
            for label in ("E-wet","E-skim"):
                assert min(cases[label]["donor_two_landings"])>0
            history=cases["F-60s"]["wet_relief"]
            np.testing.assert_allclose([r["mass"] for r in history],history[0]["mass"],rtol=2e-6)
            rest=[]
            for r in history:
                thickness=depth_um*np.asarray(r["transverse_at_midpoint"])
                assert thickness.shape==ground.shape
                top=thickness+ground
                rest.append(dict(seconds=r["seconds"],whole_field_mass=r["mass"],
                                 whole_field_peak_thickness_um=r["peak"]*depth_um,
                                 thickness_span_um=span(thickness),top_span_um=span(top),
                                 top_span_after_200um_row_average_um=span(top.reshape(-1,scale).mean(axis=1))))
            report.append(dict(scale=scale,model=model,transverse_x_mm=x,pitch_mm=pitch,
                               ground_span_um=span(ground),rest=rest,
                               straight=cases["A-straight"]["paint_on_canvas"],
                               depletion_15mm=cases["D-depletion"]["deposit_per_15mm"],
                               blue_prints={k:cases[k]["donor_two_landings"] for k in cases if k.startswith("E-")},
                               max_paint_error=max(abs(r["paint_error"]) for r in cases.values()),
                               max_donor_error=max(abs(r["donor_error"]) for r in cases.values())))
    save(OUT/"scale-comparison.json",dict(kernel=NATIVE_ID,rows=report))


if __name__=="__main__":
    main()
