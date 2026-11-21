"""Compare donor amounts and the shape of both clean prints in material coordinates."""
import json
import numpy as np
from rework_trials import Engine, NATIVE_ID, OUT, save, study


def coupons(scale, case, rework):
    doc, _ = study(scale, case, rework)
    with Engine(doc) as brush:
        for action in doc["actions"]:
            brush.apply(action)
        ground = doc["canvas"]["ground_map"]
        donor_factor = ground["paint_unit_um"] * brush.charge["donor_density_mg_per_mm3"]
        side = 75 * scale
        maps = []
        for start in (side, 2*side):
            tag = np.asarray(brush.surface("tracer", [start, 0, side, side]), dtype=float)
            # Every image covers the same coupon. Area-average all subpixels
            # before comparing maps, including sites where the brush left a gap.
            maps.append(tag.reshape(75, scale, 75, scale).mean(axis=(1, 3)) * donor_factor)
    return maps, ground["mm_per_unit"]


def difference(coarse, fine, pitch):
    sums = [m.sum() for m in (coarse, fine)]
    a, b = coarse/sums[0], fine/sums[1]
    y, x = (np.indices(a.shape) + .5) * pitch
    return dict(
        coarse_donor_ug=sums[0]*pitch**2, fine_donor_ug=sums[1]*pitch**2,
        relative_mass_change=sums[1]/sums[0]-1,
        normalized_spatial_difference=np.abs(a-b).sum()/2,
        centroid_shift_mm_xy=[((b-a)*coord).sum() for coord in (x, y)],
    )


def run():
    rows = []
    for case in ("shallow", "deep"):
        for mode in ("prior", "wet"):
            maps = {}
            for scale in (1, 2, 4):
                maps[scale], pitch = coupons(scale, case, mode == "wet")
                public = json.loads((OUT/f"reworking-{scale}x.json").read_text())["rows"]
                expected = next(row for row in public if row["case"] == case)["modes"][mode]["landings_mg"]
                np.testing.assert_allclose([m.sum()*pitch**2 for m in maps[scale]], np.array(expected)*1000, rtol=2e-7)
            for coarse, fine in ((1, 2), (2, 4), (1, 4)):
                prints = [difference(a, b, pitch) for a, b in zip(maps[coarse], maps[fine])]
                rows.append(dict(pressure=case, mode=mode, scales=[coarse, fine], prints=prints))
    save(OUT/"print-resolution.json", dict(kernel=NATIVE_ID, rows=rows,
         method="All deposits area-averaged onto the same 75 by 75 ground cells. The spatial difference is half the absolute difference summed over the unit-normalized donor maps of one coupon. Zero means identical shapes."))


if __name__ == "__main__":
    run()
