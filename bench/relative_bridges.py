"""Test whether changes in present tip spacing improve persistent paint delivery."""
from argparse import ArgumentParser
from contextlib import contextmanager
import ctypes as ct
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import contact_audit
from contact_delivery import gesture,start
from engine import Engine, NATIVE_ID
from flick_loading import stocks
from group_release_replay import profile
from material_grid import regrid
from relief_displacement import kernel
from rework_trials import ROOT, save
from scumble_delivery import fraction
from second_pull import image_at,study
from shoreline_contact import audit_stroke, digest, receiver_actions, rock
from support_handoff import check_ledger
from track_takeover import travel


MODES = ("Ordinary", "Free links", "Spacing links")
SAMPLINGS = ((4,1.), (4,.5), (8,1.))
BRIDGE_UPDATE = "            if (driven) a.bridged_left = liquid > a.bridge_threshold + tension - (a.bridged_left ? .105f : 0.f);"
HOOKS = [
    ("struct Engine {", """struct Engine {
    int relative_bridges=0;
    double bridge_work[5]{};
    float prev_pressure=0.f;
"""),
    (BRIDGE_UPDATE, """
            const bool connected = a.bridged_left;
            const bool mechanical_pair = a.supported() || left.supported();
            // Distances in the model are effective bristle-group distances.
            // A rigid translation gives the same separation. When off the bed,
            // use the free fan plus its stored deformation in ferrule coordinates.
            if (relative_bridges && dt>0 && (!driven || relative_bridges==2)) {
                const float across = .5f*b.width*(a.u-left.u);
                const float forward = .041f*b.width*(a.v-left.v);
                const float reference_splay = mechanical_pair
                    ? .56f+.51f*std::sqrt(prev_pressure) : .56f;
                const float reference=std::hypot(across*reference_splay,forward);
                float span;
                if (mechanical_pair) {
                    span=std::hypot(a.x-left.x,a.y-left.y);
                } else {
                    span=std::hypot(.56f*across + (a.compression-left.compression) +
                                    (a.deflection-left.deflection)+(a.bend_across-left.bend_across),
                                    forward+(a.bend_front-left.bend_front));
                }
                const float extension=std::clamp((span-reference)/std::max(reference,.12f),-.6f,1.5f);
                const float separation_penalty=.42f*extension;
                const float threshold=std::max(.04f,a.bridge_threshold+separation_penalty+tension);
                a.bridged_left=liquid > threshold-(connected ? .105f : 0.f) && liquid>0;
                bridge_work[0]+=span;
                bridge_work[1]+=reference;
                bridge_work[2]+=1;
            } else if (driven) {
                a.bridged_left = liquid > a.bridge_threshold + tension - (connected ? .105f : 0.f);
            }
            bridge_work[3]+=!connected && a.bridged_left;
            bridge_work[4]+=connected && !a.bridged_left;
"""),
    ("        float broad_face = ease((std::abs(history.face) - .28f) / .58f);", """        prev_pressure=pressure;
        float broad_face = ease((std::abs(history.face) - .28f) / .58f);"""),
    ("        contact_feed = b.feed;", """        std::fill_n(bridge_work,5,0.);
        prev_pressure=0.;
        contact_feed = b.feed;"""),
]
ABI = """
extern "C" void bp_relative_bridges(Engine *e,int mode) { e->relative_bridges=mode; }
extern "C" void bp_relative_bridges_read(const Engine *e,double *out) {
    std::copy_n(e->bridge_work,5,out);
}
"""


@contextmanager
def instrument():
    with kernel(ABI+contact_audit.ABI,[*HOOKS,*contact_audit.HOOKS]) as lib:
        contact_audit.bind(lib)
        lib.bp_relative_bridges.argtypes=[ct.c_void_p,ct.c_int]
        lib.bp_relative_bridges.restype=None
        lib.bp_relative_bridges_read.argtypes=[ct.c_void_p,np.ctypeslib.ndpointer(np.float64,flags="C_CONTIGUOUS")]
        lib.bp_relative_bridges_read.restype=None
        yield


def arm(brush, mode, step):
    brush.lib.bp_relative_bridges(brush.handle,mode)
    brush.lib.bp_audit_contact_step(brush.handle,step)


def measured(brush,action,rect,region,step,body_scale=None,tint=None):
    before=image_at(brush,rect) if tint is not None else None
    row, rgb = audit_stroke(brush,action,rect,step,body_scale)
    info=np.zeros(5)
    brush.lib.bp_relative_bridges_read(brush.handle,info)
    _,err=check_ledger(brush)
    stats=row["stats"]
    deposited=stats["last_stroke"]
    track=stats["tracer"]
    out=dict(laid=deposited["deposited"],donor=track["last_deposited"],picked=track["last_picked_up"],
             donor_held=track["on_brushes"]["flat"],
             pressure=deposited["displaced_volume"],lift=deposited["lift_film_deposited"],error=err,
             opened=int(info[3]),broken=int(info[4]),mean_span_ratio=info[0]/info[1] if info[1] else None,
             resumptions=row["scores"]["body"]["0.65"]["break_then_resume"],
             total=row["scores"]["body"]["0.65"]["breaks_with_neighbor"],
             scale=row["scores"]["scale"],sha256=sha256(rgb).hexdigest(),
             stores=stocks(brush).sum(axis=0).tolist())
    if tint is not None and region is not None:
        contrast=fraction(rgb,before,tint)[region]
        depth=np.asarray(brush.surface("amount",rect)).reshape(rect[3],rect[2])[region]*40
        out.update(strong=float(np.mean(contrast>.75)),p95_um=float(np.quantile(depth,.95)),
                   at_most_one_um=float(np.mean(depth<=1)),area_um=float(depth.mean()))
    return out,rgb


def clean(output, samplings):
    cases=(("Loaded",.58,"straight",.86),("Wipe left",.58,"alternating angle",.36),
           ("Even",.20,"straight",.20),("Wipe left",.44,"short lift",.30))
    results={}
    for support in ("prepared","smooth"):
        doc,tint=study(.86,support)
        doc.pop("leveling")
        profile(doc)
        for grid,step in samplings:
            s=grid//4
            tested=regrid(doc,grid)
            rows={}
            panel=Image.new("RGB",(300*s*3+32,len(cases)*3*(100*s+18)+8), "#f3ecdf")
            label=ImageDraw.Draw(panel)
            for j,(wipe,pressure,path,retained) in enumerate(cases):
                with Engine(tested) as brush:
                    brush.apply(dict(tested["actions"][0],amount=retained))
                    target=stocks(brush).sum()
                scales=[None,None,None]
                series={}
                for k,mode in enumerate(MODES):
                    with Engine(tested) as brush:
                        arm(brush,k,step)
                        start(brush,tested["actions"][0],wipe,target)
                        pulls=[]
                        for i,original in enumerate(tested["actions"][1:4]):
                            rect=(0,100*i*s,300*s,100*s)
                            if path=="short lift":
                                command=rock(gesture(original,pressure),tested["brushes"]["flat"],.9,False,short=True)
                            else:
                                command=travel(original,pressure,path,1)
                            reading,rgb=measured(brush,command,rect,np.s_[40*s:61*s,76*s:208*s],step,scales[i],tint)
                            if k==0:
                                scales[i]=reading["scale"]
                            pulls.append(reading)
                            x,y=8+i*(300*s+8),8+(j*3+k)*(100*s+18)
                            label.text((x,y),f"{wipe} {path} · {mode} · {i+1}",fill="#211f1c")
                            panel.paste(Image.fromarray(rgb),(x,y+15))
                    series[mode]=pulls
                    print(support,grid,step,wipe,path,mode,
                          [(round(r["laid"],2),round(r["strong"],3),r["resumptions"],r["broken"]) for r in pulls],flush=True)
                rows[f"{wipe}/{path}"]=series
            results[f"{support}/{grid}/{step:g}"]=rows
            panel.save(output/f"{support}-{grid}-{step:g}.png")
            save(output/"clean.json",dict(kernel=NATIVE_ID,results=results))


def crossing(study_doc, prefix_count, region, output, name, samplings, isolate=False):
    results = {}
    schedules = {title: [mode]*3 for mode,title in enumerate(MODES)}
    if isolate:
        schedules.update({"Spacing on crossing": [2,0,0], "Spacing on prints": [0,2,2]})
    for grid,step in samplings:
        sample = regrid(study_doc, grid)
        commands = sample["actions"]
        crop = tuple(x*grid//4 for x in region)
        common = None
        columns = {}
        scales = [None]*3
        for title,modes in schedules.items():
            with Engine(sample) as brush:
                arm(brush,0,1.)
                for command in commands[:prefix_count]:
                    brush.apply(command)
                before = digest(brush, "flat")
                if common is None:
                    common = before
                assert common == before
                readings, frames = [], []
                for i,(mode,command) in enumerate(zip(modes,commands[prefix_count:prefix_count+3])):
                    arm(brush,mode,step)
                    row, frame = measured(brush,command,crop,None,step,scales[i])
                    if title==MODES[0]:
                        scales[i]=row["scale"]
                    readings.append(row)
                    frames.append(frame)
                print(name,grid,step,title,
                      [(round(r["laid"],3),round(r["donor"],3),round(r["pressure"],3),r["resumptions"]) for r in readings],
                      flush=True)
            columns[title] = frames
            results.setdefault(f"{grid}/{step:g}", {})[title] = readings
        w,h = crop[2:]
        page = Image.new("RGB", (3*(w+10)+10,3*(h+24)+10), "#f3ecdf")
        draw = ImageDraw.Draw(page)
        for i,label in enumerate(("Crossing","Next pull","Second later pull")):
            for j,title in enumerate(MODES):
                x,y = 10+j*(w+10),10+i*(h+24)
                draw.text((x,y),f"{label} / {title}",fill="#211f1c")
                page.paste(Image.fromarray(columns[title][i]), (x,y+16))
        page.save(output/f"{name}-{grid}-{step:g}.png")
    return results


def tagged(output):
    doc=json.loads((ROOT/"studies/artist-flat.json").read_text())
    doc.pop("leveling")
    profile(doc)
    doc["actions"]=doc["actions"][:5]+receiver_actions(doc)
    results = crossing(doc,4,(10,21,584,260),output,"tagged",SAMPLINGS,isolate=True)
    save(output/"tagged.json",dict(kernel=NATIVE_ID,results=results))


def painting(study_path,output):
    source = study_path.read_bytes()
    doc = json.loads(source)
    actions = doc["actions"]
    tail = actions[-3:]
    if len(tail)!=3 or any(a["op"]!="stroke" or a["brush"]!="flat" for a in tail):
        raise ValueError("The seascape study must end in the three recorded reflection pulls")
    results = crossing(doc,len(actions)-3,(274,189,241,102),output,"painting",SAMPLINGS[:2])
    save(output/"painting.json",dict(kernel=NATIVE_ID,study_sha256=sha256(source).hexdigest(),results=results))


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--painting",type=Path,help="The Last Light on the Sound study export")
    parser.add_argument("--part", choices=("clean","tagged","painting"),required=True)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    with instrument():
        if args.part == "clean":
            clean(args.output,SAMPLINGS)
        elif args.part == "tagged":
            tagged(args.output)
        elif args.painting:
            painting(args.painting,args.output)
        else:
            parser.error("painting requires the exported --painting study")
