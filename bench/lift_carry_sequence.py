"""Exercise the separated pickup response on a filmed lift and successive artist strokes."""
import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from firm_touchdown import artist_sequence
from flick_body import RECT, color_text, contrast, filmed, geometry, run as flick_run, score
from flick_tracks import read_tracks
from linen_gesture import canvas, physical, run as pull
from pickup_on_lift import OUT, pickup_kernel
from wet_tile import Engine, NATIVE_ID, baseline, save

MODES = (("starter",0,0), ("travel",1,0), ("travel / starter pickup",1,3))


def main(fig, video):
    doc = baseline()
    _, factor, dense = physical(fig)
    long = canvas(doc)
    _,_,_,_,_,paper,paint,observed = filmed(video)
    peak = score(observed)["peak95"]
    short = geometry(doc,"prepared",True)
    short["brushes"]["flat"] = 50
    short["canvas"]["paper"] = color_text(paper)
    with Engine(short) as brush:
        blank=np.frombuffer(brush.pixels(RECT)[2],np.uint8).reshape(160,200,3)
    sheet=Image.new("RGB",(3*205,482),"#f7f4ee")
    pen=ImageDraw.Draw(sheet)
    sequences, flicks, longs = [], [], []
    with pickup_kernel() as select:
        for i,(name,width,mask) in enumerate(MODES):
            pen.text((4+205*i,4),name,fill="black")
            select(width,0,mask)
            for case in ("fresh","light","fresh over set","set"):
                row,_=artist_sequence(doc,case)
                if case=="set":
                    assert row["tag_on_lift"]==0 and max(row["clean_prints"])==0
                else:
                    assert min(row["clean_prints"])>0
                sequences.append(dict(mode=name,case=case,**row))
            for edit in ("steady","pressure"):
                row,_=pull(long,edit,dense,factor)
                longs.append(dict(mode=name,edit=edit,profile=row["profile"],
                                  stock_after=row["remaining"],prints=row["prints"]))
            for j, charge in enumerate((.2,.86)):
                select(0,0,0)
                def switch(enabled, fine):
                    select(width if enabled else 0,0,mask if enabled else 0)
                row,image=flick_run(short,charge,paper,paint,observed,peak,mode=1,switch=switch)
                sig=contrast(blank,image,paint-paper)
                tracks=read_tracks(sig[8:146,45:181],peak)
                flicks.append(dict(mode=name,charge=charge,tracks=tracks,body=row["body"][0]["mean_contrast"],
                                   width_errors=row["visible_width_errors"],prints=row["prints"],
                                   overlap_fraction=row["overlapping_neighbor_pair_ms"]/row["active_neighbor_pair_ms"],
                                   max_error=max(abs(row["mass_error"]),abs(row["tag_error"]))))
                x,y=4+205*i,25+j*226
                pen.text((x,y),"Light load" if j==0 else "Heavy load",fill="black")
                pic=Image.fromarray(image)
                sheet.paste(pic,(x,y+16))
                sheet.paste(pic.crop((58,94,135,117)).resize((154,46),Image.Resampling.NEAREST),(x,y+177))
    save(OUT/"sequences.json",dict(kernel=NATIVE_ID,filmed=read_tracks(observed[8:146,45:181],peak),
                                  flick=flicks,artist=sequences,straight=longs))
    sheet.save(OUT/"Lift.png")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("linen_figure",type=Path)
    p.add_argument("flick_video",type=Path)
    args=p.parse_args()
    main(args.linen_figure,args.flick_video)
