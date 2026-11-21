"""Test a frozen optical change on a separate oil sheet and persistent prepared-canvas marks."""
import base64
import copy
import json
from zipfile import ZipFile

import numpy as np
from PIL import Image,ImageDraw

from depletion_tracks import document,LANE,COUNT
from loaded_body import OUT,material
from rework_trials import Engine,ROOT,save


def persistent():
    starter=json.loads((ROOT/"studies/prepared-oil-flat.json").read_text())
    dry=document("quarter load")
    shape=starter["canvas"]["ground_map"]
    relief=np.frombuffer(base64.b64decode(shape["height_um_f32le"]),"<f4").reshape(shape["height"],shape["width"])
    dry["canvas"]["ground_map"]=dict(shape,height=COUNT*LANE,height_um_f32le=base64.b64encode(np.tile(relief[100:200],(COUNT,1)).tobytes()).decode())
    for name,source in (("prepared",starter),("depleted",dry)):
        rows=[]
        for amount in (1.,.5):
            reference=None
            for gain in (1.,2.):
                doc=copy.deepcopy(source)
                doc["optical_depth_scale"]=gain
                doc["actions"][3 if name=="prepared" else 0]["amount"]*=amount
                strokes=[]
                with Engine(doc) as b:
                    w,h,raw=b.pixels()
                    bare=np.frombuffer(raw,np.uint8).reshape(h,w,3).astype(float)
                    for a in doc["actions"]:
                        b.apply(a)
                        if a["op"]!="stroke":continue
                        st=b.stats()
                        assert abs(st["balance_error"])<4e-6*st["supplied"]
                        strokes.append(dict(load=st["brushes"]["flat"]["load"],deposit=st["last_stroke"]["deposited"],
                                            pickup=st["last_stroke"]["picked_up"]))
                    digest=material(b)
                    if reference is None:reference=digest
                    assert reference==digest
                    _,_,raw=b.pixels()
                    current=np.frombuffer(raw,np.uint8).reshape(h,w,3).astype(float)
                    recorded={}
                    field="tracer" if name=="prepared" else "amount"
                    plane=np.asarray(b.surface(field)).reshape(h,w)
                    rois=([("first print",326,126,78,67),("second print",474,126,78,67)] if name=="prepared"
                          else [("fourth body",324,332,160,36),("fourth lift",538,332,32,36)])
                    for label,x,y,dx,dy in rois:
                        sl=np.s_[y:y+dy,x:x+dx]
                        paint=plane[sl]
                        change=np.abs(current[sl]-bare[sl]).max(axis=2)
                        recorded[label]=dict(native_amount=float(paint.sum(dtype=float)/16),
                            bare_or_untagged=float((paint<=1e-8).mean()),faint=float((change<26).mean()),
                            mean_contrast_codes=float(change.mean()))
                    rows.append(dict(dose_fraction=amount,gain=gain,material=digest,strokes=strokes,regions=recorded))
        save(OUT/(name+".json"),rows)


def reserved(archive,series,release_sweep=False):
    from ferrule_turn import source_image
    from terminal_turn import registered_end
    from prepared_ground import prepare
    from track_ground import GROUND,OLD,fit,gesture,on_ground,prepare_mark,rgb_samples,smudges

    protocol=json.loads(OLD.read_text())
    group=protocol["group"]=f"Dataset/shape/{series}/{series}"
    unit=protocol["native_units_per_source_pixel"]*protocol["scale"]
    with np.load(GROUND) as bed: relief=prepare(bed["plain_relief_um"].astype(float))
    records=[]
    plate=Image.new("RGB",(722,450),"white")
    pen=ImageDraw.Draw(plate)
    with ZipFile(archive) as z:
        sheet=np.asarray(smudges.read_image(z,group+".png","RGB"),dtype=float)
        params=fit(z,protocol,sheet)
        marks=(10,13,16) if release_sweep else tuple(range(4,10))
        for idx in marks:
            original,c,length,q,samples,lo=prepare_mark(z,protocol,params,idx,sheet)
            scan=source_image(z,group,idx)
            _,_,_,t=registered_end(z,group,idx,sheet,scan,c,length,params)
            pos=samples@t[:2]+t[-1]
            valid=(pos[...,0]>=0)&(pos[...,1]>=0)&(pos[...,0]<scan.width-1)&(pos[...,1]<scan.height-1)
            ref=rgb_samples(np.asarray(scan,dtype=float),pos)
            valid &= np.isfinite(ref).all(axis=2)
            inv=np.linalg.inv(np.vstack([t.T,[0,0,1]]))[:2]
            inv[:,2]-=lo
            source_states={}
            frames=[scan]
            arms=[(2,1.),(2,2.)]
            if release_sweep: arms += [(3,1.),(3,2.)]
            for widths,gain in arms:
                doc=on_ground(gesture(original,1,widths),relief,"cotton")
                doc["format"]="bristle-paint/2"
                doc["canvas"]["ground_map"]["sample_id"]="Prepared cotton proxy from the artist starter; local crop"
                doc["optical_depth_scale"]=gain
                with Engine(doc) as b:
                    for a in doc["actions"]: b.apply(a)
                    digest=material(b);w,h,rgb=b.pixels()
                assert source_states.setdefault(widths,digest)==digest
                im=Image.frombytes("RGB",(w,h),rgb)
                pred=rgb_samples(np.asarray(im,dtype=float),(samples-lo)*unit)
                row=dict(mark=idx,gain=gain,lift_widths=widths,fields=digest)
                for label,sel in (("body",(q>=.25)&(q<=.75)),("lift",q>=.91)):
                    mask=valid&sel[:,None]
                    row[label+"_samples"]=int(mask.sum())
                    assert mask.sum()>0 and np.isfinite(pred[mask]).all()
                    row[label]=float(abs(pred[mask]-ref[mask]).mean())
                records.append(row)
                if idx==4:
                    frames.append(im.transform(scan.size,Image.Transform.AFFINE,(inv*unit).ravel(),Image.Resampling.BILINEAR,
                                               fillcolor=tuple(params["paper"])))
            if idx==4:
                series_label = {"oil0": "oil0", "oil2": "oil2", "oil3": "Oil 3"}[series]
                labels = (f"{series_label} / mark 04", "Original optics", "Double optical depth")
                for j,(im,label) in enumerate(zip(frames,labels)):
                    x=4+240*j
                    pen.text((x,6),label,fill="black")
                    thumb=im.copy();thumb.thumbnail((229,260));plate.paste(thumb,(x,25))
                    mid=c[len(c)//2]@t[:2]+t[-1];cx,cy=map(round,mid)
                    plate.paste(im.crop((cx-113,cy-73,cx+113,cy+73)),(x,296))
    if not release_sweep: plate.save(OUT/(series+"-comparison.png"))
    save(OUT/(series+("-lift" if release_sweep else "")+".json"),dict(group=group,development=protocol["development"],params=params,
                                      reserved=marks,rows=records))


def sparse_colors(archive):
    """How much of the observed stroke can the frozen paint color actually span?"""
    from ferrule_turn import source_image
    from terminal_turn import registered_end
    from track_ground import OLD,fit,prepare_mark,rgb_samples,smudges

    p=json.loads(OLD.read_text())
    group=p["group"]="Dataset/shape/oil3/oil3"
    with ZipFile(archive) as z:
        sheet=np.asarray(smudges.read_image(z,group+".png","RGB"),dtype=float)
        params=fit(z,p,sheet)
        paper=np.asarray(params["paper"])
        # The native coat blends pigment and ground. Its additive light term
        # is bounded by .031 in either direction and the image rounds to RGB8.
        darkest=np.minimum(paper,np.array(params["pigment"]))-.031*255-1
        records=[]
        colors=[]
        for idx in range(10):
            _,center,length,q,samples,_=prepare_mark(z,p,params,idx,sheet)
            scan=source_image(z,group,idx)
            _,_,_,t=registered_end(z,group,idx,sheet,scan,center,length,params)
            pts=samples@t[:2]+t[-1]
            rgb=rgb_samples(np.asarray(scan,dtype=float),pts)
            mask=np.isfinite(rgb).all(axis=2)&((q>=.25)&(q<=.75))[:,None]
            rgb=rgb[mask]
            diff=(paper-rgb).max(axis=1)
            if idx in p["development"]:
                colors.append(np.median(rgb[diff>=np.quantile(diff,.95)],axis=0))
            records.append(dict(mark=idx,sites=int(len(rgb)),ground_like=float((diff<26).mean()),
                strong=float((diff>80).mean()),below_reachable_rgb=float((rgb<darkest).any(axis=1).mean())))
        save(OUT/"sparse-color.json",dict(development=p["development"],stock_pigment=params["pigment"],
             darkest_reachable_lower_bound=darkest.tolist(),dark_patch_rgb=np.median(colors,axis=0).round().astype(int).tolist(),
             rows=records))



def support_controls():
    from prepared_ground import run
    from engine import NATIVE_ID
    doc = json.loads((ROOT / "studies/artist-oil.json").read_text())
    previous = dict(doc, optical_depth_scale=1.)
    sheet = Image.new("RGB", (544, 738), "white")
    draw = ImageDraw.Draw(sheet)
    rows = []
    for i, case in enumerate(("loaded", "light", "wet", "set")):
        for j, ground in enumerate(("smooth", "prepared")):
            row, view = run(doc, ground, case)
            old, _ = run(previous, ground, case)
            for key in ("material_sha256", "final_load", "stroke", "bare", "free_relief_after_um"):
                assert row[key] == old[key], (ground, case, key)
            row["previous_backing_difference"] = old["mean_backing_difference"]
            rows.append(row)
            x, y = 8 + 272*j, 8 + 182*i
            draw.text((x, y), f"{ground} / {case}", fill="black")
            sheet.paste(view, (x, y+16))
            crop = view.crop((68, 43, 188, 66))
            sheet.paste(crop.resize((240, 46), Image.Resampling.NEAREST), (x, y+132))
    sheet.save(OUT / "Artist-supports.png")
    save(OUT / "artist-supports.json", dict(kernel=NATIVE_ID, optical_depth_scale=doc["optical_depth_scale"],
                                           baseline_optical_depth_scale=1., rows=rows))

def artist_setup():
    from oil_setup import run
    from pose_clock import taper_stroke
    from engine import config_of
    base=json.loads((ROOT/"studies/prepared-oil-flat.json").read_text())
    before=run("previous prepared setup",base)
    doc=copy.deepcopy(base)
    doc["optical_depth_scale"]=2.
    optics=run("optical change",doc)
    assert before["decoded_sha256"]!=optics["decoded_sha256"]
    assert all(a["donor_in_prints"]==b["donor_in_prints"] for a,b in zip(before["strokes"],optics["strokes"]))
    doc["actions"][4],taper=taper_stroke(doc["actions"][4],config_of(doc),3,.78)
    combined=run("artist setup",doc)
    wiped=run("wipe after crossing",doc)
    assert min(combined["strokes"][-1]["donor_in_prints"])>0
    assert wiped["strokes"][-1]["donor_in_prints"]==[0,0]
    save(OUT/"artist-setup.json",dict(before=before,optics=optics,taper=taper,combined=combined,wiped=wiped))
    # The archived optical/lift study above predates the transport clock.
    doc["wet_rework"]["drying_clock"] = "deposition"
    save(ROOT/"studies/artist-oil.json",doc)


if __name__=="__main__":
    import argparse
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive",type=Path)
    p.add_argument("--series",choices=("oil0","oil2","oil3"),default="oil3")
    p.add_argument("--release-sweep",action="store_true")
    p.add_argument("--color-audit",action="store_true")
    p.add_argument("--supports",action="store_true")
    p.add_argument("--artist-setup",action="store_true")
    args=p.parse_args()
    if args.artist_setup:artist_setup()
    elif args.supports:support_controls()
    elif args.color_audit and args.archive:sparse_colors(args.archive)
    elif args.archive:reserved(args.archive,args.series,args.release_sweep)
    else:persistent()
