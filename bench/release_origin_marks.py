"""Replay loaded and depleted paint with local release and a signed tuft bed."""
import argparse
import ctypes as ct
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
from PIL import Image, ImageDraw

import counterweight_tooth as painting
from contact_delivery import start
from flick_loading import stocks
from group_release_replay import profile
from lift_gesture_replay import receiver_actions
from prepared_ground import geometry
from release_origin import ABI, ALL_ROUTES, HOOKS, ORIGINAL, SIGNED_BED
from relief_displacement import kernel
from second_pull import image_at, study
from terminal_lift import routes, trace
from wet_tile import Engine, NATIVE_ID, ROOT, save

SOURCE = ROOT / "studies/artist-flat.json"
OUTPUT = ROOT / "outputs/paint-physics/evidence/release-origin"
MODES = {"stock": ORIGINAL, "relative": SIGNED_BED}
PROBE = ABI + """
extern "C" void trial_recenter_bed(Engine *e) {
    double total_height = 0.;
    for (const Cell &cell : e->canvas) total_height += cell.ground_um;
    e->trial_bed_reference_um = total_height / e->canvas.size();
    e->average_bed(1.f);
}
"""
FIELDS = ("amount", "tracer", "free_surface_um", "mobile")


def configure(lib, mode, brush=None):
    lib.trial_release_origin(0., ALL_ROUTES if mode == SIGNED_BED else 0, mode, False)
    if mode == SIGNED_BED and brush is not None:
        lib.trial_recenter_bed(brush.handle)


def bind(lib):
    lib.trial_release_origin.argtypes = [ct.c_double, ct.c_int, ct.c_int, ct.c_bool]
    lib.trial_release_origin.restype = None
    lib.trial_recenter_bed.argtypes = [ct.c_void_p]
    lib.trial_recenter_bed.restype = None


def fingerprint(data):
    return hashlib.sha256(data).hexdigest()


def inventory(brush, name):
    return {k:v["native_volume"] for k,v in brush.brush_inventory(name)["stores"].items()}


def sample(brush, crop):
    rgb = image_at(brush, crop).copy()
    fields = {name:np.asarray(brush.surface(name, crop)).reshape(crop[3], crop[2]).copy() for name in FIELDS}
    return rgb, fields


def summary(brush, action, *, crop=None, require_clean=False):
    clean = None
    if require_clean:
        clean = np.asarray(brush.surface("amount")).reshape(brush.height, brush.width)
    e = trace(brush, action, None)
    if clean is not None:
        assert not clean[e["y"], e["x"]].any()
    ledger = brush.stats()
    stroke = ledger["last_stroke"]
    tag = ledger.get("tracer")
    transfer = routes(e)
    for key, totals in (
        ("volume", (stroke["picked_up"], stroke["deposited"])),
        ("donor", (tag["last_picked_up"], tag["last_deposited"]) if tag is not None else (0.,0.)),
    ):
        pull = transfer[key]
        inward = pull["pickup"]
        outward = sum(q for kind,q in pull.items() if kind != "pickup")
        np.testing.assert_allclose([inward, outward], totals, atol=.004, rtol=0)
    balance = dict(paint=ledger["balance_error"])
    if tag is not None:
        balance["tracer"] = (tag["supplied"] - tag["wiped"] - sum(tag["on_brushes"].values())
                             - brush.lib.bp_canvas_donor(brush.handle))
    assert max(map(abs,balance.values())) < .015, balance
    key_values = ("picked_up", "deposited", "displaced_volume", "displaced_donor", "lift_film_deposited")
    result = dict(stroke={key:stroke[key] for key in key_values}, by_route=transfer,
                  balances=balance, stores=inventory(brush, action["brush"]))
    if crop is not None:
        rgb, fields = sample(brush, crop)
        result.update(
            rgb_sha256=fingerprint(rgb),
            field_sha256={k:fingerprint(v) for k,v in fields.items()},
        )
    return result


def differences(left, right, um):
    rows = painting.difference(left[0], right[0])
    depth = (left[1]["amount"].astype(float) - right[1]["amount"]) * um
    rows.update(
        max_abs_paint_delta_um=float(np.abs(depth).max()),
        mean_abs_paint_delta_um=float(np.abs(depth).mean()),
        painted_area_at_least_5um=[int((x[1]["amount"]*um>=5).sum()) for x in (left,right)],
    )
    return rows


def pose(y, power):
    return dict(op="stroke", brush="flat", points=[
        [0,28,y,.14*power,90], [47,49,y,.58*power,90],
        [360,226,y,.58*power,90], [414,251,y-6,.34*power,75],
        [476,273,y-16,.09*power,43], [491,278,y-19,0,30],
    ])


def pulls(lib, support, load_case):
    doc,_ = study(.86,support)
    profile(doc)
    doc.pop("leveling")
    load = doc["actions"][0]
    configure(lib, ORIGINAL)
    with Engine(doc) as brush:
        brush.apply(dict(load, amount=.36))
        dose = stocks(brush).sum()
    results, images, sample_stats = {},{},{}
    for model,mode in MODES.items():
        configure(lib, mode)
        with Engine(doc) as brush:
            start(brush,load,load_case,dose)
            at_entry = fingerprint(brush.hair_states("flat"))
            if results:
                assert at_entry == results["stock"]["initial_stock_sha256"]
            rows = []
            for lane in range(4):
                action = pose(lane*100+55, 1.28 if load_case=="Loaded" else 1.)
                crop = (0,100*lane,300,100)
                rows.append(summary(brush,action,crop=crop,require_clean=True))
                row = rows[-1]
                crop_sample = sample(brush,crop)
                sample_stats[(model,lane)] = crop_sample
                tag = row["by_route"]["donor"]
                assert tag["tip"] > 0
            images[model] = image_at(brush,(0,0,300,400)).copy()
            results[model] = dict(initial_stock_sha256=at_entry, pulls=rows)
        print(support,load_case,model,[round(q["stroke"]["deposited"],3) for q in rows],flush=True)
    changes = [differences(sample_stats["stock",lane],sample_stats["relative",lane],
                           doc["canvas"]["ground_map"]["paint_unit_um"]) for lane in range(4)]
    return dict(support=support, charge=load_case, modes=results, changes=changes),images


def wet(lib, support):
    doc = geometry(json.loads(SOURCE.read_text()),support,large=True)
    profile(doc)
    doc.pop("leveling",None)
    result, images, sample_stats = {},{},{}
    crop = (0,10,600,270)
    for model,mode in MODES.items():
        configure(lib, ORIGINAL)
        with Engine(doc) as brush:
            for action in doc["actions"][:4]:
                brush.apply(action)
            initial = [fingerprint(field) for field in (
                brush.hair_states("flat"), brush.surface("amount"), brush.surface("tracer"),
                brush.surface("free_surface_um"), brush.pixels()[2])]
            if result:
                assert initial == result["stock"]["shared_prefix"]
            configure(lib, mode, brush)
            rows = [summary(brush, action, require_clean=i>0)
                    for i,action in enumerate([doc["actions"][4],*receiver_actions(doc)])]
            sample_stats[model] = sample(brush,crop)
            images[model] = sample_stats[model][0]
            result[model] = dict(shared_prefix=initial, strokes=rows)
    result["changes"] = differences(sample_stats["stock"],sample_stats["relative"],
                                    doc["canvas"]["ground_map"]["paint_unit_um"])
    return result,images


def plate(path, groups):
    padding = 16
    width = max(group[1]["stock"].shape[1] for group in groups)
    height = sum(group[1]["stock"].shape[0] + 2*padding for group in groups)
    page = Image.new("RGB",(2*(width+padding)+padding,height),"#f1ede5")
    draw = ImageDraw.Draw(page)
    y=0
    for name, render in groups:
        for i,(model,label) in enumerate((("stock","Current oil"),("relative","Relative release and bed"))):
            x=padding+i*(width+padding)
            im=Image.fromarray(render[model])
            draw.text((x,y+5),f"{name} / {label}",fill="#29252b")
            page.paste(im,(x,y+21))
        y += render["stock"].shape[0] + 2*padding
    page.save(path)


def fixture_comparison(output):
    reference, boards, crossings, pairs = [],[],{},[]
    with kernel(PROBE,HOOKS) as lib:
        bind(lib)
        for support in ("prepared","smooth"):
            for load_case in ("Loaded","Wipe left"):
                row,render=pulls(lib,support,load_case)
                boards.append((f"{support.capitalize()} {load_case.lower()} / successive pulls",render))
                reference.append(row)
            crossings[support],render=wet(lib,support)
            pairs.append((f"{support.capitalize()} wet crossing and two clean prints",render))
    save(output/"marks.json", dict(native=NATIVE_ID, relief="all routes and signed bed",
                                 tip_transfer="local_relief", pressure_solver="fast", resting_flow=False,
                                 pulls=reference, crossings=crossings))
    plate(output/"pulls.png",boards)
    plate(output/"crossings.png",pairs)


def render_map(brush, actions, crop, output, name):
    rows=[]
    for action in actions:
        if action["op"] == "stroke":
            rows.append(summary(brush, action, crop=crop))
        else:
            brush.apply(action)
    rgb, fields = sample(brush,crop)
    Image.fromarray(rgb).save(output / f"{name}.png")
    np.save(output / f"{name}.npy", fields["amount"])
    return dict(strokes=rows, last_image=fingerprint(rgb))


def fork_record(output, name, run):
    path = output/f"{name}.json"
    pid = os.fork()
    if pid == 0:
        try:
            save(path,run())
        except BaseException:
            import traceback
            traceback.print_exc()
            os._exit(1)
        os._exit(0)
    _,status=os.waitpid(pid,0)
    if status:
        raise RuntimeError(f"failed branch {name}: {status}")
    return json.loads(path.read_text())


def painting_comparison(archive,output,scratch):
    doc,actions,_,crop=painting.document(archive,painting.CROP)
    profile(doc)
    with kernel(PROBE,HOOKS) as lib:
        bind(lib)
        configure(lib,ORIGINAL)
        with Engine(doc) as brush:
            end=painting.PASSAGE[0]-1
            start_time=perf_counter()
            for i,action in enumerate(actions[:end],1):
                brush.apply(action)
                if not i%100:
                    print("common Counterweight prefix",i,flush=True)
            rgb,fields=sample(brush,crop)
            before=dict(revision=end,rgb=fingerprint(rgb),field_digests={k:fingerprint(v) for k,v in fields.items()},
                        seconds=perf_counter()-start_time)
            source=[
                dict(op="wipe",brush="flat15"),
                dict(op="load",brush="flat15",color="#315d97",amount=.76,tracer=1.),
                dict(op="wipe",brush="flat15",range=[0.,.58],feather=.08),
                dict(op="wipe",brush="flat15",fraction=.28),
                *painting.gradual_pulls(crop,"flat15"),
            ]
            results={}
            for name, plan in (
                ("glints",actions[end:]),
                ("repeated", [actions[end],*source]),
            ):
                result={}
                for model,mode in MODES.items():
                    def run():
                        configure(lib,mode,brush)
                        return render_map(brush,plan,crop,scratch,f"{name}-{model}")
                    result[model]=fork_record(scratch,f"{name}-{model}",run)
                results[name]=result
    pairs=[]
    for name,label in (("glints","Original closing glints"),("repeated","Three lighter 3 mm pulls from one load")):
        data={}
        for model in MODES:
            with Image.open(scratch/f"{name}-{model}.png") as im:
                data[model]=np.array(im)
        pairs.append((label,data))
        a,b=[np.load(scratch/f"{name}-{model}.npy") for model in MODES]
        unit=doc["canvas"]["ground_map"]["paint_unit_um"]
        results[name]["changes"]=differences((data["stock"],{"amount":a}),(data["relative"],{"amount":b}),unit)
    save(output/"native.json",dict(native=NATIVE_ID,gesture_sha256=painting.GESTURE_SHA,
                                   crop=crop, prefix=before, modes=results,
                                   tip_transfer="local_relief", pressure_solver="fast", resting_flow=False))
    plate(output/"native.png",pairs)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=OUTPUT)
    parser.add_argument("--archive",type=Path)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    if args.archive:
        with TemporaryDirectory(prefix="bristle-release-marks-") as tmp:
            painting_comparison(args.archive,args.output,Path(tmp))
    else:
        fixture_comparison(args.output)
