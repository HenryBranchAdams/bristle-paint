"""Replace the first-contact slide with exchange over the newly wetted rounded tip."""
import ctypes as ct
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from normal_split import PTR, trial_kernel
from press_impression import OUT, ROOT, geometry, run, save


def build():
    substitutions=[
        ("static bool split_on", "static int arrival_mode=0;\nstatic bool split_on"),
        ("float unloading = history.unload", "bool previously_pressed=history.down;\n        float unloading = history.unload"),
        ("std::vector<LeavingTip> leaving;", "std::vector<LeavingTip> leaving,arriving;"),
        ("                if (receding_on && p.ms>0", """                if (arrival_mode==2 && pressure>0 && (!previously_pressed || a.nominal_approach>=last_approach)) {
                    // recede() computes high area minus low area. On approach
                    // the high footprint is the new one, with both evaluated
                    // at the new center to isolate normal motion from sliding.
                    arriving.push_back({&a,px,py,a.nominal_approach,0,1,
                                        previously_pressed ? last_approach : -1e6f});
                }
                if (receding_on && p.ms>0"""),
        ("entering ? .62f * std::sqrt(transfer_force)", "entering ? (arrival_mode ? 0.f : .62f * std::sqrt(transfer_force))"),
        ("        if (squeeze_depth>0) squeeze(solids,t,distance,b.width);",
         """        if (!arriving.empty()) recede(b,arriving,t,distance);
        if (squeeze_depth>0) squeeze(solids,t,distance,b.width);""")]
    return trial_kernel(Path(__file__).with_name("advancing_control.cpp").read_text(),substitutions)


def controls(lib):
    lib.arrival_coupon.argtypes=[ct.c_int,ct.c_int,ct.c_int,ct.c_bool,ct.c_int,ct.c_double,PTR]
    rows=[]
    for grid in (2,4,8,16):
        for n in (1,2):
            for bed in (0,1,2):
                for steps in (1,4,16):
                    def coupon(reverse):
                        out=(ct.c_double*7)()
                        lib.arrival_coupon(grid,steps,n,reverse,bed,.31,out)
                        return np.array(out)
                    a=coupon(False)
                    np.testing.assert_allclose(a,coupon(True),atol=1e-6)
                    area,dep,take,hold_change,mass,tag,print_tag=a
                    assert max(abs(mass),abs(tag),abs(hold_change))<2e-5
                    if bed==1: assert take>0 and print_tag>0
                    else: assert take==0 and print_tag==0 and dep>0
                    # Saturated sum of one or two coincident parabolic faces.
                    target=np.pi*(1-1/(2*n))
                    if grid==16: assert abs(area-target)<.003
                    if steps==1 and bed!=1:
                        np.testing.assert_allclose(dep,.5*n*2/21,atol=2e-5)
                    rows.append(dict(grid=grid,hairs=n,bed=bed,steps=steps,area=area,
                             target=target,deposit=dep,pickup=take,hold_change=hold_change,
                             mass_error=mass,tag_error=tag,next_print_tag=print_tag))
    save(OUT/"arrival-controls.json",dict(beds=["bare","fresh blue","set blue"],rows=rows))


def main():
    starter=json.loads((ROOT/"studies/artist-oil.json").read_text())
    rows=[]
    plate=Image.new("RGB",(4*204,3*184),"#f8f6f0")
    draw=ImageDraw.Draw(plate)
    with build() as lib:
        lib.arrival_settings.argtypes=[ct.c_int,ct.c_int]
        controls(lib)
        for support in ("smooth","prepared"):
            d=geometry(starter,support,True)
            d["brushes"]["flat"]=50
            assert d["canvas"]["ground_map"]["mm_per_unit"]==.2
            for charge in (.2,.86):
                for donor in (False,True):
                    for mode in (0,1,2):
                        for refine in (1,4):
                            for release in ("vertical","moving"):
                                lib.arrival_settings(0,1)
                                r,img=run(d,charge,"pinned",release,330,donor,
                                      at_charge=lambda: lib.arrival_settings(mode,refine),
                                      before_receivers=lambda: lib.arrival_settings(0,1))
                                rows.append(dict(support=support,mode=mode,refine=refine,**r))
                                if support=="prepared" and charge==.86 and not donor and refine==1:
                                    for j,key in ([(0,"pressed"),(1,"held"),(2,"lifted")] if release=="vertical" else [(3,"lifted")]):
                                        x,y=4+204*j,3+184*mode
                                        draw.text((x,y),["Original","No entry slide","Growing wet face"][mode]+" / "+
                                                  ["press","hold","lift","flick"][j],fill="black")
                                        plate.paste(img[key],(x,y+18))
    save(OUT/"arrival.json",dict(modes=["starter","omit entry slide","growing wet face"],rows=rows))
    plate.save(OUT/"Arrival.png")


if __name__=="__main__":
    main()
