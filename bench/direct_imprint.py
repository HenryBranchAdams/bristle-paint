"""Compare the untreated direct deposit width with a narrower imprint and the wet-neck trial."""
import argparse
import json
from hashlib import sha256
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from contact_delivery import gesture, start
from flick_loading import stocks
from group_release_replay import profile
from lift_gesture_replay import receiver_actions
from material_grid import regrid
from neck_trial import fixture, instrument, view
from support_handoff import check_ledger
from terminal_lift import trace, routes
from wet_tile import Engine, ROOT
from track_reference import interruption

ARMS = {"Stock": (1., 0), "Narrow direct deposit": (.60, 0),
        "Interrupted tip supply": (1., 3), "Narrow and interrupted": (.60, 3)}
BUNDLE_ARMS = {"Stock": (1., 0), "Individual connection": (.60, 3), "Bundle connection": (.60, 4)}


def check_wet(output):
    original = json.loads((ROOT / "studies/artist-flat.json").read_text())
    original.pop("leveling")
    profile(original)
    rows = {}
    for name, pitch, refine_motion in (("standard", 4, False), ("half-movement", 4, True), ("25um", 8, False)):
        d = regrid(original, pitch) if pitch != 4 else original
        common = None
        rows[name] = {}
        with instrument(refine_motion) as lib:
            for candidate, (lateral_scale, mode) in ARMS.items():
                with Engine(d) as brush:
                    for action in d["actions"][:4]:
                        brush.apply(action)
                    shared = tuple(sha256(value).hexdigest() for value in (brush.pixels()[2], brush.surface("amount"),
                                   brush.surface("tracer"), brush.hair_states("flat")))
                    if common is None:
                        common = shared
                    assert common == shared
                    lib.bp_trial_direct_width(brush.handle, lateral_scale)
                    summaries = []
                    for step, action in enumerate((d["actions"][4], *receiver_actions(d))):
                        if step:
                            before = np.asarray(brush.surface("amount")).reshape(brush.height, brush.width)
                        lib.bp_trial_neck(brush.handle, mode, .99, 3., .2)
                        tape = trace(brush, action, None)
                        if step:
                            assert not before[tape["y"], tape["x"]].any()
                        _, residual = check_ledger(brush)
                        stats = brush.stats()
                        summary = stats["last_stroke"]
                        assert abs(float(tape["volume"][tape["kind"] > 0].sum()) - summary["deposited"]) < .002
                        summaries.append(dict(deposit=summary["deposited"], displacement=summary["displaced_volume"],
                                              tagged_pickup=stats["tracer"]["last_picked_up"],
                                              tagged_print=stats["tracer"]["last_deposited"],
                                              route_donor=routes(tape)["donor"], balance=residual))
                    rows[name][candidate] = dict(common_state=shared, steps=summaries)
        print("Wet", name, flush=True)
    (output / "wet.json").write_text(json.dumps(rows, indent=2) + "\n")


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    if args.wet:
        check_wet(args.output)
        return
    arms = BUNDLE_ARMS if args.bundle else ARMS
    report = {}
    for sampling in args.sampling:
        with instrument(sampling == "half-movement") as lib:
            doc, load, target = fixture("prepared", sampling == "25um")
            width = doc["brushes"]["flat"]
            report[sampling] = {}
            pressure = .32
            for case in ("Loaded", "Wipe left"):
                report[sampling][case] = {}
                native = {}
                scale = None
                first = None
                for name, (lateral_scale, mode) in arms.items():
                    with Engine(doc) as brush:
                        start(brush, load, case, target)
                        lib.bp_trial_direct_width(brush.handle, lateral_scale)
                        if first is None:
                            first = stocks(brush)
                        else:
                            np.testing.assert_array_equal(stocks(brush), first)
                        pulls, images = [], []
                        for move in doc["actions"][1:4]:
                            action = gesture(move, pressure)
                            lib.bp_trial_neck(brush.handle, mode, .99, 3., .2)
                            brush.apply(action)
                            stats = brush.stats()["last_stroke"]
                            _, ledger = check_ledger(brush)
                            rgb, body = view(brush, action, width)
                            if scale is None:
                                scale = float(np.quantile(body, .95))
                            scaled = (body / scale).T
                            events = interruption(scaled, np.isfinite(scaled), width, .65)
                            pulls.append(dict(gross=stats["deposited"], breaks=events["breaks"], resumed=events["break_then_resume"],
                                              high_sites=int((scaled >= .65).sum()), balance_error=ledger))
                            images.append(rgb)
                        report[sampling][case][name] = pulls
                        native[name] = images
                if sampling == "standard":
                    height,w,_ = native["Stock"][0].shape
                    board = Image.new("RGB", (w, (height*3+18)*len(native)), "#f8f3e7")
                    draw = ImageDraw.Draw(board)
                    offset=0
                    for name, images in native.items():
                        draw.text((5,offset+3), name, fill="black")
                        offset +=18
                        for img in images:
                            board.paste(Image.fromarray(img),(0,offset))
                            offset+=height
                    board.save(args.output / f"{case.lower().replace(' ', '-')}.png")
                print(sampling, case, {a: [(round(x['gross'], 2), x['breaks'], x['resumed']) for x in p] for a,p in report[sampling][case].items()}, flush=True)
    (args.output / "measurements.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sampling", nargs="+", default=["standard", "half-movement", "25um"])
    comparison = parser.add_mutually_exclusive_group()
    comparison.add_argument("--wet", action="store_true", help="test the wet crossing and two prints")
    comparison.add_argument("--bundle", action="store_true", help="compare an individual and shared connection in the clean pulls")
    parser.add_argument("--output", type=Path, required=True)
    run(parser.parse_args())
