"""Test stiffness-dependent tip delivery at matched initial charge and mean rate."""

from argparse import ArgumentParser
from contextlib import contextmanager
import ctypes as ct
from hashlib import file_digest
from pathlib import Path

import numpy as np

import coated_refill as trials
import contact_audit as audit
from engine import Engine, HAIR_FIELDS, NATIVE_ID
from normal_relaxation import measure
from pressure_cadence import stock_revisions, wet_document
from relief_displacement import kernel
from rework_trials import save
from thaw_shoreline import FIXTURES, read_study
from tip_to_coat import setup
from track_continuity import middle, measures


ARMS = (("Oil-fast", 0.), ("Faster stiff tips", 1.), ("Faster flexible tips", -1.))
SAMPLES = ((4, 1.), (4, .5), (8, 1.))
PASSAGE = FIXTURES / "thaw-ii-shoreline.json.gz"
HOOKS = [
    ("struct Hair {", "struct Hair {\n    double trial_release_rate=1.;"),
    ("            tip_budget = float(BrushFeed::swept_volume(a.tip.amount, travel * contact, width * contact_feed.wet_length_widths));",
     """            tip_budget = float(BrushFeed::swept_volume(a.tip.amount,
                               (travel * contact) * a.trial_release_rate, width * contact_feed.wet_length_widths));"""),
]
ABI = """
extern "C" void bp_trial_release_rate(Engine *e,double exponent) {
    for (auto &brush : e->brushes) {
        double total=0., weighted=0.;
        for (auto &hair : brush.hairs) {
            hair.trial_release_rate=std::pow(hair.flex,-exponent);
            total+=hair.tip_capacity;
            weighted+=hair.trial_release_rate*hair.tip_capacity;
        }
        for (auto &hair : brush.hairs) hair.trial_release_rate*=total/weighted;
    }
}

extern "C" void bp_trial_read_rates(const Engine *e,int tool,double *out) {
    for (const auto &h : e->brushes[tool].hairs) {
        *out++=h.flex;
        *out++=h.tip_capacity;
        *out++=h.trial_release_rate;
    }
}
"""


@contextmanager
def instrument():
    with kernel(audit.ABI + ABI, [*audit.HOOKS, *HOOKS]) as lib:
        audit.bind(lib)
        lib.bp_trial_release_rate.argtypes = [ct.c_void_p, ct.c_double]
        lib.bp_trial_release_rate.restype = None
        lib.bp_trial_read_rates.argtypes = [ct.c_void_p, ct.c_int, ct.POINTER(ct.c_double)]
        lib.bp_trial_read_rates.restype = None
        yield


def configure(brush, step, exponent):
    brush.lib.bp_audit_contact_step(brush.handle, step)
    brush.lib.bp_trial_release_rate(brush.handle, exponent)


def read_stroke(brush, action, crop, step, scale, tape, target=None):
    row, rgb = measure(brush, action, crop, step, scale, tape, target)
    brush_name = action["brush"]
    stores = brush.brush_inventory(brush_name)["stores"]
    row["inventory"] = {key: group["native_volume"] for key, group in stores.items()}
    if tape is None:
        return row, rgb
    n = len(brush.hair_states(brush_name)) // len(HAIR_FIELDS)
    buffer = (ct.c_double * (3*n))()
    brush.lib.bp_trial_read_rates(brush.handle, brush.brushes[brush_name], buffer)
    flex, capacity, rates = np.ctypeslib.as_array(buffer).reshape(n, 3).T
    np.testing.assert_allclose(np.average(rates, weights=capacity), 1., atol=1e-12, rtol=0.)
    stiff = np.argsort(flex)[:n // 2]
    width = brush.config["brushes"][brush_name]
    with np.load(tape, allow_pickle=False) as fields:
        events = fields["direct"]
        parts = {}
        for name, kind in (("tip", audit.CORE_ID), ("outside", audit.EXTERIOR_ID)):
            hits = events[events["kind"] == kind]
            volume = np.bincount(hits["first_hair"], hits["volume"], minlength=n)
            parts[name] = dict(total=float(volume.sum()), from_stiffer_half=float(volume[stiff].sum()))
        depth = fields["after"][target[:2]] * brush.config["canvas"]["ground_map"]["paint_unit_um"]
        tracks = measures(middle(depth, width) >= 5.)
    row.update(release_rates=[float(rates.min()), float(rates.max())],
               direct_delivery=parts, final_tracks_at_five_um=tracks)
    return row, rgb


def check_stock():
    doc, prefix = wet_document()
    expected = stock_revisions(doc, prefix)
    with instrument():
        assert stock_revisions(doc, prefix) == expected


def painting(output):
    doc = read_study(PASSAGE)
    setup(doc)
    load_index, prefix = 97, 100
    crop = (8, 495, 430, 164)
    doc["actions"] = doc["actions"][:prefix+3]
    charge = doc["actions"][load_index]
    assert charge["op"] == "load" and charge["brush"] == "edge"
    assert all(a["op"] == "stroke" and a["brush"] == "edge" for a in doc["actions"][load_index+1:])
    charge["tracer"] = 1.
    results = {f"{step:g}": trials.compare(doc, prefix, crop, step, output / f"painting-{step:g}.png",
               ARMS, configure=configure, read_stroke=read_stroke, compare_pixels=True) for step in (1., .5)}
    with PASSAGE.open("rb") as source:
        digest = file_digest(source, "sha256").hexdigest()
    save(output / "painting.json", dict(kernel=NATIVE_ID, fixture=PASSAGE.name, fixture_sha256=digest,
                                        prefix=prefix, tagged_load_index=load_index, crop=crop, arms=ARMS,
                                        results=results))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=("clean", "wet", "painting"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    options = dict(configure=configure, read_stroke=read_stroke, prepare=setup)
    if args.case == "wet":
        check_stock()
    with instrument():
        if args.case == "clean":
            trials.clean(args.output, ARMS, SAMPLES, refine_wipes=("Wipe left", "Loaded"), **options)
        elif args.case == "wet":
            trials.wet(args.output, ARMS, SAMPLES, **options)
        else:
            painting(args.output)


if __name__ == "__main__":
    main()
