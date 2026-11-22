"""Check relief-driven group release through wet crossing and accumulated paint."""
import argparse
import ctypes as ct
import json
from pathlib import Path

from PIL import Image, ImageDraw

import counterweight_tooth as painting
from coat_pulses import FINE
from counterweight_tooth_routes import inspect
from group_release import ABI, group_hooks
from lift_gesture_replay import receiver_actions
from material_grid import regrid
from painted_surfaces import act
from relief_displacement import kernel
from wet_tile import Engine, NATIVE_ID, ROOT, save


OUT = ROOT / "outputs/paint-physics/evidence/group-release"


def profile(doc):
    doc["canvas"]["ground_map"]["tip_transfer"] = "local_relief"
    doc["wet_rework"]["pressure_solver"] = "fast"


def bind(lib):
    lib.bp_trial_group_release.argtypes = [ct.c_void_p, *[ct.c_float]*3, *[ct.c_int]*3, ct.c_float]
    lib.bp_trial_group_release.restype = None
    lib.bp_trial_group_yields.argtypes = [ct.c_void_p]
    lib.bp_trial_group_yields.restype = ct.c_int


def set_release(lib, brush, strength):
    lib.bp_trial_group_release(brush.handle, strength, .62, .16, 0, 1, 1, 1.)


def wet(output, strength, film_damping):
    base = json.loads((ROOT/"studies/artist-flat.json").read_text())
    base.pop("leveling")
    profile(base)
    reports = {}
    for label, scale, changes in (("50 µm",1,()), ("half movement step",1,FINE), ("25 µm",2,())):
        doc = base if scale == 1 else regrid(base, 8)
        rows = {}
        common = None
        with kernel(ABI,[*group_hooks(film_damping),*changes]) as lib:
            bind(lib)
            for mode, snap in (("current",0.), ("groups",strength)):
                with Engine(doc) as brush:
                    for action in doc["actions"][:4]:
                        brush.apply(action)
                    prefix = {"rgb": painting.sha(brush.pixels()[2]),
                              "paint": painting.sha(brush.surface("amount")),
                              "donor": painting.sha(brush.surface("tracer")),
                              "hairs": painting.sha(brush.hair_states("flat"))}
                    common = common or prefix
                    assert prefix == common
                    set_release(lib,brush,snap)
                    steps = []
                    for action in (doc["actions"][4], *receiver_actions(doc)):
                        before = lib.bp_trial_group_yields(brush.handle)
                        step = act(brush,action,None)[0]
                        step["group_yields"] = lib.bp_trial_group_yields(brush.handle)-before
                        steps.append(step)
                    rows[mode] = dict(steps=steps, final_rgb=painting.sha(brush.pixels()[2]))
                print(label, mode, [round(v["tracer"]["last_deposited"],4) for v in steps], flush=True)
        reports[label] = dict(prefix=common, rows=rows)
    save(output/"wet.json",dict(native=NATIVE_ID, strength=strength, film_damping=film_damping, reports=reports))


def passage(archive,output,strength,film_damping):
    from os import _exit, fork, waitpid
    doc, actions, _, roi = painting.document(archive,painting.CROP)
    profile(doc)
    # Share the painting benchmark's arm with the transfer rule already saved in the document.
    abi = ABI + '\nextern "C" void test_relative_tooth(Engine *,double) {}\n'
    with kernel(abi,group_hooks(film_damping)) as lib, Engine(doc) as brush:
        bind(lib)
        lib.test_relative_tooth.argtypes = [ct.c_void_p, ct.c_double]
        lib.test_relative_tooth.restype = None
        for rev, action in enumerate(actions[:painting.PASSAGE[0]-1],1):
            brush.apply(action)
            if rev%100 == 0:
                print("Replayed", rev, flush=True)
        prefix = painting.sha(painting.image_at(brush,roi))
        rows = {}
        for name, tool in (("Closing glints",None), ("Three pulls from one charge","flat15")):
            rows[name] = {}
            for mode,snap in (("current",0.), ("groups",strength)):
                receipt = output / f"{name}-{mode}.json"
                child = fork()
                if child == 0:
                    try:
                        set_release(lib,brush,snap)
                        row = painting.arm(lib,brush,mode,0.,actions,roi,output,tool,observe_stroke=inspect)
                        row["yields"] = lib.bp_trial_group_yields(brush.handle)
                        save(receipt,row)
                    except BaseException:
                        import traceback
                        traceback.print_exc()
                        _exit(1)
                    _exit(0)
                _, status = waitpid(child,0)
                if status:
                    raise RuntimeError(f"{name} {mode} failed ({status})")
                rows[name][mode] = json.loads(receipt.read_text())
                receipt.unlink()
                print(name, mode, flush=True)
    save(output/"counterweight.json",dict(native=NATIVE_ID,prefix=prefix,gesture=painting.GESTURE_SHA,
                                          strength=strength,film_damping=film_damping,rows=rows))
    w,h = painting.ROI[2:]
    board=Image.new("RGB",(w*2+18,h*2+48),"#f8f5ef")
    labels=ImageDraw.Draw(board)
    for j,(title,name) in enumerate(zip(rows,("passage","three-pulls"),strict=True)):
        for i,mode in enumerate(rows[title]):
            x,y=(w+6)*i+6,(h+24)*j+3
            labels.text((x,y),f"{title} / {mode}",fill="#23211c")
            with Image.open(output/f"{name}-{mode}.png") as image:
                board.paste(image,(x,y+15))
    board.save(output/"counterweight.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive",type=Path,help="replay Counterweight's late passage and three diagnostic pulls")
    parser.add_argument("--output",type=Path,default=OUT)
    parser.add_argument("--amplitude",type=float,default=.37)
    parser.add_argument("--film-damping",action="store_true")
    args = parser.parse_args()
    if not 0 < args.amplitude <= 1:
        parser.error("normal release amplitude must be greater than zero and at most one")
    args.output.mkdir(parents=True,exist_ok=True)
    if args.archive:
        passage(args.archive,args.output,args.amplitude,args.film_damping)
    else:
        wet(args.output,args.amplitude,args.film_damping)
