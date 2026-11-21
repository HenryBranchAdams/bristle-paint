"""Isolate the color of the wiped topcoat over a fixed, cured brown backing."""
import hashlib
import json

import numpy as np
from PIL import Image, ImageDraw

from feed_retention import OUT
from flick_optics import coat, linear
from support_handoff import surface
from wet_tile import Engine, NATIVE_ID, save
from wiped_pass import AREA, TINT, WINDOW


def diffuse(brush):
    return np.frombuffer(brush.pixels(AREA,albedo=True)[2],np.uint8).reshape(AREA[3],AREA[2],3)


def luminance(rgb):
    return linear(rgb)@np.array([.2126,.7152,.0722])


def main():
    study=json.loads((OUT/"wiped-on-set.json").read_text())
    pigment=np.array([int(TINT[i:i+2],16) for i in (1,3,5)])/255
    with Engine(study) as brush:
        for action in study["actions"][:-1]:
            brush.apply(action)
        ground=diffuse(brush)/255.
        brush.apply(study["actions"][-1])
        native=diffuse(brush)
        dose=surface(brush,"tracer",AREA).astype(float)
        lut=lambda rgb: np.rint(np.clip(rgb,0,1)*255).astype(np.uint8)
        path=dose[:,:,None]*study["optical_depth_scale"]*3.9
        target=luminance(native/255.)
        marked=dose[WINDOW]>0
        results={}
        images={"set brown before":lut(ground),"native diffuse":native}
        for mode in ("neutral extinction","two flux"):
            raw=coat(mode,ground,pigment,path)
            images[mode]=lut(raw)
            # Only for the color comparison, match each site's original luminance
            # by varying the optical length while staying on the same model curve.
            lo=np.zeros_like(path)
            hi=np.full_like(path,64.)
            feasible=(target>=luminance(ground))&(target<=luminance(pigment))
            for _ in range(26):
                mid=(lo+hi)/2
                below=luminance(coat(mode,ground,pigment,mid))[:,:,None]<target[:,:,None]
                lo=np.where(below,mid,lo)
                hi=np.where(below,hi,mid)
            adjusted=coat(mode,ground,pigment,(lo+hi)/2)
            adjusted=np.where((feasible&(dose>0))[:,:,None],adjusted,raw)
            images[mode+" / equal luminance"]=lut(adjusted)
            results[mode]=dict(matched_sites=int((marked&feasible[WINDOW]).sum()),
                absolute_luminance_error_max=float(np.max(abs(luminance(adjusted)-target)[WINDOW][marked&feasible[WINDOW]])))
        colors={}
        for name,rgb in images.items():
            r,g,b=np.moveaxis(rgb[WINDOW].astype(int),-1,0)
            colors[name]=dict(blue_dominant=int(((b>r+5)&(b>g+5)&marked).sum()),
                              median_rgb=np.median(rgb[WINDOW][marked],axis=0).tolist())
        # Select the highest blue excess among red-dominant starting sites in
        # the predeclared window to show the direction of the native change.
        bgr=native[WINDOW].astype(int)
        eligible=(ground[WINDOW][:,:,0]>=ground[WINDOW][:,:,1])&(ground[WINDOW][:,:,1]>=ground[WINDOW][:,:,2])&marked
        delta=bgr[:,:,2]-np.maximum(bgr[:,:,0],bgr[:,:,1])
        y,x=np.unravel_index(np.where(eligible,delta,-1000).argmax(),delta.shape)
        y+=WINDOW[0].start
        x+=WINDOW[1].start
        sample=dict(x=int(x),y=int(y),added_um=dose[y,x]*study["canvas"]["ground_map"]["paint_unit_um"],
                    rgb={k:v[y,x].tolist() for k,v in images.items()})
        save(OUT/"scumble-color.json",dict(kernel=NATIVE_ID,prepared_sha256=hashlib.sha256(lut(ground)).hexdigest(),
             new_pigment_sha256=hashlib.sha256(dose).hexdigest(),sites=int(marked.sum()),colors=colors,
             same_luminance=results,sample=sample,opaque_srgb=lut(pigment).tolist()))
        sheet=Image.new("RGB",(3*270,180),"#faf8f4")
        draw=ImageDraw.Draw(sheet)
        for i,name in enumerate(("set brown before","native diffuse","two flux / equal luminance")):
            im=Image.fromarray(images[name])
            draw.text((i*270+5,5),name,fill="black")
            sheet.paste(im.crop((0,65,260,145)),(i*270+5,25))
            sheet.paste(im.crop((82,85,151,114)).resize((138,58),Image.Resampling.NEAREST),(i*270+5,112))
        sheet.save(OUT/"Buff-on-brown.png")


if __name__=="__main__":
    main()
