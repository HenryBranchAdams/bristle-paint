"""Public inputs for a portable study's material, lighting and contact models."""
from .configuration_help import named_map, object_schema, quantity
from .engine import CAST_SHADOW_LIMITS, GAP_ROUTING, OIL_LIGHTS, OIL_RELIEF_LIGHT_LIMITS, OIL_RELIEF_LIGHT_MODEL


def choice(description, values, **annotations):
    return dict(type="string", enum=list(values), description=description, **annotations)


def pair(description, x, y, **annotations):
    return dict(type="array", minItems=2, maxItems=2, prefixItems=[x, y],
                description=description, **annotations)


def ground_schema():
    pitch = pair("Spacing between adjacent source samples along each axis. For each axis, pitch × sample count "
                 "must equal canvas pixels × mm_per_unit / pixels_per_unit within relative tolerance 1e-6.",
                 quantity("Horizontal sample spacing.", "millimetres", 1e-9, 1e6),
                 quantity("Vertical sample spacing.", "millimetres", 1e-9, 1e6), examples=[[.05, .05]])
    props = {
        "sample_id": dict(type="string", minLength=1, maxLength=256, pattern=r"\S", examples=["cotton-01"],
                          description="Nonblank identifier for the source specimen or scan."),
        "width": quantity("Number of source samples per row.", "samples", 1, 8192, integer=True),
        "height": quantity("Number of rows in the source scan.", "samples", 1, 8192, integer=True),
        "pitch_mm": pitch,
        "mm_per_unit": quantity("Physical distance covered by one material length unit. A native canvas cell "
                                "spans mm_per_unit / canvas.pixels_per_unit.", "mm / material unit", 1e-6, 1e6),
        "datum_um": quantity("Reference elevation for ground contact.", "micrometres", -1e7, 1e7),
        "full_indent_um": quantity("Indentation at full brush pressure.", "micrometres", 1e-3, 1e7),
        "paint_unit_um": quantity("Physical paint thickness per native paint-depth unit.",
                                  "micrometres / paint-depth unit", 1e-3, 1e7),
        "height_um_f32le": dict(type="string", contentEncoding="base64", contentMediaType="application/octet-stream",
                                description="Base64 encoding of width × height little-endian float32 elevations in "
                                            "row-major order. Every value must be finite and within ±10,000,000 µm. "
                                            "Each sample is four bytes; encoded length is 4 × ceil(4 × width × "
                                            "height / 3). Export the study to obtain its samples.",
                                **{"x-unit": "micrometres"}),
        "contact_sampling": choice("Read the ground on material cells, at source-scan tip locations, or over the "
                                   "source area under a tip.", ("cell", "source_tip", "source_area"), default="cell"),
        "tuft_surface": choice("Seat the tuft on the bare ground or include firm paint relief at touchdown.",
                               ("bare", "firm_at_touchdown"), default="bare"),
        "tip_transfer": choice("Modulate tip release by local relief. Scumble emphasizes raised areas; fill favors "
                               "lower areas. Omit for the standard transfer of the selected surface.",
                               ("local_relief", "scumble_relief", "fill_relief")),
        "surface_response": choice("Use nearby relative relief in release and contact. Omit for the ordinary "
                                   "surface response.", ("local_relief",)),
    }
    return object_schema(
        "Prepared ground with at most 8,388,608 sampled elevations, spanning the same physical area as the "
        "canvas. Each row runs left to right, from the top row down. Omit to use the selected unmapped support. "
        "To reuse a measured ground, export a mapped journal and preserve its canvas and ground_map.",
        props, ("sample_id", "width", "height", "pitch_mm", "mm_per_unit", "datum_um",
                "full_indent_um", "paint_unit_um", "height_um_f32le"))


def light_schema(description):
    shadow_fields = {
        "azimuth_deg": ("Direction toward the direct source, from positive x toward positive y.", "degrees"),
        "azimuth_halfwidth_deg": ("Angular half-width around the source azimuth. Zero gives one direction.", "degrees"),
        "elevation_low_deg": ("Lower edge of the source above the canvas.", "degrees"),
        "elevation_high_deg": ("Upper edge of the source, at or above its lower edge.", "degrees"),
        "direct_fraction": ("Fraction of linear RGB removed when the direct source is fully blocked.", "fraction"),
        "bias_um": ("Lift the receiving point by this physical distance when testing visibility.", "micrometres"),
    }
    shadow_schema = {key: quantity(text, unit, *CAST_SHADOW_LIMITS[key])
                     for key, (text, unit) in shadow_fields.items()}
    shadow_schema["bias_um"]["default"] = 0
    light = {
        "azimuth_deg": quantity("Light direction in the canvas plane, from positive x toward positive y.",
                                "degrees", -360, 360),
        "elevation_deg": quantity("Light angle above the surface. Zero grazes it and 90 is overhead.",
                                  "degrees", 0, 90),
        "ambient": quantity("Ambient fraction for local slope lighting. At 1, that lighting is uniform.",
                            "fraction", 0, 1),
        "model": choice("Use oil-relief-v3 for a broad window or oil-relief-v2 for sheen. Both need the oil drying clock. "
                        "Use oil-relief-v1 to light ridges by depth. Omit to use the standard raking light.", OIL_LIGHTS),
        "ground_gain": quantity("Fraction of the ground height used to light the surface. The full paint "
                                "thickness still forms its own ridges. An explicit oil lamp uses 1 when omitted.",
                                "fraction", 0, 1),
        "slope_gain": quantity("Scale the measured surface slope for oil relief shading. Zero suppresses "
                               "the shading. Requires an oil relief lamp.", "multiplier",
                               *OIL_RELIEF_LIGHT_LIMITS["slope_gain"]),
        "wet_depth_um": quantity("Paint thickness at which oil relief reaches about 63% of its full response. "
                                 "Requires an oil relief lamp.", "micrometres",
                                 *OIL_RELIEF_LIGHT_LIMITS["wet_depth_um"]),
        "cast_shadow": object_schema(
            "Optional extended light source for shadows cast by the free surface onto paint or ground. "
            "Requires an oil relief lamp. Omit to use local relief lighting alone.",
            shadow_schema, tuple(key for key in shadow_schema if key != "bias_um"),
            examples=[dict(azimuth_deg=230, azimuth_halfwidth_deg=0, elevation_low_deg=2.2,
                           elevation_high_deg=11, direct_fraction=.63)]),
    }
    legacy = dict(azimuth_deg=218, elevation_deg=32, ambient=.55)
    oil_relief = dict(legacy, model=OIL_RELIEF_LIGHT_MODEL, slope_gain=2, wet_depth_um=12)
    return object_schema(description, light, tuple(legacy), examples=[legacy, oil_relief], **{
        "if": {"required": ["model"]},
        "then": {"required": list(OIL_RELIEF_LIGHT_LIMITS)},
        "else": {"properties": dict.fromkeys((*OIL_RELIEF_LIGHT_LIMITS, "ground_gain", "cast_shadow"), False)},
    })


def canvas_schema():
    return object_schema(
        "The fixed material grid, support and optional physical ground and lighting. Width × height must be "
        "at most 8,388,608 native pixels. Canvas x increases right and y increases down.",
        {"width": quantity("Horizontal count of material cells.", "native pixels", 1, 4096, integer=True),
         "height": quantity("Vertical count of material cells.", "native pixels", 1, 4096, integer=True),
         "paper": dict(type="string", pattern="^#[0-9A-Fa-f]{6}$", minLength=7, maxLength=7,
                       description="Underlying support color as six hexadecimal RGB digits with a leading #.",
                       default="#f5efe2"),
         "support": choice("Surface receiving the paint where uncovered.", ("paper", "primed_canvas"), default="paper"),
         "pixels_per_unit": quantity("Native cells per material length unit. Controls the size of a physical "
                                     "brush and the pitch used for pressure sampling.", "pixels / material unit",
                                     1, 8, integer=True, default=1),
         "ground_map": ground_schema(),
         "light": light_schema("Save a viewing lamp. Current studies default to raised oil with cast shadows. "
                               "Oil relief on an unmapped support uses the charge calibration or studio display "
                               "scale (0.2 mm per length unit, 40 µm per paint unit). A raking lamp needs a ground map.")},
        ("width", "height"), **{"if": {"not": {"required": ["ground_map"]}},
                               "then": {"properties": {"light": {"required": ["model"]}}}})


def calibration_schema():
    units = " Inherit from canvas.ground_map if omitted; required without a map. When given in both, " \
            "values must agree within relative tolerance 1e-9."
    return object_schema(
        "Convert brush charge to physical volume and mass. Omit to use native charge units. A mapped ground "
        "alone supplies physical volume; mass requires this calibration.",
        {"mm_per_unit": quantity("Lateral scale for converting native paint to volume." + units,
                                 "mm / material unit", 1e-6, 1e6),
         "paint_unit_um": quantity("Depth scale for converting native paint to volume." + units,
                                   "micrometres / paint-depth unit", 1e-3, 1e7),
         "base_density_mg_per_mm3": quantity("Wet mass per volume for untagged paint.", "mg/mm³", 1e-6, 1e4),
         "donor_density_mg_per_mm3": quantity("Wet mass per volume for tracer paint. Omit to use base density.",
                                              "mg/mm³", 1e-6, 1e4),
         "capacity_mm3": named_map("Override capacity for configured brush names. The converted volume must "
                                   "fit the native reservoir precision. Omitted names retain native capacity.",
                                   quantity("Volume of a full brush charge.", "mm³", 1e-12, 1e12), default={})},
        ("base_density_mg_per_mm3",), examples=[{"mm_per_unit": .2, "paint_unit_um": 100,
                                                 "base_density_mg_per_mm3": 1.3}])


def feed_schema():
    props = {
        "wet_length_widths": quantity("Effective wetted length controlling the release of tip paint during travel.",
                                      "brush widths", 1e-9, 1e9),
        "recharge_seconds": quantity("Time scale for redistribution between the tip and belly during use or rest.",
                                     "seconds", 1e-9, 1e9),
        "tip_affinity": quantity("Preference for retaining a partial load at the tips. Increasing it gives the tips "
                                 "more of the available paint.", "ratio", 1e-9, 1e9, default=1),
        "light_contact": choice("Base light-contact release on paint near each contacting bristle. Omit for "
                                "the ordinary feed response.", ("local",)),
    }
    direct = ("wet_length_widths", "recharge_seconds")
    for key in direct:
        props[key]["x-omission"] = "Required for a common feed. Use by_brush instead to set feed individually."
    feed = object_schema("Feed parameters for this named brush.", props, direct,
                         examples=[{"wet_length_widths": 2, "recharge_seconds": .3}])
    by_brush = named_map("Use these parameters only on the named, configured brushes. Omitted brushes use native "
                         "feed. When using by_brush, it is the only member of brush_feed.", feed, minProperties=1,
                         examples=[{"flat": feed["examples"][0]}])
    return object_schema("Set feed for every brush using wet_length_widths and recharge_seconds, or choose "
                         "individual brushes with by_brush. Omit this setting for native feed.",
                         {**props, "by_brush": by_brush},
                         oneOf=[{"required": list(direct), "not": {"required": ["by_brush"]}},
                                {"required": ["by_brush"], "maxProperties": 1}],
                         examples=feed["examples"])


def wet_rework_schema():
    depth = quantity("Depth of mobile paint displaced at full contact. Zero turns off pressure displacement.",
                     "native paint-depth units", 0, 1e6)
    selected = named_map("Use these depths only on configured brush names. Unlisted brushes retain the "
                         "native contact law.", depth, minProperties=1, examples=[{"flat": .4}])
    step_text = ("Distance between moving pressure solves. Requires canvas.ground_map, squeeze_depth and "
                 "squeeze_routing = pressure. Choose cell for one material cell, or supply micrometres from "
                 "max(0.1, cell_pitch_um / 64) through 1,000,000. cell_pitch_um = 1000 × ground_map.mm_per_unit "
                 "/ canvas.pixels_per_unit. Omit for the ordinary pressure sampling.")
    props = {
        "full_contact_depth": quantity("Depth of wet paint a bristle can reach at full contact.",
                                       "native paint-depth units", 1e-8, 1e6),
        "squeeze_depth": dict(description="Choose one squeeze depth for all brushes, or a by_brush object "
                                          "for individual brushes. Omit for the native contact law.",
                              oneOf=[depth, object_schema("Brush-specific squeeze depths.", {"by_brush": selected},
                                                          ("by_brush",))], examples=[.4]),
        "squeeze_routing": choice("Where a moving brush sends displaced paint. Pressure moves paint down the "
                                  "contact pressure gradient; gap models use clearance under the moving brush. "
                                  "Sliding adds tangential travel, and layered modes distinguish upper and lower "
                                  "paint. Requires squeeze_depth. All gap modes require canvas.ground_map. "
                                  "Omit for ordinary squeeze routing.", ("pressure", *GAP_ROUTING)),
        "swept_pressure_um": dict(description=step_text, **{"x-unit": "micrometres for a numeric step"}, oneOf=[
            dict(type="string", const="cell", description="One material cell per step."),
            quantity(step_text, "micrometres", .1, 1e6)], examples=["cell"]),
        "swept_pressure_scope": choice("Apply swept substeps to thin film only. Requires swept_pressure_um. "
                                       "Omit to use swept substeps across film thicknesses.", ("thin_film",)),
        "min_conducting_film_um": quantity("Minimum film thickness that conducts pressure flow. Requires a "
                                           "mapped ground and pressure routing; omit for the native threshold.",
                                           "micrometres", 0, 1e6),
        "pressure_solver": choice("Use the faster pressure solve. Requires pressure routing. Omit for the "
                                  "ordinary pressure solver. Turbo caps the solve at 48 iterations.", ("fast", "turbo")),
        "peak_slump_um": quantity("Spread mobile peaks above this height. Requires a ground map or charge calibration.",
                                  "micrometres", 1, 1e5),
        "pressure_relief": choice("Account for set underpaint relief when pressure routes thin paint. Requires "
                                  "pressure routing. Omit for the ordinary pressure surface.", ("set_underpaint",)),
        "pickup_layers": choice("Surface draws from the coats within reach in order. Requires ordered buried_optics "
                                "without layered-slide or layered-flow. Workable pools the buried colors. "
                                "Omit for pickup from the ordinary exposed stores.", ("workable", "surface")),
        "drying_clock": choice("Oil tracks pigment, film depth and exposure in real seconds. Requires surface pickup, "
                               "a ground_map and open_seconds omitted or 86400. Deposition uses a fixed cutoff. "
                               "Both require bristle-paint/2.", ("deposition", "oil")),
        "contact_boundary": choice("Split contact when the brush lifts to zero pressure. Omit for ordinary "
                                   "pose reduction at lift.", ("lift_off",)),
        "buried_optics": choice("Preserve the order of buried paint colors during reworking. Requires "
                                "bristle-paint/2 without leveling. Omit for aggregate buried color.", ("ordered",)),
    }
    pressure_fields = ("swept_pressure_um", "min_conducting_film_um", "pressure_solver", "pressure_relief")
    return object_schema(
        "Settings for contact, pickup and displacement through a wet layer. Omit for the standard contact model.",
        props, ("full_contact_depth",), dependentRequired={"squeeze_routing": ["squeeze_depth"],
                                                          "swept_pressure_scope": ["swept_pressure_um"]},
        allOf=[{"if": {"anyOf": [{"required": [field]} for field in pressure_fields]},
                "then": {"required": ["squeeze_routing"], "properties": {"squeeze_routing": {"const": "pressure"}}}},
               {"if": {"required": ["drying_clock"], "properties": {"drying_clock": {"const": "oil"}}},
                "then": {"required": ["pickup_layers"], "properties": {"pickup_layers": {"const": "surface"}}}},
               {"if": {"required": ["pickup_layers"], "properties": {"pickup_layers": {"const": "surface"}}},
                "then": {"required": ["buried_optics"], "properties": {
                    "squeeze_routing": {"not": {"enum": ["layered-slide", "layered-flow"]}}}}}],
        examples=[dict(full_contact_depth=.8, squeeze_depth=.4, squeeze_routing="pressure")])


def leveling_schema():
    props = {
        "capillary_rate": quantity("Coefficient for capillary flow of mobile paint while the clock advances. "
                                   "Higher values level a ridge faster.", "native capillary coefficient",
                                   1e-12, 100),
        "yield_threshold": quantity("Minimum modeled stress for flow between neighboring cells.",
                                    "native yield stress", 0, 1e12),
        "curvature": choice("Use the small-slope approximation or the graph curvature of the free surface.",
                            ("small_slope", "graph"), default="small_slope"),
        "depth_to_length": quantity("Slope scale for graph curvature. With a ground map or charge calibration "
                                    "use paint_unit_um / (1000 × mm_per_unit). An explicit value must match "
                                    "within relative tolerance 1e-9. Required for graph curvature without "
                                    "either unit source.", "depth / lateral length", 1e-12, 1e10),
        "step_control": choice("Choose the largest global peak or the mobility across neighboring faces to set "
                               "the time step.", ("global_peak", "face_mobility"), default="global_peak"),
        "timestep_fraction": quantity("Fraction of the limiting stable time step used for each flow update.",
                                      "fraction", 1e-6, 1, default=1),
    }
    return object_schema(
        "Enable resting capillary flow. Omit to keep resting leveling off. Incompatible with a brayer "
        "and wet_rework.buried_optics.", props, ("capillary_rate", "yield_threshold"),
        allOf=[{"if": {"required": ["depth_to_length"]}, "then": {
            "required": ["curvature"], "properties": {"curvature": {"const": "graph"}}}}],
        examples=[dict(capillary_rate=.001, yield_threshold=0)])


def tip_profile_schema():
    sample = pair("One transverse sample, given as position and tip recession.",
                  quantity("Position across the ferrule from the first edge to the opposite edge.",
                           "fraction of ferrule width", 0, 1),
                  quantity("Tip recession at this position.", "micrometres", -1e7, 1e7), examples=[[0, 15]])
    profile = dict(type="array", minItems=2, maxItems=8192, items=sample, examples=[[[0, 15], [1, 0]]],
                   allOf=[{"prefixItems": [{"prefixItems": [{"const": 0}]}]}],
                   description="Two to 8192 samples in strictly increasing order. The first position must be "
                               "zero and the last must be one.")
    return named_map("Set tip shape across each configured brush on a mapped ground. Omitted brushes use "
                     "the ordinary tip geometry.", profile, minProperties=1)
