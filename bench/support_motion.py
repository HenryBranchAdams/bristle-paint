"""Measure how a support's normal motion changes an otherwise fixed stroke."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from pressure_cadence import (Engine, NATIVE_ID, ROOT, check_ledger, digest, extend_body,
                              regrid, save, setup, study, travel, wet_document)


RECESSIONS_UM = (0, 25, 75)
REFERENCE_PRESSURE = .60


def receding_contact(action, movement_um, full_indent_um):
    # The imposed movement grows with nominal approach and vanishes at lift.
    # Its magnitude is a sensitivity input, independent of brush force in N.
    retained = 1. - movement_um/(REFERENCE_PRESSURE*full_indent_um)
    assert 0. <= retained <= 1.
    points = [[*p[:3], p[3]*retained, *p[4:]] for p in action["points"]]
    return dict(action, points=points)


def clean_document(support, charge):
    doc, _ = study(charge, support)
    setup(doc)
    doc["actions"][0]["tracer"] = 1
    later = doc["actions"][2:4]
    doc["actions"] = doc["actions"][:2]
    extend_body(doc)
    pulls = [travel(action, REFERENCE_PRESSURE, "alternating angle", 1)
             for action in [doc["actions"][1], *later]]
    doc["actions"] = [doc["actions"][0], *pulls]
    return doc


def measure(brush, action):
    ground = brush.config["canvas"]["ground_map"]
    paint_um = ground["paint_unit_um"]
    pixel_area = (ground["mm_per_unit"]/brush.pixels_per_unit)**2
    initial = np.asarray(brush.surface("amount"))
    brush.apply(action)
    final = np.asarray(brush.surface("amount"))
    fresh = (final > 0) & (initial == 0)
    stats = brush.stats()
    stroke, tag = stats["last_stroke"], stats["tracer"]
    held, balance = check_ledger(brush)
    return dict(deposited=stroke["deposited"], picked_up=stroke["picked_up"],
                pressure_displaced=stroke["displaced_volume"], brush_load=stats["brushes"]["flat"]["load"],
                tagged_pickup=tag["last_picked_up"], tagged_print=tag["last_deposited"], tagged_held=held,
                new_area_mm2=float(fresh.sum()*pixel_area),
                new_area_at_least_one_um_mm2=float((fresh & (final*paint_um >= 1.)).sum()*pixel_area),
                max_ledger_error=balance)


def compare(doc, prefix, num_adjusted, grid, crop=None):
    doc = regrid(doc, grid)
    full_indent_um = doc["canvas"]["ground_map"]["full_indent_um"]
    initial = None
    reports, views = {}, {}
    for movement in RECESSIONS_UM:
        with Engine(doc) as brush:
            for action in doc["actions"][:prefix]:
                brush.apply(action)
            current = digest(brush, "flat")
            if initial is None:
                initial = current
            assert current == initial
            reports[movement] = []
            for i, action in enumerate(doc["actions"][prefix:]):
                if i < num_adjusted and movement:
                    action = receding_contact(action, movement, full_indent_um)
                reports[movement].append(measure(brush, action))
            if crop is not None:
                views[movement] = Image.frombytes("RGB", crop[2:], brush.pixels(crop)[2])
    return reports, views


def registered_bands():
    path = ROOT / "outputs/paint-physics/evidence/swept-closure/relief.json"
    data = json.loads(path.read_text())["samples"]["4/1"]
    stock, trial = data["Oil-fast"]["bands"], data["Split when film is shallow"]["bands"]
    bands = {}
    for name, record in stock.items():
        area = record["area_mm2"]
        total = record["predicted"]["total_mm3"]*1000
        candidate_total = trial[name]["predicted"]["total_mm3"]*1000
        bands[name] = dict(area_mm2=area, stock_net_relief_nl=total, adaptive_net_relief_nl=candidate_total,
                           mean_shift_to_equal_stock_um=total/area,
                           mean_shift_to_equal_difference_um=abs(total-candidate_total)/area)
    return bands


def plate(path, views):
    width, height = next(iter(views.values())).size
    margin, label = 8, 22
    image = Image.new("RGB", (width+margin*2, len(views)*(height+label)+margin), "#f9f7f2")
    draw = ImageDraw.Draw(image)
    for i, (movement, view) in enumerate(views.items()):
        y = i*(height+label)
        title = f"{movement} um of surface recession at 0.60 pressure" if movement else "Rigid support"
        draw.text((margin, y+3), title, fill="black")
        image.paste(view, (margin, y+label))
    image.save(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    coupons, wet = {}, {}
    for support in ("prepared", "smooth"):
        coupons[support] = {}
        for name, charge in (("loaded", .86), ("light", .20)):
            doc = clean_document(support, charge)
            cases = {}
            for grid in (4, 8):
                crop = (0, 0, min(800,doc["canvas"]["width"]), 300) if support=="prepared" and name=="light" and grid==4 else None
                cases[grid], views = compare(doc, 1, 3, grid, crop)
                if views:
                    plate(args.output / "Light-pulls.png", views)
            coupons[support][name] = cases
    for state in ("wet", "set"):
        doc, prefix = wet_document(set_donor=state=="set")
        wet[state] = {}
        for grid in (4, 8):
            wet[state][grid], _ = compare(doc, prefix, 1, grid)
            if state=="set":
                assert all(row["tagged_pickup"]==row["tagged_print"]==0.
                           for rows in wet[state][grid].values() for row in rows)
    save(args.output / "sensitivity.json", dict(kernel=NATIVE_ID, reference_pressure=REFERENCE_PRESSURE,
                                               coupons=coupons, crossing=wet, registered_bands=registered_bands()))


if __name__ == "__main__":
    main()
