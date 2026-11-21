"""Check the residual blue after waiting on a leveled or stationary donor stripe."""
import json

from support_handoff import OUT, ROOT, Engine, NATIVE_ID, save, surface


def main():
    starter = json.loads((ROOT/"studies/artist-oil.json").read_text())
    # This archived comparison uses the original effective-timestamp cutoff.
    starter["wet_rework"].pop("drying_clock", None)
    rows = []
    for enabled, intervals, lifetimes in ((False,1,13), (True,1,13), (True,13,13), (True,1,26)):
        doc = starter.copy()
        if not enabled:
            doc.pop("leveling")
        with Engine(doc) as brush:
            for action in doc["actions"][:3]:
                brush.apply(action)
            for _ in range(intervals):
                brush.apply(dict(op="wait", seconds=lifetimes*doc["open_seconds"]/intervals))
            area = 1/brush.pixels_per_unit**2
            wet = surface(brush, "mobile_tracer")
            row = dict(leveling=enabled, steps=intervals, open_times=lifetimes,
                       wet=area*wet.sum(dtype=float), max_wet=float(wet.max()),
                       bound=area*surface(brush, "bound_tracer").sum(dtype=float))
            for action in doc["actions"][3:5]:
                brush.apply(action)
            row["gross_blue_pickup"] = brush.stats()["tracer"]["last_picked_up"]
            assert row["gross_blue_pickup"] <= row["wet"] + 1e-7
            if not enabled or lifetimes == 26:
                assert row["wet"] == row["gross_blue_pickup"] == 0
            rows.append(row)
    save(OUT/"aged-inventory.json", dict(kernel=NATIVE_ID, rows=rows))


if __name__ == "__main__":
    main()
