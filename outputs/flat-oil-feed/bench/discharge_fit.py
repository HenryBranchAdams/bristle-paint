"""Select a donor-feed setting by the measured charge and four-cycle release of three flats."""
import json
from pathlib import Path

import numpy as np

from experiment import OUT, engine, save, selected, sha
from independent import physical_release

PLAN = Path(__file__).with_name("discharge-design.json")


def run():
    design = json.loads(PLAN.read_text())
    controls = json.loads((physical_release.HERE/"release-protocol.json").read_text())["flat"]
    _, brushes = physical_release.flat_table(controls)
    spec = controls["native_sensitivity"]
    heads = controls["held"]
    rows = {}
    for length in design["candidate_lengths_widths"]:
        feed = dict(selected(),wet_length_widths=length)
        measured = {}
        for name in heads:
            held = brushes[name]
            scenarios = []
            for travel in spec["travel_in_brush_widths"]:
                for pressure in spec["pressure"]:
                    _, result = physical_release.retrace(held,travel,pressure,spec,
                                  study_settings=dict(wet_exchange="film_split",brush_feed=feed))
                    start = result["brush_g_after_load_and_each_pass"][0]
                    assert abs(start-held["pickup_g"]) < 1e-5
                    scenarios.append(dict(travel_widths=travel, pressure=pressure,
                        released_g=result["canvas_g_after_load_and_each_pass"][-1]))
            values = np.array([v["released_g"] for v in scenarios])
            observed = held["four_cycle_release_g"]
            excess = max(0.,values.min()-observed,observed-values.max()) / held["pickup_g"]
            measured[name] = dict(charge_g=held["pickup_g"], observed_release_g=observed,
                 interval_g=[float(values.min()),float(values.max())], outside_fraction=float(excess),
                 absolute_fraction=float(np.mean(abs(values-observed)) / held["pickup_g"]), scenarios=scenarios)
        rows[length] = measured
    def choose(names):
        def error(length):
            sample = [rows[length][name] for name in names]
            return (float(np.mean([r["outside_fraction"]**2 for r in sample])),
                    float(np.mean([r["absolute_fraction"] for r in sample])))
        return min(rows,key=error)
    best = choose(heads)
    feed = selected()
    save(OUT/"discharge-fit.json",dict(kernel=engine.NATIVE_ID,design_sha256=sha(PLAN),
          selected=dict(by_brush=dict(donor=dict(feed,wet_length_widths=best),receiver=feed)),
          leave_one_out={name:choose([s for s in heads if s!=name]) for name in heads},measurements=rows))
    print(best,{key:v["interval_g"] for key,v in rows[best].items()},flush=True)


if __name__ == "__main__":
    run()
