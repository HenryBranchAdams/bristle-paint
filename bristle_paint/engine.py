"""Headless bristle paint bindings and the version-one gesture format. Python 3.9+."""
import ctypes as ct
from array import array
from contextlib import contextmanager
import base64
import binascii
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

from .oil_mixture import WINTON, calibration, optical_rows, volumes

ROOT = Path(__file__).resolve().parent
WET_TOOL_KINDS = {"knife": 0, "pad": 1, "sponge": 2, "brayer": 3}
GAP_ROUTING = {"gap":0,"sliding-gap":1,"layered-slide":2,"layered-flow":3}
RECEDING_CONTACT = ("receding_contact", "shared_receding_contact", "sliding_film")
COAT_EXTINCTION = ("uniform-rgb-v1", "finite-oil-v1")
FORMAT = "bristle-paint/2"
DAY = 86400
MIN_BRUSH_WIDTH_UNITS = 0.25
KNIFE_PROFILES = {"card": (1, 0.), "compliant_edge": (2, 45.)}
OIL_RELIEF_LIGHT_MODEL = "oil-relief-v1"
OIL_SHEEN_MODEL = "oil-relief-v2"
OIL_WINDOW_MODEL = "oil-relief-v3"
OIL_CLOCK_LIGHTS = (OIL_SHEEN_MODEL, OIL_WINDOW_MODEL)
OIL_LIGHTS = (OIL_RELIEF_LIGHT_MODEL, *OIL_CLOCK_LIGHTS)
OIL_RELIEF_LIGHT_LIMITS = {"slope_gain": (0, 32), "wet_depth_um": (.01, 1000)}
CAST_SHADOW_LIMITS = {"azimuth_deg": (-360, 360), "azimuth_halfwidth_deg": (0, 180),
                      "elevation_low_deg": (0, 90), "elevation_high_deg": (0, 90),
                      "direct_fraction": (0, 1), "bias_um": (0, 10000)}
LEGACY_FORMAT = "bristle-paint/1"
BRUSH_STROKE_FIELDS = ("op", "brush", "points", "pressure_displacement")
STROKE_FIELDS = (*BRUSH_STROKE_FIELDS, "tool")
# Saved identifiers are immutable. Values are compliance, pressure splay and hair density.
BRUSH_PROFILES = {
    "firm-sparse-v1": (.55, .65, .48),
    "compliant-dense-v1": (1.35, 1.22, 1.45),
}
# Persisted head versions map in order to the native BrushHead enum after flat.
BRUSH_HEADS = ("round-v1", "filbert-v1", "rake-v1", "fan-v1", "liner-v1", "oil-flat-v1", "oil-flat-v2", "oil-flat-v3",
               "round-v2", "mop-v1", "round-v3", "oil-flat-v4")
BRUSH_TINT_MODEL = "pressure-release-v1"
BRUSH_BLEND_VERSION = 1
BRUSH_BLEND_FRACTIONAL_VERSION = 2
BRUSH_BLEND_TRANSFER_RATE = (.01, 32)
BRUSH_BLEND_LIMITS = {"span": (.15, 4), "length": (.15, 4), "travel_gain": (.001, 16),
                      "falloff": (.10, 8), "leading_bias": (-1, 1)}
# Match Brush::follows_stroke in the native kernel when compacting poses.
PATH_FOLLOWING_BRUSH_HEADS = ("round-v1", "round-v2", "round-v3", "mop-v1", "filbert-v1", "rake-v1")
SOURCE = ROOT / "src" / "bristle.cpp"
_KERNEL = b"\x00".join(p.read_bytes() for p in (SOURCE, SOURCE.parent / "ridge.hpp", SOURCE.parent / "transfer.hpp",
                                                SOURCE.parent / "footprint.hpp", SOURCE.parent / "ground_contact.hpp",
                                                SOURCE.parent / "layers.hpp", SOURCE.parent / "aging.hpp", SOURCE.parent / "feed.hpp",
                                                SOURCE.parent / "squeeze.hpp", SOURCE.parent / "pressure_rim.hpp", SOURCE.parent / "contact_gap.hpp",
                                                SOURCE.parent / "sliding_contact.hpp", SOURCE.parent / "pickup_rate.hpp",
                                                SOURCE.parent / "checkpoint.hpp", SOURCE.parent / "wet_tools.hpp",
                                                SOURCE.parent / "wet_tool_engine.inc", SOURCE.parent / "optical_render.inc",
                                                SOURCE.parent / "window_light.hpp"))
for extra_source in ("knife_contact.inc", "pad_contact.inc", "sponge_contact.inc", "brayer_contact.inc", "cast_shadow.hpp", "parallel_rows.hpp", "ggx_shader.hpp", "studio_lens.hpp", "oil_spectrum.hpp"):
    path = SOURCE.parent / extra_source
    if path.is_file():
        _KERNEL += b"\x00" + extra_source.encode() + b"\x00" + path.read_bytes()
NATIVE_ID = hashlib.sha256(_KERNEL).hexdigest()[:16]
ENGINE_ID = hashlib.sha256(b"\x00".join((_KERNEL, Path(__file__).read_bytes(), (ROOT / "oil_mixture.py").read_bytes()))).hexdigest()
_BINDING = None
_ENCODER = json.JSONEncoder(sort_keys=True, separators=(",", ":"), allow_nan=False)


def encode(value):
    return _ENCODER.encode(value)


def native_name():
    extension = ".dylib" if sys.platform == "darwin" else ".so"
    return f"bristle-{sys.platform}-{platform.machine()}-{NATIVE_ID}{extension}"


def compile_native(destination):
    if destination.is_file():
        return
    compiler = os.environ.get("CXX") or shutil.which("c++")
    if not compiler:
        raise RuntimeError("this platform needs a C++17 compiler to build the painting kernel")
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".bristle-", dir=destination.parent)
    os.close(fd)
    try:
        linker = ["-shared"]
        if sys.platform == "darwin":
            linker = ["-dynamiclib", "-mmacosx-version-min=11.0", "-Wl,-install_name,@rpath/"+destination.name]
        extra_flags = ["-fopenmp"] if sys.platform == "linux" and "clang" not in compiler else []
        subprocess.run([compiler, "-std=c++17", "-O3", *extra_flags, "-fno-fast-math", "-ffp-contract=off",
                        "-fPIC", "-pthread", *linker, str(SOURCE), "-o", name], check=True)
        # All contenders built the same content-addressed kernel. Keep the
        # winner's inode stable for loaded engines and native checkpoints.
        try:
            os.link(name, destination)
        except FileExistsError:
            if not destination.is_file():
                raise
    finally:
        Path(name).unlink(missing_ok=True)


class Pose(ct.Structure):
    _fields_ = [(key, ct.c_double) for key in ("ms", "x", "y", "pressure", "angle", "lean")]


Observer = ct.CFUNCTYPE(None,ct.c_double)
TransferSink = ct.CFUNCTYPE(None, ct.c_void_p, ct.c_int)
TRANSFER_FLOATS = ("ms", "volume", "donor")
TRANSFER_INTS = ("x", "y", "first_hair", "second_hair", "kind", "contact")
TRANSFER_BYTES = struct.calcsize("=3d6i")
TRANSFER_KINDS = ("pickup", "tip", "flank", "peeling_sheet", "between_hairs", "foot", "pressed_belly", "blend")
HAIR_FIELDS = ("root_across", "root_front", "x_px", "y_px", "contact", "radius_px",
               "tip", "tip_donor", "belly", "belly_donor", "skin", "skin_donor", "pocket", "pocket_donor")


def native_path():
    path = ROOT / "bin" / native_name()
    if path.is_file():
        return path
    return Path(tempfile.gettempdir()) / f"bristle-paint-{os.getuid()}" / native_name()


def native_observation_key(path):
    try:
        with path.open("rb") as stream:
            st = os.fstat(stream.fileno())
            binary = hashlib.sha256(stream.read()).hexdigest()
    except OSError:
        return None
    identity = (ENGINE_ID, str(path), os.uname(), st.st_dev, st.st_ino, st.st_mtime_ns, binary)
    return hashlib.sha256(encode(identity).encode()).hexdigest()


def local_observation_key():
    if _BINDING is None:
        # Reading a saved preview need not compile or load a library.
        return native_observation_key(native_path())
    lib, key = _BINDING
    return key if key is not None and native_observation_key(Path(lib._name)) == key else None


def height_range(data):
    """Extrema of a nonempty little-endian float32 plane, or None for invalid heights."""
    if not data or len(data) % 4:
        return None
    if _BINDING is not None and type(data) is bytes and sys.byteorder == "little":
        bounds = (ct.c_float * 2)()
        if _BINDING[0].bp_height_range(data, len(data) // 4, bounds):
            return bounds[0], bounds[1]
        return None
    # Standalone archive import and wire decoding need no compiler.
    if sys.byteorder == "little":
        values = memoryview(data).cast("f")
    else:
        values = array("f")
        values.frombytes(data)
        values.byteswap()
    if all(map(math.isfinite, values)):
        return min(values), max(values)
    return None


def checkpoint_binary_identity():
    binding()
    return local_observation_key()


def binding():
    global _BINDING
    if _BINDING is not None:
        return _BINDING[0]
    path = native_path()
    compile_native(path)
    # A loaded handle may outlive the file. Only trust a stable identity
    # across the load, regardless of which API first needed the engine.
    binary_id = native_observation_key(path)
    lib = ct.CDLL(str(path))
    if binary_id != native_observation_key(Path(lib._name)):
        binary_id = None
    ptr, number, integer, u32 = ct.c_void_p, ct.c_float, ct.c_int, ct.c_uint32
    tint = ct.POINTER(number)
    declarations = {
        "bp_create": (ptr, [integer, integer, u32, u32, number, integer, integer]),
        "bp_surface_tiles": (integer, [ptr, ct.POINTER(ct.c_uint64), integer, integer, integer, integer,
                                       integer, ct.POINTER(ct.c_uint8), integer]),
        "bp_record_layers": (integer, [ptr, integer, integer, integer, integer]),
        "bp_bound_glaze": (integer, [ptr]),
        "bp_read_layers": (ct.c_int64, [ptr, integer, integer, integer, integer, ct.POINTER(ct.c_uint64),
                                        ct.POINTER(ct.c_double), ct.POINTER(ct.c_double),
                                        ct.POINTER(ct.c_uint8), ct.c_uint64]),
        "bp_set_ground": (integer, [ptr, ct.POINTER(number), integer, integer, ct.c_double,
                                   ct.c_double, ct.c_double, u32, integer]),
        "bp_firm_tuft_bed": (None, [ptr, integer]),
        "bp_destroy": (None, [ptr]),
        "bp_enable_leveling": (integer, [ptr, ct.c_double, ct.c_double]),
        "bp_bundle_contact": (None, [ptr, ct.c_double]),
        "bp_contact_clock": (None, [ptr, integer]),
        "bp_integrate_footprint": (None, [ptr, integer]),
        "bp_ridge_options": (None, [ptr, ct.c_double, integer, ct.c_double]),
        "bp_local_film_response": (integer, [ptr, ct.c_double]),
        "bp_uniform_extinction": (integer, [ptr]),
        "bp_finite_oil": (integer, [ptr]),
        "bp_set_peak_slump_um": (integer, [ptr, number]),
        "bp_set_optical_depth": (integer, [ptr, number]),
        "bp_deposition_clock": (None, [ptr]),
        "bp_oil_clock": (None, [ptr, ct.c_double]),
        "bp_legacy_aging": (None, [ptr]),
        "bp_set_retained_bend": (None, [ptr, integer, number, number]),
        "bp_set_tip_profile": (None, [ptr, integer, ct.POINTER(ct.c_double), integer]),
        "bp_tip_profile": (None, [ptr, integer, ct.POINTER(ct.c_double)]),
        "bp_add_brush": (integer, [ptr, number, u32]),
        "bp_add_profile_brush": (integer, [ptr, number, u32, number, number, number]),
        "bp_add_shaped_brush": (integer, [ptr, number, u32, number, number, number, integer]),
        "bp_set_brush_blend": (None, [ptr, integer, number, number, number, number, number]),
        "bp_set_brush_blend_rate": (None, [ptr, integer, number]),
        "bp_set_brush_tint": (None, [ptr, integer]),
        "bp_split_wet_film": (None, [ptr, integer]),
        "bp_inventory_tip_shape": (None, [ptr, integer]),
        "bp_coated_contact": (None, [ptr, integer]),
        "bp_split_at_lift": (None, [ptr, integer]),
        "bp_pickup_undercoat": (None, [ptr, integer]),
        "bp_rework_depth": (None, [ptr, number]),
        "bp_ordered_buried_optics": (None, [ptr]),
        "bp_swept_pressure": (None, [ptr, ct.c_double]),
        "bp_min_conducting_film": (None, [ptr, ct.c_double]),
        "bp_pressure_rim": (None, [ptr, integer]),
        "bp_pressure_set_underpaint": (None, [ptr, integer]),
        "bp_gap_stats": (None, [ptr, ct.POINTER(ct.c_double)]),
        "bp_sliding_contact": (None, [ptr, ct.c_int]),
        "bp_gap_pitch": (None, [ptr, ct.c_double]),
        "bp_squeeze_depth": (None, [ptr, number]),
        "bp_squeeze_stats": (None, [ptr, ct.POINTER(ct.c_double)]),
        "bp_set_brush_feed": (None, [ptr, integer, ct.c_double, ct.c_double]),
        "bp_set_tip_affinity": (None, [ptr, integer, ct.c_double]),
        "bp_set_local_light_contact": (None, [ptr, integer]),
        "bp_charge_capacity": (integer, [ptr, integer, ct.c_double]),
        "bp_oil_spectrum": (integer, [ptr, ct.POINTER(ct.c_double), integer]),
        "bp_charge_brush": (integer, [ptr, integer, tint, tint, ct.c_double, number, number, integer, number, number,
                                     ct.c_double, ct.c_double, integer, ct.POINTER(ct.c_double)]),
        "bp_begin_store_origin": (integer, [ptr, integer, integer, integer]),
        "bp_begin_origin": (integer, [ptr, integer, integer, integer, integer, integer]),
        "bp_canvas_donor": (ct.c_double, [ptr]),
        "bp_wipe_range": (None, [ptr, integer, number, number, number, number]),
        "bp_add_wet_tool": (integer, [ptr, integer, ct.c_double, ct.c_double, ct.c_double, integer, ct.c_double, u32, integer]),
        "bp_charge_tool": (None, [ptr, integer, tint, ct.c_double, number, integer]),
        "bp_wipe_wet_tool": (None, [ptr, integer, ct.c_double]),
        "bp_wet_tool_stroke": (None, [ptr, integer, ct.POINTER(Pose), integer, Observer, ct.c_double]),
        "bp_wet_tool_stats": (None, [ptr, integer, ct.POINTER(ct.c_double)]),
        "bp_wait": (None, [ptr, ct.c_double, integer, Observer, ct.c_double]),
        "bp_apply_glaze": (integer, [ptr, integer, integer, integer, integer, number, number, number, number]),
        "bp_stroke": (None, [ptr, integer, ct.POINTER(Pose), integer]),
        "bp_observe_stroke": (None, [ptr, integer, ct.POINTER(Pose), integer, Observer, ct.c_double]),
        "bp_trace_stroke": (integer, [ptr, integer, ct.POINTER(Pose), integer, TransferSink,
                                      integer, integer, integer, integer, Observer, ct.c_double]),
        "bp_hair_states": (integer, [ptr, integer, ct.POINTER(number), integer]),
        "bp_height_range": (integer, [ct.c_char_p, ct.c_size_t, ct.POINTER(number)]),
        "bp_reduce_rgb": (None, [ct.c_char_p, integer, integer, integer, ct.POINTER(ct.c_uint8)]),
        "bp_image": (None, [ptr, ct.POINTER(ct.c_uint8), integer, integer, integer, integer]),
        "bp_albedo": (None, [ptr, ct.POINTER(ct.c_uint8), integer, integer, integer, integer]),
        "bp_surface_light": (None, [ptr, ct.POINTER(ct.c_uint8), integer, integer, integer, integer,
                                    ct.c_double, ct.c_double, ct.c_double, ct.c_double]),
        "bp_oil_relief_light": (None, [ptr, ct.POINTER(ct.c_uint8), integer, integer, integer, integer,
                                      ct.c_double, ct.c_double, ct.c_double, ct.c_double,
                                      ct.c_double, ct.c_double, ct.c_double, ct.c_double, integer]),
        "bp_window_light": (integer, [ptr, ct.POINTER(ct.c_uint8), integer, integer, integer, integer,
                                      *([ct.c_double] * 10), ct.POINTER(number)]),
        "bp_render_surface": (None, [ptr, ct.POINTER(number), ct.c_double, ct.c_double]),
        "bp_surface": (None, [ptr, ct.POINTER(number), integer, integer, integer, integer, integer]),
        "bp_oil_roughness": (None, [ptr, ct.POINTER(ct.c_uint8), integer, integer, integer, integer]),
        "bp_cast_shadow": (integer, [ct.POINTER(number), integer, integer, ct.POINTER(ct.c_uint8),
                                     integer, integer, integer, integer, *([ct.c_double] * 7)]),
        "bp_contact": (None, [ptr, integer, ct.POINTER(ct.c_double)]),
        "bp_canvas_amount": (ct.c_double, [ptr]),
        "bp_release_bead": (ct.c_double, [ptr]),
        "bp_release_timing": (None, [ptr, ct.POINTER(ct.c_double)]),
        "bp_peeling_supply": (None, [ptr, ct.POINTER(ct.c_double)]),
        "bp_pickup_film": (ct.c_double, [ptr]),
        "bp_shade_oil_ggx": (None, [
            integer, integer, ptr, ptr,
            number, number, number, number,
            number, number, number,
            number, number, number,
            ptr, ptr, ptr,
            number, number, number, ptr,
        ]),
        "bp_studio_lens_frame": (None, [
            ptr, integer, integer,
            ptr, integer, integer,
            number, number, number,
            number, number, number,
            number, number, number, number,
        ]),
        "bp_glaze_stroke": (integer, [
            ptr, ptr, integer,
            number, number, number, number, number, number,
        ]),
        "bp_stats": (None, [ptr, integer, ct.POINTER(ct.c_double)]),
        "bp_transport_stats": (None, [ptr, integer, ct.POINTER(ct.c_double)]),
    }
    for key, (result, args) in declarations.items():
        function = getattr(lib, key)
        function.restype, function.argtypes = result, args
    if hasattr(lib, "bp_brush_pose"):
        lib.bp_brush_pose.restype = integer
        lib.bp_brush_pose.argtypes = [ptr, integer, ct.POINTER(number), integer]
    if hasattr(lib, "bp_observation_time"):
        lib.bp_observation_time.restype = number
        lib.bp_observation_time.argtypes = [ptr]
    if hasattr(lib, "bp_add_brayer"):
        lib.bp_add_brayer.restype = integer
        lib.bp_add_brayer.argtypes = [ptr, integer, integer, ct.c_double, ct.c_double, ct.c_double]
        lib.bp_charge_brayer.restype = None
        lib.bp_charge_brayer.argtypes = [ptr, integer, tint, ct.c_double, number, integer, integer, integer]
        lib.bp_brayer_phase.restype = ct.c_double
        lib.bp_brayer_phase.argtypes = [ptr, integer]
    _BINDING = lib, binary_id
    return lib


def number(v, name, lo, hi, integer=False):
    # Most calls validate a coordinate decoded from JSON. Keep the slower
    # subclass checks for custom numerics, including the exclusion of bool.
    numeric = type(v) is float or type(v) is int or (not isinstance(v, bool) and isinstance(v, (int, float)))
    if not numeric or not lo <= v <= hi:
        raise ValueError(f"{name} must be between {lo} and {hi}")
    if integer and not isinstance(v, int):
        raise ValueError(f"{name} must be an integer")
    return v


def ferrule_range(action):
    interval = action.get("range", [0, 1])
    if not isinstance(interval, (list, tuple)) or len(interval) != 2:
        raise ValueError("range must have two ends")
    lo, hi = (number(x, "range end", 0, 1) for x in interval)
    if hi <= lo:
        raise ValueError("provide an increasing range across the ferrule")
    return lo, hi, number(action.get("feather", 0), "feather", 0, .5)


def color(value):
    if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise ValueError("color must be #rrggbb")
    return int(value[1:], 16)


def dry_time(config) -> float:
    # A deliberate full set, even for impasto. The older exponential
    # clock needs more than twelve periods to clear its cutoff.
    return 13. * config["open_seconds"]


def oil_clock(config):
    return config.get("wet_rework", {}).get("drying_clock") == "oil"


def wait_limit(config=None):
    # Study inspection has no selected setup. Application checks the saved clock.
    return 31 * DAY if config is None or oil_clock(config) else DAY


def wait_seconds(seconds, config=None):
    return number(seconds, "seconds", 0, wait_limit(config))


def check_wait(config, seconds, setting):
    wait_seconds(seconds, config)
    if type(setting) is not bool:
        raise ValueError("set_glaze must be true or false")
    if setting and seconds < dry_time(config):
        raise ValueError("set_glaze needs at least 13 times open_seconds")
    if setting and "oil_film_response" in config:
        raise ValueError("set_glaze cannot use the alternate oil_film_response backing")


def check_position(x, y, width, height):
    number(x, "x", -4096, width + 4096)
    number(y, "y", -4096, height + 4096)


def check_tool_load(spec):
    if spec["kind"] == "pad":
        raise ValueError("a wiping pad acquires its load from the canvas")


def glaze_absorption(tint: str, opacity: float) -> tuple[float, float, float]:
    """Optical depth of one transit through a full coat, in linear light."""
    rgb = color(tint)
    number(opacity, "opacity", 0, .9999)

    def channel(shift: int) -> float:
        v = ((rgb >> shift) & 255) / 255
        linear = v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
        return -math.log(max(1 - opacity * (1 - linear), 1e-4))

    return channel(16), channel(8), channel(0)


def glaze_path(points, width, canvas):
    number(width, "glaze width", 1, 4096)
    if not isinstance(points, (list, tuple)) or not 2 <= len(points) <= 8192:
        raise ValueError("a glaze needs 2 to 8192 points")
    for p in points:
        if not isinstance(p, (list, tuple)) or len(p) != 2:
            raise ValueError("each glaze point is [x, y]")
        check_position(p[0], p[1], canvas["width"], canvas["height"])
    if all(p[0] == points[0][0] and p[1] == points[0][1] for p in points):
        raise ValueError("a glaze path needs at least two distinct points")


def fields(value, allowed, where):
    if not isinstance(value, dict):
        raise ValueError(f"{where} must be an object")
    extra = value.keys() - set(allowed)
    if extra:
        raise ValueError(f"unknown {where} fields: {', '.join(sorted(extra))}")


def ground_config(ground, canvas_width, canvas_height, scale, *, samples=None):
    fields(ground, ("sample_id", "width", "height", "pitch_mm", "mm_per_unit", "datum_um",
                    "full_indent_um", "paint_unit_um", "height_um_f32le", "contact_sampling", "tuft_surface",
                    "tip_transfer", "surface_response"), "ground_map")
    tip_transfers = ("local_relief", "scumble_relief", "fill_relief")
    if "tip_transfer" in ground and ground["tip_transfer"] not in tip_transfers:
        raise ValueError("ground_map.tip_transfer must be local_relief, scumble_relief or fill_relief")
    if "surface_response" in ground and ground["surface_response"] != "local_relief":
        raise ValueError("ground_map.surface_response must be local_relief")
    if ground.get("tuft_surface", "bare") not in ("bare", "firm_at_touchdown"):
        raise ValueError("ground_map.tuft_surface must be bare or firm_at_touchdown")
    if ground.get("contact_sampling", "cell") not in ("cell", "source_tip", "source_area"):
        raise ValueError("ground_map.contact_sampling must be cell, source_tip or source_area")
    sample = ground["sample_id"]
    if not isinstance(sample, str) or not sample.strip() or len(sample) > 256:
        raise ValueError("ground_map.sample_id must identify the surface")
    width = number(ground["width"], "ground_map.width", 1, 8192, True)
    height = number(ground["height"], "ground_map.height", 1, 8192, True)
    count = width * height
    if count > 8388608:
        raise ValueError("ground_map exceeds 8,388,608 samples")
    mm = number(ground["mm_per_unit"], "ground_map.mm_per_unit", 1e-6, 1e6)
    pitch = ground["pitch_mm"]
    if not isinstance(pitch, (list, tuple)) or len(pitch) != 2:
        raise ValueError("ground_map.pitch_mm must contain x and y sample spacing in mm")
    for step, cells, target in zip(pitch, (width, height), (canvas_width, canvas_height)):
        number(step, "ground_map sample pitch in mm", 1e-9, 1e6)
        if not math.isclose(step * cells, target / scale * mm, rel_tol=1e-6):
            raise ValueError("the ground scan and canvas must cover the same physical area")
    number(ground["full_indent_um"], "ground_map.full_indent_um", 1e-3, 1e7)
    number(ground["paint_unit_um"], "ground_map.paint_unit_um", 1e-3, 1e7)
    number(ground["datum_um"], "ground_map.datum_um", -1e7, 1e7)
    data = ground["height_um_f32le"]
    if not isinstance(data, str) or len(data) != 4 * ((4 * count + 2) // 3):
        raise ValueError("ground_map must contain one little-endian float32 per sample")
    try:
        raw = base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("invalid encoded ground heights") from exc
    bounds = height_range(raw) if len(raw) == count * 4 else None
    if bounds is None or bounds[0] < -1e7 or bounds[1] > 1e7:
        raise ValueError("ground_map requires finite, supported heights throughout the coupon")
    if samples is not None:
        samples.frombytes(raw)
        if sys.byteorder != "little":
            samples.byteswap()
    return dict(ground, pitch_mm=list(pitch))


def charge_config(profile, ground, brushes):
    fields(profile, ("mm_per_unit", "paint_unit_um", "base_density_mg_per_mm3", "donor_density_mg_per_mm3",
                     "capacity_mm3"), "charge_calibration")
    result = {}
    for key, lo, hi in (("mm_per_unit", 1e-6, 1e6), ("paint_unit_um", 1e-3, 1e7)):
        value = number(profile.get(key, ground.get(key)), key, lo, hi)
        if key in ground and not math.isclose(value, ground[key], rel_tol=1e-9):
            raise ValueError("charge units and ground units must agree")
        result[key] = value
    base = number(profile["base_density_mg_per_mm3"], "wet base density", 1e-6, 1e4)
    result["base_density_mg_per_mm3"] = base
    result["donor_density_mg_per_mm3"] = number(profile.get("donor_density_mg_per_mm3", base), "wet donor density", 1e-6, 1e4)
    capacities = profile.get("capacity_mm3", {})
    if not isinstance(capacities, dict) or set(capacities)-set(brushes):
        raise ValueError("capacity_mm3 must name configured brushes")
    if capacities:
        result["capacity_mm3"] = {k:number(v,"full brush charge in mm³",1e-12,1e12) for k,v in capacities.items()}
    return result


def feed_config(spec, brushes):
    keys = ("wet_length_widths", "recharge_seconds")
    def parameters(value):
        fields(value, (*keys, "tip_affinity", "light_contact"), "brush_feed")
        result = {k: number(value.get(k), k, 1e-9, 1e9) for k in keys}
        if "tip_affinity" in value:
            result["tip_affinity"] = number(value["tip_affinity"],"tip_affinity",1e-9,1e9)
        if "light_contact" in value:
            if value["light_contact"] != "local":
                raise ValueError("brush_feed.light_contact must be local")
            result["light_contact"] = value["light_contact"]
        return result
    if isinstance(spec, dict) and "by_brush" in spec:
        fields(spec, ("by_brush",), "brush_feed")
        named = spec["by_brush"]
        fields(named, brushes, "brush_feed.by_brush")
        if not named:
            raise ValueError("supply at least one named brush feed")
        return {"by_brush": {name: parameters(value) for name,value in named.items()}}
    return parameters(spec)


def default_surface_light(*, oil=False):
    """Native oil finish. Each caller receives its own editable lamp."""
    elevation = 60 if oil else 28
    return dict(model=OIL_SHEEN_MODEL if oil else OIL_RELIEF_LIGHT_MODEL, azimuth_deg=225, elevation_deg=elevation,
                ambient=.5 if oil else .62, slope_gain=2 if oil else 1, wet_depth_um=16.5, ground_gain=.04,
                cast_shadow=dict(azimuth_deg=225 if oil else 230, azimuth_halfwidth_deg=20,
                                 elevation_low_deg=elevation-12, elevation_high_deg=elevation+12,
                                 direct_fraction=.35, bias_um=0))


def window_light():
    """Broad, oblique light for an oil panel. Angles rotate with its cast shadows."""
    return dict(model=OIL_WINDOW_MODEL, azimuth_deg=225, elevation_deg=42,
                ambient=.36, slope_gain=1.31, wet_depth_um=8., ground_gain=.46,
                cast_shadow=dict(azimuth_deg=225, azimuth_halfwidth_deg=24,
                                 elevation_low_deg=31, elevation_high_deg=53,
                                 direct_fraction=.23, bias_um=.5))


def light_config(light, canvas):
    if "ground_map" not in canvas and isinstance(light, dict) and light.get("model") != OIL_RELIEF_LIGHT_MODEL:
        raise ValueError("surface lighting needs a ground_map with physical height and pitch")
    fields(light, ("azimuth_deg", "elevation_deg", "ambient", "model", *OIL_RELIEF_LIGHT_LIMITS, "ground_gain", "cast_shadow"), "light")
    setting = dict(azimuth_deg=number(light.get("azimuth_deg"), "azimuth_deg", -360, 360),
                   elevation_deg=number(light.get("elevation_deg"), "elevation_deg", 0, 90),
                   ambient=number(light.get("ambient"), "ambient", 0, 1))
    if "model" in light:
        if light["model"] not in OIL_LIGHTS:
            raise ValueError(f"model must be {OIL_RELIEF_LIGHT_MODEL}, {OIL_SHEEN_MODEL} or {OIL_WINDOW_MODEL}")
        setting["model"] = light["model"]
        for key, (low, high) in OIL_RELIEF_LIGHT_LIMITS.items():
            setting[key] = number(light.get(key), key, low, high)
        if "ground_gain" in light:
            setting["ground_gain"] = number(light["ground_gain"], "ground_gain", 0, 1)
        if "cast_shadow" in light:
            source = light["cast_shadow"]
            fields(source, CAST_SHADOW_LIMITS, "cast_shadow")
            shadow = {key: number(source.get(key, 0 if key == "bias_um" else None),
                                  f"cast_shadow.{key}", low, high)
                      for key, (low, high) in CAST_SHADOW_LIMITS.items()}
            if shadow["elevation_high_deg"] < shadow["elevation_low_deg"]:
                raise ValueError("cast_shadow.elevation_high_deg must be at least elevation_low_deg")
            setting["cast_shadow"] = shadow
    else:
        for key in (*OIL_RELIEF_LIGHT_LIMITS, "ground_gain", "cast_shadow"):
            if key in light:
                raise ValueError(f"{key} requires model {OIL_RELIEF_LIGHT_MODEL}, {OIL_SHEEN_MODEL} or {OIL_WINDOW_MODEL}")
    return setting


def config_of(document, *, _ground_samples=None):
    fields(document, ("format", "canvas", "palette", "seed", "open_seconds", "brushes", "brush_profiles", "brush_heads", "brush_blend", "brush_tint", "tools", "actions", "leveling", "footprint",
                      "charge_calibration", "wet_exchange", "brush_feed", "wet_rework", "tip_recession_um", "retained_bend_mm", "optical_depth_scale", "coat_extinction", "oil_film_response", "pose_sampling", "wet_tip_shape", "bundle_contact"), "study")
    if document.get("format") not in (FORMAT, LEGACY_FORMAT):
        raise ValueError(f"expected format {FORMAT}")
    canvas = document["canvas"]
    fields(canvas, ("width", "height", "paper", "support", "pixels_per_unit", "ground_map", "light"), "canvas")
    w = number(canvas["width"], "width", 1, 4096, True)
    h = number(canvas["height"], "height", 1, 4096, True)
    if w*h > 8388608:
        raise ValueError("canvas exceeds 8,388,608 pixels")
    paper = canvas.get("paper", "#f5efe2")
    color(paper)
    support = canvas.get("support", "paper")
    if support not in ("paper", "primed_canvas"):
        raise ValueError("canvas.support must be paper or primed_canvas")
    seed = number(document.get("seed", 1), "seed", 0, 0xffffffff, True)
    drying = number(document.get("open_seconds", 12), "open_seconds", .05, 86400)
    scale = number(canvas.get("pixels_per_unit", 1), "canvas.pixels_per_unit", 1, 8, True)
    brushes = document.get("brushes", {"flat": 48 * scale})
    if not isinstance(brushes, dict) or not 1 <= len(brushes) <= 64:
        raise ValueError("provide one to 64 named brushes")
    for name, width in brushes.items():
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name):
            raise ValueError("brush names accept letters, digits, dash and underscore")
        number(width, f"brush width in pixels for {name!r} (requested {width!r})",
               MIN_BRUSH_WIDTH_UNITS * scale, 256 * scale)
    surface = dict(width=w, height=h, paper=paper.lower())
    if "ground_map" in canvas:
        surface["ground_map"] = ground_config(canvas["ground_map"], w, h, scale, samples=_ground_samples)
    if "light" in canvas:
        surface["light"] = light_config(canvas["light"], surface)
    if support == "primed_canvas":
        surface["support"] = support
    if scale != 1:
        surface["pixels_per_unit"] = scale
    config = dict(format=document["format"], canvas=surface, seed=seed, open_seconds=drying, brushes=dict(sorted(brushes.items())))
    if "brush_profiles" in document:
        profiles = document["brush_profiles"]
        if document["format"] != FORMAT or not isinstance(profiles, dict) or set(profiles)-set(brushes):
            raise ValueError("brush_profiles must name configured brushes in a current study")
        if any(not isinstance(profile, str) or profile not in BRUSH_PROFILES for profile in profiles.values()):
            raise ValueError("unknown brush profile version")
        config["brush_profiles"] = dict(sorted(profiles.items()))
    if "brush_heads" in document:
        heads = document["brush_heads"]
        if document["format"] != FORMAT or not isinstance(heads, dict) or set(heads)-set(brushes):
            raise ValueError("brush_heads must name configured brushes in a current study")
        if any(not isinstance(head, str) or head not in BRUSH_HEADS for head in heads.values()):
            raise ValueError("unknown brush head version")
        if heads:
            config["brush_heads"] = dict(sorted(heads.items()))
    if "brush_blend" in document:
        blends = document["brush_blend"]
        if document["format"] != FORMAT or not isinstance(blends, dict) or set(blends) - set(brushes):
            raise ValueError("brush_blend must name configured brushes in a current study")
        if blends:
            configured = {}
            for name, spec in sorted(blends.items()):
                label = f"brush_blend.{name}"
                fields(spec, ("version", *BRUSH_BLEND_LIMITS, "transfer_rate"), label)
                version = number(spec.get("version"), f"{label}.version", BRUSH_BLEND_VERSION,
                                 BRUSH_BLEND_FRACTIONAL_VERSION, True)
                configured[name] = dict(version=version, **{
                    key: number(spec.get(key), f"{label}.{key}", *limits)
                    for key, limits in BRUSH_BLEND_LIMITS.items()
                })
                if version == BRUSH_BLEND_FRACTIONAL_VERSION:
                    configured[name]["transfer_rate"] = number(
                        spec.get("transfer_rate"), f"{label}.transfer_rate", *BRUSH_BLEND_TRANSFER_RATE)
                elif "transfer_rate" in spec:
                    raise ValueError(f"{label}.transfer_rate requires Brush Blend version 2")
            config["brush_blend"] = configured
    if "brush_tint" in document:
        tints = document["brush_tint"]
        if document["format"] != FORMAT or not isinstance(tints, dict) or set(tints) - set(brushes):
            raise ValueError("brush_tint must name configured brushes in a current study")
        for name, model in sorted(tints.items()):
            if model != BRUSH_TINT_MODEL:
                raise ValueError(f"brush_tint.{name} must be {BRUSH_TINT_MODEL}")
            if name in config.get("brush_blend", {}):
                raise ValueError(f"brush_tint.{name} cannot coexist with brush_blend.{name}")
        if tints:
            config["brush_tint"] = dict(sorted(tints.items()))
    if "tools" in document:
        tools = document["tools"]
        if document["format"] != FORMAT or not isinstance(tools, dict) or len(tools) > 16:
            raise ValueError("tools needs a current study and up to 16 named tools")
        tools_config = {}
        for name, spec in tools.items():
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name) or name in brushes:
                raise ValueError("tool names must be unique across brushes and tools")
            if not isinstance(spec, dict):
                raise ValueError("tool must be an object")
            kind = spec.get("kind")
            if kind not in tuple(WET_TOOL_KINDS):
                raise ValueError("tool kind must be knife, pad, sponge or brayer")
            if kind == "brayer":
                fields(spec, ("kind", "width", "capacity", "rolling"), "brayer")
                if "ground_map" not in surface:
                    raise ValueError("a brayer requires a mapped ground")
                if "leveling" in document:
                    raise ValueError("a brayer requires a study without resting leveling")
                rolling = spec.get("rolling")
                fields(rolling, ("version", "radius_px", "sectors", "compliance_um"), "brayer rolling")
                tools_config[name] = dict(kind=kind,
                    width=number(spec.get("width"), "brayer width in pixels", 1, 160, True),
                    capacity=number(spec.get("capacity"), "tool capacity", 1e-6, 1e6),
                    rolling=dict(
                        version=number(rolling.get("version"), "brayer rolling version", 1, 1, True),
                        radius_px=number(rolling.get("radius_px"), "brayer radius in pixels", 1, 128),
                        sectors=number(rolling.get("sectors"), "brayer sectors", 2, 256, True),
                        compliance_um=number(rolling.get("compliance_um"), "brayer compliance in µm", 1, 1000)))
                continue
            fields(spec, ("kind", "width", "depth", "capacity", "profile", "profile_version",
                          "profile_flex_um", "pattern_seed", "pickup_allocation"), "tool")
            if kind != "sponge" and "pattern_seed" in spec:
                raise ValueError("pattern_seed requires a sponge")
            tool = dict(kind=kind,
                        width=number(spec["width"], f"tool width in pixels for {name!r} (requested {spec['width']!r})",
                                     scale, 256*scale),
                        depth=number(spec["depth"], f"tool depth in pixels for {name!r} (requested {spec['depth']!r})",
                                     scale, 256*scale),
                        capacity=number(spec["capacity"], "tool capacity", 1e-6, 1e6))
            if "profile" in spec:
                profile = spec["profile"]
                if kind != "knife" or profile not in tuple(KNIFE_PROFILES):
                    raise ValueError("knife profile must be card or compliant_edge")
                version = number(spec.get("profile_version", 1), "knife profile version", 1, 1, True)
                _, flex = KNIFE_PROFILES[profile]
                number(spec.get("profile_flex_um", flex), "knife profile flex in µm", flex, flex)
                tool.update(profile=profile, profile_version=version, profile_flex_um=flex)
            elif "profile_version" in spec or "profile_flex_um" in spec:
                raise ValueError("profile metadata requires a knife profile")
            if kind == "sponge":
                tool["pattern_seed"] = number(spec.get("pattern_seed", 1), "pattern_seed", 0, 0xffffffff, True)
            if "pickup_allocation" in spec:
                if kind != "pad" or spec["pickup_allocation"] != "proportional":
                    raise ValueError("pickup_allocation must be proportional and requires a pad")
                tool["pickup_allocation"] = "proportional"
            tools_config[name] = tool
        if tools_config:
            config["tools"] = dict(sorted(tools_config.items()))
    if "oil_film_response" in document:
        if document["oil_film_response"] != "layered-coverage-v1" or document["format"] != FORMAT:
            raise ValueError("oil_film_response requires layered-coverage-v1 and bristle-paint/2")
        if "ground_map" not in surface and "charge_calibration" not in document:
            raise ValueError("oil_film_response requires paint_unit_um from canvas.ground_map or charge_calibration")
        config["oil_film_response"] = document["oil_film_response"]
    if "palette" in document:
        if document["palette"] != WINTON or document["format"] != FORMAT:
            raise ValueError(f"palette requires {WINTON} and {FORMAT}")
        if "charge_calibration" in document:
            raise ValueError("palette uses tube densities and cannot use a two-density charge_calibration")
        calibration()
        config["palette"] = WINTON
    if "coat_extinction" in document:
        if document["coat_extinction"] not in COAT_EXTINCTION or document["format"] != FORMAT:
            raise ValueError("coat_extinction requires uniform-rgb-v1 or finite-oil-v1 and bristle-paint/2")
        config["coat_extinction"] = document["coat_extinction"]
    if "optical_depth_scale" in document:
        config["optical_depth_scale"] = number(document["optical_depth_scale"], "optical depth scale", 1e-6, 1e6)
    if "retained_bend_mm" in document:
        limits = document["retained_bend_mm"]
        if "ground_map" not in surface or not isinstance(limits, dict) or not limits or set(limits)-set(brushes):
            raise ValueError("retained_bend_mm requires a mapped ground and named brushes")
        config["retained_bend_mm"] = {name:number(value, "retained bend in mm", 0, 1e4)
                                      for name,value in limits.items()}
    if "tip_recession_um" in document:
        profiles = document["tip_recession_um"]
        if "ground_map" not in surface or not isinstance(profiles, dict) or not profiles or set(profiles)-set(brushes):
            raise ValueError("tip_recession_um requires a mapped ground and named brushes")
        canonical = {}
        for name, knots in profiles.items():
            if not isinstance(knots, list) or not 2 <= len(knots) <= 8192:
                raise ValueError("tip_recession_um needs two to 8192 transverse samples")
            samples = []
            for knot in knots:
                if not isinstance(knot, (list,tuple)) or len(knot)!=2:
                    raise ValueError("each tip_recession_um sample needs position and height")
                position = number(knot[0], "position across ferrule", 0, 1)
                height = number(knot[1], "tip recession in micrometers", -1e7, 1e7)
                if samples and position <= samples[-1][0]:
                    raise ValueError("tip profile positions must increase strictly")
                samples.append([position,height])
            if samples[0][0]!=0 or samples[-1][0]!=1:
                raise ValueError("tip profile positions must span zero to one")
            canonical[name] = samples
        config["tip_recession_um"] = canonical
    if "charge_calibration" in document:
        config["charge_calibration"] = charge_config(document["charge_calibration"],surface.get("ground_map",{}),brushes)
    if "brush_feed" in document:
        config["brush_feed"] = feed_config(document["brush_feed"], brushes)
    if "wet_rework" in document:
        option=document["wet_rework"]
        fields(option,("full_contact_depth","squeeze_depth","squeeze_routing","swept_pressure_um","swept_pressure_scope",
                       "min_conducting_film_um",
                       "pressure_solver","pressure_relief","pickup_layers","drying_clock","contact_boundary",
                       "buried_optics","peak_slump_um"),"wet_rework")
        config["wet_rework"]={"full_contact_depth":number(option["full_contact_depth"],"full_contact_depth",1e-8,1e6)}
        if "buried_optics" in option:
            if option["buried_optics"] != "ordered" or document["format"] != FORMAT or "leveling" in document:
                raise ValueError("wet_rework.buried_optics requires ordered and bristle-paint/2 without resting leveling")
            config["wet_rework"]["buried_optics"] = "ordered"
        if "contact_boundary" in option:
            if option["contact_boundary"] != "lift_off":
                raise ValueError("wet_rework.contact_boundary must be lift_off")
            config["wet_rework"]["contact_boundary"] = "lift_off"
        if "drying_clock" in option:
            clock = option["drying_clock"]
            if clock not in ("deposition", "oil") or document["format"] != FORMAT:
                raise ValueError("wet_rework.drying_clock requires deposition or oil and bristle-paint/2")
            if clock == "oil":
                if option.get("pickup_layers") != "surface" or "ground_map" not in surface:
                    raise ValueError("oil drying requires surface pickup and a ground_map with physical film depth")
                if document.get("open_seconds", DAY) != DAY:
                    raise ValueError("oil drying uses real seconds. Omit open_seconds or set it to 86400")
                config["open_seconds"] = DAY
            config["wet_rework"]["drying_clock"] = clock
        if "pickup_layers" in option:
            pickup = option["pickup_layers"]
            if pickup not in ("workable", "surface"):
                raise ValueError("wet_rework.pickup_layers must be workable or surface")
            if pickup == "surface" and (option.get("buried_optics") != "ordered" or
                                        option.get("squeeze_routing") in ("layered-slide", "layered-flow")):
                raise ValueError("surface pickup requires ordered buried_optics without layered-slide or layered-flow")
            config["wet_rework"]["pickup_layers"] = pickup
        if "squeeze_routing" in option:
            if option["squeeze_routing"] not in ("pressure",*GAP_ROUTING) or "squeeze_depth" not in option:
                raise ValueError("squeeze_routing must select a supported pressure or gap model and requires a squeeze_depth")
            if option["squeeze_routing"] in GAP_ROUTING and "ground_map" not in surface:
                raise ValueError("gap routing needs a ground_map with physical pitch and height")
            config["wet_rework"]["squeeze_routing"]=option["squeeze_routing"]
        if "pressure_solver" in option:
            if option["pressure_solver"] not in ("fast", "turbo") or option.get("squeeze_routing") != "pressure":
                raise ValueError("wet_rework.pressure_solver requires fast or turbo and pressure routing")
            config["wet_rework"]["pressure_solver"] = option["pressure_solver"]
        if "pressure_relief" in option:
            if option["pressure_relief"] != "set_underpaint" or option.get("squeeze_routing") != "pressure":
                raise ValueError("wet_rework.pressure_relief requires set_underpaint and pressure routing")
            config["wet_rework"]["pressure_relief"] = "set_underpaint"
        for name in ("swept_pressure_um","min_conducting_film_um"):
            if name in option and (option.get("squeeze_routing")!="pressure" or "ground_map" not in surface):
                raise ValueError(f"{name} requires pressure routing and a physically scaled ground")
        if "min_conducting_film_um" in option:
            config["wet_rework"]["min_conducting_film_um"]=number(option["min_conducting_film_um"],"minimum conducting film in µm",0,1e6)
        if "swept_pressure_um" in option:
            cell_um=1000*surface["ground_map"]["mm_per_unit"]/surface.get("pixels_per_unit",1)
            step = option["swept_pressure_um"]
            config["wet_rework"]["swept_pressure_um"] = ("cell" if step == "cell" else
                number(step, "swept pressure step in µm", max(.1, cell_um/64), 1e6))
        if "swept_pressure_scope" in option:
            if option["swept_pressure_scope"] != "thin_film" or "swept_pressure_um" not in option:
                raise ValueError("wet_rework.swept_pressure_scope requires thin_film and a swept_pressure_um step")
            config["wet_rework"]["swept_pressure_scope"] = "thin_film"
        if "peak_slump_um" in option:
            if "ground_map" not in surface and "charge_calibration" not in document:
                raise ValueError("wet_rework.peak_slump_um requires paint_unit_um from ground_map or charge_calibration")
            config["wet_rework"]["peak_slump_um"] = number(option["peak_slump_um"], "peak_slump_um", 1.0, 1e5)
        if "squeeze_depth" in option:
            depth=option["squeeze_depth"]
            if isinstance(depth,dict):
                by_brush=depth.get("by_brush")
                if set(depth)!={"by_brush"} or not isinstance(by_brush,dict) or not by_brush or set(by_brush)-set(brushes):
                    raise ValueError("squeeze_depth.by_brush must name configured brushes")
                depth={"by_brush": {k:number(v,"squeeze_depth",0,1e6) for k,v in by_brush.items()}}
            else:
                depth=number(depth,"squeeze_depth",0,1e6)
            config["wet_rework"]["squeeze_depth"]=depth
    if "bundle_contact" in document:
        bundle = document["bundle_contact"]
        fields(bundle, ("drive", "rest_seconds"), "bundle_contact")
        if bundle.get("drive") != "previous_contact":
            raise ValueError("bundle_contact.drive must be previous_contact")
        config["bundle_contact"] = {"drive": "previous_contact"}
        if "rest_seconds" in bundle:
            config["bundle_contact"]["rest_seconds"] = number(bundle["rest_seconds"], "bundle_contact.rest_seconds", 1e-6, 1e6)
    if "wet_tip_shape" in document:
        if document["wet_tip_shape"] != "exterior_fraction":
            raise ValueError("wet_tip_shape must be exterior_fraction")
        config["wet_tip_shape"] = document["wet_tip_shape"]
    if "wet_exchange" in document:
        if document["wet_exchange"] not in ("film_split", "coated_contact", "integrated_coated_contact", *RECEDING_CONTACT):
            raise ValueError("unknown wet_exchange model")
        if document["wet_exchange"] in RECEDING_CONTACT and "ground_map" not in surface:
            raise ValueError("receding_contact requires a physically scaled ground")
        config["wet_exchange"] = document["wet_exchange"]
    if "pose_sampling" in document:
        if document["pose_sampling"] != "contact_clock":
            raise ValueError("pose_sampling must be contact_clock")
        config["pose_sampling"] = "contact_clock"
    footprint = document.get("footprint", "center")
    if footprint not in ("center", "cell_integral", "swept_cell_integral"):
        raise ValueError("footprint must be center, cell_integral or swept_cell_integral")
    if footprint != "center":
        config["footprint"] = footprint
    if "leveling" in document:
        parameters = document["leveling"]
        fields(parameters, ("capillary_rate", "yield_threshold", "curvature", "depth_to_length",
                            "step_control", "timestep_fraction"), "leveling")
        settings = dict(capillary_rate=number(parameters["capillary_rate"], "capillary_rate", 1e-12, 100),
                        yield_threshold=number(parameters["yield_threshold"], "yield_threshold", 0, 1e12))
        geometry = parameters.get("curvature", "small_slope")
        if geometry not in ("small_slope", "graph"):
            raise ValueError("leveling.curvature must be small_slope or graph")
        if geometry == "graph":
            ratio = parameters.get("depth_to_length")
            if "ground_map" in surface or "charge_calibration" in config:
                g = surface["ground_map"] if "ground_map" in surface else config["charge_calibration"]
                measured = g["paint_unit_um"] / (1000 * g["mm_per_unit"])
                if "depth_to_length" in parameters and not math.isclose(
                        number(ratio, "depth_to_length", 1e-12, 1e10), measured, rel_tol=1e-9):
                    raise ValueError("the slope scale must agree with the physical length and depth units")
                ratio = measured
            if ratio is None:
                raise ValueError("graph curvature needs the physical depth_to_length ratio or a mapped ground")
            settings.update(curvature=geometry, depth_to_length=number(ratio, "depth_to_length", 1e-12, 1e10))
        elif "depth_to_length" in parameters:
            raise ValueError("depth_to_length is used with graph curvature")
        control = parameters.get("step_control", "global_peak")
        if control not in ("global_peak", "face_mobility"):
            raise ValueError("leveling.step_control must be global_peak or face_mobility")
        if control == "face_mobility":
            settings["step_control"] = control
        fraction = number(parameters.get("timestep_fraction", 1.), "timestep_fraction", 1e-6, 1.)
        if fraction < 1:
            settings["timestep_fraction"] = fraction
        config["leveling"] = settings
    if surface.get("light", {}).get("model") in OIL_CLOCK_LIGHTS and not oil_clock(config):
        raise ValueError(f"{surface['light']['model']} needs the oil drying clock")
    if config.get("coat_extinction") == "finite-oil-v1":
        if config.get("palette") != WINTON or "ground_map" not in surface:
            raise ValueError("finite-oil-v1 requires winton-v1 and ground_map for physical layer thickness")
        if config.get("wet_rework", {}).get("buried_optics") != "ordered":
            raise ValueError("finite-oil-v1 requires ordered buried_optics")
        if "oil_film_response" in config:
            raise ValueError("finite-oil-v1 cannot use the alternate oil_film_response backing")
    return config


class Engine:
    def __init__(self, document):
        # Keep the decoded scan just until the native ground has been set.
        values = array("f")
        self.config = config_of(document, _ground_samples=values)
        c = self.config
        self.width, self.height = c["canvas"]["width"], c["canvas"]["height"]
        self.lib = binding()
        self.pixels_per_unit = c["canvas"].get("pixels_per_unit", 1)
        support = 2 if "ground_map" in c["canvas"] else int(c["canvas"].get("support") == "primed_canvas")
        self.handle = self.lib.bp_create(self.width, self.height, c["seed"], color(c["canvas"]["paper"]),
                                         c["open_seconds"], support, self.pixels_per_unit)
        if not self.handle:
            raise MemoryError("could not allocate the canvas")
        if "palette" in c:
            rows = optical_rows()
            if not self.lib.bp_oil_spectrum(self.handle, (ct.c_double * len(rows))(*rows), len(rows)):
                self.close()
                raise ValueError("could not initialize oil palette")
        if "oil_film_response" in c:
            units = c["canvas"].get("ground_map") or c["charge_calibration"]
            if not self.lib.bp_local_film_response(self.handle, units["paint_unit_um"]):
                self.close()
                raise MemoryError("could not allocate the oil film backings")
        if c.get("coat_extinction") == "uniform-rgb-v1" and not self.lib.bp_uniform_extinction(self.handle):
            raise ValueError("could not set coat extinction before painting")
        if "optical_depth_scale" in c:
            if not self.lib.bp_set_optical_depth(self.handle, c["optical_depth_scale"]):
                raise ValueError("could not set optical depth before painting")
        if "pose_sampling" in c:
            self.lib.bp_contact_clock(self.handle, 1)
        if "footprint" in c:
            self.lib.bp_integrate_footprint(self.handle, 2 if c["footprint"] == "swept_cell_integral" else 1)
        if c["format"] == LEGACY_FORMAT:
            self.lib.bp_legacy_aging(self.handle)
        if "wet_rework" in c:
            self.lib.bp_rework_depth(self.handle,c["wet_rework"]["full_contact_depth"])
            if "peak_slump_um" in c["wet_rework"]:
                if not self.lib.bp_set_peak_slump_um(self.handle, c["wet_rework"]["peak_slump_um"]):
                    raise ValueError("could not set peak_slump_um before painting")
            if "buried_optics" in c["wet_rework"]:
                self.lib.bp_ordered_buried_optics(self.handle)
            if "contact_boundary" in c["wet_rework"]:
                self.lib.bp_split_at_lift(self.handle, 1)
            if oil_clock(c):
                self.lib.bp_oil_clock(self.handle, 1000 * c["canvas"]["ground_map"]["mm_per_unit"])
            elif "drying_clock" in c["wet_rework"]:
                self.lib.bp_deposition_clock(self.handle)
            if "pickup_layers" in c["wet_rework"]:
                self.lib.bp_pickup_undercoat(self.handle, 2 if c["wet_rework"]["pickup_layers"] == "surface" else 1)
            if c["wet_rework"].get("squeeze_routing") in GAP_ROUTING:
                mm=c["canvas"]["ground_map"]["mm_per_unit"]
                self.lib.bp_sliding_contact(self.handle,GAP_ROUTING[c["wet_rework"]["squeeze_routing"]])
                self.lib.bp_gap_pitch(self.handle,1000*mm/self.pixels_per_unit)
            if c["wet_rework"].get("squeeze_routing")=="pressure":
                ps = c["wet_rework"].get("pressure_solver")
                self.lib.bp_pressure_rim(self.handle, 3 if ps == "turbo" else (2 if ps == "fast" else 1))
                if c["wet_rework"].get("pressure_relief")=="set_underpaint":
                    self.lib.bp_pressure_set_underpaint(self.handle,1)
                if "min_conducting_film_um" in c["wet_rework"]:
                    self.lib.bp_min_conducting_film(self.handle,c["wet_rework"]["min_conducting_film_um"])
                if "swept_pressure_um" in c["wet_rework"]:
                    pitch_um=1000*c["canvas"]["ground_map"]["mm_per_unit"]/self.pixels_per_unit
                    step = c["wet_rework"]["swept_pressure_um"]
                    self.lib.bp_swept_pressure(self.handle, 1. if step == "cell" else step/pitch_um)
                    if "swept_pressure_scope" in c["wet_rework"]:
                        enable = self.lib.bp_swept_pressure_thin_film
                        enable.argtypes = (ct.c_void_p,)
                        enable.restype = None
                        enable(self.handle)
        if "bundle_contact" in c:
            self.lib.bp_bundle_contact(self.handle, c["bundle_contact"].get("rest_seconds", 0))
        if "wet_tip_shape" in c:
            self.lib.bp_inventory_tip_shape(self.handle, 1)
        if "wet_exchange" in c:
            self.lib.bp_split_wet_film(self.handle, 1)
            if c["wet_exchange"] != "film_split":
                self.lib.bp_coated_contact(self.handle, 2 if c["wet_exchange"] == "integrated_coated_contact" else 1)
        if "ground_map" in c["canvas"]:
            g = c["canvas"]["ground_map"]
            if c.get("wet_exchange") in RECEDING_CONTACT:
                enable = getattr(self.lib, "bp_" + c["wet_exchange"])
                enable.argtypes = [ct.c_void_p, ct.c_double]
                enable.restype = None
                enable(self.handle, 1000 * g["mm_per_unit"])
            try:
                buffer = (ct.c_float * len(values)).from_buffer(values)
                relative_surface = "surface_response" in g
                if relative_surface:
                    set_response = self.lib.bp_relative_release
                    set_response.argtypes = [ct.c_void_p, ct.c_int]
                    set_response.restype = None
                    set_response(self.handle, max(1, round(.10 * self.pixels_per_unit / g["mm_per_unit"])))
                # Prime the firm bed during ground sampling unless resting flow
                # will require a full refresh. Older kernels need the later call.
                if g.get("tuft_surface") == "firm_at_touchdown" and "leveling" not in c:
                    self.lib.bp_firm_tuft_bed(self.handle, 1)
                if not self.lib.bp_set_ground(self.handle, buffer, g["width"], g["height"], g["datum_um"],
                                              g["full_indent_um"], g["paint_unit_um"], color(c["canvas"]["paper"]),
                                              ("cell", "source_tip", "source_area").index(g.get("contact_sampling", "cell"))):
                    raise ValueError("could not set the measured ground")
                if c.get("coat_extinction") == "finite-oil-v1" and not self.lib.bp_finite_oil(self.handle):
                    raise MemoryError("could not allocate the spectral backing")
                if g.get("tuft_surface") == "firm_at_touchdown":
                    self.lib.bp_firm_tuft_bed(self.handle, 1)
                if not relative_surface and "tip_transfer" in g:
                    # Bind optional rules on demand for bench tools using historical libraries.
                    set_relief = self.lib.bp_tip_relief
                    set_relief.argtypes = [ct.c_void_p, ct.c_int]
                    set_relief.restype = None
                    span = max(1, round(.10 * self.pixels_per_unit / g["mm_per_unit"]))
                    set_relief(self.handle, span)
                if g.get("tip_transfer") == "scumble_relief":
                    set_scumble = self.lib.bp_scumble_relief
                    set_scumble.argtypes = [ct.c_void_p, ct.c_int]
                    set_scumble.restype = None
                    set_scumble(self.handle, 1)
                if g.get("tip_transfer") == "fill_relief":
                    set_fill = self.lib.bp_fill_relief
                    set_fill.argtypes = [ct.c_void_p, ct.c_int]
                    set_fill.restype = None
                    set_fill(self.handle, 1)
            except BaseException:
                self.close()
                raise
        self.tracer_in_use = False
        if "leveling" in c:
            settings = c["leveling"]
            if not self.lib.bp_enable_leveling(self.handle, settings["capillary_rate"], settings["yield_threshold"]):
                self.close()
                raise MemoryError("could not allocate the wet-surface grid")
            self.lib.bp_ridge_options(self.handle, settings.get("depth_to_length", 0.),
                                      settings.get("step_control") == "face_mobility",
                                      settings.get("timestep_fraction", 1.))
        self.brushes = {}
        self.charge = c.get("charge_calibration")
        units = self.charge or c["canvas"].get("ground_map")
        self.volume_unit_mm3 = units["paint_unit_um"] / 1000 * units["mm_per_unit"]**2 if units else None
        for name, width in c["brushes"].items():
            seed = int.from_bytes(hashlib.sha256(name.encode()).digest()[:4], "little")
            preset = c.get("brush_profiles", {}).get(name)
            head = c.get("brush_heads", {}).get(name)
            if head is not None:
                profile = BRUSH_PROFILES[preset] if preset is not None else (1., 1., 1.)
                index = self.lib.bp_add_shaped_brush(self.handle, width / self.pixels_per_unit, seed,
                                                     *profile, BRUSH_HEADS.index(head) + 1)
            elif preset is None:
                index = self.lib.bp_add_brush(self.handle, width / self.pixels_per_unit, seed)
            else:
                index = self.lib.bp_add_profile_brush(self.handle, width / self.pixels_per_unit, seed,
                                                      *BRUSH_PROFILES[preset])
            if index < 0:
                self.close()
                raise MemoryError("could not allocate brush")
            self.brushes[name] = index
            blend = c.get("brush_blend", {}).get(name)
            if blend is not None:
                self.lib.bp_set_brush_blend(self.handle, index, blend["span"], blend["length"],
                                            blend["travel_gain"], blend["falloff"], blend["leading_bias"])
                if "transfer_rate" in blend:
                    self.lib.bp_set_brush_blend_rate(self.handle, index, blend["transfer_rate"])
            if name in c.get("brush_tint", {}):
                self.lib.bp_set_brush_tint(self.handle, index)
            if name in c.get("retained_bend_mm", {}):
                ground = c["canvas"]["ground_map"]
                mm = ground["mm_per_unit"]
                self.lib.bp_set_retained_bend(self.handle, index, c["retained_bend_mm"][name]/mm,
                                              ground["full_indent_um"]/(1000*mm))
            if name in c.get("tip_recession_um", {}):
                knots = c["tip_recession_um"][name]
                data = (ct.c_double * (2*len(knots)))(*(v for pair in knots for v in pair))
                self.lib.bp_set_tip_profile(self.handle, index, data, len(knots))
            feed = c.get("brush_feed", {})
            profile = feed["by_brush"].get(name) if "by_brush" in feed else feed
            if profile:
                self.lib.bp_set_brush_feed(self.handle, index, profile["wet_length_widths"], profile["recharge_seconds"])
                if "tip_affinity" in profile:
                    self.lib.bp_set_tip_affinity(self.handle,index,profile["tip_affinity"])
                if "light_contact" in profile:
                    self.lib.bp_set_local_light_contact(self.handle,index)
            if self.charge and name in self.charge.get("capacity_mm3",{}):
                target = self.charge["capacity_mm3"][name] / self.volume_unit_mm3
                if not self.lib.bp_charge_capacity(self.handle,index,target):
                    self.close()
                    raise ValueError("the declared brush capacity exceeds the native reservoir precision")
        self.default_brush = "flat" if "flat" in self.brushes else next(iter(self.brushes))
        self.tools = {}
        for name, spec in c.get("tools", {}).items():
            if spec["kind"] == "brayer":
                add = getattr(self.lib, "bp_add_brayer", None)
                rolling = spec["rolling"]
                index = -1 if add is None else add(self.handle, spec["width"], rolling["sectors"],
                                                   rolling["radius_px"], rolling["compliance_um"], spec["capacity"])
            else:
                profile, flex = KNIFE_PROFILES.get(spec.get("profile"), (0, 0.))
                index = self.lib.bp_add_wet_tool(self.handle, WET_TOOL_KINDS[spec["kind"]],
                                                 spec["width"]/self.pixels_per_unit,
                                                 spec["depth"]/self.pixels_per_unit, spec["capacity"],
                                                 profile, flex, spec.get("pattern_seed", 0),
                                                 int(spec.get("pickup_allocation") == "proportional"))
            if index < 0:
                self.close()
                raise ValueError(f"this build does not include the {spec['kind']} contact model")
            self.tools[name] = index

    def close(self):
        if getattr(self, "handle", None):
            self.lib.bp_destroy(self.handle)
            self.handle = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def load_fields(self, action, allowed, where):
        fields(action, (*allowed, "medium") if oil_clock(self.config) else allowed, where)

    def load_color(self, value, field="color", *, medium=0):
        """Validate the panel's color format before a load can empty the brush."""
        fraction = number(medium, "medium", 0, 1)
        if "palette" in self.config:
            try:
                parts = volumes(value)
            except ValueError as exc:
                raise ValueError(f"{field} needs a {WINTON} recipe. {exc}") from exc
        else:
            rgb = color(value)
            parts = [(rgb >> shift & 255) / 255 for shift in (16, 8, 0)] + [0.]
        return (ct.c_float * 5)(*parts, fraction)

    def apply(self, action, observer=None, interval_ms=40, transfer_sink=None, transfer_crop=None):
        if not isinstance(action, dict):
            raise ValueError("action must be an object")
        op = action.get("op")
        if transfer_sink is not None and op != "stroke":
            raise ValueError("transfer events require a stroke")
        if transfer_crop is not None and transfer_sink is None:
            raise ValueError("a transfer crop requires an event sink")
        if op == "glaze":
            fields(action, ("op", "thickness_um", "color", "opacity", "region", "points", "width"), "glaze")
            tint, opacity = action.get("color", "#ffffff"), action.get("opacity", 0.)
            if "points" in action or "width" in action:
                if "region" in action or "points" not in action or "width" not in action:
                    raise ValueError("give a glaze either a region or points and width")
                self.glaze_stroke(action["points"], action["width"], action["thickness_um"], tint, opacity, cap_um=0)
            else:
                depth = number(action["thickness_um"], "thickness_um", 0, 1000)
                rect = self.rectangle(action.get("region"))
                if not self.lib.bp_apply_glaze(self.handle, *rect, depth, *glaze_absorption(tint, opacity)):
                    raise ValueError("failed to apply glaze layer")
            return
        if "tool" in action:
            if transfer_sink is not None:
                raise ValueError("per-bristle traces require a brush stroke")
            self.apply_wet_tool(action, observer, interval_ms)
            return
        if op == "wait":
            fields(action, ("op", "seconds", "set_glaze"), "wait")
            seconds, setting = action["seconds"], action.get("set_glaze", False)
            check_wait(self.config, seconds, setting)
            args = self.handle, seconds, setting
            if observer is None:
                self.lib.bp_wait(*args, Observer(), 0)
            else:
                self.call_observed(self.lib.bp_wait, args, observer, interval_ms)
            return
        name = action.get("brush", self.default_brush)
        if not isinstance(name, str) or name not in self.brushes:
            raise ValueError("unknown brush")
        tool = self.brushes[name]
        if op == "load":
            self.load_fields(action, ("op", "brush", "color", "donor_color", "amount", "mass_mg", "volume_mm3",
                                      "range", "mode", "feather", "tracer", "tip_fraction", "coat_fraction"), "load")
            medium = action.get("medium", 0)
            tint = self.load_color(action["color"], medium=medium)
            donor_tint = self.load_color(action["donor_color"], "donor_color", medium=medium) if "donor_color" in action else tint
            if "donor_color" in action and "tracer" not in action:
                raise ValueError("a two-color load needs tracer, the donor volume fraction")
            lo, hi, feather = ferrule_range(action)
            mode = action.get("mode", "replace")
            if mode not in ("replace", "topup"):
                raise ValueError("load mode must be replace or topup")
            tracer = number(action.get("tracer", 0), "tracer", 0, 1)
            tip_fraction = number(action["tip_fraction"], "tip_fraction", 0, 1) if "tip_fraction" in action else -1
            coat_fraction = number(action.get("coat_fraction", 0), "coat_fraction", 0, 1)
            if len({"amount", "mass_mg", "volume_mm3"}.intersection(action)) > 1:
                raise ValueError("supply a single dose using amount, volume_mm3 or mass_mg")
            absolute = "mass_mg" in action or "volume_mm3" in action
            if "mass_mg" in action:
                if not self.charge:
                    raise ValueError("mass_mg needs a charge calibration")
                quantity = number(action["mass_mg"], "fresh paint mass in mg", 0, 1e15)
                # Use the same passive volume fraction that will actually be stored by the native brush.
                fraction = ct.c_float(tracer).value
                density = (1-fraction)*self.charge["base_density_mg_per_mm3"] + fraction*self.charge["donor_density_mg_per_mm3"]
                unit, per_native = "mg", self.volume_unit_mm3*density
            elif "volume_mm3" in action:
                if self.volume_unit_mm3 is None:
                    raise ValueError("volume_mm3 needs physical length and paint depth in the study")
                quantity = number(action["volume_mm3"], "fresh paint volume in mm³", 0, 1e15)
                unit, per_native = "mm³", self.volume_unit_mm3
            if absolute:
                dose = quantity / per_native
            else:
                dose = number(action.get("amount", 1), "amount", 0, 1)
            available = ct.c_double()
            if not self.lib.bp_charge_brush(self.handle,tool,tint,donor_tint,dose,lo,hi,mode=="replace",feather,tracer,
                                           tip_fraction,coat_fraction,absolute,ct.byref(available)):
                raise ValueError(f"cannot add {quantity:g} {unit} within the available capacity and dosing precision "
                                 f"({available.value*per_native:.9g} {unit} available)")
            self.tracer_in_use = self.tracer_in_use or tracer > 0
        elif op == "wipe":
            fields(action, ("op", "brush", "fraction", "range", "feather"), "wipe")
            lo, hi, feather = ferrule_range(action)
            fraction = number(action.get("fraction", 1), "fraction", 0, 1)
            self.lib.bp_wipe_range(self.handle, tool, fraction, lo, hi, feather)
        elif op == "stroke":
            fields(action, BRUSH_STROKE_FIELDS, "stroke")
            lift_boundary = self.config.get("wet_rework", {}).get("contact_boundary") == "lift_off"
            head = self.config.get("brush_heads", {}).get(name)
            follow_path = head in PATH_FOLLOWING_BRUSH_HEADS or name in self.config.get("brush_blend", {})
            preserve_lift = name in self.config.get("brush_tint", {})
            poses = self.stroke_poses(action["points"], lift_boundary, follow_path=follow_path,
                                      fixed_barrel=head == "liner-v1", preserve_lift=preserve_lift)
            displace = action.get("pressure_displacement", True)
            if type(displace) is not bool:
                raise ValueError("pressure_displacement must be true or false")
            depth = self.config.get("wet_rework", {}).get("squeeze_depth", -1.)
            if isinstance(depth, dict):
                depth = depth["by_brush"].get(name, -1.)
            self.lib.bp_squeeze_depth(self.handle, depth if displace else 0.)
            try:
                if transfer_sink is not None:
                    self.trace_pose_samples(tool, poses, transfer_sink, transfer_crop, observer, interval_ms)
                elif observer is None:
                    self.lib.bp_stroke(self.handle, tool, poses, len(poses))
                else:
                    self.call_observed(self.lib.bp_observe_stroke, (self.handle, tool, poses, len(poses)), observer, interval_ms)
            finally:
                if not displace:
                    self.lib.bp_squeeze_depth(self.handle, depth)
        else:
            raise ValueError("use load, wipe, stroke, glaze or wait")

    def stroke_poses(self, points, lift_boundary, *, native_pixels=False, follow_path=False,
                     fixed_barrel=False, preserve_lift=False):
        if not isinstance(points, list) or not 1 <= len(points) <= 8192:
            raise ValueError("a stroke needs one to 8192 timed poses")
        vertices = []
        previous = -1
        follows_since = None
        for i, row in enumerate(points):
            if not isinstance(row, (list, tuple)) or len(row) not in (5, 6):
                raise ValueError("pose is [ms,x,y,pressure,angle_degrees,optional_lean]")
            ms = number(row[0], "time in ms", 0, 3600000)
            if (i == 0 and ms != 0) or ms <= previous:
                raise ValueError("pose times start at zero and increase strictly")
            previous = ms
            x, y = row[1], row[2]
            check_position(x, y, self.width, self.height)
            pressure = number(row[3], "pressure", 0, 1)
            angle = number(row[4], "angle", -36000, 36000)
            lean = number(row[5], "lean", -1, 1) if len(row) == 6 else 0
            if not native_pixels:
                x, y = x / self.pixels_per_unit, y / self.pixels_per_unit
            if follow_path and vertices:
                last = vertices[-1]
                if lift_boundary and last[3] == 0:
                    follows_since = None
                if follows_since is None and (pressure > 0 or last[3] > 0) and (x, y) != last[1:3]:
                    follows_since = last[0]
            vertices.append((ms, x, y, pressure, angle, lean))
            while not native_pixels and len(vertices) >= 3:
                a, b, c = vertices[-3:]
                if (lift_boundary or preserve_lift) and b[3] == 0:
                    break
                # Use the same angle policy as the native contact run and keep
                # the authored angles available at the next lift boundary.
                ignore_angle = fixed_barrel or (follows_since is not None and a[0] >= follows_since)
                if not redundant_pose(a, b, c, ignore_angle=ignore_angle):
                    break
                vertices.pop(-2)
        return (Pose * len(vertices))(*vertices)

    def validate_brayer_poses(self, poses):
        if len(poses) < 2:
            raise ValueError("a brayer stroke needs at least two timed poses")
        for pose in poses:
            if pose.angle != 90 or pose.lean != 0 or not pose.y.is_integer():
                raise ValueError("brayer poses require a 90 degree axle, zero lean and an integer y pixel")
        for start, end in zip(poses, poses[1:]):
            if start.pressure <= 0 and end.pressure <= 0:
                continue
            if start.y != end.y:
                raise ValueError("sideways brayer motion under contact is unsupported")
            if start.x == end.x and min(start.pressure, end.pressure) > 0:
                raise ValueError("brayer dwell under contact is unsupported")

    def apply_wet_tool(self, action, observer, interval_ms):
        name = action["tool"]
        if not isinstance(name, str) or name not in self.tools:
            raise ValueError("unknown wet tool")
        index = self.tools[name]
        spec = self.config["tools"][name]
        brayer = spec["kind"] == "brayer"
        op = action.get("op")
        if op == "load":
            allowed = ("op", "tool", "color", "amount", "tracer", "mode")
            self.load_fields(action, (*allowed, "sectors") if brayer else allowed, "tool load")
            check_tool_load(spec)
            mode = action.get("mode", "replace")
            if mode not in ("replace", "topup"):
                raise ValueError("load mode must be replace or topup")
            tracer = number(action.get("tracer", 0), "tracer", 0, 1)
            amount = number(action.get("amount", 1), "amount", 0, 1)
            tint = self.load_color(action["color"], medium=action.get("medium", 0))
            args = (self.handle, index, tint, amount, tracer, mode == "replace")
            if brayer:
                count = spec["rolling"]["sectors"]
                span = action.get("sectors", [0, count])
                if not isinstance(span, (list, tuple)) or len(span) != 2:
                    raise ValueError("sectors must be [first, end]")
                first = number(span[0], "first sector", 0, count-1, True)
                end = number(span[1], "sector end", first+1, count, True)
                self.lib.bp_charge_brayer(*args, first, end)
            else:
                self.lib.bp_charge_tool(*args)
            self.tracer_in_use = self.tracer_in_use or tracer > 0
        elif op == "wipe":
            fields(action, ("op", "tool", "fraction"), "tool cleaning")
            self.lib.bp_wipe_wet_tool(self.handle, index, number(action.get("fraction", 1), "fraction", 0, 1))
        elif op == "stroke":
            fields(action, ("op", "tool", "points"), "tool stroke")
            # Brayer contact addresses native columns and needs every original axle pose.
            poses = self.stroke_poses(action["points"], True, native_pixels=brayer)
            if brayer:
                self.validate_brayer_poses(poses)
            native = self.lib.bp_wet_tool_stroke
            args = (self.handle, index, poses, len(poses))
            if observer is None:
                native(*args, Observer(), 0.)
            else:
                self.call_observed(native, args, observer, interval_ms)
        else:
            raise ValueError("wet tool actions use load, wipe or stroke")

    def wet_tool_inventory(self, name):
        if not isinstance(name, str) or name not in self.tools:
            raise ValueError("unknown wet tool")
        v = (ct.c_double * 3)()
        index = self.tools[name]
        self.lib.bp_wet_tool_stats(self.handle, index, v)
        kind = self.config["tools"][name]["kind"]
        result = dict(tool=name, kind=kind, load=v[0], donor=v[1], capacity=v[2])
        if kind == "brayer":
            result["phase_px"] = self.lib.bp_brayer_phase(self.handle, index)
        return result

    @staticmethod
    def call_observed(function, args, observer, interval_ms):
        number(interval_ms, "capture interval in ms", .1, 3600000)
        errors = []
        @Observer
        def capture(ms):
            if not errors:
                try:
                    observer(ms)
                except BaseException as exc:
                    errors.append(exc)
        result = function(*args, capture, interval_ms)
        if errors:
            raise errors[0]
        return result

    def trace_pose_samples(self, tool, poses, sink, crop, observer, interval_ms):
        rect = self.rectangle(crop)
        errors = []
        @TransferSink
        def receive(address, count):
            if not errors:
                try:
                    sink(ct.string_at(address, count * TRANSFER_BYTES))
                except BaseException as exc:
                    errors.append(exc)
        args = (self.handle, tool, poses, len(poses), receive, *rect)
        if observer is None:
            ok = self.lib.bp_trace_stroke(*args, Observer(), 0)
        else:
            ok = self.call_observed(self.lib.bp_trace_stroke, args, observer, interval_ms)
        if errors:
            raise errors[0]
        if not ok:
            raise RuntimeError("could not record the stroke transfers")

    def brush_pose(self, name, origin):
        """Sample the active brush in pixels relative to the captured surface."""
        if not hasattr(self.lib, "bp_brush_pose"):
            raise ValueError("recording a brush needs a newer native paint engine")
        count, stride = 24, 8
        values = (ct.c_float * (6 + stride * count))()
        size = self.lib.bp_brush_pose(self.handle, self.brushes[name], values, count)
        if not 1 <= size <= count:
            raise ValueError("could not sample the current brush")
        x, y, cs, sn, pressure, lean = values[:6]
        ox, oy = origin
        tips = []
        for i in range(6, 6 + stride * size, stride):
            u, tx, ty, contact, load, red, green, blue = values[i:i + stride]
            tips.append([round(u, 5), round(tx - ox, 4), round(ty - oy, 4),
                         round(contact, 4), round(load, 5), int(red), int(green), int(blue)])
        return dict(name=name, head=self.config.get("brush_heads", {}).get(name, "flat"),
                    width=self.config["brushes"][name], center=[round(x - ox, 4), round(y - oy, 4)],
                    axis=[round(cs, 6), round(sn, 6)], pressure=round(pressure, 5),
                    lean=round(lean, 5), tips=tips)

    def hair_states(self, name):
        """One row in ferrule order per bristle, including its contact and four paint stores."""
        tool = self.brushes[name]
        count = self.lib.bp_hair_states(self.handle, tool, None, 0)
        output = array("f", [0]) * (count * len(HAIR_FIELDS))
        buffer = (ct.c_float * len(output)).from_buffer(output)
        self.lib.bp_hair_states(self.handle, tool, buffer, count)
        return output

    def rectangle(self, crop=None):
        if crop is None:
            x, y, w, h = 0, 0, self.width, self.height
        else:
            if not isinstance(crop, (tuple, list)) or len(crop) != 4:
                raise ValueError("crop is [x,y,width,height]")
            x, y, w, h = [number(v, "crop coordinate", 0, 4096, True) for v in crop]
            if w*h == 0 or x+w > self.width or y+h > self.height:
                raise ValueError("crop must lie inside the canvas")
        return x, y, w, h

    def current_light(self):
        """Use the authored lamp first and preserve the original v1 presentation."""
        if "light" in self.config["canvas"]:
            return self.config["canvas"]["light"]
        if self.config["format"] == FORMAT:
            return default_surface_light()
        return None

    def illuminate(self, albedo, light, crop=None):
        """Light native-resolution sRGB colors on the current free surface."""
        rect = self.rectangle(crop)
        light = light_config(light, self.config["canvas"])
        size = 3 * rect[2] * rect[3]
        if len(albedo) != size:
            raise ValueError("albedo size must match the RGB crop")
        buf = (ct.c_uint8 * size).from_buffer_copy(albedo)
        return self._illuminate(buf, light, rect)

    def _illuminate(self, buf, light, rect):
        """Shade an owned RGB buffer in place, then freeze it for the caller."""
        canvas = self.config["canvas"]
        # Unmapped studies still have deposited native paint. Borrow the studio's
        # display scale only when the study supplies no physical calibration.
        units = canvas.get("ground_map") or self.config.get("charge_calibration", {})
        pitch_um = 1000 * units.get("mm_per_unit", .2) / self.pixels_per_unit
        settings = (self.handle, buf, *rect, pitch_um,
                    light["azimuth_deg"], light["elevation_deg"], light["ambient"])
        if light.get("model") in OIL_LIGHTS:
            paint_unit = units.get("paint_unit_um", 40.)
            ground_gain = light.get("ground_gain", 1.)
            model = light["model"]
            if model in OIL_CLOCK_LIGHTS and not oil_clock(self.config):
                raise ValueError(f"{model} needs the oil drying clock")
            finish = (*settings, light["slope_gain"], light["wet_depth_um"], paint_unit, ground_gain)
            plane = None
            if model == OIL_WINDOW_MODEL:
                scan_x, scan_y = units["pitch_mm"]
                plane = (ct.c_float * (self.width * self.height))()
                if not self.lib.bp_window_light(*finish, 1000 * scan_x, 1000 * scan_y, plane):
                    raise MemoryError("unable to allocate window lighting buffers")
            else:
                self.lib.bp_oil_relief_light(*finish, model == OIL_SHEEN_MODEL)
            shadow = light.get("cast_shadow")
            if shadow and shadow["direct_fraction"] > 0 and shadow["elevation_low_deg"] < 90:
                if plane is None:
                    plane = (ct.c_float * (self.width * self.height))()
                    self.lib.bp_render_surface(self.handle, plane, paint_unit, ground_gain)
                if not self.lib.bp_cast_shadow(plane, self.width, self.height, buf, *rect, pitch_um,
                                               shadow["azimuth_deg"], shadow["azimuth_halfwidth_deg"],
                                               shadow["elevation_low_deg"], shadow["elevation_high_deg"],
                                               shadow["direct_fraction"], shadow["bias_um"]):
                    raise MemoryError("unable to allocate cast-shadow visibility buffers")
                del plane  # Drop the canvas-sized scratch plane before making the RGB bytes.
        else:
            self.lib.bp_surface_light(*settings)
        return bytes(buf)

    def consume_surface_tiles(self, capture, side, generation):
        """Return the new token, candidate tiles (None for full paint), and whether ground needs reading."""
        x, y, w, h = self.rectangle(capture)
        count = ((w + side - 1) // side) * ((h + side - 1) // side)
        flags = (ct.c_uint8 * count)()
        token = ct.c_uint64(generation)
        status = self.lib.bp_surface_tiles(self.handle, ct.byref(token), x, y, w, h, side, flags, count)
        indices = [i for i, flag in enumerate(flags) if flag] if status == 1 else None
        return token.value, indices, status < 0

    def stop_surface_tiles(self, generation):
        if self.handle:
            token = ct.c_uint64(generation)
            self.lib.bp_surface_tiles(self.handle, ct.byref(token), 0, 0, 0, 0, 0, None, 0)

    def glaze_stroke(self, points_xy, width_px: float = 24., thickness_um: float = 14.,
                     color_hex: str = "#ffffff", opacity: float = 0., cap_um: float = 28.) -> int:
        """Lay a soft coat along a path. Zero cap allows successive coats to build up."""
        if hasattr(points_xy, "tolist"):
            points_xy = points_xy.tolist()
        glaze_path(points_xy, width_px, self.config["canvas"])
        number(thickness_um, "thickness_um", 0, 1000)
        number(cap_um, "cap_um", 0, 1000)
        absorption = glaze_absorption(color_hex, opacity)
        coords = (ct.c_float * (2 * len(points_xy)))(*(v for p in points_xy for v in p))
        return int(self.lib.bp_glaze_stroke(self.handle, coords, len(points_xy), width_px,
                                            thickness_um, *absorption, cap_um))

    def pixels(self, crop=None, *, albedo=False, light=None):
        rect = self.rectangle(crop)
        w, h = rect[2:]
        buf = (ct.c_uint8 * (w*h*3))()
        if light is None:
            light = self.current_light()
        if albedo or light is not None:
            self.lib.bp_albedo(self.handle, buf, *rect)
            if not albedo:
                return w, h, self._illuminate(buf, light_config(light, self.config["canvas"]), rect)
        else:
            self.lib.bp_image(self.handle, buf, *rect)
        return w, h, bytes(buf)

    def record_layers(self, crop=None):
        rect = self.rectangle(crop)
        if not self.lib.bp_record_layers(self.handle, *rect):
            raise ValueError("layer recording requires a fresh canvas and an allocatable region")

    def layers(self, crop=None, *, separate_glaze=False):
        if separate_glaze and self.lib.bp_bound_glaze(self.handle):
            raise ValueError("the two-color film view cannot separate a dried glaze. Omit film_palette.")
        rect = self.rectangle(crop)
        count = self.lib.bp_read_layers(self.handle, *rect, None, None, None, None, 0)
        if count < 0:
            raise ValueError("the layer history is incomplete or the crop was not recorded")
        arrays = [array(code,[0]) * length for code,length in
                  (("Q",rect[2]*rect[3]+1),("d",count),("d",count),("B",count))]
        pointers = [(ctype*len(values)).from_buffer(values) for ctype,values in
                    zip((ct.c_uint64,ct.c_double,ct.c_double,ct.c_uint8), arrays)]
        if self.lib.bp_read_layers(self.handle,*rect,*pointers,count) != count:
            raise RuntimeError("layer history changed during export")
        return dict(zip(("layer_offsets","layer_amount","layer_donor","layer_kind"),arrays))

    def observation_time(self):
        """Exact native clock for the surface finish, including mid-stroke reads."""
        if hasattr(self.lib, "bp_observation_time"):
            return self.lib.bp_observation_time(self.handle)
        return None

    def oil_roughness(self, crop=None):
        """Perceptual roughness for relief playback, or None for depth-only lighting."""
        if self.config["canvas"].get("light", {}).get("model") not in OIL_CLOCK_LIGHTS:
            return None
        x, y, w, h = self.rectangle(crop)
        values = bytearray(w * h)
        self.lib.bp_oil_roughness(self.handle, (ct.c_uint8 * len(values)).from_buffer(values), x, y, w, h)
        return values

    def surface(self, name, crop=None):
        """Return a row-major float32 plane, in the same pixel coordinates as pixels()."""
        planes = {"amount": 0, "mobile": 1, "tooth": 2, "tracer": 3, "bound": 4, "bound_tracer": 5,
                  "film_fraction": 13, "roughness": 14, "glaze_um": 15,
                  "glaze_abs_r": 16, "glaze_abs_g": 17, "glaze_abs_b": 18}
        if "ground_map" in self.config["canvas"]:
            planes.update(ground_um=6, free_surface_um=7, firm_surface_um=8)
        if "leveling" in self.config:
            planes["ridge_pressure"] = 9
        if "wet_rework" in self.config:
            planes.update(buried=10,buried_tracer=11,mobile_tracer=12)
            if oil_clock(self.config):
                planes["wetness"] = 19
                if self.config["canvas"].get("light", {}).get("model") in OIL_CLOCK_LIGHTS:
                    planes["roughness"] = 20
        if name not in planes:
            raise ValueError("unknown surface plane")
        x, y, w, h = self.rectangle(crop)
        values = array("f", [0]) * (w * h)
        buffer = (ct.c_float * (w * h)).from_buffer(values)
        self.lib.bp_surface(self.handle, buffer, planes[name], x, y, w, h)
        return values

    def contact(self, brush):
        """Return counts and unweighted pressed-tip geometry in output pixel coordinates."""
        values = (ct.c_double * 9)()
        self.lib.bp_contact(self.handle, self.brushes[brush], values)
        positions = [v * self.pixels_per_unit if values[0] else None for v in values[2:8]]
        regular = (int(values[0]), int(values[1]), *positions)
        return (*regular, int(values[8])) if "ground_map" in self.config["canvas"] else regular

    def firm_overlap_mm(self, brush):
        """Return the summed firm indentation in millimetres at the sampled pose."""
        if "ground_map" not in self.config["canvas"]:
            raise ValueError("normal overlap requires a mapped ground")
        read = self.lib.bp_firm_overlap_mm
        read.argtypes = (ct.c_void_p, ct.c_int)
        read.restype = ct.c_double
        return read(self.handle,self.brushes[brush])

    def canvas_amount(self):
        return self.lib.bp_canvas_amount(self.handle)

    def material_mass(self, total, donor):
        v = self.volume_unit_mm3
        donor_mg = donor * v * self.charge["donor_density_mg_per_mm3"]
        base_mg = (total-donor) * v * self.charge["base_density_mg_per_mm3"]
        return dict(volume_mm3=total*v,total_mg=base_mg+donor_mg,donor_mg=donor_mg,base_mg=base_mg)

    def material_inventory(self, total, donor):
        reading = dict(native_volume=total, native_donor_volume=donor)
        if self.charge:
            reading.update(self.material_mass(total, donor))
        elif self.volume_unit_mm3 is not None:
            reading["volume_mm3"] = total * self.volume_unit_mm3
        return reading

    def tip_profile(self, name):
        """Free-tip recession in micrometers at each root position on a mapped ground."""
        if "ground_map" not in self.config["canvas"] or name not in self.brushes:
            raise ValueError("a tip profile requires a named brush on a mapped ground")
        tool = self.brushes[name]
        count = self.lib.bp_hair_states(self.handle, tool, None, 0)
        samples = (ct.c_double * (2*count))()
        self.lib.bp_tip_profile(self.handle, tool, samples)
        return list(zip(samples[::2], samples[1::2]))

    def brush_inventory(self, name):
        if not isinstance(name,str) or name not in self.brushes:
            raise ValueError("unknown brush")
        hairs = self.hair_states(name)
        stride = len(HAIR_FIELDS)
        stores = {}
        for key in ("tip","belly","skin","pocket"):
            index = HAIR_FIELDS.index(key)
            total = math.fsum(hairs[index::stride])
            donor = math.fsum(hairs[index+1::stride])
            stores[key] = self.material_inventory(total, donor)
        tip = stores["tip"]["native_volume"]
        internal = tip + stores["belly"]["native_volume"]
        total = self.material_inventory(math.fsum(s["native_volume"] for s in stores.values()),
                                        math.fsum(s["native_donor_volume"] for s in stores.values()))
        return dict(brush=name, stores=stores, total=total, tip_fraction_of_internal_volume=tip/internal if internal else None)

    def weigh(self):
        if not self.charge:
            raise ValueError("weigh needs physical length, depth and wet density in charge_calibration")
        values = (ct.c_double*20)()
        tracer = (ct.c_double*8)()
        held = {}
        for name,idx in self.brushes.items():
            self.lib.bp_stats(self.handle,idx,values)
            self.lib.bp_transport_stats(self.handle,idx,tracer)
            held[name] = dict(**self.material_mass(values[0],tracer[2]),internal_capacity_mm3=values[1]*self.volume_unit_mm3)
        paper = self.material_mass(self.canvas_amount(),self.lib.bp_canvas_donor(self.handle))
        supplied,wiped = self.material_mass(values[8],tracer[0]),self.material_mass(values[9],tracer[1])
        tools = {}
        for name in self.tools:
            inventory = self.wet_tool_inventory(name)
            tools[name] = dict(**self.material_mass(inventory["load"], inventory["donor"]),
                               capacity_mm3=inventory["capacity"]*self.volume_unit_mm3)
        stores = (*held.values(), *tools.values())
        balance = {k:supplied[k]-wiped[k]-paper[k]-sum(store[k] for store in stores)
                   for k in ("total_mg","donor_mg","base_mg")}
        result = dict(brushes=held,on_canvas=paper,supplied=supplied,wiped=wiped,balance_error=balance,
                      unit_volume_mm3=self.volume_unit_mm3,base_density_mg_per_mm3=self.charge["base_density_mg_per_mm3"],
                      donor_density_mg_per_mm3=self.charge["donor_density_mg_per_mm3"])
        if tools:
            result["tools"] = tools
        return result

    def release_timing(self):
        values=(ct.c_double*12)()
        self.lib.bp_release_timing(self.handle,values)
        mapped="ground_map" in self.config["canvas"]
        timing={}
        for offset,name in ((0,"peeling_sheet"),(6,"pinned_foot")):
            volume,moment,last,clearance,above,breaking=values[offset:offset+6]
            timing[name]=dict(volume=volume,mean_ms=moment/volume if volume else None,
                              last_ms=last if volume else None,
                              mean_center_clearance_um=clearance/volume if mapped and volume else None,
                              volume_above_surface=above if mapped else None)
            if name=="pinned_foot":
                timing[name]["volume_at_break"]=breaking
        return timing

    def stats(self):
        brushes, total = {}, 0
        for name, idx in self.brushes.items():
            v = (ct.c_double * 20)()
            self.lib.bp_stats(self.handle, idx, v)
            total += v[0]
            tip = ("#%02x%02x%02x" % (int(v[3]), int(v[4]), int(v[5]))) if v[2] > .00001 else None
            skin = ("#%02x%02x%02x" % (int(v[14]), int(v[15]), int(v[16]))) if v[13]>.00001 else None
            brushes[name] = dict(hairs=int(v[6]), load=round(v[0], 5), fill=round((v[0]-v[13])/v[1], 6), tip_color=tip,
                                 picked_up_coat=round(v[13], 5), between_hairs=round(v[17], 5), coat_color=skin)
        tools = {name: self.wet_tool_inventory(name) for name in self.tools}
        total += sum(tool["load"] for tool in tools.values())
        peeling = (ct.c_double * 3)()
        self.lib.bp_peeling_supply(self.handle, peeling)
        result = dict(brushes=brushes, time_seconds=round(v[7], 6), supplied=round(v[8], 5),
                    wiped=round(v[9], 5), on_paper=round(v[10], 5),
                    balance_error=round(v[8]-v[9]-v[10]-total, 6),
                    last_stroke=dict(deposited=round(v[11], 5), picked_up=round(v[12], 5),
                                     pickup_film_deposited=round(self.lib.bp_pickup_film(self.handle), 5),
                                     lift_film_deposited=round(v[18], 5),
                                     release_timing=self.release_timing(),
                                     peeling_sheet_sources=dict(zip(("exterior","tip","belly"),peeling)),
                                     interhair_film_deposited=round(v[19], 5),
                                     release_bead_deposited=round(self.lib.bp_release_bead(self.handle), 5)))
        if tools:
            result["tools"] = tools
        if self.tracer_in_use or "leveling" in self.config:
            held = {}
            details = (ct.c_double * 8)()
            for name, idx in self.brushes.items():
                self.lib.bp_transport_stats(self.handle, idx, details)
                held[name] = details[2]
            result["tracer"] = dict(supplied=details[0], wiped=details[1], on_brushes=held,
                                    last_deposited=details[3], last_picked_up=details[4])
            if tools:
                result["tracer"]["on_tools"] = {name: v["donor"] for name, v in tools.items()}
            if "leveling" in self.config:
                result["leveling"] = dict(steps=int(details[5]), volume_across_faces=details[6],
                                          limited_donors=int(details[7]))
        if tools or "squeeze_depth" in self.config.get("wet_rework",{}):
            displacement=(ct.c_double*2)()
            self.lib.bp_squeeze_stats(self.handle,displacement)
            result["last_stroke"]["displaced_volume"]=displacement[0]
            result["last_stroke"]["displaced_donor"]=displacement[1]
        if self.config.get("wet_rework",{}).get("squeeze_routing") in GAP_ROUTING:
            statuses=(ct.c_double*4)()
            self.lib.bp_gap_stats(self.handle,statuses)
            result["last_stroke"]["gap_steps"]=dict(zip(("idle","projected","sealed","unconverged"),map(int,statuses)))
        return result


def redundant_pose(a, b, c, *, ignore_angle=False):
    fraction = (b[0] - a[0]) / (c[0] - a[0])
    # Reject changes in position, pressure or lean before unwrapping the angle.
    for i in (1, 2, 3, 5):
        if not abs(b[i] - (a[i] + fraction * (c[i] - a[i]))) <= 1e-8:
            return False
    if ignore_angle or a[4] == b[4] == c[4]:
        return True
    turn = math.remainder(c[4] - a[4], 360)
    first = math.remainder(b[4] - a[4], 360)
    second = math.remainder(c[4] - b[4], 360)
    return abs(first + second - turn) <= 1e-8 and abs(first - fraction * turn) <= 1e-8


def reduce_view(pixels, divisor):
    width, height, raw = pixels
    divisor = number(divisor, "view divisor", 1, 4096, True)
    if divisor == 1:
        return pixels
    w = (width + divisor - 1) // divisor
    h = (height + divisor - 1) // divisor
    if len(raw) != width * height * 3:
        raise ValueError("view must contain one RGB8 triplet per pixel")
    destination = (ct.c_uint8 * (w*h*3))()
    binding().bp_reduce_rgb(bytes(raw), width, height, divisor, destination)
    return w, h, bytes(destination)


def png(pixels):
    w, h, raw = pixels

    def chunk(kind, *blocks):
        crc = zlib.crc32(kind)
        for block in blocks:
            crc = zlib.crc32(block, crc)
        return struct.pack(">I", sum(map(len, blocks))), kind, *blocks, struct.pack(">I", crc)

    # Feed whole scanlines in bounded strips. Keep a single IDAT and the same
    # deflate stream without assembling a second full image or copying its CRC input.
    stride = w * 3
    rows = 32
    compressor = zlib.compressobj(4)
    blocks = []
    source = memoryview(raw)
    for start in range(0, len(raw), stride * rows):
        stop = min(start + stride * rows, len(raw))
        strip = b"".join(b"\0" + source[i:i + stride] for i in range(start, stop, stride))
        blocks.append(compressor.compress(strip))
    blocks.append(compressor.flush())
    header = struct.pack(">2I5B", w, h, 8, 2, 0, 0, 0)
    return b"".join((b"\x89PNG\r\n\x1a\n", *chunk(b"IHDR", header),
                     *chunk(b"IDAT", *blocks), *chunk(b"IEND")))


def is_sqlite(path: Path) -> bool:
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        return stream.read(16) == b"SQLite format 3\0"


@contextmanager
def atomic_output(path):
    """Only publish a finished file. Never replace an existing SQLite journal."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix="."+path.name+".")
    try:
        with os.fdopen(fd, "wb") as out:
            yield out
        if is_sqlite(path):
            raise ValueError(f"refusing to overwrite a SQLite database: {path}")
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def atomic_write(path, data):
    with atomic_output(path) as out:
        out.write(data)
