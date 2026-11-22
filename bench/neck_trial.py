"""Test a hysteretic, inventory-limited tip-to-surface connection."""
import argparse
from contextlib import contextmanager
import ctypes as ct
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from coat_pulses import FINE
from contact_delivery import extend_body, gesture, start
from flick_loading import stocks
from material_grid import regrid
from oil_sheet_reference import color_chroma, sample_phase, strip
from relief_displacement import kernel
from second_pull import image_at, study
from support_handoff import check_ledger
from track_reference import interruption
from wet_tile import Engine, NATIVE_ID


BUNDLE_ANCHOR = '''        if (swept_pressure) {
            advance_swept_pressure(sweeps,stamp,t,distance,b.width);'''
BUNDLE = '''        if (trial_bridge == 4 && squeeze_depth >= 0 && pressure > 0) {
            auto &hairs = b.hairs;
            const float group_span = std::clamp(.11f * b.width, 2.f, 7.f);
            const float root_width = b.width * .5f * splay;
            for (size_t first = 0; first < hairs.size();) {
                size_t last = first + 1;
                while (last < hairs.size() && hairs[last].bridged_left &&
                       (hairs[last].u - hairs[first].u) * root_width < group_span)
                    ++last;
                size_t connected = 0, active = 0;
                for (size_t i = first; i < last; ++i) {
                    if (hairs[i].supported()) {
                        active++;
                        connected += hairs[i].trial_bridge_open;
                    }
                }
                if (last - first > 1 && active) {
                    // A shared neck can be sustained when at least two thirds
                    // of its contacting hairs still have a local connection.
                    bool shared = 3 * connected >= 2 * active;
                    for (size_t i = first; i < last; ++i)
                        hairs[i].trial_shared_open = shared;
                } else {
                    hairs[first].trial_shared_open = hairs[first].trial_bridge_open;
                }
                first = last;
            }
        }
'''

HEAD = """            float dir_x = swept > .0001f ? ux : -sn, dir_y = swept > .0001f ? uy : cs;
            if (!entering && travel > .0001f) {
                dir_x = (a.x - old_x) / travel;
                dir_y = (a.y - old_y) / travel;
            }"""

BRIDGE = r"""
            if (trial_bridge && full_indent_um > 0 && travel > .0001f) {
                // Approximate the long-axis edge of the flattened hair.
                // Its effective curvature and contact angle are unmeasured.
                double arm=trial_arm*a.radius;
                double edge=trial_arm*trial_arm*a.tip_overlap*full_indent_um;
                double leading=interfaces_at(a.x+arm*dir_x,a.y+arm*dir_y,t).second;
                double trailing=interfaces_at(a.x-arm*dir_x,a.y-arm*dir_y,t).second;
                double head=a.nominal_approach*full_indent_um+std::min(leading,trailing)-edge;
                double coat=(a.tip.amount+a.skin.amount)*paint_unit_um/(pi*a.radius*a.radius);
                double reach=std::sqrt(std::max(0.,coat)*trial_length);
                bool supported=a.mechanical_contact||a.immersed_only;
                bool was=a.trial_bridge_open;
                // Two thresholds on the same aperture guarantee a stationary
                // interface cannot alternate merely from re-evaluation.
                a.trial_bridge_open=supported && (head>=0 || (trial_bridge>=2 && was && head>=-reach));
                if (!was && a.trial_bridge_open) bridge_counts[0]++;
                if (was && !a.trial_bridge_open) bridge_counts[1]++;
                if (supported) {
                    bridge_counts[2]+=travel;
                    if (!a.trial_bridge_open) bridge_counts[3]+=travel;
                    bridge_counts[4]+=head*travel;
                    bridge_counts[5]+=reach*travel;
                }
            }"""

HOOKS = [
    ("    bool bridged_left = false;",
     "    bool bridged_left = false;\n    bool trial_bridge_open=false, trial_shared_open=false;"),
    ("struct Engine {", """struct Engine {
    int trial_bridge=0;
    double trial_arm=.9,trial_length=12,trial_closed=.2;
    std::array<double,8> bridge_counts{};"""),
    (HEAD, HEAD+BRIDGE),
    ("                a.down = false;\n                a.x = target_x;",
     "                a.down = false;\n                a.trial_bridge_open=false;\n                a.x = target_x;"),
    ("        previous_solids.clear();\n        for (Hair &a : b.hairs) {\n            a.down = false;",
     "        previous_solids.clear();\n        for (Hair &a : b.hairs) {\n            a.down = false;\n            a.trial_bridge_open=false;"),
    ("        float tip_budget = a.tip.amount, tip_share = 1.f, swept_tip = 0;", """        float bridge_gain=1.f;
        if (trial_bridge && full_indent_um>0 && !(trial_bridge==4 ? a.trial_shared_open : a.trial_bridge_open)) {
            // Conserve this paint in its original bristle. Leave thin
            // mechanical transfer and the independent flank/lift routes.
            bridge_counts[6]+=wanted;
            bridge_gain=blend(trial_closed,1.,peel);
            wanted*=bridge_gain;
        }
        bridge_counts[7]+=wanted;
        float tip_budget = a.tip.amount, tip_share = 1.f, swept_tip = 0;"""),
    ("            tip_share = std::min(1.f, tip_budget / wanted);",
     "            if (trial_bridge>=3) tip_budget*=bridge_gain;\n            tip_share = std::min(1.f, tip_budget / wanted);"),
]
ABI = r"""
extern "C" void bp_trial_neck(Engine *e,int mode,double arm,double length,double closed) {
    e->trial_bridge=mode;
    e->trial_arm=arm;
    e->trial_length=length;
    e->trial_closed=closed;
    e->bridge_counts.fill(0);
}
extern "C" void bp_trial_neck_stats(Engine *e,double *out) {
    std::copy(e->bridge_counts.begin(),e->bridge_counts.end(),out);
}
extern "C" void bp_trial_neck_state(Engine *e,int brush,double *out) {
    for (const Hair &h:e->brushes[brush].hairs) *out++=h.trial_bridge_open;
}
"""
WIDTH_HOOKS = [
    ("    float local_tip_tooth(const Cell &c) const {",
     "    float trial_direct_scale = 1.f;\n    float local_tip_tooth(const Cell &c) const {"),
    ("        EllipticFootprint tip_area, pickup_area, sheet_area, flank_area;",
     """        EllipticFootprint tip_area, pickup_area, sheet_area, flank_area, direct_area;
        const bool narrow_direct = trial_direct_scale < 1.f;
        const float direct_across = tip_across * trial_direct_scale;
        const float direct_norm = norm / trial_direct_scale;
        if (narrow_direct && (integrate_footprint || !contact_ground.limits.empty()))
            direct_area = EllipticFootprint::oriented(tip_along, direct_across, ux, uy, half_dx, half_dy);"""),
    ("                float sheet = 0;\n",
     """                if (narrow_direct) {
                    float across = (ux * ry - uy * rx) / direct_across;
                    shape = (integrate_footprint ? direct_area.mean<false>(rx, ry, pitch)
                                                  : std::max(0.f, 1.f - dx*dx - across*across)) * direct_norm;
                }
                float sheet = 0;
"""),
    ("                                                                  a.tip_overlap*full_indent_um,tip_area);",
     "                                                                  a.tip_overlap*full_indent_um,narrow_direct?direct_area:tip_area);"),
]
WIDTH_ABI = r"""
extern "C" void bp_trial_direct_width(Engine *e,float scale) {
    e->trial_direct_scale=scale;
}
"""
PTR = np.ctypeslib.ndpointer(dtype=np.float64, flags="C_CONTIGUOUS")
MODES = {0: "Stock", 1: "Instant opening", 2: "Finite reach, request only",
         3: "Finite reach, request and tip allowance", 4: "Bundle connection"}
LABELS = (
    "attachments", "ruptures", "supported_travel", "closed_travel",
    "aperture_times_travel", "reach_times_travel", "nominal_closed_request",
    "adjusted_requested_volume",
)


def bind(lib):
    lib.bp_trial_neck.argtypes = [ct.c_void_p, ct.c_int, ct.c_double, ct.c_double, ct.c_double]
    lib.bp_trial_neck_stats.argtypes = [ct.c_void_p, PTR]
    lib.bp_trial_neck_state.argtypes = [ct.c_void_p, ct.c_int, PTR]
    for name in ("bp_trial_neck", "bp_trial_neck_stats", "bp_trial_neck_state"):
        getattr(lib, name).restype = None


@contextmanager
def instrument(finer):
    with kernel(ABI + WIDTH_ABI, [*HOOKS, *WIDTH_HOOKS, (BUNDLE_ANCHOR, BUNDLE + BUNDLE_ANCHOR),
                                 *(FINE if finer else [])]) as lib:
        bind(lib)
        lib.bp_trial_direct_width.argtypes = [ct.c_void_p, ct.c_float]
        lib.bp_trial_direct_width.restype = None
        yield lib


def fixture(support, finer_grid):
    doc, _ = study(.86, support)
    doc.pop("leveling")
    doc["canvas"]["ground_map"]["tip_transfer"] = "local_relief"
    doc["wet_rework"]["pressure_solver"] = "fast"
    extend_body(doc)
    if finer_grid:
        doc = regrid(doc, 8)
    load = doc["actions"][0]
    with Engine(doc) as brush:
        brush.apply(dict(load, amount=.36))
        target = stocks(brush).sum()
    return doc, load, target


def direct_width(value):
    fraction = float(value)
    if not 0 < fraction <= 1:
        raise argparse.ArgumentTypeError("direct width must be greater than zero and at most one")
    return fraction


def view(brush, action, width):
    span = tuple(round(action["points"][k][1]) for k in (0, -1))
    center = round(action["points"][0][2])
    margin = round(.8 * width)
    right = min(brush.width, span[1] + round(.5 * width))
    rgb = image_at(brush, (0, center - margin, right, 2 * margin))
    chroma = color_chroma(rgb, 2)
    lane, _ = strip(chroma, span, (margin, margin), width)
    body, _ = sample_phase(lane, span, "body")
    return rgb, body


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    results = {}
    with instrument(args.fine) as lib:
        for support in args.support:
            doc, load, target = fixture(support, args.grid)
            width = doc["brushes"]["flat"]
            for case in args.case:
                for pressure in args.pressure:
                    key = f"{support}/{case}/{pressure}"
                    scale = None
                    results[key] = {}
                    images = {}
                    for mode in args.mode:
                        with Engine(doc) as brush:
                            start(brush, load, case, target)
                            lib.bp_trial_direct_width(brush.handle, args.direct_width)
                            rows = []
                            images[mode] = []
                            for move in doc["actions"][1:4]:
                                action = gesture(move, pressure)
                                lib.bp_trial_neck(brush.handle, mode, args.arm, args.length, args.closed)
                                brush.apply(action)
                                stats = brush.stats()["last_stroke"]
                                _, ledger = check_ledger(brush)
                                diagnostics = np.empty(len(LABELS), dtype=np.float64)
                                lib.bp_trial_neck_stats(brush.handle, diagnostics)
                                rgb, body = view(brush, action, width)
                                if scale is None:
                                    scale = float(np.quantile(body, .95))
                                contrast = (body / scale).T
                                breaks = {str(cut): interruption(contrast,np.isfinite(contrast),width,cut)
                                          for cut in (.40, .65)}
                                rows.append(dict(deposit=stats["deposited"], displacement=stats["displaced_volume"],
                                                 pickup=stats["picked_up"], breaks=breaks, ledger=ledger,
                                                 neck=dict(zip(LABELS, diagnostics.tolist()))))
                                images[mode].append(rgb)
                        results[key][mode] = rows
                        print(key, mode, [round(row["deposit"],2) for row in rows],
                              [(row["breaks"]["0.65"]["breaks"],row["breaks"]["0.65"]["break_then_resume"])
                               for row in rows],
                              [(int(row["neck"]["ruptures"]),round(row["neck"]["closed_travel"]/
                                max(1.,row["neck"]["supported_travel"]),3)) for row in rows],flush=True)
                    if not args.no_images:
                        save(args.output, key, images)
    report = dict(kernel=NATIVE_ID, finer=args.fine, grid=args.grid,
                  parameters=dict(arm=args.arm, neck_length_um=args.length, closed_gain=args.closed,
                                  direct_width=args.direct_width), cases=results)
    (args.output / "results.json").write_text(json.dumps(report, indent=2)+"\n")


def save(output, key, arms):
    height, width, _ = next(iter(arms.values()))[0].shape
    label_height = 18
    sheet = Image.new("RGB", (width, len(arms) * (3 * height + label_height)), "#f8f3e7")
    labels = ImageDraw.Draw(sheet)
    top = 0
    for mode, pulls in arms.items():
        labels.text((4,top+2),MODES[mode],fill="black")
        top += label_height
        for pixels in pulls:
            sheet.paste(Image.fromarray(pixels),(0,top))
            top += height
    sheet.save(output / (key.replace("/","-").replace(" ","-")+".png"))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--pressure",type=float,nargs="+",default=(.32,.58))
    parser.add_argument("--mode",type=int,nargs="+",choices=MODES,default=(0,3))
    parser.add_argument("--support",nargs="+",choices=("prepared","smooth"),default=("prepared","smooth"))
    parser.add_argument("--case",nargs="+",choices=("Wipe left","Loaded"),default=("Wipe left","Loaded"))
    parser.add_argument("--arm",type=float,default=.9)
    parser.add_argument("--length",type=float,default=12)
    parser.add_argument("--closed",type=float,default=.2)
    parser.add_argument("--direct-width",type=direct_width,default=1.)
    parser.add_argument("--grid",action="store_true")
    parser.add_argument("--fine",action="store_true")
    parser.add_argument("--no-images",action="store_true")
    run(parser.parse_args())
