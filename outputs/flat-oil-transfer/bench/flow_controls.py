"""Check local draining, analytic flow, an independent solver and the public wait path."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT.parent / "flat-oil-engine"
sys.path.insert(0, str(BASE / "bench"))
import native_controls


def split_waits(run):
    # One almost dry cell separates thicker regions on a sealed uneven base.
    y, x = np.indices((9, 13))
    film = np.zeros((9, 9, 13))
    film[0] = .6 + .22 * np.cos(.8*x + .4*y)
    film[0, 4, 6] = 1e-25
    film[2] = .24 + .16 * np.cos(.9*x - .3*y)
    film[2, 4, 6] = 1.8
    film[3] = (x % 4 == 1)
    film[3, 4, 6] = 1
    initial = run(film, [])
    duration = .16
    solutions = [(n, run(film, [duration/n] * n)) for n in (1, 4, 16, 64, 256)]
    reference = solutions[-1][1]
    rows = []
    for n, fields in solutions:
        row = dict(intervals=n, time_seconds=duration, minimum_paint=float((fields[0]-fields[3]).min()),
                   minimum_tag=float(fields[2].min()), bound_fixed=bool(np.array_equal(fields[3:5],initial[3:5])),
                   relative_volume_error=float(abs(fields[0].sum()/initial[0].sum()-1)),
                   relative_tag_error=float(abs(fields[2].sum()/initial[2].sum()-1)),
                   max_depth_vs_256=float(abs(fields[0]-reference[0]).max()),
                   max_tag_vs_256=float(abs(fields[2]-reference[2]).max()))
        assert row["minimum_paint"] >= 0 and row["minimum_tag"] >= 0 and row["bound_fixed"]
        assert max(row["relative_volume_error"], row["relative_tag_error"]) < 3e-6
        rows.append(row)
    assert rows[3]["max_depth_vs_256"] < rows[0]["max_depth_vs_256"]
    assert rows[3]["max_tag_vs_256"] < rows[0]["max_tag_vs_256"]
    return rows


def draining(tmp):
    binary = tmp / "draining"
    subprocess.run([os.environ.get("CXX","c++"), "-std=c++17", "-O2", "-fno-fast-math", "-ffp-contract=off",
                    str(ROOT / "bench/draining.cpp"), "-o", str(binary)], check=True)
    result = json.loads(subprocess.check_output([binary]))
    fractions = [result[k] for k in ("donor_retained","east_received","south_received","west_received")]
    np.testing.assert_allclose(fractions, [.05,.19,.285,.475], rtol=2e-6, atol=0)
    assert result["donors_limited"] == 1 and result["minimum_depth"] > 0
    assert result["relative_tag_error"] < 2e-6 and result["relative_volume_error"] < 1e-12
    assert result["max_bound_error"] == 0 and result["unrelated_flux"] == .1
    assert abs(result["unrelated_volume_received"] - .1*result["dt"]) < 1e-14
    return result


def main(out):
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        fixture_root = tmp / "fixture"
        (fixture_root / "bench").mkdir(parents=True)
        shutil.copy(BASE / "bench/ridge_fixture.cpp", fixture_root / "bench")
        shutil.copytree(ROOT / "agent/src", fixture_root / "agent/src")
        native_controls.ROOT = fixture_root
        run = native_controls.build(tmp)
        result = dict(local_draining=draining(tmp), split_waits=split_waits(run),
                      directions=native_controls.analytic(run), coats=native_controls.materials(run))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    main(parser.parse_args().output)
