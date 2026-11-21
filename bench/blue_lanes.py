"""Measure optical breakup and material gaps through four pulls of one blue charge."""
import argparse
import json

import numpy as np
from PIL import Image,ImageDraw

from depletion_tracks import LANE,document
from flick_loading import stocks
from prepared_ground import geometry
from wet_tile import Engine,NATIVE_ID,ROOT,save
from wetting_front import OUT


def chroma(rgb):
    r,g,b=np.moveaxis(np.asarray(rgb,float),-1,0)
    return (2*b-r-g)/np.maximum(1,r+g+b)


def clump_load(doc,mode):
    load=doc["actions"][0]
    with Engine(doc) as brush:
        brush.apply(load)
        original=stocks(brush)
        lateral=np.array(brush.tip_profile("flat"))[:,0]
    with Engine(doc) as brush:
        brush.apply(dict(load,amount=1,coat_fraction=0))
        cap=stocks(brush)
        brush.apply(dict(load,amount=1,coat_fraction=1))
        cap[:,2]=stocks(brush)[:,2]
    # Alternating groups of three hairs. Keep each store total fixed. A
    # nearly full store leaves its excess on the complementary hairs.
    selected=(np.arange(len(lateral))//3)%2==0
    if mode=="opposite groups":
        selected=~selected
    plan=original.copy()
    for i in range(3):
        room=np.maximum(0.,cap[selected,i]-original[selected,i])
        offered=original[~selected,i].sum()
        moved=min(offered,room.sum())
        if moved>0:
            plan[selected,i]+=moved*room/room.sum()
            plan[~selected,i]*=1-moved/offered
    limits=np.r_[0,(lateral[:-1]+lateral[1:])/2,1]
    loads=[]
    for j,(tip,belly,skin,_) in enumerate(plan):
        total=tip+belly
        capacity=cap[j,:2].sum()
        band=limits[j:j+2].tolist()
        if total:
            loads.append(dict(load,range=band,amount=total/capacity,tip_fraction=tip/total,coat_fraction=0))
        if skin:
            loads.append(dict(load,mode="topup",range=band,amount=skin/capacity,tip_fraction=1,coat_fraction=1))
    return loads,plan


def lane_study(starter,support,model,charge,paint):
    doc=document("leveling",geometry(starter,support,True))
    if model!="recommended":
        doc["wet_rework"]["swept_pressure_um"]=25
    if model=="receiving film":
        doc["wet_rework"]["min_conducting_film_um"]=.1
    brush_width=doc["brushes"]["flat"]
    travel=4*brush_width
    color="#"+"".join(f"{int(v):02x}" for v in paint)
    doc["actions"][0].update(color=color,amount=charge)
    for a in doc["actions"][1:]:
        for p in a["points"]:
            p[0]*=travel/542
            p[1]=28+(p[1]-28)*travel/542
    return doc


def sequence(starter,support,model,charge,paint,placement="uniform"):
    doc=lane_study(starter,support,model,charge,paint)
    travel=4*doc["brushes"]["flat"]
    left=int(np.ceil(28+.2*travel));right=int(np.ceil(28+.75*travel))
    ys=slice(40,61);xs=slice(left,right)
    rows=[]; images=[]
    if placement=="uniform":
        loads=[doc["actions"][0]]
    else:
        loads,plan=clump_load(doc,placement)
    with Engine(doc) as brush:
        for action in loads:
            brush.apply(action)
        inventory=stocks(brush)
        if placement!="uniform":
            np.testing.assert_allclose(inventory,plan,atol=2e-5)
        initial=brush.stats()["supplied"]
        for i,a in enumerate(doc["actions"][1:]):
            rect=(0,i*LANE,300,LANE)
            def rgb():
                return np.frombuffer(brush.pixels(rect)[2],np.uint8).reshape(LANE,300,3)
            back=chroma(rgb()[ys,xs])
            assert not np.any(brush.surface("amount",rect))
            brush.apply(a)
            im=rgb()
            score=(chroma(im[ys,xs])-back)/(chroma(paint)-back)
            bare=np.asarray(brush.surface("amount",rect)).reshape(LANE,300)[ys,xs]==0
            s=brush.stats();inv=brush.brush_inventory("flat")["stores"]
            assert max(abs(s["balance_error"]),abs(initial-s["brushes"]["flat"]["load"]-brush.lib.bp_canvas_donor(brush.handle)))<.003
            rows.append(dict(support=support,model=model,charge=charge,placement=placement,pull=i+1,
                initial_stores=inventory.sum(axis=0).tolist(),
                exact_gaps=float(bare.mean()),ground_like=float((score<.25).mean()),blue_rich=float((score>.75).mean()),
                quarter_ground_like=[float(np.mean(z<.25)) for z in np.array_split(score,4,axis=1)],
                net_on_canvas=s["on_paper"],remaining=s["brushes"]["flat"]["load"],balance_error=s["balance_error"],
                stores={k:v["native_volume"] for k,v in inv.items()}))
            images.append(Image.fromarray(im))
    return rows,images


def main(groups=False):
    starter=json.loads((ROOT/"studies/artist-flat.json").read_text())
    paint=json.loads((OUT/"photographed-ground.json").read_text())["rows"][0]["blue_ref_rgb"]
    plate=Image.new("RGB",(4*300,(3 if groups else 4)*118),"#faf8f4")
    draw=ImageDraw.Draw(plate)
    rows=[]
    if groups:
        for j,placement in enumerate(("uniform","alternating groups","opposite groups")):
            group,images=sequence(starter,"prepared","recommended",.2,paint,placement)
            rows.extend(group)
            np.testing.assert_allclose(group[0]["initial_stores"],rows[0]["initial_stores"],atol=4e-5)
            for i,im in enumerate(images):
                draw.text((i*300+3,j*118),f"{placement}, pull {i+1}",fill="black")
                plate.paste(im,(i*300,j*118+15))
        save(OUT/"grouped-load.json",dict(kernel=NATIVE_ID,rows=rows))
        plate.save(OUT/"Grouped-load.png")
        return
    for support in ("smooth","prepared"):
        for model in ("recommended","swept","receiving film"):
            for charge in (.2,.86):
                group,images=sequence(starter,support,model,charge,paint)
                rows.extend(group)
                if support=="prepared" and model!="swept":
                    j=2*int(model=="receiving film")+int(charge==.2)
                    for i,im in enumerate(images):
                        draw.text((i*300+3,j*118),f"{model}, {charge:.2f} load, pull {i+1}",fill="black")
                        plate.paste(im,(i*300,j*118+15))
    save(OUT/"blue-lanes.json",dict(kernel=NATIVE_ID,blue_rgb=paint,path_brush_widths=4,
        sample_fraction=[.2,.75],window_y_relative_to_center=[-10,10],rows=rows))
    plate.save(OUT/"Blue-lanes.png")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--groups",action="store_true")
    main(parser.parse_args().groups)
