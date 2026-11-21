"""Track paint that leaves an earlier stroke on the same brush's next two clean prints."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from lift_gesture_replay import receiver_actions
from prepared_ground import geometry, GESTURE
from wet_tile import Engine, ROOT, baseline, save
from carry import follow
from engine import ENGINE_ID, NATIVE_ID
from material_grid import regrid

OUT = ROOT/"outputs/paint-physics/evidence/wet-return-carry"
PRINT = (270,0,330,300)


def recipe(support, offset, charge, condition="wet", factor=1):
    doc = dict(geometry(baseline(),support,large=True),wet_tip_shape="exterior_fraction")
    # Hold pre-return relief fixed across the wet and set comparison.
    doc.pop("leveling")
    g = doc["canvas"]["ground_map"]
    doc["charge_calibration"] = dict(mm_per_unit=g["mm_per_unit"],paint_unit_um=g["paint_unit_um"],
                                    base_density_mg_per_mm3=1.1,donor_density_mg_per_mm3=1.6)
    base = dict(doc["actions"][3],amount=charge,mode="topup",color="#ba4926",
                donor_color="#234ba0",feather=0)
    actions = [dict(base,range=[0,.5],tracer=.2),dict(base,range=[.5,1],tracer=.8),GESTURE]
    if condition=="set":
        actions.append(dict(op="wait",seconds=13*doc["open_seconds"]))
    elif condition=="wipe":
        actions.append(dict(op="wipe",brush="flat"))
    first_print,second_print=receiver_actions(doc)
    shift=dict(GESTURE,points=[[t,x,y+offset,p,a] for t,x,y,p,a in GESTURE["points"]])
    actions.extend([shift,first_print,second_print,dict(op="wipe",brush="flat")])
    return regrid(dict(doc,actions=actions),doc["canvas"]["pixels_per_unit"]*factor)


def surface_reading(brush, factor):
    # Fixed region within the loaded band; the whole-mark area includes its edges.
    body = tuple(v * factor for v in (44,30,168,52))
    ground = brush.config["canvas"]["ground_map"]
    thickness = np.array(brush.surface("amount",body)) * ground["paint_unit_um"]
    relief = np.array(brush.surface("free_surface_um",body))
    area = np.count_nonzero(brush.surface("amount",(0,0,270*factor,115*factor)))
    pitch_mm = ground["mm_per_unit"] / brush.pixels_per_unit
    return dict(body_unpainted_fraction=float(np.mean(thickness==0)),
                body_thickness_p10_p50_p90_um=np.percentile(thickness,[10,50,90]).tolist(),
                body_surface_p90_minus_p10_um=float(np.percentile(relief,90)-np.percentile(relief,10)),
                painted_area_mm2=area*pitch_mm**2,
                whole_brush_mg=brush.weigh()["brushes"]["flat"]["total_mg"])


def first_print_map(doc, expected):
    # Split the earlier canvas stroke about its handle line and the first clean
    # print about its central row. Use each crop's original pigment densities.
    out = []
    for source in ((0,0,270,56),(0,56,270,244)):
        bands = []
        for receiver in ((270,0,330,158),(270,158,330,142)):
            row = follow(doc,3,5,source,receiver)["stages"][-1]
            bands.append(row["in_receiver"]["mass_mg"])
        out.append(bands)
    assert abs(sum(map(sum,out)) - expected) < 1e-6
    return out


def run(doc,factor,images=False,keep_first=False):
    # The marker is applied after the first stroke, before wait or wipe.
    receiver=tuple(v*factor for v in PRINT)
    tracked=follow(doc,3,None,None,receiver)
    stages=tracked["stages"]
    marked=stages[0]["marked"]["mass_mg"]
    assert all(abs(a["balance_error"]["mass_mg"]) < 2e-5 for a in stages)
    assert stages[-1]["on_brushes"]["flat"]["mass_mg"]==0
    assert stages[0]["in_receiver"]["native_volume"]==0
    stages=[s for s in stages if s["op"]=="stroke"]
    stroke_revisions = {s["revision"] for s in stages}
    pictures={}
    panels={}
    with Engine(doc) as brush:
        for rev,action in enumerate(doc["actions"],1):
            brush.apply(action)
            if rev in (3, stages[0]["revision"]):
                stage = "first_pass" if rev==3 else "overpainted"
                panels[stage] = surface_reading(brush,factor)
                if keep_first:
                    pictures[stage] = Image.frombytes("RGB",(brush.width,brush.height),brush.pixels()[2])
            if rev in stroke_revisions:
                state=brush.stats()
                assert abs(state["balance_error"]) < 3e-5*state["supplied"]
                if rev != stages[0]["revision"]:
                    assert state["last_stroke"]["picked_up"] == 0
        if images:
            pictures["final"]=Image.frombytes("RGB",(brush.width,brush.height),brush.pixels()[2])
    for i in (1,2):
        p=stages[i]
        assert abs(p["in_receiver"]["mass_mg"]-stages[i-1]["in_receiver"]["mass_mg"]-p["deposited"]["mass_mg"])<1e-6
    row=dict(surface=panels,marked_mg=marked,marked_tagged_fraction=stages[0]["marked"]["native_tagged_volume"]/stages[0]["marked"]["native_volume"],
             picked_up_mg=stages[0]["picked_up"]["mass_mg"],returned_during_pull_mg=stages[0]["deposited"]["mass_mg"],
             carried_mg=stages[0]["on_brushes"]["flat"]["mass_mg"],whole_brush_mg=panels["overpainted"]["whole_brush_mg"],
             print_mg=[s["deposited"]["mass_mg"] for s in stages[1:]],
             printed_tagged_fraction=[s["deposited"]["native_tagged_volume"]/s["deposited"]["native_volume"]
                                      if s["deposited"]["native_volume"]>0 else None for s in stages[1:]],
             final_wipe_mg=tracked["stages"][-1]["wiped"]["mass_mg"])
    row["carried_stores_mg"] = {key: value["mass_mg"] for key,value in stages[0]["brush_stores"]["flat"].items()}
    assert abs(sum(row["carried_stores_mg"].values())-row["carried_mg"])<1e-6
    assert abs(row["carried_mg"]-sum(row["print_mg"])-row["final_wipe_mg"])<2e-5
    return row,pictures


def internal_load_trials():
    # Fork after the wiped brush has recovered its exterior coat. Fresh paint
    # added here has the same two colors and zero first-stroke origin.
    rows = []
    for support in ("smooth", "prepared"):
        base = recipe(support, 4, .86, "wipe")
        for dose in (0., .01, .10, .25, .5, 1.):
            for placement in (("belly","tip") if dose else ("none",)):
                load = dict(op="load", brush="flat", mode="topup", mass_mg=dose,
                            color="#ba4926", donor_color="#234ba0", tracer=.5,
                            tip_fraction=int(placement=="tip"), coat_fraction=0)
                actions = [*base["actions"][:5], load, *base["actions"][5:]]
                stages = follow(dict(base, actions=actions), 3)["stages"]
                before, after, first, second, wipe = stages[2:]
                stores = before["brush_stores"]["flat"]
                for store, original in stores.items():
                    assert abs(original["mass_mg"]-after["brush_stores"]["flat"][store]["mass_mg"]) < 1e-7
                recovered = before["on_brushes"]["flat"]["mass_mg"]
                prints = [s["deposited"]["mass_mg"] for s in (first,second)]
                assert abs(recovered - sum(prints) - wipe["wiped"]["mass_mg"]) < 1e-6
                rows.append(dict(support=support, internal_load_mg=dose, placement=placement,
                                 carried_mg=recovered, print_mg=prints, wipe_mg=wipe["wiped"]["mass_mg"]))
    return rows


def support_panel(sheet, left, line, caption, image):
    labels = ImageDraw.Draw(sheet)
    top = 32 + 152 * line
    labels.text((left, top), caption, fill="black")
    sheet.paste(image.crop((0, 0, 256, 114)), (left, top+18))
    detail = image.crop((105, 43, 169, 91)).resize((128, 96), Image.Resampling.NEAREST)
    sheet.paste(detail, (left+260, top+18))
    labels.text((left+260, top+120), "Native cells at 2x", fill="black")


def print_panel(sheet, offset, image, row):
    labels = ImageDraw.Draw(sheet)
    top = 175 * ((offset+4)//4)
    labels.text((4, top+4), f"Return offset {offset*.05:+.1f} mm / same load", fill="black")
    panels = [((0, 0, 256, 114), 4, "Overpainted pull"),
              ((280, 106, 440, 206), 264, "First print"),
              ((430, 196, 590, 298), 428, "Second print")]
    for crop, left, caption in panels:
        sheet.paste(image.crop(crop), (left, top+25))
        labels.text((left, top+140), caption, fill="black")
    labels.text((4, top+157), f"From first stroke   {row['carried_mg']:.3f} mg carried", fill="black")
    for mass, left in zip(row["print_mg"], (264,428)):
        labels.text((left, top+157), f"{mass:.3f} mg printed", fill="black")


def main(export):
    OUT.mkdir(parents=True,exist_ok=True)
    rows=[]
    sheet=Image.new("RGB",(590,3*175),"#faf8f4")
    supports=Image.new("RGB",(820,490),"#faf8f4")
    labels=ImageDraw.Draw(supports)
    for j,ground in enumerate(("Sealed smooth control","Effective primed cotton")):
        labels.text((8+404*j,8),ground,fill="black")
    for support in ("smooth","prepared"):
        for charge in (.20,.86):
            for offset in (-4,0,4):
                doc=recipe(support,offset,charge)
                show=support=="prepared" and charge==.86
                row,views=run(doc,1,show,keep_first=offset==4)
                if offset == 4:
                    left = 8 if support == "smooth" else 412
                    if charge == .86:
                        support_panel(supports, left, 0, "Loaded pass", views["first_pass"])
                        support_panel(supports, left, 2, "Loaded wet return, +0.2 mm", views["overpainted"])
                    else:
                        support_panel(supports, left, 1, "Light pass", views["first_pass"])
                rows.append(dict(support=support,charge=charge,offset_px=offset,pitch_um=50,condition="wet",**row))
                if show:
                    rows[-1]["first_print_source_by_receiver_mg"] = first_print_map(doc,row["print_mg"][0])
                    print_panel(sheet, offset, views["final"], row)
                    if offset==4 and export:
                        export.write_text(json.dumps(doc)+"\n")
    for condition in ("set","wipe"):
        row,_=run(recipe("prepared",4,.86,condition),1)
        if condition=="set":
            assert row["carried_mg"]==0
        rows.append(dict(support="prepared",charge=.86,offset_px=4,pitch_um=50,condition=condition,**row))
    for offset in (-4,0,4):
        row,_=run(recipe("prepared",offset,.86,factor=2),2)
        rows.append(dict(support="prepared",charge=.86,offset_px=offset,pitch_um=25,condition="wet",**row))
    supports.save(OUT/"Support-comparison.png")
    sheet.save(OUT/"Three-landings.png")
    save(OUT/"comparison.json",dict(kernel=NATIVE_ID,engine=ENGINE_ID,offset_unit_um=50,rows=rows))
    save(OUT/"internal-load.json",dict(kernel=NATIVE_ID,engine=ENGINE_ID,rows=internal_load_trials()))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export",type=Path)
    main(parser.parse_args().export)
