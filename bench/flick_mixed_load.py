"""Compare pigment placement at a matched load through a flick and two clean prints."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from filmed_paths import movie, observe, setup
from flick_groove_direction import directions, region_interior
from flick_registration import FOURTH, OUT as REGISTERED
from flick_sections import OUT as SECTIONS
from lift_gesture_replay import receiver_actions
from live_squeeze import EVENT
from pressed_flank import path
from support_handoff import surface
from wet_tile import Engine, NATIVE_ID, ROOT, save
from engine import HAIR_FIELDS, ENGINE_ID
from film_view import FilmView

OUT = ROOT / "outputs/paint-physics/evidence/mixed-load"
PALETTE = OUT.parent / "flick-optics/lapis-and-lake.json"
STORES = [HAIR_FIELDS.index(s) for s in ("tip", "belly", "skin", "pocket")]
MODES = ("Uniform", "Across the flat", "Reversed across", "Tip-rich", "Belly-rich")


def stock(brush):
    return np.asarray(brush.hair_states("flat")).reshape(-1,len(HAIR_FIELDS))


def loads(doc, base, donor, fractions):
    result = []
    # The first dose goes inside. The second also supplies the exterior film.
    for i,(charge,tip,coat) in enumerate(((.40,0,0),(.46,1,.129/.46))):
        for k in range(4):
            result.append(dict(doc["actions"][3],mode="topup",amount=charge,
                tip_fraction=tip,coat_fraction=coat,feather=0,range=[k/4,(k+1)/4],
                color=base,donor_color=donor,tracer=float(fractions[4*i+k])))
    return result


def fraction_profiles(weights):
    lateral = np.tile([-1.,1.,-1.,1.],2)
    depth = np.repeat([-1.,1.],4)
    result = {"Uniform":np.full(8,.5)}
    for profile,pos,neg in ((lateral,"Across the flat","Reversed across"),
                            (depth,"Tip-rich","Belly-rich")):
        centered = profile-np.average(profile,weights=weights)
        result[pos] = .5+.4*centered/np.max(np.abs(centered))
        result[neg] = 1-result[pos]
    return result


def fingerprint(field):
    return hashlib.sha256(field.tobytes()).hexdigest()


def run(doc, actions, first_stroke, crop, mask):
    states = []
    panels = []
    x,y,w,h = crop
    with Engine(doc) as brush:
        film = FilmView(brush,PALETTE,actions)
        for a in actions[:first_stroke]:
            brush.apply(a)
        charged = stock(brush).copy()
        dose = brush.weigh()
        for i,action in enumerate(actions[first_stroke:]):
            before=surface(brush,"amount")
            def check_clean(block):
                events = np.frombuffer(block, dtype=EVENT)
                assert not before[events["y"],events["x"]].any()
            brush.apply(action, transfer_sink=check_clean if i else None)
            amount=surface(brush,"amount")
            donor=surface(brush,"tracer")
            weights=brush.weigh()
            total=brush.stats()["last_stroke"]["deposited"]
            tagged=brush.stats()["tracer"]["last_deposited"]
            tag_pickup=brush.stats()["tracer"]["last_picked_up"]
            pickup=brush.stats()["last_stroke"]["picked_up"]
            native=Image.frombytes("RGB",(brush.width,brush.height),brush.pixels()[2])
            film_w,film_h,rgb=film.pixels()
            calibrated=Image.frombytes("RGB",(film_w,film_h),rgb)
            if i==0:
                k=np.s_[y:y+h,x:x+w]
                assert np.all(amount[k][mask]>0)
                fractions=donor[k][mask]/amount[k][mask]
                texture={}
                for name,img in (("native",native),("film",calibrated)):
                    rgb_field=np.asarray(img)[k].astype(float)
                    tone=rgb_field@[.2126,.7152,.0722]
                    texture[name]=dict(luminance=directions(tone,mask,.75),
                        red_minus_blue=directions(rgb_field[:,:,0]-rgb_field[:,:,2],mask,.75))
                transfer=dict(pigment_fraction_p10_p90=np.percentile(fractions,[10,90]).tolist(),
                              thickness_p10_p90_um=np.percentile(amount[k][mask]*40,[10,90]).tolist(),
                              texture=texture)
            else:
                transfer={}
            box=((0,0,182,200),(296,134,436,183),(444,217,584,270))[i]
            panels.append(calibrated.crop(box))
            error=max(map(abs,weights["balance_error"].values()))
            assert error<1e-5
            states.append(dict(deposited=total,picked_up=pickup,donor_deposited=tagged,
                donor_picked_up=tag_pickup,net_donor_fraction=(tagged-tag_pickup)/(total-pickup),
                film_rgb_sha256=hashlib.sha256(rgb).hexdigest(),
                held=weights["brushes"]["flat"],paint_hash=fingerprint(amount),donor_hash=fingerprint(donor),
                stock_hash=fingerprint(stock(brush)[:,STORES].copy()),balance_error_mg=error,**transfer))
        return charged,dose,states,panels


def main(video,export):
    OUT.mkdir(parents=True,exist_ok=True)
    mark=json.loads((REGISTERED/"comparison.json").read_text())["marks"][-1]
    doc=dict(setup(mark["paper"]),wet_tip_shape="exterior_fraction")
    g=doc["canvas"]["ground_map"]
    doc["charge_calibration"]=dict(mm_per_unit=g["mm_per_unit"],paint_unit_um=g["paint_unit_um"],
                                   base_density_mg_per_mm3=1.25,donor_density_mg_per_mm3=1.25)
    stroke,_,_=path(doc,mark,"late")
    moves=[stroke,*receiver_actions(doc)]
    palette=json.loads(PALETTE.read_text())
    donor,base=[palette["paints"][k]["load_color"] for k in palette["native_pair"]]
    weights=[]
    with Engine(doc) as brush:
        for a in loads(doc,base,donor,np.full(8,.5)):
            prior=brush.stats()["supplied"]
            brush.apply(a)
            weights.append(brush.stats()["supplied"]-prior)
    with Engine(doc) as brush:
        brush.apply(doc["actions"][3])
        earlier=stock(brush)[:,STORES].copy()
    profiles=fraction_profiles(weights)
    if export:
        export.write_text(json.dumps(dict(doc,actions=loads(doc,base,donor,profiles["Tip-rich"])+moves))+"\n")
    if video is None:
        return
    _,_,phys=observe(video,movie(video),4,FOURTH)
    transects=json.loads((SECTIONS/"sections.json").read_text())["windows_y_x0_x1"]
    x,y,w,h,_,_,mask=region_interior(np.array(transects),phys[5])
    crop=tuple(map(int,(x,y,w,h)))
    rows=[]
    pictures={}
    for mode in MODES:
        recipe=loads(doc,base,donor,profiles[mode])
        actions=recipe+moves
        charged,dose,states,panels=run(doc,actions,len(recipe),crop,mask)
        pictures[mode]=panels
        np.testing.assert_allclose(charged[:,STORES],earlier,rtol=0,atol=1e-5)
        initial=dose["brushes"]["flat"]
        if rows:
            for a,b in zip(rows[0]["stages"],states):
                assert a["paint_hash"]==b["paint_hash"] and a["stock_hash"]==b["stock_hash"]
            for key in ("total_mg","base_mg","donor_mg"):
                assert abs(initial[key]-rows[0]["initial"][key])<1e-6
        rows.append(dict(mode=mode,fractions=profiles[mode].tolist(),initial=initial,
                         stores={s:float(charged[:,j+1].sum(dtype=float)/charged[:,j].sum(dtype=float))
                                 for j,s in zip(STORES,("tip","belly","skin","pocket")) if charged[:,j].sum()>0},
                         stages=states))
    save(OUT/"comparison.json",dict(kernel=NATIVE_ID,engine=ENGINE_ID,rows=rows,
        window_xywh=crop,body_samples=int(mask.sum()),
        calibration="equal assumed wet densities of 1.25 mg/mm³; optical coefficients from lapis-and-lake.json"))
    sheet=Image.new("RGB",(len(rows)*190,430),"#faf8f4")
    pen=ImageDraw.Draw(sheet)
    for i,mode in enumerate(MODES):
        x=190*i+4
        pen.text((x,4),mode,fill="black")
        flick,p1,p2=pictures[mode]
        sheet.paste(flick,(x,22))
        pen.text((x,224),"Body detail",fill="black")
        sheet.paste(flick.crop((85,74,142,103)).resize((114,58),Image.Resampling.NEAREST),(x,240))
        pen.text((x,302),"Next two prints",fill="black")
        sheet.paste(p1,(x,316))
        sheet.paste(p2,(x,371))
    sheet.save(OUT/"Same-paint.png")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video",type=Path,nargs="?",help="registered documentary source; required to regenerate the comparison")
    parser.add_argument("--export",type=Path)
    args=parser.parse_args()
    if not args.video and not args.export:
        parser.error("supply the documentary source or a study destination with --export")
    main(args.video,args.export)
