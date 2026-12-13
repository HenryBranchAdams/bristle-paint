"""Validate a lighting and material appearance for the live viewer only."""
import json
from pathlib import Path

from .engine import number
from .journal_discovery import DiscoveryError, lookup


SOFT_LIGHT = json.loads((Path(__file__).parent / "materials/soft-light.json").read_text())
CONTROLS = {
    "azimuth": (360, "Light direction in degrees around the canvas."),
    "elevation": (90, "Light height in degrees above the canvas."),
    "key": (20, "Directional light strength."),
    "fill": (20, "Ambient fill strength."),
    "environmentStrength": (2, "Strength of the reflected studio environment."),
    "specularIntensity": (1, "Intensity of reflected highlights."),
    "reliefFraction": (2, "Display fraction of the native paint thickness."),
    "roughnessScale": (2, "Multiplier for the displayed oil roughness."),
}
MAX_NAME_LENGTH = 60


def appearance_schema():
    parameters = {
        key: dict(type="number", minimum=0, maximum=maximum, default=SOFT_LIGHT[key],
                  description=description)
        for key, (maximum, description) in CONTROLS.items()
    }
    return {"oneOf": [
        dict(type="object", properties=dict(preset=dict(const="soft-light")),
             required=["preset"], additionalProperties=False),
        dict(type="object", properties=dict(preset=dict(const="custom"),
             name=dict(type="string", minLength=1, maxLength=MAX_NAME_LENGTH,
                       description="Label for the custom look. Use printable characters."),
             **parameters), required=["preset", "name"], additionalProperties=False),
    ]}


def appearance_error(message, reason, field):
    return DiscoveryError(message, reason, field, lookup(operation="set-appearance"))


def normalize_appearance(appearance):
    if not isinstance(appearance, dict):
        raise appearance_error("Appearance must be an object.", "invalid_value", "appearance")
    preset = appearance.get("preset")
    if preset not in ("soft-light", "custom"):
        reason = "invalid_value" if "preset" in appearance else "missing_field"
        raise appearance_error("Choose the soft-light or custom preset.", reason, "appearance.preset")

    allowed = {"preset", "name", *CONTROLS} if preset == "custom" else {"preset"}
    extra = sorted(appearance.keys() - allowed)
    if extra:
        raise appearance_error(f"Unknown appearance fields: {', '.join(extra)}.",
                               "unknown_field", f"appearance.{extra[0]}")
    if preset == "soft-light":
        return dict(preset=preset)

    name = appearance.get("name")
    if not isinstance(name, str) or not 1 <= len(name) <= MAX_NAME_LENGTH or not name.isprintable() or not name.strip():
        reason = "invalid_value" if "name" in appearance else "missing_field"
        raise appearance_error(f"Give the custom look a printable name of 1 to {MAX_NAME_LENGTH} characters.",
                               reason, "appearance.name")
    normalized = dict(preset=preset, name=name.strip())
    for key, (maximum, _) in CONTROLS.items():
        try:
            normalized[key] = number(appearance.get(key, SOFT_LIGHT[key]), key, 0, maximum)
        except ValueError as error:
            raise appearance_error(str(error), "invalid_value", f"appearance.{key}") from error
    return normalized
