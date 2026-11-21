"""Repeat a light pass after a small load or a larger load wiped to the same remaining volume."""
import json

import numpy as np
from PIL import Image, ImageDraw

from flick_loading import stocks
from second_pull import image_at
from support_handoff import check_ledger, surface
from feed_retention import OUT, prefix
from live_squeeze import EVENT
from wet_tile import Engine, NATIVE_ID, ROOT, save

TINT = "#ece1b5"
AREA = (0, 0, 292, 188)
WINDOW = np.s_[85:114, 82:151]


def after_load(doc, action):
    with Engine(doc) as brush:
        brush.apply(action)
        return stocks(brush).sum(dtype=float)


def trial(doc, prep, load, path):
    with Engine(doc) as brush:
        for a in prep:
            brush.apply(a)
        before = image_at(brush, AREA)
        base = surface(brush, "amount", AREA).copy()
        assert not np.any(surface(brush,"mobile",AREA))
        cleared = prefix(brush)
        for a in load:
            brush.apply(a)
        hair = stocks(brush).sum(axis=0)
        events=[]
        brush.apply(path,transfer_sink=lambda b:events.append(bytes(b)))
        transfers=np.frombuffer(b"".join(events),EVENT)
        direct=np.zeros((brush.height,brush.width),bool)
        hits=transfers[transfers["kind"]>0]
        direct[hits["y"],hits["x"]]=True
        rgb = image_at(brush, AREA)
        after = surface(brush,"amount",AREA)
        height = (after-base)*doc["canvas"]["ground_map"]["paint_unit_um"]
        unit = np.array([int(TINT[i:i+2],16) for i in (1,3,5)])-before.astype(float)
        change = rgb.astype(float)-before
        appearance = (change*unit).sum(axis=2)/np.maximum(1,np.square(unit).sum(axis=2))
        stats = brush.stats()
        tag = stats["tracer"]
        # A set base must stay in place. The fresh brush is entirely tagged.
        assert stats["last_stroke"]["picked_up"]==0 and height.min()>=-1e-4
        assert abs(tag["last_deposited"]-stats["last_stroke"]["deposited"])<.001
        _, error = check_ledger(brush)
        h=height[WINDOW]
        added=surface(brush,"tracer",AREA)[WINDOW]
        if not prep:
            np.testing.assert_array_equal(added>0,h>0)
        return dict(no_new_pigment=float((added==0).mean()),prepared_prefix=cleared,entry_stores=hair.tolist(),entry_volume=float(hair.sum()),
                    deposit=stats["last_stroke"]["deposited"],remaining=stats["brushes"]["flat"]["load"],
                    no_brush_deposit=float((~direct[WINDOW]).mean()),no_added_height=float(np.mean(h==0)),mean_added_um=float(h.mean()),
                    above_1um=float((h>1).mean()),above_10um=float((h>10).mean()),
                    low_visible_change=float((appearance[WINDOW]<.10).mean()),balance=error),Image.fromarray(rgb)


def main():
    doc=json.loads((ROOT/"studies/artist-flat.json").read_text())
    base, _, wipe, color, cross = doc["actions"][:5]
    bed=dict(base,tracer=0,color="#5a3934",amount=.86)
    under=dict(op="stroke",brush="flat",points=[[0,30,99,.24,90],[70,60,99,.75,90],
                        [390,185,99,.75,90],[520,235,99,0,90]])
    path=dict(cross,points=[[0,32,99,.055,90],[65,58,99,.20,90],[370,185,99,.20,90],[500,236,96,0,78]])
    small=dict(color,amount=.2,color=TINT,tracer=1)
    large=dict(small,amount=.86)
    fraction=1-after_load(doc,small)/after_load(doc,large)
    wipe_back=dict(wipe,fraction=fraction)
    rows=[]
    OUT.mkdir(parents=True,exist_ok=True)
    plate=Image.new("RGB",(600,2*225),"#faf8f4")
    draw=ImageDraw.Draw(plate)
    setups={"bare":[], "set":[bed,under,wipe,dict(op="wait",seconds=13*doc["open_seconds"])]}
    for j,(condition,prep) in enumerate(setups.items()):
        for i,(label,actions) in enumerate((("direct",[small]),("wiped",[large,wipe_back]))):
            result,rgb=trial(doc,prep,actions,path)
            left,top=i*300,j*225
            draw.text((left+4,top+3),f"{condition} / {label}",fill="black")
            plate.paste(rgb,(left+4,top+19))
            rows.append(dict(bed=condition,load=label,**result))
            if label=="wiped":
                assert abs(result["entry_volume"]-rows[-2]["entry_volume"])<.0002
                assert result["prepared_prefix"]==rows[-2]["prepared_prefix"]
                if condition=="set":
                    save(OUT/"wiped-on-set.json",dict(doc,actions=[*prep,*actions,path]))
    pressure_rows=[]
    for condition,prep in setups.items():
        for peak in (.05,.1,.2,.4):
            action=dict(path,points=[[t,x,y,p*peak/.2,rot] for t,x,y,p,rot in path["points"]])
            result,_=trial(doc,prep,[large,wipe_back],action)
            if peak==.2:
                old=next(r for r in rows if r["bed"]==condition and r["load"]=="wiped")
                assert result["deposit"]==old["deposit"]
            pressure_rows.append(dict(bed=condition,peak=peak,**result))
    save(OUT/"light-pressure.json",dict(kernel=NATIVE_ID,rows=pressure_rows))
    plate.save(OUT/"Wiped-pass.png")
    save(OUT/"wiped-pass.json",dict(kernel=NATIVE_ID,window_xywh=[82,85,69,29],
        wipe_fraction=fraction,rows=rows))


if __name__=="__main__":
    main()
