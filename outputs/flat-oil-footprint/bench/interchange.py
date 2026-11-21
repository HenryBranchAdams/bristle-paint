"""Move the brush between real replay checkpoints while keeping the receiving canvas and clock intact."""
import argparse
from contextlib import ExitStack
import ctypes as ct
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PREVIOUS = ROOT.parent / "flat-oil-curvature"
sys.path.insert(0, str(ROOT / "agent"))
import engine
sys.path.insert(1, str(PREVIOUS / "bench"))
from series import GROUND, coupons, save, settings


def instrument():
    normal = engine.binding()
    source = ROOT / "bench/exchange.cpp"
    code = hashlib.sha256(source.read_bytes()).hexdigest()[:12]
    directory = Path(tempfile.gettempdir()) / f"bristle-paint-{os.getuid()}"
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / ("exchange-" + code + "-" + engine.native_name())
    if not target.exists():
        fd, temporary = tempfile.mkstemp(dir=directory)
        os.close(fd)
        try:
            subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", "-O3", "-fno-fast-math",
                            "-ffp-contract=off", "-fPIC", "-dynamiclib" if sys.platform == "darwin" else "-shared",
                            str(source), "-o", temporary], check=True)
            os.replace(temporary, target)
        finally:
            Path(temporary).unlink(missing_ok=True)
    lib = ct.CDLL(str(target))
    for name, original in vars(normal).items():
        if name.startswith("bp_"):
            fn = getattr(lib, name)
            fn.restype, fn.argtypes = original.restype, original.argtypes
    for name in ("experiment_copy", "experiment_exchange"):
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = ct.c_int, [ct.c_void_p, ct.c_void_p]
    engine._BINDING = lib
    return lib


def prepare(scale, bed, mode):
    actions = [coupons.load(.8), coupons.stroke([[0,35,11,.64,90],[530,35,64,.64,90]]),
               dict(op="wipe", brush="flat"), coupons.pull(6,67,pressure=.36),
               coupons.pull(84,137,pressure=.36), coupons.pull(159,212,pressure=.36)]
    doc = coupons.document(bed, "three adjoining cotton coupons", scale, actions, width=225)
    if mode != "center":
        doc["footprint"] = mode
    return doc


def run(mode, scales, folder):
    lib = instrument()
    folder.mkdir(parents=True, exist_ok=True)
    coupons.SETTINGS = settings("graph", "faces")
    with np.load(GROUND / "evidence/cotton-grounds.npz") as source:
        bed = coupons.atlas(source["plain_relief_um"], 3)
    docs = {r:prepare(r, bed, mode) for r in scales}
    endpoint_grids = (min(scales), max(scales)) if len(scales)>1 else tuple(scales)
    cases = {}
    fields, hairs = {}, {}

    def record(state, path, tile):
        n = 75 * path[-1]
        name = "".join(map(str, path))
        if tile:
            slab = np.asarray(state.surface("tracer", (n*tile, 0, n, n))).reshape(n,n)
            fields[name] = slab.copy()
            if tile == 2 and len(set(path)) == 1:
                fields[name + "_first_final"] = np.asarray(
                    state.surface("tracer", (n,0,n,n))).reshape(n,n).copy()
        hairs[name] = np.asarray(state.hair_states("flat")).reshape(-1, len(engine.HAIR_FIELDS)).copy()
        cases[name] = dict(**coupons.audit(state), ordinal_grid_path=list(path))
        if tile:
            cases[name]["donor_on_new_tile"] = float(fields[name].sum(dtype=float)/path[-1]**2)

    with ExitStack() as stack:
        def branch(world, r, source):
            copy = stack.enter_context(engine.Engine(docs[r]))
            assert lib.experiment_copy(copy.handle, world.handle)
            copy.tracer_in_use = True
            assert lib.experiment_exchange(copy.handle, source.handle)
            return copy

        crossing, first = {}, {}
        for r in scales:
            state = stack.enter_context(engine.Engine(docs[r]))
            for action in docs[r]["actions"][:4]:
                state.apply(action)
            crossing[r] = state
            record(state, (r,), 0)
            print(f"{mode} crossed at {r}x", flush=True)
        for a in scales:
            for b in scales:
                if a != b and not (a in endpoint_grids and b in endpoint_grids):
                    continue
                state = branch(crossing[b], b, crossing[a])
                state.apply(docs[b]["actions"][4])
                first[a,b] = state
                record(state, (a,b), 1)
        for (a,b), state in first.items():
            for c in scales:
                if c != b and not all(i in endpoint_grids for i in (a,b,c)):
                    continue
                # If the first canvas has the required pitch, keep its entire history.
                # Otherwise the receiver retains its own original two painted coupons.
                world = state if b == c else first[c,c]
                with engine.Engine(docs[c]) as dest:
                    assert lib.experiment_copy(dest.handle, world.handle)
                    dest.tracer_in_use = True
                    assert lib.experiment_exchange(dest.handle, state.handle)
                    dest.apply(docs[c]["actions"][5])
                    record(dest, (a,b,c), 2)
            print(f"{mode} printed from {a}x via {b}x", flush=True)
    for r in scales:
        if mode == "center":
            with np.load(PREVIOUS / "evidence" / f"donor-graph-{r}x.npz") as archived:
                key = str(r)*3
                assert np.array_equal(fields[key], archived["second"])
                assert np.array_equal(fields[key + "_first_final"], archived["first"])
    np.savez_compressed(folder/"donor.npz", **fields)
    np.savez_compressed(folder/"hairs.npz", **hairs)
    save(folder/"exchange.json", dict(kernel=engine.NATIVE_ID, mode=mode, hair_fields=engine.HAIR_FIELDS,
                                     stages=["pickup", "first landing", "second landing"], cases=cases))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", default="center", choices=["center","cell_integral"])
    parser.add_argument("--scales", type=int, nargs="+", default=[1,2,4], choices=[1,2,4])
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    folder = ROOT/"evidence"/"center" if args.mode == "center" else ROOT/"evidence"/"current"/"exchange"
    run(args.mode, sorted(set(args.scales)), args.out or folder)
