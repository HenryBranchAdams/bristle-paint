"""Help for trying paint actions and keeping an actual returned choice."""
from journal_discovery import HEAD_FIELDS, lookup, request_schema


def trial_examples(canvas, actions, lifting):
    w, h = canvas["width"], canvas["height"]
    width, height = max(1, w // 2), max(1, h // 2)
    crop = [(w - width) // 2, (h - height) // 2, width, height]
    view = dict(op="preview-stroke", crop=crop, guard_crop=[0, 0, max(1, w // 8), max(1, h // 8)])
    stroke = actions[-1]
    lighter = dict(stroke, points=[[t, x, y, pressure / 2, *angle] for t, x, y, pressure, *angle in stroke["points"]])
    result = dict(single_example=dict(view, actions=actions),
                  example=dict(view, overlay=True, variants=[dict(label="trial", actions=actions),
                               dict(label="lighter pressure", actions=[*actions[:-1], lighter])]))
    if lifting:
        result["prerequisites"] = ["Place the pad's stroke over workable paint for a lift. Inspect the intended "
                                   "passage with check_passage. Its paint_summary.native_mobile_volume measures "
                                   "workable paint inside the crop."]
        result["check_passage"] = dict(op="observe", crop=crop, paint_summary=True)
    return result


def keep_detail():
    token = dict(type="string", minLength=64, maxLength=64, pattern="^[0-9a-f]{64}$",
                 description="Copy the token from the chosen trial's keep object. This journal must still have "
                             "the matching local choice receipt.")
    return dict(input_schema=request_schema("keep-preview", dict(token=token), ("token",)),
                trial_lookup=lookup(operation="preview-stroke"),
                effects="Send the returned keep object verbatim. It records every action in the chosen trial "
                        "together at the previewed head, advancing one revision per action. Retrying an accepted "
                        "choice returns its original receipt, even after later edits.",
                result_fields=dict(HEAD_FIELDS, repeated="True when the chosen actions were already accepted.",
                                   last_stroke="Transfer on the accepted stroke, including picked_up and deposited "
                                               "in native volume units.",
                                   brushes="Retained charge on the brushes after the stroke.",
                                   tools="Retained charge on each configured wet tool, when present."))
