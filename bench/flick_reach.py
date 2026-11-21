"""Keep the filmed flick's path, then vary free-tip height and terminal pressure independently."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image,ImageDraw

from filmed_lift import DIGEST, POINTS, SOURCE, color_text, contrast, frame, score
from lift_supply import ROOT, geometry, save
from rework_trials import Engine
from engine import HAIR_FIELDS, TRANSFER_KINDS
from pose_clock import shape_lift
from live_squeeze import EVENT
from receding_contact import OUT
from loaded_body import material


def gesture(doc,delayed):
    stroke=dict(op="stroke",brush="flat",points=POINTS)
    return shape_lift(stroke,doc,33,.5 if delayed else 1)[0]


def main(video):
    OUT.mkdir(parents=True,exist_ok=True)
    assert hashlib.sha256(video.read_bytes()).hexdigest()==DIGEST
    before,observed=frame(video,3.5),frame(video,5.4)
    ground=np.median(before[16:100,:35],axis=(0,1))
    pigment=np.median(observed[40:61,114:138],axis=(0,1))
    axis=pigment-ground
    starter=json.loads((ROOT/"studies/artist-oil.json").read_text())
    doc=geometry(starter,"smooth",large=True)
    doc["canvas"]["paper"]=color_text(ground)
    doc["brushes"]["flat"]=50
    with Engine(doc) as b:
        profile=np.array(b.tip_profile("flat"))
    extended=profile.copy()
    # Give the three already-longest hairs another 60 µm. Other geometry and
    # every reservoir are preserved. This distance is a sensitivity probe.
    ids=np.argsort(profile[:,1])[:3]
    extended[ids,1]-=60
    sheet=Image.new("RGB",(5*206,2*188),"#f8f6f0")
    draw=ImageDraw.Draw(sheet)
    rows=[]
    for j,load in enumerate((.2,.86)):
        for i,(longer,late) in enumerate(((False,False),(True,False),(False,True),(True,True))):
            config=doc
            if longer:
                knots=[[0,extended[0,1]],*extended.tolist(),[1,extended[-1,1]]]
                config=dict(doc,tip_recession_um={"flat":knots})
            with Engine(config) as b:
                blank=np.frombuffer(b.pixels((0,0,200,160))[2],np.uint8).reshape(160,200,3)
                b.apply(dict(starter["actions"][3],amount=load,color=color_text(pigment)))
                reach=[0,0,0]
                def observe(ms):
                    hairs=np.array(b.hair_states("flat")).reshape(-1,len(HAIR_FIELDS))
                    for k,kind in enumerate((1,2,3)):
                        tips=hairs[hairs[:,4]==kind]
                        if len(tips): reach[k]=max(reach[k],float((tips[:,3]+tips[:,5]).max()))
                channels=np.zeros((160,len(TRANSFER_KINDS)))
                def collect(chunk):
                    e=np.frombuffer(chunk,dtype=EVENT)
                    e=e[(e["x"]>=45)&(e["x"]<181)&(e["y"]<160)]
                    np.add.at(channels,(e["y"],e["kind"]),e["volume"])
                b.apply(gesture(config,late),observer=observe,interval_ms=.1,transfer_sink=collect)
                depth=np.asarray(b.surface("amount",(45,0,136,160))).reshape(160,136)
                wet_rows=np.where((depth>1e-7).sum(axis=1)>=3)[0]
                events=np.where(channels[:,1:].sum(axis=1)>0)[0]
                inventory=dict(last_deposit_row=int(events[-1]),last_three_material_sites=int(wet_rows[-1]),
                               rows_113_through_132=dict(zip(TRANSFER_KINDS,channels[113:133].sum(axis=0).tolist())))
                raw=b.pixels((0,0,200,160))[2]
                image=np.frombuffer(raw,np.uint8).reshape(160,200,3)
                result=score(contrast(blank,image,axis))
                assert abs(b.stats()["balance_error"])<.001
            rows.append(dict(charge=load,extended=longer,later_pressure=late,
                             last_y_plus_radius_by_kind=reach,transfer=inventory,**result))
            x,y=(i+1)*206+2,j*188+4
            draw.text((x,y),("3 longer tips" if longer else "Stock tips")+
                      (" / later lift" if late else " / linear lift"),fill="black")
            sheet.paste(Image.fromarray(image),(x,y+18))
        y=j*188+4
        draw.text((2,y),f"Oil footage / trials {load:.0%} charge",fill="black")
        sheet.paste(Image.fromarray(observed),(2,y+18))
    optics_rows=[]
    observed_signal=contrast(before,observed,axis)
    target_peak=score(observed_signal)["peak95"]
    for load in (.2,.86):
        hashes=set()
        for scale in (1,2,4,8):
            with Engine(dict(doc,optical_depth_scale=scale)) as b:
                blank=np.frombuffer(b.pixels((0,0,200,160))[2],np.uint8).reshape(160,200,3)
                b.apply(dict(starter["actions"][3],amount=load,color=color_text(pigment)))
                b.apply(gesture(doc,False))
                hashes.add(material(b))
                rgb=np.frombuffer(b.pixels((0,0,200,160))[2],np.uint8).reshape(160,200,3)
                signal=contrast(blank,rgb,axis)
                scored=score(signal)
                # Fixed film-referenced contrast so a brighter body cannot silently move the cutoff.
                width_errors=[]
                for threshold in (.1,.6):
                    crop=np.s_[8:146,45:181]
                    target=(observed_signal[crop]>=threshold*target_peak).sum(axis=1)
                    predicted=(signal[crop]>=threshold*target_peak).sum(axis=1)
                    width_errors.append(float(np.abs(predicted-target).mean()))
                optics_rows.append(dict(charge=load,scale=scale,mean_width_errors_px=width_errors,**scored))
        assert len(hashes)==1
    save(OUT/"flick-optics.json",dict(width_thresholds=[.1,.6],target_peak=target_peak,rows=optics_rows))
    sheet.save(OUT/"Flick-reach.png")
    save(OUT/"flick-reach.json",dict(video=SOURCE,sha256=DIGEST,extended_ordinals=ids.tolist(),
          original_recession_um=profile[ids,1].tolist(),extra_length_um=60,
          observed=score(contrast(before,observed,axis)),actions=[gesture(doc,False),gesture(doc,True)],rows=rows))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video",type=Path)
    main(parser.parse_args().video)
