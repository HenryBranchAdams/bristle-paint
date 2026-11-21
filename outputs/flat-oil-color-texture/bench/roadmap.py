"""Run the established A–F gestures through the color-reference engine on measured cotton."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent"))
import engine
sys.path.insert(1, str(ROOT.parent / "flat-oil-curvature/bench"))
from series import GROUND, coupons, run, save, settings

CASES = ("wet", "skim", "absent", "wipe", "set")
GROUPS = ("pulls", "depletion", "rest", "landings")


def landings(folder, scale):
    configured = settings("graph", "faces")
    coupons.SETTINGS = configured
    record = dict(kernel=engine.NATIVE_ID, scale=scale, settings=configured, cases={})
    with np.load(GROUND / "evidence/cotton-grounds.npz") as source:
        bare = source["plain_relief_um"]
    for case in CASES:
        path = folder / f"landing-{case}.json"
        if path.is_file():
            entry = json.loads(path.read_text())
        else:
            entry = dict(kernel=engine.NATIVE_ID, scale=scale, settings=configured,
                         case=case, stages=coupons.two_landings(bare, scale, case))
            save(path, entry)
        if (entry["kernel"], entry["scale"], entry["settings"], entry["case"]) != (
                engine.NATIVE_ID, scale, configured, case):
            raise ValueError(f"{path} belongs to a different run")
        record["cases"][case] = entry["stages"]
    save(folder / f"landings-{scale}x.json", record)


def configure_document():
    original_document = coupons.document

    def document(*args, **kwargs):
        study = original_document(*args, **kwargs)
        study["footprint"] = "cell_integral"
        if "ground_map" in study["canvas"]:
            study["canvas"]["ground_map"]["contact_sampling"] = "source_area"
        return study

    coupons.document = document


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scales", nargs="+", type=int, choices=(1, 2, 4), required=True)
    parser.add_argument("--groups", nargs="+", choices=GROUPS, default=GROUPS)
    args = parser.parse_args()
    assert engine.ROOT == ROOT / "agent" and coupons.Engine is engine.Engine
    configure_document()
    for scale in args.scales:
        folder = ROOT / "evidence/roadmap" / f"{scale}x"
        folder.mkdir(exist_ok=True, parents=True)
        for group in args.groups:
            print(f"{engine.NATIVE_ID} {scale}x {group}", flush=True)
            if group == "landings":
                landings(folder, scale)
            else:
                run(folder, group, scale, "graph", "faces")


if __name__ == "__main__":
    main()
