"""Portable material measurements. Writing a bundle requires only Python's standard library."""
import csv
import io
import math
import os
import struct
import sys
import tempfile
import zipfile
from pathlib import Path

from engine import ENGINE_ID, HAIR_FIELDS, NATIVE_ID, encode, number, png
import oil_mixture


def f32le(values):
    if sys.byteorder != "little":
        values.byteswap()
    return values.tobytes()


CONTACT_COLUMNS = (
    "revision", "brush", "stroke_ms", "pressed_tips", "bridge_only_tips",
    "centroid_x_px", "centroid_y_px", "min_x_px", "min_y_px", "max_x_px", "max_y_px",
)


def region_mass(engine, crop):
    """Integrate stored depths over the selected canvas cells, in calibrated units."""
    if not engine.charge:
        raise ValueError("regional mass needs a charge calibration")
    rectangle = engine.rectangle(crop)
    area = 1 / engine.pixels_per_unit**2
    total = math.fsum(engine.surface("amount",rectangle))*area
    donor = math.fsum(engine.surface("tracer",rectangle))*area
    return dict(crop=list(rectangle),**engine.material_mass(total,donor))


def paint_summary(engine, crop=None):
    """Summarize the current material cells in a preview without recording layer history."""
    rect=engine.rectangle(crop)
    amount=engine.surface("amount",rect)
    total=math.fsum(amount)
    mobile=math.fsum(engine.surface("mobile",rect))
    cells=len(amount)
    scale=engine.pixels_per_unit**2
    result=dict(crop=list(rect),cells=cells,positive_cells=sum(v>0 for v in amount),
                native_volume=total/scale,native_mobile_volume=mobile/scale)
    if engine.volume_unit_mm3 is not None:
        result["volume_mm3"] = result["native_volume"] * engine.volume_unit_mm3
    ground=engine.config["canvas"].get("ground_map")
    if ground:
        unit=ground["paint_unit_um"]
        result.update(mean_thickness_um=total/cells*unit,peak_thickness_um=max(amount)*unit)
    return result


def weigh(engine, crop=None):
    reading = engine.weigh()
    if crop is not None:
        reading["region"] = region_mass(engine,crop)
    return reading


def brush_inventory(engine, name, bins=None, tip_profile=False):
    """Measure paint by the hair's fixed root position across the ferrule."""
    result = engine.brush_inventory(name)
    if not isinstance(tip_profile, bool):
        raise ValueError("tip_profile must be true or false")
    if tip_profile:
        hairs = engine.tip_profile(name)
        result["tip_recession_um"] = {name: [(0.,hairs[0][1]), *hairs, (1.,hairs[-1][1])]}
    if bins is None:
        return result
    number(bins, "inventory bins", 1, 128, True)
    groups = [[] for _ in range(bins)]
    hairs = engine.hair_states(name)
    stride = len(HAIR_FIELDS)
    for start in range(0, len(hairs), stride):
        across = .5 * (hairs[start] + 1)
        index = min(bins-1, max(0, int(across*bins)))
        groups[index].append(start)

    bands = []
    for i, group in enumerate(groups):
        stores = {}
        for store in result["stores"]:
            offset = HAIR_FIELDS.index(store)
            volume = math.fsum(hairs[start+offset] for start in group)
            donor = math.fsum(hairs[start+offset+1] for start in group)
            stores[store] = engine.material_inventory(volume, donor)
        totals = engine.material_inventory(math.fsum(s["native_volume"] for s in stores.values()),
                                          math.fsum(s["native_donor_volume"] for s in stores.values()))
        bands.append(dict(range=[i/bins,(i+1)/bins], hairs=len(group), stores=stores, total=totals))
    return dict(result, across=bands)


def entry(name):
    # A replay of the same revision can be compared byte for byte.
    info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    return info


def npy_header(dtype, shape):
    descriptor = repr(dict(descr=dtype, fortran_order=False, shape=shape)).encode("ascii")
    padding = (-(10 + len(descriptor) + 1)) % 64
    header = descriptor + b" " * padding + b"\n"
    return b"\x93NUMPY\x01\x00" + struct.pack("<H", len(header)) + header


def write_plane(archive, name, dtype, width, height, data):
    with archive.open(entry(name + ".npy"), "w") as stream:
        stream.write(npy_header(dtype, (height, width)))
        stream.write(data)


def write_measurement(path, engine, revision, digest, crop=None, trace=None, opaque_pair=None, layers=False):
    x, y, w, h = engine.rectangle(crop)
    pair = oil_mixture.named_pair(opaque_pair)
    metadata = dict(
        format="bristle-measurement/1", revision=revision, revision_id=digest,
        kernel=NATIVE_ID, engine=ENGINE_ID, crop_xywh=[x, y, w, h],
        canvas_size=[engine.width, engine.height], pixels_per_unit=engine.pixels_per_unit,
        cell_area_material_units2=1 / engine.pixels_per_unit ** 2,
        time_seconds=engine.stats()["time_seconds"],
        fields=dict(amount="All stored paint per unit area, in engine units",
                    occupied="True where the cell contains a positive amount of paint",
                    mobile="Age-weighted depth used by the wet-contact model, in engine units",
                    tooth="Procedural support contact relief, normalized from 0 to 1",
                    appearance="Rendered RGB, 8 bits per channel"),
    )
    if "charge_calibration" in engine.config:
        metadata["charge_calibration"] = engine.config["charge_calibration"]
    if "wet_exchange" in engine.config:
        metadata["wet_exchange"] = engine.config["wet_exchange"]
    if trace is not None:
        metadata["contact"] = (
            "Tip counts and centers during each stroke, in full-canvas pixel coordinates. "
            "The bounding box encloses pressed tip centers. A liquid bridge can persist beyond contact."
        )
    if "leveling" in engine.config:
        metadata["leveling"] = engine.config["leveling"]
        if engine.config["leveling"].get("curvature") == "graph":
            metadata["fields"]["ridge_pressure"] = (
                "Negative divergence of the normalized free-surface slope, in model depth per squared "
                "lateral material unit. Multiply by surface tension and height_unit_m/length_unit_m^2 to get Pa.")
    if "light" in engine.config["canvas"]:
        metadata["light"] = engine.config["canvas"]["light"]
    if "ground_map" in engine.config["canvas"]:
        ground = engine.config["canvas"]["ground_map"]
        metadata["ground_map"] = {key: value for key, value in ground.items() if key != "height_um_f32le"}
        metadata["fields"].update(
            ground_um="Bare ground relative to the specimen datum, micrometres",
            free_surface_um="Ground plus all paint, micrometres relative to the datum",
            firm_surface_um="Ground plus the nonmobile share of paint, micrometres relative to the datum",
            tooth="Ground accessibility from signed height and the specified normal brush travel, clipped to 0–1")
    if "wet_rework" in engine.config:
        metadata["wet_rework"]=engine.config["wet_rework"]
        metadata["fields"].update(buried="Depth retained beneath the most recent completed coat",
                                  buried_tracer="Tagged depth retained in that undercoat",
                                  mobile_tracer="Tagged material still wet across all strata, per unit area")
    if engine.tracer_in_use or "leveling" in engine.config or "wet_rework" in engine.config or pair is not None or layers:
        metadata["fields"].update(tracer="Passive donor tracer per unit area, including bound material",
                                  bound="Immobilized base inventory per unit area",
                                  bound_tracer="Donor tracer in the immobilized base per unit area")
    if pair is not None:
        metadata["opaque_pair"] = oil_mixture.description(pair)
        metadata["fields"]["opaque_mixture"] = "Opaque D65 color of the two named oils premixed at each occupied cell, RGB8"
    if layers:
        metadata["layers"] = dict(format="bristle-layer-stack/1",order="ground to air",
            offsets="row-major cell i occupies entries [layer_offsets[i], layer_offsets[i+1])",
            amount="paint volume per unit area in native depth units",donor="tagged volume per unit area in the same units",
            kinds=["bound","exposed coat","current coat"],
            bound_history="Chronological immobilization. Adjacent bound strata of identical tracer fraction are combined.")
        if "wet_rework" in engine.config:
            metadata["layers"]["kinds"].append("buried coat")
            if engine.config["format"]=="bristle-paint/2":
                metadata["layers"]["bound_history"]="Fixed paint stays at its deposition depth. A bound entry may occur between workable coats."
                metadata["fields"]["bound"]="Total immobilized paint at all depths per unit area"
                metadata["fields"]["bound_tracer"]="Total immobilized donor at all depths per unit area"
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix="." + path.name + ".")
    try:
        with os.fdopen(fd, "wb") as output, zipfile.ZipFile(output, "w") as archive:
            archive.writestr(entry("metadata.json"), (encode(metadata) + "\n").encode())
            mixture_planes = {}
            for name in ("amount", "mobile", "tooth", "tracer", "bound", "bound_tracer",
                         "ground_um", "free_surface_um", "firm_surface_um", "ridge_pressure",
                         "buried","buried_tracer","mobile_tracer"):
                if name not in metadata["fields"]:
                    continue
                values = engine.surface(name, (x, y, w, h))
                if name == "amount":
                    mask = bytes(v > 0 for v in values)
                    write_plane(archive, "occupied", "|b1", w, h, mask)
                if pair is not None and name in ("amount","tracer"):
                    mixture_planes[name] = values
                if sys.byteorder != "little":
                    values = values[:]
                    values.byteswap()
                write_plane(archive, name, "<f4", w, h, values)
            archive.writestr(entry("appearance.png"), png(engine.pixels((x, y, w, h))))
            if layers:
                types = {"layer_offsets":"<u8","layer_amount":"<f8","layer_donor":"<f8","layer_kind":"|u1"}
                for name, values in engine.layers((x,y,w,h)).items():
                    if sys.byteorder != "little" and values.itemsize > 1:
                        values.byteswap()
                    with archive.open(entry(name+".npy"),"w") as stream:
                        stream.write(npy_header(types[name],(len(values),)))
                        stream.write(values)
            if pair is not None:
                proof = oil_mixture.paint_columns(w,h,mixture_planes["amount"],mixture_planes["tracer"],pair)
                archive.writestr(entry("opaque_mixture.png"),proof)
            if trace is not None:
                archive.writestr(entry("contact.csv"), trace.encode())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return dict(measurement=str(path.resolve()), revision=revision, revision_id=digest)


def trace_csv(mapped=False):
    stream = io.StringIO(newline="")
    rows = csv.writer(stream, lineterminator="\n")
    rows.writerow(CONTACT_COLUMNS + (("immersed_only_tips",) if mapped else ()))
    return stream, rows
