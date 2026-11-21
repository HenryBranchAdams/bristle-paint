"""Score held scans in common material-space windows and compare them by whole stroke."""
import csv
import json

import numpy as np

from loaded_reference import ACROSS, FIT, OUT, PROTOCOL, PULL_ACROSS, fitted, save, sha


def arrays(path):
    with np.load(path) as src:
        return {key: src[key] for key in src}


def transverse(signal, mask):
    # Difference across 0.062 nominal brush widths, at the same camera sampling
    # pitch for every release, with both samples inside the clean wake.
    k = 4
    eligible = mask[:, k:] & mask[:, :-k]
    if not eligible.any():
        return None
    return float(abs(signal[:, k:] - signal[:, :-k])[eligible].mean())


def clean_window(reference, simulations, lo, hi, clean_limit):
    mask = ((reference["distance"][:, None] >= lo) & (reference["distance"][:, None] < hi) &
            (abs(ACROSS) <= PROTOCOL["window_half_width"]))
    eligible = mask & np.isfinite(reference["wake"])
    clean = eligible & (reference["foundation"] < .01) & (reference["before"] < clean_limit)
    for sim in simulations.values():
        clean &= (sim["prior"] == 0) & np.isfinite(sim["wake"]) & np.isfinite(sim["no_donor"])
    if clean.sum() < 30:
        raise ValueError(f"insufficient common clean area in {lo}–{hi} window: {clean.sum()}")
    return clean, float(clean.sum() / eligible.sum())


def signal_metrics(signal, mask):
    visible = np.clip(signal, 0, 1)
    return dict(blue_signal=float(visible[mask].mean()),
                fraction_above_12pct=float((visible[mask] > PROTOCOL["visible_contrast_fraction"]).mean()),
                transverse=transverse(visible, mask))


def pull_metrics(fields, progress):
    cut = PROTOCOL["visible_contrast_fraction"]
    ds = PULL_ACROSS[1] - PULL_ACROSS[0]
    middle = (progress >= .20) & (progress <= .80)
    common = np.logical_and.reduce([np.isfinite(s) for s in fields.values()])
    union = np.logical_or.reduce([s >= cut for s in fields.values()])
    # At the camera boundary an observed strip could be a cut-off wider stroke.
    # Use only fully bounded sections of all the marks for the width score.
    for k, valid in enumerate(common):
        loc = np.flatnonzero(valid)
        if not loc.size or union[k, loc[0]] or union[k, loc[-1]]:
            middle[k] = False
    if not middle.any():
        raise ValueError("no uncensored central sections for the pull")
    center = (abs(PULL_ACROSS) <= .4)[None, :]
    bins = np.linspace(0, 1, 6)
    results = {}
    for name, field in fields.items():
        painted = (field >= cut) & common
        width = ds * painted.sum(axis=1)
        gaps = []
        for k, (start, end) in enumerate(zip(bins[:-1], bins[1:])):
            rows = (progress >= start) & ((progress <= end) if k == 4 else (progress < end))
            eligible = rows[:, None] & common & center
            gaps.append(float((~painted)[eligible].mean()) if eligible.any() else None)
        results[name] = dict(width=float(np.median(width[middle])), valid_width_sections=int(middle.sum()),
                             center_gap_by_fifth=gaps)
    return results


def pair(index):
    reference = arrays(OUT / "photographs" / f"{index:02d}.npz")
    meta = json.loads((OUT / "photographs" / f"{index:02d}.json").read_text())
    scales = [1, 2] + ([4] if index in PROTOCOL["first_registration_examples"] else [])
    simulations = {}
    for scale in scales:
        study = None
        for version in PROTOCOL["versions"]:
            folder = OUT / version / f"{scale}x"
            receipt = json.loads((folder / f"{index:02d}.json").read_text())
            assert receipt["kernel"] == PROTOCOL["versions"][version] and receipt["fit_sha256"] == sha(FIT)
            if study is not None:
                assert study == receipt["study_sha256"]
            study = receipt["study_sha256"]
            simulations[f"{version}-{scale}x"] = arrays(folder / f"{index:02d}.npz")

    signals = {"photo": reference["wake"], **{k: v["wake"] for k, v in simulations.items()}}
    pulls = {"photo": reference["pull"], **{k: v["pull"] for k, v in simulations.items()}}
    progress = reference["pull_t"] / reference["pull_t"][-1]
    result = dict(id=index, straightness=meta["straightness"], before_mask_iou=meta["before_mask_iou_outside_receiver"],
                  pull=pull_metrics(pulls, progress), windows={})
    for name, lo, hi, clean_limit in [
            ("near", *PROTOCOL["near_window_brush_widths"], .04),
            ("mid", *PROTOCOL["mid_window_brush_widths"], .04),
            ("near_strict", *PROTOCOL["near_window_brush_widths"], .02),
            ("near_relaxed", *PROTOCOL["near_window_brush_widths"], .08)]:
        mask, area = clean_window(reference, simulations, lo, hi, clean_limit)
        metrics = {k: signal_metrics(signal, mask) for k, signal in signals.items()}
        metric = np.clip(reference["wake"], 0, 1)
        for key, sim in simulations.items():
            tag = sim["tracer"][mask]
            amount = sim["amount"][mask]
            assert np.min(tag) >= -1e-6 and np.max(tag - amount) < 1e-4
            metrics[key].update(
                optical_mae=float(abs(np.clip(sim["wake"][mask], 0, 1) - metric[mask]).mean()),
                no_donor_optical_mean=float(np.clip(sim["no_donor"][mask], 0, 1).mean()),
                no_donor_optical_mae=float(abs(np.clip(sim["no_donor"][mask], 0, 1) - metric[mask]).mean()),
                donor_fraction_of_paint=float(tag.sum()/amount.sum()) if amount.sum() else 0.)
        result["windows"][name] = dict(common_fraction=area, samples=int(mask.sum()), metrics=metrics)
    incoming = reference["incoming"] & np.isfinite(reference["wake"])
    result["photo_incoming_blue_signal"] = float(np.mean(np.clip(reference["wake"][incoming], 0, 1)))
    return result


def summarize(rows, scale):
    before, after = f"before-{scale}x", f"after-{scale}x"
    rows = [r for r in rows if after in r["pull"]]
    result = dict(n=len(rows))
    for window in ("near", "mid", "near_strict", "near_relaxed"):
        by_mark = [r["windows"][window]["metrics"] for r in rows]
        summary = {}
        for key in ("photo", before, after):
            summary[key] = {metric: float(np.mean([m[key][metric] for m in by_mark]))
                            for metric in by_mark[0][key]}
        improvement = np.array([m[before]["optical_mae"] - m[after]["optical_mae"] for m in by_mark])
        summary.update(lower_pixel_error_after=int((improvement > 0).sum()),
                       common_area_range=[float(min(r["windows"][window]["common_fraction"] for r in rows)),
                                          float(max(r["windows"][window]["common_fraction"] for r in rows))])
        result[window] = summary
    results = {}
    for key in ("photo", before, after):
        results[key] = dict(
            mean_width=float(np.mean([r["pull"][key]["width"] for r in rows])),
            mean_absolute_width_error=float(np.mean([abs(r["pull"][key]["width"] - r["pull"]["photo"]["width"]) for r in rows])),
            mean_gap_by_fifth=np.mean([r["pull"][key]["center_gap_by_fifth"] for r in rows], axis=0).tolist())
    result["pull"] = results
    return result


def main():
    ids = fitted()["reserved_ids"]
    reports = [pair(i) for i in ids]
    save(OUT / "per-mark.json", reports)
    summary = {str(scale): summarize(reports, scale) for scale in (1, 2, 4)}
    summary["fit_sha256"] = sha(FIT)
    summary["straight_donors"] = sum(r["straightness"] <= PROTOCOL["straight_max_arc_over_chord"] for r in reports)
    summary["photo_incoming_floor_mean"] = float(np.mean([r["photo_incoming_blue_signal"] for r in reports]))
    summary["before_mask_registration_iou_range"] = [
        float(min(r["before_mask_iou"] for r in reports)), float(max(r["before_mask_iou"] for r in reports))]
    save(OUT / "summary.json", summary)
    with (OUT / "marks.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["mark","arm","scale","width_in_development_donor_widths","tail_gap_fraction",
                         "near_blue_signal","near_transverse_difference","near_pixel_MAE","no_donor_pixel_MAE",
                         "simulated_donor_fraction_in_common_window","near_common_area_fraction"])
        for r in reports:
            near = r["windows"]["near"]
            for k, m in near["metrics"].items():
                arm, _, scale = k.partition("-")
                pull = r["pull"][k]
                writer.writerow([r["id"],arm,scale,pull["width"],pull["center_gap_by_fifth"][-1],m["blue_signal"],
                                 m["transverse"],m.get("optical_mae"),m.get("no_donor_optical_mae"),
                                 m.get("donor_fraction_of_paint"),near["common_fraction"]])


if __name__ == "__main__":
    main()
