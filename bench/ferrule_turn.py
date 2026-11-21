"""Separate ferrule orientation, transverse paint quantity and two-color edge loading."""
import argparse
import copy
import io
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from matplotlib import font_manager

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"engine"))
from measurement import brush_inventory
from film_view import FilmView
from orientation import orient_stroke
from track_ground import ROOT, GROUND, OLD, Engine, experiment, fit, gesture, on_ground, prepare_mark, rgb_samples, save, smudges
from track_color import linear, palette_for
from track_ground import transects
from thick_oil_pulls import ribs

OUT = ROOT/"outputs/paint-physics/evidence/ferrule-turn"
EARLIER = OUT.parent/"track-ground"
# Each tuple sets the fraction of the path rotation followed, the fraction of
# the total charge on the outer half, and the side that receives dark paint.
ARMS = {"full": (1,.5,None), "even": (1,.5,None), "half_turn": (.5,.5,None),
        "fixed": (0,.5,None), "outer_load": (1,.75,None), "combined": (.5,.75,None),
        "dark_out": (1,.5,"outer"), "dark_in": (1,.5,"inner"), "half_dark_out": (.5,.5,"outer"),
        "deep_even": (1,.5,None), "deep_full": (1,.5,None), "deep_fixed": (0,.5,None)}
FULL = {"full","deep_full"}
DEEP = {"deep_even","deep_full","deep_fixed"}
MARKS = (6,7,11,17)


def source_image(z, group, mark):
    return Image.open(io.BytesIO(z.read(f"{group}_stroke{mark:02}.png"))).convert("RGB")


def palette(z,p):
    original = json.loads((EARLIER/"blue-film.json").read_text())
    light = original["paints"][original["native_pair"][0]]
    dark_swatches = []
    for mark in p["development"]:
        rgb = np.asarray(source_image(z,p["group"],mark))
        body = rgb[rgb[...,0]<96]
        darkest = body[body[:,2]<=np.quantile(body[:,2],.1)]
        dark_swatches.append(np.median(darkest,axis=0))
    dark_rgb = np.rint(np.median(dark_swatches,axis=0)).astype("uint8")
    # Reuse the previous blue's rates per native depth. Only the opaque limit
    # is estimated for the darker candidate in these development marks.
    rates = np.asarray(json.loads((EARLIER/"color.json").read_text())["calibration"]["band_rates"])
    reflectance = np.array([linear(v) for v in dark_rgb])
    dark = dict(load_color="#"+bytes(dark_rgb).hex(),absorption=(rates*(1-reflectance)**2).tolist(),
                scattering=(2*rates*reflectance).tolist())
    pair = ["bright blue","dark blue"]
    original.update(native_pair=pair,paints=dict(zip(pair,(light,dark))))
    return original, np.array(dark_swatches).tolist()


def charged(doc):
    # The scan has no measured dose. Use the established coupon length and
    # height scales and equal assumed densities to meter native-volume shares.
    config = dict(doc,charge_calibration=dict(mm_per_unit=.2,paint_unit_um=40,
                  base_density_mg_per_mm3=1.5,donor_density_mg_per_mm3=1.5))
    with Engine(config) as brush:
        brush.apply(doc["actions"][0])
        total = brush.weigh()["brushes"]["flat"]["total_mg"]
    return config,total


def study(base, maximum_mg, turn_sign, arm, dark_color):
    doc = copy.deepcopy(base)
    load,stroke = doc["actions"]
    follow,outside_share,dark_side = ARMS[arm]
    stroke,_ = orient_stroke(stroke,doc,follow)
    if arm in FULL:
        return dict(doc,actions=[load,stroke])
    # The initial broadside axis is the positive transverse normal to travel.
    # The dominant bend's outer side is opposite the signed tangent change.
    outer_positive = turn_sign<0
    loads = []
    for positive,interval in ((False,[0,.5]),(True,[.5,1])):
        side = "outer" if positive==outer_positive else "inner"
        action = dict(load,range=interval,mode="topup")
        del action["amount"]
        action["mass_mg"] = .5*maximum_mg*(outside_share if side=="outer" else 1-outside_share)
        if side==dark_side:
            action.update(color=dark_color,tracer=0)
        loads.append(action)
    return dict(doc,actions=[*loads,stroke])


def observation_grid(center,length,width):
    distance = np.linspace(.1,.9,81)*length[-1]
    axis = np.column_stack([np.interp(distance,length,c) for c in center.T])
    dx,dy = np.gradient(axis,axis=0).T
    n = np.column_stack((-dy,dx))/np.hypot(dx,dy)[:,None]
    across = np.arange(-np.ceil(width),np.ceil(width)+1)
    return axis[:,None,:]+across[None,:,None]*n[:,None,:], across


def features(rgb,across,turn_sign):
    visible = rgb[...,0]<224
    dark = (rgb[...,0]<128)&(rgb[...,2]<214)
    indices = np.arange(len(across))
    width = np.where(visible.any(axis=1),
                     np.max(np.where(visible,indices,-1),axis=1)-np.min(np.where(visible,indices,len(across)),axis=1)+1,0)
    outside = across*turn_sign<0
    inside = across*turn_sign>0
    return dict(width_px=width.tolist(),occupied_px=visible.sum(axis=1).tolist(),
                outside_dark=dark[:,outside].mean(axis=1).tolist(),
                inside_dark=dark[:,inside].mean(axis=1).tolist())


def mark_trial(z,p,sheet,params,heights,colors,mark):
    base,center,length,_,_,low = prepare_mark(z,p,params,mark,sheet)
    base,full_mg = charged(on_ground(gesture(base,1,2),heights,"cotton"))
    poses = base["actions"][-1]["points"]
    angle = np.degrees(np.unwrap(np.radians([v[4] for v in poses])))
    turn_sign = np.sign(angle[-1]-angle[0])
    sample,across = observation_grid(center,length,params["width_px"])
    patch = source_image(z,p["group"],mark)
    points = ribs(z,p["group"],mark)
    source = points[:,:3].reshape(-1,2)*[sheet.shape[1],sheet.shape[0]]
    dest = points[:,3:].reshape(-1,2)*patch.size
    affine = np.linalg.lstsq(np.c_[source,np.ones(len(source))],dest,rcond=None)[0]
    mapped = sample@affine[:2]+affine[-1]
    observed = rgb_samples(np.asarray(patch,dtype=float),mapped)
    observed[~np.isfinite(observed)] = 255
    ref = features(observed,across,turn_sign)
    back = np.linalg.inv(np.c_[affine,[0,0,1]])[:,:2]
    back[-1] -= low
    pixel = p["native_units_per_source_pixel"]*p["scale"]
    xy = (sample-low)*pixel
    result = {}
    frames = dict(scan=patch)
    dark_name = colors["native_pair"][1]
    for arm in ARMS:
        doc = study(base,full_mg,turn_sign,arm,colors["paints"][dark_name]["load_color"])
        with Engine(doc) as brush:
            palette_path = OUT/("deep-film.json" if arm in DEEP else "two-blues.json")
            optical = FilmView(brush,palette_path,doc["actions"])
            for a in doc["actions"][:-1]:
                brush.apply(a)
            inventory = brush_inventory(brush,"flat",2)["across"]
            starting = [b["total"]["total_mg"] for b in inventory]
            assert abs(sum(starting)-full_mg*(1 if arm in FULL else .5))<1e-5
            brush.apply(doc["actions"][-1])
            weight = brush.weigh()
            assert max(map(abs,weight["balance_error"].values()))<1e-5
            w,h,raw = optical.pixels()
            image = Image.frombytes("RGB",(w,h),bytes(raw))
            feat = features(rgb_samples(np.asarray(image,dtype=float),xy),across,turn_sign)
            tagged = np.asarray(brush.surface("tracer")).reshape(h,w)
            amount = np.asarray(brush.surface("amount")).reshape(h,w)
            ix,iy = np.floor(xy).astype(int).transpose(2,0,1)
            deposited = amount[iy,ix]
            dark_depth = deposited-tagged[iy,ix]
            side_amounts = {}
            for name,mask in (("outer",turn_sign*across<0),("inner",turn_sign*across>0)):
                side_amounts[name] = dict(mean_depth=float(deposited[:,mask].mean()),
                                          mean_dark_depth=float(dark_depth[:,mask].mean()))
        result[arm] = dict(features=feat,start_halves_mg=starting,
                           start_donor_mg=[b["total"]["donor_mg"] for b in inventory],
                           final_ledger=weight,sampled_depth=side_amounts,
                           body_depth_p50_p99_max=np.percentile(deposited,[50,99,100]).tolist(),
                           mae={k:float(np.mean(np.abs(np.asarray(v)-ref[k]))) for k,v in feat.items()})
        if mark==6:
            frames[arm] = image.transform(patch.size,Image.Transform.AFFINE,(back*pixel).T.ravel().tolist(),
                                          Image.Resampling.BILINEAR,fillcolor="white")
            if arm=="dark_out":
                save(OUT/"edge-loaded-turn.json",doc)
    record = dict(mark=mark,full_mg=full_mg,turn_degrees=float(angle[-1]-angle[0]),scan=ref,trials=result)
    return record,frames


def run(raw):
    p = json.loads(OLD.read_text())
    smudges.ARCHIVE = raw
    with np.load(GROUND) as f:
        heights = f["plain_relief_um"]
    with experiment.archive() as z:
        sheet = np.asarray(smudges.read_image(z,p["group"]+".png","RGB"),dtype=float)
        params = fit(z,p,sheet)
        colors,development = palette(z,p)
        save(OUT/"two-blues.json",colors)
        scans = []
        for i in p["development"]:
            _,center,length,_,_,_ = prepare_mark(z,p,params,i,sheet)
            scans.append(rgb_samples(sheet,transects(center,length,params["width_px"])))
        dark_hex = colors["paints"][colors["native_pair"][1]]["load_color"]
        opaque = list(bytes.fromhex(dark_hex[1:]))
        deep,calibration = palette_for(scans,dict(params,pigment=opaque))
        for swatch in deep["paints"].values():
            swatch["load_color"] = colors["paints"][colors["native_pair"][0]]["load_color"]
        save(OUT/"deep-film.json",deep)
        from finite_film import Material
        paint = Material(deep,*deep["native_pair"])
        lo,hi = 0.,1.
        while paint.rgb(paint.coat([1.]*3,1.,hi))[2]>=214:
            hi *= 2
            if hi>1e6:
                raise ValueError("the dark opaque limit never reaches the chosen blue threshold")
        for _ in range(52):
            mid = (lo+hi)*.5
            if paint.rgb(paint.coat([1.]*3,1.,mid))[2]>=214:
                lo = mid
            else:
                hi = mid
        calibration["depth_for_blue_below_214_on_white"] = hi
        rows = []
        for mark in MARKS:
            row,frames = mark_trial(z,p,sheet,params,heights,colors,mark)
            rows.append(row)
            if mark==6:
                show(frames)
    save(OUT/"turns.json",dict(development_rgb=development,deep_film=calibration,arms=ARMS,rows=rows))


def show(frames):
    panels = [("scan","Real oil · 06"),("even","Even half charge"),("half_turn","Half the turn"),
              ("outer_load","75% on outer side"),("dark_out","Dark blue on outer side"),("dark_in","Dark blue on inner side"),
              ("fixed","Fixed ferrule"),("deep_even","One blue · deeper opaque limit"),("deep_fixed","Deeper limit · fixed ferrule")]
    w,h = frames["scan"].size
    plate = Image.new("RGB",(3*(w+12)+12,3*(h+47)+12),"#f9f8f3")
    draw = ImageDraw.Draw(plate)
    font = ImageFont.truetype(font_manager.findfont("DejaVu Sans"),21)
    for i,(key,label) in enumerate(panels):
        x,y = 12+(w+12)*(i%3),10+(h+47)*(i//3)
        draw.text((x,y),label,font=font,fill="#233c40")
        plate.paste(frames[key],(x,y+31))
    plate.save(OUT/"Turn-and-load.png")


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    run(parser.parse_args().archive)
