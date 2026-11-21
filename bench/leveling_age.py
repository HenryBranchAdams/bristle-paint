"""Track one blue stripe from deposition through a rest, crossing and two clean prints."""
import hashlib
import json

from support_handoff import ROOT, Engine, NATIVE_ID, check_ledger, save, surface

OUT = ROOT / "outputs/paint-physics/evidence/leveling-age"


def trial(starter, clock, leveling, open_times, intervals):
    doc = dict(starter, wet_rework=dict(starter["wet_rework"]))
    doc["wet_rework"].pop("drying_clock", None)
    if clock == "deposition":
        doc["wet_rework"]["drying_clock"] = clock
    if not leveling:
        doc.pop("leveling")
    with Engine(doc) as brush:
        for action in doc["actions"][:3]:
            brush.apply(action)
        if open_times:
            for _ in range(intervals):
                brush.apply(dict(op="wait", seconds=open_times*doc["open_seconds"]/intervals))
        def amount(name):
            return float(surface(brush, name).sum(dtype=float))/brush.pixels_per_unit**2
        held, error = check_ledger(brush)
        assert held == 0
        blue = amount("tracer")
        wet = amount("mobile_tracer")
        bound = amount("bound_tracer")
        ridge_volume = brush.stats().get("leveling", {}).get("volume_across_faces", 0)
        for action in doc["actions"][3:5]:
            brush.apply(action)
        gross = brush.stats()["tracer"]["last_picked_up"]
        held, crossing_error = check_ledger(brush)
        at_lift = held
        errors = [error, crossing_error]
        prints = []
        for action in doc["actions"][5:7]:
            brush.apply(action)
            remaining, error = check_ledger(brush)
            prints.append(held-remaining)
            held = remaining
            errors.append(error)
        assert gross <= wet+1e-6 and min(prints) >= -1e-9
        return dict(clock=clock, leveling=leveling, open_times=open_times, intervals=intervals,
                    total_blue=blue, mobile_blue=wet, bound_blue=bound, gross_pickup=gross,
                    blue_at_lift=at_lift, clean_prints=prints, blue_after_prints=held,
                    max_ledger_error=max(errors), leveling_volume=ridge_volume,
                    final_rgb_sha256=hashlib.sha256(brush.pixels()[2]).hexdigest(),
                    final_depth_sha256=hashlib.sha256(surface(brush,"amount").tobytes()).hexdigest())


def main():
    starter = json.loads((ROOT/"studies/artist-oil.json").read_text())
    rows = []
    for enabled, wait, intervals in ((False,13,1), (True,0,1), (True,.5,1), (True,5,1),
                                     (True,11.99,1), (True,12,1), (True,13,1), (True,13,13)):
        before, after = [trial(starter, clock, enabled, wait, intervals)
                         for clock in ("legacy", "deposition")]
        rows.extend((before,after))
        if wait <= 5:
            for key in ("mobile_blue","blue_at_lift","clean_prints","final_depth_sha256","final_rgb_sha256"):
                assert before[key] == after[key], (wait, key)
        if wait >= 12:
            assert after["mobile_blue"] == after["gross_pickup"] == after["blue_at_lift"] == 0
            assert after["clean_prints"] == [0,0]
        if enabled and wait == 13:
            assert before["mobile_blue"] > 0 and before["gross_pickup"] > 0
    save(OUT/"stripe.json", dict(kernel=NATIVE_ID, open_seconds=starter["open_seconds"], rows=rows))


if __name__ == "__main__":
    main()
