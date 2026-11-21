"""Compare local hiding with a plane of equal paint volume over successive coats."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from prepared_ground import GESTURE, geometry
from wet_tile import Engine, ROOT, baseline, save
from engine import ENGINE_ID, NATIVE_ID, encode
from backings import neutral, observe, response
from finite_film import FILM_ID, Material, PHYSICAL_UNIT
from material_grid import regrid

OUT = ROOT / "outputs/paint-physics/evidence/brush-hiding"
BRUCE = ROOT / "outputs/flat-oil-contact-film/evidence/optical-lift/measured-hiding.json"
PFUND = "https://zenodo.org/records/2331438/files/article.pdf"
WINDOW = (64, 45, 110, 22)
DARK, LIGHT = .053, .75
OFFSETS = (0, 4, -4, 2, -2, 4, -4, 2, -2)


def palette():
    source = json.loads(BRUCE.read_text())
    paints, checks = {}, []
    for row in source["records"]:
        name = row["formulation"]
        if name not in ("5B", "2D"):
            continue
        fit = row["results"]["two_flux"]
        opaque, rate = fit["parameters"]
        gray = neutral(opaque)
        paints[name] = dict(absorption=[rate * (1 - opaque)**2] * 3,
                            scattering=[2 * rate * opaque] * 3, load_color="#" + f"{gray:02x}" * 3)
        checks.append((name, row["held_depth_um"], row["held_observed"], fit["predictions"]))
    data = dict(format="bristle-finite-paint/1", coefficient_unit=PHYSICAL_UNIT, basis="linear-sRGB",
                native_pair=["5B","2D"], paints=paints, spectrum_to_linear_srgb=np.eye(3).tolist(),
                backings=dict(white=[LIGHT]*3,black=[DARK]*3),
                source=source["source"], description="Neutral luminance equivalents of two dried coatings. Hue and wet optics unmeasured.")
    tested = []
    for name, depths, observed, expected in checks:
        paint = Material(data, "5B", "2D")
        predictions = [paint.coat([DARK]*3, int(name=="5B"), d)[0] /
                       paint.coat([LIGHT]*3, int(name=="5B"), d)[0] for d in depths]
        np.testing.assert_allclose(predictions, expected, atol=1e-12, rtol=0)
        tested.append(dict(paint=name,held_depth_um=depths,observed=observed,predicted=predictions,
                           rmse=float(np.mean(np.square(np.subtract(predictions,observed)))**.5)))
    return data, tested


def pfund_panels():
    # Pfund, printed page 680. A US liquid gallon contains 231 cubic inches.
    volume_um = 231 / 144 * 25400
    records = []
    for formulation, coats, panel, wedge in (("Heavily leaded ZnO",6,225,256),
            ("Less heavily leaded ZnO",7,204,213),("Pure ZnO",9,150,150)):
        records.append(dict(paint=formulation,coats=coats,panel_ft2_per_gal=panel,wedge_ft2_per_gal=wedge,
                            consumed_um=volume_um/panel,wedge_um=volume_um/wedge,
                            equivalent_um_per_coat=volume_um/(panel*coats)))
    return records


def coat_images(paint, depth):
    # One untagged constituent throughout. Cache each unique depth to keep the
    # nonuniform image and the equal-volume slab on the same finite-film solver.
    unique, inverse = np.unique(depth.flatten(),return_inverse=True)
    values = np.array([[paint.coat([g]*3,0,d)[0] for g in (DARK,LIGHT)] for d in unique])
    return values[inverse].reshape((*depth.shape,2))


def per_pass(paint, brush, crop, unit, factor):
    _, _, w, h = crop
    depth = np.array(brush.surface("amount",crop),dtype=float).reshape(h,w)*unit
    colors = coat_images(paint,depth)
    ratio = colors[...,0]/colors[...,1]
    slab = coat_images(paint,np.array([depth.mean()]))[0]
    target = coat_images(paint,depth * (100/depth.mean()))
    pooled = colors.reshape(h//factor,factor,w//factor,factor,2).mean(axis=(1,3))
    return dict(fraction_below_98_at_100um=float(np.mean(target[...,0]/target[...,1]<.98)),
                fraction_below_98_on_50um_grid=float(np.mean(pooled[...,0]/pooled[...,1]<.98)),
                mean_um=float(depth.mean()),p10_um=float(np.quantile(depth,.1)),
                bare_fraction=float(np.mean(depth==0)),dark_over_light_ratio=float(colors[...,0].mean()/colors[...,1].mean()),
                uniform_ratio=float(slab[0]/slab[1]),fraction_below_98=float(np.mean(ratio<.98)),
                p10_ratio=float(np.quantile(ratio,.1)))


def replay(support, shifts, data, export=None, *, let_set=True, recharge=True, make_images=True, factor=1):
    doc = dict(geometry(baseline(),support),wet_tip_shape="exterior_fraction")
    doc.pop("leveling")
    g = doc["canvas"]["ground_map"]
    unit = g["paint_unit_um"]
    # This flat keeps its deformation, each coat receives a reproducible charge.
    load = dict(doc["actions"][3],color=data["paints"]["2D"]["load_color"],tracer=0)
    actions = []
    for i,dy in enumerate(shifts):
        if i and let_set:
            actions.append(dict(op="wait",seconds=13*doc["open_seconds"]))
        points = [[t,x,y+dy,p,r] for t,x,y,p,r in GESTURE["points"]]
        if not i or recharge:
            actions.append(load)
        actions.append(dict(GESTURE,points=points))
    doc = regrid(dict(doc,actions=actions),doc["canvas"]["pixels_per_unit"]*factor)
    if export:
        export.write_text(json.dumps(doc)+"\n")
    paint = Material(data,"5B","2D")
    stages = []
    images = {}
    with Engine(doc) as brush:
        for a in doc["actions"]:
            brush.apply(a)
            if a["op"] != "stroke":
                continue
            count = len(stages)+1
            values = per_pass(paint,brush,tuple(v*factor for v in WINDOW),unit,factor)
            stats = brush.stats()
            assert abs(stats["balance_error"]) < 3e-5*stats["supplied"]
            stages.append(dict(coat=count,held_native=stats["brushes"]["flat"]["load"],
                               supplied_native=stats["supplied"],wiped_native=stats["wiped"],
                               canvas_native=stats["on_paper"],gross_pickup_native=stats["last_stroke"]["picked_up"],
                               gross_deposit_native=stats["last_stroke"]["deposited"],**values))
            if make_images and count in (1,6,9):
                depth = np.asarray(brush.surface("amount")).reshape(brush.height,brush.width)*unit
                colors = coat_images(paint,depth)
                y,x = np.indices(depth.shape)
                # Same underlying physical film, displayed over a black cross on a light card.
                linear = np.where((abs(x-120)<7)|(abs(y-56)<6),colors[...,0],colors[...,1])
                rgb = np.round(255*np.where(linear<=.0031308,12.92*linear,
                               1.055*np.maximum(0,linear)**(1/2.4)-.055)).astype("uint8")
                left,top,w,h = WINDOW
                patch = colors[top:top+h,left:left+w]
                visible = patch[...,0]/patch[...,1] < .98
                diagnostic = np.where(visible[...,None],[131,66,24],[239,237,229]).astype("uint8")
                images[count] = Image.fromarray(rgb), Image.fromarray(diagnostic)
    return stages,images,doc


def main(export):
    OUT.mkdir(parents=True,exist_ok=True)
    data,checks = palette()
    save(OUT/"dry-neutral.json",data)
    rows = []
    plate = Image.new("RGB",(3*258,4*184),"#faf8f4")
    pen = ImageDraw.Draw(plate)
    for support in ("smooth","prepared"):
        for offset in (False,True):
            mode = "staggered" if offset else "same path"
            shifts = OFFSETS if offset else (0,)*9
            stages, images, doc = replay(support,shifts,data,export if support=="prepared" and offset else None)
            if support=="prepared" and offset:
                prepared_staggered=doc
            row=len(rows)
            for j,i in enumerate((1,6,9)):
                x,y=j*258,row*184
                pen.text((x+2,y+2),f"{support.capitalize()} / {mode} / coat {i}",fill="black")
                card,diagnostic = images[i]
                plate.paste(card,(x+1,y+20))
                left,top,w,h = WINDOW
                pen.text((x+2,y+134),"Native detail",fill="black")
                pen.text((x+128,y+134),f"Below 0.98    {stages[i-1]['fraction_below_98']:.0%}",fill="black")
                plate.paste(card.crop((left,top,left+w,top+h)),(x+2,y+151))
                plate.paste(diagnostic,(x+128,y+151))
            rows.append(dict(support=support,mode=mode,shifts_pixels=shifts,coats=stages))
    plate.save(OUT/"Black-cross.png")
    # Test whether changing path also helps when the agent goes straight back
    # into the wet stroke or uses the stock remaining in the brush.
    handling = []
    for let_set,recharge in ((True,True),(False,True),(True,False),(False,False)):
        for offset in (False,True):
            mode = "staggered" if offset else "same path"
            if let_set and recharge:
                record = next(r for r in rows if r["support"]=="prepared" and r["mode"]==mode)
                stages = record["coats"][:3]
            else:
                shifts = OFFSETS[:3] if offset else (0,)*3
                stages,_,_ = replay("prepared",shifts,data,let_set=let_set,recharge=recharge,make_images=False)
            handling.append(dict(mode=mode,let_set=let_set,recharge=recharge,passes=stages))

    fine = []
    for mode,shifts in (("same path",(0,)*9),("staggered",OFFSETS)):
        stages,_,_ = replay("prepared",shifts,data,make_images=False,factor=2)
        fine.append(dict(mode=mode,pitch_um=25,coats=stages))
    encoded = encode(data).encode()
    obs = observe(prepared_staggered,crop=WINDOW,film_palette=encoded)
    photometry = {}
    for key in ("linear","quantized_preview"):
        ratios,remaining = response(obs)
        photometry[key] = dict(fraction_below_98=float(np.mean(np.asarray(ratios)<.98)),
                               mean_backing_difference=float(np.mean(remaining,dtype=float)))
        if key=="linear":
            for arm in obs["arms"].values():
                del arm["coated_luminance"]
    photometry.update(film_model_sha256=FILM_ID,palette_sha256=hashlib.sha256(encoded).hexdigest(),
                      material_sha256=obs["state"])
    save(OUT/"comparison.json",dict(engine=ENGINE_ID,kernel=NATIVE_ID,window_xywh=WINDOW,
         pfund_source=PFUND,pfund_pdf_sha256="b99c794007a788231f659b2001458d5a77b86cf07273ee9a63eb307205ef7b01",
         physical_panels=pfund_panels(),luminance_controls=checks,studies=rows,handling=handling,fine_prepared=fine,public_backings=photometry))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export",type=Path,help="save the nine-coat staggered prepared-panel study")
    main(parser.parse_args().export)
