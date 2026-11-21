"""Trial direct exterior paint delivery in finite contact patches."""
from copy import deepcopy
import argparse
import ctypes as ct
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from contact_delivery import CASES, extend_body, gesture, start
from dwell_delivery import intervention
from flick_loading import stocks
from lift_gesture_replay import receiver_actions
from live_squeeze import EVENT
from material_grid import regrid
from oil_sheet_reference import color_chroma, metrics, sample_phase, strip
from relief_displacement import kernel
from second_pull import image_at, study
from support_handoff import check_ledger
from track_runs import sample_runs
from wet_tile import Engine, NATIVE_ID, ROOT, save
from wipe_delivery import frame, inventory

OUT = ROOT / "outputs/paint-physics/evidence/coat-pulses"
HOOKS=[
    ("    float lateral_out = 0;", "    float lateral_out = 0;\n    double coat_pending=0, coat_open=0; bool coat_started=false;"),
    ("struct Engine {", """struct Engine {
    float coat_trigger=0, coat_window=.11f, coat_gain=1.f;
    bool coat_entry_release=false;
    std::array<double,5> coat_readout{};"""),
    ("        float wanted = draw", """        float coat_fraction=coat_trigger>0 && a.supported() ?
            (1.f-ease((fullness-.38f)/.22f)) * (1.f-peel) : 0.f;
        if (coat_fraction==0) { a.coat_pending=a.coat_open=0; a.coat_started=false; }
        bool coating_open=a.coat_open>0;
        float pulse=coating_open ? coat_gain*std::min(1.,a.coat_open/travel) : 0.f;
        if (coat_entry_release && !a.coat_started) pulse=1.f;
        double held_request=0, released=0;
        float wanted = draw"""),
    ("                qs *= 1.f - flank;", """                qs *= 1.f - flank;
                if (coat_fraction>0) {
                    held_request+=qs;
                    qs=std::min(skin_left, qs*blend(1.f,pulse,coat_fraction));
                    released+=qs;
                }"""),
    ("        moving_film.record(moving_deposit", """        if (coat_fraction>0) {
            coat_readout[0]+=held_request;
            coat_readout[1]+=released;
            coat_readout[2]+=coating_open ? travel : 0.f;
            coat_readout[3]+=travel;
            if (coating_open) {
                a.coat_open=std::max(0.,a.coat_open-travel);
            } else {
                a.coat_pending+=held_request*coat_fraction;
                if (a.coat_pending>=coat_trigger*a.skin_capacity && a.skin.amount>0.f) {
                    a.coat_started=true;
                    a.coat_open=width*coat_window;
                    a.coat_pending=0;
                    coat_readout[4]++;
                }
            }
        }
        moving_film.record(moving_deposit"""),
    ("        previous_solids.clear();\n        for (Hair &a : b.hairs) {\n            a.down = false;\n            a.foot = {};",
     "        previous_solids.clear();\n        for (Hair &a : b.hairs) {\n            a.down = false;\n            a.foot = {};\n            a.coat_pending=a.coat_open=0; a.coat_started=false;"),
    ("                a.down = false;\n                a.x = target_x;",
     "                a.down = false;\n                a.coat_pending=a.coat_open=0;\n                a.x = target_x;"),
]
FINE=[("std::ceil(sweep / .72)","std::ceil(sweep / .36)"),
      ("std::ceil(travel / .78f)","std::ceil(travel / .39f)")]
ABI="""
extern "C" void set_coat_entry(Engine *e,bool release) { e->coat_entry_release=release; }
extern "C" void set_coat_patch(Engine *e,float trigger,float window,float gain) {
    e->coat_trigger=trigger; e->coat_window=window; e->coat_gain=gain; e->coat_readout={};
}
extern "C" void coat_patch_readout(Engine *e,double *out) {
    std::copy(e->coat_readout.begin(),e->coat_readout.end(),out);
}
"""
READ_FIELDS=("qualified_exterior_requests","qualified_exterior_released",
             "open_travel","eligible_travel","patch_starts")

def configure(lib):
    lib.set_coat_entry.argtypes = [ct.c_void_p, ct.c_bool]
    lib.set_coat_entry.restype = None
    lib.set_coat_patch.argtypes=[ct.c_void_p,*[ct.c_float]*3]
    lib.set_coat_patch.restype=None
    lib.coat_patch_readout.argtypes=[ct.c_void_p,np.ctypeslib.ndpointer(dtype=np.float64,flags="C_CONTIGUOUS")]
    lib.coat_patch_readout.restype=None

def apply_settings(brush, triggered, window, gain, entry):
    brush.lib.set_coat_entry(brush.handle, entry)
    brush.lib.set_coat_patch(brush.handle,triggered,window,gain)

def stats(brush):
    values=np.empty(5)
    brush.lib.coat_patch_readout(brush.handle,values)
    return dict(zip(READ_FIELDS,values.tolist()))

def measure(brush, action, rect=None):
    blocks=[]
    brush.apply(action,transfer_sink=lambda block:blocks.append(bytes(block)))
    tape=np.frombuffer(b"".join(blocks),EVENT)
    measured=brush.stats()
    last=measured["last_stroke"]
    tracer=measured["tracer"]
    out=tape["kind"]>0
    np.testing.assert_allclose([tape["volume"][out].sum(),tape["donor"][out].sum()],
                               [last["deposited"],tracer["last_deposited"]],atol=.002,rtol=0.)
    _,balance=check_ledger(brush)
    row=dict(gross=last["deposited"], displaced=last["displaced_volume"], balance=balance,
             donor_deposited=tracer["last_deposited"], donor_picked=tracer["last_picked_up"], pulses=stats(brush))
    if rect is None:
        return row
    knots=action["points"]
    lift=np.sum(tape["volume"][out & (tape["ms"]>knots[-2][0]+1e-6)])
    image=image_at(brush,rect).copy()
    depth=np.asarray(brush.surface("amount",rect)).reshape(rect[3],rect[2])*brush.config["canvas"]["ground_map"]["paint_unit_um"]
    return dict(row,lift=float(lift),first_rgb_sha256=hashlib.sha256(image).hexdigest()), image, depth

def calibrate(doc, wipe, target, action, trigger, window, expected, entry):
    def dose(gain):
        with Engine(doc) as brush:
            start(brush,doc["actions"][0],wipe,target)
            apply_settings(brush,trigger,window,gain,entry)
            brush.apply(action)
            return brush.stats()["last_stroke"]["deposited"]
    tries=[]
    for test in (0.,1.,2.,4.,8.,16.,32.):
        d=dose(test)
        tries.append((test,d))
        if d>=expected:
            break
    for (lo,qlo),(hi,qhi) in zip(tries,tries[1:]):
        if qlo<=expected<=qhi:
            for _ in range(13):
                m=(lo+hi)*.5
                q=dose(m)
                tries.append((m,q))
                if abs(q-expected)<=.0015*expected:
                    return m,tries
                if q<expected: lo=m
                else: hi=m
            break
    return min(tries,key=lambda p:abs(p[1]-expected))[0],tries

def compare(doc,wipe,target,action,follow,rect,trigger,window,gain, entry):
    with Engine(doc) as brush:
        start(brush,doc["actions"][0],wipe,target)
        apply_settings(brush,trigger,window,gain,entry)
        row,rgb,depth=measure(brush,action,rect)
        row["stocks_after_body"]=inventory(frame(brush),slice(None))
        row["followups"]=[]
        for pull in follow:
            apply_settings(brush,trigger,window,gain,entry)
            row["followups"].append(measure(brush,pull))
        return row,rgb,depth

def wet(trigger,window,gain, entry):
    doc=json.loads((ROOT/"studies/artist-flat.json").read_text())
    arms=[]
    for mode in (0.,trigger):
        with Engine(doc) as brush:
            for action in doc["actions"][:4]: brush.apply(action)
            stages=[]
            for action in (doc["actions"][4],*receiver_actions(doc)):
                apply_settings(brush,mode,window,gain,entry)
                stages.append(measure(brush,action))
            arms.append(stages)
    return arms

def loaded_color_scale(doc):
    stroke = doc["actions"][1]
    span = [round(stroke["points"][i][1]) for i in (0, -1)]
    with Engine(doc) as brush:
        brush.apply(doc["actions"][0])
        brush.apply(intervention(stroke, .58, "unchanged")[0])
        rgb = image_at(brush, (0, 0, span[1] + 26, 100))
    band, _ = strip(color_chroma(rgb, 2), span, [50, 50], doc["brushes"]["flat"])
    return float(np.quantile(sample_phase(band, span, "body")[0], .95))

def main(args):
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    rows=[]
    command_scale=2 if args.grid else 1
    old=json.loads((output/"comparison.json").read_text()) if args.fine or args.grid else None
    if old:
        assert (old["kernel"], old["trigger"], old["window"]) == (NATIVE_ID, args.trigger, args.window)
        assert (old.get("charge", .2), old.get("entry_release", False)) == (args.charge, args.entry_release)
    with kernel(ABI,[*HOOKS,*(FINE if args.fine else [])]) as lib:
        configure(lib)
        for surface in args.support:
            doc,_=study(.86,surface)
            follow=deepcopy(doc["actions"][2:4])
            extend_body(doc)
            doc["actions"] = [*doc["actions"][:2], *follow]
            color_scale = None
            if args.grid:
                # Keep the color reference at 50 µm. Resolve the wiped
                # paint at native 25 µm and the color at a common view scale.
                color_scale = loaded_color_scale(doc)
                doc=regrid(doc,8)
            follow=doc["actions"][-2:]
            stroke=doc["actions"][1]
            extent=round(stroke["points"][-1][1])+26*command_scale
            rect=(0,0,extent,100*command_scale)
            with Engine(doc) as brush:
                brush.apply(dict(doc["actions"][0],amount=args.charge))
                target=stocks(brush).sum()
            images={}
            for wipe,pressure in CASES:
                if args.grid and wipe == "Loaded":
                    continue
                if args.wipe and wipe not in args.wipe and wipe != "Loaded":
                    continue
                # One input pressure curve is replayed at the material pitch.
                # Knot positions in the canonical base document are transformed below.
                if args.grid:
                    original=deepcopy(stroke)
                    original["points"]=[[p[0],p[1]/2,p[2]/2,*p[3:]] for p in stroke["points"]]
                    action=intervention(original,pressure,"unchanged")[0]
                    action["points"]=[[p[0],p[1]*2,p[2]*2,*p[3:]] for p in action["points"]]
                else:
                    action=intervention(stroke,pressure,"unchanged")[0]
                receipts=[gesture(p,pressure) for p in follow]
                stock=compare(doc,wipe,target,action,receipts,rect,0.,args.window,1.,args.entry_release)
                if old is None:
                    gain,fit=calibrate(doc,wipe,target,action,args.trigger,args.window,stock[0]["gross"],args.entry_release)
                else:
                    gain=next(r["gain"] for r in old["rows"] if (r["support"],r["wipe"],r["variant"])==(surface,wipe,"patch"))
                    fit=[]
                trial=compare(doc,wipe,target,action,receipts,rect,args.trigger,args.window,gain,args.entry_release)
                if old is None:
                    np.testing.assert_allclose(trial[0]["gross"], stock[0]["gross"], rtol=.002, atol=0)
                for name,(row,image,depth) in (("standard",stock),("patch",trial)):
                    cohort=dict(support=surface,wipe=wipe,pressure=pressure,variant=name,gain=gain if name=="patch" else 1.,
                                fit=fit if name=="patch" else [],**row)
                    rows.append(cohort)
                    images[(wipe,name)]=(image,depth,cohort)
                    print(surface,wipe,name,row["gross"],row["pulses"],gain,flush=True)
            width=doc["brushes"]["flat"]/command_scale
            span=[round(stroke["points"][i][1]/command_scale) for i in (0,-1)]
            for key,(image,depth,row) in images.items():
                body=depth[14*command_scale:86*command_scale]
                row["material"]={}
                for label in ("body","late"):
                    _,bounds=sample_phase(np.empty((1,span[1]-span[0])),span,label)
                    a=body[:,bounds[0]*command_scale:bounds[1]*command_scale]
                    row["material"][label]=dict(above_5=float((a>=5.).mean()),p95=float(np.percentile(a,95)),
                                                p99=float(np.percentile(a,99)),bare=float((a==0).mean()),
                                                mean=float(a.mean()),above_2=float((a>=2.).mean()))
                if command_scale>1:
                    h,w=image.shape[:2]
                    image=np.asarray(Image.fromarray(image).resize((w//2,h//2),Image.Resampling.BOX))
                band,_=strip(color_chroma(image,2),span,[50,50],width)
                row["color_raw_band"] = band
            if color_scale is None:
                loaded = images[("Loaded", "standard")][2]["color_raw_band"]
                color_scale = float(np.quantile(sample_phase(loaded, span, "body")[0], .95))
            for _, _, row in images.values():
                band = row.pop("color_raw_band")
                row["color"] = metrics(band, span, width, color_scale)
                row["track_runs"] = sample_runs(band, span, width, color_scale)
            if not args.fine and not args.grid:
                cols, crop_height = next(iter(images.values()))[0].shape[1], 67
                plate = Image.new("RGB", (cols, 84 * len(images)), "#faf8f4")
                draw = ImageDraw.Draw(plate)
                for i, ((case, name), (rgb, _, row)) in enumerate(images.items()):
                    draw.text((4, 84*i + 2), f"{case} / {name}, {row['gross']:.2f}", fill="black")
                    plate.paste(Image.fromarray(rgb[17:17 + crop_height]), (0, 84*i + 15))
                plate.save(output / f"{surface}.png")
        patch = next(r for r in rows if r["variant"] == "patch")
        crossing = wet(args.trigger, args.window, patch["gain"], args.entry_release) if not (args.fine or args.grid) else []
    save(output / ("fine.json" if args.fine else "grid-wiped.json" if args.grid else "comparison.json"),
         dict(kernel=NATIVE_ID, trigger=args.trigger, window=args.window, charge=args.charge,
              entry_release=args.entry_release, rows=rows, crossing=crossing))

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group()
    for flag in ("fine", "grid"):
        group.add_argument("--"+flag,action="store_true")
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--support", nargs="+", default=("prepared", "smooth"), choices=("prepared", "smooth"))
    parser.add_argument("--wipe", nargs="+", choices=("Even", "Wipe left"))
    parser.add_argument("--charge", type=float, default=.20, help="retained charge before the first wiped pull")
    parser.add_argument("--entry-release", action="store_true", help="use normal transfer until the first patch opens")
    parser.add_argument("--trigger",type=float,default=.0015)
    parser.add_argument("--window",type=float,default=.11)
    main(parser.parse_args())
