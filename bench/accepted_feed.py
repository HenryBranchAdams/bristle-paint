"""Test a tip's finite supply against the demands of its resolved contact patch."""
import argparse
import ctypes as ct
import json
from contextlib import contextmanager
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import coat_access as coat
from relief_displacement import kernel
from wet_tile import NATIVE_ID, ROOT, save

OUT = ROOT / "outputs/paint-physics/evidence/accepted-feed"
BASE = (0, 1)
ACCEPTED = (4, 1)

# Resolve coverage and remaining interior demand for each touched cell first.
# Then divide the swept budget in proportion to these demands. Keep the old
# order of pickup, flank and sheet transfer and their usual availability bounds.
HOOKS = [
    ("struct Engine {", """static bool use_accepted=false;
static double budget_fraction=1;
struct Engine {
    int access_row=0, access_width=0, access_height=0;
    double *access_volumes=nullptr;"""),
    ("        float norm = 1.f / (pi * tip_along", """        struct Site {
            int ix,iy;
            float demand,coat_share,exposed_tooth,pickup_shape,coating,sheet,core_request;
        };
        std::vector<Site> sites;
        double accepted=0;
        float norm = 1.f / (pi * tip_along"""),
    ("                float skin_left = std::max(0.f, a.skin.amount - from_skin);\n"
     "                float tip_left = std::max(0.f, a.tip.amount - from_tip);\n", ""),
    ("                float qs = std::min(skin_left, demand * coat_share);", """                float exterior=std::min(a.skin.amount,demand*coat_share);
                float core_request=std::min(a.tip.amount,demand-exterior);
                sites.push_back({ix,iy,demand,coat_share,exposed_tooth,pickup_shape,coating,sheet,core_request});
                accepted+=core_request;
            }
        if (use_accepted && accepted>0)
            tip_share=float(std::min(1.,budget_fraction*tip_budget/accepted));
        for (auto site:sites) {
                auto [ix,iy,demand,coat_share,exposed_tooth,pickup_shape,coating,sheet,core_request]=site;
                Cell &c=canvas[size_t(iy)*w+ix];
                float skin_left=std::max(0.f,a.skin.amount-from_skin);
                float tip_left=std::max(0.f,a.tip.amount-from_tip);
                float qs = std::min(skin_left, demand * coat_share);"""),
    ("(demand - qs) * tip_share", "(use_accepted ? core_request : (demand - qs)) * tip_share"),
    ("qs *= 1.f - flank;", coat.HOOKS[-1][1].replace("if (!print_exterior) qs=0;", "")),
]
ABI = coat.ABI.replace("grain_trial=grain; print_exterior=outside!=0;", "use_accepted=grain==4;") + '''
extern "C" void trial_budget_fraction(double fraction) {budget_fraction=fraction;}
'''


@contextmanager
def instrument():
    coupon = Path(__file__).with_name("swept_transfer.cpp").read_text()
    coupon = coupon.replace("c.tooth=.8f;", "c.tooth=.5f;")
    coupon = coupon.replace("e.split_wet_film=true;", "e.split_wet_film=e.coated_contact=true; e.contact_feed.wet_length_widths=1;")
    with kernel(ABI+coupon,HOOKS) as lib:
        for name,args in (("access_mode",[ct.c_int,ct.c_int]),
                          ("access_window",[ct.c_void_p,ct.c_int,ct.c_int,ct.c_int,coat.POINTER]),
                          ("trial_budget_fraction",[ct.c_double]),
                          ("trial_coated_pair",[ct.c_int,ct.c_int,ct.c_double,ct.c_int,coat.POINTER])):
            fn=getattr(lib,name)
            fn.argtypes=args
            fn.restype=None
        yield lib


def overlap(lib):
    rows=[]
    lib.trial_budget_fraction(1.)
    for name,mode in (("recommended",BASE),("accepted",ACCEPTED)):
        coat.arm(lib,mode)
        for scale in (1,2,4):
            for hairs in (1,2):
                for step in (.4,.2,.1,.05):
                    for mirror in (0,1):
                        v=np.zeros(6)
                        lib.trial_coated_pair(scale,hairs,step,mirror,v)
                        assert abs(v[3])<2e-5 and abs(v[4])<2e-4
                        rows.append(dict(rule=name,scale=scale,hairs=hairs,step=step,mirror=mirror,
                                         picked=v[0],downstream=v[1],held=v[2],tag_error=v[3],volume_error=v[4]))
    return rows


def run():
    OUT.mkdir(parents=True,exist_ok=True)
    prior=json.loads((coat.OUT/"comparison.json").read_text())
    sheet=Image.new("RGB",(600,3*164),"#faf8f4")
    draw=ImageDraw.Draw(sheet)
    rows=[]
    wet=[]
    with instrument() as lib:
        for case,pressure in (("wiped",.2),("loaded",.58)):
            for support in ("prepared","smooth"):
                def measure(mode,fraction):
                    lib.trial_budget_fraction(fraction)
                    return coat.dry(lib,support,case,mode,pressure)

                original=measure(BASE,1)
                trial=measure(ACCEPTED,1)
                target=original[0]["steps"][0]["deposit"]
                reference=next(r for r in prior["dry"] if r["arm"]=="Recommended" and
                               (r["case"],r["support"],r["peak"])==(case,support,pressure))
                assert reference["steps"]==original[0]["steps"]
                # Calibrate a common scalar using only pull one on this one support
                # and load. Freeze it for pull two. This isolates total vs placement.
                low,high=0.,1.
                assert trial[0]["steps"][0]["deposit"]>=target>=measure(ACCEPTED,0)[0]["steps"][0]["deposit"]
                for _ in range(14):
                    fraction=(low+high)/2
                    matched=measure(ACCEPTED,fraction)
                    difference=matched[0]["steps"][0]["deposit"]-target
                    if abs(difference)<.0005*target:
                        break
                    if difference>0:
                        high=fraction
                    else:
                        low=fraction
                assert abs(difference)<.001*target
                for j,(label,f,(row,images)) in enumerate((
                    ("Recommended",1.,original),("Accepted demand",1.,trial),("First deposit matched",fraction,matched))):
                    rows.append(dict(rule=label,budget_fraction=f,**row))
                    assert row["prefix"]==original[0]["prefix"]
                    if support=="prepared":
                        x=300*int(case=="loaded")
                        y=164*j
                        draw.text((x+3,y+2),f"{label} / {case}",fill="black")
                        sheet.paste(images[0],(x,y+15))
                        sheet.paste(images[0].crop((102,40,172,61)).resize((140,42),Image.Resampling.NEAREST),(x+3,y+119))
        lib.trial_budget_fraction(1.)
        for name,mode in (("recommended",BASE),("accepted",ACCEPTED)):
            wet.append(dict(rule=name,**coat.wet(lib,mode)))
        assert wet[0]["steps"]==prior["wet"][0]["steps"] and wet[0]["prefix"]==wet[1]["prefix"]
        pairs=overlap(lib)
    sheet.save(OUT/"Pulls.png")
    save(OUT/"comparison.json",dict(kernel=NATIVE_ID,dry=rows,wet=wet,pairs=pairs))


def filmed(video):
    from filmed_paths import MARKS, movie, observe
    from flick_groove_direction import region_interior
    from flick_pair_motion import FOURTH, MODES, REGISTERED, SECTIONS, replay

    clock=movie(video)
    marks=json.loads((REGISTERED/"comparison.json").read_text())["marks"]
    regions=np.array(json.loads((SECTIONS/"sections.json").read_text())["windows_y_x0_x1"])
    prior=json.loads((coat.OUT/"filmed.json").read_text())["rows"]
    rows=[]
    with instrument() as lib:
        for mark,spec in zip(marks,[*MARKS,FOURTH],strict=True):
            phys=observe(video,clock,mark["mark"],spec)[2]
            probe=None
            if mark["mark"]==4:
                x,y,w,h,_,_,mask=region_interior(regions,phys[5])
                probe=(x,y,w,h,mask)
                images=[("Filmed oil",Image.fromarray(phys[1]))]
            for label,mode in (("Recommended",BASE),("Accepted demand",ACCEPTED)):
                def select(brush,enabled):
                    coat.arm(lib,mode if enabled else BASE)
                row,image,_,_=replay(phys,mark,MODES[0],1,None,stage_probe=probe,contact_trial=select)
                if mode==BASE:
                    reference=next(r for r in prior if r["arm"]==label and r["mark"]==mark["mark"])
                    assert row["image_sha256"]==reference["image_sha256"] and row["prints"]==reference["prints"]
                rows.append(dict(rule=label,**row))
                if probe is not None:
                    images.append((label,Image.fromarray(image)))
            assert rows[-1]["initial"]==rows[-2]["initial"]
    save(OUT/"filmed.json",dict(kernel=NATIVE_ID,rows=rows))
    width,height=images[0][1].size
    column=max(width,2*w)+8
    plate=Image.new("RGB",(3*column,height+2*h+28),"#faf8f4")
    draw=ImageDraw.Draw(plate)
    for i,(label,image) in enumerate(images):
        draw.text((column*i+3,2),label,fill="black")
        plate.paste(image,(column*i,16))
        crop=image.crop((x,y,x+w,y+h))
        plate.paste(crop.resize((2*w,2*h),Image.Resampling.NEAREST),(i*column,height+23))
    plate.save(OUT/"Filmed-lift.png")


def crossings(archive):
    from flick_section_crossings import main
    with instrument() as lib:
        main(archive,arms=[("recommended",4,0.),("accepted",4,0.)],
             configure_prefix=lambda b:coat.arm(lib,BASE),
             configure_receiver=lambda b,name:coat.arm(lib,BASE if name=="recommended" else ACCEPTED),
             destination=OUT)
    rows=json.loads((OUT/"loaded-crossings.json").read_text())["rows"]
    old=json.loads((coat.OUT.parent/"first-wetting/loaded-crossings.json").read_text())["rows"]
    control={r["mark"]:r for r in old if r["law"]=="endpoint"}
    for row in rows:
        if row["law"]=="recommended":
            assert row["wake"]==control[row["mark"]]["wake"]


def ridge_profiles():
    from live_squeeze import EVENT
    from wet_tile import Engine

    rows=[]
    for support in ("smooth","prepared"):
        doc,_=coat.study(.86,support)
        # Disable resting flow. At lift the difference between signed local brush
        # exchange and final thickness now measures the net redistribution field.
        del doc["leveling"]
        load,pull=doc["actions"][:2]
        with instrument() as lib:
            for label,mode in (("Recommended",BASE),("Accepted demand",ACCEPTED)):
                for squeeze in (0.,doc["wet_rework"]["squeeze_depth"]):
                    config=dict(doc,wet_rework=dict(doc["wet_rework"],squeeze_depth=squeeze))
                    with Engine(config) as brush:
                        coat.arm(lib,mode)
                        brush.apply(load)
                        blocks=[]
                        brush.apply(pull,transfer_sink=lambda b:blocks.append(bytes(b)))
                        events=np.frombuffer(b"".join(blocks),EVENT)
                        rect=(0,0,300,100)
                        final=np.asarray(brush.surface("amount",rect)).reshape(100,300).astype(float)
                        net=np.zeros_like(final)
                        np.add.at(net,(events["y"],events["x"]),np.where(events["kind"]==0,-1,1)*events["volume"])
                        cell_area=1/brush.pixels_per_unit**2
                        shift=final*cell_area-net
                        added=np.maximum(shift,0)
                        mass_error=float(shift.sum())
                        assert abs(mass_error)<.0003
                        if squeeze==0:
                            assert np.abs(shift).max()<2e-5
                        # At each body section locate the lateral extremes of direct
                        # contact, then measure outward accumulations in the outer
                        # quarters and beyond. The front is beyond all direct contact.
                        ys,xs=np.nonzero(net>0)
                        sides=np.zeros_like(net,bool)
                        for col in range(76,208):
                            local=ys[xs==col]
                            lo,hi=local.min(),local.max()
                            span=hi-lo
                            sides[:,col]=(np.arange(100)<=lo+.25*span)|(np.arange(100)>=hi-.25*span)
                        _,err=coat.check_ledger(brush)
                        rows.append(dict(rule=label,support=support,squeeze=squeeze,gross_deposit=brush.stats()["last_stroke"]["deposited"],
                            gross_displaced=brush.stats()["last_stroke"]["displaced_volume"],net_shift_residual=mass_error,
                            accumulated=added.sum(),side_accumulated=added[sides].sum(),beyond_front=added[:,xs.max()+1:].sum(),
                            side_accumulation_p99_um=float(np.percentile(added[sides],99)/cell_area*doc["canvas"]["ground_map"]["paint_unit_um"]),balance=err))
    save(OUT/"ridges.json",dict(kernel=NATIVE_ID,rows=rows))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    choice=parser.add_mutually_exclusive_group()
    choice.add_argument("--film",type=Path)
    choice.add_argument("--crossings",type=Path)
    choice.add_argument("--ridges",action="store_true")
    args=parser.parse_args()
    if args.film:
        filmed(args.film)
    elif args.crossings:
        crossings(args.crossings)
    elif args.ridges:
        ridge_profiles()
    else:
        run()
