"""Compare a photographed orange-over-green oil mark with two possible crossing directions."""
import argparse
import hashlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from pickup_on_lift import OUT, pickup_kernel
from wet_tile import Engine, NATIVE_ID, baseline, save
from support_handoff import check_ledger, surface
from lift_gesture_replay import receiver_actions
from live_squeeze import EVENT

SOURCE = "https://impasto-robopainting.github.io/media/figures/overlaid_strokes.png"
DIGEST = "bc46cca281b656d2a5e2ed98b5c9defb7556a69dbfdb4aaf2a2aac7cb22309ec"
BOX = (7,345,267,602)
PATCHES = dict(ground=(83,170,35,18), green=(156,166,30,16),
               orange=(85,118,28,18), crossing=(152,124,28,18))


def patch(field, name, dx=0, dy=0):
    x,y,w,h=PATCHES[name]
    return field[y+dy:y+dy+h,x+dx:x+dx+w]


def mean_rgb(image,dx=0,dy=0):
    return {k:patch(image,k,dx,dy).mean(axis=(0,1)).tolist() for k in PATCHES}


def rgb(brush):
    return np.frombuffer(brush.pixels()[2],np.uint8).reshape(brush.height,brush.width,3)


def code(color):
    return "#%02x%02x%02x"%tuple(np.rint(color).astype(int))


def pull(start,end):
    # Use the same pressure schedule going either way. Positions and brush
    # width approximate the published panel in image coordinates.
    return dict(op="stroke",brush="flat",points=[
        [t,start[0]+u*(end[0]-start[0]),start[1]+u*(end[1]-start[1]),p,90]
        for t,u,p in ((0,0,.2),(50,.08,.72),(250,.92,.72),(305,1,0))])


def main(source):
    assert hashlib.sha256(source.read_bytes()).hexdigest()==DIGEST
    full=Image.open(source).convert("RGB")
    assert full.size==(3256,904)
    observed=np.array(full.crop(BOX))
    # The adjacent published change mask provides an independent check on
    # patch placement. Allow several figure pixels of registration error.
    for offset in (266,268,270):
        x,y,u,v=BOX
        stencil=np.asarray(full.crop((x+offset,y,u+offset,v)))[:,:,0]>128
        for name in PATCHES:
            np.testing.assert_array_equal(patch(stencil,name),name in ("orange","crossing"))
    physical=mean_rgb(observed)
    orange=np.array(physical["orange"])
    shifts=[]
    for dx in (-4,0,4):
        for dy in (-4,0,4):
            sites=mean_rgb(observed,dx,dy)
            shifts.append((np.array(sites["crossing"])-sites["orange"]).tolist())
    # Across the fixed film of an unchanging pigment, the modeled response in
    # each channel is monotone in backing brightness at every positive depth.
    # Test the sign using the physical patch means rather than inferring mass.
    assert np.all(np.array(physical["green"])<physical["ground"])
    rows=[]
    samples = [("Photographed oil", physical)]
    doc=baseline()
    doc.pop("leveling")
    doc["brushes"]["flat"]=46
    doc["canvas"]["paper"]=code(physical["ground"])
    green=dict(doc["actions"][0], color=code(physical["green"]), amount=.86)
    red=dict(doc["actions"][3],color=code(orange),amount=.86)
    with pickup_kernel() as select:
        for mode,width,mask in (("starter",0,0),("separated pickup",1,3)):
            for order in ("toward green","away from green"):
                for state in ("bare","fresh","set"):
                    with Engine(doc) as brush:
                        select(0,0,0)
                        if state!="bare":
                            brush.apply(green)
                            for start,end in (((136,142),(244,149)),((136,169),(254,176))):
                                brush.apply(pull(start,end))
                            brush.apply(doc["actions"][2])
                            if state=="set":
                                brush.apply(dict(op="wait",seconds=13*doc["open_seconds"]))
                        brush.apply(red)
                        before=rgb(brush)
                        select(width,0,mask)
                        ends=((62,126),(211,140))
                        brush.apply(pull(*(ends if order=="toward green" else ends[::-1])))
                        after=rgb(brush)
                        stock=brush.stats()
                        held,err=check_ledger(brush) if state!="bare" else (0,abs(stock["balance_error"]))
                        depth=surface(brush,"amount")
                        donor=surface(brush,"tracer")
                        k=patch(after,"crossing").mean(axis=(0,1))-patch(after,"orange").mean(axis=(0,1))
                        photos=mean_rgb(after)
                        prints=[]
                        for landing in receiver_actions(doc):
                            bed=surface(brush,"amount")
                            def clean(chunk):
                                e=np.frombuffer(chunk,dtype=EVENT)
                                assert not bed[e["y"],e["x"]].any()
                            brush.apply(landing,transfer_sink=clean)
                            tag=brush.stats().get("tracer")
                            prints.append(tag["last_deposited"]-tag["last_picked_up"] if tag else 0)
                        if state=="fresh":
                            assert min(prints)>0
                        else:
                            assert held==0 and prints==[0,0]
                        if state!="bare":
                            left,last=check_ledger(brush)
                            err=max(err,last)
                            np.testing.assert_allclose(sum(prints)+left,held,atol=.0002)
                        if mode=="starter" and order=="toward green":
                            samples.append((state+" / simulated",photos))
                        rows.append(dict(mode=mode,direction=order,state=state,
                                         donor_held=held,prints=prints,brush_stock=stock["brushes"]["flat"]["load"],
                                         before_rgb=mean_rgb(before),after_rgb=photos,crossing_minus_orange=k.tolist(),
                                         incoming_depth_um={s:float(patch(depth-donor,s).mean()*40) for s in ("orange","crossing")},
                                         max_balance_error=err))
    plate=Image.new("RGB",(510,36+len(samples)*47),"#faf7ef")
    draw=ImageDraw.Draw(plate)
    draw.text((132,8),"Orange passage",fill="black")
    draw.text((246,8),"Crossing",fill="black")
    draw.text((351,8),"Change in RGB",fill="black")
    for j,(label,values) in enumerate(samples):
        y=30+47*j
        draw.text((8,y+12),label,fill="black")
        for x,site in ((132,"orange"),(246,"crossing")):
            draw.rectangle((x,y,x+90,y+34),fill=code(values[site]))
        delta=np.array(values["crossing"])-values["orange"]
        draw.text((351,y+12),", ".join(f"{v:+.1f}" for v in delta),fill="black")
    OUT.mkdir(parents=True,exist_ok=True)
    plate.save(OUT/"Overlaid-color.png")
    save(OUT/"robot-oil.json",dict(kernel=NATIVE_ID,source=SOURCE,sha256=DIGEST,figure_crop_xyxy=BOX,
         patches_xywh=PATCHES,photo_rgb=physical,crossing_minus_orange=(np.array(physical["crossing"])-orange).tolist(),
         translated_patch_shifts=shifts,engine_brush_width_px=46,rows=rows))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("figure",type=Path)
    main(p.parse_args().figure)
