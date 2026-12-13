"""Opaque color of a column of tagged and untagged oil, independent of coating and lighting."""
from functools import lru_cache
import hashlib
import json
import math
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


@lru_cache(maxsize=25)
def color_table(tagged, untagged):
    data, _ = calibration()
    donor, receiver = (data["paints"][name] for name in (tagged, untagged))
    bands = tuple(zip(donor["relative_absorption"], donor["relative_scattering"],
                      receiver["relative_absorption"], receiver["relative_scattering"]))
    weights = data["spectrum_to_linear_srgb"]
    table = []
    for index in range(STEPS + 1):
        # The tracer records volume. Dichter weighed whole tube paints when making the mixtures.
        donor_mass = index * donor["density_g_per_ml"]
        receiver_mass = (STEPS - index) * receiver["density_g_per_ml"]
        spectrum = []
        for donor_k, donor_s, receiver_k, receiver_s in bands:
            absorption = donor_mass * donor_k + receiver_mass * receiver_k
            scattering = donor_mass * donor_s + receiver_mass * receiver_s
            ratio = absorption / scattering
            spectrum.append(1 / (1 + ratio + math.sqrt(ratio * (ratio + 2))))
        color = []
        for row in weights:
            linear = sum(weight * reflectance for weight, reflectance in zip(row, spectrum))
            component = 12.92 * linear if linear <= .0031308 else 1.055 * linear**(1 / 2.4) - .055
            color.append(round(255 * min(1, max(0, component))))
        table.append(bytes(color))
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


def _srgb_to_lin_scalar(c: float) -> float:
    c = min(1.0, max(0.0, c))
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _lin_to_srgb_scalar(c: float) -> float:
    c = min(1.0, max(0.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * (c ** (1.0 / 2.4)) - 0.055


def rgb_to_ks(rgb_u8) -> tuple[float, float, float]:
    """Convert an sRGB (0..255) color to 3-band Kubelka-Munk K/S absorption-to-scattering ratios."""
    out = []
    for ch in rgb_u8:
        r = min(0.995, max(0.004, _srgb_to_lin_scalar(float(ch) / 255.0)))
        out.append(((1.0 - r) ** 2) / (2.0 * r))
    return (out[0], out[1], out[2])


def ks_to_rgb(ks: tuple[float, float, float]) -> tuple[int, int, int]:
    """Invert 3-band Kubelka-Munk K/S ratios back to sRGB (0..255)."""
    out = []
    for ratio in ks:
        ratio = max(0.0, float(ratio))
        r = 1.0 + ratio - math.sqrt(ratio * ratio + 2.0 * ratio)
        out.append(int(round(255.0 * _lin_to_srgb_scalar(r))))
    return (out[0], out[1], out[2])


def mix_oil_subtractive(rgb_a, rgb_b, t: float) -> tuple[int, int, int]:
    """Mix two oil paint colors subtractively in Kubelka-Munk K/S space (t=0 -> a, t=1 -> b).

    Produces physical pigment transitions (e.g., ultramarine + yellow ochre -> muted olive-green
    instead of flat grey linear RGB interpolation).
    """
    t = min(1.0, max(0.0, float(t)))
    ks_a = rgb_to_ks(rgb_a)
    ks_b = rgb_to_ks(rgb_b)
    r, g, b = ((1.0 - t) * x + t * y for x, y in zip(ks_a, ks_b))
    return ks_to_rgb((r, g, b))


def mix_hex_subtractive(hex_a: str, hex_b: str, t: float) -> str:
    """Convenience wrapper around mix_oil_subtractive for '#rrggbb' strings."""
    ha = hex_a.lstrip("#")
    hb = hex_b.lstrip("#")
    ra = (int(ha[0:2], 16), int(ha[2:4], 16), int(ha[4:6], 16))
    rb = (int(hb[0:2], 16), int(hb[2:4], 16), int(hb[4:6], 16))
    rm = mix_oil_subtractive(ra, rb, t)
    return f"#{rm[0]:02x}{rm[1]:02x}{rm[2]:02x}"
