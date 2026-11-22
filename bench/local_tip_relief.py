"""Test whether unresolved working-surface slope redirects bristle tracks."""

from argparse import ArgumentParser
from base64 import b64decode, b64encode
from contextlib import contextmanager
import ctypes as ct
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryFile

import numpy as np
from PIL import Image, ImageDraw

import contact_audit as audit
from contact_delivery import extend_body, start
from engine import Engine, HAIR_FIELDS, NATIVE_ID
from flick_loading import stocks
from material_grid import regrid
from oil_sheet_reference import color_chroma
from pressure_cadence import wet_document
from relief_displacement import kernel
from restart import native_stream
from second_pull import image_at, study
from shoreline_contact import FIXTURES, digest, read_study
from thin_film_pressure import THIN, measures, settings
from tip_to_coat import setup
from track_continuity import measures as continuity, middle
from track_takeover import travel
from wet_tile import save

GAIN = (.6, 3.)
SAMPLES = ((4, 1.), (4, .5), (8, 1.))
LABEL = {0.: "Tuft grade", .6: "Individual slope", 3.: "Fivefold response"}

SOURCE = r"""
    // Transverse variation at the tip, relative to the wider working surface.
    // Use the firm interface for the normal reaction. Mobile film can move.
    double tip_relief_shift(float x, float y, float cs, float sn, float radius, float t,
                            double indentation) const {
        const auto height = [&](float across, float along) {
            return interfaces_at(x + across*cs - along*sn, y + across*sn + along*cs, t).first;
        };
        const auto slope = [&](float span, float along) {
            return (height(span, along) - height(-span, along)) / (2 * span);
        };
        const double average_slope =
            .25 * slope(radius, -radius) + .5 * slope(radius, 0.f) + .25 * slope(radius, radius);
        const double residual = (average_slope - slope(3.f, 0.f)) / (1000. * relief_mm_per_unit);
        const double shift = -relief_compliance_mm / relief_mm_per_unit * indentation * residual;
        return std::clamp(shift, -1.5 * radius, 1.5 * radius);
    }
"""
ANCHOR = "    void stretch_foot(Hair &a, float width, float peel, float strain, float normal, float dt, float slide,"
TOUCH = "                auto surfaces = interfaces_at(px, py, t);"
HOOKS = (
    ("        auto &batches=displacement_parcels;\n        batches.clear();",
     "        if (audit_active) ++relief_pressure_solves;\n"
     "        auto &batches=displacement_parcels;\n        batches.clear();"),
    ("        squeezed_volume=squeezed_donor=0;",
     "        squeezed_volume=squeezed_donor=0;\n        relief_pressure_solves=0;"),
    ("    int tip_relief_span = 0;", """    int tip_relief_span = 0;
    double relief_mm_per_unit = .2, relief_compliance_mm = 0;
    int relief_pressure_solves = 0;"""),
    (ANCHOR, SOURCE + ANCHOR),
    (TOUCH, TOUCH + """
                if (relief_compliance_mm > 0 && pressure > 0 && surfaces.first > gap*full_indent_um) {
                    const double indentation = std::clamp(surfaces.first / full_indent_um - gap, 0., 1.) * a.flex;
                    const float shift = float(tip_relief_shift(px, py, cs, sn, a.radius, t, indentation));
                    if (shift != 0) {
                        target_x += shift * cs;
                        target_y += shift * sn;
                        px += (a.down ? spring : 1.f) * shift * cs;
                        py += (a.down ? spring : 1.f) * shift * sn;
                        surfaces = interfaces_at(px, py, t);
                    }
                }"""),
)
ABI = r"""
extern "C" void bp_trial_relief_shift(Engine *e,double mm,double compliance) {
    e->relief_mm_per_unit=mm;
    e->relief_compliance_mm=compliance;
}
extern "C" int bp_audit_pressure_solves(const Engine *e) { return e->relief_pressure_solves; }
extern "C" double bp_tip_relief_control(double amplitude,double datum,double indentation,int scale) {
    Engine e(32*scale,32*scale,7,0xffffff,60,false,scale);
    e.full_indent_um=220.;
    e.relief_compliance_mm=.6;
    for (int y=0;y<e.h;++y)
        for (int x=0;x<e.w;++x)
            e.canvas[y*e.w+x].ground_um=float(datum+amplitude*
                std::sin(2.*3.141592653589793*((y+.5)/scale-16.)/3.));
    return e.tip_relief_shift(16.f,16.f,0.f,1.f,.65f,0.f,indentation)*e.relief_mm_per_unit;
}
"""


@contextmanager
def instrument():
    with kernel(audit.ABI + ABI, [*audit.HOOKS, *HOOKS]) as lib:
        audit.bind(lib)
        lib.bp_trial_relief_shift.argtypes = (ct.c_void_p, ct.c_double, ct.c_double)
        lib.bp_trial_relief_shift.restype = None
        lib.bp_audit_pressure_solves.argtypes = (ct.c_void_p,)
        lib.bp_audit_pressure_solves.restype = ct.c_int
        lib.bp_tip_relief_control.argtypes = (ct.c_double, ct.c_double, ct.c_double, ct.c_int)
        lib.bp_tip_relief_control.restype = ct.c_double
        yield lib


def mirrored(doc):
    ground = doc["canvas"]["ground_map"]
    values = np.frombuffer(b64decode(ground["height_um_f32le"]), "<f4")
    width = ground["width"]
    assert ground["height"] % 100 == 0
    reversed_lanes = values.reshape(-1, 100, width)[:, ::-1, :]
    ground["height_um_f32le"] = b64encode(reversed_lanes.copy().tobytes()).decode()


def controls(lib):
    result = {}
    for grid in (4, 8):
        def shift(amplitude, datum=0., indentation=.3):
            return lib.bp_tip_relief_control(amplitude, datum, indentation, grid)

        arms = [shift(50), shift(-50), shift(50, 100), shift(0, 150), shift(50, 0, 0)]
        assert arms[0] < 0 and arms[1] > 0
        np.testing.assert_allclose(arms[:3], [arms[0],-arms[0],arms[0]], atol=2e-8, rtol=0.)
        assert arms[-2:] == [0.,0.]
        result[grid] = arms
    return result


def make_coupon(support, wipe):
    ground = "prepared" if support == "mirrored prepared" else support
    doc, _ = study(.86, ground)
    setup(doc)
    doc = settings(doc, THIN)
    if support == "mirrored prepared":
        mirrored(doc)
    followers = doc["actions"][2:4]
    doc["actions"] = doc["actions"][:2]
    extend_body(doc)
    charge, action = doc["actions"]
    charge = dict(charge, tracer=1.)
    pressure = .20 if wipe == "Even" else .58
    doc["actions"] = [charge, travel(action, pressure, "alternating angle", 1),
                      *(travel(a, pressure, "straight", 1) for a in followers)]
    with Engine(doc) as brush:
        brush.apply(dict(charge, amount=.2 if wipe == "Even" else .36))
        target = stocks(brush).sum()
    return doc,target


def difference(original, paths, pitch):
    np.testing.assert_array_equal(original[:, :2],paths[:, :2])
    supported = original[:, 2] > 0
    delta_mm = np.linalg.norm(paths[:,3:]-original[:,3:],axis=1)*pitch
    both = supported & (paths[:, 2] > 0)
    return dict(contact_changed=int(np.sum(paths[:,2]!=original[:,2])),
                positions=len(paths), supported_positions=int(supported.sum()),
                shift_p99_mm=float(np.quantile(delta_mm[both],.99)) if both.any() else 0.,
                shift_max_mm=float(delta_mm[both].max()) if both.any() else 0.)


def overlaps(paths, radii):
    """Count simultaneous neighboring footprints with overlapping nominal discs."""
    tips = paths.reshape(-1, len(radii), paths.shape[1])
    np.testing.assert_array_equal(tips[:, 1:, 0], tips[:, :-1, 0])
    np.testing.assert_array_equal(np.diff(tips[:, :, 1], axis=1), 1.)
    both = (tips[:, 1:, 2] > 0) & (tips[:, :-1, 2] > 0)
    distance = np.linalg.norm(np.diff(tips[:, :, 3:], axis=1), axis=2)
    return int(np.count_nonzero(both & (distance < radii[1:] + radii[:-1])))


def late_report(fields, image, blank, doc, grid):
    factor = grid//4
    width = doc["brushes"]["flat"]
    crop = np.s_[21*factor:79*factor, 508*factor:694*factor]
    paint = fields[0][crop]
    direct = fields[1][crop]
    chroma = (color_chroma(image,2)-color_chroma(blank,2))[crop]
    values = middle(chroma,width)
    return dict(exact_gaps=float((paint==0).mean()),depth_um_percentiles=np.percentile(paint,[90,95,99,100]).tolist(),
                direct_at_least_one_um=continuity(middle(direct,width)>=1.),
                final_at_least_one_um=continuity(middle(paint,width)>=1.),
                final_at_least_five_um=continuity(middle(paint,width)>=5.),
                color_rank=continuity(values>=np.quantile(values,.75)))


def pixel_difference(before, after):
    delta = np.abs(before.astype(np.int16)-after).max(axis=2)
    return dict(max_rgb_code=int(delta.max()), pixels_above_five=int((delta>5).sum()),
                fraction_above_five=float((delta>5).mean()))


def configure_slope(brush, mm_per_unit, strength):
    brush.lib.bp_trial_relief_shift(brush.handle, mm_per_unit, strength)


def compare(doc, samples, strengths, *, crop, prefix=1, wipe=None, target=None,
            configure=configure_slope, path_summary=None, read=measures):
    """Replay matched arms from one saved starting state, with the control first."""
    results, views = {}, []
    actions = doc["actions"][prefix:]
    picture_pass = len(actions) - 1 if wipe is None else 0
    for grid in sorted({grid for grid, _ in samples}):
        case = regrid(doc, grid)
        factor = grid // 4
        rect = tuple(value * factor for value in crop)
        pitch = case["canvas"]["ground_map"]["mm_per_unit"] / grid
        tool = case["actions"][prefix]["brush"]
        with TemporaryFile() as checkpoint, Engine(case) as initial:
            if wipe is None:
                for action in case["actions"][:prefix]:
                    initial.apply(action)
            else:
                start(initial, case["actions"][0], wipe, target)
            initial.tracer_in_use = True
            parent = digest(initial, tool)
            native_stream(initial, checkpoint, writing=True)
            blank = image_at(initial, rect)
            states = np.asarray(initial.hair_states(tool)).reshape(-1, len(HAIR_FIELDS))
            radii = states[:, HAIR_FIELDS.index("radius_px")]
            for step in (step for scale, step in samples if scale == grid):
                rows = results[f"{grid}/{step:g}"] = {}
                original, original_images = [], []
                for arm, gain in enumerate(strengths):
                    with Engine(case) as brush:
                        checkpoint.seek(0)
                        native_stream(brush, checkpoint, writing=False)
                        brush.tracer_in_use = True
                        assert digest(brush, tool) == parent
                        configure(brush, pitch * grid, gain)
                        report = []
                        for i, action in enumerate(case["actions"][prefix:]):
                            row, paths, fields = read(brush, action, rect, step)
                            row["overlapping_neighbor_samples"] = overlaps(paths, radii)
                            if path_summary is not None:
                                row["motion"] = path_summary(paths, action, pitch, len(radii))
                            report.append(row)
                            rgb = image_at(brush, rect)
                            if arm:
                                row["rgb_delta"] = pixel_difference(original_images[i], rgb)
                                row["path_change"] = difference(original[i], paths, pitch)
                            else:
                                original_images.append(rgb)
                                original.append(paths)
                            if i == 0 and wipe is not None:
                                row["late"] = late_report(fields, rgb, blank, case, grid)
                            if grid == 4 and step == 1. and i == picture_pass:
                                views.append((gain, rgb if wipe is None else rgb[:100]))
                        report[-1]["rgb"] = sha256(brush.pixels()[2]).hexdigest()
                        rows[gain] = report
                    print(grid, step, gain, [round(r["laid"], 4) for r in report], flush=True)
    return results, views


def plate(path, panels, native_crop=None):
    height,width,_ = panels[0][1].shape
    detail = native_crop[1]-native_crop[0]+18 if native_crop else 0
    image = Image.new("RGB",(width+detail,len(panels)*(height+20)),"#f7f3ec")
    draw = ImageDraw.Draw(image)
    for i,(label,rgb) in enumerate(panels):
        top=(height+20)*i
        draw.text((5,top+2),label,fill="#292521")
        image.paste(Image.fromarray(rgb),(0,top+20))
        if native_crop:
            lo,hi=native_crop
            draw.text((width+18,top+2),"Native detail",fill="#292521")
            image.paste(Image.fromarray(rgb[10:-10,lo:hi]),(width+18,top+30))
    image.save(path)


def coupons(output):
    arms, views = {}, []
    fixtures = (("prepared", "Wipe left"), ("prepared", "Even"), ("prepared", "Loaded"),
                ("smooth", "Wipe left"), ("mirrored prepared", "Wipe left"))
    for support, wipe in fixtures:
        doc,target = make_coupon(support,wipe)
        crop = (0,0,doc["canvas"]["width"],300)
        samples = SAMPLES if support=="prepared" else SAMPLES[:1]
        rows,panels = compare(doc,samples,(0.,*GAIN),crop=crop,wipe=wipe,target=target)
        if support=="smooth":
            for group in rows.values():
                # The blank support is flat. Paint deposited earlier in the pass can still add slight firm relief.
                assert all(r[0]["path_change"]["shift_p99_mm"] < .001 for key,r in group.items() if key)
        arms[f"{support}, {wipe}"] = rows
        if support == "prepared":
            end = round(doc["actions"][1]["points"][-1][1]) + 24
            views.extend((f"{wipe} · {LABEL[gain]}", rgb[:, :end]) for gain, rgb in panels)
    plate(output/"Individual-tip-relief.png",views,(490,713))
    return arms


def wet(output):
    doc,prefix = wet_document()
    doc = settings(doc,THIN)
    crop = (0,0,doc["canvas"]["width"],doc["canvas"]["height"])
    rows,views = compare(doc,SAMPLES,(0.,*GAIN),crop=crop,prefix=prefix)
    plate(output / "Crossing.png", [(LABEL[gain], rgb) for gain, rgb in views])
    return rows


def painting(output):
    source = FIXTURES / "thaw-ii-shoreline.json.gz"
    doc = read_study(source)
    setup(doc)
    doc = settings(doc, THIN)
    # Use later pulls of a narrower loaded flat over a different block of water.
    charge, prefix, last = 98, 100, 103
    assert doc["actions"][charge-1]["op"]=="load"
    assert all(a["op"]=="stroke" and a["brush"]=="edge" for a in doc["actions"][charge:last])
    doc["actions"][charge-1]["tracer"] = 1.
    doc["actions"] = doc["actions"][:last]
    crop = (24,492,405,158)
    rows,views = compare(doc,SAMPLES[:2],(0.,*GAIN),crop=crop,prefix=prefix)
    plate(output / "Three-narrow-pulls.png", [(LABEL[gain], rgb) for gain, rgb in views], (120, 280))
    return dict(source_sha256=sha256(source.read_bytes()).hexdigest(),
                charge_revision=charge, tested_revisions=list(range(prefix+1,last+1)), crop=crop, results=rows)


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    cases = {case.__name__: case for case in (coupons,wet,painting)}
    parser.add_argument("case",choices=cases)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    with instrument() as native:
        result = dict(kernel=NATIVE_ID, controls=controls(native),
                      values=cases[args.case](args.output))
    save(args.output / f"{args.case}.json", result)
