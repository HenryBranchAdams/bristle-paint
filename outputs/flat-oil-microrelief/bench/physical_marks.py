"""Replay the registered photos on their existing support and on a fixed, hypothetical measured weave."""
import argparse
import hashlib
import json
import sys
import zipfile

import numpy as np
from replays import EVIDENCE, GROUND, ROOT, apply_mode, coupons, engine, save
from pack_ground import attach

sys.path.insert(1,str(ROOT.parent/"flat-oil-transfer/bench"))
import swipes
sys.path.insert(1,str(ROOT.parent/"bristle-paint-v4/analysis"))
from measure_lift import checked_sources
from measure_edge import edge_reading


def document(study, width, mode):
    study = apply_mode(study,mode)
    if mode == "unmapped":
        return study
    canvas = study["canvas"]
    scale = canvas.get("pixels_per_unit",1)
    # This physical mapping is a sensitivity assumption, shared by both rules.
    # The source images establish width in brush units only.
    mm = 15./width
    extents = [canvas[k]*mm/scale for k in ("width","height")]
    nx,ny = [round(v/.05) for v in extents]
    with np.load(GROUND/"evidence/cotton-grounds.npz") as src:
        tile = src["plain_relief_um"]
    def reflect(n,length):
        a = np.arange(n) % (2*length)
        return np.minimum(a,2*length-a-1)
    z = tile[np.ix_(reflect(ny,tile.shape[0]),reflect(nx,tile.shape[1]))]
    study = attach(study,z,"cotton weave sensitivity control, 15 mm assumed ferrule",
                   (extents[0]/nx,extents[1]/ny),mm,0.,500.,40.)
    study["leveling"] = dict(study["leveling"],curvature="graph",depth_to_length=40./(1000*mm),
                             step_control="face_mobility")
    return apply_mode(study,mode)


def smudge(index, mode, scale, folder):
    archive=swipes.smudges.ARCHIVE
    if hashlib.sha256(archive.read_bytes()).hexdigest() != swipes.smudges.EXPECTED_ARCHIVE:
        raise ValueError("RealBrush archive digest differs")
    with zipfile.ZipFile(archive) as f:
        swipe=swipes.Swipe(f,index)
    doc=document(swipe.gesture(scale,.85,.85),swipe.width,mode)
    with engine.Engine(doc) as brush:
        image=lambda:swipes.smudges.raster(brush,swipe.rect,scale)
        bare=image()
        for action in doc["actions"][:2]:
            brush.apply(action)
        ribbon=image()
        strength=np.percentile(abs(ribbon-bare).max(axis=2)[swipe.mask],90)
        brush.apply(doc["actions"][2])
        final=image()
        transfer=brush.stats()["tracer"]
    field=swipes.smudges.sample(swipes.smudges.signal(final,ribbon,strength),swipe.xy)
    field[swipe.donor]=np.nan
    photo=swipe.observed
    observed=swipes.smudges.measurements(photo,swipe.distance)
    predicted=swipes.smudges.measurements(field,swipe.distance)
    stem=f"swipe-{index:02d}-{scale}x-{mode}"
    np.savez_compressed(folder/(stem+".npz"),measured=photo.astype("<f4"),predicted=field.astype("<f4"),
                        distance=swipe.distance,across=swipes.smudges.ACROSS)
    save(folder/(stem+".json"),dict(kernel=engine.NATIVE_ID,mode=mode,mark=index,scale=scale,
         measured_width=observed["near"]["occupied_width"]["0.12"],width=predicted["near"]["occupied_width"]["0.12"],
         near_error=swipes.smudges.profile_errors(photo,field,swipe.distance)["near"],
         source_error=swipe.source_error(swipes.smudges.signal(ribbon,bare,strength)),donor=transfer))


def lift(speed,mode,folder):
    fixture=ROOT.parent/"bristle-paint-v4"
    checked_sources(fixture/"evidence")
    name=("wet" if speed=="slow" else "quick")+"-crossing-canvas"
    study=json.loads((fixture/"studies"/(name+".json")).read_text())
    study["leveling"]=json.loads((ROOT/"agent/studies/ridge-crossing.json").read_text())["leveling"]
    doc=document(study,study["brushes"]["flat"],mode)
    path=folder/f"lift-{speed}-{mode}.png"
    with engine.Engine(doc) as brush:
        for action in doc["actions"]:
            brush.apply(action)
        path.write_bytes(engine.png(brush.pixels()))
        audit=coupons.audit(brush)
    profiles={}
    for case in ("filmed_oil","bizarro","after"):
        data=edge_reading(fixture/"evidence",case,path if case=="after" else None,quick=speed=="quick",cutoff=.15)
        rows=data["profiles"]
        profiles[case]=dict(eligible=len(rows),dark_rim=sum(row["difference_pp"]>=10 for row in rows),
                            median_rim_contrast_pp=data["median_difference_pp"])
    save(path.with_suffix(".json"),dict(kernel=engine.NATIVE_ID,mode=mode,speed=speed,readings=profiles,audit=audit))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("fixture",choices=["slow","quick","8","11"])
    p.add_argument("mode",choices=["unmapped","cell","source_area","source_tip"])
    p.add_argument("--scale",type=int,choices=[1,2],default=1)
    a=p.parse_args()
    folder=EVIDENCE/"physical"
    folder.mkdir(parents=True,exist_ok=True)
    if a.fixture.isdigit():
        smudge(int(a.fixture),a.mode,a.scale,folder)
    else:
        if a.scale!=1:
            p.error("film registration is at the original image scale")
        lift(a.fixture,a.mode,folder)
