"""Oil paint with finite loads, a mobile surface and a physically sized ground."""

from __future__ import annotations

from array import array
from copy import deepcopy
from contextlib import contextmanager
import ctypes as ct
import hashlib
import json
from math import ceil, dist, remainder
import os
from pathlib import Path
import sys
from types import MappingProxyType
from typing import Any, NamedTuple
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED

from . import pigments
from ._impasto import (
    _Resource, _readonly, _locked, _native, _check, _dimensions, _rows, _rgb, _Pose, _Transfer, _Observer,
)
from .brush_path import MAX_PATH_POSES, _profile, _value, smooth_centerline, timed_path
from .engine import atomic_output, atomic_write, number, redundant_pose
from .oil_mixture import TUBES as STUDIO_TUBES, volumes
from .paint import _travel
from .plate import Plate

HEADS = ("hog", "filbert", "round", "blade", "mop", "scumble", "badger", "spring")
_LEGACY = "bristle-impasto-v1"
_V2 = "bristle-impasto-v2"
_V3 = "bristle-impasto-v3"
_FORMAT = "bristle-impasto-v4"
_PHYSICAL = (_V3, _FORMAT)
_CHECKPOINT = "bristle-wet-checkpoint-v2"


def _paint(color, strength, concentration, historical):
    if historical:
        return [1, strength, *(x * concentration for x in pigments._fractions(color))]
    if isinstance(color, dict):
        parts = volumes(color)
        return [1, strength, *[x * concentration for x in (*parts, max(0.0, 1 - sum(parts)))], *([0] * 10)]
    rgb = _rgb(color)
    c = concentration / 12
    return [
        1,
        strength,
        *([0] * 5),
        *[2 * c * x for x in rgb],
        *(c * (1 - x) * (1 - y) for i, x in enumerate(rgb) for y in rgb[i:]),
        concentration,
    ]


def _gesture(positions, ms, pressure, turn, lean, angle, timing):
    path = smooth_centerline(positions)
    controls = dict(
        pressure=_travel(pressure, "pressure"),
        ferrule_offset_deg=_travel(turn, "turn"),
        lean=_travel(lean, "lean"),
    )
    clock = None
    if timing is not None:
        if not isinstance(timing, (list, tuple)):
            raise ValueError("timing must give elapsed fractions")
        clock = _travel(timing, "timing")
    if not isinstance(angle, (list, tuple)):
        if angle is not None:
            angle = number(angle, "angle", -36000, 36000)
        return timed_path(path, duration_ms=ms, ferrule_deg=angle, timing=clock, **controls)
    # Keeping the wrist independent of the line is particularly important
    # on reversals. Insert its knots in arc length before changing speed.
    wrist = _profile(_travel(angle, "angle"), "angle", -36000, 36000)
    knots = set(wrist[0])
    if clock:
        fractions, elapsed = _profile(clock, "timing", 0, 1)
        if elapsed[0] != 0 or elapsed[-1] != 1 or any(a >= b for a, b in zip(elapsed, elapsed[1:])):
            raise ValueError("elapsed fractions must increase from 0 to 1")
        knots.update(fractions)
    identity = [(v, v) for v in sorted(knots)]
    poses = timed_path(path, duration_ms=1, ferrule_deg=0, timing=identity, **controls)
    for pose in poses:
        u = pose[0]
        pose[4] = _value(wrist, u, angle=True)
        pose[0] = ms * (_value((fractions, elapsed), u) if clock else u)
    return poses


def _knife_control(value, name, low, high):
    if isinstance(value, (tuple, list)):
        if not 2 <= len(value) <= MAX_PATH_POSES:
            raise ValueError(f"give one {name} or 2 to {MAX_PATH_POSES} values")
    else:
        value = (value,)
    return (ct.c_float * len(value))(*(number(v, name, low, high) for v in value)), len(value)


def _canonical_poses(poses):
    """Remove only knots implied by time-linear interpolation on the same wrist arc."""
    result = []
    for end in poses:
        while len(result) >= 2:
            start, mid = result[-2:]
            # Preserve ambiguous half-turns and distinct time discontinuities.
            if end[0] <= start[0] or abs(remainder(end[4] - start[4], 360)) >= 180 - 1e-8:
                break
            if not redundant_pose(start, mid, end):
                break
            result.pop()
        result.append(end)
    return result


class Filament(NamedTuple):
    """The last offset and remaining load. The bridge joins the next hair in the row."""

    row: int
    across: float
    offset_um: float
    core_ul: float
    bead_ul: float
    foot_ul: float
    bridge_ul: float
    ruptures: int


class Sample(NamedTuple):
    """One wet-panel observation. RGB is linear daylight reflectance.
    The gradient is a dimensionless physical slope along right and down.
    """

    red: float
    green: float
    blue: float
    height_um: float
    wet_um: float
    ground_um: float
    dx: float
    dy: float
    alpha: float
    yield_pa: float

    @property
    def color(self):
        def encode(v):
            return round(255 * (12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055))

        return "#" + bytes(encode(v) for v in self[:3]).hex()


def _region(crop, width, height):
    if crop is None:
        return (0, 0, width, height)
    x, y, w, h = crop
    number(w, "width", 1, width, True)
    number(h, "height", 1, height, True)
    number(x, "left", 0, width - w, True)
    number(y, "top", 0, height - h, True)
    return x, y, w, h


class Impasto(_Resource):
    """Paint in drawing units. Each unit spans pitch_um micrometres.
    The material grid has scale samples per unit along each axis.
    A physical panel can contain up to 67,108,864 cells. For a large panel
    request a smaller output size or crop when calling pixels().

    studio accepts hexadecimal colors or Winton recipes. revigo accepts
    tube names, recipes in parts by weight or hexadecimal targets which
    are resolved to physical recipes at dip time. A sequence charges
    adjacent parts of the brush. Omit color to keep using a dirty brush.
    grind_um is an effective floc diameter. Use 0 for complete dispersion.
    thixotropy is the maximum fractional drop in surface yield stress
    after agitation. The structure rebuilds exponentially over recovery_s.

    On Linux, set BRISTLE_PAINT_SCRATCH to a spacious local directory
    before opening a painting to back buried wet layers with temporary
    storage. Each 4 MiB extent is unlinked on creation, reserved before
    use and released with the stack. Leave unset for RAM only.
    """

    scale = _readonly("scale")
    seed = _readonly("seed")
    steps = _readonly("steps")
    current = _readonly("current")
    _other = None
    _tile = None
    _trying = False
    _observing = False
    _view = None
    _view_changed = False

    def __init__(
        self,
        width,
        height,
        *,
        paper="#ddd0b6",
        brushes=None,
        pitch_um=50,
        scale=1,
        tooth=1,
        seed=123,
        steps=5,
        palette="studio",
        grind_um=6.0,
        lateral=0.32,
        board=None,
        board_paper="#756d64",
        board_tooth=0,
        viscosity_pa_s=34.0,
        tension_mn_m=32.0,
        thixotropy=0.68,
        recovery_s=1.65,
        _format=_FORMAT,
    ):
        if sys.platform == "linux" and (scratch := os.getenv("BRISTLE_PAINT_SCRATCH")):
            if not Path(scratch).is_dir():
                raise NotADirectoryError(f"BRISTLE_PAINT_SCRATCH needs an existing directory: {scratch}")
        if palette not in ("studio", pigments.REVIGO):
            raise ValueError("expected studio or revigo palette")
        if _format not in (_LEGACY, _V2, *_PHYSICAL):
            raise ValueError("unknown oil solver")
        self._format = _format
        self._historical = palette == pigments.REVIGO
        self._scale = number(scale, "scale", 1, 128, True)
        material = _format in _PHYSICAL
        _dimensions(width, height, material=material)
        w, h = _dimensions(width * scale, height * scale, material=material)
        pitch = number(pitch_um, "pitch", 10, 1000) / scale
        if pitch < 0.5:
            raise ValueError("material pitch below 0.5 µm")
        self._seed = number(seed, "seed", 0, 2**32 - 1, True)
        self._steps = number(steps, "flow steps", 0, 64, True)
        self._brushes = {}
        self._current = "canvas"
        if board is not None:
            board = _dimensions(*board, material=material)
            bw, bh = _dimensions(board[0] * scale, board[1] * scale, material=material)
        if board_tooth != 0 or board_paper != "#756d64":
            if board is None or _format not in _PHYSICAL:
                raise ValueError("board_paper and board_tooth need a board (v3 or later)")
            _rgb(board_paper)
            number(board_tooth, "board tooth", 0, 5)
        medium = dict(
            viscosity_pa_s=number(viscosity_pa_s, "viscosity", 0.1, 1e5),
            tension_mn_m=number(tension_mn_m, "surface tension", 0.1, 500),
            thixotropy=number(thixotropy, "yield stress loss", 0, 1),
            recovery_s=number(recovery_s, "recovery time", 0.001, 1e5),
        )
        self._setup: dict[str, Any] = dict(
            width=width,
            height=height,
            paper=paper,
            brushes={},
            pitch_um=pitch_um,
            scale=scale,
            tooth=tooth,
            seed=seed,
            steps=steps,
            palette=palette,
            grind_um=grind_um,
            lateral=lateral,
            board=board,
            **medium,
        )
        self._actions = []
        if board_tooth != 0 or board_paper != "#756d64":
            self._setup.update(board_paper=board_paper, board_tooth=board_tooth)
        api = _native(self._historical, _format in _PHYSICAL, _format == _FORMAT)
        handle = api.bp_body_create(
            w,
            h,
            pitch,
            seed,
            *_rgb(paper),
            number(tooth, "tooth", 0, 5),
            number(grind_um, "aggregate diameter", 0, 100),
            number(lateral, "lateral coupling", 0, 2),
            _rows(self._historical),
        )
        self._attach(api, handle, api.bp_body_delete, w, h, pitch)
        api.bp_body_rheology(handle, *medium.values())
        if board is not None:
            self._other = _Resource()
            backing = api.bp_body_create(
                bw, bh, pitch, seed ^ 427783, *_rgb(board_paper), board_tooth, grind_um, lateral,
                _rows(self._historical)
            )
            self._other._attach(api, backing, api.bp_body_delete, bw, bh, pitch)
            api.bp_body_rheology(backing, *medium.values())
        for name, head in (brushes or {"flat": 48}).items():
            if isinstance(head, (tuple, list)):
                self.brush(name, *head)
            else:
                self.brush(name, head)

    def close(self):
        if self._handle:
            with self._lock:
                if self._observing:
                    raise RuntimeError("cannot close during observation")
                self._release_view()
                if self._tile is not None:
                    self._tile.close()
                if self._other is not None:
                    self._other.close()
                super().close()

    @_locked
    def select(self, surface):
        """Move the entire brush rack, paint included, to canvas or board.
        Pass board=(width,height) when creating the panel to add a smooth
        mixing board with the same physical pitch. Drying and settling
        act on the current surface only.
        """
        if self._trying:
            raise RuntimeError("stay on one surface during a trial")
        if surface not in ("canvas", "board"):
            raise ValueError("select canvas or board")
        if surface == self._current:
            return
        other = self._other
        if other is None:
            raise ValueError("initialize with board=(width,height) first")
        self._release_view()
        self._api.bp_body_exchange(self._handle, other._handle)
        self._handle, other._handle = other._handle, self._handle
        self._width, other._width = other._width, self._width
        self._height, other._height = other._height, self._height
        self._current = surface
        if self._tile is not None and surface == "canvas":
            self._api.bp_body_sync(self._handle, self._tile._handle)
        self._actions.append(dict(op="select", surface=surface))

    @property
    def brushes(self):
        return MappingProxyType(self._brushes)

    @_locked
    def press(self, crop, *, at=(0, 0), pressure=0.48, gap_um=None, ms=350, peel=0):
        """Press the board face down against the canvas. Both can be wet.

        crop=(left,top,width,height) on the canvas and at=(left,top) on
        the board use whole drawing units. The patch on the board is
        mirrored left to right. Pressure seats the supports unless a
        spacer sets their nominal separation (gap_um). peel is the lift
        direction, clockwise degrees from +x in canvas coordinates.

        Return directional volumes in µL, contact area in mm², nominal
        separation in µm and displacement integrated over cell faces.
        Select the board to inspect, work or dry the resulting print.
        Reposition the same board for a second, fainter impression.
        """
        if self._format not in _PHYSICAL or self._other is None or self.current != "canvas":
            raise ValueError("press needs a canvas and board (v3 or later)")
        return self._press(self._other, crop, at, "x", pressure, gap_um, ms, peel)

    @_locked
    def fold(self, rect, *, at, axis="y", pressure=0.48, gap_um=None, ms=350, peel=0):
        """Touch two nonoverlapping regions of the selected surface.

        Coordinates and pressure controls as in press(). The target's
        upper left corner is at=(x,y). Reverse y for a reflection across
        a horizontal fold or x for a vertical one. Each face can both
        donate and receive wet paint, reported in to_target and to_source.
        """
        if self._format not in _PHYSICAL or axis not in ("x", "y"):
            raise ValueError("fold needs a surface (v3 or later) and an x or y axis")
        return self._press(self, rect, at, axis, pressure, gap_um, ms, peel)

    def _press(self, other, crop, at, axis, pressure, gap_um, ms, peel):
        s = self.scale
        box = _region(crop, self.width // s, self.height // s)
        target = _region((*at, *box[2:]), other.width // s, other.height // s)
        if other is self and abs(box[0] - target[0]) < box[2] and abs(box[1] - target[1]) < box[3]:
            raise ValueError("fold rectangles overlap")
        result = (ct.c_double * 6)()
        self._changed(
            self._api.bp_body_press(
                self._handle,
                other._handle,
                *(x * s for x in (*box, *target[:2])),
                axis == "y",
                number(pressure, "pressure", 0, 1),
                -1 if gap_um is None else number(gap_um, "separation", 0, 1e6),
                number(ms, "contact time", 0.01, 3600000),
                number(peel, "peel angle", -36000, 36000),
                result,
            )
        )
        contact = dict(at=target[:2], pressure=pressure, gap_um=gap_um, ms=ms, peel=peel)
        unit = self.pitch_um**2 / 1e9
        metrics = dict(
            contact_mm2=result[2] * self.pitch_um**2 / 1e6,
            gap_um=result[3],
            squeezed=result[4] * unit,
            drawn=result[5] * unit,
        )
        if other is self:
            self._actions.append(dict(op="fold", rect=box, axis=axis, **contact))
            return dict(to_target=result[0] * unit, to_source=result[1] * unit, **metrics)
        self._actions.append(dict(op="press", crop=box, **contact))
        return dict(to_board=result[0] * unit, to_canvas=result[1] * unit, **metrics)

    @property
    def revision(self):
        return len(self._actions)

    @_locked
    def brush(self, name, width, head="hog"):
        """Add a dry brush. The same name and seed grow the same tuft.

        The blade and spring heads share their rack geometry. Use skim
        or lay with the spring to roll a bowed edge over the relief.
        """
        if self._trying:
            raise RuntimeError("choose brushes before starting a trial")
        if not isinstance(name, str) or not name or name in self._brushes or head not in HEADS:
            raise ValueError("use a new brush name and a known head")
        if head == "spring" and self._format not in _PHYSICAL:
            raise ValueError("a spring blade requires v3 or later")
        size = number(width, "width", 0.1, 4096) * self.scale
        if size > 32768:
            raise ValueError("brush too wide")
        salt = int.from_bytes(hashlib.sha256(name.encode()).digest()[:4], "big")
        index = self._api.bp_body_brush(self._handle, size, HEADS.index(head), self.seed ^ salt)
        if index < 0:
            raise MemoryError
        self._brushes[name] = index
        self._setup["brushes"][name] = [width, head]

    def _brush(self, name):
        if name is None:
            return "flat" if "flat" in self._brushes else next(iter(self._brushes))
        if name not in self._brushes:
            raise ValueError(f"unknown brush {name}")
        return name

    def _changed(self, success, *, observed=False):
        # A final blade exposure is taken after release and settling.
        # Keep that exact global plate for subsequent camera moves.
        if not success or not observed or self._view_changed:
            self._release_view()
        # An allocation in the middle of a flow solve can leave a
        # partially changed surface. Keep its last good journal only.
        if not success:
            self.close()
            _check(success)

    def _peer(self, brush):
        if self._tile is None:
            return None
        if self._current == "board":
            self._offscreen.add(brush)
            return None
        other = self._tile._handle
        if brush in self._offscreen:
            _check(self._api.bp_body_import(self._handle, other, self._brushes[brush]))
            self._offscreen.remove(brush)
        return other

    def _fold_colors(self, colors, parts):
        if parts is None and len(colors) == 1 and isinstance(colors[0], dict):
            if self._historical:
                parts = pigments._fractions(colors[0])
                colors = pigments.TUBES
            else:
                v = volumes(colors[0])
                parts = (*v, max(0.0, 1 - sum(v)))
                colors = [{key: 1} for key in STUDIO_TUBES]
        if parts is None:
            parts = [1] * len(colors)
        if len(parts) != len(colors):
            raise ValueError("expected one volume per paint")
        weights = [number(x, "volume", 0, 1e30) for x in parts]
        total = sum(weights)
        if total <= 0:
            raise ValueError("expected positive total volume")
        return colors, (ct.c_float * len(weights))(*(x / total for x in weights))

    def _charge(self, brush, color, amount, body, yield_pa, medium, span, folds=None, parts=None):
        colors = deepcopy(list(color) if isinstance(color, (tuple, list)) else [color])
        count = number(len(colors), "colors", 1, 16, True)
        first, last = span
        lo = number(first, "first", 0, 1)
        hi = number(last, "last", lo + 0.0001, 1)
        strength = number(yield_pa, "yield stress", 0, 10000)
        tint = 1 - number(medium, "medium", 0, 1)
        if self._historical:
            # Save the actual recipes, even when the request was an RGB target.
            colors = [
                pigments.match(c, cover=0.42) if isinstance(c, str) and c.startswith("#") else c
                for c in colors
            ]
        record = dict(color=colors, amount=amount, body=body, yield_pa=yield_pa, medium=medium)
        turns = -1
        weights = None
        if folds is not None:
            turns = number(folds, "folds", 0, 16, True)
            parts = None if parts is None else list(parts)
            record.update(folds=turns, parts=parts)
            colors, weights = self._fold_colors(colors, parts)
            count = len(colors)
        elif parts is not None:
            raise ValueError("specify folds for a worked mixture")
        loads = (_paint(x, strength, tint, self._historical) for x in colors)
        stride = 2 + len(pigments.TUBES) if self._historical else 17
        data = (ct.c_float * (stride * count))(*(v for load in loads for v in load))
        args = (
            self._brushes[brush],
            data,
            count,
            number(amount, "amount", 0, 1),
            number(body, "body", 1, 2000),
            lo,
            hi,
            turns,
            weights,
        )
        peer = self._peer(brush)
        self._changed(self._api.bp_body_dip(self._handle, *args))
        if peer:
            _check(self._api.bp_body_dip(peer, *args))
        return record

    @_locked
    def dip(
        self,
        color,
        *,
        brush=None,
        amount=1.0,
        body=130.0,
        yield_pa=230.0,
        medium=0.0,
        span=(0.0, 1.0),
        folds=None,
        parts=None,
    ):
        """Charge a range of the tuft. body sets nominal fresh film depth in µm.

        folds=0..16 works a sheet of paint on the palette. The ordered
        filaments of the mixture are stored in the hairs. A single recipe
        is separated into its constituent tubes before folding. For a
        sequence, parts gives their relative volumes, equal by default.
        Omit folds for a homogeneous recipe or a side-by-side split dip.
        """
        brush = self._brush(brush)
        span = tuple(span)
        charge = self._charge(brush, color, amount, body, yield_pa, medium, span, folds, parts)
        self._actions.append(dict(op="dip", brush=brush, span=span, **charge))

    @_locked
    def wipe(self, brush=None, fraction=1):
        brush = self._brush(brush)
        fraction = number(fraction, "wipe", 0, 1)
        peer = self._peer(brush)
        self._changed(self._api.bp_body_wipe(self._handle, self._brushes[brush], fraction))
        if peer:
            _check(self._api.bp_body_wipe(peer, self._brushes[brush], fraction))
        self._actions.append(dict(op="wipe", brush=brush, fraction=fraction))

    @_locked
    def comb(self, brush=None):
        """Part paired hairs. Split the menisci onto the hairs without wiping off any paint."""
        brush = self._brush(brush)
        if self._format not in _PHYSICAL or self._setup["brushes"][brush][1] in ("blade", "spring"):
            raise ValueError("comb needs a bristle brush (v3 or later)")
        self._changed(self._api.bp_body_comb(self._handle, self._brushes[brush]))
        self._actions.append(dict(op="comb", brush=brush))

    @_locked
    def filaments(self, brush=None, *, tube=None):
        """Read the inventory across the tuft, optionally for just one tube paint."""
        keys = pigments.TUBES if self._historical else ("red", "yellow", "blue", "umber", "white")
        component = 0 if tube is None else tuple(keys).index(tube) + 2
        args = self._handle, self._brushes[self._brush(brush)], component
        count = self._api.bp_body_tines(*args, None)
        data = (ct.c_double * (count * 8))()
        self._api.bp_body_tines(*args, data)
        return tuple(
            Filament(int(data[j]), *data[j + 1 : j + 7], int(data[j + 7])) for j in range(0, len(data), 8)
        )

    def skim(self, start, end, *, brush, clearance_um=0, pressure=1, lean=0, ms=None, frames=0, observe=None):
        """Draw a blade upright, collecting wet paint on its edge. Return µL lifted.

        The edge is perpendicular to the motion, centred on start and end.
        Positive lean presses the right corner as you move. With head
        "blade" at full pressure and zero lean, the clean edge cuts down
        to clearance_um above the local solid support until its face fills.

        Head "spring" rides over high points across its width. Clearance
        adds to that gap. Pressure, lean and clearance_um may each be a
        number or a list of values at equal distances along the pull.
        Some oil can escape past the corners and stay on the panel.
        Only material actually taken onto the steel counts as lifted.

        With frames=N, call observe(1)..observe(N) between complete
        strips along the pull. The final view includes release. Observers
        may only read. If one fails, the stroke still completes first.
        """
        return self._edge("skim", start, end, brush, clearance_um, pressure, lean, ms, frames, observe)

    def lay(self, start, end, *, brush, pressure=1, lean=0, ms=None, frames=0, observe=None):
        """Turn the loaded face down and pull a bead out of it. Return µL laid.

        Shares a physical blade with skim, stroke, dip, wipe and the mixing
        board. The last paint gathered reaches the new surface first.
        With head "spring", the bead touches the ridges first. Use a
        light pressure to skip the hollows. Pressure and lean can vary
        along the stroke as in skim(). The same frame observers work here.
        """
        return self._edge("lay", start, end, brush, 0, pressure, lean, ms, frames, observe)

    @_locked
    def _edge(self, op, start, end, brush, clearance_um, pressure, lean, ms, frames, observe):
        brush = self._brush(brush)
        if self._format not in _PHYSICAL or self._setup["brushes"][brush][1] not in ("blade", "spring"):
            raise ValueError(f"{op} needs a blade (v3 or later)")
        start, end = [
            (number(x, "x", -50000, 50000), number(y, "y", -50000, 50000)) for x, y in (start, end)
        ]
        length = number(dist(start, end) * self.scale, "edge travel", 1e-6, 1_000_000)
        ms = max(15.0, length * self.pitch_um / 40) if ms is None else number(ms, "ms", 1e-6, 3600000)
        record = dict(op=op, start=start, end=end, brush=brush, pressure=pressure, lean=lean, ms=ms)
        if op == "skim":
            record.update(clearance_um=clearance_um)
        number(frames, "frames", 0, 4096, True)
        if (frames and not callable(observe)) or (not frames and observe is not None):
            raise ValueError("provide positive frames and a callable observer together")
        errors = []

        def progress(index):
            if errors:
                return
            self._observing = True
            try:
                self._view_changed = True
                observe(index)
            except BaseException as exc:
                errors.append(exc)
            finally:
                self._observing = False

        if self._setup["brushes"][brush][1] == "spring":
            apply = self._api.bp_body_roll
            controls = (
                *_knife_control(pressure, "pressure", 0, 1),
                *_knife_control(lean, "lean", -1, 1),
                *_knife_control(clearance_um, "clearance", 0, 1e6),
            )
            record = deepcopy(record)
        else:
            apply = self._api.bp_body_edge_observe
            controls = (
                number(clearance_um, "clearance", 0, 1e6),
                number(pressure, "pressure", 0, 1),
                number(lean, "lean", -1, 1),
            )
        volume = ct.c_double()
        self._changed(
            apply(
                self._handle,
                self._brushes[brush],
                op == "skim",
                *(x * self.scale for x in (*start, *end)),
                *controls,
                ms,
                self.steps,
                frames,
                _Observer(progress) if frames else _Observer(),
                ct.byref(volume),
            ),
            observed=bool(frames and not errors),
        )
        self._actions.append(record)
        if errors:
            raise errors[0]
        return volume.value * self.pitch_um**2 / 1e9

    @_locked
    def stroke(
        self,
        *points,
        brush=None,
        color=None,
        amount=None,
        body=130.0,
        yield_pa=230.0,
        medium=0.0,
        pressure=(0.17, 0.7, 0.58, 0.06),
        turn=0.0,
        lean=0.0,
        ms=None,
        feed=1.0,
        shear=1.0,
        angle=None,
        scoop=0.0,
        folds=None,
        parts=None,
        tack=0.0,
        timing=None,
    ):
        """Smooth through at least two waypoints. pressure, turn and lean
        may vary along the gesture. feed scales delivery from the tuft,
        shear controls reworking the wet layers. angle gives absolute
        ferrule degrees independent of the path. A sequence takes the
        short turn between angles. timing gives elapsed fractions from
        zero to one at equally spaced distances along the stroke.
        For palette pickup set feed=0, scoop=1 and use firm pressure.
        """
        brush = self._brush(brush)
        if not 2 <= len(points) <= MAX_PATH_POSES:
            raise ValueError("expected between two and 8192 positions")
        positions = [(number(x, "x", -50000, 50000), number(y, "y", -50000, 50000)) for x, y in points]
        length = sum(dist(a, b) for a, b in zip(positions, positions[1:]))
        if length * self.scale > 1_000_000:
            raise ValueError("gesture is too long")
        if ms is None:
            ms = max(15.0, length * self.pitch_um * self.scale / 80)
        ms = number(ms, "ms", 1e-6, 3600000)
        poses = _gesture(positions, ms, pressure, turn, lean, angle, timing)
        if self._format != _LEGACY:
            poses = _canonical_poses(poses)
        for row in poses:
            for i in (1, 2):
                row[i] = number(row[i], "position", -50000, 50000) * self.scale
        data = (_Pose * len(poses))(*(_Pose(*row) for row in poses))
        feed = number(feed, "feed", 0, 3)
        shear = number(shear, "shear", 0, 5)
        scoop = number(scoop, "scoop", 0, 1)
        tack = number(tack, "separation", 0, 2)
        record = dict(
            op="stroke",
            points=positions,
            brush=brush,
            pressure=deepcopy(pressure),
            turn=deepcopy(turn),
            lean=deepcopy(lean),
            ms=ms,
            angle=deepcopy(angle),
            feed=feed,
            shear=shear,
            scoop=scoop,
        )
        if timing is not None:
            record.update(timing=deepcopy(timing))
        if tack:
            record.update(tack=tack)
        if color is not None:
            record.update(
                self._charge(
                    brush,
                    color,
                    1 if amount is None else amount,
                    body,
                    yield_pa,
                    medium,
                    (0, 1),
                    folds,
                    parts,
                )
            )
        elif amount is not None or folds is not None or parts is not None:
            raise ValueError("amount, folds and parts require paint")
        self._changed(
            self._api.bp_body_stroke(
                self._handle,
                self._brushes[brush],
                data,
                len(poses),
                feed,
                shear,
                self.steps,
                scoop,
                tack,
                self._peer(brush),
            )
        )
        self._actions.append(record)

    @_locked
    def flick(
        self,
        x,
        y,
        *,
        brush=None,
        height_mm=20.0,
        speed_m_s=5.0,
        pulse_ms=0.45,
        bearing=0.0,
        tilt=0.0,
        spread=8.0,
    ):
        """Snap a loaded brush above a horizontal panel. Return airborne drop count.

        (x, y) is the position directly under the tuft. bearing is clockwise
        from +x, tilt is off the normal towards that bearing, and spread
        controls the angular dispersion in degrees. Speed is the change in
        brush velocity during the pulse. Use dip() first or lift wet paint.
        Drops leaving the support appear as missed volume in stats().
        """
        brush = self._brush(brush)
        if self._setup["brushes"][brush][1] in ("blade", "spring"):
            raise ValueError("flick requires bristles")
        x = number(x, "x", -50000, 50000)
        y = number(y, "y", -50000, 50000)
        args = dict(
            height_mm=number(height_mm, "height", 0.5, 500),
            speed_m_s=number(speed_m_s, "speed", 0, 24),
            pulse_ms=number(pulse_ms, "pulse duration", 0.02, 16),
            bearing=number(bearing, "bearing", -36000, 36000),
            tilt=number(tilt, "tilt", 0, 80),
            spread=number(spread, "spread", 0, 40),
        )
        count = ct.c_int()
        self._changed(
            self._api.bp_body_flick(
                self._handle,
                self._brushes[brush],
                x * self.scale,
                y * self.scale,
                *args.values(),
                self.steps,
                self._peer(brush),
                ct.byref(count),
            )
        )
        self._actions.append(dict(op="flick", brush=brush, x=x, y=y, **args))
        return count.value

    @_locked
    def settle(self, seconds=0.3, steps=12):
        """Let the whole wet film respond to capillary pressure for a time."""
        self._changed(
            self._api.bp_body_settle(
                self._handle, number(seconds, "seconds", 0, 3600), number(steps, "flow steps", 1, 4096, True)
            )
        )
        if self._tile is not None and self._current == "canvas":
            self._tile.settle(seconds, steps)
        self._actions.append(dict(op="settle", seconds=seconds, steps=steps))

    @_locked
    def dry(self):
        """Fix the present relief and its spectrum. Brush paint stays mobile."""
        if self._trying:
            raise RuntimeError("cannot dry during a wet trial")
        self._changed(self._api.bp_body_dry(self._handle))
        if self._tile is not None and self._current == "canvas":
            self._tile.dry()
        self._actions.append(dict(op="dry"))

    @_locked
    def stats(self):
        """Volume ledger in µL. Pickup and displacement count repeated moves."""
        data = (ct.c_double * (8 + len(self._brushes)))()
        self._api.bp_body_stats(self._handle, data)
        factor = self.pitch_um**2 / 1e9
        keys = ("supplied", "wiped", "held", "wet", "dry", "picked_up", "displaced", "missed")
        surfaces = {}
        if self._other is not None:
            idle = (ct.c_double * 8)()
            self._api.bp_body_stats(self._other._handle, idle)
            other = "board" if self._current == "canvas" else "canvas"
            for name, values in ((self._current, data), (other, idle)):
                surfaces[name] = {"wet": values[3] * factor, "dry": values[4] * factor}
            for index, amount in enumerate(idle):
                data[index] += amount
        stats = {key: data[i] * factor for i, key in enumerate(keys)}
        if surfaces:
            stats["surfaces"] = surfaces
        stats["balance_error"] = (data[0] - sum(data[1:5]) - data[7]) * factor
        stats["brushes"] = {name: data[8 + i] * factor for name, i in self._brushes.items()}
        return stats

    @_locked
    def storage(self):
        """Native page counts and payload sizes on the selected surface.

        Byte counts exclude allocator overhead, directories, optics cached
        by pixels(), Python objects and rollback logs. Shared bytes are
        included in the corresponding material totals. scratch_bytes
        reports disk reservations including those shared with live forks
        of this stack, separately from the logical layer_bytes payload.
        """
        keys = (
            "page_cells", "wet_pages", "shared_wet_pages", "wet_bytes",
            "layer_pages", "shared_layer_pages", "layer_bytes",
            "fixed_pages", "shared_fixed_pages", "fixed_bytes", "linen_bytes",
            "shared_bytes", "workspace_bytes", "tool_bytes",
        )
        data = (ct.c_uint64 * len(keys))()
        self._api.bp_body_storage(self._handle, data)
        return dict(zip(keys, data, strict=True), scratch_bytes=self._api.bp_body_scratch(self._handle))

    @_locked
    def dirty_rect(self):
        """Bounds (x,y,w,h) touched by the last surface gesture, or None.

        Units are material cells. Covers geometry, pigment and roughness
        before optical spread. Age and shadow changes can extend beyond it.
        """
        rect = (ct.c_int * 4)()
        if self._api.bp_body_dirty(self._handle, rect):
            return tuple(rect)

    @_locked
    def surface(self, name="free_surface_um", *, crop=None):
        """One float32 plane, optionally cropped to (x,y,w,h) in material cells.
        Tube planes sum all wet layers.
        """
        keys = (
            "ground_um",
            "free_surface_um",
            "wet_um",
            "dry_um",
            "top_um",
            "colorant_um",
            "yield_integral",
        ) + (pigments.TUBES if self._historical else ("red", "yellow", "blue", "umber", "white"))
        index = -1 if name == "yield_pa" else -2 if name == "structure" else keys.index(name)
        box = _region(crop, self.width, self.height)
        plane = array("f", [0]) * (box[2] * box[3])
        self._api.bp_body_plane(self._handle, index, (ct.c_float * len(plane)).from_buffer(plane), *box)
        return plane

    def _indices(self, points):
        number(len(points), "samples", 1, 1000000, True)

        def cell(q, n):
            return min(n - 1, int(number(q, "position", 0, n / self.scale) * self.scale))

        return (ct.c_int * len(points))(
            *(cell(y, self.height) * self.width + cell(x, self.width) for x, y in points)
        )

    @_locked
    def probe(self, *points):
        """Sample selected (x,y) in drawing units without freezing a plate.
        Evaluate the actual stack at each cell before lateral scattering.
        """
        indices = self._indices(points)
        samples = (ct.c_float * (10 * len(indices)))()
        self._api.bp_body_probe(self._handle, indices, len(indices), samples)
        return tuple(Sample(*samples[i : i + 10]) for i in range(0, len(samples), 10))

    @_locked
    def match(self, target, *points, body=100.0, medium=0.0, tubes=pigments.TUBES, cover=0.0):
        """Find a REVIGO glaze for target #rrggbb over the current paint.
        Use the mean internal spectrum at the given (x,y) in drawing units
        as backing. Predict a uniform coat without wet pickup or relief.
        """
        if not self._historical:
            raise ValueError("requires the revigo palette")
        indices = self._indices(points)
        color = (ct.c_float * 3)(*_rgb(target))
        depth = number(body, "body", 1, 2000) * (1 - number(medium, "medium", 0, 0.9999))
        output = (ct.c_float * len(pigments.TUBES))()
        self._api.bp_body_match(
            self._handle,
            indices,
            len(indices),
            color,
            depth,
            number(cover, "cover", 0, 1),
            pigments._allowed(tubes),
            output,
        )
        return dict(pigments._recipe(output))

    @_locked
    def field(self, crop=None, *, lateral=0):
        """Stream five float32 values per cell in row-major order.

        Linear RGB reflectance, GGX alpha and free surface in µm, before
        lighting. crop uses material cells. Lateral scatter is off by default
        so dirty_rect() bounds the area requiring a new optical solve.
        """
        box = _region(crop, self.width, self.height)
        data = array("f", [0]) * (box[2] * box[3] * 5)
        out = (ct.c_float * len(data)).from_buffer(data)
        coupling = number(lateral, "lateral coupling", 0, 2)
        _check(self._api.bp_body_field(self._handle, coupling, *box, out))
        return data

    @_locked
    def plate(self, crop=None, *, spectral=False, lateral=None):
        """Freeze a relief. spectral=True retains 31 reflectances per cell."""
        spectral = bool(spectral)
        coupling = self._setup["lateral"] if lateral is None else number(lateral, "lateral coupling", 0, 2)
        box = _region(crop, self.width, self.height)
        handle = self._api.bp_body_plate(self._handle, spectral, coupling, *box)
        return Plate._adopt(self._api, handle, box[2], box[3], self.pitch_um, spectral, coupling > 0)

    def render(self, path, **kwargs):
        with self.plate(
            spectral=kwargs.get("illuminant") is not None or kwargs.get("lights") is not None
        ) as plate:
            plate.render(path, **kwargs)

    def _release_view(self):
        if self._view is not None:
            self._view.close()
            self._view = None

    @_locked
    def pixels(self, *, lateral=None, **lighting):
        """Observe a continuous crop in material cells under global lighting.

        Reuse one whole-panel Plate while the surface is unchanged. A
        shadow cast from beyond the crop still participates. Arguments and
        result match Plate.pixels(). During observation of a moving edge,
        lateral=0 refreshes just the affected reflectance and sky samples
        and retains whole-panel geometry for all shadow and camera rays.
        """
        spectral = lighting.get("illuminant") is not None or lighting.get("lights") is not None
        coupling = self._setup["lateral"] if lateral is None else number(lateral, "lateral coupling", 0, 2)
        if (self._view is None or (spectral and not self._view.spectral)
                or coupling != self._view_lateral or (self._view_changed and coupling)):
            self._release_view()
            self._view = self.plate(spectral=spectral, lateral=coupling)
            self._view_lateral = coupling
        elif self._view_changed:
            _check(self._api.bp_body_refresh(self._handle, self._view._handle))
        self._view_changed = False
        return self._view.pixels(**lighting)

    @_locked
    def window(self, crop):
        """A live view at (left, top, width, height) in drawing units.

        Gestures use coordinates relative to this origin. The crop clips
        the observation only. Brush travel, pickup, flow and relighting
        continue on the same panel in either direction across its edges.
        """
        x, y, w, h = crop
        nx, ny = self.width / self.scale, self.height / self.scale
        number(w, "width", 0.001 / self.scale, nx)
        number(h, "height", 0.001 / self.scale, ny)
        number(x, "left", 0, nx - w)
        number(y, "top", 0, ny - h)
        return _Window(self, x, y, w, h)

    @contextmanager
    def trial(self):
        """Try strokes on the live wet surface. Always restore on exit.

        Read colors, compare relief or freeze a plate inside the block.
        The undo log grows with touched pages and brushes. Reversible
        operations include skim, lay, dip, stroke, wipe and settle on one surface.
        """
        with self._lock:
            if not self._handle:
                raise RuntimeError("closed panel")
            if self._observing:
                raise RuntimeError("cannot start a trial during observation")
            if self._trying:
                raise RuntimeError("a trial is already active")
            start = self.revision
            self._api.bp_body_trial(self._handle)
            if self._other is not None:
                self._api.bp_body_trial(self._other._handle)
            self._trying = True
            try:
                yield self
            finally:
                if self._handle:
                    self._release_view()
                    self._api.bp_body_restore(self._handle)
                    if self._other is not None:
                        self._api.bp_body_restore(self._other._handle)
                self._trying = False
                del self._actions[start:]

    @_locked
    def fork(self):
        """Independent wet study, retaining the brush contents and undo history."""
        if self._trying:
            raise RuntimeError("fork outside the trial")
        copy = object.__new__(type(self))
        api = self._api
        copy._format = self._format
        for key in ("_scale", "_seed", "_steps", "_current", "_historical", "_setup", "_actions", "_brushes"):
            setattr(copy, key, deepcopy(getattr(self, key)))

        def duplicate(src, dst):
            handle = api.bp_body_copy(src._handle)
            dst._attach(api, handle, api.bp_body_delete, src.width, src.height, src.pitch_um)

        duplicate(self, copy)
        if self._other is not None:
            copy._other = _Resource()
            duplicate(self._other, copy._other)
        return copy

    def journal(self):
        """Editable copy. Revision n ends after the first n actions."""
        with self._lock:
            return deepcopy(dict(format=self._format, setup=self._setup, actions=self._actions))

    def save(self, path):
        """Atomically write a replayable stroke journal, including resolved mixtures."""
        data = json.dumps(self.journal(), ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        atomic_write(Path(path), data.encode("utf-8"))

    def _stream(self, archive, reading, tilt=True):
        panels = [(self.current, self)]
        if self._other is not None:
            panels.append(("canvas" if self.current == "board" else "board", self._other))
        for name, panel in panels:
            with archive.open(name + ".oil", "r" if reading else "w", force_zip64=not reading) as f:
                key = "tooth" if name == "canvas" else "board_tooth"
                linen = self._setup.get(key, 0) > 0
                self._exchange(panel, f, reading, linen, tilt)

    def _exchange(self, panel, file, reading, linen, tilt):
        errors = []

        @_Transfer
        def transfer(address, length):
            # The native buffer is borrowed only for this call.
            try:
                view = memoryview((ct.c_ubyte * length).from_address(address)).cast("B")
                return file.readinto(view) if reading else file.write(view)
            except BaseException as exc:
                errors.append(exc)
                return -1

        result = self._api.bp_body_checkpoint(panel._handle, reading, linen, tilt, transfer)
        if errors:
            raise errors[0]
        _check(result)
        if result < 0 or (reading and file.read(1)):
            raise ValueError("invalid wet material in checkpoint")

    @_locked
    def checkpoint(self, path, *, compress=True):
        """Atomically save all working material and tools for a fast restart.

        A solver-specific cache. The ZIP also contains journal.json for portable
        replay and editing. Only the material and history are persisted.
        For temporary saves on spacious disks, compress=False skips DEFLATE.
        """
        if self._format not in _PHYSICAL or self._trying or self._tile is not None:
            raise ValueError("checkpoint a panel (v3 or later) outside a trial")
        journal = json.dumps(self.journal(), separators=(",", ":"), allow_nan=False).encode("utf-8")
        manifest = dict(
            format=_CHECKPOINT, solver=Path(self._api._name).name, order=sys.byteorder,
            current=self.current, journal_sha256=hashlib.sha256(journal).hexdigest(),
        )
        with (
            atomic_output(path) as file,
            ZipFile(file, "w", compression=ZIP_DEFLATED if compress else ZIP_STORED,
                    compresslevel=1 if compress else None) as archive,
        ):
            archive.writestr("cache.json", json.dumps(manifest))
            archive.writestr("journal.json", journal)
            self._stream(archive, False)

    @classmethod
    def restore(cls, path):
        """Open a wet checkpoint for more painting, without replay."""
        try:
            with ZipFile(path) as archive:
                if archive.getinfo("cache.json").file_size > 4096:
                    raise ValueError("invalid cache header")
                header = json.loads(archive.read("cache.json"))
                if not isinstance(header, dict) or header.get("format") not in (
                    _CHECKPOINT,
                    "bristle-wet-checkpoint-v1",
                ):
                    raise ValueError("expected a Bristle wet checkpoint")
                data = archive.read("journal.json")
                if hashlib.sha256(data).hexdigest() != header.get("journal_sha256"):
                    raise ValueError("checkpoint journal mismatch")
                journal = json.loads(data)
                if (
                    not isinstance(journal, dict) or journal.get("format") not in _PHYSICAL
                    or not isinstance(journal.get("setup"), dict)
                    or not isinstance(journal.get("actions"), list)
                ):
                    raise ValueError("invalid checkpoint journal")
                setup = journal["setup"]
                tooth = number(setup["tooth"], "tooth", 0, 5)
                # The immutable linen is included. Skip its procedural growth.
                p = cls(**dict(setup, tooth=0), _format=journal["format"])
                try:
                    # Retain the exact build ID for provenance. Compatible
                    # builds have the same checkpoint schema, native mode,
                    # word order and architecture, independent of new tools.
                    solver = Path(p._api._name).name.rsplit("-", 1)[0]
                    if (
                        not isinstance(header.get("solver"), str)
                        or header["solver"].rsplit("-", 1)[0] != solver
                        or header.get("order") != sys.byteorder
                    ):
                        raise ValueError("different solver, replay the embedded journal.json instead")
                    p._setup["tooth"] = tooth
                    p.select(header["current"])
                    p._stream(archive, True, tilt=header["format"] == _CHECKPOINT)
                    p._actions = journal["actions"]
                    return p
                except BaseException:
                    p.close()
                    raise
        except (BadZipFile, KeyError, EOFError) as exc:
            raise ValueError("invalid wet checkpoint") from exc

    @classmethod
    def load(cls, path, *, at=None, scale=None, observe=None):
        return cls.replay(json.loads(Path(path).read_bytes()), at=at, scale=scale, observe=observe)

    @classmethod
    def replay(cls, journal, *, at=None, scale=None, observe=None):
        """Re-simulate to an action boundary. Changing scale refines the
        simulation grid while preserving the physical drawing dimensions.
        V1 journals retain per-leg stepping. V2 paintings compact
        time-linear poses. Both use the original grid-dependent tufts.
        V3 fixes hair spacing and wrist integration in physical units.
        V4 integrates motion over each contact and film resistance over
        the progressive removal of oil under individual hairs.
        If supplied, observe(completed) runs after each complete action,
        starting at 1. Raising an exception cancels replay and closes
        the unfinished panel.
        """
        if observe is not None and not callable(observe):
            raise TypeError("observe must be callable")
        return cls._replay(journal, at, scale, observe=observe)

    @_locked
    def resume(self, journal):
        """Apply a saved journal's continuation on a matching live checkpoint.

        Requires the same setup, scale and entire history through this
        revision. Use on a fork to keep the checkpoint itself reusable.
        """
        if self._trying:
            raise RuntimeError("resume outside the trial")
        if not isinstance(journal, dict) or not isinstance(journal.get("actions"), list):
            raise ValueError("expected a Bristle Impasto journal")
        # Tuples become arrays during persistence. Normalize the live side.
        prior = dict(format=self._format, setup=self._setup, actions=self._actions)
        prefix = dict(journal, actions=journal["actions"][: self.revision])
        if json.loads(json.dumps(prior)) != json.loads(json.dumps(prefix)):
            raise ValueError("checkpoint and journal do not share a prefix")
        self._play(journal["actions"][self.revision :])

    def detail(self, crop, *, scale, **options):
        """Repaint a window in drawing units, leaving this panel unchanged."""
        return type(self).refine(self.journal(), crop, scale=scale, **options)

    @classmethod
    def refine(
        cls, journal, crop, *, scale, at=None, pilot_scale=None, halo_um=1000.0, spectral=True, lateral=None
    ):
        """Re-simulate a detail at scale samples per drawing unit.

        crop is (left,top,width,height) in whole drawing units on the canvas.
        V3 replays a single panel at the requested pitch. Both the board
        and the canvas must fit. For an existing wet panel use window()
        to inspect and paint without replay. Only legacy archives use
        pilot_scale and halo_um for approximate one-way boundaries.
        """
        options = (crop, number(scale, "scale", 1, 128, True), number(halo_um, "halo", 0, 1e6))
        if isinstance(journal, dict) and journal.get("format") in _PHYSICAL:
            pilot_scale = scale
        with cls._replay(journal, at, pilot_scale, options) as p:
            target = p._tile or p
            if target.current != "canvas":
                target.select("canvas")
            return target.plate(p._box, spectral=spectral, lateral=lateral)

    def _nest(self, crop, scale, halo_um):
        w, h = self._setup["width"], self._setup["height"]
        x, y, n, m = _region(crop, w, h)
        if scale < self.scale:
            raise ValueError("detail scale must be at least the pilot scale")
        if scale == self.scale:
            self._box = (x * scale, y * scale, n * scale, m * scale)
            return
        margin = ceil(halo_um / self._setup["pitch_um"])
        a, b = max(0, x - margin), max(0, y - margin)
        u, v = min(w, x + n + margin) - a, min(h, y + m + margin) - b
        self._box = ((x - a) * scale, (y - b) * scale, n * scale, m * scale)
        self._tile = type(self)(
            **dict(self._setup, width=u, height=v, scale=scale, board=None, tooth=0), _format=self._format
        )
        self._offscreen = set()
        self._api.bp_body_location(self._tile._handle, a * scale, b * scale, w * scale, self._setup["tooth"])

    @classmethod
    def _replay(cls, journal, at, scale, window=None, *, observe=None):
        if not isinstance(journal, dict) or journal.get("format") not in (_LEGACY, _V2, *_PHYSICAL):
            raise ValueError("expected a Bristle Impasto journal")
        setup = journal.get("setup")
        actions = journal.get("actions")
        if not isinstance(setup, dict) or not isinstance(actions, list):
            raise ValueError("invalid setup or actions")
        if scale is not None:
            setup = dict(setup, scale=scale)
        last = len(actions) if at is None else number(at, "revision", 0, len(actions), True)
        p = cls(**setup, _format=journal["format"])
        try:
            if window is not None:
                p._nest(*window)
            p._play(actions[:last], observe=observe)
            return p
        except BaseException:
            p.close()
            raise

    def _play(self, actions, *, observe=None):
        commands = {
            "stroke": self.stroke,
            "skim": self.skim,
            "lay": self.lay,
            "flick": self.flick,
            "dip": self.dip,
            "wipe": self.wipe,
            "comb": self.comb,
            "dry": self.dry,
            "settle": self.settle,
            "select": self.select,
            "press": self.press,
            "fold": self.fold,
        }
        for completed, action in enumerate(actions, 1):
            if not isinstance(action, dict) or action.get("op") not in commands:
                raise ValueError("unknown paint action")
            fields = action.copy()
            op = fields.pop("op")
            positions = fields.pop("points") if op == "stroke" else ()
            commands[op](*positions, **fields)
            if observe is not None:
                observe(completed)


class _Window:
    """A borrowed view. Material reads cover all intersected cells."""

    def __init__(self, panel, x, y, w, h):
        self._p = panel
        self._surface = panel.current
        self._x, self._y = x, y
        s = panel.scale
        self._crop = x * s, y * s, w * s, h * s
        left, top = int(x * s), int(y * s)
        right = min(panel.width, ceil((x + w) * s))
        bottom = min(panel.height, ceil((y + h) * s))
        self._cells = left, top, right - left, bottom - top

    @property
    def cells(self):
        """The covered material cells, (left, top, width, height)."""
        return self._cells

    def _call(self, operation, *args, **kwargs):
        with self._p._lock:
            if self._p.current != self._surface:
                raise RuntimeError(f"select {self._surface} before using this window")
            return operation(*args, **kwargs)

    def _at(self, point):
        x, y = point
        return x + self._x, y + self._y

    def pixels(self, **lighting):
        return self._call(self._p.pixels, crop=self._crop, **lighting)

    def field(self, *, lateral=0):
        return self._call(self._p.field, self._cells, lateral=lateral)

    def surface(self, name="free_surface_um"):
        return self._call(self._p.surface, name, crop=self._cells)

    def probe(self, *points):
        return self._call(self._p.probe, *map(self._at, points))

    def stroke(self, *points, **gesture):
        return self._call(self._p.stroke, *map(self._at, points), **gesture)

    def flick(self, x, y, **gesture):
        return self._call(self._p.flick, *self._at((x, y)), **gesture)

    def skim(self, start, end, **gesture):
        return self._call(self._p.skim, self._at(start), self._at(end), **gesture)

    def lay(self, start, end, **gesture):
        return self._call(self._p.lay, self._at(start), self._at(end), **gesture)
