"""Isolate inward and outward exchange while preserving the hair capacities and equilibrium."""
import ctypes as ct
import json

import numpy as np
from PIL import Image, ImageDraw

from blue_lanes import clump_load
from feed_retention import OUT, STOCK, pull_series
from relief_displacement import kernel
from second_pull import study
from wet_tile import NATIVE_ID, save

# The source stock is chosen by exactly the same fractional fill difference as
# BrushFeed::exchange. Only the elapsed-time response changes in this experiment.
PARAMETERS = """
static double inward_seconds=.16, outward_seconds=.16;
static double signed_fraction(const Brush &b,const Hair &a,double dt,double ordinary) {
    double tau=double(a.tip_capacity)*a.belly.amount >= double(a.belly_capacity)*a.tip.amount
               ? outward_seconds : inward_seconds;
    return tau==b.feed.recharge_seconds ? ordinary : -std::expm1(-dt/tau);
}
"""
ABI = """
extern "C" void feed_times(double inward,double outward) {
    inward_seconds=inward; outward_seconds=outward;
}
"""
SWAPS = [
    ("struct Engine {", PARAMETERS+"\nstruct Engine {"),
    ("a.belly_capacity, a.tip_capacity, fraction);",
     "a.belly_capacity, a.tip_capacity, signed_fraction(b,a,now-b.feed_time,fraction));"),
    ("double relaxation = 0;", "double relaxation = 0, observed_elapsed = 0;"),
    ("if (b.feed.active()) relaxation = b.feed.relaxation(now - b.feed_time);",
     "observed_elapsed=now-b.feed_time; if (b.feed.active()) relaxation=b.feed.relaxation(observed_elapsed);"),
    ("a.belly_capacity, a.tip_capacity, relaxation);",
     "a.belly_capacity, a.tip_capacity, signed_fraction(b,a,observed_elapsed,relaxation));")
]


def main():
    reference=json.loads((OUT/"pulls.json").read_text())["rows"]
    rows=[]
    sheet=Image.new("RGB",(900,6*121),"#faf8f4")
    draw=ImageDraw.Draw(sheet)
    with kernel(ABI,SWAPS) as lib:
        lib.feed_times.argtypes=[ct.c_double,ct.c_double]
        lib.feed_times.restype=None
        for charge in (.20,.86):
            doc,paint=study(charge)
            for placement in ("uniform","alternating groups","opposite groups"):
                loads=None
                if placement!="uniform":
                    loads,_=clump_load(doc,placement)
                for inward,outward in ((STOCK,STOCK),(.64,.64),(.64,STOCK),(STOCK,.64),(2.56,STOCK)):
                    lib.feed_times(inward,outward)
                    r,images=pull_series(doc,paint,STOCK,STOCK,0,loads)
                    del r["first_seconds"],r["later_seconds"]
                    r.update(charge=charge,placement=placement,inward_s=inward,outward_s=outward)
                    prior=[v for v in rows if v["charge"]==charge]
                    if prior:
                        for v in prior:
                            np.testing.assert_allclose(v["states"][0]["entry_stores"],
                                                       r["states"][0]["entry_stores"],atol=5e-5,rtol=0)
                            if placement==v["placement"]:
                                assert r["start"]==v["start"]
                    if placement=="uniform" and inward==outward:
                        old=next(v for v in reference if v["charge"]==charge and v["rest_seconds"]==0
                                 and v["first_seconds"]==v["later_seconds"]==inward)
                        assert old["states"]==r["states"] and old["first_lift"]==r["first_lift"]
                    if charge==.2 and outward==STOCK and (placement=="uniform" or placement=="alternating groups"):
                        line=3*int(placement!="uniform")+[STOCK,.64,2.56].index(inward)
                        for col,i in enumerate((0,1,3)):
                            pos=(col*300,line*121)
                            draw.text(pos,f"{placement}, inward {inward:g} s, pull {i+1}",fill="black")
                            sheet.paste(images[i],(pos[0],pos[1]+16))
                    rows.append(r)
    save(OUT/"direction.json",dict(kernel=NATIVE_ID,rows=rows))
    sheet.save(OUT/"Directional-pulls.png")


if __name__=="__main__":
    main()
