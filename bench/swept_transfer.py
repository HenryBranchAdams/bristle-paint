"""Check moving-footprint integration independently of updates to the paint reservoirs."""
import argparse
import ctypes
import json
from pathlib import Path
from time import perf_counter
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageDraw

from contact_sampling import BASE, OUT as PRIOR, regions, signature, transect_grid
from ground_coupon import GROUND, on_ground
from lift_inputs import rgb_samples
from loaded_body import frame
from matched_receiver import OUT as WIDTHS, Pair, experiment, pair_docs, smudges, wider
from oil_setup import run as operating_check
from prepared_ground import prepare
from relief_displacement import kernel
from rework_trials import NATIVE_ID, ROOT, save

OUT = PRIOR.parent / "swept-transfer"
ARMS = {
    "original": ("cell_integral", "coated_contact"),
    "swept": ("swept_cell_integral", "coated_contact"),
    "integrated pickup": ("cell_integral", "integrated_coated_contact"),
    "both": ("swept_cell_integral", "integrated_coated_contact"),
}


def coupons():
    line = Path(__file__).with_name("contact_line.cpp").read_text()
    with kernel(line + Path(__file__).with_suffix(".cpp").read_text()) as lib:
        integer, real = ctypes.c_int, ctypes.c_double
        ptr = ctypes.POINTER(real)
        lib.trial_moving_line.argtypes = [integer, integer, real, real, integer, ptr]
        lib.trial_wet_line.argtypes = [integer, integer, real, integer, integer, ptr]
        lib.trial_moving_line.restype = lib.trial_wet_line.restype = None
        dry, wet = [], []
        for grid in (1, 2, 4, 8):
            for step in (.78, .195, .04875):
                for mode in (1, 2):
                    for offset in (0., .37/grid):
                        values = (real*6)()
                        for hairs in (1, 2):
                            lib.trial_moving_line(grid,hairs,step,offset,mode,values)
                            mean, cv, span, supplied, deposit, donor = values
                            np.testing.assert_allclose([supplied,donor],deposit,rtol=6e-5)
                            if mode == 2 and grid in (4, 8) and step == .78:
                                assert cv < (.003 if grid == 4 else .005)
                            if hairs == 1:
                                single = mean
                            else:
                                np.testing.assert_allclose(mean, 2*single, rtol=5e-6)
                            dry.append(dict(grid=grid,step=step,mode=mode,phase=offset,hairs=hairs,
                                            mean=mean,cv=cv,span=span,supplied=supplied,deposit=deposit))
                    for hairs in (1, 2):
                        for reverse in (0, 1):
                            values = (real*6)()
                            lib.trial_wet_line(grid,hairs,step,mode,reverse,values)
                            pickup, print_, held, tag_error, volume_error, exchanges = values
                            assert abs(tag_error)<2e-5 and abs(volume_error)<1e-4
                            assert pickup>0 and print_>0 and held>0
                            wet.append(dict(grid=grid,step=step,mode=mode,hairs=hairs,reverse=reverse,pickup=pickup,
                                            downstream=print_,brush=held,tag_error=tag_error,volume_error=volume_error,
                                            exchange_events=int(exchanges)))
    save(OUT/"coupons.json", dict(kernel=NATIVE_ID,dry=dry,wet=wet))


def crossings(archive):
    smudges.ARCHIVE=archive
    fit = experiment.fitted()
    multiplier = json.loads((WIDTHS/"matched-receiver.json").read_text())["width_multiplier"]
    with np.load(GROUND) as ground:
        relief = prepare(ground["plain_relief_um"])
    plate = Image.new("RGB", (len(ARMS)*250+250,430), "white")
    draw = ImageDraw.Draw(plate)
    rows = []
    with ZipFile(archive) as z:
        for mark,grid in ((14,4),(18,2),(24,2)):
            pair = Pair(z,mark,fit["source_widths"])
            if mark == 14:
                doc = json.loads(BASE.read_text())
            else:
                _, base = pair_docs(pair,fit,grid)
                doc = wider(base,multiplier)
                doc["wet_rework"].update(squeeze_depth={"by_brush":{"receiver":.25}}, squeeze_routing="pressure")
            doc = on_ground(doc,relief,"cotton")
            doc.update(format="bristle-paint/2", optical_depth_scale=2.)
            scan = smudges.read_image(z,pair.name+".png","RGB")
            masks = [np.asarray(smudges.read_image(z,pair.name+s,"L"))<128 for s in ("_frontmask.png","_backmask.png")]
            crop, mask = regions(doc,scan,*masks)
            pts = np.array(doc["actions"][-1]["points"])
            xy,valid = transect_grid(mask["entry"],(pts[-1,1:3]-pts[0,1:3])*np.array(scan.size)/crop[2:])
            views = [("Physical oil",scan)]
            for label,(mode,exchange) in ARMS.items():
                tic = perf_counter()
                row, im = frame(dict(doc,footprint=mode,wet_exchange=exchange),scan,mask,crop)
                row.update(mark=mark,grid=grid,mode=mode,exchange=exchange,arm=label,seconds=perf_counter()-tic)
                row["entry_tracks"]=signature(rgb_samples(np.asarray(im,dtype=float),xy),valid)
                rows.append(row)
                views.append((label.capitalize(),im))
            if mark == 14:
                for i,(label,view) in enumerate(views):
                    x=i*250+5
                    draw.text((x,5),label,fill="black")
                    thumb=view.copy()
                    thumb.thumbnail((236,240))
                    plate.paste(thumb,(x,24))
                    draw.text((x,276),"Entry at original scan sampling",fill="black")
                    plate.paste(view.crop((417,173,653,301)),(x,296))
    plate.save(OUT/"Crossing.png")
    save(OUT/"crossings.json",dict(kernel=NATIVE_ID,rows=rows))


def artist():
    starter=json.loads((ROOT/"studies/artist-oil.json").read_text())
    rows={}
    for label,(mode,exchange) in ARMS.items():
        doc=dict(starter,footprint=mode,wet_exchange=exchange)
        start=perf_counter()
        seq=operating_check("two prints",doc)
        rows[label]=dict(sequence=seq,render_and_measure_seconds=perf_counter()-start)
    wipe=operating_check("wipe after crossing",dict(starter,footprint=ARMS["both"][0],wet_exchange=ARMS["both"][1]))
    assert wipe["strokes"][-1]["donor_in_prints"]==[0,0]
    save(OUT/"artist.json",dict(kernel=NATIVE_ID,modes=rows,wiped=wipe))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("check",choices=("coupons","crossings","artist"))
    parser.add_argument("--archive",type=Path)
    args=parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    if args.check=="coupons": coupons()
    elif args.check=="artist": artist()
    elif args.archive: crossings(args.archive)
    else: parser.error("crossings requires --archive")
