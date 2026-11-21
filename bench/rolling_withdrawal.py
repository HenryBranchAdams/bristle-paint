"""Match late paint volume under partial releases with or without rolling the flat."""
from copy import deepcopy
from pathlib import Path
import argparse
from contextlib import nullcontext
import json

import numpy as np
from PIL import Image, ImageDraw

from coat_pulses import FINE
from contact_delivery import extend_body, gesture, start
from flick_loading import stocks
from medium_wipe_turn import phases, pull
from oil_sheet_reference import color_chroma, interval, PHASES, sample_phase, strip
from relief_displacement import kernel
from second_pull import study
from thick_track_sources import observe
from track_takeover import travel
from wet_tile import Engine, NATIVE_ID, ROOT, save

OUT = ROOT / "outputs/paint-physics/evidence/rolling-withdrawal"
AMOUNT=.36
PEAK=.58
NOTCHES=((.21,.165,1.),(.52,.205,-1.),(.79,.145,1.))
ARMS=("turn","partial withdrawal","rolling withdrawal")


def control(path, width, variant, bias):
    base=np.asarray(travel(path,PEAK,"alternating angle",1)["points"])
    if variant=="turn":
        return dict(path,points=base.tolist())
    x0,x1=base[0,1],base[-1,1]
    late_start,late_end=interval((x0,x1),PHASES["late"])
    x_stop=base[-2,1]
    pits=[(late_start+f*(late_end-late_start),w*width,s) for f,w,s in NOTCHES]
    local=[*np.linspace(late_start-16.,late_end+12.,54),
           *(x for center,half,_ in pits for x in np.linspace(center-half,center+half,13))]
    x=np.unique(np.r_[base[:,1],local])
    x=x[(x>=x0)&(x<=x1)]
    t,y,pressure,angle,lean=[np.interp(x,base[:,1],base[:,i]) for i in (0,2,3,4,5)]
    admit=np.minimum(np.clip((x-(late_start-16.))/16.,0,1),
                     np.clip(((late_end+12.)-x)/12.,0,1))
    pressure+=bias*admit
    for center,half,side in pits:
        hit=np.clip(1.-abs((x-center)/half),0.,1.)
        pit=.5-.5*np.cos(np.pi*hit)
        pressure=pressure*(1.-pit)+np.minimum(pressure,.12)*pit
        if variant=="rolling withdrawal":
            lean+=side*.55*pit
    return dict(path,points=np.stack((t,x,y,np.clip(pressure,0,1),angle,lean),axis=1).tolist())


def setup(support, fast):
    doc,_=study(.86,support)
    if fast:
        doc.pop("leveling")
    load=doc["actions"][0]
    follow=[gesture(p,PEAK) for p in deepcopy(doc["actions"][2:4])]
    extend_body(doc)
    path=doc["actions"][1]
    width=doc["brushes"]["flat"]
    span=[round(path["points"][i][1]) for i in (0,-1)]
    rect=(0,0,span[1]+26,100)
    with Engine(doc) as brush:
        brush.apply(dict(load,amount=AMOUNT))
        charge=stocks(brush).sum()
    with Engine(doc) as brush:
        brush.apply(load)
        _,_,loaded=pull(brush,gesture(path,PEAK),rect)
    band,_=strip(color_chroma(loaded,2),span,(50,50),width)
    scale=float(np.quantile(sample_phase(band,span,"body")[0],.95))
    return doc,load,follow,path,width,span,rect,charge,scale


def candidate(context,variant,bias,complete=False):
    doc,load,follow,path,width,span,rect,charge,scale=context
    action=control(path,width,variant,bias)
    with Engine(doc) as brush:
        start(brush,load,"Wipe left",charge)
        if not complete:
            brush.apply(action)
            g=brush.config["canvas"]["ground_map"]
            left,right=interval(span,PHASES["late"])
            depth=np.asarray(brush.surface("amount",(left,0,right-left,100)))
            return float(depth.mean()*g["paint_unit_um"])
        traced, rgb = observe(brush, action, rect, width)
        depth = np.asarray(brush.surface("amount", rect)).reshape(rect[3], rect[2])
        depth *= brush.config["canvas"]["ground_map"]["paint_unit_um"]
        first = dict(deposit=traced["gross"], balance=traced["balance"], rgb_sha256=traced["rgb_sha256"],
                     pressure_moved=traced["pressure_moved"], late_support_range=traced["supported_count_range"],
                     mean_supported=traced["mean_supported"], late_transfer=traced["late_transfer_volume"],
                     regions=phases(rgb, depth, span, width, scale))
        receivers=[]
        for j,mark in enumerate(follow,1):
            observed,_,_=pull(brush,mark,(0,j*100,300,100))
            receivers.append(observed)
    return dict(arm=variant,bias=bias,command=action["points"],first=first,receivers=receivers),rgb


def match(context,variant,level):
    low,high=-.33,.23
    endpoints=[(p,candidate(context,variant,p)) for p in (low,high)]
    attempts=endpoints.copy()
    if endpoints[0][1]<=level<=endpoints[1][1]:
        for _ in range(10):
            pressure=.5*(low+high)
            dose=candidate(context,variant,pressure)
            attempts.append((pressure,dose))
            if abs(dose/level-1)<.004:
                break
            if dose<level: low=pressure
            else: high=pressure
    return min(attempts,key=lambda item:abs(item[1]-level))[0],attempts


def draw(images,output):
    image=Image.new("RGB",(images[0].shape[1],91*len(images)),"#faf8f4")
    label=ImageDraw.Draw(image)
    for i,(arm,rgb) in enumerate(zip(ARMS,images,strict=True)):
        y=i*91
        label.text((4,y+2),arm,fill="black")
        image.paste(Image.fromarray(rgb[15:83]),(0,y+17))
    image.save(output)


def main(args):
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    if args.export:
        receipt = json.loads((output / "comparison.json").read_text())
        pose = next(row["command"] for row in receipt["rows"]
                    if (row["support"], row["arm"]) == ("prepared", "rolling withdrawal"))
        study_doc = json.loads((ROOT / "studies/medium-wiped-flat.json").read_text())
        first = next(action for action in study_doc["actions"] if action["op"] == "stroke")
        first["points"] = pose
        if args.fast:
            study_doc.pop("leveling")
        save(args.export, study_doc)
        return
    previous = None
    if args.fine or args.fast:
        previous = json.loads((output / "comparison.json").read_text())
        assert previous["kernel"] == NATIVE_ID
    rows = []
    with kernel("", FINE) if args.fine else nullcontext():
        for support in args.support:
            context = setup(support, args.fast)
            first, stock = candidate(context, "turn", 0, True)
            level = first["first"]["regions"]["late"]["whole"]["mean"]
            images = [stock]
            rows.append(dict(support=support, **first))
            for arm in ARMS[1:]:
                if previous is None:
                    bias, fit = match(context, arm, level)
                else:
                    baseline = next(r for r in previous["rows"] if (r["support"], r["arm"]) == (support, arm))
                    bias, fit = baseline["bias"], []
                row, rgb = candidate(context, arm, bias, True)
                actual = row["first"]["regions"]["late"]["whole"]["mean"]
                if previous is None:
                    assert abs(actual / level - 1) < .006, (support, arm, actual, level)
                rows.append(dict(support=support, fit=fit, **row))
                images.append(rgb)
                print(support, arm, bias, actual, "target", level, flush=True)
            if previous is None:
                draw(images, output / f"{support}.png")
    name = "fine.json" if args.fine else "fast.json" if args.fast else "comparison.json"
    save(output / name, dict(kernel=NATIVE_ID, retained=AMOUNT, notches=NOTCHES,
                             finer_motion=args.fine, resting_flow=not args.fast, rows=rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--support", nargs="+", choices=("prepared", "smooth"), default=("prepared", "smooth"))
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--export", type=Path, help="write the prepared rolling release and two following pulls as a study")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--fine", action="store_true", help="halve movement steps with the original biases")
    mode.add_argument("--fast", action="store_true", help="disable resting flow with the original biases")
    main(parser.parse_args())
