"""Describe a journal's paint readings from its saved setup."""
from itertools import product

from configuration_help import configuration_request, quantity
from engine import default_surface_light
from finite_film import PHYSICAL_UNIT
from journal_discovery import HEAD_FIELDS, crop_schema, default_brush, name_field, request_schema
from oil_mixture import calibration
from study_materials import light_schema, pair


def surface_light_field(canvas):
    field = light_schema("Override the light for this view. Omit or pass null for the saved lamp. "
                         "Current studies without a saved lamp show oil relief and cast shadows.")
    field.update(type=["object", "null"], default=None)
    if "ground_map" not in canvas:
        field["required"] = [*field["required"], "model"]
        field["examples"] = [default_surface_light()]
    return field


def region_field(canvas, omission="Omit or pass null for the whole canvas."):
    field = crop_schema(canvas)
    field.update(type=["array", "null"], description=f"{field['description']} {omission}")
    return field


def example_crop(canvas):
    w, h = canvas["width"], canvas["height"]
    width, height = max(1, w // 2), max(1, h // 2)
    return [(w - width) // 2, (h - height) // 2, width, height]


def observation_fields(canvas):
    return dict(crop=region_field(canvas), light=surface_light_field(canvas),
                view_divisor=quantity("Downsample the PNG by this factor along both axes. The crop and material "
                                      "readings stay in native pixels.", "native pixels per output pixel", 1, 4096,
                                      integer=True, default=1),
                paint_summary=dict(type="boolean", default=False,
                                   description="Include material amounts and coverage within the selected crop."))


def observe_detail(config):
    canvas = config["canvas"]
    summary = ("Crop in native pixels, cells and positive_cells, native_volume of deposited paint and "
               "native_mobile_volume of its workable share.")
    if "ground_map" in canvas or "charge_calibration" in config:
        summary += " Physical scale adds volume_mm3."
    if "ground_map" in canvas:
        summary += " The mapped ground adds mean_thickness_um and peak_thickness_um."
    fields = observation_fields(canvas)
    example = dict(op="observe", crop=example_crop(canvas), paint_summary=True)
    color_light = default_surface_light()
    color_light.update(ambient=1, slope_gain=0)
    color_light.pop("cast_shadow", None)
    card = dict(input_schema=request_schema("observe", fields),
                example=example, color_example=dict(example, light=color_light),
                color_example_purpose="View the same crop with surface shading and cast shadows suppressed.",
                returns="A PNG of the current paint. A crop is [left, top, width, height] in native pixels.",
                effects="Reads the current revision and writes or reuses a PNG in JOURNAL.images. A cold read "
                        "may restore a checkpoint or replay history. An existing verified view can serve an "
                        "observation without a material summary.",
                result_fields=dict(HEAD_FIELDS, image="Local PNG path for the selected crop and light.",
                                   paint_summary=summary, time_seconds="Simulated painting time in seconds.",
                                   brushes="Current brush loads in native volume units and their colors.",
                                   tools="Retained wet-tool charges in native volume units, when configured.",
                                   on_paper="Whole-canvas deposited paint in native volume units.",
                                   last_stroke="Paint deposited and picked up in native volume units, plus release details."))
    if "ground_map" in canvas:
        card["light"] = fields["light"]["examples"][0]
    return card


def measure_detail(canvas):
    codes = list(calibration()[0]["paints"])
    spellings = ["".join(letters) for code in codes for letters in product(*zip(code.upper(), code.lower()))]
    pigment = dict(type="string", enum=spellings, examples=codes)
    pigments = pair("Optional Winton opaque mixture proof. Select the tagged paint first and untagged "
                    "paint second. Codes are case-insensitive and may be identical. Omit or pass null to "
                    "skip the proof.", dict(pigment, description="Tagged pigment code."),
                    dict(pigment, description="Untagged pigment code."))
    pigments["type"] = ["array", "null"]
    fields = dict(crop=region_field(canvas), opaque_pair=pigments,
                  layers=dict(type="boolean", default=False,
                              description="Record the ordered paint depths and tracer from ground to air."))
    return dict(input_schema=request_schema("measure", fields), example=dict(op="measure", crop=example_crop(canvas)),
                returns="A ZIP of native paint fields. Set crop to measure a region.",
                effects="Writes or reuses a material ZIP in JOURNAL.images at the current revision. A cold read "
                        "may restore a checkpoint or replay history. A new layered measurement replays the "
                        "whole history with layer recording enabled.",
                result_fields=dict(HEAD_FIELDS, measurement="Local ZIP path containing the rendered appearance "
                                   "and per-cell material arrays. metadata.json records the crop, units and revision."),
                artifact_fields=dict(amount="Deposited depth per cell in native depth units.",
                                     occupied="True where any paint is present.", mobile="Workable depth in native units.",
                                     ground_um="Bare ground elevation in µm on a mapped canvas.",
                                     free_surface_um="Ground plus paint elevation in µm on a mapped canvas.",
                                     firm_surface_um="Ground plus the nonmobile paint elevation in µm on a mapped canvas.",
                                     layers="When requested, layer_offsets indexes the ordered layer_amount, "
                                            "layer_donor (native depth units) and layer_kind arrays.",
                                     opaque_mixture="Optional RGB8 PNG of the D65 opaque premixed paint color."))


def weigh_detail(config):
    calibrated = "charge_calibration" in config
    fields = dict(crop=region_field(config["canvas"], "Include a separate mass reading inside this rectangle. "
                                    "Omit or pass null for whole-painting readings only."))
    schema = request_schema("weigh", fields)
    if not calibrated:
        schema["not"] = {}
    card = dict(available=calibrated, input_schema=schema,
                prerequisite_request=configuration_request("study", "charge_calibration"),
                returns="Wet paint mass on the canvas and implements in mg.",
                effects="Reads the current paint into the reply. A cold session may restore a checkpoint or replay actions.",
                result_fields=dict(HEAD_FIELDS,
                    on_canvas="All deposited material. Each mass reading gives total_mg, donor_mg, base_mg and volume_mm3.",
                    region="Same quantities for the requested crop in native pixels.",
                    brushes="Per-brush wet mass and internal_capacity_mm3.",
                    tools="Per-wet-tool mass and capacity_mm3 when wet tools are configured.",
                    supplied="All paint loaded during this history.", wiped="Paint discarded from implements.",
                    balance_error="Unaccounted base, donor and total mass in mg.",
                    unit_volume_mm3="Cubic millimetres per unit of native paint volume.",
                    base_density_mg_per_mm3="Wet density of base paint.", donor_density_mg_per_mm3="Wet density of tagged paint."))
    if calibrated:
        card["example"] = dict(op="weigh", crop=example_crop(config["canvas"]))
    return card


def supports_relief(canvas):
    return "ground_map" in canvas and min(canvas["width"], canvas["height"]) >= 2


def relief_detail(canvas):
    crop = region_field(canvas)
    for dimension in crop["prefixItems"][2:]:
        dimension["minimum"] = 2
    for position, size in zip(crop["prefixItems"][:2], (canvas["width"], canvas["height"])):
        position["maximum"] = size - 2
    output = dict(type="string", minLength=1, pattern=r"\S", description=
                  "New directory for the captured surface. Relative paths start in the server's working "
                  "directory. Choose a path that does not already exist, including as a symbolic link.")
    schema = request_schema("capture-relief", dict(crop=crop, output=output), ("output",))
    available = supports_relief(canvas)
    if not available:
        schema["not"] = {}
    card = dict(available=available, input_schema=schema,
                prerequisites=["Use a mapped ground and a view at least two native pixels wide and high. "
                               "Choose a fresh output directory for each capture, including repeats of the example."],
                prerequisite_request=configuration_request("study", "canvas.ground_map"),
                effects="Captures the current revision into output/manifest.json and output/fields.bin, including "
                        "color, free-surface elevation and prepared ground. A cold session may restore or replay "
                        "the painting before capture.",
                result_fields=dict(capture="Absolute path to the new directory.",
                    view_xywh="View rectangle in native pixels relative to the captured halo.",
                    pitch_um="Physical distance between adjacent native samples in µm.",
                    samples="Number of captured frames.", strokes="Number of captured stroke endings.",
                    start_revision="Captured head revision.", end_revision="Same revision for this single live view.",
                    start_revision_id="Digest of the captured history.", end_revision_id="Same digest for this view.",
                    history_engine="Saved journal engine identity."))
    if available:
        card.update(example=dict(op="capture-relief", output="work/my-surface"),
                    returns="Writes the recorded color, physical height and prepared ground for a fresh-oil Studio view.",
                    still_command="python3 paint.py relief-replay still work/my-surface work/detail.png",
                    journal_replay="python3 paint.py relief-replay capture JOURNAL CAPTURE --journal",
                    movie_command="python3 paint.py relief-replay render CAPTURE MOVIE.mp4")
    return card


def trace_detail(canvas, brush):
    target = f"a saved stroke by {brush!r}" if brush else "a saved brush stroke"
    fields = dict(at=dict(type=["integer", "null"], minimum=1, description=
                          "One-based revision of a saved brush stroke, up to the head. Omit or pass null to "
                          "use the most recent stroke. If it used a wet tool, select an earlier brush stroke."),
                  crop=region_field(canvas),
                  sample_ms=quantity("Time between bristle samples during this stroke.", "milliseconds",
                                     .1, 3600000, default=20))
    return dict(input_schema=request_schema("trace", fields), example=dict(op="trace", crop=example_crop(canvas)),
                prerequisites=[f"Find {target} in context.recent_actions. The example uses the latest stroke. "
                               "Set at to the desired stroke revision when it is earlier."],
                prerequisite_request=dict(op="context"),
                effects="Replays through the selected stroke and writes a transfer ZIP in JOURNAL.images. "
                        "The crop limits transfer events and the final image. Bristle samples describe the whole brush.",
                result_fields=dict(HEAD_FIELDS, trace="Local ZIP path. metadata.json describes transfers.bin "
                                   "(time in ms, native paint and donor volumes, canvas pixels, hair indices and "
                                   "transfer kinds), hairs.npy (poses and stores) and times.npy (sample times in ms).",
                                   events="Count of recorded transfer events.", bristles="Number of sampled hairs.",
                                   samples="Number of sampled times during the stroke."))


def carry_detail(config, brush):
    canvas, names = config["canvas"], config["brushes"]
    example_brush = brush or default_brush(config)
    name = name_field(names, "Saved brush holding the source paint.")
    store = dict(type="string", enum=["tip", "belly", "skin", "pocket"],
                 description="Mark paint in the tips, internal belly, exterior skin or inter-hair pockets.")
    brush_store = pair("Select [brush name, store] as the paint source at after.", name, store)
    if brush:
        name["const"] = brush
    else:
        brush_store["type"] = ["array", "null"]
    fields = dict(after=dict(type="integer", minimum=0, description=
                             "Revision at which to mark the source paint. Zero is the blank canvas and starting "
                             "brushes. Choose a revision holding paint to measure a transfer."),
                  at=dict(type=["integer", "null"], minimum=0,
                          description="Last revision to report, from after through the current head. Omit or pass null for the head."),
                  source=region_field(canvas, "Marks paint in this rectangle at after. Omit or pass null to use "
                                      "the whole canvas or the selected brush_store."),
                  receiver=region_field(canvas, "Tracks arrivals inside this rectangle. Omit or pass null to skip that reading."),
                  routes=dict(type="boolean", default=False, description="Break marked transfers into their native "
                              "routes. Every stroke after the source through the last revision must be a brush stroke."),
                  brush_store=brush_store)
    exclusive = {"if": {"required": ["brush_store"], "properties": {"brush_store": {"type": "array"}}},
                 "then": {"properties": {"source": {"type": "null"}}}}
    schema = request_schema("carry", fields, ("after", "brush_store") if brush else ("after",), **exclusive)
    stages = ("One reading at after and after each later action. Each quantity has native_volume and "
              "native_tagged_volume. Inspect marked, on_canvas, on_brushes, brush_stores, wiped and balance_error. "
              "A receiver adds in_receiver. Strokes include deposited and picked_up, with routes when requested.")
    if "ground_map" in canvas or "charge_calibration" in config:
        stages += " This study also reports volume_mm3."
    if "charge_calibration" in config:
        stages += " Its calibration adds wet mass_mg."
    return dict(input_schema=schema,
                example=dict(op="carry", after=1, brush_store=[example_brush, "tip"], receiver=example_crop(canvas)),
                prerequisites=[f"The example starts from a load on {example_brush!r} at revision 1. Use context "
                               "to choose the actual source revision in your journal and a later mark to follow."],
                prerequisite_request=dict(op="context"),
                effects="Replays the history twice to follow the source paint and its tagged pigment. Returns the "
                        "readings in the reply and leaves the journal at its head.",
                result_fields=dict(HEAD_FIELDS, after="Revision at which the source was marked.",
                                   source_xywh="Marked canvas rectangle in native pixels, or null for a brush store.",
                                   brush_store="Source brush name and store, when selected.",
                                   receiver_xywh="Receiver rectangle in native pixels, or null when omitted.",
                                   stages=stages, history_engine="Saved journal engine identity."))


def film_palette_field(config):
    units = ["per native paint depth unit"]
    if "ground_map" in config["canvas"] or "charge_calibration" in config:
        units.append(PHYSICAL_UNIT)
    coefficient = dict(type="array", minItems=3, maxItems=3, items=dict(type="number", minimum=0))
    paint = dict(type="object", required=["absorption", "scattering", "load_color"], properties=dict(
        absorption=dict(coefficient, description="Three nonnegative absorption coefficients in the selected unit, "
                        "in linear red, green, blue order."),
        scattering=dict(coefficient, description="Three nonnegative scattering coefficients in the same unit and order."),
        load_color=dict(type="string", pattern="^#[0-9A-Fa-f]{6}$", minLength=7, maxLength=7,
                        description="Loaded #rrggbb color identifying this paint in the journal.")))
    white = dict(type="array", minItems=3, maxItems=3, items=dict(type="number", minimum=0, maximum=1),
                 description="Linear red, green and blue reflectance fractions of the white backing.")
    identity = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
    tagged = dict(type="string", description="Name in paints corresponding to tagged donor paint.")
    base = dict(type="string", description="Different name in paints identifying untagged base paint.")
    fields = dict(format=dict(const="bristle-finite-paint/1", description="Version of the finite-film calibration."),
                  basis=dict(const="linear-sRGB", description="Use the three linear sRGB bands."),
                  coefficient_unit=dict(type="string", enum=units, description="Reciprocal depth unit for "
                                        "absorption and scattering. Per micrometre needs paint_unit_um from "
                                        "the ground map or charge calibration."),
                  spectrum_to_linear_srgb=dict(const=identity, description="Identity matrix for the three linear bands."),
                  native_pair=pair("Paint names in tagged, untagged order.", tagged, base, uniqueItems=True),
                  backings=dict(type="object", properties={"white": white}, required=["white"],
                                description="Named backing spectra. The live reading uses white."),
                  paints=dict(type="object", minProperties=2, additionalProperties=paint,
                              description="Supply an entry for each of the two names in native_pair. Only the "
                                          "selected paints participate in the reading."))
    example = dict(format="bristle-finite-paint/1", basis="linear-sRGB", coefficient_unit=units[0],
                   spectrum_to_linear_srgb=identity, native_pair=["blue", "red"], backings=dict(white=[1, 1, 1]),
                   paints=dict(blue=dict(absorption=[.8, .4, .1], scattering=[.2, .2, .3], load_color="#24548f"),
                               red=dict(absorption=[.1, .4, .7], scattering=[.3, .2, .2], load_color="#963822")))
    return dict(type="object", properties=fields, required=list(fields), examples=[example],
                description="Replace native optics with a finite two-paint calibration. The example uses illustrative "
                            "coefficients. Every load through at must match the pair. A single-color load uses tracer "
                            "0 (default) for untagged or 1 for tagged. A mixed load requires the untagged color, "
                            "tagged donor_color and an explicit tracer fraction. Omit to use native optics.")


def backings_detail(config):
    canvas = config["canvas"]
    fields = dict(at=dict(type="integer", minimum=0, description="Saved revision to compare. Omit for the head."),
                  crop=region_field(canvas),
                  dark=quantity("Dark neutral backing under the paint.", "linear reflectance", 0, 1, default=.053),
                  light=quantity("Light neutral backing. Its 8-bit sRGB code must exceed the dark backing's code.",
                                 "linear reflectance", 0, 1, default=.75),
                  film_palette=film_palette_field(config))
    return dict(input_schema=request_schema("backings", fields), example=dict(op="backings", crop=example_crop(canvas)),
                effects="Replays the selected history on two neutral backings and writes their measurement ZIP "
                        "in JOURNAL.images. A film palette also records layer history for the selected crop.",
                result_fields=dict(HEAD_FIELDS, measurement="Local ZIP with bare and coated images on both backings, "
                                   "material fields, luminance comparisons and metadata.json.",
                                   window="With a film palette, counts sampled sites and defined ratios, reports bare "
                                   "fraction, fraction below contrast ratio 0.98, mean backing difference, and "
                                   "mean_thickness_um when physical paint depth is available."),
                artifact_fields=dict(amount="Total deposited native depth per cell.", tracer="Tagged native depth per cell.",
                                     contrast_ratio="Coated luminance over dark divided by coated luminance over light.",
                                     backing_difference="Coated light-minus-dark luminance divided by the bare "
                                                        "light-minus-dark difference. Undefined ratios are NaN."))


def reading_detail(operation, config, selector):
    if operation == "observe":
        return observe_detail(config)
    if operation == "measure":
        return measure_detail(config["canvas"])
    if operation == "weigh":
        return weigh_detail(config)
    if operation == "capture-relief":
        return relief_detail(config["canvas"])
    if operation == "trace":
        return trace_detail(config["canvas"], selector.get("brush"))
    if operation == "carry":
        return carry_detail(config, selector.get("brush"))
    if operation == "backings":
        return backings_detail(config)
    return {}
