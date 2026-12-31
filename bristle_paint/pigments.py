"""Optical recipes for the 20 REVIGO oil paint reconstructions.

Recipes use parts by weight. Mixing factors, absorption and scattering
are fitted to drawdowns. The coefficients are estimates, especially for
opaque paints and for films much thinner than the 100 µm specimens.
"""

from __future__ import annotations

import ctypes as ct
from functools import lru_cache
import json
import math
from pathlib import Path

from .engine import number
from .oil_mixture import optical_rows

REVIGO = "revigo"
TUBES = (
    "eosin",
    "cochineal",
    "minium",
    "vermilion",
    "zinc",
    "bone",
    "lead",
    "viridian",
    "emerald",
    "ultramarine",
    "cobalt",
    "prussian",
    "chrome",
    "chrome_otero",
    "barytes",
    "chalk",
    "eosin_wax",
    "eosin_lead",
    "zinc_linseed",
    "chrome_poppy",
)


@lru_cache(maxsize=1)
def _library():
    paints = json.loads((Path(__file__).parent / "materials" / "revigo.json").read_text(encoding="utf-8"))[
        "paints"
    ]
    return tuple(paints[tube] for tube in TUBES)


def _fractions(recipe):
    if isinstance(recipe, str):
        recipe = {recipe: 1}
    if not isinstance(recipe, dict) or not recipe or recipe.keys() - set(TUBES):
        raise ValueError("expected REVIGO paints from " + ", ".join(TUBES))
    parts = [number(recipe.get(tube, 0), "paint weight", 0, 1e30) for tube in TUBES]
    mass = [w * paint["factor"] for w, paint in zip(parts, _library(), strict=True)]
    total = sum(mass)
    if not total:
        raise ValueError("at least one positive paint weight required")
    return tuple(m / total for m in mass)


def spectrum(recipe, *, body=100.0, paper="#ffffff", medium=0.0, specular=False):
    """Return 31 reflectances from 400 to 700 nm at 10 nm intervals.

    paper can also be a 31-sample specular-included measurement. Set
    specular=True to predict corresponding integrating-sphere readings.
    By default return the diffuse albedo used for relighting.
    """
    from ._impasto import _rgb, _rows

    if isinstance(paper, str):
        rgb = _rgb(paper)
        basis = _rows(False)
        ground = []
        for i in range(31):
            r = sum(rgb[j] * basis[16 * i + 13 + j] for j in range(3))
            ground.append(r / (0.51 + 0.49 * r))
    else:
        if len(paper) != 31:
            raise ValueError("expected 31 reflectance samples")
        ground = [max(0.0, (number(r, "backing", 0, 1) - 0.04) / (0.47 + 0.49 * r)) for r in paper]
    thickness = number(body, "body", 0, 1e6) * (1 - number(medium, "medium", 0, 1))
    fractions = _fractions(recipe)
    active = [(x * thickness, paint) for x, paint in zip(fractions, _library(), strict=True) if x]
    result = []
    for i, g in enumerate(ground):
        a = sum(v * p["K"][i] for v, p in active)
        b = sum(v * p["S"][i] for v, p in active)
        d = math.sqrt(a * (a + 2 * b))
        t = math.tanh(d) / d if d > 0 else 1
        x, y = a * t, (1 - g) * b * t
        r = (g * (1 - x) + y) / (1 + x + y)
        diffuse = 0.51 * r / (1 - 0.49 * r)
        result.append(0.04 + 0.96 * diffuse if specular else diffuse)
    return tuple(result)


def swatch(recipe, **options):
    """Daylight sRGB hex for a flat drawdown. Accepts spectrum options."""
    reflectance = spectrum(recipe, **options)
    data = optical_rows()
    rgb = []
    for j in range(3):
        x = sum(data[13 * i + 10 + j] * r for i, r in enumerate(reflectance))
        channel = 12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055
        rgb.append(round(255 * max(0, min(1, channel))))
    return "#" + bytes(rgb).hex()


@lru_cache(maxsize=4096)
def _match(target, body, paper, mask, cover):
    from ._impasto import _native, _rows, _rgb

    arg = (ct.c_float * 6)(*_rgb(target), *_rgb(paper))
    result = (ct.c_float * len(TUBES))()
    _native(True).bp_match(_rows(True), arg, body, cover, mask, result)
    return _recipe(result)


def _recipe(result):
    mass = [v / p["factor"] for v, p in zip(result, _library(), strict=True)]
    total = sum(mass)
    return tuple((tube, v / total) for tube, v in zip(TUBES, mass, strict=True) if v)


def _allowed(tubes):
    mask = 0
    for name in tubes:
        mask |= 1 << TUBES.index(name)
    if mask == 0:
        raise ValueError("choose one or more paints")
    return mask


def match(target, *, body=100.0, paper="#ddd0b6", tubes=TUBES, cover=0.0):
    """Estimate a recipe of up to four paints for a daylight #rrggbb target.

    Pass a subset of TUBES to limit the palette. Use swatch on the result
    to inspect the achievable color. Increasing cover towards 1 also
    fits over dark and light grounds at different film depths. Some targets are outside this gamut.
    """
    mask = _allowed(tubes)
    return dict(_match(target, number(body, "body", 1, 2000), paper, mask, number(cover, "cover", 0, 1)))
