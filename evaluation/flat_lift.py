"""Replay the registered oil lifts with an isolated native research patch."""

import argparse
from ctypes import c_float, c_int, c_void_p
from dataclasses import dataclass, replace
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "evaluation/evidence/flat-lift"
PATCH = STUDY / "withdrawal.patch"
THRESHOLD = .12
BALANCE_LIMIT = .001
LIGHT = {"azimuth_deg": 180, "elevation_deg": 25, "ambient": .95}
BODY_SECTIONS = (.25, .60, .90)
ENDING_SECTIONS = (.30, .60, .90)
FRESH_POSES = [
    [0, 109, 38, 0, 0], [74, 109, 38, .76, 0],
    [110, 106, 60, .76, 0], [145, 96, 87, .76, 0],
    [155, 90, 104, .58, -12], [169, 82, 122, .25, -28], [183, 74, 139, 0, -35],
]


@dataclass(frozen=True)
class Trial:
    """Shared parameters, ordered as in the research kernel's private setter."""

    shoulder_extension: float
    relaxation_seconds: float = .06
    film_gain: float = 0
    recoil_gain: float = 0
    shoulder_limit_widths: float = 0

    def install(self, engine):
        enable = engine.lib.bp_flat_lift_experiment
        enable.argtypes = [c_void_p, c_int, c_float, c_float, c_float, c_float, c_float]
        enable.restype = c_int
        if not enable(engine.handle, engine.brushes["flat"], self.shoulder_extension,
                      self.relaxation_seconds, self.film_gain, self.recoil_gain, self.shoulder_limit_widths):
            raise ValueError("Flat lift research parameters were refused")


CONTROLS = ("studio", "oil-flat-v3", "oil-flat-v4")
TRIALS = {
    "shoulders-light": Trial(.45),
    "shoulders": Trial(.8),
    "shoulders-strong": Trial(1.25),
    "shoulders-slow": Trial(.8, .10),
    "shoulders-strong-slow": Trial(1.25, .10),
    "recoil-light": Trial(.8, recoil_gain=1),
    "recoil": Trial(.8, recoil_gain=2.5),
    "recoil-slow": Trial(.8, .10, recoil_gain=2.5),
    "recoil-strong": Trial(1.25, .10, recoil_gain=2.5),
    "thicker-sheet": Trial(0, film_gain=3),
    "thicker-sheet-16x": Trial(0, film_gain=15),
    "thicker-sheet-64x": Trial(0, film_gain=63),
    "combined-light": Trial(.8, film_gain=3),
    "combined": Trial(.8, .10, film_gain=3, recoil_gain=2.5),
    "combined-strong": Trial(1.25, .10, film_gain=3, recoil_gain=2.5),
    "combined-16x": Trial(1.25, .10, film_gain=15, recoil_gain=2.5),
    "combined-64x": Trial(1.25, .10, film_gain=63, recoil_gain=2.5),
    "combined-wide": Trial(1.5, .16, film_gain=15, recoil_gain=4),
    "combined-limit": Trial(2, .20, film_gain=15, recoil_gain=4),
    "bounded-shoulders": Trial(.8, shoulder_limit_widths=.5),
    "bounded-combined": Trial(.8, .10, film_gain=3, recoil_gain=2.5, shoulder_limit_widths=.5),
    "bounded-wide": Trial(1.5, .16, film_gain=15, recoil_gain=4, shoulder_limit_widths=.5),
    "bounded-limit": Trial(2, .20, film_gain=15, recoil_gain=4, shoulder_limit_widths=.5),
    "bounded-wide-60": Trial(1.5, .16, film_gain=15, recoil_gain=4, shoulder_limit_widths=.6),
}
DISPLAY = (*CONTROLS, "shoulders", "thicker-sheet", "combined-wide", "bounded-wide")
PULSE_ARMS = (*DISPLAY[1:], "combined-limit", "bounded-limit")


def digest(data):
    return sha256(data).hexdigest()


def save_report(path, report):
    path.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


def runs(mask):
    """Visible runs across one scoring row, in order from left to right."""

    edges = np.flatnonzero(np.diff(np.r_[False, mask, False]))
    return (edges[1::2] - edges[::2]).tolist()


def section_rows(areas):
    return [int(y) for region, positions in (("body", BODY_SECTIONS), ("terminal", ENDING_SECTIONS))
            for y in np.rint(np.quantile(np.flatnonzero(areas[region].any(axis=1)), positions))]


def contact_observer(engine, flick, rows):
    from engine import HAIR_FIELDS

    release = np.asarray([p for p in flick.stroke["points"] if flick.start <= p[0] <= flick.end])
    target_ms = np.interp(rows, release[:, 2], release[:, 0])
    contact = {}

    def observe(ms):
        # This timed observer sees existing solver samples and adds no motion.
        index = int(np.argmin(abs(target_ms - ms)))
        error = float(abs(target_ms[index] - ms))
        if error > 3 or error >= contact.get(index, {}).get("error_ms", 3.0):
            return
        states = np.asarray(engine.hair_states("flat")).reshape(-1, len(HAIR_FIELDS))
        firm = states[:, 4] == 1
        wet = states[:, 4] > 0
        contact[index] = {
            "sample_ms": ms, "error_ms": error,
            "firm_hairs": int(firm.sum()), "wet_hairs": int(wet.sum()),
            "firm_center_span_px": float(np.ptp(states[firm, 2])) if firm.any() else 0,
            "wet_center_span_px": float(np.ptp(states[wet, 2])) if wet.any() else 0,
        }

    return observe, contact


def ledger(engine):
    stats = engine.stats()
    tracer = stats["tracer"]
    residual = tracer["supplied"] - tracer["wiped"] - tracer["on_brushes"]["flat"]
    residual -= engine.lib.bp_canvas_donor(engine.handle)
    residuals = {"volume": stats["balance_error"], "tracer": residual}
    if any(abs(error) >= BALANCE_LIMIT for error in residuals.values()):
        raise ValueError(f"Native paint balance exceeded {BALANCE_LIMIT}: {residuals}")
    return residuals


def replay(flick, arm, detail=False, *, filmed=True):
    from engine import Engine
    from lift_transfers import EVENT, PICKUP, measure_region

    doc = flick.doc if arm == "studio" else {
        **flick.doc, "brush_heads": {"flat": "oil-flat-v4" if arm in TRIALS else arm},
    }
    width, height = flick.photo.size
    crop = (0, 0, width, height)
    rows = section_rows(flick.areas)
    body, terminal = (flick.areas[key] for key in ("body", "terminal"))
    blocks = []
    with Engine(doc) as engine:
        if arm in TRIALS:
            TRIALS[arm].install(engine)
        bare = np.frombuffer(engine.pixels(crop, light=LIGHT)[2], np.uint8).reshape(height, width, 3)
        observer, contacts = contact_observer(engine, flick, rows) if detail else (None, {})
        engine.apply(flick.charge)
        engine.apply(flick.stroke, observer=observer, interval_ms=1, transfer_crop=crop,
                     transfer_sink=lambda data: blocks.append(np.frombuffer(data, dtype=EVENT)))
        color = np.frombuffer(engine.pixels(crop, light=LIGHT)[2], np.uint8).reshape(height, width, 3)
        visible = flick.contrast(color.astype(float) - bare) > THRESHOLD
        amount = np.asarray(engine.surface("amount", crop)).reshape(height, width)
        paint_unit = doc["canvas"]["ground_map"]["paint_unit_um"]
        unit = engine.volume_unit_mm3
        behind = engine.brush_inventory("flat")["total"]["volume_mm3"]
        last = engine.canvas_amount()
        deposited = last * unit
        balances = [ledger(engine)]
        prints = []
        for receiver in flick.receivers:
            engine.apply(receiver)
            after = engine.canvas_amount()
            prints.append((after - last) * unit)
            last = after
            balances.append(ledger(engine))

    events = np.concatenate(blocks) if blocks else np.empty(0, dtype=EVENT)
    direct = np.zeros((height, width), dtype=bool)
    transfers = events[events["kind"] != PICKUP]
    direct[transfers["y"], transfers["x"]] = True
    terminal_visible = visible & terminal
    terminal_direct = direct & terminal
    real = flick.observed > THRESHOLD if filmed else None
    record = {
        "body_visible_pixels": int((body & visible).sum()),
        "body_coverage": float(visible[body].mean()),
        "terminal_visible_pixels": int(terminal_visible.sum()),
        "terminal_coverage": float(visible[terminal].mean()),
        "terminal_direct_pixels": int(terminal_direct.sum()),
        "terminal_visible_or_direct_pixels": int((terminal & (visible | direct)).sum()),
        "canvas_after_lift_mm3": deposited, "brush_after_lift_mm3": behind,
        "receivers_mm3": prints, "balances_native": balances,
        "field_sha256": {"near_diffuse_rgb": digest(color.tobytes()), "amount_f32le": digest(amount.astype("<f4").tobytes())},
    }
    if filmed:
        missed = terminal & real & ~visible
        record["film_visible_sites_missed"] = int(missed.sum())
        record["missed_with_direct_deposit"] = int((missed & direct).sum())
        if detail:
            pitch = doc["canvas"]["ground_map"]["mm_per_unit"] / doc["canvas"]["pixels_per_unit"]
            record["missed_transfer_detail"] = measure_region(events, missed, amount * paint_unit, pitch * pitch, unit)
    if detail:
        combined_window = body | terminal
        record["sections"] = []
        for index, y in enumerate(rows):
            row = {
                "y_px": y, "native_visible_runs_px": runs(visible[y] & combined_window[y]),
                "direct_deposit_runs_px": runs(direct[y] & combined_window[y]),
                "native_visible_outside_lane_px": int((visible[y] & ~combined_window[y]).sum()),
                "native_contact": contacts.get(index),
            }
            if filmed:
                row["film_visible_runs_px"] = runs(real[y] & combined_window[y])
            record["sections"].append(row)
    return record, Image.fromarray(color)


def write_collage(rows, columns, output):
    height = sum(max(pic.height for pic in plates.values()) + 28 for plates, _ in rows)
    cell = max(pic.width for plates, _ in rows for pic in plates.values()) + 12
    sheet = Image.new("RGB", (12 + cell * len(columns), height + 37), "#f3f0ea")
    draw = ImageDraw.Draw(sheet)
    for i, title in enumerate(columns.values()):
        draw.text((12 + cell * i, 12), title, fill="#252521", font_size=14)
    top = 35
    for plates, labels in rows:
        for i, name in enumerate(columns):
            x = 12 + cell * i
            pic = plates[name]
            sheet.paste(pic, (x, top))
            draw.text((x, top + pic.height + 4), labels[name], fill="#252521", font_size=13)
        top += max(pic.height for pic in plates.values()) + 28
    sheet.save(output)


def score_films(output, arms):
    from oil_lift import registered_flicks

    records, plates = {}, []
    for flick in registered_flicks():
        real = flick.observed > THRESHOLD
        records[flick.number] = {
            "filmed_coverage": {region: float(real[mask].mean()) for region, mask in flick.areas.items()},
            "window_sites": {region: int(mask.sum()) for region, mask in flick.areas.items()},
            "arms": {},
        }
        row, labels = {"film": flick.photo}, {"film": f"Mark {flick.number}  {real[flick.areas['terminal']].mean():.1%}"}
        for arm in arms:
            record, pic = replay(flick, arm, arm in DISPLAY or arm in PULSE_ARMS or arm == "recoil-strong")
            records[flick.number]["arms"][arm] = record
            if arm in DISPLAY:
                row[arm] = pic
                labels[arm] = f"{record['terminal_coverage']:.1%} terminal"
        plates.append((row, labels))
    titles = {"film": "Filmed oil", "studio": "Studio flat", "oil-flat-v3": "Flat v3", "oil-flat-v4": "Flat v4",
              "shoulders": "Wet shoulders", "thicker-sheet": "Thicker film", "combined-wide": "Wide combined trial",
              "bounded-wide": "Bounded combined"}
    write_collage(plates, {name: title for name, title in titles.items() if name in ("film", *arms)},
                  output / "filmed-lifts.png")
    return records


def fresh_angle(output, arms):
    from oil_lift import registered_flicks, windows

    anchor = next(registered_flicks())
    start, end = FRESH_POSES[3][0], FRESH_POSES[-1][0]
    stroke = dict(anchor.stroke, points=FRESH_POSES)
    crop = anchor.photo.size[::-1]
    fresh = replace(anchor, stroke=stroke, start=start, end=end,
                    areas=windows(stroke, start, crop, anchor.doc["brushes"]["flat"]))
    records, plates, labels = {}, {}, {}
    for arm in arms:
        records[arm], plates[arm] = replay(fresh, arm, True, filmed=False)
        labels[arm] = f"{records[arm]['terminal_coverage']:.1%} terminal"
    write_collage([(plates, labels)], {arm: arm for arm in arms}, output / "fresh-angle.png")
    return {"poses": FRESH_POSES, "barrel_change_deg": -35, "arms": records}


def stationary_pulses(output, arms):
    from engine import Engine, png
    from rebelle_bump import decode_bump
    from rebelle_oil_tools import FIXTURES, configurations, unpack_reference
    from score_oil_flat import read_stroke, score

    registry = json.loads((FIXTURES / "cases.json").read_bytes())["cases"]
    records, reference_fields = {}, {}
    with ZipFile(FIXTURES / "native.zip") as captures:
        for name, case in registry.items():
            if not name.startswith("flat40/"):
                continue
            case_output = output / "stationary" / name
            refs = [unpack_reference(captures, name, n, source, case_output / f"rebelle-{n}")
                    for n, source in case["repeats"].items()]
            reference_fields[name] = {}
            for n in case["repeats"]:
                exported = case_output / f"rebelle-{n}"
                fields = {}
                for field in ("blank.png", "layer-color.png", "finished.png"):
                    with Image.open(exported / field) as image:
                        fields[field] = digest(image.convert("RGBA").tobytes())
                bump = decode_bump((exported / "paint-height.exr").read_bytes())
                fields["decoded_bump"] = digest(bump.tobytes())
                reference_fields[name][n] = fields
            recipes = dict(configurations(case, False))
            records[name] = {"reference_repeat_score": score(*refs)["score"], "arms": {}}
            for arm in arms:
                recipe = recipes["oil-flat-v4" if arm in TRIALS else arm]
                arm_output = case_output / arm
                arm_output.mkdir()
                with Engine(recipe) as engine:
                    if arm in TRIALS:
                        TRIALS[arm].install(engine)
                    images = {"blank": engine.pixels()}
                    for action in recipe["actions"]:
                        engine.apply(action)
                    images.update(unlit=engine.pixels(albedo=True), finished=engine.pixels())
                    fields = {key + "_rgb": digest(view[2]) for key, view in images.items()}
                    for key, view in images.items():
                        (arm_output / f"{key}.png").write_bytes(png(view))
                    for key in ("free_surface_um", "amount", "tracer"):
                        plane = np.asarray(engine.surface(key), dtype="<f4")
                        fields[key + "_f32le"] = digest(plane.tobytes())
                candidate = read_stroke(arm_output, reference=False)
                records[name]["arms"][arm] = {
                    "reference_scores": [score(ref, candidate)["score"] for ref in refs],
                    "field_sha256": fields,
                }

    pairs = {}
    for load in ("low", "high"):
        control, pulse = (f"flat40/{load}-{mode}" for mode in ("control", "pulse"))
        pairs[load] = {
            "reference_decoded_fields_match": reference_fields[control] == reference_fields[pulse],
            "arms": {},
        }
        for arm in arms:
            first, second = (records[name]["arms"][arm]["field_sha256"] for name in (control, pulse))
            pairs[load]["arms"][arm] = first == second
    return {"cases": records, "pulse_control_equal": pairs}


def gates(marks, pulses):
    results = {}
    for arm in TRIALS:
        sparse = marks[1]["arms"][arm]["terminal_coverage"]
        full = marks[2]["arms"][arm]["terminal_coverage"]
        within_v4 = {}
        for no in (3, 4):
            mark = marks[no]
            ref = mark["filmed_coverage"]["terminal"]
            base = mark["arms"]["oil-flat-v4"]["terminal_coverage"]
            current = mark["arms"][arm]["terminal_coverage"]
            within_v4[no] = abs(ref - current) <= abs(ref - base)
        carry = all(all(volume > 0 for volume in mark["arms"][arm]["receivers_mm3"]) for mark in marks.values())
        results[arm] = {
            "mark_1_below_25_percent": sparse < .25, "mark_2_above_65_percent": full > .65,
            "marks_at_least_as_close_as_v4": within_v4, "both_receivers_transfer_on_all_marks": carry,
            "stationary_pulses_equal": {
                load: pair["arms"][arm] for load, pair in pulses["pulse_control_equal"].items() if arm in pair["arms"]
            },
        }
    return results


def collect(output, patch):
    from engine import ENGINE_ID, NATIVE_ID
    from oil_lift import FILM
    from rebelle_oil_tools import FIXTURES

    arms = (*CONTROLS, *TRIALS) if patch else CONTROLS
    pulse_arms = PULSE_ARMS if patch else CONTROLS[1:]
    marks = score_films(output, arms)
    pulses = stationary_pulses(output, pulse_arms)
    inputs = (
        FILM.parent / "flick-registration/Registered-film.png",
        FILM.parent / "flick-registration/comparison.json",
        FILM / "orientation.json", ROOT / "studies/studio-oil.json", ROOT / "studies/contact-clock-flat.json",
        FIXTURES / "cases.json", FIXTURES / "flat-recipe.json.gz", FIXTURES / "native.zip",
    )
    return {
        "engine": ENGINE_ID, "native": NATIVE_ID,
        "inputs_sha256": {str(path.relative_to(ROOT)): digest(path.read_bytes()) for path in inputs},
        "threshold": THRESHOLD, "terminal_window": "Final third of the registered y extent",
        "layout": {"body_section_quantiles": BODY_SECTIONS, "terminal_section_quantiles": ENDING_SECTIONS},
        "light": LIGHT, "balance_limit_native": BALANCE_LIMIT,
        "marks": marks, "stationary_pulses": pulses,
        "fresh_angle": fresh_angle(output, pulse_arms),
        "research": None if patch is None else {
            "source_patch_sha256": digest(patch.read_bytes()),
            "parameters": {arm: vars(trial) for arm, trial in TRIALS.items()},
            "film_and_carry_gates": gates(marks, pulses),
        },
    }


def run_research(output):
    with TemporaryDirectory(prefix="flat-lift-") as scratch:
        root = Path(scratch)
        shutil.copytree(ROOT / "engine", root / "engine", ignore=shutil.ignore_patterns("bin", "__pycache__"))
        snapshot = root / PATCH.name
        shutil.copyfile(PATCH, snapshot)
        subprocess.run(["git", "apply", str(snapshot)], check=True, cwd=root)
        subprocess.run([sys.executable, __file__, str(output), "--kernel-root", str(root)], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--released-only", action="store_true", help="replay the ordinary heads on this checkout")
    parser.add_argument("--kernel-root", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    output = args.output.resolve()
    if args.kernel_root is None and not args.released_only:
        run_research(output)
        return
    output.mkdir(parents=True)
    kernel = args.kernel_root or ROOT
    sys.path[:0] = [str(kernel / "engine"), str(ROOT / "bench")]
    patch = None if args.released_only else kernel / PATCH.name
    save_report(output / "measurements.json", collect(output, patch))


if __name__ == "__main__":
    main()
