"""Separate a physically held tip and a sweep with dry sliding resistance."""

from argparse import ArgumentParser
from contextlib import contextmanager
import ctypes as ct
from hashlib import sha256
from pathlib import Path

import numpy as np

import contact_audit as audit
from contact_delivery import start
from engine import Engine
from local_tip_relief import SAMPLES, compare, make_coupon, plate
from material_grid import regrid
from pressure_cadence import wet_document
from relief_displacement import kernel
from shoreline_contact import FIXTURES, read_study
from support_handoff import check_ledger
from thin_film_pressure import THIN, settings
from tip_to_coat import setup
from wet_tile import NATIVE_ID, save

BASE = "Baseline"
DRAG = "Sliding drag"
CATCH = "Catch and release"
LIMIT = "Rate limit"
BOTH = "Catch and rate limit"
# Length scales the static threshold. Its negative sign selects sliding drag
# with the same kinetic resistance and no stronger static threshold.
# The second entry caps direct transfer with a travel rate in mm/s.
ARMS = {BASE: (0., 0.), DRAG: (-1.6, 0.), CATCH: (1.6, 0.),
        LIMIT: (0., 50.), BOTH: (1.6, 50.)}

PROBE = "                auto surfaces = interfaces_at(px, py, t);"
SUPPORT = "            bool prior_solid=a.down && (a.mechanical_contact || a.immersed_only);"
INIT = "            a.immersed_only = false;"
MOVE = """            a.x = entering ? target_x : blend(a.x, target_x, spring);
            a.y = entering ? target_y : blend(a.y, target_y, spring);"""
SOURCE = r"""
    // A threshold on deflection models static friction. A lower sliding
    // resistance lets the tip recover more of its lag after breaking free.
    static float dragged_fraction(float lag, float holding, float sliding) {
        if (lag <= holding)
            return 0.f;
        return (lag - sliding) / lag;
    }
"""
MODS = (
    ("    int ordinal = 0;", "    int ordinal = 0;\n    float trial_tip_fraction = 1.f;"),
    ("float draw = contact > 0 ? a.radius * (.27f + .84f * contact) * travel : 0.f;",
     """const float direct_slide = travel * a.trial_tip_fraction;
        float draw = contact > 0 ? a.radius * (.27f + .84f * contact) * direct_slide : 0.f;"""),
    ("BrushFeed::swept_volume(a.tip.amount, travel * contact, width * contact_feed.wet_length_widths)",
     "BrushFeed::swept_volume(a.tip.amount, direct_slide * contact, width * contact_feed.wet_length_widths)"),
    ("            // Rotating the brush also sweeps the outer hairs.",
     """            a.trial_tip_fraction = 1.f;
            if (catch_tip_mm_s > 0 && !entering && travel > 0 && dt > 0)
                a.trial_tip_fraction = std::min(1.f, float(dt * catch_tip_mm_s / (travel * catch_mm_per_unit)));
            // Rotating the brush also sweeps the outer hairs."""),
    ("    int tip_relief_span = 0;", """    int tip_relief_span = 0;
    double catch_mm_per_unit = .2, catch_length_mm = 0;
    double catch_tip_mm_s = 0;
    int catch_pressure_solves = 0;
""" + SOURCE),
    ("        auto &batches=displacement_parcels;\n        batches.clear();",
     "        if (audit_active) ++catch_pressure_solves;\n"
     "        auto &batches=displacement_parcels;\n        batches.clear();"),
    ("        squeezed_volume=squeezed_donor=0;",
     "        squeezed_volume=squeezed_donor=0;\n        catch_pressure_solves=0;"),
    (SUPPORT, SUPPORT + "\n            const bool prior_firm = a.down && a.mechanical_contact;"),
    (INIT, INIT + """
            bool restrained = false;
            float restrained_x = 0, restrained_y = 0;"""),
    (PROBE, PROBE + """
                if (catch_length_mm != 0 && prior_firm && pressure > 0) {
                    const float dx = px - a.x, dy = py - a.y;
                    const float travel = std::hypot(dx, dy);
                    if (travel > .000001f) {
                        const float sx = dx / travel, sy = dy / travel;
                        const auto anchor = interfaces_at(a.x, a.y, t);
                        const double compression = std::clamp(anchor.first / full_indent_um - gap, 0., 1.);
                        const auto elevated = interfaces_at(a.x + sx*a.radius, a.y + sy*a.radius, t);
                        const auto lowered = interfaces_at(a.x - sx*a.radius, a.y - sy*a.radius, t);
                        const double slope =
                            (elevated.first - lowered.first) / (2000. * catch_mm_per_unit * a.radius);
                        const double relief = ease(float((slope - .03) / .20));
                        const double film = std::max(0., anchor.second - anchor.first);
                        const double grip = .12 + .88 / (1. + film / 8.);
                        const float hold = float(std::abs(catch_length_mm) / catch_mm_per_unit *
                                                 compression * a.flex * relief * grip);
                        if (hold > 0) {
                            const float sliding = .28f * hold;
                            const float limit = catch_length_mm > 0 ? hold : sliding;
                            const float fraction = dragged_fraction(travel/spring, limit, sliding);
                            restrained_x = a.x + fraction*dx;
                            restrained_y = a.y + fraction*dy;
                            restrained = true;
                            px = restrained_x;
                            py = restrained_y;
                            surfaces = interfaces_at(px, py, t);
                        }
                    }
                }"""),
    (MOVE, """            a.x = restrained ? restrained_x : (entering ? target_x : blend(a.x, target_x, spring));
            a.y = restrained ? restrained_y : (entering ? target_y : blend(a.y, target_y, spring));"""),
)
ABI = r"""
extern "C" void bp_trial_tip_catch(Engine *e, double mm, double span, double speed) {
    e->catch_mm_per_unit = mm;
    e->catch_length_mm = span;
    e->catch_tip_mm_s = speed;
}
extern "C" int bp_audit_pressure_solves(const Engine *e) { return e->catch_pressure_solves; }
extern "C" float bp_trial_tip_fraction(float lag, float holding, float sliding) {
    return Engine::dragged_fraction(lag, holding, sliding);
}
"""


@contextmanager
def instrument():
    hooks = [*audit.HOOKS, *MODS]
    with kernel(audit.ABI + ABI, hooks) as lib:
        audit.bind(lib)
        lib.bp_trial_tip_catch.argtypes = (ct.c_void_p, ct.c_double, ct.c_double, ct.c_double)
        lib.bp_trial_tip_catch.restype = None
        lib.bp_audit_pressure_solves.argtypes = (ct.c_void_p,)
        lib.bp_audit_pressure_solves.restype = ct.c_int
        lib.bp_trial_tip_fraction.argtypes = (ct.c_float, ct.c_float, ct.c_float)
        lib.bp_trial_tip_fraction.restype = ct.c_float
        yield lib


def fraction_controls(lib):
    consume = lib.bp_trial_tip_fraction
    lags = [0., .25, .5, .501, .7, 1.]
    slip = [consume(lag, .5, .14) for lag in lags]
    slide = [consume(lag, .14, .14) for lag in lags]
    np.testing.assert_allclose(slip[:3], 0.)
    assert .7 < slip[3] < .73
    np.testing.assert_allclose(slip[3:], slide[3:])
    return dict(lag=lags, catch_then_release=slip, sliding=slide)


def configure(brush, mm_per_unit, name):
    brush.lib.bp_trial_tip_catch(brush.handle, mm_per_unit, *ARMS[name])


def tip_motion(paths, action, pitch, hairs):
    """Find stationary tip steps during actual motion with adjacent tips moving."""
    poses = paths.reshape(-1, hairs, paths.shape[1])
    knots = np.asarray(action["points"], dtype=float)
    time = poses[:, 0, 0]
    handle = np.column_stack([np.interp(time, knots[:, 0], knots[:, k]) for k in (1, 2)])
    load = np.interp(time, knots[:, 0], knots[:, 3])
    handle_travel = np.linalg.norm(np.diff(handle, axis=0), axis=1) * pitch
    body = (np.minimum(load[:-1], load[1:]) > .55 * load.max()) & (handle_travel > .005)
    supported = (poses[1:, :, 2] > 0) & (poses[:-1, :, 2] > 0) & body[:, None]
    travel = np.linalg.norm(np.diff(poses[:, :, 3:], axis=0), axis=2) * pitch
    stationary = supported & (travel <= 1e-6)
    moving = supported & (travel > .005)
    next_moving = np.zeros_like(moving)
    next_moving[:, 1:] |= moving[:, :-1]
    next_moving[:, :-1] |= moving[:, 1:]
    distance = np.broadcast_to(handle_travel[:, None], supported.shape)
    return time, poses[:, :, 3:], distance, supported, travel, stationary, moving, next_moving


def pauses(paths, action, pitch, hairs):
    time, _, distance, supported, travel, stationary, moving, next_moving = tip_motion(paths, action, pitch, hairs)
    resumed = stationary[:-1] & moving[1:]
    duration = np.broadcast_to(np.diff(time)[1:, None], resumed.shape)
    speeds = travel[1:][resumed] / duration[resumed] * 1000
    weight = distance[supported].sum()
    return dict(supported_steps=int(supported.sum()), stationary_steps=int(stationary.sum()),
                stationary_with_neighbor_sliding=int((stationary & next_moving).sum()),
                stationary_share=float(distance[stationary].sum() / weight) if weight else 0.,
                resumptions=int(resumed.sum()),
                resume_speed_mm_s=np.percentile(speeds, [50, 95, 100]).tolist() if len(speeds) else None)


def traced_releases(contact, tape, action, pitch):
    paths = np.column_stack([contact[key] for key in ("ms", "hair", "supported", "x", "y")])
    hairs = np.count_nonzero(contact["ms"] == contact["ms"][0])
    radii = contact["radius"][:hairs]
    time, xy, _, _, travel, stationary, moving, neighbor = tip_motion(paths, action, pitch, hairs)
    resumes = stationary[:-1] & neighbor[:-1] & moving[1:] & (travel[1:] >= .10)
    events = tape[tape["kind"] == 1]
    np.testing.assert_array_equal(np.diff(events["ms"]) >= 0, True)
    own, others = [], []
    for held, hair in np.argwhere(resumes):
        release = held + 2
        origin = xy[release - 1, hair]
        step = xy[release, hair] - origin
        length = np.linalg.norm(step)
        direction = step / length
        first = held
        while first and stationary[first - 1, hair]:
            first -= 1
        start = np.searchsorted(events["ms"], time[first])
        end = np.searchsorted(events["ms"], time[release], side="right")
        # The centers of material cells use pixel coordinates relative to the
        # same upper-left origin as the actual observed tip positions.
        candidates = events[start:end]
        centers = np.column_stack([candidates["x"] + .5, candidates["y"] + .5]) - origin
        along = centers @ direction
        across = centers @ np.array([-direction[1], direction[0]])
        corridor = (along >= .2 * length) & (along <= .8 * length) & (abs(across) <= .5 * radii[hair])
        direct = candidates[corridor]
        by_same_tip = (direct["first_hair"] == hair) & (direct["ms"] == time[release])
        own.append(float(direct["volume"][by_same_tip].sum()))
        others.append(float(direct["volume"][direct["first_hair"] != hair].sum()))
    return dict(resumptions=len(own), same_tip_prints=int(np.count_nonzero(own)),
                other_tip_prints=int(np.count_nonzero(others)),
                only_other_tips_print=int(np.count_nonzero((np.array(own) == 0) & (np.array(others) > 0))),
                same_tip_volume=sum(own), other_tips_volume=sum(others),
                corridor_radius_px_median=float(np.median(radii)))


def resume(_output, quick):
    doc, target = make_coupon("prepared", "Wipe left")
    rows = {}
    samples = SAMPLES[:1] if quick else SAMPLES[:2]
    for grid, step in samples:
        case = regrid(doc, grid)
        ground = case["canvas"]["ground_map"]
        for arm in (BASE, CATCH, BOTH):
            with Engine(case) as brush:
                start(brush, case["actions"][0], "Wipe left", target)
                configure(brush, ground["mm_per_unit"], arm)
                stroke = case["actions"][1]
                crop = (0, 0, brush.width, 100 * grid // 4)
                contact, tape, _ = audit.collect(brush, stroke, crop, step)
                report = traced_releases(contact, tape, stroke, ground["mm_per_unit"] / grid)
                _, report["balance_error"] = check_ledger(brush)
                rows.setdefault(f"{grid}/{step:g}", {})[arm] = report
    return rows


def inspect(doc, samples, names, **kwargs):
    return compare(doc, samples, names, configure=configure, path_summary=pauses, **kwargs)


def coupons(output, quick):
    rows, panels = {}, []
    fixtures = (("prepared", "Wipe left"), ("prepared", "Even"), ("prepared", "Loaded"),
                ("smooth", "Wipe left"))
    for support, wipe in fixtures:
        doc, target = make_coupon(support, wipe)
        crop = (0, 0, doc["canvas"]["width"], 300)
        samples = SAMPLES if support == "prepared" and not quick else SAMPLES[:1]
        key = f"{support}, {wipe}"
        rows[key], views = inspect(doc, samples, tuple(ARMS), crop=crop, wipe=wipe, target=target)
        if support == "prepared":
            end = round(doc["actions"][1]["points"][-1][1]) + 24
            panels.extend((f"{wipe} · {name}", rgb[:, :end]) for name, rgb in views
                          if name in (BASE, CATCH, BOTH))
    plate(output / "Touch-and-release.png", panels, (490, 713))
    return rows


def slowed(_output, quick):
    doc, target = make_coupon("prepared", "Wipe left")
    first = doc["actions"][1]
    first["points"] = [[2 * point[0], *point[1:]] for point in first["points"]]
    crop = (0, 0, doc["canvas"]["width"], 300)
    samples = SAMPLES[:1] if quick else SAMPLES[:2]
    rows, _ = inspect(doc, samples, tuple(ARMS), crop=crop, wipe="Wipe left", target=target)
    return rows


def wet(output, quick):
    doc, prefix = wet_document()
    doc = settings(doc, THIN)
    crop = (0, 0, doc["canvas"]["width"], doc["canvas"]["height"])
    rows, views = inspect(doc, SAMPLES[:1] if quick else SAMPLES, tuple(ARMS), crop=crop, prefix=prefix)
    plate(output / "Crossing.png", [(name, rgb) for name, rgb in views if name in (BASE, CATCH, BOTH)])
    return rows


def painting(output, quick):
    source = FIXTURES / "thaw-ii-shoreline.json.gz"
    doc = read_study(source)
    setup(doc)
    doc = settings(doc, THIN)
    charge, prefix, last = 104, 105, 108
    assert doc["actions"][charge - 1]["op"] == "load"
    assert all(a["op"] == "stroke" and a["brush"] == "flat" for a in doc["actions"][charge:last])
    doc["actions"][charge - 1]["tracer"] = 1.
    doc["actions"] = doc["actions"][:last]
    crop = (444, 455, 522, 143)
    samples = SAMPLES[:1] if quick else SAMPLES[:2]
    rows, views = inspect(doc, samples, (BASE, CATCH, BOTH), crop=crop, prefix=prefix)
    plate(output / "Painting-passage.png", views, (154, 334))
    return dict(source_sha256=sha256(source.read_bytes()).hexdigest(), charge_revision=charge,
                tested_revisions=list(range(prefix + 1, last + 1)), crop=crop, results=rows)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    scenes = {case.__name__: case for case in (coupons, slowed, wet, painting, resume)}
    parser.add_argument("scene", choices=scenes)
    parser.add_argument("output", type=Path)
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with instrument() as native:
        result = dict(kernel=NATIVE_ID, controls=fraction_controls(native), strengths=ARMS,
                      observations=scenes[args.scene](args.output, args.quick))
    save(args.output / f"{args.scene}.json", result)
