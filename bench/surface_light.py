"""Compare the same material under flat illumination and opposing raking lamps."""
import ctypes as ct
import hashlib
import json

import numpy as np
from PIL import Image, ImageDraw

from prepared_ground import GESTURE, RECT, geometry
from support_handoff import Engine, NATIVE_ID, ROOT, bind_handoff, surface
from brush_exchange import trial_library
from rework_trials import save

OUT = ROOT/"outputs/paint-physics/evidence/surface-light"
LIGHTS = {"Depth shading": None, "Uniform fill": (0,90,1),
          "Light from left": (180,25,.4), "Light from right": (0,25,.4)}


def under(doc, light):
    if light is None:
        return doc
    az, el, fill = light
    return dict(doc, canvas=dict(doc["canvas"], light=dict(azimuth_deg=az, elevation_deg=el, ambient=fill)))


def fields(brush):
    names = ["amount","bound","mobile","tracer","free_surface_um"]
    data = [surface(brush,k) for k in names]
    signature = hashlib.sha256()
    for plane in data:
        signature.update(plane.tobytes())
    signature.update(brush.hair_states("flat"))
    return signature.hexdigest(), data


def controls(lib, doc):
    # Scaled periodic warp and weft relief with zero mean over this coupon.
    doc = geometry(doc,"smooth")
    from base64 import b64encode
    g = doc["canvas"]["ground_map"]
    y,x=np.indices((g["height"],g["width"]))
    z = 20*np.cos(2*np.pi*(x+.5)/24) + 12*np.cos(2*np.pi*(y+.5)/19)
    z -= z.mean()
    g.update(sample_id="Analytic crossed waves",height_um_f32le=b64encode(z.astype("<f4")).decode())
    rows,tiles=[],{}
    for name, fill in (("Conforming coat",0.),("Half filled",.5),("Level fill",1.)):
        film=np.ascontiguousarray((160-fill*z)/g["paint_unit_um"], dtype=np.float32)
        for lighting,light in LIGHTS.items():
            with Engine(under(doc,light)) as b:
                assert lib.trial_seed_wet_blue(b.handle,film.ctypes.data_as(ct.POINTER(ct.c_float)),film.size,0x889ea1)
                b.tracer_in_use = True
                digest, planes=fields(b)
                image=Image.frombytes("RGB", (b.width,b.height),b.pixels()[2])
                interior=np.asarray(image)[2:-2,2:-2,1]
                raw=np.frombuffer(b.pixels(albedo=True)[2],np.uint8).reshape(b.height,b.width,3)
                assert raw.max(axis=(0,1)).tolist()==raw.min(axis=(0,1)).tolist()
                rows.append(dict(coat=name,light=lighting,green_std=float(interior.std()),material=digest,
                                 free_span_um=float(np.ptp(planes[-1])),volume=b.canvas_amount()))
                tiles[name,lighting]=image
        assert len({r["material"] for r in rows if r["coat"]==name})==1
    return rows,tiles


def coupons(doc):
    rows,tiles=[],{}
    for ground in ("smooth","prepared"):
        base=geometry(doc,ground)
        for name,load in (("Loaded",.86),("Light",.2),("Wet underpaint",.86),("Set underpaint",.86)):
            for lighting,light in LIGHTS.items():
                with Engine(under(base,light)) as b:
                    if "underpaint" in name:
                        for a in [doc["actions"][0],GESTURE,doc["actions"][2]]:
                            b.apply(a)
                        if name=="Set underpaint":
                            b.apply(dict(op="wait",seconds=13*doc["open_seconds"]))
                    b.apply(dict(doc["actions"][3],amount=load))
                    b.apply(GESTURE)
                    signature, planes=fields(b)
                    w,h,rgb=b.pixels()
                    im=Image.frombytes("RGB",(w,h),rgb)
                    x,y,cw,ch=RECT
                    crop=im.crop((x,y,x+cw,y+ch))
                    assert crop.tobytes()==b.pixels(RECT)[2]
                    body=planes[0][y:y+ch,x:x+cw]
                    q=np.percentile(planes[-1][y:y+ch,x:x+cw],[5,95])
                    rows.append(dict(ground=ground,stroke=name,light=lighting,material=signature,
                                ground_visible_as_true_gap=float((body<=1e-8).mean()),
                                free_height_span_um=float(q[1]-q[0]),volume=b.canvas_amount(),
                                green_std=float(np.asarray(crop)[:,:,1].std())))
                    tiles[ground,name,lighting]=im
            assert len({r["material"] for r in rows if r["ground"]==ground and r["stroke"]==name})==1
    return rows,tiles


def main():
    doc=json.loads((ROOT/"studies/artist-oil.json").read_text())
    doc.pop("leveling")
    with trial_library() as lib:
        bind_handoff(lib)
        reference,control_images=controls(lib,doc)
    rows,images=coupons(doc)
    plate=Image.new("RGB",(4*266,26+7*144),"white")
    draw=ImageDraw.Draw(plate)
    for j,lighting in enumerate(LIGHTS):
        x=5+266*j
        draw.text((x,5),lighting,fill="black")
        for i,name in enumerate(("Conforming coat","Half filled","Level fill","Loaded","Light","Wet underpaint","Set underpaint")):
            y=26+144*i
            im=control_images[name,lighting] if i<3 else images["prepared",name,lighting]
            draw.text((x,y),name,fill="black")
            plate.paste(im,(x,y+16))
    OUT.mkdir(parents=True,exist_ok=True)
    plate.save(OUT/"Surface-light.png")
    save(OUT/"coupons.json",dict(kernel=NATIVE_ID,lights=LIGHTS,controls=reference,strokes=rows))


if __name__=="__main__":
    main()
