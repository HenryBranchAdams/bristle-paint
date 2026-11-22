"""Test a looser pressure solve against matched and independently replayed prefixes."""
import argparse
import ctypes as ct
import hashlib
from pathlib import Path
import platform
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

import numpy as np

from counterweight import EVIDENCE, GESTURE_SHA, ROOT, write_report
from counterweight_pressure import FIELDS, local_rim, local_source, replace, wide_fixture
from leveling_cost import dense
from pressure_receivers import MATERIAL_FIELDS
import engine


FACTORS = {"stock": 1e-16, "loose": 1e-12}


def instrument(work):
    source = work / "bristle.cpp"
    source.write_text(local_source() + '''
extern "C" void bp_scratch_energy_factor(double value) {
    pressure_experiment_factor = value;
}
''')
    rim = replace(local_rim(), "double tolerance=energy*energy_cutoff;",
                  "double tolerance=energy*pressure_experiment_factor;")
    (work / "pressure_rim.hpp").write_text("static double pressure_experiment_factor = 1e-16;\n" + rim)
    for header in engine.SOURCE.parent.glob("*.hpp"):
        if header.name != "pressure_rim.hpp":
            (work / header.name).symlink_to(header)
    with patch.multiple(engine, ROOT=work, SOURCE=source, _BINDING=None):
        engine.compile_native(work / "bin" / engine.native_name())
        lib = engine.binding()
    lib.bp_probe_stroke.argtypes = [ct.c_void_p, np.ctypeslib.ndpointer(np.float64, flags="C_CONTIGUOUS")]
    lib.bp_probe_stroke.restype = None
    lib.bp_scratch_energy_factor.argtypes = [ct.c_double]
    lib.bp_scratch_energy_factor.restype = None
    return lib


def snapshot(brush):
    return dict(rgb=np.frombuffer(brush.pixels()[2], np.uint8).reshape(-1, 3),
                fields={name: np.asarray(brush.surface(name)) for name in MATERIAL_FIELDS},
                stats=brush.stats())


def digest(state):
    return dict(rgb=hashlib.sha256(state["rgb"]).hexdigest(),
                fields={name: hashlib.sha256(field).hexdigest() for name, field in state["fields"].items()},
                stats=state["stats"])


def delta(a, b):
    rgb = np.abs(a["rgb"].astype(np.int16) - b["rgb"])
    fields = {}
    for name, field in a["fields"].items():
        diff = field.astype(np.float64) - b["fields"][name]
        fields[name] = dict(cells_changed=int(np.count_nonzero(diff)), max_abs=float(np.abs(diff).max()),
                            mean_abs=float(np.abs(diff).mean()), signed_sum=float(diff.sum()))
    return dict(rgb_pixels_changed=int(np.any(rgb, axis=1).sum()), rgb_pixels=len(rgb),
                max_channel_delta=int(rgb.max()), mean_channel_delta=float(rgb.mean()),
                materials=fields, exact_statistics=(a["stats"] == b["stats"]))


def probe(brush, lib):
    counts = np.zeros(len(FIELDS))
    lib.bp_probe_stroke(brush.handle, counts)
    return counts


def run(lib, doc, cutoff, prefix_cutoff):
    lib.bp_scratch_energy_factor(prefix_cutoff)
    with patch.object(engine, "_BINDING", lib), engine.Engine(doc) as brush:
        for action in doc["actions"][:-1]:
            brush.apply(action)
        prefix = snapshot(brush)
        start_phase = probe(brush, lib)
        lib.bp_scratch_energy_factor(cutoff)
        start = perf_counter()
        brush.apply(doc["actions"][-1])
        wall = perf_counter() - start
        phase = dict(zip(FIELDS, (probe(brush, lib) - start_phase).tolist()))
        final = snapshot(brush)
        stats = final["stats"]
        tracer = stats.get("tracer")
        canvas_donor = brush.lib.bp_canvas_donor(brush.handle)
        donor_balance = None
        if tracer:
            donor_balance = tracer["supplied"] - tracer["wiped"] - canvas_donor - sum(tracer["on_brushes"].values())
        return dict(wall_s=wall, phase=phase), prefix, final, dict(
            paint=stats["balance_error"], donor=donor_balance, canvas_donor=canvas_donor)


def experiment(lib, name, doc):
    trials, references, outputs = [], {}, {}
    stock_prefix = None
    for repeat in range(4):
        order = tuple(FACTORS) if repeat % 2 == 0 else tuple(reversed(FACTORS))
        timings = {}
        for key in order:
            timing, prefix, after, residual = run(lib, doc, FACTORS[key], FACTORS["stock"])
            prefix_digest = digest(prefix)
            if stock_prefix is None:
                stock_prefix = prefix_digest
            assert stock_prefix == prefix_digest
            entry = dict(**digest(after), native_ledger=residual)
            if key not in references:
                references[key] = after
                outputs[key] = entry
            assert outputs[key] == entry
            timings[key] = timing
        trials.append(dict(order=order, runs=timings))
        print(name, repeat + 1, {key: round(timing["wall_s"], 4) for key, timing in timings.items()}, flush=True)

    durations, counts = {}, {}
    for key in FACTORS:
        samples = [row["runs"][key] for row in trials]
        values = {"wall": [row["wall_s"] for row in samples]}
        values.update({phase: [row["phase"][phase + "_s"] for row in samples]
                       for phase in ("setup", "withdraw", "solve", "route")})
        durations[key] = {phase: dict(median=median(series), minimum=min(series), maximum=max(series))
                          for phase, series in values.items()}
        counts[key] = {field: samples[0]["phase"][field] for field in
                       ("cg_iterations", "cg_iterations_x_cells", "solve_calls", "routed_cells")}
    _, loose_prefix, loose_final, loose_ledger = run(lib, doc, FACTORS["loose"], FACTORS["loose"])
    _, baseline_prefix, baseline_final, _ = run(lib, doc, FACTORS["stock"], FACTORS["stock"])
    assert digest(baseline_final)["rgb"] == outputs["stock"]["rgb"]
    return dict(case=name, canvas=[doc["canvas"][k] for k in ("width", "height")],
                common_prefix=stock_prefix, timings=durations, counts=counts, trials=trials, output=outputs,
                final_difference=delta(references["stock"], references["loose"]),
                from_start=dict(prefix=delta(baseline_prefix, loose_prefix),
                                final=delta(baseline_final, loose_final), loose_ledger=loose_ledger,
                                loose_output=digest(loose_final)))


def main(args):
    panel = dense()
    panel.pop("leveling")
    report = dict(native=engine.NATIVE_ID, platform=platform.platform(),
                  commit=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                  factors=FACTORS, gesture_sha256=GESTURE_SHA,
                  compiler=subprocess.check_output(["c++", "--version"], text=True).splitlines()[0],
                  scope="Single binary, final stroke timed in four interleaved repeats; common stock prefix.",
                  cases=[])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="bristle-pressure-tolerance-") as folder:
        lib = instrument(Path(folder))
        for name, doc in (("dense-turn", panel), ("Counterweight-wide", wide_fixture(args.archive))):
            report["cases"].append(experiment(lib, name, doc))
            write_report(args.output, report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--output", type=Path, default=EVIDENCE / "pressure/tolerance.json")
    main(parser.parse_args())
