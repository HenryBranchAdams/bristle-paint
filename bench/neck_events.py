"""Identify extended contact-neck closures with actual adjacent direct deposit."""
import argparse
import json
from pathlib import Path

import numpy as np

from contact_delivery import gesture, start
from live_squeeze import EVENT
from neck_trial import direct_width, fixture, instrument
from oil_sheet_reference import PHASES, interval
from support_handoff import check_ledger
from wet_tile import Engine, NATIVE_ID
from wipe_delivery import frame


def closure_events(poses, observed, states, tape, width):
    times = observed[:, 0]
    positions = np.interp(times, poses[:, 0], poses[:, 1])
    span = tuple(round(poses[k, 1]) for k in (0, -1))
    left, right = interval(span, PHASES["body"])
    mask = (positions >= left) & (positions < right)
    times = times[mask]
    positions = positions[mask]
    connected = observed[mask, 1:].astype(bool)
    states = states[mask]
    supported = np.isin(states[:, :, 4], (1., 3.))
    direct = tape[tape["kind"] == 1]
    mass_times, ids = np.unique(direct["ms"], return_inverse=True)
    bristle_count = connected.shape[1]
    masses = np.bincount(direct["first_hair"] * len(mass_times) + ids,
                         weights=direct["volume"], minlength=bristle_count * len(mass_times))
    masses = masses.reshape(bristle_count, len(mass_times))
    long_bouts = []
    for bristle in range(bristle_count):
        closed = ~connected[:, bristle]
        boundaries = np.flatnonzero(np.diff(np.r_[False, closed, False]))
        for a, b in zip(boundaries[::2], boundaries[1::2]):
            if a == 0 or b == len(connected) or not supported[a:b, bristle].all():
                continue
            distance = positions[b] - positions[a]
            if distance < width * .1:
                continue
            radius = .12 * width
            before = int(np.searchsorted(positions, positions[a] - radius))
            after = min(len(positions) - 1, int(np.searchsorted(positions, positions[b] + radius)))
            if before == a or after == b:
                continue
            begin, off, on, end = np.searchsorted(mass_times, times[[before, a, b, after]])
            lead = float(masses[bristle, begin:off].sum() / (positions[a] - positions[before]))
            cut = float(masses[bristle, off:on].sum() / distance)
            resume = float(masses[bristle, on:end].sum() / (positions[after] - positions[b]))
            neighbors = range(max(0, bristle - 5), min(bristle_count, bristle + 6))
            live_neighbors = [
                k for k in neighbors
                if k != bristle and connected[a:b, k].all() and supported[a:b, k].all()
                and masses[k, off:on].sum() > .001
            ]
            qualified = min(lead, resume) > .001 and cut < .3 * min(lead, resume) and bool(live_neighbors)
            bout = dict(bristle=bristle, distance_widths=distance / width,
                        interval_ms=[float(times[a]), float(times[b])],
                        lead=lead, closed=cut, resume=resume,
                        printing_neighbors=live_neighbors, qualified=qualified)
            if qualified:
                # Attribute the direct paint in the middle half of the closed
                # track to the closed hair or to other hairs, over its full history.
                fit = states[:, bristle, 2:6]
                center_a, center_b = fit[a, 0], fit[b, 0]
                x0 = center_a + .25 * (center_b - center_a)
                x1 = center_a + .75 * (center_b - center_a)
                across = (direct["x"] + .5 >= x0) & (direct["x"] + .5 < x1)
                patch = direct[across]
                center_y = np.interp(patch["x"] + .5, fit[a:b + 1, 0], fit[a:b + 1, 1])
                radius = float(np.median(fit[a:b + 1, 3]))
                patch = patch[np.abs(patch["y"] + .5 - center_y) <= .35 * radius]
                own = float(patch["volume"][patch["first_hair"] == bristle].sum())
                others = float(patch["volume"][patch["first_hair"] != bristle].sum())
                bout["same_lane_direct_by_closed_hair"] = own
                bout["same_lane_direct_by_other_hairs"] = others
            long_bouts.append(bout)
    return long_bouts


def run(args):
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with instrument(args.fine) as lib:
        doc, load, target = fixture("prepared", args.grid)
        width = doc["brushes"]["flat"]
        result = {}
        for case in args.case:
            with Engine(doc) as brush:
                start(brush, load, case, target)
                lib.bp_trial_direct_width(brush.handle, args.direct_width)
                hair_count = len(brush.tip_profile("flat"))
                result[case] = []
                for move in doc["actions"][1:4]:
                    action = gesture(move, .32)
                    observations = []
                    states = []
                    blocks = []

                    def observe(ms):
                        data = np.empty(hair_count)
                        lib.bp_trial_neck_state(brush.handle, brush.brushes["flat"], data)
                        observations.append(np.r_[ms, data])
                        states.append(frame(brush).copy())

                    lib.bp_trial_neck(brush.handle, args.mode, args.arm, args.length, args.closed)
                    brush.apply(action, observer=observe, interval_ms=1,
                                transfer_sink=lambda block: blocks.append(bytes(block)))
                    check_ledger(brush)
                    bouts = closure_events(np.asarray(action["points"]), np.asarray(observations),
                                           np.asarray(states), np.frombuffer(b"".join(blocks), EVENT), width)
                    result[case].append(bouts)
                    print(case, len(bouts), sum(item["qualified"] for item in bouts), flush=True)
    parameters = dict(mode=args.mode, arm=args.arm, neck_length_um=args.length,
                      closed_gain=args.closed, direct_width=args.direct_width, pressure=.32)
    report = dict(kernel=NATIVE_ID, finer=args.fine, grid=args.grid, parameters=parameters, cases=result)
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--arm", type=float, default=.9)
    parser.add_argument("--length", type=float, default=12)
    parser.add_argument("--closed", type=float, default=.2)
    parser.add_argument("--mode", type=int, default=3, choices=(2, 3))
    parser.add_argument("--direct-width", type=direct_width, default=1.)
    parser.add_argument("--case", nargs="+", choices=("Wipe left", "Loaded"),
                        default=("Wipe left", "Loaded"))
    parser.add_argument("--fine", action="store_true")
    parser.add_argument("--grid", action="store_true")
    run(parser.parse_args())
