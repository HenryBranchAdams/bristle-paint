"""Compare the frozen tip-feed trial against registered native oil-stroke endings."""
import argparse
import ctypes as ct
import json
from functools import partial
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageDraw

from lift_supply import OUT, MODES, Engine, ROOT, NATIVE_ID, save, trial_kernel
from ferrule_turn import source_image
from lift_path import image_contrast
from prepared_ground import PROFILE, prepare
from terminal_turn import registered_end
from track_ground import GROUND, OLD, fit, gesture, on_ground, prepare_mark, rgb_samples, smudges


DEVELOPMENT_MARKS = (("oil0", 7), ("oil0", 21), ("oil0", 36), ("oil2", 4), ("oil2", 9), ("oil2", 14))
CONNECTED_MARKS = (("oil0", 2), ("oil0", 17), ("oil0", 29), ("oil2", 1), ("oil2", 8), ("oil2", 16))


def main(archive, *, factory=trial_kernel, modes=MODES, out=None, active_mode=3, connected=None):
    if out is None:
        out = OUT if connected is None else OUT.parent / "connected-sheet" / f"mode-{connected}"
    if connected is not None:
        from connected_sheet import ABI, HOOKS, configure, select
        from group_release_replay import profile
        from relief_displacement import kernel
        factory = partial(kernel, ABI, HOOKS)
        modes = {0: "current oil", connected: "experimental film"}
        active_mode = connected
    marks = DEVELOPMENT_MARKS if connected is None else CONNECTED_MARKS
    overview_marks = (marks[1], marks[4])
    starter=json.loads((ROOT/"studies/artist-oil.json").read_text())
    protocol=json.loads(OLD.read_text())
    scale=protocol["scale"]*protocol["native_units_per_source_pixel"]
    rows=[]
    plate=Image.new("RGB",(450,6*158),"white")
    draw=ImageDraw.Draw(plate)
    whole=Image.new("RGB",(690,376),"white")
    def overview(im,series,mark,column,label):
        if (series,mark) not in overview_marks: return
        x,y=230*column+6,4 if series=="oil0" else 192
        thumb=im.copy()
        thumb.thumbnail((218,153),Image.Resampling.LANCZOS)
        ImageDraw.Draw(whole).text((x,y),f"{series}-{mark:02d} / {label}",fill="black")
        whole.paste(thumb,(x,y+21))
    with ZipFile(archive) as z, np.load(GROUND) as cotton, factory() as lib:
        if connected is None:
            lib.lift_settings.argtypes=[ct.c_int,ct.c_float,ct.c_double]
        else:
            configure(lib)
        relief=prepare(cotton["plain_relief_um"])
        for j,(series,mark) in enumerate(marks):
            group=protocol["group"]=f"Dataset/shape/{series}/{series}"
            sheet=np.asarray(smudges.read_image(z,group+".png","RGB"),dtype=float)
            params=fit(z,protocol,sheet)
            scan=source_image(z,group,mark)
            overview(scan,series,mark,0,"oil scan")
            base,center,length,_,_,low=prepare_mark(z,protocol,params,mark,sheet)
            xy,ref,valid,trans=registered_end(z,group,mark,sheet,scan,center,length,params)
            # Last quarter-width is the scoring region. Keep source sampling and
            # the same observed path, nominal pressure and primer for every arm.
            q=np.array_split(np.arange(len(xy)),4)[-1]
            target=image_contrast(ref[q],params)[valid[q]]
            crop=np.rint(center[-1]@trans[:2]+trans[-1]).astype(int)-64
            patch=Image.new("RGB",(128,128),tuple(params["paper"]))
            patch.paste(scan,tuple(-crop))
            plate.paste(patch,(4,24+j*158))
            draw.text((4,4+j*158),series+f"-{mark:02d} / scan",fill="black")
            inv=np.linalg.inv(np.vstack([trans.T,[0,0,1]]))
            matrix=scale*np.column_stack([inv[:2,:2],inv[:2,:2]@crop+inv[:2,2]-low])
            for amount in (.2,.86):
                doc=on_ground(gesture(base,amount,2),relief,"cotton")
                doc["canvas"]["ground_map"]["sample_id"]=PROFILE
                for name in ("optical_depth_scale","wet_rework","footprint","wet_exchange","brush_feed","format"):
                    doc[name]=starter[name]
                if connected is not None:
                    profile(doc)
                load=doc["actions"][0]
                load.update(tip_fraction=1,coat_fraction=.15)
                for mode in (0,active_mode):
                    if connected is None:
                        lib.lift_settings(mode,.78,.72)
                    with Engine(doc) as brush:
                        if connected is not None:
                            select(lib, brush, mode != 0, mode)
                        for action in doc["actions"]: brush.apply(action)
                        w,h,data=brush.pixels()
                        frame=Image.frombytes("RGB",(w,h),data)
                        pred=image_contrast(rgb_samples(np.asarray(frame,dtype=float),(xy[q]-low)*scale),params)[valid[q]]
                        s=brush.stats()
                        assert abs(s["balance_error"])<4e-6*s["supplied"]
                    dark=target>=.65
                    rows.append(dict(series=series,mark=mark,mode=modes[mode],load=amount,sites=len(target),
                             mean_abs_contrast_error=float(np.abs(pred-target).mean()),
                             observed_dark=int(dark.sum()),predicted_dark=int((pred>=.65).sum()),
                             matching_dark=int(((pred>=.65)&dark).sum()),observed_mean=float(target.mean()),
                             predicted_mean=float(pred.mean())))
                    if amount==.2:
                        if (series,mark) in overview_marks:
                            affine=scale*np.column_stack([inv[:2,:2],inv[:2,2]-low])
                            mapped=frame.transform(scan.size,Image.Transform.AFFINE,affine.ravel(),
                                                   Image.Resampling.BILINEAR,fillcolor=tuple(params["paper"]))
                            overview(mapped,series,mark,1 if mode==0 else 2,modes[mode])
                        x=152 if mode==0 else 300
                        plate.paste(frame.transform((128,128),Image.Transform.AFFINE,matrix.ravel(),
                                    Image.Resampling.BILINEAR,fillcolor=tuple(params["paper"])),(x,24+j*158))
                        draw.text((x,4+j*158),modes[mode],fill="black")
    out.mkdir(parents=True,exist_ok=True)
    whole.save(out/"Oil-pulls.png")
    plate.save(out/"Oil-endings.png")
    report = dict(kernel=NATIVE_ID, source="RealBrush oil0 and oil2 original individual scans",
                  source_pixel_scale=scale, rows=rows)
    if connected is not None:
        report["trial"] = connected
    save(out/"oils.json", report)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--connected", type=int, choices=(3, 8), help="Test the connected or site-film trial on six other marks")
    args = parser.parse_args()
    main(args.archive, out=args.output, connected=args.connected)
