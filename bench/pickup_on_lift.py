"""Separate repeated blue pickup from the amount removed at each bristle visit."""
import ctypes as ct
import hashlib
import json
from contextlib import contextmanager

import numpy as np
from PIL import Image, ImageDraw

from flick_surface import DONOR, geometry
from lift_gesture_replay import receiver_actions
from live_squeeze import EVENT
from press_impression import action
from pose_clock import retime_stroke
from sliding_release import recovery_kernel
from support_handoff import Engine, check_ledger, surface
from wet_tile import NATIVE_ID, ROOT, baseline, save

OUT = ROOT/"outputs/paint-physics/evidence/pickup-on-lift"
WINDOW = (496, 529)


@contextmanager
def pickup_kernel():
    # A second compression history reads exactly the same handle samples.
    # Only the two local pickup coefficients can read its resulting release.
    # Hair motion, normal reach, displacement and all deposit routes use the
    # primary history. Consequences of altered uptake may propagate thereafter.
    swaps = [
        ("struct Hair {", "struct Hair {\n    float alternate_peel=0;"),
        ("struct Engine {", "static int pickup_mask=0;\nstatic float pickup_widths=0;\nstruct Engine {\n    ContactHistory alternate_history;"),
        ("float width) {\n        float pressure = float(p.pressure);",
         "float width, float recovery_length=recovery_widths) {\n        float pressure = float(p.pressure);"),
        ("(recovery_widths>0 ? slide/(width*recovery_widths) : 0.f)",
         "(recovery_length>0 ? slide/(width*recovery_length) : 0.f)"),
        ("ContactHistory history;", "ContactHistory history;\n        alternate_history={};"),
        ("float unloading = history.unload", "float alternate_unload=alternate_history.unload(p,cs,sn,ux,uy,delta,swept,b.width,pickup_widths);\n        float unloading = history.unload"),
        ("float offset = a.u", "a.alternate_peel=alternate_unload * sheet_contact * ease((wet + .30f * surface_wet) / .62f) * (1.f - skim);\n            float offset = a.u"),
        ("if (!entering && unloading > 0)", """if (gap>0) {
                float reach=.15f*a.alternate_peel*(.55f+.45f*a.flex)/(1.f+a.u*a.u);
                a.alternate_peel *= reach>0 ? unit(1.f-gap/reach) : 0.f;
            }
            if (!entering && unloading > 0)"""),
        ("float entrained = 0;", """float grip_peel=pickup_mask&1 ? a.alternate_peel : peel;
                float film_peel=pickup_mask&2 ? a.alternate_peel : peel;
                float entrained = 0;"""),
        ("(1.f - .985f * peel)", "(1.f - .985f * grip_peel)"),
        ("available * wet_core * (1.f - peel)", "available * wet_core * (1.f - film_peel)"),
    ]
    api = 'extern "C" void probe_pickup(int mask,float alternate){pickup_mask=mask;pickup_widths=alternate;}'
    with recovery_kernel(api, swaps) as lib:
        lib.recovery_settings.argtypes = [ct.c_float, ct.c_int]
        lib.probe_pickup.argtypes = [ct.c_int, ct.c_float]
        lib.recovery_settings.restype = lib.probe_pickup.restype = None
        def select(motion, alternate, mask, resolution=1):
            lib.recovery_settings(motion, resolution)
            lib.probe_pickup(mask, alternate)
        yield select


def run(select, doc, support, motion, alternate, mask, refinement, aged=False, speed=1, midpoint_pressure=None):
    study = geometry(doc, support, large=True)
    study.pop("leveling")
    study["brushes"]["flat"] = 50
    assert study["wet_exchange"] == "coated_contact"
    blue, _, wipe, red = study["actions"][:4]
    with Engine(study) as brush:
        select(0,0,0)
        for a in (blue,DONOR,wipe):
            brush.apply(a)
        if aged:
            brush.apply(dict(op="wait", seconds=13*study["open_seconds"]))
        brush.apply(dict(red,amount=.86))
        donor = hashlib.sha256(surface(brush,"tracer")).hexdigest()
        select(motion,alternate,mask,refinement)
        chunks = []
        stroke = action("filmed","moving")
        if midpoint_pressure is not None:
            points = stroke["points"]
            i = next(i for i,r in enumerate(points) if r[0]==WINDOW[0])
            assert points[i+1][0]==WINDOW[1]
            mid = [(a+b)/2 for a,b in zip(points[i],points[i+1])]
            mid[3] = midpoint_pressure
            stroke=dict(stroke,points=[*points[:i+1],mid,*points[i+1:]])
        stroke, clock = retime_stroke(stroke,study,*WINDOW,speed)
        prefix = []
        def observe(ms):
            if ms == WINDOW[0]:
                h=hashlib.sha256(surface(brush,"amount"))
                h.update(surface(brush,"tracer"))
                h.update(brush.hair_states("flat"))
                prefix.append(h.hexdigest())
        brush.apply(stroke, observer=observe, interval_ms=.1,
                    transfer_sink=lambda block:chunks.append(bytes(block)))
        assert len(prefix)==1
        events = np.frombuffer(b"".join(chunks),dtype=EVENT)
        positive = events[(events["kind"]==0) & (events["donor"]>0)]
        window = positive[(positive["ms"]>=WINDOW[0]) & (positive["ms"]<clock["new_end_ms"])]
        def field(weights=None):
            return np.bincount(window["y"]*brush.width+window["x"], weights=weights,
                               minlength=brush.height*brush.width).reshape(brush.height,brush.width)
        counts, amounts = field(), field(window["donor"])
        held, error = check_ledger(brush)
        repainted = events["donor"][events["kind"]!=0].sum()
        np.testing.assert_allclose(positive["donor"].sum()-repainted, held, atol=2e-5)
        snapshot = Image.frombytes("RGB",(brush.width,brush.height),brush.pixels()[2]).crop((0,0,200,160))
        select(0,0,0)
        prior = held
        prints = []
        for a in receiver_actions(doc):
            bed = surface(brush,"amount")
            def check_clean(chunk):
                e=np.frombuffer(chunk,dtype=EVENT)
                assert not bed[e["y"],e["x"]].any()
            brush.apply(a,transfer_sink=check_clean)
            after, err = check_ledger(brush)
            stats = brush.stats()["tracer"]
            net = stats["last_deposited"]-stats["last_picked_up"]
            np.testing.assert_allclose(prior-after,net,atol=.0001)
            prints.append(float(net))
            prior, error = after, max(err,error)
        return dict(support=support, motion_widths=motion, alternate_widths=alternate,
                    pickup_mask=mask, refinement=refinement, speed=speed, midpoint_pressure=midpoint_pressure, set_donor=aged, donor_sha256=donor, window_start_sha256=prefix[0],
                    held=held, prints=prints, max_ledger_error=error, gross_blue=float(positive["donor"].sum()),
                    returned_blue=float(repainted), window_gross=float(amounts.sum()), window_events=len(window),
                    window_sites=int(np.count_nonzero(counts)),
                    window_by_contact={s:float(window["donor"][window["contact"]==k].sum())
                                       for k,s in ((1,"solid"),(2,"bridge"),(3,"immersed"))}), counts, amounts, snapshot


def contributions(a,b):
    # At each common site Q = number of positive transfers * mean blue per
    # transfer. Symmetrize the finite difference so the two terms add exactly.
    ca,qa = a
    cb,qb = b
    common = (ca>0) & (cb>0)
    na,nb,va,vb = ca[common],cb[common],qa[common],qb[common]
    ma,mb = va/na,vb/nb
    terms = dict(count_at_shared_sites=float(((nb-na)*(ma+mb)*.5).sum()),
                 amount_per_transfer_at_shared_sites=float(((mb-ma)*(na+nb)*.5).sum()),
                 lost_sites=float(-qa[cb==0].sum()), gained_sites=float(qb[ca==0].sum()))
    np.testing.assert_allclose(sum(terms.values()),qb.sum()-qa.sum(),atol=1e-8)
    return dict(shared_sites=int(common.sum()), net_change=float(qb.sum()-qa.sum()), terms=terms)


def main():
    doc = baseline()
    older = json.loads((ROOT/"outputs/paint-physics/evidence/wet-tiles/support.json").read_text())["fixed_donor"]
    rows, accounting = [], []
    sheet = Image.new("RGB",(3*205,2*181+24),"#f7f4ee")
    draw = ImageDraw.Draw(sheet)
    for j, title in enumerate(("Starter","Travel recovery","Travel recovery / starter pickup")):
        draw.text((4+j*205,4),title,fill="black")
    with pickup_kernel() as select:
        for i,support in enumerate(("smooth","prepared")):
            for n in (1,2):
                maps = {}
                for motion,alt,mask in ((0,0,0),(1,1,0),(1,0,1),(1,0,2),(1,0,3),(0,1,3),(1,1,3)):
                    row,counts,amounts,image=run(select,doc,support,motion,alt,mask,n)
                    maps[motion,alt,mask]=(counts,amounts)
                    rows.append(row)
                    if mask==0 and n==1:
                        old=next(r for r in older if r["support"]==support and r["prepare_widths"]==0 and r["cross_widths"]==motion)
                        assert row["donor_sha256"]==old["donor_sha256"]
                        np.testing.assert_allclose([row["held"],*row["prints"],row["window_gross"]],
                            [old["held"],*old["prints"],old["gross_blue_per_interval"][3]],atol=.0001)
                    if n==1 and (mask==0 or (motion,alt,mask)==(1,0,3)):
                        j=motion if mask==0 else 2
                        sheet.paste(image,(4+205*j,40+i*181))
                        draw.text((4+205*j,23+i*181),support,fill="black")
                for x,y in zip(maps[1,1,0],maps[1,1,3]):
                    np.testing.assert_array_equal(x,y)
                accounting.append(dict(support=support,refinement=n,
                    **contributions(maps[0,0,0],maps[1,1,0])))
            for m in (0,1):
                row,_,_,_=run(select,doc,support,m,0,3,1,aged=True)
                assert row["held"]==0 and row["prints"]==[0,0]
                rows.append(row)
        speeds=[]
        pressures=[]
        for n in (1,2):
            for motion, mask in ((0,0),(1,0),(1,3)):
                group=[]
                for speed in (.5,1.,2.):
                    row,*_=run(select,doc,"prepared",motion,0,mask,n,speed=speed)
                    group.append(row)
                assert len({r["window_start_sha256"] for r in group})==1
                speeds.extend(group)
                matched=group[1]
                for pressure in (.29,.39,.49):
                    row,*_=run(select,doc,"prepared",motion,0,mask,n,midpoint_pressure=pressure)
                    assert row["window_start_sha256"]==matched["window_start_sha256"]
                    if pressure==.39:
                        np.testing.assert_allclose([row["held"],*row["prints"],row["window_gross"]],
                             [matched["held"],*matched["prints"],matched["window_gross"]],atol=1e-6)
                    pressures.append(row)
    study=geometry(doc,"prepared",large=True)
    study.pop("leveling")
    study["brushes"]["flat"]=50
    blue,_,wipe,red=study["actions"][:4]
    study["actions"]=[blue,DONOR,wipe,dict(red,amount=.86),action("filmed","moving"),*receiver_actions(doc)]
    save(OUT/"flick-crossing.json",study)
    save(OUT/"visits.json",dict(kernel=NATIVE_ID,speed_trials=speeds,pressure_trials=pressures,window_ms=WINDOW,rows=rows,contributions=accounting))
    sheet.save(OUT/"Crossing.png")


if __name__=="__main__":
    main()
