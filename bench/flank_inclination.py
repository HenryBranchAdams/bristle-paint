"""Test the projected wet flank at fixed tip motion and pressure."""

from argparse import ArgumentParser
from contextlib import contextmanager
import ctypes as ct
from hashlib import file_digest, sha256
from pathlib import Path

import numpy as np

import coated_refill as trials
import contact_audit as audit
from engine import NATIVE_ID
from normal_relaxation import measure
from pressure_cadence import stock_revisions, wet_document
from relief_displacement import kernel
from rework_trials import save
from thaw_shoreline import FIXTURES, read_study
from tip_to_coat import setup
from track_continuity import measures, middle


ARMS = (("Oil-fast", 60.), ("Lowered flank", 35.), ("Raised flank", 80.))
PASSAGE = FIXTURES / "thaw-ii-shoreline.json.gz"
SAMPLES = ((4, 1.), (4, .5), (8, 1.))

HOOKS = [
    ("    bool audit_active=false;", """    bool audit_active=false;
    float trial_flank_projection=1.f;
    double trial_flank_volume=0., trial_flank_pigment=0.;"""),
    ("        float flank_length = a.radius * (1.f + 1.4f * flank);", """
        const float stock_flank_length = a.radius * (1.f + 1.4f * flank);
        float flank_length = stock_flank_length;
        float flank_offset = 0.f;
        if (trial_flank_projection!=1.f) {
            // Stretch only the extension beyond one hair radius. Keep the
            // leading edge in place and extend back along the sliding hair.
            flank_length = a.radius + (stock_flank_length-a.radius)*trial_flank_projection;
            flank_offset = stock_flank_length-flank_length;
        }
        const float flank_x=ux*flank_offset, flank_y=uy*flank_offset;"""),
    ("            extent = std::max({extent, flank_length, flank_width});",
     "            extent = std::max(extent, std::max(flank_length, flank_width)+std::abs(flank_offset));"),
    ("                float coating = 0;", """
                const float flank_rx=rx-flank_x, flank_ry=ry-flank_y;
                float coating = 0;"""),
    ("flank_area.mean<true>(rx, ry, pitch)", "flank_area.mean<true>(flank_rx, flank_ry, pitch)"),
    ("float along = (ux * rx + uy * ry) / flank_length;",
     "float along = (ux * flank_rx + uy * flank_ry) / flank_length;"),
    ("float across = (ux * ry - uy * rx) / flank_width;",
     "float across = (ux * flank_ry - uy * flank_rx) / flank_width;"),
    ("contact_ground.elliptical<true>(ix,iy,x,y,zero-depth,depth,flank_area)",
     "contact_ground.elliptical<true>(ix,iy,x+flank_x,y+flank_y,zero-depth,depth,flank_area)"),
    ("                    qs += q;\n                    c.pass_film += q / cell_area;", """
                    trial_flank_volume+=q;
                    trial_flank_pigment+=double(q)*a.skin.color.tracer;
                    qs += q;
                    c.pass_film += q / cell_area;"""),
]

ABI = """
extern "C" void bp_trial_flank_angle(Engine *e,double angle) {
    e->trial_flank_projection=float(std::tan(pi/3.)/std::tan(angle*pi/180.));
}
extern "C" void bp_trial_flank_volume(Engine *e,double *out) {
    out[0]=e->trial_flank_volume;
    out[1]=e->trial_flank_pigment;
    e->trial_flank_volume=e->trial_flank_pigment=0.;
}
"""


@contextmanager
def instrument():
    with kernel(audit.ABI + ABI, [*audit.HOOKS, *HOOKS]) as lib:
        audit.bind(lib)
        lib.bp_trial_flank_angle.argtypes = [ct.c_void_p, ct.c_double]
        lib.bp_trial_flank_angle.restype = None
        lib.bp_trial_flank_volume.argtypes = [ct.c_void_p, ct.POINTER(ct.c_double)]
        lib.bp_trial_flank_volume.restype = None
        yield


def flank_volume(brush):
    totals = (ct.c_double * 2)()
    brush.lib.bp_trial_flank_volume(brush.handle, totals)
    return tuple(totals)


def configure(brush, step, angle):
    brush.lib.bp_audit_contact_step(brush.handle, step)
    brush.lib.bp_trial_flank_angle(brush.handle, angle)
    flank_volume(brush)


def read_stroke(brush, action, crop, step, scale, tape, target=None):
    row, rgb = measure(brush, action, crop, step, scale, tape, target)
    row["flank"], row["flank_pigment"] = flank_volume(brush)
    assert 0. <= row["flank_pigment"] <= row["flank"] <= row["laid"]
    if tape is not None:
        width = brush.config["brushes"][action["brush"]]
        unit = brush.config["canvas"]["ground_map"]["paint_unit_um"]
        with np.load(tape, allow_pickle=False) as fields:
            depth = fields["after"][target[:2]] * unit
        row["five_um_tracks"] = measures(middle(depth, width) >= 5.)
    return row, rgb


def passage():
    doc = read_study(PASSAGE)
    setup(doc)
    load_index, start = 103, 106
    doc["actions"] = doc["actions"][:start + 3]
    charge = doc["actions"][load_index]
    assert charge["op"] == "load" and charge["brush"] == "flat"
    assert all(action["op"] == "stroke" and action["brush"] == "flat"
               for action in doc["actions"][load_index + 1:])
    charge["tracer"] = 1.
    with PASSAGE.open("rb") as source:
        digest = file_digest(source, "sha256").hexdigest()
    return doc, start, (444, 506, 526, 141), dict(source_sha256=digest,
               load_index=load_index, strokes=list(range(start, start + 3)))


def painting(output, options):
    doc, start, crop, source = passage()
    rows = {}
    for step in (1., .5):
        rows[f"{step:g}"] = trials.compare(
            doc, start, crop, step, output / f"painting-{step:g}.png",
            ARMS, compare_pixels=True, **options
        )
    save(output / "painting.json", dict(kernel=NATIVE_ID, **source, arms=ARMS, rows=rows))


def origins(output):
    doc, start, crop, source = passage()
    stores = ("tip", "belly", "skin", "pocket")
    arms = [("Oil-fast", None), *((name, name) for name in (*stores, "canvas"))]

    def label(brush, step, name):
        configure(brush, step, 60.)
        if name == "canvas":
            assert brush.lib.bp_begin_origin(brush.handle, 0, 0, brush.width, brush.height, 0)
        elif name in stores:
            assert brush.lib.bp_begin_store_origin(brush.handle, brush.brushes["flat"], stores.index(name), 0)

    def trace(brush, action, crop, step, scale, tape):
        before = brush.canvas_amount()
        row, rgb = read_stroke(brush, action, crop, step, scale, tape)
        row["depth_sha256"] = sha256(brush.surface("amount")).hexdigest()
        row["net_canvas"] = brush.canvas_amount() - before
        row["pickup_volume"] = brush.stats()["last_stroke"]["picked_up"]
        np.testing.assert_allclose(row["laid"] - row["pickup_volume"], row["net_canvas"], atol=.001, rtol=0.)
        return row, rgb

    # The comparison helper forks from a single live painting and charge.
    # Keep one set of identical hashes as evidence of passive relabeling.
    plate = output / "origin-check.png"
    rows = trials.compare(doc, start, crop, 1., plate, arms, configure=label, read_stroke=trace)
    plate.unlink()
    breakdown = []
    for i, base in enumerate(rows["Oil-fast"]):
        stamped, deposited, picked = {}, {}, {}
        for name in (*stores, "canvas"):
            row = rows[name][i]
            assert (row["rgb_sha256"], row["depth_sha256"]) == (base["rgb_sha256"], base["depth_sha256"])
            stamped[name] = row["flank_pigment"]
            deposited[name] = row["donor"]
            picked[name] = row["picked"]
        np.testing.assert_allclose(sum(stamped.values()), base["flank"], atol=.001, rtol=0.)
        np.testing.assert_allclose(sum(deposited.values()), base["laid"], atol=.001, rtol=0.)
        np.testing.assert_allclose(sum(picked.values()), base["pickup_volume"], atol=.001, rtol=0.)
        breakdown.append(dict(native_flank=stamped, native_deposited=deposited, native_picked_up=picked,
                              net_canvas=base["net_canvas"],
                              rgb_sha256=base["rgb_sha256"], depth_sha256=base["depth_sha256"],
                              largest_ledger_error=max(v[i]["error"] for v in rows.values())))
    save(output / "origins.json", dict(kernel=NATIVE_ID, **source, rows=breakdown))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=("clean", "wet", "painting", "origins"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if args.case == "wet":
        doc, prefix = wet_document()
        expected = stock_revisions(doc, prefix)
    options = dict(configure=configure, read_stroke=read_stroke)
    with instrument():
        if args.case == "clean":
            trials.clean(args.output, ARMS, SAMPLES, prepare=setup,
                         refine_wipes=("Wipe left", "Loaded"), **options)
        elif args.case == "wet":
            assert stock_revisions(doc, prefix) == expected
            trials.wet(args.output, ARMS, SAMPLES, prepare=setup, **options)
        elif args.case == "painting":
            painting(args.output, options)
        else:
            origins(args.output)


if __name__ == "__main__":
    main()
