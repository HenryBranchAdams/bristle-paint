"""Compare two receiving-surface rules across a persistent oil charge."""

from argparse import ArgumentParser
from base64 import b64decode, b64encode
from contextlib import contextmanager
import ctypes as ct
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

import contact_audit as audit
from backings import luminance, neutral
from engine import Engine, NATIVE_ID
from local_tip_relief import SAMPLES, compare, make_coupon, plate
from material_grid import regrid
from oil_sheet_reference import color_chroma
from pressure_cadence import wet_document
from relief_displacement import kernel
from second_pull import image_at
from shoreline_contact import FIXTURES, read_study
from support_handoff import surface
from thin_film_pressure import measures
from tip_to_coat import setup
from track_continuity import measures as tracks, middle
from wet_tile import ROOT, save


STOCK, FILL, SCUMBLE, COMBINATION = "Oil-fast", "Relief fill", "Scumble", "Combined"
ARMS = (STOCK, FILL, SCUMBLE, COMBINATION)
BOUNDED = "Combined with bounded fill"
FOCUS = """        const float receiver_focus = scumble_relief ?
            ease((.64f-fullness)/.35f) * (1.f-peel) : fill_focus;"""
SPLIT = """        const float scumble_focus = scumble_relief ?
            ease((.64f-fullness)/.35f) * (1.f-peel) : 0.f;
        const float preference = fill_focus - scumble_focus;
        const bool fill_receivers = preference > 0.f;
        const float receiver_focus = fill_receivers ? std::min(preference, fill_limit) : -preference;"""
HOOKS = [
    ("    int tip_relief_span = 0;", """    int tip_relief_span = 0;
    std::array<double,3> direct_mode{};
    float fill_limit = 1.f;
    int pressure_solves = 0;"""),
    ("        squeezed_volume=squeezed_donor=0;",
     "        squeezed_volume=squeezed_donor=0;\n        direct_mode.fill(0.);\n        pressure_solves=0;"),
    ("        auto &batches=displacement_parcels;\n        batches.clear();",
     "        if (audit_active) ++pressure_solves;\n        auto &batches=displacement_parcels;\n        batches.clear();"),
    (FOCUS, SPLIT),
    ("if (fill_focus>0)", "if (fill_receivers)"),
    ("const double relief_scale=fill_focus>0 ?", "const double relief_scale=fill_receivers ?"),
    ("                qs *= 1.f - flank;",
     """                qs *= 1.f - flank;
                if (audit_active) {
                    const int mode = receiver_focus == 0 ? 0 : (fill_receivers ? 1 : 2);
                    direct_mode[mode] += double(qt) + qs;
                }"""),
]
ABI = r"""
extern "C" int bp_audit_pressure_solves(const Engine *e) { return e->pressure_solves; }
extern "C" void bp_trial_receivers(Engine *e, int fill, int crests, float limit) {
    e->fill_relief = fill != 0;
    e->scumble_relief = crests != 0;
    e->fill_limit = limit;
}
extern "C" void bp_trial_direct_modes(const Engine *e, double *out) {
    std::copy(e->direct_mode.begin(), e->direct_mode.end(), out);
}
extern "C" void bp_trial_backing(Engine *e, uint8_t shade, uint8_t *out, int x, int y, int w, int h) {
    std::vector<Color> original;
    original.reserve(size_t(w)*h);
    Color backing = rgb(0x010101u * shade);
    for (int row = y; row < y+h; ++row) {
        for (int col = x; col < x+w; ++col) {
            Color &c = e->canvas[size_t(row)*e->w+col].base;
            original.push_back(c);
            c = backing;
        }
    }
    bp_albedo(e, out, x, y, w, h);
    size_t index = 0;
    for (int row = y; row < y+h; ++row)
        for (int col = x; col < x+w; ++col)
            e->canvas[size_t(row)*e->w+col].base = original[index++];
}
"""


@contextmanager
def instrument():
    with kernel(audit.ABI + ABI, [*audit.HOOKS, *HOOKS]) as lib:
        audit.bind(lib)
        setup_types = (
            (lib.bp_audit_pressure_solves, (ct.c_void_p,), ct.c_int),
            (lib.bp_trial_receivers, (ct.c_void_p, ct.c_int, ct.c_int, ct.c_float), None),
            (lib.bp_trial_direct_modes, (ct.c_void_p, ct.POINTER(ct.c_double)), None),
            (lib.bp_trial_backing, (ct.c_void_p, ct.c_uint8, ct.POINTER(ct.c_uint8), *[ct.c_int]*4), None),
        )
        for f, args, result in setup_types:
            f.argtypes, f.restype = args, result
        yield lib


def configure(brush, _units, arm):
    # At most one quarter of the original direct request can move into valleys.
    brush.lib.bp_trial_receivers(brush.handle, int(arm in (FILL, COMBINATION, BOUNDED)),
                                 int(arm in (SCUMBLE, COMBINATION, BOUNDED)),
                                 .25 if arm == BOUNDED else 1.)


def read(brush, action, crop, step):
    row, paths, fields = measures(brush, action, crop, step)
    modes = (ct.c_double * 3)()
    brush.lib.bp_trial_direct_modes(brush.handle, modes)
    row["direct_volume_by_rule"] = dict(zip(("ordinary", "valleys", "crests"), modes, strict=True))
    return row, paths, fields


def backing_visibility(brush, rect):
    img = (ct.c_uint8 * (3 * rect[2] * rect[3]))()
    albedos = []
    original = brush.pixels(rect, albedo=True)[2]
    gray = [neutral(value) for value in (.053, .75)]
    for shade in gray:
        brush.lib.bp_trial_backing(brush.handle, shade, img, *rect)
        albedos.append(np.asarray(luminance(bytes(img))))
    assert brush.pixels(rect, albedo=True)[2] == original
    span = np.diff([luminance(bytes([shade]) * 3)[0] for shade in gray])[0]
    return (albedos[1] - albedos[0]).reshape(rect[3], rect[2]) / span


def read_coupon(brush, action, crop, step):
    scale = brush.pixels_per_unit // 4
    y = round(action["points"][0][2])
    rect = (508*scale, y-29*scale, 186*scale, 58*scale)
    before = image_at(brush, crop)
    row, paths, fields = read(brush, action, crop, step)
    width = brush.config["brushes"]["flat"]
    # Crop coordinates and the original ground stay fixed for each row.
    x, y, w, h = rect
    local = np.s_[y:y+h, x:x+w]
    thickness = fields[0][local]
    after = image_at(brush, rect)
    chroma = middle(color_chroma(after, 2) - color_chroma(before[local], 2), width)
    row["late"] = material(brush, rect, thickness)
    row["late"]["thickness_tracks"] = tracks(middle(thickness, width) >= 5.)
    row["late"]["color_tracks"] = tracks(chroma >= np.quantile(chroma, .75))
    return row, paths, fields


def material(brush, rect, thickness):
    ground = surface(brush, "ground_um", rect)
    top = surface(brush, "free_surface_um", rect)
    relief = np.diff(np.percentile(top, [5, 95]))[0]
    return dict(gaps=float((thickness == 0).mean()), thickness_um=float(thickness.mean()),
                submicron=float(((thickness > 0) & (thickness < 1)).mean()),
                body_5um_fraction=float((thickness >= 5).mean()),
                backing_visibility=float(backing_visibility(brush, rect).mean()),
                free_relief_span_um=float(relief),
                height_ground_fit=float(np.cov(ground.ravel(), top.ravel(), ddof=0)[0, 1] /
                                        ground.var()) if ground.var() > 1e-9 else None)


def fixture(support, amount):
    doc, _ = make_coupon(support, "Loaded")
    doc["wet_rework"].pop("swept_pressure_um", None)
    doc["wet_rework"].pop("swept_pressure_scope", None)
    charge, first = doc["actions"][:2]
    charge["amount"] = amount
    ground = doc["canvas"]["ground_map"]
    source = np.frombuffer(b64decode(ground["height_um_f32le"]), "<f4").reshape(ground["height"], ground["width"])
    extend = source[np.arange(500) % len(source)]
    ground.update(height=500, height_um_f32le=b64encode(extend.tobytes()).decode())
    doc["canvas"]["height"] = 500
    actions = []
    for index, ratio in enumerate((1., .66, .40, .82, .40)):
        poses = [[t, x, y+100*index, p*ratio, angle, lean] for t, x, y, p, angle, lean in first["points"]]
        actions.append(dict(first, points=poses))
    doc["actions"] = [charge, *actions]
    return doc


def coupon_plate(path, views):
    first = Image.fromarray(views[0][1])
    w, h = first.size
    detail = (510, 20, 728, 80)
    # Whole strokes in matched rows with a native crop from the loaded pull.
    page = Image.new("RGB", (w+235, (h+22)*len(views)), "#f7f3ec")
    draw = ImageDraw.Draw(page)
    for index, (label, data) in enumerate(views):
        top = (h+22)*index
        image = Image.fromarray(data)
        draw.text((5, top+3), label, fill="#292521")
        page.paste(image, (0, top+22))
        for row in range(5):
            left, low, right, high = detail
            page.paste(image.crop((left, low+100*row, right, high+100*row)), (w+12, top+42+100*row))
    page.save(path)


def coupons(output, scene):
    support, amount = {"loaded": ("prepared", .86), "partial": ("prepared", .45),
                       "smooth": ("smooth", .86)}[scene]
    doc = fixture(support, amount)
    samples = SAMPLES if scene == "loaded" else ((4, 1.), (8, 1.))
    arms = (*ARMS, BOUNDED) if scene == "loaded" else ARMS
    results, views = compare(doc, samples, arms, crop=(0, 0, 772, 500),
                             configure=configure, read=read_coupon)
    coupon_plate(output / f"{scene}.png", views)
    return results


def wet(output):
    doc, prefix = wet_document()
    crop = (0, 0, doc["canvas"]["width"], doc["canvas"]["height"])
    results, views = compare(doc, SAMPLES, (*ARMS, BOUNDED), crop=crop, prefix=prefix, configure=configure, read=read)
    plate(output / "Wet-crossing.png", views)
    return results


def receiver_detail(_output):
    """Separate thinning at newly pale sites from true gaps on the first print."""
    doc, prefix = wet_document()
    rect = (324, 144, 71, 31)
    records = {}
    for grid, step in SAMPLES:
        replay = regrid(doc, grid)
        ground = replay["canvas"]["ground_map"]
        crop = tuple(value * grid // 4 for value in rect)
        records[f"{grid}/{step:g}"] = row = {}
        for arm in (*ARMS, BOUNDED):
            with Engine(replay) as brush:
                for action in replay["actions"][:prefix]:
                    brush.apply(action)
                configure(brush, ground["mm_per_unit"], arm)
                # Use the same movement step on both parts of the sequence.
                full = (0, 0, brush.width, brush.height)
                crossing, receiver = replay["actions"][prefix:prefix+2]
                measures(brush, crossing, full, step)
                assert not np.any(surface(brush, "amount", crop))
                _, _, fields = measures(brush, receiver, crop, step)
                thick = fields[0]
                transmission = backing_visibility(brush, crop)
                if arm == STOCK:
                    baseline = fields, transmission
                    continue
                original, old_transmission = baseline
                pale = (old_transmission < .4) & (transmission >= old_transmission + .05)
                original_thick, original_as_laid, original_shifted = original
                delta = [new - old for new, old in zip(fields, original, strict=True)]
                row[arm] = dict(probe_pixels=thick.size, newly_pale=int(pale.sum()),
                                fraction=float(pale.mean()), bare_among_pale=int((pale & (thick == 0)).sum()),
                                late_thickness_change_um=float(delta[0][pale].mean()) if pale.any() else None,
                                direct_change_um=float(delta[1][pale].mean()) if pale.any() else None,
                                displacement_change_um=float(delta[2][pale].mean()) if pale.any() else None)
    return dict(crop_at_50um=rect, results=records)


def timed_relief(output):
    sys.path.insert(0, str(ROOT / "outputs/paint-physics/bench"))
    from crossing_relief import compare as score, freeze

    doc, prefix = wet_document()
    target = doc["actions"][prefix]["points"][2][0]
    base_crop = (85, 49, 44, 105)
    bands = dict(front=(107, 70, 20, 63), left=(87, 49, 19, 20), right=(87, 133, 19, 20))

    def physical(rect):
        return [value * .05 for value in rect]

    spec = dict(crop_xywh_mm=physical(base_crop), stroke_ms=target, maximum_offset_ms=1e-6,
                bands_xywh_mm={name: physical(rect) for name, rect in bands.items()})
    results = {}
    with TemporaryDirectory(dir=output) as directory:
        path = Path(directory) / "relief.npz"
        for grid in (4, 8):
            replay = regrid(doc, grid)
            ground = replay["canvas"]["ground_map"]
            crop = tuple(value * grid // 4 for value in base_crop)
            for arm in (STOCK, COMBINATION, BOUNDED):
                with Engine(replay) as brush:
                    for action in replay["actions"][:prefix]:
                        brush.apply(action)
                    configure(brush, ground["mm_per_unit"], arm)
                    entry = freeze(brush, replay["actions"][prefix], crop, ground["mm_per_unit"] / grid,
                                   ground["paint_unit_um"], spec, path)
                with np.load(path, allow_pickle=False) as frozen:
                    results.setdefault(str(grid), {})[arm] = score(entry, frozen, None, None)
    return results


def measured(output):
    # The four archived sections are solid relief from one finished painting.
    # Their spatial spread is not an estimate of repeat-to-repeat wet error.
    sys.path.insert(0, str(ROOT / "outputs/paint-physics/bench"))
    from measured_surface import ji_patches, pack
    from prepared_ground import RECT, case_study, geometry

    seed = json.loads((ROOT / "studies/artist-flat.json").read_bytes())
    setup(seed)
    seed = geometry(seed, "smooth")
    records = {}
    with TemporaryDirectory(dir=output) as directory:
        folder = Path(directory)
        starter = folder / "starter.json"
        save(starter, seed)
        surfaces = [("Smooth", seed, {})]
        for name, height, pitch, provenance in ji_patches():
            doc, info = pack(starter, seed, height, name, pitch, folder)
            surfaces.append((name, doc, provenance | info))
        for name, doc, provenance in surfaces:
            results = {}
            records[name] = dict(source=provenance, cases=results)
            for case in ("loaded", "light", "wet", "set"):
                study = case_study(doc, case)
                prefix = len(study["actions"]) - 1

                def read_region(brush, action, crop, step):
                    row, paths, fields = read(brush, action, crop, step)
                    row["body"] = material(brush, crop, fields[0])
                    return row, paths, fields

                runs, _ = compare(study, ((4, 1.), (8, 1.)), (STOCK, COMBINATION, BOUNDED),
                                   crop=tuple(RECT), prefix=prefix, configure=configure, read=read_region)
                results[case] = runs
    return records


def painting(output):
    source = FIXTURES / "thaw-ii-shoreline.json.gz"
    doc = read_study(source)
    setup(doc)
    prefix, last = 117, 127
    assert doc["actions"][prefix-1]["op"] == "load"
    assert all(a["op"] == "stroke" and a["brush"] == "edge" for a in doc["actions"][prefix:last])
    doc["actions"][prefix-1]["tracer"] = 1.
    doc["actions"] = doc["actions"][:last]
    crop = (466, 354, 234, 242)
    results, views = compare(doc, SAMPLES[:2], (*ARMS, BOUNDED), crop=crop, prefix=prefix, configure=configure, read=read)
    plate(output / "Painting-passage.png", views, (30, 210))
    return dict(source_sha256=sha256(source.read_bytes()).hexdigest(), revisions=list(range(prefix+1, last+1)),
                crop=crop, results=results)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("scene", choices=("loaded", "partial", "smooth", "wet", "painting", "timed_relief", "measured", "receiver_detail"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with instrument():
        cases = {case.__name__: case for case in (wet, painting, timed_relief, measured, receiver_detail)}
        result = cases[args.scene](args.output) if args.scene in cases else coupons(args.output, args.scene)
    save(args.output / f"{args.scene}.json", dict(kernel=NATIVE_ID, results=result))
