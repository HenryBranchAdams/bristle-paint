"""Measure whether dry gaps should stop pressure relay inside a loaded footprint."""
import argparse
import ctypes as ct
from hashlib import sha256
from pathlib import Path

import numpy as np

import contact_audit as audit
import coated_refill
from engine import NATIVE_ID
from pair_sweep import run
from relief_displacement import kernel
from rework_trials import ROOT, save
from shoreline_contact import read_study

ARMS = (("Oil-fast", False), ("Dry cells stop pressure", True))
SOUND = ROOT / "outputs/paint-physics/evidence/coated-refill/The Last Light on the Sound.study.json.gz"

FLAG = "static bool stop_at_dry_contact=false;"
FIRST_INCLUDE = '#include "pressure_rim.hpp"'
DRY_EDGE = "            field.dry_edge[k]=wet<=0 && current_patch.at(x,y)==0;"
RULE = "            if (stop_at_dry_contact && wet<=0) field.dry_edge[k]=true;"
ABI = 'extern "C" void trial_stop_at_dry_contact(int on) { stop_at_dry_contact=on!=0; }'


def controls(lib):
    rows = []
    for bounded in (False, True):
        lib.trial_stop_at_dry_contact(bounded)
        for scale in (1, 2, 4):
            for steps in (1, 8, 32):
                buffer = (ct.c_double*8)()
                lib.trial_puddle(scale, steps, buffer, None)
                assert max(abs(v) for v in buffer[-2:]) < 2e-5
                rows.append(dict(trial="plate", terminal_dry_contact=bounded, scale=scale, steps=steps,
                                 **dict(zip(("amount", "expected_radius", "radius_99", "past_front",
                                             "past_plate", "overfull", "volume_error", "donor_error"), buffer))))
        for film in ("wet", "wet and fed", "dry and fed"):
            for steps in (24, 96, 384):
                stats, _, _ = run(lib, "overlap", film, steps, "after")
                rows.append(dict(trial="overlap", terminal_dry_contact=bounded, **stats))
        single, single_map, _ = run(lib, "single", "wet", 96, "after")
        duplicate, duplicate_map, _ = run(lib, "duplicate", "wet", 96, "after")
        np.testing.assert_array_equal(single_map, duplicate_map)
        hold, _, _ = run(lib, "hold", "wet", 96, "after")
        for stats in (single, duplicate, hold):
            rows.append(dict(trial=stats["geometry"], terminal_dry_contact=bounded, **stats))
    return rows


def configure(brush, step, bounded):
    brush.lib.bp_audit_contact_step(brush.handle, step)
    brush.lib.trial_stop_at_dry_contact(bounded)


def painting(lib, output):
    doc = read_study(SOUND)
    coated_refill.setup(doc)
    prefix = 120
    doc["actions"] = doc["actions"][:prefix + 3]
    # Tag the dark paint already under the three lighter passes.
    doc["actions"][112]["tracer"] = 1
    result = {}
    for step in (1., .5):
        lib.trial_stop_at_dry_contact(False)
        crop = (175, 160, 223, 53)
        result[f"{step:g}"] = coated_refill.compare(
            doc, prefix, crop, step, output / f"painting-{step:g}.png",
            ARMS, configure=configure, compare_pixels=True)
    save(output / "painting.json", dict(kernel=NATIVE_ID, arms=ARMS,
                                         fixture=SOUND.name, fixture_sha256=sha256(SOUND.read_bytes()).hexdigest(),
                                         results=result))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", choices=("controls", "clean", "wet", "painting"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    source = Path(__file__).with_name("pair_sweep.cpp").read_text()
    hooks = [(FIRST_INCLUDE, FIRST_INCLUDE + "\n" + FLAG), (DRY_EDGE, DRY_EDGE + "\n" + RULE)]
    with kernel(source + audit.ABI + ABI, [*audit.HOOKS, *hooks]) as lib:
        audit.bind(lib)
        double_array = np.ctypeslib.ndpointer(np.float64, flags="C_CONTIGUOUS")
        lib.pair_sweep.argtypes = [ct.c_int]*4 + [double_array]*2
        lib.pair_sweep.restype = None
        lib.trial_stop_at_dry_contact.argtypes = [ct.c_int]
        lib.trial_stop_at_dry_contact.restype = None
        if args.trial == "controls":
            save(args.output / "controls.json", dict(kernel=NATIVE_ID, results=controls(lib)))
        elif args.trial == "painting":
            painting(lib, args.output)
        else:
            compare = coated_refill.clean if args.trial == "clean" else coated_refill.wet
            compare(args.output, ARMS, coated_refill.SAMPLES, configure=configure)


if __name__ == "__main__":
    main()
