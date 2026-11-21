"""Test retained bristle bend against published release offsets and matched second contacts."""
import csv
import math
from pathlib import Path
from statistics import fmean

from rework_trials import Engine, ROOT, save
from engine import HAIR_FIELDS, NATIVE_ID
from material_grid import regrid

OUT = ROOT / "outputs/paint-physics/evidence/retained-bend"
DATA = ROOT / "outputs/flat-oil-footprint/evidence/guelzow-deflection.csv"
MM = .2


def study(width, application, sign, limit, scale=1, turn=0, wait=0, separate=False, dry_slide=False):
    travel = application / math.sqrt(2) / MM
    ground = dict(sample_id="flat rigid plane", width=1, height=1, pitch_mm=[35.2, 12.8],
                  mm_per_unit=MM, full_indent_um=travel*MM*1000, paint_unit_um=40, datum_um=0,
                  height_um_f32le="AAAAAA==")
    peak = 0 if dry_slide else 1
    press = dict(op="stroke", brush="flat", points=[
        [0, 63, 32, 0, 90], [1000, 63+sign*travel, 32, peak, 90],
        [11000, 63+sign*travel, 32, peak, 90], [12000, 63, 32, 0, 90]])
    printer = "spare" if separate else "flat"
    # Move through air, rotate, then stamp vertically at the same spot after
    # both directions of conditioning. No paint is present on the first coupon.
    stamp = dict(op="stroke", brush=printer, points=[
        [0, 110, 32, 0, 90], [100, 135, 32, 0, 90+turn],
        [200, 135, 32, .5, 90+turn], [250, 135, 32, .5, 90+turn], [300, 135, 32, 0, 90+turn]])
    actions = [press]
    if wait:
        actions.append(dict(op="wait", seconds=wait))
    actions += [dict(op="load", brush=printer, color="#2346b2", amount=.75, tracer=1), stamp]
    doc = dict(format="bristle-paint/1", canvas=dict(width=176, height=64, ground_map=ground),
               brushes={"flat":width/MM, "spare":width/MM}, footprint="cell_integral", seed=2026, actions=actions)
    if limit is not None:
        doc["retained_bend_mm"] = {"flat":limit}
    return regrid(doc,scale)


def observe(doc):
    scale = doc["canvas"].get("pixels_per_unit",1)
    snapshots = {}
    with Engine(doc) as brush:
        def hair_sample(ms):
            if round(ms) in (0,1000,11000,12000):
                values = brush.hair_states("flat")
                snapshots[round(ms)] = [fmean(values[k::len(HAIR_FIELDS)])*MM/scale for k in (2,3)]
        brush.apply(doc["actions"][0], observer=hair_sample, interval_ms=1)
        assert len(snapshots)==4 and brush.canvas_amount()==0
        for action in doc["actions"][1:]:
            brush.apply(action)
        amount = brush.surface("amount")
        total = sum(amount)
        assert total>0
        width = doc["canvas"]["width"]
        center = [sum(q*((i%width if axis==0 else i//width)+.5) for i,q in enumerate(amount))*MM/(scale*total)
                  for axis in (0,1)]
        stats = brush.stats()
        assert abs(stats["balance_error"])<4e-6*stats["supplied"]
    return dict(tip_center_mm=snapshots, print_center_mm=center, stamp_volume=stats["on_paper"],
                balance_error=stats["balance_error"])


def mirrored(width, application, limit, prepare=None, **kwargs):
    pair = []
    for sign in (-1,1):
        doc = study(width,application,sign,limit,**kwargs)
        if prepare:
            prepare(doc,sign)
        pair.append(observe(doc))
    left,right = pair
    def difference(a,b):
        return [(y-x)/2 for x,y in zip(a,b)]
    return dict(tip_mm={t:difference(left["tip_center_mm"][t],right["tip_center_mm"][t])
                        for t in left["tip_center_mm"]},
                print_mm=difference(left["print_center_mm"],right["print_center_mm"]),
                left=left,right=right)


def controls():
    rows = {}
    for name,options in (("immediate",{}),("rotated",dict(turn=90)),("waited",dict(wait=5)),
                         ("spare",dict(separate=True)),("airborne",dict(dry_slide=True))):
        rows[name]=mirrored(3,10.5,1.25,**options)
    held = rows["immediate"]["tip_mm"][12000]
    x,y = rows["immediate"]["print_mm"]
    assert abs(held[0]+1.25)<1e-4 and abs(held[1])<1e-4
    assert x < -1 and abs(y)<.08
    rx,ry = rows["rotated"]["print_mm"]
    assert ry < -1 and abs(rx)<.08
    assert rows["waited"]["print_mm"]==rows["immediate"]["print_mm"]
    assert all(abs(v)<1e-5 for name in ("spare","airborne") for v in rows[name]["print_mm"])
    # All hairs contact both levels during the short drag. The elevated plane
    # supplies more solid overlap at exactly the same commanded indentation.
    for name,datum in (("level",0),("elevated",-.2)):
        def short_drag(doc,sign):
            ground=doc["canvas"]["ground_map"]
            ground["datum_um"]=datum*ground["full_indent_um"]
            doc["tip_recession_um"]={"flat":[[0,0],[1,0]]}
            doc["actions"][0]["points"]=[[0,63,32,.4,90],[1000,63+sign*2.5,32,.4,90],
                                         [11000,63+sign*2.5,32,.4,90],[12000,63+sign*2.5,32,0,90]]
        row=mirrored(3,10.5,1.25,prepare=short_drag)
        # Remove the imposed half-millimeter separation of the two lifted handles.
        row["relative_to_final_handle_mm"]=row["tip_mm"][12000][0]-.5
        rows[name]=row
    assert abs(rows["level"]["relative_to_final_handle_mm"]+.2)<1e-4
    assert abs(rows["elevated"]["relative_to_final_handle_mm"]+.3)<1e-4
    # Change command sampling while keeping path, clock and pressure identical.
    def subdivide(doc,sign):
        points=doc["actions"][0]["points"]
        sampled=[points[0]]
        for left,right in zip(points,points[1:]):
            for k in range(1,6):
                sampled.append([a+(b-a)*k/5 for a,b in zip(left,right)])
        doc["actions"][0]["points"]=sampled
    rows["subdivided"]=mirrored(3,10.5,1.25,prepare=subdivide)
    assert math.dist(rows["subdivided"]["print_mm"],rows["immediate"]["print_mm"])<.01
    return rows


def main():
    with DATA.open() as f:
        brushes = [{k:float(v) for k,v in row.items()} for row in csv.DictReader(f)]
    # Choose the single through-origin slope on two alternating sizes, then
    # use the same coefficient for both unseen sizes and a second grid pitch.
    fit = [brushes[i] for i in (0,2)]
    ratio = sum(b["length_mm"]*b["median_mm"] for b in fit)/sum(b["length_mm"]**2 for b in fit)
    constant = fmean(b["median_mm"] for b in fit)
    rows = []
    for b in brushes:
        for scale in (1,4):
            for name,limit in (("original",None),("length",ratio*b["length_mm"]),("constant",constant)):
                result = mirrored(b["width_mm"],b["application_mm"],limit,scale=scale)
                reading = math.hypot(*result["tip_mm"][12000])
                rows.append(dict(size=int(b["size"]),split="fit" if b in fit else "check",scale=scale,
                                 rule=name,limit_mm=limit,published_median_mm=b["median_mm"],
                                 absolute_error_mm=abs(reading-b["median_mm"]),**result))
    save(OUT/"release.json",dict(kernel=NATIVE_ID, fitted_sizes=[2,8], checked_sizes=[4,12],
                                 length_fraction=ratio,constant_mm=constant,rows=rows))
    save(OUT/"touchdown.json",controls())
    save(OUT/"press-lift-stamp.json",study(3,10.5,1,ratio*14,4))


if __name__ == "__main__":
    main()
