"""Measure the painted blue stripe inside one fixed, donor-independent red footprint."""
import ctypes as ct

import numpy as np
from brush_exchange import trial_library

from ferrule_prints import document
from rework_trials import Engine, ROOT, save

OUT = ROOT / "outputs/paint-physics/evidence/single-cover"


def plane(brush, name):
    return np.asarray(brush.surface(name), dtype=float).reshape(brush.height, brush.width)


def replay_profiles(profiles):
    doc, _ = document(4, "wet")
    doc["wet_rework"]["pickup_layers"] = "workable"
    reference = profiles["fine"].sum(dtype=float)
    rows = []
    with trial_library() as lib:
        seed = lib.trial_seed_wet_blue
        seed.argtypes = [ct.c_void_p, ct.POINTER(ct.c_float), ct.c_size_t, ct.c_uint32]
        seed.restype = ct.c_int
        for name, values in profiles.items():
            depths = np.ascontiguousarray(values * (reference / values.sum(dtype=float)), dtype=np.float32)
            with Engine(doc) as red:
                assert seed(red.handle, depths.ctypes.data_as(ct.POINTER(ct.c_float)), depths.size,
                            int(doc["actions"][0]["color"][1:], 16))
                before = red.weigh()["on_canvas"]["donor_mg"]
                for action in doc["actions"][3:5]:
                    red.apply(action)
                reading = red.weigh()
                assert max(map(abs, reading["balance_error"].values())) < 1e-5
                rows.append(dict(profile=name, initial_mg=before, removed_mg=reading["brushes"]["flat"]["donor_mg"]))
    assert max(r["initial_mg"] for r in rows) - min(r["initial_mg"] for r in rows) < 1e-6
    return rows


def main():
    # The same fine mask is used for every blue replay. Any surviving red deposit
    # in a dry run counts, including faint edges. No blue is present for this run.
    red_doc, _ = document(4, "wet")
    with Engine(red_doc) as red:
        for action in red_doc["actions"][3:5]:
            red.apply(action)
        footprint = plane(red, "amount") > 0
    rows, profiles = [], {}
    for scale in (1, 2, 4):
        doc, _ = document(scale, "wet")
        with Engine(doc) as blue:
            for action in doc["actions"][:3]:
                blue.apply(action)
            unit = doc["canvas"]["ground_map"]["paint_unit_um"]
            refine = 4 // scale
            def in_mask(native):
                return np.repeat(np.repeat(native, refine, axis=0), refine, axis=1)[footprint]
            wet = plane(blue, "mobile_tracer")
            sampled = in_mask(wet)
            # Averaging the fine film over 0.2 mm squares is an independent,
            # volume-preserving test of what is lost at coarse spatial sampling.
            coarse = wet.reshape(blue.height//scale, scale, blue.width//scale, scale).mean(axis=(1, 3))
            smooth = in_mask(np.repeat(np.repeat(coarse, scale, axis=0), scale, axis=1))
            if scale == 1:
                profiles["coarse"] = np.repeat(np.repeat(wet, 4, axis=0), 4, axis=1)
            if scale == 4:
                profiles["fine"] = wet
                profiles["fine_averaged_0.2_mm"] = np.repeat(np.repeat(coarse, 4, axis=0), 4, axis=1)
            native_mg = blue.volume_unit_mm3 * blue.charge["donor_density_mg_per_mm3"] / 16
            pixel_mm2 = (doc["canvas"]["ground_map"]["mm_per_unit"] / 4)**2
            assert np.allclose(wet.mean(), coarse.mean(), rtol=1e-12)
            pools = []
            for name, values in (("native", sampled), ("averaged_0.2_mm", smooth)):
                pools.append(dict(field=name, mobile_donor_mg=float(values.sum()*native_mg),
                                  wet_area_mm2=float((values>0).sum()*pixel_mm2),
                                  area_deeper_than_30um_mm2=float((values*unit>30).sum()*pixel_mm2),
                                  cap_mg={str(um):float(np.minimum(values,um/unit).sum()*native_mg)
                                          for um in (4, 16, 30)}))
            rows.append(dict(scale=scale, mask_area_mm2=float(footprint.sum()*pixel_mm2), pools=pools))
    # One transverse section at the midpoint of the public blue pull.
    midpoint = 150  # fine cell center y = 7.525 mm
    section = dict(y_mm=(midpoint+.5)*.05, x_mm=((np.arange(80,201)+.5)*.05).tolist(),
                   thickness_um={name:(profile[midpoint,80:201]*unit).tolist()
                                 for name,profile in profiles.items()})
    save(OUT / "stripe-depth.json", dict(rows=rows, matched_mass_replays=replay_profiles(profiles),
                                          section=section))


if __name__ == "__main__":
    main()
