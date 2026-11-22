"""Measure matched knife contacts and save native comparison images."""
import argparse
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from painting_knife import Engine, ENGINE_ID, NATIVE_ID, RAKE, png

ROOT = Path(__file__).resolve().parents[1]
PROFILES = ("knife", "card", "compliant_edge")
SLOPE = (38, 17, 55, 28)
WET = (17, 63, 88, 32)
RECEIVER = (104, 63, 50, 32)


def stroke(tool, points):
    return dict(op="stroke", tool=tool, points=points)


def pull(tool, x0, x1, y, pressure, lean=0, duration=480):
    return stroke(tool, [[0, x0, y, pressure, 90, lean],
                         [duration, x1, y, pressure, 90, lean]])


def load(tool, color, amount=.85, tracer=0):
    return dict(op="load", tool=tool, color=color, amount=amount, tracer=tracer)


def wipe(tool):
    return dict(op="wipe", tool=tool)


def document(profile, width=160, height=108):
    blade = dict(kind="knife", width=34, depth=14, capacity=200)
    if profile != "knife":
        blade["profile"] = profile
    ground = dict(sample_id="Smooth flat ground for blade studies",
                  width=2, height=2, pitch_mm=[width*.05, height*.05], mm_per_unit=.2,
                  datum_um=0, full_indent_um=500, paint_unit_um=40,
                  height_um_f32le=b64encode(bytes(16)).decode())
    return dict(format="bristle-paint/2", seed=2026, open_seconds=4,
                canvas=dict(width=width, height=height, pixels_per_unit=2,
                            support="primed_canvas", paper="#ded4ba", ground_map=ground),
                brushes=dict(flat=24), tools=dict(blade=blade),
                wet_rework=dict(full_contact_depth=.75, pickup_layers="workable",
                                drying_clock="deposition", contact_boundary="lift_off"))


def panel(profile):
    doc = document(profile)
    doc["tools"]["ground"] = dict(kind="knife", width=28, depth=14, capacity=200, profile="card")
    steps = []
    # Three overlapping deposits form a transverse gradient in actual paint
    # height before any experimental blade touches the slope.
    for y, pressure in ((23, .78), (29, .90), (35, .99), (41, .99)):
        if y != 23:
            steps.append(("grade-set", dict(op="wait", seconds=52)))
        steps += [("ground-load", load("ground", "#31515b", tracer=.25)),
                  ("grade", pull("ground", 22, 108, y, pressure)),
                  ("ground-clean", wipe("ground"))]
    steps += [
        ("set", dict(op="wait", seconds=52)),
        ("set-probe", pull("blade", 30, 102, 30, 1, .95)),
        ("slope-load", load("blade", "#edc58b", tracer=1)),
        ("slope", pull("blade", 30, 102, 30, .9, .12)),
        ("slope-clean", wipe("blade")),
        ("bed-load", load("ground", "#2b6688", tracer=1)),
        ("bed-thin", pull("ground", 25, 53, 79, .52)),
        ("bed-thick", pull("ground", 53, 87, 79, 1)),
        ("bed-clean", wipe("ground")),
        ("return", stroke("blade", [[0, 20, 79, .99, 90, -.85],
                                     [385, 88, 79, .99, 90, -.85],
                                     [475, 80, 79, .99, 90, -.85]])),
        ("receiver", pull("blade", 113, 145, 79, .9, 0, 220)),
        ("discard", wipe("blade")),
    ]
    doc["actions"] = [action for _, action in steps]
    return doc, [label for label, _ in steps]


def heights(engine, crop):
    return engine.surface("free_surface_um", crop)


def balance(engine):
    stats = engine.stats()
    tracer = stats["tracer"]
    total = dict(supplied=stats["supplied"], retained=sum(v["load"] for v in stats["tools"].values())
                 + sum(v["load"] for v in stats["brushes"].values()),
                 canvas=stats["on_paper"], discarded=stats["wiped"])
    tagged = dict(supplied=tracer["supplied"], retained=sum(tracer["on_tools"].values())
                  + sum(tracer["on_brushes"].values()),
                  canvas=engine.lib.bp_canvas_donor(engine.handle), discarded=tracer["wiped"])
    for quantity in (total, tagged):
        quantity["error"] = quantity["supplied"] - sum(quantity[k] for k in ("retained", "canvas", "discarded"))
    return dict(total=total, tagged=tagged, blade=stats["tools"]["blade"], stroke=stats["last_stroke"])


def digest(engine, crop):
    return dict(rgb=sha256(engine.pixels(crop, albedo=True)[2]).hexdigest(),
                height=sha256(heights(engine, crop).tobytes()).hexdigest())


def mean(samples):
    return sum(samples) / len(samples)


def run(out):
    out.mkdir(parents=True, exist_ok=True)
    results = {}

    def wet_measurement(engine, before):
        field = heights(engine, WET)
        rises = [a - b for a, b in zip(field, before, strict=True)]
        return dict(**balance(engine), film_um=mean(field),
                    peak_gain_um=max(rises), gained_sites=sum(z > .5 for z in rises),
                    thin_film_um=mean(heights(engine, (31, 69, 15, 20))),
                    thick_film_um=mean(heights(engine, (62, 69, 15, 20))),
                    front_um=mean(heights(engine, (93, 69, 6, 20))))
    for profile in PROFILES:
        doc, labels = panel(profile)
        (out / f"{profile}.json").write_text(json.dumps(doc, indent=2) + "\n")
        rows = {}
        with Engine(doc) as engine:
            for label, action in zip(labels, doc["actions"], strict=True):
                if label == "return":
                    def observe(ms):
                        if ms == 385:
                            rows["wet"] = wet_measurement(engine, wet_height)
                    engine.apply(action, observer=observe, interval_ms=385)
                    rows["return"] = wet_measurement(engine, wet_height)
                    continue
                engine.apply(action)
                if label == "set":
                    set_height = heights(engine, SLOPE)
                    rows[label] = dict(**balance(engine), **digest(engine, SLOPE), means_um=[
                        mean(set_height[i:i+SLOPE[2]*2]) for i in range(0, len(set_height), SLOPE[2]*2)])
                if label == "set-probe":
                    rows[label] = dict(**balance(engine), **digest(engine, SLOPE))
                if label == "slope":
                    diff = [new - old for old, new in zip(set_height, heights(engine, SLOPE), strict=True)]
                    rows[label] = dict(**balance(engine), coated_sites=sum(z > 1 for z in diff),
                                       mean_um=mean(diff), row_means_um=[
                                           mean(diff[i:i+SLOPE[2]*2]) for i in range(0, len(diff), SLOPE[2]*2)])
                if label == "bed-clean":
                    wet_height = heights(engine, WET)
                    rows[label] = dict(**balance(engine), peak_um=max(wet_height))
                if label == "receiver":
                    rows[label] = dict(**balance(engine), receiver_donor=
                                       sum(engine.surface("tracer", RECEIVER)) / engine.pixels_per_unit**2)
                if label == "discard":
                    rows[label] = balance(engine)
            (out / f"{profile}-rgb.png").write_bytes(png(engine.pixels(albedo=True)))
            (out / f"{profile}-relief.png").write_bytes(png(engine.pixels(light=RAKE)))
        results[profile] = rows
    (out / "measurements.json").write_text(json.dumps(dict(engine=ENGINE_ID, kernel=NATIVE_ID,
                                                         profiles=results), indent=2) + "\n")


def refine(out):
    with TemporaryDirectory(prefix="bristle-blade-refine-") as path:
        trial = Path(path)
        shutil.copytree(ROOT / "engine", trial / "engine", ignore=shutil.ignore_patterns("bin", "__pycache__"))
        (trial / "bench").mkdir()
        for name in ("blade_profiles.py", "painting_knife.py"):
            shutil.copyfile(ROOT / "bench" / name, trial / "bench" / name)
        sampler = trial / "engine" / "src" / "wet_tool_engine.inc"
        content = sampler.read_text()
        source = "std::ceil(sweep/.72)"
        if content.count(source) != 1:
            raise RuntimeError("could not locate the blade movement step")
        sampler.write_text(content.replace(source, "std::ceil(sweep/.54)"))
        subprocess.run([sys.executable, str(trial / "bench" / Path(__file__).name),
                        str(out.resolve())], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--refine", action="store_true")
    args = parser.parse_args()
    (refine if args.refine else run)(args.output)
