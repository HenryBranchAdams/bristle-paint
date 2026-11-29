"""Replay an experimental straight-running brayer on native oil paint."""
from contextlib import contextmanager
import ctypes as ct
from hashlib import sha256
from math import ceil, floor, fsum, nextafter, tau
from pathlib import Path

import numpy as np

from local_return import kernel
from engine import color, number


SOURCE = Path(__file__).with_suffix(".cpp")


@contextmanager
def native():
    with kernel(SOURCE.read_text(), []) as lib:
        pointer, integer, scalar = ct.c_void_p, ct.c_int, ct.c_double
        declarations = {
            "create": (pointer, [integer, integer, scalar, scalar]),
            "destroy": (None, [pointer]),
            "wipe": (None, [pointer, pointer]),
            "load": (None, [pointer, pointer, ct.c_uint32, scalar, ct.c_float, integer, integer]),
            "begin": (scalar, [pointer]),
            "column": (None, [pointer, pointer, integer, integer, integer, scalar, scalar]),
            "end": (None, [pointer, scalar]),
            "snapshot": (None, [pointer, ct.POINTER(scalar), ct.c_bool]),
        }
        for name, (result, arguments) in declarations.items():
            function = getattr(lib, f"trial_brayer_{name}")
            function.restype, function.argtypes = result, arguments
        yield lib


class Brayer:
    def __init__(self, engine, setup):
        self.engine = engine
        self.width = number(setup["width_px"], "brayer width in native sites", 1, 160, True)
        self.sectors = number(setup["sectors"], "brayer angular sectors", 2, 256, True)
        self.circumference = tau * number(setup["radius_px"], "brayer radius in native sites", 1, 128)
        self.lib = engine.lib
        if setup["axle_degrees"] != 90 or "leveling" in engine.config:
            raise ValueError("brayer trial uses a vertical axle and a canvas with leveling disabled")
        self.capacity = number(setup["capacity"], "brayer capacity", 1, 1e6)
        compliance = number(setup["compliance_um"], "brayer compliance in micrometres", 1, 1000)
        self.handle = self.lib.trial_brayer_create(self.width, self.sectors, self.capacity, compliance)
        if not self.handle:
            raise MemoryError("could not allocate brayer surface bins")
        self.phase = 0.

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.lib.trial_brayer_destroy(self.handle)

    def snapshot(self):
        fields = np.empty((self.sectors, self.width, 8), dtype=np.float64)
        self.lib.trial_brayer_snapshot(self.handle, fields.ctypes.data_as(ct.POINTER(ct.c_double)), False)
        return self.phase, fields

    def restore(self, phase, fields):
        assert 0 <= phase < self.circumference
        assert fields.shape == (self.sectors, self.width, 8)
        assert fields.dtype == np.dtype(np.float64) and fields.flags.c_contiguous
        assert np.isfinite(fields).all()
        self.lib.trial_brayer_snapshot(self.handle, fields.ctypes.data_as(ct.POINTER(ct.c_double)), True)
        self.phase = phase

    def apply(self, action, observe=None):
        operation = action["op"]
        if operation == "brayer_stroke":
            self.roll(action["points"], observe)
        elif operation == "brayer_load":
            lo, hi = action.get("sectors", [0, self.sectors])
            lo = number(lo, "first sector", 0, self.sectors - 1, True)
            hi = number(hi, "sector end", lo + 1, self.sectors, True)
            tracer = number(action.get("tracer", 0), "tracer", 0, 1)
            fill = number(action["fill"], "sector load fraction", 0, 1)
            self.lib.trial_brayer_load(self.engine.handle, self.handle, color(action["color"]), fill, tracer, lo, hi)
            self.engine.tracer_in_use |= tracer > 0
        elif operation == "brayer_wipe":
            self.lib.trial_brayer_wipe(self.engine.handle, self.handle)
        else:
            self.engine.apply(action)

    def wrap_phase(self, distance):
        phase = distance % self.circumference
        if phase == self.circumference:
            # A microscopic reverse step can round to the upper endpoint.
            return nextafter(self.circumference, 0.)
        return phase

    def roll(self, points, observe):
        # Native sites are traversed once, at their centers. Contact depends
        # on traveled distance and pressure, never on the number of vertices.
        if len(points) < 2 or any(len(p) != 4 for p in points):
            raise ValueError("brayer expects [ms, x, y, pressure] points")
        poses = [(number(t, "time in ms", 0, 60_000), number(x, "x", -1000, self.engine.width + 1000),
                  number(y, "y", 0, self.engine.height, True), number(p, "pressure", 0, 1))
                 for t, x, y, p in points]
        if poses[0][0] != 0 or any(a[0] >= b[0] for a, b in zip(poses, poses[1:])):
            raise ValueError("brayer time must start at zero and advance")
        if any(a[2] != b[2] and (a[3] > 0 or b[3] > 0) for a, b in zip(poses, poses[1:])):
            raise ValueError("brayer sideways motion in contact is unsupported")
        if any(a[3] > 0 and b[3] > 0 and a[1] == b[1] for a, b in zip(poses, poses[1:])):
            raise ValueError("brayer dwell in contact is unsupported")

        start = self.lib.trial_brayer_begin(self.engine.handle)
        origin_x, origin_phase = poses[0][1], self.phase
        for (t0, x0, y, p0), (t1, x1, _, p1) in zip(poses, poses[1:]):
            if p0 == p1 == 0:
                origin_x, origin_phase = x1, self.phase
                continue
            if x0 == x1:
                continue
            step = 1 if x1 > x0 else -1
            if step > 0:
                columns = range(ceil(x0 - .5), ceil(x1 - .5))
            else:
                columns = range(floor(x0 - .5), floor(x1 - .5), -1)
            for x in columns:
                distance = x + .5 - x0
                u = distance / (x1 - x0)
                pressure = p0 + (p1 - p0) * u
                ms = t0 + (t1 - t0) * u
                # Use one origin for the whole contact run. Rounding an arc at
                # each vertex makes an equivalent subdivision change sectors.
                arc = self.wrap_phase(origin_phase + (x + .5 - origin_x))
                sector = min(self.sectors - 1, floor(arc * self.sectors / self.circumference))
                self.lib.trial_brayer_column(self.engine.handle, self.handle, sector, x, y - self.width // 2,
                                             pressure, start + ms / 1000)
                if observe is not None:
                    observe(ms)
            self.phase = self.wrap_phase(origin_phase + (x1 - origin_x))
        self.lib.trial_brayer_end(self.engine.handle, start + poses[-1][0] / 1000)

    def ledger(self):
        engine = self.engine
        phase, fields = self.snapshot()
        tool_stores = [engine.wet_tool_inventory(name) for name in engine.tools]
        total = fsum(item["load"] for item in tool_stores)
        tracer = fsum(item["donor"] for item in tool_stores)
        values, transport = (ct.c_double * 20)(), (ct.c_double * 8)()
        for index in engine.brushes.values():
            self.lib.bp_stats(engine.handle, index, values)
            self.lib.bp_transport_stats(engine.handle, index, transport)
            total += values[0]
            tracer += transport[2]
        volume = dict(supplied=values[8], discarded=values[9], other_tools=total,
                      canvas=engine.canvas_amount(), brayer=fsum(fields[:, :, 0].flat))
        donor = dict(supplied=transport[0], discarded=transport[1], other_tools=tracer,
                     canvas=self.lib.bp_canvas_donor(engine.handle), brayer=fsum(fields[:, :, 6].flat))
        for amounts in (volume, donor):
            amounts["residual"] = amounts["supplied"] - fsum(
                amounts[name] for name in ("discarded", "other_tools", "canvas", "brayer"))
            assert abs(amounts["residual"]) < max(.002, 1e-6 * amounts["supplied"]), amounts
        return dict(phase_px=phase, paint=volume, donor=donor,
                    last_stroke=dict(deposit=values[11], pickup=values[12],
                                     printed_donor=transport[3], picked_donor=transport[4]))


def fingerprint(engine, roller):
    phase, bins = roller.snapshot()
    return dict(phase_px=phase, inventory_sha256=sha256(bins.astype("<f8", copy=False).tobytes()).hexdigest(),
                color_sha256=sha256(engine.pixels(albedo=True)[2]).hexdigest(),
                height_sha256=sha256(engine.surface("free_surface_um").tobytes()).hexdigest(),
                donor_sha256=sha256(engine.surface("tracer").tobytes()).hexdigest(),
                ledger=roller.ledger())
