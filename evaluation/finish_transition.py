"""Compare two fresh-oil transition depths on frozen, registered renderer inputs."""

import argparse
import json
from math import isfinite
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import zlib

import numpy as np
from PIL import Image

import evaluate as ev
from native_surface import Layout, Snapshot, Stamp, encode


HERE = Path(__file__).resolve().parent
VIEWER = ev.ROOT / "integrations/web-viewer"
CRATE = ev.ROOT / "integrations/fframes"
DRIVER = HERE / "visual_browser.mjs"
FINISH = "fresh-oil-v2"
PROFILE = "studio-v2"
DELIVERY = (960, 480)
DETAIL = (48, 49, 287, 138)
AREAS = {"rind": (211, 105, 52, 26), "cloth": (52, 55, 48, 26)}
ANGLES = ((38, 32), (218, 32))
FPS = 24
ASPHALT_SIZE = (704, 440)
ASPHALT_FLECKS = (4, 4, 170, 130)
FIXTURES = HERE / "evidence/finish-transition/native"


def window(image, rect):
    x, y, w, h = rect
    return image[y:y + h, x:x + w]


def renderer_inputs():
    paths = [Path(__file__).resolve(), DRIVER, HERE / "evaluate.py", HERE / "finish_preview.mjs",
             CRATE / "Cargo.toml", CRATE / "Cargo.lock", CRATE / "rust-toolchain.toml",
             VIEWER / "package.json", VIEWER / "package-lock.json",
             ev.ROOT / "studies/studio-oil.json", ev.ROOT / "engine/native_surface.py",
             ev.ROOT / "engine/texture_replay.py", ev.ROOT / "engine/replay_ground.py",
             *sorted((CRATE / "src").rglob("*.rs")),
             *(path for path in sorted((VIEWER / "src").rglob("*")) if path.is_file())]
    return {path.relative_to(ev.ROOT).as_posix(): ev.sha(path.read_bytes()) for path in paths}


def read_capture(path, name):
    """Convert the same checked tile payload to the viewer's v2 snapshot."""
    manifest_bytes = (path / "manifest.json").read_bytes()
    fields = (path / "fields.bin").read_bytes()
    manifest = json.loads(manifest_bytes)
    if manifest["format"] != "bristle-native-tile-replay/1" or len(manifest["frames"]) != 1:
        raise ValueError("provide a tiled replay of one committed state")
    frame, = manifest["frames"]
    source = manifest["source"]
    history = source["history"]
    stamp = Stamp(1, frame["revision"], history["end_revision_id"], manifest["start_time_ms"])
    if stamp.revision != history["start_revision"] or stamp.revision != history["end_revision"]:
        raise ValueError("freeze a committed revision using identical --after and --at")

    def payload(field):
        offset, size = field["offset"], field["size"]
        raw = zlib.decompress(fields[offset:offset + size])
        if ev.sha(raw) != field["sha256"]:
            raise ValueError("frozen tile or ground failed its SHA-256 check")
        return raw

    cx, cy, cols, rows = manifest["capture_xywh"]
    vx, vy, width, height = manifest["view_xywh"]
    layout = Layout(source["engine"], source["kernel"], name, "finish-transition-v1",
                    tuple(manifest["source_canvas_wh"]), (cx + vx, cy + vy, width, height),
                    manifest["pitch_um"], manifest["datum_um"])
    if (cx, cy, cols, rows) != layout.capture or manifest["canvas_wh"] != [cols, rows]:
        raise ValueError("tiled replay and web snapshot require the same registered height halo")
    rgb = np.empty((rows, cols, 3), dtype=np.uint8)
    z = np.empty((rows, cols), dtype="<f4")
    filled = np.zeros((rows, cols), dtype=bool)
    for region, tile in zip(manifest["regions"], frame["tiles"], strict=True):
        x, y, w, h = region["vertices"]
        sx, sy, sw, sh = region["samples"]
        w -= int(x + w < cols)
        h -= int(y + h < rows)
        if window(filled, (x, y, w, h)).any():
            raise ValueError("overlapping owned native sites")
        raw = payload(manifest["fields"][tile])
        color = np.frombuffer(raw[:sw * sh * 3], np.uint8).reshape(sh, sw, 3)
        height_map = np.frombuffer(raw[sw * sh * 3:], "<f4").reshape(sh, sw)
        tile_rect = (x - sx, y - sy, w, h)
        window(rgb, (x, y, w, h))[:] = window(color, tile_rect)
        window(z, (x, y, w, h))[:] = window(height_map, tile_rect)
        window(filled, (x, y, w, h))[:] = True
    if not filled.all() or ev.sha(rgb.tobytes()) != frame["albedo_sha256"] or (
            ev.sha(z.tobytes()) != frame["surface_sha256"]):
        raise ValueError("assembled fields disagree with the committed sample")
    ground = payload(manifest["ground_f32le"])
    restored_ground = payload(manifest["restored_ground_f32le"]) if "restored_ground_f32le" in manifest else None
    native = Snapshot(layout, stamp, rgb.tobytes(), z.tobytes(), ground, restored_ground)
    identity = dict(rgb=ev.sha(native.rgb), height=ev.sha(native.height), ground=ev.sha(native.ground),
                    restoredGround=ev.sha(restored_ground) if restored_ground is not None else None,
                    rev=stamp.revision, history=stamp.digest)
    provenance = dict(identity=identity, source=source, view_xywh=layout.view, capture_xywh=layout.capture,
                      pitch_um=layout.pitch_um, manifest_sha256=ev.sha(manifest_bytes), fields_sha256=ev.sha(fields))
    return native, provenance


def roughness(depth, recipe):
    t = np.clip(depth / recipe["loaded_depth_um"], 0, 1)
    coverage = t * t * (3 - 2 * t)
    primer = recipe["primer_roughness"] ** 2
    return np.floor(255 * np.sqrt(primer + (recipe["loaded_alpha"] - primer) * coverage) + .5).astype(np.uint8)


def native_maps(state, folder, recipes, areas):
    x, y, cols, rows = state.layout.capture
    vx, vy, width, height = state.layout.view
    view = (vx - x, vy - y, width, height)
    color = window(np.frombuffer(state.rgb, np.uint8).reshape(rows, cols, 3), view)
    ground = window(np.frombuffer(state.ground, "<f4").reshape(rows, cols), view)
    surface = window(np.frombuffer(state.height, "<f4").reshape(rows, cols), view)
    depth = np.maximum(0, surface - ground)
    current, candidate = (roughness(depth, recipe) for recipe in recipes)
    Image.fromarray(color).save(folder / "native-pigment.png")
    scales = {}
    for name, values in (("ground", ground), ("surface", surface), ("thickness", depth)):
        low, high = np.percentile(values, [1, 99])
        scales[name] = [float(low), float(high)]
        scaled = (values - low) / max(high - low, 1e-6)
        Image.fromarray(np.round(255 * np.clip(scaled, 0, 1)).astype(np.uint8)).save(folder / f"native-{name}.png")
    loaded = max(recipe["loaded_depth_um"] for recipe in recipes)
    masks = {"bare": depth == 0, "thin": (depth > 0) & (depth <= 40),
             "transition": (depth > 40) & (depth < loaded), "loaded": depth >= loaded}

    def summary(values, first, second):
        return dict(sites=int(values.size), depth_p05_p50_p95_um=np.percentile(values, [5, 50, 95]).tolist(),
                    changed_roughness_sites=int(np.count_nonzero(first != second)),
                    roughness_median_u8=[float(np.median(first)), float(np.median(second))]) if values.size else dict(sites=0)

    return dict(gray_map_limits_um=scales,
                thickness_groups={name: summary(depth[mask], current[mask], candidate[mask]) for name, mask in masks.items()},
                regions={name: summary(*(window(plane, rect) for plane in (depth, current, candidate)))
                         for name, rect in areas.items()})


def build_variant(folder, recipe_bytes, target):
    adapter = folder / "integrations/fframes"
    viewer = folder / "integrations/web-viewer"
    shutil.copytree(CRATE, adapter, ignore=shutil.ignore_patterns("target"))
    shutil.copytree(VIEWER / "src", viewer / "src")
    for name in ("package.json", "package-lock.json"):
        shutil.copy2(VIEWER / name, viewer / name)
    (viewer / "node_modules").symlink_to(VIEWER / "node_modules", target_is_directory=True)
    (folder / "studies").mkdir()
    shutil.copy2(ev.ROOT / "studies/studio-oil.json", folder / "studies/studio-oil.json")
    (viewer / "src/fresh-oil.json").write_bytes(recipe_bytes)
    # These copies have the same package identity. Keep cached dependencies and rebuild the adapter.
    subprocess.run(["cargo", "clean", "--release", "--package", "bristle-relief", "--target-dir", target],
                   cwd=adapter, check=True)
    command = ["cargo", "build", "--locked", "--release", "--no-default-features", "--target-dir", target]
    subprocess.run(command, cwd=adapter, check=True)
    executable = folder / "bristle-relief"
    shutil.copy2(target / "release/bristle-relief", executable)
    return executable, viewer


def fframes(executable, capture, output, args):
    video = output.suffix == ".mp4"
    options = dict(relief_op="render" if video else "still", source=str(capture), output=str(output),
                   profile=PROFILE, finish=FINISH, cpu=True, flat=False, tilt=0, camera_azimuth=310)
    if video:
        options.update(fps=FPS, speed=1, hold=1)
    else:
        options.update(output_profile="srgb-still-v1")
    options.update(args)
    with TemporaryDirectory(dir=output.parent) as scratch:
        result = subprocess.check_output([executable, scratch], input=json.dumps(options), text=True)
    report = json.loads(result)
    report.pop("video" if video else "image")
    return dict(options={k: v for k, v in options.items() if k not in ("source", "output")},
                result=report, file_sha256=ev.sha(output.read_bytes()))


def light_sequence(first, last, n):
    """Use the replay's eased, normalized interpolation of lamp vectors."""
    def vector(angles):
        a, e = np.deg2rad(angles)
        return np.array([np.cos(e) * np.cos(a), np.sin(e), np.cos(e) * np.sin(a)])

    a, b = vector(first), vector(last)
    for t in np.linspace(0, 1, n):
        eased = t * t * (3 - 2 * t)
        x, y, z = (1 - eased) * a + eased * b
        yield dict(azimuth=float(np.degrees(np.arctan2(z, x)) % 360),
                   elevation=float(np.degrees(np.arctan2(y, np.hypot(x, z)))))


def render_web(viewer, jobs, directory, catalog_hash):
    jobfile = directory / "web-jobs.json"
    ev.save(jobfile, [{k: v for k, v in job.items() if k != "identity"} for job in jobs])
    result = json.loads(subprocess.check_output(["node", DRIVER, viewer, jobfile, viewer / ".vite-review"], text=True))
    if result["appearanceCatalogSha256"] != catalog_hash:
        raise ValueError("browser used a different appearance catalog")
    for report, job in zip(result["results"], jobs, strict=True):
        if report["native"] != job["identity"] or [report["resources"][key] for key in ("width", "height")] != list(job["size"]):
            raise ValueError("browser changed native inputs or viewport registration")
        report["image"] = str(Path(report["image"]).relative_to(directory))
    return result


def encode_web_movie(folder, output):
    colors = ("scale=out_color_matrix=bt709:out_range=tv,"
              "setparams=range=limited:colorspace=bt709:color_primaries=bt709:color_trc=iec61966-2-1")
    subprocess.run(["ffmpeg", "-v", "error", "-threads", "1", "-framerate", str(FPS),
                    "-i", folder / "%03d.png", "-vf", colors,
                    "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", "-colorspace", "bt709",
                    "-color_trc", "iec61966-2-1", "-color_primaries", "bt709",
                    "-movflags", "+faststart+write_colr", output], check=True)


def read_movie(path, size, frames):
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-threads", "1", "-i", path, "-an",
                                   "-f", "rawvideo", "-pix_fmt", "rgb24", "-threads", "1", "-"])
    width, height = size
    movie = np.frombuffer(raw, np.uint8).reshape(-1, height, width, 3)
    if len(movie) != frames or np.array_equal(movie[0], movie[-1]):
        raise ValueError(f"incomplete lamp sweep: {path}")
    return movie


def rgb(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"))


def luma(image):
    return image @ [0.2126, 0.7152, 0.0722]


def pixel_delta(first, second):
    delta = np.abs(first.astype(np.int16) - second)
    return dict(mean_abs_channel=float(delta.mean()), max_channel=int(delta.max()),
                changed_pixels=int(np.count_nonzero(delta.max(axis=-1))))


def glints(movie):
    counts = []
    for frame in movie:
        crop = luma(window(frame, ASPHALT_FLECKS))
        local = np.lib.stride_tricks.sliding_window_view(crop, (5, 5))
        counts.append(int(np.count_nonzero(crop[2:-2, 2:-2] - np.median(local, axis=(2, 3)) > 30)))
    return dict(pixel_frames=sum(counts), max_per_frame=max(counts), per_frame=counts)


def measure_pair(root, backends):
    result = {}
    for backend in backends:
        before, after = (root / tag / backend for tag in ("current", "candidate"))
        result[backend] = checks = dict(stills={}, variants={})
        for name in ("delivery", "angle-a", "angle-b", "detail", "ground-a", "ground-b"):
            checks["stills"][name] = pixel_delta(rgb(before / f"{name}.png"), rgb(after / f"{name}.png"))
        repeat = pixel_delta(rgb(before / "angle-a.png"), rgb(before / "angle-a-repeat.png"))
        if repeat["changed_pixels"]:
            raise ValueError(f"static {backend} repeat changed pixels")
        checks["repeat_at_angle_a"] = repeat
        if any(checks["stills"][name]["changed_pixels"] for name in ("ground-a", "ground-b")):
            raise ValueError(f"{backend} changed the bare primer endpoint")
        for directory in (before, after):
            delta = luma(rgb(directory / "angle-a.png")) - luma(rgb(directory / "angle-b.png"))
            motion = read_movie(directory / "lemon.mp4", (640, 308), 60)
            asphalt = read_movie(directory / "asphalt.mp4", ASPHALT_SIZE, 81)
            checks["variants"][directory.parent.name] = dict(
                opposed_key_rms_luma={name: float(np.sqrt(np.mean(window(delta, rect) ** 2)))
                                      for name, rect in AREAS.items()},
                motion_first_last=pixel_delta(motion[0], motion[-1]), asphalt=glints(asphalt),
                movies={name: ev.sha((directory / f"{name}.mp4").read_bytes()) for name in ("lemon", "asphalt")})
        stock = read_movie(before / "asphalt-profile.mp4", ASPHALT_SIZE, 81)
        checks["asphalt_profile"] = glints(stock)
    return result


def trial(fixtures, output, candidate_depth, cargo_seed):
    source_commit = ev.git("rev-parse", "HEAD").decode().strip()
    source_hashes = renderer_inputs()
    source_dirty = bool(ev.git("status", "--porcelain", "--", *source_hashes))
    current = (VIEWER / "src/fresh-oil.json").read_bytes()
    baseline = json.loads(current)
    if not isfinite(candidate_depth) or candidate_depth <= 0 or candidate_depth == baseline["loaded_depth_um"]:
        raise ValueError("choose a positive, finite transition depth different from the current finish")
    candidate = {**baseline, "loaded_depth_um": candidate_depth}
    recipes = (baseline, candidate)
    catalog_hash = ev.sha((VIEWER / "src/render-profiles.json").read_bytes())
    if not (VIEWER / "node_modules").is_dir():
        raise ValueError("run npm ci --prefix integrations/web-viewer before capturing WebGL")
    if cargo_seed is not None and (not cargo_seed.is_dir() or output.is_relative_to(cargo_seed)):
        raise ValueError("the Cargo seed must be an existing directory outside the new run directory's ancestry")
    output.mkdir(parents=True)
    native, surfaces = {}, {}
    for name, revision, view in (("lemon", 154, (0, 0, 600, 300)), ("ground", 0, AREAS["cloth"]),
                                 ("asphalt", 106, (236, 202, 152, 95))):
        state, info = read_capture(fixtures / name, name)
        if state.stamp.revision != revision or state.layout.view != view:
            raise ValueError(f"unexpected frozen source registration for {name}")
        folder = output / name
        folder.mkdir()
        (folder / "snapshot.brsl").write_bytes(encode(state))
        info["fields"] = native_maps(state, folder, recipes, AREAS if name == "lemon" else {})
        native[name] = info
        surfaces[name] = state
    bare = surfaces["ground"]
    lemon_ground = np.frombuffer(surfaces["lemon"].ground, "<f4").reshape(300, 600)
    if bare.height != bare.ground or bare.ground != window(lemon_ground, bare.layout.capture).tobytes():
        raise ValueError("the bare control must share the painted cloth's registered ground")

    def verify_inputs():
        if renderer_inputs() != source_hashes:
            raise ValueError("renderer inputs changed during capture")
        for name, info in native.items():
            for file, digest in (("manifest.json", "manifest_sha256"), ("fields.bin", "fields_sha256")):
                if ev.sha((fixtures / name / file).read_bytes()) != info[digest]:
                    raise ValueError(f"frozen input changed during capture: {name}/{file}")

    with TemporaryDirectory(dir=output, prefix="source-") as temporary:
        target = Path(temporary) / "target"
        if cargo_seed is not None:
            shutil.copytree(cargo_seed, target)
        binaries = set()
        for tag, recipe_bytes in (("current", current), ("candidate", (json.dumps(candidate, indent=2) + "\n").encode())):
            verify_inputs()
            directory = output / tag
            (directory / "fframes").mkdir(parents=True)
            (directory / "web").mkdir()
            executable, viewer = build_variant(Path(temporary) / tag, recipe_bytes, target)
            digest = ev.sha(executable.read_bytes())
            if digest in binaries:
                raise ValueError("the two recipes produced the same FFrames executable")
            binaries.add(digest)
            render_variant(fixtures, directory, native, executable, viewer, tag == "current", catalog_hash)
    checks = measure_pair(output, ("fframes", "web"))
    verify_inputs()
    ev.save(output / "result.json", dict(
        renderer_source_commit=source_commit, renderer_inputs_sha256=source_hashes, renderer_inputs_dirty=source_dirty,
        catalog_sha256=catalog_hash, driver_sha256=source_hashes[DRIVER.relative_to(ev.ROOT).as_posix()],
        recipes=dict(zip(("current", "candidate"), recipes)), native=native, fps=FPS,
        detail_xywh=DETAIL, region_xywh=AREAS, asphalt_flecks_xywh=ASPHALT_FLECKS,
        checks=checks))


def render_variant(fixtures, directory, native, executable, viewer, current, catalog_hash):
    jobs, reports = [], {}

    def shot(name, source, size, key, *, crop=None, end=None, frames=None, finish=FINISH):
        view = native[source]["view_xywh"]
        x, y, w, h = crop or (0, 0, *view[2:])
        aspect = size[0] / size[1]
        zoom = 1.18 * max(view[3], view[2] / aspect) / min(h, w / aspect)
        camera = dict(tilt=10 if frames else 0, azimuth=310 if source == "asphalt" else 55, zoom=zoom,
                      aim=[view[0] + x + w / 2, view[1] + y + h / 2])
        job = dict(wire=str(directory.parent / source / "snapshot.brsl"), appearance=PROFILE,
                   surfaceFinish=finish, captureGround=True, identity=native[source]["identity"],
                   camera=camera, size=size, light=dict(azimuth=key[0], elevation=key[1]))
        options = dict(crop=crop, light=key, long_edge=max(size), tilt=camera["tilt"],
                       camera_azimuth=camera["azimuth"], finish=finish)
        suffix = ".png"
        if frames:
            web_frames = directory / "web" / name
            web_frames.mkdir()
            sequence = [dict(png=str(web_frames / f"{i:03d}.png"), light=light)
                        for i, light in enumerate(light_sequence(key, end, frames))]
            job.update(png=sequence[0]["png"], sweep=sequence[1:])
            options.update(light_to=end, hold=frames / FPS)
            suffix = ".mp4"
        else:
            job["png"] = str(directory / "web" / f"{name}.png")
        jobs.append(job)
        reports[name] = fframes(executable, fixtures / source,
                                directory / "fframes" / f"{name}{suffix}", options)
        report = reports[name]["result"]
        if report["appearance_catalog_sha256"] != catalog_hash or report["size"] != list(size) or (
                finish == FINISH and report["ground_f32le_sha256"] != native[source]["identity"]["ground"]):
            raise ValueError("FFrames used different render settings or ground")

    shot("delivery", "lemon", DELIVERY, (240.4, 46))
    for name, angle in zip(("angle-a", "angle-b"), ANGLES, strict=True):
        shot(name, "lemon", (600, 300), angle)
        shot(f"ground-{name[-1]}", "ground", (288, 156), angle)
    if current:
        shot("angle-a-repeat", "lemon", (600, 300), ANGLES[0])
    shot("lemon", "lemon", (640, 308), (205, 44), crop=DETAIL, end=(285, 44), frames=60)
    shot("asphalt", "asphalt", ASPHALT_SIZE, (202, 37), end=(269, 31), frames=81)
    if current:
        shot("asphalt-profile", "asphalt", ASPHALT_SIZE, (202, 37), end=(269, 31), frames=81, finish="profile")
    # Read color directly through the FFrames native output entrypoint.
    reports["native-proof"] = fframes(executable, fixtures / "lemon", directory / "fframes/native-proof.png", dict(
        profile="neutral-v1", finish="profile", output_profile="native-grid-v1"))
    if ev.sha(rgb(directory / "fframes/native-proof.png").tobytes()) != native["lemon"]["identity"]["rgb"]:
        raise ValueError("FFrames native pigment proof changed")
    ev.save(directory / "fframes.json", dict(binary_sha256=ev.sha(executable.read_bytes()), shots=reports))
    browser = render_web(viewer, jobs, directory, catalog_hash)
    ev.save(directory / "web.json", browser)
    for job in jobs:
        if "sweep" in job:
            folder = Path(job["png"]).parent
            encode_web_movie(folder, folder.with_suffix(".mp4"))
    for backend in ("fframes", "web"):
        folder = directory / backend
        Image.fromarray(window(rgb(folder / "angle-b.png"), DETAIL)).save(folder / "detail.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for the paired renders and receipt")
    parser.add_argument("--inputs", type=Path, default=FIXTURES, help="directory of lemon, ground and asphalt captures")
    parser.add_argument("--candidate-depth-um", type=float, default=120)
    parser.add_argument("--cargo-seed", type=Path, help="copy a previously built Cargo target into the private build directory")
    args = parser.parse_args()
    trial(args.inputs.resolve(), args.output.resolve(), args.candidate_depth_um,
          args.cargo_seed.resolve() if args.cargo_seed is not None else None)
