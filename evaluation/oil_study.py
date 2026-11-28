"""Separate color response from material delivery on the same registered oil flicks."""
from dataclasses import replace

import numpy as np
from PIL import Image, ImageDraw

from native_cases import save
from oil_review import ROOT, VISIBILITY_THRESHOLD, coverage, oil_lift, run as daily_review
from lift_transfers import trace_lift
from engine import ENGINE_ID
from pose_clock import shape_lift

LOADS = (.55, .86, 1.)
RAMPS = {"earlier": 2., "archived": 1., "later": .5}
NOMINAL_GAP_UM = 200.


def drawdown():
    source = oil_lift.read(ROOT/"outputs/paint-physics/evidence/scumble-reference/comparison.json")["ochre"]
    fit = source["predictions"]["neutral extinction"]
    # This fit used the light card and only green on the dark card.
    # Re-evaluate the two reserved channels using the same response used on the strokes.
    card = source["cards"]["black"]
    alpha = opacity(NOMINAL_GAP_UM, fit["path"]/NOMINAL_GAP_UM)
    bare = np.array(card["unpainted"])
    opaque = 255*np.array(fit["opaque"])
    prediction = bare + (opaque-bare)*alpha
    np.testing.assert_allclose(prediction, fit["dark_prediction"], atol=1e-5, rtol=0)
    return dict(source=source["source"], capture=source["capture"], paint=source["paint"],
                nominal_gap_um=NOMINAL_GAP_UM, rate_per_um=fit["path"]/NOMINAL_GAP_UM,
                dark_backing_rgb=card["unpainted"], measured_rgb=card["coated"],
                predicted_rgb=prediction.tolist(), dark_held_abs_error_rb=np.abs(
                    prediction - card["coated"])[[0, 2]].tolist(), opaque_rgb=opaque.tolist())


def opacity(height, rate):
    return -np.expm1(-rate*height)


def minimum_body_rate(flick, head_um):
    # An opaque endpoint on the observed RGB ray must stay within the display gamut.
    # The same lower bound applies to darkening channels, which approach zero.
    room = np.where(flick.axis >= 0, 255-flick.paper, flick.paper)
    fractions = np.divide(abs(flick.axis), room, out=np.zeros(3), where=room > 0)
    required = float(fractions.max())
    if not 0 < required < 1 or head_um <= 0:
        raise ValueError(f"cannot anchor a finite color response on mark {flick.number}")
    return -np.log1p(-required)/head_um


def matched_rgb(flick, signal):
    return np.uint8(np.rint(np.clip(flick.paper + signal[..., None]*flick.axis, 0, 255)))


def authored_lifts(marks, baseline, out):
    """Apply the same two artist edits to every path and keep the subsequent prints."""
    width = max(f.photo.width for f in marks)
    stride = width + 16
    board = Image.new("RGB", (4*stride+16, 56+sum(f.photo.height+56 for f in marks)), "#faf8f1")
    draw = ImageDraw.Draw(board)
    for col, title in enumerate(("Filmed oil", "Original", "Quick lift", "Lingering lift")):
        draw.text((16+col*stride, 14), title, fill="#272b26", font_size=20)

    readings = {}
    y = 52
    for flick in marks:
        mask = flick.areas["terminal"]
        rgb, change, _, _ = baseline[flick.number]
        views = [(flick.photo, coverage(flick.observed, mask)),
                 (Image.fromarray(rgb), coverage(flick.contrast(change), mask))]
        edits = {}
        for name, speed, exponent in (("quick", 2., 1.), ("lingering", 2/3, .5)):
            motion, clock = shape_lift(flick.stroke, flick.doc, flick.end-flick.start, exponent, speed=speed)
            rgb, change, _, ledger = replace(flick, stroke=motion).replay()
            visible = coverage(flick.contrast(change), mask)
            edits[name] = dict(coverage=visible, clock=clock,
                               next_prints_mm3=[v*ledger["volume_unit_mm3"] for v in ledger["next_prints"]])
            views.append((Image.fromarray(rgb), visible))
        readings[flick.number] = edits
        for col, (image, visible) in enumerate(views):
            x = 16+col*stride
            board.paste(image, (x, y))
            draw.text((x, y+image.height+6), f"Mark {flick.number}   {visible:.2%}", font_size=14, fill="#272b26")
        y += flick.photo.height+56
    board.save(out/"lift-timing.jpg", quality=95, subsampling=0)
    return readings


def run(out):
    marks, baseline = daily_review(out, trace_transfers=True)
    card = drawdown()
    heads = []
    for flick in marks:
        if flick.number not in baseline:
            baseline[flick.number] = trace_lift(flick, VISIBILITY_THRESHOLD)
        heads.append(float(np.median(baseline[flick.number][2][flick.anchor])))
    # One rate across every mark, chosen before reading the terminal windows.
    rates = [minimum_body_rate(f, head) for f, head in zip(marks, heads, strict=True)]
    rate = max(card["rate_per_um"], *rates)
    np.savez_compressed(out/"frozen-films.npz", **{
        f"mark_{flick.number}_um": baseline[flick.number][2] for flick in marks})
    timing = authored_lifts(marks, baseline, out)
    receipt = dict(engine=ENGINE_ID, drawdown=card, common_body_matched_rate_per_um=rate, marks=[])
    board = Image.new("RGB", (850, 490), "#faf8f1")
    draw = ImageDraw.Draw(board)
    for col, title in enumerate(("Filmed oil", "Native", "Drawdown tint", "Body matched")):
        draw.text((12+210*col, 12), title, fill="#272b26", font_size=19)

    for index, (flick, head) in enumerate(zip(marks, heads, strict=True)):
        print(f"Comparing nine loads and lifts on filmed mark {flick.number} …", flush=True)
        reference = baseline[flick.number]
        native_anchor = float(np.median(flick.contrast(reference[1])[flick.anchor]))
        if native_anchor <= 0:
            raise ValueError(f"no native body contrast for mark {flick.number}")
        mask = flick.areas["terminal"]
        seen = coverage(flick.observed, mask)
        observed_paint = mask & (flick.observed > VISIBILITY_THRESHOLD)
        body_alpha = opacity(head, rate)
        endpoint = flick.paper + flick.axis/body_alpha
        result = dict(number=flick.number, observed_coverage=seen, anchor_median_um=head,
                      terminal_transfers=reference[3]["terminal_transfers"], authored_lifts=timing[flick.number],
                      anchor_native_contrast=native_anchor, minimum_rate_per_um=rates[index],
                      matched_opaque_rgb=endpoint.tolist(), grid=[])
        receipt["marks"].append(result)
        for load in LOADS:
            for ramp in RAMPS:
                archived = load == .86 and ramp == "archived"
                image, change, height, ledger = reference if archived else flick.replay(load=load, release_exponent=RAMPS[ramp])
                native = flick.contrast(change)
                matched = opacity(height, rate)/body_alpha
                item = dict(load=load, ramp=ramp, native=coverage(native, mask),
                            matched=coverage(matched, mask), matched_mae=float(np.mean(abs(matched[mask]-flick.observed[mask]))),
                            median_um_on_filmed_paint=float(np.median(height[observed_paint])),
                            deposited_mm3=ledger["on_canvas_mm3"], held_mm3=ledger["on_brush_mm3"],
                            next_prints_mm3=[v*ledger["volume_unit_mm3"] for v in ledger["next_prints"]])
                result["grid"].append(item)
                if archived:
                    raw = flick.paper + (np.array(card["opaque_rgb"])-flick.paper)*opacity(
                        height, card["rate_per_um"])[..., None]
                    result["fixed_film"] = dict(
                        # Thickness cutoff that would match the observed *area*, ignoring position.
                        equivalent_coverage_cutoff_um=float(np.quantile(height[mask], 1-seen)),
                        native=coverage(native, mask), body_matched_native=coverage(native/native_anchor, mask),
                        drawdown=coverage(flick.contrast(raw-flick.paper), mask), body_matched_drawdown=item["matched"],
                        drawdown_anchor_contrast=float(np.median(flick.contrast(raw-flick.paper)[flick.anchor])))
                    # Application gap is documented; dried local thickness is unknown.
                    result["drawdown_gap_sensitivity"] = {}
                    for gap in (100, 200, 300):
                        alpha = opacity(height, card["rate_per_um"]*NOMINAL_GAP_UM/gap)
                        tint = flick.paper + (np.array(card["opaque_rgb"])-flick.paper)*alpha[..., None]
                        result["drawdown_gap_sensitivity"][gap] = coverage(flick.contrast(tint-flick.paper), mask)
                    if index < 2:
                        photos = (flick.photo, Image.fromarray(image), Image.fromarray(np.uint8(raw.round())),
                                  Image.fromarray(matched_rgb(flick, matched)))
                        values = (seen, item["native"], result["fixed_film"]["drawdown"], item["matched"])
                        y = 61 + 211*index
                        for col, (photo, value) in enumerate(zip(photos, values, strict=True)):
                            x = 12 + 210*col
                            board.paste(photo, (x,y))
                            draw.text((x,y+174), f"Mark {flick.number}   {value:.1%}", font_size=15, fill="#272b26")
    draw.text((12, 462), "Coverage in the last third of the lift. Each optical view uses the same simulated film.",
              font_size=15, fill="#272b26")
    board.save(out/"oil-appearance.png")
    save(out/"oil-study.json", receipt)
