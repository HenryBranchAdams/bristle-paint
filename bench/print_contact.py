"""Isolate routes by which paint recovered from a wet undercoat reaches a clean print."""
import argparse
import ctypes as ct
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from wet_return_carry import Engine, ROOT, recipe, save
from engine import HAIR_FIELDS, NATIVE_ID, TRANSFER_KINDS
from live_squeeze import EVENT
from relief_displacement import kernel

OUT = ROOT/"outputs/paint-physics/evidence/print-contact"
MODES = {"ordinary": 0, "record": 1, "fixed path": 2, "fixed path and tip ellipse": 6,
         "no pockets": 8, "no lateral exchange": 16, "neither exchange": 24,
         "fixed path and ellipse without exchange": 30, "limited by gap": 32,
         "fixed path, tip ellipse and flank contact": 70, "continuous exchange": 128}
CROP = (275, 105, 170, 100)


def instrument():
    probe = Path(__file__).with_suffix(".inc").read_text()
    hooks = [('struct Brush {', probe+'\nstruct Brush {'),
             ('void exchange_pocket(bool touching_neighbor, float advance) {',
              'void exchange_pocket(bool touching_neighbor, float advance, bool exact) {'),
             ('exchange * std::min(1.f, advance * .17f)',
              'exchange * (exact ? -std::expm1(-advance*.17f) : std::min(1.f, advance * .17f))'),
             ('-exchange * std::min(1.f, advance * rate)',
              '-exchange * (exact ? -std::expm1(-advance*rate) : std::min(1.f, advance * rate))'),
             ('if (pressure <= 0 || (transfer_force', '''print_probe.pose(a,current_pose_ms,target_x,target_y,force,transfer_force,gap,bridge_reach);
            if (pressure <= 0 || (transfer_force'''),
             ('if (trace && qt + qs > 0)', '''print_probe.tip_out += double(qt)*a.tip.color.tracer;
                print_probe.skin_out += double(qs)*a.skin.color.tracer;
                if (trace && qt + qs > 0)'''),
             ('float threshold = .94f', '''print_probe.tip(a,t,x,y,tip_along,tip_across);
        float threshold = .94f'''),
             ('if (a.bridged_left && p.pressure', 'if (!(print_probe.mode & PrintProbe::no_lateral) && (print_probe.reached(a) || print_probe.reached(left)) && a.bridged_left && p.pressure'),
             ('a.exchange_pocket(end > start, advance);', 'print_probe.exchange(hairs,j,start,end,advance);'),
             ('float flank_length = a.radius', 'print_probe.flank(flank);\n        float flank_length = a.radius'),
             ('ceil(sweep / .72)', 'ceil(sweep / (.72/print_probe.refinement))'),
             ('ceil(travel / .78f)', 'ceil(travel / (.78f/print_probe.refinement))')]
    interface = Path(__file__).with_name("print_contact_controls.cpp").read_text()
    return kernel(interface, hooks)


def top_up(dose):
    return dict(op="load", brush="flat", mode="topup", mass_mg=dose, color="#ba4926",
                donor_color="#234ba0", tracer=.5, tip_fraction=1, coat_fraction=0)


def run(lib, doc, dose, mode, pigment, refinement=1):
    lib.print_mode(0)
    with Engine(doc) as b:
        for action in doc["actions"][:3]:
            b.apply(action)
        assert b.lib.bp_begin_origin(b.handle, *b.rectangle(), pigment)
        for action in doc["actions"][3:5]:
            b.apply(action)
        b.apply(top_up(dose))
        enter = b.brush_inventory("flat")["stores"]
        lib.print_mode(MODES[mode])
        lib.print_refine(refinement)
        sums = np.zeros(len(TRANSFER_KINDS))
        spans = []
        def collect(block):
            ev = np.frombuffer(block, dtype=EVENT)
            sums[:] += np.bincount(ev["kind"],weights=ev["donor"],minlength=len(sums))
        def contact(ms):
            if 48 <= ms <= 195:
                hair = np.asarray(b.hair_states("flat")).reshape(-1,len(HAIR_FIELDS))
                solid = hair[hair[:,4]==1]
                if len(solid):
                    # Transverse to the central straight segment, in native cells.
                    normal = np.array([2.,72.])/np.hypot(2.,72.)
                    across = solid[:,2:4] @ normal
                    spans.append((ms,len(solid),np.ptp(across),np.std(across)))
        b.apply(doc["actions"][5],transfer_sink=collect,observer=contact,interval_ms=8)
        assert lib.print_matched(), (dose,mode)
        flow=np.array([[lib.print_flow(i,j) for j in (0,1)] for i in range(5)])
        tip_sources=np.array([lib.print_tip_source(i) for i in (0,1)])
        np.testing.assert_allclose(tip_sources.sum(),sums[1],rtol=1e-7,atol=1e-8)
        lib.print_refine(1)
        lib.print_mode(0)
        origin = np.array(b.surface("tracer",CROP)).reshape(CROP[3],CROP[2])
        amount = np.array(b.surface("amount",CROP)).reshape(origin.shape)
        rgb = Image.frombytes("RGB",CROP[2:],b.pixels(CROP)[2])
        inv = b.brush_inventory("flat")["stores"]
        factor = b.volume_unit_mm3
        # The event ledger, crop and inventory are independent views of the same paint.
        emitted = sums[1:].sum()
        receiver = np.asarray(b.surface("tracer",(270,0,330,300))).sum(dtype=float)/b.pixels_per_unit**2
        assert sums[0]==0 and abs(receiver-emitted)*factor < 2e-7
        held = lambda stores: sum(v["native_donor_volume"] for v in stores.values())
        assert abs(held(enter)-held(inv)-emitted)*factor < 2e-7
        b.apply(doc["actions"][6])
        later = b.stats()["tracer"]["last_deposited"]
        assert abs(held(inv)-later-held(b.brush_inventory("flat")["stores"]))*factor < 2e-7
        return dict(routes=sums*factor, flow=flow*factor, tip_sources=tip_sources*factor, second=later*factor, inventory=held(enter)*factor,
                    width=np.array(spans), source_um=origin*doc["canvas"]["ground_map"]["paint_unit_um"],
                    image=rgb, amount=amount)


def measure(lib, doc, dose, mode, refinement=1):
    # Establish both labels on independent replays; mechanics and native RGB are identical.
    all_paint = run(lib,doc,dose,mode,False,refinement)
    tagged = run(lib,doc,dose,mode,True,refinement)
    np.testing.assert_array_equal(all_paint["amount"],tagged["amount"])
    assert all_paint["image"].tobytes()==tagged["image"].tobytes()
    def mass(key):
        return 1.1*all_paint[key] + .5*tagged[key]
    width = all_paint["width"]
    row = dict(tip_charge_mg=dose, mode=mode, refinement=refinement, pocket_exchange_mg=mass("flow").tolist(), first_mg=mass("routes")[1:].sum(),
               second_mg=mass("second"), enter_mg=mass("inventory"),
               routes_mg=dict(zip(TRANSFER_KINDS,mass("routes"))),
               direct_tip_sources_mg=dict(zip(("tip","exterior"),mass("tip_sources"))),
               span_um=width[:,2].mean()*50, rms_across_um=width[:,3].mean()*50,
               mean_solid_hairs=width[:,1].mean(), samples=len(width),
               rgb_sha256=hashlib.sha256(all_paint["image"].tobytes()).hexdigest())
    return row, all_paint


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    prior = json.loads((OUT.parent/"wet-return-carry/internal-load.json").read_text())["rows"]
    rows = []
    sheet = Image.new("RGB",(554,3*140+22),"#faf8f4")
    labels = ImageDraw.Draw(sheet)
    for x,title in [(6,"First clean print"),(185,"Recovered film, 0 to 10 microns"),(370,"Central tracks, native cells at 2x")]:
        labels.text((x,4),title,fill="black")
    with instrument() as lib:
        lib.print_mode.argtypes=[ct.c_int]
        lib.print_mode.restype=None
        lib.print_flow.restype=ct.c_double
        lib.print_tip_source.restype=ct.c_double
        lib.print_pair.argtypes=[ct.c_float,ct.c_int,ct.c_int,ct.POINTER(ct.c_double)]
        lib.print_open_pair.argtypes=[ct.c_int,ct.c_float,ct.POINTER(ct.c_double)]
        opening_checks=[]
        for capacity in (.02,2.):
            for steps in (1,2,4):
                result=(ct.c_double*2)()
                lib.print_open_pair(steps,capacity,result)
                target=min(capacity,-np.expm1(-.23))
                np.testing.assert_allclose(result[:],[target,1-target],atol=1e-7,rtol=0)
                opening_checks.append(dict(capacity=capacity,steps=steps,skin=result[0],protected=result[1]))
        pair_checks=[]
        for distance, group in ((0.,0),(2.,0),(3.,1),(5.,2)):
            for steps in (1,2,4):
                result=(ct.c_double*3)()
                lib.print_pair(distance,steps,0,result)
                assert result[0]==group and abs(result[2]-2.)<3e-7
                assert (result[1]>0)==(group!=2)
                original = result[1]
                lib.print_pair(distance,steps,1,result)
                target = 2*1.225/2.225 if group!=2 else 0.
                expected = target * (-np.expm1(-.17))
                assert abs(result[1]-expected)<1e-7 and abs(result[2]-2.)<3e-7
                pair_checks.append(dict(separation_radii=distance,steps=steps,pocket=original,
                                        integrated_pocket=result[1],analytic_pocket=expected))
        for ground in ("prepared","smooth"):
            doc=recipe(ground,4,.86,"wipe")
            reference,_=measure(lib,doc,0.,"record")
            for dose in (0.,.1,1.):
                for mode in MODES:
                    if mode=="record":
                        continue
                    row,read=measure(lib,doc,dose,mode)
                    if mode=="ordinary":
                        old=next(r for r in prior if r["support"]==ground and r["internal_load_mg"]==dose
                                 and r["placement"]==("tip" if dose else "none"))
                        np.testing.assert_allclose([row["first_mg"],row["second_mg"]],old["print_mg"],atol=2e-7,rtol=0)
                        if ground=="prepared":
                            y=24+(0.,.1,1.).index(dose)*140
                            sheet.paste(read["image"],(6,y))
                            height=Image.fromarray(np.uint8(255*(1-np.clip(read["source_um"]/10,0,1))))
                            sheet.paste(height,(185,y))
                            detail=read["image"].crop((57,32,139,73))
                            sheet.paste(detail.resize((164,82),Image.Resampling.NEAREST),(370,y))
                            labels.text((6,y+106),f"{dose:g} mg added at tips    {row['first_mg']:.3f} mg from first stroke",fill="black")
                    if "fixed path" in mode:
                        assert abs(row["span_um"]-reference["span_um"])<1e-7
                        assert row["mean_solid_hairs"]==reference["mean_solid_hairs"]
                        if dose==0 and "without" not in mode:
                            assert row["rgb_sha256"]==reference["rgb_sha256"]
                    row["support"]=ground
                    rows.append(row)
            if ground=="prepared":
                for steps in (2,4):
                    for mode in ("ordinary","no pockets","limited by gap","continuous exchange"):
                        for dose in (0.,.1,1.):
                            row,_=measure(lib,doc,dose,mode,steps)
                            rows.append(dict(row,support=ground))
    sheet.save(OUT/"First-print.png")
    save(OUT/"comparison.json",dict(kernel=NATIVE_ID, rows=rows, pair_checks=pair_checks, opening_checks=opening_checks,
        flow_rows=["overlapping","within column limit","beyond column limit","unresolved","single hair"],
        flow_columns=["entering pocket","leaving pocket"]))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export",type=Path,help="write the ordinary 0.10 mg study for public replay")
    args=parser.parse_args()
    if args.export:
        doc=recipe("prepared",4,.86,"wipe")
        doc["actions"].insert(5,top_up(.1))
        save(args.export,doc)
    else:
        main()
