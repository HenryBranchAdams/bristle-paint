"""Help for trying paint actions and keeping an actual returned choice."""
from .charge_discovery import charge_schema, example_color
from .gesture_discovery import stroke_schema
from .journal_discovery import DiscoveryError, HEAD_FIELDS, edit_fields, error_reply, lookup, request_schema
from .passage_help import example_crop, region_field, surface_light_field


def trial_error(message, field, reason="invalid_value", **selector):
    return DiscoveryError(str(message), reason, field, lookup(operation="preview-stroke", **selector))


def nested_error(error, action, location, config):
    # The same action validator supplies the failing field for authored and trial actions.
    hint = error_reply(action, error, config)
    if "field" in hint:
        location += "." + hint["field"]
    selector = {key: value for key, value in hint["recover"].items() if key in ("brush", "tool")}
    return trial_error(error, location, hint["reason"], **selector)


def preview_schema(config, selector, max_variants, max_pixels, divider_width):
    canvas = config["canvas"]
    bodies = {"stroke": stroke_schema(config, selector), "wipe": charge_schema("wipe", config, selector)}
    pad = "tool" in selector and config["tools"][selector["tool"]]["kind"] == "pad"
    if not pad:
        bodies["load"] = charge_schema("load", config, selector)
    description = ("Try zero or more loads or wipes, then exactly one final stroke. Each item is a bare action. "
                   "Omit id, if_revision, if_revision_id, preview and view_divisor inside each action. "
                   "Place any head guards on preview-stroke itself.")
    if selector:
        description += " These actions use the selected implement. Ask for preview-stroke without a selector to mix implements."
    if pad:
        description += " The pad picks up paint by stroking the wet canvas."
    # JSON Schema counts the single stroke. The handler also checks its position in an unbounded sequence.
    items = {"oneOf": [{"$ref": f"#/$defs/{name}"} for name in bodies]}
    bodies["actions"] = dict(type="array", minItems=1, items=items, description=description,
                             contains=dict(type="object", required=["op"], properties=dict(op=dict(const="stroke"))),
                             minContains=1, maxContains=1)
    actions = {"$ref": "#/$defs/actions"}
    label = dict(type="string", minLength=1, pattern=r"\S",
                 description="Name this choice. Include a non-whitespace character and use a distinct label for each variant.")
    variant = dict(type="object", properties=dict(label=label, actions=actions), required=["label", "actions"],
                   additionalProperties=False)
    guards = edit_fields(canvas, preview_default=False)
    props = dict(actions=actions,
                 variants=dict(type="array", minItems=1, maxItems=max_variants, uniqueItems=True, items=variant,
                               description=f"Compare named action sequences from the same head. With N alternatives "
                                           f"the combined PNG must fit {max_pixels:,} pixels. Its size is "
                                           f"(width + N × (width + {divider_width})) × height using the selected crop. "
                                           "This comparison limit applies only to variants."),
                 crop=region_field(canvas), light=surface_light_field(canvas),
                 guard_crop=region_field(canvas, "Compare this separate rectangle before and after each trial. "
                                                 "Omit or pass null to skip the guard readings."),
                 overlay=dict(type="boolean", default=False, description="Also write a PNG tinting the changed RGB "
                              "pixels in the trials. The before panel in a comparison retains its original colors."),
                 if_revision=dict(guards["if_revision"], description="Require the head action count from context "
                                  "at the start of the trial. Omit or pass null to use the current count."),
                 if_revision_id=dict(guards["if_revision_id"], description="Require the exact head digest from context "
                                     "at the start of the trial. Omit or pass null to use the current head."))
    return request_schema("preview-stroke", props, oneOf=[{"required": ["actions"]}, {"required": ["variants"]}],
                          **{"$defs": bodies})


def trial_examples(canvas, actions, lifting):
    w, h = canvas["width"], canvas["height"]
    crop = example_crop(canvas)
    view = dict(op="preview-stroke", crop=crop, guard_crop=[0, 0, max(1, w // 8), max(1, h // 8)])
    stroke = actions[-1]
    if "path" in stroke:
        path = stroke["path"]
        lighter = dict(stroke, path=dict(path, pressure=[[s, pressure / 2] for s, pressure in path["pressure"]]))
    else:
        lighter = dict(stroke, points=[[t, x, y, pressure / 2, *angle] for t, x, y, pressure, *angle in stroke["points"]])
    result: dict = dict(single_example=dict(view, actions=actions),
                        example=dict(view, overlay=True, variants=[dict(label="trial", actions=actions),
                                     dict(label="lighter pressure", actions=[*actions[:-1], lighter])]))
    if lifting:
        result["prerequisites"] = ["Place the pad's stroke over workable paint for a lift. Inspect the intended "
                                   "passage with check_passage. Its paint_summary.native_mobile_volume measures "
                                   "workable paint inside the crop."]
        result["check_passage"] = dict(op="observe", crop=crop, paint_summary=True)
    return result


def preview_detail(config, selector, stroke, max_variants, max_pixels, divider_width):
    canvas = config["canvas"]
    lifting = "tool" in selector and config["tools"][selector["tool"]]["kind"] == "pad"
    actions = [stroke] if lifting else [dict(op="load", color=example_color(config), amount=.8, **selector), stroke]
    guard = "With guard_crop, rgb_equal and amount_equal report exact equality of the rendered pixels and paint amount."
    material = ("Material inside the crop, including positive_cells, native_volume of paint and "
                "native_mobile_volume of workable paint.")
    if "ground_map" in canvas or "charge_calibration" in config:
        material += " volume_mm3 reports the physical volume."
    if "ground_map" in canvas:
        guard += " free_surface_um_equal compares the mapped free surface in micrometres."
        material += " mean_thickness_um and peak_thickness_um report mapped paint thickness in micrometres."
    results = dict(HEAD_FIELDS, crop="Rectangle viewed in native canvas pixels.",
                   before_image="Original native-scale PNG of the crop, shared by all candidates.",
                   paint_before=material,
                   variants="Named results in request order. For a single actions request the candidate fields "
                            "appear directly on the reply.",
                   label="Name of this variant, copied from the request.",
                   comparison_image="For variants, one PNG of the original followed by each candidate in request order.",
                   overlay_image="Additional PNG when overlay is true, highlighting RGB changes within the viewed crop.",
                   image="Candidate PNG under the same crop and light as before_image.",
                   rgb_change="changed_sites counts altered RGB pixels inside the crop. bounds_xyxy_exclusive gives "
                              "[left, top, right, bottom] in canvas pixels, or null when every pixel matches.",
                   paint_after="Material summary after the trial in the same units and crop as paint_before.",
                   guard=guard,
                   trial_stats="Simulated last_stroke.picked_up and last_stroke.deposited in native volume units, "
                               "retained brushes and configured tools, including each wet tool's load and donor volume.",
                   keep="Ready-to-send request for this choice. Copy keep from a single trial or variants[i].keep "
                        "from the selected named variant.")
    return dict(**trial_examples(canvas, actions, lifting),
                input_schema=preview_schema(config, selector, max_variants, max_pixels, divider_width),
                controls=f"Try one actions sequence or compare 1 to {max_variants} named variants. Direct edits "
                         "require IDs. Inside the trial, use bare loads or wipes followed by one stroke. "
                         "Check the guard readings before sending a keep request. A choice is available even "
                         "when the mark changes the guard crop.",
                returns="Open comparison_image for the original and alternatives in order. Send a variant's keep object to paint it.",
                effects="Reads the current head and simulates each candidate on a temporary copy of the same paint "
                        "and retained charges. It may replay history, writes trial PNGs and local choice receipts, "
                        "and leaves the revision intact. Keeping the chosen actions advances it.",
                result_fields=results, read_head=dict(op="context"), keep_lookup=lookup(operation="keep-preview"))


def keep_detail():
    token = dict(type="string", minLength=64, maxLength=64, pattern="^[0-9a-f]{64}$",
                 description="Copy the token from the chosen trial's keep object. This journal must still have "
                             "the matching local choice receipt.")
    return dict(input_schema=request_schema("keep-preview", dict(token=token), ("token",)),
                trial_lookup=lookup(operation="preview-stroke"),
                request_from="variants[].keep or the single trial's keep",
                returns="Saves the chosen actions together at the previewed head. A retry returns the saved revision.",
                stale_choice="An intervening edit can make an unused choice stale. Follow the error's recover request "
                             "for the current head and retry_preview to try the chosen actions on that paint.",
                effects="Send the returned keep object verbatim. It records every action in the chosen trial "
                        "together at the previewed head, advancing one revision per action. Retrying an accepted "
                        "choice returns its original receipt, even after later edits.",
                result_fields=dict(HEAD_FIELDS, repeated="True when the chosen actions were already accepted.",
                                   last_stroke="Transfer on the accepted stroke, including picked_up and deposited "
                                               "in native volume units.",
                                   brushes="Retained charge on the brushes after the stroke.",
                                   tools="Retained charge on each configured wet tool, when present."))
