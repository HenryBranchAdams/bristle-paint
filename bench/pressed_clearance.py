"""Compare endpoint and swept clearance on a tagged pressed return."""
import argparse
import ctypes as ct
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from local_return import EXPORT, HOOKS, OUT, bind, kernel
from material_grid import regrid
from regression import cli, decode_engine_png
from return_color import impression
from return_contact import TURN, geometry, path
from support_handoff import check_ledger, surface
from wet_tile import Engine, NATIVE_ID, baseline, save
from live_squeeze import EVENT

EVIDENCE = OUT / "swept-clearance"
REFINEMENT = (("sweep / .72", "sweep / .36"), ("travel / .78f", "travel / .39f"))
RULES = {
    "starter": (False, 0, -1),
    "60 ms": (True, 0, 60),
    "endpoint": (True, 0, -1),
    "swept tips": (True, 1 | 4 | 8, -1),
    "swept and pinned": (True, 1 | 2, -1),
}
WHOLE = (64, 29, 228, 150)
DETAIL = (100, 63, 165, 110)
BAND = (316, 210, 376, 222)


def loads(doc):
    return [dict(action, amount=.72, range=span, tracer=0) for action, span in
            zip((doc["actions"][0], doc["actions"][3]), ([0, .5], [.5, 1]))]


def turn(gesture):
    _, _, stroke = path(20, False, offset=0 if gesture == "straight" else -18,
                         straight=gesture == "straight")
    if gesture == "lift":
        points = stroke["points"]
        # Keep the same outward pass, then lift clear before returning.
        stroke["points"] = points[:4] + [
            [252, 155, 95, 0, 90], [264, 155, 95, 0, 90], points[4],
        ] + points[5:]
    if gesture == "lean":
        # A lower-load oblique reversal, with a partial unloading at the apex.
        # Positions and settings are fixed for every rule and movement grid.
        stroke["points"] = [
            [0, 116, 103, .22, 74, 0], [65, 134, 99, .67, 81, 0],
            [198, 155, 95, .63, 94, 0], [TURN, 155, 95, .48, 99, .51],
            [276, 151, 91, .29, 101, .69], [413, 123, 77, .57, 87, 0],
            [474, 112, 78, 0, 82, 0],
        ]
    return stroke


def boundary(doc, state, tracer=0):
    if state == "bare":
        return []
    stroke = dict(op="stroke", brush="flat", points=[
        [0, 147, 35, .18, 0], [52, 147, 40, .63, 0],
        [152, 147, 56, .63, 0], [203, 147, 58, 0, 0],
    ])
    actions = [dict(doc["actions"][0], color="#76863a", amount=.86, tracer=tracer), stroke,
               dict(op="wipe", brush="flat")]
    if state == "set":
        actions.append(dict(op="wait", seconds=13 * doc["open_seconds"]))
    return actions


def hash_arrays(*arrays):
    digest = hashlib.sha256()
    for array in arrays:
        digest.update(array)
    return digest.hexdigest()


def snapshot(brush):
    rgb = np.frombuffer(brush.pixels()[2], np.uint8).reshape(brush.height, brush.width, 3)
    wet_um = surface(brush, "free_surface_um") - surface(brush, "ground_um")
    return rgb, wet_um


def run(lib, doc, gesture, state, rule, *, tag_boundary=False, guard_scale=2, grid=None):
    enable, mask, gap = rule
    actions = boundary(doc, state, int(tag_boundary)) + loads(doc)
    replay = dict(doc, actions=actions + [turn(gesture), impression(304), impression(455)])
    if grid is not None:
        replay = regrid(replay, grid)
    actions = replay["actions"]
    with Engine(replay) as brush:
        lib.trial_arrivals(brush.handle, False)
        lib.trial_guard_scale(brush.handle, guard_scale)
        lib.trial_guard_parts(brush.handle, mask)
        lib.trial_return(brush.handle, False, True, gap)
        for action in actions[:-3]:
            brush.apply(action)
        before_return = surface(brush, "amount")
        prefix = []

        def at_turn(ms):
            if ms == TURN:
                rgb, relief = snapshot(brush)
                amount = surface(brush, "amount")
                prefix.append(hash_arrays(rgb, relief, amount, brush.hair_states("flat")))
                if tag_boundary:
                    tagged = brush.stats()["tracer"]["supplied"]
                    lib.trial_record_clearance(brush.handle)
                    check_ledger(brush)
                else:
                    tagged = lib.trial_tag_active_pass(brush.handle)
                    brush.tracer_in_use = True
                    assert tagged > 0 and check_ledger(brush)[0] == 0
                after_rgb, after_relief = snapshot(brush)
                assert prefix[-1] == hash_arrays(after_rgb, after_relief, surface(brush, "amount"),
                                                 brush.hair_states("flat"))
                prefix.append(tagged)
                lib.trial_return(brush.handle, enable, True, gap)

        blocks = []
        brush.apply(actions[-3], observer=at_turn, interval_ms=.1, transfer_sink=blocks.append)
        assert len(prefix) == 2
        picks = np.frombuffer(b"".join(blocks), dtype=EVENT)
        picks = picks[(picks["kind"] == 0) & (picks["ms"] > TURN)]
        on_boundary = before_return[picks["y"], picks["x"]] > 0
        held, error = check_ledger(brush)
        counts = (ct.c_size_t * 16)()
        lib.trial_read_clearance(brush.handle, counts)
        promotions = lib.trial_promotions(brush.handle)
        prints = []
        images = [snapshot(brush)]
        for action in actions[-2:]:
            before = surface(brush, "amount")
            def clean(data):
                events = np.frombuffer(data, dtype=EVENT)
                assert not before[events["y"], events["x"]].any()
            brush.apply(action, transfer_sink=clean)
            left, residual = check_ledger(brush)
            stats = brush.stats()["tracer"]
            prints.append(stats["last_deposited"] - stats["last_picked_up"])
            assert abs(held - left - sum(prints)) < .001
            error = max(error, residual)
            images.append(snapshot(brush))
        return dict(prefix_sha256=prefix[0], tagged_at_turn=prefix[1], promotions=promotions,
                    total_pickup=float(picks["volume"].sum(dtype=np.float64)),
                    trail_pickup=float(picks["donor"].sum(dtype=np.float64)),
                    pickup_at_boundary=float(picks["volume"][on_boundary].sum(dtype=np.float64)),
                    trail_pickup_at_boundary=float(picks["donor"][on_boundary].sum(dtype=np.float64)),
                    trail_held=held, clean_prints=prints, ledger_error=error,
                    # Evaluation counts, including repeats. Index bits identify
                    # overlap, pinned feet, bridges, and an armed clearance.
                    clearance_evaluations=list(counts)), images


def crop(field, box):
    x, y, right, bottom = box
    return field[y:bottom, x:right]


def difference(shot, reference, box):
    rgb, relief = map(lambda field: crop(field, box), shot)
    old_rgb, old_relief = map(lambda field: crop(field, box), reference)
    drgb = np.abs(rgb.astype(np.int16) - old_rgb)
    dz = relief - old_relief
    return dict(rgb_changed_pixels=int(np.any(drgb, axis=2).sum()), rgb_mean_abs=float(drgb.mean()),
                mean_abs_height_um=float(np.abs(dz).mean()),
                min_height_delta_um=float(dz.min()), max_height_delta_um=float(dz.max()))


def plate(columns, title, *, legend="Relief beside native RGB. Black = 0 µm, white = 100 µm above local ground."):
    panels = (("Whole return", WHOLE, 0), ("Native turn crop", DETAIL, 0),
              ("First print", BAND, 1), ("Second print", (467, 210, 527, 222), 2))
    image = Image.new("RGB", (176 * len(columns), 428), "#f9f6f1")
    labels = ImageDraw.Draw(image)
    labels.text((4, 3), title, fill="black")
    for col, (rule, frames) in enumerate(columns.items()):
        x = 176 * col + 4
        labels.text((x, 21), rule, fill="black")
        y = 42
        for label, box, i in panels:
            labels.text((x, y), label, fill="black")
            rgb, relief = (crop(field, box) for field in frames[i])
            height = np.rint(255 * np.clip(relief / 100, 0, 1)).astype(np.uint8)
            image.paste(Image.fromarray(rgb), (x, y + 15))
            if label != "Whole return":
                image.paste(Image.fromarray(height), (x + rgb.shape[1] + 3, y + 15))
            y += rgb.shape[0] + 18
    labels.text((4, 398), legend, fill="black")
    return image


def public_replay(doc):
    receipts = {}
    cases = ("fresh", "set", "archived-split-load")
    for state in cases:
        if state == "archived-split-load":
            requests = [json.loads(line) for line in (OUT / "split-load.jsonl").read_text().splitlines()]
            actions = [{k: v for k, v in action.items() if k not in ("id", "if_revision")} for action in requests[:-1]]
        else:
            actions = boundary(doc, state) + loads(doc) + [turn("reverse"), impression(304), impression(455)]
            requests = [dict(action, id=f"{state}-{i+1}", if_revision=i) for i, action in enumerate(actions)]
            requests.append(dict(op="quit"))
            (EVIDENCE / f"public-{state}.jsonl").write_text("".join(json.dumps(row) + "\n" for row in requests))
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / f"{state}.sqlite"
            replies = cli("serve", db, "--oil", requests=requests)
            exported = db.with_suffix(".json")
            cli("export", db, exported)
            saved = json.loads(exported.read_text())
            assert saved["actions"] == actions
            pixels = []
            with Engine(saved) as brush:
                for i, action in enumerate(saved["actions"]):
                    brush.apply(action)
                    if action["op"] == "stroke":
                        rgb = brush.pixels()
                        assert decode_engine_png(Path(replies[i+1]["image"]).read_bytes()) == rgb
                        pixels.append(hashlib.sha256(rgb[2]).hexdigest())
                receipts[state] = dict(revision_id=replies[-2]["revision_id"], stroke_sha256=pixels,
                                       final_relief_sha256=hash_arrays(snapshot(brush)[1]))
    return receipts


TAG_EXPORT = """
extern "C" void trial_record_clearance(Engine *e) { e->recording=true; }
extern "C" double trial_tag_active_pass(Engine *e) {
    double total=0;
    for(auto &c:e->canvas) if(c.contact==e->stroke_number && c.pass.amount>0) {
        c.pass.color.tracer=1;
        total+=(double(c.pass.amount)+c.pass_roundoff)*e->cell_area;
    }
    e->supplied_tracer=total;
    e->recording=true;
    return total;
}
"""


def bind_diagnostics(lib):
    bind(lib)
    lib.trial_guard_parts.argtypes = [ct.c_void_p, ct.c_int]
    lib.trial_guard_parts.restype = None
    lib.trial_tag_active_pass.argtypes = [ct.c_void_p]
    lib.trial_tag_active_pass.restype = ct.c_double
    lib.trial_record_clearance.argtypes = [ct.c_void_p]
    lib.trial_record_clearance.restype = None
    lib.trial_read_clearance.argtypes = [ct.c_void_p, ct.POINTER(ct.c_size_t)]
    lib.trial_read_clearance.restype = None


def study(support):
    doc = geometry(baseline(), support, True)
    doc["wet_rework"]["contact_boundary"] = "lift_off"
    return doc


def extra_controls():
    rows = []
    for refined in (False, True):
        with kernel(EXPORT + TAG_EXPORT, HOOKS + (REFINEMENT if refined else ())) as lib:
            bind_diagnostics(lib)
            for state in ("fresh", "set"):
                doc = study("prepared")
                paired = []
                for name in ("starter", "swept and pinned"):
                    row, _ = run(lib, doc, "reverse", state, RULES[name], tag_boundary=True)
                    paired.append(row["prefix_sha256"])
                    rows.append(dict(gesture="reverse", boundary=state, tag="prepaint", refined=refined, rule=name,
                                     tagged_supplied=row["tagged_at_turn"], prefix_sha256=row["prefix_sha256"],
                                     ledger_error=row["ledger_error"], recovered=row["trail_pickup"],
                                     held=row["trail_held"], prints=row["clean_prints"]))
                assert paired[0] == paired[1]
            doc = study("smooth")
            for name, parameters in (("swept and bridged", (True, 1 | 8, -1)),
                                     ("swept and pinned without bridges", (True, 1 | 2 | 4, -1))):
                row, _ = run(lib, doc, "lean", "bare", parameters)
                rows.append(dict(gesture="lean", boundary="bare", tag="active pass", refined=refined, rule=name, **row))
    save(EVIDENCE / "diagnostics.json", dict(kernel=NATIVE_ID, runs=rows))


def main():
    EVIDENCE.mkdir(exist_ok=True)
    rows = []
    cases = (("prepared", "reverse", "bare"), ("prepared", "straight", "bare"),
             ("prepared", "lift", "bare"), ("smooth", "lean", "bare"),
             ("prepared", "reverse", "fresh"), ("prepared", "reverse", "set"))
    for refined in (False, True):
        with kernel(EXPORT + TAG_EXPORT, HOOKS + (REFINEMENT if refined else ())) as lib:
            bind_diagnostics(lib)
            common_prefix = None
            for support, gesture, state in cases:
                doc = study(support)
                images = {}
                for rule in RULES:
                    result, frames = run(lib, doc, gesture, state, RULES[rule])
                    images[rule] = frames
                    if rule == "starter":
                        prefix = result["prefix_sha256"]
                        if (support, state) == ("prepared", "bare"):
                            if common_prefix is None:
                                common_prefix = prefix
                            assert common_prefix == prefix
                    assert result["prefix_sha256"] == prefix
                    if gesture == "straight":
                        assert result["trail_pickup"] == 0 and result["clean_prints"] == [0, 0]
                    result["differences"] = {
                        key: difference(frames[i], images["starter"][i], box) for key, i, box in
                        (("whole", 0, WHOLE), ("native", 0, DETAIL), ("first_print_band", 1, BAND),
                         ("second_print_band", 2, (467, 210, 527, 222)))
                    }
                    rows.append(dict(support=support, gesture=gesture, boundary=state, refined=refined,
                                     rule=rule, **result))
                    print(support, gesture, state, refined, rule, round(result["trail_pickup"], 4), flush=True)
                if not refined and (gesture in ("reverse", "lean")):
                    columns = {key: images[key] for key in ("starter", "endpoint", "swept tips", "swept and pinned")}
                    plate(columns, f"{support.capitalize()} / {gesture} / {state}").save(EVIDENCE / f"{gesture}-{state}.png")
    save(EVIDENCE / "results.json", dict(kernel=NATIVE_ID, runs=rows, public_replay=public_replay(baseline())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--diagnostics", action="store_true", help="tag the older paint and isolate pinned feet from spans")
    if parser.parse_args().diagnostics:
        extra_controls()
    else:
        main()
