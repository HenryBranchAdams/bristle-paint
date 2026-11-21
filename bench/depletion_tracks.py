"""Replay one finite red load on four clean lanes; isolate relief, tuft and tip transfer."""
import argparse
import base64
from copy import deepcopy
from contextlib import contextmanager
import ctypes
import hashlib
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

from rework_trials import ROOT, Engine, save
import engine

OUT = ROOT / "outputs/paint-physics/evidence/depletion-tracks"
CASES = ("stock", "repeat", "rotate", "mirror ground", "overlap only", "light pressure", "quarter load", "leveling")
LANE = 100
COUNT = 4
TARGET = 1  # Fork the second landing after a shared loaded pull.


def document(case,starter=None):
    doc = deepcopy(starter) if starter is not None else json.loads((ROOT / "studies/oil-flat.json").read_text())
    if case != "leveling":
        doc.pop("leveling")
    canvas = doc["canvas"]
    ground = canvas["ground_map"]
    relief = np.frombuffer(base64.b64decode(ground["height_um_f32le"]), "<f4").reshape(300, 600)
    tiles = np.tile(relief[100:200], (COUNT, 1))
    if case == "mirror ground":
        lane = slice(TARGET * LANE + 10, (TARGET + 1) * LANE - 10)
        tiles[lane] = tiles[lane][::-1].copy()
    canvas["height"] = ground["height"] = COUNT * LANE
    ground["sample_id"] += ", repeated 5 mm lanes"
    ground["height_um_f32le"] = base64.b64encode(tiles.tobytes()).decode()
    load = dict(doc["actions"][3], tracer=1)
    if case == "quarter load":
        load["amount"] *= .25
    doc["actions"] = [load]
    for i in range(COUNT):
        angle = 270 if case == "rotate" and i == TARGET else 90
        points = [[t, x, i*LANE+50, p, angle] for t,x,p in
                  [(0,28,.14), (65,54,.58), (1040,540,.58), (1100,570,0)]]
        if case == "light pressure" and i == TARGET:
            for pose in points:
                pose[3] *= .2/.58
        doc["actions"].append(dict(op="stroke", brush="flat", points=points))
    return doc


@contextmanager
def test_kernel():
    # Gate one transfer term at runtime, so the fork inherits the exact first pull.
    with tempfile.TemporaryDirectory() as folder:
        temp = Path(folder)
        src = engine.SOURCE.read_text()
        needle = "float demand = wanted * shape * contact_grain"
        if src.count(needle) != 1:
            raise RuntimeError("inspect the tip-demand equation before repeating this ablation")
        src = src.replace(needle, "if (trial_overlap_only) contact_grain = 1.f;\n                "+needle)
        trial = temp / "src/bristle.cpp"
        trial.parent.mkdir()
        for header in engine.SOURCE.parent.glob("*.hpp"):
            (trial.parent / header.name).symlink_to(header)
        trial.write_text('static bool trial_overlap_only = false;\nextern "C" void trial_gate(int on) '
                         '{ trial_overlap_only = on != 0; }\n' + src)
        path = temp / "bin" / engine.native_name()
        with patch.object(engine, "SOURCE", trial), patch.object(engine, "ROOT", temp), patch.object(engine, "_BINDING", None):
            engine.compile_native(path)
            lib = engine.binding()
            lib.trial_gate.argtypes = [ctypes.c_int]
            lib.trial_gate.restype = None
            yield lib.trial_gate


def corr(a, b):
    a, b = a.flatten(), b.flatten()
    if min(a.std(), b.std()) < 1e-9:
        return None
    return float(np.corrcoef(a, b)[0,1])


def centered(field):
    return field - field.mean(axis=0, keepdims=True)


def run(case, gate):
    doc = document(case)
    images, depths, rows = [], [], []
    with Engine(doc) as brush:
        w, h, data = brush.pixels()
        blank = np.frombuffer(data, np.uint8).reshape(h,w,3).astype(float)
        brush.apply(doc["actions"][0])
        for i, action in enumerate(doc["actions"][1:]):
            gate(int(i == TARGET and case == "overlap only"))
            brush.apply(action)
            lane = [0, i*LANE, w, LANE]
            _, _, raw = brush.pixels(lane)
            rgb = np.frombuffer(raw,np.uint8).reshape(LANE,w,3)
            amount = np.array(brush.surface("amount",lane)).reshape(LANE,w)
            donor = np.array(brush.surface("tracer",lane)).reshape(LANE,w)
            np.testing.assert_allclose(amount,donor,rtol=1e-5,atol=1e-7)
            # Use the same 1.8 mm interior strip, excluding touchdown and lift.
            roi = np.s_[32:68,80:525]
            depth = amount[roi].astype(float)
            backing = blank[i*LANE:(i+1)*LANE][roi]
            delta = np.max(abs(backing-rgb[roi]),axis=2)
            contrast = delta/np.max(abs(backing-np.array([186,73,38])),axis=2)
            weak = contrast < .15
            residual = centered(depth)
            stats = brush.stats()
            assert abs(stats["balance_error"]) < 4e-6*stats["supplied"]
            ledger = stats["tracer"]
            assert abs(ledger["supplied"]-ledger["on_brushes"]["flat"]-stats["on_paper"]) < 4e-6*stats["supplied"]
            inventory = brush.brush_inventory("flat")["stores"]
            active_columns = np.count_nonzero((amount > 1e-8)[...,80:525],axis=0)
            rows.append(dict(stores={k:v["native_volume"] for k,v in inventory.items()},
                             median_painted_samples_per_column=float(np.median(active_columns)),
                             gross_deposit=stats["last_stroke"]["deposited"],pickup=stats["last_stroke"]["picked_up"],
                             remaining=stats["brushes"]["flat"]["load"],balance_error=stats["balance_error"],
                             mean_depth=float(depth.mean()),empty=float((depth<=1e-8).mean()),
                             weak=float(weak.mean()),weak_with_paint=float((weak & (depth>1e-8)).mean()),
                             strong=float((contrast>.65).mean()),depth_contrast_corr=corr(depth,contrast),
                             depth_persistence_15px=corr(residual[:,:-15],residual[:,15:]),
                             rgb_sha256=hashlib.sha256(raw).hexdigest(),
                             depth_sha256=hashlib.sha256(amount.tobytes()).hexdigest()))
            images.append(rgb.copy())
            depths.append(depth)
    gate(0)
    return rows, images, depths


def landing_trace(case, expected, displace, plates):
    # Trace the final clean landing; split every hand segment at the midpoint.
    doc = document(case)
    action = doc["actions"][-1]
    poses = action["points"]
    split = []
    for left,right in zip(poses, poses[1:]):
        split.extend([left,[(a+b)/2 for a,b in zip(left,right)]])
    action["points"] = split + poses[-1:]
    x,y,w,h = 325,3*LANE+32,160,36
    flux = np.zeros((len(engine.TRANSFER_KINDS),h,w))
    event_type = np.dtype([(k,"=f8") for k in engine.TRANSFER_FLOATS]+[(k,"=i4") for k in engine.TRANSFER_INTS])
    with Engine(doc) as brush:
        for a in doc["actions"][:-1]:
            brush.apply(a)
        blank = np.frombuffer(brush.pixels([x,y,w,h])[2],np.uint8).reshape(h,w,3).astype(float)
        assert np.max(brush.surface("amount",[x,y,w,h])) == 0
        hairs = brush.stats()["brushes"]["flat"]["hairs"]
        contributors = np.zeros((hairs,h,w), dtype=bool)
        def collect(buffer):
            ev = np.frombuffer(buffer,dtype=event_type)
            xx,yy = ev["x"]-x, ev["y"]-y
            np.add.at(flux,(ev["kind"],yy,xx),ev["volume"])
            for key in ("first_hair","second_hair"):
                keep = (ev["kind"]!=0) & (ev[key]>=0)
                contributors[ev[key][keep], yy[keep], xx[keep]] = True
        if not displace:
            brush.config["wet_rework"]["squeeze_depth"] = 0
        brush.apply(action,transfer_sink=collect,transfer_crop=[x,y,w,h])
        rgb = np.frombuffer(brush.pixels([x,y,w,h])[2],np.uint8).reshape(h,w,3)
        weak = np.max(abs(rgb-blank),axis=2) < .15*np.max(abs(np.array([186,73,38])-blank),axis=2)
        amount = np.array(brush.surface("amount",[x,y,w,h])).reshape(h,w)
        # The trace counts native volumes, surface() returns depth on a 4x grid.
        direct = (flux.sum(axis=0)-2*flux[0])*16
        if not displace:
            np.testing.assert_allclose(amount,direct,atol=2e-6,rtol=2e-5)
        lane = brush.pixels([0,3*LANE,600,LANE])[2]
        if displace:
            assert hashlib.sha256(lane).hexdigest() == expected["rgb_sha256"]
        groups = {}
        for name,mask in (("faint",weak),("stronger",~weak)):
            if mask.any():
                totals = flux[:,mask].sum(axis=1)
                groups[name] = dict(pixels=int(mask.sum()),mean_paint_depth=float(amount[mask].mean()),
                                    median_contributing_hairs=float(np.median(contributors[:,mask].sum(axis=0))),
                                    positive_cells_by_route={k:int((f[mask]>0).sum()) for k,f in zip(engine.TRANSFER_KINDS,flux)},
                                    flux_native_volume=dict(zip(engine.TRANSFER_KINDS,totals.tolist())))
    if case == "quarter load":
        mask = np.full_like(rgb,[248,246,238])
        mask[amount<=1e-8] = [36,51,70]
        plates[displace] = (Image.fromarray(rgb),Image.fromarray(mask))
    return dict(groups=groups,painted_fraction=float((amount>1e-8).mean()),
                faint_fraction=float(weak.mean()),locally_delivered_fraction=float((direct>1e-8).mean()),
                paint_without_local_delivery=float(((direct<=1e-8)&(amount>1e-8)).mean()))


def texture(signal, left, right, slope, offset, width):
    """Retain native samples; remove the transect mean to isolate lateral tracks."""
    samples = []
    offsets = np.arange(-int(.3*width), int(.3*width)+1)[:,None]
    lag = max(1,round(.25*width))
    for lo,hi in ((.2,.4),(.4,.6),(.6,.8),(.8,.9)):
        xs = np.arange(round(left+lo*(right-left)), round(left+hi*(right-left)))
        ys = np.rint(slope*xs+offset).astype(int)[None,:]+offsets
        assert ys.min() >= 0 and ys.max() < signal.shape[0] and len(xs) > lag
        patch = signal[ys,xs]
        lateral = centered(patch)
        samples.append(dict(interval=[lo,hi],lag_px=lag,mean_signal=float(patch.mean()),
                            lateral_rms=float(np.sqrt(np.mean(lateral*lateral))),
                            lateral_corr=corr(lateral[:,:-lag],lateral[:,lag:])))
    return samples


def optical_tracks(images, photo):
    results = {}
    for case, lanes in images.items():
        values = []
        for rgb in lanes:
            signal = (rgb[:,:,0].astype(float)-rgb[:,:,2])/255
            values.append(texture(signal,28,570,0,50,60))
        results[case] = values
    if photo:
        rgb = np.asarray(Image.open(photo).convert("RGB"),dtype=float)
        signal = (rgb[:,:,0]-rgb[:,:,2])/255
        y,x = np.indices(signal.shape)
        for label,keep in (("upper",(y>=9)&(y<81-.020*x)), ("lower",(y>=81-.020*x)&(y<143))):
            marked = keep & (signal>.15)
            cols = np.flatnonzero(marked.sum(axis=0)>=3)
            left,right = cols[0],cols[-1]
            early = cols[(cols>left+.1*(right-left)) & (cols<left+.35*(right-left))]
            bounds = np.array([np.percentile(np.flatnonzero(marked[:,c]),[2,98]) for c in early])
            slope,offset = np.polyfit(early,bounds.mean(axis=1),1)
            width = np.median(bounds[:,1]-bounds[:,0]+1)
            results["Werner "+label] = dict(initial_width_px=float(width),samples=texture(signal,left,right,slope,offset,width))
    return results


def figure(images):
    labels = [("Loaded pull",images["stock"][0]), ("Second pull, same load",images["stock"][1]),
              ("Second, turn flat 180 degrees",images["rotate"][1]),
              ("Second, bypass the tip transfer gate",images["overlap only"][1]),
              ("Second, reduce body pressure from 0.58 to 0.20",images["light pressure"][1]),
              ("Fourth pull, same load",images["stock"][3]),
              ("Fourth pull, quarter starting load",images["quarter load"][3])]
    sheet = Image.new("RGB", (1040, 58+len(labels)*128), "white")
    pen = ImageDraw.Draw(sheet)
    pen.text((14,10),"One red load on four clean lanes  |  50 micrometers per pixel",fill="black")
    pen.text((14,34),"Whole stroke",fill="black")
    pen.text((690,34),"Same 160 x 46 samples, enlarged 2x",fill="black")
    for i,(label,rgb) in enumerate(labels):
        top = 55 + i*128
        img = Image.fromarray(rgb)
        sheet.paste(img,(12,top+17))
        crop = img.crop((325,27,485,73))
        sheet.paste(crop.resize((320,92),Image.Resampling.NEAREST),(690,top+21))
        pen.text((14,top),label,fill="black")
    sheet.save(OUT/"Depletion-tracks.png")


def displacement_figure(plates):
    sheet = Image.new("RGB",(1010,308),"white")
    pen = ImageDraw.Draw(sheet)
    pen.text((12,8),"Fourth pull from a quarter load  |  identical incoming brush and 8 x 1.8 mm crop",fill="black")
    for col,enabled in enumerate((False,True)):
        left = 12+col*500
        pen.text((left,34),"Brush displacement "+("on" if enabled else "off"),fill="black")
        for row,img in enumerate(plates[enabled]):
            sheet.paste(img.resize((480,108),Image.Resampling.NEAREST),(left,52+row*124))
    pen.text((12,287),"Top: rendered paint. Bottom: dark cells have at most 1e-8 depth units; light cells carry paint.",fill="black")
    sheet.save(OUT/"Fourth-pull.png")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--photo",type=Path,help="Original PDF image 003 from Werner Fig. 12a")
    p.add_argument("--write-study",type=Path,help="Export the four-pull stock gesture for paint.py and exit")
    args = p.parse_args()
    if args.write_study:
        save(args.write_study,document("stock"))
        return
    if args.photo and hashlib.sha256(args.photo.read_bytes()).hexdigest() != "1efd4e277b5f4ae407510dcdbcb9f78fb3f9ef9cfe5245752c5f54b8d46a4a4c":
        raise ValueError("expected original figure photograph")
    OUT.mkdir(parents=True,exist_ok=True)
    rows, images, fields = {}, {}, {}
    # Normal public kernel is the control for the benchmark build.
    rows["public"], _, _ = run("stock",lambda _: None)
    with test_kernel() as gate:
        for case in CASES:
            rows[case],images[case],fields[case] = run(case,gate)
    assert rows["public"] == rows["stock"] == rows["repeat"]
    for case in ("rotate","mirror ground","overlap only","light pressure"):
        assert rows[case][0] == rows["stock"][0]
    baseline = centered(fields["stock"][TARGET])
    comparisons = {}
    for case in CASES:
        current = centered(fields[case][TARGET])
        comparisons[case] = dict(direct=corr(baseline,current),reflected=corr(baseline,current[::-1]))
    plates = {}
    save(OUT/"results.json",dict(kernel=engine.NATIVE_ID,transfer_fork_pull=TARGET+1,
                                 fourth_pull_trace={c:{str(d):landing_trace(c,rows[c][-1],d,plates) for d in (True,False)}
                                                    for c in ("stock","quarter load")},
                                 second_pull_depth_correlations=comparisons,optical_tracks=optical_tracks(images,args.photo),cases=rows))
    figure(images)
    displacement_figure(plates)


if __name__ == "__main__":
    main()
