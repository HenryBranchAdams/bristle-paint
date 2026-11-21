"""Follow a picked-up exterior coat into two prints and isolate the film pinning law."""
import argparse
import ctypes as ct
import hashlib
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageDraw

from live_squeeze import EVENT
from prepared_ground import geometry
from relief_displacement import kernel
from rework_trials import Engine, NATIVE_ID, ROOT, save
from support_handoff import PRINTS, bind_handoff, blue_source, check_ledger, motion
from engine import TRANSFER_KINDS

OUT = ROOT / "outputs/paint-physics/evidence/coat-release"
MODES = ("original", "remove hair cutoff", "remove local threshold", "remove both", "distributed depth", "mean clipped coat", "spatial clipped coat")


def benchmark_kernel():
    # Both cutoffs independently disable a release from the sliding flank.
    # For a heterogeneous exponential thickness H with mean h, the fraction
    # of coating volume above a pinning depth g is E[(H-g)+]/E[H] = exp(-g/h).
    subs = [
        ('#include "footprint.hpp"', '#include "footprint.hpp"\n'+Path(__file__).with_name("coat_contact.hpp").read_text()),
        ("if (integrate_footprint || !contact_ground.limits.empty()) {",
         "if (release_trial==6 || integrate_footprint || !contact_ground.limits.empty()) {"),
        ("                if (shape <= 0 && pickup_shape <= 0 && sheet <= 0 && coating <= 0)",
         "                float full_coating = coating;\n                if (shape <= 0 && pickup_shape <= 0 && sheet <= 0 && coating <= 0)"),
        ("struct Tables {", "static int release_trial=0; static float coat_tip_step=.78f; static double coat_pose_step=.72;\nstruct Tables {"),
        ("ceil(sweep / .72)", "ceil(sweep / coat_pose_step)"),
        ("ceil(travel / .78f)", "ceil(travel / coat_tip_step)"),
        ("film_head > .018f ?", "(release_trial==1 || release_trial>=3 ? film_head>0 : film_head>.018f) ?"),
        ("unit(1.f - gap / film_head);",
         "trial_mobile_share(release_trial,gap,film_head,flank_area,rx,ry,pitch,integrate_footprint,"
         "flank_flux,flank_norm,cell_area,full_coating);")]
    handoff = (Path(__file__).with_name("brush_exchange.cpp")).read_text().split(
        '#include "../engine/src/bristle.cpp"', 1)[1]
    return kernel(handoff+Path(__file__).with_name('coat_area.cpp').read_text()+'\nextern "C" void set_release_trial(int mode){release_trial=mode;}',subs)


def print_coat(clean, action):
    amounts = np.zeros((3,len(TRANSFER_KINDS)))
    # Enter, travel across clean ground, then the commanded release ramp.
    times = [action["points"][1][0], action["points"][-2][0]]
    def trace(data):
        ev = np.frombuffer(data, dtype=EVENT)
        phase = np.searchsorted(times,ev["ms"],side="left")
        np.add.at(amounts, (phase,ev["kind"]), ev["donor"])
    before = clean.canvas_amount()
    clean.apply(action, transfer_sink=trace)
    retained, error = check_ledger(clean)
    net = clean.canvas_amount()-before
    np.testing.assert_allclose(amounts[:,1:].sum()-amounts[:,0].sum(),net,rtol=2e-5,atol=1e-5)
    return dict(net=net,retained=retained,phase_channels=amounts.tolist(),balance_error=error)


def prints(lib, doc):
    smooth = geometry(doc,"smooth",large=True)
    rows, images = [], {}
    for label, amount in (("light",.20),("loaded",.95),("blank",0)):
        lib.set_release_trial(0)
        film,_ = blue_source(doc,amount) if amount else (np.zeros((300,600),np.float32),None)
        with Engine(doc) as source:
            assert lib.trial_seed_wet_blue(source.handle,film.ctypes.data_as(ct.POINTER(ct.c_float)),film.size,0x22499b)
            source.tracer_in_use=True
            source.apply(motion(60,150))
            source_state = source.hair_states("flat")
            initial,error = check_ledger(source)
            for mode,name in enumerate(MODES):
                lib.set_release_trial(mode)
                with Engine(smooth) as clean:
                    assert lib.trial_import_receiver(clean.handle,source.handle,clean.brushes["flat"])
                    clean.tracer_in_use=True
                    np.testing.assert_array_equal(clean.hair_states("flat"),source_state)
                    pair = [print_coat(clean,a) for a in doc["actions"][5:7]]
                    np.testing.assert_allclose(sum(p["net"] for p in pair)+pair[-1]["retained"],initial,atol=2e-5)
                    if not amount: assert all(p["net"]==0 for p in pair)
                    w,h,rgb=clean.pixels(PRINTS)
                    images[label,name]=Image.frombytes("RGB",(w,h),rgb)
                    rows.append(dict(donor=label,mode=name,held=initial,prints=pair,
                                     input_hairs_sha256=hashlib.sha256(source_state).hexdigest(),
                                     rgb_sha256=hashlib.sha256(rgb).hexdigest()))
    for label in ("light","loaded","blank"):
        group=[r for r in rows if r["donor"]==label]
        assert group[0]["prints"]==group[1]["prints"] and group[0]["rgb_sha256"]==group[1]["rgb_sha256"]
    plate=Image.new("RGB",(3*360, 2*138+22),"white")
    draw=ImageDraw.Draw(plate)
    for j,name in enumerate(("original","distributed depth","spatial clipped coat")):
        draw.text((8+j*360,4),name.capitalize(),fill="black")
        for i,label in enumerate(("loaded","light")):
            x,y=8+j*360,23+i*138
            draw.text((x,y),label.capitalize()+" donor, two clean prints",fill="black")
            plate.paste(images[label,name],(x,y+17))
    OUT.mkdir(parents=True,exist_ok=True)
    plate.save(OUT/"Coat-prints.png")
    save(OUT/"prints.json",dict(kernel=NATIVE_ID,channels=TRANSFER_KINDS,
                                phases=["entry","body","lift"],rows=rows))


def scans(lib, archive, starter, detail=False):
    # Each gesture uses the registered paths from the archived smudge study
    # and the active starter's feed, exchange, optics and working depths.
    from matched_receiver import smudges
    from ground_coupon import GROUND,on_ground
    from prepared_ground import prepare
    with np.load(GROUND) as src:
        relief=prepare(src["plain_relief_um"].astype(float))
    rows=[]
    plate = Image.new("RGB",(4*185,2*326),"white") if detail else None
    with tempfile.TemporaryDirectory() as folder, ZipFile(archive) as z:
        args=SimpleNamespace(geometry=.5,scale=2,calibrated=True,color="#2638af",release_widths=0,out=Path(folder))
        args.scale = 4 if detail else 2
        for n in ((4,8) if detail else range(12)):
            stem = smudges.FOLDER+f"smudge{n}"
            if detail:
                photo = smudges.read_image(z,stem+".png","RGB")
                geom = smudges.path_geometry(smudges.read_ribs(z,stem)[1],photo.size)
                donor = np.asarray(smudges.read_image(z,stem+"_backmask.png","L")) < 128
                distance,xy,_,_ = smudges.grid(geom,donor)
                cx,cy = xy[np.argmin(abs(distance-.50)),len(smudges.ACROSS)//2].round().astype(int)
                crop=(cx-84,cy-54,cx+84,cy+54)
                def panel(i,label,im):
                    x,y=185*i+4,(0 if n==4 else 326)
                    thumb=im.copy()
                    thumb.thumbnail((170,179))
                    draw=ImageDraw.Draw(plate)
                    draw.text((x,y+4),f"{n:02d} / {label}",fill="black")
                    plate.paste(thumb,(x,y+22))
                    plate.paste(im.crop(crop),(x,y+210))
                panel(0,"Oil scan",photo)
            mark_rows=[]
            for mode in ((0,4,6) if detail else (0,4,5,6)):
                saved = []
                def receiver(doc):
                    study=on_ground(doc,relief,"cotton")
                    for key in ("format","brush_feed","wet_exchange","wet_rework","footprint","optical_depth_scale"):
                        study[key]=starter[key]
                    lib.set_release_trial(0)
                    brush=Engine(study)
                    apply=brush.apply
                    def stage(action):
                        lib.set_release_trial(mode if action.get("brush")=="1" else 0)
                        return apply(action)
                    if detail:
                        pixels=brush.pixels
                        def capture(crop):
                            result=pixels(crop)
                            saved[:] = [Image.frombytes("RGB",result[:2],result[2])]
                            return result
                        brush.pixels=capture
                    brush.apply=stage
                    return brush
                row=smudges.case(n,z,args,receiver)
                if detail:
                    assert saved[0].width >= photo.width and saved[0].height >= photo.height
                    aligned=saved[0].resize(photo.size,Image.Resampling.BOX)
                    panel({0:1,4:2,6:3}[mode],MODES[mode],aligned)
                with np.load(args.out/f"smudge{n}"/"profiles.npz") as profiles:
                    near=(profiles["distance"]>=.125)&(profiles["distance"]<=1)
                    errors={}
                    for name,band in (("center",abs(profiles["across"])<=.25),
                                      ("edge",abs(profiles["across"])>=.40)):
                        observed=profiles["reference"][near][:,band]
                        predicted=profiles["simulation"][near][:,band]
                        errors[name]=float(np.nanmean(predicted-observed))
                mark_rows.append(dict(mark=n,mode=MODES[mode],errors=row["film_errors"],signed_signal=errors,
                                 observed=row["reference"],predicted=row["simulation"],
                                 donor_strength=row["optics_normalizer"]))
            assert all(r["donor_strength"] == mark_rows[0]["donor_strength"] for r in mark_rows)
            rows.extend(mark_rows)
    OUT.mkdir(parents=True,exist_ok=True)
    save(OUT/("scan-details.json" if detail else "smudges.json"),dict(kernel=NATIVE_ID,
         geometry=args.geometry, material_scale=args.scale,rows=rows))
    if detail:
        plate.save(OUT/"Oil-smudges.png")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive",type=Path)
    parser.add_argument("--detail",action="store_true")
    args=parser.parse_args()
    starter=json.loads((ROOT/"studies/artist-oil.json").read_text())
    doc=dict(starter,open_seconds=86400)
    doc.pop("leveling")
    with benchmark_kernel() as lib:
        bind_handoff(lib)
        lib.set_release_trial.argtypes=[ct.c_int]
        lib.set_release_trial.restype=None
        if args.archive: scans(lib,args.archive,starter,args.detail)
        else: prints(lib,doc)


if __name__=="__main__":
    main()
