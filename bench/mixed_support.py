"""Hold the two-paint brush charge fixed and change the support under a registered lift."""
import json

import numpy as np
from PIL import Image, ImageDraw

from filmed_paths import setup
from flick_mixed_load import PALETTE, OUT, fingerprint
from flick_registration import OUT as REGISTERED
from lift_gesture_replay import receiver_actions
from pressed_flank import path
from support_handoff import surface
from wet_tile import Engine, save
from flick_surface import DONOR
from live_squeeze import EVENT
from prepared_ground import geometry
from engine import ENGINE_ID, NATIVE_ID
from film_view import FilmView

# An interior window through the crossing; it is fixed for every support and coat.
WINDOW = (98, 85, 22, 12)
CASES = ("Loaded", "Light", "Wet stripe", "Set stripe")
DIFFUSE = dict(azimuth_deg=0,elevation_deg=90,ambient=1.)
RAKING = dict(azimuth_deg=135,elevation_deg=25,ambient=.3)
DETAIL = (83,73,140,105)


def backing_contrast(film, width):
    stack = film.engine.layers()
    offset, amount, donor = (stack[k] for k in ("layer_offsets","layer_amount","layer_donor"))
    x,y,w,h = WINDOW
    contrast = []
    for row in range(y,y+h):
        for col in range(x,x+w):
            pixel = row*width+col
            dark,light = [0.]*3,[1.]*3
            for z in range(offset[pixel],offset[pixel+1]):
                fraction = min(1.,donor[z]/amount[z])
                dark = film.paint.coat(dark,fraction,amount[z])
                light = film.paint.coat(light,fraction,amount[z])
            contrast.append(np.dot(np.subtract(light,dark),[.2126,.7152,.0722]))
    return float(np.mean(contrast))


def replay(doc, case, moves, origin_only):
    donor, base = "#212647", "#dea6ab"
    charge = dict(doc["actions"][3],color=base,amount=.2 if case=="Light" else .86)
    if not origin_only:
        charge.update(donor_color=donor,tracer=.5)
    prepare = []
    if case in ("Wet stripe","Set stripe"):
        prepare = [dict(doc["actions"][0],color=donor),DONOR,doc["actions"][2]]
        if case=="Set stripe":
            prepare.append(dict(op="wait",seconds=13*doc["open_seconds"]))
    x,y,w,h=WINDOW
    stages=[]
    with Engine(doc) as brush:
        film = None if origin_only else FilmView(brush,PALETTE,[*prepare,charge])
        for a in [*prepare,charge]:
            brush.apply(a)
        start = brush.weigh()["brushes"]["flat"]
        bed = surface(brush,"free_surface_um",WINDOW)
        pre_amount = surface(brush,"amount")
        pre_hash = fingerprint(pre_amount)
        preview = None
        patch = {}
        for i,action in enumerate(moves):
            before = surface(brush,"amount")
            contacted = np.zeros((h,w),bool)
            def record(block):
                e = np.frombuffer(block,dtype=EVENT)
                if i:
                    assert not before[e["y"],e["x"]].any()
                else:
                    inside=(e["kind"]!=0)&(e["x"]>=x)&(e["x"]<x+w)&(e["y"]>=y)&(e["y"]<y+h)
                    contacted[e["y"][inside]-y,e["x"][inside]-x]=True
            brush.apply(action,transfer_sink=record)
            ledger = brush.weigh()
            err = max(map(abs,ledger["balance_error"].values()))
            assert err < 1e-5
            stats = brush.stats()
            tag = stats.get("tracer",{})
            factor = ledger["unit_volume_mm3"]*ledger["donor_density_mg_per_mm3"]
            amount = surface(brush,"amount")
            stages.append(dict(net_paint_mg=(stats["last_stroke"]["deposited"]-stats["last_stroke"]["picked_up"])*factor,
                pigment_net_mg=(tag.get("last_deposited",0)-tag.get("last_picked_up",0))*factor,
                pigment_picked_up_mg=tag.get("last_picked_up",0)*factor,
                held=ledger["brushes"]["flat"],wipe=ledger["wiped"],on_canvas=ledger["on_canvas"],
                paint_hash=fingerprint(amount),ledger_error_mg=err))
            if i==0 and film:
                panel=Image.frombytes("RGB",(brush.width,brush.height),bytes(film.pixels()[2]))
                detail=panel.crop(DETAIL)
                box=(*DETAIL[:2],detail.width,detail.height)
                lit=brush.illuminate(detail.tobytes(),RAKING,box)
                preview=(panel.crop((0,0,200,200)),detail,Image.frombytes("RGB",detail.size,bytes(lit)))
                local=amount[y:y+h,x:x+w]
                free=surface(brush,"free_surface_um",WINDOW)
                ground=surface(brush,"ground_um",WINDOW)
                patch=dict(bare_fraction=float(np.mean(local==0)),direct_deposit_fraction=float(contacted.mean()),
                    mean_thickness_um=float(local.mean()*doc["canvas"]["ground_map"]["paint_unit_um"]),
                    floor_span_um=float(np.ptp(np.percentile(ground,[5,95]))),
                    before_span_um=float(np.ptp(np.percentile(bed,[5,95]))),
                    final_span_um=float(np.ptp(np.percentile(free,[5,95]))),
                    backing_contrast=backing_contrast(film,brush.width))
        return dict(initial=start,initial_bed_hash=pre_hash,stages=stages,window=patch),preview,pre_amount


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    mark=json.loads((REGISTERED/"comparison.json").read_text())["marks"][-1]
    starter=setup(mark["paper"])
    rows=[]
    sheet=Image.new("RGB",(4*204,2*301),"#faf8f4")
    pen=ImageDraw.Draw(sheet)
    for row,support in enumerate(("smooth","prepared")):
        doc=dict(geometry(starter,support,True),wet_tip_shape="exterior_fraction")
        # Age the control at identical starting relief on each support.
        doc.pop("leveling")
        doc["canvas"]["light"]=DIFFUSE
        g=doc["canvas"]["ground_map"]
        doc["charge_calibration"]=dict(mm_per_unit=g["mm_per_unit"],paint_unit_um=g["paint_unit_um"],
            base_density_mg_per_mm3=1.25,donor_density_mg_per_mm3=1.25)
        moves=[path(doc,mark,"late")[0],*receiver_actions(doc)]
        for col,case in enumerate(CASES):
            result,panel,initial_bed=replay(doc,case,moves,False)
            if case in ("Wet stripe","Set stripe"):
                origin,_,_=replay(doc,case,moves,True)
                tagged = origin["stages"]
                held_after_flick = tagged[0]["held"]["donor_mg"]
                for stage in tagged[1:]:
                    after_print = stage["held"]["donor_mg"]
                    assert abs(held_after_flick - after_print - stage["pigment_net_mg"]) < 1e-6
                    if case == "Wet stripe":
                        assert stage["pigment_net_mg"] > 0
                    else:
                        assert abs(stage["pigment_net_mg"]) < 1e-8
                    held_after_flick = after_print
                for actual,tag in zip(result["stages"],tagged):
                    assert actual["paint_hash"]==tag["paint_hash"]
                    assert abs(actual["held"]["total_mg"]-tag["held"]["total_mg"])<1e-6
                    actual["undercoat_held_mg"]=tag["held"]["donor_mg"]
                    actual["undercoat_picked_up_mg"]=tag["pigment_picked_up_mg"]
                    actual["undercoat_net_to_canvas_mg"]=tag["pigment_net_mg"]
                    actual["original_charge_blue_net_to_canvas_mg"]=actual["pigment_net_mg"]-tag["pigment_net_mg"]
            if case=="Wet stripe":
                wet_bed=initial_bed
            if case=="Set stripe":
                delta_um = float(np.max(np.abs(wet_bed-initial_bed)))*g["paint_unit_um"]
                result["max_initial_height_difference_from_wet_um"]=delta_um
                assert delta_um < .001, delta_um
            rows.append(dict(support=support,case=case,**result))
            left,top=204*col+2,row*301
            pen.text((left,top+3),f"{support.capitalize()} / {case}",fill="black")
            sheet.paste(panel[0],(left,top+21))
            for j,label in enumerate(("Diffuse","Raking")):
                pen.text((left+j*100,top+225),label,fill="black")
                sheet.paste(panel[j+1],(left+j*100,top+241))
    save(OUT/"grounds.json",dict(kernel=NATIVE_ID,engine=ENGINE_ID,window_xywh=WINDOW,detail_box_xyxy=DETAIL,
        diffuse_light=DIFFUSE,raking_light=RAKING,rows=rows))
    sheet.save(OUT/"Supports.png")


if __name__=="__main__":
    main()
