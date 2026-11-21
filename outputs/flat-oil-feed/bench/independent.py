"""Test the fixed feeder against two physical four-pull profiles and three weighed flat brushes."""
import argparse
import csv
import json
import sys

import numpy as np

from experiment import OUT, PHYSICS, ROOT, engine, save, selected
sys.path.insert(1, str(PHYSICS / "bench"))
import robot_depletion
sys.path.insert(1, str(ROOT.parent / "flat-oil-charge/bench"))
import physical_release


def robot():
    directory = PHYSICS / "evidence/flat-brush-trials"
    protocol = json.loads((PHYSICS / "bench/robot-depletion-protocol.json").read_text())
    physical = {}
    with (directory / "robot-lane-profiles.csv").open() as src:
        for line in csv.DictReader(src):
            physical.setdefault(line["head"], []).append(float(line["printed_contrast"]))
    observed = {k:np.array(v).reshape(4,20) for k,v in physical.items()}
    modes, profiles = {}, {}
    for key, settings in (("archive", {}), ("before",dict(wet_exchange="film_split")),
                          ("after",dict(wet_exchange="film_split",brush_feed=selected()))):
        doc, raw, stock = robot_depletion.proxy(protocol, study_settings=settings, relative=False)
        profile = robot_depletion.normalize(raw)
        profiles[key] = profile
        modes[key] = dict(absolute_entry=float(raw[0,:2].mean()),absolute_means=raw.mean(axis=1).tolist(),
                          relative_means=profile.mean(axis=1).tolist(), relative_entry=profile[:,:2].mean(axis=1).tolist(),
                          stocks_remaining=stock, raw_profile=raw.tolist(), relative_profile=profile.tolist(),
                          held_lanes_mae={k:float(abs(profile[1:]-v[1:]).mean()) for k,v in observed.items()})
        if key == "after":
            save(OUT / "four-pulls.json", doc)
    old = json.loads((directory / "robot-depletion.json").read_text())
    np.testing.assert_allclose(profiles["archive"].mean(axis=1),old["native_lane_means"],atol=1e-8)
    save(OUT / "four-pull-result.json",dict(kernel=engine.NATIVE_ID, feed=selected(), modes=modes,
         photographed_profiles={k:a.tolist() for k,a in observed.items()},
         observed_repeated_first_mae={k:float(abs(v[1:]-v[:1]).mean()) for k,v in observed.items()},
         source="https://patents.google.com/patent/US20240197066A1/en",
         limits="Waterborne paint on glossy paper, 63 mm flats. Tared load and native force equivalence are unknown. Absolute contrast is reported for native readouts before entry normalization."))
    print("robot",[(k,r["relative_means"][3],r["absolute_entry"]) for k,r in modes.items()],flush=True)


def weighed():
    controls = json.loads((physical_release.HERE / "release-protocol.json").read_text())["flat"]
    _, brushes = physical_release.flat_table(controls)
    spec = controls["native_sensitivity"]
    rows = []
    for name in controls["held"]:
        held = brushes[name]
        for travel in spec["travel_in_brush_widths"]:
            for pressure in spec["pressure"]:
                series = {}
                for mode,settings in (("before",dict(wet_exchange="film_split")),
                                      ("after",dict(wet_exchange="film_split",brush_feed=selected()))):
                    _, result = physical_release.retrace(held, travel, pressure, spec, study_settings=settings)
                    series[mode]=result
                before,after = (series[k]["brush_g_after_load_and_each_pass"][0] for k in ("before","after"))
                assert before==after and abs(before-held["pickup_g"]) < 1e-5
                rows.append(dict(brush=name, travel_widths=travel, pressure=pressure, measured_pickup_g=held["pickup_g"],
                                 measured_release_g=held["four_cycle_release_g"], modes=series))
    summary = {}
    for name in controls["held"]:
        group = [r for r in rows if r["brush"]==name]
        summary[name] = dict(observed_g=group[0]["measured_release_g"])
        for mode in ("before","after"):
            amounts=[r["modes"][mode]["canvas_g_after_load_and_each_pass"][-1] for r in group]
            summary[name][mode] = dict(min_g=min(amounts),max_g=max(amounts))
    save(OUT / "weighed-flat-result.json",dict(kernel=engine.NATIVE_ID, feed=selected(), results=rows, summary=summary,
         source="https://patents.google.com/patent/US3344457A/en", limits="Real emulsion charge and four cycle discharge are separately weighed. The six assumed pressure/travel combinations per head expose unknown motion and contact."))
    print("weighed",summary,flush=True)


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("test",choices=("robot","weighed"))
    {"robot":robot,"weighed":weighed}[p.parse_args().test]()
