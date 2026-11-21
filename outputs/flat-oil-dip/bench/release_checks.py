"""Compare a 15 percent exterior dose with two robot tracks and three weighed flat brushes."""
import json
import numpy as np
from preparation import FEED, OUT, SETTINGS, donor_selection, engine, experiment
from independent import physical_release, robot_depletion


def run():
    fraction = donor_selection()
    source = json.loads((FEED/"evidence/four-pull-result.json").read_text())
    old = source["modes"]["after"]
    observed = {k:np.asarray(a) for k,a in source["photographed_profiles"].items()}
    protocol = json.loads((experiment.PHYSICS/"bench/robot-depletion-protocol.json").read_text())
    feed = json.loads((FEED/"evidence/development.json").read_text())["selected"]
    _,raw,stock = robot_depletion.proxy(protocol,study_settings=dict(brush_feed=feed,wet_exchange="coated_contact"),
                                        relative=False,coat_fraction=fraction)
    profile = robot_depletion.normalize(raw)
    robot = dict(observed=source["photographed_profiles"],before=old,after=dict(
        absolute_entry=float(raw[0,:2].mean()),raw_profile=raw.tolist(),relative_profile=profile.tolist(),
        stocks_remaining=stock,relative_means=profile.mean(axis=1).tolist(),
        held_lanes_mae={k:float(np.abs(profile[1:]-v[1:]).mean()) for k,v in observed.items()}))
    old = json.loads((FEED/"evidence/discharge-fit.json").read_text())
    measured = json.loads((physical_release.HERE/"release-protocol.json").read_text())["flat"]
    _,heads = physical_release.flat_table(measured)
    feed = SETTINGS["by_brush"]["donor"]
    cases = old["measurements"][str(feed["wet_length_widths"])]
    weighed = []
    for name, group in cases.items():
        for case in group["scenarios"]:
            _,obs = physical_release.retrace(heads[name],case["travel_widths"],case["pressure"],measured["native_sensitivity"],
                          study_settings=dict(brush_feed=feed,wet_exchange="coated_contact"),coat_fraction=fraction)
            np.testing.assert_allclose(obs["brush_g_after_load_and_each_pass"][0],group["charge_g"],rtol=3e-6)
            weighed.append(dict(brush=name,charge_g=group["charge_g"],observed_g=group["observed_release_g"],
                               before_g=case["released_g"],after_g=obs["canvas_g_after_load_and_each_pass"][-1],
                               pressure=case["pressure"],travel_widths=case["travel_widths"],balance_mg=obs["peak_abs_balance_error_mg"]))
    experiment.save(OUT/"independent-release.json",dict(kernel=engine.NATIVE_ID,fraction=fraction,robot=robot,weighed=weighed))


if __name__=="__main__":
    run()
