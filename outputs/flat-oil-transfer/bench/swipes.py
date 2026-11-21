"""Register physical oil smudges and compare identical native receiver gestures."""
import argparse
from copy import deepcopy
import csv
import hashlib
import json
from pathlib import Path
import sys
import zipfile

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent"))
from engine import Engine, HAIR_FIELDS, NATIVE_ID, TRANSFER_FLOATS, TRANSFER_INTS, TRANSFER_KINDS, png
sys.path.insert(0, str(ROOT.parent / "pickup-film/bench"))
import smudges

EVENTS = np.dtype([(k, "=f8") for k in TRANSFER_FLOATS] + [(k, "=i4") for k in TRANSFER_INTS])
SETTINGS = json.loads((ROOT / "agent/studies/ridge-crossing.json").read_text())["leveling"]
GROUPS = 5


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


def setting_name(value):
    shortest = repr(float(value))
    return f"{value:.2f}" if float(f"{value:.2f}") == value else shortest


def base_plane(engine, name, scale, size):
    w, h = size
    cells = np.asarray(engine.surface(name, [24*scale, 24*scale, w*scale, h*scale]))
    return cells.reshape(h, scale, w, scale).mean(axis=(1, 3), dtype=np.float64)


class Swipe:
    def __init__(self, archive, index):
        self.index = index
        stem = smudges.FOLDER + "smudge" + str(index)
        picture = smudges.read_image(archive, stem + ".png", "RGB")
        ratio = min(1., 650/max(picture.size))
        self.size = tuple(max(2, round(n*ratio)) for n in picture.size)
        self.rect = [24, 24, *self.size]
        poses = smudges.read_ribs(archive, stem)
        shapes = [smudges.path_geometry(ribs, self.size) for ribs in poses]
        self.spine, self.arc, self.width = shapes[1]
        self.doc = dict(format="bristle-paint/1", seed=845, open_seconds=18, leveling=SETTINGS,
            canvas=dict(width=self.size[0]+48, height=self.size[1]+48, paper="#eee9da", support="primed_canvas"),
            brushes={str(i):g[2] for i,g in enumerate(shapes)},
            actions=[dict(op="load", brush="0", amount=.85, color="#2638af", tracer=1),
                     smudges.stroke("0", shapes[0], 24), smudges.stroke("1", shapes[1], 24)])
        self.mask = np.asarray(smudges.read_image(archive, stem + "_backmask.png", "L").resize(
            self.size, Image.Resampling.NEAREST)) < 128
        self.distance, self.xy, self.donor, self.normals = smudges.grid(shapes[1], self.mask)
        self.exit_length = -self.distance[0]*self.width
        self.near = ((self.distance >= .125) & (self.distance <= 1.))[:,None]
        prior = np.asarray(smudges.read_image(archive, stem + "_before.png", "RGB").resize(
            self.size, Image.Resampling.LANCZOS), dtype=float)
        final = np.asarray(picture.resize(self.size, Image.Resampling.LANCZOS), dtype=float)
        bare = np.median(prior[~self.mask], axis=0)
        strength = np.percentile(abs(prior-bare).max(axis=2)[self.mask],90)
        self.observed = smudges.sample(smudges.signal(final, prior, strength),self.xy)
        self.observed[self.donor] = np.nan
        self.source_signal = np.clip(abs(prior-bare).max(axis=2) / strength, 0, 1)

    def gesture(self, scale, load=.85, pressure=.85):
        doc = deepcopy(self.doc)
        doc["actions"][0]["amount"] = load
        for p in doc["actions"][2]["points"]:
            p[3] *= pressure/.85
        return smudges.scale_doc(doc, scale, True)

    def source_error(self, field):
        # Restrict comparison to the area near the receiving path, including unpainted support.
        before = smudges.sample(self.source_signal,self.xy)
        sim = smudges.sample(field,self.xy)
        rows = (self.distance >= -1.2) & (self.distance <= .25)
        errors = []
        for chunk in np.array_split(np.flatnonzero(rows), 8):
            for cols in np.array_split(np.arange(len(smudges.ACROSS)), 7):
                a, b = before[np.ix_(chunk, cols)], sim[np.ix_(chunk, cols)]
                mask = np.isfinite(a) & np.isfinite(b)
                if mask.any():
                    errors.append(abs(float(a[mask].mean()-b[mask].mean())))
        return float(np.mean(errors))


class Probe:
    def __init__(self, engine, swipe, scale):
        self.swipe, self.scale = swipe, scale
        frame = self.hairs(engine)
        self.group = np.minimum(GROUPS-1, ((frame[:,0]+1)*GROUPS/2).astype(int))
        h, w = swipe.size[1], swipe.size[0]
        self.maps = np.zeros((len(TRANSFER_KINDS), GROUPS, h, w), dtype=float)
        self.by_hair = np.zeros((len(TRANSFER_KINDS), len(frame), 2), dtype=float)
        self.stations = []
        self.targets = [-.5, 0., .25, .5, 1., 1.5]
        self.total_events = 0

    @staticmethod
    def hairs(engine):
        return np.asarray(engine.hair_states("1")).reshape(-1,len(HAIR_FIELDS))

    def collect(self, block):
        r = np.frombuffer(block, EVENTS)
        self.total_events += len(r)
        pair = r["first_hair"] != r["second_hair"]
        x, y = r["x"]//self.scale-24, r["y"]//self.scale-24
        h, w = self.maps.shape[-2:]
        inside = (x>=0) & (x<w) & (y>=0) & (y<h)
        for key, weight in (("first_hair", 1-.5*pair), ("second_hair", .5*pair)):
            if key == "second_hair" and not pair.any():
                continue
            ids = r[key]
            weights = weight*r["donor"]
            np.add.at(self.by_hair[:,:,0], (r["kind"], ids), weight*r["volume"])
            np.add.at(self.by_hair[:,:,1], (r["kind"], ids), weights)
            ok = inside & (weights>0)
            np.add.at(self.maps, (r["kind"][ok], self.group[ids[ok]], y[ok], x[ok]), weights[ok])

    def sample(self, engine, ms, duration):
        s = self.swipe
        arc = ms/duration*s.arc[-1]
        along = (arc-s.exit_length)/s.width
        if not self.targets or along < self.targets[0]:
            return
        target = self.targets.pop(0)
        frame = self.hairs(engine)
        pos = np.array([np.interp(arc,s.arc,c) for c in s.spine.T])
        normal = np.array([np.interp(along,s.distance,c) for c in s.normals.T])
        normal /= np.linalg.norm(normal)
        across = (frame[:,2:4]/self.scale-24-pos) @ normal / s.width
        pressed = frame[:,4] == 1
        donor = frame[:,7::2].sum(axis=1, dtype=float)
        self.stations.append(dict(target_bw=target, actual_bw=float(along), ms=float(ms),
            pressed=int(pressed.sum()), bridge_only=int((frame[:,4]==2).sum()),
            pressed_center_span_bw=float(np.ptp(across[pressed])) if pressed.any() else 0.,
            pressed_center_90pct_bw=float(np.ptp(np.quantile(across[pressed],[.05,.95]))) if pressed.any() else 0.,
            donor_by_group=np.bincount(self.group,weights=donor,minlength=GROUPS).tolist(),
            donor_by_store=frame[:,7::2].sum(axis=0, dtype=float).tolist(),
            hair_rows=np.column_stack((np.arange(len(frame)),self.group,across,frame)).tolist()))

    def finish(self, stats, before, final, valid, evidence, load, pressure):
        # A bilinear sample of each contribution map uses the same registered points as the scan.
        s = self.swipe
        fields = np.asarray([[smudges.sample(grid,s.xy) for grid in kind] for kind in self.maps])
        totals = self.by_hair.sum(axis=1)
        assert np.isclose(totals[0,0],stats["last_stroke"]["picked_up"],rtol=3e-6,atol=.002)
        assert np.isclose(totals[1:,0].sum(),stats["last_stroke"]["deposited"],rtol=3e-6,atol=.002)
        assert np.isclose(totals[0,1],stats["tracer"]["last_picked_up"],rtol=3e-6,atol=.002)
        assert np.isclose(totals[1:,1].sum(),stats["tracer"]["last_deposited"],rtol=3e-6,atol=.002)
        native = smudges.sample(final-before,s.xy)
        net = fields[1:].sum(axis=(0,1))-fields[0].sum(axis=0)
        areas = {}
        for name, sample in (("scan_blue",valid & (s.observed>=.12)),("scan_clear",valid & (s.observed<.12))):
            value = fields[:,:,sample].sum(axis=2)
            areas[name] = dict(samples=int(sample.sum()), gross_donor_by_kind_group=value.tolist(),
                final_donor_depth_sum=float(smudges.sample(final,s.xy)[sample].sum()),
                flux_minus_observed_change_sum=float((net[sample]-native[sample]).sum()))
        key = f"{s.index:02d}-{self.scale}x"
        if (load, pressure) != (.85, .85):
            key += f"-L{setting_name(load)}-P{setting_name(pressure)}"
        coords = evidence / f"bristles-{key}.csv"
        with coords.open("w", newline="") as stream:
            table = csv.writer(stream)
            table.writerow(["time_ms", "distance_from_exit_bw", "hair", "group", "projected_across_bw", *HAIR_FIELDS])
            for station in self.stations:
                for row in station.pop("hair_rows"):
                    table.writerow((station["ms"],station["actual_bw"],*row))
        with (evidence / f"transfers-{key}.csv").open("w",newline="") as stream:
            table = csv.writer(stream)
            table.writerow(["hair","group","kind","volume","tagged_donor"])
            for i, group in enumerate(self.group):
                for k, name in enumerate(TRANSFER_KINDS):
                    table.writerow((i,group,name,*self.by_hair[k,i]))
        np.savez_compressed(evidence / f"registered-{key}.npz",
            distance=s.distance, across=smudges.ACROSS, valid=valid, scan=s.observed, fields=fields.astype("f4"),
            final=smudges.sample(final,s.xy), before=smudges.sample(before,s.xy))
        return dict(kinds=TRANSFER_KINDS, groups=GROUPS, hairs=len(self.group), events=self.total_events,
                    totals_by_kind=totals.tolist(), whole_ledger=stats["last_stroke"],
                    whole_tagged_ledger=stats["tracer"], stations=self.stations, areas=areas)


def run(swipe, scale, load, pressure, evidence, trace=False):
    document = swipe.gesture(scale,load,pressure)
    with Engine(document) as e:
        ground = smudges.raster(e,swipe.rect,scale)
        charge, source, receiver = document["actions"]
        e.apply(charge)
        e.apply(source)
        prior = smudges.raster(e,swipe.rect,scale)
        before = base_plane(e,"tracer",scale,swipe.size)
        strength = np.percentile(abs(prior-ground).max(axis=2)[swipe.mask],90)
        if trace:
            probe = Probe(e,swipe,scale)
            e.apply(receiver,observer=lambda ms:probe.sample(e,ms,receiver["points"][-1][0]),
                    interval_ms=.1,transfer_sink=probe.collect)
        else:
            e.apply(receiver)
        after = smudges.raster(e,swipe.rect,scale)
        final = base_plane(e,"tracer",scale,swipe.size)
        stats = e.stats()
        raster_hash = hashlib.sha256(png(e.pixels())).hexdigest()
    signal = smudges.sample(smudges.signal(after, prior, strength),swipe.xy)
    signal[swipe.donor] = np.nan
    sim = smudges.measurements(signal,swipe.distance)
    ref = smudges.measurements(swipe.observed,swipe.distance)
    valid = swipe.near & np.isfinite(swipe.observed) & np.isfinite(signal) & (smudges.sample(before,swipe.xy)<=1e-6)
    photo_blue, simulated_blue = swipe.observed>=.12, signal>=.12
    row = dict(mark=swipe.index,scale=scale,kernel=NATIVE_ID,load=load,pressure=pressure,
               end_time_s=stats["time_seconds"], flow=stats["leveling"], paint_balance_error=stats["balance_error"],
               observed_width=ref["near"]["occupied_width"]["0.12"],width=sim["near"]["occupied_width"]["0.12"],
               strength=sim["near"]["mean_signal"], observed_strength=ref["near"]["mean_signal"],
               near_error=smudges.profile_errors(swipe.observed,signal,swipe.distance)["near"],
               source_error=swipe.source_error(smudges.signal(prior,ground,strength)),
               picked=stats["tracer"]["last_picked_up"],deposited=stats["tracer"]["last_deposited"],
               received_supply=stats["tracer"]["on_brushes"]["1"],rgb_sha256=raster_hash,
               extra_samples=int(np.count_nonzero(valid & ~photo_blue & simulated_blue)),
               missed_samples=int(np.count_nonzero(valid & photo_blue & ~simulated_blue)),
               observed_blue=int(np.count_nonzero(valid & photo_blue)), observed_clear=int(np.count_nonzero(valid & ~photo_blue)))
    if trace:
        row["trace"] = probe.finish(stats,before,final,valid,evidence,load,pressure)
    return row


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--marks", type=int, nargs="+", required=True)
    p.add_argument("--scale", type=int, choices=(1,2,4), default=1)
    p.add_argument("--load", type=float, default=.85)
    p.add_argument("--pressure", type=float, default=.85)
    p.add_argument("--trace", action="store_true")
    a = p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    if hashlib.sha256(smudges.ARCHIVE.read_bytes()).hexdigest() != smudges.EXPECTED_ARCHIVE:
        raise ValueError("unexpected RealBrush archive")
    with zipfile.ZipFile(smudges.ARCHIVE) as archive:
        for mark in a.marks:
            s = Swipe(archive, mark)
            row = run(s,a.scale,a.load,a.pressure,a.output,a.trace)
            suffix = "trace" if a.trace else "render"
            name = f"swipe-{mark:02d}-{a.scale}x-{setting_name(a.load)}-{setting_name(a.pressure)}-{suffix}.json"
            save_json(a.output/name,row)
            print(f"{mark:02d} {row['width']:.3f} model, {row['observed_width']:.3f} scan",flush=True)
