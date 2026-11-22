"""Test whether a lag in normal bristle recovery improves broken oil marks."""
from argparse import ArgumentParser
from contextlib import contextmanager
import ctypes as ct
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import traceback

import numpy as np

import contact_audit as audit
from blue_lanes import chroma
from contact_delivery import start
from engine import Engine, NATIVE_ID
from flick_loading import stocks
from group_release_replay import profile
from material_grid import regrid
from relief_displacement import kernel
from rework_trials import ROOT, save
from second_pull import study
from shoreline_contact import CASES, FIXTURES, audit_stroke, crop_fields, digest, image, plane, read_study, receiver_actions
from support_handoff import check_ledger
from tip_affinity import sheet
from track_takeover import travel

SAMPLES = ((4, 1.), (4, .5), (8, 1.))
RELAX = .060
DEFAULT = "Oil-fast"
REFILL = "Refill"
SCUMBLE = "Refill with scumble"
RECOVERY = "Normal relaxation"
ALL_ARMS = (DEFAULT, REFILL, SCUMBLE, RECOVERY)

HOOKS = [
    ("struct Hair {", "struct Hair {\n    double normal_memory_um=0.;"),
    ("    bool audit_active=false;", "    bool audit_active=false;\n    double normal_relax_seconds=0.;"),
    ("                a.nominal_approach = -gap;", """                if (normal_relax_seconds>0) {
                    // The firm bed can immediately hold a tip aside. Once it
                    // drops away, release it as on a damped spring. Wet paint
                    // can still reach a tip which no longer bears on firm ground.
                    double wanted_um=std::max(0.,surfaces.first-gap*full_indent_um);
                    double recovered=a.normal_memory_um*std::exp(-dt/normal_relax_seconds);
                    a.normal_memory_um=pressure>0 ? std::max(wanted_um,recovered) : 0.;
                    // Wait for the last micron of deflection without banking
                    // contacts on near-zero floating-point error.
                    if (pressure>0 && recovered>wanted_um+1.)
                        gap+=float(recovered/full_indent_um);
                }
                a.nominal_approach = -gap;"""),
    ("            a.down = false;\n            a.foot = {};\n        }\n        float distance = 0;",
     """            a.down = false;
            a.foot = {};
            a.normal_memory_um=0.;
        }
        float distance = 0;"""),
]
ABI = """
extern "C" void bp_normal_recovery(Engine *e, double seconds) {e->normal_relax_seconds=seconds;}
"""


@contextmanager
def instrument():
    with kernel(audit.ABI + ABI, [*audit.HOOKS, *HOOKS]) as lib:
        audit.bind(lib)
        lib.bp_scumble_relief.argtypes = [ct.c_void_p, ct.c_int]
        lib.bp_scumble_relief.restype = None
        lib.bp_normal_recovery.argtypes = [ct.c_void_p, ct.c_double]
        lib.bp_normal_recovery.restype = None
        yield lib


def config(doc, variation):
    rule = "scumble_relief" if variation == SCUMBLE else "local_relief"
    ground = dict(doc["canvas"]["ground_map"], tip_transfer=rule)
    return dict(doc, canvas=dict(doc["canvas"], ground_map=ground))


def arm(brush, variation, step):
    brush.lib.bp_audit_contact_step(brush.handle, step)
    brush.lib.bp_set_tip_affinity(brush.handle, brush.brushes["flat"], 1. if variation == DEFAULT else 2.)
    brush.lib.bp_normal_recovery(brush.handle, RELAX if variation == RECOVERY else 0.)


def persistence(field, offset):
    """Compare cross sections separated by one third of a brush width."""
    centered = field - field.mean(axis=0)
    left, right = centered[:, :-offset], centered[:, offset:]
    norms = np.linalg.norm(left, axis=0) * np.linalg.norm(right, axis=0)
    live = norms > 0
    return float(((left * right).sum(axis=0)[live] / norms[live]).mean()) if live.any() else None


def clean_body(tape, crop, region, brush, tool, color):
    """Register stamped and final volumes on the same initially bare sites."""
    ground = brush.config["canvas"]["ground_map"]
    volume_to_um = ground["paint_unit_um"] * brush.pixels_per_unit**2
    offset = round(brush.config["brushes"][tool] / 3)
    with np.load(tape, allow_pickle=False) as fields:
        events = fields["events"]
        tip = events["kind"] == 1
        stamp = plane(events[tip], events["volume"][tip], crop)[region] * volume_to_um
        exchange = plane(events, events["volume"] * np.where(events["kind"] == 0, -1., 1.), crop)
        exchange = exchange[region] * volume_to_um
        assert np.all(fields["before"][region] == 0)
        depth = fields["after"][region].astype(np.float64) * ground["paint_unit_um"]
        pressure = fields["residual"][region] * volume_to_um
    np.testing.assert_allclose(depth, exchange + pressure, atol=1e-5, rtol=0)
    substantial = depth >= 5.
    return dict(lag_px=offset,
                tip_persistence=persistence(stamp, offset),
                all_exchange_persistence=persistence(exchange, offset),
                final_height_persistence=persistence(depth, offset),
                color_persistence=persistence(color, offset),
                sites_with_five_um=int(substantial.sum()),
                sites_with_five_um_and_less_than_one_um_from_tip=int((substantial & (stamp < 1.)).sum()),
                sites_with_five_um_and_less_than_one_um_from_exchange=int((substantial & (exchange < 1.)).sum()),
                positive_pressure_native_units=float(np.maximum(0., pressure).sum() / volume_to_um))


def measure(brush, action, crop, step, scale, tape, target=None):
    before = image(brush, crop) if target is not None else None
    row, rgb = audit_stroke(brush, action, crop, step, scale, tape)
    _, error = check_ledger(brush)
    tool = action["brush"]
    stats = row["stats"]
    stroke = stats["last_stroke"]
    tracer = stats["tracer"]
    losses = row["actual_losses"]
    result = dict(
        laid=stroke["deposited"], picked=tracer["last_picked_up"], donor=tracer["last_deposited"],
        moved=stroke["displaced_volume"], lift=stroke["lift_film_deposited"], error=error,
        held=tracer["on_brushes"][tool], remaining=stats["brushes"][tool]["load"],
        losses=len(losses), body_losses=sum(loss["starts_and_resumes_in_body"] for loss in losses),
        scale=row["scores"]["scale"], strong_resumptions=row["scores"]["body"]["0.65"]["break_then_resume"],
        rgb_sha256=sha256(rgb).hexdigest(),
    )
    if target is not None:
        rows, columns, blue = target
        region = (rows, columns)
        paint_unit_um = brush.config["canvas"]["ground_map"]["paint_unit_um"]
        depth = crop_fields(brush, crop, ("amount",))["amount"][region] * paint_unit_um
        backing = chroma(before[region])
        color = (chroma(rgb[region]) - backing) / (chroma(blue) - backing)
        result.update(zero=float((depth == 0).mean()), below_one_um=float((depth <= 1.).mean()),
                      strong=float((color > .75).mean()), p95=float(np.quantile(depth, .95)),
                      supported_sites=int(depth.size))
        if tape:
            result["body_sources"] = clean_body(tape, crop, region, brush, tool, color)
    return result, rgb


def clean(output):
    cases=(("Even",.20,"straight",.20),("Wipe left",.58,"alternating angle",.36),
           ("Wipe left",.44,"alternating angle",.30),("Loaded",.58,"straight",.86))
    results={}
    for support in ("prepared","smooth"):
        starter,tint=study(.86,support)
        starter.pop("leveling")
        profile(starter)
        for grid,step in SAMPLES:
            doc=regrid(starter,grid)
            size=grid//4
            modes={}
            for wipe,peak,path,charge in cases:
                with Engine(doc) as b:
                    b.apply(dict(doc["actions"][0],amount=charge))
                    want=stocks(b).sum()
                scales=[None]*3
                readings={}
                images=[]
                case=f"{wipe}-{peak:g}-{path}"
                for name in ALL_ARMS:
                    with TemporaryDirectory(dir=output) as scratch, Engine(config(doc,name)) as b:
                        start(b,doc["actions"][0],wipe,want)
                        arm(b,name,step)
                        rows,frames=[],[]
                        for j,item in enumerate(doc["actions"][1:4]):
                            gesture=travel(item,peak,path,1)
                            rect=(0,j*100*size,300*size,100*size)
                            window=(slice(40*size,61*size),slice(76*size,208*size),tint)
                            trace_body = wipe == "Wipe left" and peak == .58 and support == "prepared"
                            tape = Path(scratch) / "exchanges.npz" if trace_body else None
                            row,rgb=measure(b,gesture,rect,step,scales[j],tape,window)
                            if name==DEFAULT:
                                scales[j]=row["scale"]
                            rows.append(row)
                            frames.append(rgb)
                    print(support,grid,step,case,name,
                          [(round(r["laid"],2),round(r["strong"],3),r["losses"],
                            r["strong_resumptions"]) for r in rows],flush=True)
                    readings[name]=rows
                    images.append((name,frames))
                modes[case]=readings
                if grid==4 and step==1.:
                    sheet(output/f"{support}-{case}.png",images)
            results[f"{support}/{grid}/{step:g}"]=modes
            save(output/"clean.json",dict(kernel=NATIVE_ID,normal_relaxation_seconds=RELAX,results=results))


def wet(output):
    doc=json.loads((ROOT/"studies/artist-flat.json").read_bytes())
    doc.pop("leveling")
    profile(doc)
    doc["actions"]=doc["actions"][:5]+receiver_actions(doc)
    results={}
    for grid,step in SAMPLES:
        size=grid//4
        roi=tuple(v*size for v in (10,21,584,260))
        test=regrid(doc,grid)
        results[f"{grid}/{step:g}"]=fork_comparison(test,4,roi,step,output/f"wet-{grid}-{step:g}.png")
        save(output/"wet.json",dict(kernel=NATIVE_ID,normal_relaxation_seconds=RELAX,results=results))


def late_pressure(output):
    """Ablate pressure on the third pull from each arm's unchanged prefix."""
    base, tint = study(.86, "prepared")
    base.pop("leveling")
    profile(base)
    results = {}
    for grid, step in SAMPLES:
        ratio = grid // 4
        doc = regrid(base, grid)
        load = doc["actions"][0]
        gestures = [travel(a, .58, "alternating angle", 1) for a in doc["actions"][1:4]]
        with Engine(doc) as brush:
            brush.apply(dict(load, amount=.36))
            target = stocks(brush).sum()
        crop = (0, 200 * ratio, 300 * ratio, 100 * ratio)
        window = (slice(40 * ratio, 61 * ratio), slice(76 * ratio, 208 * ratio), tint)
        cases = {}
        for name in (REFILL, RECOVERY):
            readings = {}
            before_pressure = None
            for pressure in (True, False):
                with TemporaryDirectory(dir=output) as scratch, Engine(doc) as brush:
                    start(brush, load, "Wipe left", target)
                    arm(brush, name, step)
                    for action in gestures[:-1]:
                        brush.apply(action)
                    prefix = digest(brush, "flat")
                    if not pressure:
                        assert prefix == before_pressure
                        brush.config["wet_rework"]["squeeze_depth"] = 0.
                    tape = Path(scratch) / "exchange.npz"
                    record, _ = measure(brush, gestures[-1], crop, step, None, tape, window)
                    if pressure:
                        before_pressure = prefix
                    else:
                        assert record["moved"] == 0.
                        assert record["body_sources"]["positive_pressure_native_units"] < .001
                    readings["oil-fast displacement" if pressure else "displacement off"] = record
            cases[name] = readings
            print(grid, step, name, [(k, v["zero"], v["strong"], v["body_sources"])
                                      for k, v in readings.items()], flush=True)
        results[f"{grid}/{step:g}"] = cases
        save(output / "late-pressure.json", dict(kernel=NATIVE_ID, normal_relaxation_seconds=RELAX, results=results))


def fork_comparison(doc, prefix, crop, step, plate):
    with TemporaryDirectory() as work, Engine(doc) as b:
        for action in doc["actions"][:prefix]:
            b.apply(action)
        parent=digest(b,"flat")
        rows,panels={},[]
        scales=[None]*3
        for name in ALL_ARMS:
            out=Path(work)/name
            pid=os.fork()
            if pid==0:
                try:
                    assert digest(b,"flat")==parent
                    if name==SCUMBLE:
                        b.lib.bp_scumble_relief(b.handle,1)
                    arm(b,name,step)
                    readings,frames=[],[]
                    for j,action in enumerate(doc["actions"][prefix:prefix+3]):
                        row,rgb=measure(b,action,crop,step,scales[j],None)
                        readings.append(row)
                        frames.append(rgb)
                    save(out.with_suffix(".json"),readings)
                    np.save(out.with_suffix(".npy"),frames)
                except BaseException:
                    traceback.print_exc()
                    os._exit(1)
                os._exit(0)
            _, status = os.waitpid(pid, 0)
            if status:
                raise RuntimeError(f"{name} failed ({os.waitstatus_to_exitcode(status)})")
            reads=json.loads(out.with_suffix(".json").read_bytes())
            if name==DEFAULT:
                scales=[r["scale"] for r in reads]
            rows[name]=reads
            panels.append((name,np.load(out.with_suffix(".npy"),allow_pickle=False)))
            print(name,step,[(round(r["laid"],2),round(r["donor"],3),round(r["picked"],3),r["losses"],
                              r["strong_resumptions"]) for r in reads],flush=True)
    sheet(plate,panels)
    return rows


def painting(output,case):
    fname,rev,crop=CASES[case]
    path=FIXTURES/fname
    src=read_study(path)
    cases={}
    for step in (1.,.5):
        cases[f"{step:g}"]=fork_comparison(src,rev,crop,step,output/f"{case}-{step:g}.png")
    save(output/f"{case}.json",dict(kernel=NATIVE_ID,fixture_sha256=sha256(path.read_bytes()).hexdigest(),
                                    case=case,normal_relaxation_seconds=RELAX,results=cases))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("test",choices=("clean","wet","late-pressure","thaw","thaw-ii"))
    opts=p.parse_args()
    opts.output.mkdir(parents=True,exist_ok=True)
    with instrument():
        if opts.test=="clean":
            clean(opts.output)
        elif opts.test=="wet":
            wet(opts.output)
        elif opts.test=="late-pressure":
            late_pressure(opts.output)
        else:
            painting(opts.output,opts.test)
