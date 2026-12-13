"""Opaque oil mixtures on the palette and in a measured paint column."""
from collections.abc import Iterable
from functools import lru_cache
import hashlib
import json
import math
from operator import mul
from pathlib import Path

from .engine import png


STEPS = 4096


@lru_cache(maxsize=1)
def calibration():
    source = (Path(__file__).parent / "materials/winton-opaque.json").read_bytes()
    data = json.loads(source)
    if data.get("format") != "bristle-opaque-oil-mixture/1":
        raise ValueError("unexpected opaque oil calibration format")
    return data, hashlib.sha256(source).hexdigest()


def named_pair(value):
    if value is None:
        return None
    if not isinstance(value, (list, tuple)) or len(value) != 2 or not all(isinstance(v, str) for v in value):
        raise ValueError("opaque_pair takes the tagged paint followed by the untagged paint")
    paints = calibration()[0]["paints"]
    pair = tuple(v.upper() for v in value)
    if not all(name in paints for name in pair):
        raise ValueError("choose two Winton paints from " + ", ".join(paints))
    return pair


def description(pair):
    data, digest = calibration()
    return dict(
        tagged_paint=data["paints"][pair[0]]["name"],
        untagged_paint=data["paints"][pair[1]]["name"],
        codes=list(pair),
        palette_sha256=digest,
        source=data["source"],
        observer=data["observer"],
        composition="whole-column paint volume converted to tube-paint mass",
        coverage="opaque at every occupied cell, white on bare ground; occupied.npy records the boundary",
    )


def _opaque(ratios: Iterable[float]) -> bytes:
    """Invert absorption/scattering at each wavelength and integrate in daylight."""
    data, _ = calibration()
    spectrum = [1. / (1. + r + math.sqrt(r * (r + 2.))) for r in ratios]
    rgb = bytearray()
    for row in data["spectrum_to_linear_srgb"]:
        linear = sum(map(mul, row, spectrum))
        channel = 12.92 * linear if linear <= .0031308 else 1.055 * linear**(1 / 2.4) - .055
        rgb.append(round(255 * min(1, max(0, channel))))
    return bytes(rgb)


def mix(*, umber: float = 0, red: float = 0, yellow: float = 0,
        blue: float = 0, white: float = 0) -> str:
    """Opaque Winton tube paints in parts by weight. Return an sRGB #rrggbb color.

    Burnt Umber, Cadmium Red Deep Hue, Cadmium Yellow Pale Hue, Cobalt Blue Hue
    and Titanium White. The brush receives the resulting color only.
    """
    parts = (("BU", umber), ("CR", red), ("CY", yellow), ("CB", blue), ("TW", white))
    for _, mass in parts:
        if isinstance(mass, bool) or not math.isfinite(mass) or mass < 0:
            raise ValueError("use finite nonnegative weights")
    scale = max(mass for _, mass in parts)
    if not scale:
        raise ValueError("include at least one paint")
    data, _ = calibration()
    bands = len(data["wavelength_nm"])
    absorption, scattering = [0.] * bands, [0.] * bands
    for name, mass in parts:
        if not mass:
            continue
        paint = data["paints"][name]
        weight = mass / scale
        for i, (k, s) in enumerate(zip(paint["relative_absorption"], paint["relative_scattering"], strict=True)):
            absorption[i] += weight * k
            scattering[i] += weight * s

    return "#" + _opaque(k / s for k, s in zip(absorption, scattering, strict=True)).hex()


@lru_cache(maxsize=25)
def color_table(tagged, untagged):
    # The tracer records volume. Dichter weighed whole tube paints.
    paints = calibration()[0]["paints"]
    donor, receiver = paints[tagged], paints[untagged]
    bands = tuple(zip(donor["relative_absorption"], donor["relative_scattering"],
                      receiver["relative_absorption"], receiver["relative_scattering"], strict=True))
    table = []
    for index in range(STEPS + 1):
        x = index * donor["density_g_per_ml"]
        y = (STEPS - index) * receiver["density_g_per_ml"]
        table.append(_opaque([(x * k1 + y * k2) / (x * s1 + y * s2) for k1, s1, k2, s2 in bands]))
    return tuple(table)


def paint_columns(width, height, amounts, donors, pair):
    if len(amounts) != width * height or len(donors) != len(amounts):
        raise ValueError("paint and donor planes must match the requested rectangle")
    lut = color_table(*pair)
    image = bytearray(b"\xff" * (3 * len(amounts)))
    for pixel, (amount, donor) in enumerate(zip(amounts, donors)):
        if amount > 0:
            index = max(0, min(STEPS, round(STEPS * donor / amount)))
            image[3 * pixel:3 * pixel + 3] = lut[index]
    return png((width, height, image))
