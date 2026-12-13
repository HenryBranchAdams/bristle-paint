"""Point a rejected material reading to the field or prerequisite a painter can change."""
from .configuration_help import configuration_request
from .engine import OIL_RELIEF_LIGHT_LIMITS
from .journal_discovery import default_brush, lookup, unknown_field
from .passage_help import film_palette_field
from .setup_recovery import value_fits


def rejected_rectangle(request, canvas):
    for field in ("crop", "guard_crop", "source", "receiver"):
        rect = request.get(field)
        if rect is None:
            continue
        if not isinstance(rect, list) or len(rect) != 4:
            return field
        for i, value in enumerate(rect):
            if type(value) is not int or not (0 if i < 2 else 1) <= value <= 4096:
                return f"{field}[{i}]"
        if rect[0] + rect[2] > canvas["width"] or rect[1] + rect[3] > canvas["height"]:
            return field
    return None


FIELD_ERRORS = {
    "paint_summary must": "paint_summary", "view divisor must": "view_divisor",
    "light must be an object": "light", "layers must": "layers",
    "opaque_pair takes": "opaque_pair", "choose two Winton paints": "opaque_pair",
    "bristle sample interval in ms": "sample_ms", "routes must": "routes",
    "brush_store needs": "brush_store", "film_palette must contain": "film_palette",
    "unexpected finite paint calibration format": "film_palette.format",
    "the palette must name": "film_palette.native_pair", "choose paint names from": "film_palette.native_pair",
    "the optical palette and donor tags": "film_palette", "invalid optical spectra": "film_palette",
}


def palette_rejection(palette, exc, config):
    if not isinstance(palette, dict):
        return {}
    if str(exc).startswith("this render needs three linear RGB bands"):
        props = film_palette_field(config)["properties"]
        for key in ("basis", "coefficient_unit", "spectrum_to_linear_srgb"):
            if not value_fits(props[key], palette.get(key)):
                return dict(reason="invalid_value" if key in palette else "missing_field", field=f"film_palette.{key}")
    if isinstance(exc, KeyError) and exc.args:
        key = exc.args[0]
        if key in ("backings", "paints"):
            return dict(reason="missing_field", field=f"film_palette.{key}")
        if key in ("absorption", "scattering"):
            for name in palette["native_pair"]:
                if key not in palette["paints"][name]:
                    return dict(reason="missing_field", field=f"film_palette.paints.{name}.{key}")
    return {}


def reading_rejection(request, exc, config):
    op, error = request["op"], str(exc)
    if error.startswith("crop "):
        field = rejected_rectangle(request, config["canvas"])
        return dict(reason="invalid_value", field=field) if field else {}
    for label, field in FIELD_ERRORS.items():
        if error.startswith(label):
            return dict(reason="invalid_value", field=field)
    if op in ("observe", "preview-stroke") and error.startswith("unknown light fields: "):
        return dict(reason="unknown_field", field=unknown_field(error, request.get("light"), "light"))
    if op in ("observe", "preview-stroke") and error.startswith("unknown cast_shadow fields: "):
        source = request["light"].get("cast_shadow")
        return dict(reason="unknown_field", field=unknown_field(error, source, "light.cast_shadow"))
    if op in ("observe", "preview-stroke") and error.startswith("cast_shadow."):
        key = error.partition(" ")[0].split(".", 1)[1]
        source = request["light"]["cast_shadow"]
        return dict(reason="invalid_value" if key in source else "missing_field", field=f"light.cast_shadow.{key}")
    if op in ("observe", "preview-stroke") and error.startswith("surface lighting needs"):
        return dict(reason="missing_prerequisite", field="light")
    if op in ("observe", "preview-stroke") and error.partition(" ")[0] in (
        "azimuth_deg", "elevation_deg", "ambient", "model", "cast_shadow", "ground_gain", *OIL_RELIEF_LIGHT_LIMITS,
    ):
        key = error.partition(" ")[0]
        return dict(reason="invalid_value" if key in request["light"] else "missing_field", field=f"light.{key}")
    if op == "trace" and error == "the study contains no stroke":
        return dict(reason="missing_prerequisite", field="at",
                    recover=lookup(operation="stroke", brush=default_brush(config)))
    if error in ("the bristle transfer trace requires a brush stroke", "the specified revision must be a stroke"):
        return dict(reason="missing_prerequisite", field="at", recover=dict(op="context"))
    if error.startswith(("source revision must", "last revision must", "stroke revision must", "revision must")):
        key = "after" if error.startswith("source revision") else "at"
        if key not in request:
            return dict(reason="missing_field", field=key)
        return dict(reason="invalid_revision", field=key, recover=dict(op="context"))
    if op == "carry":
        if error == "choose a canvas source or a brush store":
            return dict(reason="conflicting_fields", field="brush_store")
        if error == "unknown source brush":
            return dict(reason="unknown_brush", field="brush_store[0]")
        if error == "per-bristle traces require a brush stroke":
            return dict(reason="missing_prerequisite", field="routes")
    if op == "backings":
        if error.startswith("neutral backing reflectance must"):
            for key in ("dark", "light"):
                if key in request and (type(request[key]) not in (int, float) or not 0 <= request[key] <= 1):
                    return dict(reason="invalid_value", field=key)
        if error.startswith("choose distinct neutral backings"):
            return dict(reason="invalid_value", field="light" if "light" in request else "dark")
        if error.startswith("a per-micrometre palette needs"):
            return dict(reason="missing_prerequisite", field="film_palette.coefficient_unit")
        if error == "unknown backing white":
            return dict(reason="missing_field", field="film_palette.backings.white")
        return palette_rejection(request.get("film_palette"), exc, config)
    if op == "weigh" and error.startswith("weigh needs physical length"):
        return dict(reason="missing_prerequisite", field="charge_calibration",
                    recover=configuration_request("study", "charge_calibration"))
    if op == "capture-relief":
        if error.startswith("relief replay needs a mapped support"):
            return dict(reason="missing_prerequisite", field="canvas.ground_map",
                        recover=configuration_request("study", "canvas.ground_map"))
        if error.startswith("capture-relief needs a new output directory"):
            return dict(reason="invalid_value" if "output" in request else "missing_field", field="output")
        if isinstance(exc, FileExistsError) and error.startswith("destination already exists:"):
            return dict(reason="destination_exists", field="output")
        if error.startswith("relief replay needs at least two native samples"):
            if request.get("crop") is not None:
                return dict(reason="invalid_value", field="crop")
            return dict(reason="missing_prerequisite", field="canvas", recover=configuration_request("study", "canvas"))
    return {}
