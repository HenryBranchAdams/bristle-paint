"""Separate the optical and transfer changes on the same 13 two-frame oil scans."""
import json
import numpy as np

from loaded_reference import OUT, PROTOCOL, fitted, save
from loaded_results import arrays, clean_window, signal_metrics


def main():
    arms = ("before", "color-only", "transfer-only", "after")
    rows = []
    for i in fitted()["reserved_ids"]:
        reference = arrays(OUT / "photographs" / f"{i:02d}.npz")
        sims = {k: arrays(OUT / k / "2x" / f"{i:02d}.npz") for k in arms}
        receipts = {k: json.loads((OUT / k / "2x" / f"{i:02d}.json").read_text()) for k in arms}
        assert len({r["study_sha256"] for r in receipts.values()}) == 1
        for same in [("before", "color-only"), ("after", "transfer-only")]:
            a, b = same
            for key in ("amount", "tracer", "prior"):
                assert np.array_equal(sims[a][key], sims[b][key], equal_nan=True), (i, a, b, key)
            assert receipts[a]["ledger"] == receipts[b]["ledger"]
        geometry_checks = dict(sims)
        for version in ("after", "before"):
            for scale in ([1, 4] if i in PROTOCOL["first_registration_examples"] else [1]):
                geometry_checks[f"{version}-{scale}"] = arrays(OUT / version / f"{scale}x" / f"{i:02d}.npz")
        for region, lo, hi in (("near", .125, 1.), ("mid", 1., 2.)):
            mask, area = clean_window(reference, geometry_checks, lo, hi, .04)
            measured = np.clip(reference["wake"], 0, 1)
            metrics = {"photo": signal_metrics(reference["wake"], mask)}
            for k, sample in sims.items():
                metrics[k] = signal_metrics(sample["wake"], mask)
                metrics[k]["pixel_mae"] = float(abs(np.clip(sample["wake"][mask], 0, 1) - measured[mask]).mean())
            rows.append(dict(id=i, region=region, common_area=area, metrics=metrics))
    summary = {}
    for region in ("near", "mid"):
        here = [s for s in rows if s["region"] == region]
        summary[region] = {k: {metric: float(np.mean([s["metrics"][k][metric] for s in here]))
                               for metric in here[0]["metrics"][k]} for k in ("photo", *arms)}
        for arm in arms:
            summary[region][arm]["wins_vs_before"] = sum(
                s["metrics"][arm]["pixel_mae"] < s["metrics"]["before"]["pixel_mae"] for s in here)
    save(OUT / "factorial.json", dict(matched_material_fields_and_ledgers=True, summary=summary, records=rows))


if __name__ == "__main__":
    main()
