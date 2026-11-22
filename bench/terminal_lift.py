"""Separate lean and liquid routing on the third wiped Counterweight pull.

The temporary kernel either omits selected transfer operations or weights the
moving sheet by available exterior paint. Both receiver strokes use the continued
load and ordinary transfer.
"""
import argparse
import ctypes as ct
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

import counterweight_tooth as painting
from group_release_replay import profile
from live_squeeze import EVENT


TERMINAL_START_MS = 1040.0
BRUSH = "flat15"
SHEET = 1
PINNED = 2
SKIN_SUPPLY = 4
COAT_REFERENCE_DEPTH = .075
ALL_BRIDGES = SHEET | PINNED
BRIDGE_ROUTES = {SHEET: ("peeling_sheet",), PINNED: ("between_hairs", "foot")}
ABI = '''
extern "C" void trial_bridges(Engine *engine, int mask) {
    engine->trial_suppress_tail_routes = mask;
}
'''
SHEET_GUARD = f"(trial_suppress_tail_routes & {SHEET}) && current_pose_ms > {TERMINAL_START_MS}"
PINNED_GUARD = f"(trial_suppress_tail_routes & {PINNED}) && current_pose_ms > {TERMINAL_START_MS}"
SUPPLY_GUARD = f"(trial_suppress_tail_routes & {SKIN_SUPPLY}) && current_pose_ms > {TERMINAL_START_MS}"
SHEET_FLUX = "        float sheet_flux = fed_travel * a.radius * peel * (.19f + .23f * contact) * ease(pressure / .28f);"
HOOKS = [
    ("    double current_pose_ms=0;", "    double current_pose_ms=0;\n    int trial_suppress_tail_routes = 0;"),
    ("                if (sheet > 0) {\n                    sheet *= .70f",
     f"                if (sheet > 0 && !({SHEET_GUARD})) {{\n                    sheet *= .70f"),
    ("    void print_foot(Brush &brush, size_t i, float distance, float t) {",
     f"    void print_foot(Brush &brush, size_t i, float distance, float t) {{\n        if ({PINNED_GUARD}) return;"),
    ("        float wet = std::min(a.peel_contact, b.peel_contact);",
     f"        if ({PINNED_GUARD}) return;\n        float wet = std::min(a.peel_contact, b.peel_contact);"),
]
SUPPLY_HOOK = (SHEET_FLUX, SHEET_FLUX + f"""
        if ({SUPPLY_GUARD}) {{
            // Use the same coat area and reference depth as covered_flank.
            float coating_length = 2.f * a.radius + .38f * width * contact;
            float skin_depth = a.skin.amount / (2.f * pi * a.radius * coating_length);
            sheet_flux *= skin_depth / (skin_depth + {COAT_REFERENCE_DEPTH}f);
        }}
""")
FACTORIAL = (
    ("stock", False, 0),
    ("lean", True, 0),
    ("no-bridges", False, ALL_BRIDGES),
    ("lean-no-bridges", True, ALL_BRIDGES),
)
ROUTE_SPLIT = (
    ("stock", False, 0),
    ("no-sheet", False, SHEET),
    ("no-foot-or-interhair", False, PINNED),
)
SUPPLY_COMPARISON = (
    ("stock", False, 0),
    ("skin-supply", False, SKIN_SUPPLY),
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def native_grid(brush, field, crop):
    return np.asarray(brush.surface(field, crop)).reshape(crop[3], crop[2])


def donor_balance(brush):
    tracer = brush.stats()["tracer"]
    return (tracer["supplied"] - tracer["wiped"] - sum(tracer["on_brushes"].values()) -
            brush.lib.bp_canvas_donor(brush.handle))


def trace(brush, action, crop):
    chunks = []
    brush.apply(action, transfer_sink=lambda block: chunks.append(bytes(block)), transfer_crop=crop)
    return np.frombuffer(b"".join(chunks), dtype=EVENT)


def routes(events):
    keys = painting.engine.TRANSFER_KINDS
    return {
        field: dict(zip(
            keys,
            np.bincount(events["kind"], weights=events[field], minlength=len(keys)).tolist(),
        ))
        for field in ("volume", "donor")
    }


def deposit_grid(events, crop, pitch, unit_um, kinds):
    x, y, width, height = crop
    transfers = events[
        np.isin(events["kind"], kinds)
        & (events["x"] >= x) & (events["x"] < x + width)
        & (events["y"] >= y) & (events["y"] < y + height)
    ]
    pixels = (transfers["y"] - y) * width + transfers["x"] - x
    volume = np.bincount(pixels, weights=transfers["donor"], minlength=width * height)
    return volume.reshape(height, width) * pitch**2 * unit_um


def shape(field, crop, cap_x, threshold):
    covered = field[:, cap_x - crop[0]:] >= threshold
    rows, cols = np.nonzero(covered)
    if not len(rows):
        return dict(sites=0)
    widths = covered.sum(axis=0)
    end = int(cols.max())
    return dict(
        sites=len(rows), x_range=[int(cols.min()) + cap_x, end + cap_x],
        y_range=[int(rows.min()) + crop[1], int(rows.max()) + crop[1]],
        centroid_y=float(rows.mean() + crop[1]), max_column_sites=int(widths.max()),
        last_five_columns_mean_width=float(widths[max(0, end - 4):end + 1].mean()),
    )


def follow_action(y):
    return dict(op="stroke", brush=BRUSH, points=[
        [0, 60, y, 0, 102, 0],
        [85, 80, y, .56, 102, 0],
        [385, 196, y, .56, 102, 0],
        [510, 225, y, 0, 102, 0],
    ])


def branch(brush, lib, scratch, initial, label, reverse_lean, route_mask, third, crop):
    cap_x = int(third["points"][-2][1])
    points = [point[:] for point in third["points"]]
    if reverse_lean:
        points[-1][-1] = 2 * points[-2][-1] - points[-1][-1]
    lib.trial_bridges(brush.handle, route_mask)
    # Collect every transfer on this stroke within the bounded regional replay.
    events = trace(brush, dict(third, points=points), None)
    body = events[events["ms"] <= TERMINAL_START_MS]
    tail = events[events["ms"] > TERMINAL_START_MS]
    pitch = brush.pixels_per_unit
    unit_um = brush.config["canvas"]["ground_map"]["paint_unit_um"]
    direct = deposit_grid(tail, crop, pitch, unit_um, [1, 2])
    bridged = deposit_grid(tail, crop, pitch, unit_um, [3, 4, 5])
    final = (native_grid(brush, "tracer", crop) - initial) * unit_um
    image = painting.image_at(brush, crop)
    Image.fromarray(image).save(scratch / f"{label}-rgb.png")
    maps = []
    for name, grid in (("direct", direct), ("bridges", bridged), ("final", final)):
        # Dark = 0, white = at least 10µm tagged deposit. The three maps use one scale.
        pic = np.rint(np.clip(grid / 10, 0, 1) * 255).astype("uint8")
        Image.fromarray(pic).save(scratch / f"{label}-{name}.png")
        maps.append((name, {str(k): shape(grid, crop, cap_x, k) for k in (1, 3, 5)}))
    stats = brush.stats()
    assert abs(stats["balance_error"]) < .01 and abs(donor_balance(brush)) < .01
    transferred = routes(events)["volume"]
    deposited = sum(transferred.values()) - transferred["pickup"]
    assert abs(deposited - stats["last_stroke"]["deposited"]) < .002
    tail_routes = routes(tail)
    disabled = [route for bit, names in BRIDGE_ROUTES.items() if route_mask & bit for route in names]
    assert all(tail_routes["volume"][route] == 0 for route in disabled)
    result = dict(
        lean_tip=points[-1][-1], disabled_routes=disabled,
        suppress_bridges=route_mask == ALL_BRIDGES,
        body_event_digest=digest(body.tobytes()), body=routes(body), tail=tail_routes,
        terminal_sample_times=np.unique(tail["ms"]).tolist(),
        paint_balance=stats["balance_error"], tag_balance=donor_balance(brush),
        coverage=dict(maps), after=brush.brush_inventory(BRUSH)["stores"],
        rgb_sha256=digest(image), traces=len(events),
    )
    lib.trial_bridges(brush.handle, 0)
    result["next_two_overpainted_landings"] = []
    for y in (392, 506):
        action = follow_action(y)
        local = (30, y - 44, 245, 89)
        donor_before = float(native_grid(brush, "tracer", local).max())
        assert donor_before < 1e-7, donor_before
        transfer = routes(trace(brush, action, local))
        stats = brush.stats()
        assert abs(stats["balance_error"]) < .01 and abs(donor_balance(brush)) < .01
        result["next_two_overpainted_landings"].append(
            dict(actions=action, prior_donor_depth=donor_before,
                 stats=stats["last_stroke"], donor=transfer["donor"], paint=transfer["volume"],
                 paint_balance=stats["balance_error"], tag_balance=donor_balance(brush)))
    return result


def run_arms(brush, lib, scratch, arms, third, crop, group=""):
    before = native_grid(brush, "tracer", crop).copy()
    start = brush.brush_inventory(BRUSH)["stores"]
    rows = {}
    for arm, lean, route_mask in arms:
        label = f"{group}-{arm}" if group else arm
        name = scratch / f"{label}.json"
        pid = os.fork()
        if pid == 0:
            try:
                result = branch(brush, lib, scratch, before, label, lean, route_mask, third, crop)
                if group:
                    result.update(starting_brush=start, skin_supply=bool(route_mask & SKIN_SUPPLY))
                name.write_text(json.dumps(result, indent=2) + "\n")
            except Exception:
                import traceback
                traceback.print_exc()
                os._exit(1)
            os._exit(0)
        _, status = os.waitpid(pid, 0)
        if status:
            raise RuntimeError(f"{label} failed")
        rows[arm] = json.loads(name.read_text())
        print(f"Completed {label}", flush=True)
    assert len({result["body_event_digest"] for result in rows.values()}) == 1
    return rows


def draw_plate(path, scratch, groups, fields, crop):
    width, height = crop[2:]
    band = height + 20
    columns = len(next(iter(groups.values())))
    full = Image.new("RGB", (columns * width, len(groups) * len(fields) * band), "white")
    draw = ImageDraw.Draw(full)
    for group_row, (group, arms) in enumerate(groups.items()):
        for row, field in enumerate(fields, group_row * len(fields)):
            for col, arm in enumerate(arms):
                label = f"{group}-{arm}" if group else arm
                x, y = col * width, row * band
                caption = f"{label} / {field}" if group else f"{label} · {field}"
                draw.text((x + 6, y + (3 if group else 4)), caption, fill="black")
                with Image.open(scratch / f"{label}-{field}.png") as image:
                    full.paste(image, (x, y + 18))
    full.save(path)


def compare(archive, output, scratch, arms, skin_supply):
    doc, actions, _, roi = painting.document(archive, painting.CROP)
    profile(doc)
    hooks = HOOKS + [SUPPLY_HOOK] if skin_supply else HOOKS
    with painting.kernel(ABI, hooks) as lib, painting.engine.Engine(doc) as brush:
        lib.trial_bridges.argtypes = [ct.c_void_p, ct.c_int]
        lib.trial_bridges.restype = None
        for revision, action in enumerate(actions[:painting.PASSAGE[0]], 1):
            brush.apply(action)
            if revision % 100 == 0:
                print(f"Applied shared action {revision}", flush=True)
        brush.apply(dict(op="wipe", brush=BRUSH))
        brush.apply(dict(op="load", brush=BRUSH, color="#315d97", amount=.76, tracer=1.))
        first, second, third = painting.gradual_pulls(roi, BRUSH)
        x, y, width, _ = roi
        crop = (x + 18, y + 31, width - 18, 91)
        if skin_supply:
            loaded = run_arms(brush, lib, scratch, arms, third, crop, "loaded")

        brush.apply(dict(op="wipe", brush=BRUSH, range=[0., .58], feather=.08))
        brush.apply(dict(op="wipe", brush=BRUSH, fraction=.28))
        brush.apply(first)
        brush.apply(second)
        receipt = dict(native=painting.engine.NATIVE_ID, crop=crop, gesture=third,
                       terminal_start_ms=TERMINAL_START_MS)
        if skin_supply:
            depleted = run_arms(brush, lib, scratch, arms, third, crop, "depleted")
            groups = dict(depleted=depleted, loaded=loaded)
            receipt.update(
                trial=dict(factor=f"skin_depth / (skin_depth + {COAT_REFERENCE_DEPTH:g})", source="exterior skin",
                           scope="moving sheet in terminal interval only"),
                peak_mib=painting.peak_mib(), results=groups,
            )
            fields = ("rgb", "bridges", "final")
        else:
            common = dict(
                rgb=digest(painting.image_at(brush, roi)), tracer=digest(native_grid(brush, "tracer", crop)),
                material=brush.stats(), brush=brush.brush_inventory(BRUSH)["stores"],
                peak_mib=painting.peak_mib(),
            )
            rows = run_arms(brush, lib, scratch, arms, third, crop)
            groups = {"": rows}
            receipt.update(starting_state=common, results=rows)
            fields = ("rgb", "direct", "bridges", "final")
        (output / "comparison.json").write_text(json.dumps(receipt, indent=2) + "\n")
        draw_plate(output / "comparison.png", scratch, groups, fields, crop)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Original Counterweight stroke-record ZIP")
    parser.add_argument("--output", type=Path, required=True, help="Destination for PNG and JSON")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--route-split", action="store_true", help="Separate moving sheet from pinned bridges")
    mode.add_argument("--skin-supply", action="store_true", help="Weight the moving sheet on depleted and loaded turns")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    arms = SUPPLY_COMPARISON if args.skin_supply else ROUTE_SPLIT if args.route_split else FACTORIAL
    with TemporaryDirectory(prefix="bristle-terminal-lift-") as directory:
        compare(args.archive, args.output, Path(directory), arms, args.skin_supply)


if __name__ == "__main__":
    main()
