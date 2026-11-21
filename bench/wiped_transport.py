"""Follow paint from direct brush landings into the gaps of a wiped stroke on a set coat."""
import hashlib
import json

import numpy as np
from PIL import Image, ImageDraw

from feed_retention import OUT as PREVIOUS, prefix
from lift_gesture_replay import receiver_actions
from live_squeeze import EVENT
from second_pull import image_at
from support_handoff import check_ledger, surface
from wet_tile import Engine, NATIVE_ID, ROOT, save
from wiped_pass import AREA, WINDOW

OUT = PREVIOUS.parent / "scumble-reference"
ARMS = [("Pressure off", 0., 0.), ("Recommended", .25, 0.),
        ("25 um step", .25, 25.), ("12.5 um step", .25, 12.5)]


def profile_persistence(heights, separation):
    """Mean correlation of transverse height profiles at a fixed longitudinal separation."""
    centered = heights-heights.mean(axis=0)
    left = centered[:, :-separation]
    right = centered[:, separation:]
    divisor = np.linalg.norm(left, axis=0)*np.linalg.norm(right, axis=0)
    valid = divisor > 0
    assert np.any(valid)
    return float(np.mean((left*right).sum(axis=0)[valid]/divisor[valid]))


def run(study, prints, peak, squeeze, step):
    with Engine(study) as brush:
        for action in study["actions"][:-1]:
            brush.apply(action)
        start = prefix(brush)
        assert not np.any(surface(brush,"mobile",AREA))
        assert not np.any(surface(brush,"tracer",AREA))
        under = image_at(brush,AREA)
        path = study["actions"][-1]
        action = dict(path, points=[[t,x,y,p*peak/.2,a] for t,x,y,p,a in path["points"]])
        brush.config["wet_rework"]["squeeze_depth"] = squeeze
        pitch = 1000*study["canvas"]["ground_map"]["mm_per_unit"]/brush.pixels_per_unit
        brush.lib.bp_swept_pressure(brush.handle,step/pitch)
        blocks = []
        brush.apply(action,transfer_sink=lambda b:blocks.append(bytes(b)))
        tape = np.frombuffer(b"".join(blocks), EVENT)
        landings = np.zeros((brush.height,brush.width))
        hits = tape[tape["kind"]>0]
        assert not np.any(tape["kind"]==0)
        np.add.at(landings,(hits["y"], hits["x"]), hits["volume"])
        unit = study["canvas"]["ground_map"]["paint_unit_um"]
        direct = landings[WINDOW]*unit*brush.pixels_per_unit**2
        film = surface(brush,"tracer",AREA)[WINDOW].astype(float)*unit
        gap = direct == 0
        state = brush.stats()
        brush_load = state["brushes"]["flat"]["load"]
        deposited = state["last_stroke"]["deposited"]
        assert abs(landings.sum() - deposited)<1e-4
        held, balance = check_ledger(brush)
        rgb = image_at(brush,AREA)
        change = np.abs(rgb[WINDOW].astype(int)-under[WINDOW]).max(axis=2)
        record = dict(prefix=start, deposited=deposited, remaining=brush_load,
            displaced=state["last_stroke"]["displaced_volume"], tagged_remaining=held, balance=balance,
            total_sites=int(gap.size), no_direct=int(gap.sum()), empty_at_lift=int(np.sum(film==0)),
            missed_sites_over_0p1_um=int(np.sum(gap&(film>.1))),
            missed_sites_over_1_um=int(np.sum(gap&(film>1))),
            missed_sites_over_five_codes=int(np.sum(gap&(change>5))),
            missed_volume_fraction=float(film[gap].sum()/film.sum()),
            lateral_rms_um=float(film.std(axis=0).mean()),
            direct_profile_correlation_1mm=profile_persistence(direct,round(1000/pitch)),
            final_profile_correlation_1mm=profile_persistence(film,round(1000/pitch)),
            median_um=float(np.median(film)), clean_prints=[])
        # Return to the same recommended settings for both clean landings so
        # their differences can only follow from the state left by the test pass.
        brush.config["wet_rework"]["squeeze_depth"]=study["wet_rework"]["squeeze_depth"]
        brush.lib.bp_swept_pressure(brush.handle,0.)
        for landing in prints:
            brush.apply(landing)
            s = brush.stats()
            assert s["last_stroke"]["picked_up"] == 0
            _,err = check_ledger(brush)
            record["clean_prints"].append(dict(tagged_deposit=s["tracer"]["last_deposited"], balance=err))
        return record, Image.fromarray(rgb)


def main():
    study=json.loads((PREVIOUS/"wiped-on-set.json").read_text())
    prints=receiver_actions(json.loads((ROOT/"studies/artist-flat.json").read_text()))
    archived=json.loads((PREVIOUS/"light-pressure.json").read_text())["rows"]
    OUT.mkdir(parents=True,exist_ok=True)
    rows=[]
    sheet=Image.new("RGB",(len(ARMS)*267,2*180),"#faf8f4")
    draw=ImageDraw.Draw(sheet)
    for j,peak in enumerate((.05,.20)):
        for i,(name,squeeze,step) in enumerate(ARMS):
            result,img=run(study,prints,peak,squeeze,step)
            if rows:
                assert rows[0]["prefix"]==result["prefix"]
            if name=="Recommended":
                base=next(r for r in archived if r["bed"]=="set" and r["peak"]==peak)
                assert result["deposited"]==base["deposit"]
                assert result["no_direct"]==round(result["total_sites"]*base["no_brush_deposit"])
            rows.append(dict(arm=name,peak=peak,**result))
            x,y=i*267+3,j*180+3
            draw.text((x,y),f"{name} / pressure {peak:.2f}",fill="black")
            sheet.paste(img.crop((0,65,260,145)),(x,y+17))
            detail=img.crop((82,85,151,114))
            sheet.paste(detail.resize((138,58),Image.Resampling.NEAREST),(x,y+106))
    sheet.save(OUT/"Wiped-transport.png")
    save(OUT/"transport.json",dict(kernel=NATIVE_ID,study_sha256=hashlib.sha256((PREVIOUS/"wiped-on-set.json").read_bytes()).hexdigest(),
        window_xywh=[82,85,69,29],rows=rows))


if __name__=="__main__":
    main()
