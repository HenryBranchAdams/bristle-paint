"""Exercise the material exports through render, journal, fork, crop and historical replay."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

import numpy as np
from PIL import Image

from coupons import ROOT, read_study
from volume_scale import apply, fit


def cli(agent, *args, messages=(), success=True):
    output = subprocess.run([sys.executable, str(agent / "paint.py"), *map(str, args)], text=True,
                            input="".join(json.dumps(m) + "\n" for m in messages), capture_output=True)
    if not success:
        assert output.returncode != 0
        return
    if output.returncode:
        raise RuntimeError(output.stderr)
    return [json.loads(line) for line in output.stdout.splitlines()]


def contents(path):
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        entries = {name: z.read(name) for name in z.namelist()}
    fields = {n[:-4]: np.load(io.BytesIO(v), allow_pickle=False) for n, v in entries.items() if n.endswith(".npy")}
    return fields, entries


def check(tmp, baseline):
    agent = ROOT / "agent"
    comparisons = {}
    fixtures = [baseline.parent / "studies" / s for s in ("two-clean-landings.json", "pickup-smudge-10.json",
                                                          "pickup-smudge-04-4x.json")]
    fixtures += [ROOT / "agent/studies" / s for s in ("straight-and-crossing.json", "pressure-ramp.json",
                                                       "turn-and-reversal.json")]
    for study in fixtures:
        old = cli(baseline, "render", study, tmp / "previous.png")[0]
        new = cli(agent, "render", study, tmp / "new.png")[0]
        assert (tmp / "previous.png").read_bytes() == (tmp / "new.png").read_bytes()
        assert {k: v for k, v in old.items() if k != "image"} == {k: v for k, v in new.items() if k != "image"}
        comparisons[study.stem] = old["image_sha256"]
    doc = read_study("straight-and-crossing", scale=2)
    study = tmp / "study.json"
    study.write_text(json.dumps(doc))
    before = tmp / "before.zip"
    job = cli(agent, "measure", study, before, "--at", 2, "--trace-ms", 35)[0]
    full, raw = contents(before)
    assert full["amount"].shape == (550, 1700) and full["amount"].dtype == np.float32
    assert full["occupied"].dtype == np.bool_ and np.array_equal(full["occupied"], full["amount"] > 0)
    assert np.all(full["amount"] >= 0) and np.all((full["tooth"] >= 0) & (full["tooth"] <= 1))
    assert len(list(csv.DictReader(io.StringIO(raw["contact.csv"].decode())))) > 200
    static = cli(agent, "render", study, tmp / "before.png", "--at", 2)[0]
    assert (tmp / "before.png").read_bytes() == raw["appearance.png"]
    assert np.isclose(full["amount"].sum(dtype=np.float64) / 4, static["on_paper"], rtol=1e-6)
    box = [123, 187, 194, 160]
    x, y, w, h = box
    cut = tmp / "crop.zip"
    cli(agent, "measure", study, cut, "--at", 2, "--crop", *box)
    crop, cut_entries = contents(cut)
    assert all(np.array_equal(v[y:y+h, x:x+w], crop[n]) for n, v in full.items())
    with Image.open(io.BytesIO(raw["appearance.png"])) as a, Image.open(io.BytesIO(cut_entries["appearance.png"])) as b:
        assert a.crop((x, y, x+w, y+h)).tobytes() == b.tobytes()
    # A measurement at an invalid revision or crop must preserve the previous destination.
    original = cut.read_bytes()
    cli(agent, "measure", study, cut, "--at", 99, success=False)
    cli(agent, "measure", study, cut, "--crop", 1699, 0, 20, 10, success=False)
    assert cut.read_bytes() == original
    blank = tmp / "blank.json"
    blank.write_text(json.dumps(dict(doc, actions=[])))
    db = tmp / "session.sqlite"
    requests = [dict(action, id=str(i)) for i, action in enumerate(doc["actions"], 1)]
    read_crop = {"op": "measure", "crop": box}
    server = cli(agent, "serve", db, "--study", blank, messages=[*requests[:2], read_crop, requests[1], {"op": "observe"}])
    assert all(r["ok"] for r in server) and server[-2]["repeated"]
    assert server[-1]["revision_id"] == job["revision_id"] and Path(server[-3]["measurement"]).read_bytes() == original
    restart = cli(agent, "serve", db, messages=[read_crop, *requests[2:], {"op": "measure"}])
    assert all(r["ok"] for r in restart) and Path(restart[1]["measurement"]).read_bytes() == original
    other = tmp / "branch.sqlite"
    cli(agent, "fork", db, 2, other)
    branch = cli(agent, "serve", other, messages=[*requests[2:], {"op": "measure"}])
    replay = tmp / "export.json"
    cli(agent, "export", other, replay)
    flat = tmp / "replay.zip"
    cli(agent, "measure", replay, flat)
    assert Path(branch[-1]["measurement"]).read_bytes() == Path(restart[-1]["measurement"]).read_bytes() == flat.read_bytes()
    # Known synthetic conversion checks the area factor, resolution and mg/mm³ units.
    # These numbers verify arithmetic only and are never a paint calibration.
    scale = fit(before, 83.5, 1.7, .2, "synthetic arithmetic fixture")
    estimated, height = apply(before, scale)
    assert estimated["same_revision_as_fit"] and np.isclose(estimated["predicted_wet_mass_mg"], 83.5)
    assert np.isclose(height.sum() / 1000 * (.2 / 2)**2, 83.5 / 1.7)
    later, _ = apply(flat, scale)
    assert not later["same_revision_as_fit"] and later["predicted_wet_mass_mg"] < 83.5
    try:
        fit(cut, 1, 1, .2, "fixture")
    except ValueError:
        pass
    else:
        raise AssertionError("cropped mass calibration was accepted")
    return dict(render_and_stats_exact=comparisons, amount_matches_ledger=True,
                native_crop_exact=True, rendered_appearance_exact=True, failed_output_preserved=True,
                observation_read_only=True, restart_exact=True, fork_and_export_exact=True,
                replay_measurement_sha256=hashlib.sha256(flat.read_bytes()).hexdigest(),
                synthetic_volume_scale_arithmetic_passed=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("previous_agent", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    with tempfile.TemporaryDirectory() as d:
        result = check(Path(d), a.previous_agent.resolve())
    a.output.write_text(json.dumps(result, indent=2) + "\n")
