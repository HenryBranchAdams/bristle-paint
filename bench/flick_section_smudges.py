"""Check wet-tip width on separate scanned oil smudges with a clean receiving brush."""
import argparse
import tempfile
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageDraw

from flick_sections import MODES, OUT
from ground_coupon import GROUND, on_ground
from matched_receiver import smudges
from prepared_ground import prepare
from wet_tile import Engine, NATIVE_ID, baseline, save


def main(archive):
    with np.load(GROUND) as src:
        relief=prepare(src["plain_relief_um"].astype(float))
    starter=baseline()
    results=[]
    sheet=Image.new("RGB",(3*180,2*152),"#faf8f4")
    draw=ImageDraw.Draw(sheet)
    with ZipFile(archive) as raw, tempfile.TemporaryDirectory() as temp:
        for idx in range(12):
            stem=smudges.FOLDER+f"smudge{idx}"
            photo=smudges.read_image(raw,stem+".png","RGB")
            detail=idx in (4,8)
            if detail:
                geom=smudges.path_geometry(smudges.read_ribs(raw,stem)[1],photo.size)
                donor=np.asarray(smudges.read_image(raw,stem+"_backmask.png","L"))<128
                distance,xy,_,_=smudges.grid(geom,donor)
                cx,cy=xy[np.argmin(abs(distance-.5)),len(smudges.ACROSS)//2].round().astype(int)
                rect=(cx-80,cy-60,cx+80,cy+60)
                y=(idx==8)*152
                draw.text((4,y+4),f"Oil smudge {idx}",fill="black")
                sheet.paste(photo.crop(rect),(4,y+22))
            for law in (0,4):
                args=SimpleNamespace(geometry=.5,scale=4 if detail else 2,calibrated=True,
                                     color="#2638af",release_widths=0,out=Path(temp))
                captures=[]
                def receiver(doc):
                    study=on_ground(doc,relief,"cotton")
                    for key in ("format","brush_feed","wet_exchange","wet_rework","footprint","optical_depth_scale"):
                        study[key]=starter[key]
                    brush=Engine(study)
                    apply=brush.apply
                    def stage(action):
                        brush.lib.bp_inventory_tip_shape(brush.handle, law==4 and action.get("brush")=="1")
                        return apply(action)
                    brush.apply=stage
                    if detail:
                        pixels=brush.pixels
                        def capture(crop):
                            w,h,data=pixels(crop)
                            captures.append(Image.frombytes("RGB",(w,h),data))
                            return w,h,data
                        brush.pixels=capture
                    return brush
                row=smudges.case(idx,raw,args,receiver)
                if detail:
                    assert captures[-1].width>=photo.width and captures[-1].height>=photo.height
                    aligned=captures[-1].resize(photo.size,Image.Resampling.BOX)
                    x=184 if law==0 else 364
                    draw.text((x,y+4),MODES[law],fill="black")
                    sheet.paste(aligned.crop(rect),(x,y+22))
                results.append(dict(mark=idx,law=MODES[law],scale=args.scale,errors=row["film_errors"],
                                    observed=row["reference"],simulation=row["simulation"],
                                    donor=row["optics_normalizer"],balance=row["ledger"]["balance_error"]))
            assert results[-1]["donor"]==results[-2]["donor"]
    save(OUT/"smudges.json",dict(kernel=NATIVE_ID,rows=results))
    sheet.save(OUT/"Smudges.png")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    main(parser.parse_args().archive)
