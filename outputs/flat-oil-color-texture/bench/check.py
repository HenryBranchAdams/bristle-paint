"""Check matched renders and measure how much donor color prints beyond the yellow stripe."""
import argparse
import hashlib
import json
import sys

import numpy as np
from PIL import Image

from render import PREVIOUS, ROOT, SCALE


def region(bounds):
    x, y, right, bottom = (n * SCALE for n in bounds)
    return np.s_[y:bottom, x:right]


def check(version):
    folder = ROOT / "evidence" / version
    receipt = json.loads((folder / "receipt.json").read_text())
    base = json.loads((ROOT / "evidence/baseline/receipt.json").read_text())
    for name, mark in receipt["marks"].items():
        for field in ("study_sha256", "ground_sha256", "supplied"):
            assert mark[field] == base["marks"][name][field], (name, field)
        assert abs(mark["balance_error"]) < 4e-6 * mark["supplied"]
        with np.load(folder / (name + ".npz")) as state:
            assert all(np.isfinite(state[k]).all() and state[k].min() >= -1e-6 for k in state)

    # Both color bands have a say in this statistic even if the painted ridges
    # move slightly. Keep the rectangular sample and occupancy gate fixed.
    core = region((116, 110, 270, 160))
    rgb = np.asarray(Image.open(folder / "loaded-pull.png"), dtype=float)[core]
    with np.load(folder / "loaded-pull.npz") as state:
        covered = state["amount"][core] > .1
    blue = np.median(rgb[covered], axis=0).tolist()

    tail = region((401, 59, 559, 98))
    with np.load(folder / "dry-tail.npz") as state:
        amount = state["amount"][tail]
        empty_fraction = float(np.mean(amount == 0))
        # Median transverse length of a deposited run, measured in material units.
        widths = []
        for column in (amount > .08).T:
            edges = np.flatnonzero(np.diff(np.r_[False, column, False]))
            widths.extend((edges[1::2] - edges[::2]) / SCALE)

    sys.path.insert(0, str((PREVIOUS if version == "baseline" else ROOT) / "agent"))
    import engine
    assert engine.NATIVE_ID == receipt["kernel"]
    doc = json.loads((ROOT / "studies/wet-crossing.json").read_text())
    with engine.Engine(doc) as e:
        def plane(name):
            return np.asarray(e.surface(name), dtype=float).reshape(e.height, e.width)

        for action in doc["actions"][:-1]:
            if action["op"] == "load" and action["brush"] == "donor":
                action = dict(action, tracer=1)
            e.apply(action)
        before = plane("amount")
        e.apply(doc["actions"][-1])
        after = plane("amount")
        yellow = plane("tracer")
        assert hashlib.sha256(engine.png(e.pixels())).hexdigest() == receipt["marks"]["wet-crossing"]["image_sha256"]
        with np.load(folder / "wet-crossing.npz") as state:
            assert np.array_equal(state["amount"], after)
        inventory = e.stats()["tracer"]
        err = inventory["supplied"] - inventory["wiped"] - sum(inventory["on_brushes"].values()) - yellow.sum() / SCALE**2
        assert abs(err) < 4e-6 * inventory["supplied"]

    # Sample clean canvas beyond every touched cell of both foundation passes.
    wake = region((280, 75, 320, 128))
    assert before[wake].max() == 0
    assert yellow[wake].sum() > 0
    painted = after[wake] > .08
    donor_share = yellow[wake][painted] / after[wake][painted]
    results = {
        "loaded_window_xyxy_material_units": [116, 110, 270, 160],
        "loaded_median_srgb_8bit": blue,
        "dry_window_xyxy_material_units": [401, 59, 559, 98],
        "dry_completely_unpainted_fraction": empty_fraction,
        "dry_median_cross_track_width_material_units": float(np.median(widths)),
        "crossing_clean_wake_xyxy_material_units": [280, 75, 320, 128],
        "yellow_volume_in_clean_wake": float(yellow[wake].sum() / SCALE**2),
        "yellow_mass_fraction_in_painted_wake_median_and_p90": np.percentile(donor_share, [50, 90]).tolist(),
        "painted_wake_area_majority_yellow_fraction": float(np.mean(donor_share > .5)),
        "painted_wake_area_below_10pct_yellow_fraction": float(np.mean(donor_share < .1)),
        "yellow_balance_error": err,
        "tagged_crossing_reproduces_entire_untagged_image_and_height_field": True,
    }
    (folder / "checks.json").write_text(json.dumps(results, indent=2) + "\n")
    print(version, json.dumps(results))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", choices=["baseline", "revised"])
    check(parser.parse_args().version)
