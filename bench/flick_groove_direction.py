"""Measure the directions of visible texture in the fourth filmed and simulated oil flick."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from filmed_paths import frame, movie, observe, setup
from flick_closeup import FULL, design, sample
from flick_registration import FOURTH, OUT as REGISTERED
from pressed_flank import path
from prepared_ground import geometry
from surface_light import LIGHTS
from support_handoff import surface
from flick_sections import OUT, gaussian
from live_squeeze import EVENT
from wet_tile import Engine, NATIVE_ID, save


def blur(image, sigma):
    horizontal = np.apply_along_axis(gaussian, 1, image, sigma)
    return np.apply_along_axis(gaussian, 0, horizontal, sigma)


def directions(image, mask, sigma):
    # Spatial scales and derivatives are in moving-shot pixels in every view.
    residual = blur(image, sigma) - blur(image, 4.)
    dy, dx = np.gradient(residual)
    gradients = np.stack((dx[mask],dy[mask]),axis=1)
    eigenvalues, axes = np.linalg.eigh(gradients.T @ gradients / len(gradients))
    if eigenvalues.sum() < 1e-18:
        return dict(tangent_deg_from_down=None, off_axis_fraction=None, gradient_rms=0.)
    tangent = axes[:,0]
    if tangent[1] < 0:
        tangent = -tangent
    return dict(tangent_deg_from_down=float(np.degrees(np.arctan2(*tangent))),
                off_axis_fraction=float(eigenvalues[0]/eigenvalues.sum()),
                gradient_rms=float(np.sqrt(eigenvalues.sum())))


BLANK_BOXES = ((117,43,153,79),(102,117,138,153))
LUMA = np.array([.2126,.7152,.0722])


def bare_contrast(rgb):
    luma = rgb @ LUMA
    dy, dx = np.gradient(blur(luma,.75)-blur(luma,4.))
    energy = dx**2+dy**2
    return [float(np.sqrt(energy[y:b,x:r].mean())/luma[y:b,x:r].mean()) for x,y,r,b in BLANK_BOXES]


def steady_tip_shares(brush, stroke, crop, mask):
    """Remove variation in per-hair delivery while keeping every observed footprint."""
    chunks = []
    brush.apply(stroke,transfer_sink=lambda block: chunks.append(bytes(block)))
    events = np.frombuffer(b"".join(chunks),dtype=EVENT)
    tips = events[events["kind"]==1]
    # Include a margin wider than either spatial filter around rows 75..105.
    low,high = 57,124
    x,y,w,h = crop
    within = tips[(tips["y"]>=low)&(tips["y"]<high)]
    hair = within["first_hair"]
    row = within["y"]-low
    mass = np.zeros((high-low,int(hair.max())+1))
    np.add.at(mass,(row,hair),within["volume"])
    # Keep all intermittent tips untouched. Every reassigned volume therefore
    # has an original stamp at that row, with a defined shape to rescale.
    active = np.all(mass>0,axis=0)
    original = mass[:,active]
    changed = mass.copy()
    assert original.sum()>0
    changed[:,active] = original.sum(axis=1)[:,None] * (original.sum(axis=0)/original.sum())
    np.testing.assert_allclose(changed.sum(axis=1),mass.sum(axis=1),rtol=1e-12)
    np.testing.assert_allclose(changed.sum(axis=0),mass.sum(axis=0),rtol=1e-12)
    ratio = np.divide(changed,mass,out=np.ones_like(mass),where=mass>0)
    volume = tips["volume"].copy()
    in_band = (tips["y"]>=low)&(tips["y"]<high)
    volume[in_band] *= ratio[row,hair]
    inside = (tips["x"]>=x)&(tips["x"]<x+w)&(tips["y"]>=y)&(tips["y"]<y+h)
    coords = (tips["y"][inside]-y,tips["x"][inside]-x)
    planes = {}
    for name,values in (("actual_tips",tips["volume"]),("steady_shares",volume)):
        plane = np.zeros((h,w))
        np.add.at(plane,coords,values[inside]*brush.pixels_per_unit**2)
        planes[name] = plane
    return dict(rows=[low,high-1],always_printing_hairs=int(active.sum()),
                fraction_of_tip_deposit=float(original.sum()/mass.sum()),
                redistributed_fraction=float(abs(changed-mass).sum()/(2*mass.sum())),
                gradients={name:directions(plane,mask,.75) for name,plane in planes.items()},
                relative_local_rms=float(np.linalg.norm((planes["actual_tips"]-planes["steady_shares"])[mask])/
                                         np.linalg.norm(planes["actual_tips"][mask])))


def region_interior(xy, valid):
    # Leave room for the spatial filter and the registration shifts.
    x, y = xy[:,1].min()-24, xy[:,0].min()-24
    w, h = xy[:,2].max()+24-x, xy[:,0].max()+25-y
    yy,xx = np.mgrid[y:y+h,x:x+w]
    region = ((yy>=xy[0,0]) & (yy<=xy[-1,0]) &
              (xx>=np.interp(yy,xy[:,0],xy[:,1])+2) & (xx<np.interp(yy,xy[:,0],xy[:,2])-2))
    # Remove the neighborhood of paint already present before the flick.
    clean = Image.fromarray(valid.astype(np.uint8)*255).filter(ImageFilter.MinFilter(11))
    mask = region & (np.asarray(clean)[y:y+h,x:x+w] != 0)
    assert mask.sum() >= 200
    return x,y,w,h,xx,yy,mask


def model_views(phys, crop, mask, blank_reference):
    x,y,w,h = crop
    axis,wide,valid = phys[3:6]
    denom = axis @ axis
    mark = json.loads((REGISTERED/"comparison.json").read_text())["marks"][-1]
    study = dict(setup(mark["paper"]), wet_tip_shape="exterior_fraction")
    stroke, _, _ = path(study, mark, "late")
    orientations = json.loads((OUT/"orientation.json").read_text())
    assert orientations["kernel"] == NATIVE_ID and orientations["results"][-1]["mark"] == 4
    images = {}
    lamps = {name:dict(zip(("azimuth_deg","elevation_deg","ambient"),params))
             for name,params in LIGHTS.items() if params is not None}
    whole = {}
    luminance = LUMA
    bare_tests = []
    supply = []
    for l,t,r,b in BLANK_BOXES:
        assert valid[t-4:b+4,l-4:r+4].all()
    raw_luminance = {}
    panels = {"Filmed oil":Image.fromarray(phys[1])}
    panel_names = {"fixed":"Prepared, starter light", "prepared fixed / Light from left":"Prepared, side light",
                   "smooth fixed / Light from left":"Smooth, side light"}
    for support in ("prepared","smooth"):
        doc = geometry(study, support, True)
        for view in orientations["results"][-1]["views"][:3]:
            mode = view["mode"]
            if support=="smooth" and mode!="fixed":
                continue
            points = [[*pt[:4],angle] for pt,angle in zip(stroke["points"],view["angles_deg"],strict=True)]
            with Engine(doc) as brush:
                def rgb(light):
                    return np.frombuffer(brush.pixels((0,0,wide.shape[1],wide.shape[0]),light=light)[2],
                                         np.uint8).reshape(*wide.shape,3).astype(float)
                lights = {"starter":None,**lamps} if mode=="fixed" else {"starter":None}
                if mode=="fixed":
                    for angle in (0,180):
                        for ambient in (0.,.2,.6,.8,.9,.95,.98):
                            lights[f"{angle} deg / fill {ambient}"] = dict(
                                azimuth_deg=angle,elevation_deg=25,ambient=ambient)
                bare = {name:rgb(light) for name,light in lights.items()}
                bare_scores = {name:bare_contrast(value) for name,value in bare.items()} if mode=="fixed" else {}
                chosen = min(bare_scores,key=lambda k:abs(bare_scores[k][0]-blank_reference[0])) if bare_scores else None
                brush.apply(dict(doc["actions"][3],amount=.86,tracer=1,color="#dfc2b3"))
                if mode=="fixed":
                    supply.append(dict(support=support,charge=.86,
                                       **steady_tip_shares(brush,dict(stroke,points=points),crop,mask)))
                    with Engine(doc) as light_brush:
                        light_brush.apply(dict(doc["actions"][3],amount=.20,tracer=1,color="#dfc2b3"))
                        supply.append(dict(support=support,charge=.20,
                            **steady_tip_shares(light_brush,dict(stroke,points=points),crop,mask)))
                else:
                    brush.apply(dict(stroke,points=points))
                for name,light in lights.items():
                    label = mode if support=="prepared" and name=="starter" else f"{support} {mode} / {name}"
                    pixel = rgb(light)
                    signal = (pixel-bare[name])@axis/denom
                    luma = pixel[y:y+h,x:x+w] @ luminance
                    if support=="prepared" and mode=="fixed" and name==chosen:
                        panels["Prepared, bare-matched light"] = Image.fromarray(pixel.astype(np.uint8))
                    if label in panel_names:
                        panels[panel_names[label]] = Image.fromarray(pixel.astype(np.uint8))
                    if mode=="fixed":
                        contrast = bare_scores[name]
                        bare_tests.append(dict(support=support,name=name,light=light,
                            bare_gradient_over_mean=contrast,whole_rms=float(np.sqrt(np.mean((signal[valid]-wide[valid])**2))),
                            painted_change=directions(signal[y:y+h,x:x+w],mask,.75),
                            painted_luminance=directions(luma,mask,.75)))
                    if " deg / fill " in name:
                        continue
                    raw_luminance[label] = luma
                    images[label] = signal[y:y+h,x:x+w]
                    whole[label] = float(np.sqrt(np.mean((signal[valid]-wide[valid])**2)))
                if support=="prepared" and mode=="fixed":
                    for field in ("ground_um","amount","free_surface_um"):
                        images[field] = surface(brush,field,crop)
    return images,raw_luminance,whole,bare_tests,supply,panels


def save_plate(registration, zoom, panels):
    x0,y0,_,_ = FOURTH[0]
    p = np.array(registration["transform"])
    detail = tuple(registration["detail_box"])
    dx,dy = detail[2]-detail[0],detail[3]-detail[1]
    v,u = np.mgrid[:2*dy,:2*dx]
    coords = np.column_stack((x0+detail[0]+(u.ravel()+.5)/2-.5,y0+detail[1]+(v.ravel()+.5)/2-.5))
    close = Image.fromarray(np.uint8(np.clip(sample(zoom,design(coords)@p),0,255).reshape(2*dy,2*dx,3)))
    panel_w,panel_h = panels["Filmed oil"].size
    sheet = Image.new("RGB",(5*(panel_w+9),panel_h+2*dy+53),"#faf8f4")
    pen = ImageDraw.Draw(sheet)
    order = ("Filmed oil","Prepared, starter light","Prepared, bare-matched light","Prepared, side light","Smooth, side light")
    for i,label in enumerate(order):
        img = panels[label]
        u = 4+i*(panel_w+9)
        pen.text((u,4),label,fill="black")
        sheet.paste(img,(u,21))
        pen.text((u,24+panel_h),"Later camera close-up" if i==0 else "Same region, 2×",fill="black")
        inset = img.crop(detail).resize((2*dx,2*dy),Image.Resampling.NEAREST) if i else close
        sheet.paste(inset,(u,42+panel_h))
    sheet.save(OUT/"Light-and-grooves.png")


def main(video):
    _, _, phys = observe(video, movie(video), 4, FOURTH)
    before, _, _, axis, wide, valid = phys[:6]
    data = json.loads((OUT/"sections.json").read_text())
    registration = json.loads((OUT/"closeup.json").read_text())
    xy = np.array(data["windows_y_x0_x1"])
    x,y,w,h,xx,yy,mask = region_interior(xy,valid)
    x0,y0,_,_ = FOURTH[0]
    p = np.array(registration["transform"])
    coeff = np.array(registration["rgb_gain_offset"])
    zoom = frame(video,registration["time_seconds"],FULL).astype(float)
    src = np.column_stack((xx.ravel()+x0,yy.ravel()+y0))
    denom = axis @ axis
    before = before[y:y+h,x:x+w].astype(float)
    def registered(dx,dy,as_rgb=False):
        patches = [sample(zoom,design(src+[dx+sx,dy+sy])@p) for sx in (-.375,-.125,.125,.375)
                   for sy in (-.375,-.125,.125,.375)]
        corrected = np.mean(patches,axis=0).reshape(h,w,3)*coeff[:,0]+coeff[:,1]
        return corrected if as_rgb else (corrected-before)@axis/denom

    crop = tuple(map(int,(x,y,w,h)))
    blank_reference = bare_contrast(phys[0])
    images,raw_luminance,whole,bare_tests,supply,panels = model_views(phys,crop,mask,blank_reference)
    images.update({"moving film":wide[y:y+h,x:x+w],"registered close-up":registered(0,0)})
    raw_luminance.update({"moving film":phys[1][y:y+h,x:x+w]@LUMA,
                          "registered close-up":registered(0,0,as_rgb=True)@LUMA})
    # Analytic oblique bands provide a known direction in the same sparse mask.
    test = directions(np.sin(2*np.pi*(xx+.8*yy)/8),mask,1.)
    assert abs(test["tangent_deg_from_down"]-np.degrees(np.arctan(-.8)))<2 and test["off_axis_fraction"]<.001
    values = []
    shifts = [(dx,dy) for dx in (-4,0,4) for dy in (-4,0,4)]
    variants = [registered(dx,dy) for dx,dy in shifts]
    for sigma in (.75,1.5):
        values.append(dict(filter_sigma_px=sigma,raw_luminance={k:directions(v,mask,sigma) for k,v in raw_luminance.items()},views={k:directions(v,mask,sigma) for k,v in images.items()},
                           closeup_shifts=[dict(dx=dx,dy=dy,**directions(im,mask,sigma))
                                           for (dx,dy),im in zip(shifts,variants)]))
    save_plate(registration,zoom,panels)
    selection = []
    for support in ("prepared","smooth"):
        cases = [case for case in bare_tests if case["support"]==support]
        for train in (0,1):
            chosen = min(cases,key=lambda case:abs(case["bare_gradient_over_mean"][train]-blank_reference[train]))
            score = abs(chosen["bare_gradient_over_mean"][train]-blank_reference[train])
            tied = [c["name"] for c in cases if abs(abs(c["bare_gradient_over_mean"][train]-blank_reference[train])-score)<1e-12]
            selection.append(dict(support=support,fit_box=train,check_box=1-train,selected=chosen["name"],tied=tied))
    save(OUT/"bare-light.json",dict(kernel=NATIVE_ID,boxes_xyxy=BLANK_BOXES,reference=blank_reference,
                                    candidates=bare_tests,selection=selection))
    save(OUT/"groove-directions.json",dict(kernel=NATIVE_ID,sites=int(mask.sum()),crop_xywh=list(map(int,(x,y,w,h))),
         analytic_stripes=test,whole_rms=whole,tip_delivery=supply,values=values))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video",type=Path)
    main(parser.parse_args().video)
