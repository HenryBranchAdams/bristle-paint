"""Compare scumble transfer at matched oil settings on clean and painted ground."""
import argparse
from contextlib import contextmanager
from unittest.mock import patch
import ctypes as ct
import json
from hashlib import sha256
import os
from pathlib import Path
from time import perf_counter
import traceback

import numpy as np
from PIL import Image

import contact_audit as audit
from blue_lanes import chroma
from contact_delivery import gesture, start
from engine import Engine, NATIVE_ID
from flick_loading import stocks
from material_grid import regrid
from relief_displacement import kernel
from second_pull import image_at, study
import shoreline_contact as shore
from support_handoff import check_ledger
from track_reference import regions

ARMS = {"Stock": 0, "Along the tip": 1}


def configured(doc, rule):
    transfer = "local_relief" if rule == "Stock" else "scumble_relief"
    ground = dict(doc["canvas"]["ground_map"], tip_transfer=transfer)
    return dict(doc, canvas=dict(doc["canvas"], ground_map=ground))
SAMPLINGS = ((4,1.), (4,.5), (8,1.))


@contextmanager
def instrument():
    with kernel(audit.ABI,audit.HOOKS) as lib:
        lib.bp_scumble_relief.argtypes=[ct.c_void_p,ct.c_int]
        lib.bp_scumble_relief.restype=None
        audit.bind(lib)
        yield lib


def movement(brush, lib, step):
    lib.bp_audit_contact_step(brush.handle,step)


def fraction(img, raw, tint):
    backing = chroma(raw)
    return (chroma(img)-backing)/(chroma(tint)-backing)


def clean(lib, output):
    results={}
    for support in ("prepared", "smooth"):
        doc,tint=study(.86,support)
        for grid,step in SAMPLINGS:
            scale=grid//4
            doc1=regrid(doc,grid)
            with Engine(doc1) as brush:
                brush.apply(dict(doc1["actions"][0],amount=.2))
                target=stocks(brush).sum()
            rows={}
            for load, pressure in (("Even",.2),("Wipe left",.58),("Loaded",.58)):
                arms={}
                for rule in ARMS:
                    with Engine(configured(doc1,rule)) as brush:
                        movement(brush,lib,step)
                        start(brush,doc1["actions"][0],load,target)
                        values=[]
                        for i,op in enumerate(doc1["actions"][1:4]):
                            bounds=(0,100*i*scale,300*scale,100*scale)
                            before=image_at(brush,bounds)
                            brush.apply(gesture(op,pressure))
                            after=image_at(brush,bounds)
                            depth=np.array(brush.surface("amount",bounds)).reshape(bounds[3],bounds[2])*40
                            area=np.s_[40*scale:61*scale,76*scale:208*scale]
                            body=fraction(after,before,tint)[area]
                            dim=body.T.size
                            coverage=regions(body.T,np.ones(body.T.shape,dtype=bool),
                                             np.arange(body.shape[1])+76*scale,240*scale,60*scale)
                            stats=brush.stats()
                            _,error=check_ledger(brush)
                            values.append(dict(total=stats["last_stroke"]["deposited"],
                                               pressure_transport=stats["last_stroke"]["displaced_volume"],
                                               balanced=error, ground_like=float((body<.25).mean()),
                                               color_strong=float((body>.75).mean()),
                                               height_p95_um=float(np.quantile(depth[area],.95)),
                                               rgb_sha256=sha256(after).hexdigest(),
                                               sites=dim, contrast=coverage))
                        Image.fromarray(after).save(output/f"{support}-{grid}-{step:g}-{load}-{rule}.png")
                        arms[rule]=values
                        print(support,grid,step,load,rule,
                              [(round(v["total"],3),round(v["color_strong"],4)) for v in values],flush=True)
                stock, scumble = arms["Stock"], arms["Along the tip"]
                for base, revised in zip(stock, scumble):
                    assert abs(revised["total"] / base["total"] - 1) < .03
                    if support == "smooth":
                        assert abs(revised["color_strong"] - base["color_strong"]) < .02
                rows[load]=arms
            results[f"{support} {grid} {step}"]=rows
            (output/"clean.json").write_text(json.dumps(results,indent=2)+"\n")


def wet(lib, output):
    import relay_wet_carry as carry
    import live_squeeze
    from counterweight_tooth import difference
    from underpaint_pressure import ROOT
    doc=json.loads((ROOT/"studies/artist-flat.json").read_text())
    doc.pop("leveling")
    shore.profile(doc)
    doc["actions"]=doc["actions"][:5]+shore.receiver_actions(doc)
    all_rows={}
    for grid,step in SAMPLINGS:
        case=regrid(doc,grid)
        rows={}
        for rule in ARMS:
            with Engine(configured(case,rule)) as brush:
                movement(brush,lib,step)
                for op in case["actions"][:4]:
                    brush.apply(op)
                prefix=carry.prefix(brush)
                result,fields=carry.arm(brush,0.,case["actions"][4:],grid//4,prefix)
            if rule=="Stock":
                stock=fields
            rows[rule]=dict(prefix=prefix,**result,render_change=difference(stock["rgb"],fields["rgb"]))
            print(grid,step,rule,[(round(mark["tracer"]["picked_up"],4),
                                   round(mark["tracer"]["deposited"],4),
                                   round(mark["stroke"]["displaced_volume"],4))
                                  for mark in result["steps"]],flush=True)
        original = live_squeeze.study

        def real_depth(pitch, case, rework):
            base, labels = original(min(pitch, 4), case, rework)
            return regrid(base, pitch), labels

        for rule in ARMS:
            def engine_at_sampling(base):
                brush = Engine(configured(base, "Stock"))
                movement(brush, lib, step)
                apply = brush.apply

                def apply_receiver(action, **options):
                    if action["op"] == "stroke" and action.get("brush") == "receiver":
                        lib.bp_scumble_relief(brush.handle, ARMS[rule])
                    return apply(action, **options)

                brush.apply = apply_receiver
                return brush

            with patch.object(live_squeeze, "Engine", engine_at_sampling), patch.object(live_squeeze, "study", real_depth):
                rows[rule]["deep"] = live_squeeze.run(grid, "deep", .25, margins=True,
                                                    routing="pressure", print_gap=25)
            if rule != "Stock":
                assert rows[rule]["deep"]["source_sha256"] == rows["Stock"]["deep"]["source_sha256"]
        for base, revised in zip(rows["Stock"]["steps"], rows["Along the tip"]["steps"]):
            assert abs(base["tracer"]["deposited"] - revised["tracer"]["deposited"]) < .02
        all_rows[f"{grid}:{step}"]=rows
        (output/"crossings.json").write_text(json.dumps(all_rows,indent=2)+"\n")


def painted(lib,output,case):
    fixture,prefix,crop=shore.CASES[case]
    doc=shore.read_study(shore.FIXTURES/fixture)
    seq=doc["actions"]
    width=doc["brushes"][seq[prefix]["brush"]]
    actions=shore.case_actions(seq[prefix:prefix+3],shore.SHORT_TILT,width)
    results={}
    with Engine(doc) as brush:
        t=perf_counter()
        movement(brush,lib,1.)
        for op in seq[:prefix+1]:
            brush.apply(op)
        crossing=shore.image(brush,crop)
        print(case,"common prefix and wet crossing",round(perf_counter()-t,2),flush=True)
        for step in (1.,.5):
            tested,views={},{}
            levels=[None,None]
            for rule in ARMS:
                path=output/f"arm-{step:g}-{rule}.json"
                images=path.with_suffix(".npy")
                child=os.fork()
                if child==0:
                    try:
                        batch,frames=[],[]
                        movement(brush,lib,step)
                        lib.bp_scumble_relief(brush.handle,ARMS[rule])
                        for i,op in enumerate(actions[1:]):
                            row,frame=shore.audit_stroke(brush,op,crop,step,levels[i])
                            batch.append(row)
                            frames.append(frame)
                        path.write_text(json.dumps(batch))
                        np.save(images,frames)
                    except BaseException:
                        traceback.print_exc()
                        os._exit(1)
                    os._exit(0)
                if os.waitpid(child,0)[1]:
                    raise RuntimeError(f"{rule} failed")
                batch=json.loads(path.read_text())
                frames=np.load(images)
                if rule=="Stock":
                    levels=[row["scores"]["scale"] for row in batch]
                tested[rule]=batch
                views[rule]=[crossing,*frames]
                print(case,step,rule,
                      [(k["scores"]["body"]["0.65"]["break_then_resume"],
                        round(k["stats"]["tracer"]["last_deposited"],4),
                        round(k["stats"]["last_stroke"]["displaced_volume"],3)) for k in batch],flush=True)
            results[str(step)]=tested
            shore.render_report(output/f"painted-{step:g}.png",views)
    (output/"painted.json").write_text(json.dumps(dict(kernel=NATIVE_ID,case=case,results=results),indent=2)+"\n")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case",choices=("clean","wet",*shore.CASES))
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    with instrument() as library:
        if args.case=="clean":
            clean(library,args.output)
        elif args.case=="wet":
            wet(library,args.output)
        else:
            painted(library,args.output,args.case)
