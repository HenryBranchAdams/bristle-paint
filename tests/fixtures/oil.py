"""Tiny action sequences on the bundled canvas grounds."""
from base64 import b64encode
import json
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent
MATERIALS = FIXTURES.parents[1] / "bristle_paint" / "materials"


def ground_field(name):
    return b64encode((MATERIALS / f"{name}-ground.f32le").read_bytes()).decode("ascii")


def studio_study():
    document = json.loads((MATERIALS / "studio-oil.json").read_bytes())
    document["canvas"]["ground_map"]["height_um_f32le"] = ground_field("studio")
    document["actions"] = json.loads((FIXTURES / "stroke-sequence.json").read_bytes())
    return document


def legacy_study():
    document = json.loads((FIXTURES / "legacy-oil-study.json").read_bytes())
    ground = json.loads((MATERIALS / "legacy-oil.json").read_bytes())["ground_map"]
    document["canvas"]["ground_map"] = dict(ground, tuft_surface="firm_at_touchdown",
                                           height_um_f32le=ground_field("legacy"))
    return document
