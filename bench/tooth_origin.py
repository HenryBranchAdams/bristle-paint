"""Shift the normal-coordinate origin while holding smooth brush clearance fixed."""

import argparse
import ctypes as ct
import hashlib
from pathlib import Path

import numpy as np

from contact_delivery import gesture, start
from flick_loading import stocks
from live_squeeze import EVENT
from relief_displacement import kernel
from second_pull import image_at, study
from support_handoff import check_ledger
from wet_tile import Engine, NATIVE_ID, ROOT, save
from wipe_delivery import frame

OUT = ROOT / "outputs/paint-physics/evidence/painted-surfaces/origin.json"
CASES = (("Even", .20, .20), ("Wipe left", .36, .58), ("Loaded", .86, .58))
PRELUDE = "static double origin_shift=0.; static bool normalize_tooth=false;\n"
HOOKS = [
    ("struct Tables {", PRELUDE + "struct Tables {"),
    ("firm_surface_um(cells[x], float(time)) / full_indent_um",
     "(firm_surface_um(cells[x], float(time)) - origin_shift) / full_indent_um"),
    ("cell.ground_um / indentation", "(double(cell.ground_um)-origin_shift) / indentation"),
    ("                a.nominal_approach = -gap;",
     "                gap += float(origin_shift / full_indent_um);\n                a.nominal_approach = -gap;"),
    ("unit(float(.5 + free_surface_um(c) / full_indent_um))",
     "unit(float(.5 + (free_surface_um(c)-(normalize_tooth ? origin_shift : 0.)) / full_indent_um))"),
]
ABI = """
extern "C" void trial_origin(double shifted, bool remove) {
    origin_shift=shifted;
    normalize_tooth=remove;
}
"""


def digest(samples):
    return hashlib.sha256(samples.tobytes()).hexdigest()


def run(wipe, amount, peak, shift, correct):
    doc, _ = study(.86, "smooth")
    doc.pop("leveling")
    doc["wet_rework"]["squeeze_depth"] = 0.
    ground = doc["canvas"]["ground_map"]
    ground["datum_um"] -= shift
    load, action = doc["actions"][:2]
    rect = (0, 0, 300, 100)
    with Engine(doc) as brush:
        assert np.all(np.asarray(brush.surface("ground_um", rect)) == shift)
        brush.apply(dict(load, amount=amount))
        target = stocks(brush).sum()
    with Engine(doc) as brush:
        start(brush, load, wipe, target)
        observations, blocks = [], []

        def record(ms):
            if 50 <= ms < 300:
                observations.append(frame(brush).copy())

        brush.apply(gesture(action, peak), observer=record, interval_ms=2,
                    transfer_sink=lambda block: blocks.append(bytes(block)))
        stats = brush.stats()
        _, error = check_ledger(brush)
        tape = np.frombuffer(b"".join(blocks), EVENT)
        gross = stats["last_stroke"]["deposited"]
        np.testing.assert_allclose(tape["volume"][tape["kind"] > 0].sum(), gross, atol=.002, rtol=0.)
        poses = np.stack(observations)[:, :, 2:6]
        contacts = poses[:, :, 2]
        kinds, counts = np.unique(contacts, return_counts=True)
        field = np.asarray(brush.surface("amount", rect)).reshape(rect[3], rect[2]).copy()
        row = dict(
            wipe=wipe, amount=amount, peak=peak, shift=shift, correct=correct, gross=gross,
            direct=float(tape["volume"][tape["kind"] == 1].sum()),
            states=dict(zip(kinds.tolist(), counts.tolist())),
            support_kind_sha=digest(contacts), support_pose_sha=digest(poses),
            material_sha=digest(field), rgb_sha=digest(image_at(brush, rect)),
            balance=error, center_mean_um=float(field[32:69, 76:208].mean() * ground["paint_unit_um"]),
        )
        return row, field, poses


def measure():
    rows = []
    with kernel(ABI, HOOKS) as lib:
        lib.trial_origin.argtypes = [ct.c_double, ct.c_bool]
        lib.trial_origin.restype = None
        for wipe, amount, peak in CASES:
            lib.trial_origin(0., False)
            original, base, base_poses = run(wipe, amount, peak, 0., False)
            original["against_original"] = dict(max_um=0., average_um=0., changed_cells=0, max_pose_px=0.)
            rows.append(original)
            for shift in (125., -125.):
                for correct in (False, True):
                    lib.trial_origin(shift, correct)
                    row, field, poses = run(wipe, amount, peak, shift, correct)
                    delta = np.abs(field.astype(float) - base)
                    residual = dict(max_um=float(delta.max() * 40), average_um=float(delta.mean() * 40),
                                    changed_cells=int((delta > 0).sum()),
                                    max_pose_px=float(np.abs(poses - base_poses).max()))
                    row["against_original"] = residual
                    assert row["support_kind_sha"] == original["support_kind_sha"]
                    if correct:
                        assert row["gross"] == original["gross"] and row["rgb_sha"] == original["rgb_sha"]
                        assert residual["max_um"] < .0001 and residual["max_pose_px"] < .00002
                    rows.append(row)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    args = parser.parse_args()
    rows = measure()
    save(args.output, dict(
        kernel=NATIVE_ID,
        method="Pressure displacement and resting flow are disabled. Raise or lower the smooth ground and "
               "brush together in support-normal coordinates. Compensate both the nominal tip approach and "
               "the bare and firm bed readouts. The corrected arm also cancels the shift in surface tooth, "
               "keeping the existing film thickness in that calculation. Contact observations use 2 ms "
               "spacing in the 50–300 ms window.",
        rows=rows,
    ))


if __name__ == "__main__":
    main()
