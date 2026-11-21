"""Exercise the public optical commands against saved strokes and an independent film calculation."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np
from PIL import Image

from hiding_power import slab
from lift_photometry import DEST, ROOT, save
from finite_film import Material
import paint


CLI = ROOT / "agent/paint.py"
STUDY = ROOT / "evidence/wet-crossing-14.json"
PALETTE = DEST / "blue-fit-palette.json"


def run(*args, valid=True):
    p = subprocess.run([sys.executable, str(CLI), *map(str, args)], capture_output=True, text=True)
    if valid:
        p.check_returncode()
        return json.loads(p.stdout)
    assert p.returncode and p.stderr, args


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def plane(pack, name):
    return np.load(io.BytesIO(pack.read(name + ".npy")), allow_pickle=False)


def check(directory):
    doc = json.loads(STUDY.read_text())
    expected = json.loads((ROOT / "evidence/public-checks.json").read_text())
    check = {}
    output = directory / "test.png"
    colors = ROOT.parent / "flat-oil-color-texture"
    for name, record in expected["swatches"].items():
        read = run("render", colors / f"studies/{name}.json", output)
        assert output.read_bytes() == (colors / f"evidence/revised/{name}.png").read_bytes()
        assert sha(output) == record["approved_color_replay"] == read["image_sha256"]
    check["approved_swatch_sha256"] = {k:r["approved_color_replay"] for k,r in expected["swatches"].items()}
    native = run("render", STUDY, output)
    assert sha(output) == expected["artist_stroke_hash"] == native["image_sha256"]
    proof = run("render", STUDY, output, "--film-palette", PALETTE)
    assert sha(output) == sha(DEST / "14-public-film.png") == proof["image_sha256"]
    assert sha(PALETTE) == proof["film_palette_sha256"]
    for key in native.keys() - {"image_sha256"}:
        assert native[key] == proof[key], key
    with Image.open(output) as full, Image.open(DEST / "14-fitted-film.png") as independent:
        crop = full.crop((48, 48, 560, 752)).resize(independent.size, Image.Resampling.BOX)
        np.testing.assert_array_equal(crop, independent)
    check["artist_stroke_sha256"] = native["image_sha256"]
    check["experimental_stroke_sha256"] = sha(output)
    check["independent_registered_render_exact"] = True

    broken = json.loads(PALETTE.read_text())
    broken["paints"]["donor"]["load_color"] = "#102030"
    bad = directory / "wrong-paint.json"
    bad.write_text(json.dumps(broken))
    run("render", STUDY, output, "--film-palette", bad, valid=False)
    assert sha(output) == proof["image_sha256"]
    native_blank = run("render", STUDY, output, "--at", 0)
    assert run("render", STUDY, output, "--at", 0, "--film-palette", PALETTE)["image_sha256"] == native_blank["image_sha256"]

    short = directory / "motion-study.json"
    short.write_text(json.dumps(dict(format=doc["format"], seed=doc["seed"], brushes={"donor":8},
        canvas=dict(width=64, height=48, paper="#e9dfc5"), actions=[doc["actions"][0],
            dict(op="stroke", brush="donor", points=[[0,8,20,.3,65],[160,38,22,.7,65],[240,56,25,0,65]])])))
    frames, motion = directory / "frames", directory / "motion"
    run("render", short, output, "--film-palette", PALETTE, "--frames", frames, "--motion", motion, "--fps", 25)
    timeline = json.loads((motion / "timeline.json").read_text())
    assert len(timeline) > 3 and timeline[-1]["time_ms"] == 240
    assert sha(frames / "00002.png") == sha(motion / timeline[-1]["file"]) == sha(output)
    assert len({sha(motion / t["file"]) for t in timeline}) >= 3
    check["optical_motion_frames"] = len(timeline)

    full_path = DEST / "crossing-14-backings.zip"
    cut = [100, 485, 48, 64]
    bundle = directory / "cut.zip"
    receipt = run("backings", STUDY, bundle, "--crop", *cut)
    assert receipt["revision_id"] == expected["artist_revision_id"]
    with ZipFile(bundle) as cropped, ZipFile(full_path) as full:
        meta = json.loads(full.read("metadata.json"))
        assert meta["original_revision_id"] == receipt["revision_id"]
        x = cut[0] - meta["crop_xywh"][0]
        y = cut[1] - meta["crop_xywh"][1]
        for name in ("amount", "tracer", "contrast_ratio", "backing_difference"):
            np.testing.assert_array_equal(plane(cropped, name), plane(full, name)[y:y+cut[3], x:x+cut[2]])
        for name in ("dark-bare.png", "light-bare.png", "dark-coated.png", "light-coated.png"):
            a = np.asarray(Image.open(io.BytesIO(full.read(name))))
            b = np.asarray(Image.open(io.BytesIO(cropped.read(name))))
            np.testing.assert_array_equal(a[y:y+cut[3], x:x+cut[2]], b)
    original = directory / "stroke.sqlite"
    paint.new_session(original, doc)
    session = paint.Session(original)
    try:
        live = session.handle(dict(op="backings", crop=cut))
        assert Path(live["measurement"]).read_bytes() == bundle.read_bytes()
        digest = sha(bundle)
        for dark, light in ((.75, .053), (.053, .053), (.053, .05300001), ("nan", .75)):
            run("backings", STUDY, bundle, "--crop", *cut, "--dark", dark, "--light", light, valid=False)
            assert sha(bundle) == digest
        early = session.handle(dict(op="backings", crop=cut, at=3))
        fork_db = directory / "checkpoint.sqlite"
        paint.fork(original, 3, fork_db)
        fork = paint.Session(fork_db)
        try:
            at_fork = fork.handle(dict(op="backings", crop=cut))
            assert at_fork["revision_id"] == early["revision_id"]
            assert Path(at_fork["measurement"]).read_bytes() == Path(early["measurement"]).read_bytes()
        finally:
            fork.close()
        assert session.handle(dict(op="observe"))["revision_id"] == receipt["revision_id"]
    finally:
        session.close()
    run("backings", STUDY, bundle, "--at", 0, "--crop", *cut)
    with ZipFile(bundle) as blank:
        assert np.all(plane(blank, "backing_difference") == 1)
        assert np.all(plane(blank, "amount") == 0) and np.all(plane(blank, "tracer") == 0)
    check["registered_revision_id"] = receipt["revision_id"]
    check["paired_backing_bundle_sha256"] = sha(full_path)
    check["cli_and_live_observation_exact"] = True
    check["prior_revision_and_fork_exact"] = True
    check["cropped_reading_exact"] = True
    check["bare_backing_difference"] = 1.
    check["rejected_invalid_cards_and_mismatched_paint_without_overwrite"] = True

    palette = json.loads(PALETTE.read_text())
    donor, fresh = [palette["paints"][k] for k in palette["native_pair"]]
    material = Material(palette, *palette["native_pair"])
    ground = np.array([.05, .27, .77])
    errors = []
    for fraction in (0., .4, 1.):
        k, s = [np.asarray(fresh[t])*(1-fraction) + np.asarray(donor[t])*fraction for t in ("absorption", "scattering")]
        for depth in (0., 1e-7, .0025, .09, 1., 1000.):
            expected_rgb = slab(depth, k, s, ground)
            half = material.coat(ground, fraction, depth/2)
            for actual in (material.coat(ground, fraction, depth), material.coat(half, fraction, depth/2)):
                errors.append(float(np.max(abs(actual - expected_rgb))))
    check["maximum_uniform_layer_reflectance_error"] = max(errors)
    assert max(errors) < 1e-11
    return check


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        save(DEST / "public-checks.json", check(Path(tmp)))
