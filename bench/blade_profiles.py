"""Measure matched knife contacts and save native comparison images."""
import argparse
from base64 import b64encode
from hashlib import sha256
import json
from math import fsum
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
THIN = (31, 69, 15, 20)
THICK = (62, 69, 15, 20)
FRONT = (80, 69, 5, 20)
RECEIVER = (104, 63, 50, 32)
SIDE_TOP = (20, 60, 63, 7)
SIDE_BOTTOM = (20, 91, 63, 7)
REGIONS = dict(bank=WET, front=FRONT, side_top=SIDE_TOP, side_bottom=SIDE_BOTTOM)
MECHANISMS = ("published", "no-push", "no-scrape", "leading-entry", "push-before-scrape")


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
    # Four overlapping deposits form a transverse gradient in actual paint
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
        ("bed-load", load("ground", "#2b6688", .30, tracer=1)),
        ("bed-thin", pull("ground", 25, 53, 79, .52)),
        ("thick-load", load("ground", "#2b6688", tracer=1)),
        ("bed-thick", pull("ground", 53, 95, 79, 1)),
        ("bed-clean", wipe("ground")),
        ("return", stroke("blade", [[0, 20, 79, .99, 90, -.85],
                                     [385, 74, 79, .99, 90, -.85],
                                     [475, 66, 79, .99, 90, -.85]])),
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
    return dict(total=total, tagged=tagged, blade=stats["tools"]["blade"],
                stroke=stats["last_stroke"], picked_donor=tracer["last_picked_up"],
                released_donor=tracer["last_deposited"])


def digest(engine, crop):
    return dict(rgb=sha256(engine.pixels(crop, albedo=True)[2]).hexdigest(),
                height=sha256(heights(engine, crop).tobytes()).hexdigest())


def mean(samples):
    return sum(samples) / len(samples)


def scale_panel(doc, scale):
    """Increase raster resolution at fixed physical dimensions and timing."""
    canvas = doc["canvas"]
    for name in ("width", "height", "pixels_per_unit"):
        canvas[name] *= scale
    for name in doc["brushes"]:
        doc["brushes"][name] *= scale
    for tool in doc["tools"].values():
        for name in ("width", "depth"):
            tool[name] *= scale
    for action in doc["actions"]:
        for point in action.get("points", ()):
            point[1] *= scale
            point[2] *= scale


def signed_relief(engine, crop, before, scale):
    field = heights(engine, crop)
    delta = [new - old for new, old in zip(field, before, strict=True)]
    pitch_mm = engine.config["canvas"]["ground_map"]["mm_per_unit"] / engine.pixels_per_unit
    cell_volume = pitch_mm**2 / 1000

    def extremum(select):
        index = select(range(len(delta)), key=delta.__getitem__)
        y, x = divmod(index, crop[2])
        return dict(um=delta[index],
                    xy=[(crop[0] + x + .5) / scale, (crop[1] + y + .5) / scale])

    return dict(gained_mm3=fsum(z for z in delta if z > 0) * cell_volume,
                lost_mm3=fsum(z for z in delta if z < 0) * cell_volume,
                net_mm3=fsum(delta) * cell_volume,
                gain_peak=extremum(max), loss_peak=extremum(min))


def run(out, scale=1, only=None):
    out.mkdir(parents=True, exist_ok=True)
    results, controls = {}, {}
    regions = {name: tuple(v * scale for v in crop) for name, crop in REGIONS.items()}
    slope, wet, front, thin, thick, receiver = (
        tuple(v * scale for v in crop) for crop in (SLOPE, WET, FRONT, THIN, THICK, RECEIVER)
    )

    def wet_measurement(engine, prepared):
        field = heights(engine, wet)
        rises = [a - b for a, b in zip(field, prepared["bank"], strict=True)]
        front_field = heights(engine, front)
        front_gain = [a - b for a, b in zip(front_field, prepared["front"], strict=True)]
        signed = {name: signed_relief(engine, crop, prepared[name], scale)
                  for name, crop in regions.items()}
        return dict(**balance(engine), film_um=mean(field),
                    peak_gain_um=max(rises), gained_sites=sum(z > .5 for z in rises),
                    gain_peak_xy=[int(v) for v in signed["bank"]["gain_peak"]["xy"]],
                    gained_mm3=signed["bank"]["gained_mm3"], lost_mm3=signed["bank"]["lost_mm3"],
                    front_net_mm3=signed["front"]["net_mm3"],
                    thin_film_um=mean(heights(engine, thin)),
                    thick_film_um=mean(heights(engine, thick)),
                    front_um=mean(front_field), front_gain_um=mean(front_gain),
                    front_peak_gain_um=max(front_gain), signed_relief=signed)

    for profile in (only,) if only else PROFILES:
        doc, labels = panel(profile)
        scale_panel(doc, scale)
        (out / f"{profile}.json").write_text(json.dumps(doc, indent=2) + "\n")
        rows = {}
        with Engine(doc) as engine:
            for label, action in zip(labels, doc["actions"], strict=True):
                if label == "return":
                    forward = {}

                    def observe(ms):
                        if ms == 385:
                            rows["wet"] = wet_measurement(engine, prepared)
                            forward.update((name, heights(engine, crop)) for name, crop in regions.items())
                            (out / f"{profile}-front-relief.png").write_bytes(
                                png(engine.pixels(wet, light=RAKE)))
                    engine.apply(action, observer=observe, interval_ms=385)
                    (out / f"{profile}-turn-relief.png").write_bytes(png(engine.pixels(wet, light=RAKE)))
                    rows["return"] = wet_measurement(engine, prepared)
                    rows["return"]["reversal_only"] = {
                        name: signed_relief(engine, crop, forward[name], scale)
                        for name, crop in regions.items()
                    }
                    continue
                engine.apply(action)
                if label == "set":
                    set_height = heights(engine, slope)
                    rows[label] = dict(**balance(engine), **digest(engine, slope), means_um=[
                        mean(set_height[i:i+slope[2]]) for i in range(0, len(set_height), slope[2])])
                if label == "set-probe":
                    rows[label] = dict(**balance(engine), **digest(engine, slope))
                if label == "slope":
                    diff = [new - old for old, new in zip(set_height, heights(engine, slope), strict=True)]
                    rows[label] = dict(**balance(engine), coated_sites=sum(z > 1 for z in diff),
                                       mean_um=mean(diff), row_means_um=[
                                           mean(diff[i:i+slope[2]]) for i in range(0, len(diff), slope[2])])
                if label == "bed-clean":
                    prepared = {name: heights(engine, crop) for name, crop in regions.items()}
                    wet_height = prepared["bank"]
                    rows[label] = dict(**balance(engine), **digest(engine, wet), peak_um=max(wet_height),
                                       thin_film_um=mean(heights(engine, thin)),
                                       thick_film_um=mean(heights(engine, thick)))
                if label == "receiver":
                    rows[label] = dict(**balance(engine), receiver_donor=
                                       sum(engine.surface("tracer", receiver)) / engine.pixels_per_unit**2)
                if label == "discard":
                    rows[label] = balance(engine)
            (out / f"{profile}-rgb.png").write_bytes(png(engine.pixels(albedo=True)))
            (out / f"{profile}-relief.png").write_bytes(png(engine.pixels(light=RAKE)))
        results[profile] = rows
        if profile == "knife":
            continue
        # Rebuild the identical set slope and change one artist input at a time.
        controls[profile] = {}
        for name, force, lean in (("lighter_pressure", .58, .12), ("steeper_lean", .9, .86)):
            with Engine(doc) as engine:
                for action in doc["actions"][:labels.index("slope")]:
                    engine.apply(action)
                before = heights(engine, slope)
                engine.apply(pull("blade", 30, 102, 30, force, lean))
                diff = [new - old for old, new in zip(before, heights(engine, slope), strict=True)]
                controls[profile][name] = dict(mean_um=mean(diff), coated_sites=sum(z > 1 for z in diff),
                                               **balance(engine))
    (out / "measurements.json").write_text(json.dumps(dict(engine=ENGINE_ID, kernel=NATIVE_ID,
                                                         pitch_um=100 / scale, profiles=results, controls=controls), indent=2) + "\n")


def replace_once(path, source, replacement):
    current = path.read_text()
    if current.count(source) != 1:
        raise RuntimeError(f"Expected one occurrence of {source!r} in {path}")
    path.write_text(current.replace(source, replacement))


def reorder_scrape(path, probe):
    collect = """    for (const Contact &site : contacts) {
        if (site.scrape > 0.)
            tool_collect(tool, site.x, site.y, site.scrape, step.time);
    }
    if (tx == 0 && ty == 0)
        return;
"""
    replace_once(path, collect, f"""    const bool push_first = {probe} && (tx != 0 || ty != 0);
    const auto scrape_sites = [&](const std::vector<Contact> &sites) {{
        for (const Contact &site : sites) {{
            if (site.scrape > 0.)
                tool_collect(tool, site.x, site.y, site.scrape, step.time);
        }}
    }};
    if (!push_first)
        scrape_sites(contacts);
    if (tx == 0 && ty == 0)
        return;
    const auto original_order = push_first ? contacts : std::vector<Contact>{{}};
""")
    end = """            tool_push(site.x, site.y, site.x + tx, site.y + ty, site.push, step.time);
    }
"""
    replace_once(path, end, end + """    if (push_first)
        scrape_sites(original_order);
""")


def refine(out, step, mechanism="published", scale=1, only=None):
    with TemporaryDirectory(prefix="bristle-blade-refine-") as path:
        trial = Path(path)
        shutil.copytree(ROOT / "engine", trial / "engine", ignore=shutil.ignore_patterns("bin", "__pycache__"))
        (trial / "bench").mkdir()
        for name in ("blade_profiles.py", "painting_knife.py"):
            shutil.copyfile(ROOT / "bench" / name, trial / "bench" / name)
        sampler = trial / "engine" / "src" / "wet_tool_engine.inc"
        doc, _ = panel("knife")
        # Only the measured tool changes sampling. The card prepares the bank
        # and set slope with the published schedule in every same-pitch run.
        probe_width = doc["tools"]["blade"]["width"] / doc["canvas"]["pixels_per_unit"]
        if step != .72:
            replace_once(sampler, "std::ceil(sweep/.72)",
                         f"std::ceil(sweep/(tool.width == {probe_width} ? {step} : .72))")
        contact = trial / "engine" / "src" / "knife_contact.inc"
        probe = f"(compliant && tool.width == {probe_width})"
        if mechanism == "no-push":
            replace_once(contact, "if (site.push > 0.)", f"if (!{probe} && site.push > 0.)")
        if mechanism == "no-scrape":
            replace_once(contact, "if (site.scrape > 0.)", f"if (!{probe} && site.scrape > 0.)")
        if mechanism == "leading-entry":
            replace_once(contact, "const double push = pressure",
                         f"""// Integrate newly covered area at the moving edge.
            const double entered = std::max(0., coverage(a, b) - coverage(a + sweep_a, b + sweep_b));
            const double advancing = {probe} ? entered : push_rate * front;
            const double push = pressure""")
            replace_once(contact, "push_rate * front *", "advancing *")
        if mechanism == "push-before-scrape":
            reorder_scrape(contact, probe)
        command = [sys.executable, str(trial / "bench" / Path(__file__).name),
                   str(out.resolve()), "--pitch-scale", str(scale)]
        if only:
            command.extend(("--profile", only))
        subprocess.run(command, check=True)



if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--refine", action="store_true")
    parser.add_argument("--movement-step", type=float, metavar="STEP")
    parser.add_argument("--mechanism", choices=MECHANISMS, default="published")
    parser.add_argument("--pitch-scale", choices=(1, 2), type=int, default=1)
    parser.add_argument("--profile", choices=PROFILES)
    args = parser.parse_args()
    if args.movement_step is not None and (not args.refine or not 0 < args.movement_step <= .72):
        parser.error("--movement-step needs --refine and a positive step at most .72")
    if args.mechanism != "published" and not args.refine:
        parser.error("mechanism trials require --refine to isolate the native build")
    if args.refine:
        refine(args.output, args.movement_step or .54, args.mechanism,
               args.pitch_scale, args.profile)
    else:
        run(args.output, args.pitch_scale, args.profile)
