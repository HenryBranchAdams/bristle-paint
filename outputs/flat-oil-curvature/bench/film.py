"""Expose the production ridge solver to controlled, cell-centered initial conditions."""
import ctypes
from functools import lru_cache
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent


@lru_cache(maxsize=1)
def kernel():
    inputs = [HERE / "film_fixture.cpp", *sorted((HERE.parent / "agent/src").glob("*"))]
    digest = hashlib.sha256(b"".join(p.read_bytes() for p in inputs)).hexdigest()[:16]
    cache = Path(tempfile.gettempdir()) / ("bristle-film-" + digest)
    cache.mkdir(exist_ok=True)
    library = cache / ("film.dylib" if sys.platform == "darwin" else "film.so")
    if not library.exists():
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            built = Path(tmp) / library.name
            subprocess.run(["c++", "-std=c++17", "-O3", "-fPIC", "-shared", str(inputs[0]), "-o", str(built)],
                           check=True)
            built.replace(library)
    solver = ctypes.CDLL(str(library)).film_run
    i, d = ctypes.c_int, ctypes.c_double
    ar = np.ctypeslib.ndpointer(dtype=np.float64, flags="C_CONTIGUOUS")
    solver.argtypes = [i, i, d, d, d, d, d, i, d, ar, ar, ar, i, ar, ar, ar]
    solver.restype = None
    return solver


def evolve(bed, film, times, *, dx, ratio, rate, threshold=0., fraction=1., faces=True, life=1e12, tag=None):
    bed, film, times = (np.ascontiguousarray(a, dtype=float) for a in (bed, film, times))
    if film.ndim != 2 or film.shape != bed.shape or (film < 0).any():
        raise ValueError("expected a nonnegative film and matching two-dimensional bed")
    if times.ndim != 1 or not len(times) or times[0] < 0 or (np.diff(times) < 0).any():
        raise ValueError("sample times must be ordered and nonnegative")
    if tag is None:
        tag = np.zeros_like(film)
    tag = np.ascontiguousarray(tag, dtype=float)
    if tag.shape != bed.shape or (tag < 0).any() or (tag > 1).any():
        raise ValueError("a passive tag is a concentration per cell")
    state = np.empty((len(times), 3, *film.shape))
    stats = np.empty((len(times), 4))
    kernel()(film.shape[1], film.shape[0], dx, ratio, rate, threshold, fraction, faces, life,
             bed, film, tag, len(times), times, state, stats)
    if not (np.isfinite(state).all() and np.isfinite(stats).all()):
        raise AssertionError("nonfinite native film")
    return state, stats
