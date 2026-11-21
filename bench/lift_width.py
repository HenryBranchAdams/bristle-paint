"""Locate the last moving and pinned deposits and vary the width of a peeling hair."""
import argparse
import ctypes as ct
import json
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from lift_supply import NATIVE_ID, ROOT, geometry, measure, save
from relief_displacement import kernel
from regression import cli

OUT=ROOT/"outputs/paint-physics/evidence/lift-width"
MODES=("starter","narrow footprint","reach only","narrow and reach")
ROUTES={3:"moving film",5:"pinned foot"}
# Five intervals of the prescribed 395–550 ms unload, including its final pose.
EDGES=(395,426,457,488,519,551)


def trial_kernel():
    anchor="        float sheet_norm = 3.f / (pi * sheet_x * sheet_y);"
    gap="            float bridge_reach = .15f * peel"
    trace="                    qs += surface;"
    foot="        foot.delivered += oil.amount;"
    # Width and depth usually share one ellipse. Changing each independently
    # distinguishes concentrating the print from allowing a larger normal gap.
    subs=[
        ("struct Tables {","""static int width_mode=0;
static double pose_step=.72, normal_trace[2][5][4]{};
static float tip_step=.78f;
static void record_clearance(int route,double ms,float volume,float gap,bool breaking) {
    if (volume<=0 || ms<395 || ms>550.01) return;
    int bin=std::min(4,int((ms-395)/31));
    double *row=normal_trace[route][bin];
    row[0]+=volume; row[1]+=volume*gap;
    if (gap>0) row[2]+=volume;
    if (breaking) row[3]+=volume;
}
struct Tables {"""),
        ("ceil(sweep / .72)","ceil(sweep / pose_step)"),
        ("ceil(travel / .78f)","ceil(travel / tip_step)"),
        ("float exterior_share = 1;", "float measured_gap=0;\n    float exterior_share = 1;"),
        (gap,"            a.measured_gap=gap*full_indent_um;\n"+gap),
        (trace,"""                    if (trace && stroke_number==1)
                        record_clearance(0,trace->ms,surface+film_tip+qb,a.measured_gap,false);
"""+trace),
        (foot,"""        if (trace && stroke_number==1)
            record_clearance(1,trace->ms,oil.amount,hair.measured_gap,foot.breaking);
"""+foot),
        (anchor,"""        float reach_y = width_mode & 2 ? a.radius : sheet_y;
        if (width_mode & 1) sheet_y=a.radius;
"""+anchor),
    ]
    denominators=("* paint_unit_um / (pi * sheet_x * sheet_y);",
                  "* paint_unit_um /\n                                          (pi * sheet_x * sheet_y);")
    for old in denominators:
        subs.append((old,old.replace("sheet_y","reach_y")))
    api="""
extern "C" void lift_settings(int mode,float tip,double pose) {
    width_mode=mode; tip_step=tip; pose_step=pose;
    for (auto &r:normal_trace) for (auto &b:r) for (double &v:b) v=0;
}
extern "C" void lift_normal(double *out) {
    for (const auto &r:normal_trace) for (const auto &b:r) for (double v:b) *out++=v;
}
"""
    return kernel(api+Path(__file__).with_name("lift_patch_control.cpp").read_text(),subs)


class Release:
    def __init__(self,height):
        self.mass=np.zeros((2,5,height))
        self.per_hair=np.zeros((2,5,28))
        self.last={}
        self.time_moment=np.zeros(2)

    def observe(self,events):
        for slot,kind in enumerate(ROUTES):
            e=events[(events["kind"]==kind)&(events["volume"]>0)&(events["ms"]>=395)]
            if not len(e): continue
            self.time_moment[slot]+=np.sum(e["volume"]*e["ms"])
            b=np.searchsorted(EDGES[1:],e["ms"],side="right")
            np.add.at(self.mass[slot],(b,e["y"]),e["volume"])
            np.add.at(self.per_hair[slot],(b,e["first_hair"]),e["volume"])
            last=e["ms"].max()
            # Trace packets can split one pose over several callbacks.
            if slot not in self.last or last>self.last[slot][0]:
                self.last[slot]=(last,np.zeros(self.mass.shape[-1]),set())
            if last==self.last[slot][0]:
                tail=e[e["ms"]==last]
                _,mass,hairs=self.last[slot]
                np.add.at(mass,tail["y"],tail["volume"])
                hairs.update(map(int,np.unique(tail["first_hair"])))

    @staticmethod
    def summarize(hist):
        total=hist.sum()
        if not total: return dict(volume=0,width_mm=None)
        # Include both boundary pixels in the central-90%-mass span.
        lo,hi=np.searchsorted(hist.cumsum(),total*np.array([.05,.95]))
        return dict(volume=float(total),width_mm=float(hi-lo+1)*.05)

    def results(self,lib):
        raw=(ct.c_double*40)()
        lib.lift_normal(raw)
        normal=np.reshape(raw,(2,5,4))
        results={}
        for s,name in enumerate(ROUTES.values()):
            bands=[]
            for h,hairs,row in zip(self.mass[s],self.per_hair[s],normal[s]):
                v,gap,air,broken=row
                np.testing.assert_allclose(v,h.sum(),rtol=2e-6,atol=2e-5)
                bands.append(dict(**self.summarize(h),contributors=int((hairs>0).sum()),
                                  weighted_center_gap_um=gap/v if v else None,
                                  positive_gap_volume=air,breaking_volume=broken))
            last=self.last.get(s)
            results[name]=dict(intervals=bands,last=None if last is None else
                  dict(ms=last[0],**self.summarize(last[1]),contributors=len(last[2])))
        return results


def coupons(lib):
    archive=json.loads((OUT.parent/"pair-bridges/coupons.json").read_text())["rows"]
    starter=json.loads((ROOT/"studies/artist-oil.json").read_text())
    rows=[]
    plate=Image.new("RGB",(4*264,4*192),"white")
    draw=ImageDraw.Draw(plate)
    for j,support in enumerate(("smooth","prepared")):
        doc=geometry(starter,support,large=True)
        for mode,label in enumerate(MODES):
            for i,(load,refined) in enumerate(((.2,False),(.86,False),(.2,True))):
                trace=Release(doc["canvas"]["height"])
                r,img=measure(lib,doc,load,mode,refined=refined,transfer_observer=trace.observe)
                release=trace.results(lib)
                if mode==0:
                    old=next(q for q in archive if q["mode"]=="starter" and q["support"]==support and
                             q["load"]==load and q["refined"]==refined)
                    assert r["image_sha256"]==old["image_sha256"] and r["prints"]==old["prints"]
                rows.append(dict(support=support,load=load,mode=label,refined=refined,release=release,**r))
                if not refined:
                    x,y=4+264*mode,3+192*(2*j+i)
                    draw.text((x,y),f"{support} / {load:.0%} / {label}",fill="black")
                    plate.paste(img,(x,y+16))
                    plate.paste(img.crop((162,42,252,69)).resize((180,54),Image.Resampling.NEAREST),(x,y+131))
    OUT.mkdir(parents=True,exist_ok=True)
    plate.save(OUT/"Pulls.png")
    save(OUT/"release.json",dict(kernel=NATIVE_ID,interval_edges_ms=EDGES,rows=rows))


def isolated(lib):
    rows=[]
    lib.lift_patch.argtypes=[ct.c_int,ct.c_int,ct.c_int,*([ct.c_float]*4),ct.POINTER(ct.c_double)]
    for mode in (0,3):
        lib.lift_settings(mode,.78,.72)
        for grid in (1,2,4,8):
            for segment in (0.,.78,.195):
                for angle in (0.,.47,3.14159265):
                    for phase in (0.,.37):
                        amounts=[]
                        for hairs in (1,2):
                            raw=(ct.c_double*5)()
                            lib.lift_patch(grid,hairs,1 if segment==0 else 2,phase,angle,segment,.8,raw)
                            laid,donor,held,expected,rms=raw
                            np.testing.assert_allclose([laid+held,donor],[hairs,laid],atol=9e-7)
                            np.testing.assert_allclose(laid,expected,rtol=.002)
                            across=.25 if mode else .25+.8*(2.05+2.75*.25)
                            # Quantizing the deposited coordinates to cell centers
                            # shifts their transverse projection by at most half a diagonal.
                            assert abs(rms-across/np.sqrt(8)) <= np.sqrt(.5)/grid+.0005
                            amounts.append(laid/hairs)
                            rows.append(dict(mode=MODES[mode],grid=grid,hairs=hairs,segment=segment,
                                    phase=phase,angle=angle,laid=laid,expected=expected,
                                    rms_across=rms,expected_rms=across/np.sqrt(8)))
                        np.testing.assert_allclose(*amounts,rtol=1e-6)
    save(OUT/"patches.json",dict(kernel=NATIVE_ID,rows=rows))


def travel_forks(lib):
    from prepared_ground import GESTURE
    starter=json.loads((ROOT/"studies/artist-oil.json").read_text())
    plate=Image.new("RGB",(3*264,2*147),"white")
    draw=ImageDraw.Draw(plate)
    rows=[]
    for j,support in enumerate(("smooth","prepared")):
        doc=geometry(starter,support,large=True)
        for i,fraction in enumerate((0,.5,1)):
            points=[point.copy() for point in GESTURE["points"]]
            for point in points:
                if point[0]>395: point[1]=190+fraction*(point[1]-190)
            trace=Release(doc["canvas"]["height"])
            r,img=measure(lib,doc,.2,0,stroke=dict(GESTURE,points=points),transfer_observer=trace.observe)
            release=trace.results(lib)
            x,y=i*264+4,j*147+3
            draw.text((x,y),f"{support} / travel during lift {fraction*2.7:g} mm",fill="black")
            plate.paste(img,(x,y+20))
            rows.append(dict(support=support,travel_mm=fraction*2.7,points=points,release=release,
                             held_at_lift=r["at_lift"],clean_prints=r["prints"],ledger_error=r["ledger_error"],
                             donor_error=r["donor_error"],readout=r["release_timing"],image_sha256=r["image_sha256"]))
            # The published readout covers the full stroke. These gestures first
            # peel after the pressure ramp begins. Compare with independent pixel events.
            for slot,(name,key) in enumerate((("moving film","peeling_sheet"),("pinned foot","pinned_foot"))):
                measured=r["release_timing"][key]
                bands=release[name]["intervals"]
                volume=sum(v["volume"] for v in bands)
                np.testing.assert_allclose([volume,sum(v["positive_gap_volume"] for v in bands)],
                        [measured["volume"],measured["volume_above_surface"]],atol=3e-6,rtol=1e-6)
                if volume:
                    np.testing.assert_allclose(trace.time_moment[slot]/volume,measured["mean_ms"],atol=.0002)
                    assert release[name]["last"]["ms"]==measured["last_ms"]
                    gap=sum(v["volume"]*(v["weighted_center_gap_um"] or 0.) for v in bands)/volume
                    np.testing.assert_allclose(gap,measured["mean_center_clearance_um"],atol=.0002)
                if key=="pinned_foot":
                    np.testing.assert_allclose(sum(v["breaking_volume"] for v in bands),
                                               measured["volume_at_break"],atol=3e-6)
    plate.save(OUT/"Lift-travel.png")
    save(OUT/"travel.json",dict(kernel=NATIVE_ID,rows=rows))


def verify_readout():
    starter=json.loads((ROOT/"studies/artist-oil.json").read_text())
    rows=json.loads((OUT/"travel.json").read_text())["rows"]
    full=next(r for r in rows if r["support"]=="prepared" and r["travel_mm"]==2.7)
    starter["actions"]=[dict(starter["actions"][3],tracer=1,amount=.2),
                        dict(op="stroke",brush="flat",points=full["points"])]
    with tempfile.TemporaryDirectory() as folder:
        p=Path(folder)
        save(p/"stroke.json",starter)
        seen=cli("render",p/"stroke.json",p/"frame.png")[0]["last_stroke"]["release_timing"]
        assert seen==full["readout"]
        journal,branch=p/"root.sqlite",p/"fork.sqlite"
        cli("serve",journal,"--study",p/"stroke.json",requests=[dict(op="quit")])
        cli("fork",journal,2,branch)
        air=dict(op="stroke",brush="flat",id="air",if_revision=2,
                 points=[[0,15,15,0,0],[100,30,15,0,0]])
        replies=cli("serve",branch,requests=[air,dict(op="quit")])
        assert replies[0]["last_stroke"]["release_timing"]==seen
        empty=replies[1]["last_stroke"]["release_timing"]
        assert all(v["volume"]==0 and v["last_ms"] is None and v["mean_ms"] is None for v in empty.values())
        starter["canvas"].pop("ground_map")
        starter.pop("leveling")
        starter.pop("wet_rework")
        save(p/"unmapped.json",starter)
        unmapped=cli("render",p/"unmapped.json",p/"legacy.png")[0]["last_stroke"]["release_timing"]
        assert all(v["mean_center_clearance_um"] is None and v["volume_above_surface"] is None for v in unmapped.values())
        save(OUT/"public.json",dict(render=seen,fork_matches=True,empty=empty,unmapped=unmapped))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive",type=Path)
    args=parser.parse_args()
    with trial_kernel() as lib:
        lib.lift_settings.argtypes=[ct.c_int,ct.c_float,ct.c_double]
        lib.lift_normal.argtypes=[ct.POINTER(ct.c_double)]
        isolated(lib)
        coupons(lib)
        travel_forks(lib)
    verify_readout()
    if args.archive:
        from lift_supply_oils import main as oils
        oils(args.archive,factory=trial_kernel,modes=MODES,out=OUT)


if __name__=="__main__":
    main()
