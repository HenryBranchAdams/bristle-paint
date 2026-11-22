"""Reconcile current tip-track continuity with contact states and oil left on each hair."""
import argparse
from pathlib import Path
import ctypes as ct
import json

import numpy as np
from PIL import Image, ImageDraw

from coat_pulses import FINE
from contact_delivery import extend_body, gesture, start
from material_grid import regrid
from flick_loading import stocks
from live_squeeze import EVENT
from oil_sheet_reference import color_chroma, interval, open_rgb, PHASES, sample_phase, strip
from relief_displacement import kernel
from second_pull import image_at, study
from support_handoff import check_ledger
from thick_track_sources import alignment, shape
from track_runs import photograph, sample_runs
from track_takeover import source_field, track_stats
from wet_tile import Engine, NATIVE_ID, ROOT
from wipe_delivery import frame

OUT = ROOT / "outputs/paint-physics/evidence/group-inventory"
CASES = (("Even", .2, .2), ("Wipe left", .36, .58), ("Loaded", .86, .58))
HOOKS = [
    ("struct Engine {", "struct Engine {\n    float trial_track_gain=0, trial_gate_after=1;"),
    ("        double moving_deposit=0;", """        float trial_direct=1.f;
        if (trial_track_gain>0 && distance>trial_gate_after*width && peel<.01f) {
            // A diagnostic reallocation of already available tip/skin paint.
            // Four fixed root groups have different withholding windows.
            int group = std::min(3, int(2.f * (a.u + 1.f)));
            float phase = distance / (.82f * width) + .25f * group;
            phase -= std::floor(phase);
            float gate = ease((std::abs(phase-.5f)-.08f)/.12f);
            trial_direct = gate*trial_track_gain;
        }
        double moving_deposit=0;"""),
    ("                float skin_left = std::max(0.f, a.skin.amount - from_skin);",
     "                demand *= trial_direct;\n                float skin_left = std::max(0.f, a.skin.amount - from_skin);"),
    ("""                if (trace && qt + qs > 0)
                    trace->record(TransferKind::tip, ix, iy, a.ordinal, a.ordinal, a.contact_kind(),
                                  double(qt) + qs, double(qt) * a.tip.color.tracer + double(qs) * a.skin.color.tracer);""",
     """                if (trace && qt > 0)
                    trace->record(TransferKind::tip, ix, iy, a.ordinal, a.ordinal, a.contact_kind(),
                                  qt, double(qt) * a.tip.color.tracer);
                if (trace && qs > 0)
                    trace->record(TransferKind::tip, ix, iy, a.ordinal, -2, a.contact_kind(),
                                  qs, double(qs) * a.skin.color.tracer);"""),
]
ABI = """
extern "C" void bp_trial_track_gain(Engine *e, float value, float after) {
    e->trial_track_gain=value;
    e->trial_gate_after=after;
}
"""

def stocks_at(state):
    return dict(zip(("tip", "belly", "skin", "pocket"), state[:, (6, 8, 10, 12)].sum(axis=0,dtype=float).tolist()))

def body_maps(tape, brush, rect, action, width, samples):
    x0, x1 = interval((round(action["points"][0][1]),round(action["points"][-1][1])), PHASES["late"])
    left, top, _, height = rect
    late_rect = (x0, top, x1-x0, height)
    amount = brush.config["canvas"]["ground_map"]["paint_unit_um"]
    unit = amount * brush.pixels_per_unit**2
    h = np.asarray(brush.surface("amount", late_rect)).reshape(height, x1-x0) * amount
    strands, net = source_field(tape, late_rect, len(samples[0][1]), unit)
    direct_depth = strands.sum(axis=0)
    yy, xx = alignment(direct_depth, width)
    direct_lanes = strands[:,yy,xx]

    rate = strands.sum(axis=1)
    means = np.divide(rate.sum(axis=1,keepdims=True), (rate>0).sum(axis=1,keepdims=True),
                      out=np.zeros((len(rate),1)), where=(rate>0).any(axis=1,keepdims=True))
    factors = np.divide(means,rate,out=np.zeros_like(rate),where=rate>0)
    normalized = (strands * factors[:, None, :]).sum(axis=0)

    coords = np.arange(height)
    fixed = np.zeros_like(direct_depth)
    for hair in range(len(rate)):
        mass = rate[hair]
        live = mass>0
        if not live.any():
            continue
        center = np.divide(coords @ strands[hair], mass, out=np.zeros_like(mass), where=live)
        position = np.average(center[live],weights=mass[live])
        for col in np.flatnonzero(live):
            fixed[:,col] += np.interp(coords+center[col]-position,coords,strands[hair,:,col],left=0,right=0)

    times=np.asarray([t for t,_ in samples])
    points=np.asarray(action["points"])
    positions=np.interp(times,points[:,0],points[:,1])
    mask=(positions>=x0)&(positions<x1)
    windows=np.asarray([s for _,s in samples])[mask]
    assert len(windows)>3
    live=np.isin(windows[:,:,4],(1.,3.))
    late_events=tape[(tape["x"]>=x0)&(tape["x"]<x1)&(tape["y"]>=top)&(tape["y"]<top+height)]
    direct=late_events[late_events["kind"]==1]
    aggregate=rate.sum(axis=1)
    strong=np.argsort(-aggregate)[:8]
    pose_delta=windows[:,:,3]-windows[:,:,3].mean(axis=1,keepdims=True)
    grain_cut=width / 3.
    farther=np.searchsorted(positions[mask],positions[mask]+grain_cut)
    valid=farther<len(farther)
    lateral=np.median(np.abs(pose_delta[farther[valid]][:,strong]-pose_delta[valid][:,strong]))
    tooth_gap=direct_depth[yy,xx]<5
    return dict(late_span_px=[x0,x1],
                depositing_store_late=dict(
                 tip=float(direct["volume"][direct["second_hair"]!=-2].sum()),
                 skin=float(direct["volume"][direct["second_hair"]==-2].sum())),
                gross_late_by_kind=np.bincount(late_events["kind"],weights=late_events["volume"],minlength=6).tolist(),
                as_laid=shape(direct_depth[yy,xx],width), final=shape(h[yy,xx],width),
                uniform_per_hair_per_column=shape(normalized[yy,xx],width),
                fixed_hair_center=shape(fixed[yy,xx],width),
                early_stock=stocks_at(windows[0]), late_stock=stocks_at(windows[-1]),
                contact=dict(supported_count_range=[int(live.sum(axis=1).min()),int(live.sum(axis=1).max())],
                             median_relative_delta_y_px=float(lateral),
                             median_hair_radius_px=float(np.median(windows[:,strong,5])),
                             top_hairs=[dict(index=int(k),support=float(live[:,k].mean()),
                                             tip_skin_min=float((windows[:,k,6]+windows[:,k,10]).min()),
                                             columns_occupied=float((rate[k]>0).mean()),
                                             mean_dep=float(rate[k].mean())) for k in strong]),
                direct_sources_at_third_width=track_stats(direct_lanes,round(width/3.)),
                mean_direct_gap=float(tooth_gap.mean()),
                surface_change=float(abs(h-net).sum()/max(1e-12,h.sum())))

def pull(brush, action, index, width, observed, late_only):
    band = brush.height // 3
    rect=(0,index*band,brush.width,band)
    buffers=[]
    if not observed:
        brush.apply(action,transfer_sink=lambda b:buffers.append(bytes(b)))
        tr=np.frombuffer(b"".join(buffers),EVENT)
        direct = tr["kind"] == 1
        if late_only:
            a, b = interval((round(action["points"][0][1]),round(action["points"][-1][1])), PHASES["late"])
            direct &= (tr["x"] >= a) & (tr["x"] < b)
        return float(tr["volume"][direct].sum())
    frames=[]
    initial=stocks_at(frame(brush))
    brush.apply(action,observer=lambda ms:frames.append((ms,frame(brush).copy())),interval_ms=4,
                transfer_sink=lambda b:buffers.append(bytes(b)))
    tr=np.frombuffer(b"".join(buffers),EVENT)
    stats=brush.stats()
    _, balance=check_ledger(brush)
    np.testing.assert_allclose(tr["volume"][tr["kind"]>0].sum(),stats["last_stroke"]["deposited"],rtol=0,atol=.002)
    phases=np.searchsorted([action["points"][1][0],action["points"][-2][0]],tr["ms"],side="left")
    observed_by_store = {}
    for i,name in enumerate(("entry","body","lift")):
        direct=tr[(tr["kind"]==1)&(phases==i)]
        observed_by_store[name]=dict(tip=float(direct["volume"][direct["second_hair"]!=-2].sum()),
                                     skin=float(direct["volume"][direct["second_hair"]==-2].sum()))
    output=dict(pull=index+1,deposit=stats["last_stroke"]["deposited"],displaced=stats["last_stroke"]["displaced_volume"],
                picked=stats["last_stroke"]["picked_up"],balance=balance,entry_stock=initial,
                lift_stock=stocks_at(frame(brush)),phase_direct_stores=observed_by_store,
                direct=float(tr["volume"][tr["kind"]==1].sum()),
                **body_maps(tr,brush,rect,action,width,frames))
    return output,image_at(brush,rect).copy()

def render(lib, doc, load, wipe, target, moves, width, gain, observation=True, late_only=False):
    with Engine(doc) as brush:
        start(brush,load,wipe,target)
        lib.bp_trial_track_gain(brush.handle,gain,8. if late_only else 1.)
        if not observation:
            return pull(brush,moves[0],0,width,False,late_only)
        results=[]; images=[]
        for i,action in enumerate(moves):
            if i:
                lib.bp_trial_track_gain(brush.handle,0.,1.)
            row,rgb=pull(brush,action,i,width,True,late_only)
            results.append(row);images.append(rgb)
        return results,images

def solve(lib, doc, load, wipe, target, moves, width, desired, late_only):
    lo,hi=1.,4.
    combos=[]
    for i in range(10):
        m=(lo+hi)/2.
        q=render(lib,doc,load,wipe,target,moves,width,m,False,late_only)
        combos.append((abs(q-desired),m))
        if q<desired:lo=m
        else:hi=m
        if abs(q/desired-1)<.001:
            break
    return min(combos)[1]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grid", action="store_true")
    parser.add_argument("--fine", action="store_true")
    parser.add_argument("--late", action="store_true")
    parser.add_argument("--prepared", action="store_true")
    parser.add_argument("--frozen", type=Path, help="Apply gains captured at base sampling")
    parser.add_argument("--photo", type=Path)
    parser.add_argument("--output", type=Path, default=OUT)
    args=parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    frozen={}
    if args.frozen:
        frozen={r["wipe"]:r["gain"] for r in json.loads(args.frozen.read_text())["results"]
                if r["support"]=="prepared" and r["gain"]>0}
    outputs=[]; swatches=[]; prepared_metadata=[]
    with kernel(ABI,[*HOOKS, *(FINE if args.fine else ())]) as lib:
        lib.bp_trial_track_gain.argtypes=[ct.c_void_p,ct.c_float,ct.c_float]
        lib.bp_trial_track_gain.restype=None
        for support in (("prepared",) if args.prepared else ("prepared","smooth")):
            for wipe,target_fraction,pressure in CASES:
                doc,_ = study(.86,support)
                doc.pop("leveling")
                doc["canvas"]["ground_map"]["tip_transfer"]="local_relief"
                doc["wet_rework"]["pressure_solver"]="fast"
                extend_body(doc)
                if args.grid:
                    doc=regrid(doc,8)
                load=doc["actions"][0]
                width=doc["brushes"]["flat"]
                moves=[gesture(a,pressure) for a in doc["actions"][1:4]]
                with Engine(doc) as brush:
                    brush.apply(dict(load,amount=target_fraction))
                    target=stocks(brush).sum()
                control,rgb=render(lib,doc,load,wipe,target,moves,width,0.)
                outputs.append(dict(support=support,wipe=wipe,pressure=pressure,gain=0,pulls=control))
                if support=="prepared":
                    swatches.append((f"{wipe} / current",rgb))
                    info=tuple(int(round(moves[0]["points"][j][1])) for j in (0,-1)),width
                    prepared_metadata.append(info)
                print(support,wipe,[round(o["deposit"],3) for o in control],"runs",
                      [v["final"]["runs"]["median"] if v["final"]["runs"] else None for v in control],
                      "direct", [round(o["direct"],3) for o in control],flush=True)
                (args.output/"probe.json").write_text(json.dumps(dict(native=NATIVE_ID,settings=dict(grid=args.grid,fine=args.fine,late=args.late,has_frozen=bool(frozen),gate_after_widths=8 if args.late else 1),results=outputs),indent=2)+"\n")
                if support=="prepared":
                    desired=sum(control[0]["depositing_store_late"].values()) if args.late else control[0]["direct"]
                    factor=frozen.get(wipe)
                    if factor is None:
                        factor=solve(lib,doc,load,wipe,target,moves,width,desired,args.late)
                    test,rgb=render(lib,doc,load,wipe,target,moves,width,factor,True,args.late)
                    outputs.append(dict(support=support,wipe=wipe,pressure=pressure,gain=factor,pulls=test))
                    swatches.append((f"{wipe} / group gate, matched first dose",rgb))
                    prepared_metadata.append(info)
                    print("gated",wipe,factor,[round(o["deposit"],3) for o in test],"runs",
                          [v["final"]["runs"]["median"] if v["final"]["runs"] else None for v in test],
                          "direct", [round(o["direct"],3) for o in test],flush=True)
                    (args.output/"probe.json").write_text(json.dumps(dict(native=NATIVE_ID,settings=dict(grid=args.grid,fine=args.fine,late=args.late,has_frozen=bool(frozen),gate_after_widths=8 if args.late else 1),results=outputs),indent=2)+"\n")
    w=swatches[0][1][0].shape[1]
    plate=Image.new("RGB",(w*3,len(swatches)*87),"#fbf7ef")
    draw=ImageDraw.Draw(plate)
    for row,(name,imgs) in enumerate(swatches):
        draw.text((6,row*87+2),name,fill="black")
        for j,rgb in enumerate(imgs):
            plate.paste(Image.fromarray(rgb[17:84]),(j*w,row*87+18))
    plate.save(args.output/"replays.png")
    def band(rgb, span, width):
        center=rgb.shape[0]//2
        return strip(color_chroma(rgb,2),span,(center,center),width)[0]
    stock_names=[name for name,_ in swatches]
    i=stock_names.index("Loaded / current")
    span,width=prepared_metadata[i]
    body,_=sample_phase(band(swatches[i][1][0],span,width),span,"body")
    ref=float(np.quantile(body,.95))
    visual=[]
    for (name,images), (span,width) in zip(swatches,prepared_metadata,strict=True):
        for pull,rgb in enumerate(images,1):
            visual.append(dict(name=name,pull=pull,readouts=sample_runs(band(rgb,span,width),span,width,ref)))
    report=dict(native=NATIVE_ID,settings=dict(grid=args.grid,fine=args.fine,late=args.late,has_frozen=bool(frozen),gate_after_widths=8 if args.late else 1),
                results=outputs,photo=photograph(open_rgb(args.photo)) if args.photo else None,
                visual=visual)
    (args.output/"probe.json").write_text(json.dumps(report,indent=2)+"\n")

if __name__ == "__main__":
    main()
