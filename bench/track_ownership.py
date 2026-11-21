"""Measure how long the same bristles dominate a direct track in straight pulls."""
import numpy as np
from PIL import Image, ImageDraw

from accepted_feed import ACCEPTED, BASE, OUT, coat, instrument
from live_squeeze import EVENT
from wet_tile import Engine, NATIVE_ID, save


def observations(tape,rect,count,um_per_volume,threshold):
    left,top,width,height=rect
    events=tape[(tape["kind"]==1)&(tape["x"]>=left)&(tape["x"]<left+width)&
                (tape["y"]>=top)&(tape["y"]<top+height)]
    fields=np.zeros((count,height,width))
    np.add.at(fields,(events["first_hair"],events["y"]-top,events["x"]-left),events["volume"]*um_per_volume)
    total=fields.sum(axis=0)
    fractions=fields/np.where(total>0,total,1)
    dominant=fractions.argmax(axis=0)
    selected=total>threshold
    valid=selected[:,:-20]&selected[:,20:]
    paired=np.minimum(total[:,:-20],total[:,20:])*valid
    # Compare complete source distributions for sites 1 mm apart. A perfectly
    # persistent band could still have completely different hairs at its ends.
    common=np.minimum(fractions[:,:,:-20],fractions[:,:,20:]).sum(axis=0)
    shared_owner=dominant[:,:-20]==dominant[:,20:]
    def average(values,weights):
        return float(np.average(values,weights=weights)) if weights.sum()>0 else None
    weights=total*selected
    concentration=(fractions**2).sum(axis=0)
    return dict(threshold_um=threshold,direct_sites=int(selected.sum()),paired_sites=int(valid.sum()),
                shared_dominant_fraction=average(shared_owner,paired),shared_source_fraction=average(common,paired),
                effective_hairs=average(1/np.where(concentration>0,concentration,1),weights),
                dominant_share=average(fractions.max(axis=0),weights)),dominant,selected


def run():
    rows=[]
    plate=Image.new("RGB",(2*264,4*(42+17)),"#faf8f4")
    draw=ImageDraw.Draw(plate)
    # Each color identifies one simulated hair across all panels and pulls.
    colors=np.random.default_rng(12).integers(25,200,(255,3),dtype=np.uint8)
    with instrument() as lib:
        for support in ("prepared","smooth"):
            doc,_=coat.study(.86,support)
            load,*actions=doc["actions"]
            with Engine(doc) as brush:
                brush.apply(dict(load,amount=.2))
                target=coat.stocks(brush).sum()
            for j,(case,peak) in enumerate((("wiped",.2),("loaded",.58))):
                for k,(rule,mode) in enumerate((("Recommended",BASE),("Accepted",ACCEPTED))):
                    with Engine(doc) as brush:
                        coat.arm(lib,mode)
                        brush.apply(load)
                        if case=="wiped":
                            coat.wipe_across(brush,"Even",target)
                        count=len(coat.stocks(brush))
                        for n,action in enumerate(actions[:2]):
                            path=action if peak==.58 else dict(action,points=[[t,x,y,p*peak/.58,a] for t,x,y,p,a in action["points"]])
                            blocks=[]
                            brush.apply(path,transfer_sink=lambda b:blocks.append(bytes(b)))
                            events=np.frombuffer(b"".join(blocks),EVENT)
                            rect=(76,40+100*n,132,21)
                            unit=doc["canvas"]["ground_map"]["paint_unit_um"]*brush.pixels_per_unit**2
                            for threshold in (0.,.1,1.):
                                obs,hair,valid=observations(events,rect,count,unit,threshold)
                                rows.append(dict(rule=rule,case=case,support=support,pull=n+1,**obs))
                                if support=="prepared" and threshold==.1:
                                    rgb=np.where(valid[:,:,None],colors[hair],np.uint8(241))
                                    x=264*k
                                    y=(2*j+n)*59
                                    draw.text((x+2,y+2),f"{rule} / {case} / pull {n+1}",fill="black")
                                    plate.paste(Image.fromarray(rgb).resize((264,42),Image.Resampling.NEAREST),(x,y+16))
    plate.save(OUT/"Bristle-tracks.png")
    save(OUT/"hair-sources.json",dict(kernel=NATIVE_ID,separation_mm=1.,rows=rows))


if __name__=="__main__":
    run()
