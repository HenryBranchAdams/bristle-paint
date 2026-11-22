"""Trace the first pressure arrivals where a lifted bristle leaves a dry lane."""
import argparse
from contextlib import nullcontext
import ctypes as ct
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from coat_pulses import FINE
from contact_delivery import start
from curved_contact import ARMS, CASES, curved_path, prepared_fixture
from flick_loading import stocks
from live_squeeze import EVENT
from second_pull import image_at
from support_handoff import check_ledger
from tip_support_loss import scan
from wet_tile import Engine, NATIVE_ID
from wetting_front import FIELDS, instrument
from wipe_delivery import frame

ROOT_FIELDS = (*FIELDS, "mean_face_hops", "inlet_potential_drop", "from_compressed_neighbor",
               "first_older_fraction", "cumulative_pressure_arrivals_um", "pressure_arrivals")
ROUTE_FIELDS = ("source_rms_distance_mm", "source_mean_wet_um", "nearest_tip_edge_mm", "first_film_um",
                "mean_face_hops", "inlet_potential_drop", "from_compressed_neighbor", "first_older_fraction",
                "cumulative_pressure_arrivals_um", "pressure_arrivals")
ABI = '''
extern "C" void observe_lane_route(Engine *e, double *output) {
    e->lane_route = output;
}
'''
ROUTE_HOOKS = [
    ("mutable FirstWetting front;", """mutable FirstWetting front;
    double *lane_route = nullptr;
    std::vector<std::array<double,3>> lane_moments;"""),
    ("front.wet.resize(nx*ny);", """front.wet.resize(nx*ny);
            if (lane_route) lane_moments.assign(nx*ny,{});"""),
    ("batches[j].older.add_fraction(batches[i].older,share);", """if (lane_route) {
                double parcel = batches[i].older.amount + batches[i].fresh.amount;
                double arriving = parcel * share;
                lane_moments[j][0] += (lane_moments[i][0] + parcel) * share;
                lane_moments[j][1] += (field.pressure[i] - field.pressure[j]) * arriving;
                if (current_patch.at(x0+i%nx,y0+i/nx) > 0)
                    lane_moments[j][2] += arriving;
            }
            batches[j].older.add_fraction(batches[i].older,share);"""),
    ("if (front.records)\n                front.arrival(", """if (lane_route) {
                double *first = front.site(x,y);
                double parcel = batches[i].older.amount + batches[i].fresh.amount;
                if (first && parcel * share > 0) {
                    double *r = lane_route + 6 * ((y-front.top)*front.width+x-front.left);
                    if (first[0] == 0) {
                        for (int k=0;k<3;++k) r[k] = lane_moments[i][k] / parcel;
                        r[3] = batches[i].older.amount / parcel;
                    }
                    r[4] += parcel * share * paint_unit_um;
                    ++r[5];
                }
            }
            if (front.records)
                front.arrival("""),
]
SAMPLINGS = ("50um", "half-movement", "25um")


def bind(lib):
    pointer = np.ctypeslib.ndpointer(dtype=np.float64, flags="C_CONTIGUOUS")
    lib.front_observe.argtypes = [ct.c_void_p, *[ct.c_int]*4, pointer]
    lib.front_observe.restype = None
    lib.observe_lane_route.argtypes = [ct.c_void_p, pointer]
    lib.observe_lane_route.restype = None


def state_stamp(brush):
    return dict(rgb=hashlib.sha256(brush.pixels()[2]).hexdigest(),
                material={key: hashlib.sha256(brush.surface(key)).hexdigest()
                          for key in ("amount", "mobile", "tracer", "free_surface_um")},
                hair=hashlib.sha256(brush.hair_states("flat")).hexdigest(), stats=brush.stats())


def capture(doc, load, case, target, action, arc, paint, setup=None):
    with Engine(doc) as brush:
        start(brush, load, case, target)
        if setup is not None:
            setup(brush)
        width = doc["brushes"]["flat"]
        rect = (0, 0, brush.width, round(4.25 * width))
        canvas = (0, 0, brush.width, brush.height)
        blank = image_at(brush, canvas)
        first = np.zeros((rect[3], rect[2], len(FIELDS)))
        route = np.zeros((rect[3], rect[2], 6))
        brush.lib.front_observe(brush.handle, *rect, first)
        brush.lib.observe_lane_route(brush.handle, route)
        times, hairs, chunks = [], [], []

        def observe(ms):
            times.append(ms)
            hairs.append(frame(brush).copy())

        brush.apply(action, observer=observe, interval_ms=2, transfer_sink=lambda chunk: chunks.append(bytes(chunk)))
        check_ledger(brush)
        tape = np.frombuffer(b"".join(chunks), EVENT)
        final = image_at(brush, canvas)
        records, tubes = scan(brush, np.asarray(times), np.asarray(hairs), action, arc, tape, blank, final, paint)
        height = np.asarray(brush.surface("amount", rect)).reshape(rect[3], rect[2])
        pitch = 1000 * doc["canvas"]["ground_map"]["mm_per_unit"] / brush.pixels_per_unit
        depth = height * doc["canvas"]["ground_map"]["paint_unit_um"]
        return dict(records=records, tubes=tubes, trace=np.dstack((first, route)), depth_um=depth,
                    pitch_um=pitch, pixels=final[:rect[3]].copy(), blank=blank[:rect[3]], state=state_stamp(brush))


def summarize(data):
    rows = []
    raw = data["trace"]
    pitch_mm = data["pitch_um"] / 1000
    for index, y, x in data["tubes"]:
        row = data["records"][index]
        field = raw[y, x]
        pushed = field[:, 0] == 2
        overlaps = (field[:, 1] >= row["start_ms"]) & (field[:, 1] <= row["end_ms"])
        moments = field[pushed]
        metrics = np.column_stack((moments[:, 3] * pitch_mm, moments[:, 4], moments[:, 5] * pitch_mm, moments[:, 2],
                                   moments[:, 8:14]))
        medians = np.median(metrics, axis=0).tolist() if pushed.any() else []
        row = dict(row, traced_pressure_first=int(pushed.sum()), traced_during_support_loss=int((pushed & overlaps).sum()),
                   traced_under_compression=int((pushed & (field[:, 6] > 0)).sum()),
                   first_ms=float(moments[:, 1].min()) if pushed.any() else None,
                   last_first_ms=float(moments[:, 1].max()) if pushed.any() else None,
                   medians=dict(zip(ROUTE_FIELDS, medians)),
                   yx=np.column_stack((y, x)).tolist())
        rows.append(row)
    return rows


def bench(output, samplings, extra_source="", hooks=(), setup=None, verify=False):
    output.mkdir(parents=True, exist_ok=True)
    results, views = {}, []
    for sampling in samplings:
        finer = sampling == "25um"
        physical = FINE if sampling == "half-movement" else []
        with instrument(ABI + extra_source, [*ROUTE_HOOKS, *hooks, *physical]) as lib:
            bind(lib)
            doc, paint = prepared_fixture("prepared", finer)
            load, path = doc["actions"][:2]
            width = doc["brushes"]["flat"]
            with Engine(doc) as brush:
                brush.apply(dict(load, amount=.36))
                target = stocks(brush).sum()
            results[sampling] = {}
            for (case, pressure), lean in zip(CASES, (.82, -.82), strict=True):
                action, arc, _ = curved_path(path, width, pressure, ARMS[2], lean)
                configure = (lambda brush: setup(lib, brush)) if setup is not None else None
                data = capture(doc, load, case, target, action, arc, paint, configure)
                if verify:
                    with Engine(doc) as brush:
                        start(brush, load, case, target)
                        if configure is not None:
                            configure(brush)
                        brush.apply(action)
                        assert state_stamp(brush) == data["state"]
                rows = summarize(data)
                results[sampling][case] = dict(pitch_um=data["pitch_um"], rows=rows, state=data["state"])
                if sampling == "50um":
                    views.extend(lane_views(case, data))
                print(sampling, case, "pressure-only lanes", len(rows), flush=True)
    if len(views):
        save_views(views, output / "first-arrivals.png")
    (output / "routes.json").write_text(json.dumps(dict(kernel=NATIVE_ID, fields=ROOT_FIELDS,
                                                   results=results), indent=2) + "\n")
    return results


def lane_views(case, data):
    result = []
    for index, y, x in data["tubes"]:
        b = box(x, y, data["pixels"].shape)
        left, top, right, bottom = b
        rgb = data["pixels"][top:bottom, left:right]
        route = data["trace"][top:bottom, left:right, 0].astype(np.intp)
        pad = np.array([[237, 231, 213], [133, 46, 37], [52, 95, 154]], np.uint8)[route]
        pad[y - top, x - left] = [22, 40, 71]
        result.append((case, data["records"][index]["hair"], Image.fromarray(rgb), Image.fromarray(pad)))
    return result


def box(x, y, shape):
    return max(0, x.min()-9), max(0, y.min()-9), min(shape[1], x.max()+10), min(shape[0], y.max()+10)


def save_views(rows, destination):
    pitch = (max(im.width for _, _, im, _ in rows) + 4) * 3
    height = (max(im.height for _, _, im, _ in rows) + 4) * 3 + 21
    plate = Image.new("RGB", (pitch * 2 + 8, height * len(rows) + 25), "#f8f3e7")
    labels = ImageDraw.Draw(plate)
    labels.text((4, 5), "Pigment at lift", fill="#252525")
    labels.text((pitch + 4, 5), "First paint route", fill="#252525")
    for i,(case, tip, rgb, route) in enumerate(rows):
        y = i * height + 21
        labels.text((4, y + 3), f"{case} · bristle {tip + 1}", fill="#252525")
        for col, item in enumerate((rgb, route)):
            plate.paste(item.resize((item.width*3, item.height*3), Image.Resampling.NEAREST), (pitch*col, y+18))
    plate.save(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--sampling", nargs="+", choices=SAMPLINGS, default=SAMPLINGS)
    opts = parser.parse_args()
    bench(opts.output, opts.sampling, verify=True)
