"""Follow direct pigment into a lane during actual loss of tip support on the S turn."""
import argparse
import json
from pathlib import Path

import numpy as np

from blue_lanes import chroma
from contact_delivery import start
from curved_contact import ARMS, CASES, curved_path, prepared_fixture
from engine import TRANSFER_KINDS
from flick_loading import stocks
from live_squeeze import EVENT
from support_handoff import check_ledger
from wet_tile import Engine, NATIVE_ID
from wipe_delivery import frame


def footprint(xy, radius, width, height):
    """Visit the core of the projected path only, at native material sites."""
    lo = np.maximum(0, np.floor(xy.min(axis=0) - radius).astype(int))
    hi = np.minimum((width, height), np.ceil(xy.max(axis=0) + radius).astype(int)+1)
    if (hi <= lo).any():
        return np.empty(0, dtype=int), np.empty(0, dtype=int)
    y, x = np.mgrid[lo[1]:hi[1], lo[0]:hi[0]]
    points = np.column_stack([(x+.5).ravel(), (y+.5).ravel()])
    hit = np.any(np.sum((points[:, None] - xy[None])**2, axis=-1) <= radius**2, axis=1)
    return y.ravel()[hit], x.ravel()[hit]


def scan(brush, times, states, action, arc, tape, blank, final, paint):
    width = brush.config['brushes']['flat']
    travel = np.interp(times, np.asarray(action['points'])[:,0], arc)
    alive = np.isin(states[:,:,4], (1,3))
    depth = np.asarray(brush.surface('amount')).reshape(brush.height, brush.width)
    direct = tape[tape['kind']==1]
    report, untouched_tubes = [], []
    for hair in range(alive.shape[1]):
        own = direct[direct['first_hair']==hair]
        open_tip = alive[:,hair]
        edges = np.flatnonzero(np.diff(np.r_[False, ~open_tip, False]))
        for a,b in zip(edges[::2],edges[1::2]):
            if a == 0 or b == len(times) or travel[a] < 2.1*width or travel[b] > 7.8*width:
                continue
            distance = travel[b]-travel[a]
            if distance < .20*width:
                continue
            before = (own['ms'] >= np.interp(travel[a]-.20*width,travel,times)) & (own['ms'] < times[a])
            after = (own['ms'] > times[b]) & (own['ms'] <= np.interp(travel[b]+.20*width,travel,times))
            earlier = float(own['volume'][before].sum())
            later = float(own['volume'][after].sum())
            if min(earlier,later) <= .0001:
                continue
            # Middle half of the suspended tip's projected centerline.
            q0,q1 = travel[a] + .25*distance, travel[a] + .75*distance
            mask = (travel >= q0) & (travel <= q1)
            if not mask.any():
                continue
            radius = .35 * float(np.median(states[mask,hair,5]))
            y,x = footprint(states[mask,hair,2:4],radius,brush.width,brush.height)
            if not len(x):
                continue
            lo_x, hi_x, lo_y, hi_y = x.min(),x.max(),y.min(),y.max()
            inside = (tape["x"] >= lo_x) & (tape["x"] <= hi_x) & (tape["y"] >= lo_y) & (tape["y"] <= hi_y)
            local = tape[inside]
            core = local[np.isin(local["x"] + local["y"] * brush.width, x + y * brush.width)]
            volumes = np.bincount(core["kind"], weights=core["volume"], minlength=len(TRANSFER_KINDS))
            from_self = float(core["volume"][(core["kind"] == 1) & (core["first_hair"] == hair)].sum())
            total = float(volumes[1])
            sample = depth[y, x].astype(float)
            final_volume = float(sample.sum() / brush.pixels_per_unit**2)
            net = float(volumes[1:].sum() - volumes[0])
            # The coupon begins bare and resting flow is off. The residual is
            # the net volume routed by brush pressure across this tube boundary.
            net_pressure_motion = final_volume - net
            sample_um = sample * brush.config["canvas"]["ground_map"]["paint_unit_um"]
            bg, rgb = chroma(blank[y, x]), chroma(final[y, x])
            contrast = (rgb - bg) / (chroma(paint) - bg)
            if not len(core):
                untouched_tubes.append((len(report), y, x))
            report.append(dict(hair=hair, span_widths=float(distance / width), start_ms=float(times[a]), end_ms=float(times[b]),
                               native_sites=len(x), prior_own=earlier, later_own=later, own_in_core=from_self,
                               total_direct_in_core=total, other_fraction=(total-from_self)/total if total else None,
                               volume_by_route=dict(zip(TRANSFER_KINDS, volumes.tolist())),
                               net_pressure_motion=net_pressure_motion, final_volume=final_volume,
                               bare_sites=int((sample_um == 0).sum()), mean_um=float(sample_um.mean()),
                               near_paper_sites=int((contrast < .20).sum()), strong_sites=int((contrast >= .65).sum())))
    return report, untouched_tubes


def pressure_controls(doc, load, case, target, action, record, tubes, initial):
    if not tubes:
        return
    # Compare exactly the same canvas sites as the stock trace, including if
    # the alternate flow changes which tips contact the surface.
    settings = (("disabled", {"squeeze_depth": 0.}),
                ("minimum_film_0.1_um", {"min_conducting_film_um": .1}),
                ("minimum_film_1_um", {"min_conducting_film_um": 1.}))
    for name, settings_override in settings:
        control = dict(doc, wet_rework={**doc["wet_rework"], **settings_override})
        with Engine(control) as brush:
            start(brush, load, case, target)
            np.testing.assert_array_equal(stocks(brush), initial)
            brush.apply(action)
            balance = check_ledger(brush)[1]
            displaced = brush.stats()["last_stroke"]["displaced_volume"]
            if name == "disabled":
                assert displaced == 0
            depth = np.asarray(brush.surface("amount")).reshape(brush.height, brush.width)
            for index, y, x in tubes:
                lane = depth[y, x]
                results = record[index].setdefault("pressure_controls_at_same_sites", {})
                results[name] = dict(bare_sites=int((lane == 0).sum()),
                    final_volume=float(lane.sum(dtype=float) / brush.pixels_per_unit**2),
                    stroke_displacement=displaced, balance=balance)


def run(output):
    receipt={}
    for finer in (False,True):
        doc,paint = prepared_fixture('prepared',finer)
        case_report = {}
        load, path = doc['actions'][:2]
        with Engine(doc) as brush:
            brush.apply(dict(load,amount=.36))
            target = stocks(brush).sum()
        for case,peak in CASES:
            pairs = {}
            for lean in (-.82,.82):
                with Engine(doc) as brush:
                    start(brush, load, case, target)
                    initial = stocks(brush)
                    w = doc["brushes"]["flat"]
                    action,arc,_=curved_path(path,w,peak,ARMS[2],lean)
                    blank=np.frombuffer(brush.pixels()[2],np.uint8).reshape(brush.height,brush.width,3)
                    times,states,blocks=[],[],[]
                    def observe(t):
                        times.append(t)
                        states.append(frame(brush).copy())
                    brush.apply(action,observer=observe,interval_ms=2,transfer_sink=lambda e:blocks.append(bytes(e)))
                    check_ledger(brush)
                    tape=np.frombuffer(b''.join(blocks),EVENT)
                    final=np.frombuffer(brush.pixels()[2],np.uint8).reshape(brush.height,brush.width,3)
                    records, tubes = scan(brush, np.array(times), np.array(states), action, arc, tape, blank, final, paint)
                pressure_controls(doc, load, case, target, action, records, tubes, initial)
                pairs[str(lean)] = records
                print(finer,case,lean,len(records),flush=True)
            case_report[case]=pairs
        receipt['25um' if finer else '50um']=case_report
    output.write_text(json.dumps(dict(kernel=NATIVE_ID,results=receipt),indent=2)+'\n')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    run(args.output)
