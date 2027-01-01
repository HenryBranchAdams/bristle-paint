"""Native bindings shared by the finite-film simulator and optical bench."""

from __future__ import annotations

import ctypes as ct
from functools import lru_cache, wraps
import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import threading

from .engine import number
from .oil_mixture import optical_rows
from . import pigments

_SRC = Path(__file__).parent / "src"
_FILES = sorted(_SRC.glob("impasto.*")) + sorted(_SRC.glob("impasto_*")) + [_SRC / "parallel_rows.hpp"]
_Transfer = ct.CFUNCTYPE(ct.c_int, ct.c_void_p, ct.c_int)
_Observer = ct.CFUNCTYPE(None, ct.c_int)


class _Light(ct.Structure):
    _fields_ = [
        (k, ct.c_float)
        for k in (
            "azimuth",
            "elevation",
            "radius",
            "fill",
            "gloss",
            "x",
            "y",
            "width",
            "height",
            "tilt",
            "bearing",
            "exposure",
            "focus_um",
        )
    ] + [("samples", ct.c_int), ("aa", ct.c_int), ("spectrum", ct.POINTER(ct.c_float))]


class _Emitter(ct.Structure):
    _fields_ = [
        (k, ct.c_float)
        for k in ("azimuth", "elevation", "distance", "width", "height", "roll", "x", "y", "power", "bars")
    ] + [("columns", ct.c_int), ("rows", ct.c_int), ("spectrum", ct.POINTER(ct.c_float))]


class _Room(ct.Structure):
    _fields_ = [
        ("lights", ct.POINTER(_Emitter)),
        ("count", ct.c_int),
        ("bounces", ct.c_int),
        ("camera", ct.c_float),
        ("aperture", ct.c_float),
        ("subsurface", ct.c_float),
        ("seed", ct.c_uint32),
    ]


class _Pose(ct.Structure):
    _fields_ = [(k, ct.c_float) for k in ("ms", "x", "y", "pressure", "angle", "lean")]


@lru_cache(maxsize=6)
def _native(historical=False, fibres=False, swept=False):
    digest = hashlib.sha256(b"\0".join(f.read_bytes() for f in _FILES)).hexdigest()[:20]
    suffix = ".dylib" if sys.platform == "darwin" else ".so"
    folder = Path(tempfile.gettempdir()) / f"bristle-paint-{os.getuid()}"
    mode = "revigo" if historical else "studio"
    if fibres:
        mode += "-fibres"
    if swept:
        mode += "-swept"
    target = folder / f"impasto-{mode}-{platform.machine()}-{digest}{suffix}"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    st = folder.lstat()
    if folder.is_symlink() or st.st_uid != os.getuid() or st.st_mode & 0o022:
        raise RuntimeError("unsafe native build cache")
    if not target.exists():
        compiler = os.environ.get("CXX") or shutil.which("c++")
        if not compiler:
            raise RuntimeError("building Impasto needs a C++17 compiler")
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            lib = Path(tmp) / target.name
            subprocess.run(
                [
                    compiler,
                    "-std=c++17",
                    *(["-DBP_REVIGO"] if historical else []),
                    *(["-DBP_FIBRES"] if fibres else []),
                    *(["-DBP_SWEPT"] if swept else []),
                    "-O3",
                    "-ffp-contract=off",
                    "-fPIC",
                    "-pthread",
                    "-dynamiclib" if sys.platform == "darwin" else "-shared",
                    str(_SRC / "impasto.cpp"),
                    "-o",
                    str(lib),
                ],
                check=True,
            )
            try:
                os.link(lib, target)
            except FileExistsError:
                pass
    api = ct.CDLL(str(target))
    ptr, integer, real, seed = ct.c_void_p, ct.c_int, ct.c_float, ct.c_uint32
    signatures = {
        "body_create": (ptr, integer, integer, real, seed, real, real, real, real, real, real, ptr),
        "body_delete": (None, ptr),
        "body_rheology": (None, ptr, real, real, real, real),
        "body_copy": (ptr, ptr),
        "body_checkpoint": (integer, ptr, integer, integer, integer, _Transfer),
        "body_press": (integer, ptr, ptr, *([integer] * 7), *([real] * 4), ptr),
        "body_location": (None, ptr, integer, integer, integer, real),
        "body_import": (integer, ptr, ptr, integer),
        "body_exchange": (None, ptr, ptr),
        "body_brush": (integer, ptr, real, integer, seed),
        "body_wipe": (integer, ptr, integer, real),
        "body_comb": (integer, ptr, integer),
        "body_tines": (integer, ptr, integer, integer, ptr),
        "body_trial": (None, ptr),
        "body_restore": (None, ptr),
        "body_dip": (integer, ptr, integer, ptr, integer, real, real, real, real, integer, ptr),
        "body_flick": (
            integer,
            ptr,
            integer,
            real,
            real,
            real,
            real,
            real,
            real,
            real,
            real,
            integer,
            ptr,
            ptr,
        ),
        "body_stroke": (integer, ptr, integer, ptr, integer, real, real, integer, real, real, ptr),
        "body_edge_observe": (integer, ptr, integer, integer, *([real] * 8), integer, integer, _Observer, ptr),
        "body_roll": (integer, ptr, integer, integer, *([real] * 4), *([ptr, integer] * 3),
                      real, integer, integer, _Observer, ptr),
        "body_dirty": (integer, ptr, ptr),
        "body_dry": (integer, ptr),
        "body_settle": (integer, ptr, real, integer),
        "body_stats": (None, ptr, ptr),
        "body_storage": (None, ptr, ptr),
        "body_scratch": (ct.c_uint64, ptr),
        "body_probe": (None, ptr, ptr, integer, ptr),
        "body_plane": (None, ptr, integer, ptr, integer, integer, integer, integer),
        "body_field": (integer, ptr, real, integer, integer, integer, integer, ptr),
        "body_plate": (ptr, ptr, integer, real, integer, integer, integer, integer),
        "body_refresh": (integer, ptr, ptr),
        "body_sync": (None, ptr, ptr),
        "plate_new": (ptr, integer, integer, real, integer, integer),
        "plate_plane": (None, ptr, integer, integer, integer, ptr, integer),
        "plate_bands": (None, ptr, integer, integer, ptr, integer),
        "plate_valid": (integer, ptr),
        "plate_finish": (integer, ptr),
        "plate_legacy": (ptr, integer, integer, real, ptr, ptr, ptr, ptr),
        "plate_delete": (None, ptr),
        "plate_render": (integer, ptr, ptr, integer, integer, ct.POINTER(_Light), ct.POINTER(_Room)),
    }
    if historical:
        signatures["match"] = (None, ptr, ptr, real, real, seed, ptr)
        signatures["body_match"] = (None, ptr, ptr, integer, ptr, real, real, seed, ptr)
    for key, (result, *args) in signatures.items():
        fn = getattr(api, "bp_" + key)
        fn.restype = result
        fn.argtypes = args
    return api


@lru_cache(maxsize=2)
def _rows(historical=False):
    # Smooth daylight metamer basis from OilSpectrum::interpolate.
    red = (
        0.17811340,
        0.13577683,
        0.09384117,
        0.05373227,
        0.01964931,
        *([0.0] * 12),
        0.03774278,
        0.20314459,
        0.46454969,
        0.73309650,
        0.92357591,
        *([1.0] * 9),
    )
    blue = (
        0.82188660,
        0.86422317,
        0.90615883,
        0.94626773,
        0.98035069,
        1.0,
        0.98820048,
        0.89512693,
        0.71843927,
        0.49404070,
        0.27341514,
        0.10457864,
        0.01592897,
        0.0,
        0.0,
        0.0,
        0.00496917,
        0.03572121,
        0.04906055,
        0.03865937,
        0.01777867,
        0.00265462,
        *([0.0] * 9),
    )
    data = optical_rows()
    rows = []
    for j, (r, b) in enumerate(zip(red, blue, strict=True)):
        if historical:
            rows.extend((*data[j * 13 + 10 : j * 13 + 13], r, 1 - r - b, b))
            rows.extend(p[key][j] for key in ("K", "S") for p in pigments._library())
        else:
            rows.extend((*data[j * 13 : j * 13 + 13], r, 1 - r - b, b))
    return (ct.c_float * len(rows))(*rows)


def _rgb(color):
    if (
        not isinstance(color, str)
        or len(color) != 7
        or color[0] != "#"
        or any(c not in "0123456789abcdefABCDEF" for c in color[1:])
    ):
        raise ValueError("expected a #rrggbb color")

    def linear(x):
        return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4

    return tuple(linear(int(color[i : i + 2], 16) / 255) for i in (1, 3, 5))


def _check(result):
    if not result:
        raise MemoryError("native oil panel allocation failed")
    return result


def _dimensions(w, h, *, material=False):
    number(w, "width", 1, 16384, True)
    number(h, "height", 1, 16384, True)
    limit = 64 if material else 32
    if w * h > limit * 1024 * 1024:
        raise ValueError(f"panel exceeds {limit} megapixels")
    return w, h


def _locked(method):
    # CDLL releases the GIL. Keep native pointers alive for the full
    # duration of a read and serialize mutations of an individual panel.
    @wraps(method)
    def call(self, *args, **kwargs):
        with self._lock:
            if not self._handle:
                raise RuntimeError("closed oil panel or plate")
            if getattr(self, "_observing", False) and method.__name__ not in {
                "dirty_rect", "field", "filaments", "match", "pixels", "plate",
                "probe", "stats", "storage", "surface", "window",
            }:
                raise RuntimeError("the moving blade is read-only during observation")
            return method(self, *args, **kwargs)

    return call


def _readonly(name):
    return property(lambda self: getattr(self, "_" + name))


class _Resource:
    _handle = None
    width = _readonly("width")
    height = _readonly("height")
    pitch_um = _readonly("pitch_um")

    def _attach(self, api, handle, free, w, h, pitch):
        self._lock = threading.RLock()
        self._api = api
        self._free = free
        self._handle = _check(handle)
        self._width, self._height, self._pitch_um = w, h, pitch

    def __copy__(self):
        raise TypeError("use save and load to copy a paint resource")

    def __reduce__(self):
        raise TypeError("use save and load to serialize a paint resource")

    @_locked
    def __enter__(self):
        return self

    def close(self):
        if self._handle:
            with self._lock:
                if self._handle:
                    self._free(self._handle)
                    self._handle = None

    def __exit__(self, *exc):
        self.close()

    def __del__(self):
        self.close()
