"""Trace how a lifting flat prints between hairs and test two supply assumptions."""
import argparse
import ctypes as ct
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from lift_supply import NATIVE_ID, ROOT, geometry, measure, save
from relief_displacement import kernel

OUT = ROOT / "outputs/paint-physics/evidence/pair-bridges"
MODES = ("starter", "grouped pairs", "exterior stock", "grouped exterior")
FIELDS = ("volume", "ungrouped_volume", "positive_clear_gap_volume",
          "clear_gap_times_volume", "max_clear_gap", "max_midpoint_x",
          "last_release_ms", "last_min_tip_y", "last_max_tip_y", "last_pairs")
PTR = ct.POINTER(ct.c_double)


def trial_kernel():
    debit = """        a.draw_bridge(pool, total * .5f, contact_feed.active());
        b.draw_bridge(pool, total * .5f, contact_feed.active());"""
    exterior = """
        if (pair_mode & 2) {
            for (Hair *h : {&a,&b}) {
                // Each hair funds half the requested print, drawing the same
                // fraction of its two exterior stocks. Never borrow twice.
                float available=h->skin.amount+h->pocket.amount;
                if (available<=0) continue;
                float f=std::min(1.f,.5f*total/available);
                pool.add(h->skin.remove(h->skin.amount*f),h->skin.color);
                pool.add(h->pocket.remove(h->pocket.amount*f),h->pocket.color);
            }
        } else {
""" + debit + """
        }
        if (pool.amount>0 && stroke_number>=1 && stroke_number<=3) {
            double *row=pair_stats[stroke_number-1];
            double gap=std::max(0.f,span-a.radius-b.radius);
            row[0]+=pool.amount;
            if (!b.bridged_left) row[1]+=pool.amount;
            if (gap>0) row[2]+=pool.amount;
            row[3]+=pool.amount*gap;
            row[4]=std::max(row[4],gap);
            row[5]=std::max(row[5],.5*double(ax+bx));
            double ms=1000.*(double(t)-time);
            if (row[9]==0 || ms!=row[6]) {
                row[6]=ms; row[7]=std::min(ay,by); row[8]=std::max(ay,by); row[9]=0;
            }
            row[7]=std::min(row[7],double(std::min(ay,by)));
            row[8]=std::max(row[8],double(std::max(ay,by)));
            ++row[9];
        }"""
    # Apply the grouping gate after normal canvas exposure so this intervention
    # changes only the paint debited from and deposited by these two hairs.
    subs = [
        ("struct Tables {", """static int pair_mode=0;
static double pair_pose=.72, pair_stats[3][10]{};
static float pair_step=.78f;
struct Tables {"""),
        ("ceil(sweep / .72)", "ceil(sweep / pair_pose)"),
        ("ceil(travel / .78f)", "ceil(travel / pair_step)"),
        (debit, "        if ((pair_mode & 1) && !b.bridged_left) return;\n" + exterior),
    ]
    api = """
extern "C" void lift_settings(int mode,float tip,double pose) {
    pair_mode=mode; pair_step=tip; pair_pose=pose;
    for (auto &row:pair_stats) for (double &v:row) v=0;
}
extern "C" void read_pair_stats(double *out) {
    for (const auto &row:pair_stats) for (double v:row) *out++=v;
}
"""
    return kernel(api + Path(__file__).with_name("pair_bridge_control.cpp").read_text(), subs)


def controls(lib):
    result=[]
    for mode, label in enumerate(MODES):
        for span in (0, .5, 1, 1.5, 2.5, 3.5, 4.5):
            for coat in (0, .025, .25):
                for grouped in (False, True):
                    lib.lift_settings(mode,.78,.72)
                    out=(ct.c_double*4)()
                    lib.pair_pull(span,coat,grouped,4,.195,0,out)
                    laid,blue,tip,skin=out
                    np.testing.assert_allclose([laid+tip+skin,blue+skin],[4+2*coat,2*coat],atol=4e-6)
                    if span in (0,4.5) or (mode&1 and not grouped): assert laid==0
                    if mode&2: np.testing.assert_allclose([tip,laid],[4,blue],atol=2e-6)
                    if mode==0 and coat==0 and span==2.5:
                        np.testing.assert_allclose([laid,blue],[4,0],atol=4e-6)
                    result.append(dict(mode=label,center_separation=span,exterior_per_hair=coat,
                                       grouped=grouped,laid=laid,blue=blue,tip_left=tip,coat_left=skin))
    sampling=[]
    for mode in (0,3):
        lib.lift_settings(mode,.78,.72)
        for grid in (2,4,8):
            for step in (.78,.195,.04875):
                for span in (.5,2.5):
                    twins=[]
                    for rev in (0,1):
                        out=(ct.c_double*4)()
                        lib.pair_pull(span,.25,1,grid,step,rev,out)
                        laid,blue,tip,skin=out
                        np.testing.assert_allclose([laid+tip+skin,blue+skin],[4.5,.5],atol=7e-6)
                        twins.append(laid)
                    np.testing.assert_allclose(*twins,atol=5e-6)
                    sampling.append(dict(mode=MODES[mode],grid=grid,max_step=step,
                                         center_separation=span,forward=twins[0],reverse=twins[1]))
    save(OUT/"pairs.json",dict(kernel=NATIVE_ID, radius=.5, tip_per_hair=2, rows=result, sampling=sampling))


def coupons(lib):
    starter=json.loads((ROOT/"studies/artist-oil.json").read_text())
    archive=json.loads((OUT.parent/"lift-supply/coupons.json").read_text())["rows"]
    plate=Image.new("RGB",(4*266,4*177),"white")
    draw=ImageDraw.Draw(plate)
    rows=[]
    for j,ground in enumerate(("smooth","prepared")):
        doc=geometry(starter,ground,large=True)
        for mode,label in enumerate(MODES):
            for k,(charge,refine) in enumerate(((.2,False),(.86,False),(.2,True))):
                r,img=measure(lib,doc,charge,mode,refined=refine)
                stats=(ct.c_double*(3*len(FIELDS)))()
                lib.read_pair_stats(stats)
                traces=[dict(zip(FIELDS,stats[i*len(FIELDS):(i+1)*len(FIELDS)])) for i in range(3)]
                np.testing.assert_allclose(traces[0]["volume"],r["channels"][0][4],atol=3e-5)
                if mode==0:
                    previous=next(v for v in archive if v["mode"]=="starter" and v["support"]==ground
                                  and v["load"]==charge and v["refined"]==refine and v["lift_time_scale"]==1)
                    assert previous["image_sha256"]==r["image_sha256"] and previous["prints"]==r["prints"]
                rows.append(dict(support=ground,mode=label,load=charge,refined=refine,
                                 pair_by_stroke=traces,**r))
                if not refine:
                    x,y=266*mode+4,177*(2*j+k)+2
                    draw.text((x,y),f"{ground} / {charge:.0%} / {label}",fill="black")
                    plate.paste(img,(x,y+14))
                    plate.paste(img.crop((159,45,251,79)),(x,y+133))
                    draw.text((x+97,y+145),"native ending detail",fill="black")
    plate.save(OUT/"Pulls.png")
    save(OUT/"coupons.json",dict(kernel=NATIVE_ID,rows=rows))


def common_receivers(lib):
    starter=json.loads((ROOT/"studies/artist-oil.json").read_text())
    all_rows=json.loads((OUT/"coupons.json").read_text())["rows"]
    rows=[]
    for ground in ("smooth","prepared"):
        doc=geometry(starter,ground,large=True)
        for charge in (.2,.86):
            first=next(r for r in all_rows if r["support"]==ground and r["mode"]==MODES[3]
                       and r["load"]==charge and not r["refined"])
            common,_=measure(lib,doc,charge,3,common_print=True)
            assert first["image_sha256"]==common["image_sha256"] and first["at_lift"]==common["at_lift"]
            rows.append(dict(support=ground,load=charge,held_at_lift=common["at_lift"],
                             experimental_prints=first["prints"],starter_prints=common["prints"],
                             experimental_remaining=first["remaining"],starter_remaining=common["remaining"],
                             ledger_error=common["ledger_error"],donor_error=common["donor_error"]))
    save(OUT/"common-receivers.json",dict(kernel=NATIVE_ID,rows=rows))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive",type=Path,help="also compare six development oil marks")
    args=parser.parse_args()
    with trial_kernel() as lib:
        lib.lift_settings.argtypes=[ct.c_int,ct.c_float,ct.c_double]
        lib.pair_pull.argtypes=[ct.c_float,ct.c_float,ct.c_int,ct.c_int,ct.c_float,ct.c_int,PTR]
        lib.read_pair_stats.argtypes=[PTR]
        controls(lib)
        coupons(lib)
        common_receivers(lib)
    if args.archive:
        from lift_supply_oils import main as oils
        oils(args.archive, factory=trial_kernel, modes=MODES, out=OUT)


if __name__=="__main__":
    main()
