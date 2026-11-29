"""Test two interpretations of the moving tuft silhouette on four registered oil lifts."""
import argparse
from contextlib import contextmanager
import ctypes
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

from oil_lift import FILM, ROOT, registered_flicks
import engine

sys.path.insert(0, str(ROOT / "evaluation"))
from lift_transfers import EVENT, measure_region
from oil_review import VISIBILITY_THRESHOLD, coverage
from texture_replay import height_halo


LIGHT = dict(azimuth_deg=180, elevation_deg=25, ambient=.95)
ARMS = ("stock", "measured_spread", "inferred_pressure")
CHROMA = (60, 65, 70)
PEAK = .76
INK = "#292b28"


def digest(data):
    return sha256(data).hexdigest()


def save_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def decode(video, box, *, frames=None, seconds=None):
    x, y, w, h = box
    args = ["ffmpeg", "-v", "error"]
    if seconds is not None:
        args += ["-ss", str(seconds)]
    args += ["-i", str(video), "-an"]
    crop = f"crop={w}:{h}:{x}:{y}"
    if frames is None:
        args += ["-vf", crop, "-frames:v", "1"]
    else:
        args += ["-vf", f"select='between(n,{frames[0]},{frames[1]})',{crop}",
                 "-fps_mode", "passthrough"]
    raw = subprocess.check_output([*args, "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)


def measure_width(frame, before, landmark):
    """Read the warm bristle band using its archived position and shaft direction."""
    center = np.array([landmark["x"] + 36, landmark["y"] + 36])
    angle = np.deg2rad(landmark["angle"])
    across = np.array([np.cos(angle), np.sin(angle)])
    shaft = np.array([-across[1], across[0]])
    y, x = np.indices(frame.shape[:2])
    delta = np.stack((x - center[0], y - center[1]), axis=-1)
    longitudinal, transverse = delta @ shaft, delta @ across
    band = (longitudinal >= 6) & (longitudinal < 12) & (abs(transverse) < 50)
    signed = frame.astype(np.int16)
    moving = abs(signed - before).max(axis=2) > 23
    red_blue = signed[:, :, 0] - signed[:, :, 2]
    widths = {}
    ends = None
    for level in CHROMA:
        samples = transverse[band & moving & (red_blue > level)]
        if len(samples) < 10:
            raise ValueError(f"unresolved tuft on frame {landmark['frame']} at threshold {level}")
        left, right = np.quantile(samples, [.05, .95])
        widths[str(level)] = float(right - left)
        if level == 65:
            ends = [tuple(center + shaft * 9 + across * t) for t in (left, right)]
    return widths, ends


def source_measurements(video, mark, orientation, flick):
    x, y, w, h = mark["source_crop"]
    first, settled, release, last = mark["phases"]
    # All bristle pixels and both width references precede the terminal scoring image.
    padded = (x - 36, y - 36, w + 72, h + 120)
    background = decode(video, padded, seconds=mark["before_after_seconds"][0])[0].astype(np.int16)
    frames = decode(video, padded, frames=(first, last + 1))
    readings, examples = [], []
    for frame, landmark in zip(frames, orientation["trace"], strict=True):
        widths, ends = measure_width(frame, background, landmark)
        readings.append(dict(frame=landmark["frame"], ms=landmark["ms"], widths_px=widths))
        if landmark["frame"] in (release, last):
            im = Image.fromarray(frame)
            ImageDraw.Draw(im).line(ends, fill="#31fff2", width=2)
            cx, cy = (int(landmark[key] + 36) for key in ("x", "y"))
            examples.append(im.crop((cx-55, cy-45, cx+65, cy+62)))
    curves = {}
    for level in map(str, CHROMA):
        steady = [r["widths_px"][level] for r in readings if settled <= r["frame"] <= release]
        reference = float(np.median(steady))
        # The recorded pressure reaches 0.76 before the withdrawal. Use the native
        # flat's splay law as an inverse hypothesis only during that withdrawal.
        keys = [[flick.start, 1., PEAK]]
        peak_spread = .56 + .51 * np.sqrt(PEAK)
        for row in readings:
            if flick.start < row["ms"] < flick.end:
                ratio = row["widths_px"][level] / reference
                depression = np.clip((ratio * peak_spread - .56) / .51, 0., np.sqrt(PEAK))**2
                keys.append([row["ms"], ratio, float(depression)])
        keys.append([flick.end, keys[-1][1], 0.])
        curves[level] = dict(press_width_px=reference, keys=keys)
    # Unpainted reference measure, reported separately from the existing evaluator.
    pre = background[36:36+h, 36:36+w].astype(float)
    prior = coverage(flick.contrast(pre - flick.paper), flick.areas["terminal"])
    return dict(readings=readings, curves=curves, previous_above_threshold=prior), examples


CPP = r"""
struct TuftReading { double ms, spread, pressure; };
static std::vector<TuftReading> tuft_readings;
static int tuft_arm = 0;
static int movement_refinement = 1;
extern "C" void trial_tuft(int arm, int refinement, const double *values, int size) {
    tuft_arm = arm;
    movement_refinement = refinement;
    tuft_readings.clear();
    for (int i = 0; i < size; ++i)
        tuft_readings.push_back({values[3*i],values[3*i+1],values[3*i+2]});
}
static TuftReading trial_reading(double ms, double original_pressure) {
    if (tuft_arm == 0 || ms < tuft_readings.front().ms || ms > tuft_readings.back().ms)
        return {ms, 1., original_pressure};
    auto high = std::lower_bound(tuft_readings.begin()+1, tuft_readings.end(), ms,
                                 [](const TuftReading &a, double time){return a.ms < time;});
    const auto &a = *(high-1), &b = *high;
    double f = (ms-a.ms)/(b.ms-a.ms);
    return {ms, a.spread+(b.spread-a.spread)*f, a.pressure+(b.pressure-a.pressure)*f};
}
"""


@contextmanager
def temporary_kernel():
    """Build the isolated experimental kernel and preserve the stock binding."""
    source = engine.SOURCE.read_text()
    changes = {
        "struct ContactHistory {": CPP + "\nstruct ContactHistory {",
        "const Pose &p, float distance, float delta, float dx,": "const Pose &input, float distance, float delta, float dx,",
        "        current_pose_ms = start_ms + p.ms;": """
        Pose p = input;
        const auto measured = trial_reading(start_ms + p.ms, p.pressure);
        if (tuft_arm == 2) p.pressure = measured.pressure;
        current_pose_ms = start_ms + p.ms;""",
        "        float dt = float(std::max(0., p.ms - history.previous_ms)":
            "        if (tuft_arm == 1) splay *= float(measured.spread);\n"
            "        float dt = float(std::max(0., p.ms - history.previous_ms)",
        "                // The released tips spread transverse to sliding.":
            "                if (tuft_arm == 1) fan *= float(measured.spread);\n"
            "                // The released tips spread transverse to sliding.",
        ".78f * b.fine_scale();": ".78f * b.fine_scale() / movement_refinement;",
        "std::ceil(sweep / .72)": "std::ceil(sweep / (.72 / movement_refinement))",
    }
    for before, after in changes.items():
        if source.count(before) != 1:
            raise RuntimeError(f"experimental hook changed in the native source: {before}")
        source = source.replace(before, after)
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        for file in engine.SOURCE.parent.iterdir():
            if file.suffix in (".hpp", ".inc"):
                (folder / file.name).symlink_to(file)
        trial = folder / "bristle.cpp"
        trial.write_text(source)
        with patch.object(engine, "SOURCE", trial), patch.object(engine, "ROOT", folder), patch.object(engine, "_BINDING", None):
            engine.compile_native(folder / "bin" / engine.native_name())
            setter = engine.binding().trial_tuft
            setter.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_double), ctypes.c_int]
            setter.restype = None

            def select(arm, refinement, keys):
                data = np.ascontiguousarray(keys, dtype=np.float64)
                setter(ARMS.index(arm), refinement, data.ctypes.data_as(ctypes.POINTER(ctypes.c_double)), len(keys))

            yield select, digest(source.encode())


def render(flick, configure, arm, refinement, keys, keep_frames=False):
    w, h = flick.photo.size
    rect = (0, 0, w, h)
    window = flick.areas["terminal"]
    y, x = np.nonzero(window)
    transfer_crop = (int(x.min()), int(y.min()), int(np.ptp(x)+1),
                     int(np.ptp(y)+1))
    events, samples, frames = [], [], []
    with engine.Engine(flick.doc) as brush:
        def rgb(**kwargs):
            return np.frombuffer(brush.pixels(rect, **kwargs)[2], np.uint8).reshape(h, w, 3)

        unlit_base, lit_base = rgb(albedo=True), rgb(light=LIGHT)
        brush.apply(flick.charge)
        unit = brush.volume_unit_mm3
        initial = brush.brush_inventory("flat")["total"]["volume_mm3"]

        def observe(ms):
            hairs = np.asarray(brush.hair_states("flat")).reshape(-1, len(engine.HAIR_FIELDS))
            samples.append(dict(ms=ms, bearing=int(np.count_nonzero(hairs[:, 4] == 1)),
                                any_contact=int(np.count_nonzero(hairs[:, 4] > 0))))
            if keep_frames:
                frames.append((ms, Image.fromarray(rgb(albedo=True))))

        def collect(block):
            part = np.frombuffer(block, dtype=EVENT)
            events.append(part[window[part["y"], part["x"]]])

        if configure:
            configure(arm, refinement, keys)
        brush.apply(flick.stroke, observer=observe, interval_ms=12,
                    transfer_sink=collect, transfer_crop=transfer_crop)
        unlit, lit = rgb(albedo=True), rgb(light=LIGHT)
        halo = height_halo(rect, brush.width, brush.height)
        shape = (halo[3], halo[2])
        native = dict(albedo_halo=np.frombuffer(brush.pixels(halo, albedo=True)[2], np.uint8).reshape(*shape, 3),
                      ground_um=np.asarray(brush.surface("ground_um", halo)).reshape(shape),
                      free_surface_um=np.asarray(brush.surface("free_surface_um", halo)).reshape(shape))
        film = np.asarray(brush.surface("amount", rect)).reshape(h, w) * flick.doc["canvas"]["ground_map"]["paint_unit_um"]
        tag = brush.stats()
        canvas = brush.canvas_amount() * unit
        left = brush.brush_inventory("flat")["total"]["volume_mm3"]
        if configure:
            configure("stock", refinement, [])
        prints = []
        for action in flick.receivers:
            prev = brush.canvas_amount()
            brush.apply(action)
            prints.append((brush.canvas_amount() - prev) * unit)
        final = brush.stats()
    unlit_signal = flick.contrast(unlit.astype(float) - unlit_base)
    signal = flick.contrast(lit.astype(float) - lit_base)
    real = flick.observed > VISIBILITY_THRESHOLD
    active = signal > VISIBILITY_THRESHOLD
    records = np.concatenate(events) if events else np.empty(0, dtype=EVENT)
    pitch = flick.doc["canvas"]["ground_map"]["mm_per_unit"] / flick.doc["canvas"]["pixels_per_unit"]
    regions = {k: measure_region(records, window & mask, film, pitch*pitch, unit) for k, mask in
               (("whole", np.ones_like(window)), ("seen_by_both", real & active),
                ("missed_film", real & ~active), ("extra_film", ~real & active))}
    tag_error = final["tracer"]["supplied"] - final["tracer"]["on_brushes"]["flat"] - final["on_paper"]
    assert max(abs(tag_error), abs(final["balance_error"]), abs(tag["balance_error"])) < .001
    np.testing.assert_allclose(canvas + left, initial, atol=.001*unit, rtol=0)
    assert min(prints) > 0
    row = dict(near_diffuse=coverage(signal, window), unlit=coverage(unlit_signal, window),
               body_near_diffuse=coverage(signal, flick.areas["body"]),
               terminal_mean_um=float(film[window].mean()), terminal_median_um=float(np.median(film[window])),
               bare=float((film[window] == 0).mean()), submicron=float(((film[window] > 0) & (film[window] < 1)).mean()),
               over_1um=float((film[window] >= 1).mean()), over_5um=float((film[window] >= 5).mean()),
               whole_canvas_mm3=canvas, initial_on_brush_mm3=initial, remaining_on_brush_mm3=left,
               next_prints_mm3=prints, material_residual_native=final["balance_error"],
               tracer_residual_native=tag_error, terminal_regions=regions, hair_counts=samples)
    return row, dict(unlit=unlit, lit=lit, film_um=film, **native), frames


def terminal_box(flick):
    y, x = np.nonzero(flick.areas["terminal"])
    return (int(x.min()-5), int(y.min()-5), int(x.max()+6), int(y.max()+6))


def fit_panel(image, size, fill="#eeeae4"):
    panel = Image.new("RGB", size, fill)
    scale = min(size[0] / image.width, size[1] / image.height)
    scaled = image.resize((round(image.width*scale), round(image.height*scale)), Image.Resampling.NEAREST)
    panel.paste(scaled, ((panel.width-scaled.width)//2, (panel.height-scaled.height)//2))
    return panel


def sheet(output, marks, rows, images, widths):
    page = Image.new("RGB", (1080, 922), "#f5f2ec")
    draw = ImageDraw.Draw(page)
    draw.text((22, 14), "Does visible tuft width predict the oil left at lift?", fill=INK, font_size=30)
    names = ("Filmed ending", "Stock flat", "Measured spread", "Inferred pressure")
    for col, name in enumerate(names):
        draw.text((124+238*col, 68), name, fill=INK, font_size=20)
    for j, flick in enumerate(marks):
        y = 108 + 190*j
        row = rows[str(flick.number)]
        draw.text((16, y+15), f"Lift {flick.number}", fill=INK, font_size=19)
        draw.text((16, y+46), "Check" if j>=2 else "Primary", fill=INK, font_size=14)
        box = terminal_box(flick)
        control = [flick.photo] + [Image.fromarray(images[flick.number, arm]["unlit"]) for arm in ARMS]
        labels = [row["photographed_terminal"]] + [row["arms"][arm]["unlit"] for arm in ARMS]
        for col, (im, score) in enumerate(zip(control, labels)):
            x = 117+238*col
            page.paste(fit_panel(im.crop(box),(218,122)),(x,y))
            draw.text((x+3, y+129), f"{score:.1%} visible", fill=INK, font_size=17)
    draw.text((21, 874), "Native pigment before lighting. Every column uses the same registered crop and scale within its row.",
              fill=INK, font_size=18)
    page.save(output / "lift-contact-comparison.png")
    source = Image.new("RGB", (1020, 502), "#f5f2ec")
    draw = ImageDraw.Draw(source)
    draw.text((16,13), "The orange tuft at press and last recorded sweep", fill=INK, font_size=26)
    for j, flick in enumerate(marks):
        for k, image in enumerate(widths[flick.number]):
            x, y = 20 + j*249, 61+k*212
            source.paste(fit_panel(image, (225, 170)),(x,y))
            draw.text((x, y+174), f"Lift {flick.number}  /  {'press' if k == 0 else 'last sweep'}", fill=INK, font_size=16)
    source.save(output / "source-widths.jpg", quality=94, subsampling=0)


def movie(path, marks, streams, source, rows):
    rate, slow, hold = 24, 4, 1.4
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "968x424",
           "-r", str(rate), "-i", "-", "-an", "-c:v", "libx264", "-crf", "17",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
        for flick, spec in zip(marks, source["marks"], strict=True):
            x,y,w,h = spec["source_crop"]
            start, _, _, last = spec["phases"]
            original = decode(source["video"], (x,y,w,h), frames=(start,last+1))
            frame_times = [r["ms"] for r in rows[str(flick.number)]["observation"]["readings"]]
            duration = streams[flick.number, "stock"][-1][0]
            for fr in range(round((duration*slow/1000 + hold)*rate)):
                ms = min(duration, fr*1000/(rate*slow))
                scene = Image.new("RGB", (968,424), "#f5f2ec")
                draw = ImageDraw.Draw(scene)
                draw.text((16,12), f"Lift {flick.number}   /   oil left during withdrawal", fill=INK, font_size=24)
                draw.text((16,53), "Filmed oil", fill=INK, font_size=19)
                images = [Image.fromarray(original[max(0,np.searchsorted(frame_times,ms,side="right")-1)])
                          if ms <= frame_times[-1] else flick.photo]
                for j,(arm,label) in enumerate(zip(ARMS,("Stock flat", "Measured spread", "Inferred pressure"))):
                    draw.text((16+240*(j+1),53),label,fill=INK,font_size=19)
                    frames = streams[flick.number,arm]
                    ix = max(0,np.searchsorted([r[0] for r in frames],ms,side="right")-1)
                    images.append(frames[ix][1])
                if ms >= duration:
                    images[0] = flick.photo
                for j,im in enumerate(images):
                    scene.paste(fit_panel(im,(224,260)),(16+j*240,85))
                draw.text((16,363), "Four times slower  /  simulated pigment before light",fill=INK,font_size=18)
                encoder.stdin.write(scene.tobytes())
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError("FFmpeg did not finish writing the lift comparison")


def fresh_board(output, marks, fields, rows, trial_hash):
    from relief_replay import write_archive

    receipts = {}
    board = Image.new("RGB", (1032, 540), "#f5f2ec")
    draw = ImageDraw.Draw(board)
    draw.text((18, 14), "Two oil lifts under one studio light", fill=INK, font_size=28)
    for col, name in enumerate(("Filmed oil", "Stock flat", "Measured spread", "Inferred pressure")):
        draw.text((18+col*254, 60), name, fill=INK, font_size=20)
    for j, flick in enumerate(marks[:2]):
        number = flick.number
        box = terminal_box(flick)
        y = 104 + 206*j
        board.paste(fit_panel(flick.photo.crop(box), (235, 128)), (18,y))
        draw.text((18,y+137), f"Lift {number}", fill=INK, font_size=18)
        for i, arm in enumerate(ARMS, 1):
            arrays = fields[number,arm]
            height, width = arrays["ground_um"].shape
            pitch_um = (1000 * flick.doc["canvas"]["ground_map"]["mm_per_unit"]
                        / flick.doc["canvas"]["pixels_per_unit"])
            def record(writer):
                prepared = writer.ground(arrays["ground_um"].astype("<f4").tobytes())
                writer.frame(arrays["albedo_halo"].tobytes(), arrays["free_surface_um"].astype("<f4").tobytes(),
                             dict(revision=2, phase="start", native_ms=0., local_ms=0.))
                canvas = flick.doc["canvas"]
                return dict(source=dict(engine=engine.ENGINE_ID, kernel=engine.NATIVE_ID, history={},
                                        diagnostic_arm=arm, trial_source_sha256=trial_hash,
                                        actions_sha256=rows[str(number)]["actions_sha256"]),
                            source_canvas_wh=[canvas["width"], canvas["height"]],
                            capture_xywh=[0,0,width,height], view_xywh=[0,0,*flick.photo.size],
                            revision=2, ground_f32le=prepared, datum_um=canvas["ground_map"]["datum_um"],
                            pitch_um=pitch_um, start_time_ms=0., interval_ms=1.)
            archive = output / f"field-{number}-{arm}"
            write_archive(archive, (width, height), record)
            recorded = json.loads((archive / "manifest.json").read_bytes())["frames"][-1]
            assert recorded["albedo_sha256"] == digest(arrays["albedo_halo"].tobytes())
            assert recorded["surface_sha256"] == digest(arrays["free_surface_um"].astype("<f4").tobytes())
            still = output / f"fresh-{number}-{arm}.png"
            result = subprocess.run([sys.executable, str(ROOT / "paint.py"), "relief-replay", "still", str(archive),
                                     str(still), "--cpu", "--finish", "fresh-oil-v1", "--profile", "studio-v2",
                                     "--light", "225", "50"], check=True, stdout=subprocess.PIPE, text=True)
            receipt = json.loads(result.stdout)
            assert receipt["renderer"] == "cpu" and receipt["finish"] == "fresh-oil-v1"
            assert receipt["light_directions"] == [[225.,50.],[225.,50.]]
            assert receipt["ground_f32le_sha256"] == digest(arrays["ground_um"].astype("<f4").tobytes())
            receipt["image"] = still.name
            receipts[f"lift-{number}-{arm}"] = receipt
            with Image.open(still) as image:
                assert image.size == flick.photo.size
                board.paste(fit_panel(image.convert("RGB").crop(box), (235,128)), (18+i*254,y))
    draw.text((18,503), "Each simulation uses its measured native pigment, paint height and ground with the same camera and lamp.",
              fill=INK, font_size=16)
    board.save(output/"fresh-oil-lifts.png")
    save_json(output/"studio-stills.json", receipts)


def main(video, output, fresh_stills):
    output.mkdir(parents=True, exist_ok=False)
    registration = json.loads((FILM.parent/"flick-registration/comparison.json").read_bytes())
    orientation = json.loads((FILM/"orientation.json").read_bytes())["results"]
    if digest(video.read_bytes()) != registration["sha256"]:
        raise ValueError("the film differs from the registered primary source")
    marks = list(registered_flicks())
    rows, images, streams, examples = {}, {}, {}, {}
    report = dict(engine=engine.ENGINE_ID, native_kernel=engine.NATIVE_ID, study_sha256=digest(Path(__file__).read_bytes()),
                  filmed_url=registration["source"], filmed_sha256=registration["sha256"],
                  threshold=VISIBILITY_THRESHOLD, stroke_arms=list(ARMS), marks=rows)
    for flick, spec, alignment in zip(marks, registration["marks"], orientation, strict=True):
        obs, examples[flick.number] = source_measurements(video, spec, alignment, flick)
        actions = [flick.charge, flick.stroke, *flick.receivers]
        actions_hash = digest(json.dumps(actions, sort_keys=True, separators=(",", ":")).encode())
        rows[str(flick.number)] = dict(observation=obs, actions_sha256=actions_hash,
            photographed_terminal=coverage(flick.observed, flick.areas["terminal"]), arms={}, sensitivity={}, half_movement={})
    # Freeze the observations before testing either interpretation against any terminal scores.
    save_json(output/"observed-widths.json", {key:row["observation"] for key,row in rows.items()})
    stock = {flick.number: render(flick, None, "stock", 1, []) for flick in marks}
    with temporary_kernel() as (configure, trial_hash):
        report["experimental_source_sha256"] = trial_hash
        for flick in marks:
            print(f"Scoring registered lift {flick.number}", flush=True)
            row = rows[str(flick.number)]
            for arm in ARMS:
                keys = row["observation"]["curves"]["65"]["keys"]
                result, fields, frames = render(flick, configure, arm, 1, keys, keep_frames=True)
                if arm == "stock":
                    assert result == stock[flick.number][0]
                    for name, field in fields.items():
                        np.testing.assert_array_equal(field, stock[flick.number][1][name])
                row["arms"][arm] = result
                images[flick.number,arm] = fields
                streams[flick.number,arm] = frames
                np.savez_compressed(output / f"lift-{flick.number}-{arm}.npz", **fields,
                                    window=flick.areas["terminal"], observed=flick.observed)
                short = ("near_diffuse", "unlit", "terminal_mean_um", "next_prints_mm3")
                fine, _, _ = render(flick, configure, arm, 2, keys)
                row["half_movement"][arm] = {k:fine[k] for k in short}
                if arm != "stock":
                    for level in ("60","70"):
                        changed, _, _ = render(flick, configure, arm, 1, row["observation"]["curves"][level]["keys"])
                        row["sensitivity"][f"{arm}_{level}"] = {k:changed[k] for k in short}
    save_json(output / "lift-contact.json", report)
    sheet(output, marks, rows, images, examples)
    movie(output/"four-lifts.mp4", marks, streams, dict(video=video, marks=registration["marks"]), rows)
    if fresh_stills:
        fresh_board(output, marks, images, rows, trial_hash)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("output", type=Path, help="fresh experiment directory")
    parser.add_argument("--fresh-stills", action="store_true", help="also render the two primary lifts in FFrames")
    options = parser.parse_args()
    main(options.video, options.output, options.fresh_stills)
