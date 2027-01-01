"""Capture and relight an actual oil surface under a finite source."""

from __future__ import annotations

from array import array
import ctypes as ct
from dataclasses import dataclass
import json
import math
from pathlib import Path
import sys
import zipfile
from zipfile import ZipFile, ZIP_DEFLATED

from ._impasto import _Resource, _locked, _readonly, _check, _Light, _Emitter, _Room, _dimensions, _native
from .engine import atomic_output, atomic_write, number, png
from .oil_mixture import optical_rows


def _lamp(illuminant):
    """Integrate filtered D65 against the calibrated 2° observer at equal Y."""
    if illuminant is None:
        return None
    if isinstance(illuminant, (int, float)):
        # Relative Planckian shift from 6504 K. This is a filter on D65,
        # not a metrological source spectrum.
        t = number(illuminant, "kelvin", 1200, 30000)
        illuminant = [
            math.expm1(1.4387769e7 / (w * 6504)) / math.expm1(1.4387769e7 / (w * t))
            for w in range(400, 701, 10)
        ]
    if len(illuminant) != 31:
        raise ValueError("expected 31 relative irradiances from 400 to 700 nm")
    data = optical_rows()
    weights = []
    for i, signal in enumerate(illuminant):
        f = number(signal, "relative irradiance", 0, 1e12)
        weights.extend(v * f for v in data[13 * i + 10 : 13 * i + 13])
    y = sum(w * v for w, v in zip(weights, [0.2126, 0.7152, 0.0722] * 31, strict=True))
    if y <= 1e-20:
        raise ValueError("light has zero luminance")
    return (ct.c_float * 93)(*(v / y for v in weights))


@dataclass(frozen=True)
class AreaLight:
    """A physical rectangular emitter facing a point on the panel.

    All lengths, including aim_mm from the upper left of the painting,
    are in mm. By default the lamp faces the panel center. Width runs
    along the azimuth tangent at zero roll. The optional panes grid
    leaves dark bars between its equal openings. power is irradiance
    relative to a unit lamp on the flat target, before daylight fill.
    """

    azimuth: float = 225
    elevation: float = 45
    distance_mm: float = 650
    width_mm: float = 340
    height_mm: float = 460
    roll: float = 0
    aim_mm: tuple[float, float] | None = None
    power: float = 1
    illuminant: float | tuple[float, ...] | None = None
    panes: tuple[int, int] = (1, 1)
    bar_mm: float = 0

    def _native(self, plate):
        if self.illuminant is not None and not plate.spectral:
            raise ValueError("wavelength-dependent lighting requires plate(spectral=True)")
        if self.aim_mm is None:
            x, y = (a * plate.pitch_um / 2000 for a in (plate.width, plate.height))
        else:
            x, y = self.aim_mm
        w = number(self.width_mm, "window width", 0.01, 100000)
        h = number(self.height_mm, "window height", 0.01, 100000)
        cols, rows = self.panes
        number(cols, "columns", 1, 64, True)
        number(rows, "rows", 1, 64, True)
        bar = number(self.bar_mm, "bar", 0, 100000)
        if bar * (cols - 1) > 0.99 * w or bar * (rows - 1) > 0.99 * h:
            raise ValueError("window bars cover the light")
        return _Emitter(
            number(self.azimuth, "azimuth", -3600, 3600),
            number(self.elevation, "elevation", 1, 90),
            number(self.distance_mm, "distance", 0.01, 100000),
            w,
            h,
            number(self.roll, "roll", -3600, 3600),
            number(x, "target x", -100000, 100000),
            number(y, "target y", -100000, 100000),
            number(self.power, "power", 0, 1024),
            bar,
            cols,
            rows,
            _lamp(self.illuminant),
        )


_PLANES = ("elevation", "alpha", "red", "green", "blue")
_PATHS = ("red_length_um", "green_length_um", "blue_length_um")
_FORMAT = "bristle-plate-v2"


class Plate(_Resource):
    """An immutable relief for repeated observations under moving light."""

    _spectral: bool
    _scattering: bool
    spectral = _readonly("spectral")
    scattering = _readonly("scattering")

    def __init__(self):
        raise TypeError("obtain a Plate from an oil panel or Plate.load")

    @classmethod
    def _adopt(cls, api, handle, w, h, pitch, spectral=False, scattering=False):
        plate = object.__new__(cls)
        plate._attach(api, handle, api.bp_plate_delete, w, h, pitch)
        plate._spectral = spectral
        plate._scattering = scattering
        return plate

    @classmethod
    def _legacy(cls, engine, crop):
        ground = engine.config["canvas"].get("ground_map")
        if not ground:
            raise ValueError("this journal has no physical height calibration")
        pitch = ground["mm_per_unit"] * 1000 / engine.pixels_per_unit
        w, h, rgb = engine.pixels(crop, albedo=True)
        _dimensions(w, h)
        fields = [
            (ct.c_float * (w * h)).from_buffer(engine.surface(key, crop))
            for key in ("free_surface_um", "glaze_um", "roughness")
        ]
        api = _native()
        return cls._adopt(api, api.bp_plate_legacy(w, h, pitch, rgb, *fields), w, h, pitch)

    @_locked
    def pixels(
        self,
        *,
        crop=None,
        size=None,
        azimuth=225.0,
        elevation=50.0,
        radius=16.0,
        fill=0.45,
        gloss=0.6,
        tilt=0.0,
        bearing=90.0,
        samples=9,
        aa=1,
        exposure=0.0,
        focus_um=None,
        illuminant=None,
        lights=None,
        bounces=1,
        camera_mm=None,
        aperture_mm=0.0,
        seed=0,
        subsurface=1.0,
    ):
        """Return (width, height, sRGB bytes). crop is (x,y,width,height)
        in material cells. Angles are degrees clockwise from right in the
        image. tilt is measured from the normal. The crop center stays in
        focus unless an elevation in micrometres is supplied.

        samples=0 gives diffuse color only. For a spectral plate, set
        illuminant to 31 multipliers on D65 (400–700 nm at 10 nm) or an
        approximate color temperature in K. Fill remains neutral daylight.

        Pass a sequence of AreaLights to trace a studio exposure. Their
        positions and spectra replace azimuth, elevation, radius and
        illuminant. bounces counts secondary surface reflections.
        camera_mm is the lens-to-focus distance, aperture_mm the entrance
        pupil diameter. Omit camera_mm for orthographic projection.
        subsurface scales the scattering lengths under studio lights
        when the plate retains them. Set it to zero for local lighting.
        """
        if illuminant is not None and not self.spectral:
            raise ValueError("wavelength-dependent lighting requires plate(spectral=True)")
        x, y, w, h = (0, 0, self.width, self.height) if crop is None else crop
        number(w, "width", 0.001, self.width)
        number(h, "height", 0.001, self.height)
        number(x, "left", 0, self.width - w)
        number(y, "top", 0, self.height - h)
        nx, ny = _dimensions(*(size if size is not None else (max(1, round(w)), max(1, round(h)))))
        focus = math.nan if focus_um is None else number(focus_um, "focus_um", -1e5, 1e5)
        light = _Light(
            number(azimuth, "azimuth", -3600, 3600),
            number(elevation, "elevation", 1, 90),
            number(radius, "radius", 0, 65),
            number(fill, "fill", 0, 1),
            number(gloss, "gloss", 0, 5),
            x + w / 2,
            y + h / 2,
            w,
            h,
            number(tilt, "tilt", 0, 80),
            number(bearing, "bearing", -3600, 3600),
            2 ** number(exposure, "exposure", -10, 10),
            focus,
            number(samples, "samples", 0, 512, True),
            number(aa, "aa", 1, 8, True),
            _lamp(illuminant),
        )
        room = None
        if lights is not None:
            if samples == 0 or illuminant is not None:
                raise ValueError("lights require samples > 0 and per-light illuminants")
            lights = tuple(lights)
            number(len(lights), "lights", 0, 8, True)
            if not all(isinstance(l, AreaLight) for l in lights):
                raise ValueError("expected AreaLight emitters")
            emitters = (_Emitter * len(lights))(*(l._native(self) for l in lights))
            camera = 0.0 if camera_mm is None else number(camera_mm, "camera", 0.01, 100000)
            room = _Room(
                emitters,
                len(lights),
                number(bounces, "bounces", 0, 4, True),
                camera,
                number(aperture_mm, "aperture", 0, camera),
                number(subsurface, "subsurface", 0, 5),
                number(seed, "seed", 0, 2**32 - 1, True),
            )
        elif camera_mm is not None or aperture_mm or bounces != 1 or seed or subsurface != 1:
            raise ValueError("set lights for a studio exposure")
        result = (ct.c_uint8 * (3 * nx * ny))()
        _check(
            self._api.bp_plate_render(
                self._handle, result, nx, ny, ct.byref(light), None if room is None else ct.byref(room)
            )
        )
        return nx, ny, bytes(result)

    def render(self, path, **kwargs):
        atomic_write(Path(path), png(self.pixels(**kwargs)))

    @_locked
    def surface(self, name="free_surface_um"):
        """Row-major float32 heights, GGX alpha or daylight linear color.
        elevation is height divided by cell pitch, free_surface_um is in µm.
        """
        channel = (*_PLANES, "free_surface_um", *_PATHS).index(name)
        if channel >= 6 and not self.scattering:
            raise ValueError("no subsurface path data")
        count = self.width * self.height
        out = array("f", [0]) * count
        self._api.bp_plate_plane(self._handle, channel, 0, count, (ct.c_float * count).from_buffer(out), 0)
        return out

    @_locked
    def spectrum(self, x, y):
        if not self.spectral:
            raise ValueError("no spectral data")
        i = number(x, "x", 0, self.width - 1, True) + number(y, "y", 0, self.height - 1, True) * self.width
        out = (ct.c_uint16 * 31)()
        self._api.bp_plate_bands(self._handle, i, 1, out, 0)
        return tuple(v / 65535 for v in out)

    def _fields(self):
        for index, name in enumerate(_PLANES):
            yield name + ".f32", 1, "f", self._api.bp_plate_plane, (self._handle, index)
        if self.scattering:
            for index, name in enumerate(_PATHS, 6):
                yield name + ".f32", 1, "f", self._api.bp_plate_plane, (self._handle, index)
        if self.spectral:
            yield "spectrum.u16", 31, "H", self._api.bp_plate_bands, (self._handle,)

    def _archive(self, archive, loading):
        cells = self.width * self.height
        for name, n, kind, call, args in self._fields():
            stride = 2 if n > 1 else 4
            if loading and archive.getinfo(name).file_size != stride * n * cells:
                raise ValueError(f"wrong field size for {name}")
            # At 62 bytes per cell a full fine spectrum can cross the
            # signed ZIP member size limit. Reserve the larger header.
            large = not loading and stride * n * cells * 1.05 > zipfile.ZIP64_LIMIT
            with archive.open(name, "r" if loading else "w", force_zip64=large) as f:
                block = 262144 // n
                for i in range(0, cells, block):
                    count = min(block, cells - i)
                    plane = array(kind, [0]) * (n * count)
                    raw = memoryview(plane).cast("B")
                    if loading:
                        if f.readinto(raw) != len(raw):
                            raise ValueError("truncated plate")
                        if sys.byteorder != "little":
                            plane.byteswap()
                    call(*args, i, count, (ct.c_ubyte * len(raw)).from_buffer(raw), int(loading))
                    if not loading:
                        if sys.byteorder != "little":
                            plane.byteswap()
                        f.write(raw)

    @_locked
    def save(self, path):
        """Lossless, little-endian relief archive. Spectra are stored as
        uint16 reflectances per cell, 400 to 700 nm at 10 nm intervals.
        """
        if not self._api.bp_plate_valid(self._handle):
            raise ValueError("invalid material data for plate archive")
        header = dict(
            format=_FORMAT,
            width=self.width,
            height=self.height,
            pitch_um=self.pitch_um,
            spectral=self.spectral,
            scattering=self.scattering,
        )
        with (
            atomic_output(Path(path)) as dest,
            ZipFile(dest, "w", compression=ZIP_DEFLATED, compresslevel=1) as z,
        ):
            z.writestr("plate.json", json.dumps(header))
            self._archive(z, False)

    @classmethod
    def load(cls, path):
        with ZipFile(path) as z:
            if z.getinfo("plate.json").file_size > 4096:
                raise ValueError("invalid plate header")
            header = json.loads(z.read("plate.json"))
            if not isinstance(header, dict) or header.get("format") not in (_FORMAT, "bristle-plate-v1"):
                raise ValueError("expected a Bristle plate")
            w, h = _dimensions(header["width"], header["height"], material=True)
            pitch = number(header["pitch_um"], "pitch_um", 0.1, 10000)
            spectral = header["spectral"]
            scattering = header.get("scattering", False)
            if not isinstance(spectral, bool) or not isinstance(scattering, bool):
                raise ValueError("invalid plate type")
            api = _native()
            plate = cls._adopt(
                api, api.bp_plate_new(w, h, pitch, spectral, scattering), w, h, pitch, spectral, scattering
            )
            try:
                plate._archive(z, True)
                ok = api.bp_plate_finish(plate._handle)
                if ok < 0:
                    raise MemoryError
                if not ok:
                    raise ValueError("invalid material data")
                return plate
            except BaseException:
                plate.close()
                raise
