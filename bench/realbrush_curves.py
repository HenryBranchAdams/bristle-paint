"""Test two inferred ferrule controls on the same registered RealBrush oil paths."""
import argparse
from copy import deepcopy
from hashlib import file_digest, sha256
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageDraw

from group_release_replay import profile
from prepared_ground import PROFILE, prepare
from matched_receiver import smudges
from loaded_reference import geometry, rgb_samples
from ground_coupon import GROUND, on_ground
from wet_tile import Engine, NATIVE_ID, ROOT, save
from engine import config_of
from pose_clock import taper_stroke
from track_reference import interruption


MARKS = (
    ("oil0", 11, "Regular oil"),
    ("oil2", 8, "Thick oil"),
)
THRESHOLDS = (.12, .20, .28)
BODY_RANGE = (.20, .80)
PROTOCOL = ROOT / "bench/fixtures/thick-oil-pulls.json"


def ribs(archive, group, mark):
    return np.loadtxt(archive.open(f"{group}_stroke{mark:02}.txt"),skiprows=1).reshape(-1,6,2)


def source_image(archive, group, mark):
    return smudges.read_image(archive, f"{group}_stroke{mark:02}.png", "RGB")


def fit(archive, proto, sheet):
    # The same development observations used by the earlier oil study.
    dims = np.array([sheet.shape[1], sheet.shape[0]])
    widths, colors, grounds = [], [], []
    for mark in proto["development"]:
        ribs_on_sheet = ribs(archive, proto["group"], mark)[:, :3] * dims
        core = ribs_on_sheet[len(ribs_on_sheet)//4:3*len(ribs_on_sheet)//4]
        widths.append(np.median(np.linalg.norm(core[:, 0] - core[:, 2], axis=-1)))
        colors.append(np.median(rgb_samples(sheet, core[:, 1]), axis=0))
        image = np.asarray(source_image(archive, proto["group"], mark))
        grounds.append(np.median([image[0, 0], image[-1, 0], image[0, -1], image[-1, -1]], axis=0))
    return dict(width_px=float(np.median(widths)),
                pigment=np.rint(np.median(colors, axis=0)).astype(int).tolist(),
                paper=np.rint(np.median(grounds, axis=0)).astype(int).tolist())


def prepared_document(archive, proto, params, index, sheet):
    width = params["width_px"]
    points = ribs(archive, proto["group"], index)[:, 1] * [sheet.shape[1], sheet.shape[0]]
    axis, length, _ = geometry(points, width)
    unit = proto["native_units_per_source_pixel"]
    low = np.floor(axis.min(axis=0) - 1.5 * width)
    size = np.ceil((axis.max(axis=0) + 1.5 * width - low) * unit).astype(int)
    shape = geometry((axis - low) * unit, width * unit)
    doc = dict(
        canvas=dict(width=int(size[0]), height=int(size[1]), support="primed_canvas",
                    paper="#" + bytes(params["paper"]).hex()),
        brushes={"flat": width * unit}, seed=proto["seed"], open_seconds=18.,
        actions=[
            dict(op="load", brush="flat", amount=.86, color="#" + bytes(params["pigment"]).hex(),
                 tip_fraction=1., coat_fraction=.15, tracer=1),
            smudges.stroke("flat", shape, 0),
        ],
    )
    return smudges.scale_doc(doc, proto["scale"], True), axis, length, low


def measure_at(axis, length, stations):
    return np.stack([np.interp(stations,length,col) for col in axis.T],axis=-1)


def headings(axis, length, s, width):
    direction = measure_at(axis,length,s+.25*width) - measure_at(axis,length,s-.25*width)
    return np.unwrap(np.arctan2(direction[:,1],direction[:,0]))


def contrast(rgb, paper, pigment):
    return np.max(np.abs(rgb-paper),axis=-1) / np.max(np.abs(paper-pigment))


def cross_sections(axis, length, width):
    s=np.arange(np.ceil(length[-1]*BODY_RANGE[0]),np.floor(length[-1]*BODY_RANGE[1])+1.)
    angles=headings(axis,length,s,width)
    normal=np.column_stack([-np.sin(angles),np.cos(angles)])
    across=np.arange(-np.ceil(width),np.ceil(width)+1)
    xy=measure_at(axis,length,s)[:,None,:]+normal[:,None,:]*across[None,:,None]
    return xy,s,angles,across


def scores(signal, valid, stations, width, label):
    # Restrict both pair members to the same valid source footprint.
    n=np.arange(signal.shape[1])[None,:]
    widths={}
    for limit in THRESHOLDS:
        paint=(signal>=limit)&valid
        low=np.min(np.where(paint,n,signal.shape[1]),axis=1)
        high=np.max(np.where(paint,n,-1),axis=1)
        span=np.maximum(0,high-low+1)
        inside=(n>=low[:,None]) & (n<=high[:,None]) & valid
        gaps=(~paint)&inside
        widths[str(limit)] = dict(
            widths_px=span.tolist(),mean_span_px=float(span.mean()),
            mean_occupied_px=float(paint.sum(axis=1).mean()),
            interior_pale_fraction=float(gaps.sum()/max(1,inside.sum())),
        )
    # Existing branch-break measure uses one source pixel per arc station.
    structure={}
    for limit in (.40,.65):
        track=interruption(signal,valid,width,limit)
        track["strong_fraction"]=float(np.mean(signal[valid]>=limit))
        track["strong_area"]=int((signal[valid]>=limit).sum())
        structure[str(limit)]=track
    return dict(windows=int(len(stations)), name=label, widths=widths, structure=structure)


def simulate(document,mode,signal_sites,source_box,transform,paper,pigment,configure=None):
    d=deepcopy(document)
    poses=d["actions"][1]["points"]
    if mode=="fixed":
        yaw=poses[0][4]
        for p in poses:
            p[4]=yaw
    with Engine(d) as brush:
        brush.apply(d["actions"][0])
        starting_inventory = sha256(brush.hair_states("flat")).hexdigest()
        if configure is not None:
            configure(brush)
        brush.apply(d["actions"][1])
        stats=brush.stats()
        mass=stats["balance_error"]
        assert abs(mass)<4e-6*stats["supplied"]
        tw,th,raw=brush.pixels()
        image=Image.frombytes("RGB",(tw,th),raw)
        signal=contrast(rgb_samples(np.asarray(image),signal_sites),paper,pigment)
        amount=np.asarray(brush.surface("amount")).reshape(th,tw)
        depth=smudges.sample(amount,signal_sites)*d["canvas"]["ground_map"]["paint_unit_um"]
        visible=image.transform(source_box,Image.Transform.AFFINE,transform.ravel().tolist(),
                                Image.Resampling.BILINEAR,fillcolor=tuple(paper.tolist()))
    paint_measure=dict(supplied=stats["supplied"],initial_hair_sha256=starting_inventory,balance=mass,
                       deposited=stats["last_stroke"]["deposited"], displacement=stats["last_stroke"]["displaced_volume"])
    return signal,depth,visible,paint_measure


def pair(archive,series,index,style,mat,relief,configure=None):
    protocol=json.loads(PROTOCOL.read_text())
    group=protocol["group"]=f"Dataset/shape/{series}/{series}"
    sheet=np.asarray(smudges.read_image(archive,group+".png","RGB"))
    params=fit(archive,protocol,sheet)
    width=params["width_px"]
    paint=np.array(params["pigment"])
    paper=np.array(params["paper"])
    scan=source_image(archive,group,index)
    base, axis, length, low=prepared_document(archive,protocol,params,index,sheet)
    factor=protocol["native_units_per_source_pixel"]*protocol["scale"]
    doc=on_ground(base,relief,"cotton")
    for key in ("format","footprint","pose_sampling","bundle_contact","wet_tip_shape",
                "wet_exchange","brush_feed","optical_depth_scale","wet_rework"):
        doc[key]=deepcopy(mat[key])
    doc["canvas"]["ground_map"].update(sample_id=PROFILE,tuft_surface="firm_at_touchdown")
    profile(doc)
    doc["actions"][1],_=taper_stroke(doc["actions"][1],config_of(doc),2,.85)
    # The ferrule follows a tangent measured over half a brush width. The
    # presumed handle positions and pressure schedule are the same in both arms.
    poses=doc["actions"][1]["points"]
    arclength=np.array([p[0] for p in poses])/poses[-1][0]*length[-1]
    yaw=np.rad2deg(headings(axis,length,arclength,width))+90
    for p,theta in zip(poses,yaw,strict=True):
        p[4]=float(theta)
    xy,stations,angles,across=cross_sections(axis,length,width)
    raw=ribs(archive,group,index)
    source=raw[:,:3].reshape(-1,2)*[sheet.shape[1],sheet.shape[0]]
    extracted=raw[:,3:].reshape(-1,2)*scan.size
    affine=np.linalg.lstsq(np.c_[source,np.ones(len(source))],extracted,rcond=None)[0]
    mapped=xy@affine[:2]+affine[-1]
    ref=contrast(rgb_samples(np.asarray(scan),mapped),paper,paint)
    valid=np.isfinite(ref)
    native_sites=(xy-low)*factor
    unmap=np.linalg.inv(np.vstack([affine.T,[0,0,1]]))[:2]
    unmap[:,2]-=low
    # Select a detail at the maximum chord turn within the body using
    # the annotation. The mark appearance and trials play no role here.
    left=headings(axis,length,stations-.5*width,width)
    right=headings(axis,length,stations+.5*width,width)
    turn=np.abs(np.rad2deg(np.angle(np.exp(1j*(right-left)))))
    peak=int(np.argmax(turn))
    patch_center=measure_at(axis,length,stations[[peak]])[0]
    cx,cy=np.rint(patch_center@affine[:2]+affine[-1]).astype(int)
    radius=round(1.10*width)
    patch=(cx-radius,cy-radius,cx+radius,cy+radius)
    observed_width=raw[len(raw)//4:3*len(raw)//4,:3]*[sheet.shape[1],sheet.shape[0]]
    native_source_width=float(np.median(np.linalg.norm(observed_width[:,0]-observed_width[:,2],axis=1)))
    report=dict(series=series,mark=index,style=style,source=group+f"_stroke{index:02}.png",source_crop_wh=list(scan.size),
                native_sheet_wh=[sheet.shape[1],sheet.shape[0]],annotated_body_width_source_px=native_source_width,
                assumed_flat_source_px=width,assumed_flat_mm_at_replay_pitch=width*factor*.05,
                angle_middle_body_p10_p90_spread_degrees=float(np.rad2deg(np.ptp(np.quantile(angles,[.1,.9])))),
                angle_at_start_degrees=float(yaw[0]),bend_crop=list(map(int,patch)),
                bend_crop_arc_fraction=float(stations[peak]/length[-1]),one_width_turn=float(turn[peak]),
                assigned_duration_ms=poses[-1][0],results={})
    report["paper"]=paper.tolist()
    report["fit_color"]=paint.tolist()
    report["source_registration_rms_px"]=float(np.sqrt(np.mean(np.sum(
        (np.c_[source,np.ones(len(source))]@affine-extracted)**2,axis=1))))
    report["source_to_extraction_axis_scales"]=np.linalg.svd(affine[:2],compute_uv=False).tolist()
    report["path"]=dict(follow=poses, same_positions_and_pressures=True)
    report["results"]["scan"]=scores(np.where(valid,ref,0),valid,stations,width,"RealBrush oil")
    images={"scan":scan}
    for mode in ("fixed","follow"):
        pred,depth,images[mode],ledger=simulate(doc,mode,native_sites,scan.size,unmap*factor,paper,paint,configure)
        sample=valid&np.isfinite(pred)
        result=scores(np.where(sample,pred,0),sample,stations,width,mode)
        result["source_width_mae_by_threshold"]={}
        for key,v in result["widths"].items():
            refwidth=report["results"]["scan"]["widths"][key]["widths_px"]
            result["source_width_mae_by_threshold"][key]=float(np.mean(np.abs(np.array(v["widths_px"])-refwidth)))
        result["depth_um_p50_p90_p99"]=np.percentile(depth[sample],[50,90,99]).tolist()
        result["material_exactly_bare_fraction"]=float(np.mean(depth[sample]==0))
        result["paint"]=ledger
        report["results"][mode]=result
    for key in ("supplied", "initial_hair_sha256"):
        assert report["results"]["fixed"]["paint"][key] == report["results"]["follow"]["paint"][key]
    return report,images


def view(output, comparisons, labels=(("scan", "Real oil"), ("fixed", "Fixed ferrule"), ("follow", "Path-following ferrule"))):
    width=max(round(2.2*item[0]["assumed_flat_source_px"]) for item in comparisons)+20
    top=145
    bottom=width+45
    page=Image.new("RGB",(3*width+20,len(comparisons)*(top+bottom)),"#f7f4ed")
    draw=ImageDraw.Draw(page)
    for num,(r,images) in enumerate(comparisons):
        row=num*(top+bottom)
        x0,y0,x1,y1=r["bend_crop"]
        for i,(mode,label) in enumerate(labels):
            x=10+i*width
            im=images[mode]
            draw.text((x,row+4),f"{r['series']}-{r['mark']:02d} / {label}",fill="#253338")
            small=im.copy()
            small.thumbnail((width-9,top-25),Image.Resampling.LANCZOS)
            page.paste(small,(x,row+22))
            tile=Image.new("RGB",(x1-x0,y1-y0),tuple(r["paper"]))
            tile.paste(im,(-x0,-y0))
            page.paste(tile,(x,row+top+23))
            draw.text((x,row+top+4),"Bend detail, source sampling",fill="#253338")
    page.save(output/"turns.png")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive",type=Path,required=True,help="Original Princeton RealBrush.zip")
    p.add_argument("--output",type=Path,required=True,help="Directory for the JSON receipt and comparison image")
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    base=json.loads((ROOT/"studies/artist-flat.json").read_text())
    with np.load(GROUND) as data:
        relief=prepare(data["plain_relief_um"])
    with ZipFile(a.archive) as archive:
        rows=[pair(archive,*mark,base,relief) for mark in MARKS]
    with a.archive.open("rb") as archive:
        digest=file_digest(archive,"sha256").hexdigest()
    view(a.output,rows)
    save(a.output/"turns.json",dict(native=NATIVE_ID,archive_sha256=digest,charge_fraction=.86,
        material_pitch_um=50,peak_pressure=.85,development_marks=[0,1,2,3],
        path_assumption="Author-annotated finished-spine centerline used in place of the unobserved handle. "
                        "Pressure, elapsed motion, ferrule behavior, load and physical width are assumptions. "
                        "Current prepared relief is a proxy for unknown source support. "
                        "The two scans were selected by geometry before simulation.",
        sample_history="Both marks appear in the broad scan census. Oil2-08 also appears in prior "
                       "ground and optical studies. Neither mark was in the Ferrule-turn or Lift-path checks.",
        visual_samples="The original author extraction is shown pixel for pixel in each detail. "
                       "Its coordinate map preserves the sheet scan scale. The simulated detail is registered "
                       "to that map. Visible and pale refer to image contrast.",
        results=[r for r,_ in rows]))
