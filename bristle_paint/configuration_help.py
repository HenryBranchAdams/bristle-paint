"""Discover configuration for a new painting without creating a journal."""
import json
import re

from .engine import (BRUSH_BLEND_FRACTIONAL_VERSION, BRUSH_BLEND_LIMITS, BRUSH_BLEND_TRANSFER_RATE,
                    BRUSH_BLEND_VERSION, BRUSH_HEADS, BRUSH_PROFILES, BRUSH_TINT_MODEL, KNIFE_PROFILES,
                    COAT_EXTINCTION, MIN_BRUSH_WIDTH_UNITS, WET_TOOL_KINDS)
from .journal_discovery import CLI, lookup_command
from .oil_mixture import TUBES, WINTON
from .studio_setup import MAX_PANEL_CELLS, MAX_PANEL_SIDE

DRAFT = "https://json-schema.org/draft/2020-12/schema"


class ConfigurationError(ValueError):
    """A configuration rejection and a runnable description for the correction."""

    def __init__(self, message, field, recover, reason="invalid_configuration"):
        self.field = field
        self.recover = recover
        self.reason = reason
        super().__init__(message)

    def cli_message(self, journal):
        return f"{super().__str__()} (field {self.field})\n{lookup_command(self.recover, journal)}"

    def __str__(self):
        return self.cli_message(None)

    def guidance(self):
        return dict(reason=self.reason, field=self.field, recover=self.recover)


def configuration_request(configuration, field=None):
    request = {"op": "capabilities", "configuration": configuration}
    if field is not None:
        request["field"] = field
    return request


def setup_example():
    return {
        "canvas": {"width": 96, "height": 64, "paper": "#384542", "origin": [-4, 12]},
        "brushes": {"wash": 32, "detail": 2.5},
        "brush_profiles": {"detail": "firm-sparse-v1"},
        "tools": {
            "blade": {"kind": "knife", "width": 24, "depth": 12, "capacity": 90,
                      "profile": "compliant_edge", "profile_version": 1, "profile_flex_um": 45},
            "lift": {"kind": "pad", "width": 16, "depth": 8, "capacity": 48,
                     "pickup_allocation": "proportional"},
            "dab": {"kind": "sponge", "width": 18, "depth": 12, "capacity": 64, "pattern_seed": 29},
            "roller": {"kind": "brayer", "width": 40, "capacity": 240,
                       "rolling": {"version": 1, "radius_px": 10, "sectors": 64, "compliance_um": 100}},
        },
    }


def object_schema(description, properties, required=(), **annotations):
    schema = dict(type="object", description=description, properties=properties,
                  additionalProperties=False, **annotations)
    if required:
        schema["required"] = list(required)
    return schema


def quantity(description, unit, minimum, maximum, *, integer=False, **annotations):
    return {"type": "integer" if integer else "number", "minimum": minimum, "maximum": maximum,
            "description": description, "x-unit": unit, **annotations}


def named_map(description, values, **annotations):
    return dict(type="object", description=description, additionalProperties=values,
                propertyNames={"type": "string", "minLength": 1, "maxLength": 64,
                               "not": {"pattern": "[^A-Za-z0-9_-]"}},
                **annotations)


def tool_schemas(scale=None):
    capacity = quantity("Total paint the tool can retain. A brayer divides this across its bins.",
                        "native paint volume units", 1e-6, 1e6)
    low, high = (scale, 256 * scale) if scale is not None else (1, 2048)
    limits = "" if scale is not None else " Range is pixels_per_unit through 256 × pixels_per_unit."
    width = quantity("Width across the contact face." + limits, "native pixels", low, high)
    depth = quantity("Front-to-back depth of the contact face." + limits, "native pixels", low, high)
    rolling = {
        "version": dict(type="integer", const=1, description="Version of the rolling contact model."),
        "radius_px": quantity("Cylinder radius. Its circumference sets the travel per full turn.",
                              "native pixels", 1, 128),
        "sectors": quantity("Number of angular sectors. Each sector has one paint bin per pixel of axle width.",
                            "sectors", 2, 256, integer=True),
        "compliance_um": quantity("Maximum reach below the surface crest at full pressure.",
                                  "micrometres", 1, 1000),
    }
    descriptions = {
        "knife": "A blade spreads loaded paint or scrapes a wet layer. Its optional profile shapes the edge.",
        "pad": "A wiping pad lifts wet paint by touching the canvas.",
        "sponge": "A porous face picks up and prints a repeatable irregular pattern.",
        "brayer": "A cylinder rolls a film across the mapped ground. Use the ordinary blank starter without "
                  "resting leveling. Combining a brayer with the leveling --oil option is unsupported.",
    }
    if scale is None:
        descriptions["brayer"] = "A cylinder rolls paint across a mapped ground. Requires canvas.ground_map and a study without leveling."
    profiles = {name: flex for name, (_, flex) in KNIFE_PROFILES.items()}
    result = {}
    for kind in WET_TOOL_KINDS:
        props = {"kind": dict(type="string", const=kind, description=descriptions[kind]),
                 "width": width, "capacity": capacity}
        if kind == "brayer":
            props["width"] = quantity("Axle width in whole native pixels, also the bin count in each sector.",
                                      "native pixels", 1, 160, integer=True)
            props["rolling"] = object_schema("Geometry and contact settings for the cylinder.", rolling, rolling)
        else:
            props["depth"] = depth
        schema = object_schema(descriptions[kind], props, tuple(props),
                               **{"x-omission": "Leave the named tool out of the tools map to omit it from the kit."})
        if kind == "knife":
            props["profile"] = dict(type="string", enum=sorted(profiles),
                                    description="Choose card for a fuller band over set relief, or compliant_edge "
                                                "for a thinner film. Omit for the ordinary blade.")
            props["profile_version"] = dict(type="integer", const=1, default=1,
                                            description="Version of the selected knife profile. Requires profile.")
            props["profile_flex_um"] = {"type": "number", "enum": sorted(set(profiles.values())),
                                        "x-unit": "micrometres", "description":
                                        "Flex of the selected edge. Omit to use the profile's fixed flex, "
                                        + ", ".join(f"{name} {flex:g} µm" for name, flex in profiles.items()) + "."}
            schema["dependentRequired"] = {"profile_version": ["profile"], "profile_flex_um": ["profile"]}
            schema["allOf"] = [
                {"if": {"properties": {"profile": {"const": name}}, "required": ["profile"]},
                 "then": {"properties": {"profile_flex_um": {"const": flex}}}}
                for name, flex in profiles.items()
            ]
        elif kind == "pad":
            props["pickup_allocation"] = dict(type="string", const="proportional",
                                              description="Spread remaining pickup capacity across the contact. "
                                                          "Omit for the ordinary pad pickup model.")
        elif kind == "sponge":
            props["pattern_seed"] = quantity("Seed for the sponge's repeatable pore pattern.", "seed",
                                             0, 0xffffffff, integer=True, default=1)
        result[kind] = schema
    return result


def palette_schema():
    return dict(type="string", enum=[WINTON], description=
                "Use parts by weight of " + ", ".join(TUBES) + " for every load. Omit for #rrggbb loads. "
                "Paper and glazes use #rrggbb in either case.")


def extinction_schema():
    return dict(type="string", enum=list(COAT_EXTINCTION),
                description="Use uniform-rgb-v1 for equal RGB attenuation or finite-oil-v1 for light through "
                            "ordered winton-v1 layers on a measured ground. Finite oil replaces oil_film_response.")


def film_response_schema():
    return dict(type="string", enum=["layered-coverage-v1"],
                description="Map oil film thickness to coverage of the cell's own layered pigment and paper. "
                            "Portable studies supply the thickness scale through canvas.ground_map or charge_calibration.")


def brush_heads_schema():
    return named_map("Choose the tuft geometry for a configured brush. Omitted names use a flat head. "
                     "Set the bristle profile independently. Portable studies require bristle-paint/2.",
                     dict(type="string", enum=list(BRUSH_HEADS),
                          description="Use round-v3 for thin, continuous lines. round-v2 and round-v1 keep their earlier flow. "
                                      "filbert-v1 has an oval tuft with rounded ends. "
                                      "mop-v1 softens touching wet colors when clean and paints like round-v2 when loaded. "
                                      "rake-v1 groups the bristles into a row of tufts. fan-v1 spreads the tips into a fan. "
                                      "liner-v1 tapers to a point for narrow oil lines that thin as pressure falls. "
                                      "Use oil-flat-v4 for a beveled edge that widens with pressure. "
                                      "Versions 2 and 3 also spread on sideways pulls. All flats turn with the barrel."),
                     maxProperties=64, default={}, examples=[{"flat": "round-v3"}])


def brush_blend_schema():
    props = {
        "version": dict(type="integer", enum=[BRUSH_BLEND_VERSION, BRUSH_BLEND_FRACTIONAL_VERSION],
                        description="Version 1 moves the local mobile paint. Version 2 sets a transfer rate for it."),
        "span": quantity("Contact width across the direction of travel.", "nominal brush diameters",
                         *BRUSH_BLEND_LIMITS["span"]),
        "length": quantity("Contact length along the direction of travel.", "nominal brush diameters",
                           *BRUSH_BLEND_LIMITS["length"]),
        "travel_gain": quantity("Scale each travel step in version 1 or set forward reach in brush diameters "
                                "at full pressure in version 2.", "multiplier",
                                *BRUSH_BLEND_LIMITS["travel_gain"]),
        "falloff": quantity("Higher values concentrate the contact more strongly toward its center.", "exponent",
                             *BRUSH_BLEND_LIMITS["falloff"]),
        "leading_bias": quantity("Shift the contact center along travel. Positive values reach farther forward.",
                                  "half contact lengths", *BRUSH_BLEND_LIMITS["leading_bias"]),
        "transfer_rate": quantity("Version 2 only. Set the rate at which the contact moves the mobile paint it crosses.",
                                  "per brush diameter traveled at full pressure", *BRUSH_BLEND_TRANSFER_RATE),
    }
    spec = dict(version=BRUSH_BLEND_VERSION, span=1, length=.7, travel_gain=.7, falloff=2, leading_bias=.2)
    fractional = dict(version=BRUSH_BLEND_FRACTIONAL_VERSION, span=.25, length=1.5, travel_gain=.37,
                      falloff=.59, leading_bias=-.7, transfer_rate=12.4)
    version_rule = {"if": {"properties": {"version": {"const": BRUSH_BLEND_FRACTIONAL_VERSION}}},
                    "then": {"required": ["transfer_rate"]},
                    "else": {"properties": {"transfer_rate": False}}}
    return named_map("Give a configured brush a contact that moves workable paint along the stroke. "
                     "Uses canvas paint and leaves retained brush paint in place. Requires bristle-paint/2.",
                     object_schema("Contact shape and movement for a Brush Blend stroke.", props, spec,
                                   examples=[spec, fractional], **version_rule),
                     maxProperties=64, default={}, examples=[{"flat": spec}, {"flat": fractional}])


def brush_tint_schema():
    return named_map("Let a named brush tint its retained paint at lift after easing pressure across workable color. "
                     "Requires bristle-paint/2. A brush using tint cannot also use Brush Blend.",
                     dict(type="string", const=BRUSH_TINT_MODEL,
                          description="Sample workable canvas color as pressure falls. At lift, tint the retained charge "
                                      "without picking up canvas paint or its tracer."),
                     maxProperties=64, default={}, examples=[{"flat": BRUSH_TINT_MODEL}])


def inherited_implement_names(brushes):
    names = {"enum": list(brushes)}
    return {"brush_profiles": {"propertyNames": names}, "brush_heads": {"propertyNames": names},
            "brush_blend": {"propertyNames": names}, "brush_tint": {"propertyNames": names},
            "tools": {"propertyNames": {"not": names}}}


def setup_schema(starter):
    canvas = starter["canvas"]
    scale = canvas["pixels_per_unit"]
    profiles = dict(type="string", enum=sorted(BRUSH_PROFILES),
                    description="The profile controls bristle compliance, pressure-driven spread and density. "
                                "An unlisted brush uses the ordinary bristle profile.")
    origin = dict(type="array", minItems=2, maxItems=2, default=[0, 0],
                  description="Top-left location on the original ground sample. Indices may be negative. "
                              "The sample mirrors at its edges and retains its physical pitch.",
                  prefixItems=[{"type": "integer", "x-unit": "native pixels", "description": meaning}
                               for meaning in ("Horizontal offset, increasing right.", "Vertical offset, increasing down.")])
    from .study_materials import wet_rework_schema
    wet = wet_rework_schema()
    # Setup overrides individual fields on the existing pressure-routed oil kit.
    for key in ("required", "dependentRequired", "allOf"):
        wet.pop(key, None)
    wet["default"] = starter["wet_rework"]
    panel = object_schema(
        f"Oil panel on primed cotton. Width × height must be at most {MAX_PANEL_CELLS:,} native pixels.",
        {"width": quantity("Horizontal count of canvas cells.", "native pixels", 1, MAX_PANEL_SIDE,
                           integer=True, default=canvas["width"]),
         "height": quantity("Vertical count of canvas cells.", "native pixels", 1, MAX_PANEL_SIDE,
                            integer=True, default=canvas["height"]),
         "paper": dict(type="string", pattern="^#[0-9A-Fa-f]{6}$", minLength=7, maxLength=7,
                       description="Ground color under the paint as six hexadecimal RGB digits with a leading #.",
                       default=canvas["paper"]),
         "preserve_physical_size": dict(type="boolean", default=False, description="Scale ground spacing to preserve panel width."),
         "smooth_ground": dict(type="boolean", default=False, description="Replace the scanned ground with a flat surface."),
         "resolution_scale": quantity("Divide the ground spacing by this factor.", "ratio", .25, 4, default=1),
         "origin": origin}, default={})
    families = tool_schemas(scale)
    return object_schema(
        "Choose the starting canvas, ground color and named implements for the intended painting with --setup. "
        "The example illustrates the fields and units. All settings are fixed at journal creation. "
        "Omit the object or use {} for the stock blank kit. New panels use the oil clock and surface pickup. "
        "Selecting winton-v1 also enables finite-oil-v1. Leveling and oil_film_response keep the earlier defaults. "
        "Supply whole-number fields as JSON integers.",
        {"canvas": panel,
         "palette": palette_schema(),
         "brushes": named_map("Set the widths of 1 to 64 named brushes. Names use 1 to 64 ASCII letters, "
                              "digits, dashes or underscores. The default brush is the one named 'flat' if present, otherwise "
                              "the lexicographically first name.",
                              quantity("Nominal ferrule width of this brush.", "native pixels",
                                       MIN_BRUSH_WIDTH_UNITS * scale, 256 * scale, **{"x-omission":
                                       "Only names supplied in the replacement brush map are installed."}),
                              minProperties=1, maxProperties=64, default=starter["brushes"]),
         "brush_heads": brush_heads_schema(),
         "wet_rework": wet,
         "optical_depth_scale": quantity("Multiply the optical thickness of deposited paint.", "ratio", 1e-6, 1e6, default=starter["optical_depth_scale"]),
         "coat_extinction": extinction_schema(),
         "oil_film_response": film_response_schema(),
         "brush_blend": brush_blend_schema(),
         "brush_tint": brush_tint_schema(),
         "brush_profiles": named_map("Assign bristle profiles to names in brushes. An omitted name uses the ordinary profile.",
                                     profiles, maxProperties=64, default=starter.get("brush_profiles", {})),
         "tools": named_map("Map up to 16 chosen names to wet tools. Use the brush name character rules and "
                            "choose names distinct from all brushes. Browse a tool by kind, then use your own "
                            "tool name as the key in the kit.", {"oneOf": list(families.values())},
                            maxProperties=16, default=starter.get("tools", {}))},
        allOf=[{"if": {"required": ["coat_extinction"], "properties": {"coat_extinction": {"const": "finite-oil-v1"}}},
                "then": {"required": ["palette"], "not": {"required": ["oil_film_response"]}}}],
        **{"if": {"not": {"required": ["brushes"]}},
           "then": {"properties": inherited_implement_names(starter["brushes"])}})


MISSING = object()


def example_for(schema, supplied=MISSING):
    """Use a supplied example when available, including an explicitly empty kit or action list."""
    if supplied is not MISSING:
        return supplied
    if "examples" in schema:
        return schema["examples"][0]
    for key in ("default", "const"):
        if key in schema:
            return schema[key]
    if "enum" in schema:
        return schema["enum"][0]
    if schema.get("type") in ("number", "integer"):
        return max(schema.get("minimum", 1), min(1, schema.get("maximum", 1)))
    return MISSING


def child_fields(schema, example):
    """Yield a navigable segment, its value schema, example, and requiredness."""
    obj = example if isinstance(example, dict) else {}
    seq = example if isinstance(example, list) else []
    for key, child in schema.get("properties", {}).items():
        yield key, child, example_for(child, obj.get(key, MISSING)), key in schema.get("required", ())
    for index, child in enumerate(schema.get("prefixItems", ())):
        value = seq[index] if index < len(seq) else MISSING
        yield str(index), child, example_for(child, value), index < schema.get("minItems", 0)
    values = schema.get("additionalProperties")
    if isinstance(values, dict):
        if "oneOf" in values:
            examples_by_kind = {tool["kind"]: tool for tool in obj.values()}
            for family in values["oneOf"]:
                kind = family["properties"]["kind"]["const"]
                yield kind, family, example_for(family, examples_by_kind.get(kind, MISSING)), False
        else:
            yield "<name>", values, example_for(values, next(iter(obj.values()), MISSING)), False
    items = schema.get("items")
    if isinstance(items, dict):
        discriminator = items.get("x-discriminator")
        if discriminator:
            for alternative in items["oneOf"]:
                key = alternative["properties"][discriminator]["const"]
                yield key, alternative, example_for(alternative), False
        else:
            yield "<item>", items, example_for(items, seq[-1] if seq else MISSING), False
    if "properties" not in schema:
        for alternative in schema.get("oneOf", ()):
            if "properties" in alternative:
                yield from child_fields(alternative, example)


def path_value(value, part):
    if isinstance(value, dict):
        return value.get(part, MISSING)
    if isinstance(value, list) and part.isascii() and part.isdecimal() and len(part) <= 10:
        index = int(part)
        if index < len(value):
            return value[index]
    return MISSING


def configuration_card(configuration, schema, example, field, *, lifecycle, command, document=None):
    path = ""
    detail = ""
    required = False
    if field is not None:
        if not isinstance(field, str):
            raise ConfigurationError("Use a field path from the configuration directory", "field",
                                     configuration_request(configuration), "invalid_field")
        for part in field.split("."):
            if configuration == "study" and path == "tools" and part == "<kind>":
                # A saved name may itself be a different family's name (e.g. a knife called pad).
                document = None
                path = detail = "tools.<kind>"
                continue
            children = {key: (child, value, needed) for key, child, value, needed in child_fields(schema, example)}
            document = path_value(document, part)
            key = part
            if configuration == "study" and path == "tools" and isinstance(document, dict):
                key = document.get("kind", part)
                detail = "tools.<kind>"
            elif part not in children and configuration == "study":
                if "<name>" in children and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", part):
                    key = "<name>"
                elif "propertyNames" in schema and isinstance(document, dict):
                    key = document.get("kind", part)
                elif "<item>" in children and part.isascii() and part.isdecimal():
                    key = "<item>"
            if key not in children:
                raise ConfigurationError(f"Unknown {configuration} field {field!r}", field,
                                         configuration_request(configuration, detail or None), "unknown_field")
            schema, example, required = children[key]
            path = f"{path}.{part}" if path else part
            detail = f"{detail}.{key}" if detail else key
    fields = {}
    for key, *_ in child_fields(schema, example):
        full = f"{path}.{key}" if path else key
        target = full
        if configuration == "study" and path == "tools" and isinstance(document, dict):
            saved_tool = document.get(key)
            if isinstance(saved_tool, dict) and saved_tool.get("kind") != key:
                target = f"tools.<kind>.{key}"
        fields[full] = configuration_request(configuration, target)
    card = dict(configuration=configuration, lifecycle=lifecycle, command=command,
                read_saved={"op": "context"}, input_schema={"$schema": DRAFT, **schema}, fields=fields)
    if example is not MISSING:
        card["example"] = example
    if field is not None:
        card["field"] = path
        if required:
            card["omission"] = "Required in its enclosing value."
        elif "x-omission" in schema:
            card["omission"] = schema["x-omission"]
        elif "default" in schema:
            card["omission"] = f"Omit to use {json.dumps(schema['default'])}."
        else:
            card["omission"] = schema["description"]
    return card


def setup_description(starter, field=None):
    if field == "open_seconds":
        raise ConfigurationError("Set open_seconds in the full --study document", field,
                                 configuration_request("study", field), "study_only_field")
    card = configuration_card("setup", setup_schema(starter), setup_example(), field,
                              lifecycle="Fixed when creating a blank oil journal with --setup.",
                              command=f"{CLI} serve work/painting.sqlite --setup KIT.json")
    card["full_study"] = configuration_request("study")
    return card
