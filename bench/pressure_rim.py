"""Compare two displacement laws on identical wet coupons, through the next two prints."""
import argparse
from live_squeeze import OUT as PREVIOUS, add_print_gaps, run
from rework_trials import NATIVE_ID, gestures, save

OUT=PREVIOUS.parent/"pressure-rim"


def compare(scale):
    rows=[]
    OUT.mkdir(parents=True,exist_ok=True)
    for route in ("rays","pressure"):
        for case,depth,leveling,margins in (
            ("deep",.25,False,True),("deep",.25,False,False),("shallow",.25,False,True),
            ("set",.25,False,True),("wiped",.25,False,True),("air",.25,False,True),
            ("wait",.25,False,True)):
            row=run(scale,case,depth,leveling,margins,"pressure" if route=="pressure" else None,
                    OUT/route,print_gap=25)
            rows.append(dict(route=route,**row))
    for left,right in zip(rows[:7],rows[7:]):
        assert left["source_sha256"]==right["source_sha256"]
    if scale==2:
        timed=[]
        for route in ("rays","pressure"):
            for case in ("deep","wait"):
                row=run(scale,case,.25,True,True,"pressure" if route=="pressure" else None,
                        OUT/route,print_gap=25)
                timed.append(dict(route=route,**row))
        assert timed[0]["source_sha256"]==timed[1]["source_sha256"]==timed[2]["source_sha256"]==timed[3]["source_sha256"]
        assert timed[1]["residual"]==timed[3]["residual"] and timed[1]["final_image"]==timed[3]["final_image"]
        save(OUT/"leveling-2x.json",timed)
    save(OUT/f"crossing-{scale}x.json",dict(kernel=NATIVE_ID,rows=rows))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scale",type=int,choices=(1,2,4))
    p.add_argument("group",nargs="?",default="crossing",choices=("crossing","strokes","controls","rest"))
    args=p.parse_args()
    if args.group=="crossing":
        compare(args.scale)
    else:
        gestures(args.scale,args.group,destination=OUT,
                 rework={"full_contact_depth":.75,"squeeze_depth":.25,"squeeze_routing":"pressure"},
                 prepare_landings=lambda doc,scale:add_print_gaps(doc,scale,25))
