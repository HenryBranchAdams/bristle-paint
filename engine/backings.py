"""Measure how much the backing changes the appearance of the same paint deposit."""
from array import array
import hashlib
import math
import os
from pathlib import Path
import sys
import tempfile
import zipfile

from engine import ENGINE_ID, NATIVE_ID, Engine, config_of, encode, number, png
from measurement import entry, write_plane
from finite_film import FILM_ID


def linear(code):
    v = code / 255
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def neutral(value):
    value = number(value, "neutral backing reflectance", 0, 1)
    signal = 12.92 * value if value <= 0.0031308 else 1.055 * value ** (1 / 2.4) - 0.055
    return round(255 * signal)


def luminance(rgb):
    red, green, blue = ([w * linear(i) for i in range(256)] for w in (0.2126, 0.7152, 0.0722))
    return array("f", (red[r] + green[g] + blue[b] for r, g, b in zip(rgb[::3], rgb[1::3], rgb[2::3])))


def observe(document, at=None, crop=None, dark=0.053, light=0.75, film_palette=None):
    """Change only the backing color. Validate the material and brush state in both replays."""
    codes = (neutral(dark), neutral(light))
    if codes[1] <= codes[0]:
        raise ValueError("choose distinct neutral backings with the dark reflectance below the light")
    config = config_of(document)
    actions = document.get("actions", [])
    if not isinstance(actions, list):
        raise ValueError("study actions must be an array")
    stop = len(actions) if at is None else number(at, "revision", 0, len(actions), True)
    arms = {}
    for label, code in zip(("dark", "light"), codes):
        canvas = dict(config["canvas"], paper="#" + f"{code:02x}" * 3)
        with Engine(dict(config, canvas=canvas)) as engine:
            rect = engine.rectangle(crop)
            view = None
            if film_palette is not None:
                from film_view import FilmView
                view = FilmView(engine, film_palette, actions[:stop], diffuse_crop=rect)
            diffuse = view is not None or engine.current_light() is not None
            bare = engine.pixels(rect, albedo=diffuse)[2]
            for action in actions[:stop]:
                engine.apply(action)
            if view:
                (_,_,coated), signal = view.diffuse_reading()
            else:
                coated = engine.pixels(rect, albedo=diffuse)[2]
            amount = engine.surface("amount", rect)
            donor = engine.surface("tracer", rect)
            # Include the hidden bound and mobile stocks, the bristles and the whole-canvas ledger.
            state = hashlib.sha256()
            for values in (amount, donor, engine.surface("bound", rect), engine.surface("bound_tracer", rect),
                           engine.surface("mobile", rect), *(engine.hair_states(key) for key in sorted(engine.brushes))):
                if sys.byteorder != "little":
                    values = values[:]
                    values.byteswap()
                state.update(values)
            if view:
                for plane in engine.layers(rect).values():
                    if sys.byteorder != "little":
                        plane.byteswap()
                    state.update(plane)
            state.update(encode(engine.stats()).encode())
            state_id = state.hexdigest()
            if label == "dark":
                first_state = state_id
            elif state_id != first_state:
                raise RuntimeError("changing the backing changed paint or brush state")
            arms[label] = dict(bare=bare, coated=coated, code=code)
            if view:
                arms[label]["coated_luminance"] = signal
    return dict(config=config, revision=stop, crop=rect, arms=arms, amount=amount, donor=donor,
                state=state_id, film_palette=film_palette, diffuse=diffuse)


def response(observations):
    """Photometric contrast ratio and remaining coated-versus-bare difference in linear light."""
    arms = observations["arms"]
    dark, light = (arm["coated_luminance"] if "coated_luminance" in arm else luminance(arm["coated"])
                   for arm in (arms["dark"], arms["light"]))
    bare_dark, bare_light = (luminance(arms[key]["bare"]) for key in ("dark", "light"))
    ratio = array("f", (b / w if w > 0 else math.nan for b, w in zip(dark, light)))
    remaining = array("f", ((w - b) / (w0 - b0) if w0 > b0 else math.nan
                             for b, w, b0, w0 in zip(dark, light, bare_dark, bare_light)))
    return ratio, remaining


def write(path, observations, revision_id, dark, light):
    rect = observations["crop"]
    width, height = rect[2:]
    config = observations["config"]
    arms = observations["arms"]
    ratio, remaining = response(observations)
    meta = dict(format="bristle-backing-pair/1", kernel=NATIVE_ID, engine=ENGINE_ID,
                original_revision_id=revision_id, revision=observations["revision"], crop_xywh=rect,
                pixels_per_unit=config["canvas"].get("pixels_per_unit", 1),
                original_paper=config["canvas"]["paper"], requested_neutral_reflectances=[dark, light],
                rendered_srgb_codes=[arms["dark"]["code"], arms["light"]["code"]],
                material_sha256=observations["state"],
                fields=dict(amount="All deposited engine depth units", tracer="Tagged donor depth units",
                    contrast_ratio="Linear sRGB luminance over dark backing divided by luminance over light backing",
                    backing_difference="Coated light-minus-dark luminance divided by the locally bare difference"),
                undefined="A zero denominator is recorded as NaN.")
    palette = observations.get("film_palette")
    if palette is not None:
        meta["film_palette_sha256"] = hashlib.sha256(palette).hexdigest()
        meta["film_model_sha256"] = FILM_ID
        meta["photometry"] = "Linear diffuse luminance of the film before RGB8 preview quantization"
    if observations["diffuse"]:
        meta["illumination"] = "Uniform diffuse fill for backing measurements"
    for source in (config.get("charge_calibration", {}), config["canvas"].get("ground_map", {})):
        if "paint_unit_um" in source:
            meta["paint_unit_um"] = source["paint_unit_um"]
    details = {}
    if palette is not None:
        amount = observations["amount"]
        valid = sum(math.isfinite(value) for value in ratio)
        below = sum(value < .98 for value in ratio)
        defined_differences = sum(math.isfinite(v) for v in remaining)
        window = dict(sites=len(amount), bare_fraction=sum(v == 0 for v in amount)/len(amount),
                      defined_ratios=valid, fraction_below_ratio_098=below/valid if valid else None,
                      mean_backing_difference=(math.fsum(v for v in remaining if math.isfinite(v)) /
                                               defined_differences if defined_differences else None))
        if "paint_unit_um" in meta:
            window["mean_thickness_um"] = math.fsum(amount)*meta["paint_unit_um"]/len(amount)
        details["window"] = meta["window"] = window
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="." + path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as dest, zipfile.ZipFile(dest, "w") as pack:
            pack.writestr(entry("metadata.json"), (encode(meta) + "\n").encode())
            if palette is not None:
                pack.writestr(entry("film-palette.json"), palette)
            for arm, data in arms.items():
                for kind in ("coated", "bare"):
                    pack.writestr(entry(f"{arm}-{kind}.png"), png((width, height, data[kind])))
            for name, values in (("amount", observations["amount"]), ("tracer", observations["donor"]),
                                 ("contrast_ratio", ratio), ("backing_difference", remaining)):
                if sys.byteorder != "little":
                    values = values[:]
                    values.byteswap()
                write_plane(pack, name, "<f4", width, height, values)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return dict(measurement=str(path.resolve()), revision=meta["revision"], revision_id=revision_id, **details)
