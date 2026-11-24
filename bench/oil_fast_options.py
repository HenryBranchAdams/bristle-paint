"""Replay selectable oil-fast settings on a wiped flat and a painted reflection."""
import argparse
from copy import deepcopy
from pathlib import Path

import numpy as np
from PIL import Image

from blue_lanes import chroma
from contact_delivery import gesture, start
from depletion_delivery import cases
from engine import Engine, NATIVE_ID
from flick_loading import stocks
from material_grid import regrid
from paint import apply_prepared_peak_control
from prepared_ground_audit import ROOT, save
from second_pull import image_at, study
from shoreline_contact import read_study


def check_balance(brush):
    stats = brush.stats()
    assert abs(stats["balance_error"]) < 4e-6 * max(1, stats["supplied"])
    return stats


def wiped_pulls(out):
    results = {}
    _, tint = study(.86, "prepared")
    base = next(doc for name, doc, _, _ in cases() if name == "prepared-loaded")
    for grid in (4, 8):
        scale = grid // 4
        with Engine(regrid(base, grid)) as brush:
            brush.apply(dict(base["actions"][0], amount=.2))
            target = stocks(brush).sum()
        options = {"stock": "local_relief", "scumble": "scumble_relief"}
        results[str(grid)] = {}
        for arm, rule in options.items():
            sampled = regrid(base, grid)
            sampled["canvas"]["ground_map"]["tip_transfer"] = rule
            with Engine(sampled) as brush:
                charge, *pulls = sampled["actions"]
                start(brush, charge, "Wipe left", target)
                rows = []
                for i, action in enumerate(pulls):
                    crop = (76 * scale, (40 + 100 * i) * scale, 132 * scale, 21 * scale)
                    backing = chroma(image_at(brush, crop))
                    brush.apply(gesture(action, .58))
                    view = image_at(brush, crop)
                    blue = (chroma(view) - backing) / (chroma(tint) - backing)
                    stats = check_balance(brush)
                    rows.append(dict(deposit=stats["last_stroke"]["deposited"], strong=float((blue > .75).mean())))
                    Image.fromarray(view).save(out / f"pull-{grid}-{arm}-{i + 1}.png")
                results[str(grid)][arm] = rows
    return results


def reflections(out):
    source = read_study(ROOT / "paintings/last-tack/revision-30/study.json.gz")
    results = {}
    for arm in ("stock", "scumble", "both"):
        study = deepcopy(source)
        ground = study["canvas"]["ground_map"]
        if arm in ("scumble", "both"):
            ground["tip_transfer"] = "scumble_relief"
        if arm == "both":
            apply_prepared_peak_control(ground)
        with Engine(study) as brush:
            doses = []
            for i, action in enumerate(study["actions"], 1):
                brush.apply(action)
                if 18 <= i <= 20:
                    doses.append(brush.stats()["last_stroke"]["deposited"])
                if i == 20:
                    view = image_at(brush, (285, 194, 140, 61))
                    Image.fromarray(view).save(out / f"reflection-{arm}.png")
            width, height, rgb = brush.pixels()
            Image.frombytes("RGB", (width, height), rgb).save(out / f"whole-{arm}.png")
            stats = check_balance(brush)
            current = view.astype(np.int16)
            if arm == "stock":
                baseline = current
            different = np.max(np.abs(current - baseline), axis=2) >= 5
            results[arm] = dict(reflection_doses=doses, balance_error=stats["balance_error"],
                                pixels_differing_by_five_codes=int(np.count_nonzero(different)))
    return results


def run(out):
    out.mkdir(parents=True, exist_ok=False)
    save(out / "check.json", dict(kernel=NATIVE_ID, edge_wipe=wiped_pulls(out), painting=reflections(out)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output)
