"""Check both releases of the six-gesture cotton series and compare their three grids."""
import json
import numpy as np

from loaded_reference import PROTOCOL, ROOT, save


def read_scale(folder, scale, kernel):
    def read(group):
        return json.loads((folder / f"{group}-{scale}x.json").read_text())

    pulls, depletion, landings, rest = [read(k) for k in ("pulls", "depletion", "landings", "rest")]
    for run in (pulls, depletion, landings, rest):
        assert run["kernel"] == kernel and run["scale"] == scale
        assert run["settings"] == pulls["settings"]
    p = pulls["pulls"]
    c = pulls["contacts"]
    assert set(p) == {"procedural", "flat", "plain", "plain_90", "abraded", "abraded_90",
                      "indent_250", "indent_1000"}
    assert set(c) == {"pressure_and_lift", "turn_and_reversal"}
    for gesture in c.values():
        samples = np.array(gesture["samples"], dtype=float)
        assert np.all(np.diff(samples[:, 0]) > 0) and samples[:, 1].max() > 0
        assert samples[-1, 1] == 0
    dry = depletion["no_reload"]
    deposits = dry["deposit_per_15mm"]
    assert len(deposits) == 10 and min(deposits) >= 0
    assert np.isclose(sum(deposits), dry["paint_on_canvas"], atol=1e-7, rtol=1e-8)
    stages = landings["cases"]
    assert set(stages) == {"wet", "skim", "absent", "wipe", "set"}
    pairs = {case: [values[-1]["first_landing"], values[-1]["second_landing"]]
             for case, values in stages.items()}
    for case in ("absent", "wipe", "set"):
        assert pairs[case] == [0, 0]
    for case in ("wet", "skim"):
        assert min(pairs[case]) > 0
    elapsed = [entry["elapsed_s"] for entry in rest["rest"]]
    assert elapsed == [0, 10, 60]
    with np.load(folder / f"rest-{scale}x.npz") as fields:
        ground = fields["ground_um"]
        assert ground.shape == (75*scale, 75*scale) and np.isfinite(ground).all()
        for t, entry in zip(elapsed, rest["rest"]):
            amount = fields[f"amount_{t}"]
            pressure = fields[f"pressure_{t}"]
            assert amount.shape == pressure.shape == ground.shape
            assert np.isfinite(pressure).all() and amount.min() >= 0
            assert np.isclose(amount.sum(dtype=float) / scale**2, entry["paint_on_canvas"],
                              atol=1e-6, rtol=1e-8)
    ledgers = [*p.values(), *(item["ledger"] for item in c.values()), dry, *rest["rest"]]
    for trial in stages.values():
        ledgers.extend(trial)
    errors = np.array([[entry["paint_error"], entry["donor_error"]] for entry in ledgers])
    assert np.isfinite(errors).all()
    return dict(kernel=kernel, settings=pulls["settings"],
                audited_ledgers=len(ledgers), max_abs_paint_and_donor_error=np.abs(errors).max(axis=0).tolist(),
                plain_pull_covered_fraction=p["plain"]["occupied_fraction"],
                contact_samples={name: len(item["samples"]) for name, item in c.items()},
                dry_deposit_per_15mm=deposits,
                dry_first_and_last_segment_ratio=deposits[0] / deposits[-1],
                donor_on_first_and_second_coupons=pairs, rest_seconds=elapsed,
                rest_rms_wet_slope=[entry["rms_wet_slope"] for entry in rest["rest"]],
                rest_excess_area_mm2=[entry["excess_surface_area_mm2"] for entry in rest["rest"]])


def main():
    dest = ROOT / "evidence/roadmap"
    versions = {}
    for version, kernel in PROTOCOL["versions"].items():
        rows = {}
        for scale in (1, 2, 4):
            folder = (ROOT.parent / "flat-oil-microrelief/evidence/gestures/source_area"
                      if version == "before" else dest / f"{scale}x")
            rows[str(scale)] = read_scale(folder, scale, kernel)
        land = [np.array(rows[s]["donor_on_first_and_second_coupons"]["wet"]) for s in ("1", "4")]
        versions[version] = dict(scales=rows, coarse_minus_fine_fraction_wet=(land[0]/land[1] - 1).tolist())
    assert versions["before"]["scales"]["1"]["settings"] == versions["after"]["scales"]["1"]["settings"]
    save(dest / "summary.json", dict(
        support="Measured cotton textile topography used as a numerical contact and leveling control.",
        assumed_scales=dict(mm_per_length_unit=.2, um_per_depth_unit=40),
        donor_unit="native volume", versions=versions))


if __name__ == "__main__":
    main()
