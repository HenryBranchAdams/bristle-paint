"""Attribute the three archived Thaw at Dusk foreground pulls."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image, ImageDraw

from engine import Engine, ENGINE_ID, NATIVE_ID, TRANSFER_KINDS
from live_squeeze import EVENT
from thaw_shoreline import CROP, FIXTURES, PREFIX, REFERENCE, read_study

STOP = PREFIX + 3
FIELDS = ("amount", "mobile", "tracer", "free_surface_um")
BASE_NAMES = ("bare primer", "set paint", "mobile underpaint")
ZONES = (.0, .30, .68, .86, 1.01)


def state(brush):
    x, y, w, h = CROP
    _, _, rgb = brush.pixels(CROP)
    fields = {name: np.asarray(brush.surface(name, CROP)).reshape(h, w).copy() for name in FIELDS}
    return np.frombuffer(rgb, dtype=np.uint8).reshape(h,w,3).copy(), fields


def trace(brush, action):
    blocks = []
    brush.apply(action, transfer_sink=lambda data: blocks.append(bytes(data)))
    return np.frombuffer(b"".join(blocks), dtype=EVENT)


def project(points):
    x, y, w, h = CROP
    gr_y, gr_x = np.mgrid[y:y+h,x:x+w]+.5
    xy = np.stack((gr_x,gr_y), axis=-1)
    j = np.array(points, dtype=float)[:, 1:3]
    starts = j[:-1]
    travel = j[1:]-starts
    lengths = np.linalg.norm(travel, axis=1)
    arcs = np.r_[0, lengths.cumsum()]
    distance = np.full((h, w), float("inf"))
    fraction = np.zeros((h, w))
    cross = np.zeros((h,w))
    for i, (start,v,length) in enumerate(zip(starts,travel,lengths,strict=True)):
        delta = xy-start
        t = np.clip(np.sum(delta*v, axis=-1)/length**2, 0, 1)
        dsquared = np.square(delta-t[...,None]*v).sum(axis=-1)
        better = dsquared < distance
        distance = np.minimum(distance, dsquared)
        fraction[better] = ((arcs[i]+t*length)/arcs[-1])[better]
        cross[better] = ((v[0]*delta[...,1]-v[1]*delta[...,0])/length)[better]
    return fraction, np.sqrt(distance), cross, float(arcs[-1])


def transfer_summary(events):
    lengths = len(TRANSFER_KINDS)
    return {kind: {"count": int(n), "volume": float(amount), "blue": float(tag)}
            for kind,n,amount,tag in zip(TRANSFER_KINDS,
                         np.bincount(events["kind"], minlength=lengths),
                         np.bincount(events["kind"], weights=events["volume"], minlength=lengths),
                         np.bincount(events["kind"], weights=events["donor"], minlength=lengths),strict=True)}


def by_cell(events, plane, selected):
    x,y,w,h = CROP
    ids = (events["y"][selected]-y)*w+events["x"][selected]-x
    return np.bincount(ids, weights=events[plane][selected], minlength=w*h).reshape(h,w)


def classify(original):
    return np.select([original["amount"]==0, original["mobile"]<=1e-8], [0,1], default=2)


def category_rows(selected, events, final, before, grids, residual, scale, unit):
    out = {}
    for name, m in selected.items():
        pos = m[events["y"]-CROP[1],events["x"]-CROP[0]]
        transfers = transfer_summary(events[pos])
        net = (final["amount"][m]-before["amount"][m]).sum(dtype=float)/scale**2
        later = (final["tracer"][m]-before["tracer"][m]).sum(dtype=float)/scale**2
        d = residual["volume"][m]
        tag = residual["donor"][m]
        fl = grids["volume"][1:,:, :][:,m].sum(axis=0)*scale**2*unit
        pushing = (residual["volume"]*scale**2*unit)[m]
        out[name]=dict(
            sites=int(m.sum()), deposited_on_sites=int((fl>0).sum()), sites_with_at_least_5um_deposit=int((fl>=5).sum()),
            sites_w_pressure_gain_only=int(((fl==0)&(pushing>1e-3)).sum()),
            net_paint=float(net), net_blue=float(later),
            inferred_pressure_net=float(d.sum()),
            inferred_pressure_positive=float(d[d>0].sum()),
            inferred_pressure_negative=float(d[d<0].sum()),
            inferred_tagged_pressure_net=float(tag.sum()),
            inferred_tagged_pressure_positive=float(tag[tag>0].sum()),
            routes=transfers)
    return out


def ownership(events, hair_count, selected):
    # Direct tip/flank deposits only. Paired pinning and post-contact flow have no single hair owner.
    x,y,w,h = CROP
    rows = events[np.isin(events["kind"],(1,2)) & (events["first_hair"]>=0)]
    ids = ((rows["y"]-y)*w+rows["x"]-x)*hair_count+rows["first_hair"]
    counts = np.bincount(ids, weights=rows["volume"], minlength=h*w*hair_count).reshape(h,w,hair_count)
    summed = counts.sum(axis=2)
    meaningful = counts>= (.01*summed[...,None])
    maximum = counts.max(axis=2)
    total = np.where(summed>0,maximum/np.maximum(summed,1e-13),0)
    out = {}
    for label, m in selected.items():
        ok = m & (summed >= .005)
        values = meaningful[ok].sum(axis=1)
        out[label]=dict(sites_at_least_3p2um_direct=int(ok.sum()),
            median_primary_hair_fraction=float(np.median(total[ok])) if np.any(ok) else None,
            median_meaningful_contributors=float(np.median(values)) if np.any(ok) else None,
            multi_hair_sites=int((values>1).sum()))
    return out


def overlap_oracle(events, hair_count, grids, residual, scale, unit):
    """Remove the strongest recorded adjacent group at each site without rerunning transport."""
    x,y,w,h = CROP
    direct = events[np.isin(events["kind"],(1,2)) & (events["first_hair"]>=0)]
    ids = ((direct["y"]-y)*w+direct["x"]-x)*hair_count+direct["first_hair"]
    units = scale**2*unit
    amount = np.bincount(ids, weights=direct["volume"], minlength=h*w*hair_count).reshape(h*w,hair_count)*units
    eligible = amount.sum(axis=-1)>=5
    amount = amount[eligible]
    total = grids["volume"][1:].sum(axis=0).ravel()[eligible]*units
    pressure_gain = np.maximum(0,residual["volume"].ravel()[eligible]*units)
    best_two = np.argsort(amount,axis=1)[:,-2:]
    result = dict(sites_with_at_least_5um_direct=int(eligible.sum()),
                  median_strongest_pair_ordinal_gap=float(np.median(np.abs(np.diff(best_two,axis=1)))))
    for size in (1,2,3,4):
        removable = np.stack([amount[:,i:i+size].sum(axis=1) for i in range(hair_count-size+1)]).max(axis=0)
        fluence = total - removable
        result[str(size)] = dict(fraction_remaining_at_least_1um=float(np.mean(fluence>=1)),
                             fraction_with_original_pressure_gain=float(np.mean(fluence+pressure_gain>=1)))
    return result


def paint_route_grid(grids, residual, scale, unit):
    img = np.array([241.,233.,218.])[None,None,:] * np.ones(grids["volume"].shape[1:]+(1,))
    cmap = ("#e3ba8a","#b26339","#688ea0","#f9d26f","#b2a45c","#647dad")
    for i,color in enumerate(cmap[1:],1):
        a = (1.-np.exp(-np.maximum(0,grids["volume"][i])*scale**2*unit/5))[...,None]*.74
        rgb = [int(color[p:p+2],16) for p in (1,3,5)]
        img = (1-a)*img + a*np.array(rgb)
    a=(1-np.exp(-np.maximum(0,residual["volume"])*scale**2*unit/4))[...,None]*.80
    img=(1-a)*img+a*np.array([41,82,166])
    return np.rint(img).clip(0,255).astype(np.uint8)


def phase_table(events, action):
    points=np.array(action["points"])
    times = points[:,0]
    length = times[-1]
    return {f"{lo:g}–{hi:g} stroke fraction":transfer_summary(events[(events["ms"]>=lo*length)&(events["ms"]<hi*length+1.e-6)])
            for lo,hi in zip(ZONES[:-1],ZONES[1:],strict=True)}


def save_figure(afters, output):
    w,h = CROP[2:]
    dx,dy=w+12,h+40
    panel=Image.new("RGB",(3*dx+12,3*dy+28),"#f1e9db")
    draw=ImageDraw.Draw(panel)
    draw.text((12,6),"Thaw at Dusk · native shoreline transfer", fill="#303637")
    for i,(title,before,after,route) in enumerate(afters):
        y=i*dy+28
        for j,(lab,img) in enumerate((("Before",before),("After",after),("Gross brush deposits + pressure gain",route))):
            x=j*dx+8
            draw.text((x,y),title+" · "+lab, fill="#303637")
            panel.paste(Image.fromarray(img), (x,y+17))
    draw.text((9,3*dy+14),"Dark blue on the route map marks positive net pressure transport. Gold marks the peeling sheet.", fill="#303637")
    panel.save(output/"shoreline-routes.png")


def run(study, output, keep_tapes):
    data = read_study(study)
    actions = data.pop("actions")
    output.mkdir(parents=True, exist_ok=True)
    t = perf_counter()
    afters, rows = [], []
    x,y,w,h = CROP
    with Engine(data) as brush:
        for i,a in enumerate(actions[:PREFIX],1):
            brush.apply(a)
            if i % 25 == 0:
                print("Prefix",i,"seconds",round(perf_counter()-t,2),flush=True)
        before_rgb, original = state(brush)
        prefix = dict(rgb_hash=sha256(before_rgb).hexdigest(),
                      materials={name: sha256(arr).hexdigest() for name,arr in original.items()},
                      inventory=brush.brush_inventory("middle"))
        assert prefix["rgb_hash"] == REFERENCE["prefix_rgb_sha256"]
        scale, unit = brush.pixels_per_unit, data["canvas"]["ground_map"]["paint_unit_um"]
        for revision in range(PREFIX+1, STOP+1):
            a=actions[revision-1]
            s, dist, cross, length = project(a["points"])
            rgb_before, before = state(brush)
            tape=trace(brush,a)
            final_rgb,final=state(brush)
            stats=brush.stats()
            assert sha256(final_rgb).hexdigest() == REFERENCE["stroke_rgb_sha256"][revision-PREFIX-1]
            mask=(tape["x"]>=x)&(tape["x"]<x+w)&(tape["y"]>=y)&(tape["y"]<y+h)
            events=tape[mask]
            grids={plane: np.stack([by_cell(events,plane,events["kind"]==k) for k in range(len(TRANSFER_KINDS))]) for plane in ("volume","donor")}
            residual={plane:(final[field].astype(float)-before[field])/scale**2-(grids[plane][1:].sum(axis=0)-grids[plane][0])
                      for plane,field in (("volume","amount"),("donor","tracer"))}
            classified=classify(before)
            by_bed={name:classified==i for i,name in enumerate(BASE_NAMES)}
            by_progress={f"{lo:g}–{hi:g} arc fraction":(s>=lo)&(s<hi)&(dist<=32)
                         for lo,hi in zip(ZONES[:-1],ZONES[1:],strict=True)}
            row=dict(revision=revision, rgb_hash=sha256(final_rgb).hexdigest(), length_mm=length*.05,
                     global_routes=transfer_summary(tape), time_routes=phase_table(tape,a),
                     observed_crop_routes=transfer_summary(events), samples_by_initial_surface=category_rows(
                        by_bed,events,final,before,grids,residual,scale,unit),
                     samples_by_handle_arc=category_rows(by_progress,events,final,before,grids,residual,scale,unit),
                     direct_ownership=ownership(events,stats["brushes"]["middle"]["hairs"],by_bed|by_progress),
                     fixed_tape_overlap=overlap_oracle(events,stats["brushes"]["middle"]["hairs"],grids,residual,scale,unit),
                     full_actor_stats=stats["last_stroke"], paint_residual=stats["balance_error"],
                     tagged_residual=stats["tracer"]["supplied"]-stats["tracer"]["wiped"]-
                        sum(stats["tracer"]["on_brushes"].values())-brush.lib.bp_canvas_donor(brush.handle),
                     inventory=brush.brush_inventory("middle"))
            if keep_tapes:
                np.savez_compressed(output/f"stroke-{revision}.npz",events=events, s=s, cross=cross, distance=dist,
                    **{name+"_before":arr for name,arr in before.items()}, **{name+"_after":arr for name,arr in final.items()},
                    **{name+"_routes":arr for name,arr in grids.items()}, **{name+"_pressure_residual":arr for name,arr in residual.items()})
            afters.append((str(revision),rgb_before,final_rgb,paint_route_grid(grids,residual,scale,unit)))
            rows.append(row)
            print("Measured",revision,len(events),"events",flush=True)
    save_figure(afters,output)
    report = dict(engine=ENGINE_ID,kernel=NATIVE_ID,source_sha256=sha256(study.read_bytes()).hexdigest(),
        crop=CROP,pitch_um=50,pressure_measurement="net canvas change minus signed brush exchange while resting flow is off",
        bed_measurement="classes use each stroke's pre-contact fields, including material from earlier pulls",
        prefix=prefix,results=rows,elapsed_s=perf_counter()-t)
    (output/"trace.json").write_text(json.dumps(report,indent=2)+"\n")


if __name__ == "__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("study",type=Path,nargs="?",default=FIXTURES/"thaw-shoreline.json.gz")
    cli.add_argument("--output",type=Path,required=True)
    cli.add_argument("--keep-tapes",action="store_true")
    a=cli.parse_args()
    run(a.study,a.output,a.keep_tapes)
